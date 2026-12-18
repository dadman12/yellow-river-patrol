"""五类隐患 YOLO11 微调训练脚本。

背景：
    当前 backend/models/yolo11n.pt 为 COCO 80 类通用权重，无法识别
    漂浮垃圾、堤岸破损、排污口、违规堆物、违建五类业务目标，
    因此系统会回落到 mock 演示识别。要获得真实、准确的结果，必须用
    本项目数据微调一个五类权重。

数据准备（相对 backend/）：
    datasets/hazard/images/train/*.jpg
    datasets/hazard/images/val/*.jpg
    datasets/hazard/labels/train/*.txt
    datasets/hazard/labels/val/*.txt
    标注格式：YOLO txt（class x_center y_center width height，归一化）
    类别：0 trash / 1 damaged_bank / 2 sewage_outlet / 3 illegal_stack / 4 illegal_build

用法（在 backend 目录下）：
    ..\\.venv\\Scripts\\python.exe scripts\\train_hazard_yolo.py --epochs 100

训练完成后：
    best.pt 位于 runs/hazard/train/weights/best.pt
    复制为 backend/models/hazard_yolo11.pt
    设置环境变量：
        VISION_MODEL_PATH=backend/models/hazard_yolo11.pt
        VISION_PROVIDER=yolo
    重启后端；/api/v1/meta 中的 provider 应变为 yolo11。
"""

from __future__ import annotations

import argparse
from pathlib import Path


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="训练五类隐患 YOLO11 权重")
    parser.add_argument("--data", default="datasets/hazard/data.yaml", help="数据集配置")
    parser.add_argument("--model", default="yolo11n.pt", help="基础权重")
    parser.add_argument("--epochs", type=int, default=100, help="训练轮数")
    parser.add_argument("--imgsz", type=int, default=640, help="输入尺寸")
    parser.add_argument("--batch", type=int, default=8, help="批大小（CPU 建议 4～8）")
    parser.add_argument("--device", default="cpu", help="cpu / 0（GPU 编号）")
    parser.add_argument("--project", default="runs/hazard", help="输出目录")
    parser.add_argument("--name", default="train", help="实验名称")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    data_path = Path(args.data)
    if not data_path.exists():
        raise SystemExit(f"数据集配置不存在：{data_path.resolve()}")

    from ultralytics import YOLO

    model = YOLO(args.model)
    results = model.train(
        data=str(data_path),
        epochs=args.epochs,
        imgsz=args.imgsz,
        batch=args.batch,
        device=args.device,
        project=args.project,
        name=args.name,
        patience=20,
        workers=2,
    )

    save_dir = Path(getattr(results, "save_dir", Path(args.project) / args.name))
    best = save_dir / "weights" / "best.pt"
    print("=" * 60)
    print(f"训练完成，输出目录：{save_dir}")
    print(f"最佳权重：{best}")
    print("下一步：")
    print(f"  1. 复制 {best} 到 backend/models/hazard_yolo11.pt")
    print("  2. 设置 VISION_MODEL_PATH=backend/models/hazard_yolo11.pt")
    print("  3. 设置 VISION_PROVIDER=yolo（或 auto）")
    print("  4. 重启后端，访问 /api/v1/meta 确认 provider=yolo11")
    print("=" * 60)


if __name__ == "__main__":
    main()