"""视频抽帧、逐帧识别与结果合并。

流程：
    读取记录的短视频 → 按时间均匀抽帧（VLM 最多 4 帧、本地模型最多 12 帧）→
    逐帧识别 → 跨帧按类别去重 → 关键帧落成照片资产并写入隐患 →
    触发风险/法规/工单重算，实现视频结果回流主链路。

关键约定：
1. 识别失败、全部帧失败时返回 status="failed" 且风险等级为"待评估"，
   绝不再把失败当成"无隐患"；
2. 跨帧同一类别只保留面积最大的一帧，数量取单帧最大值，避免重复计数虚高风险；
3. 只写入现场照片之外的视频关键帧（file_name 前缀 video_frame_），
   重跑视频分析不会破坏照片隐患。
"""

from __future__ import annotations

import shutil
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

import cv2

from app.core.config import settings
from app.core.errors import BizError
from app.core.logging import log_event
from app.tools.risk.engine import grade
from app.tools.store import repository
from app.tools.vision.factory import get_vision_provider

MAX_FRAMES = 12
VLM_MAX_FRAMES = 4

# mock 演示轮换关键字：让视频抽帧演示也能呈现不同类别
_DEMO_KEYWORDS = ("outfall", "trash", "bank", "stack", "build", "empty")


def extract_frames(
    record_id: str, video_path: Path, max_frames: int, provider_name: str = ""
) -> List[Dict[str, Any]]:
    """按时间均匀抽帧并落盘，返回帧元数据。"""
    capture = cv2.VideoCapture(str(video_path))
    if not capture.isOpened():
        capture.release()
        raise BizError("RECOGNITION_FAILED", "视频无法解码，请更换 MP4/WebM 格式后重试")

    fps = capture.get(cv2.CAP_PROP_FPS) or 0
    frame_total = capture.get(cv2.CAP_PROP_FRAME_COUNT) or 0
    duration = (float(frame_total) / float(fps)) if fps > 0 and frame_total > 0 else 0.0

    count = min(max_frames, max(6, int(duration))) if duration > 0 else min(max_frames, 6)
    count = max(1, count)
    interval = duration / count if duration > 0 else 1.0

    folder = settings.storage.uploads / record_id
    folder.mkdir(parents=True, exist_ok=True)

    frames: List[Dict[str, Any]] = []
    try:
        for index in range(count):
            second = round(index * interval, 3)
            # 元数据缺失时不 seek，顺序读帧，避免 POS_MSEC 全取到同一帧
            if duration > 0:
                capture.set(cv2.CAP_PROP_POS_MSEC, second * 1000)
            ok, image = capture.read()
            if not ok:
                continue
            # mock 演示靠文件名关键字驱动预设类别，真实模型用普通文件名
            if provider_name == "mock":
                keyword = _DEMO_KEYWORDS[index % len(_DEMO_KEYWORDS)]
                file_name = f"video_frame_{keyword}_{index + 1}.jpg"
            else:
                file_name = f"video_frame_{index + 1}.jpg"
            path = folder / file_name
            cv2.imwrite(str(path), image)
            height, width = image.shape[:2]
            frames.append(
                {
                    "index": index + 1,
                    "second": round(second, 1),
                    "path": str(path),
                    "width": int(width),
                    "height": int(height),
                }
            )
    finally:
        capture.release()

    return frames


def _collect_hazards(frames: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """跨帧按类别去重：同一类隐患只保留面积最大的代表性帧。"""
    best: Dict[str, Dict[str, Any]] = {}
    for frame in frames:
        targets = frame.get("targets") or []
        if not targets:
            continue
        counts: Dict[str, int] = {}
        for target in targets:
            counts[target["category"]] = counts.get(target["category"], 0) + 1
        for target in targets:
            category = target["category"]
            candidate = {
                "category": category,
                "confidence": float(target.get("confidence") or 0),
                "area_ratio": float(target.get("area_ratio") or 0),
                "target_count": counts[category],
                "bbox": target.get("bbox") or [],
                "frame_index": int(frame.get("index") or 0),
                "position_desc": f"视频第 {frame.get('second', 0)} 秒画面",
                "hazard_status": "正式隐患",
            }
            current = best.get(category)
            if current is None or candidate["area_ratio"] > current["area_ratio"]:
                best[category] = candidate
    return list(best.values())


def analyze_record_video(
    record: Dict[str, Any], vision_mode: Optional[str] = None
) -> Dict[str, Any]:
    """对记录的第一段视频抽帧识别，写入关键帧与隐患，返回结构化结果。"""
    videos = record.get("videos") or []
    if not videos:
        raise BizError("VALIDATION_ERROR", "该记录未上传视频")

    video = videos[0]
    video_path = Path(video.get("original_path") or "")
    if not video_path.exists():
        raise BizError("RECORD_NOT_FOUND", "视频文件不存在")

    started = time.perf_counter()
    record_id = record["record_id"]
    provider = get_vision_provider(vision_mode or None)
    provider_name = getattr(provider, "provider_name", "unknown")

    max_frames = VLM_MAX_FRAMES if provider_name in {"vlm", "hybrid"} else MAX_FRAMES
    frames = extract_frames(record_id, video_path, max_frames, provider_name)
    if not frames:
        raise BizError("RECOGNITION_FAILED", "视频中没有可用画面，请更换视频后重试")

    failed: List[Dict[str, Any]] = []
    try:
        for frame in frames:
            detection = provider.detect_photo(
                str(frame["path"]), f"{record_id}_video", int(frame["index"])
            )
            targets = [
                {
                    "category": target.category,
                    "confidence": round(float(target.confidence), 2),
                    "area_ratio": round(float(target.area_ratio), 3),
                    "bbox": [round(float(value), 1) for value in target.bbox],
                }
                for target in detection.targets
            ]
            frame["targets"] = targets
            frame["parse_status"] = detection.parse_status
            frame["parse_note"] = detection.parse_note
            if detection.parse_status != "ok":
                failed.append(
                    {
                        "index": frame["index"],
                        "second": frame["second"],
                        "reason": detection.parse_note or "识别失败",
                    }
                )
    finally:
        # 标注图仅用于推理过程，前端展示的是关键帧原图
        shutil.rmtree(settings.storage.annotated / f"{record_id}_video", ignore_errors=True)

    analyzed_frames = len(frames) - len(failed)
    elapsed_ms = round((time.perf_counter() - started) * 1000, 1)

    if analyzed_frames == 0:
        # 全部失败：明确返回失败，绝不伪装成“无隐患”
        previous = (record.get("videos") or [{}])[0].get("analysis") or {}
        if previous.get("status") in {"done", "partial"}:
            # 重跑失败时保留上一次有效结果，避免把已有研判覆盖成空
            preserved = dict(previous)
            preserved["retry_failed"] = True
            preserved["retry_failed_reason"] = (
                failed[0]["reason"] if failed else "本次重跑识别失败"
            )
            return preserved
        analysis = {
            "status": "failed",
            "provider": provider_name,
            "frames": [],
            "failed_frames": failed,
            "analyzed_frames": 0,
            "summary": {
                "categories": [],
                "risk_level": "待评估",
                "rule_text": "视频识别失败，结果不可用，请重试或改人工研判",
            },
            "elapsed_ms": elapsed_ms,
            "demo_note": "",
        }
        repository.update_video_analysis(record_id, analysis)
        return analysis

    hazards = _collect_hazards(frames)
    photo_seq_by_frame = repository.replace_video_findings(record_id, frames, hazards)

    display_frames = []
    for frame in frames:
        display_frames.append(
            {
                "index": frame["index"],
                "second": frame["second"],
                "targets": frame.get("targets") or [],
                "parse_status": frame.get("parse_status", "ok"),
                "parse_note": frame.get("parse_note", ""),
                "photo_seq": photo_seq_by_frame.get(int(frame["index"])),
            }
        )

    decision = grade(hazards)
    categories = sorted(
        {
            target["category"]
            for frame in frames
            if frame.get("parse_status") == "ok"
            for target in frame.get("targets") or []
        }
    )
    analysis = {
        "status": "partial" if failed else "done",
        "provider": provider_name,
        "frames": display_frames,
        "failed_frames": failed,
        "analyzed_frames": analyzed_frames,
        "summary": {
            "categories": categories,
            "risk_level": decision.level,
            "rule_text": decision.rule_text,
            "hazard_count": len(hazards),
        },
        "elapsed_ms": elapsed_ms,
        "demo_note": (
            "当前为演示识别（mock），视频结果需人工复核"
            if provider_name == "mock"
            else ""
        ),
    }
    repository.update_video_analysis(record_id, analysis)
    log_event(
        "video_analyzed",
        "视频抽帧分析完成",
        record_id=record_id,
        frames=len(frames),
        failed=len(failed),
        hazards=len(hazards),
    )
    return analysis


def analyze_and_merge_video(record_id: str, force: bool = False) -> Optional[Dict[str, Any]]:
    """自动分析视频并把结果回流主链路（风险/法规/工单）。

    已分析过的记录不重复跑；失败时只记录日志，不影响主链路状态。
    """
    try:
        record = repository.get_record(record_id)
    except Exception:
        return None

    videos = record.get("videos") or []
    if not videos:
        return None

    current = videos[0].get("analysis") or {}
    if not force and current.get("status") in {"done", "partial", "failed"}:
        return None

    # 标记分析中，前端据此显示进度并轮询结果
    if not current.get("status"):
        repository.update_video_analysis(
            record_id, {"status": "running", "started_at": repository.now_text()}
        )

    analysis = analyze_record_video(record)
    if analysis.get("status") == "failed":
        log_event("video_auto_failed", "自动视频分析失败，保留原有结果", record_id=record_id)
        return analysis

    # 视频隐患已写入 hazard_finding，从风险分级节点重算即可带上工单与建议
    from app.graph.runner import run_patrol

    run_patrol(record_id, from_node="grade", origin="video")
    return analysis