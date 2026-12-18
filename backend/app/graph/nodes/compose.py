"""步骤 5：文案生成节点（FR-6.1～FR-6.7、FR-9.5、FR-7.4）。

流程：申请工单编号（重试复用）→ 生成建议 → 装配八要素 → 生成简报。
装配失败才降级；润色失败回退模板视为成功。
"""

from __future__ import annotations

from typing import Any, Dict, List

from app.core.config import settings
from app.core.logging import log_event
from app.graph.state import PatrolState
from app.models.entities import RiskDecision
from app.tools.llm.composer import (
    compose_briefing,
    compose_suggestions,
    compose_work_order,
    maybe_polish,
)
from app.tools.store.numbering import next_work_order_no, peek_work_order_no


def run(state: PatrolState) -> Dict[str, Any]:
    """生成整改建议、工单八要素与上报简报。"""
    record_id = state["record_id"]
    hazards = state.get("hazards", [])
    risk_dict = state.get("risk", {}) or {}
    risk = RiskDecision(
        level=risk_dict.get("level", "无"),
        rule_text=risk_dict.get("rule_text", ""),
        decided_at=risk_dict.get("decided_at", ""),
        source=risk_dict.get("source", "系统自动"),
        needs_review=bool(risk_dict.get("needs_review")),
        system_level=risk_dict.get("system_level", risk_dict.get("level", "无")),
        effective_level=risk_dict.get("effective_level", risk_dict.get("level", "无")),
    )

    try:
        work_order_no = next_work_order_no(record_id, peek_work_order_no(record_id))
    except Exception:
        work_order_no = f"HH-{state['patrol'].get('patrol_time', '')[:10].replace('-', '')}-999"

    try:
        suggestions = compose_suggestions(risk.effective_level, hazards)
        work_order = compose_work_order(
            work_order_no=work_order_no,
            patrol={**state.get("patrol", {}), "record_id": record_id},
            hazards=hazards,
            risk=risk,
            clauses=state.get("clauses", []),
            clause_status=state.get("clause_status", "miss"),
            suggestions=suggestions,
        )
        briefing = compose_briefing(state.get("patrol", {}), hazards, risk, suggestions)

        # 可选润色：失败不降级（FR-6.7）
        polished = maybe_polish(briefing.text, "briefing")
        briefing.text = polished
        briefing.char_count = len(polished.replace(" ", ""))

        snapshot = work_order.to_dict()
        snapshot["photo_paths"] = [
            photo.get("original_path", "") for photo in state.get("photos", [])
        ]
        snapshot["briefing_text"] = briefing.text

        return {
            "work_order_no": work_order_no,
            "suggestions": suggestions,
            "work_order": snapshot,
            "briefing": briefing.to_dict(),
            "degradations": [],
        }
    except Exception as exc:
        log_event("compose_failed", f"文案装配失败：{exc}", record_id=record_id)
        return {
            "degradations": [
                {
                    "step": "文案生成",
                    "reason": "文案生成失败，可单独重试",
                    "retryable": True,
                }
            ],
            "fatal": {},
        }