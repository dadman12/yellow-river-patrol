"""工单与简报装配（FR-6.1～FR-6.7、DC-5-2、DC-6）。

分工：
- 八要素由系统确定性装配，保证任何情况下都不留空白；
- 简报走槽位模板，受字数与文风校验；
- LLM 润色为可选通路，异常/超时/不合规一律回退模板（视为成功）。
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional

from app.core.config import settings
from app.core.constants import ClauseStatus, HazardCategory, RiskLevel
from app.core.logging import log_event
from app.models.entities import Briefing, HazardItem, RiskDecision, WorkOrder
from app.tools.llm.templates import work_order as tpl
from app.tools.llm.templates.suggestions import suggestions_for
from app.tools.llm.validators import (
    check_style,
    compress_briefing,
    count_chars,
    expand_briefing,
    validate_briefing,
)


def compose_suggestions(level: str, hazards: List[Any]) -> List[Dict[str, Any]]:
    """生成整改建议（按等级 × 类别）。"""
    categories = [str(_get(h, "category", "")) for h in hazards]
    return [item.to_dict() for item in suggestions_for(level, categories)]


def _get(item: Any, key: str, default: Any = "") -> Any:
    if isinstance(item, dict):
        return item.get(key, default)
    return getattr(item, key, default)


def compose_work_order(
    work_order_no: str,
    patrol: Dict[str, Any],
    hazards: List[Any],
    risk: RiskDecision,
    clauses: List[Any],
    clause_status: str,
    suggestions: List[Dict[str, Any]],
) -> WorkOrder:
    """装配八要素工单快照（DC-5-2）。"""
    clause_dicts = [
        {
            "clause_no": _get(c, "clause_no"),
            "law_name": _get(c, "law_name"),
            "text": _get(c, "text"),
            "match_note": _get(c, "match_note"),
        }
        for c in clauses
    ]
    if clause_status == ClauseStatus.DEGRADED.value and not clause_dicts:
        clause_dicts = [
            {
                "clause_no": "—",
                "law_name": "宁夏黄河保护条例（节选）",
                "text": tpl.CLAUSE_DEGRADED_TEXT,
                "match_note": "检索异常",
            }
        ]
    elif not clause_dicts:
        clause_dicts = [
            {
                "clause_no": "—",
                "law_name": "宁夏黄河保护条例（节选）",
                "text": tpl.CLAUSE_MISS_TEXT,
                "match_note": "未匹配",
            }
        ]

    hazard_dicts = [
        {
            "category": _get(h, "category"),
            "photo_seq": _get(h, "photo_seq", 1),
            "confidence": round(float(_get(h, "confidence", 0)), 2),
            "position_desc": _get(h, "position_desc") or "画面范围内",
            "target_count": int(_get(h, "target_count", 1) or 1),
            "hazard_status": _get(h, "hazard_status", "正式隐患"),
        }
        for h in hazards
    ]
    if not hazard_dicts:
        hazard_dicts = [
            {
                "category": "无",
                "photo_seq": 0,
                "confidence": 0,
                "position_desc": tpl.NO_HAZARD_TEXT,
                "target_count": 0,
                "hazard_status": "正式隐患",
            }
        ]

    risk_dict = risk.to_dict() if hasattr(risk, "to_dict") else dict(risk)
    order = WorkOrder(
        work_order_no=work_order_no,
        record_id=patrol.get("record_id", ""),
        inspector=patrol.get("inspector", ""),
        location=patrol.get("location", ""),
        patrol_time=patrol.get("patrol_time", ""),
        hazards=hazard_dicts,
        risk_level=risk_dict.get("effective_level") or risk_dict.get("level", RiskLevel.NONE.value),
        rule_text=risk_dict.get("rule_text", ""),
        clauses=clause_dicts,
        clause_status=clause_status,
        suggestions=suggestions,
        generated_at=datetime.now().strftime("%Y-%m-%d %H:%M"),
        current_version=1,
    )
    return order


def compose_briefing(
    patrol: Dict[str, Any],
    hazards: List[Any],
    risk: RiskDecision,
    suggestions: List[Dict[str, Any]],
) -> Briefing:
    """生成 80～200 字的上报简报（FR-6.5）。"""
    risk_dict = risk.to_dict() if hasattr(risk, "to_dict") else dict(risk)
    level = risk_dict.get("effective_level") or risk_dict.get("level", RiskLevel.NONE.value)

    time_text = _format_time(str(patrol.get("patrol_time", "")))
    inspector = patrol.get("inspector", "巡护人员")
    location = patrol.get("location", "责任河段")

    if hazards:
        categories = list(dict.fromkeys(str(_get(h, "category", "")) for h in hazards))
        hazard_text = "、".join(categories)
        count = len(hazards)
        main_suggestion = suggestions[0]["text"] if suggestions else "按要求组织整改"
        body = (
            f"{time_text}，{inspector}在{location}开展日常巡护，"
            f"发现{hazard_text}等隐患{count}项，经系统判定为{level}风险。"
            f"依据相关法规要求，建议{main_suggestion}。"
        )
        if level == RiskLevel.HIGH.value:
            body += f"{tpl.HIGH_RISK_ACTION}。"
    else:
        body = (
            f"{time_text}，{inspector}在{location}开展日常巡护，"
            f"未发现明显隐患，河岸整体情况平稳。请继续保持日常巡查频次。"
        )

    body = tpl.BRIEFING_OPENING + body
    body = compress_briefing(body)
    body = expand_briefing(body)

    passed, reason = validate_briefing(body)
    if not passed:
        log_event("briefing_adjusted", f"简报未通过字数校验：{reason}")
    return Briefing(text=body, char_count=count_chars(body), version=1)


def _format_time(text: str) -> str:
    """把 YYYY-MM-DD HH:MM 转为"2026年11月20日9时41分"公文体表达。"""
    try:
        value = datetime.strptime(text, "%Y-%m-%d %H:%M")
        return f"{value.year}年{value.month}月{value.day}日{value.hour}时{value.minute:02d}分"
    except ValueError:
        return text or datetime.now().strftime("%Y年%m月%d日%H时%M分")


def maybe_polish(text: str, kind: str) -> str:
    """可选润色通路：调用 OpenAI 兼容文本模型（DeepSeek 等）。

    未配置、超时、返回不合格时一律原样返回，不阻断主链。
    DeepSeek 官方 API 只支持文本，不能用于图片识别。
    """
    if (
        not settings.llm.enabled
        or not settings.llm.base_url
        or not settings.llm.api_key
        or not settings.llm.model
    ):
        return text

    try:
        import httpx

        kind_label = {
            "work_order": "巡护工单",
            "briefing": "巡护简报",
            "suggestion": "整改建议",
        }.get(kind, "公文文本")

        prompt = (
            "你是宁夏黄河生态管护公文写作助手。"
            "请在不改变事实、数字、法规条款和处置要求的前提下，"
            f"把下面的{kind_label}润色为简洁、正式、条理清晰的基层公文表达。"
            "只输出润色后的正文，不要解释，不要添加标题。\n\n"
            f"原文：\n{text}"
        )

        url = settings.llm.base_url.rstrip("/") + "/chat/completions"
        payload = {
            "model": settings.llm.model,
            "temperature": 0.3,
            "max_tokens": 900,
            "messages": [{"role": "user", "content": prompt}],
        }

        with httpx.Client(timeout=settings.llm.timeout_s) as client:
            response = client.post(
                url,
                headers={
                    "Authorization": f"Bearer {settings.llm.api_key}",
                    "Content-Type": "application/json",
                },
                json=payload,
            )
            response.raise_for_status()
            data = response.json()

        content = data["choices"][0]["message"]["content"]
        if isinstance(content, list):
            content = "".join(
                item.get("text", "") for item in content if isinstance(item, dict)
            )
        polished = str(content).strip()

        if not polished or len(polished) > max(len(text) * 2, 240):
            return text

        passed, _ = check_style(polished)
        return polished if passed else text
    except Exception as exc:
        log_event("polish_fallback", f"润色失败，回退模板：{exc}", kind=kind)
        return text