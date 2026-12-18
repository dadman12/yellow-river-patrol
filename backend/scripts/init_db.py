"""SQLite 初始化脚本（DC-1～DC-7、NFR-2.2）。

用法：python backend/scripts/init_db.py
输出：已创建 13 张表与 6 个索引；可重复执行。
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.config import settings  # noqa: E402
from app.core.db import init_schema  # noqa: E402
from app.core.schema import TABLE_NAMES  # noqa: E402


def main() -> int:
    settings.storage.ensure_dirs()
    count = init_schema()
    print(f"已创建 {count} 张表，索引 6 个")
    print("表清单：" + "、".join(TABLE_NAMES))
    print(f"数据库位置：{settings.storage.db_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())