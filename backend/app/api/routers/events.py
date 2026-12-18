"""全局业务事件流（SSE）。

端点：
    GET /api/v1/events

事件类型：
    hello           连接回执
    patrol.created  新巡护记录提交（含来源 pc/mobile）
    patrol.finished 链路处理完成（含状态与风险等级）

说明：演示模式不校验令牌；生产环境可通过查询参数令牌扩展。
"""

from __future__ import annotations

from fastapi import APIRouter
from fastapi.responses import StreamingResponse

from app.core.events import event_stream

router = APIRouter(prefix="/events", tags=["events"])


@router.get("", summary="订阅全局巡护事件流")
async def subscribe_events() -> StreamingResponse:
    """以 SSE 推送新记录与处理完成事件。"""
    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )