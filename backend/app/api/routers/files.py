"""文件访问接口（FR-2.4、FR-7.6、NFR-4.1）。

安全约束：kind 白名单、文件名白名单、解析后必须落在 storage 根目录内；
缺失图片返回占位图并附 X-Photo-Missing: true，避免详情页整体失败。
视频使用 FileResponse，支持浏览器 Range 请求（进度拖动）。
"""

from __future__ import annotations

import re
from pathlib import Path

from fastapi import APIRouter, Response
from fastapi.responses import FileResponse

from app.core.config import settings
from app.core.constants import FILE_KINDS
from app.core.errors import BizError
from app.tools.store import repository
from app.tools.vision.annotate import placeholder_path

router = APIRouter(prefix="/files", tags=["files"])

_SAFE_NAME = re.compile(r"^[A-Za-z0-9_.-]+$")

_VIDEO_MEDIA = {
    ".webm": "video/webm",
    ".mov": "video/quicktime",
    ".m4v": "video/x-m4v",
    ".mp4": "video/mp4",
}


def _placeholder_response() -> Response:
    path = Path(placeholder_path())
    return Response(
        content=path.read_bytes(),
        media_type="image/jpeg",
        headers={"X-Photo-Missing": "true"},
    )


@router.get("/{kind}/{record_id}/{file_name}")
async def get_file(kind: str, record_id: str, file_name: str) -> Response:
    """返回原图 / 标注图 / 视频 / 导出件。"""
    if kind not in FILE_KINDS:
        raise BizError("VALIDATION_ERROR", "文件类型不合法")
    if not _SAFE_NAME.match(file_name) or ".." in file_name:
        raise BizError("VALIDATION_ERROR", "文件名不合法")

    if not repository.get_record_row(record_id):
        raise BizError("RECORD_NOT_FOUND")

    record = repository.get_record(record_id)
    stem = Path(file_name).stem

    target: Path | None = None
    if kind == "original":
        for photo in record.get("photos", []):
            if str(photo.get("seq")) == stem and photo.get("original_path"):
                target = Path(photo["original_path"])
                break
    elif kind == "annotated":
        for photo in record.get("photos", []):
            if str(photo.get("seq")) == stem and photo.get("annotated_path"):
                target = settings.resolve_path(photo["annotated_path"])
                break
    elif kind == "video":
        for video in record.get("videos", []):
            suffix = Path(video.get("original_path") or "").suffix.lower() or ".mp4"
            if file_name == f"{video.get('video_id')}{suffix}":
                target = Path(video["original_path"])
                break
    else:  # exports：仅允许导出目录下的文件
        candidate = settings.storage.exports / file_name
        target = candidate if candidate.exists() else None

    if target is None or not target.exists():
        if kind == "video":
            raise BizError("RECORD_NOT_FOUND", "视频文件不存在")
        return _placeholder_response()

    # 路径穿越二次校验：解析后必须仍在 storage 根目录内
    resolved = target.resolve()
    storage_root = settings.storage.root.resolve()
    if storage_root not in resolved.parents and resolved != storage_root:
        raise BizError("VALIDATION_ERROR", "文件路径不合法")

    if kind == "exports":
        return Response(content=resolved.read_bytes(), media_type="application/octet-stream")

    if kind == "video":
        media_type = _VIDEO_MEDIA.get(resolved.suffix.lower(), "video/mp4")
        return FileResponse(str(resolved), media_type=media_type)

    media_type = "image/jpeg" if resolved.suffix.lower() in {".jpg", ".jpeg"} else "image/png"
    return Response(content=resolved.read_bytes(), media_type=media_type)