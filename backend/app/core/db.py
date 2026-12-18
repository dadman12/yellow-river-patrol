"""SQLite 连接与事务管理（FR-8.6、NFR-2.4、NFR-1.4、C-1）。

设计要点：
1. 单文件数据库，无需外部服务（C-1）；
2. 启用 WAL 与外键约束，兼顾读并发与数据一致性；
3. 连接按线程本地复用，适配 FastAPI 线程池与后台任务；
4. 提供上下文管理器式事务，异常自动回滚。
"""

from __future__ import annotations

import sqlite3
import threading
from contextlib import contextmanager
from typing import Iterator

from app.core.config import settings

_local = threading.local()


def _connect() -> sqlite3.Connection:
    """建立一个新连接并设置统一 PRAGMA。"""
    settings.storage.ensure_dirs()
    conn = sqlite3.connect(
        settings.storage.db_path,
        timeout=10,
        check_same_thread=False,
    )
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    conn.execute("PRAGMA synchronous=NORMAL")
    return conn


def get_conn() -> sqlite3.Connection:
    """获取当前线程复用的连接（FR-8.6）。"""
    conn = getattr(_local, "conn", None)
    if conn is None:
        conn = _connect()
        _local.conn = conn
    return conn


@contextmanager
def transaction() -> Iterator[sqlite3.Connection]:
    """事务上下文：正常提交，异常回滚，最终不关闭线程连接。"""
    conn = get_conn()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise


def close_conn() -> None:
    """关闭当前线程连接（测试与优雅退出时使用）。"""
    conn = getattr(_local, "conn", None)
    if conn is not None:
        conn.close()
        _local.conn = None


def init_schema() -> int:
    """执行建表脚本，返回创建的表数量（幂等）。"""
    from app.core.schema import DDL_STATEMENTS, TABLE_NAMES

    with transaction() as conn:
        for ddl in DDL_STATEMENTS:
            conn.execute(ddl)
    return len(TABLE_NAMES)