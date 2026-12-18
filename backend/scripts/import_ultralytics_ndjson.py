"""把 Ultralytics HUB 导出的 NDJSON 下载并转换为单类 trash YOLO 数据集。

原始文件（已有）：
    backend/datasets/raw/ndjson/river-flow-trash.ndjson
    backend/datasets/raw/ndjson/river-floatdst1304.ndjson

输出：
    backend/datasets/trash_bin/
    ├─ images/train/*.jpg
    ├─ images/val/*.jpg
    ├─ labels/train/*.txt
    ├─ labels/val/*.txt
    └─ data.yaml          names: {0: trash}

用法（在 backend 目录下）：
    # 先下载每个数据集各 100 张，验证网络与格式
    ..\\.venv\\Scripts\\python.exe scripts\\import_ultralytics_ndjson.py --limit 100

    # 全量下载（约 9900 张、600MB，耗时取决于网络）
    ..\\.venv\\Scripts\\python.exe scripts\\import_ultralytics_ndjson.py --workers 8

说明：
1. NDJSON 第一行是数据集元信息（class_names），后续每行是一张图片；
2. boxes 格式为 [class_id, cx, cy, w, h]，已是归一化坐标，直接写 YOLO txt；
3. bottle / milk-box / plastic-bag / plastic-garbage / ball 归为 trash；
   branch / grass / leaf 属于自然漂浮物，默认丢弃（可用 --keep-natural 保留）；
4. 图片 URL 为签名 CDN 链接，过期需重新导出 NDJSON；
5. 原 split 为 test/valid 的进入 val；若没有 train，则自动按 80/20 重新划分。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import httpx

RAW_DIR = Path("datasets/raw/ndjson")
OUT_DIR = Path("datasets/trash_bin")

TRASH_NAMES = {
    "bottle",
    "milk-box",
    "milk_box",
    "plastic-bag",
    "plastic_bag",
    "plastic-garbage",
    "plastic_garbage",
    "ball",
    "trash",
    "garbage",
    "waste",
    "litter",
}
NATURAL_NAMES = {"branch", "grass", "leaf"}


def normalize_name(raw: str) -> str:
    return (raw or "").strip().lower().replace(" ", "_")


def map_class(raw: str, keep_natural: bool) -> Optional[int]:
    """返回 YOLO 类别 id；0 表示 trash，None 表示丢弃。"""
    name = normalize_name(raw)
    if name in TRASH_NAMES:
        return 0
    if name in NATURAL_NAMES:
        return 0 if keep_natural else None
    return None


def parse_ndjson(path: Path, keep_natural: bool, limit: int) -> List[Tuple[dict, List[str]]]:
    """解析单个 NDJSON，返回 (图片行, YOLO 标注行) 列表。"""
    rows: List[Tuple[dict, List[str]]] = []
    lines = path.read_text(encoding="utf-8").splitlines()
    if not lines:
        return rows

    meta = json.loads(lines[0])
    class_names: Dict[int, str] = {
        int(key): str(value) for key, value in (meta.get("class_names") or {}).items()
    }
    print(f"[数据集] {meta.get('name', path.stem)}，类别：{class_names}")

    for line in lines[1:]:
        if limit and len(rows) >= limit:
            break
        line = line.strip()
        if not line:
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            continue
        if row.get("type") != "image":
            continue

        annotations = (row.get("annotations") or {}).get("boxes") or []
        yolo_lines: List[str] = []

        for box in annotations:
            if not isinstance(box, list) or len(box) < 5:
                continue
            class_id = int(float(box[0]))
            class_name = class_names.get(class_id, "")
            mapped = map_class(class_name, keep_natural)
            if mapped is None:
                continue
            cx, cy, width, height = [float(value) for value in box[1:5]]
            if not all(0.0 <= value <= 1.0 for value in (cx, cy, width, height)):
                continue
            if width <= 0 or height <= 0:
                continue
            yolo_lines.append(f"{mapped} {cx:.6f} {cy:.6f} {width:.6f} {height:.6f}")

        # 没有可用框的图片不下载，避免变成无意义负样本
        if yolo_lines:
            rows.append((row, yolo_lines))

    return rows


def pick_split(row: dict, resplit: bool, stem: str) -> str:
    if resplit:
        bucket = int(hashlib.md5(stem.encode("utf-8")).hexdigest(), 16) % 100
        return "val" if bucket < 20 else "train"
    original = str(row.get("split") or "train").lower()
    return "train" if original == "train" else "val"


def download_one(
    client: httpx.Client,
    url: str,
    image_path: Path,
    label_path: Path,
    yolo_lines: List[str],
) -> bool:
    if image_path.exists() and image_path.stat().st_size > 0:
        label_path.write_text("\n".join(yolo_lines), encoding="utf-8")
        return True

    try:
        response = client.get(url, follow_redirects=True, timeout=60)
        response.raise_for_status()
        if not response.content:
            return False
        image_path.parent.mkdir(parents=True, exist_ok=True)
        image_path.write_bytes(response.content)
        label_path.write_text("\n".join(yolo_lines), encoding="utf-8")
        return True
    except Exception:
        return False


def main() -> int:
    parser = argparse.ArgumentParser(description="转换 Ultralytics HUB NDJSON 为单类 trash 数据集")
    parser.add_argument("--raw", default=str(RAW_DIR), help="NDJSON 目录")
    parser.add_argument("--out", default=str(OUT_DIR), help="输出目录")
    parser.add_argument("--limit", type=int, default=0, help="每个数据集最多处理多少张（0=全部）")
    parser.add_argument("--workers", type=int, default=8, help="下载并发数")
    parser.add_argument("--keep-natural", action="store_true", help="把树枝/水草/树叶也归为 trash")
    parser.add_argument("--resplit", action="store_true", help="忽略原 split，按 80/20 重新划分")
    args = parser.parse_args()

    raw_dir = Path(args.raw)
    out_dir = Path(args.out)
    ndjson_files = sorted(raw_dir.glob("*.ndjson"))
    if not ndjson_files:
        print(f"未找到 NDJSON 文件：{raw_dir.resolve()}")
        return 1

    # 1. 解析并统计原 split
    all_rows: List[Tuple[dict, List[str]]] = []
    for path in ndjson_files:
        rows = parse_ndjson(path, args.keep_natural, args.limit)
        print(f"  可用图片：{len(rows)} 张")
        all_rows.extend(rows)

    if not all_rows:
        print("没有可转换的图片（检查类别映射或标注）")
        return 1

    original_train = sum(1 for row, _ in all_rows if str(row.get("split", "")).lower() == "train")
    resplit = args.resplit or original_train == 0
    if resplit:
        print("[划分] 原数据没有 train 或指定了 --resplit，按 80/20 重新划分")

    for split in ("train", "val"):
        (out_dir / "images" / split).mkdir(parents=True, exist_ok=True)
        (out_dir / "labels" / split).mkdir(parents=True, exist_ok=True)

    # 2. 下载并写标注
    downloaded = 0
    failed = 0
    client = httpx.Client(headers={"User-Agent": "huanghe-patrol-dataset/1.0"})

    with ThreadPoolExecutor(max_workers=max(1, args.workers)) as executor:
        futures = []
        for index, (row, yolo_lines) in enumerate(all_rows):
            url = str(row.get("url") or "")
            file_name = str(row.get("file") or f"image_{index}.jpg")
            if not url:
                continue

            split = pick_split(row, resplit, file_name)
            suffix = Path(file_name).suffix.lower() or ".jpg"
            target_stem = f"{raw_dir.name}_{index:06d}_{Path(file_name).stem}"[:120]
            image_path = out_dir / "images" / split / f"{target_stem}{suffix}"
            label_path = out_dir / "labels" / split / f"{target_stem}.txt"
            futures.append(
                executor.submit(download_one, client, url, image_path, label_path, yolo_lines)
            )

        for count, future in enumerate(as_completed(futures), start=1):
            if future.result():
                downloaded += 1
            else:
                failed += 1
            if count % 100 == 0:
                print(f"  进度 {count} / {len(futures)}，成功 {downloaded}，失败 {failed}")

    client.close()

    # 3. 写单类 data.yaml
    yaml_path = out_dir / "data.yaml"
    yaml_path.write_text(
        "path: datasets/trash_bin\n"
        "train: images/train\n"
        "val: images/val\n"
        "names:\n"
        "  0: trash\n",
        encoding="utf-8",
    )

    train_count = len(list((out_dir / "images" / "train").glob("*")))
    val_count = len(list((out_dir / "images" / "val").glob("*")))

    print("=" * 60)
    print(f"下载成功：{downloaded} 张，失败：{failed} 张")
    print(f"训练集：{train_count} 张，验证集：{val_count} 张")
    print(f"输出目录：{out_dir.resolve()}")
    print(f"数据配置：{yaml_path.resolve()}")
    print("下一步：")
    print(f"  ..\\.venv\\Scripts\\python.exe scripts\\train_hazard_yolo.py --data {yaml_path} --epochs 50 --device cpu")
    print("=" * 60)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())