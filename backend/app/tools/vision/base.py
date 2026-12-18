"""识别能力协议与结果模型（FR-3.2、NFR-5.1）。

编排层只依赖本模块声明的 `VisionProvider.detect_photo`，
真实 YOLO 实现与 mock 实现可以互换（四层可替换）。
"""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from app.models.entities import PhotoDetection, Target

__all__ = ["Target", "PhotoDetection", "VisionProvider"]


@runtime_checkable
class VisionProvider(Protocol):
    """视觉识别提供方协议。"""

    def detect_photo(self, image_path: str, record_id: str, seq: int) -> PhotoDetection:
        """对单张照片执行识别并生成标注图。

        输入：原图绝对路径、记录标识、照片序号
        输出：PhotoDetection（含目标列表、标注图路径、解析状态）
        业务含义：把"加载—推理—归一—绘制"封装为一个稳定动作。
        """
        ...

    def is_ready(self) -> bool:
        """返回当前实现是否可用（影响 /meta.capabilities.vision.ready）。"""
        ...