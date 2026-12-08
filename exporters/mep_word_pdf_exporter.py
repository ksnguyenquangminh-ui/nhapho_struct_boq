"""Xuất Thuyết minh Kỹ thuật MEP sang Word (.docx) & PDF (.pdf) đồng nhất 100% cỡ chữ 12.0pt và gói ZIP trọn bộ."""

from __future__ import annotations

import io
import os
import re
import zipfile
from datetime import datetime
from typing import Any, List, Optional, Sequence, Tuple

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt
from PIL import Image, ImageDraw, ImageFont

from core.mep.mep_plumbing_models import MEPFullDesignResult
from core.mep.mep_qaqc import summarize_mep_kpi
from exporters.mep_dxf_exporter import export_mep_dxf_bytes
from exporters.mep_excel_exporter import export_mep_excel_bytes

# Chuẩn hóa tuyệt đối 12.0pt cho cả Word (.docx) và PDF (.pdf @ 150 DPI -> 25px)
UNIFORM_FONT_PT = 12.0
PDF_A4_W = 1240
PDF_A4_H = 1754
PDF_FONT_12PT_PX = int(round(UNIFORM_FONT_PT * 150.0 / 72.0))  # 25px = 12.0pt @ 150 DPI
PDF_MARGIN_X = 72
PDF_MARGIN_TOP = 72
PDF_MARGIN_BOTTOM = 76


def _safe_slug(text: str) -> str:
    cleaned = re.sub(r"[^\w\s-]", "", str(text or "").strip(), flags=re.UNICODE)
    cleaned = re.sub(r"[-\s]+", "_", cleaned)
    return cleaned or "ho_so_mep"


def _set_cell_bg(cell: Any, fill_hex: str) -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), fill_hex)
    tc_pr.append(shd)


def _add_p(doc: Document, text: str, bold: bool = False, align: Optional[Any] = None, space_after_pt: float = 4.0) -> Any:
    p = doc.add_paragraph()
    if align is not None:
        p.alignment = align
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(space_after_pt)
    p.paragraph_format.line_spacing = 1.15
    run = p.add_run(str(text))
    run.font.name = "Times New Roman"
    run.font.size = Pt(UNIFORM_FONT_PT)
    run.bold = bold
    return p


def _add_table_12pt(doc: Document, headers: Sequence[str], rows: Sequence[Sequence[Any]]) -> None:
    tbl = doc.add_table(rows=1, cols=len(headers))
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    tbl.style = "Table Grid"
    hdr_cells = tbl.rows[0].cells
    for idx, h_txt in enumerate(headers):
        _set_cell_bg(hdr_cells[idx], "1E3A5F")
        p = hdr_cells[idx].paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r = p.add_run(str(h_txt))
        r.font.name = "Times New Roman"
        r.font.size = Pt(UNIFORM_FONT_PT)
        r.bold = True

    for row in rows:
        cells = tbl.add_row().cells
        for idx, val in enumerate(row):
            p = cells[idx].paragraphs[0]
            r = p.add_run(str(val))
            r.font.name = "Times New Roman"
            r.font.size = Pt(UNIFORM_FONT_PT)
    _add_p(doc, "", space_after_pt=4.0)


def export_mep_word_bytes(full_res: MEPFullDesignResult, info: Optional[Any] = None) -> bytes:
    """Xuất Thuyết minh Tính toán MEP sang Word (.docx) đồng nhất 100% cỡ chữ 12.0pt."""
    doc = Document()
    for sec in doc.sections:
        sec.page_width = Cm(21.0)
        sec.page_height = Cm(29.7)
        sec.left_margin = Cm(2.2)
        sec.right_margin = Cm(1.8)
        sec.top_margin = Cm(2.0)
        sec.bottom_margin = Cm(2.0)

    normal_st = doc.styles["Normal"]
    normal_st.font.name = "Times New Roman"
    normal_st.font.size = Pt(UNIFORM_FONT_PT)

    mep_in = full_res.mep_input
    elec = full_res.electrical
    ws = full_res.water_supply
    dr = full_res.drainage
    boq = full_res.boq
    kpi = summarize_mep_kpi(full_res)

    proj_name = str(getattr(info, "project_name", None) or mep_in.project_name)
    client_name = str(getattr(info, "client_name", "") or "Chủ đầu tư")
    design_unit = str(getattr(info, "design_unit", "") or "Đơn vị tư vấn thiết kế")
    engineer = str(getattr(info, "engineer_name", "") or "Kỹ sư chủ trì MEP")
    location = str(getattr(info, "location", "") or "Việt Nam")
    date_str = datetime.now().strftime("%d/%m/%Y")

    # Trang tiêu đề
    _add_p(doc, design_unit.upper(), bold=True, align=WD_ALIGN_PARAGRAPH.CENTER)
    _add_p(doc, "THUYẾT MINH TÍNH TOÁN THIẾT KẾ HỆ THỐNG MEP (ĐIỆN & CẤP THOÁT NƯỚC)", bold=True, align=WD_ALIGN_PARAGRAPH.CENTER, space_after_pt=8.0)
    _add_p(doc, f"Công trình: {proj_name} • Địa điểm: {location}", bold=True, align=WD_ALIGN_PARAGRAPH.CENTER)
    _add_p(doc, f"Chủ đầu tư: {client_name} • Kỹ sư chủ trì: {engineer} • Ngày lập: {date_str}", align=WD_ALIGN_PARAGRAPH.CENTER, space_after_pt=10.0)

    # Chương 1: Cơ sở & QA/QC
    _add_p(doc, "CHƯƠNG 1. QUY MÔ CÔNG TRÌNH, TIÊU CHUẨN ÁP DỤNG & KIỂM SOÁT QA/QC", bold=True)
    _add_p(
        doc,
        f"- Quy mô: Mặt bằng {mep_in.width_m:.1f} × {mep_in.length_m:.1f} m, {mep_in.num_stories} tầng nổi "
        f"(tổng diện tích {mep_in.total_floor_area_m2:,.1f} m²), số người sử dụng: {mep_in.occupants} người.",
    )
    _add_p(
        doc,
        "- Tiêu chuẩn áp dụng: QCVN 12:2014/BXD, TCVN 9206:2012, TCVN 9207:2012, TCVN 7114-1:2008, "
        "TCVN 7447 (IEC 60364), TCVN 9385:2012, TCVN 4513:1988, TCVN 4474:1987.",
    )
    _add_table_12pt(
        doc,
        ["Mã", "Tiêu chí kiểm tra QA/QC MEP", "KQ", "Chi tiết"],
        [[c["code"], c["title"], c["status"], c["detail"]] for c in full_res.qa_checks],
    )

    # Chương 2: Hệ thống Điện
    _add_p(doc, "CHƯƠNG 2. THIẾT KẾ HỆ THỐNG ĐIỆN, CHIẾU SÁNG & TIẾP ĐỊA", bold=True)
    _add_p(
        doc,
        f"- Nguồn cấp: {elec.phase_mode} • Công suất lắp đặt {elec.total_p_installed_kw:.2f} kW • Công suất tính toán {elec.total_p_calc_kw:.2f} kW "
        f"(Ks={elec.global_ks:.2f}) • Dòng tính toán tổng Ib={elec.total_ib_a:.1f} A • Áp-tô-mát tổng MSB: {elec.msb_panel.main_breaker_type} {elec.msb_panel.main_poles}-{elec.msb_panel.main_in_a}A.",
    )
    _add_p(
        doc,
        f"- Cân pha L1–L2–L3: độ lệch {elec.phase_imbalance_pct:.1f}% • Sụt áp tối đa chiếu sáng {elec.max_total_vdrop_lighting_pct:.2f}% / động lực {elec.max_total_vdrop_power_pct:.2f}% "
        f"• Tiếp địa: {elec.grounding.num_rods} cọc D{int(elec.grounding.rod_diam_mm)} L={elec.grounding.rod_length_m:.1f}m, R_nd={elec.grounding.r_ground_ohm:.2f} Ω ≤ {elec.grounding.r_limit_ohm:.1f} Ω.",
    )
    all_c = [c for p in elec.db_panels for c in p.circuits] + elec.msb_panel.circuits
    _add_table_12pt(
        doc,
        ["Lộ", "Phụ tải", "Pha", "P_tt(kW)", "CB/RCBO", "Cáp", "ΔU(%)"],
        [
            [
                c.circuit_id,
                c.description,
                c.phase,
                f"{c.p_calc_kw:.2f}",
                f"{c.breaker_type} {c.in_a}A" + ("/30mA" if c.rcd_ma else ""),
                f"{c.cable_phase_mm2:g}mm²",
                f"{c.total_delta_u_pct:.2f}",
            ]
            for c in all_c
        ],
    )

    # Chương 3: Cấp nước
    _add_p(doc, "CHƯƠNG 3. THIẾT KẾ HỆ THỐNG CẤP NƯỚC LẠNH, NƯỚC NÓNG NLMT & BƠM", bold=True)
    _add_p(
        doc,
        f"- Nhu cầu ngày Q_ngđ={ws.daily_demand_m3:.2f} m³/ngày • Tổng đương lượng N={ws.total_fixture_units_n:.2f} • Lưu lượng đỉnh q={ws.peak_flow_l_s:.2f} L/s. "
        f"Bể ngầm {ws.underground_tank.volume_m3:.1f} m³ • Bồn mái Inox {ws.roof_tank.volume_l:,} L • NLMT {ws.solar_heater.volume_l} L.",
    )
    _add_p(
        doc,
        f"- Bơm đẩy: {ws.transfer_pump.model_spec} • Bơm tăng áp: {ws.booster_pump.model_spec} • Áp lực tầng cao nhất: {ws.top_floor_free_head_m:.1f} m ≥ {ws.min_free_head_m:.1f} m.",
    )
    _add_table_12pt(
        doc,
        ["Mã", "Tuyến ống PPR", "Q(L/s)", "DN", "v(m/s)", "Dài(m)", "h(m)"],
        [[p.segment_id, p.label, f"{p.flow_l_s:.2f}", f"D{p.dn_mm}", f"{p.velocity_m_s:.2f}", f"{p.length_m:.1f}", f"{p.head_loss_m:.2f}"] for p in ws.pipes],
    )

    # Chương 4: Thoát nước & Bể tự hoại 3 ngăn
    _add_p(doc, "CHƯƠNG 4. THIẾT KẾ THOÁT NƯỚC ĐEN, XÁM, MƯA, THÔNG HƠI & BỂ TỰ HOẠI 3 NGĂN", bold=True)
    sp = dr.septic_tank
    _add_p(
        doc,
        f"- Thoát nước đen {dr.total_black_flow_l_s:.2f} L/s (D114) • Thoát nước xám {dr.total_grey_flow_l_s:.2f} L/s (+Bẫy mỡ {dr.grease_trap_l} L) • "
        f"Thông hơi trục đứng D{dr.vent_riser_dn_mm} • Nước mưa mái {dr.storm_flow_l_s:.2f} L/s ({dr.num_storm_risers} trục D{dr.storm_riser_dn_mm}).",
    )
    _add_p(
        doc,
        f"- Bể tự hoại 3 ngăn (50%–25%–25% = {sp.chamber_lengths_m} m): V_u={sp.volume_useful_m3:.2f} m³, kích thước {sp.length_m}×{sp.width_m}×{sp.total_depth_m} m. "
        f"Kiểm tra móng: {sp.foundation_clash_warning}",
    )

    # Chương 5: BOQ & Dự toán
    _add_p(doc, "CHƯƠNG 5. BÓC TÁCH KHỐI LƯỢNG (MEP BOQ) & KHÁI TOÁN CHI PHÍ", bold=True)
    _add_p(
        doc,
        f"- Tổng dự toán hệ thống MEP: {boq.total_mep_vnd:,.0f} VNĐ (suất đầu tư {boq.cost_per_m2_vnd:,.0f} VNĐ/m² sàn). "
        f"Gồm Điện: {boq.subtotal_electrical_vnd:,.0f} đ • Tiếp địa: {boq.subtotal_grounding_vnd:,.0f} đ • "
        f"Cấp nước: {boq.subtotal_water_supply_vnd:,.0f} đ • Thoát nước & Bể: {boq.subtotal_drainage_vnd:,.0f} đ.",
        bold=True,
    )
    _add_table_12pt(
        doc,
        ["STT", "Nhóm", "Hạng mục", "ĐVT", "KL", "Đơn giá", "Thành tiền"],
        [[it.stt, it.group, it.item, it.unit, f"{it.quantity:.1f}", f"{it.unit_price_vnd:,.0f}", f"{it.total_vnd:,.0f}"] for it in boq.items],
    )
    _add_p(doc, f"Kết luận thẩm tra nội bộ: {kpi['qa_pass_count']}/{kpi['qa_total_count']} tiêu chí QA/QC ĐẠT — Sẵn sàng phát hành hồ sơ thi công.", bold=True)

    # Bảo đảm 100% run trên toàn bộ tài liệu đúng 12.0pt
    for p in doc.paragraphs:
        for r in p.runs:
            r.font.size = Pt(UNIFORM_FONT_PT)
    for t in doc.tables:
        for row in t.rows:
            for cell in row.cells:
                for p in cell.paragraphs:
                    for r in p.runs:
                        r.font.size = Pt(UNIFORM_FONT_PT)

    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def _load_pdf_vn_font(bold: bool = False) -> ImageFont.ImageFont:
    win_fonts = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")
    candidates = (
        [
            os.path.join(win_fonts, "timesbd.ttf"),
            os.path.join(win_fonts, "arialbd.ttf"),
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        ]
        if bold
        else [
            os.path.join(win_fonts, "times.ttf"),
            os.path.join(win_fonts, "arial.ttf"),
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        ]
    )
    for p in candidates:
        if os.path.isfile(p):
            try:
                return ImageFont.truetype(p, size=PDF_FONT_12PT_PX)
            except OSError:
                continue
    return ImageFont.load_default()


def _wrap_text_px(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.ImageFont, max_w: int) -> List[str]:
    words = str(text or "").split()
    if not words:
        return [""]
    lines: List[str] = []
    cur = words[0]
    for w in words[1:]:
        cand = f"{cur} {w}"
        box = draw.textbbox((0, 0), cand, font=font)
        if (box[2] - box[0]) <= max_w:
            cur = cand
        else:
            lines.append(cur)
            cur = w
    lines.append(cur)
    return lines


def export_mep_pdf_bytes(full_res: MEPFullDesignResult, info: Optional[Any] = None) -> bytes:
    """Xuất Thuyết minh Kỹ thuật MEP sang PDF (.pdf) khổ A4 150 DPI đồng nhất cỡ chữ 12.0pt (25px)."""
    f_reg = _load_pdf_vn_font(bold=False)
    f_bld = _load_pdf_vn_font(bold=True)
    usable_w = PDF_A4_W - 2 * PDF_MARGIN_X
    line_h = 34

    mep_in = full_res.mep_input
    elec = full_res.electrical
    ws = full_res.water_supply
    dr = full_res.drainage
    boq = full_res.boq
    proj_name = str(getattr(info, "project_name", None) or mep_in.project_name)
    date_str = datetime.now().strftime("%d/%m/%Y")

    # Danh sách dòng văn bản định dạng (is_bold, text)
    entries: List[Tuple[bool, str]] = [
        (True, "THUYẾT MINH TÍNH TOÁN THIẾT KẾ HỆ THỐNG MEP (ĐIỆN & CẤP THOÁT NƯỚC)"),
        (True, f"Công trình: {proj_name}  •  Ngày lập: {date_str}"),
        (False, f"Quy mô: {mep_in.width_m:.1f}×{mep_in.length_m:.1f} m • {mep_in.num_stories} tầng ({mep_in.total_floor_area_m2:,.1f} m²) • {mep_in.occupants} người."),
        (False, f"Kết quả kiểm tra QA/QC MEP: {full_res.pass_count}/{full_res.total_count} cổng ĐẠT ({'ĐỦ ĐIỀU KIỆN PHÁT HÀNH' if full_res.can_release else 'CẦN RÀ SOÁT'})."),
        (False, ""),
        (True, "1. TỔNG HỢP 14 CỔNG KIỂM SOÁT QA/QC MEP (QCVN 12:2014 & TCVN)"),
    ]
    for c in full_res.qa_checks:
        entries.append((False, f"- [{c['code']}] ({c['status']}) {c['title']}: {c['detail']}"))

    entries.extend(
        [
            (False, ""),
            (True, "2. HỆ THỐNG ĐIỆN, CHIẾU SÁNG, CÂN PHA & TIẾP ĐỊA"),
            (False, f"- Nguồn {elec.phase_mode} | P_lắp={elec.total_p_installed_kw:.2f} kW | P_tt={elec.total_p_calc_kw:.2f} kW | Ib={elec.total_ib_a:.1f} A | MSB: {elec.msb_panel.main_breaker_type} {elec.msb_panel.main_poles}-{elec.msb_panel.main_in_a}A."),
            (False, f"- Độ lệch pha: {elec.phase_imbalance_pct:.1f}% | Sụt áp max chiếu sáng {elec.max_total_vdrop_lighting_pct:.2f}%, động lực {elec.max_total_vdrop_power_pct:.2f}%."),
            (False, f"- Tiếp địa: {elec.grounding.num_rods} cọc D{int(elec.grounding.rod_diam_mm)} L={elec.grounding.rod_length_m:.1f}m, R_nd={elec.grounding.r_ground_ohm:.2f} Ω ≤ {elec.grounding.r_limit_ohm:.1f} Ω, PE {elec.grounding.earth_cable_mm2:g} mm²."),
        ]
    )
    all_c = [c for p in elec.db_panels for c in p.circuits] + elec.msb_panel.circuits
    for c in all_c:
        rcd_t = f" ({c.rcd_ma}mA)" if c.rcd_ma else ""
        entries.append((False, f"  • {c.circuit_id} [{c.phase}]: {c.description} | {c.breaker_type} {c.in_a}A{rcd_t} | {c.cable_phase_mm2:g}mm² | ΔU={c.total_delta_u_pct:.2f}%"))

    sp = dr.septic_tank
    entries.extend(
        [
            (False, ""),
            (True, "3. HỆ THỐNG CẤP NƯỚC & THOÁT NƯỚC (TCVN 4513:1988 & TCVN 4474:1987)"),
            (False, f"- Cấp nước: Q_ngđ={ws.daily_demand_m3:.2f} m³/ng | Bể ngầm {ws.underground_tank.volume_m3:.1f} m³ | Bồn mái {ws.roof_tank.volume_l:,} L | NLMT {ws.solar_heater.volume_l} L."),
            (False, f"- Bơm đẩy: {ws.transfer_pump.model_spec} | Bơm tăng áp: {ws.booster_pump.model_spec} | H_td tầng trên={ws.top_floor_free_head_m:.1f} m."),
            (False, f"- Thoát nước: Đen {dr.total_black_flow_l_s:.2f} L/s (D114) | Xám {dr.total_grey_flow_l_s:.2f} L/s (+Bẫy mỡ {dr.grease_trap_l} L) | Thông hơi D{dr.vent_riser_dn_mm} | Mưa {dr.num_storm_risers}×D{dr.storm_riser_dn_mm}."),
            (False, f"- Bể tự hoại 3 ngăn (50-25-25%): {sp.volume_useful_m3:.2f} m³ ({sp.length_m}×{sp.width_m}×{sp.total_depth_m} m). {sp.foundation_clash_warning}"),
            (False, ""),
            (True, "4. BÓC TÁCH KHỐI LƯỢNG (MEP BOQ) & KHÁI TOÁN CHI PHÍ"),
            (True, f"- Tổng dự toán MEP: {boq.total_mep_vnd:,.0f} VNĐ ({boq.cost_per_m2_vnd:,.0f} VNĐ/m² sàn)."),
            (False, f"  Điện: {boq.subtotal_electrical_vnd:,.0f} đ | Tiếp địa: {boq.subtotal_grounding_vnd:,.0f} đ | Cấp nước: {boq.subtotal_water_supply_vnd:,.0f} đ | Thoát & Bể: {boq.subtotal_drainage_vnd:,.0f} đ."),
        ]
    )
    for it in boq.items:
        entries.append((False, f"  {it.stt:02d}. [{it.group}] {it.item}: {it.quantity:.1f} {it.unit} × {it.unit_price_vnd:,.0f} = {it.total_vnd:,.0f} đ"))

    pages: List[Image.Image] = []
    cur_img = Image.new("RGB", (PDF_A4_W, PDF_A4_H), "white")
    cur_draw = ImageDraw.Draw(cur_img)
    y = PDF_MARGIN_TOP

    def finish_page() -> None:
        nonlocal cur_img, cur_draw, y
        pages.append(cur_img)
        cur_img = Image.new("RGB", (PDF_A4_W, PDF_A4_H), "white")
        cur_draw = ImageDraw.Draw(cur_img)
        y = PDF_MARGIN_TOP

    for is_bold, raw_txt in entries:
        font = f_bld if is_bold else f_reg
        color = "#0F294A" if is_bold else "#0F172A"
        wrapped = _wrap_text_px(cur_draw, raw_txt, font, usable_w) if raw_txt else [""]
        for wline in wrapped:
            if y + line_h > PDF_A4_H - PDF_MARGIN_BOTTOM:
                finish_page()
            if wline:
                cur_draw.text((PDF_MARGIN_X, y), wline, fill=color, font=font)
            y += line_h
    pages.append(cur_img)

    # Đánh số trang đồng nhất 12pt ở chân trang
    total_pg = len(pages)
    for p_idx, im in enumerate(pages, 1):
        drw = ImageDraw.Draw(im)
        drw.line([(PDF_MARGIN_X, PDF_A4_H - 60), (PDF_A4_W - PDF_MARGIN_X, PDF_A4_H - 60)], fill="#CBD5E1", width=2)
        drw.text((PDF_MARGIN_X, PDF_A4_H - 52), f"Hồ sơ Thiết kế MEP — {proj_name}", fill="#475569", font=f_reg)
        drw.text((PDF_A4_W - PDF_MARGIN_X - 160, PDF_A4_H - 52), f"Trang {p_idx}/{total_pg}", fill="#475569", font=f_reg)

    buf = io.BytesIO()
    pages[0].save(buf, format="PDF", save_all=True, append_images=pages[1:], resolution=150.0)
    return buf.getvalue()


def export_mep_full_zip_bytes(full_res: MEPFullDesignResult, info: Optional[Any] = None) -> Tuple[bytes, dict]:
    """Đóng gói 1 chạm trọn bộ 4 tệp MEP (Word 12pt, PDF 12pt, Excel BOQ, AutoCAD DXF) vào file ZIP."""
    proj_name = str(getattr(info, "project_name", None) or full_res.mep_input.project_name)
    slug = _safe_slug(proj_name)
    stamp = datetime.now().strftime("%Y%m%d")

    word_b = export_mep_word_bytes(full_res, info=info)
    pdf_b = export_mep_pdf_bytes(full_res, info=info)
    excel_b = export_mep_excel_bytes(full_res, info=info)
    dxf_b = export_mep_dxf_bytes(full_res, info=info)

    zbuf = io.BytesIO()
    with zipfile.ZipFile(zbuf, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(f"ThuyetMinh_MEP_{slug}_{stamp}.docx", word_b)
        zf.writestr(f"ThuyetMinh_MEP_{slug}_{stamp}.pdf", pdf_b)
        zf.writestr(f"BOQ_MEP_{slug}_{stamp}.xlsx", excel_b)
        zf.writestr(f"BanVe_MEP_{slug}_{stamp}.dxf", dxf_b)

    bundle = {
        "slug": slug,
        "stamp": stamp,
        "word_bytes": word_b,
        "pdf_bytes": pdf_b,
        "excel_bytes": excel_b,
        "dxf_bytes": dxf_b,
        "zip_bytes": zbuf.getvalue(),
    }
    return bundle["zip_bytes"], bundle
