"""Word 正式工单生成（FR-7.1、FR-6.3、FR-7.6、NFR-6.2）。

版式：A4 纵向、1.5 倍行距、正文宋体；
结构：文头 → 基本信息表 → 隐患清单表 → 风险等级与触发规则 →
      法规依据 → 整改建议 → 附注（照片路径与简报）。
实现在内存中生成并返回 bytes，不落残文件。
"""

from __future__ import annotations

import io
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from docx.shared import Cm, Pt

from app.core.config import settings
from app.tools.llm.templates.work_order import WORK_ORDER_TITLE


def _apply_song(run, size: int | None = None, bold: bool = False) -> None:
    """统一设置 run 的中英文字体为宋体（兼容 rPr 未创建的情况）。"""
    run.font.name = "宋体"
    if size:
        run.font.size = Pt(size)
    run.bold = bold
    rpr = run._element.get_or_add_rPr()
    rfonts = rpr.get_or_add_rFonts()
    rfonts.set(qn("w:eastAsia"), "宋体")


def _set_global_font(document: Document) -> None:
    """统一正文与标题字体为宋体（含中文 eastAsia 设置）。"""
    style = document.styles["Normal"]
    style.font.name = "宋体"
    style.font.size = Pt(10.5)
    rpr = style.element.get_or_add_rPr()
    rfonts = rpr.get_or_add_rFonts()
    rfonts.set(qn("w:eastAsia"), "宋体")


def _heading(document: Document, text: str, size: int = 12) -> None:
    paragraph = document.add_paragraph()
    run = paragraph.add_run(text)
    _apply_song(run, size=size, bold=True)


def _resolve_photo(photo: Dict[str, Any]) -> Path | None:
    """返回可插入 Word 的图片路径：优先标注图，其次原图，文件不存在则跳过。"""
    for raw in (photo.get("annotated_path"), photo.get("original_path")):
        if not raw:
            continue
        path = Path(str(raw))
        if not path.is_absolute():
            # 标注图存的是相对工程根的路径，例如 storage/annotated/<record>/1.jpg
            path = settings.storage.root.parent / path
        if path.exists():
            return path
    return None


def _photo_captions(snapshot: Dict[str, Any]) -> Dict[Any, str]:
    """按照片序号汇总隐患类别，用于图注。"""
    captions: Dict[Any, List[str]] = {}
    for hazard in snapshot.get("hazards", []):
        seq = hazard.get("photo_seq")
        category = str(hazard.get("category", "") or "")
        if seq and category:
            captions.setdefault(seq, []).append(category)
    return {seq: "、".join(dict.fromkeys(names)) for seq, names in captions.items()}


def build_word(snapshot: Dict[str, Any]) -> bytes:
    """根据工单快照生成 docx 字节流（保证与页面展示一致）。

    输入：work_order 快照（八要素）
    输出：docx 二进制
    业务含义：网格员可直接下载盖章上报，减少人工排版。
    """
    document = Document()
    _set_global_font(document)

    section = document.sections[0]
    section.page_width = Cm(21)
    section.page_height = Cm(29.7)
    for paragraph in document.paragraphs:
        paragraph.paragraph_format.line_spacing = 1.5

    # ---- 文头 ----
    title = document.add_paragraph()
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = title.add_run(WORK_ORDER_TITLE)
    _apply_song(run, size=18, bold=True)

    meta = document.add_paragraph()
    meta.alignment = WD_ALIGN_PARAGRAPH.CENTER
    meta_run = meta.add_run(
        f"工单编号：{snapshot.get('work_order_no', '')}    生成时间：{snapshot.get('generated_at', datetime.now().strftime('%Y-%m-%d %H:%M'))}"
    )
    meta_run.font.size = Pt(9)
    _apply_song(meta_run, size=9)

    # ---- 基本信息 ----
    _heading(document, "一、基本信息")
    info_table = document.add_table(rows=3, cols=4)
    info_table.style = "Table Grid"
    info = [
        ("巡护人", snapshot.get("inspector", ""), "巡护时间", snapshot.get("patrol_time", "")),
        ("巡护点位", snapshot.get("location", ""), "风险等级", snapshot.get("risk_level", "")),
        ("隐患数量", str(len([h for h in snapshot.get("hazards", []) if h.get("category") != "无"])), "记录标识", snapshot.get("record_id", "")),
    ]
    for row_index, row in enumerate(info):
        for col_index, value in enumerate(row):
            cell = info_table.cell(row_index, col_index)
            cell.text = str(value)

    # ---- 隐患清单 ----
    _heading(document, "二、隐患清单")
    hazards: List[Dict[str, Any]] = snapshot.get("hazards", [])
    table = document.add_table(rows=1, cols=6)
    table.style = "Table Grid"
    headers = ["序号", "隐患类别", "来源照片", "置信度", "位置描述", "判定"]
    for index, header in enumerate(headers):
        table.rows[0].cells[index].text = header
    for index, hazard in enumerate(hazards, start=1):
        cells = table.add_row().cells
        cells[0].text = str(index)
        cells[1].text = str(hazard.get("category", ""))
        seq = hazard.get("photo_seq", 0)
        cells[2].text = f"第 {seq} 张" if seq else "—"
        cells[3].text = f"{float(hazard.get('confidence', 0)):.2f}"
        cells[4].text = str(hazard.get("position_desc", ""))
        cells[5].text = str(hazard.get("hazard_status", "正式隐患"))

    # ---- 风险等级 ----
    _heading(document, "三、风险等级与判定依据")
    document.add_paragraph(str(snapshot.get("rule_text", "")))

    # ---- 法规依据 ----
    _heading(document, "四、法规依据")
    for clause in snapshot.get("clauses", []):
        paragraph = document.add_paragraph()
        paragraph.add_run(f"{clause.get('law_name', '')} {clause.get('clause_no', '')}：").bold = True
        paragraph.add_run(str(clause.get("text", "")))

    # ---- 整改建议 ----
    _heading(document, "五、整改建议")
    for index, suggestion in enumerate(snapshot.get("suggestions", []), start=1):
        text = suggestion.get("text", "") if isinstance(suggestion, dict) else str(suggestion)
        responsible = suggestion.get("responsible", "") if isinstance(suggestion, dict) else ""
        deadline = suggestion.get("deadline", "") if isinstance(suggestion, dict) else ""
        suffix = f"（责任主体：{responsible}；时限：{deadline}）" if responsible else ""
        document.add_paragraph(f"{index}. {text}{suffix}")

    # ---- 附注 ----
    _heading(document, "六、附注")
    photos = snapshot.get("photos", [])
    if photos:
        document.add_paragraph("现场照片：")
        captions = _photo_captions(snapshot)
        for photo in photos:
            seq = photo.get("seq", "")
            has_annotation = bool(photo.get("annotated_path"))
            caption = f"第 {seq} 张现场照片" if seq else "现场照片"
            notes = [captions.get(seq, "")] if captions.get(seq) else []
            if has_annotation:
                notes.append("含隐患标注")
            if notes:
                caption += f"（{'，'.join(notes)}）"
            document.add_paragraph(caption)
            image_path = _resolve_photo(photo)
            if image_path:
                # 版心宽度约 15.9cm，8cm 宽更适合放入附注，避免图片过大
                document.add_picture(str(image_path), width=Cm(8))
                document.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
            else:
                document.add_paragraph(str(photo.get("original_path", "照片文件缺失")))
    else:
        # 兼容旧快照：只有路径、没有照片记录时退回文本
        for raw in snapshot.get("photo_paths", []):
            document.add_paragraph(str(raw))
    if snapshot.get("briefing_text"):
        document.add_paragraph("上报简报：")
        document.add_paragraph(str(snapshot["briefing_text"]))

    stream = io.BytesIO()
    document.save(stream)
    return stream.getvalue()