"""追问与采纳接口模型（FR-10.1～FR-10.7）。"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from pydantic import BaseModel

from app.api.schemas.common import FlexibleModel


class ChatRequest(BaseModel):
    question: str
    operator: str = "演示用户"


class AdoptableView(FlexibleModel):
    target: str
    preview: str
    text: str


class ChatReply(FlexibleModel):
    message_id: str
    intent: str
    answer_text: str = ""
    char_count: int = 0
    adoptable: Optional[AdoptableView] = None
    clause_refs: List[Dict[str, Any]] = []
    source_note: str = ""


class AdoptRequest(BaseModel):
    message_id: str
    target: str
    operator: str = "演示用户"


class AdoptResult(FlexibleModel):
    target: str
    current_version: int
    version_count: int
    previous_version: int
    work_order_no: Optional[str] = None