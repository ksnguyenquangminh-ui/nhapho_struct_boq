"""Bộ xuất Hồ sơ Kỹ thuật Nhà phố Khung thép + Sàn Deck: Word 12pt (.docx), Excel BOQ (.xlsx), AutoCAD (.dxf) & ZIP."""

from __future__ import annotations

import io
import zipfile
from datetime import datetime
from typing import Any, Dict

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Cm
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from core.steel.townhouse_connections_boq import build_steel_townhouse_connections_and_boq
from core.steel.townhouse_design import run_steel_townhouse_design
from core.steel.steel_space_frame_3d import run_steel_townhouse_space_frame_3d
from core.steel.townhouse_fem import run_steel_townhouse_fem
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
from exporters.steel_zamil_exporters import _w_heading, _w_para, _w_table
from models.project_model import ProjectInfo, resolve_effective_building_grade
from exporters.steel_report_figures import (
    render_townhouse_2d_3d_compare_png,
    render_townhouse_frame_dc_png,
    render_townhouse_moment_diagram_png,
)
from models.steel_townhouse_model import SteelTownhouseConfig
from utils.steel_calc_notes import (
    build_steel_townhouse_connections_memo,
    build_steel_townhouse_design_memo,
    build_steel_townhouse_fem_memo,
    build_steel_townhouse_load_memo,
    steel_memo_to_word_lines,
)


# ==============================================================================
# A. THUYẾT MINH TÍNH TOÁN WORD (.docx) — CHUẨN 12PT TIMES NEW ROMAN
# ==============================================================================
def export_steel_townhouse_word_bytes(
    info: ProjectInfo,
    fem: Dict[str, Any] | None = None,
    design: Dict[str, Any] | None = None,
    conn_boq: Dict[str, Any] | None = None,
) -> bytes:
    """Xuất Thuyết minh Tính toán Kết cấu Nhà phố Khung thép + Sàn Deck sang Word (.docx) chuẩn 12pt."""
    cfg: SteelTownhouseConfig = info.steel_townhouse
    fem_r = fem or run_steel_townhouse_fem(info, cfg)
    fem_3d = run_steel_townhouse_space_frame_3d(info, cfg, fem_2d=fem_r)
    des_r = design or run_steel_townhouse_design(info, fem_result=fem_r, cfg=cfg, fem_3d=fem_3d)
    cb = conn_boq or build_steel_townhouse_connections_and_boq(info, fem_result=fem_r, design_result=des_r)
    geom = fem_r["geom"]
    loads = fem_r["loads"]
    srv = fem_r["serviceability"]
    dk = des_r["deck"]
    kpi = cb["kpi"]

    doc = Document()
    for sec in doc.sections:
        sec.top_margin = Cm(2.0)
        sec.bottom_margin = Cm(2.0)
        sec.left_margin = Cm(2.5)
        sec.right_margin = Cm(1.8)

    _w_para(doc, str(getattr(info, "design_unit", "") or "CÔNG TY TNHH THIẾT KẾ VÀ THI CÔNG XÂY DỰNG NGUYỄN GIA").upper(), size_pt=12.0, bold=True, align=WD_ALIGN_PARAGRAPH.CENTER, space_after=2)
    _w_para(doc, "THUYẾT MINH TÍNH TOÁN KẾT CẤU NHÀ PHỐ KHUNG THÉP & SÀN DECK", size_pt=15.0, bold=True, align=WD_ALIGN_PARAGRAPH.CENTER, space_after=4)
    _w_para(doc, f"Công trình: {info.project_name} — Địa điểm: {info.address or info.location}", size_pt=12.0, italic=True, align=WD_ALIGN_PARAGRAPH.CENTER, space_after=8)

    # CHƯƠNG 1
    _w_heading(doc, "CHƯƠNG 1. CƠ SỞ THIẾT KẾ, QUY MÔ & VẬT LIỆU")
    _w_para(
        doc,
        f"Tiêu chuẩn áp dụng: TCVN 5575:2024 (Thiết kế kết cấu thép), TCVN 2737:2023 (Tải trọng và tác động), TCVN 5574:2018 (Bê tông sàn Deck), TCVN 6084:2012 (Bản vẽ kết cấu). "
        f"Cấp công trình: {resolve_effective_building_grade(info)}. Vật liệu khung thép: {cfg.steel_grade} (f = {des_r['material']['f_MPa']:.0f} MPa, E = {des_r['material']['E_MPa']:,.0f} MPa).",
    )
    _w_table(
        doc,
        ["Thông số chính", "Giá trị thiết kế"],
        [
            ["Quy mô tầng & Chiều cao", f"{geom['num_stories']} tầng nổi (Tổng cao H = {geom['total_height_m']:.2f} m; Tầng 1 = {cfg.story_h1_m} m, điển hình = {cfg.story_htyp_m} m)"],
            ["Kích thước lưới trục", f"Mặt tiền X = {geom['width_x_m']:.1f} m ({geom['num_bays_x']} nhịp) × Sâu Y = {geom['total_length_y_m']:.1f} m ({geom['num_bays_y']} gian × {geom['bay_y_m']:.1f} m)"],
            ["Tổng diện tích sàn Deck", f"{geom['total_floor_area_m2']:,.1f} m² (kèm ban công mặt tiền {geom['balcony_front_m']:.1f} m từ Tầng 2)"],
            ["Tiết diện Thép hình", f"Cột: {cfg.col_profile} | Dầm chính X: {cfg.main_beam_profile} | Dầm dọc Y: {cfg.tie_beam_profile} | Dầm phụ: {cfg.sec_beam_profile}"],
            ["Cấu tạo Sàn Deck", f"{cfg.deck_profile}, dày {cfg.deck_thick_mm} mm, tổng dày h={geom['slab_total_h_mm']} mm (BT {cfg.concrete_grade}, lưới trên {cfg.mesh_rebar}), nhịp Deck Ld={geom['deck_span_m']:.2f} m"],
            ["Liên hợp & Chân cột", f"{'Liên hợp Đinh Stud Ø' + str(cfg.stud_diam_mm) + '×' + str(cfg.stud_height_mm) + ' a' + str(cfg.stud_spacing_mm) if cfg.is_composite else 'Không liên hợp'} | Chân cột: {cfg.base_support}"],
        ],
    )

    # CHƯƠNG 2
    _w_heading(doc, "CHƯƠNG 2. TẢI TRỌNG SÀN DECK & GIÓ TẦNG (TCVN 2737:2023)")
    wm = loads["wind_meta"]
    dkl = loads["deck_loads"]
    _w_para(
        doc,
        f"Tải sàn Deck: Giai đoạn thi công BT ướt q_tc,d = {dkl['q_wet_d_kN_m2']:.2f} kN/m²; Giai đoạn sử dụng tầng điển hình DL_d = {dkl['dl_typ_d_kN_m2']:.2f} kN/m², LL_d = {dkl['ll_typ_d_kN_m2']:.2f} kN/m². "
        f"Địa bàn gió: Vùng {wm['wind_zone']} (W0 = {wm['W0_daN_m2']:.0f} daN/m²), địa hình {wm['terrain_category']}, Gf = {wm['G_f']}. Tổng lực cắt đáy Gió X = {wm['base_shear_x_d_kN']:.1f} kN; Gió Y = {wm['base_shear_y_d_kN']:.1f} kN.",
    )
    _w_table(
        doc,
        ["Tầng", "Cao độ z (m)", "Gió X ULS (kN)", "Gió X / 1 khung (kN)", "Gió Y ULS (kN)", "Gió Y / 1 khung (kN)"],
        [[r["story_name"], r["z_top_m"], r["Fx_total_d_kN"], r["Fx_frame_d_kN"], r["Fy_total_d_kN"], r["Fy_frame_d_kN"]] for r in loads["story_wind_rows"]],
    )

    for ln in steel_memo_to_word_lines(build_steel_townhouse_load_memo(info, loads)):
        _w_para(doc, ln, size_pt=12.0, bold=ln.startswith(("1.", "2.", "3.")))

    # CHƯƠNG 3
    _w_heading(doc, "CHƯƠNG 3. PHÂN TÍCH FEM 2 PHƯƠNG X–Y & KHÔNG GIAN 3D (6 DOF/NÚT)")
    _w_para(
        doc,
        f"Kiểm chứng cân bằng tĩnh học FEM 2 phương: {'ĐẠT' if fem_r['equilibrium_ok'] else 'LỆCH'} (sai số max {fem_r['max_equilibrium_err_kN']:.4f} kN). "
        f"Chuyển vị đỉnh phương X = {srv['top_drift_x_mm']:.2f} mm, phương Y = {srv['top_drift_y_mm']:.2f} mm / Giới hạn [H/300] = {srv['top_limit_mm']:.1f} mm. "
        f"Độ võng dầm chính X = {srv['beam_defl_x_mm']:.2f} mm / [L/250] = {srv['beam_limit_mm']:.1f} mm.",
    )
    _w_table(
        doc,
        ["Tầng", "Chuyển vị X (mm)", "Lệch tầng X (mm)", "Chuyển vị Y (mm)", "Lệch tầng Y (mm)", "Giới hạn [h/300] (mm)"],
        [
            [sx["story_name"], sx["disp_mm"], sx["drift_mm"], sy["disp_mm"], sy["drift_mm"], sx["drift_limit_mm"]]
            for sx, sy in zip(srv["story_drifts_x"], srv["story_drifts_y"])
        ],
    )

    for ln in steel_memo_to_word_lines(build_steel_townhouse_fem_memo(info, fem_r, fem_3d)):
        _w_para(doc, ln, size_pt=12.0, bold=ln.startswith(("1.", "2.", "3.")))
    src_txt = "Khung Không gian 3D (6 DOF/nút)" if des_r.get("force_source") == "3D" else "Khung phẳng 2D"
    _w_para(doc, f"Nguồn nội lực áp dụng cho Thiết kế Bước 4–5: {src_txt}.", size_pt=12.0, bold=True)
    _w_table(
        doc,
        ["Chỉ tiêu so sánh", "Khung 2D", "Không gian 3D", "Chênh lệch (%)", "Nhận xét kỹ thuật"],
        [[r["Chỉ tiêu so sánh"], r["2D"], r["3D"], f"{r['Chênh lệch (%)']:+.1f}%", r["Nhận xét kỹ thuật"]] for r in fem_3d["detailed_compare_2d_3d"]],
    )

    doc.add_picture(io.BytesIO(render_townhouse_moment_diagram_png(fem_r)), width=Cm(15.8))
    _w_para(doc, "Hình 3.1. Biểu đồ Mô-men uốn M (kN·m) Khung ngang X tổ hợp ULS bất lợi nhất (kèm trị số trực tiếp).", size_pt=12.0, italic=True, align=WD_ALIGN_PARAGRAPH.CENTER)
    doc.add_picture(io.BytesIO(render_townhouse_2d_3d_compare_png(fem_3d)), width=Cm(15.8))
    _w_para(doc, "Hình 3.2. Biểu đồ đối chiếu Nội lực & Chuyển vị giữa Khung 2D X–Y và Không gian 3D (6 DOF).", size_pt=12.0, italic=True, align=WD_ALIGN_PARAGRAPH.CENTER)

    # CHƯƠNG 4
    _w_heading(doc, "CHƯƠNG 4. THIẾT KẾ SÀN DECK, DẦM LIÊN HỢP & CỘT 2 PHƯƠNG (TCVN 5575:2024)")
    _w_para(
        doc,
        f"Sàn Deck {cfg.deck_profile.split(' ')[0]} dày {cfg.deck_thick_mm} mm (Ld = {dk['deck_span_m']} m): "
        f"GĐ1 thi công BT ướt D/C bền = {dk['stage1_eta_str']:.3f}, võng {dk['stage1_defl_mm']}/{dk['stage1_defl_lim_mm']} mm; "
        f"GĐ2 sử dụng D/C bền = {dk['stage2_eta_str']:.3f}, võng {dk['stage2_defl_mm']}/{dk['stage2_defl_lim_mm']} mm → {dk['status']}.",
    )
    _w_table(
        doc,
        ["Cấu kiện dầm", "Tiết diện", "M+/M- (kN·m)", "V max (kN)", "Võng (mm)", "Max D/C", "KL"],
        [[b["label"], b["profile"], f"{b['M_pos_kNm']}/{b['M_neg_kNm']}", b["V_max_kN"], f"{b['defl_mm']}/{b['defl_lim_mm']}", f"{b['max_dc']:.3f}", b["status"]] for b in des_r["beam_checks"]],
    )
    _w_para(doc, "Kiểm tra Cột thép từng tầng chịu nén uốn đồng thời 2 phương X–Y:", space_after=3)
    _w_table(
        doc,
        ["Tầng", "Tiết diện", "N (kN)", "Mx / My (kN·m)", "φx / φy", "Max D/C", "KL"],
        [[c["story_name"], c["profile"], c["N_kN"], f"{c['Mx_kNm']} / {c['My_kNm']}", f"{c['phi_x']:.2f} / {c['phi_y']:.2f}", f"{c['dc_ratio']:.3f}", c["status"]] for c in des_r["column_checks"]],
    )

    for ln in steel_memo_to_word_lines(build_steel_townhouse_design_memo(info, des_r)):
        _w_para(doc, ln, size_pt=12.0, bold=ln.startswith(("1.", "2.", "3.")))

    doc.add_picture(io.BytesIO(render_townhouse_frame_dc_png(cfg, fem_r, des_r)), width=Cm(15.8))
    _w_para(doc, "Hình 4.1. Sơ đồ Mặt đứng tô màu D/C từng tầng & Đường cong chuyển vị ngang X–Y so với [H/300].", size_pt=12.0, italic=True, align=WD_ALIGN_PARAGRAPH.CENTER)

    from core.steel.townhouse_seismic_vibration import build_townhouse_seismic_vib_report_rows
    _sv_sum, _sv_rows = build_townhouse_seismic_vib_report_rows(des_r)
    if _sv_rows:
        _w_para(doc, "4.2. Kiểm tra Dao động bước chân Sàn Deck (AISC DG11), Động đất TCVN 9386 & Lỗ mở", size_pt=12.0, bold=True)
        _w_para(doc, _sv_sum, size_pt=12.0)
        _w_table(doc, ["Hạng mục nâng cao", "Thông số tính toán", "Kiểm tra giới hạn", "KL"], _sv_rows)

    # CHƯƠNG 5
    _w_heading(doc, "CHƯƠNG 5. THIẾT KẾ LIÊN KẾT & BÓC TÁCH KHỐI LƯỢNG (BOQ)")
    _w_table(
        doc,
        ["Liên kết điển hình", "Bản đế / Mặt bích / Bản mã", "Bu-lông", "Max D/C", "KL"],
        [[c["name"], c["plate_label"], c["bolt_label"], f"{c['max_dc']:.3f}", c["status"]] for c in cb["connections"]],
    )
    for ln in steel_memo_to_word_lines(build_steel_townhouse_connections_memo(info, cb)):
        _w_para(doc, ln, size_pt=12.0, bold=ln.startswith("Thuyết minh"))
    from core.steel.steel_foundation_bridge import build_steel_foundation_report_rows
    _fnd_sum, _fnd_rows = build_steel_foundation_report_rows(cb.get("foundation"))
    if _fnd_rows:
        _w_para(doc, "5.2. Liên thông Thiết kế Móng, Cổ móng & Đà kiềng (TCVN 9362 / TCVN 10304 / TCVN 5574)", size_pt=12.0, bold=True)
        _w_para(doc, _fnd_sum, size_pt=12.0)
        _w_table(doc, ["Cấu kiện phần ngầm", "Kích thước / Cấu tạo", "Thông số kiểm toán & Bố trí thép", "KL"], _fnd_rows)
    _w_para(
        doc,
        f"Tổng khối lượng khung thép hình + bản mã: {kpi['frame_steel_kg']:,.1f} kg ({kpi['frame_steel_ton']:.2f} tấn — định mức {kpi['frame_kg_per_m2']:.1f} kg/m² sàn). "
        f"Tôn sàn Deck: {kpi['deck_sheet_m2']:,.1f} m²; Bê tông sàn Deck: {kpi['deck_conc_m3']:.2f} m³; Đinh Stud: {kpi['qty_studs']} cái.",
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
# B. EXCEL BOQ & KIỂM TRA (.xlsx) — 4 SHEET CÓ CÔNG THỨC SUM
# ==============================================================================
def export_steel_townhouse_excel_bytes(
    info: ProjectInfo,
    fem: Dict[str, Any] | None = None,
    design: Dict[str, Any] | None = None,
    conn_boq: Dict[str, Any] | None = None,
) -> bytes:
    """Xuất bảng tổng hợp thiết kế & BOQ Nhà phố Khung thép sang Excel (.xlsx) gồm 4 sheet."""
    cfg: SteelTownhouseConfig = info.steel_townhouse
    fem_r = fem or run_steel_townhouse_fem(info, cfg)
    des_r = design or run_steel_townhouse_design(info, fem_result=fem_r, cfg=cfg)
    cb = conn_boq or build_steel_townhouse_connections_and_boq(info, fem_result=fem_r, design_result=des_r)
    geom = fem_r["geom"]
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
            cell = ws.cell(row=row_idx, column=col)
            cell.font = hdr_font
            cell.fill = hdr_fill
            cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
            cell.border = bdr

    def _autofit(ws: Any) -> None:
        for col in ws.columns:
            max_len = max((len(str(cell.value or "")) for cell in col), default=10)
            ws.column_dimensions[get_column_letter(col[0].column)].width = min(50, max(12, max_len + 4))

    ws1 = wb.active
    ws1.title = "01_Tong_hop_NhaPhoThep"
    ws1.append(["TỔNG HỢP THIẾT KẾ NHÀ PHỐ KHUNG THÉP NHIỀU TẦNG & SÀN DECK"])
    ws1["A1"].font = Font(name="Calibri", size=14, bold=True, color="0F3D7A")
    ws1.append(["Chỉ tiêu", "Giá trị", "Ghi chú"])
    _style_hdr(ws1, 2, 3)
    for r in [
        ("Tên công trình", info.project_name, info.address or info.location),
        ("Quy mô tầng & Kích thước", f"{geom['num_stories']} tầng (H={geom['total_height_m']:.2f} m)", f"{geom['width_x_m']:.1f} × {geom['total_length_y_m']:.1f} m ({geom['total_floor_area_m2']:,.1f} m² sàn)"),
        ("Mác thép & Sàn Deck", cfg.steel_grade, f"{cfg.deck_profile.split(' ')[0]} t={cfg.deck_thick_mm}mm, h={geom['slab_total_h_mm']}mm, {cfg.concrete_grade}"),
        ("Khối lượng khung thép (kg)", kpi["frame_steel_kg"], f"{kpi['frame_steel_ton']:.2f} tấn ({kpi['frame_kg_per_m2']:.1f} kg/m²)"),
        ("Tôn Sàn Deck / Bê tông Deck", f"{kpi['deck_sheet_m2']:,.1f} m²", f"Bê tông {kpi['deck_conc_m3']:.2f} m³ • {kpi['qty_studs']} đinh Stud"),
        ("Kết luận tổng thể", des_r["overall_status"], f"Max D/C = {des_r['max_dc_ratio']:.3f}"),
    ]:
        ws1.append(list(r))
        for col in range(1, 4):
            ws1.cell(row=ws1.max_row, column=col).font = body_font
            ws1.cell(row=ws1.max_row, column=col).border = bdr
    _autofit(ws1)

    ws2 = wb.create_sheet("02_Kiem_tra_Cau_kien")
    ws2.append(["Nhóm", "Cấu kiện / Tầng", "Tiết diện", "Nội lực chính", "Võng / Ổn định", "Max D/C", "Kết luận"])
    _style_hdr(ws2, 1, 7)
    dk = des_r["deck"]
    ws2.append(["Sàn Deck", f"Nhịp Ld={dk['deck_span_m']}m", f"{cfg.deck_profile.split(' ')[0]} t={cfg.deck_thick_mm}", f"M1={dk['stage1_M_kNm_m']}, M2={dk['stage2_M_kNm_m']} kN·m/m", f"f1={dk['stage1_defl_mm']}, f2={dk['stage2_defl_mm']} mm", dk["max_dc"], dk["status"]])
    for b in des_r["beam_checks"]:
        ws2.append(["Dầm thép", b["label"], b["profile"], f"M+={b['M_pos_kNm']}, M-={b['M_neg_kNm']}, V={b['V_max_kN']}", f"f={b['defl_mm']}/{b['defl_lim_mm']} mm", b["max_dc"], b["status"]])
    for c in des_r["column_checks"]:
        ws2.append(["Cột thép 2P", c["story_name"], c["profile"], f"N={c['N_kN']}, Mx={c['Mx_kNm']}, My={c['My_kNm']}", f"φx={c['phi_x']}, φy={c['phi_y']}", c["dc_ratio"], c["status"]])
    for row_i in range(2, ws2.max_row + 1):
        for col in range(1, 8):
            ws2.cell(row=row_i, column=col).font = body_font
            ws2.cell(row=row_i, column=col).border = bdr
    _autofit(ws2)

    ws3 = wb.create_sheet("03_Lien_ket")
    ws3.append(["Liên kết điển hình", "Nội lực thiết kế", "Bản đế / Mặt bích / Bản mã", "Bu-lông", "Max D/C", "Kết luận"])
    _style_hdr(ws3, 1, 6)
    for c in cb["connections"]:
        ws3.append([c["name"], c["forces_desc"], c["plate_label"], c["bolt_label"], c["max_dc"], c["status"]])
        for col in range(1, 7):
            ws3.cell(row=ws3.max_row, column=col).font = body_font
            ws3.cell(row=ws3.max_row, column=col).border = bdr
    _autofit(ws3)

    ws4 = wb.create_sheet("04_BOQ_Thep_Deck")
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

    tot_row = ws4.max_row + 1
    ws4.cell(row=tot_row, column=1, value="")
    ws4.cell(row=tot_row, column=2, value="TỔNG THÉP")
    ws4.cell(row=tot_row, column=3, value="TỔNG KHỐI LƯỢNG THÉP KHUNG & LƯỚI SÀN (Mục 1 → 6)")
    ws4.cell(row=tot_row, column=4, value="kg")
    ws4.cell(row=tot_row, column=5, value="=SUM(E2:E7)")
    ws4.cell(row=tot_row, column=6, value=f"Khung chính {kpi['frame_steel_ton']:.2f} tấn ({kpi['frame_kg_per_m2']:.1f} kg/m²)")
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
def export_steel_townhouse_dxf_bytes(
    info: ProjectInfo,
    fem: Dict[str, Any] | None = None,
    design: Dict[str, Any] | None = None,
    conn_boq: Dict[str, Any] | None = None,
) -> bytes:
    """Xuất bộ 3 tờ bản vẽ A3 AutoCAD (.dxf) Nhà phố Khung thép + Sàn Deck (KT-01..KT-03)."""
    cfg: SteelTownhouseConfig = info.steel_townhouse
    fem_r = fem or run_steel_townhouse_fem(info, cfg)
    des_r = design or run_steel_townhouse_design(info, fem_result=fem_r, cfg=cfg)
    cb = conn_boq or build_steel_townhouse_connections_and_boq(info, fem_result=fem_r, design_result=des_r)
    geom = fem_r["geom"]

    doc = create_standard_dxf_doc(scales=(100, 25))
    msp = doc.modelspace()

    # --------------------------------------------------------------------------
    # TỜ 1: KT-01 — MẶT ĐỨNG KHUNG THÉP NHÀ PHỐ NHIỀU TẦNG (1/100)
    # --------------------------------------------------------------------------
    sc1 = 100
    ox1, oy1 = 0.0, 0.0
    insert_title_block_a3(msp, ox1, oy1, sc1, info, "KT-01", "MẶT ĐỨNG KHUNG THÉP NHÀ PHỐ NHIỀU TẦNG", "1/100")

    W_mm = geom["width_x_m"] * 1000.0
    H_mm = geom["total_height_m"] * 1000.0
    fit1 = min(1.0, 17500.0 / max(H_mm, 1.0), 22000.0 / max(W_mm, 1.0))
    fx0 = ox1 + 11000.0
    fy0 = oy1 + 6500.0

    # Vẽ cột các trục X
    col_w = max(200.0, float(geom["sec_col"].h_mm)) * fit1
    for idx, x_m in enumerate(geom["x_coords_m"]):
        px = fx0 + (x_m * 1000.0) * fit1
        add_rect(msp, px - 0.5 * col_w, fy0, px + 0.5 * col_w, fy0 + H_mm * fit1, layer="KC_NET_CAT")
        msp.add_line((px, fy0 - 2200.0), (px, fy0 + H_mm * fit1 + 1200.0), dxfattribs={"layer": "KC_TRUC"})
        insert_axis_bubble(msp, px, fy0 - 2600.0, chr(65 + idx), sc1)

    # Vẽ dầm chính & sàn Deck từng tầng
    bm_h = max(200.0, float(geom["sec_mb"].h_mm)) * fit1
    sl_h = float(geom["slab_total_h_mm"]) * fit1
    insert_elevation_mark(msp, fx0 - 1800.0, fy0, "±0.000", sc1)
    for s in geom["stories"]:
        zt = fy0 + (s["z_top_m"] * 1000.0) * fit1
        add_rect(msp, fx0, zt - bm_h, fx0 + W_mm * fit1, zt, layer="KC_NET_CAT")
        add_rect(msp, fx0, zt, fx0 + W_mm * fit1, zt + sl_h, layer="KC_NET_THAY")
        insert_elevation_mark(msp, fx0 + W_mm * fit1 + 1600.0, zt, f"+{s['z_top_m']:.3f}", sc1)

    add_linear_dim(doc, msp, (fx0, fy0), (fx0 + W_mm * fit1, fy0), (fx0 + 0.5 * W_mm * fit1, fy0 - 1300.0), scale=sc1, angle=0.0, text_override=f"{int(round(W_mm))}")
    add_linear_dim(doc, msp, (fx0, fy0), (fx0, fy0 + H_mm * fit1), (fx0 - 2800.0, fy0 + 0.5 * H_mm * fit1), scale=sc1, angle=90.0, text_override=f"{int(round(H_mm))}")

    add_text(msp, "MẶT ĐỨNG KHUNG THÉP NHÀ PHỐ NHIỀU TẦNG (TCVN 5575:2024)", ox1 + 3500.0, oy1 + 26600.0, height=4.0 * sc1, layer="KC_TEXT", bold=True)
    add_text(msp, f"Cột: {cfg.col_profile} | Dầm chính X: {cfg.main_beam_profile} | Dầm dọc Y: {cfg.tie_beam_profile} | Dầm phụ: {cfg.sec_beam_profile}", ox1 + 3500.0, oy1 + 25400.0, height=2.4 * sc1, layer="KC_TEXT")
    add_text(msp, f"Sàn Deck: {cfg.deck_profile.split(' ')[0]} dày {cfg.deck_thick_mm}mm, tổng h={geom['slab_total_h_mm']}mm ({cfg.concrete_grade}) | Max D/C = {des_r['max_dc_ratio']:.3f} ({des_r['overall_status']})", ox1 + 3500.0, oy1 + 24400.0, height=2.3 * sc1, layer="KC_TEXT")

    # --------------------------------------------------------------------------
    # TỜ 2: KT-02 — MẶT BẰNG DẦM THÉP, SÀN DECK & BẢNG BOQ (1/100)
    # --------------------------------------------------------------------------
    ox2, oy2 = 46000.0, 0.0
    insert_title_block_a3(msp, ox2, oy2, sc1, info, "KT-02", "MẶT BẰNG HỆ DẦM THÉP, SÀN DECK & BOQ", "1/100")

    L_mm = geom["total_length_y_m"] * 1000.0
    fit2 = min(1.0, 26000.0 / max(L_mm, 1.0), 13000.0 / max(W_mm, 1.0))
    px0 = ox2 + 6500.0
    py0 = oy2 + 10500.0

    for j, y_m in enumerate(geom["y_coords_m"]):
        xj = px0 + (y_m * 1000.0) * fit2
        msp.add_line((xj, py0), (xj, py0 + W_mm * fit2), dxfattribs={"layer": "KC_NET_CAT"})
        insert_axis_bubble(msp, xj, py0 - 2200.0, str(j + 1), sc1)
        if j < len(geom["y_coords_m"]) - 1 and geom["sec_beam_count_per_bay"] > 0:
            step = ((geom["y_coords_m"][j + 1] - y_m) * 1000.0) / (geom["sec_beam_count_per_bay"] + 1)
            for k in range(1, geom["sec_beam_count_per_bay"] + 1):
                xk = xj + (k * step) * fit2
                msp.add_line((xk, py0), (xk, py0 + W_mm * fit2), dxfattribs={"layer": "KC_NET_THAY"})

    for idx, x_m in enumerate(geom["x_coords_m"]):
        yi = py0 + (x_m * 1000.0) * fit2
        msp.add_line((px0, yi), (px0 + L_mm * fit2, yi), dxfattribs={"layer": "KC_TRUC"})
        insert_axis_bubble(msp, px0 - 2200.0, yi, chr(65 + idx), sc1)

    add_linear_dim(doc, msp, (px0, py0), (px0 + L_mm * fit2, py0), (px0 + 0.5 * L_mm * fit2, py0 - 1100.0), scale=sc1, angle=0.0, text_override=f"{int(round(L_mm))}")
    add_text(msp, f"MẶT BẰNG KẾT CẤU DẦM THÉP & SÀN DECK ({geom['total_length_y_m']:.1f}m x {geom['width_x_m']:.1f}m)", px0, oy2 + 26600.0, height=3.8 * sc1, layer="KC_TEXT", bold=True)

    kpi = cb["kpi"]
    add_text(
        msp,
        f"BOQ TỔNG: Khung thép {kpi['frame_steel_kg']:,.1f} kg ({kpi['frame_steel_ton']:.2f} Tấn = {kpi['frame_kg_per_m2']:.1f} kg/m²) | "
        f"Tôn Deck {kpi['deck_sheet_m2']:,.1f} m² | BT Deck {kpi['deck_conc_m3']:.2f} m³ | Đinh Stud {kpi['qty_studs']} cái",
        px0,
        oy2 + 5800.0,
        height=2.3 * sc1,
        layer="KC_TEXT",
        bold=True,
    )

    # --------------------------------------------------------------------------
    # TỜ 3: KT-03 — CHI TIẾT CHÂN CỘT, NÚT KHUNG DẦM–CỘT & MẶT CẮT SÀN DECK (1/25)
    # --------------------------------------------------------------------------
    sc3 = 25
    ox3, oy3 = 92000.0, 0.0
    insert_title_block_a3(msp, ox3, oy3, sc3, info, "KT-03", "CHI TIẾT CHÂN CỘT, NÚT KHUNG & SÀN DECK STUD", "1/25")

    bc = cb["base_conn"]
    j2 = cb["beam_col_conn"]

    # Chi tiết 1: Chân cột 2 phương
    bx0, by0 = ox3 + 1100.0, oy3 + 2700.0
    add_rect(msp, bx0, by0 - 850.0, bx0 + 1800.0, by0, layer="KC_NET_THAY")
    add_pattern_rect(msp, bx0, by0 - 850.0, bx0 + 1800.0, by0, pattern_name="AR-CONC", pattern_scale=sc3 * 0.3, layer="KC_HATCH")
    cx_m = bx0 + 900.0
    bp_l = min(1300.0, float(bc["plate_L_mm"]) * 1.8)
    add_rect(msp, cx_m - 0.5 * bp_l, by0, cx_m + 0.5 * bp_l, by0 + 60.0, layer="KC_NET_CAT")
    add_rect(msp, cx_m - 260.0, by0 + 60.0, cx_m + 260.0, by0 + 1700.0, layer="KC_NET_CAT")
    for sx in (-1.0, 1.0):
        xb = cx_m + sx * (0.5 * bp_l - 100.0)
        msp.add_line((xb, by0 + 140.0), (xb, by0 - 650.0), dxfattribs={"layer": "KC_THEP"})
        add_filled_dot(msp, xb, by0 + 90.0, 20.0, layer="KC_THEP")
    add_text(msp, "1. CHI TIẾT CHÂN CỘT THÉP", bx0, by0 + 2300.0, height=3.1 * sc3, layer="KC_TEXT", bold=True)
    add_text(msp, f"{bc['plate_label']} | BL: {bc['bolt_label']}", bx0, by0 + 2020.0, height=2.1 * sc3, layer="KC_TEXT")

    # Chi tiết 2: Nút khung Dầm chính – Cột
    jx0, jy0 = ox3 + 4100.0, oy3 + 2700.0
    add_rect(msp, jx0, jy0 - 700.0, jx0 + 520.0, jy0 + 1600.0, layer="KC_NET_CAT")
    add_rect(msp, jx0 + 520.0, jy0 + 150.0, jx0 + 600.0, jy0 + 1050.0, layer="KC_NET_CAT")
    add_rect(msp, jx0 + 600.0, jy0 + 280.0, jx0 + 2100.0, jy0 + 920.0, layer="KC_NET_CAT")
    for k in range(4):
        yb = jy0 + 220.0 + k * 240.0
        msp.add_line((jx0 + 420.0, yb), (jx0 + 700.0, yb), dxfattribs={"layer": "KC_THEP"})
        add_filled_dot(msp, jx0 + 560.0, yb, 18.0, layer="KC_THEP")
    add_text(msp, "2. CHI TIẾT NÚT KHUNG DẦM – CỘT", jx0, jy0 + 2300.0, height=3.1 * sc3, layer="KC_TEXT", bold=True)
    add_text(msp, f"{j2['plate_label']} | BL: {j2['bolt_label']}", jx0, jy0 + 2020.0, height=2.1 * sc3, layer="KC_TEXT")

    # Chi tiết 3: Mặt cắt Sàn Deck & Đinh chống cắt Stud
    dx0, dy0 = ox3 + 7200.0, oy3 + 2700.0
    # Dầm thép I phía dưới + Đinh Stud + Bản BT sàn Deck phía trên
    add_rect(msp, dx0 + 750.0, dy0 - 200.0, dx0 + 1250.0, dy0 + 450.0, layer="KC_NET_CAT")
    add_rect(msp, dx0, dy0 + 450.0, dx0 + 2000.0, dy0 + 820.0, layer="KC_NET_THAY")
    add_pattern_rect(msp, dx0, dy0 + 450.0, dx0 + 2000.0, dy0 + 820.0, pattern_name="AR-CONC", pattern_scale=sc3 * 0.25, layer="KC_HATCH")
    # Đinh Stud & Lưới thép chống nứt
    for xs_off in (920.0, 1080.0):
        msp.add_line((dx0 + xs_off, dy0 + 450.0), (dx0 + xs_off, dy0 + 700.0), dxfattribs={"layer": "KC_THEP"})
        add_filled_dot(msp, dx0 + xs_off, dy0 + 700.0, 20.0, layer="KC_THEP")
    msp.add_line((dx0 + 60.0, dy0 + 740.0), (dx0 + 1940.0, dy0 + 740.0), dxfattribs={"layer": "KC_THEP"})
    add_text(msp, "3. CHI TIẾT SÀN DECK & ĐINH STUD", dx0, dy0 + 2300.0, height=3.1 * sc3, layer="KC_TEXT", bold=True)
    add_text(msp, f"Deck {cfg.deck_profile.split(' ')[0]} t={cfg.deck_thick_mm}mm | h={geom['slab_total_h_mm']}mm ({cfg.concrete_grade})", dx0, dy0 + 2020.0, height=2.1 * sc3, layer="KC_TEXT")
    add_text(msp, f"Lưới {cfg.mesh_rebar} | Stud Ø{cfg.stud_diam_mm}×{cfg.stud_height_mm} a{cfg.stud_spacing_mm}", dx0, dy0 + 1780.0, height=2.1 * sc3, layer="KC_TEXT")

    sbuf = io.StringIO()
    doc.write(sbuf)
    return sbuf.getvalue().encode("utf-8")


# ==============================================================================
# D. ĐÓNG GÓI TRỌN BỘ HỒ SƠ (.zip)
# ==============================================================================
def export_steel_townhouse_zip_bundle(
    info: ProjectInfo,
    fem: Dict[str, Any] | None = None,
    design: Dict[str, Any] | None = None,
    conn_boq: Dict[str, Any] | None = None,
) -> Dict[str, Any]:
    """Sinh đồng bộ Word 12pt + PDF A4 + Excel BOQ + DXF Thiết kế + Shop Drawing CNC và nén ZIP Nhà phố Khung thép."""
    from exporters.steel_pdf_exporter import export_steel_townhouse_pdf_bytes
    from exporters.steel_shop_drawing_dxf import export_townhouse_shop_drawing_dxf_bytes

    cfg: SteelTownhouseConfig = info.steel_townhouse
    fem_r = fem or run_steel_townhouse_fem(info, cfg)
    fem_3d = run_steel_townhouse_space_frame_3d(info, cfg, fem_2d=fem_r)
    des_r = design or run_steel_townhouse_design(info, fem_result=fem_r, cfg=cfg, fem_3d=fem_3d)
    cb = conn_boq or build_steel_townhouse_connections_and_boq(info, fem_result=fem_r, design_result=des_r)

    word_bytes = export_steel_townhouse_word_bytes(info, fem=fem_r, design=des_r, conn_boq=cb)
    pdf_bytes = export_steel_townhouse_pdf_bytes(info, fem=fem_r, fem_3d=fem_3d, design=des_r, conn_boq=cb)
    excel_bytes = export_steel_townhouse_excel_bytes(info, fem=fem_r, design=des_r, conn_boq=cb)
    dxf_bytes = export_steel_townhouse_dxf_bytes(info, fem=fem_r, design=des_r, conn_boq=cb)
    shop_dxf_bytes = export_townhouse_shop_drawing_dxf_bytes(info, fem=fem_r, design=des_r, conn_boq=cb)

    stamp = datetime.now().strftime("%Y%m%d")
    zbuf = io.BytesIO()
    with zipfile.ZipFile(zbuf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(f"01_ThuyetMinh_NhaPhoKhungThep_{stamp}.docx", word_bytes)
        zf.writestr(f"01b_ThuyetMinh_NhaPhoKhungThep_{stamp}.pdf", pdf_bytes)
        zf.writestr(f"02_BOQ_KiemTra_NhaPhoKhungThep_{stamp}.xlsx", excel_bytes)
        zf.writestr(f"03_BanVe_ThietKe_NhaPhoKhungThep_A3_{stamp}.dxf", dxf_bytes)
        zf.writestr(f"04_ShopDrawing_CheTao_CNC_NhaPhoKhungThep_{stamp}.dxf", shop_dxf_bytes)

    return {
        "word_bytes": word_bytes,
        "pdf_bytes": pdf_bytes,
        "excel_bytes": excel_bytes,
        "dxf_bytes": dxf_bytes,
        "shop_dxf_bytes": shop_dxf_bytes,
        "zip_bytes": zbuf.getvalue(),
        "stamp": stamp,
    }
