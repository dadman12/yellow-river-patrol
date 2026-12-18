"""公文体校验与简报字数控制（FR-6.5、FR-6.6、DC-6）。

校验项：感叹号、表情符号、第一人称、口语词；
命中即整段回退纯模板版本（style_fallback），不阻断链路。
"""

from __future__ import annotations

import re
from typing import Tuple

from app.core.constants import BRIEFING_MAX_CHARS, BRIEFING_MIN_CHARS
from app.tools.llm.templates.work_order import STYLE_FORBIDDEN_PHRASES

_EMOJI_PATTERN = re.compile(
    "[\U0001F300-\U0001FAFF\U00002600-\U000027BF\U0001F900-\U0001F9FF]"
)


def count_chars(text: str) -> int:
    """中文字符计数：去除空白后按字符数统计（DC-6-1）。"""
    return len(re.sub(r"\s", "", text or ""))


def check_style(text: str) -> Tuple[bool, str]:
    """检查是否符合公文体，返回 (是否通过, 原因)。"""
    if not text or not text.strip():
        return False, "文本为空"
    if "！" in text or "!" in text:
        return False, "含感叹号，不符合公文文风"
    if _EMOJI_PATTERN.search(text):
        return False, "含表情符号，不符合公文文风"
    for phrase in STYLE_FORBIDDEN_PHRASES:
        if phrase in text:
            return False, f"含口语化表达：{phrase}"
    if re.search(r"(?<![上下])我(?!县|市|区)", text):
        return False, "含第一人称表达"
    return True, ""


def validate_briefing(text: str) -> Tuple[bool, str]:
    """校验简报字数区间 80～200（FR-6.5）。"""
    length = count_chars(text)
    if length < BRIEFING_MIN_CHARS:
        return False, f"简报字数不足（{length} 字）"
    if length > BRIEFING_MAX_CHARS:
        return False, f"简报字数超限（{length} 字）"
    return True, ""


def compress_briefing(text: str, limit: int = BRIEFING_MAX_CHARS) -> str:
    """确定性压缩：优先删除背景描述与重复类别名，不调用模型。"""
    result = text
    if count_chars(result) <= limit:
        return result
    # 1) 删除开头的通稿句
    result = re.sub(r"^现将巡护情况简报如下[:：]?", "", result).strip()
    # 2) 删除重复的类别名（保留首次出现）
    for word in ["河道漂浮垃圾", "岸边违规堆物", "堤岸破损", "河道违建", "排污口"]:
        first = result.find(word)
        if first < 0:
            continue
        head, tail = result[: first + len(word)], result[first + len(word):]
        result = head + tail.replace(word, "")
    # 3) 仍超限则按句末标点截断并补句号
    if count_chars(result) > limit:
        sentences = re.split(r"(?<=[。；])", result)
        accumulator = ""
        for sentence in sentences:
            if count_chars(accumulator + sentence) > limit:
                break
            accumulator += sentence
        result = accumulator.rstrip("，、；") + "。" if accumulator else result[:limit]
    return result


def expand_briefing(text: str) -> str:
    """确定性补足：不足 80 字时补充点位与处置要求。"""
    if count_chars(text) >= BRIEFING_MIN_CHARS:
        return text
    suffix = "已按要求登记巡护台账，后续将跟踪整改并复查。"
    return text.rstrip("。") + "。" + suffix