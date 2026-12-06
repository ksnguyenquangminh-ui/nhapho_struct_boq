"""Primitives định dạng Word (.docx): font Times New Roman, bộ lọc LaTeX, bảng kỹ thuật & chèn hình PNG."""

from __future__ import annotations

import io
import re
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Cm, Pt
from typing import Sequence
from docx import Document
from docx.shared import RGBColor


STANDARD_DOC_FONT_PT: float = 12.0


def _set_run_font(
    run,
    size_pt: float = STANDARD_DOC_FONT_PT,
    bold: bool = False,
    italic: bool = False,
    color: RGBColor | None = None,
) -> None:
    eff_pt = max(STANDARD_DOC_FONT_PT, float(size_pt or STANDARD_DOC_FONT_PT))
    run.font.name = "Times New Roman"
    run.font.size = Pt(eff_pt)
    run.bold = bold
    run.italic = italic
    if color:
        run.font.color.rgb = color
    r_pr = run._element.get_or_add_rPr()
    r_fonts = r_pr.find(qn("w:rFonts"))
    if r_fonts is None:
        r_fonts = OxmlElement("w:rFonts")
        r_pr.insert(0, r_fonts)
    for attr in ("w:ascii", "w:hAnsi", "w:cs", "w:eastAsia"):
        r_fonts.set(qn(attr), "Times New Roman")


def _add_paragraph(
    doc: Document,
    text: str,
    size_pt: float = STANDARD_DOC_FONT_PT,
    bold: bool = False,
    italic: bool = False,
    align=WD_ALIGN_PARAGRAPH.LEFT,
    space_before: float = 2,
    space_after: float = 4,
    color: RGBColor | None = None,
):
    p = doc.add_paragraph()
    p.alignment = align
    p.paragraph_format.space_before = Pt(space_before)
    p.paragraph_format.space_after = Pt(space_after)
    p.paragraph_format.line_spacing = 1.18
    run = p.add_run(text)
    _set_run_font(run, size_pt=size_pt, bold=bold, italic=italic, color=color)
    return p


def _replace_latex_frac(text: str) -> str:
    """Thay thế toàn bộ \\frac{tử}{mẫu} kể cả khi có ngoặc nhọn lồng nhau như R_{sw}, N_{tc}."""
    while "\\frac{" in text:
        idx = text.find("\\frac{")
        i = idx + 5
        depth, end1 = 0, -1
        for k in range(i, len(text)):
            if text[k] == "{":
                depth += 1
            elif text[k] == "}":
                depth -= 1
                if depth == 0:
                    end1 = k
                    break
        if end1 == -1 or end1 + 1 >= len(text) or text[end1 + 1] != "{":
            break
        num = text[i + 1 : end1]

        j = end1 + 1
        depth, end2 = 0, -1
        for k in range(j, len(text)):
            if text[k] == "{":
                depth += 1
            elif text[k] == "}":
                depth -= 1
                if depth == 0:
                    end2 = k
                    break
        if end2 == -1:
            break
        den = text[j + 1 : end2]
        text = text[:idx] + f"({num})/({den})" + text[end2 + 1 :]
    return text


def _replace_latex_sqrt(text: str) -> str:
    """Thay thế toàn bộ \\sqrt{...} kể cả khi có ngoặc nhọn lồng nhau."""
    while "\\sqrt{" in text:
        idx = text.find("\\sqrt{")
        i = idx + 5
        depth, end = 0, -1
        for k in range(i, len(text)):
            if text[k] == "{":
                depth += 1
            elif text[k] == "}":
                depth -= 1
                if depth == 0:
                    end = k
                    break
        if end == -1:
            break
        inner = text[i + 1 : end]
        text = text[:idx] + f"√({inner})" + text[end + 1 :]
    return text


def _clean_memo_to_plain_lines(markdown_memo: str) -> list[str]:
    """Chuyển đổi ký hiệu Markdown/LaTeX từ calc_notes sang văn bản kỹ thuật sạch cho Word."""
    txt = markdown_memo.replace("**", "").replace("*", "").replace("`", "")
    txt = re.sub(r"\\text\{([^}]*)\}", r"\1", txt)
    txt = _replace_latex_frac(txt)
    txt = _replace_latex_sqrt(txt)

    replacements = [
        (r"\\psi", "ψ"),
        (r"\\left\(", "("),
        (r"\\right\)", ")"),
        (r"\\Rightarrow", "⇒"),
        (r"\\sin", "sin"),
        (r"\\approx", "≈"),
        (r"\\equiv", "≡"),
        (r"\\sum", "Σ"),
        (r"\\Delta", "Δ"),
        (r"\\in", "∈"),
        (r"\\varnothing", "Ø"),
        (r"\\alpha_m", "αm"),
        (r"\\alpha_R", "αR"),
        (r"\\alpha", "α"),
        (r"\\xi_R", "ξR"),
        (r"\\xi", "ξ"),
        (r"\\mu", "μ"),
        (r"\\nu", "ν"),
        (r"\\lambda", "λ"),
        (r"\\eta", "η"),
        (r"\\beta", "β"),
        (r"\\gamma", "γ"),
        (r"\\delta", "δ"),
        (r"\\theta", "θ"),
        (r"\\pm", "±"),
        (r"\\times", "×"),
        (r"\\cdot", "·"),
        (r"\\le", "≤"),
        (r"\\ge", "≥"),
        (r"\\max", "max"),
        (r"\^\\circ", "°"),
        (r"\\cos", "cos"),
        (r"\\perp", "⊥"),
        (r"\\parallel", "∥"),
        (r"\\rightarrow", "→"),
        (r"\\to\b", "→"),
        (r"\\mathbf", ""),
        (r"\\%", "%"),
        (r"\{", ""),
        (r"\}", ""),
        (r"\$", ""),
    ]
    for pat, rep in replacements:
        txt = re.sub(pat, rep, txt)
    return [line.strip() for line in txt.splitlines() if line.strip()]


def _add_memo_block(doc: Document, memo_md: str) -> None:
    for idx, line in enumerate(_clean_memo_to_plain_lines(memo_md)):
        _add_paragraph(
            doc,
            line,
            size_pt=10.5,
            bold=(idx == 0),
            space_before=4 if idx == 0 else 1,
            space_after=2,
        )




def _add_figure_png(doc: Document, png_bytes: bytes | None, caption: str, width_cm: float = 16.0) -> None:
    """Chèn hình PNG độ phân giải cao căn giữa kèm chú thích hình vào Thuyết minh Word."""
    if not png_bytes:
        return
    p_img = doc.add_paragraph()
    p_img.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_img.paragraph_format.space_before = Pt(6)
    p_img.paragraph_format.space_after = Pt(2)
    from exporters.report_figures import ensure_white_print_png
    clean_png = ensure_white_print_png(png_bytes) or png_bytes
    p_img.add_run().add_picture(io.BytesIO(clean_png), width=Cm(width_cm))
    _add_paragraph(doc, caption, size_pt=9.5, italic=True, align=WD_ALIGN_PARAGRAPH.CENTER, space_before=1, space_after=6)


def _add_chapter_heading(doc: Document, title: str) -> None:
    _add_paragraph(
        doc,
        title,
        size_pt=13.5,
        bold=True,
        space_before=12,
        space_after=6,
        color=RGBColor(0x1F, 0x4E, 0x78),
    )


def _add_styled_table(
    doc: Document,
    headers: Sequence[str],
    rows: Sequence[Sequence[str]],
    font_size: float = 9.5,
) -> None:
    table = doc.add_table(rows=1, cols=len(headers))
    table.style = "Table Grid"
    table.alignment = WD_TABLE_ALIGNMENT.CENTER

    hdr_cells = table.rows[0].cells
    for i, text in enumerate(headers):
        shading = parse_xml(f'<w:shd {nsdecls("w")} w:fill="1F4E78"/>')
        hdr_cells[i]._tc.get_or_add_tcPr().append(shading)
        p = hdr_cells[i].paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_before = Pt(3)
        p.paragraph_format.space_after = Pt(3)
        run = p.add_run(str(text))
        _set_run_font(run, size_pt=font_size, bold=True, color=RGBColor(0xFF, 0xFF, 0xFF))

    for row_data in rows:
        row_cells = table.add_row().cells
        for i, val in enumerate(row_data):
            p = row_cells[i].paragraphs[0]
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER if i == 0 else WD_ALIGN_PARAGRAPH.LEFT
            p.paragraph_format.space_before = Pt(2)
            p.paragraph_format.space_after = Pt(2)
            run = p.add_run(str(val))
            _set_run_font(run, size_pt=font_size)
