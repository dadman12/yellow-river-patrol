"""模型类别 → 五类隐患的显式映射（FR-3.1、AC-3.1-a）。

约束：输出类别集合必须封闭为五类；未命中映射的类别一律丢弃。
说明：demo 使用自定义五类权重时按 0～4 直接对应；
若换用 COCO 通用权重，则按英文类别关键字做语义归并。
"""

from __future__ import annotations

from typing import Dict, Optional

from app.core.constants import HazardCategory

# 自定义五类模型的类别序号映射（yolo11n 微调权重约定）
CLASS_ID_TO_CATEGORY: Dict[int, str] = {
    0: HazardCategory.TRASH.value,
    1: HazardCategory.BANK_DAMAGE.value,
    2: HazardCategory.OUTFALL.value,
    3: HazardCategory.ILLEGAL_STACK.value,
    4: HazardCategory.ILLEGAL_BUILD.value,
}

# 类别名直通映射（中文类别名或英文别名）
NAME_TO_CATEGORY: Dict[str, str] = {
    "河道漂浮垃圾": HazardCategory.TRASH.value,
    "漂浮垃圾": HazardCategory.TRASH.value,
    "trash": HazardCategory.TRASH.value,
    "garbage": HazardCategory.TRASH.value,
    "litter": HazardCategory.TRASH.value,
    "floating_waste": HazardCategory.TRASH.value,
    "堤岸破损": HazardCategory.BANK_DAMAGE.value,
    "岸坡破损": HazardCategory.BANK_DAMAGE.value,
    "bank_damage": HazardCategory.BANK_DAMAGE.value,
    "erosion": HazardCategory.BANK_DAMAGE.value,
    "排污口": HazardCategory.OUTFALL.value,
    "outfall": HazardCategory.OUTFALL.value,
    "drain": HazardCategory.OUTFALL.value,
    "pipe": HazardCategory.OUTFALL.value,
    "岸边违规堆物": HazardCategory.ILLEGAL_STACK.value,
    "违规堆物": HazardCategory.ILLEGAL_STACK.value,
    "illegal_stack": HazardCategory.ILLEGAL_STACK.value,
    "debris": HazardCategory.ILLEGAL_STACK.value,
    "河道违建": HazardCategory.ILLEGAL_BUILD.value,
    "违建": HazardCategory.ILLEGAL_BUILD.value,
    "illegal_build": HazardCategory.ILLEGAL_BUILD.value,
    "construction": HazardCategory.ILLEGAL_BUILD.value,
    "building": HazardCategory.ILLEGAL_BUILD.value,
}

# COCO 通用权重的关键字归并规则（按优先级从高到低匹配）
KEYWORD_RULES = [
    (("pipe", "outfall", "drain", "sewer"), HazardCategory.OUTFALL.value),
    (("trash", "garbage", "litter", "waste", "floating"), HazardCategory.TRASH.value),
    (("crack", "erosion", "damage", "collapse", "bank"), HazardCategory.BANK_DAMAGE.value),
    (("pile", "stack", "debris", "material", "rubbish"), HazardCategory.ILLEGAL_STACK.value),
    (("building", "construction", "structure", "shed", "house"), HazardCategory.ILLEGAL_BUILD.value),
]


def to_category(class_id: int, raw_name: str) -> Optional[str]:
    """把模型输出类别归一为五类之一；无法映射返回 None（调用方丢弃）。

    输入：类别序号、模型原始类别名
    输出：五类隐患中文名或 None
    """
    name = (raw_name or "").strip().lower()
    if name in NAME_TO_CATEGORY:
        return NAME_TO_CATEGORY[name]
    for keywords, category in KEYWORD_RULES:
        if any(keyword in name for keyword in keywords):
            return category
    # 序号直通只用于「没有类别名」的纯序号权重。
    # COCO 通用权重的 0～4 是 person/bicycle/car/motorcycle/airplane，
    # 若按序号硬映射会把人和车辆误判成五类隐患，必须丢弃。
    if not name and class_id in CLASS_ID_TO_CATEGORY:
        return CLASS_ID_TO_CATEGORY[class_id]
    return None


def is_valid_category(value: str) -> bool:
    """判断是否为合法五类隐患类别。"""
    return value in {c.value for c in HazardCategory}