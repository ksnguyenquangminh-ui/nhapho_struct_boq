"""Tiện ích định dạng chung cho bộ hồ sơ Quản Lý & Nghiệm Thu Công trình (.docx)."""

from __future__ import annotations

from datetime import datetime

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Cm, Pt

from exporters.word_report_primitives import _add_paragraph


def _new_vn_doc() -> Document:
    doc = Document()
    normal_style = doc.styles["Normal"]
    normal_style.font.name = "Times New Roman"
    normal_style.font.size = Pt(12.0)
    for sec in doc.sections:
        sec.top_margin = Cm(2.0)
        sec.bottom_margin = Cm(2.0)
        sec.left_margin = Cm(2.2)
        sec.right_margin = Cm(1.8)
    return doc


def _add_national_header(doc: Document, title: str, subtitle: str = "") -> None:
    _add_paragraph(
        doc,
        "CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM\nĐộc lập - Tự do - Hạnh phúc\n----------------",
        size_pt=12.0,
        bold=True,
        align=WD_ALIGN_PARAGRAPH.CENTER,
        space_after=6,
    )
    _add_paragraph(doc, title, size_pt=13.5, bold=True, align=WD_ALIGN_PARAGRAPH.CENTER, space_before=4, space_after=3)
    if subtitle:
        _add_paragraph(doc, subtitle, size_pt=12.0, italic=True, align=WD_ALIGN_PARAGRAPH.CENTER, space_after=8)


def _fmt_vnd(v: float) -> str:
    return f"{float(v or 0.0):,.0f}"


def _fmt_vn_date(date_str: str, long_form: bool = True) -> str:
    """Định dạng ngày chuẩn thể thức văn bản hành chính Việt Nam."""
    raw = str(date_str or "").strip()
    if not raw:
        return "ngày .... tháng .... năm 20...." if long_form else "—"
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y"):
        try:
            dt = datetime.strptime(raw[:10], fmt)
            return f"ngày {dt.day:02d} tháng {dt.month:02d} năm {dt.year}" if long_form else dt.strftime("%d/%m/%Y")
        except ValueError:
            continue
    return raw
