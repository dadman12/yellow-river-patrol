"""向量库 / 关键词索引初始化脚本（NFR-6.4、NFR-5.3）。

用法：
  python backend/scripts/init_kb.py            # 构建（已存在则复用）
  python backend/scripts/init_kb.py --rebuild  # 强制重建
输出：条款数量、自检检索样例；失败时保留旧索引并给出可读原因。
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.db import init_schema  # noqa: E402
from app.tools.knowledge.build_index import build, load_source  # noqa: E402
from app.tools.knowledge.retriever import search_clauses  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="构建宁夏黄河保护条例知识库")
    parser.add_argument("--rebuild", action="store_true", help="强制重建集合")
    args = parser.parse_args()

    init_schema()
    try:
        summary = build(rebuild=args.rebuild)
    except Exception as exc:
        print(f"[FAIL] 知识库构建失败：{exc}")
        print("提示：离线环境请确认 backend/data/regulation_source.jsonl 存在且格式正确")
        return 1

    print(f"集合 {summary['collection']} 就绪，条款 {summary['clause_count']} 条（模式：{summary['mode']}）")

    for query in ("排污口", "河道漂浮垃圾", "火星探测器"):
        clauses, status = search_clauses([query], "" if query != "火星探测器" else query)
        sample = clauses[0].clause_no if clauses else "无"
        print(f"  自检：{query} -> {status} / {sample}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())