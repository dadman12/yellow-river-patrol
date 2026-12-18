"""检查 NDJSON 数据集结构，判断能否转换为 YOLO 格式。

用法（在 backend 目录下）：
    ..\\.venv\\Scripts\\python.exe scripts\\inspect_ndjson.py datasets\\raw\\ndjson\\river-flow-trash.ndjson

不传参数时，自动检查 datasets/raw/ndjson 下的全部 .ndjson 文件。
输出：每行 JSON 的字段名、嵌套结构与截断后的示例值（base64 不会完整打印）。
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any


def summarize(value: Any, depth: int = 0) -> Any:
    """压缩展示：字典保留键、列表取前 2 项、长字符串截断。"""
    if depth > 4:
        return "…"
    if isinstance(value, dict):
        return {key: summarize(item, depth + 1) for key, item in list(value.items())[:15]}
    if isinstance(value, list):
        return [summarize(item, depth + 1) for item in value[:2]]
    if isinstance(value, str):
        return value[:80] + ("…" if len(value) > 80 else "")
    if isinstance(value, bytes):
        return f"<bytes {len(value)}>"
    return value


def inspect(path: Path, limit: int = 3) -> None:
    print("=" * 70)
    print(f"文件：{path}")
    if not path.exists():
        print("  [不存在]")
        return

    size_mb = path.stat().st_size / 1024 / 1024
    print(f"大小：{size_mb:.1f} MB")

    with path.open("r", encoding="utf-8") as handle:
        for index, line in enumerate(handle):
            if index >= limit:
                break
            line = line.strip()
            if not line:
                continue
            try:
                data = json.loads(line)
            except json.JSONDecodeError as exc:
                print(f"  第 {index + 1} 行不是合法 JSON：{exc}")
                continue

            print(f"  第 {index + 1} 行字段：{list(data.keys()) if isinstance(data, dict) else type(data).__name__}")
            print(
                json.dumps(summarize(data), ensure_ascii=False, indent=2)[:3000]
            )
            print("-" * 70)


def main() -> int:
    args = [Path(item) for item in sys.argv[1:]]
    if not args:
        raw_dir = Path("datasets/raw/ndjson")
        args = sorted(raw_dir.glob("*.ndjson"))
        if not args:
            print(f"未找到 .ndjson 文件：{raw_dir.resolve()}")
            return 1

    for path in args:
        inspect(path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())