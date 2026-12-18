"""Excel 汇总台账追加写入与幂等更新（FR-7.2～FR-7.5、DC-7）。

规则：
1. 固定 11 列，顺序严格取自 LEDGER_COLUMNS；
2. 文件不存在时按表头新建；存在时定位首个空行追加；
3. 同一工单编号重复归档 → 整行覆盖更新，返回 action=updated；
4. 文件被 Office/WPS 占用 → LEDGER_LOCKED(409)，磁盘满 → STORAGE_FULL(507)；
5. 任何异常路径都保证工作簿句柄释放。
"""

from __future__ import annotations

import errno
import threading
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List

from openpyxl import Workbook, load_workbook

from app.core.config import settings
from app.core.constants import LEDGER_COLUMNS
from app.core.errors import BizError
from app.core.logging import log_event


def ledger_path() -> Path:
    """台账文件绝对路径。"""
    return settings.resolve_path(settings.storage.ledger_path)


def _ensure_workbook(path: Path):
    """返回 (workbook, worksheet, created)；不存在则新建并写表头。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        workbook = load_workbook(path)
        sheet = workbook.active
        return workbook, sheet, False

    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "巡护台账"
    sheet.append(LEDGER_COLUMNS)
    for index, column in enumerate(LEDGER_COLUMNS, start=1):
        sheet.column_dimensions[chr(64 + index)].width = 14 if index != 5 else 26
    return workbook, sheet, True


def _suggestion_summary(suggestions: List[Any], limit: int = 100) -> str:
    """整改建议摘要：≤100 字，按句末标点截断。"""
    if not suggestions:
        return ""
    first = suggestions[0]
    text = first.get("text", "") if isinstance(first, dict) else str(first)
    if len(text) <= limit:
        return text
    cut = text[:limit]
    for mark in ("。", "；", "，", "、"):
        index = cut.rfind(mark)
        if index > 0:
            return cut[: index + 1]
    return cut + "…"


def _clause_brief(clauses: List[Dict[str, Any]]) -> str:
    """法规依据摘要：编号 + 法规名（最多两条）。"""
    if not clauses:
        return "未匹配到直接条款"
    parts = [f"{c.get('clause_no', '')}《{c.get('law_name', '')}》" for c in clauses[:2]]
    return "；".join(parts)


def build_row(snapshot: Dict[str, Any], seq: int = 1) -> List[Any]:
    """构造 11 列行数据（供单测与归档复用）。"""
    hazards = snapshot.get("hazards", [])
    categories = list(
        dict.fromkeys(
            h.get("category", "") for h in hazards if h.get("category") not in ("", "无")
        )
    )
    photo_paths = [
        photo.get("original_path", "")
        for photo in snapshot.get("photos", [])
        if isinstance(photo, dict)
    ]
    return [
        seq,
        snapshot.get("work_order_no", ""),
        snapshot.get("patrol_time", ""),
        snapshot.get("inspector", ""),
        snapshot.get("location", ""),
        "、".join(categories),
        snapshot.get("risk_level", ""),
        _clause_brief(snapshot.get("clauses", [])),
        _suggestion_summary(snapshot.get("suggestions", [])),
        "；".join(path for path in photo_paths if path),
        datetime.now().strftime("%Y-%m-%d %H:%M"),
    ]


_LEDGER_LOCK = threading.Lock()


def remove_ledger_row(work_order_no: str) -> Dict[str, Any]:
    """按工单编号删除台账行；台账不存在或未归档时返回 removed=False。"""
    path = ledger_path()
    if not work_order_no or not path.exists():
        return {"removed": False, "row_index": 0}

    workbook = None
    with _LEDGER_LOCK:
        try:
            workbook, sheet, _ = _ensure_workbook(path)
            for row_index in range(2, sheet.max_row + 1):
                if str(sheet.cell(row=row_index, column=2).value or "") == work_order_no:
                    sheet.delete_rows(row_index, 1)
                    workbook.save(path)
                    return {"removed": True, "row_index": row_index}
            return {"removed": False, "row_index": 0}
        except PermissionError as exc:
            log_event("ledger_locked", f"台账文件被占用：{exc}")
            raise BizError("LEDGER_LOCKED") from exc
        except OSError as exc:
            if getattr(exc, "errno", None) == errno.ENOSPC:
                raise BizError("STORAGE_FULL") from exc
            raise BizError("EXPORT_FAILED", f"台账删除失败：{exc}") from exc
        finally:
            if workbook is not None:
                try:
                    workbook.close()
                except Exception:
                    pass


def append_ledger(snapshot: Dict[str, Any], photo_missing: bool = False) -> Dict[str, Any]:
    """写入或更新台账行，返回 {action, row_index, ledger_path, total_rows}。

    输入：工单快照、照片是否存在标记
    输出：归档结果
    业务含义：形成可持续积累的巡护汇总台账，支持赛后复盘。
    """
    path = ledger_path()
    workbook = None
    try:
        workbook, sheet, created = _ensure_workbook(path)
        work_order_no = str(snapshot.get("work_order_no", ""))

        # 以工单编号列（第 2 列）建立内存索引，实现幂等
        existing_row = 0
        for row_index in range(2, sheet.max_row + 1):
            if str(sheet.cell(row=row_index, column=2).value or "") == work_order_no:
                existing_row = row_index
                break

        if existing_row:
            seq = int(sheet.cell(row=existing_row, column=1).value or existing_row - 1)
            row = build_row(snapshot, seq=seq)
            if photo_missing:
                row[9] = "照片缺失"
            for column_index, value in enumerate(row, start=1):
                sheet.cell(row=existing_row, column=column_index, value=value)
            action = "updated"
            row_index = existing_row
        else:
            seq = max((sheet.max_row or 1) - 1, 0) + 1
            row = build_row(snapshot, seq=seq)
            if photo_missing:
                row[9] = "照片缺失"
            sheet.append(row)
            action = "created"
            row_index = sheet.max_row

        workbook.save(path)
        total_rows = max(sheet.max_row - 1, 0)
        return {
            "action": action,
            "row_index": row_index,
            "ledger_path": str(path.relative_to(settings.storage.root.parent)).replace("\\", "/"),
            "total_rows": total_rows,
            "photo_missing": photo_missing,
        }
    except PermissionError as exc:
        log_event("ledger_locked", f"台账文件被占用：{exc}")
        raise BizError("LEDGER_LOCKED") from exc
    except OSError as exc:
        if getattr(exc, "errno", None) == errno.ENOSPC:
            raise BizError("STORAGE_FULL") from exc
        raise BizError("EXPORT_FAILED", f"台账写入失败：{exc}") from exc
    finally:
        if workbook is not None:
            try:
                workbook.close()
            except Exception:
                pass