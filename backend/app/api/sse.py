"""SSE 进度流（FR-9.3、FR-3.6、AC-9.3-a）。

事件类型：snapshot / step / degraded / finished / error。
连接即补发当前快照；断连不中断后台链路。
"""

from __future__ import annotations

import asyncio
import json
from typing import AsyncIterator

from app.core.constants import STEP_NAMES, STEP_SEQ
from app.graph import events
from app.tools.store import repository


def _format(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


def _snapshot(record_id: str) -> dict:
    """构造连接时的状态快照：已完成步骤 + 待执行占位。"""
    record = repository.get_record(record_id)
    done = {step["seq"]: step for step in record.get("steps", [])}
    steps = []
    for name in STEP_NAMES:
        seq = STEP_SEQ[name]
        steps.append(
            done.get(
                seq,
                {
                    "seq": seq,
                    "name": name,
                    "status": "pending",
                    "duration_ms": 0,
                    "summary": "",
                },
            )
        )
    return {
        "record_id": record_id,
        "status": record["status"],
        "steps": steps,
        "degradations": record.get("degradations", []),
    }


async def event_stream(record_id: str, timeout_s: int = 90) -> AsyncIterator[str]:
    """生成 SSE 事件流。

    说明：事件总线为进程内历史队列，这里按游标增量推送，
    既支持"连接时补发"，也支持"中途重连不丢步骤"。
    """
    yield _format("snapshot", _snapshot(record_id))

    sent = 0
    deadline = asyncio.get_event_loop().time() + timeout_s
    while asyncio.get_event_loop().time() < deadline:
        items = events.history(record_id)
        for item in items[sent:]:
            yield _format(item["event"], item["data"])
        sent = len(items)

        record = repository.get_record_row(record_id)
        status = (record or {}).get("status")
        if status in {"已完成", "部分完成", "失败"} and sent >= len(items):
            if not any(item["event"] == "finished" for item in items):
                yield _format(
                    "finished",
                    {"status": status, "detail_url": f"/api/v1/patrols/{record_id}"},
                )
            break
        await asyncio.sleep(0.25)