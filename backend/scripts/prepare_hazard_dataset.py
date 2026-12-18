"""把公开数据集整理为五类 YOLO 格式。

用法（在 backend 目录下）：
    ..\\.venv\\Scripts\\python.exe scripts\\prepare_hazard_dataset.py --raw datasets/raw --out datasets/hazard --val-ratio 0.2

原始数据放置：
    backend/datasets/raw/<任意名称>/
        data.yaml 或 classes.txt
        train/images + train/labels
        valid/images + valid/labels
        test/images + test/labels
    或
        images + labels

输出：
    backend/datasets/hazard/images/{train,val}
    backend/datasets/hazard/labels/{train,val}

说明：
1. 不同数据集类别顺序不同，本脚本按“类别名称”映射到五类，避免 ID 混淆；
2. 无法映射的类别跳过并统计；
3. 空标注文件会保留为负样本；
4. 文件名自动加数据集前缀，避免多个数据集重名覆盖。
"""

from __future__ import annotations

import argparse
import hashlib
import shutil
from pathlib import Path
from typing import Dict, List, Optional

CATEGORY_ORDER = ["trash", "damaged_bank", "sewage_outlet", "illegal_stack", "illegal_build"]
CATEGORY_INDEX = {name: index for index, name in enumerate(CATEGORY_ORDER)}

ALIASES: Dict[str, str] = {
    "trash": "trash",
    "garbage": "trash",
    "litter": "trash",
    "waste": "trash",
    "floating_waste": "trash",
    "floating_trash": "trash",
    "漂浮垃圾": "trash",
    "河道漂浮垃圾": "trash",
    "damaged_bank": "damaged_bank",
    "bank_damage": "damaged_bank",
    "damaged": "damaged_bank",
    "erosion": "damaged_bank",
    "crack": "damaged_bank",
    "堤岸破损": "damaged_bank",
    "岸坡破损": "damaged_bank",
    "sewage_outlet": "sewage_outlet",
    "outfall": "sewage_outlet",
    "sewage": "sewage_outlet",
    "drain": "sewage_outlet",
    "pipe": "sewage_outlet",
    "排污口": "sewage_outlet",
    "illegal_stack": "illegal_stack",
    "stack": "illegal_stack",
    "pile": "illegal_stack",
    "debris": "illegal_stack",
    "违规堆物": "illegal_stack",
    "岸边违规堆物": "illegal_stack",
    "illegal_build": "illegal_build",
    "building": "illegal_build",
    "construction": "illegal_build",
    "违规搭建": "illegal_build",
    "违建": "illegal_build",
    "河道违建": "illegal_build",
}


def normalize_category(name: str) -> Optional[str]:
    """把原始类别名归一为五类 code。"""
    key = (name or "").strip().lower().replace(" ", "_").replace("-", "_")
    if key in ALIASES:
        return ALIASES[key]
    for alias, code in ALIASES.items():
        if alias and alias in key:
            return code
    return None


def load_names(dataset: Path) -> Dict[int, str]:
    """读取 data.yaml 或 classes.txt 中的类别名。"""
    yaml_path = dataset / "data.yaml"
    if yaml_path.exists():
        try:
            import yaml

            data = yaml.safe_load(yaml_path.read_text(encoding="utf-8")) or {}
            names = data.get("names")
            if isinstance(names, dict):
                return {int(key): str(value) for key, value in names.items()}
            if isinstance(names, list):
                return {index: str(value) for index, value in enumerate(names)}
        except Exception as exc:
            print(f"[警告] 读取 {yaml_path} 失败：{exc}")

    classes = dataset / "classes.txt"
    if classes.exists():
        values = [line.strip() for line in classes.read_text(encoding="utf-8").splitlines()]
        return {index: value for index, value in enumerate(values) if value}
    return {}


def find_image_dirs(dataset: Path) -> List[Path]:
    return sorted(path for path in dataset.rglob("images") if path.is_dir())


def pick_split(images_dir: Path, dataset: Path, stem: str, val_ratio: float) -> str:
    """valid/test 直接进验证；train 与根 images 按比例/hash 划分。"""
    parent = images_dir.parent.name.lower()
    if parent in {"valid", "val", "test"}:
        return "val"
    if parent in {"train"}:
        return "train"
    bucket = int(hashlib.md5(stem.encode("utf-8")).hexdigest(), 16) % 100
    return "val" if bucket < int(val_ratio * 100) else "train"


def main() -> None:
    parser = argparse.ArgumentParser(description="整理公开数据集为五类 YOLO 格式")
    parser.add_argument("--raw", default="datasets/raw", help="原始数据集根目录")
    parser.add_argument("--out", default="datasets/hazard", help="目标数据集目录")
    parser.add_argument("--val-ratio", type=float, default=0.2, help="根 images 的验证集比例")
    args = parser.parse_args()

    raw_root = Path(args.raw)
    out_root = Path(args.out)
    if not raw_root.exists():
        raise SystemExit(f"原始数据集目录不存在：{raw_root.resolve()}")

    for split in ("train", "val"):
        (out_root / "images" / split).mkdir(parents=True, exist_ok=True)
        (out_root / "labels" / split).mkdir(parents=True, exist_ok=True)

    datasets = sorted(path for path in raw_root.iterdir() if path.is_dir())
    if not datasets:
        raise SystemExit(f"{raw_root.resolve()} 下没有数据集目录")

    total_images = 0
    total_boxes = 0
    skipped_images = 0
    unknown_names: Dict[str, int] = {}

    for dataset in datasets:
        names = load_names(dataset)
        if not names:
            print(f"[跳过] {dataset.name}：未找到 data.yaml 或 classes.txt")
            continue

        mapping: Dict[int, Optional[str]] = {
            index: normalize_category(name) for index, name in names.items()
        }
        for index, name in names.items():
            if mapping[index] is None:
                unknown_names[name] = unknown_names.get(name, 0) + 1

        image_dirs = find_image_dirs(dataset)
        if not image_dirs:
            print(f"[跳过] {dataset.name}：未找到 images 目录")
            continue

        for images_dir in image_dirs:
            labels_dir = images_dir.parent / "labels"
            if not labels_dir.exists():
                print(f"[跳过] {images_dir}：缺少同级 labels 目录")
                continue

            for image_path in sorted(images_dir.iterdir()):
                if image_path.suffix.lower() not in {".jpg", ".jpeg", ".png", ".bmp", ".webp"}:
                    continue

                label_path = labels_dir / f"{image_path.stem}.txt"
                if not label_path.exists():
                    skipped_images += 1
                    continue

                new_lines: List[str] = []
                original_lines = [
                    line.strip() for line in label_path.read_text(encoding="utf-8").splitlines() if line.strip()
                ]

                for line in original_lines:
                    parts = line.split()
                    if len(parts) < 5:
                        continue
                    class_id = int(float(parts[0]))
                    code = mapping.get(class_id)
                    if code is None:
                        continue
                    new_lines.append(
                        " ".join([str(CATEGORY_INDEX[code])] + parts[1:5])
                    )

                # 原本有框但全部被过滤：跳过，避免把正样本误当负样本
                if original_lines and not new_lines:
                    skipped_images += 1
                    continue

                split = pick_split(images_dir, dataset, image_path.stem, args.val_ratio)
                output_stem = f"{dataset.name}_{image_path.stem}"
                target_image = out_root / "images" / split / f"{output_stem}{image_path.suffix.lower()}"
                target_label = out_root / "labels" / split / f"{output_stem}.txt"

                shutil.copy2(image_path, target_image)
                target_label.write_text("\n".join(new_lines), encoding="utf-8")

                total_images += 1
                total_boxes += len(new_lines)

    print("=" * 60)
    print(f"已整理图片：{total_images} 张")
    print(f"已整理标注框：{total_boxes} 个")
    print(f"跳过（缺标注/类别不匹配）：{skipped_images} 张")
    if unknown_names:
        print("未映射类别（已跳过）：")
        for name, count in sorted(unknown_names.items(), key=lambda item: -item[1]):
            print(f"  {name} × {count}")
    print(f"输出目录：{out_root.resolve()}")
    print("下一步：检查 data.yaml，然后运行 scripts/train_hazard_yolo.py")
    print("=" * 60)


if __name__ == "__main__":
    main()