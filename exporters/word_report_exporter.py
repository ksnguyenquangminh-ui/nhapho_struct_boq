from core.design.advanced_tcvn_checks import check_beam_end_anchorage_tcvn5574
from models.project_model import get_story_scope_note
from core.qa_qc_gatekeeper import evaluate_project_qa_qc
"""Xuất Thuyết minh tính toán kết cấu đầy đủ đồng bộ 100% (Tab 1 -> Tab 5) ra Word (.docx)."""

import io
import logging
import re
from datetime import datetime
from typing import Sequence

logger = logging.getLogger(__name__)

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Cm, Pt, RGBColor

from config.materials import calc_alpha_R, calc_xi_R, get_concrete, get_rebar
from config.standards_registry import get_project_standards_registry
from exporters.report_figures import (
    render_beam_elevation_png,
    render_column_nm_png,
    render_frame_moment_envelope_png,
    render_structural_plan_png,
)
from core.rebar_bbs_cutting import optimize_rebar_cutting
from core.rebar_bbs_generator import generate_project_bbs_items
from core.analysis.load_transfer import build_full_load_transfer_report
from core.analysis.fem_audit_report import (
    build_beam_hand_check,
    build_column_hand_check,
    build_comprehensive_analysis_memo,
    build_joint_hand_check,
    build_members_audit_rows,
    build_nodes_audit_rows,
)
from core.analysis.verification import (
    pick_wind_audit_combo,
    run_solver_benchmarks,
    verify_beam_statics,
    verify_global_equilibrium_all_combos,
    verify_joint_equilibrium,
    verify_story_axial_equilibrium,
    verify_story_shear_equilibrium,
)
from core.boq.boq_aggregator import BOQReport
from core.design.preliminary_sizing import calc_preliminary_sizing
from core.design.foundation_settlement_eccentric import (
    calc_foundation_settlement_tcvn9362,
    design_eccentric_footing_and_strap_beam,
    infer_default_edge_eccentricity_m,
)
from core.loads.dead_live_load import get_default_finishing_layers
from core.loads.wind_load import calc_wind_loads_by_story
from models.project_model import ProjectInfo
from models.project_model import resolve_effective_building_grade
from models.result_model import ProjectResults
from utils.calc_notes import (
    build_aux_calc_memo,
    build_beam_calc_memo,
    build_column_calc_memo,
    build_column_k_factor_memo,
    build_foundation_calc_memo,
    build_frame_calc_memo,
    build_load_calc_memo,
    build_load_transfer_memo,
    build_preliminary_glossary_memo,
    build_slab_calc_memo,
    build_stair_calc_memo,
)


def _set_run_font(
    run,
    size_pt: float = 12,
    bold: bool = False,
    italic: bool = False,
    color: RGBColor | None = None,
) -> None:
    run.font.name = "Times New Roman"
    run.font.size = Pt(size_pt)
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
    size_pt: float = 11.5,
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
    p_img.add_run().add_picture(io.BytesIO(png_bytes), width=Cm(width_cm))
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


def export_report_to_word_bytes(
    info: ProjectInfo,
    results: ProjectResults,
    boq_report: BOQReport | None = None,
    frame_bundle=None,
    finishing_layers=None,
    building_analysis=None,
    k_col_eccentricity: float = 1.25,
    boq_settings=None,
    warnings_out: list[str] | None = None,
) -> bytes:
    """Xuất Thuyết minh tính toán kết cấu đầy đủ (đồng bộ tải ô sàn, cầu thang, gió Gf 2 phương, FEM Audit & BOQ) sang .docx."""
    effective_layers = finishing_layers if finishing_layers is not None else get_default_finishing_layers()
    doc = Document()

    def _record_export_warning(section_label: str, exc: Exception) -> None:
        msg = f"Thiếu mục '{section_label}' khi xuất Word (.docx): {exc}"
        logger.warning(msg, exc_info=True)
        if warnings_out is not None:
            warnings_out.append(msg)
        _add_paragraph(
            doc,
            f"[Cảnh báo xuất hồ sơ] Không thể dựng {section_label} ({exc}). Vui lòng kiểm tra dữ liệu đầu vào trước khi phát hành.",
            size_pt=9.0,
            italic=True,
        )

    for sec in doc.sections:
        sec.page_width = Cm(21.0)
        sec.page_height = Cm(29.7)
        sec.top_margin = Cm(2.0)
        sec.bottom_margin = Cm(2.0)
        sec.left_margin = Cm(2.5)
        sec.right_margin = Cm(1.8)

    _add_paragraph(
        doc,
        "THUYẾT MINH TÍNH TOÁN KẾT CẤU & BÓC TÁCH KHỐI LƯỢNG",
        size_pt=16,
        bold=True,
        align=WD_ALIGN_PARAGRAPH.CENTER,
        space_before=6,
        space_after=4,
        color=RGBColor(0x1F, 0x4E, 0x78),
    )
    _add_paragraph(
        doc,
        f"CÔNG TRÌNH: {info.project_name.upper()}",
        size_pt=13,
        bold=True,
        align=WD_ALIGN_PARAGRAPH.CENTER,
        space_after=10,
    )

    sw = info.stairwell
    sw_desc = (
        f"Ô ({info.grid.x_labels[sw.bay_ix]}–{info.grid.x_labels[sw.bay_ix + 1]})×"
        f"({info.grid.y_labels[sw.bay_iy]}–{info.grid.y_labels[sw.bay_iy + 1]}), "
        f"phương vế {sw.span_direction}, bản dày {sw.waist_mm} mm ({sw.num_steps} bậc)"
        if sw.enabled
        else "Chưa định vị ô cầu thang riêng trên mặt bằng"
    )

    meta_table_rows = [
        ("Tên công trình", info.project_name),
        ("Địa điểm xây dựng", info.location),
        ("Chủ đầu tư", info.client_name or "(Chưa khai báo)"),
        ("Kỹ sư thực hiện", info.engineer_name or "(Chưa khai báo)"),
        (
            "Quy mô & Cấp công trình",
            f"{info.num_stories} tầng | Tổng chiều cao H = {info.total_height_m} m | "
            f"{resolve_effective_building_grade(info)} (TT 34/2026/TT-BXD)",
        ),
        (
            "Kích thước mặt bằng",
            f"Rộng {info.grid.total_width_m} m × Dài {info.grid.total_length_m} m "
            f"(Diện tích XD = {info.grid.footprint_area_m2} m²; Tổng sàn = {info.total_floor_area_m2} m²)",
        ),
        ("Định vị Cầu thang bộ", sw_desc),
        (
            "Địa chất & Giải pháp móng",
            f"{info.soil.foundation_type} (Df = {info.soil.foundation_depth_m} m; Cổ móng = {float(getattr(info.soil, 'foundation_neck_height_m', 1.0) or 0.0):.2f} m) | "
            + (
                f"Cọc {info.soil.pile_section_mm}×{info.soil.pile_section_mm}, P_tk = {info.soil.pile_capacity_kN:.0f} kN"
                if info.soil.foundation_type == "Móng cọc ép"
                else f"Cường độ nền R = {info.soil.soil_bearing_R0_kPa:.0f} kPa"
            )
            + (
                " [Hồ sơ địa chất chi tiết]"
                if getattr(info.soil, "soil_input_mode", "quick_tcvn") == "geotech_report"
                else " [Chọn nhanh TCVN 9362]"
            ),
        ),
        (
            "Tham số tải trọng & Gió",
            f"Vùng gió {info.wind_zone} (Địa hình {info.terrain_category}, Gf = {info.wind_gf:.2f}, chắn mái {info.parapet_height_m:.1f} m) | "
            f"Che chắn hông X: {getattr(info, 'wind_side_exposure', 'Độc lập (không che chắn)')}"
            + (f" (nhà bên {float(getattr(info, 'wind_neighbor_height_m', 0.0) or 0.0):.1f} m)" if float(getattr(info, 'wind_neighbor_height_m', 0.0) or 0.0) > 1e-4 and getattr(info, 'wind_side_exposure', '') != 'Độc lập (không che chắn)' else "")
            + f" | Giảm HT ψ_n: {'Bật' if info.use_live_load_reduction else 'Tắt'}",
        ),
        ("Ngày xuất hồ sơ", datetime.now().strftime("%d/%m/%Y %H:%M")),
    ]
    _add_styled_table(doc, ["Thông số", "Nội dung chi tiết"], meta_table_rows, font_size=10.2)

    # Bảng Quy mô chiều cao tầng & Cổ móng (chuẩn Tầng 1..N)
    _neck_h_doc = max(0.0, float(getattr(info.soil, "foundation_neck_height_m", 1.0) or 0.0))
    _first_st = info.stories[0].name if info.stories else "Tầng 1"
    _st_scale_rows = []
    if _neck_h_doc > 1e-4:
        _st_scale_rows.append(
            [
                "Cổ móng",
                f"{_neck_h_doc:.2f}",
                f"Móng → {_first_st}",
                f"-{_neck_h_doc:.2f} → ±0.00",
                "Ngầm (đưa vào FEM & BOQ; không tính gió)",
            ]
        )
    _elev_acc = 0.0
    for _si, _st in enumerate(info.stories):
        _elev_acc = round(_elev_acc + float(_st.height_m), 2)
        _st_scale_rows.append(
            [
                _st.name,
                f"{_st.height_m:.2f}",
                get_story_scope_note(info.stories, _si),
                f"+{_elev_acc:.2f}",
                f"{_st.usage}",
            ]
        )
    if info.stories:
        _st_scale_rows.append(
            [
                "Tầng Mái",
                "—",
                "Đỉnh công trình (Dầm–Sàn mái)",
                f"+{_elev_acc:.2f}",
                f"{info.stories[-1].usage} (Dầm & Sàn Tầng Mái)",
            ]
        )
    if _st_scale_rows:
        _add_paragraph(doc, "Bảng 0.1. Quy mô chiều cao Cổ móng & các tầng công trình:", size_pt=10.5, bold=True, space_before=6)
        _add_styled_table(
            doc,
            ["Tên tầng", "Chiều cao (m)", "Ghi chú phạm vi", "Cao độ đỉnh (m)", "Công năng / Ghi chú"],
            _st_scale_rows,
            font_size=9.0,
        )

    # Bảng 0.2: Phiếu Kiểm soát Chất lượng Hồ sơ (QA/QC — 8 tiêu chí TCVN)
    _qa_doc = evaluate_project_qa_qc(
        info=info,
        results=results,
        full_res=building_analysis,
        stale_parts=[],
        finishing_layers=effective_layers,
    )
    _add_paragraph(
        doc,
        f"Bảng 0.2. Phiếu Kiểm soát Chất lượng Hồ sơ (QA/QC — 8 tiêu chí TCVN): {_qa_doc['summary_badge'].replace('✅ ', '').replace('⚠️ ', '').replace('❌ ', '')}",
        size_pt=10.5,
        bold=True,
        space_before=6,
    )
    _qa_rows = [
        [
            c["code"],
            c["criterion"],
            c["status_label"].replace("✅ ", "").replace("⚠️ ", "").replace("❌ ", "").replace("⚪ ", ""),
            c["detail"],
        ]
        for c in _qa_doc["checks"]
    ]
    _add_styled_table(
        doc,
        ["Mã", "Tiêu chí kiểm soát thẩm tra", "Trạng thái", "Kết quả đối chiếu"],
        _qa_rows,
        font_size=8.6,
    )

    # --- CHƯƠNG 1: TIÊU CHUẨN, VẬT LIỆU & CHỌN SƠ BỘ TIẾT DIỆN ---
    _add_chapter_heading(doc, "CHƯƠNG 1. CƠ SỞ TIÊU CHUẨN, VẬT LIỆU & CHỌN SƠ BỘ TIẾT DIỆN")

    std_registry = get_project_standards_registry(info, k_ecc=k_col_eccentricity)
    _add_paragraph(
        doc,
        f"1.0. Danh mục Văn bản Pháp lý, Quy chuẩn & Tiêu chuẩn áp dụng ({len(std_registry)} văn bản — cập nhật 2026)",
        size_pt=11.5,
        bold=True,
        space_before=4,
    )
    _add_paragraph(
        doc,
        "Hồ sơ được tính toán, kiểm tra và lập thuyết minh tuân thủ đồng bộ khung pháp lý hiện hành "
        "(Luật Xây dựng 135/2025/QH15; Nghị định 206, 207, 212, 217/2026/NĐ-CP; Thông tư 34/2026/TT-BXD; "
        "Thông tư 12/2021/TT-BXD — VBHN 36/2026), Quy chuẩn kỹ thuật quốc gia (QCVN 02:2022/BXD, QCVN 03:2022/BXD) "
        "và hệ thống Tiêu chuẩn thiết kế hiện hành (TCVN 13967:2024, TCVN 2737:2023, TCVN 5574:2018, "
        "TCVN 9386-1 & 5:2025, TCVN 1651-1 & 2:2018, TCVN 9362:2012, TCVN 10304:2025, TCVN 9351/9393/9394/4453).",
        size_pt=10.2,
        space_after=4,
    )
    std_tbl_rows = [
        [
            r["Nhóm"],
            r["Ký hiệu"],
            f"{r['Tên văn bản / Tiêu chuẩn']}\n→ {r['Phạm vi áp dụng trong hệ thống']}",
            r["Đang áp dụng cho dự án"],
        ]
        for r in std_registry
    ]
    _add_styled_table(
        doc,
        ["Nhóm", "Ký hiệu", "Tên văn bản / Tiêu chuẩn & Phạm vi áp dụng", "Áp dụng cho dự án"],
        std_tbl_rows,
        font_size=8.2,
    )

    conc = get_concrete(info.materials.concrete_grade)
    r_main = get_rebar(info.materials.main_rebar_grade)
    r_slab = get_rebar(info.materials.slab_rebar_grade)
    r_stir = get_rebar(info.materials.stirrup_rebar_grade)

    _add_paragraph(doc, "1.1. Thông số cơ lý vật liệu tính toán", size_pt=11.5, bold=True, space_before=6)
    mat_rows = [
        (f"Bê tông kết cấu {conc.name} (~{conc.equiv_mac})", f"Rb = {conc.Rb} MPa; Rbt = {conc.Rbt} MPa; Eb = {conc.Eb:,.0f} MPa"),
        (f"Thép dọc dầm, cột, móng ({r_main.name})", f"Rs = {r_main.Rs} MPa; Rsc = {r_main.Rsc} MPa; ξR = {calc_xi_R(r_main.name)}; αR = {calc_alpha_R(r_main.name)}"),
        (f"Thép bản sàn & cầu thang ({r_slab.name})", f"Rs = {r_slab.Rs} MPa; αR = {calc_alpha_R(r_slab.name)}"),
        (f"Thép đai chịu cắt ({r_stir.name})", f"Rsw = {r_stir.Rsw} MPa; Es = {r_stir.Es:,.0f} MPa"),
    ]
    _add_styled_table(doc, ["Loại vật liệu", "Chỉ tiêu cơ lý tính toán (TCVN 5574:2018)"], mat_rows, font_size=10.0)

    _add_paragraph(doc, "1.2. Chọn sơ bộ kích thước kết cấu theo tiêu chuẩn", size_pt=11.5, bold=True, space_before=6)
    prelim = calc_preliminary_sizing(
        info,
        finishing_layers=effective_layers,
        k_col_eccentricity=k_col_eccentricity,
    )
    chosen_labels = [
        f"h_s = {info.preliminary.slab_h_mm} mm",
        f"{info.preliminary.main_beam_b_mm} × {info.preliminary.main_beam_h_mm} mm",
        f"{info.preliminary.sec_beam_b_mm} × {info.preliminary.sec_beam_h_mm} mm",
        f"{info.preliminary.col_b_mm} × {info.preliminary.col_h_mm} mm",
        "Chi tiết Bước 4",
    ]
    pre_rows = [
        [
            it.element_name,
            it.governing_input,
            it.formula_used,
            it.calc_range,
            it.recommended_size,
            chosen_labels[i] if i < len(chosen_labels) else it.recommended_size,
        ]
        for i, it in enumerate(prelim.items)
    ]
    _add_styled_table(
        doc,
        ["Cấu kiện", "Thông số bất lợi", "Công thức chọn sơ bộ", "Khoảng tính toán", "Đề xuất", "Kích thước chọn"],
        pre_rows,
        font_size=8.3,
    )
    for it in prelim.items:
        _add_paragraph(doc, f"• {it.element_name}: {it.calc_memo}", size_pt=10.0, space_after=2)
    _add_memo_block(doc, build_column_k_factor_memo(prelim.k_col_eccentricity))
    _add_memo_block(doc, build_preliminary_glossary_memo())

    try:
        _add_figure_png(
            doc,
            render_structural_plan_png(info),
            f"Hình 1.1. Mặt bằng kết cấu lưới trục, cột, dầm, ban công & cầu thang — {info.project_name}",
        )
    except Exception as exc:
        _record_export_warning("Hình 1.1 (Mặt bằng kết cấu)", exc)

    # --- CHƯƠNG 2: TẢI TRỌNG, GIÓ 2 PHƯƠNG & SƠ ĐỒ TRUYỀN TẢI 4 CẤP ---
    _add_chapter_heading(doc, "CHƯƠNG 2. TẢI TRỌNG TÁC DỤNG & TỔ HỢP TẢI TRỌNG (TCVN 2737:2023)")
    wind_gf = float(info.wind_gf)
    parapet_h = float(info.parapet_height_m)
    wind_rows_y = calc_wind_loads_by_story(info, direction="Y", gust_factor_Gf=wind_gf, parapet_height_m=parapet_h)
    wind_rows_x = calc_wind_loads_by_story(info, direction="X", gust_factor_Gf=wind_gf, parapet_height_m=parapet_h)
    _add_memo_block(doc, build_load_calc_memo(info, effective_layers, wind_rows_y, "Y"))

    if info.special_loads:
        _add_paragraph(doc, "Bảng 2.0. Danh mục tải trọng đặc biệt trên ô sàn (Bồn nước, thiết bị...):", size_pt=10.5, bold=True, space_before=4)
        sp_rows = [
            [
                sp.load_id,
                info.stories[sp.story_index].name if 0 <= sp.story_index < len(info.stories) else f"T{sp.story_index + 1}",
                sp.bay_key,
                sp.name,
                f"{sp.gk_kN:.1f}",
                f"{sp.qk_kN:.1f}",
                f"{sp.gamma_f_g:.2f} / {sp.gamma_f_q:.2f}",
            ]
            for sp in info.special_loads
        ]
        _add_styled_table(
            doc,
            ["Mã", "Tầng", "Mã ô", "Tên tải đặc biệt", "gk (kN)", "qk (kN)", "γf_g / γf_q"],
            sp_rows,
            font_size=8.8,
        )

    if wind_rows_y:
        _add_paragraph(doc, f"Bảng 2.1a. Tải trọng gió theo phương dọc Y (Gf = {wind_gf:.2f}, chắn mái {parapet_h:.1f} m):", size_pt=10.5, bold=True, space_before=4)
        w_table_y = [
            [
                r.story_name,
                f"+{r.elevation_m:.2f}",
                f"{r.ze_m:.2f}",
                f"{r.k_ze:.4f} / {getattr(r, 'k_h', r.k_ze):.4f}",
                f"+{r.c_windward} / {r.c_leeward}",
                f"{r.wd_total_kN_m2:.3f}",
                f"{r.force_d_kN:.1f}",
            ]
            for r in wind_rows_y
        ]
        _add_styled_table(
            doc,
            ["Tầng", "Cao độ (m)", "ze (m)", "k(ze) / k(h)", "c đẩy/hút", "Wd (kN/m²)", "Lực gió Fd (kN)"],
            w_table_y,
            font_size=9.0,
        )

    if wind_rows_x:
        _w_exp = str(getattr(info, "wind_side_exposure", "Độc lập (không che chắn)") or "Độc lập (không che chắn)")
        _w_nb = max(0.0, float(getattr(info, "wind_neighbor_height_m", 0.0) or 0.0))
        _has_shield_x = (_w_exp != "Độc lập (không che chắn)") and (_w_nb > 1e-4)
        _wx_hdr_note = f"; {_w_exp}, nhà bên cao {_w_nb:.1f} m" if _has_shield_x else "; Độc lập (không che chắn)"
        _add_paragraph(
            doc,
            f"Bảng 2.1b. Tải trọng gió theo phương ngang X (Gf = {wind_gf:.2f}, chắn mái {parapet_h:.1f} m{_wx_hdr_note}):",
            size_pt=10.5,
            bold=True,
            space_before=4,
        )
        w_table_x = [
            [
                r.story_name,
                f"+{r.elevation_m:.2f}",
                f"{r.ze_m:.2f}",
                f"{r.k_ze:.4f} / {getattr(r, 'k_h', r.k_ze):.4f}",
                f"+{r.c_windward} / {r.c_leeward}",
                f"{r.wd_total_kN_m2:.3f}",
                f"{r.force_d_kN:.1f}",
                *( [getattr(r, "shielded_note", "") or "Độc lập (100%)"] if _has_shield_x else [] ),
            ]
            for r in wind_rows_x
        ]
        _wx_cols = ["Tầng", "Cao độ (m)", "ze (m)", "k(ze) / k(h)", "c đẩy/hút", "Wd (kN/m²)", "Lực gió Fd (kN)"]
        if _has_shield_x:
            _wx_cols.append("Che chắn hông")
        _add_styled_table(doc, _wx_cols, w_table_x, font_size=8.8 if _has_shield_x else 9.0)
        if _has_shield_x:
            _add_paragraph(
                doc,
                f"Lưu ý thẩm tra: Gió phương X áp dụng chế độ {_w_exp} với nhà kế bên cao {_w_nb:.1f} m "
                "(phần vượt trên mái nhà bên vẫn chịu 100% áp lực gió; gió mặt tiền phương Y giữ nguyên 100%).",
                size_pt=9.5,
                italic=True,
                space_after=4,
            )

    _add_paragraph(
        doc,
        "2.2. Sơ đồ truyền tải trọng 4 cấp (Sàn/Thang/BC → Dầm → Cột → Móng) & Kiểm soát bảo toàn",
        size_pt=11.5,
        bold=True,
        space_before=8,
    )
    lt_report = build_full_load_transfer_report(info, finishing_layers=effective_layers)
    lt_src_rows = [
        [
            src_name,
            f"{v_std:,.1f}",
            f"{lt_report.source_totals_des_kN.get(src_name, 0.0):,.1f}",
            f"{round(100.0 * lt_report.source_totals_des_kN.get(src_name, 0.0) / max(lt_report.total_source_des_kN, 1e-6), 1):.1f}%",
        ]
        for src_name, v_std in lt_report.source_totals_std_kN.items()
    ]
    lt_src_rows.append(
        [
            f"TỔNG NGUỒN TẢI ĐẦU VÀO (γ_n = {lt_report.gamma_n})",
            f"{lt_report.total_source_std_kN:,.1f}",
            f"{lt_report.total_source_des_kN:,.1f}",
            "100.0%",
        ]
    )
    if lt_report.live_load_reduction_applied and lt_report.live_load_reduction_des_kN > 0:
        lt_src_rows.append(
            [
                "Giảm hoạt tải theo số tầng ψ_n (TCVN 2737 §8.3.3)",
                f"-{lt_report.live_load_reduction_std_kN:,.1f}",
                f"-{lt_report.live_load_reduction_des_kN:,.1f}",
                "Áp dụng Cột & Móng",
            ]
        )
    lt_src_rows.append(
        [
            "TỔNG TẢI XUỐNG NỀN MÓNG (ĐỐI CHIẾU)",
            f"{lt_report.total_at_foundations_std_kN:,.1f}",
            f"{lt_report.total_at_foundations_des_kN:,.1f}",
            "ĐẠT" if lt_report.balance_ok else "LỆCH",
        ]
    )
    _add_styled_table(
        doc,
        ["Nguồn tải trọng / Cấp đối chiếu", "Tiêu chuẩn (kN)", "Tính toán (kN)", "Tỷ trọng / KL"],
        lt_src_rows,
        font_size=9.0,
    )
    if lt_report.foundation_items:
        _add_paragraph(doc, "Bảng tổng hợp tải trọng truyền xuống hệ móng theo trục:", size_pt=10.5, bold=True, space_before=4)
        lt_fnd_rows = [
            [
                f.foundation_id,
                f.axes_included,
                f"{f.N_dead_std_kN:,.1f}",
                f"{f.N_live_std_kN:,.1f}",
                f"{f.N_std_total_kN:,.1f}",
                f"{f.N_design_total_kN:,.1f}",
                f"{f.share_pct:.1f}%",
            ]
            for f in lt_report.foundation_items
        ]
        _add_styled_table(
            doc,
            ["Ký hiệu móng", "Trục cột", "TT tc (kN)", "HT tc (kN)", "Tổng N_tc (kN)", "Tổng N_tt (kN)", "Tỷ trọng"],
            lt_fnd_rows,
            font_size=8.8,
        )
    _add_memo_block(doc, build_load_transfer_memo(info, lt_report))

    # --- CHƯƠNG 3: PHÂN TÍCH KHUNG & THIẾT KẾ PHẦN THÂN ---
    _add_chapter_heading(doc, "CHƯƠNG 3. PHÂN TÍCH KHUNG & THIẾT KẾ CỐT THÉP PHẦN THÂN")

    _all_rebar_recs = (
        list(results.slab_results)
        + list(results.beam_results)
        + list(results.column_results)
        + list(results.foundation_results)
        + list(results.stair_results)
    )
    _custom_recs = [x for x in _all_rebar_recs if str(x.get("rebar_source", "")).startswith("✍️")]
    if _custom_recs:
        _n_custom_ok = sum(1 for x in _custom_recs if str(x.get("overall_status", "")).upper() == "ĐẠT")
        _add_paragraph(
            doc,
            f"Ghi chú phương án cốt thép: Có {len(_custom_recs)} cấu kiện được kỹ sư tự chọn cốt thép và chạy bài toán "
            f"kiểm tra lại theo TCVN 5574:2018 ({_n_custom_ok}/{len(_custom_recs)} cấu kiện ĐẠT); các cấu kiện còn lại "
            f"sử dụng phương án tự tính mặc định của hệ thống. Bảng BOQ và thống kê số hiệu thép (BBS) được tổng hợp "
            f"theo đúng phương án hiệu lực này.",
            size_pt=10.2,
            italic=True,
            space_after=4,
        )

    if building_analysis is not None:
        _add_paragraph(doc, "3.0a. Tổng hợp Phân tích Toàn công trình (2 phương X–Y) & Kiểm soát chuyển vị", size_pt=11.5, bold=True)
        cnt = building_analysis.summary_counts
        drift_lim = building_analysis.drift_limit_mm
        drift_x_ok = "ĐẠT" if building_analysis.max_drift_x_mm <= drift_lim else "KHÔNG ĐẠT"
        drift_y_ok = "ĐẠT" if building_analysis.max_drift_y_mm <= drift_lim else "KHÔNG ĐẠT"
        sync_ok = "KHỚP" if building_analysis.lt_vs_fem_diff_pct <= 1.0 else "CẦN KIỂM TRA"

        bldg_rows = [
            ("Số lượng khung giải FEM", f"{cnt.get('n_frames_x', 0)} khung ngang X + {cnt.get('n_frames_y', 0)} khung dọc Y"),
            (
                "Tổng cấu kiện dầm đang bật",
                f"{cnt.get('n_main_beams', 0)} Dầm chính (DC) • {cnt.get('n_long_beams', 0)} Dầm dọc (DD) • {cnt.get('n_sec_beams', 0)} Dầm phụ (DP)",
            ),
            (
                "Tổng đoạn cột toàn nhà",
                f"{cnt.get('n_columns', 0)} đoạn cột ({cnt.get('n_unique_col_sections', 1)} loại tiết diện theo tầng)",
            ),
            (
                "Chuyển vị đỉnh gió SLS — Phương X",
                f"Δ_X = {building_analysis.max_drift_x_mm:.2f} mm / [H/500] = {drift_lim:.2f} mm → {drift_x_ok}",
            ),
            (
                "Chuyển vị đỉnh gió SLS — Phương Y",
                f"Δ_Y = {building_analysis.max_drift_y_mm:.2f} mm / [H/500] = {drift_lim:.2f} mm → {drift_y_ok}",
            ),
            (
                "Đối chiếu tổng tải chân cột Tab 2 ↔ FEM (ULS-1)",
                f"Tab 2: {building_analysis.total_lt_base_N_des_kN:,.1f} kN | "
                f"FEM X: {building_analysis.total_fem_base_N_uls1_x_kN:,.1f} kN | "
                f"FEM Y: {building_analysis.total_fem_base_N_uls1_y_kN:,.1f} kN "
                f"(Δ = {building_analysis.lt_vs_fem_diff_pct:.2f}% → {sync_ok})",
            ),
        ]
        _nk_cnt = int(cnt.get("n_neck_columns", 0) or 0)
        _dk_cnt = int(cnt.get("n_tie_beams", 0) or 0)
        _nk_h_ba = float(getattr(building_analysis, "foundation_neck_height_m", 0.0) or 0.0)
        if _nk_cnt > 0 or _dk_cnt > 0:
            bldg_rows.insert(
                3,
                (
                    "Hệ Cổ móng & Đà kiềng (FEM ngầm)",
                    f"{_nk_cnt} đốt Cổ móng (H_cổ = {_nk_h_ba:.2f} m) • {_dk_cnt} đoạn Đà kiềng tại cốt ±0.00",
                ),
            )
        _add_styled_table(doc, ["Chỉ tiêu tổng hợp toàn nhà", "Kết quả phân tích & đối chiếu TCVN"], bldg_rows, font_size=9.2)

        # Bảng 3.0b: Kiểm tra Chuyển vị ngang đỉnh (H/500) & Độ lệch tầng (h_i/300)
        _dr_x = list(getattr(building_analysis, "story_drift_x", []) or [])
        _dr_y = list(getattr(building_analysis, "story_drift_y", []) or [])
        if _dr_x or _dr_y:
            _add_paragraph(
                doc,
                f"Bảng 3.0b. Kiểm tra Chuyển vị ngang đỉnh (H/500 = {drift_lim:.1f} mm) & Độ lệch tầng (hᵢ/300 — SLS-WIND, độ cứng đã nứt 0.5·Eb dầm / 0.7·Eb cột):",
                size_pt=10.5,
                bold=True,
                space_before=5,
            )
            _dr_rows = []
            _n_dr = max(len(_dr_x), len(_dr_y))
            for _di in range(_n_dr):
                dx = _dr_x[_di] if _di < len(_dr_x) else None
                dy = _dr_y[_di] if _di < len(_dr_y) else None
                ref_d = dx or dy
                _ok_pair = (dx.ok if dx else True) and (dy.ok if dy else True)
                _dr_rows.append(
                    [
                        ref_d.story_name,
                        f"+{ref_d.elevation_m:.2f}",
                        f"{dx.ux_top_mm:.2f}" if dx else "-",
                        f"{dx.delta_ux_mm:.2f}" if dx else "-",
                        f"{dy.ux_top_mm:.2f}" if dy else "-",
                        f"{dy.delta_ux_mm:.2f}" if dy else "-",
                        f"{ref_d.limit_mm:.2f}",
                        "ĐẠT" if _ok_pair else "KHÔNG ĐẠT",
                    ]
                )
            _add_styled_table(
                doc,
                ["Tầng", "Cao độ (m)", "uₓ X (mm)", "Δuᵢ X (mm)", "uₓ Y (mm)", "Δuᵢ Y (mm)", "[hᵢ/300] (mm)", "KL"],
                _dr_rows,
                font_size=8.6,
            )

        # Bảng 3.0c: Nội lực Bao Cổ móng (CM-...) & Hệ Đà kiềng (DK-...)
        _nk_envs = list(getattr(building_analysis, "all_neck_column_envelopes", []) or [])
        _dk_envs = list(getattr(building_analysis, "all_tie_beam_envelopes", []) or [])
        if _nk_envs:
            _add_paragraph(
                doc,
                f"Bảng 3.0c. Nội lực Bao đốt cột Cổ móng (CM-... — Móng → {info.stories[0].name if info.stories else 'Tầng 1'}):",
                size_pt=10.5,
                bold=True,
                space_before=5,
            )
            _nk_rows = [
                [
                    c.member_id,
                    c.axis_label,
                    f"{c.b_mm}×{c.h_mm}",
                    f"{c.height_m:.2f}",
                    f"{c.N_max_kN:.1f}",
                    f"{c.Mx_max_kNm:.2f}",
                    f"{c.My_max_kNm:.2f}",
                    f"{c.V_max_kN:.1f}",
                    c.governing_combo,
                ]
                for c in _nk_envs
            ]
            _add_styled_table(
                doc,
                ["Ký hiệu", "Trục", "b×h", "H_cổ (m)", "N_max (kN)", "Mx (kNm)", "My (kNm)", "V_max (kN)", "Tổ hợp"],
                _nk_rows,
                font_size=8.4,
            )
        if _dk_envs:
            _add_paragraph(
                doc,
                "Bảng 3.0d. Nội lực Bao Hệ Đà kiềng tại cốt ±0.00 (DK-...):",
                size_pt=10.5,
                bold=True,
                space_before=5,
            )
            _dk_rows = [
                [
                    b.member_id,
                    b.axis_label,
                    f"{b.span_m:.2f}",
                    f"{b.b_mm}×{b.h_mm}",
                    f"{b.M_left_neg_kNm:.2f}",
                    f"{b.M_mid_pos_kNm:.2f}",
                    f"{b.M_right_neg_kNm:.2f}",
                    f"{b.V_max_kN:.1f}",
                    b.governing_combo,
                ]
                for b in _dk_envs
            ]
            _add_styled_table(
                doc,
                ["Ký hiệu", "Trục", "L (m)", "b×h", "M⁻ trái", "M⁺ nhịp", "M⁻ phải", "V_max (kN)", "Tổ hợp"],
                _dk_rows,
                font_size=8.4,
            )

    audit_bundle = frame_bundle
    if audit_bundle is None and building_analysis is not None and getattr(building_analysis, "frame_bundles", None):
        audit_bundle = next(iter(building_analysis.frame_bundles.values()))

    if audit_bundle is not None:
        _add_paragraph(doc, "3.0. Mô hình, Kết quả & Bằng chứng Kiểm chứng Khung phẳng 2D (FEM)", size_pt=11.5, bold=True, space_before=4)
        _add_paragraph(
            doc,
            "Phạm vi áp dụng mô hình tính toán: Hệ thống sử dụng phương pháp phần tử hữu hạn (FEM) khung phẳng 2D tách độc lập 2 phương X–Y "
            "(kết hợp dầm phụ DP, đốt cột Cổ móng và hệ Giằng móng/Đà kiềng). Mô hình phù hợp cho nhà ở riêng lẻ / nhà phố mặt bằng đều dưới 7 tầng; "
            "không dùng thay thế phân tích không gian 3D cho công trình có mặt bằng xoắn bất đối xứng lớn, chuyển nhịp cột phức tạp hoặc tầng hầm sâu.",
            size_pt=9.5,
            italic=True,
        )
        _add_memo_block(doc, build_frame_calc_memo(info, audit_bundle, full_building=building_analysis))

        try:
            _add_figure_png(
                doc,
                render_frame_moment_envelope_png(audit_bundle),
                f"Hình 3.1. Biểu đồ Bao Mô-men uốn khung phẳng 2D — {getattr(audit_bundle, 'frame_title', '')} ({len(audit_bundle.combo_solutions)} tổ hợp TTGH1)",
            )
        except Exception as exc:
            _record_export_warning("Hình 3.1 (Biểu đồ bao mô-men khung)", exc)

        audit_c_u1 = "ULS-1" if "ULS-1" in audit_bundle.combo_solutions else next(iter(audit_bundle.combo_solutions.keys()), "")
        if audit_c_u1:
            n_audit_rows = build_nodes_audit_rows(audit_bundle, audit_c_u1)
            if n_audit_rows:
                _add_paragraph(
                    doc,
                    f"Bảng 3.0.0a. Danh mục Nút, Tọa độ, Liên kết, Tải nút, Chuyển vị giải ra & Phản lực gối ({audit_c_u1}):",
                    size_pt=10.5,
                    bold=True,
                    space_before=4,
                )
                _add_styled_table(
                    doc,
                    ["Nút", "(x, y) m", "Liên kết", "Tải nút (Fx/Fy/Mz)", "ux (mm)", "uy (mm)", "θz (mrad)", "Phản lực (Rx/Ry/Mz)"],
                    [
                        [
                            r["Nút"],
                            f"({r['x (m)']:.2f}, {r['y (m)']:.2f})",
                            r["Liên kết"],
                            f"{r['Fx tải (kN)']:.1f} / {r['Fy tải (kN)']:.1f} / {r['Mz tải (kNm)']:.1f}",
                            f"{r['ux (mm)']:+.3f}",
                            f"{r['uy (mm)']:+.3f}",
                            f"{r['θz (mrad)']:+.4f}",
                            f"{r['Rx gối (kN)']:.1f} / {r['Ry gối (kN)']:.1f} / {r['Mz gối (kNm)']:.1f}"
                            if r["Liên kết"] != "Tự do (3 DOF)"
                            else "—",
                        ]
                        for r in n_audit_rows
                    ],
                    font_size=7.8,
                )

            m_audit_rows = build_members_audit_rows(audit_bundle, audit_c_u1)
            if m_audit_rows:
                _add_paragraph(
                    doc,
                    f"Bảng 3.0.0b. Danh mục Phần tử Dầm–Cột, Đặc trưng độ cứng (A, I, EA, EI), Tải gán w, Lực ngàm & Nội lực ({audit_c_u1}):",
                    size_pt=10.5,
                    bold=True,
                    space_before=4,
                )
                _add_styled_table(
                    doc,
                    ["Phần tử", "Nút i→j", "L (m)", "b×h", "I (cm⁴)", "EI (kN·m²)", "w (kN/m)", "N_i", "V_i / V_j", "M_i / M⁺ / M_j"],
                    [
                        [
                            r["Phần tử"],
                            r["Nút i → j"],
                            f"{r['L (m)']:.2f}",
                            r["b×h (mm)"],
                            f"{r['I (cm⁴)']:.0f}",
                            f"{r['EI (kN·m²)']:.0f}",
                            f"{r['w (kN/m)']:.2f}",
                            f"{r['N_i (kN)']:.1f}",
                            f"{r['V_i (kN)']:.1f} / {r['V_j (kN)']:.1f}",
                            f"{r['M_i (kNm)']:.1f} / {r['M⁺_max (kNm)']:.1f} / {r['M_j (kNm)']:.1f}",
                        ]
                        for r in m_audit_rows
                    ],
                    font_size=7.6,
                )

        bench_checks = run_solver_benchmarks()
        if bench_checks:
            _add_paragraph(
                doc,
                "Bảng 3.0.1. Kiểm chứng độc lập nhân giải FEM 2D qua 5 bài toán chuẩn giải tích (Sức bền VL & Cơ học KC):",
                size_pt=10.5,
                bold=True,
                space_before=4,
            )
            bm_rows = [
                [
                    c.code,
                    c.case_name,
                    c.metric_name,
                    c.formula_ref,
                    f"{c.theory_val:.4f}",
                    f"{c.fem_val:.4f} {c.unit}",
                    f"{c.rel_err_pct:.4f}%",
                    "ĐẠT" if c.ok else "LỆCH",
                ]
                for c in bench_checks
            ]
            _add_styled_table(
                doc,
                ["Mã", "Bài toán chuẩn", "Đại lượng", "Công thức giải tích", "Lý thuyết", "FEM 2D", "Sai số", "KL"],
                bm_rows,
                font_size=8.0,
            )

        eq_checks = verify_global_equilibrium_all_combos(audit_bundle)
        if eq_checks:
            _add_paragraph(doc, "Bảng 3.0a. Kiểm chứng cân bằng tĩnh học tổng thể (ΣFx=0, ΣFy=0, ΣMo=0):", size_pt=10.5, bold=True, space_before=4)
            eq_rows = [
                [
                    c.combo_code,
                    f"{c.applied_Fx_kN:.2f}",
                    f"{c.reaction_Rx_kN:.2f}",
                    f"{c.err_Fx_kN:.3f}",
                    f"{c.applied_Fy_down_kN:.2f}",
                    f"{c.reaction_Ry_up_kN:.2f}",
                    f"{c.err_Fy_kN:.3f}",
                    f"{c.err_MO_kNm:.2f}",
                    "ĐẠT" if c.ok else "LỖI",
                ]
                for c in eq_checks
            ]
            _add_styled_table(
                doc,
                ["Tổ hợp", "ΣFx tải", "ΣRx gối", "ΔFx", "ΣFy xuống", "ΣRy lên", "ΔFy", "ΔMo", "KL"],
                eq_rows,
                font_size=8.5,
            )

        if "ULS-1" in audit_bundle.combo_solutions:
            b_checks = verify_beam_statics(audit_bundle, "ULS-1")
            if b_checks:
                _add_paragraph(doc, "Bảng 3.0b. Đối chiếu giải tích tĩnh học từng nhịp dầm (Tổ hợp ULS-1):", size_pt=10.5, bold=True, space_before=4)
                bc_rows = [
                    [
                        b.beam_id,
                        b.story_name,
                        f"{b.w_kN_m:.2f}",
                        f"{b.M0_fem_kNm:.2f}",
                        f"{b.M0_theory_kNm:.2f}",
                        f"{b.err_M_kNm:.3f}",
                        f"{b.dV_fem_kN:.1f} / {b.dV_theory_kN:.1f}",
                        "KHỚP" if b.ok else "LỆCH",
                    ]
                    for b in b_checks
                ]
                _add_styled_table(
                    doc,
                    ["Dầm", "Tầng", "w (kN/m)", "M₀ FEM", "wL²/8", "ΔM", "ΔV / wL", "KL"],
                    bc_rows,
                    font_size=8.5,
                )

            st_checks = verify_story_axial_equilibrium(audit_bundle, "ULS-1")
            if st_checks:
                _add_paragraph(doc, "Bảng 3.0c. Kiểm chứng cân bằng lực dọc cột theo mặt cắt tầng (ULS-1):", size_pt=10.5, bold=True, space_before=4)
                sc_rows = [
                    [
                        s.story_name,
                        f"+{s.elevation_top_m:.2f}",
                        f"{s.sum_load_above_kN:.2f}",
                        f"{s.sum_col_N_kN:.2f}",
                        f"{s.err_N_kN:.2f}",
                        "KHỚP" if s.ok else "LỆCH",
                    ]
                    for s in st_checks
                ]
                _add_styled_table(
                    doc,
                    ["Tầng", "Cao độ (m)", "ΣP từ tầng lên mái (kN)", "ΣN cột (kN)", "ΔN (kN)", "KL"],
                    sc_rows,
                    font_size=8.5,
                )

            jt_checks = verify_joint_equilibrium(audit_bundle, "ULS-1")
            if jt_checks:
                _add_paragraph(doc, "Bảng 3.0d. Kiểm chứng cân bằng lực & mô men tại toàn bộ nút khung tự do (ULS-1):", size_pt=10.5, bold=True, space_before=4)
                jt_rows = [
                    [
                        j.node_label,
                        f"({j.x_m:.2f}, {j.y_m:.2f})",
                        f"{j.ext_Fx_kN:.2f} / {j.sum_Fx_mem_kN:.2f}",
                        f"{j.err_Fx_kN:.4f}",
                        f"{j.ext_Fy_kN:.2f} / {j.sum_Fy_mem_kN:.2f}",
                        f"{j.err_Fy_kN:.4f}",
                        f"{j.err_Mz_kNm:.4f}",
                        "ĐẠT" if j.ok else "LỖI",
                    ]
                    for j in jt_checks
                ]
                _add_styled_table(
                    doc,
                    ["Nút", "(x, y) m", "Fx tải / ΣFx", "ΔFx", "Fy tải / ΣFy", "ΔFy", "ΔMz", "KL"],
                    jt_rows,
                    font_size=8.2,
                )

        wind_c = pick_wind_audit_combo(audit_bundle)
        sh_checks = verify_story_shear_equilibrium(audit_bundle, wind_c)
        if sh_checks:
            _add_paragraph(
                doc,
                f"Bảng 3.0e. Kiểm chứng cân bằng lực cắt gió cột theo mặt cắt tầng (Tổ hợp {wind_c}):",
                size_pt=10.5,
                bold=True,
                space_before=4,
            )
            sh_rows = [
                [
                    s.story_name,
                    f"+{s.elevation_top_m:.2f}",
                    f"{s.sum_wind_above_kN:.2f}",
                    f"{s.sum_col_V_kN:.2f}",
                    f"{s.err_V_kN:.2f}",
                    "KHỚP" if s.ok else "LỆCH",
                ]
                for s in sh_checks
            ]
            _add_styled_table(
                doc,
                ["Tầng", "Cao độ (m)", "ΣF gió trên tầng (kN)", "ΣV cột (kN)", "ΔV (kN)", "KL"],
                sh_rows,
                font_size=8.5,
            )

    _add_paragraph(doc, "3.1. Thiết kế Bản sàn BTCT", size_pt=11.5, bold=True, space_before=6)
    if results.slab_results:
        s_rows = [
            [
                f"{r['story_name']} - {r.get('full_panel_id', r['panel_id'])}",
                f"{r['lx_m']:.2f}×{r['ly_m']:.2f}",
                f"{r['thickness_mm']}",
                r.get("finishing_preset", "Mặc định"),
                f"{r['q_design_kN_m2']:.2f}",
                r["bot_short"]["label"],
                r["top_short"]["label"],
                f"{r['est_deflection_mm']}/{r['allow_deflection_mm']}",
                r["overall_status"],
            ]
            for r in results.slab_results
        ]
        _add_styled_table(
            doc,
            ["Ô sàn", "Lx×Ly (m)", "h (mm)", "Preset", "q_tt", "Thép dưới L1", "Thép mũ L1", "Võng f/[f]", "KL"],
            s_rows,
            font_size=8.3,
        )
        worst_slab = max(results.slab_results, key=lambda x: max(x["forces"]["M1_span_kNm_m"], x["forces"]["MI_sup_kNm_m"]))
        _add_memo_block(doc, build_slab_calc_memo(info, worst_slab))
    else:
        _add_paragraph(doc, "Chưa chạy module thiết kế bản sàn ở Bước 4.", size_pt=10.5, italic=True)

    _add_paragraph(doc, "3.2. Thiết kế Hệ Dầm BTCT (Dầm chính, Dầm dọc & Dầm phụ)", size_pt=11.5, bold=True, space_before=6)
    if results.beam_results:
        b_rows = [
            [
                r["beam_id"],
                r.get("beam_type", "Dầm chính"),
                r["story_name"],
                f"{r['b_mm']}×{r['h_mm']}",
                r["top_left"]["rebar_label"],
                r["bot_mid"]["rebar_label"],
                r["top_right"]["rebar_label"],
                r["shear"]["label"],
                r["overall_status"],
            ]
            for r in results.beam_results
        ]
        _add_styled_table(
            doc,
            ["Ký hiệu", "Loại", "Tầng", "b×h", "Gối trái", "Nhịp dưới", "Gối phải", "Đai", "KL"],
            b_rows,
            font_size=8.3,
        )
        for b_kind in ("Dầm chính", "Dầm dọc", "Dầm phụ"):
            sub_b = [x for x in results.beam_results if x.get("beam_type", "Dầm chính") == b_kind]
            if sub_b:
                worst_b = max(sub_b, key=lambda x: max(x["top_left"]["moment_kNm"], x["bot_mid"]["moment_kNm"]))
                _add_memo_block(doc, build_beam_calc_memo(info, worst_b))
        try:
            _add_figure_png(
                doc,
                render_beam_elevation_png(info, results.beam_results),
                "Hình 3.2. Mặt cắt dọc bố trí cốt thép tuyến Dầm liên tục / Dầm điển hình (TCVN 5574:2018)",
            )
        except Exception as exc:
            _record_export_warning("Hình 3.2 (Mặt cắt dọc cốt thép dầm)", exc)

        _anch_list = check_beam_end_anchorage_tcvn5574(info, results.beam_results)
        if _anch_list:
            _anch_warn = [a for a in _anch_list if not a["ok"]]
            _anch_show = _anch_warn if _anch_warn else _anch_list[:12]
            _add_paragraph(
                doc,
                "Kiểm tra Neo thép gối dầm vào Cột biên (TCVN 5574:2018 §10.3.2): "
                + (
                    f"Cảnh báo {len(_anch_warn)}/{len(_anch_list)} đầu gối biên có mặt cột mỏng cần lưu ý neo."
                    if _anch_warn
                    else f"Toàn bộ {len(_anch_list)}/{len(_anch_list)} đầu gối biên đạt điều kiện neo (bẻ móc 90° theo quy định)."
                ),
                size_pt=10.2,
                bold=True,
                space_before=5,
            )
            _anch_rows = [
                [
                    a["beam_id"],
                    a["end_label"],
                    f"{a['col_axis']} ({a['col_section']})",
                    f"{a['h_col_dir_mm']}",
                    a["rebar_label"],
                    f"{a['l_an_mm']}",
                    f"{a['l_horiz_mm']} / {a['l_horiz_min_mm']}",
                    f"{a['hook_leg_mm']}",
                    a["status_label"].replace("✅ ", "").replace("⚠️ ", ""),
                ]
                for a in _anch_show
            ]
            _add_styled_table(
                doc,
                ["Dầm", "Đầu gối", "Cột biên", "Mặt cột (mm)", "Thép gối", "l_an (mm)", "Ngang có/YC", "Móc 90° (mm)", "Đánh giá"],
                _anch_rows,
                font_size=8.2,
            )
    else:
        _add_paragraph(doc, "Chưa chạy module thiết kế dầm ở Bước 4.", size_pt=10.5, italic=True)

    _dk_des_rows = getattr(results, "tie_beam_results", None) or []
    if _dk_des_rows:
        _add_paragraph(doc, "Bảng 3.2b. Thiết kế Cốt thép Hệ Đà kiềng tại cốt ±0.00 (DK-...):", size_pt=10.5, bold=True, space_before=5)
        _add_styled_table(
            doc,
            ["Ký hiệu", "Trục", "L (m)", "b×h", "Gối trái", "Nhịp dưới", "Gối phải", "Đai", "KL"],
            [
                [
                    x["beam_id"],
                    x.get("axis_label", ""),
                    f"{x['span_m']:.2f}",
                    f"{x['b_mm']}×{x['h_mm']}",
                    x["top_left"]["rebar_label"],
                    x["bot_mid"]["rebar_label"],
                    x["top_right"]["rebar_label"],
                    x["shear"]["label"],
                    x["overall_status"],
                ]
                for x in _dk_des_rows
            ],
            font_size=8.3,
        )

    _add_paragraph(doc, "3.3. Thiết kế Cột nén lệch tâm (Kiểm tra 2 phương X–Y)", size_pt=11.5, bold=True, space_before=6)
    if results.column_results:
        c_rows = [
            [
                r["col_id"],
                r["story_name"],
                f"{r['b_mm']}×{r['h_mm']}",
                f"{r['N_design_kN']:.1f}",
                f"{r['M_design_kNm']:.1f}",
                r["rebar_label"],
                f"{r['mu_total_pct']}%",
                r["stirrup_label"],
                r["overall_status"],
            ]
            for r in results.column_results
        ]
        _add_styled_table(
            doc, ["Ký hiệu", "Tầng", "b×h", "N_tt (kN)", "M_tt (kNm)", "Thép dọc", "μ (%)", "Thép đai", "KL"], c_rows, font_size=8.8
        )
        worst_col = max(results.column_results, key=lambda x: x["N_design_kN"])
        _add_memo_block(doc, build_column_calc_memo(info, worst_col))
        try:
            _add_figure_png(
                doc,
                render_column_nm_png(info, worst_col),
                f"Hình 3.3. Biểu đồ Tương tác N–Mx & N–My kiểm tra nén lệch tâm xiên 2 phương — Cột {worst_col['col_id']}",
            )
        except Exception as exc:
            _record_export_warning("Hình 3.3 (Biểu đồ tương tác N-Mx & N-My cột)", exc)
    else:
        _add_paragraph(doc, "Chưa chạy module thiết kế cột khung ở Bước 4.", size_pt=10.5, italic=True)

    _nk_des_rows = getattr(results, "neck_column_results", None) or []
    if _nk_des_rows:
        _add_paragraph(doc, "Bảng 3.3b. Thiết kế Cốt thép đốt cột Cổ móng (CM-... — đồng bộ ≥ thép cột Tầng 1):", size_pt=10.5, bold=True, space_before=5)
        _add_styled_table(
            doc,
            ["Ký hiệu", "Trục", "b×h", "N_tt (kN)", "Mx/My (kNm)", "As yc/bt (mm²)", "Thép chờ chọn", "μ (%)", "KL"],
            [
                [
                    x["col_id"],
                    x.get("axis_label", ""),
                    f"{x['b_mm']}×{x['h_mm']}",
                    f"{x['N_design_kN']:.1f}",
                    f"{x.get('Mx_max_kNm', x['M_design_kNm']):.1f}/{x.get('My_max_kNm', 0.0):.1f}",
                    f"{x['As_total_req_mm2']:.0f}/{x['As_total_prov_mm2']:.0f}",
                    x["rebar_label"],
                    f"{x['mu_total_pct']:.2f}",
                    x["overall_status"],
                ]
                for x in _nk_des_rows
            ],
            font_size=8.3,
        )

    # --- CHƯƠNG 4: NỀN MÓNG, CẦU THANG & CẤU KIỆN PHỤ ---
    _add_chapter_heading(doc, "CHƯƠNG 4. THIẾT KẾ NỀN MÓNG, CẦU THANG & CẤU KIỆN PHỤ")

    _add_paragraph(doc, f"4.1. Thiết kế {info.soil.foundation_type}", size_pt=11.5, bold=True)
    if results.foundation_results:
        f_rows = []
        for r in results.foundation_results:
            extra = (
                f"{r['pile_count']} cọc {r['pile_section_mm']}×{r['pile_section_mm']}"
                if r["foundation_type"] == "Móng cọc ép"
                else f"p={r['p_base_std_kPa']}/{r['R0_allow_kPa']} kPa"
            )
            f_rows.append(
                [
                    r["foundation_id"],
                    r["axis_id"],
                    f"{r['N_design_kN']:.1f}",
                    f"{r['L_m']}×{r['B_m']}×{r['H_m']}",
                    extra,
                    f"{r['rebar_x_label']} | {r['rebar_y_label']}",
                    r["overall_status"],
                ]
            )
        _add_styled_table(
            doc, ["Ký hiệu", "Trục", "N_tt (kN)", "L×B×H (m)", "Cọc / Nền đất", "Thép đáy X | Y", "KL"], f_rows, font_size=8.8
        )
        worst_found = max(results.foundation_results, key=lambda x: x["N_design_kN"])
        _add_memo_block(doc, build_foundation_calc_memo(info, worst_found))

        # Bổ sung Kiểm tra Lún cộng tầng (TCVN 9362:2012) & Đà kiềng gánh lệch tâm biên
        try:
            settle_list = [calc_foundation_settlement_tcvn9362(info, fr, s_allow_mm=80.0) for fr in results.foundation_results]
            if settle_list:
                _add_paragraph(doc, "Bảng 4.1b. Kiểm tra độ lún ổn định theo phương pháp cộng lún từng lớp (TCVN 9362:2012):", size_pt=10.5, bold=True, space_before=4)
                _add_styled_table(
                    doc,
                    ["Ký hiệu móng", "Trục", "p_gl (kPa)", "H_a (m)", "Lún S (mm)", "Giới hạn [S]", "KL"],
                    [
                        [x["foundation_id"], x["axis_id"], f"{x['p_gl_kPa']:.1f}", f"{x['Ha_m']:.2f}", f"{x['S_total_mm']:.2f}", f"{x['S_allow_mm']:.0f} mm", "ĐẠT" if x["ok"] else "VƯỢT"]
                        for x in settle_list
                    ],
                    font_size=8.6,
                )
            from models.project_model import get_effective_tie_beam_dims
            from core.boq.concrete_boq import get_ground_slab_boq_details

            _gslab_w = get_ground_slab_boq_details(info)
            if _gslab_w.get("has_ground_slab"):
                _add_paragraph(
                    doc,
                    f"Kết cấu Sàn Tầng 1 (cốt ±0.000): {_gslab_w['system']} — Diện tích S = {_gslab_w['area_m2']:.2f} m², chiều dày h = {_gslab_w['thickness_mm']} mm.",
                    size_pt=9.8,
                    bold=True,
                )

            _gm_bw, _gm_hw = get_effective_tie_beam_dims(info)
            # Ưu tiên kiểm toán móng biên có lệch tâm ranh đất lớn nhất
            _edge_cands = []
            for _fr_w in results.foundation_results:
                _ed, _ld, _ = infer_default_edge_eccentricity_m(info, _fr_w)
                if _ed >= 0.15:
                    _edge_cands.append((_ed, _ld, _fr_w))
            if _edge_cands:
                _edge_cands.sort(key=lambda t: (t[0], float(t[2].get("N_design_kN", 0.0))), reverse=True)
                e_def, l_def, edge_found = _edge_cands[0]
                strap_w = design_eccentric_footing_and_strap_beam(
                    info,
                    edge_found,
                    eccentricity_m=e_def,
                    strap_span_m=l_def,
                    strap_b_mm=_gm_bw,
                    strap_h_mm=_gm_hw,
                )
                _add_memo_block(doc, strap_w["memo_md"])
        except Exception as exc:
            _record_export_warning("Bảng 4.1b (Kiểm tra lún TCVN 9362 & đà kiềng lệch tâm)", exc)
    else:
        _add_paragraph(doc, "Chưa chạy module thiết kế móng ở Bước 4.", size_pt=10.5, italic=True)

    if results.stair_results:
        _add_paragraph(doc, "4.2. Cầu thang bộ 2 vế & Dầm chiếu nghỉ", size_pt=11.5, bold=True, space_before=6)
        _add_memo_block(doc, build_stair_calc_memo(info, results.stair_results[0]))

    if results.aux_results:
        _add_paragraph(doc, "4.3. Cấu kiện phụ (Lanh tô & Bể ngầm)", size_pt=11.5, bold=True, space_before=6)
        for item in results.aux_results:
            _add_memo_block(doc, build_aux_calc_memo(info, item))

    # --- CHƯƠNG 5: TỔNG HỢP KHỐI LƯỢNG (BOQ) ---
    if boq_report is not None:
        _add_chapter_heading(doc, "CHƯƠNG 5. TỔNG HỢP KHỐI LƯỢNG KẾT CẤU (BOQ)")
        kpi = boq_report.kpi
        _add_paragraph(
            doc,
            f"Tổng bê tông kết cấu ({info.materials.concrete_grade}): {kpi['total_concrete_gross_m3']:.2f} m³ "
            f"({kpi['concrete_m3_per_m2']:.3f} m³/m² sàn) | Tổng cốt thép: {kpi['total_rebar_gross_kg']:,.1f} kg "
            f"({kpi['rebar_kg_per_m2']:.1f} kg/m² sàn) | Tổng ván khuôn: {kpi['total_formwork_gross_m2']:.1f} m² "
            f"| Đào đất: {kpi['total_excavation_m3']:.1f} m³ | Bê tông lót: {kpi['total_lean_concrete_m3']:.2f} m³.",
            size_pt=10.5,
        )

        if boq_report.story_summary_table:
            boq_rows = [
                [
                    r["Hạng mục / Tầng"],
                    f"{r['Bê tông (m³)']:.2f}",
                    f"{r['Cốt thép (kg)']:,.1f}",
                    f"{r['Ván khuôn (m²)']:.2f}",
                    f"{r['Hàm lượng thép (kg/m³ BT)']:.1f}",
                ]
                for r in boq_report.story_summary_table
            ]
            _add_styled_table(
                doc, ["Hạng mục / Tầng", "Bê tông (m³)", "Cốt thép (kg)", "Ván khuôn (m²)", "Hàm lượng (kg/m³)"], boq_rows, font_size=9.5
            )

        if boq_report.rebar_diameter_table:
            _add_paragraph(doc, "Bảng tổng hợp đặt hàng cốt thép theo đường kính:", size_pt=11, bold=True, space_before=6)
            reb_rows = [
                [
                    r["Đường kính"],
                    r["Loại thép"],
                    f"{r['Tổng chiều dài (m)']:,.1f}",
                    r["Quy đổi đặt hàng"],
                    f"{r['Khối lượng tổng (kg)']:,.1f}",
                    f"{r['Tỷ trọng (%)']:.1f}%",
                ]
                for r in boq_report.rebar_diameter_table
            ]
            _add_styled_table(
                doc, ["Đường kính", "Loại thép", "Chiều dài (m)", "Đặt hàng", "Khối lượng (kg)", "Tỷ trọng"], reb_rows, font_size=9.5
            )

        try:
            bbs_items = (
                generate_project_bbs_items(
                    info, results,
                    tie_beam_b_mm=int(boq_settings.tie_beam_b_mm),
                    tie_beam_h_mm=int(boq_settings.tie_beam_h_mm),
                    tie_beam_d_mm=int(boq_settings.tie_beam_rebar_diam_mm),
                )
                if boq_settings is not None
                else generate_project_bbs_items(info, results)
            )
            if bbs_items:
                cut_res = optimize_rebar_cutting(bbs_items)
                tots = cut_res["totals"]
                _add_paragraph(
                    doc,
                    f"5.2. Tổng hợp Bảng Số hiệu thép (BBS — {len(bbs_items)} số hiệu SH) & Tối ưu cắt thép cây 11.7m (TCVN 1651:2018):",
                    size_pt=11,
                    bold=True,
                    space_before=6,
                )
                _add_paragraph(
                    doc,
                    f"KL thiết kế (BBS): {tots['design_kg']:,.1f} kg | KL cần đặt mua: {tots['purchase_kg']:,.1f} kg | "
                    f"Đề-xê tái sử dụng (≥ 1.0m): {tots['reusable_kg']:,.1f} kg | Phế liệu vụn: {tots['scrap_kg']:,.1f} kg "
                    f"(Hao hụt tổng: {tots['overall_waste_pct']:.2f}%).",
                    size_pt=10.0,
                    space_after=4,
                )
                cut_rows = [
                    [
                        r["Đường kính"],
                        r["Quy cách"],
                        str(r["Số cây 11.7m cần mua"]),
                        f"{r['KL thiết kế (kg)']:,.1f}",
                        f"{r['KL cần mua (kg)']:,.1f}",
                        f"{r['Đề-xê tái dùng (kg)']:,.1f}",
                        f"{r['Hao hụt tổng (%)']:.2f}%",
                    ]
                    for r in cut_res.get("summary_rows", [])
                ]
                if cut_rows:
                    _add_styled_table(
                        doc,
                        ["Đường kính", "Quy cách", "Số cây 11.7m", "KL TK (kg)", "KL mua (kg)", "Đề-xê (kg)", "Hao hụt"],
                        cut_rows,
                        font_size=8.8,
                    )
        except Exception as exc:
            _record_export_warning("Mục 5.2 (Bảng BBS & tối ưu cắt thép 11.7m)", exc)

    _add_paragraph(
        doc,
        f"\n{info.location}, ngày {datetime.now().strftime('%d')} tháng {datetime.now().strftime('%m')} năm {datetime.now().strftime('%Y')}\n"
        f"NGƯỜI LẬP THUYẾT MINH\n\n\n{info.engineer_name or '(Ký và ghi rõ họ tên)'}",
        size_pt=11,
        bold=True,
        align=WD_ALIGN_PARAGRAPH.RIGHT,
        space_before=14,
    )

    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def export_analysis_audit_word_bytes(
    info: ProjectInfo,
    bundle,
    full_building=None,
    combo_code: str = "ULS-1",
    beam_id: str | None = None,
    col_id: str | None = None,
    col_combo_code: str | None = None,
) -> bytes:
    """Xuất riêng Hồ sơ Thuyết minh & Kiểm chứng Phân tích Nội lực chuẩn Thẩm tra (.docx) cho đơn vị thẩm tra."""
    doc = Document()
    for sec in doc.sections:
        sec.page_width = Cm(21.0)
        sec.page_height = Cm(29.7)
        sec.top_margin = Cm(2.0)
        sec.bottom_margin = Cm(2.0)
        sec.left_margin = Cm(2.2)
        sec.right_margin = Cm(1.6)

    use_combo = combo_code if combo_code in bundle.combo_solutions else next(iter(bundle.combo_solutions.keys()), "")
    wind_c = pick_wind_audit_combo(bundle)

    _add_paragraph(
        doc,
        "THUYẾT MINH PHÂN TÍCH NỘI LỰC & HỒ SƠ KIỂM CHỨNG FEM 2D (CHUẨN THẨM TRA)",
        size_pt=14.5,
        bold=True,
        align=WD_ALIGN_PARAGRAPH.CENTER,
        space_before=4,
        space_after=4,
        color=RGBColor(0x1F, 0x4E, 0x78),
    )
    _add_paragraph(
        doc,
        f"Công trình: {info.project_name} | {getattr(bundle, 'frame_title', 'Khung phẳng 2D')} | Tổ hợp kiểm chứng chính: {use_combo}",
        size_pt=10.5,
        italic=True,
        align=WD_ALIGN_PARAGRAPH.CENTER,
        space_after=8,
    )

    # Phan 1: Toan bo thuyet minh ly thuyet, cong thuc, thay so tinh tay Dam/Cot/Nut & ket luan 6 lop
    _add_memo_block(
        doc,
        build_comprehensive_analysis_memo(
            info=info,
            bundle=bundle,
            full_building=full_building,
            combo_code=use_combo,
            beam_id=beam_id,
            col_id=col_id,
            col_combo_code=col_combo_code,
        ),
    )

    # Phan 2: Cac bang minh bach dau vao & dau ra FEM day du
    if use_combo:
        _add_chapter_heading(doc, f"PHỤ LỤC A. BẢNG MINH BẠCH ĐẦU VÀO, CHUYỂN VỊ & NỘI LỰC PHẦN TỬ ({use_combo})")
        n_rows = build_nodes_audit_rows(bundle, use_combo)
        if n_rows:
            _add_paragraph(doc, f"Bảng A.1. Tọa độ Nút, Liên kết, Tải nút, Chuyển vị giải ra & Phản lực gối ({use_combo}):", size_pt=10.5, bold=True)
            _add_styled_table(
                doc,
                ["Nút", "(x,y) m", "Liên kết", "Tải nút (Fx/Fy/Mz)", "ux (mm)", "uy (mm)", "θz (mrad)", "Phản lực (Rx/Ry/Mz)"],
                [
                    [
                        r["Nút"],
                        f"({r['x (m)']:.2f}, {r['y (m)']:.2f})",
                        r["Liên kết"],
                        f"{r['Fx tải (kN)']:.1f}/{r['Fy tải (kN)']:.1f}/{r['Mz tải (kNm)']:.1f}",
                        f"{r['ux (mm)']:+.3f}",
                        f"{r['uy (mm)']:+.3f}",
                        f"{r['θz (mrad)']:+.4f}",
                        f"{r['Rx gối (kN)']:.1f}/{r['Ry gối (kN)']:.1f}/{r['Mz gối (kNm)']:.1f}"
                        if r["Liên kết"] != "Tự do (3 DOF)"
                        else "—",
                    ]
                    for r in n_rows
                ],
                font_size=7.8,
            )

        m_rows = build_members_audit_rows(bundle, use_combo)
        if m_rows:
            _add_paragraph(doc, f"Bảng A.2. Phần tử Dầm–Cột, Đặc trưng độ cứng, Tải w, Lực ngàm & Nội lực ({use_combo}):", size_pt=10.5, bold=True, space_before=6)
            _add_styled_table(
                doc,
                ["Phần tử", "Nút", "L(m)", "b×h", "I(cm⁴)", "EI(kN·m²)", "w(kN/m)", "V₀/M₀", "N_i", "V_i/V_j", "M_i/M⁺/M_j"],
                [
                    [
                        r["Phần tử"],
                        r["Nút i → j"],
                        f"{r['L (m)']:.2f}",
                        r["b×h (mm)"],
                        f"{r['I (cm⁴)']:.0f}",
                        f"{r['EI (kN·m²)']:.0f}",
                        f"{r['w (kN/m)']:.2f}",
                        f"{r['V₀=wL/2']:.1f}/{r['M₀=wL²/12']:.1f}",
                        f"{r['N_i (kN)']:.1f}",
                        f"{r['V_i (kN)']:.1f}/{r['V_j (kN)']:.1f}",
                        f"{r['M_i (kNm)']:.1f}/{r['M⁺_max (kNm)']:.1f}/{r['M_j (kNm)']:.1f}",
                    ]
                    for r in m_rows
                ],
                font_size=7.4,
            )

        j_hc = build_joint_hand_check(bundle, use_combo)
        if j_hc.get("rows"):
            _add_paragraph(doc, f"Bảng A.3. Chi tiết cân bằng lực & mô men tại nút `{j_hc['node_label']}` ({use_combo}):", size_pt=10.5, bold=True, space_before=6)
            _add_styled_table(
                doc,
                ["Phần tử quy tụ", "Loại", "Fx (kN)", "Fy (kN)", "Mz (kN·m)"],
                [
                    [
                        r["Phần tử quy tụ"],
                        r["Loại"],
                        f"{r['Fx từ nút lên thanh (kN)']:+.3f}",
                        f"{r['Fy từ nút lên thanh (kN)']:+.3f}",
                        f"{r['Mz từ nút lên thanh (kNm)']:+.3f}",
                    ]
                    for r in j_hc["rows"]
                ]
                + [
                    ["TỔNG HỢP LỰC THANH (Σ)", "—", f"{j_hc['sums'][0]:+.3f}", f"{j_hc['sums'][1]:+.3f}", f"{j_hc['sums'][2]:+.3f}"],
                    ["TẢI TRỌNG NÚT NGOÀI (F_tải)", "—", f"{j_hc['ext'][0]:+.3f}", f"{j_hc['ext'][1]:+.3f}", f"{j_hc['ext'][2]:+.3f}"],
                ],
                font_size=8.5,
            )

    # Phan 3: Cac bang kiem chung doc lap 6 lop
    _add_chapter_heading(doc, "PHỤ LỤC B. KẾT QUẢ KIỂM CHỨNG ĐỘC LẬP 6 LỚP (AUDIT)")
    benches = run_solver_benchmarks()
    _add_styled_table(
        doc,
        ["Mã", "Bài toán giải tích chuẩn", "Đại lượng", "Công thức", "Lý thuyết", "FEM 2D", "Sai số (%)", "KL"],
        [
            [c.code, c.case_name, c.metric_name, c.formula_ref, f"{c.theory_val:.4f}", f"{c.fem_val:.4f}", f"{c.rel_err_pct:.4f}%", "ĐẠT" if c.ok else "LỆCH"]
            for c in benches
        ],
        font_size=7.8,
    )

    eqs = verify_global_equilibrium_all_combos(bundle)
    if eqs:
        _add_paragraph(doc, f"Cân bằng tĩnh học tổng thể ({len(eqs)} tổ hợp TTGH1):", size_pt=10.5, bold=True, space_before=6)
        _add_styled_table(
            doc,
            ["Tổ hợp", "ΣFx tải", "ΣRx gối", "ΔFx", "ΣFy xuống", "ΣRy lên", "ΔFy", "ΔMo", "KL"],
            [
                [c.combo_code, f"{c.applied_Fx_kN:.2f}", f"{c.reaction_Rx_kN:.2f}", f"{c.err_Fx_kN:.3f}", f"{c.applied_Fy_down_kN:.2f}", f"{c.reaction_Ry_up_kN:.2f}", f"{c.err_Fy_kN:.3f}", f"{c.err_MO_kNm:.2f}", "ĐẠT" if c.ok else "LỖI"]
                for c in eqs
            ],
            font_size=8.2,
        )

    if use_combo:
        b_chks = verify_beam_statics(bundle, use_combo)
        if b_chks:
            _add_paragraph(doc, f"Kiểm chứng tĩnh học từng nhịp dầm ({use_combo}):", size_pt=10.5, bold=True, space_before=6)
            _add_styled_table(
                doc,
                ["Dầm", "Tầng", "w (kN/m)", "M₀ FEM", "wL²/8", "ΔM", "ΔV / wL", "KL"],
                [
                    [b.beam_id, b.story_name, f"{b.w_kN_m:.2f}", f"{b.M0_fem_kNm:.2f}", f"{b.M0_theory_kNm:.2f}", f"{b.err_M_kNm:.3f}", f"{b.dV_fem_kN:.1f}/{b.dV_theory_kN:.1f}", "KHỚP" if b.ok else "LỆCH"]
                    for b in b_chks
                ],
                font_size=8.2,
            )

    if wind_c in bundle.combo_solutions:
        sh_chks = verify_story_shear_equilibrium(bundle, wind_c)
        if sh_chks:
            _add_paragraph(doc, f"Cân bằng lực cắt gió từng tầng ({wind_c}):", size_pt=10.5, bold=True, space_before=6)
            _add_styled_table(
                doc,
                ["Tầng", "Cao độ", "ΣF gió trên tầng (kN)", "ΣV cột (kN)", "ΔV (kN)", "KL"],
                [[s.story_name, f"+{s.elevation_top_m:.2f}m", f"{s.sum_wind_above_kN:.2f}", f"{s.sum_col_V_kN:.2f}", f"{s.err_V_kN:.2f}", "KHỚP" if s.ok else "LỆCH"] for s in sh_chks],
                font_size=8.2,
            )

    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()
