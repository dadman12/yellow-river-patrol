"""精简简报与整改意见重写（FR-10.2、FR-10.5、AC-10.2-a/b）。

约束：
1. 精简结果 ≤120 字，必须保留时间、点位、风险等级三要素；
2. 重写按隐患逐条给出，每条含责任主体与时限口径，不虚构具体日期；
3. 不输出知识库之外的条款。
"""

from __future__ import annotations

import re
from typing import Any, Dict, List

from app.core.constants import HazardCategory, RiskLevel
from app.models.entities import Suggestion
from app.tools.llm.templates.suggestions import CATEGORY_TEMPLATE_HINT, suggestions_for
from app.tools.llm.validators import count_chars

SHORT_BRIEFING_LIMIT = 120


def _get(item: Any, key: str, default: Any = "") -> Any:
    if isinstance(item, dict):
        return item.get(key, default)
    return getattr(item, key, default)


def shorten_briefing(briefing_text: str, patrol: Dict[str, Any], risk: Any) -> str:
    """按固定规则精简简报：保留时间、点位、等级（不调用模型）。"""
    level = _get(risk, "effective_level", "") or _get(risk, "level", RiskLevel.NONE.value)
    time_text = str(patrol.get("patrol_time", ""))
    location = str(patrol.get("location", ""))

    # 抽取原文中的主要隐患类别与处置动作
    categories = [c.value for c in HazardCategory if c.value in (briefing_text or "")]
    action = ""
    match = re.search(r"建议([^。；]{2,40})", briefing_text or "")
    if match:
        action = match.group(1)

    parts = [f"{time_text}，{location}巡护"]
    if categories:
        parts.append(f"发现{'、'.join(categories)}等隐患")
    else:
        parts.append("未发现明显隐患")
    parts.append(f"判定为{level}风险")
    if action:
        parts.append(f"建议{action}")
    text = "，".join(parts) + "。"

    if count_chars(text) > SHORT_BRIEFING_LIMIT:
        text = text[:SHORT_BRIEFING_LIMIT]
    return text


def rewrite_suggestions(hazards: List[Any], level: str) -> str:
    """按隐患逐条重写整改意见（含责任主体与时限口径）。"""
    if level == RiskLevel.NONE.value or not hazards:
        return "本次巡护未发现明显隐患，建议继续保持日常巡查频次，做好巡护记录。"

    # 复用模板中的责任主体与时限口径（不虚构日期、不生成隐患数量以外的数字）
    suggestion_map: Dict[str, Suggestion] = {}
    for item in suggestions_for(level, [str(_get(h, "category", "")) for h in hazards]):
        suggestion_map.setdefault(item.category or "_base", item)

    lines: List[str] = []
    seen_categories = set()
    for index, hazard in enumerate(hazards, start=1):
        category = str(_get(hazard, "category", "") or "")
        if category in seen_categories:
            continue
        seen_categories.add(category)
        template = suggestion_map.get(category) or suggestion_map.get("_base")
        responsible = template.responsible if template else "属地河长办"
        deadline = template.deadline if template else "按要求时限"
        action = CATEGORY_TEMPLATE_HINT.get(category, "按要求组织整改并复查")
        lines.append(f"{index}. {category}：{action}；责任主体：{responsible}；时限：{deadline}。")

    if not lines:
        lines.append("1. 按要求组织整改；责任主体：属地河长办；时限：按要求时限。")
    return "\n".join(lines)

_LINE_PREFIX_PATTERN = re.compile(r"^\s*\d+\s*[.、]\s*")
_RESPONSIBLE_PATTERN = re.compile(r"责任主体\s*[：:]\s*([^；;。\n]+)")
_DEADLINE_PATTERN = re.compile(r"时限\s*[：:]\s*([^；;。\n]+)")


def parse_suggestions_text(text: str, level: str = "") -> List[Dict[str, str]]:
    """把纯文本整改意见还原为结构化列表（采纳追问版本时使用）。

    文本格式由 rewrite_suggestions 生成：
    "1. 类别：动作；责任主体：X；时限：Y。"
    解析不到字段的行原样保留为一条建议，保证不丢内容。
    """
    items: List[Dict[str, str]] = []
    for raw in (text or "").splitlines():
        line = _LINE_PREFIX_PATTERN.sub("", raw.strip()).strip()
        line = line.rstrip("。").strip()
        if not line:
            continue
        responsible = ""
        deadline = ""
        responsible_match = _RESPONSIBLE_PATTERN.search(line)
        if responsible_match:
            responsible = responsible_match.group(1).strip()
        deadline_match = _DEADLINE_PATTERN.search(line)
        if deadline_match:
            deadline = deadline_match.group(1).strip()
        main = re.split(r"[；;]?\s*责任主体\s*[：:]", line, maxsplit=1)[0].strip()
        category = ""
        action = main
        for separator in ("：", ":"):
            if separator in main:
                category, action = main.split(separator, 1)
                break
        items.append(
            {
                "text": action.strip() or main,
                "level": level,
                "category": category.strip(),
                "responsible": responsible,
                "deadline": deadline,
            }
        )
    return items