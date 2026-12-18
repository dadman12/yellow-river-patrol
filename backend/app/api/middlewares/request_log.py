"""请求日志与 trace_id 中间件（NFR-4.3）。

每次请求生成 trace_id，写入响应头并在日志中记录耗时；
日志不含请求体与图片数据。
"""

from __future__ import annotations

import time

from fastapi import Request

from app.api.schemas.common import new_trace_id
from app.core.logging import log_event


async def request_log_middleware(request: Request, call_next):
    """FastAPI HTTP 中间件：注入 trace_id、记录访问日志。"""
    trace_id = new_trace_id()
    request.state.trace_id = trace_id
    started = time.perf_counter()
    try:
        response = await call_next(request)
    except Exception as exc:  # 交由全局异常处理器，但仍需记录
        elapsed = int((time.perf_counter() - started) * 1000)
        log_event(
            "request_failed",
            f"请求异常：{exc}",
            path=request.url.path,
            method=request.method,
            trace_id=trace_id,
            elapsed_ms=elapsed,
        )
        raise

    elapsed = int((time.perf_counter() - started) * 1000)
    response.headers["X-Trace-Id"] = trace_id
    log_event(
        "request",
        "请求完成",
        path=request.url.path,
        method=request.method,
        status=response.status_code,
        trace_id=trace_id,
        elapsed_ms=elapsed,
    )
    return response