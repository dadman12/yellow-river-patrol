"""步骤 4：风险分级节点（FR-5.1～FR-5.6、DC-3-6）。

只读取正式隐患；空清单强制"无"；
任何文案生成都不在本节点发生（职责单一，避免分级被措辞影响）。
"""

from __future__ import annotations

from typing import Any, Dict

from app.graph.state import PatrolState
from app.tools.risk.engine import consistency_check, grade


def run(state: PatrolState) -> Dict[str, Any]:
    """执行就高定级并返回判定对象。"""
    hazards = [h for h in state.get("hazards", []) if h.get("hazard_status") == "正式隐患"]
    decision = grade(hazards)
    # 一致性校验："无" ⇔ 空清单
    corrected = consistency_check(decision.level, hazards)
    if corrected != decision.level:
        decision.level = corrected
        decision.system_level = corrected
        decision.effective_level = corrected
    return {"risk": decision.to_dict()}