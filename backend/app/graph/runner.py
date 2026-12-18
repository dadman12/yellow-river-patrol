"""链路运行器：图编排、步骤事件、单步快照、全链超时（FR-9.2、FR-9.7）。

关键约定：
1. 一次 `run_patrol(record_id)` 跑通六步，接口层后台调用；
2. 每个节点完成后立即 `save_stage`，中途崩溃可查到已完成阶段；
3. 全局 60 秒计时 + 分步预算；超时置"部分完成"并保留中间结果；
4. `run_from(record_id, "compose")` 支持文案重试，不重新识别。
"""

from __future__ import annotations

import threading
import time
import traceback
from datetime import datetime
from typing import Any, Dict, List, Optional

from app.core.config import settings
from app.core.constants import RecordStatus
from app.core.events import publish as publish_global
from app.core.logging import log_event, log_step
from app.graph import events
from app.graph.builder import NODE_SEQUENCE, build_graph, langgraph_available
from app.graph.state import PatrolState, initial_state
from app.tools.store import repository


def _now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M")


def _restore_state(record_id: str, from_node: str) -> PatrolState:
    """从仓储恢复已持久化结果，支持单步重入（FR-6.7、NFR-2.3）。"""
    record = repository.get_record(record_id)
    state = initial_state(record)
    state["hazards"] = record.get("hazards", [])
    state["suspects"] = record.get("suspects", [])
    state["clauses"] = record.get("clauses", [])
    state["clause_status"] = record.get("clause_status", "miss")
    state["risk"] = record.get("risk") or {}
    if from_node == "compose":
        state["suggestions"] = record.get("suggestions", [])
        state["briefing"] = record.get("briefing") or {}
    return state


def _stage_of(node_name: str) -> Optional[str]:
    return {
        "recognize": "recognize",
        "summarize": "summarize",
        "retrieve": "retrieve",
        "grade": "grade",
        "compose": "compose",
    }.get(node_name)


def _notify_finished(record_id: str, status: str, risk_level: str = "") -> None:
    """向全局事件流广播处理完成（供 PC 工作台与移动端刷新）。"""
    try:
        record = repository.get_record(record_id)
        patrol = record.get("patrol") or {}
        publish_global(
            {
                "type": "patrol.finished",
                "record_id": record_id,
                "status": status,
                "risk_level": risk_level
                or (record.get("risk") or {}).get("effective_level")
                or "",
                "inspector": patrol.get("inspector", ""),
                "location": patrol.get("location", ""),
                "hazard_count": len(record.get("hazards") or []),
            }
        )
    except Exception:
        # 事件广播失败不影响主链路
        pass


def run_patrol(
    record_id: str,
    from_node: Optional[str] = None,
    origin: str = "auto",
    vision_modes: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """执行完整链路（或从指定节点重入），返回最终状态摘要。"""
    started_ts = time.time()
    deadline = started_ts + settings.graph.total_timeout_s

    try:
        state: PatrolState = (
            _restore_state(record_id, from_node) if from_node else initial_state(repository.get_record(record_id))
        )
    except Exception as exc:
        log_event("chain_start_failed", f"链路启动失败：{exc}", record_id=record_id)
        return {"record_id": record_id, "status": RecordStatus.FAILED.value, "error": str(exc)}

    # 本次分析使用的模型由调用方决定，不依赖全局默认，避免并发请求互相影响
    state["vision_modes"] = list(vision_modes or [])

    sequence = NODE_SEQUENCE
    if from_node:
        names = [name for name, _, _ in NODE_SEQUENCE]
        if from_node in names:
            sequence = NODE_SEQUENCE[names.index(from_node) :]

    timeline = []
    def execute(node_name, step_name, node, state):
        # ---- 全局超时检查（FR-9.7） ----
        if time.time() > deadline:
            log_event("chain_timeout", "链路总时长超出预算", record_id=record_id, step=step_name)
            events.publish(record_id, "error", {"code": "CHAIN_TIMEOUT", "step": step_name})
            repository.update_status(
                record_id,
                RecordStatus.PARTIAL.value,
                failure_reason="处理超时，已保留已完成结果",
            )
            _notify_finished(record_id, RecordStatus.PARTIAL.value)
            return {"record_id": record_id, "status": RecordStatus.PARTIAL.value, "timeout": True}

        step_started = _now()
        started = time.perf_counter()
        error_text = ""
        try:
            result = node(state)  # type: ignore[operator]
            state.update(result)  # type: ignore[typeddict-item]
            status = "success"
            if result.get("degradations"):
                status = "degraded"
            if result.get("fatal"):
                status = "failed"
        except Exception as exc:
            error_text = str(exc)
            status = "failed"
            log_event("node_failed", f"{step_name} 执行异常：{exc}", record_id=record_id)
            log_event("node_traceback", traceback.format_exc(limit=3), record_id=record_id)
            if node_name in {"recognize"}:
                state["fatal"] = {"step": step_name, "reason": error_text}
            else:
                state.setdefault("degradations", []).append(  # type: ignore[typeddict-item]
                    {"step": step_name, "reason": f"{step_name}失败：{error_text}", "retryable": True}
                )
                status = "degraded"

        duration_ms = int((time.perf_counter() - started) * 1000)
        summary = _summary(node_name, state)
        timeline.append(
            {
                "seq": len(timeline) + 1,
                "name": step_name,
                "status": status,
                "duration_ms": duration_ms,
                "summary": summary,
            }
        )

        # ---- 步骤留痕（DB + 文件日志 + 事件） ----
        repository.save_step_log(
            record_id,
            len(timeline),
            step_name,
            status,
            step_started,
            _now(),
            duration_ms,
            summary,
        )
        log_step(record_id, len(timeline), step_name, status, duration_ms, summary)
        events.publish(
            record_id,
            "step",
            {
                "seq": len(timeline),
                "name": step_name,
                "status": status,
                "duration_ms": duration_ms,
                "summary": summary,
            },
        )

        # ---- 阶段快照持久化（支持崩后查询与单步重试） ----
        stage = _stage_of(node_name)
        should_save = stage and (
            status != "failed"
            or (stage == "recognize" and bool(state.get("detections")))
        )
        if should_save:
            payload = _stage_payload(stage or "", state, origin)
            if payload:
                try:
                    repository.save_stage(record_id, stage or "", payload)
                except Exception as exc:
                    log_event("stage_save_failed", f"阶段快照写入失败：{exc}", record_id=record_id)

        # ---- 终止分支：识别全失败（FR-9.4） ----
        if state.get("fatal"):
            reason = (state.get("fatal") or {}).get("reason", "识别失败")
            repository.update_status(
                record_id,
                RecordStatus.FAILED.value,
                failure_reason=reason,
                degraded_steps=_degraded_steps(state),
            )
            events.publish(
                record_id,
                "error",
                {"code": "RECOGNITION_FAILED", "message": "识别失败，请重试或更换照片"},
            )
            events.publish(
                record_id,
                "finished",
                {"status": RecordStatus.FAILED.value, "detail_url": f"/api/v1/patrols/{record_id}"},
            )
            _notify_finished(record_id, RecordStatus.FAILED.value)
            return {"record_id": record_id, "status": RecordStatus.FAILED.value, "error": reason}

    if langgraph_available():
        graph = build_graph(sequence, execute)
        outcome = graph.invoke({"patrol": state, "stop": None})
        state = outcome["patrol"]
        if outcome.get("stop"):
            return outcome["stop"]
    else:
        for step in sequence:
            stop = execute(*step, state)
            if stop:
                return stop

    # ---- 收尾：状态与冗余字段回写（含超时/降级） ----
    degradations = state.get("degradations", [])
    final_status = state.get("status") or (
        RecordStatus.DONE.value if not degradations else RecordStatus.PARTIAL.value
    )
    if degradations and final_status == RecordStatus.DONE.value:
        final_status = RecordStatus.PARTIAL.value

    risk = state.get("risk", {}) or {}
    repository.update_status(
        record_id,
        final_status,
        risk_level=risk.get("effective_level") or risk.get("level") or None,
        clause_status=state.get("clause_status"),
        hazard_count=len(state.get("hazards", [])),
        degraded_steps=_degraded_steps(state),
        failure_reason=",".join(d["reason"] for d in degradations)[:200] if degradations else None,
    )
    for degradation in degradations:
        events.publish(record_id, "degraded", {"step": degradation["step"], "reason": degradation["reason"]})
    events.publish(
        record_id,
        "finished",
        {"status": final_status, "detail_url": f"/api/v1/patrols/{record_id}"},
    )
    _notify_finished(
        record_id,
        final_status,
        risk_level=risk.get("effective_level") or risk.get("level") or "",
    )
    log_event("chain_finished", "链路执行结束", record_id=record_id, status=final_status)

    return {
        "record_id": record_id,
        "status": final_status,
        "steps": timeline,
        "degradations": degradations,
        "elapsed_ms": int((time.time() - started_ts) * 1000),
    }


def _stage_payload(stage: str, state: PatrolState, origin: str) -> Dict[str, Any]:
    """按阶段构造需要持久化的载荷。"""
    if stage == "recognize":
        return {"detections": state.get("detections", [])}
    if stage == "summarize":
        return {"hazards": state.get("hazards", []), "suspects": state.get("suspects", [])}
    if stage == "retrieve":
        return {"clauses": state.get("clauses", []), "clause_status": state.get("clause_status", "miss")}
    if stage == "grade":
        return {"risk": state.get("risk", {})}
    if stage == "compose":
        return {
            "work_order": state.get("work_order", {}),
            "suggestions": state.get("suggestions", []),
            "briefing": state.get("briefing", {}),
            "origin": origin,
        }
    return {}


def _summary(node_name: str, state: PatrolState) -> str:
    """生成步骤摘要（不含图片数据，NFR-5.2）。"""
    if node_name == "recognize":
        ok = len([d for d in state.get("detections", []) if d.get("parse_status") == "ok"])
        return f"完成 {ok} 张照片识别"
    if node_name == "summarize":
        return f"正式隐患 {len(state.get('hazards', []))} 项，疑似 {len(state.get('suspects', []))} 项"
    if node_name == "retrieve":
        return f"法规依据 {len(state.get('clauses', []))} 条（{state.get('clause_status')}）"
    if node_name == "grade":
        return f"风险等级：{(state.get('risk') or {}).get('effective_level', '无')}"
    if node_name == "compose":
        return f"工单 {(state.get('work_order') or {}).get('work_order_no', '')} 已生成"
    if node_name == "prepare_export":
        return "导出前自检完成"
    return ""


def _degraded_steps(state: PatrolState) -> str:
    return ",".join(d["step"] for d in state.get("degradations", []))


def run_chain_async(
    record_id: str, vision_modes: Optional[List[str]] = None
) -> threading.Thread:
    """后台启动链路（提交接口不阻塞响应）。"""
    def _target() -> None:
        try:
            run_patrol(record_id, vision_modes=vision_modes)
        except Exception as exc:  # 兜底：任何异常都不能让记录永远停留在处理中
            log_event("chain_crashed", f"链路异常终止：{exc}", record_id=record_id)
            try:
                repository.update_status(record_id, RecordStatus.FAILED.value, failure_reason=str(exc))
                events.publish(record_id, "error", {"code": "INTERNAL_ERROR", "message": "处理失败，请重试"})
                _notify_finished(record_id, RecordStatus.FAILED.value)
            except Exception:
                pass

        # 上传了视频时自动抽帧分析，并把视频隐患回流到风险/工单
        try:
            from app.tools.vision.video import analyze_and_merge_video

            analyze_and_merge_video(record_id)
        except Exception as exc:
            log_event("video_auto_failed", f"自动视频分析失败：{exc}", record_id=record_id)

    thread = threading.Thread(target=_target, name=f"chain-{record_id}", daemon=True)
    thread.start()
    return thread