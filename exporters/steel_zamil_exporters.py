"""Bộ xuất Hồ sơ Kỹ thuật Khung Zamil: Thuyết minh Word 12pt (.docx), BOQ Excel (.xlsx), AutoCAD (.dxf) & ZIP."""

from __future__ import annotations

import io
import math
import zipfile
from datetime import datetime
from typing import Any, Dict, List

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Cm, Pt, RGBColor
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from core.steel.zamil_connections_boq import build_zamil_connections_and_boq
from core.steel.zamil_design import run_zamil_design_checks
from core.steel.steel_space_frame_3d import run_zamil_space_frame_3d
from core.steel.zamil_fem import run_zamil_fem_analysis
from exporters.cad_standards import (
    add_filled_dot,
    add_linear_dim,
    add_pattern_rect,
    add_rect,
    add_text,
    create_standard_dxf_doc,
    insert_axis_bubble,
    insert_elevation_mark,
    insert_title_block_a3,
)
from models.project_model import ProjectInfo, resolve_effective_building_grade
from exporters.steel_report_figures import (
    render_zamil_2d_3d_compare_png,
    render_zamil_dc_and_envelope_png,
    render_zamil_moment_diagram_png,
)
from models.steel_zamil_model import SteelZamilConfig
from utils.steel_calc_notes import (
    build_zamil_connections_memo,
    build_zamil_design_memo,
    build_zamil_fem_memo,
    build_zamil_load_memo,
    steel_memo_to_word_lines,
)


# ==============================================================================
# A. XUẤT THUYẾT MINH TÍNH TOÁN WORD (.docx) — CHUẨN 12PT TIMES NEW ROMAN
# ==============================================================================
def _w_set_font(run: Any, size_pt: float = 12.0, bold: bool = False, italic: bool = False, color: RGBColor | None = None) -> None:
    run.font.name = "Times New Roman"
    run.font.size = Pt(max(12.0, float(size_pt)))
    run.bold = bold
    run.italic = italic
    if color is not None:
        run.font.color.rgb = color
    rpr = run._r.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = OxmlElement("w:rFonts")
        rpr.insert(0, rfonts)
    for attr in ("ascii", "hAnsi", "cs", "eastAsia"):
        rfonts.set(qn(f"w:{attr}"), "Times New Roman")


def _w_para(doc: Document, text: str, size_pt: float = 12.0, bold: bool = False, italic: bool = False, align: Any = WD_ALIGN_PARAGRAPH.LEFT, space_after: float = 4.0) -> None:
    p = doc.add_paragraph()
    p.alignment = align
    p.paragraph_format.space_before = Pt(2.0)
    p.paragraph_format.space_after = Pt(space_after)
    p.paragraph_format.line_spacing = 1.15
    run = p.add_run(str(text))
    _w_set_font(run, size_pt=size_pt, bold=bold, italic=italic)


def _w_heading(doc: Document, title: str) -> None:
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(10.0)
    p.paragraph_format.space_after = Pt(4.0)
    p.paragraph_format.keep_with_next = True
    run = p.add_run(title)
    _w_set_font(run, size_pt=13.0, bold=True, color=RGBColor(0x0F, 0x3D, 0x7A))


def _w_table(doc: Document, headers: List[str], rows: List[List[Any]]) -> None:
    tbl = doc.add_table(rows=1 + len(rows), cols=len(headers))
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    tbl.style = "Table Grid"

    for j, h in enumerate(headers):
        cell = tbl.rows[0].cells[j]
        cell._tc.get_or_add_tcPr().append(parse_xml(f'<w:shd {nsdecls("w")} w:fill="1E3A5F"/>'))
        p = cell.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r = p.add_run(str(h))
        _w_set_font(r, size_pt=12.0, bold=True, color=RGBColor(0xFF, 0xFF, 0xFF))

    for i, row in enumerate(rows):
        bg = "F8FAFC" if i % 2 == 1 else "FFFFFF"
        for j, val in enumerate(row):
            cell = tbl.rows[i + 1].cells[j]
            cell._tc.get_or_add_tcPr().append(parse_xml(f'<w:shd {nsdecls("w")} w:fill="{bg}"/>'))
            p = cell.paragraphs[0]
            p.alignment = WD_ALIGN_PARAGRAPH.LEFT if j == 0 else WD_ALIGN_PARAGRAPH.CENTER
            r = p.add_run(str(val))
            _w_set_font(r, size_pt=12.0, bold=False)


def export_zamil_word_bytes(
    info: ProjectInfo,
    fem: Dict[str, Any] | None = None,
    design: Dict[str, Any] | None = None,
    conn_boq: Dict[str, Any] | None = None,
) -> bytes:
    """Xuất Thuyết minh Tính toán Kết cấu Khung Zamil sang Word (.docx) chuẩn cỡ chữ 12pt."""
    cfg: SteelZamilConfig = info.steel_zamil
    fem_r = fem or run_zamil_fem_analysis(info, cfg)
    fem_3d = run_zamil_space_frame_3d(info, cfg, fem_2d=fem_r)
    des_r = design or run_zamil_design_checks(info, fem_result=fem_r, cfg=cfg, fem_3d=fem_3d)
    cb = conn_boq or build_zamil_connections_and_boq(info, fem_result=fem_r, design_result=des_r)
    geom = fem_r["mesh"]["geom"]
    loads = fem_r["loads"]
    wm = loads["wind_meta"]
    srv = fem_r["serviceability"]

    doc = Document()
    for sec in doc.sections:
        sec.top_margin = Cm(2.0)
        sec.bottom_margin = Cm(2.0)
        sec.left_margin = Cm(2.5)
        sec.right_margin = Cm(1.8)

    _w_para(doc, str(getattr(info, "design_unit", "") or "CÔNG TY TNHH THIẾT KẾ VÀ THI CÔNG XÂY DỰNG NGUYỄN GIA").upper(), size_pt=12.0, bold=True, align=WD_ALIGN_PARAGRAPH.CENTER, space_after=2)
    _w_para(doc, "THUYẾT MINH TÍNH TOÁN KẾT CẤU KHUNG THÉP TIỀN CHẾ (ZAMIL)", size_pt=15.0, bold=True, align=WD_ALIGN_PARAGRAPH.CENTER, space_after=4)
    _w_para(doc, f"Công trình: {info.project_name} — Địa điểm: {info.address or info.location}", size_pt=12.0, italic=True, align=WD_ALIGN_PARAGRAPH.CENTER, space_after=8)

    # CHƯƠNG 1
    _w_heading(doc, "CHƯƠNG 1. CƠ SỞ THIẾT KẾ, HÌNH HỌC & VẬT LIỆU THÉP")
    _w_para(
        doc,
        f"Tiêu chuẩn áp dụng: TCVN 5575:2024 (Thiết kế kết cấu thép), TCVN 2737:2023 (Tải trọng và tác động), TCVN 6084:2012 (Bản vẽ kết cấu). "
        f"Cấp công trình: {resolve_effective_building_grade(info)}. Vật liệu khung chính: {cfg.steel_grade} (f = {des_r['material']['f_MPa']:.0f} MPa, fv = {des_r['material']['fv_MPa']:.0f} MPa, E = {des_r['material']['E_MPa']:,.0f} MPa).",
    )
    _w_table(
        doc,
        ["Thông số chính", "Giá trị thiết kế"],
        [
            ["Quy mô mặt bằng", f"{geom['total_width_m']:.1f} m ({geom['num_spans']} nhịp × {geom['span_m']:.1f} m) × {geom['total_length_m']:.1f} m ({cfg.num_bays} gian × {cfg.bay_spacing_m:.1f} m)"],
            ["Diện tích sàn / Diện tích mái", f"{geom['floor_area_m2']:,.1f} m² / {geom['roof_area_m2']:,.1f} m²"],
            ["Cao độ vai cột / Đỉnh mái", f"+{geom['eave_height_m']:.2f} m / +{geom['ridge_height_m']:.2f} m (Độ dốc mái {geom['roof_slope_pct']:.1f}%, α = {geom['roof_angle_deg']:.2f}°)"],
            ["Liên kết chân cột", f"{cfg.base_support} | Cột biên: H({cfg.col_h_bot_mm}→{cfg.col_h_top_mm})×{cfg.col_bf_mm}×{cfg.col_tw_mm}×{cfg.col_tf_mm}"],
            ["Tiết diện kèo vát R1–R2", f"Nách {cfg.haunch_len_m:.1f} m | H({cfg.rafter_h_eave_mm}→{cfg.rafter_h_mid_mm}→{cfg.rafter_h_ridge_mm})×{cfg.rafter_bf_mm}×{cfg.rafter_tw_mm}×{cfg.rafter_tf_mm}"],
            ["Xà gồ mái & Cầu trục", f"{cfg.purlin_profile} (a={cfg.purlin_spacing_m} m) | Cầu trục: {'Có (' + str(cfg.crane_capacity_ton) + ' Tấn)' if cfg.crane_enabled else 'Không bố trí'}"],
        ],
    )

    # CHƯƠNG 2
    _w_heading(doc, "CHƯƠNG 2. TẢI TRỌNG VÀ TÁC ĐỘNG (TCVN 2737:2023)")
    _w_para(
        doc,
        f"Địa bàn gió: Vùng {wm['wind_zone']} (W0 = {wm['W0_daN_m2']:.0f} daN/m², W3s,10 = {wm['W3s10_kN_m2']:.3f} kN/m²), địa hình {wm['terrain_category']}, "
        f"k(ze={wm['ze_m']}m) = {wm['k_ze']}, Gf = {wm['G_f']}. Áp lực gió cơ sở tính toán W_d = {wm['w_base_d_kN_m2']:.3f} kN/m².",
    )
    _w_table(
        doc,
        ["Loại tải trọng trên 1 khung (B=" + f"{cfg.bay_spacing_m:.1f}m)", "Tiêu chuẩn (SLS)", "Tính toán (ULS)"],
        [
            ["Tĩnh tải mái + tự trọng kèo (DL)", f"{loads['dead_load']['q_roof_k_kN_m']:.2f} kN/m", f"{loads['dead_load']['q_roof_d_kN_m']:.2f} kN/m"],
            ["Hoạt tải mái sửa chữa (LL)", f"{loads['live_load']['q_roof_k_kN_m']:.2f} kN/m", f"{loads['live_load']['q_roof_d_kN_m']:.2f} kN/m"],
            ["Gió bốc mái W_UPLIFT_X+ (Tường D / Mái H / Mái J)", f"{loads['wind_cases'][0]['q_k_kN_m']['wall_D']:+.2f} / {loads['wind_cases'][0]['q_k_kN_m']['roof_H']:+.2f} / {loads['wind_cases'][0]['q_k_kN_m']['roof_J']:+.2f} kN/m", f"{loads['wind_cases'][0]['q_d_kN_m']['wall_D']:+.2f} / {loads['wind_cases'][0]['q_d_kN_m']['roof_H']:+.2f} / {loads['wind_cases'][0]['q_d_kN_m']['roof_J']:+.2f} kN/m"],
            ["Gió hút trong W_PRESS_X+ (Tường D / Mái H / Mái J)", f"{loads['wind_cases'][1]['q_k_kN_m']['wall_D']:+.2f} / {loads['wind_cases'][1]['q_k_kN_m']['roof_H']:+.2f} / {loads['wind_cases'][1]['q_k_kN_m']['roof_J']:+.2f} kN/m", f"{loads['wind_cases'][1]['q_d_kN_m']['wall_D']:+.2f} / {loads['wind_cases'][1]['q_d_kN_m']['roof_H']:+.2f} / {loads['wind_cases'][1]['q_d_kN_m']['roof_J']:+.2f} kN/m"],
        ],
    )

    for ln in steel_memo_to_word_lines(build_zamil_load_memo(info, loads)):
        _w_para(doc, ln, size_pt=12.0, bold=ln.startswith(("1.", "2.", "3.")))

    # CHƯƠNG 3
    _w_heading(doc, "CHƯƠNG 3. PHÂN TÍCH NỘI LỰC FEM 2D & KHÔNG GIAN 3D (6 DOF/NÚT)")
    _w_para(
        doc,
        f"Kiểm chứng cân bằng tĩnh học toàn khung: {'ĐẠT' if fem_r['equilibrium_ok'] else 'LỆCH'} (sai số cực đại {fem_r['max_equilibrium_err_kN']:.4f} kN). "
        f"Chuyển vị ngang vai cột SLS: Δ = {srv['drift_max_mm']:.2f} mm / [{srv['drift_ratio_str']}] = {srv['drift_limit_mm']:.1f} mm ({'ĐẠT' if srv['drift_ok'] else 'KHÔNG ĐẠT'}). "
        f"Độ võng đứng đỉnh kèo SLS: f = {srv['defl_max_mm']:.2f} mm / [L/200] = {srv['defl_limit_mm']:.1f} mm ({'ĐẠT' if srv['defl_ok'] else 'KHÔNG ĐẠT'}).",
    )
    _w_table(
        doc,
        ["Nhóm cấu kiện", "|M|_max (kN·m)", "TH M", "|V|_max (kN)", "N nén max (kN)", "N kéo/nhổ (kN)"],
        [
            [g["group_label"], g["M_max_abs_kNm"], g["M_combo"], g["V_max_abs_kN"], g["N_comp_max_kN"], g["N_tens_min_kN"]]
            for g in fem_r["group_envelope"]
        ],
    )

    for ln in steel_memo_to_word_lines(build_zamil_fem_memo(info, fem_r, fem_3d)):
        _w_para(doc, ln, size_pt=12.0, bold=ln.startswith(("1.", "2.", "3.", "4.")))
    src_txt = "Khung Không gian 3D (6 DOF/nút)" if des_r.get("force_source") == "3D" else "Khung phẳng 2D"
    _w_para(doc, f"Nguồn nội lực áp dụng cho Thiết kế Bước 4–5: {src_txt}.", size_pt=12.0, bold=True)
    _w_table(
        doc,
        ["Chỉ tiêu so sánh", "Khung 2D", "Không gian 3D", "Chênh lệch (%)", "Nhận xét kỹ thuật"],
        [[r["Chỉ tiêu so sánh"], r["2D"], r["3D"], f"{r['Chênh lệch (%)']:+.1f}%", r["Nhận xét kỹ thuật"]] for r in fem_3d["detailed_compare_2d_3d"]],
    )

    doc.add_picture(io.BytesIO(render_zamil_moment_diagram_png(fem_r)), width=Cm(15.8))
    _w_para(doc, "Hình 3.1. Biểu đồ Mô-men uốn M (kN·m) tổ hợp ULS nguy hiểm nhất (hiển thị trị số trực tiếp).", size_pt=12.0, italic=True, align=WD_ALIGN_PARAGRAPH.CENTER)
    doc.add_picture(io.BytesIO(render_zamil_2d_3d_compare_png(fem_3d)), width=Cm(15.8))
    _w_para(doc, "Hình 3.2. Biểu đồ đối chiếu Nội lực & Chuyển vị giữa Khung phẳng 2D và Không gian 3D (6 DOF).", size_pt=12.0, italic=True, align=WD_ALIGN_PARAGRAPH.CENTER)

    # CHƯƠNG 4
    _w_heading(doc, "CHƯƠNG 4. KIỂM TRA BỀN – ỔN ĐỊNH (TCVN 5575:2024) & XÀ GỒ")
    _w_table(
        doc,
        ["Nhóm cấu kiện", "Tiết diện đại diện", "TH bất lợi", "Chi phối", "Max D/C", "KL"],
        [
            [g["group_label"], g["section_label"], g["gov_combo"], g["gov_mode"], f"{g['dc_ratio']:.3f}", g["status"]]
            for g in des_r["group_summary"]
        ],
    )
    pr = des_r["purlin"]
    _w_para(
        doc,
        f"Xà gồ mái {pr['profile']} (nhịp B={pr['bay_spacing_m']} m, bước a={pr['purlin_spacing_m']} m, {pr['n_sag_rods']} hàng ty giằng): "
        f"Bền D/C = {pr['eta_strength']:.3f}, Võng f = {pr['deflection_mm']}/{pr['deflection_limit_mm']} mm → {pr['status']}.",
    )

    for ln in steel_memo_to_word_lines(build_zamil_design_memo(info, des_r)):
        _w_para(doc, ln, size_pt=12.0, bold=ln.startswith(("1.", "2.", "3.")))

    doc.add_picture(io.BytesIO(render_zamil_dc_and_envelope_png(cfg, fem_r, des_r)), width=Cm(15.8))
    _w_para(doc, "Hình 4.1. Sơ đồ Mặt đứng Khung Zamil tô màu D/C & Biểu đồ tỷ số ứng suất các nhóm cấu kiện.", size_pt=12.0, italic=True, align=WD_ALIGN_PARAGRAPH.CENTER)

    # CHƯƠNG 5
    _w_heading(doc, "CHƯƠNG 5. THIẾT KẾ LIÊN KẾT & TỔNG HỢP KHỐI LƯỢNG THÉP (BOQ)")
    _w_table(
        doc,
        ["Liên kết điển hình", "Bản đế / Mặt bích", "Bu-lông", "Đường hàn hf", "Max D/C", "KL"],
        [
            [c["name"], c["plate_label"], c["bolt_label"], f"hf={c['weld_hf_mm']} mm", f"{c['max_dc']:.3f}", c["status"]]
            for c in cb["connections"]
        ],
    )
    for ln in steel_memo_to_word_lines(build_zamil_connections_memo(info, cb)):
        _w_para(doc, ln, size_pt=12.0, bold=ln.startswith(("1.", "2.", "3.")))
    from core.steel.steel_foundation_bridge import build_steel_foundation_report_rows
    _fnd_sum, _fnd_rows = build_steel_foundation_report_rows(cb.get("foundation"))
    if _fnd_rows:
        _w_para(doc, "5.2. Liên thông Thiết kế Móng, Cổ móng & Đà kiềng (TCVN 9362 / TCVN 10304 / TCVN 5574)", size_pt=12.0, bold=True)
        _w_para(doc, _fnd_sum, size_pt=12.0)
        _w_table(doc, ["Cấu kiện phần ngầm", "Kích thước / Cấu tạo", "Thông số kiểm toán & Bố trí thép", "KL"], _fnd_rows)
    kpi = cb["kpi"]
    _w_para(
        doc,
        f"Tổng khối lượng kết cấu thép toàn nhà xưởng: {kpi['total_steel_kg']:,.1f} kg ({kpi['total_steel_ton']:.2f} tấn) — "
        f"Định mức: {kpi['total_kg_per_m2']:.1f} kg/m² sàn (Khung chính {kpi['main_kg_per_m2']:.1f} + Kết cấu phụ {kpi['secondary_kg_per_m2']:.1f} kg/m²). "
        f"Tôn mái: {kpi['roof_sheet_m2']:,.1f} m²; Tôn vách: {kpi['wall_sheet_m2']:,.1f} m².",
    )
    _w_table(
        doc,
        ["STT", "Hạng mục", "Mô tả cấu kiện", "ĐVT", "Khối lượng"],
        [[r["STT"], r["Hạng mục"], r["Mô tả cấu kiện"], r["ĐVT"], f"{r['Khối lượng']:,.1f}"] for r in cb["boq_rows"]],
    )

    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


# ==============================================================================
# B. XUẤT EXCEL BOQ & KIỂM TRA KHUNG ZAMIL (.xlsx) CÓ CÔNG THỨC SUM
# ==============================================================================
def export_zamil_excel_bytes(
    info: ProjectInfo,
    fem: Dict[str, Any] | None = None,
    design: Dict[str, Any] | None = None,
    conn_boq: Dict[str, Any] | None = None,
) -> bytes:
    """Xuất bảng tổng hợp thiết kế & BOQ Khung Zamil sang Excel (.xlsx) gồm 4 sheet chuẩn."""
    cfg: SteelZamilConfig = info.steel_zamil
    fem_r = fem or run_zamil_fem_analysis(info, cfg)
    des_r = design or run_zamil_design_checks(info, fem_result=fem_r, cfg=cfg)
    cb = conn_boq or build_zamil_connections_and_boq(info, fem_result=fem_r, design_result=des_r)
    geom = fem_r["mesh"]["geom"]
    kpi = cb["kpi"]

    wb = Workbook()
    thin = Side(border_style="thin", color="CBD5E1")
    bdr = Border(left=thin, right=thin, top=thin, bottom=thin)
    hdr_fill = PatternFill("solid", fgColor="1E3A5F")
    sub_fill = PatternFill("solid", fgColor="E2E8F0")
    hdr_font = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
    body_font = Font(name="Calibri", size=11)
    bold_font = Font(name="Calibri", size=11, bold=True)

    def _style_hdr(ws: Any, row_idx: int, n_cols: int) -> None:
        for col in range(1, n_cols + 1):
            c = ws.cell(row=row_idx, column=col)
            c.font = hdr_font
            c.fill = hdr_fill
            c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
            c.border = bdr

    def _autofit(ws: Any) -> None:
        for col in ws.columns:
            max_len = max((len(str(cell.value or "")) for cell in col), default=10)
            ws.column_dimensions[get_column_letter(col[0].column)].width = min(48, max(12, max_len + 4))

    # Sheet 1: Tổng hợp
    ws1 = wb.active
    ws1.title = "01_Tong_hop_Zamil"
    ws1.append(["BẢNG TỔNG HỢP THIẾT KẾ KHUNG THÉP TIỀN CHẾ (ZAMIL)"])
    ws1["A1"].font = Font(name="Calibri", size=14, bold=True, color="0F3D7A")
    ws1.append(["Chỉ tiêu", "Giá trị", "Ghi chú"])
    _style_hdr(ws1, 2, 3)
    s1_rows = [
        ("Tên công trình", info.project_name, info.address or info.location),
        ("Kích thước nhà xưởng", f"{geom['total_width_m']:.1f} × {geom['total_length_m']:.1f} m", f"{geom['num_spans']} nhịp, {cfg.num_bays} gian × {cfg.bay_spacing_m:.1f} m"),
        ("Chiều cao vai / Đỉnh mái", f"+{geom['eave_height_m']:.2f} / +{geom['ridge_height_m']:.2f} m", f"Độ dốc {geom['roof_slope_pct']:.1f}%, chân cột {cfg.base_support}"),
        ("Mác thép khung chính", cfg.steel_grade, f"f = {des_r['material']['f_MPa']:.0f} MPa"),
        ("Tổng khối lượng thép (kg)", kpi["total_steel_kg"], f"{kpi['total_steel_ton']:.2f} tấn"),
        ("Định mức thép (kg/m² sàn)", kpi["total_kg_per_m2"], f"Khung chính {kpi['main_kg_per_m2']} + Phụ {kpi['secondary_kg_per_m2']} kg/m²"),
        ("Kết luận kiểm tra tổng thể", des_r["overall_status"], f"Max D/C khung = {des_r['max_dc_ratio']:.3f}"),
    ]
    for r in s1_rows:
        ws1.append(list(r))
        for col in range(1, 4):
            ws1.cell(row=ws1.max_row, column=col).font = body_font
            ws1.cell(row=ws1.max_row, column=col).border = bdr
    _autofit(ws1)

    # Sheet 2: Nội lực & Kiểm tra
    ws2 = wb.create_sheet("02_Noi_luc_Kiem_tra")
    ws2.append(["Đoạn", "Nhóm cấu kiện", "Tiết diện", "TH bất lợi", "Chi phối", "N (kN)", "M (kN·m)", "V (kN)", "D/C", "Kết luận"])
    _style_hdr(ws2, 1, 10)
    for s in des_r["segment_checks"]:
        ws2.append([s["seg_id"], s["group_label"], s["section_label"], s["gov_combo"], s["gov_mode"], s["N_kN"], s["M_kNm"], s["V_kN"], s["dc_ratio"], s["status"]])
        for col in range(1, 11):
            ws2.cell(row=ws2.max_row, column=col).font = body_font
            ws2.cell(row=ws2.max_row, column=col).border = bdr
    _autofit(ws2)

    # Sheet 3: Liên kết
    ws3 = wb.create_sheet("03_Lien_ket")
    ws3.append(["Liên kết điển hình", "Bản đế / Mặt bích", "Bu-lông", "Đường hàn hf (mm)", "Max D/C", "Kết luận"])
    _style_hdr(ws3, 1, 6)
    for c in cb["connections"]:
        ws3.append([c["name"], c["plate_label"], c["bolt_label"], c["weld_hf_mm"], c["max_dc"], c["status"]])
        for col in range(1, 7):
            ws3.cell(row=ws3.max_row, column=col).font = body_font
            ws3.cell(row=ws3.max_row, column=col).border = bdr
    _autofit(ws3)

    # Sheet 4: BOQ Thép & Tôn (có công thức SUM chuẩn)
    ws4 = wb.create_sheet("04_BOQ_Thep_Ton")
    ws4.append(["STT", "Hạng mục", "Mô tả cấu kiện", "ĐVT", "Khối lượng", "Ghi chú"])
    _style_hdr(ws4, 1, 6)
    for r in cb["boq_rows"]:
        ws4.append([r["STT"], r["Hạng mục"], r["Mô tả cấu kiện"], r["ĐVT"], r["Khối lượng"], r["Ghi chú"]])
        for col in range(1, 7):
            cell = ws4.cell(row=ws4.max_row, column=col)
            cell.font = body_font
            cell.border = bdr
            if col == 5:
                cell.number_format = "#,##0.0"

    # Dòng tổng thép (dòng 2..8 tương ứng 7 hạng mục tính theo kg)
    tot_row = ws4.max_row + 1
    ws4.cell(row=tot_row, column=1, value="")
    ws4.cell(row=tot_row, column=2, value="TỔNG CỘNG")
    ws4.cell(row=tot_row, column=3, value="TỔNG KHỐI LƯỢNG KẾT CẤU THÉP (Mục 1 → 7)")
    ws4.cell(row=tot_row, column=4, value="kg")
    ws4.cell(row=tot_row, column=5, value="=SUM(E2:E8)")
    ws4.cell(row=tot_row, column=6, value=f"≈ {kpi['total_steel_ton']:.2f} tấn ({kpi['total_kg_per_m2']:.1f} kg/m²)")
    for col in range(1, 7):
        cell = ws4.cell(row=tot_row, column=col)
        cell.font = bold_font
        cell.fill = sub_fill
        cell.border = bdr
        if col == 5:
            cell.number_format = "#,##0.0"
    _autofit(ws4)

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


# ==============================================================================
# C. XUẤT BẢN VẼ AUTOCAD (.dxf) 3 TỜ A3 CHUẨN TCVN 6084:2012
# ==============================================================================
def _draw_tapered_dxf_poly(msp: Any, p0: tuple[float, float], p1: tuple[float, float], h0: float, h1: float, inward_sign: float, layer: str = "KC_NET_CAT") -> None:
    dx, dy = p1[0] - p0[0], p1[1] - p0[1]
    L = max(math.hypot(dx, dy), 1e-6)
    nx, ny = (-dy / L) * inward_sign, (dx / L) * inward_sign
    pts = [
        p0,
        p1,
        (p1[0] + nx * h1, p1[1] + ny * h1),
        (p0[0] + nx * h0, p0[1] + ny * h0),
        p0,
    ]
    msp.add_lwpolyline(pts, close=True, dxfattribs={"layer": layer})


def export_zamil_dxf_bytes(
    info: ProjectInfo,
    fem: Dict[str, Any] | None = None,
    design: Dict[str, Any] | None = None,
    conn_boq: Dict[str, Any] | None = None,
) -> bytes:
    """Xuất trọn bộ 3 tờ bản vẽ A3 AutoCAD (.dxf) Khung Zamil (KT-01 Mặt đứng, KT-02 Mặt bằng & BOQ, KT-03 Chi tiết Liên kết)."""
    cfg: SteelZamilConfig = info.steel_zamil
    fem_r = fem or run_zamil_fem_analysis(info, cfg)
    des_r = design or run_zamil_design_checks(info, fem_result=fem_r, cfg=cfg)
    cb = conn_boq or build_zamil_connections_and_boq(info, fem_result=fem_r, design_result=des_r)
    geom = fem_r["mesh"]["geom"]

    doc = create_standard_dxf_doc(scales=(100, 200, 25))
    msp = doc.modelspace()

    # --------------------------------------------------------------------------
    # TỜ 1: KT-01 — MẶT ĐỨNG KHUNG ZAMIL ĐIỂN HÌNH (TỶ LỆ 1/100)
    # --------------------------------------------------------------------------
    sc1 = 100
    ox1, oy1 = 0.0, 0.0
    insert_title_block_a3(msp, ox1, oy1, sc1, info, "KT-01", "MẶT ĐỨNG KHUNG ZAMIL ĐIỂN HÌNH", "1/100")

    W_mm = geom["total_width_m"] * 1000.0
    L_mm = geom["span_m"] * 1000.0
    He_mm = geom["eave_height_m"] * 1000.0
    Hr_mm = geom["ridge_height_m"] * 1000.0
    hx_mm = geom["haunch_x_m"] * 1000.0
    n_sp = geom["num_spans"]
    slope = (Hr_mm - He_mm) / (0.5 * L_mm)

    # Căn giữa khung trong khổ vẽ A3 (42000 x 29700 mm ở tỉ lệ 1/100); tự thu tỉ lệ hình vẽ nếu xưởng > 30m
    fit1 = min(1.0, 28000.0 / max(W_mm, 1.0))
    fx0 = ox1 + 5500.0 + max(0.0, (28000.0 - W_mm * fit1) * 0.5)
    fy0 = oy1 + 7500.0

    def _p1(x_m_mm: float, y_m_mm: float) -> tuple[float, float]:
        return (fx0 + x_m_mm * fit1, fy0 + y_m_mm * fit1)

    # Vẽ cột biên trái/phải, cột giữa và các đoạn kèo vát
    _draw_tapered_dxf_poly(msp, _p1(0, 0), _p1(0, He_mm), cfg.col_h_bot_mm * fit1, cfg.col_h_top_mm * fit1, -1.0)
    _draw_tapered_dxf_poly(msp, _p1(W_mm, 0), _p1(W_mm, He_mm), cfg.col_h_bot_mm * fit1, cfg.col_h_top_mm * fit1, 1.0)
    if n_sp == 2:
        hw_m = 0.5 * cfg.mid_col_h_mm * fit1
        xm_c = fx0 + L_mm * fit1
        add_rect(msp, xm_c - hw_m, fy0, xm_c + hw_m, fy0 + He_mm * fit1, layer="KC_NET_CAT")

    for sp_i in range(n_sp):
        x0 = sp_i * L_mm
        xm = x0 + 0.5 * L_mm
        x1 = x0 + L_mm
        zh = He_mm + hx_mm * slope
        _draw_tapered_dxf_poly(msp, _p1(x0, He_mm), _p1(x0 + hx_mm, zh), cfg.rafter_h_eave_mm * fit1, cfg.rafter_h_mid_mm * fit1, -1.0)
        _draw_tapered_dxf_poly(msp, _p1(x0 + hx_mm, zh), _p1(xm, Hr_mm), cfg.rafter_h_mid_mm * fit1, cfg.rafter_h_ridge_mm * fit1, -1.0)
        _draw_tapered_dxf_poly(msp, _p1(xm, Hr_mm), _p1(x1 - hx_mm, zh), cfg.rafter_h_ridge_mm * fit1, cfg.rafter_h_mid_mm * fit1, -1.0)
        _draw_tapered_dxf_poly(msp, _p1(x1 - hx_mm, zh), _p1(x1, He_mm), cfg.rafter_h_mid_mm * fit1, cfg.rafter_h_eave_mm * fit1, -1.0)

    # Đường trục, cao độ & Dim TCVN 6084
    axis_xs = [(0.0, "A"), (W_mm, "B" if n_sp == 1 else "C")]
    if n_sp == 2:
        axis_xs.insert(1, (L_mm, "B"))
    for ax_x, ax_lbl in axis_xs:
        px = fx0 + ax_x * fit1
        msp.add_line((px, fy0 - 2200.0), (px, fy0 + Hr_mm * fit1 + 1400.0), dxfattribs={"layer": "KC_TRUC"})
        insert_axis_bubble(msp, px, fy0 - 2600.0, ax_lbl, sc1)

    msp.add_line((fx0 - 2000.0, fy0), (fx0 + W_mm * fit1 + 2000.0, fy0), dxfattribs={"layer": "KC_NET_MANH"})
    insert_elevation_mark(msp, fx0 - 1500.0, fy0, "±0.000", sc1)
    insert_elevation_mark(msp, fx0 - 1500.0, fy0 + He_mm * fit1, f"+{geom['eave_height_m']:.3f}", sc1)
    insert_elevation_mark(msp, fx0 + 0.5 * L_mm * fit1, fy0 + Hr_mm * fit1 + 400.0, f"+{geom['ridge_height_m']:.3f}", sc1)

    add_linear_dim(doc, msp, (fx0, fy0), (fx0 + W_mm * fit1, fy0), (fx0 + 0.5 * W_mm * fit1, fy0 - 1400.0), scale=sc1, angle=0.0, text_override=f"{int(round(W_mm))}")
    add_linear_dim(doc, msp, (fx0, fy0), (fx0, fy0 + He_mm * fit1), (fx0 - 2600.0, fy0 + 0.5 * He_mm * fit1), scale=sc1, angle=90.0, text_override=f"{int(round(He_mm))}")

    add_text(msp, f"MẶT ĐỨNG KHUNG ZAMIL ĐIỂN HÌNH (TCVN 5575:2024)", fx0, oy1 + 26500.0, height=4.2 * sc1, layer="KC_TEXT", bold=True)
    add_text(msp, f"Vật liệu: {cfg.steel_grade} | Cột C1: H({cfg.col_h_bot_mm}->{cfg.col_h_top_mm})x{cfg.col_bf_mm}x{cfg.col_tw_mm}x{cfg.col_tf_mm} | Kèo: H({cfg.rafter_h_eave_mm}->{cfg.rafter_h_mid_mm}->{cfg.rafter_h_ridge_mm})x{cfg.rafter_bf_mm}x{cfg.rafter_tw_mm}x{cfg.rafter_tf_mm}", fx0, oy1 + 25200.0, height=2.5 * sc1, layer="KC_TEXT")
    add_text(msp, f"Chân cột: {cfg.base_support} | Xà gồ: {cfg.purlin_profile} a={cfg.purlin_spacing_m}m | Max D/C = {des_r['max_dc_ratio']:.3f} ({des_r['overall_status']})", fx0, oy1 + 24200.0, height=2.4 * sc1, layer="KC_TEXT")

    # --------------------------------------------------------------------------
    # TỜ 2: KT-02 — MẶT BẰNG LƯỚI KHUNG, GIẰNG MÁI & BẢNG BOQ THÉP (TỶ LỆ 1/200)
    # --------------------------------------------------------------------------
    sc2 = 200
    ox2, oy2 = 46000.0, 0.0
    insert_title_block_a3(msp, ox2, oy2, sc2, info, "KT-02", "MẶT BẰNG LƯỚI KHUNG, GIẰNG MÁI & BOQ THÉP", "1/200")

    L_tot_mm = geom["total_length_m"] * 1000.0
    B_mm = float(cfg.bay_spacing_m) * 1000.0
    n_bays = max(1, int(cfg.num_bays))
    fit2 = min(1.0, 56000.0 / max(L_tot_mm, 1.0), 26000.0 / max(W_mm, 1.0))
    px0 = ox2 + 10000.0
    py0 = oy2 + 25000.0

    for i in range(n_bays + 1):
        xi = px0 + (i * B_mm) * fit2
        msp.add_line((xi, py0), (xi, py0 + W_mm * fit2), dxfattribs={"layer": "KC_NET_CAT"})
        insert_axis_bubble(msp, xi, py0 - 3800.0, str(i + 1), sc2)

    for ax_y, ax_lbl in axis_xs:
        yi = py0 + ax_y * fit2
        msp.add_line((px0, yi), (px0 + L_tot_mm * fit2, yi), dxfattribs={"layer": "KC_TRUC"})
        insert_axis_bubble(msp, px0 - 3800.0, yi, ax_lbl, sc2)

    # Giằng mái chữ X khoang biên & khoang giữa
    brace_bays = sorted({0, n_bays - 1} if n_bays >= 2 else {0})
    if n_bays >= 7:
        brace_bays.append(n_bays // 2)
    for bi in brace_bays:
        x_a, x_b = px0 + (bi * B_mm) * fit2, px0 + ((bi + 1) * B_mm) * fit2
        msp.add_line((x_a, py0), (x_b, py0 + W_mm * fit2), dxfattribs={"layer": "KC_NET_THAY"})
        msp.add_line((x_a, py0 + W_mm * fit2), (x_b, py0), dxfattribs={"layer": "KC_NET_THAY"})

    add_linear_dim(doc, msp, (px0, py0), (px0 + L_tot_mm * fit2, py0), (px0 + 0.5 * L_tot_mm * fit2, py0 - 2000.0), scale=sc2, angle=0.0, text_override=f"{int(round(L_tot_mm))}")
    add_text(msp, f"MẶT BẰNG LƯỚI KHUNG ({geom['total_length_m']:.1f}m x {geom['total_width_m']:.1f}m) & TỔNG HỢP THÉP", px0, oy2 + 54500.0, height=3.8 * sc2, layer="KC_TEXT", bold=True)

    # Bảng tóm tắt BOQ thép ngay dưới mặt bằng trên KT-02
    kpi = cb["kpi"]
    add_text(
        msp,
        f"TỔNG THÉP: {kpi['total_steel_kg']:,.1f} kg ({kpi['total_steel_ton']:.2f} Tấn) = {kpi['total_kg_per_m2']:.1f} kg/m² | "
        f"Khung chính: {kpi['main_steel_kg']:,.1f} kg | Phụ & Xà gồ: {kpi['secondary_steel_kg']:,.1f} kg | "
        f"Tôn mái: {kpi['roof_sheet_m2']:,.1f} m² | Tôn vách: {kpi['wall_sheet_m2']:,.1f} m²",
        px0,
        oy2 + 12500.0,
        height=2.3 * sc2,
        layer="KC_TEXT",
        bold=True,
    )

    # --------------------------------------------------------------------------
    # TỜ 3: KT-03 — CHI TIẾT 3 LIÊN KẾT ĐIỂN HÌNH (CHÂN CỘT, NÁCH KHUNG, ĐỈNH KÈO — 1/25)
    # --------------------------------------------------------------------------
    sc3 = 25
    ox3, oy3 = 136000.0, 0.0
    insert_title_block_a3(msp, ox3, oy3, sc3, info, "KT-03", "CHI TIẾT LIÊN KẾT CHÂN CỘT, NÁCH KHUNG & ĐỈNH KÈO", "1/25")

    bc = cb["base_conn"]
    ec = cb["eave_conn"]
    rc = cb["ridge_conn"]

    # Chi tiết 1: Chân cột (trái)
    bx0, by0 = ox3 + 1200.0, oy3 + 2800.0
    # Cổ móng BTCT + Hatch
    add_rect(msp, bx0, by0 - 900.0, bx0 + 1800.0, by0, layer="KC_NET_THAY")
    add_pattern_rect(msp, bx0, by0 - 900.0, bx0 + 1800.0, by0, pattern_name="AR-CONC", pattern_scale=sc3 * 0.3, layer="KC_HATCH")
    # Bản đế & Thân cột
    bp_l = min(1400.0, float(bc["plate_L_mm"]))
    bp_t = max(40.0, float(bc["plate_t_mm"]) * 2.0)
    cx_m = bx0 + 900.0
    add_rect(msp, cx_m - 0.5 * bp_l, by0, cx_m + 0.5 * bp_l, by0 + bp_t, layer="KC_NET_CAT")
    col_w = min(900.0, float(cfg.col_h_bot_mm))
    add_rect(msp, cx_m - 0.5 * col_w, by0 + bp_t, cx_m + 0.5 * col_w, by0 + 1800.0, layer="KC_NET_CAT")
    # Bu-lông neo 2 bên
    for sx in (-1.0, 1.0):
        xb = cx_m + sx * (0.5 * bp_l - 90.0)
        msp.add_line((xb, by0 + bp_t + 120.0), (xb, by0 - 650.0), dxfattribs={"layer": "KC_THEP"})
        msp.add_line((xb, by0 - 650.0), (xb + sx * 120.0, by0 - 650.0), dxfattribs={"layer": "KC_THEP"})
        add_filled_dot(msp, xb, by0 + bp_t + 40.0, 22.0, layer="KC_THEP")
    add_text(msp, "1. CHI TIẾT CHÂN CỘT (" + bc["support_mode"].upper() + ")", bx0, by0 + 2400.0, height=3.2 * sc3, layer="KC_TEXT", bold=True)
    add_text(msp, f"Bản đế: {bc['plate_label']} | BL neo: {bc['bolt_label']}", bx0, by0 + 2100.0, height=2.2 * sc3, layer="KC_TEXT")
    add_text(msp, f"Đường hàn hf={bc['weld_hf_mm']}mm | D/C={bc['max_dc']:.2f} ({bc['status']})", bx0, by0 + 1880.0, height=2.1 * sc3, layer="KC_TEXT")

    # Chi tiết 2: Nách khung (giữa)
    ex0, ey0 = ox3 + 4200.0, oy3 + 2800.0
    h_e = min(1300.0, float(cfg.rafter_h_eave_mm) * 1.4)
    add_rect(msp, ex0, ey0 - 600.0, ex0 + 650.0, ey0 + h_e, layer="KC_NET_CAT")
    # Mặt bích đứng & đầu kèo nối vào vai cột
    add_rect(msp, ex0 + 650.0, ey0 - 150.0, ex0 + 730.0, ey0 + h_e + 150.0, layer="KC_NET_CAT")
    add_rect(msp, ex0 + 730.0, ey0 + 120.0, ex0 + 2100.0, ey0 + h_e, layer="KC_NET_CAT")
    for k in range(ec["bolt_rows"]):
        yb = ey0 - 80.0 + k * ((h_e + 160.0) / max(ec["bolt_rows"] - 1, 1))
        msp.add_line((ex0 + 540.0, yb), (ex0 + 840.0, yb), dxfattribs={"layer": "KC_THEP"})
        add_filled_dot(msp, ex0 + 690.0, yb, 18.0, layer="KC_THEP")
    add_text(msp, "2. CHI TIẾT NÚT NÁCH KHUNG", ex0, ey0 + 2400.0, height=3.2 * sc3, layer="KC_TEXT", bold=True)
    add_text(msp, f"Mặt bích: {ec['plate_label']} | BL: {ec['bolt_label']}", ex0, ey0 + 2100.0, height=2.2 * sc3, layer="KC_TEXT")
    add_text(msp, f"M={ec['M_des_kNm']} kNm | hf={ec['weld_hf_mm']}mm | D/C={ec['max_dc']:.2f} ({ec['status']})", ex0, ey0 + 1880.0, height=2.1 * sc3, layer="KC_TEXT")

    # Chi tiết 3: Đỉnh kèo (phải)
    rx0, ry0 = ox3 + 7400.0, oy3 + 2800.0
    h_r = min(1000.0, float(cfg.rafter_h_ridge_mm) * 1.4)
    add_rect(msp, rx0, ry0 + 150.0, rx0 + 950.0, ry0 + 150.0 + h_r, layer="KC_NET_CAT")
    add_rect(msp, rx0 + 950.0, ry0, rx0 + 1040.0, ry0 + 300.0 + h_r, layer="KC_NET_CAT")
    add_rect(msp, rx0 + 1040.0, ry0 + 150.0, rx0 + 1990.0, ry0 + 150.0 + h_r, layer="KC_NET_CAT")
    for k in range(rc["bolt_rows"]):
        yb = ry0 + 70.0 + k * ((h_r + 160.0) / max(rc["bolt_rows"] - 1, 1))
        msp.add_line((rx0 + 850.0, yb), (rx0 + 1140.0, yb), dxfattribs={"layer": "KC_THEP"})
        add_filled_dot(msp, rx0 + 995.0, yb, 18.0, layer="KC_THEP")
    add_text(msp, "3. CHI TIẾT NÚT ĐỈNH KÈO", rx0, ry0 + 2400.0, height=3.2 * sc3, layer="KC_TEXT", bold=True)
    add_text(msp, f"Mặt bích: {rc['plate_label']} | BL: {rc['bolt_label']}", rx0, ry0 + 2100.0, height=2.2 * sc3, layer="KC_TEXT")
    add_text(msp, f"M={rc['M_des_kNm']} kNm | hf={rc['weld_hf_mm']}mm | D/C={rc['max_dc']:.2f} ({rc['status']})", rx0, ry0 + 1880.0, height=2.1 * sc3, layer="KC_TEXT")

    sbuf = io.StringIO()
    doc.write(sbuf)
    return sbuf.getvalue().encode("utf-8")


# ==============================================================================
# D. ĐÓNG GÓI TRỌN BỘ HỒ SƠ KHUNG ZAMIL (.zip)
# ==============================================================================
def export_zamil_zip_bundle(
    info: ProjectInfo,
    fem: Dict[str, Any] | None = None,
    design: Dict[str, Any] | None = None,
    conn_boq: Dict[str, Any] | None = None,
) -> Dict[str, Any]:
    """Sinh đồng bộ Word 12pt + PDF A4 + Excel BOQ + DXF Thiết kế + Shop Drawing CNC và nén ZIP trọn bộ Khung Zamil."""
    from exporters.steel_pdf_exporter import export_zamil_pdf_bytes
    from exporters.steel_shop_drawing_dxf import export_zamil_shop_drawing_dxf_bytes

    cfg: SteelZamilConfig = info.steel_zamil
    fem_r = fem or run_zamil_fem_analysis(info, cfg)
    fem_3d = run_zamil_space_frame_3d(info, cfg, fem_2d=fem_r)
    des_r = design or run_zamil_design_checks(info, fem_result=fem_r, cfg=cfg, fem_3d=fem_3d)
    cb = conn_boq or build_zamil_connections_and_boq(info, fem_result=fem_r, design_result=des_r)

    word_bytes = export_zamil_word_bytes(info, fem=fem_r, design=des_r, conn_boq=cb)
    pdf_bytes = export_zamil_pdf_bytes(info, fem=fem_r, fem_3d=fem_3d, design=des_r, conn_boq=cb)
    excel_bytes = export_zamil_excel_bytes(info, fem=fem_r, design=des_r, conn_boq=cb)
    dxf_bytes = export_zamil_dxf_bytes(info, fem=fem_r, design=des_r, conn_boq=cb)
    shop_dxf_bytes = export_zamil_shop_drawing_dxf_bytes(info, fem=fem_r, design=des_r, conn_boq=cb)

    stamp = datetime.now().strftime("%Y%m%d")
    zbuf = io.BytesIO()
    with zipfile.ZipFile(zbuf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(f"01_ThuyetMinh_KhungZamil_{stamp}.docx", word_bytes)
        zf.writestr(f"01b_ThuyetMinh_KhungZamil_{stamp}.pdf", pdf_bytes)
        zf.writestr(f"02_BOQ_KiemTra_KhungZamil_{stamp}.xlsx", excel_bytes)
        zf.writestr(f"03_BanVe_ThietKe_KhungZamil_A3_{stamp}.dxf", dxf_bytes)
        zf.writestr(f"04_ShopDrawing_CheTao_CNC_KhungZamil_{stamp}.dxf", shop_dxf_bytes)

    return {
        "word_bytes": word_bytes,
        "pdf_bytes": pdf_bytes,
        "excel_bytes": excel_bytes,
        "dxf_bytes": dxf_bytes,
        "shop_dxf_bytes": shop_dxf_bytes,
        "zip_bytes": zbuf.getvalue(),
        "stamp": stamp,
    }
