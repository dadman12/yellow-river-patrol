"""进程内事件总线（FR-9.3、FR-9.6）。

用途：编排层推送步骤事件，SSE 路由转发给前端；
特性：支持多订阅者、无订阅者时不阻塞链路、连接时可补发快照。
事件负载仅含步骤名/序号/状态/耗时/摘要，禁止携带图片数据。
"""

from __future__ import annotations

import queue
import threading
from collections import defaultdict, deque
from typing import Any, Deque, Dict, List

_lock = threading.Lock()
_subscribers: Dict[str, List[queue.Queue]] = defaultdict(list)
_history: Dict[str, Deque[Dict[str, Any]]] = defaultdict(lambda: deque(maxlen=50))


def subscribe(record_id: str) -> queue.Queue:
    """订阅某记录的事件，返回队列（调用方负责在结束时取消订阅）。"""
    channel: queue.Queue = queue.Queue(maxsize=200)
    with _lock:
        _subscribers[record_id].append(channel)
    return channel


def unsubscribe(record_id: str, channel: queue.Queue) -> None:
    with _lock:
        if channel in _subscribers.get(record_id, []):
            _subscribers[record_id].remove(channel)


def publish(record_id: str, event: str, data: Dict[str, Any]) -> None:
    """发布事件：写入历史并广播给所有订阅者。"""
    payload = {"event": event, "data": data}
    with _lock:
        _history[record_id].append(payload)
        channels = list(_subscribers.get(record_id, []))
    for channel in channels:
        try:
            channel.put_nowait(payload)
        except queue.Full:
            # 订阅端消费过慢：丢弃最旧事件，保证链路不被阻塞
            try:
                channel.get_nowait()
                channel.put_nowait(payload)
            except Exception:
                pass


def history(record_id: str) -> List[Dict[str, Any]]:
    """返回事件历史（供新连接补发）。"""
    with _lock:
        return list(_history.get(record_id, []))


def clear(record_id: str) -> None:
    """清理历史（测试与演示重置使用）。"""
    with _lock:
        _history.pop(record_id, None)