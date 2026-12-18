"""巡护接口：提交、进度、查询、调整、重试、导出、归档（FR-1～FR-9）。

路由层只做协议转换、参数校验与异常映射，业务计算全部在工具层/编排层。
"""

from __future__ import annotations

import asyncio
import shutil
import threading
from pathlib import Path
from typing import Dict, List, Optional

from fastapi import APIRouter, File, Form, Query, Request, UploadFile
from fastapi.responses import FileResponse, Response, StreamingResponse

from app.api.deps import current_operator
from app.api.middlewares.upload_guard import save_uploads, save_video, validate_photos_exist, validate_text_fields
from app.api.schemas.common import ok
from app.api.schemas.patrol import RegenerateRequest, RiskAdjustRequest
from app.api.schemas.video import VideoReviewRequest
from app.api.sse import event_stream
from app.core.config import settings
from app.core.constants import RiskLevel
from app.core.errors import BizError
from app.core.events import publish as publish_event
from app.core.logging import log_event
from app.graph.runner import run_chain_async, run_patrol
from app.tools.docgen.ledger_writer import append_ledger, ledger_path, remove_ledger_row
from app.tools.docgen.naming import build_filename, content_disposition
from app.tools.docgen.word_builder import build_word
from app.tools.knowledge.retriever import search_clauses
from app.tools.vision.video import analyze_record_video
from app.tools.store import repository
from app.tools.store.numbering import new_id

router = APIRouter(prefix="/patrols", tags=["patrols"])

# 演示期幂等键 -> 记录标识（进程内；重启失效，不影响主流程）
_idempotency: Dict[str, str] = {}
_idempotency_lock = threading.Lock()


@router.post("", status_code=202)
async def submit_patrol(
    request: Request,
    inspector: str = Form(...),
    location: str = Form(...),
    remark: str = Form(""),
    photos: List[UploadFile] = File(default=[]),
    video: UploadFile | None = File(default=None),
    vision_modes: str = Form("", description="本次识别使用的模型，逗号分隔，如 yolo,vlm"),
) -> dict:
    """提交巡护记录并后台启动链路（FR-1.5、FR-9.2、NFR-2.2）。"""
    idempotency_key = (request.headers.get("Idempotency-Key") or "").strip()
    if idempotency_key:
        with _idempotency_lock:
            existing = _idempotency.get(idempotency_key)
        if existing and repository.get_record_row(existing):
            return ok(
                {
                    "record_id": existing,
                    "status": "处理中",
                    "photo_count": len(repository.get_record(existing)["photos"]),
                    "progress_url": f"/api/v1/patrols/{existing}/progress",
                    "detail_url": f"/api/v1/patrols/{existing}",
                },
                "已受理，正在处理",
                getattr(request.state, "trace_id", ""),
            )

    validate_text_fields(inspector, location, remark)
    modes = [item.strip().lower() for item in vision_modes.split(",") if item.strip()]
    record_id = new_id("rec")
    saved_photos = await save_uploads(photos, record_id)
    video_meta = await save_video(video, record_id) if video is not None else None
    repository.create_record(inspector, location, remark, saved_photos, record_id=record_id)
    if video_meta:
        repository.attach_video(record_id, video_meta)
    if idempotency_key:
        with _idempotency_lock:
            _idempotency[idempotency_key] = record_id

    operator = current_operator(request) or inspector
    repository.log_operation("提交", operator, record_id)
    run_chain_async(record_id, modes)
    log_event("patrol_submitted", "巡护记录提交受理", record_id=record_id, photos=len(saved_photos))

    # 广播新记录：PC 工作台与移动端实时刷新（来源取自 X-Client 请求头）
    publish_event(
        {
            "type": "patrol.created",
            "record_id": record_id,
            "inspector": inspector.strip(),
            "location": location.strip(),
            "source": (request.headers.get("X-Client") or "pc").strip().lower() or "pc",
            "photo_count": len(saved_photos),
            "status": "处理中",
            "created_at": repository.now_text(),
        }
    )

    return ok(
        {
            "record_id": record_id,
            "status": "处理中",
            "photo_count": len(saved_photos),
            "progress_url": f"/api/v1/patrols/{record_id}/progress",
            "detail_url": f"/api/v1/patrols/{record_id}",
        },
        "已受理，正在处理",
        getattr(request.state, "trace_id", ""),
    )


@router.get("/{record_id}/progress")
async def progress(record_id: str) -> StreamingResponse:
    """SSE 六步进度流（FR-9.3）。"""
    if not repository.get_record_row(record_id):
        event = f'event: error\ndata: {{"code":"RECORD_NOT_FOUND","message":"记录不存在或已被移除"}}\n\n'
        return StreamingResponse(
            iter([event]), media_type="text/event-stream", headers={"Cache-Control": "no-cache"}
        )
    return StreamingResponse(
        event_stream(record_id),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.get("")
async def list_patrols(
    risk_level: Optional[str] = Query(None),
    location_keyword: Optional[str] = Query(None),
    has_hazard: Optional[bool] = Query(None),
    page: int = Query(1),
    page_size: int = Query(10),
) -> dict:
    """分页查询记录摘要（FR-8.2、FR-8.3）。"""
    if page < 1:
        raise BizError("VALIDATION_ERROR", "页码必须大于等于 1")
    if page_size < 1 or page_size > 50:
        raise BizError("VALIDATION_ERROR", "每页条数须在 1～50 之间")
    if location_keyword and len(location_keyword) > 50:
        raise BizError("VALIDATION_ERROR", "点位关键字不得超过 50 个字符")
    if risk_level and risk_level not in {level.value for level in RiskLevel}:
        raise BizError("VALIDATION_ERROR", "风险等级取值不合法")

    total, items = repository.list_records(
        risk_level=risk_level,
        location_keyword=location_keyword,
        has_hazard=has_hazard,
        page=page,
        page_size=page_size,
    )
    return ok({"total": total, "page": page, "page_size": page_size, "items": items}, "查询成功")


@router.get("/{record_id}")
async def get_patrol(record_id: str) -> dict:
    """记录详情聚合（FR-8.4）。"""
    return ok(repository.get_record(record_id), "查询成功")


@router.delete("/{record_id}")
async def delete_patrol(record_id: str, request: Request) -> dict:
    """删除巡护记录、关联数据、文件与 Excel 台账行。"""
    record = repository.get_record(record_id)
    if record is None:
        raise BizError("RECORD_NOT_FOUND")

    work_order_no = str((record.get("work_order") or {}).get("work_order_no") or "")
    if work_order_no:
        # 台账被 Office 占用时中止，避免记录已删但台账残留
        remove_ledger_row(work_order_no)

    operator = current_operator(request)
    repository.log_operation("删除", operator, record_id, detail="删除巡护记录")
    repository.delete_record(record_id)
    _cleanup_record_files(record)

    publish_event(
        {
            "type": "patrol.deleted",
            "record_id": record_id,
            "work_order_no": work_order_no,
            "inspector": (record.get("patrol") or {}).get("inspector", ""),
            "location": (record.get("patrol") or {}).get("location", ""),
        }
    )
    return ok({"record_id": record_id}, "巡护记录已删除")


def _cleanup_record_files(record: Dict) -> None:
    """删除记录关联的原图、标注图和视频文件。"""
    for photo in record.get("photos", []):
        for value in (photo.get("original_path"), photo.get("annotated_path")):
            if not value:
                continue
            try:
                settings.resolve_path(value).unlink(missing_ok=True)
            except OSError:
                pass

    for video in record.get("videos", []):
        value = video.get("original_path")
        if value:
            try:
                settings.resolve_path(value).unlink(missing_ok=True)
            except OSError:
                pass

    storage_root = settings.storage.root
    for sub in ("uploads", "annotated", "videos"):
        shutil.rmtree(storage_root / sub / record.get("record_id", ""), ignore_errors=True)


@router.post("/{record_id}/video/analyze")
async def analyze_video(
    record_id: str, request: Request, vision_mode: str = Query("")
) -> dict:
    """对记录短视频抽帧识别并保存分析结果。"""
    record = repository.get_record(record_id)
    if not record.get("videos"):
        raise BizError("VALIDATION_ERROR", "该记录未上传视频")

    # 抽帧 + 逐帧识别是同步耗时操作，放线程池避免阻塞事件循环；
    # 识别成功后在同一个工作线程里重算风险/法规/工单，返回时结果已回流
    mode = vision_mode.strip().lower() or None

    def _analyze_then_regrade() -> Dict[str, Any]:
        result = analyze_record_video(record, mode)
        if result.get("status") != "failed":
            run_patrol(record_id, from_node="grade", origin="video")
        return result

    analysis = await asyncio.to_thread(_analyze_then_regrade)
    operator = current_operator(request)
    repository.log_operation(
        "视频分析",
        operator,
        record_id,
        detail=f"识别 {analysis.get('analyzed_frames', 0)} 帧，失败 {len(analysis.get('failed_frames', []))} 帧",
    )
    message = "视频分析完成" if analysis.get("status") != "failed" else "视频识别失败，请重试"
    return ok(analysis, message)


@router.post("/{record_id}/video/review")
async def review_video(
    record_id: str, body: VideoReviewRequest, request: Request
) -> dict:
    """保存人工研判结论，与 AI 分析结果并列保留。"""
    record = repository.get_record(record_id)
    videos = record.get("videos") or []
    if not videos:
        raise BizError("VALIDATION_ERROR", "该记录未上传视频")

    analysis = dict(videos[0].get("analysis") or {})
    operator = current_operator(request) or body.operator
    analysis["manual_review"] = {
        "conclusion": body.conclusion.strip(),
        "operator": operator,
        "reviewed_at": repository.now_text(),
    }
    repository.update_video_analysis(record_id, analysis)
    repository.log_operation("人工研判", operator, record_id, detail="视频人工研判")
    return ok(analysis, "人工研判已保存")


@router.post("/{record_id}/risk-adjust")
async def adjust_risk(record_id: str, body: RiskAdjustRequest, request: Request) -> dict:
    """人工调整风险等级（FR-5.7）。"""
    record = repository.get_record(record_id)
    if not record.get("risk"):
        raise BizError("RECORD_NOT_READY")
    if body.level not in {level.value for level in RiskLevel}:
        raise BizError("VALIDATION_ERROR", "风险等级取值不合法")
    if not (body.reason or "").strip():
        raise BizError("VALIDATION_ERROR", "请填写调整理由")
    if len(body.reason.strip()) > 100:
        raise BizError("VALIDATION_ERROR", "调整理由不得超过 100 个字符")

    operator = body.operator or current_operator(request)
    adjust = repository.add_adjustment(record_id, body.level, operator, body.reason.strip())
    repository.log_operation("调整", operator, record_id, detail=f"调整为{body.level}")
    system_level = record["risk"].get("system_level") or record["risk"].get("level")
    return ok(
        {
            "system_level": system_level,
            "effective_level": body.level,
            "manual_adjust": adjust,
        },
        "人工调整已保存，系统原判定保持不变",
    )


@router.post("/{record_id}/regenerate")
async def regenerate(record_id: str, body: RegenerateRequest, request: Request) -> dict:
    """重新生成文案（FR-6.7），复用已持久化结果。"""
    target = (body.target or "all").strip()
    if target not in {"suggestions", "work_order", "briefing", "all"}:
        raise BizError("VALIDATION_ERROR", "target 取值不合法")
    record = repository.get_record(record_id)
    if not record.get("risk") or not record.get("work_order"):
        raise BizError("RECORD_NOT_READY")

    result = run_patrol(record_id, from_node="compose", origin="regenerate")
    if result.get("status") == "失败":
        raise BizError("COMPOSE_FAILED")

    updated = repository.get_record(record_id)
    work_order = updated.get("work_order") or {}
    briefing = updated.get("briefing") or {"char_count": 0, "version": 0}
    operator = body.operator or current_operator(request)
    repository.log_operation("重生成", operator, record_id, detail=f"target={target}")

    return ok(
        {
            "work_order_no": work_order.get("work_order_no"),
            "work_order_version": work_order.get("current_version", 1),
            "briefing_version": briefing.get("version", 1),
            "briefing_char_count": briefing.get("char_count", 0),
            "style": "公文",
            "warnings": [],
        },
        "文案已重新生成",
    )


@router.post("/{record_id}/clauses/retry")
async def retry_clauses(record_id: str, request: Request) -> dict:
    """重新检索法规（FR-4.6）。"""
    record = repository.get_record(record_id)
    categories = list(dict.fromkeys(h.get("category") for h in record.get("hazards", []) if h.get("category")))
    clauses, status = search_clauses(categories, record["patrol"].get("remark", ""))

    if status == "degraded":
        repository.log_operation("重检索", current_operator(request), record_id, result="failed")
        raise BizError("CLAUSE_RETRY_FAILED")

    repository.save_stage(
        record_id,
        "retrieve",
        {"clauses": [clause.to_dict() for clause in clauses], "clause_status": status},
    )
    # 回填工单法规区：仅重跑文案节点
    run_patrol(record_id, from_node="compose", origin="regenerate")
    updated = repository.get_record(record_id)
    repository.log_operation("重检索", current_operator(request), record_id, detail=f"status={status}")

    return ok(
        {
            "clause_status": status,
            "clauses": updated.get("clauses", []),
            "record_status": updated.get("status"),
            "truncated": len(clauses) >= settings.knowledge.top_k,
        },
        "检索成功，已更新法规依据",
    )


def _build_export_snapshot(record: Dict) -> Dict:
    """组装 Word/Excel 共用的导出快照（与页面展示同源）。"""
    snapshot = dict(record.get("work_order") or {})
    snapshot["photo_paths"] = [photo.get("original_path", "") for photo in record.get("photos", [])]
    snapshot["photos"] = record.get("photos", [])
    snapshot["briefing_text"] = (record.get("briefing") or {}).get("text", "")
    snapshot["suggestions"] = snapshot.get("suggestions") or record.get("suggestions", [])
    snapshot["clauses"] = snapshot.get("clauses") or record.get("clauses", [])
    snapshot["hazards"] = snapshot.get("hazards") or record.get("hazards", [])
    snapshot["record_id"] = record["record_id"]
    snapshot["patrol_time"] = record["patrol"].get("patrol_time", "")
    snapshot["inspector"] = record["patrol"].get("inspector", "")
    snapshot["location"] = record["patrol"].get("location", "")
    snapshot["risk_level"] = (record.get("risk") or {}).get("effective_level") or snapshot.get("risk_level")
    return snapshot


@router.get("/{record_id}/export/word")
async def export_word(record_id: str, request: Request) -> Response:
    """导出 Word 工单（FR-7.1）。"""
    record = repository.get_record(record_id)
    if not record.get("work_order"):
        raise BizError("RECORD_NOT_READY")
    snapshot = _build_export_snapshot(record)

    try:
        content = build_word(snapshot)
    except Exception as exc:
        log_event("word_export_failed", f"Word 生成失败：{exc}", record_id=record_id)
        raise BizError("EXPORT_FAILED") from exc

    filename = build_filename(snapshot.get("work_order_no", ""), snapshot.get("location", ""))
    repository.set_export_status(record_id, "word_exported")
    repository.log_operation("导出", current_operator(request), record_id, detail=filename)

    return Response(
        content=content,
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        headers={"Content-Disposition": content_disposition(filename)},
    )


@router.post("/{record_id}/export/ledger")
async def archive_ledger(record_id: str, request: Request) -> dict:
    """写入汇总台账（FR-7.2～FR-7.5）。"""
    record = repository.get_record(record_id)
    if not record.get("work_order"):
        raise BizError("RECORD_NOT_READY")
    snapshot = _build_export_snapshot(record)
    photo_missing = not validate_photos_exist(record)

    result = append_ledger(snapshot, photo_missing=photo_missing)
    repository.set_export_status(record_id, "ledger_archived")
    repository.log_operation(
        "归档",
        current_operator(request),
        record_id,
        detail=f"action={result['action']},row={result['row_index']}",
    )
    message = "该工单已归档，本次为更新" if result["action"] == "updated" else "已归档，新增一行"
    return ok(result, message)

@router.get("/export/ledger")
async def download_ledger() -> Response:
    """下载汇总台账 Excel（与"写入 Excel 台账"共用同一文件）。

    业务含义：写入与下载分离，网页端点一次"写入 Excel 台账"后再点下载即可拿到文件，
    与导出 Word 工单的体验保持一致。
    """
    path = ledger_path()
    if not path.exists():
        raise BizError("LEDGER_NOT_FOUND")
    return FileResponse(
        str(path),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": content_disposition(path.name, "patrol_ledger.xlsx")},
    )