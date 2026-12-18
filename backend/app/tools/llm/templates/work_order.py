"""工单与简报的固定模板（FR-6.1、FR-6.3、FR-6.5）。

集中管理公文措辞，保证"宁夏基层生态管护公文风格：简洁正式"。
LLM 只做可选的受限润色，模板本身必须独立可用（C-3、D-2）。
"""

from __future__ import annotations

WORK_ORDER_TITLE = "黄河护哨巡护工单"
BRIEFING_TITLE = "巡护情况简报"

# 法规依据缺失时的固定说明句（不留空白，DC-5-2）
CLAUSE_MISS_TEXT = "未匹配到直接条款，建议人工核实相关法规依据。"
CLAUSE_DEGRADED_TEXT = "法规依据暂缺（检索异常），可在法规检索恢复后重新检索。"

NO_HAZARD_TEXT = "本次巡护未发现明显隐患。"

BRIEFING_OPENING = "现将巡护情况简报如下："
BRIEFING_CLOSING = "请属地河长办跟踪落实，按要求反馈整改情况。"

# 高风险简报通稿片段（精简与重写时复用）
HIGH_RISK_ACTION = "已上报属地河长办并限期整改"

# 公文体文风校验禁用词（FR-6.6）
STYLE_FORBIDDEN_PHRASES = [
    "我觉得",
    "我认为",
    "我们",
    "特别严重",
    "非常严重",
    "超级",
    "太严重了",
    "糟糕",
    "赶紧",
    "搞定",
    "nice",
    "OK！",
]