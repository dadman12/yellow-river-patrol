"""领域对象定义（与 DC-1～DC-7 字段一一对应）。

说明：数据库与跨进程传输使用 dict；进程内业务流转使用这里的数据类，
使编排节点与工具层的入参出参具备明确类型，避免裸 dict 满天飞。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional


@dataclass
class PatrolInfo:
    """巡护信息（DC-1-2～DC-1-5）。"""

    record_id: str
    inspector: str
    location: str
    patrol_time: str
    remark: str = ""
    status: str = "处理中"


@dataclass
class PhotoAsset:
    """现场照片（DC-1-8）。"""

    photo_id: str
    record_id: str
    seq: int
    file_name: str
    original_path: str
    annotated_path: Optional[str] = None
    width: Optional[int] = None
    height: Optional[int] = None
    parse_status: str = "ok"
    parse_note: str = ""


@dataclass
class Target:
    """单个检测目标（DC-2-2、DC-2-6）。"""

    class_id: int
    category: str
    confidence: float
    bbox: List[float] = field(default_factory=list)
    area_ratio: float = 0.0


@dataclass
class PhotoDetection:
    """单张照片的识别结果（FR-3.2、FR-3.7）。"""

    photo_id: str
    image_path: str
    annotated_path: str = ""
    width: int = 0
    height: int = 0
    parse_status: str = "ok"
    parse_note: str = ""
    targets: List[Target] = field(default_factory=list)


@dataclass
class HazardItem:
    """隐患条目（DC-2）。"""

    hazard_id: str
    record_id: str
    photo_id: str
    photo_seq: int
    category: str
    confidence: float
    hazard_status: str = "正式隐患"
    bbox: List[float] = field(default_factory=list)
    area_ratio: float = 0.0
    target_count: int = 1
    position_desc: str = ""
    sort_no: int = 0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "hazard_id": self.hazard_id,
            "record_id": self.record_id,
            "photo_id": self.photo_id,
            "photo_seq": self.photo_seq,
            "category": self.category,
            "confidence": round(self.confidence, 2),
            "hazard_status": self.hazard_status,
            "bbox": self.bbox,
            "area_ratio": round(self.area_ratio, 3),
            "target_count": self.target_count,
            "position_desc": self.position_desc,
            "sort_no": self.sort_no,
        }


@dataclass
class ClauseHit:
    """法规依据条目（DC-4）。"""

    clause_no: str
    law_name: str
    text: str
    match_note: str = ""
    score: float = 0.0
    verified: bool = True

    def to_dict(self) -> Dict[str, Any]:
        return {
            "clause_no": self.clause_no,
            "law_name": self.law_name,
            "text": self.text,
            "match_note": self.match_note,
            "score": round(self.score, 3),
            "verified": self.verified,
        }


@dataclass
class RiskDecision:
    """风险判定（DC-3）。"""

    level: str
    rule_text: str
    decided_at: str
    source: str = "系统自动"
    needs_review: bool = False
    system_level: str = ""
    effective_level: str = ""
    manual_adjust: Optional[Dict[str, Any]] = None

    def __post_init__(self) -> None:
        if not self.system_level:
            self.system_level = self.level
        if not self.effective_level:
            self.effective_level = self.level

    def to_dict(self) -> Dict[str, Any]:
        return {
            "level": self.effective_level or self.level,
            "system_level": self.system_level or self.level,
            "effective_level": self.effective_level or self.level,
            "source": self.source,
            "rule_text": self.rule_text,
            "decided_at": self.decided_at,
            "needs_review": self.needs_review,
            "manual_adjust": self.manual_adjust,
        }


@dataclass
class Suggestion:
    """整改建议条目（DC-5-3）。"""

    text: str
    level: str
    category: str = ""
    responsible: str = ""
    deadline: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "text": self.text,
            "level": self.level,
            "category": self.category,
            "responsible": self.responsible,
            "deadline": self.deadline,
        }


@dataclass
class WorkOrder:
    """巡护工单八要素快照（DC-5-2）。"""

    work_order_no: str
    record_id: str
    inspector: str
    location: str
    patrol_time: str
    hazards: List[Dict[str, Any]]
    risk_level: str
    rule_text: str
    clauses: List[Dict[str, Any]]
    clause_status: str
    suggestions: List[Dict[str, Any]]
    generated_at: str = ""
    current_version: int = 1

    def validate(self) -> List[str]:
        """校验八要素是否非空，返回缺失项名称列表（DC-5-2）。"""
        missing: List[str] = []
        checks = {
            "工单编号": self.work_order_no,
            "巡护人": self.inspector,
            "巡护点位": self.location,
            "巡护时间": self.patrol_time,
            "隐患清单": self.hazards,
            "风险等级": self.risk_level,
            "法规依据": self.clauses,
            "整改建议": self.suggestions,
        }
        for key, value in checks.items():
            if not value:
                # 法规依据允许以固定说明句占位（miss/degraded），不算缺失
                if key == "法规依据" and self.clause_status in {"miss", "degraded"}:
                    continue
                # 未发现隐患时，整改建议可以为空
                if key == "整改建议" and self.risk_level == "无":
                    continue
                missing.append(key)
        return missing

    def to_dict(self) -> Dict[str, Any]:
        return {
            "work_order_no": self.work_order_no,
            "record_id": self.record_id,
            "inspector": self.inspector,
            "location": self.location,
            "patrol_time": self.patrol_time,
            "hazards": self.hazards,
            "risk_level": self.risk_level,
            "rule_text": self.rule_text,
            "clauses": self.clauses,
            "clause_status": self.clause_status,
            "suggestions": self.suggestions,
            "generated_at": self.generated_at,
            "current_version": self.current_version,
        }


@dataclass
class Briefing:
    """上报简报（DC-6）。"""

    text: str
    char_count: int
    version: int = 1

    def to_dict(self) -> Dict[str, Any]:
        return {"text": self.text, "char_count": self.char_count, "version": self.version}


@dataclass
class StepRecord:
    """链路步骤记录（FR-9.3、FR-9.6）。"""

    seq: int
    name: str
    status: str
    duration_ms: int = 0
    summary: str = ""
    started_at: str = ""
    finished_at: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "seq": self.seq,
            "name": self.name,
            "status": self.status,
            "duration_ms": self.duration_ms,
            "summary": self.summary,
        }


@dataclass
class Degradation:
    """降级记录（FR-9.5）。"""

    step: str
    reason: str
    retryable: bool = True

    def to_dict(self) -> Dict[str, Any]:
        return {"step": self.step, "reason": self.reason, "retryable": self.retryable}