"""步骤 6：导出准备节点（FR-6.1、FR-7.1、FR-9.1）。

只做自检：八要素完整性、照片路径可用性、编号存在；
不在此生成 Word 文件（导出由接口层按需触发，避免无谓 IO）。
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List

from app.graph.state import PatrolState
from app.models.entities import WorkOrder


def run(state: PatrolState) -> Dict[str, Any]:
    """执行导出前自检并给出就绪标记。"""
    snapshot = state.get("work_order", {}) or {}
    missing: List[str] = []

    if not snapshot:
        missing = ["工单八要素"]
    else:
        order = WorkOrder(**{k: v for k, v in snapshot.items() if k in WorkOrder.__dataclass_fields__})
        missing = order.validate()

    missing_photos = [
        photo.get("seq")
        for photo in state.get("photos", [])
        if photo.get("original_path") and not Path(photo["original_path"]).exists()
    ]

    snapshot["export_ready"] = not missing
    snapshot["missing_elements"] = missing
    snapshot["missing_photos"] = missing_photos

    degradations = state.get("degradations", [])
    status = "已完成" if not degradations and not missing else "部分完成"

    return {"work_order": snapshot, "status": status}