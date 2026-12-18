"""风险分级规则引擎（FR-5.1～FR-5.6、DC-3-6）。

输入：正式隐患清单（疑似不参与）
输出：RiskDecision（等级、触发规则文本、判定时间、来源、是否需复核）

关键规则：
1. 同类别跨照片合计：数量求和、面积占比求和并截断至 1.0；
2. 存在型规则（排污口/违建）不累计；
3. 就高定级，保留全部触发项；
4. 空清单强制"无"；有隐患但无规则触发时保守定"中"并 needs_review。
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, Iterable, List, Tuple

from app.core.config import settings
from app.core.constants import HazardCategory, RiskLevel, higher_risk
from app.models.entities import RiskDecision


def _value(item: Any, key: str, default: Any = None) -> Any:
    """兼容 dataclass 与 dict 两种隐患条目形态。"""
    if isinstance(item, dict):
        return item.get(key, default)
    return getattr(item, key, default)


def _collect(hazards: Iterable[Any]) -> Dict[str, Dict[str, float]]:
    """按类别汇聚数量与面积：同类别跨照片合计。"""
    stats: Dict[str, Dict[str, float]] = {}
    for hazard in hazards:
        category = str(_value(hazard, "category", "") or "")
        if not category:
            continue
        entry = stats.setdefault(category, {"count": 0.0, "area": 0.0, "confidence": 0.0})
        entry["count"] += float(_value(hazard, "target_count", 1) or 1)
        entry["area"] += float(_value(hazard, "area_ratio", 0.0) or 0.0)
        entry["confidence"] = max(entry["confidence"], float(_value(hazard, "confidence", 0.0) or 0.0))
    for entry in stats.values():
        entry["area"] = min(entry["area"], 1.0)
    return stats


def grade(hazards: List[Any]) -> RiskDecision:
    """执行分级并返回判定对象。"""
    hazards = [h for h in hazards if str(_value(h, "hazard_status", "正式隐患")) == "正式隐患"]
    decided_at = datetime.now().strftime("%Y-%m-%d %H:%M")

    if not hazards:
        return RiskDecision(
            level=RiskLevel.NONE.value,
            rule_text="触发规则：R-N 本次巡护未发现明显隐患",
            decided_at=decided_at,
            needs_review=False,
        )

    stats = _collect(hazards)
    triggered: List[Tuple[str, str]] = []
    needs_review = False

    trash = stats.get(HazardCategory.TRASH.value)
    bank = stats.get(HazardCategory.BANK_DAMAGE.value)
    outfall = stats.get(HazardCategory.OUTFALL.value)
    build = stats.get(HazardCategory.ILLEGAL_BUILD.value)
    stack = stats.get(HazardCategory.ILLEGAL_STACK.value)

    # ---- 高风险 ----
    if outfall:
        triggered.append(("R-H1", f"识别到排污口（最高置信度 {outfall['confidence']:.2f}）"))
    if bank and bank["area"] >= settings.risk.area_ratio_high:
        triggered.append(
            (
                "R-H2",
                f"堤岸破损面积占比 {bank['area']:.2f}，达到大面积破损阈值 {settings.risk.area_ratio_high:.2f}",
            )
        )

    # ---- 中风险 ----
    if trash and trash["count"] >= settings.risk.trash_count_mid:
        triggered.append(
            ("R-M1", f"河道漂浮垃圾 {int(trash['count'])} 处，达到大量阈值 {settings.risk.trash_count_mid} 处")
        )
    if trash and trash["area"] >= settings.risk.area_ratio_mid:
        triggered.append(
            ("R-M2", f"漂浮垃圾面积占比 {trash['area']:.2f}，达到阈值 {settings.risk.area_ratio_mid:.2f}")
        )
    if build:
        triggered.append(("R-M3", f"识别到河道违建（最高置信度 {build['confidence']:.2f}）"))
    if stack and stack["count"] > 1:
        triggered.append(("R-M3", f"识别到岸边违规堆物 {int(stack['count'])} 处（置信度 {stack['confidence']:.2f}）"))
    if bank and bank["area"] < settings.risk.area_ratio_high:
        triggered.append(("R-M4", f"堤岸存在破损，面积占比 {bank['area']:.2f}，需现场复核"))

    # ---- 低风险 ----
    if trash and trash["count"] < settings.risk.trash_count_mid and trash["area"] < settings.risk.area_ratio_mid:
        triggered.append(("R-L1", f"河道漂浮垃圾 {int(trash['count'])} 处，属少量零散"))
    if stack and stack["count"] <= 1:
        triggered.append(("R-L2", "岸边违规堆物规模较小，属少量"))

    if not triggered:
        # 有隐患但无规则命中（如缺少数量/面积依据）：保守定中并提示复核
        needs_review = True
        level = RiskLevel.MID.value
        rule_text = "触发规则：R-F 隐患依据不足，保守判定为中风险，请人工复核"
    else:
        level = higher_risk(*[rule_level for rule_level, _ in _resolve(triggered)])
        notes = [note for _, note in _resolve(triggered)]
        rule_text = "触发规则：" + "；".join(notes)

    return RiskDecision(
        level=level,
        rule_text=rule_text,
        decided_at=decided_at,
        needs_review=needs_review,
    )


def _resolve(triggered: List[Tuple[str, str]]) -> List[Tuple[str, str]]:
    """把规则编号解析为等级与说明（triggered 结构：[(code, note)]）。"""
    from app.tools.risk.rules import RULES

    level_map = {rule["code"]: rule["level"] for rule in RULES}
    return [(level_map.get(code, RiskLevel.MID.value), note) for code, note in triggered]


def consistency_check(level: str, hazards: List[Any]) -> str:
    """一致性校验："无" ⇔ 空清单（DC-3-6）；矛盾时按清单重算。"""
    confirmed = [h for h in hazards if str(_value(h, "hazard_status", "正式隐患")) == "正式隐患"]
    if level == RiskLevel.NONE.value and confirmed:
        return grade(confirmed).level
    if level != RiskLevel.NONE.value and not confirmed:
        return RiskLevel.NONE.value
    return level