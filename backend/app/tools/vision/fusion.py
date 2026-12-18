"""多模型识别融合（同一张照片可同时使用多种识别方式，结果合并为一份）。

约定：
1. 只调用显式传入的模型，不读写全局默认方式，因此并发请求互不覆盖；
2. 同类目标且检测框重合（IoU ≥ 0.45）视为同一隐患，只保留一条并取较高置信度；
3. 不同类别但检测框高度重合（IoU ≥ 0.60）视为类别冲突，取置信度更高者；
4. hybrid 本身已包含 YOLO + AI 复核，选择 hybrid 时不再重复叠加 yolo/vlm；
5. 同时勾选 mock 与真实模型时丢弃 mock，避免演示数据污染真实结果。
"""

from __future__ import annotations

from typing import Dict, Iterable, List, Optional, Sequence, Tuple

from app.core.logging import log_event
from app.models.entities import PhotoDetection, Target
from app.tools.vision import annotate
from app.tools.vision.factory import get_vision_provider

VALID_MODES = ("yolo", "vlm", "hybrid", "mock")

# 判定为同一目标的交并比阈值
SAME_CLASS_IOU = 0.45
CROSS_CLASS_IOU = 0.60
# 类别冲突且置信度接近时的裁决容差
CONFLICT_GAP = 0.10


def normalize_modes(modes: Optional[Iterable[str]]) -> List[str]:
    """去重、过滤非法值，并处理 hybrid / mock 的叠加关系。"""
    if not modes:
        return []

    cleaned: List[str] = []
    for item in modes:
        mode = str(item or "").strip().lower()
        if mode in VALID_MODES and mode not in cleaned:
            cleaned.append(mode)

    if "hybrid" in cleaned:
        return ["hybrid"]

    real = [mode for mode in cleaned if mode != "mock"]
    return real or cleaned


def _iou(a: Sequence[float], b: Sequence[float]) -> float:
    """计算两个 [x1, y1, x2, y2] 框的交并比。"""
    if len(a) < 4 or len(b) < 4:
        return 0.0

    ax1, ay1, ax2, ay2 = (float(value) for value in a[:4])
    bx1, by1, bx2, by2 = (float(value) for value in b[:4])
    inter_w = max(0.0, min(ax2, bx2) - max(ax1, bx1))
    inter_h = max(0.0, min(ay2, by2) - max(ay1, by1))
    inter = inter_w * inter_h
    if inter <= 0:
        return 0.0

    area_a = max(0.0, ax2 - ax1) * max(0.0, ay2 - ay1)
    area_b = max(0.0, bx2 - bx1) * max(0.0, by2 - by1)
    union = area_a + area_b - inter
    return inter / union if union > 0 else 0.0


def merge_targets(
    sources: Sequence[Tuple[str, Sequence[Target]]]
) -> Tuple[List[Target], int]:
    """合并多个模型的目标：同类去重，跨类冲突取高置信度。

    返回（合并后的目标列表，发生类别冲突的处数）。
    """
    merged: List[Target] = []
    conflicts = 0

    for source, targets in sources:
        for target in targets:
            match: Optional[Target] = None
            same_class = False

            for item in merged:
                iou = _iou(item.bbox, target.bbox)
                if item.category == target.category and iou >= SAME_CLASS_IOU:
                    match, same_class = item, True
                    break
                if item.category != target.category and iou >= CROSS_CLASS_IOU:
                    match, same_class = item, False
                    break

            if match is None:
                merged.append(
                    Target(
                        class_id=target.class_id,
                        category=target.category,
                        confidence=float(target.confidence),
                        bbox=list(target.bbox),
                        area_ratio=float(target.area_ratio),
                    )
                )
                continue

            if same_class:
                match.confidence = max(float(match.confidence), float(target.confidence))
                match.area_ratio = max(float(match.area_ratio), float(target.area_ratio))
                continue

            conflicts += 1
            gap = float(target.confidence) - float(match.confidence)
            # 置信度明显更高者胜出；接近时优先采信语义更具体的 AI 结果
            if gap > 1e-6 or (abs(gap) < CONFLICT_GAP and source == "vlm"):
                match.class_id = target.class_id
                match.category = target.category
                match.confidence = float(target.confidence)
                match.bbox = list(target.bbox)
                match.area_ratio = float(target.area_ratio)

    return merged, conflicts


def detect_with_modes(
    image_path: str,
    record_id: str,
    seq: int,
    modes: Optional[Iterable[str]] = None,
) -> PhotoDetection:
    """按指定模型识别一张照片；未指定模型时沿用当前默认识别方式。"""
    selected = normalize_modes(modes)
    if not selected:
        return get_vision_provider().detect_photo(image_path, record_id, seq)
    if len(selected) == 1:
        return get_vision_provider(selected[0]).detect_photo(image_path, record_id, seq)

    results: Dict[str, PhotoDetection] = {}
    for mode in selected:
        try:
            results[mode] = get_vision_provider(mode).detect_photo(image_path, record_id, seq)
        except Exception as exc:
            log_event("fusion_mode_failed", f"{mode} 识别失败：{exc}", record_id=record_id)

    hit = {
        mode: item
        for mode, item in results.items()
        if item.parse_status == "ok" and item.targets
    }

    if not hit:
        # 所有模型都未发现目标时，保留第一份可用结果，不能误报为识别失败
        usable = [item for item in results.values() if item.parse_status == "ok"]
        if usable:
            usable[0].parse_note = f"融合:{'+'.join(results.keys())}（均未发现目标）"
            return usable[0]
        failed = next(iter(results.values()), None)
        if failed is not None:
            return failed
        return PhotoDetection(
            photo_id=f"ph_{seq}",
            image_path=image_path,
            parse_status="failed",
            parse_note="所选模型均未返回结果",
        )

    merged, conflicts = merge_targets([(mode, item.targets) for mode, item in hit.items()])
    base = next(iter(hit.values()))
    note = f"融合:{'+'.join(hit.keys())}"
    if conflicts:
        note += f"（{conflicts} 处类别冲突已按置信度裁决）"

    # 各模型推理时会各自覆盖同一张标注图，这里用融合结果重新绘制一次
    annotated_path = annotate.render(image_path, merged, record_id, seq)
    return PhotoDetection(
        photo_id=f"ph_{seq}",
        image_path=image_path,
        annotated_path=annotated_path,
        width=base.width,
        height=base.height,
        parse_status="ok",
        parse_note=note,
        targets=merged,
    )