"""校验权重类别是否为五类业务隐患。

用法（在 backend 目录下）：
    ..\\.venv\\Scripts\\python.exe scripts\\check_hazard_weight.py models\\hazard_yolo11.pt
"""

from __future__ import annotations

import sys
from pathlib import Path

EXPECTED = {"trash", "damaged_bank", "sewage_outlet", "illegal_stack", "illegal_build"}


def main() -> int:
    target = Path(sys.argv[1] if len(sys.argv) > 1 else "models/hazard_yolo11.pt")
    if not target.exists():
        print(f"[失败] 权重不存在：{target.resolve()}")
        return 1

    from ultralytics import YOLO

    model = YOLO(str(target))
    names = {int(key): str(value) for key, value in (getattr(model, "names", {}) or {}).items()}
    print(f"权重：{target}")
    print(f"类别数：{len(names)}")
    for class_id, name in sorted(names.items()):
        print(f"  {class_id}: {name}")

    actual = set(names.values())
    missing = EXPECTED - actual
    if missing:
        print(f"[不匹配] 缺少业务类别：{sorted(missing)}")
        print("当前权重无法直接输出五类隐患，仍会走 mock 或空结果。")
        return 2

    print("[通过] 五类业务类别齐全，可设置 VISION_PROVIDER=yolo 使用真实推理。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())