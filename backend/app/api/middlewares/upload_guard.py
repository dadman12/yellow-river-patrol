"""上传守卫：字段校验、照片数量/格式/大小校验、落盘（FR-1.1～FR-1.7、FR-2.1、FR-2.2）。

关键约束：
1. 巡护人 2～20 字符且非全空白；点位 2～50；备注 ≤500；
2. 照片 1～3 张；按文件头魔数判定真实类型（不仅看扩展名）；
3. 超限文件不落盘；错误提示语与需求原文一致。
"""

from __future__ import annotations

import uuid
from pathlib import Path
from typing import Dict, List

from fastapi import UploadFile

from app.core.config import settings
from app.core.errors import BizError

_MAGIC_JPEG = b"\xff\xd8\xff"
_MAGIC_PNG = b"\x89PNG\r\n\x1a\n"


def validate_text_fields(inspector: str, location: str, remark: str) -> None:
    """校验三项表单字段，首错即抛（带字段定位提示）。"""
    inspector = (inspector or "").strip()
    location = (location or "").strip()
    remark = remark or ""

    if not inspector:
        raise BizError("VALIDATION_ERROR", "请填写巡护人")
    if len(inspector) < 2:
        raise BizError("VALIDATION_ERROR", "巡护人长度不得少于 2 个字符")
    if len(inspector) > 20:
        raise BizError("VALIDATION_ERROR", "巡护人长度不得超过 20 个字符")
    if not location:
        raise BizError("VALIDATION_ERROR", "请填写巡护点位")
    if len(location) < 2:
        raise BizError("VALIDATION_ERROR", "巡护点位长度不得少于 2 个字符")
    if len(location) > 50:
        raise BizError("VALIDATION_ERROR", "巡护点位长度不得超过 50 个字符")
    if len(remark) > 500:
        raise BizError("VALIDATION_ERROR", "备注不得超过 500 字")


def _detect_type(head: bytes) -> str:
    """按文件头魔数判定图片类型；非 JPG/PNG 返回空串。"""
    if head.startswith(_MAGIC_JPEG):
        return "jpg"
    if head.startswith(_MAGIC_PNG):
        return "png"
    return ""


async def save_uploads(files: List[UploadFile], record_id: str) -> List[Dict[str, object]]:
    """校验并保存照片，返回照片元数据列表。

    输入：上传文件列表、记录标识
    输出：[{file_name, original_path, width, height}]
    业务含义：先落盘再建记录，保证详情页可立即访问原图。
    """
    if not files:
        raise BizError("PHOTO_REQUIRED")
    if len(files) > settings.vision.max_photos:
        raise BizError("PHOTO_COUNT_EXCEEDED")

    target_dir = settings.storage.uploads / record_id
    target_dir.mkdir(parents=True, exist_ok=True)

    max_bytes = settings.vision.max_file_mb * 1024 * 1024
    saved: List[Dict[str, object]] = []

    for index, upload in enumerate(files, start=1):
        content = await upload.read()
        if len(content) > max_bytes:
            # 超限文件不落盘
            raise BizError("PHOTO_TOO_LARGE")

        image_type = _detect_type(content[:16])
        if not image_type:
            raise BizError("PHOTO_FORMAT_UNSUPPORTED")

        # 保留原始文件名词干：mock 识别按文件名约定返回确定性结果，
        # 真实场景亦便于人工核对"第几张照片对应哪个文件"。
        raw_name = Path(upload.filename or f"{index}.jpg").name
        stem = Path(raw_name).stem or str(index)
        file_path = target_dir / f"{index}_{stem}.{image_type}"
        file_path.write_bytes(content)

        width = height = None
        try:
            from PIL import Image

            with Image.open(file_path) as image:
                width, height = image.size
        except Exception:
            # 内容无法解码：交由识别节点标记解析失败，这里不阻断受理
            pass

        saved.append(
            {
                "file_name": upload.filename or f"{index}.jpg",
                "original_path": str(file_path),
                "width": width,
                "height": height,
            }
        )

    return saved


_VIDEO_SUFFIXES = {".mp4", ".webm", ".mov", ".m4v"}


async def save_video(upload: UploadFile, record_id: str) -> Dict[str, object]:
    """保存现场短视频，返回视频元数据。

    限制：MP4/WebM/MOV，大小不超过 VISION_MAX_VIDEO_MB；
    时长由 OpenCV 读取，读取失败记 0，不阻断受理。
    """
    suffix = Path(upload.filename or "").suffix.lower()
    if suffix not in _VIDEO_SUFFIXES:
        raise BizError("PHOTO_FORMAT_UNSUPPORTED", "仅支持 MP4/WebM/MOV 格式视频")

    content = await upload.read()
    if not content:
        raise BizError("VALIDATION_ERROR", "视频文件为空")

    max_mb = settings.vision.max_video_mb
    if len(content) > max_mb * 1024 * 1024:
        raise BizError("PHOTO_TOO_LARGE", f"视频不得超过 {max_mb}MB")

    video_id = f"vid_{uuid.uuid4().hex[:12]}"
    target_dir = settings.storage.root / "videos" / record_id
    target_dir.mkdir(parents=True, exist_ok=True)
    target_path = target_dir / f"{video_id}{suffix}"
    target_path.write_bytes(content)

    duration = 0.0
    try:
        import cv2

        capture = cv2.VideoCapture(str(target_path))
        fps = capture.get(cv2.CAP_PROP_FPS) or 0
        frames = capture.get(cv2.CAP_PROP_FRAME_COUNT) or 0
        capture.release()
        if fps > 0 and frames > 0:
            duration = round(float(frames) / float(fps), 1)
    except Exception:
        duration = 0.0

    return {
        "video_id": video_id,
        "file_name": upload.filename or f"{video_id}{suffix}",
        "original_path": str(target_path),
        "size_bytes": len(content),
        "duration_seconds": duration,
    }


def validate_photos_exist(record: Dict) -> bool:
    """检查记录的照片文件是否仍在（导出/归档前使用）。"""
    for photo in record.get("photos", []):
        path = photo.get("original_path")
        if path and not Path(str(path)).exists():
            return False
    return True