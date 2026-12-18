"""DeepSeek 追问问答通路（FR-10.1～FR-10.5 的模型增强）。

设计取舍：
1. 模型只负责"理解追问 + 生成候选文本"，绝不直接写库；
2. 采纳仍走 /chat/adopt，由网格员点击确认后才生成新版本并保留历史；
3. 未配置、超时、返回不合规时一律返回 None，由调用方回退关键词规则，不阻断主链；
4. 模型不得编造记录外的条款，引用只从已校验条款中匹配。
"""

from __future__ import annotations

import json
import re
from typing import Any, Dict, List, Optional

import httpx

from app.core.config import settings
from app.core.constants import ChatIntent
from app.core.logging import log_event

MAX_SUGGESTIONS = 12
MAX_ANSWER_CHARS = 800
MAX_BRIEFING_CHARS = 400

SYSTEM_PROMPT = (
    "你是宁夏黄河生态管护的巡护助手。只能基于给定的当前巡护记录回答，"
    "不得编造记录之外的事实、数字、法规条款或处置要求。"
    "必须只输出一个 JSON 对象，不要 Markdown 代码块，不要输出任何额外解释。"
)


def _get(item: Any, key: str, default: Any = "") -> Any:
    if isinstance(item, dict):
        return item.get(key, default)
    return getattr(item, key, default)


def _build_context(record: Dict[str, Any]) -> str:
    """把当前记录装配成模型可读的上下文（仅当前记录，不跨记录）。"""
    patrol = record.get("patrol") or {}
    risk = record.get("risk") or {}
    lines = [
        f"巡护点位：{patrol.get('location') or '未填写'}",
        f"巡护时间：{patrol.get('patrol_time') or '未填写'}",
        f"巡护人：{patrol.get('inspector') or '未填写'}",
        f"风险等级：{risk.get('effective_level') or risk.get('level') or '无'}",
    ]
    if patrol.get("remark"):
        lines.append(f"巡护备注：{patrol['remark']}")

    hazards = record.get("hazards") or []
    if hazards:
        lines.append("隐患清单：")
        for index, hazard in enumerate(hazards, start=1):
            category = str(_get(hazard, "category", "") or "未归类")
            confidence = _get(hazard, "confidence", None)
            extra = f"（置信度 {confidence}）" if confidence not in (None, "") else ""
            lines.append(f"  {index}. {category}{extra}")
    else:
        lines.append("隐患清单：未发现明显隐患")

    briefing_text = (record.get("briefing") or {}).get("text") or ""
    lines.append(f"当前上报简报：{briefing_text or '（尚未生成）'}")

    suggestions = record.get("suggestions") or []
    if suggestions:
        lines.append("当前整改建议：")
        for index, item in enumerate(suggestions, start=1):
            text = str(_get(item, "text", "") or "")
            responsible = str(_get(item, "responsible", "") or "")
            deadline = str(_get(item, "deadline", "") or "")
            tail = ""
            if responsible or deadline:
                tail = f"（责任主体：{responsible or '未填'}；时限：{deadline or '未填'}）"
            lines.append(f"  {index}. {text}{tail}")
    else:
        lines.append("当前整改建议：（尚未生成）")

    clauses = [item for item in (record.get("clauses") or []) if item.get("verified")]
    if clauses:
        lines.append("已校验的法规依据：")
        for clause in clauses[:5]:
            excerpt = str(clause.get("text") or "")[:120]
            lines.append(f"  - {clause.get('clause_no')}《{clause.get('law_name')}》：{excerpt}")
    return "\n".join(lines)


def _build_prompt(record: Dict[str, Any], question: str) -> str:
    return (
        f"当前巡护记录如下：\n{_build_context(record)}\n\n"
        f"网格员追问：{question}\n\n"
        "请判断追问意图并返回 JSON，字段固定为：\n"
        '{"answer": "给网格员看的中文回答", "target": null, "briefing_text": "", "suggestions": []}\n'
        "规则：\n"
        '1. 追问是修改、精简、改写、调整上报简报时，target 设为 "briefing"，'
        "briefing_text 给出修改后的完整简报，保留时间、点位、风险等级，80～200 字；\n"
        '2. 追问是修改、重写、补充、细化整改建议时，target 设为 "suggestions"，'
        "suggestions 给出覆盖全部隐患的完整数组，每项为 "
        '{"text": "整改动作", "responsible": "责任主体", "deadline": "完成时限"}；\n'
        "3. 其他一般性提问，target 设为 null，只在 answer 中回答；\n"
        "4. answer 用简洁的基层公文口吻，不超过 200 字。"
    )


def _call_llm(prompt: str) -> str:
    url = settings.llm.base_url.rstrip("/") + "/chat/completions"
    payload = {
        "model": settings.llm.model,
        "temperature": 0.2,
        "max_tokens": 1200,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": prompt},
        ],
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
    return str(content).strip()


def _extract_json(text: str) -> Optional[Dict[str, Any]]:
    """兼容 Markdown 代码块与前后夹杂解释的返回。"""
    cleaned = (text or "").strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```[a-zA-Z]*\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned).strip()
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start == -1 or end <= start:
        return None
    try:
        data = json.loads(cleaned[start : end + 1])
    except json.JSONDecodeError:
        return None
    return data if isinstance(data, dict) else None


def _normalize_suggestions(items: Any) -> List[Dict[str, str]]:
    if not isinstance(items, list):
        return []
    result: List[Dict[str, str]] = []
    for item in items[:MAX_SUGGESTIONS]:
        if isinstance(item, str):
            text = item.strip()
            if text:
                result.append({"text": text, "responsible": "", "deadline": ""})
            continue
        if not isinstance(item, dict):
            continue
        text = str(item.get("text") or "").strip()
        if not text:
            continue
        result.append(
            {
                "text": text,
                "responsible": str(item.get("responsible") or "").strip(),
                "deadline": str(item.get("deadline") or "").strip(),
            }
        )
    return result


def format_suggestions_text(items: List[Dict[str, str]]) -> str:
    """格式化为与 rewrite_suggestions 一致的行文本，供前端预览与采纳解析。"""
    lines: List[str] = []
    for index, item in enumerate(items, start=1):
        text = item["text"].replace("；", "，").replace(";", "，").strip()
        responsible = item.get("responsible") or "属地河长办"
        deadline = item.get("deadline") or "按要求时限"
        lines.append(f"{index}. {text}；责任主体：{responsible}；时限：{deadline}。")
    return "\n".join(lines)


def _match_clauses(answer: str, record: Dict[str, Any]) -> List[Dict[str, Any]]:
    """只把已校验且被回答提及的条款作为引用，避免模型编造。"""
    refs: List[Dict[str, Any]] = []
    for clause in record.get("clauses") or []:
        clause_no = str(clause.get("clause_no") or "")
        if clause_no and clause.get("verified") and clause_no in answer:
            refs.append({"clause_no": clause_no, "verified": True})
    return refs


def _plain_answer(raw: str) -> str:
    """模型没有按 JSON 返回时的兜底：去掉代码围栏，尽量提取可读文本。"""
    text = (raw or "").strip()
    if not text:
        return ""
    if text.startswith("```"):
        text = re.sub(r"^```[a-zA-Z]*\s*", "", text)
        text = re.sub(r"\s*```$", "", text).strip()
    # 看起来像半截 JSON 时，尽量抠出 answer 字段，避免把大括号原文丢给用户
    match = re.search(r'"answer"\s*:\s*"(.+?)"\s*[,}]', text, re.S)
    if match:
        try:
            return json.loads(f'"{match.group(1)}"').strip()[:MAX_ANSWER_CHARS]
        except json.JSONDecodeError:
            pass
    return text[:MAX_ANSWER_CHARS]


def answer_question(record: Dict[str, Any], question: str) -> Optional[Dict[str, Any]]:
    """调用 DeepSeek 回答追问；不可用时返回 None。"""
    if (
        not settings.llm.enabled
        or not settings.llm.base_url
        or not settings.llm.api_key
        or not settings.llm.model
    ):
        return None

    try:
        raw = _call_llm(_build_prompt(record, question))
        data = _extract_json(raw)
        if not data:
            # 兼容不支持严格 JSON 的模型：只要能返回文字就按普通回答展示
            text = _plain_answer(raw)
            if not text:
                log_event("chat_llm_empty", "模型返回空内容，回退规则问答")
                return None
            log_event("chat_llm_plain", "模型未按 JSON 返回，按普通回答展示")
            return {
                "intent": ChatIntent.SMART_QA.value,
                "answer_text": text,
                "adoptable_target": None,
                "adoptable_text": None,
                "clause_refs": _match_clauses(text, record),
                "source_note": "回答由 DeepSeek 基于当前巡护记录生成。",
            }

        answer = str(data.get("answer") or "").strip()[:MAX_ANSWER_CHARS]
        target = str(data.get("target") or "").strip()
        if target not in ("briefing", "suggestions"):
            target = ""
            briefing_text = ""
            suggestions: List[Dict[str, str]] = []
        elif target == "briefing":
            briefing_text = str(data.get("briefing_text") or "").strip()[:MAX_BRIEFING_CHARS]
            suggestions = []
            if not briefing_text:
                # 没给正文就退化成普通回答，不整体作废
                target = ""
        else:
            suggestions = _normalize_suggestions(data.get("suggestions"))
            briefing_text = ""
            if not suggestions:
                target = ""

        if target == "briefing":
            adoptable_text: Optional[str] = briefing_text
            intent = ChatIntent.SHORTEN_BRIEFING.value
        elif target == "suggestions":
            adoptable_text = format_suggestions_text(suggestions)
            intent = ChatIntent.REWRITE_SUGGESTIONS.value
        else:
            adoptable_text = None
            intent = ChatIntent.SMART_QA.value

        if not answer:
            answer = adoptable_text or _plain_answer(raw)
        if not answer:
            log_event("chat_llm_empty", "模型未给出可用回答，回退规则问答")
            return None

        return {
            "intent": intent,
            "answer_text": answer,
            "adoptable_target": target or None,
            "adoptable_text": adoptable_text,
            "clause_refs": _match_clauses(answer, record),
            "source_note": (
                "回答由 DeepSeek 基于当前巡护记录生成；点击「采纳该版本」后才会写入新版本。"
            ),
        }
    except Exception as exc:  # 任何异常都不阻断主链
        log_event("chat_llm_fallback", f"模型问答失败，回退规则问答：{exc}")
        return None