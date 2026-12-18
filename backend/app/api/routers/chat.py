"""追问与采纳接口（FR-10.1～FR-10.7）。

上下文仅装配当前记录；重写结果进入待采纳态，不直接改工单；
条款引用必须通过原文校验后才返回。
"""

from __future__ import annotations

import asyncio
import json

from fastapi import APIRouter, Request

from app.api.deps import current_operator
from app.api.schemas.chat import AdoptRequest, ChatRequest
from app.api.schemas.common import ok
from app.core.constants import ChatIntent, RiskLevel
from app.core.errors import BizError
from app.tools.llm.chat_llm import answer_question
from app.tools.llm.intent import classify_intent
from app.tools.llm.procedures import build_procedure
from app.tools.llm.rewrite import parse_suggestions_text, rewrite_suggestions, shorten_briefing
from app.tools.llm.validators import count_chars
from app.tools.store import repository

router = APIRouter(prefix="/patrols", tags=["chat"])


@router.post("/{record_id}/chat")
async def chat(record_id: str, body: ChatRequest, request: Request) -> dict:
    """基于当前记录回答追问（FR-10.1～FR-10.5、FR-10.7）。"""
    question = (body.question or "").strip()
    if not question:
        raise BizError("VALIDATION_ERROR", "请输入追问内容")
    if len(question) > 200:
        raise BizError("VALIDATION_ERROR", "追问内容不得超过 200 个字符")

    record = repository.get_record(record_id)
    if not record.get("work_order"):
        raise BizError("RECORD_NOT_READY")

    risk = record.get("risk") or {}
    level = risk.get("effective_level") or risk.get("level") or RiskLevel.NONE.value
    briefing_text = (record.get("briefing") or {}).get("text", "")

    adoptable_target = None
    adoptable_text = None
    answer_text = ""
    clause_refs = []
    source_note = ""
    message = "已生成回答"

    # 优先走 DeepSeek：同步 httpx 调用放线程池，避免阻塞事件循环
    llm_result = await asyncio.to_thread(answer_question, record, question)
    if llm_result:
        intent = llm_result["intent"]
        answer_text = llm_result["answer_text"]
        adoptable_target = llm_result["adoptable_target"]
        adoptable_text = llm_result["adoptable_text"]
        clause_refs = llm_result["clause_refs"]
        source_note = llm_result["source_note"]
    else:
        # 模型不可用（未配置/超时/返回不合规）时回退确定性规则
        intent = classify_intent(question)
        if intent == ChatIntent.SHORTEN_BRIEFING.value:
            answer_text = shorten_briefing(briefing_text, record["patrol"], risk)
            adoptable_target, adoptable_text = "briefing", answer_text
            message = "已生成精简版简报"
        elif intent == ChatIntent.REWRITE_SUGGESTIONS.value:
            answer_text = rewrite_suggestions(record.get("hazards", []), level)
            adoptable_target, adoptable_text = "suggestions", answer_text
            message = "已重写整改意见，可确认后采纳"
        elif intent == ChatIntent.PROCEDURE.value:
            categories = list(
                dict.fromkeys(
                    h.get("category") for h in record.get("hazards", []) if h.get("category")
                )
            )
            procedure = build_procedure(categories, record.get("clauses", []))
            answer_text = procedure["answer_text"]
            clause_refs = procedure["clause_refs"]
            source_note = procedure["source_note"]
            message = "已生成处置流程"
        else:
            message = "您是想精简简报、重写整改意见，还是查询处置流程？"

    message_id = repository.save_chat_message(
        record_id,
        question,
        intent,
        answer_text,
        adoptable_target=adoptable_target,
        adoptable_text=adoptable_text,
    )

    payload = {
        "message_id": message_id,
        "intent": intent,
        "answer_text": answer_text,
        "char_count": count_chars(
            adoptable_text if adoptable_target == "briefing" and adoptable_text else answer_text
        ),
        "adoptable": (
            {"target": adoptable_target, "preview": adoptable_text, "text": adoptable_text}
            if adoptable_target
            else None
        ),
        "clause_refs": clause_refs,
        "source_note": source_note,
    }
    code = "INTENT_UNCLEAR" if intent == ChatIntent.CLARIFY.value else "OK"
    return ok(payload, message, code=code)


@router.post("/{record_id}/chat/adopt")
async def adopt(record_id: str, body: AdoptRequest, request: Request) -> dict:
    """采纳待重写文本并生成新版本（FR-10.4）。"""
    message_row = repository.get_chat_message(record_id, body.message_id)
    if not message_row:
        raise BizError("VALIDATION_ERROR", "未找到可采纳的消息")
    if not message_row.get("adoptable_target") or int(message_row.get("adopted") or 0) == 1:
        raise BizError("VALIDATION_ERROR", "该消息不可采纳或已采纳")
    if body.target and body.target != message_row["adoptable_target"]:
        raise BizError("VALIDATION_ERROR", "采纳目标与消息内容不一致")

    target = message_row["adoptable_target"]
    content = message_row["adoptable_text"] or ""
    if target == "suggestions":
        # 追问给出的是纯文本，入库前还原成结构化列表，避免读取端按 JSON 解析失败
        row = repository.get_record_row(record_id) or {}
        content = json.dumps(
            parse_suggestions_text(content, str(row.get("risk_level") or "")),
            ensure_ascii=False,
        )
    version = repository.append_version(
        record_id,
        target,
        content,
        origin="chat_adopt",
        char_count=count_chars(content) if target == "briefing" else None,
    )
    repository.mark_message_adopted(body.message_id)
    operator = body.operator or current_operator(request)
    repository.log_operation("采纳", operator, record_id, detail=f"target={target},version={version}")

    work_order = repository.get_record(record_id).get("work_order") or {}
    return ok(
        {
            "target": target,
            "current_version": version,
            "version_count": version,
            "previous_version": max(version - 1, 1),
            "work_order_no": work_order.get("work_order_no"),
        },
        "已采纳，可查看上一版本",
    )


@router.get("/{record_id}/chat/history")
async def chat_history(record_id: str) -> dict:
    """查看当前记录的对话历史（前端刷新恢复用）。"""
    from app.core.db import get_conn

    rows = get_conn().execute(
        "SELECT message_id, question, intent, answer_text, adoptable_target, "
        "adoptable_text, adopted, created_at "
        "FROM chat_message WHERE record_id = ? ORDER BY created_at",
        (record_id,),
    ).fetchall()
    return ok([dict(row) for row in rows], "查询成功")