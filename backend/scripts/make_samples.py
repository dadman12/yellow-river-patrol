"""生成演示样例照片（NFR-6.4、T3.6/T10.2）。

用途：比赛现场无真实巡护照片时，用合成样例覆盖五类隐患 + 空景 + 低置信样例。
说明：样例仅用于演示链路，不代表真实检测精度。
"""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw

SAMPLES_DIR = Path(__file__).resolve().parents[1] / "samples"

# (文件名, 主色调, 目标类型)
SAMPLES = [
    ("outfall_01.jpg", (58, 96, 120), "outfall"),
    ("bank_damage_01.jpg", (110, 92, 66), "bank"),
    ("floating_trash_01.jpg", (52, 88, 104), "trash"),
    ("illegal_stack_01.jpg", (96, 104, 78), "stack"),
    ("illegal_build_01.jpg", (92, 100, 112), "build"),
    ("empty_01.jpg", (70, 110, 130), "empty"),
    ("lowconf_suspect_01.jpg", (84, 104, 96), "lowconf"),
]


def _draw_scene(draw: ImageDraw.ImageDraw, width: int, height: int, tint: tuple, kind: str) -> None:
    """绘制水面 / 岸线 / 目标示意。"""
    # 天空
    draw.rectangle([0, 0, width, int(height * 0.28)], fill=(176, 196, 210))
    # 远岸
    draw.rectangle([0, int(height * 0.28), width, int(height * 0.38)], fill=(122, 128, 92))
    # 水面
    draw.rectangle([0, int(height * 0.38), width, height], fill=tint)
    for y in range(int(height * 0.42), height, 26):
        draw.line([(0, y), (width, y)], fill=(tint[0] + 18, tint[1] + 18, tint[2] + 18), width=2)

    if kind == "outfall":
        draw.rectangle([width - 210, int(height * 0.52), width - 150, int(height * 0.64)], fill=(60, 60, 62))
        draw.polygon(
            [(width - 150, int(height * 0.56)), (width - 60, int(height * 0.60)), (width - 150, int(height * 0.63))],
            fill=(42, 46, 44),
        )
    elif kind == "bank":
        draw.polygon(
            [(0, height), (0, int(height * 0.62)), (int(width * 0.30), int(height * 0.58)), (int(width * 0.42), height)],
            fill=(150, 126, 92),
        )
        draw.line(
            [(int(width * 0.12), int(height * 0.66)), (int(width * 0.34), int(height * 0.70))],
            fill=(70, 58, 44),
            width=8,
        )
    elif kind == "trash":
        for index in range(18):
            x = 40 + (index * 61) % (width - 80)
            y = int(height * 0.46) + (index * 37) % int(height * 0.46)
            draw.ellipse([x, y, x + 16, y + 9], fill=(226, 228, 224))
    elif kind == "stack":
        draw.rectangle([40, int(height * 0.58), 240, int(height * 0.72)], fill=(128, 116, 96))
        draw.rectangle([70, int(height * 0.52), 200, int(height * 0.60)], fill=(150, 140, 118))
        draw.rectangle([250, int(height * 0.62), 330, int(height * 0.74)], fill=(96, 104, 112))
    elif kind == "build":
        draw.rectangle([int(width * 0.55), int(height * 0.46), int(width * 0.80), int(height * 0.62)], fill=(150, 148, 138))
        draw.polygon(
            [(int(width * 0.53), int(height * 0.46)), (int(width * 0.68), int(height * 0.38)), (int(width * 0.82), int(height * 0.46))],
            fill=(92, 88, 84),
        )
    elif kind == "lowconf":
        draw.rectangle([int(width * 0.06), int(height * 0.66), int(width * 0.20), int(height * 0.78)], fill=(120, 116, 102))


def main() -> int:
    SAMPLES_DIR.mkdir(parents=True, exist_ok=True)
    for file_name, tint, kind in SAMPLES:
        width, height = 960, 540
        image = Image.new("RGB", (width, height), tint)
        draw = ImageDraw.Draw(image)
        _draw_scene(draw, width, height, tint, kind)
        image.save(SAMPLES_DIR / file_name, "JPEG", quality=90)
        print(f"已生成 {file_name}")
    print(f"共 {len(SAMPLES)} 张样例，目录：{SAMPLES_DIR}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())