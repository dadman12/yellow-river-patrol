"""演示数据重置脚本（NFR-6.4、FR-8.5）。

用法：python backend/scripts/reset_demo.py --yes
行为：清空业务表与业务文件，保留知识库索引与条例源文本。
"""

from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.config import settings  # noqa: E402
from app.core.db import init_schema, transaction  # noqa: E402

BUSINESS_TABLES = [
    "chat_message",
    "chain_step_log",
    "operation_log",
    "regulation_clause",
    "text_version",
    "work_order",
    "risk_adjustment",
    "risk_assessment",
    "hazard_finding",
    "photo_asset",
    "daily_sequence",
    "patrol_record",
]


def main() -> int:
    parser = argparse.ArgumentParser(description="清空演示数据（保留知识库）")
    parser.add_argument("--yes", action="store_true", help="确认执行")
    args = parser.parse_args()

    if not args.yes:
        print("该操作将删除全部巡护记录、图片与导出件（保留知识库）。")
        print("确认请重新执行：python backend/scripts/reset_demo.py --yes")
        return 1

    settings.storage.ensure_dirs()
    init_schema()
    with transaction() as conn:
        for table in BUSINESS_TABLES:
            conn.execute(f"DELETE FROM {table}")

    for directory in (settings.storage.uploads, settings.storage.annotated):
        if directory.exists():
            shutil.rmtree(directory)
        directory.mkdir(parents=True, exist_ok=True)

    ledger = settings.resolve_path(settings.storage.ledger_path)
    if ledger.exists():
        ledger.unlink()

    print("演示数据已清空；知识库与法规源文本保留。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())