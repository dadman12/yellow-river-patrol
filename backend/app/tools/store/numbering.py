"""工单编号流水（FR-6.2、DC-5-1、FR-7.4）。

格式：HH-YYYYMMDD-三位流水号，例如 HH-20261120-001。
约定：
1. 取号在事务内完成，并发下依赖主键/唯一约束冲突重试（最多 5 次）；
2. 同一记录重试时复用既有编号，避免"一次巡护多个工单号"。
"""

from __future__ import annotations

import sqlite3
import uuid
from datetime import datetime

from app.core.db import transaction
from app.core.errors import BizError


def _next_seq_date() -> str:
    return datetime.now().strftime("%Y%m%d")


def next_work_order_no(record_id: str, existing: str | None = None) -> str:
    """取一个新工单编号；若该记录已有编号则直接复用。

    输入：记录标识、可选的既有编号
    输出：HH-YYYYMMDD-NNN
    业务含义：保证台账与 Word 工单使用同一编号，且同日流水不重复。
    """
    if existing:
        return existing

    date_part = _next_seq_date()
    for _ in range(5):
        try:
            with transaction() as conn:
                row = conn.execute(
                    "SELECT last_seq FROM daily_sequence WHERE seq_date = ?", (date_part,)
                ).fetchone()
                last = int(row["last_seq"]) if row else 0
                seq = last + 1
                conn.execute(
                    "INSERT INTO daily_sequence(seq_date, last_seq) VALUES(?, ?) "
                    "ON CONFLICT(seq_date) DO UPDATE SET last_seq = excluded.last_seq",
                    (date_part, seq),
                )
                return f"HH-{date_part}-{seq:03d}"
        except sqlite3.IntegrityError:
            continue
    raise BizError("INTERNAL_ERROR", "工单编号生成失败，请重试")


def peek_work_order_no(record_id: str) -> str | None:
    """查询记录已分配的工单编号（无则返回 None）。"""
    from app.core.db import get_conn

    row = get_conn().execute(
        "SELECT work_order_no FROM work_order WHERE record_id = ?", (record_id,)
    ).fetchone()
    return row["work_order_no"] if row else None


def new_id(prefix: str) -> str:
    """生成业务主键：前缀_时间戳_短随机串。"""
    return f"{prefix}_{datetime.now():%Y%m%d_%H%M%S}_{uuid.uuid4().hex[:4]}"