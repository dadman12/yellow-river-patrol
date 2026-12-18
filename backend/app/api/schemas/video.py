"""视频研判相关请求模型。"""

from __future__ import annotations

from pydantic import BaseModel, Field


class VideoReviewRequest(BaseModel):
    """人工研判结论。"""

    conclusion: str = Field(..., min_length=2, max_length=500, description="人工研判结论")
    operator: str = Field(default="", max_length=20, description="研判人")