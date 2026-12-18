"""领域枚举与常量表（DC-1-7、DC-2-1、DC-3-1、DC-7-1）。

设计要点：所有中文枚举字面量必须从此处引用，业务代码禁止硬编码，
便于统一展示文案与后续枚举扩展（前端对未知值降级为"未知"）。
"""

from __future__ import annotations

from enum import Enum

# ---------------------------------------------------------------------
# 隐患类别（FR-3.1）：识别输出封闭为五类
# ---------------------------------------------------------------------
class HazardCategory(str, Enum):
    TRASH = "河道漂浮垃圾"
    BANK_DAMAGE = "堤岸破损"
    OUTFALL = "排污口"
    ILLEGAL_STACK = "岸边违规堆物"
    ILLEGAL_BUILD = "河道违建"


ALL_CATEGORIES = [c.value for c in HazardCategory]

# ---------------------------------------------------------------------
# 风险等级（DC-3-1）：四级
# ---------------------------------------------------------------------
class RiskLevel(str, Enum):
    HIGH = "高"
    MID = "中"
    LOW = "低"
    NONE = "无"


RISK_PRIORITY = {
    RiskLevel.NONE.value: 0,
    RiskLevel.LOW.value: 1,
    RiskLevel.MID.value: 2,
    RiskLevel.HIGH.value: 3,
}


def higher_risk(*levels: str) -> str:
    """按"就高定级"取最高风险等级（FR-5.5）。"""
    result = RiskLevel.NONE.value
    for level in levels:
        if RISK_PRIORITY.get(level, 0) > RISK_PRIORITY.get(result, 0):
            result = level
    return result


# ---------------------------------------------------------------------
# 记录状态（DC-1-7）
# ---------------------------------------------------------------------
class RecordStatus(str, Enum):
    PENDING = "待处理"
    PROCESSING = "处理中"
    DONE = "已完成"
    PARTIAL = "部分完成"
    FAILED = "失败"


# ---------------------------------------------------------------------
# 隐患判定状态（DC-2-5）
# ---------------------------------------------------------------------
class HazardStatus(str, Enum):
    CONFIRMED = "正式隐患"
    SUSPECT = "疑似隐患"


# ---------------------------------------------------------------------
# 法规检索状态（FR-4.4、FR-4.6）
# ---------------------------------------------------------------------
class ClauseStatus(str, Enum):
    HIT = "hit"
    MISS = "miss"
    DEGRADED = "degraded"


# ---------------------------------------------------------------------
# 步骤状态（FR-9.3）
# ---------------------------------------------------------------------
class StepStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    SUCCESS = "success"
    DEGRADED = "degraded"
    FAILED = "failed"


# ---------------------------------------------------------------------
# 追问意图（FR-10.2）
# ---------------------------------------------------------------------
class ChatIntent(str, Enum):
    SHORTEN_BRIEFING = "精简简报"
    REWRITE_SUGGESTIONS = "重写整改建议"
    PROCEDURE = "查询处置流程"
    SMART_QA = "智能问答"
    CLARIFY = "需澄清"


# ---------------------------------------------------------------------
# 六步链路（FR-9.1）：名称与序号固定，前后端共用
# ---------------------------------------------------------------------
STEP_NAMES = [
    "图像识别",
    "隐患汇总",
    "法规检索",
    "风险分级",
    "文案生成",
    "导出准备",
]

STEP_SEQ = {name: index + 1 for index, name in enumerate(STEP_NAMES)}

# ---------------------------------------------------------------------
# Excel 台账固定 11 列（DC-7-1）：顺序不得调整
# ---------------------------------------------------------------------
LEDGER_COLUMNS = [
    "序号",
    "工单编号",
    "巡护时间",
    "巡护人",
    "巡护点位",
    "隐患类别",
    "风险等级",
    "法规依据",
    "整改建议摘要",
    "照片路径",
    "归档时间",
]

# ---------------------------------------------------------------------
# 其余常量
# ---------------------------------------------------------------------
FILE_KINDS = ("original", "annotated", "exports", "video")
EXPORT_STATUS = ("none", "word_exported", "ledger_archived")
OPERATION_TYPES = ("提交", "重生成", "重检索", "调整", "导出", "归档", "采纳")

# 简报字数约束（DC-6-1）
BRIEFING_MIN_CHARS = 80
BRIEFING_MAX_CHARS = 200