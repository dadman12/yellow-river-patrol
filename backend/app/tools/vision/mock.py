"""演示用模拟识别实现（NFR-5.1、SC-4、D-4）。

用途：演示机无法安装 torch/ultralytics 或缺少权重时，仍可跑通完整链路。
约定：按文件名关键字返回确定性结果，保证演示可复现；
结果结构与真实实现完全一致（同一个 PhotoDetection）。
"""

from __future__ import annotations

import uuid
from pathlib import Path
from typing import List, Tuple

from PIL import Image

from app.models.entities import PhotoDetection, Target
from app.tools.vision import annotate

# 文件名关键字 -> (类别, 置信度, 目标数量, 单目标面积占比, 位置描述)
_RULES: List[Tuple[Tuple[str, ...], str, float, int, float, str]] = [
    (
        ("outfall", "pipe", "sewage", "排污"),
        "排污口",
        0.87,
        1,
        0.04,
        "画面右侧河岸排水口处",
    ),
    (
        ("bank", "crack", "damage", "堤岸", "破损"),
        "堤岸破损",
        0.79,
        1,
        0.22,
        "画面下方近岸堤坡",
    ),
    (
        ("trash", "garbage", "floating", "漂浮", "垃圾"),
        "河道漂浮垃圾",
        0.72,
        5,
        0.02,
        "画面中部水面",
    ),
    (
        ("stack", "pile", "debris", "堆物", "堆放"),
        "岸边违规堆物",
        0.64,
        1,
        0.06,
        "画面左岸滩地",
    ),
    (
        ("build", "construction", "违建", "搭建"),
        "河道违建",
        0.69,
        1,
        0.11,
        "画面远岸滩地",
    ),
    (
        ("lowconf", "suspect", "疑似"),
        "岸边违规堆物",
        0.32,
        1,
        0.03,
        "画面边缘（低置信）",
    ),
    (
        ("empty", "clean", "空景", "无隐患"),
        "",
        0.0,
        0,
        0.0,
        "",
    ),
]

_DEFAULT = ("河道漂浮垃圾", 0.66, 3, 0.02, "画面中部水面")


class MockDetector:
    """基于文件名约定的确定性识别器。"""

    provider_name = "mock"

    def __init__(self) -> None:
        self._ready = True

    def is_ready(self) -> bool:
        return self._ready

    def _pick(self, image_path: str) -> Tuple[str, float, int, float, str]:
        name = Path(image_path).name.lower()
        for keywords, category, confidence, count, ratio, position in _RULES:
            if any(keyword in name for keyword in keywords):
                return category, confidence, count, ratio, position
        return _DEFAULT

    def detect_photo(self, image_path: str, record_id: str, seq: int) -> PhotoDetection:
        """按文件名返回预设检测结果，并生成带框标注图。"""
        path = Path(image_path)
        try:
            with Image.open(path) as image:
                width, height = image.size
        except Exception as exc:  # 损坏图片：标记失败但不中断链路
            return PhotoDetection(
                photo_id=f"ph_{seq}",
                image_path=str(path),
                parse_status="failed",
                parse_note=f"图片解析失败：{exc}",
            )

        category, confidence, count, ratio, position = self._pick(image_path)
        targets: List[Target] = []
        if category and count > 0:
            # 堤岸破损按"大面积"绘制，覆盖面积占比阈值场景；其余类别用常规框
            if category == "堤岸破损":
                box_w = int(width * 0.52)
                box_h = int(height * 0.32)
            else:
                box_w = int(width * 0.28)
                box_h = int(height * 0.22)
            for index in range(count):
                # 沿画面对角线均匀排布，避免框完全重叠，便于人工查看
                offset_x = int(width * 0.08) + index * int(width * 0.12)
                offset_y = int(height * 0.18) + index * int(height * 0.09)
                x1 = min(offset_x, width - box_w - 4)
                y1 = min(offset_y, height - box_h - 4)
                x2 = max(x1 + 8, min(x1 + box_w, width - 2))
                y2 = max(y1 + 8, min(y1 + box_h, height - 2))
                targets.append(
                    Target(
                        class_id=hash(category) % 5,
                        category=category,
                        confidence=round(max(confidence - index * 0.03, 0.25), 2),
                        bbox=[float(x1), float(y1), float(x2), float(y2)],
                        area_ratio=round(((x2 - x1) * (y2 - y1)) / float(width * height), 3),
                    )
                )

        annotated_path = annotate.render(str(path), targets, record_id, seq)
        return PhotoDetection(
            photo_id=f"ph_{seq}",
            image_path=str(path),
            annotated_path=annotated_path,
            width=width,
            height=height,
            parse_status="ok",
            targets=targets,
        )


def mock_hazard_id() -> str:
    return f"hz_{uuid.uuid4().hex[:8]}"