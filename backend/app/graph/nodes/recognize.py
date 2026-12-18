"""步骤 1：图像识别节点（FR-3.1～FR-3.3、FR-3.7、FR-9.4）。

逐张调用识别工具；单图失败跳过并记录原因，全部失败才写 fatal。
每张照片保留一条 detection，保证隐患来源可追溯。
"""

from __future__ import annotations

from dataclasses import asdict
from typing import Any, Dict

from app.core.logging import log_event
from app.graph.state import PatrolState
from app.tools.vision.fusion import detect_with_modes


def run(state: PatrolState) -> Dict[str, Any]:
    """执行图像识别，返回增量状态。"""
    modes = list(state.get("vision_modes") or [])
    detections = []
    failures = []

    for photo in state.get("photos", []):
        seq = int(photo.get("seq", 1))
        photo_id = photo.get("photo_id", f"ph_{seq}")
        original_path = photo.get("original_path", "")
        if not original_path:
            failures.append({"photo_id": photo_id, "reason": "照片路径缺失"})
            detections.append(
                {
                    "photo_id": photo_id,
                    "image_path": "",
                    "annotated_path": "",
                    "width": 0,
                    "height": 0,
                    "parse_status": "failed",
                    "parse_note": "照片路径缺失",
                    "targets": [],
                }
            )
            continue

        try:
            detection = detect_with_modes(original_path, state["record_id"], seq, modes)
            item = asdict(detection)
            item["photo_id"] = photo_id  # 统一使用仓储中的全局唯一照片标识
            item["seq"] = seq
            item["targets"] = [asdict(target) for target in detection.targets]
            detections.append(item)
            if detection.parse_status != "ok":
                failures.append({"photo_id": photo_id, "reason": detection.parse_note})
        except Exception as exc:
            log_event("recognize_photo_failed", f"单图识别异常：{exc}", photo_id=photo_id)
            failures.append({"photo_id": photo_id, "reason": str(exc)})
            detections.append(
                {
                    "photo_id": photo_id,
                    "image_path": original_path,
                    "annotated_path": "",
                    "width": 0,
                    "height": 0,
                    "parse_status": "failed",
                    "parse_note": str(exc),
                    "targets": [],
                }
            )

    ok_count = len([d for d in detections if d.get("parse_status") == "ok"])
    fatal: Dict[str, Any] = {}
    if detections and ok_count == 0:
        fatal = {
            "step": "图像识别",
            "reason": "所有照片识别失败",
            "code": "RECOGNITION_FAILED",
        }

    return {
        "detections": detections,
        "fatal": fatal,
        "status": "失败" if fatal else "处理中",
    }