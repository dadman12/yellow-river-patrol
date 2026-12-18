"""全局事件总线：向所有已连接的 PC/移动端广播业务事件。

用途：
- 移动端提交巡护后，PC 工作台无需轮询即可收到 `patrol.created`；
- 链路完成后广播 `patrol.finished`，工作台/台账自动刷新。

实现说明：
1. 订阅者按事件循环 + 队列保存，`publish` 可从任意线程安全投递；
2. 队列满时丢弃事件，避免慢客户端阻塞后台链路；
3. 只保存在线订阅者，不做历史回放（历史由数据库查询）。
"""

from __future__ import annotations

import asyncio
import json
import threading
from typing import AsyncIterator, Dict, Tuple

_lock = threading.Lock()
_subscribers: Dict[int, Tuple[asyncio.AbstractEventLoop, asyncio.Queue]] = {}
_sequence = 0


def subscribe() -> Tuple[int, asyncio.Queue]:
    """注册一个订阅者，返回 (订阅ID, 事件队列)。"""
    global _sequence
    loop = asyncio.get_running_loop()
    queue: asyncio.Queue = asyncio.Queue(maxsize=200)
    with _lock:
        _sequence += 1
        subscriber_id = _sequence
        _subscribers[subscriber_id] = (loop, queue)
    return subscriber_id, queue


def unsubscribe(subscriber_id: int) -> None:
    """移除订阅者。"""
    with _lock:
        _subscribers.pop(subscriber_id, None)


def subscriber_count() -> int:
    """当前在线订阅者数量。"""
    with _lock:
        return len(_subscribers)


def _deliver(queue: asyncio.Queue, payload: dict) -> None:
    """事件循环内投递，队列满时丢弃。"""
    try:
        queue.put_nowait(payload)
    except asyncio.QueueFull:
        pass


def publish(event: dict) -> None:
    """从任意线程广播事件。"""
    payload = dict(event)
    with _lock:
        targets = list(_subscribers.values())
    for loop, queue in targets:
        try:
            loop.call_soon_threadsafe(_deliver, queue, payload)
        except RuntimeError:
            # 订阅者事件循环已关闭，忽略
            continue


def _format(event_type: str, data: dict) -> str:
    return f"event: {event_type}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


async def event_stream() -> AsyncIterator[str]:
    """SSE 流：连接即回执，15 秒无事件发送心跳。"""
    subscriber_id, queue = subscribe()
    try:
        yield _format("hello", {"subscribers": subscriber_count(), "message": "connected"})
        while True:
            try:
                payload = await asyncio.wait_for(queue.get(), timeout=15)
            except asyncio.TimeoutError:
                yield ": ping\n\n"
                continue

            event_type = str(payload.get("type") or "message")
            data = {key: value for key, value in payload.items() if key != "type"}
            yield _format(event_type, data)
    finally:
        unsubscribe(subscriber_id)