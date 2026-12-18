"""导出文件名规则与中文编码（FR-7.1、NFR-6.2）。

格式：巡护工单_{工单编号}_{巡护点位}.docx
要求：非法字符替换为下划线；超长截断但完整保留工单编号；
生成 RFC 5987 的 filename* 值，保证中文文件名在各浏览器可下载。
"""

from __future__ import annotations

import re
from urllib.parse import quote

_ILLEGAL = re.compile(r'[\\/:*?"<>|\r\n\t]')
_MAX_LENGTH = 120


def sanitize(text: str) -> str:
    """清洗文件名中的非法字符。"""
    cleaned = _ILLEGAL.sub("_", (text or "").strip())
    return re.sub(r"_+", "_", cleaned).strip("_. ")


def build_filename(work_order_no: str, location: str) -> str:
    """生成下载文件名（不含路径）。"""
    prefix = "巡护工单"
    number = sanitize(work_order_no) or "HH-00000000-000"
    place = sanitize(location.replace("/", "_")) or "未标注点位"
    filename = f"{prefix}_{number}_{place}.docx"
    if len(filename) > _MAX_LENGTH:
        # 截断点位部分，确保工单编号与扩展名完整
        keep = _MAX_LENGTH - len(f"{prefix}_{number}_.docx")
        filename = f"{prefix}_{number}_{place[: max(keep, 4)]}.docx"
    return filename


def content_disposition(filename: str, fallback: str = "work_order.docx") -> str:
    """生成同时兼容 ASCII 与 UTF-8 的 Content-Disposition 值。"""
    ascii_fallback = filename.encode("ascii", "ignore").decode("ascii").strip()
    if not ascii_fallback or ascii_fallback.startswith("."):
        # 纯中文文件名会被裁成只剩扩展名，改用调用方给的安全兜底名
        ascii_fallback = fallback
    encoded = quote(filename, safe="")
    return f"attachment; filename=\"{ascii_fallback}\"; filename*=UTF-8''{encoded}"