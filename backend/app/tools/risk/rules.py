"""风险分级规则表（FR-5.1～FR-5.6）。

声明式规则，便于评审与后续调整：
每条规则包含编号、判定条件说明、目标等级与触发文案模板。
引擎按"就高定级"汇总全部触发项，并保留触发说明（FR-5.6）。
"""

from __future__ import annotations

from app.core.constants import HazardCategory, RiskLevel

RULES = [
    {
        "code": "R-H1",
        "name": "排污口直排",
        "level": RiskLevel.HIGH.value,
        "note": "识别到排污口（最高置信度 {confidence:.2f}）",
    },
    {
        "code": "R-H2",
        "name": "堤岸大面积破损",
        "level": RiskLevel.HIGH.value,
        "note": "堤岸破损面积占比 {area:.2f}，达到大面积破损阈值 {threshold:.2f}",
    },
    {
        "code": "R-M1",
        "name": "大量漂浮垃圾",
        "level": RiskLevel.MID.value,
        "note": "河道漂浮垃圾 {count} 处，达到大量阈值 {threshold} 处",
    },
    {
        "code": "R-M2",
        "name": "漂浮垃圾面积较大",
        "level": RiskLevel.MID.value,
        "note": "漂浮垃圾面积占比 {area:.2f}，达到阈值 {threshold:.2f}",
    },
    {
        "code": "R-M3",
        "name": "河道周边违规搭建/堆物",
        "level": RiskLevel.MID.value,
        "note": "识别到{category}（置信度 {confidence:.2f}）",
    },
    {
        "code": "R-M4",
        "name": "堤岸破损（非大面积）",
        "level": RiskLevel.MID.value,
        "note": "堤岸存在破损，面积占比 {area:.2f}，需现场复核",
    },
    {
        "code": "R-L1",
        "name": "少量零散漂浮垃圾",
        "level": RiskLevel.LOW.value,
        "note": "河道漂浮垃圾 {count} 处，属少量零散",
    },
    {
        "code": "R-L2",
        "name": "少量岸边违规堆物",
        "level": RiskLevel.LOW.value,
        "note": "岸边违规堆物 {count} 处，规模较小",
    },
    {
        "code": "R-F",
        "name": "依据不足保守定级",
        "level": RiskLevel.MID.value,
        "note": "隐患依据不足，保守判定为中风险，请人工复核",
    },
    {
        "code": "R-N",
        "name": "未发现明显隐患",
        "level": RiskLevel.NONE.value,
        "note": "本次巡护未发现明显隐患",
    },
]

# 类别 -> 规则映射（便于评审追溯）
CATEGORY_RULE_HINTS = {
    HazardCategory.OUTFALL.value: ["R-H1"],
    HazardCategory.BANK_DAMAGE.value: ["R-H2", "R-M4"],
    HazardCategory.TRASH.value: ["R-M1", "R-M2", "R-L1"],
    HazardCategory.ILLEGAL_BUILD.value: ["R-M3"],
    HazardCategory.ILLEGAL_STACK.value: ["R-M3", "R-L2"],
}