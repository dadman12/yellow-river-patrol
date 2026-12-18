"""记录仓储：持久化唯一入口（FR-8.1～FR-8.6、NFR-2.2）。

写侧：create_record / save_stage / append_version / save_step_log / log_operation
读侧：list_records / get_record / list_versions

约定：
1. 一次提交先落主表再返回标识（提交即持久化）；
2. 分段结果按记录"覆盖式"upsert，重试不产生重复行；
3. 所有 SQL 参数化，禁止字符串拼接。
"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from app.core.constants import RecordStatus
from app.core.db import get_conn, transaction
from app.core.logging import log_event
from app.core.errors import BizError
from app.tools.store.numbering import new_id


def now_text() -> str:
    """统一时间格式：YYYY-MM-DD HH:MM（分钟精度）。"""
    return datetime.now().strftime("%Y-%m-%d %H:%M")


# ---------------------------------------------------------------------
# 写侧
# ---------------------------------------------------------------------
def create_record(
    inspector: str,
    location: str,
    remark: str,
    photos: List[Dict[str, Any]],
    record_id: Optional[str] = None,
) -> str:
    """创建巡护记录并落库照片资产。

    输入：巡护人、点位、备注、照片列表（file_name / original_path / width / height）、
          可选的外部记录标识（便于接口层先落盘再建记录）
    输出：record_id
    业务含义：提交即持久化（NFR-2.2），随后后台启动链路。
    """
    record_id = record_id or new_id("rec")
    timestamp = now_text()
    with transaction() as conn:
        conn.execute(
            """
            INSERT INTO patrol_record(
                record_id, inspector, location, remark, patrol_time,
                status, hazard_count, export_status, created_at, updated_at
            ) VALUES(?,?,?,?,?,?,0,'none',?,?)
            """,
            (
                record_id,
                inspector.strip(),
                location.strip(),
                (remark or "").strip(),
                timestamp,
                RecordStatus.PROCESSING.value,
                timestamp,
                timestamp,
            ),
        )
        for index, photo in enumerate(photos, start=1):
            conn.execute(
                """
                INSERT INTO photo_asset(
                    photo_id, record_id, seq, file_name, original_path,
                    width, height, parse_status
                ) VALUES(?,?,?,?,?,?,?,'ok')
                """,
                (
                    f"{record_id}_ph_{index}",
                    record_id,
                    index,
                    photo["file_name"],
                    photo["original_path"],
                    photo.get("width"),
                    photo.get("height"),
                ),
            )
    log_event("record_created", "巡护记录已受理", record_id=record_id, photos=len(photos))
    return record_id


def attach_video(record_id: str, video: Dict[str, Any]) -> None:
    """把现场短视频挂到巡护记录上。"""
    with transaction() as conn:
        conn.execute(
            """
            INSERT INTO patrol_video(
                video_id, record_id, file_name, original_path,
                size_bytes, duration_seconds, analysis_json, created_at
            ) VALUES(?,?,?,?,?,?,?,?)
            """,
            (
                video["video_id"],
                record_id,
                video["file_name"],
                video["original_path"],
                video.get("size_bytes"),
                video.get("duration_seconds"),
                "{}",
                now_text(),
            ),
        )


def update_video_analysis(record_id: str, analysis: Dict[str, Any]) -> None:
    """写入视频抽帧分析结果或人工研判。"""
    with transaction() as conn:
        conn.execute(
            "UPDATE patrol_video SET analysis_json = ? WHERE record_id = ?",
            (json.dumps(analysis, ensure_ascii=False), record_id),
        )


VIDEO_FRAME_PREFIX = "video_frame_"


def replace_video_findings(
    record_id: str,
    frames: List[Dict[str, Any]],
    hazards: List[Dict[str, Any]],
) -> Dict[int, int]:
    """把视频关键帧写成照片资产，并把去重后的隐患挂到对应帧。

    只替换 file_name 以 video_frame_ 开头的数据，不动现场照片及其隐患；
    返回 {帧序号: photo_seq}，供前端拼接关键帧图片地址。
    """
    timestamp = now_text()
    photo_seq_by_frame: Dict[int, int] = {}
    with transaction() as conn:
        old_rows = conn.execute(
            "SELECT photo_id FROM photo_asset WHERE record_id = ? AND file_name LIKE ?",
            (record_id, f"{VIDEO_FRAME_PREFIX}%"),
        ).fetchall()
        old_ids = [row["photo_id"] for row in old_rows]
        if old_ids:
            marks = ",".join("?" * len(old_ids))
            conn.execute(
                f"DELETE FROM hazard_finding WHERE record_id = ? AND photo_id IN ({marks})",
                (record_id, *old_ids),
            )
            conn.execute(
                f"DELETE FROM photo_asset WHERE record_id = ? AND photo_id IN ({marks})",
                (record_id, *old_ids),
            )

        base_row = conn.execute(
            "SELECT COALESCE(MAX(seq), 0) AS v FROM photo_asset WHERE record_id = ?",
            (record_id,),
        ).fetchone()
        base_seq = int(base_row["v"]) if base_row else 0

        photo_id_by_frame: Dict[int, str] = {}
        for offset, frame in enumerate(frames, start=1):
            if not frame.get("targets"):
                continue
            seq = base_seq + offset
            photo_id = f"{record_id}_video_{seq}"
            conn.execute(
                """
                INSERT INTO photo_asset(
                    photo_id, record_id, seq, file_name, original_path,
                    width, height, parse_status, parse_note
                ) VALUES(?,?,?,?,?,?,?,'ok',?)
                """,
                (
                    photo_id,
                    record_id,
                    seq,
                    f"{VIDEO_FRAME_PREFIX}{frame.get('index', offset)}.jpg",
                    str(frame.get("path") or ""),
                    int(frame.get("width") or 0),
                    int(frame.get("height") or 0),
                    "视频关键帧",
                ),
            )
            frame_index = int(frame.get("index", offset))
            photo_id_by_frame[frame_index] = photo_id
            photo_seq_by_frame[frame_index] = seq

        ordered = sorted(
            hazards, key=lambda item: float(item.get("confidence") or 0), reverse=True
        )
        for index, item in enumerate(ordered, start=1):
            photo_id = photo_id_by_frame.get(int(item.get("frame_index") or 0))
            if not photo_id:
                continue
            conn.execute(
                """
                INSERT INTO hazard_finding(
                    hazard_id, record_id, photo_id, category, confidence, bbox_json,
                    area_ratio, target_count, position_desc, hazard_status, sort_no
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    item.get("hazard_id") or new_id("hz"),
                    record_id,
                    photo_id,
                    item["category"],
                    round(float(item.get("confidence") or 0), 2),
                    json.dumps(item.get("bbox") or [], ensure_ascii=False),
                    round(float(item.get("area_ratio") or 0), 3),
                    int(item.get("target_count") or 1),
                    item.get("position_desc") or "视频画面内",
                    item.get("hazard_status", "正式隐患"),
                    index,
                ),
            )

        conn.execute(
            "UPDATE patrol_record SET hazard_count = (SELECT COUNT(1) FROM hazard_finding "
            "WHERE record_id = ? AND hazard_status = '正式隐患'), updated_at = ? WHERE record_id = ?",
            (record_id, timestamp, record_id),
        )
    return photo_seq_by_frame


def update_status(record_id: str, status: str, **fields: Any) -> None:
    """更新记录状态与可选冗余字段（risk_level / clause_status / failure_reason 等）。"""
    allowed = {
        "risk_level",
        "hazard_count",
        "clause_status",
        "export_status",
        "degraded_steps",
        "failure_reason",
    }
    sets = ["status = ?", "updated_at = ?"]
    params: List[Any] = [status, now_text()]
    for key, value in fields.items():
        if key in allowed:
            sets.append(f"{key} = ?")
            params.append(value)
    params.append(record_id)
    with transaction() as conn:
        conn.execute(f"UPDATE patrol_record SET {', '.join(sets)} WHERE record_id = ?", params)


def save_stage(record_id: str, stage: str, payload: Dict[str, Any]) -> None:
    """分段结果快照写入（每节点完成后调用，支持单步重试）。

    stage 取值：recognize / summarize / retrieve / grade / compose
    """
    if stage == "recognize":
        _save_recognize(record_id, payload)
    elif stage == "summarize":
        _save_summarize(record_id, payload)
    elif stage == "retrieve":
        _save_retrieve(record_id, payload)
    elif stage == "grade":
        _save_grade(record_id, payload)
    elif stage == "compose":
        _save_compose(record_id, payload)
    else:
        raise BizError("INTERNAL_ERROR", f"未知阶段：{stage}")


def _save_recognize(record_id: str, payload: Dict[str, Any]) -> None:
    """保存识别结果：照片标注路径与解析状态。"""
    with transaction() as conn:
        for detection in payload.get("detections", []):
            conn.execute(
                """
                UPDATE photo_asset
                   SET annotated_path = ?, width = ?, height = ?,
                       parse_status = ?, parse_note = ?
                 WHERE record_id = ? AND photo_id = ?
                """,
                (
                    detection.get("annotated_path"),
                    detection.get("width"),
                    detection.get("height"),
                    detection.get("parse_status", "ok"),
                    detection.get("parse_note", ""),
                    record_id,
                    detection["photo_id"],
                ),
            )


def _save_summarize(record_id: str, payload: Dict[str, Any]) -> None:
    """保存隐患清单：覆盖式写入（重试不产生重复行）。

    视频关键帧隐患由视频分析写入，这里只覆盖现场照片部分，避免主链路重跑
    把已识别的视频隐患一并删掉。
    """
    hazards: List[Dict[str, Any]] = payload.get("hazards", []) + payload.get("suspects", [])
    with transaction() as conn:
        conn.execute(
            "DELETE FROM hazard_finding WHERE record_id = ? AND photo_id NOT IN "
            "(SELECT photo_id FROM photo_asset WHERE record_id = ? AND file_name LIKE ?)",
            (record_id, record_id, f"{VIDEO_FRAME_PREFIX}%"),
        )
        for item in hazards:
            conn.execute(
                """
                INSERT INTO hazard_finding(
                    hazard_id, record_id, photo_id, category, confidence, bbox_json,
                    area_ratio, target_count, position_desc, hazard_status, sort_no
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    item["hazard_id"],
                    record_id,
                    item["photo_id"],
                    item["category"],
                    float(item.get("confidence", 0)),
                    json.dumps(item.get("bbox", []), ensure_ascii=False),
                    float(item.get("area_ratio", 0)),
                    int(item.get("target_count", 1)),
                    item.get("position_desc", ""),
                    item.get("hazard_status", "正式隐患"),
                    int(item.get("sort_no", 0)),
                ),
            )
        conn.execute(
            "UPDATE patrol_record SET hazard_count = (SELECT COUNT(1) FROM hazard_finding "
            "WHERE record_id = ? AND hazard_status = '正式隐患'), updated_at = ? WHERE record_id = ?",
            (record_id, now_text(), record_id),
        )


def _save_retrieve(record_id: str, payload: Dict[str, Any]) -> None:
    """保存法规依据快照与检索状态。"""
    clauses: List[Dict[str, Any]] = payload.get("clauses", [])
    status = payload.get("clause_status", "miss")
    with transaction() as conn:
        conn.execute("DELETE FROM regulation_clause WHERE record_id = ?", (record_id,))
        for index, clause in enumerate(clauses, start=1):
            conn.execute(
                """
                INSERT INTO regulation_clause(
                    clause_ref_id, record_id, clause_no, law_name, clause_text,
                    match_note, score, sort_no, verified
                ) VALUES(?,?,?,?,?,?,?,?,?)
                """,
                (
                    new_id("cl"),
                    record_id,
                    clause["clause_no"],
                    clause["law_name"],
                    clause["text"],
                    clause.get("match_note", ""),
                    float(clause.get("score", 0)),
                    index,
                    1 if clause.get("verified", True) else 0,
                ),
            )
        conn.execute(
            "UPDATE patrol_record SET clause_status = ?, updated_at = ? WHERE record_id = ?",
            (status, now_text(), record_id),
        )


def _save_grade(record_id: str, payload: Dict[str, Any]) -> None:
    """保存系统自动风险判定（一条记录一条）。"""
    risk = payload.get("risk", {})
    if not risk:
        return
    with transaction() as conn:
        conn.execute(
            """
            INSERT INTO risk_assessment(
                risk_id, record_id, system_level, effective_level,
                rule_text, decided_at, decision_source, needs_review
            ) VALUES(?,?,?,?,?,?,'系统自动',?)
            ON CONFLICT(record_id) DO UPDATE SET
                system_level = excluded.system_level,
                effective_level = excluded.effective_level,
                rule_text = excluded.rule_text,
                decided_at = excluded.decided_at,
                decision_source = '系统自动',
                needs_review = excluded.needs_review
            """,
            (
                new_id("rk"),
                record_id,
                risk.get("system_level", risk.get("level", "无")),
                risk.get("effective_level", risk.get("level", "无")),
                risk.get("rule_text", ""),
                risk.get("decided_at", now_text()),
                1 if risk.get("needs_review") else 0,
            ),
        )
        conn.execute(
            "UPDATE patrol_record SET risk_level = ?, updated_at = ? WHERE record_id = ?",
            (risk.get("effective_level", risk.get("level", "无")), now_text(), record_id),
        )


def _save_compose(record_id: str, payload: Dict[str, Any]) -> None:
    """保存工单快照、建议版本与简报版本。"""
    work_order = payload.get("work_order", {})
    suggestions = payload.get("suggestions", [])
    briefing = payload.get("briefing", {})
    origin = payload.get("origin", "auto")
    generated_at = work_order.get("generated_at") or now_text()

    with transaction() as conn:
        existing = conn.execute(
            "SELECT work_order_no, current_version FROM work_order WHERE record_id = ?",
            (record_id,),
        ).fetchone()
        if existing:
            version = int(existing["current_version"]) + 1
            conn.execute(
                "UPDATE work_order SET current_version = ?, generated_at = ?, snapshot_json = ? "
                "WHERE record_id = ?",
                (version, generated_at, json.dumps(work_order, ensure_ascii=False), record_id),
            )
        else:
            version = 1
            conn.execute(
                "INSERT INTO work_order(work_order_no, record_id, current_version, generated_at, snapshot_json) "
                "VALUES(?,?,?,?,?)",
                (
                    work_order["work_order_no"],
                    record_id,
                    1,
                    generated_at,
                    json.dumps(work_order, ensure_ascii=False),
                ),
            )
        work_order["current_version"] = version

    if suggestions:
        append_version(
            record_id,
            "suggestions",
            json.dumps(suggestions, ensure_ascii=False),
            origin=origin,
        )
    if briefing.get("text"):
        append_version(
            record_id,
            "briefing",
            briefing["text"],
            origin=origin,
            char_count=int(briefing.get("char_count") or len(briefing["text"])),
        )


def append_version(
    record_id: str,
    target: str,
    content: str,
    origin: str = "auto",
    char_count: Optional[int] = None,
) -> int:
    """追加文本版本并切换当前版本（DC-5-4）。

    输出：新版本号
    业务含义：重生成与采纳均保留历史，便于"查看上一版本"。
    """
    timestamp = now_text()
    with transaction() as conn:
        row = conn.execute(
            "SELECT COALESCE(MAX(version), 0) AS v FROM text_version WHERE record_id = ? AND target = ?",
            (record_id, target),
        ).fetchone()
        version = int(row["v"]) + 1
        conn.execute(
            "UPDATE text_version SET is_current = 0 WHERE record_id = ? AND target = ?",
            (record_id, target),
        )
        conn.execute(
            """
            INSERT INTO text_version(
                version_id, record_id, target, version, content_text,
                is_current, origin, char_count, created_at
            ) VALUES(?,?,?,?,?,1,?,?,?)
            """,
            (
                new_id("tv"),
                record_id,
                target,
                version,
                content,
                origin,
                char_count,
                timestamp,
            ),
        )
    return version


def _load_suggestions(record_id: str) -> List[Dict[str, Any]]:
    """读取当前整改意见版本。

    历史版本可能被写成纯文本（例如旧版采纳追问文本），直接 json.loads 会抛错，
    会让整条记录的所有接口都返回 500。这里对纯文本做一次还原，保证读取稳健。
    """
    row = current_version(record_id, "suggestions")
    if not row:
        return []
    raw = row.get("content_text") or ""
    try:
        data = json.loads(raw)
    except (json.JSONDecodeError, TypeError):
        from app.tools.llm.rewrite import parse_suggestions_text

        return parse_suggestions_text(raw)
    return data if isinstance(data, list) else []


def current_version(record_id: str, target: str) -> Optional[Dict[str, Any]]:
    """读取指定字段的当前版本。"""
    row = get_conn().execute(
        "SELECT * FROM text_version WHERE record_id = ? AND target = ? AND is_current = 1",
        (record_id, target),
    ).fetchone()
    return dict(row) if row else None


def list_versions(record_id: str, target: str) -> List[Dict[str, Any]]:
    """列出某字段的全部历史版本（版本号倒序）。"""
    rows = get_conn().execute(
        "SELECT version, content_text, origin, created_at FROM text_version "
        "WHERE record_id = ? AND target = ? ORDER BY version DESC",
        (record_id, target),
    ).fetchall()
    return [dict(row) for row in rows]


def save_step_log(
    record_id: str,
    seq: int,
    name: str,
    status: str,
    started_at: str,
    finished_at: str,
    duration_ms: int,
    summary: str = "",
) -> None:
    """链路步骤留痕：按 (record_id, seq) 幂等覆盖（FR-9.6）。"""
    with transaction() as conn:
        conn.execute(
            """
            INSERT INTO chain_step_log(
                step_id, record_id, seq, name, status,
                started_at, finished_at, duration_ms, summary
            ) VALUES(?,?,?,?,?,?,?,?,?)
            ON CONFLICT(record_id, seq) DO UPDATE SET
                status = excluded.status,
                finished_at = excluded.finished_at,
                duration_ms = excluded.duration_ms,
                summary = excluded.summary
            """,
            (new_id("st"), record_id, seq, name, status, started_at, finished_at, duration_ms, summary),
        )


def log_operation(
    op_type: str,
    operator: str,
    record_id: Optional[str] = None,
    result: str = "success",
    detail: str = "",
) -> None:
    """关键操作留痕（NFR-4.3，七类操作）。"""
    with transaction() as conn:
        conn.execute(
            """
            INSERT INTO operation_log(op_id, record_id, op_type, operator, result, detail, created_at)
            VALUES(?,?,?,?,?,?,?)
            """,
            (new_id("op"), record_id, op_type, operator or "演示用户", result, detail, now_text()),
        )


def add_adjustment(record_id: str, level: str, operator: str, reason: str) -> Dict[str, Any]:
    """登记人工调整：系统判定保持只读，调整追加一行（FR-5.7）。"""
    adjusted_at = now_text()
    with transaction() as conn:
        conn.execute(
            """
            INSERT INTO risk_adjustment(adjust_id, record_id, level, operator, reason, adjusted_at)
            VALUES(?,?,?,?,?,?)
            """,
            (new_id("adj"), record_id, level, operator, reason, adjusted_at),
        )
        conn.execute(
            "UPDATE risk_assessment SET effective_level = ?, decision_source = '人工调整' WHERE record_id = ?",
            (level, record_id),
        )
        conn.execute(
            "UPDATE patrol_record SET risk_level = ?, updated_at = ? WHERE record_id = ?",
            (level, adjusted_at, record_id),
        )
    return {"operator": operator, "reason": reason, "adjusted_at": adjusted_at}


def save_chat_message(
    record_id: str,
    question: str,
    intent: str,
    answer_text: str,
    adoptable_target: Optional[str] = None,
    adoptable_text: Optional[str] = None,
) -> str:
    """保存一条追问对话（FR-10.1～FR-10.4）。"""
    message_id = new_id("msg")
    with transaction() as conn:
        conn.execute(
            """
            INSERT INTO chat_message(
                message_id, record_id, question, intent, answer_text,
                adoptable_target, adoptable_text, adopted, created_at
            ) VALUES(?,?,?,?,?,?,?,0,?)
            """,
            (
                message_id,
                record_id,
                question,
                intent,
                answer_text,
                adoptable_target,
                adoptable_text,
                now_text(),
            ),
        )
    return message_id


def get_chat_message(record_id: str, message_id: str) -> Optional[Dict[str, Any]]:
    row = get_conn().execute(
        "SELECT * FROM chat_message WHERE record_id = ? AND message_id = ?",
        (record_id, message_id),
    ).fetchone()
    return dict(row) if row else None


def mark_message_adopted(message_id: str) -> None:
    with transaction() as conn:
        conn.execute("UPDATE chat_message SET adopted = 1 WHERE message_id = ?", (message_id,))


# ---------------------------------------------------------------------
# 读侧
# ---------------------------------------------------------------------
def delete_record(record_id: str) -> Optional[Dict[str, Any]]:
    """删除巡护记录；子表由外键 CASCADE 清理，操作日志保留审计。"""
    record = get_record(record_id)
    if record is None:
        return None
    with transaction() as conn:
        conn.execute("DELETE FROM patrol_record WHERE record_id = ?", (record_id,))
    return record


def get_record_row(record_id: str) -> Optional[Dict[str, Any]]:
    row = get_conn().execute(
        "SELECT * FROM patrol_record WHERE record_id = ?", (record_id,)
    ).fetchone()
    return dict(row) if row else None


def list_records(
    risk_level: Optional[str] = None,
    location_keyword: Optional[str] = None,
    has_hazard: Optional[bool] = None,
    page: int = 1,
    page_size: int = 10,
) -> Tuple[int, List[Dict[str, Any]]]:
    """分页查询记录摘要（FR-8.2、FR-8.3）。"""
    conditions: List[str] = []
    params: List[Any] = []
    if risk_level:
        conditions.append("r.risk_level = ?")
        params.append(risk_level)
    if location_keyword:
        conditions.append("r.location LIKE ?")
        params.append(f"%{location_keyword}%")
    if has_hazard:
        conditions.append(
            "EXISTS (SELECT 1 FROM hazard_finding h "
            "WHERE h.record_id = r.record_id AND h.hazard_status = '正式隐患')"
        )
    where = (" WHERE " + " AND ".join(conditions)) if conditions else ""

    count_row = get_conn().execute(
        f"SELECT COUNT(1) AS total FROM patrol_record r{where}", params
    ).fetchone()
    total = int(count_row["total"]) if count_row else 0

    offset = (page - 1) * page_size
    rows = get_conn().execute(
        f"""
        SELECT r.record_id, r.inspector, r.location, r.patrol_time, r.status,
               r.risk_level, r.hazard_count, r.degraded_steps, r.export_status,
               w.work_order_no
          FROM patrol_record r
          LEFT JOIN work_order w ON w.record_id = r.record_id
          {where}
         ORDER BY r.patrol_time DESC, r.created_at DESC
         LIMIT ? OFFSET ?
        """,
        params + [page_size, offset],
    ).fetchall()
    items = []
    for row in rows:
        item = dict(row)
        item["hazard_categories"] = [
            entry["category"]
            for entry in get_conn().execute(
                "SELECT DISTINCT category FROM hazard_finding "
                "WHERE record_id = ? AND hazard_status = '正式隐患' ORDER BY sort_no",
                (row["record_id"],),
            ).fetchall()
        ]
        item["degraded_steps"] = (item.get("degraded_steps") or "").split(",") if item.get("degraded_steps") else []
        items.append(item)
    return total, items


def _load_hazards(record_id: str, status: str) -> List[Dict[str, Any]]:
    rows = get_conn().execute(
        "SELECT h.*, p.seq AS photo_seq FROM hazard_finding h "
        "JOIN photo_asset p ON p.photo_id = h.photo_id "
        "WHERE h.record_id = ? AND h.hazard_status = ? ORDER BY h.sort_no",
        (record_id, status),
    ).fetchall()
    result = []
    for row in rows:
        item = dict(row)
        item["bbox"] = json.loads(item.pop("bbox_json") or "[]")
        item["confidence"] = round(float(item["confidence"]), 2)
        result.append(item)
    return result


def get_record(record_id: str) -> Dict[str, Any]:
    """一次聚合详情页所需全部要素（FR-8.4）。"""
    record = get_record_row(record_id)
    if not record:
        raise BizError("RECORD_NOT_FOUND")

    conn = get_conn()
    photos = []
    for row in conn.execute(
        "SELECT * FROM photo_asset WHERE record_id = ? ORDER BY seq", (record_id,)
    ).fetchall():
        photo = dict(row)
        photo["is_video_frame"] = str(photo.get("file_name") or "").startswith(VIDEO_FRAME_PREFIX)
        photo["original_url"] = f"/api/v1/files/original/{record_id}/{photo['seq']}.jpg"
        photo["annotated_url"] = (
            f"/api/v1/files/annotated/{record_id}/{photo['seq']}.jpg"
            if photo.get("annotated_path")
            else ""
        )
        photos.append(photo)

    videos = []
    for row in conn.execute(
        "SELECT * FROM patrol_video WHERE record_id = ? ORDER BY created_at", (record_id,)
    ).fetchall():
        video = dict(row)
        suffix = Path(video.get("original_path") or "").suffix.lower() or ".mp4"
        video["video_url"] = f"/api/v1/files/video/{record_id}/{video['video_id']}{suffix}"
        try:
            video["analysis"] = json.loads(video.pop("analysis_json") or "{}")
        except json.JSONDecodeError:
            video["analysis"] = {}
        videos.append(video)

    risk_row = conn.execute(
        "SELECT * FROM risk_assessment WHERE record_id = ?", (record_id,)
    ).fetchone()
    adjustments = [
        dict(row)
        for row in conn.execute(
            "SELECT * FROM risk_adjustment WHERE record_id = ? ORDER BY adjusted_at DESC",
            (record_id,),
        ).fetchall()
    ]
    risk = None
    if risk_row:
        risk = dict(risk_row)
        risk["level"] = risk["effective_level"]
        risk["needs_review"] = bool(risk.get("needs_review"))
        risk["manual_adjust"] = adjustments[0] if adjustments else None
        risk["adjustments"] = adjustments

    clauses = [
        {
            "clause_no": row["clause_no"],
            "law_name": row["law_name"],
            "text": row["clause_text"],
            "match_note": row["match_note"],
            "score": row["score"],
            "verified": bool(row["verified"]),
        }
        for row in conn.execute(
            "SELECT * FROM regulation_clause WHERE record_id = ? ORDER BY sort_no", (record_id,)
        ).fetchall()
    ]

    work_order_row = conn.execute(
        "SELECT * FROM work_order WHERE record_id = ?", (record_id,)
    ).fetchone()
    work_order = None
    if work_order_row:
        snapshot = json.loads(work_order_row["snapshot_json"])
        snapshot["current_version"] = work_order_row["current_version"]
        snapshot["version_count"] = work_order_row["current_version"]
        snapshot["generated_at"] = work_order_row["generated_at"]
        work_order = snapshot

    briefing_row = current_version(record_id, "briefing")
    briefing = (
        {"text": briefing_row["content_text"], "char_count": briefing_row["char_count"], "version": briefing_row["version"]}
        if briefing_row
        else None
    )

    suggestions = _load_suggestions(record_id)

    steps = [
        dict(row)
        for row in conn.execute(
            "SELECT seq, name, status, duration_ms, summary FROM chain_step_log "
            "WHERE record_id = ? ORDER BY seq",
            (record_id,),
        ).fetchall()
    ]

    degradations = [
        {"step": name, "reason": "该步骤已降级，可单独重试", "retryable": True}
        for name in (record.get("degraded_steps") or "").split(",")
        if name
    ]

    return {
        "record_id": record_id,
        "status": record["status"],
        "patrol": {
            "inspector": record["inspector"],
            "location": record["location"],
            "patrol_time": record["patrol_time"],
            "remark": record["remark"] or "",
        },
        "photos": photos,
        "videos": videos,
        "hazards": _load_hazards(record_id, "正式隐患"),
        "suspects": _load_hazards(record_id, "疑似隐患"),
        "risk": risk,
        "clauses": clauses,
        "clause_status": record.get("clause_status") or "miss",
        "suggestions": suggestions,
        "work_order": work_order,
        "briefing": briefing,
        "steps": steps,
        "degradations": degradations,
        "export_status": record.get("export_status", "none"),
        "failure_reason": record.get("failure_reason"),
        "hazard_count": record.get("hazard_count", 0),
        "created_at": record.get("created_at"),
        "updated_at": record.get("updated_at"),
    }


def set_export_status(record_id: str, value: str) -> None:
    with transaction() as conn:
        conn.execute(
            "UPDATE patrol_record SET export_status = ?, updated_at = ? WHERE record_id = ?",
            (value, now_text(), record_id),
        )


def count_records() -> int:
    row = get_conn().execute("SELECT COUNT(1) AS c FROM patrol_record").fetchone()
    return int(row["c"]) if row else 0