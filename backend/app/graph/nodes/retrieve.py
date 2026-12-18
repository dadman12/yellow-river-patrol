"""步骤 3：法规检索节点（FR-4.1～FR-4.6、FR-9.5、NFR-2.3）。

非关键步骤：检索异常/超时降级为 degraded 并继续；
无命中返回 miss，与 degraded 语义严格区分。
"""

from __future__ import annotations

from typing import Any, Dict, List

from app.core.constants import ClauseStatus
from app.core.logging import log_event
from app.graph.state import PatrolState
from app.tools.knowledge.retriever import search_clauses


def run(state: PatrolState) -> Dict[str, Any]:
    """按隐患类别 + 备注检索法规依据。"""
    categories: List[str] = []
    for hazard in state.get("hazards", []):
        category = hazard.get("category", "")
        if category and category not in categories:
            categories.append(category)

    remark = (state.get("patrol") or {}).get("remark", "")
    try:
        clauses, status = search_clauses(categories, remark)
    except Exception as exc:
        log_event("retrieve_failed", f"法规检索异常：{exc}", record_id=state.get("record_id"))
        clauses, status = [], ClauseStatus.DEGRADED.value

    degradations: List[Dict[str, Any]] = []
    if status == ClauseStatus.DEGRADED.value:
        degradations.append(
            {
                "step": "法规检索",
                "reason": "法规检索暂不可用，已跳过并保留其余结果",
                "retryable": True,
            }
        )

    return {
        "clauses": [clause.to_dict() for clause in clauses],
        "clause_status": status,
        "degradations": degradations,
    }