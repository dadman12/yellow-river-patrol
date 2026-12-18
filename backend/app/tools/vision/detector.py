"""YOLO11 单例加载与推理（FR-3.2、NFR-1.1、NFR-1.4、C-2）。

要点：
1. 懒加载 + 线程锁单例，避免每次提交重复加载权重；
2. 推理参数保留低置信目标（conf=0.20），支撑"疑似隐患"分流；
3. 单图解码/推理异常置 parse_status=failed，不影响其他照片；
4. CPU 显式指定，保证无 GPU 演示机行为一致。
"""

from __future__ import annotations

import threading
from pathlib import Path
from typing import Any, List

from app.core.config import settings
from app.core.logging import log_event
from app.models.entities import PhotoDetection, Target
from app.tools.vision import annotate
from app.tools.vision.mapping import to_category

_lock = threading.RLock()


class YoloDetector:
    """YOLO11 权重封装。"""

    provider_name = "yolo11n"

    def __init__(self) -> None:
        self._model: Any = None
        self._load_error = ""

    # ------------------------------------------------------------------
    # 模型加载
    # ------------------------------------------------------------------
    def _ensure_model(self) -> Any:
        """线程安全懒加载；失败时抛 RuntimeError 供上层降级。"""
        if self._model is not None:
            return self._model
        with _lock:
            if self._model is not None:
                return self._model
            try:
                from ultralytics import YOLO  # 延迟导入，缺少依赖时不影响其他模块
            except Exception as exc:
                raise RuntimeError("ultralytics 未安装，无法使用真实识别") from exc

            # 与识别工厂共用同一套权重选择逻辑：
            # 以前这里直接读 VISION_MODEL_PATH，会导致界面显示业务权重、实际却加载通用 COCO 权重
            from app.tools.vision.factory import _weight_path

            weight = _weight_path()
            if not Path(weight).exists():
                raise RuntimeError(f"YOLO 权重不存在：{weight}")

            self._model = YOLO(str(weight))
            log_event("model_loaded", "YOLO 权重加载完成", path=str(weight))
            return self._model

    def warmup(self) -> bool:
        """预热：加载权重并跑一次空推理（可选，缩短首单耗时）。"""
        try:
            self._ensure_model()
            return True
        except Exception as exc:
            self._load_error = str(exc)
            return False

    def is_ready(self) -> bool:
        """权重与依赖是否就绪（供 /meta 与启动自检）。"""
        try:
            self._ensure_model()
            return True
        except Exception as exc:
            self._load_error = str(exc)
            return False

    # ------------------------------------------------------------------
    # 推理
    # ------------------------------------------------------------------
    def detect_photo(self, image_path: str, record_id: str, seq: int) -> PhotoDetection:
        """单图推理并生成标注图。"""
        try:
            model = self._ensure_model()
            # ultralytics 模型实例不支持并发推理，串行化避免多请求互相踩踏
            with _lock:
                results = model.predict(
                    # 必须用绝对路径：ultralytics 对相对路径可能静默返回空列表
                    source=str(Path(image_path).resolve()),
                    imgsz=settings.vision.imgsz,
                    conf=0.20,          # 保留低置信目标，供疑似分流
                    iou=0.45,
                    max_det=50,
                    device="cpu",
                    verbose=False,
                )
        except Exception as exc:
            return PhotoDetection(
                photo_id=f"ph_{seq}",
                image_path=image_path,
                parse_status="failed",
                parse_note=f"识别失败：{exc}",
            )

        if not results:
            return PhotoDetection(
                photo_id=f"ph_{seq}",
                image_path=image_path,
                parse_status="failed",
                parse_note="模型未返回识别结果",
            )

        result = results[0]
        width, height = int(result.orig_shape[1]), int(result.orig_shape[0])
        names = getattr(result, "names", {}) or {}
        targets: List[Target] = []

        for box in getattr(result, "boxes", []):
            class_id = int(box.cls[0])
            confidence = round(float(box.conf[0]), 2)
            raw_name = str(names.get(class_id, class_id))
            category = to_category(class_id, raw_name)
            if not category:
                continue  # 未映射类别丢弃（AC-3.1-a）
            coords = [float(v) for v in box.xyxy[0].tolist()]
            area = max(0.0, (coords[2] - coords[0]) * (coords[3] - coords[1]))
            targets.append(
                Target(
                    class_id=class_id,
                    category=category,
                    confidence=confidence,
                    bbox=coords,
                    area_ratio=round(min(area / float(width * height), 1.0), 3),
                )
            )

        annotated_path = annotate.render(image_path, targets, record_id, seq)
        return PhotoDetection(
            photo_id=f"ph_{seq}",
            image_path=image_path,
            annotated_path=annotated_path,
            width=width,
            height=height,
            parse_status="ok",
            targets=targets,
        )