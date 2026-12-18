"""PatrolState 与 reducer（FR-9.1、FR-9.3、FR-9.6）。

字段与 design §2.1.3.1 状态表一致；
steps / degradations 采用"追加"语义，避免节点间互相覆盖。
"""

from __future__ import annotations

import operator
from typing import Annotated, Any, Dict, List, TypedDict


class PatrolState(TypedDict, total=False):
    """六步链路共享状态。"""

    record_id: str
    patrol: Dict[str, Any]
    photos: List[Dict[str, Any]]
    detections: List[Dict[str, Any]]
    hazards: List[Dict[str, Any]]
    suspects: List[Dict[str, Any]]
    clauses: List[Dict[str, Any]]
    clause_status: str
    risk: Dict[str, Any]
    suggestions: List[Dict[str, Any]]
    work_order: Dict[str, Any]
    briefing: Dict[str, Any]
    steps: Annotated[List[Dict[str, Any]], operator.add]
    degradations: Annotated[List[Dict[str, Any]], operator.add]
    fatal: Dict[str, Any]
    status: str
    vision_modes: List[str]


def initial_state(record: Dict[str, Any]) -> PatrolState:
    """由仓储聚合结果构造初始状态（接口层提交后调用）。"""
    return PatrolState(
        record_id=record["record_id"],
        patrol=record.get("patrol", {}),
        photos=record.get("photos", []),
        detections=[],
        hazards=[],
        suspects=[],
        clauses=[],
        clause_status="miss",
        risk={},
        suggestions=[],
        work_order={},
        briefing={},
        steps=[],
        degradations=[],
        fatal={},
        status=record.get("status", "处理中"),
    )