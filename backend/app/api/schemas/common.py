"""统一响应包裹与通用模型（NFR-3.3）。

约定：除文件流与 SSE 外，全部接口返回
{code, message, data, trace_id}，前端只需一套解包逻辑。
"""

from __future__ import annotations

import uuid
from typing import Any, Generic, Optional, TypeVar

from pydantic import BaseModel, ConfigDict

T = TypeVar("T")


class ApiResponse(BaseModel, Generic[T]):
    """统一响应包裹。"""

    code: str = "OK"
    message: str = "成功"
    data: Optional[T] = None
    trace_id: str = ""

    model_config = ConfigDict(extra="allow")


class FlexibleModel(BaseModel):
    """允许额外字段的基类：新增字段不破坏前端。"""

    model_config = ConfigDict(extra="allow")


def new_trace_id() -> str:
    """生成短追踪标识（响应体与响应头一致）。"""
    return f"tr_{uuid.uuid4().hex[:8]}"


def ok(data: Any = None, message: str = "成功", trace_id: str = "", code: str = "OK") -> dict:
    """构造成功响应字典。"""
    return {
        "code": code,
        "message": message,
        "data": data,
        "trace_id": trace_id or new_trace_id(),
    }


def fail(code: str, message: str, trace_id: str = "", data: Any = None) -> dict:
    """构造失败响应字典（错误码见 core/errors.py）。"""
    return {
        "code": code,
        "message": message,
        "data": data,
        "trace_id": trace_id or new_trace_id(),
    }