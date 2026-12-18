"""整改建议模板库（FR-6.4、DC-5-3、AC-6.4-a、AC-6.4-b）。

双维度：风险等级 × 隐患类别。
硬性要求：
- 高风险必须包含"立即上报属地河长办"与"限期整改"两条；
- 低风险不得出现"移交执法/立案/处罚"等升级措辞；
- 等级"无"返回空列表。
"""

from __future__ import annotations

from typing import Dict, List

from app.core.constants import HazardCategory, RiskLevel
from app.models.entities import Suggestion


def _sug(text: str, level: str, category: str, responsible: str, deadline: str) -> Suggestion:
    return Suggestion(
        text=text,
        level=level,
        category=category,
        responsible=responsible,
        deadline=deadline,
    )


def suggestions_for(level: str, categories: List[str]) -> List[Suggestion]:
    """按等级与类别生成整改建议（顺序稳定，便于 Word/页面展示）。"""
    if level == RiskLevel.NONE.value:
        return []

    unique_categories = [c for c in dict.fromkeys(categories) if c]
    result: List[Suggestion] = []

    if level == RiskLevel.HIGH.value:
        result.append(
            _sug(
                "立即上报属地河长办，同步乡镇生态管护站",
                level,
                "",
                "属地河长办",
                "当日内",
            )
        )
        result.append(
            _sug(
                "限期整改，整改完成后由乡镇组织复查销号",
                level,
                "",
                "乡镇生态管护站",
                "3 个工作日内",
            )
        )
        for category in unique_categories:
            if category == HazardCategory.OUTFALL.value:
                result.append(
                    _sug(
                        "对排污口开展溯源排查并取样留证，必要时封堵非法排污口",
                        level,
                        category,
                        "生态环境主管部门",
                        "2 个工作日内",
                    )
                )
            elif category == HazardCategory.BANK_DAMAGE.value:
                result.append(
                    _sug(
                        "在破损堤岸设置警示标志并采取临时防护，防止人员靠近",
                        level,
                        category,
                        "水行政主管部门",
                        "立即",
                    )
                )
    elif level == RiskLevel.MID.value:
        result.append(
            _sug(
                "上报乡镇生态管护站，纳入问题清单跟踪整改",
                level,
                "",
                "乡镇生态管护站",
                "5 个工作日内",
            )
        )
        result.append(
            _sug(
                "组织现场清理或加固，整改后拍照留证并复查",
                level,
                "",
                "属地河长办",
                "5 个工作日内",
            )
        )
        for category in unique_categories:
            if category == HazardCategory.TRASH.value:
                result.append(
                    _sug(
                        "组织河道保洁力量集中清理漂浮垃圾，并排查上游垃圾来源",
                        level,
                        category,
                        "乡镇生态管护站",
                        "3 个工作日内",
                    )
                )
            elif category == HazardCategory.ILLEGAL_BUILD.value:
                result.append(
                    _sug(
                        "核实搭建审批手续，未经批准的依法依规处置",
                        level,
                        category,
                        "水行政主管部门",
                        "10 个工作日内",
                    )
                )
            elif category == HazardCategory.ILLEGAL_STACK.value:
                result.append(
                    _sug(
                        "现场劝阻并责令限期清理堆物，恢复岸线原貌",
                        level,
                        category,
                        "乡镇生态管护站",
                        "5 个工作日内",
                    )
                )
    else:  # 低风险
        result.append(
            _sug(
                "现场提醒并劝导清理，做好巡护记录",
                level,
                "",
                "巡护网格员",
                "当日",
            )
        )
        if HazardCategory.TRASH.value in unique_categories:
            result.append(
                _sug(
                    "结合日常河道保洁清理零散漂浮物，下次巡护复查",
                    level,
                    HazardCategory.TRASH.value,
                    "乡镇生态管护站",
                    "下次巡护",
                )
            )
        if HazardCategory.ILLEGAL_STACK.value in unique_categories:
            result.append(
                _sug(
                    "劝导物主自行清理岸边堆物，避免扩大堆放",
                    level,
                    HazardCategory.ILLEGAL_STACK.value,
                    "巡护网格员",
                    "当日",
                )
            )

    # 去重（同文案仅保留一条）
    seen = set()
    deduped: List[Suggestion] = []
    for item in result:
        if item.text not in seen:
            seen.add(item.text)
            deduped.append(item)
    return deduped


# 类别 -> 建议模板摘要（供追问"重写整改意见"复用）
CATEGORY_TEMPLATE_HINT: Dict[str, str] = {
    HazardCategory.TRASH.value: "清理水面漂浮物并排查上游来源",
    HazardCategory.BANK_DAMAGE.value: "设置警示、临时防护并安排修复",
    HazardCategory.OUTFALL.value: "溯源排查、取样留证、依法封堵",
    HazardCategory.ILLEGAL_STACK.value: "现场劝阻、限期清理、恢复岸线",
    HazardCategory.ILLEGAL_BUILD.value: "核验审批手续、依法依规处置",
}