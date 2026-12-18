"""登录相关请求/响应模型（演示鉴权）。"""

from __future__ import annotations

from pydantic import BaseModel, Field

from app.api.schemas.common import FlexibleModel


class LoginRequest(BaseModel):
    """登录请求。"""

    username: str = Field(..., min_length=2, max_length=32, description="账号")
    password: str = Field(..., min_length=4, max_length=64, description="密码")


class LoginUser(FlexibleModel):
    """登录用户信息。"""

    username: str
    name: str
    role: str