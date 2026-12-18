"""追问意图识别（FR-10.2、FR-10.3、AC-10.3-a）。

策略：关键词规则优先（可解释、可复现）；未命中返回"需澄清"，
由前端展示三个可选意图，而不是猜测回答。
返回值域封闭为 ChatIntent 四值。
"""

from __future__ import annotations

from app.core.constants import ChatIntent

# 意图关键词表（外置便于扩展）
INTENT_RULES = [
    (
        ChatIntent.SHORTEN_BRIEFING.value,
        ["精简", "缩短", "太长", "简短", "压缩", "少一点"],
    ),
    (
        ChatIntent.REWRITE_SUGGESTIONS.value,
        ["整改", "更具体", "细化", "重写", "补充建议", "完善建议"],
    ),
    (
        ChatIntent.PROCEDURE.value,
        ["怎么处置", "如何处置", "处置流程", "处理流程", "流程", "步骤", "怎么办才", "一般怎么处理"],
    ),
]


def classify_intent(question: str) -> str:
    """识别追问意图。

    输入：用户问题（1～200 字）
    输出：精简简报 / 重写整改建议 / 查询处置流程 / 需澄清
    """
    text = (question or "").strip()
    if not text:
        return ChatIntent.CLARIFY.value

    # "这个怎么办"这类无上下文泛指，必须走澄清而不是猜测
    if text in {"这个怎么办", "怎么办", "然后呢", "怎么弄"}:
        return ChatIntent.CLARIFY.value

    for intent, keywords in INTENT_RULES:
        if any(keyword in text for keyword in keywords):
            return intent
    return ChatIntent.CLARIFY.value