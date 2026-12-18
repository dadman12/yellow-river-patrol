"""实况视频逐帧检测接口（演示）。

流程：
    前端从摄像头或本地视频抓取一帧（JPEG） → 本接口临时落盘 →
    复用现有视觉实现推理 → 复用风险规则引擎分级 →
    返回目标框与风险结果 → 删除临时文件与标注图。

说明：
1. 不写入巡护记录、不生成工单，仅用于实时预览；
2. 每帧临时文件与标注图推理后立即清理，避免磁盘堆积；
3. 当视觉实现为 mock（演示模式）时，按帧序号轮换文件名关键字，
   在无五类微调权重时也能演示五类隐患的动态识别效果；
4. 接入五类权重后（VISION_PROVIDER=auto 自动切换），直接输出真实检测结果。
"""

from __future__ import annotations

import asyncio
import shutil
import time
import uuid
from pathlib import Path

from fastapi import APIRouter, File, Form, UploadFile
from PIL import Image, UnidentifiedImageError

from app.api.schemas.common import ok
from app.core.errors import BizError
from app.tools.risk.engine import grade
from app.tools.vision.factory import get_vision_provider
from app.core.config import settings

router = APIRouter(prefix="/live", tags=["live"])

# 单帧体积上限（前端抓帧约 100～300KB）
_MAX_FRAME_BYTES = 4 * 1024 * 1024

# mock 演示用的关键字轮换：排污口、漂浮垃圾、堤岸破损、违规堆物、违建、无隐患
_DEMO_KEYWORDS = ("outfall", "trash", "bank", "stack", "build", "empty")

_JPEG_MAGIC = b"\xff\xd8\xff"
_PNG_MAGIC = b"\x89PNG\r\n\x1a\n"


def _check_frame(content: bytes) -> str:
    """校验帧数据并返回扩展名。"""
    if not content:
        raise BizError("PHOTO_REQUIRED", "未接收到视频帧")
    if len(content) > _MAX_FRAME_BYTES:
        raise BizError("PHOTO_TOO_LARGE", "视频帧不得超过 4MB")

    if content.startswith(_JPEG_MAGIC):
        suffix = ".jpg"
    elif content.startswith(_PNG_MAGIC):
        suffix = ".png"
    else:
        raise BizError("PHOTO_FORMAT_UNSUPPORTED", "视频帧仅支持 JPG/PNG")

    import io

    try:
        with Image.open(io.BytesIO(content)) as image:
            image.verify()
    except (UnidentifiedImageError, OSError) as exc:
        raise BizError("PHOTO_FORMAT_UNSUPPORTED", "视频帧解码失败") from exc

    return suffix


@router.post("/detect", summary="实况视频逐帧检测")
async def detect_live_frame(
    file: UploadFile = File(..., description="前端抓取的视频帧（JPEG/PNG）"),
    frame_seq: int = Form(0, description="帧序号，用于演示模式轮换与前端对齐"),
    vision_mode: str = Form("", description="本次识别使用的模型，留空则用当前默认"),
) -> dict:
    """对单帧执行隐患识别与风险分级，返回目标框。"""
    content = await file.read()
    suffix = _check_frame(content)

    started = time.perf_counter()
    provider = get_vision_provider(vision_mode.strip().lower() or None)
    provider_name = getattr(provider, "provider_name", "unknown")

    # 临时目录与唯一记录标识：推理后整体清理
    temp_dir = settings.storage.root / "live_tmp"
    temp_dir.mkdir(parents=True, exist_ok=True)
    record_id = f"live_{uuid.uuid4().hex[:10]}"

    # mock 演示模式：用关键字文件名驱动预设结果，形成动态演示
    if provider_name == "mock":
        # 每 2 帧切换一类，避免演示结果逐帧跳动过快
        keyword = _DEMO_KEYWORDS[(frame_seq // 2) % len(_DEMO_KEYWORDS)]
        file_name = f"live_{keyword}_{frame_seq}_{uuid.uuid4().hex[:6]}{suffix}"
    else:
        file_name = f"live_{frame_seq}_{uuid.uuid4().hex[:6]}{suffix}"

    temp_path = temp_dir / file_name
    temp_path.write_bytes(content)
    detection = None

    try:
        detection = await asyncio.to_thread(
            provider.detect_photo, str(temp_path), record_id, 1
        )
    finally:
        # 临时帧与标注图均为一次性产物
        temp_path.unlink(missing_ok=True)
        shutil.rmtree(settings.storage.annotated / record_id, ignore_errors=True)

    if detection is None:
        raise BizError("RECOGNITION_FAILED", "视频帧识别失败，请稍后重试")

    # 目标转为可 JSON 化的字典，并复用现有风险规则引擎
    targets = [
        {
            "class_id": target.class_id,
            "category": target.category,
            "confidence": round(float(target.confidence), 2),
            "bbox": [round(float(value), 1) for value in target.bbox],
            "area_ratio": round(float(target.area_ratio), 3),
        }
        for target in detection.targets
    ]
    hazards = [
        {
            "category": target["category"],
            "confidence": target["confidence"],
            "area_ratio": target["area_ratio"],
            "target_count": 1,
            "hazard_status": "正式隐患",
        }
        for target in targets
    ]
    elapsed_ms = round((time.perf_counter() - started) * 1000, 1)

    # 识别失败不能被当成“无隐患”，否则会误导现场判断
    if detection.parse_status != "ok":
        return ok(
            {
                "success": False,
                "provider": provider_name,
                "frame_seq": frame_seq,
                "width": detection.width,
                "height": detection.height,
                "targets": [],
                "target_count": 0,
                "risk_level": "待评估",
                "risk_reason": detection.parse_note or "帧识别失败，请人工复核",
                "needs_review": True,
                "hazard_flag": "识别失败",
                "elapsed_ms": elapsed_ms,
                "parse_note": detection.parse_note,
                "demo_note": "",
            },
            "帧识别失败",
        )

    decision = grade(hazards)
    detected = bool(targets)

    return ok(
        {
            "success": True,
            "provider": provider_name,
            "frame_seq": frame_seq,
            "width": detection.width,
            "height": detection.height,
            "targets": targets,
            "target_count": len(targets),
            "risk_level": decision.level,
            "risk_reason": decision.rule_text,
            "needs_review": decision.needs_review,
            "hazard_flag": "有隐患" if detected else "无隐患",
            "elapsed_ms": elapsed_ms,
            "parse_note": detection.parse_note,
            "demo_note": (
                "当前为演示识别（mock）；接入五类微调权重后自动切换为真实检测"
                if provider_name == "mock"
                else ""
            ),
        },
        "帧检测完成",
    )


@router.get("/capabilities", summary="视频检测能力说明")
def capabilities() -> dict:
    """返回当前视觉实现与限制，供前端显示演示提示。"""
    provider = get_vision_provider()
    provider_name = getattr(provider, "provider_name", "unknown")

    from app.tools.vision import factory as vision_factory

    class_count = vision_factory._weight_info()
    names = list(vision_factory._weight_names.values())
    if provider_name == "mock":
        note = "演示识别：当前为 mock，结果用于界面演示，不可作为正式判定"
    elif provider_name == "vlm":
        note = "真实识别：使用多模态大模型识别，结果需人工复核"
    elif provider_name == "hybrid":
        suffix = f"本地权重 {class_count} 类（{'、'.join(names)}）+ " if class_count else ""
        note = f"真实识别：{suffix}多模态大模型复核"
    elif class_count > 0:
        note = f"真实识别：本地权重 {class_count} 类（{'、'.join(names)}）"
    else:
        note = "真实识别：使用多模态大模型识别，结果需人工复核"

    return ok(
        {
            "provider": provider_name,
            "ready": bool(provider.is_ready()),
            "max_frame_mb": round(_MAX_FRAME_BYTES / 1024 / 1024, 1),
            "note": note,
        }
    )