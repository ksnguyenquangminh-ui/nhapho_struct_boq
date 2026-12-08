"""Xuất Bảng tính & Bóc tách Khối lượng Dự toán MEP ra Excel (.xlsx) 4 trang tính chuẩn."""

from __future__ import annotations

import io
from typing import Any, Optional

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from core.mep.mep_plumbing_models import MEPFullDesignResult
from core.mep.mep_qaqc import summarize_mep_kpi

_HDR_FILL = PatternFill("solid", fgColor="1E3A5F")
_SUB_FILL = PatternFill("solid", fgColor="E2E8F0")
_TOT_FILL = PatternFill("solid", fgColor="DCFCE7")
_HDR_FONT = Font(name="Times New Roman", size=11, bold=True, color="FFFFFF")
_BOLD_FONT = Font(name="Times New Roman", size=11, bold=True, color="0F172A")
_REG_FONT = Font(name="Times New Roman", size=11, color="0F172A")
_THIN = Side(border_style="thin", color="CBD5E1")
_BORDER = Border(left=_THIN, right=_THIN, top=_THIN, bottom=_THIN)


def _style_header(ws: Any, row_idx: int, ncols: int) -> None:
    for c in range(1, ncols + 1):
        cell = ws.cell(row=row_idx, column=c)
        cell.fill = _HDR_FILL
        cell.font = _HDR_FONT
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = _BORDER


def _autofit(ws: Any) -> None:
    for col in ws.columns:
        max_len = 10
        col_letter = get_column_letter(col[0].column)
        for cell in col:
            val = str(cell.value or "")
            if val.startswith("="):
                continue
            max_len = max(max_len, min(52, len(val) + 3))
        ws.column_dimensions[col_letter].width = max_len


def export_mep_excel_bytes(full_res: MEPFullDesignResult, info: Optional[Any] = None) -> bytes:
    """Xuất trọn bộ 4 trang tính Excel MEP (KPI/QA, Điện, Cấp thoát nước, BOQ có công thức)."""
    wb = Workbook()
    kpi = summarize_mep_kpi(full_res)
    mep_in = full_res.mep_input
    proj_name = str(getattr(info, "project_name", None) or mep_in.project_name)

    # --- Sheet 1: Tổng hợp KPI & 14 cổng QA/QC ---
    ws1 = wb.active
    ws1.title = "1_TongHop_KPI_QA"
    ws1.append(["BÁO CÁO TỔNG HỢP THIẾT KẾ MEP (ĐIỆN & CẤP THOÁT NƯỚC)"])
    ws1["A1"].font = Font(name="Times New Roman", size=14, bold=True, color="0F294A")
    ws1.append(["Công trình", proj_name, "Quy mô", f"{mep_in.width_m}x{mep_in.length_m}m • {mep_in.num_stories} tầng ({mep_in.total_floor_area_m2} m²)"])
    ws1.append(["Nguồn điện & MSB", f"{kpi['phase_mode']} • {kpi['msb_in_a']}A (P_tt={kpi['p_calc_kw']} kW)", "Tiếp địa R_nd", f"{kpi['r_ground_ohm']} Ohm"])
    ws1.append(["Cấp nước ngày", f"{kpi['daily_water_m3']} m³/ng • Bồn mái {kpi['roof_tank_l']} L", "Bể tự hoại 3 ngăn", f"{kpi['septic_tank_m3']} m³"])
    ws1.append(["Tổng dự toán MEP", kpi["total_mep_vnd"], "Suất đầu tư (VNĐ/m²)", kpi["cost_per_m2_vnd"]])
    ws1["B5"].number_format = "#,##0"
    ws1["D5"].number_format = "#,##0"
    ws1.append([])

    ws1.append(["Mã cổng", "Tiêu chí kiểm soát QA/QC MEP", "Kết quả", "Chi tiết kiểm tra"])
    _style_header(ws1, 7, 4)
    for chk in full_res.qa_checks:
        ws1.append([chk["code"], chk["title"], chk["status"], chk["detail"]])
        for c in range(1, 5):
            cell = ws1.cell(row=ws1.max_row, column=c)
            cell.font = _REG_FONT
            cell.border = _BORDER
    _autofit(ws1)

    # --- Sheet 2: Hệ thống Điện (Chiếu sáng + Lộ dây) ---
    ws2 = wb.create_sheet("2_Dien_ChieuSang_LoDay")
    ws2.append(["Tầng", "Phòng", "Diện tích (m²)", "E_tc (lx)", "E_tt (lx)", "Loại đèn", "Số bộ", "Công suất (W)", "Đạt"])
    _style_header(ws2, 1, 9)
    for r in full_res.electrical.lighting_results:
        ws2.append([r.story_name, r.label, r.area_m2, r.target_lux, r.achieved_lux, r.luminaire_name, r.num_fixtures, r.total_power_w, "ĐẠT" if r.compliant else "LỖI"])
        for c in range(1, 10):
            ws2.cell(row=ws2.max_row, column=c).border = _BORDER
            ws2.cell(row=ws2.max_row, column=c).font = _REG_FONT

    ws2.append([])
    hdr_c_row = ws2.max_row + 1
    ws2.append(["Tủ", "Mã lộ", "Mô tả", "Pha", "P_tt (kW)", "Ib (A)", "CB/RCBO", "Cáp đồng", "Ống PVC", "ΔU tổng (%)", "Đạt"])
    _style_header(ws2, hdr_c_row, 11)
    all_c = [c for p in full_res.electrical.db_panels for c in p.circuits] + full_res.electrical.msb_panel.circuits
    for c in all_c:
        cb_txt = f"{c.breaker_type} {c.poles} {c.in_a}A" + (f" ({c.rcd_ma}mA)" if c.rcd_ma else "")
        ws2.append([c.panel_id, c.circuit_id, c.description, c.phase, c.p_calc_kw, c.ib_a, cb_txt, c.cable_spec, f"D{c.conduit_mm}", c.total_delta_u_pct, "ĐẠT" if c.overall_ok else "LỖI"])
        for col_i in range(1, 12):
            ws2.cell(row=ws2.max_row, column=col_i).border = _BORDER
            ws2.cell(row=ws2.max_row, column=col_i).font = _REG_FONT
    _autofit(ws2)

    # --- Sheet 3: Cấp thoát nước & Bể tự hoại ---
    ws3 = wb.create_sheet("3_Cap_Thoat_Nuoc")
    ws3.append(["Mã tuyến", "Hệ thống", "Mô tả tuyến ống", "Q (L/s)", "DN (mm)", "Vận tốc v (m/s)", "Dài (m)", "Tổn thất / Độ đầy", "Trạng thái"])
    _style_header(ws3, 1, 9)
    for wp in full_res.water_supply.pipes:
        ws3.append([wp.segment_id, f"Cấp {wp.system} ({wp.ppr_pn})", wp.label, wp.flow_l_s, wp.dn_mm, wp.velocity_m_s, wp.length_m, f"h={wp.head_loss_m}m", "ĐẠT" if wp.velocity_ok else "LỖI"])
        for col_i in range(1, 10):
            ws3.cell(row=ws3.max_row, column=col_i).border = _BORDER
            ws3.cell(row=ws3.max_row, column=col_i).font = _REG_FONT
    for dp in full_res.drainage.pipes:
        ws3.append([dp.pipe_id, f"Thoát {dp.system}", dp.label, dp.flow_l_s, dp.dn_mm, dp.velocity_m_s, dp.length_m, f"h/D={dp.fill_ratio_hd}", "ĐẠT" if dp.overall_ok else "LỖI"])
        for col_i in range(1, 10):
            ws3.cell(row=ws3.max_row, column=col_i).border = _BORDER
            ws3.cell(row=ws3.max_row, column=col_i).font = _REG_FONT
    _autofit(ws3)

    # --- Sheet 4: BOQ & Dự toán chi tiết (có công thức) ---
    ws4 = wb.create_sheet("4_BOQ_DuToan_MEP")
    ws4.append(["STT", "Nhóm hạng mục", "Tên vật tư / Công việc", "Quy cách kỹ thuật", "ĐVT", "Khối lượng", "Đơn giá (VNĐ)", "Thành tiền (VNĐ)", "Ghi chú"])
    _style_header(ws4, 1, 9)
    start_row = 2
    for it in full_res.boq.items:
        r_idx = ws4.max_row + 1
        ws4.append([it.stt, it.group, it.item, it.spec, it.unit, it.quantity, it.unit_price_vnd, f"=ROUND(F{r_idx}*G{r_idx},0)", it.note])
        for col_i in range(1, 10):
            cell = ws4.cell(row=r_idx, column=col_i)
            cell.border = _BORDER
            cell.font = _REG_FONT
        ws4.cell(row=r_idx, column=6).number_format = "#,##0.00"
        ws4.cell(row=r_idx, column=7).number_format = "#,##0"
        ws4.cell(row=r_idx, column=8).number_format = "#,##0"

    end_row = ws4.max_row
    tot_row = end_row + 1
    ws4.append(["", "TỔNG CỘNG", "TỔNG DỰ TOÁN HỆ THỐNG MEP (ĐIỆN & CẤP THOÁT NƯỚC)", "", "", "", "", f"=SUM(H{start_row}:H{end_row})", f"Suất đầu tư: {full_res.boq.cost_per_m2_vnd:,.0f} VNĐ/m²"])
    for col_i in range(1, 10):
        cell = ws4.cell(row=tot_row, column=col_i)
        cell.fill = _TOT_FILL
        cell.font = _BOLD_FONT
        cell.border = _BORDER
    ws4.cell(row=tot_row, column=8).number_format = "#,##0"
    _autofit(ws4)

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
