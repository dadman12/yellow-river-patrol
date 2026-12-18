"""处置规程表与处置流程生成（FR-10.7、FR-10.5、AC-10.2-c）。

设计：五类隐患各一份本地化处置规程（3～6 步）；
优先按当前隐患类别检索条款并附引用，未命中则用规程表并明确标注"通用建议"。
引用条款必须通过原文校验器后才输出（SC-3）。
"""

from __future__ import annotations

from typing import Any, Dict, List, Tuple

from app.core.constants import HazardCategory
from app.tools.knowledge.verifier import verify_clause

PROCEDURES: Dict[str, Dict[str, Any]] = {
    HazardCategory.TRASH.value: {
        "steps": [
            "拍照留证并记录漂浮物聚集位置与大致范围",
            "现场能清理的零散漂浮物随手清理",
            "超出清理能力的，当日上报乡镇生态管护站",
            "由乡镇组织河道保洁力量集中清理",
            "清理完成后三日内复查，确认无反弹",
        ],
        "keywords": ["河道漂浮垃圾", "河道保洁"],
    },
    HazardCategory.BANK_DAMAGE.value: {
        "steps": [
            "立即在破损区域设置警示标志，劝阻人员靠近",
            "拍摄破损全貌与近景，标注具体桩号或参照物",
            "当日上报乡镇生态管护站并抄告水行政主管部门",
            "由专业单位评估岸坡稳定性并采取临时防护",
            "修复完成后组织验收并归档留痕",
        ],
        "keywords": ["堤岸破损", "护坡"],
    },
    HazardCategory.OUTFALL.value: {
        "steps": [
            "记录排污口位置、管径与排放水体颜色气味",
            "拍照留证，必要时在确保安全前提下取样",
            "立即上报属地河长办与生态环境主管部门",
            "配合开展溯源排查，查清排污来源",
            "依法封堵非法排污口并跟踪水质变化",
        ],
        "keywords": ["排污口", "污水"],
    },
    HazardCategory.ILLEGAL_STACK.value: {
        "steps": [
            "现场劝阻并告知岸线保护要求",
            "拍照留证，记录堆物类别与大致体量",
            "当日上报乡镇生态管护站",
            "配合乡镇与河长办组织清理",
            "清理后复查岸线恢复情况",
        ],
        "keywords": ["违规堆物", "堆放"],
    },
    HazardCategory.ILLEGAL_BUILD.value: {
        "steps": [
            "拍照留证并核实搭建位置是否位于河道管理范围",
            "询问搭建时间、用途与审批情况",
            "当日上报乡镇生态管护站与水行政主管部门",
            "配合核查审批手续，依法依规处置",
            "处置后复查并记录整改结果",
        ],
        "keywords": ["违建", "搭建"],
    },
}


def build_procedure(categories: List[str], clauses: List[Any]) -> Dict[str, Any]:
    """生成处置流程文本与条款引用。

    输入：当前记录的隐患类别、已命中的法规依据
    输出：{answer_text, clause_refs, source_note}
    """
    category = next((c for c in categories if c in PROCEDURES), "")
    procedure = PROCEDURES.get(category)

    if not procedure:
        steps = [
            "拍照留证并记录隐患位置",
            "当日上报乡镇生态管护站",
            "配合属地河长办组织处置",
            "处置完成后复查并归档",
        ]
        source_note = "未找到对应条款，以下为通用处置建议"
    else:
        steps = procedure["steps"]
        source_note = "依据知识库条款与本地处置规程生成"

    answer_text = "；".join(f"{index}. {step}" for index, step in enumerate(steps, start=1)) + "。"

    clause_refs: List[Dict[str, Any]] = []
    for clause in clauses:
        clause_no = str(getattr(clause, "clause_no", "") or (clause.get("clause_no") if isinstance(clause, dict) else ""))
        text = str(getattr(clause, "text", "") or (clause.get("text") if isinstance(clause, dict) else ""))
        if clause_no and text and verify_clause(clause_no, text):
            clause_refs.append({"clause_no": clause_no, "verified": True})

    if not clause_refs:
        source_note = "未找到对应条款，以下为通用处置建议"

    return {
        "answer_text": answer_text,
        "clause_refs": clause_refs,
        "source_note": source_note,
    }