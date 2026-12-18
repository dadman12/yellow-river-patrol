"""巡护相关请求/响应模型（NFR-3.3、FR-8.4）。

说明：响应模型采用宽容策略（extra=allow），保证新增字段不破坏契约；
请求模型严格校验，错误提示由接口层转换为中文。
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field

from app.api.schemas.common import FlexibleModel


class PatrolCreateForm(BaseModel):
    """提交表单（multipart 字段）。"""

    inspector: str = Field(..., description="巡护人，2～20 字符")
    location: str = Field(..., description="巡护点位，2～50 字符")
    remark: str = Field("", description="巡护备注，≤500 字符")


class PatrolAccepted(FlexibleModel):
    record_id: str
    status: str
    photo_count: int
    progress_url: str
    detail_url: str


class PatrolSummary(FlexibleModel):
    record_id: str
    work_order_no: Optional[str] = None
    patrol_time: str
    inspector: str
    location: str
    risk_level: Optional[str] = None
    status: str
    hazard_categories: List[str] = []
    degraded_steps: List[str] = []


class PhotoView(FlexibleModel):
    photo_id: str
    seq: int
    original_url: str
    annotated_url: str = ""
    parse_status: str = "ok"
    parse_note: str = ""


class HazardView(FlexibleModel):
    hazard_id: str
    category: str
    confidence: float
    photo_id: str
    photo_seq: int = 1
    position_desc: str = ""
    target_count: int = 1
    area_ratio: float = 0.0
    hazard_status: str = "正式隐患"


class ClauseView(FlexibleModel):
    clause_no: str
    law_name: str
    text: str
    match_note: str = ""
    score: float = 0.0
    verified: bool = True


class ManualAdjustView(FlexibleModel):
    operator: str
    reason: str
    adjusted_at: str


class RiskView(FlexibleModel):
    level: str
    system_level: str
    effective_level: str
    source: str = "系统自动"
    rule_text: str = ""
    decided_at: str = ""
    needs_review: bool = False
    manual_adjust: Optional[ManualAdjustView] = None
    adjustments: List[ManualAdjustView] = []


class WorkOrderView(FlexibleModel):
    work_order_no: str
    current_version: int = 1
    version_count: int = 1
    generated_at: str = ""
    export_ready: bool = False
    missing_elements: List[str] = []


class BriefingView(FlexibleModel):
    text: str
    char_count: int
    version: int = 1


class StepView(FlexibleModel):
    seq: int
    name: str
    status: str
    duration_ms: int = 0
    summary: str = ""


class PatrolDetail(FlexibleModel):
    record_id: str
    status: str
    patrol: Dict[str, Any]
    photos: List[PhotoView] = []
    hazards: List[HazardView] = []
    suspects: List[HazardView] = []
    risk: Optional[RiskView] = None
    clauses: List[ClauseView] = []
    clause_status: str = "miss"
    suggestions: List[Dict[str, Any]] = []
    work_order: Optional[WorkOrderView] = None
    briefing: Optional[BriefingView] = None
    steps: List[StepView] = []
    degradations: List[Dict[str, Any]] = []
    export_status: str = "none"


class RiskAdjustRequest(BaseModel):
    level: str
    operator: str = "演示用户"
    reason: str


class RiskAdjustView(FlexibleModel):
    system_level: str
    effective_level: str
    manual_adjust: ManualAdjustView


class RegenerateRequest(BaseModel):
    target: str = "all"
    operator: str = "演示用户"


class ComposeResult(FlexibleModel):
    work_order_no: str
    work_order_version: int
    briefing_version: int
    briefing_char_count: int
    style: str = "公文"
    warnings: List[str] = []


class ClauseResult(FlexibleModel):
    clause_status: str
    clauses: List[ClauseView] = []
    record_status: str
    truncated: bool = False


class LedgerResult(FlexibleModel):
    action: str
    row_index: int
    ledger_path: str
    total_rows: int
    photo_missing: bool = False