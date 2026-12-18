"""全局异常映射与 trace_id（NFR-3.3、NFR-4.3）。

原则：任何响应都不暴露英文异常与堆栈；
所有错误统一为 {code, message, data, trace_id} 结构。
"""

from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.api.schemas.common import fail, new_trace_id
from app.core.errors import BizError
from app.core.logging import log_event


def _trace_id(request: Request) -> str:
    return getattr(request.state, "trace_id", "") or new_trace_id()


def register_exception_handlers(app: FastAPI) -> None:
    """注册业务异常、参数校验异常与兜底异常处理器。"""

    @app.exception_handler(BizError)
    async def handle_biz_error(request: Request, exc: BizError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.http_status,
            content=fail(exc.code, exc.message, _trace_id(request)),
            headers={"X-Trace-Id": _trace_id(request)},
        )

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
        first = (exc.errors() or [{}])[0]
        field = ".".join(str(part) for part in first.get("loc", []) if part not in ("body", "query"))
        message = f"参数校验失败：{field}" if field else "参数校验失败"
        return JSONResponse(
            status_code=400,
            content=fail("VALIDATION_ERROR", message, _trace_id(request)),
            headers={"X-Trace-Id": _trace_id(request)},
        )

    @app.exception_handler(Exception)
    async def handle_unexpected(request: Request, exc: Exception) -> JSONResponse:
        log_event("unhandled_exception", f"未预期异常：{exc}", path=str(request.url))
        return JSONResponse(
            status_code=500,
            content=fail("INTERNAL_ERROR", "系统繁忙，请稍后重试", _trace_id(request)),
            headers={"X-Trace-Id": _trace_id(request)},
        )