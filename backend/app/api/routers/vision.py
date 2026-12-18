"""识别方式运行时切换接口。

支持在基础模型 YOLO、AI 视觉识别、混合识别、演示识别之间切换，
不需要修改 .env 或重启后端；选择会持久化到 storage/vision_mode.json。
"""

from __future__ import annotations

from fastapi import APIRouter
from pydantic import BaseModel, Field

from app.api.schemas.common import ok
from app.core.errors import BizError
from app.tools.vision.factory import provider_info, set_vision_mode, vision_options

router = APIRouter(prefix="/vision", tags=["vision"])


class VisionModeRequest(BaseModel):
    mode: str = Field(..., pattern="^(yolo|vlm|hybrid|mock)$", description="识别方式")


@router.get("/mode", summary="查询当前识别方式")
def get_mode() -> dict:
    """返回当前模式、可选模式及可用状态。"""
    return ok(vision_options(), "查询成功")


@router.post("/mode", summary="切换识别方式")
def switch_mode(body: VisionModeRequest) -> dict:
    """运行时切换识别实现，无需修改 .env 或重启。"""
    try:
        set_vision_mode(body.mode)
    except ValueError as exc:
        raise BizError("VALIDATION_ERROR", str(exc)) from exc
    return ok(provider_info(), f"已切换为 {body.mode} 识别")