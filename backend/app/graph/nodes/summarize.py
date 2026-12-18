"""步骤 2：隐患汇总节点（FR-3.3、FR-3.4、FR-3.5、FR-3.7、DC-2-5）。

职责：
1. 按配置阈值把目标分流为"正式隐患 / 疑似隐患"；
2. 同照片同类别聚合为一条（数量、面积合计），避免规则重复计数；
3. 正式清单按置信度降序并写 sort_no，绑定照片序号；
4. 无正式隐患时写入"未发现明显隐患"标记并继续。
"""

from __future__ import annotations

from typing import Any, Dict, List

from app.core.config import settings
from app.core.constants import HazardStatus
from app.core.logging import log_event
from app.graph.state import PatrolState
from app.tools.store.numbering import new_id


def _threshold(category: str) -> float:
    """取类别阈值：优先按类别覆盖，其次全局默认（Q-1 扩展位）。"""
    return float(
        settings.vision.confidence_by_category.get(category, settings.vision.conf_threshold)
    )


def _position(bbox: List[float], width: int, height: int) -> str:
    """把目标框中心转换为"画面右下河岸"式的可读位置描述。"""
    if len(bbox) < 4 or not width or not height:
        return "画面范围内"
    center_x = (bbox[0] + bbox[2]) / 2.0
    center_y = (bbox[1] + bbox[3]) / 2.0
    horizontal = "左" if center_x < width / 3 else ("右" if center_x > width * 2 / 3 else "中")
    vertical = "上" if center_y < height / 3 else ("下" if center_y > height * 2 / 3 else "中")
    return f"画面{vertical}{horizontal}部"


def _aggregate(detection: Dict[str, Any], status: str) -> List[Dict[str, Any]]:
    """把同一照片同一类别的目标聚合为一条隐患。"""
    width = int(detection.get("width") or 0)
    height = int(detection.get("height") or 0)
    grouped: Dict[str, List[Dict[str, Any]]] = {}
    for target in detection.get("targets", []):
        if target.get("confidence", 0) >= _threshold(target.get("category", "")):
            target_status = HazardStatus.CONFIRMED.value
        else:
            target_status = HazardStatus.SUSPECT.value
        if target_status != status:
            continue
        grouped.setdefault(target.get("category", ""), []).append(target)

    items: List[Dict[str, Any]] = []
    for category, targets in grouped.items():
        confidence = max(float(t.get("confidence", 0)) for t in targets)
        # 面积占比：同类别目标框面积并集近似（此处取求和后截断，保守不低估）
        area = min(sum(float(t.get("area_ratio", 0)) for t in targets), 1.0)
        items.append(
            {
                "hazard_id": new_id("hz"),
                "record_id": "",
                "photo_id": detection.get("photo_id", ""),
                "photo_seq": int(detection.get("seq", 1)),
                "category": category,
                "confidence": round(confidence, 2),
                "hazard_status": status,
                "bbox": targets[0].get("bbox", []),
                "area_ratio": round(area, 3),
                "target_count": len(targets),
                "position_desc": _position(targets[0].get("bbox", []), width, height),
                "sort_no": 0,
            }
        )
    return items


def run(state: PatrolState) -> Dict[str, Any]:
    """汇总正式与疑似隐患清单。"""
    confirmed: List[Dict[str, Any]] = []
    suspects: List[Dict[str, Any]] = []

    for detection in state.get("detections", []):
        if detection.get("parse_status") != "ok":
            continue
        photo_seq = int(detection.get("seq", 1))
        for item in _aggregate(detection, HazardStatus.CONFIRMED.value):
            item["record_id"] = state["record_id"]
            item["photo_seq"] = photo_seq
            confirmed.append(item)
        for item in _aggregate(detection, HazardStatus.SUSPECT.value):
            item["record_id"] = state["record_id"]
            item["photo_seq"] = photo_seq
            suspects.append(item)

    confirmed.sort(key=lambda item: item["confidence"], reverse=True)
    suspects.sort(key=lambda item: item["confidence"], reverse=True)
    for index, item in enumerate(confirmed, start=1):
        item["sort_no"] = index
    for index, item in enumerate(suspects, start=1):
        item["sort_no"] = index

    if not confirmed:
        log_event("no_hazard", "本次巡护未发现明显隐患", record_id=state["record_id"])

    return {"hazards": confirmed, "suspects": suspects}