"""结构化步骤日志（NFR-5.2、FR-9.6、C-11）。

设计要点：
1. 日志按天切分到 storage/logs/YYYY-MM-DD.log，每行一条 JSON；
2. 自动过滤 bytes / base64 字段，避免把图片二进制写入日志；
3. 中文不转义，便于比赛现场直接阅读与截图取证。
"""

from __future__ import annotations

import json
import threading
from datetime import datetime
from typing import Any, Mapping

from app.core.config import settings

_lock = threading.Lock()

# 需要脱敏的字段名关键字（NFR-5.2：日志禁止写入图片数据）
_SENSITIVE_KEYS = ("bytes", "base64", "image_data", "content")


def _sanitize(value: Any) -> Any:
    """递归清洗日志载荷：二进制与 base64 一律替换为 [omitted]。"""
    if isinstance(value, bytes):
        return "[omitted]"
    if isinstance(value, Mapping):
        result = {}
        for key, item in value.items():
            lowered = str(key).lower()
            if any(token in lowered for token in _SENSITIVE_KEYS):
                result[key] = "[omitted]"
            else:
                result[key] = _sanitize(item)
        return result
    if isinstance(value, (list, tuple)):
        return [_sanitize(item) for item in value]
    return value


def _write(payload: dict) -> None:
    """把一条 JSON 日志追加到当日日志文件。"""
    settings.storage.logs.mkdir(parents=True, exist_ok=True)
    day = datetime.now().strftime("%Y-%m-%d")
    path = settings.storage.logs / f"{day}.log"
    line = json.dumps(_sanitize(payload), ensure_ascii=False, default=str)
    with _lock:
        with path.open("a", encoding="utf-8") as handle:
            handle.write(line + "\n")


def log_step(
    record_id: str,
    seq: int,
    name: str,
    status: str,
    duration_ms: int,
    summary: str = "",
) -> None:
    """记录一次链路步骤执行（供 SSE、排障与参赛材料留痕使用）。

    输入：记录标识、步骤序号、步骤名、状态、耗时毫秒、摘要
    输出：无（追加写入日志文件）
    业务含义：形成"谁在什么时间执行了哪一步、结果如何、耗时多少"的证据链。
    """
    _write(
        {
            "ts": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "kind": "step",
            "record_id": record_id,
            "step": name,
            "seq": seq,
            "status": status,
            "duration_ms": duration_ms,
            "summary": summary,
        }
    )


def log_event(kind: str, message: str, **extra: Any) -> None:
    """记录非步骤类事件（启动自检、降级告警、导出失败等）。"""
    payload = {
        "ts": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "kind": kind,
        "message": message,
    }
    payload.update(extra)
    _write(payload)