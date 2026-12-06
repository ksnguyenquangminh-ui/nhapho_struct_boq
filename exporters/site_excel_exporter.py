"""Xuất Sổ Quản Lý Công Trường & Dự Toán Công Thức Sống chuẩn G8 (.xlsx — 15 sheet)."""

from __future__ import annotations

import io
from typing import Any, List

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from core.site_analytics import build_site_comparison_analytics
from models.project_model import ProjectInfo
from models.site_management_model import SiteManagementData


def export_site_management_excel_bytes(info: ProjectInfo, boq_report: Any = None) -> bytes:
    """Xuất file Excel (.xlsx) 10 sheet tổng hợp Báo giá, Lịch sử giá theo ngày, Nhật ký, Chấm công, Vật tư, Thầu phụ, Nghiệm thu, Hợp đồng & Phân tích So sánh."""
    sm: SiteManagementData = info.site_management
    ana = build_site_comparison_analytics(info, boq_report=boq_report)
    summ = ana["summary"]
    pf = summ["profile"]
    qt = ana["quote_totals"]

    wb = Workbook()
    hdr_fill = PatternFill("solid", fgColor="1E3A5F")
    hdr_font = Font(name="Arial", size=10, bold=True, color="FFFFFF")
    body_font = Font(name="Arial", size=9.5)
    bold_font = Font(name="Arial", size=10, bold=True)
    thin = Side(style="thin", color="CBD5E1")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)

    def _style_sheet(ws, headers: List[str], rows: List[List[Any]]) -> None:
        ws.append(headers)
        for col_i in range(1, len(headers) + 1):
            c = ws.cell(row=1, column=col_i)
            c.fill = hdr_fill
            c.font = hdr_font
            c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
            c.border = border
        for r in rows:
            ws.append(r)
        for row_i in range(2, ws.max_row + 1):
            for col_i in range(1, len(headers) + 1):
                c = ws.cell(row=row_i, column=col_i)
                c.font = body_font
                c.border = border
                c.alignment = Alignment(vertical="center", wrap_text=True)
        for col_i in range(1, len(headers) + 1):
            w_max = max(len(str(ws.cell(row=r, column=col_i).value or "")) for r in range(1, ws.max_row + 1))
            ws.column_dimensions[get_column_letter(col_i)].width = min(46, max(12, w_max + 4))

    ws1 = wb.active
    ws1.title = "1_TongHop_DongTien"
    _style_sheet(
        ws1,
        ["Chỉ tiêu quản lý công trình", "Giá trị", "Đơn vị / Ghi chú"],
        [
            ["Tên công trình", pf["project_name"], pf["mode_label"]],
            ["Địa điểm & Quy mô", f"{pf['address']} ({pf['num_stories']} tầng, {pf['total_floor_area_m2']} m²)", pf["building_grade"]],
            ["Báo giá Phần Thô", qt["rough_total_vnd"], "VNĐ"],
            ["Báo giá Phần Hoàn Thiện", qt["finish_total_vnd"], "VNĐ"],
            ["Tổng Báo giá sau VAT/CK", qt["grand_total_vnd"], f"BQ {qt['unit_price_per_m2_vnd']:,.0f} đ/m²"],
            ["Tổng số ngày nhật ký đã ghi", summ["total_diary_days"], f"Tiến độ hiện tại: {summ['latest_progress_pct']:.0f}%"],
            ["Tổng ngày công nhân công", summ["total_man_days"], "công"],
            ["Tổng chi phí nhân công lũy kế", summ["total_labor_cost_vnd"], "VNĐ"],
            ["Tổng chi phí vật tư nhập lũy kế", summ["total_material_cost_vnd"], "VNĐ"],
            ["Tổng chi phí Thầu phụ & CP chung", summ["total_subcontract_cost_vnd"], "VNĐ"],
            ["Tổng chi công trường (VT + NC + TP)", summ["total_site_spend_vnd"], "VNĐ"],
            ["Công nợ NCC / Thầu phụ chưa trả", summ["unpaid_vendor_vnd"], "VNĐ"],
            ["Giá trị Hợp đồng gốc", summ["original_contract_vnd"], sm.contract.contract_no],
            ["Phụ lục phát sinh đã duyệt", summ["approved_addenda_vnd"], "VNĐ"],
            ["Giá trị Hợp đồng sau điều chỉnh", summ["revised_contract_vnd"], "VNĐ"],
            ["Tổng tiền đã thu của Chủ đầu tư", summ["total_paid_in_vnd"], "VNĐ"],
            ["Công nợ còn phải thu CĐT", summ["receivable_vnd"], "VNĐ"],
            ["Lãi / Lỗ gộp dự kiến (Doanh thu − Chi)", ana["kpi"]["gross_profit_vnd"], f"Biên LN gộp: {ana['kpi']['gross_margin_pct']:.1f}%"],
            ["Dòng tiền ròng hiện tại (Thu − Chi)", summ["net_cashflow_vnd"], "VNĐ"],
            ["Tiến độ Hồ sơ nghiệm thu", f"{summ['acceptance_passed']}/{summ['acceptance_total']} ĐẠT ({summ['acceptance_pct']:.1f}%)", "NĐ 06/2021/NĐ-CP"],
        ],
    )

    from core.quote_g8_engine import (
        G8_RESOURCE_CATALOG,
        build_g8_material_analysis,
        build_g8_material_summary,
        get_effective_g8_base_prices,
    )
    from core.quote_norms_engine import (
        compute_m2_quote_summary,
        generate_default_m2_area_items,
    )

    import re as _re
    from core.quote_company_library import eval_qty_formula as _eval_qty_formula

    def _excel_qty_val_or_formula(item: Any, row_idx: int) -> Any:
        raw_f = str(getattr(item, "qty_formula", "") or "").strip()
        if raw_f:
            val_ok, _ = _eval_qty_formula(raw_f)
            if val_ok is not None:
                norm_expr = (
                    raw_f.lstrip("=")
                    .replace("×", "*")
                    .replace("x", "*")
                    .replace("X", "*")
                    .replace("÷", "/")
                    .replace(":", "/")
                    .replace(",", ".")
                    .strip()
                )
                if norm_expr and _re.fullmatch(r"[0-9\.\+\-\*\/\(\)\s]+", norm_expr):
                    return f"=ROUND(({norm_expr})*S{row_idx},4)"
        return item.effective_qty

    # Sheet 2: Tiên lượng Công trình với công thức Excel sống chuẩn G8 (giữ nguyên A..T, thêm cột U: Diễn giải KL)
    q_list = list(sm.quote_items or [])
    ws2 = wb.create_sheet("2_BaoGia_Tho_HoanThien")
    ws2_rows = []
    for idx_q, q in enumerate(q_list, start=2):
        ws2_rows.append(
            [
                q.line_id,
                getattr(q, "floor_zone", "Toàn nhà") or "Toàn nhà",
                q.phase,
                q.norm_code,
                q.category,
                q.item_name,
                q.norm_summary or q.spec_note,
                q.unit,
                _excel_qty_val_or_formula(q, idx_q),
                q.material_unit_price_vnd,
                q.labor_unit_price_vnd,
                q.machine_unit_price_vnd,
                f"=J{idx_q}+K{idx_q}+L{idx_q}",
                f'=IF(R{idx_q}="Có",ROUND(I{idx_q}*J{idx_q},0),0)',
                f'=IF(R{idx_q}="Có",ROUND(I{idx_q}*K{idx_q},0),0)',
                f'=IF(R{idx_q}="Có",ROUND(I{idx_q}*L{idx_q},0),0)',
                f"=N{idx_q}+O{idx_q}+P{idx_q}",
                "Có" if getattr(q, "included", True) else "Bỏ chọn",
                q.multiplier,
                "Khoán tay" if getattr(q, "price_mode", "auto_g8") == "manual" else "G8 tự động",
                str(getattr(q, "qty_formula", "") or "").strip(),
            ]
        )
    last_q_row = max(2, len(q_list) + 1)
    tot_q_row = len(q_list) + 2
    if q_list:
        ws2_rows.append(
            [
                "TỔNG", "", "", "", "", "CỘNG CHI PHÍ TRỰC TIẾP (T = VL + NC + M)", "", "", "",
                "", "", "", "",
                f"=SUM(N2:N{last_q_row})",
                f"=SUM(O2:O{last_q_row})",
                f"=SUM(P2:P{last_q_row})",
                f"=SUM(Q2:Q{last_q_row})",
                "", "", "", "",
            ]
        )
    _style_sheet(
        ws2,
        [
            "Mã", "Tầng / Khu vực", "Giai đoạn", "Mã ĐM", "Nhóm", "Hạng mục báo giá", "Định mức / Quy cách",
            "ĐVT", "KL tính giá",
            "ĐG Vật tư (VNĐ)", "ĐG Nhân công (VNĐ)", "ĐG Máy (VNĐ)", "Tổng ĐG (VNĐ)",
            "TT Vật tư (VNĐ)", "TT Nhân công (VNĐ)", "TT Máy (VNĐ)", "Thành tiền (VNĐ)",
            "Tính giá", "Hệ số", "Kiểu giá", "Diễn giải KL",
        ],
        ws2_rows,
    )
    for r_i in range(2, ws2.max_row + 1):
        ws2.cell(r_i, 9).number_format = "#,##0.00"
        for c_i in range(10, 18):
            ws2.cell(r_i, c_i).number_format = "#,##0"

    # Sheet 2b: Báo giá theo m² xây dựng với công thức sống
    area_items_xl = list(getattr(sm, "quote_area_items", None) or []) or generate_default_m2_area_items(info, pf)
    m2_up_xl = max(0.0, float(getattr(sm, "quote_m2_unit_price_vnd", 6_500_000.0) or 0.0))
    m2_sum_xl = compute_m2_quote_summary(sm)
    ws2b = wb.create_sheet("2b_BaoGia_Theo_m2")
    ws2b_rows = [
        [
            a.area_id, a.part_name, a.length_m, a.width_m, a.base_area_m2, a.coeff_pct,
            f"=ROUND(E{r_i}*F{r_i}/100,2)", m2_up_xl, f"=ROUND(G{r_i}*H{r_i},0)", a.note,
        ]
        for r_i, a in enumerate(area_items_xl, start=2)
    ]
    last_m2_r = max(2, len(area_items_xl) + 1)
    ws2b_rows.append(
        [
            "TỔNG", f"Gói: {m2_sum_xl['package_tier']} (HSĐK ×{m2_sum_xl['condition_factor']:.2f})",
            0.0, 0.0, f"=SUM(E2:E{last_m2_r})", 0.0,
            f"=SUM(G2:G{last_m2_r})", m2_up_xl, f"=ROUND(SUM(I2:I{last_m2_r})*{m2_sum_xl['condition_factor']:.4f},0)",
            sm.quote_condition_label,
        ]
    )
    _style_sheet(
        ws2b,
        ["Mã", "Hạng mục diện tích", "Dài (m)", "Rộng (m)", "DT thực (m²)", "Hệ số (%)", "DT quy đổi (m²)", "Đơn giá m² (VNĐ)", "Thành tiền (VNĐ)", "Ghi chú"],
        ws2b_rows,
    )
    for r_i in range(2, ws2b.max_row + 1):
        ws2b.cell(r_i, 5).number_format = "#,##0.00"
        ws2b.cell(r_i, 7).number_format = "#,##0.00"
        ws2b.cell(r_i, 8).number_format = "#,##0"
        ws2b.cell(r_i, 9).number_format = "#,##0"

    # Sheet 2c: Tổng hợp Vật tư – Nhân công – Máy (THVT chuẩn G8, liên kết sống sang 2d_GiaGoc_G8)
    n_st_xl = int(pf.get("num_stories", 4) or 4)
    thvt_xl = build_g8_material_summary(sm, num_stories=n_st_xl)
    ws2c = wb.create_sheet("2c_DinhMuc_VatTu_Cong")
    ws2c_rows = [
        [
            r["Mã TN"],
            r["Nhóm"],
            r["Tên Vật tư / Nhân công / Máy"],
            r["ĐVT"],
            r["Tổng khối lượng"],
            f"=INDEX('2d_GiaGoc_G8'!$E$2:$E$200,MATCH(A{r_i},'2d_GiaGoc_G8'!$A$2:$A$200,0))",
            f"=ROUND(E{r_i}*F{r_i},0)",
        ]
        for r_i, r in enumerate(thvt_xl["rows"], start=2)
    ]
    if thvt_xl["rows"]:
        last_c_r = len(thvt_xl["rows"]) + 1
        ws2c_rows.append(["TỔNG", "", "TỔNG HỢP VẬT TƯ – NHÂN CÔNG – MÁY (THVT)", "", "", "", f"=SUM(G2:G{last_c_r})"])
    _style_sheet(
        ws2c,
        ["Mã TN", "Nhóm hao phí", "Tên vật tư / Nhân công / Máy", "ĐVT", "Tổng hao phí", "Giá gốc (VNĐ)", "Thành tiền (VNĐ)"],
        ws2c_rows,
    )
    for r_i in range(2, ws2c.max_row + 1):
        ws2c.cell(r_i, 5).number_format = "#,##0.00"
        ws2c.cell(r_i, 6).number_format = "#,##0"
        ws2c.cell(r_i, 7).number_format = "#,##0"

    # Sheet 2d: Bảng Giá gốc Vật tư – Nhân công – Máy chuẩn G8
    eff_bp_xl = get_effective_g8_base_prices(sm)
    ws2d = wb.create_sheet("2d_GiaGoc_G8")
    _style_sheet(
        ws2d,
        ["Mã TN", "Nhóm", "Tên Vật tư / Nhân công / Máy", "ĐVT", "Giá gốc (VNĐ)"],
        [
            [r["res_code"], r["res_type"], r["name"], r["unit"], int(round(eff_bp_xl.get(r["res_code"], r["default_price_vnd"])))]
            for r in G8_RESOURCE_CATALOG
        ],
    )
    for r_i in range(2, ws2d.max_row + 1):
        ws2d.cell(r_i, 5).number_format = "#,##0"

    # Sheet 2e: Phân tích Vật tư (Chiết tính từng công tác kiểu G8, công thức sống)
    ana_g8_xl = build_g8_material_analysis(sm, num_stories=n_st_xl)
    ws2e = wb.create_sheet("2e_PhanTich_VT_G8")
    _style_sheet(
        ws2e,
        ["Mã CV", "Tầng", "Mã ĐM", "Tên công tác", "KL công tác", "Mã TN", "Nhóm", "Tên Vật tư / NC / Máy", "ĐVT", "ĐM / 1 ĐVT", "Tổng hao phí", "Giá gốc (VNĐ)", "Thành tiền (VNĐ)"],
        [
            [
                r["Mã CV"], r["Tầng"], r["Mã ĐM"], r["Tên công tác"], r["KL công tác"],
                r["Mã tài nguyên"], r["Nhóm"], r["Tên Vật tư / Nhân công / Máy"], r["ĐVT"],
                r["Định mức / 1 ĐVT"],
                f"=ROUND(E{r_i}*J{r_i},3)",
                f"=INDEX('2d_GiaGoc_G8'!$E$2:$E$200,MATCH(F{r_i},'2d_GiaGoc_G8'!$A$2:$A$200,0))",
                f"=ROUND(K{r_i}*L{r_i},0)",
            ]
            for r_i, r in enumerate(ana_g8_xl, start=2)
        ],
    )
    for r_i in range(2, ws2e.max_row + 1):
        ws2e.cell(r_i, 12).number_format = "#,##0"
        ws2e.cell(r_i, 13).number_format = "#,##0"

    # Sheet 2f: Tổng hợp Kinh phí (THKP — Chế độ Nhà thầu dân dụng, 100% công thức sống liên kết từ Sheet 2)
    ws2f = wb.create_sheet("2f_THKP_NhaThau_G8")
    cf_xl = max(0.5, float(getattr(sm, "quote_condition_factor", 1.0) or 1.0))
    ov_xl = max(0.0, float(getattr(sm, "quote_overhead_pct", 0.0) or 0.0))
    ct_xl = max(0.0, float(getattr(sm, "quote_contingency_pct", 0.0) or 0.0))
    pr_xl = max(0.0, float(getattr(sm, "quote_profit_pct", 0.0) or 0.0))
    dc_xl = max(0.0, float(getattr(sm, "quote_discount_vnd", 0.0) or 0.0))
    vt_xl = max(0.0, float(getattr(sm, "quote_vat_pct", 0.0) or 0.0))
    vl_ref = f"='2_BaoGia_Tho_HoanThien'!N{tot_q_row}" if q_list else 0
    nc_ref = f"='2_BaoGia_Tho_HoanThien'!O{tot_q_row}" if q_list else 0
    mc_ref = f"='2_BaoGia_Tho_HoanThien'!P{tot_q_row}" if q_list else 0
    _style_sheet(
        ws2f,
        ["Ký hiệu", "Khoản mục chi phí (Chế độ Nhà thầu dân dụng)", "Tỷ lệ / Hệ số", "Giá trị (VNĐ)"],
        [
            ["VL", "Chi phí Vật liệu trực tiếp", "", vl_ref],
            ["NC", "Chi phí Nhân công trực tiếp", "", nc_ref],
            ["M", "Chi phí Máy thi công & Phụ trợ", "", mc_ref],
            ["T", "CỘNG CHI PHÍ TRỰC TIẾP (VL + NC + M)", "", "=SUM(D2:D4)"],
            ["ĐK", f"Điều chỉnh điều kiện thi công ({sm.quote_condition_label})", cf_xl, "=ROUND(D5*(C6-1),0)"],
            ["C", "Chi phí chung & Quản lý công trường (%)", ov_xl / 100.0, "=ROUND((D5+D6)*C7,0)"],
            ["DP", "Chi phí Dự phòng phát sinh (%)", ct_xl / 100.0, "=ROUND((D5+D6)*C8,0)"],
            ["LN", "Lợi nhuận nhà thầu dự kiến (%)", pr_xl / 100.0, "=ROUND((D5+D6+D7+D8)*C9,0)"],
            ["Gtt", "Cộng giá trị trước thuế & chiết khấu", "", "=D5+D6+D7+D8+D9"],
            ["CK", "Chiết khấu / Giảm giá cho Chủ đầu tư", "", -dc_xl],
            ["VAT", "Thuế Giá trị gia tăng (VAT %)", vt_xl / 100.0, "=ROUND(MAX(0,D10+D11)*C12,0)"],
            ["G", "TỔNG GIÁ TRỊ DỰ TOÁN / BÁO GIÁ (BOQ G8)", "", "=MAX(0,D10+D11)+D12"],
        ],
    )
    for r_i in range(2, ws2f.max_row + 1):
        ws2f.cell(r_i, 4).number_format = "#,##0"
    for r_pct in (7, 8, 9, 12):
        ws2f.cell(r_pct, 3).number_format = "0.0%"

    ws3 = wb.create_sheet("3_DanhMuc_LichSuGia")
    _style_sheet(
        ws3,
        ["Nhóm", "Tên đối tượng", "Ngày hiệu lực", "Đơn giá / Lương (VNĐ)", "Ghi chú"],
        [
            [r["Nhóm"], r["Tên đối tượng"], r["Ngày hiệu lực"], r["Đơn giá (VNĐ)"], r["Ghi chú"]]
            for r in ana["price_history_rows"]
        ],
    )

    ws4 = wb.create_sheet("4_NhatKy_ThiCong")
    _style_sheet(
        ws4,
        ["Ngày", "Vị trí / Tầng", "Thời tiết Sáng/Chiều", "Mưa dừng (h)", "Nội dung thi công", "Máy móc", "ATLĐ / VSMT", "Ý kiến TVGS/CĐT", "Tiến độ (%)"],
        [
            [e.date, e.story_zone, f"{e.weather_am} / {e.weather_pm}", e.rain_stop_hours, e.work_summary, e.equipment_used, e.safety_hse_note, f"{e.supervisor_comment} {e.client_comment}".strip(), e.progress_pct]
            for e in sorted(sm.diary_entries, key=lambda x: x.date)
        ],
    )

    ws5 = wb.create_sheet("5_ChamCong_NhanCong")
    labor_rows = []
    for e in sorted(sm.diary_entries, key=lambda x: x.date):
        for lb in e.labor_entries:
            labor_rows.append([e.date, lb.worker_name or "—", lb.team_name, lb.worker_role, lb.work_phase, lb.headcount, lb.day_factor, lb.man_days, lb.unit_wage_vnd, lb.total_cost_vnd, lb.work_zone or e.story_zone, lb.note])
    _style_sheet(
        ws5,
        ["Ngày", "Tên nhân công", "Tổ đội", "Bậc thợ", "Giai đoạn", "Số người", "Hệ số công", "Tổng công", "Đơn giá ngày (VNĐ)", "Thành tiền (VNĐ)", "Vị trí", "Ghi chú"],
        labor_rows,
    )

    ws6 = wb.create_sheet("6_VatTu_DoiChieuBOQ")
    mat_rows = []
    for e in sorted(sm.diary_entries, key=lambda x: x.date):
        for mt in e.material_entries:
            mat_rows.append([e.date, mt.work_phase, mt.material_group, mt.material_name, mt.spec_code, mt.unit, mt.quantity, mt.unit_price_vnd, mt.total_cost_vnd, mt.supplier, mt.delivery_note_no, mt.payment_status, "Có" if mt.has_co_cq else "Chưa", mt.qc_status])
    _style_sheet(
        ws6,
        ["Ngày", "Giai đoạn", "Nhóm vật tư", "Tên vật tư", "Quy cách", "ĐVT", "SL", "Đơn giá ngày (VNĐ)", "Thành tiền (VNĐ)", "Nhà cung cấp", "Số phiếu", "TT NCC", "CO/CQ", "QC"],
        mat_rows,
    )
    if summ["boq_compare_rows"]:
        ws6.append([])
        ws6.append(["ĐỐI CHIẾU VẬT TƯ THỰC NHẬP VS DỰ TOÁN / BOQ BƯỚC 5"])
        ws6.cell(row=ws6.max_row, column=1).font = bold_font
        ws6.append(["Hạng mục vật tư", "ĐVT", "Dự toán / BOQ", "Thực nhập lũy kế", "Còn lại", "Tỷ lệ (%)", "Cảnh báo"])
        for br in summ["boq_compare_rows"]:
            ws6.append([br["Hạng mục vật tư"], br["Đơn vị"], br["Dự toán / BOQ"], br["Thực nhập lũy kế"], br["Còn lại / Chênh lệch"], br["Tỷ lệ thực nhập (%)"], br["Cảnh báo"]])

    ws7 = wb.create_sheet("7_ThauPhu_ChiPhiChung")
    _style_sheet(
        ws7,
        ["Mã", "Ngày", "Giai đoạn", "Loại chi phí", "Nội dung", "Đơn vị", "Số tiền (VNĐ)", "Thanh toán"],
        [[s.entry_id, s.date, s.work_phase, s.expense_group, s.description, s.vendor_name, s.amount_vnd, s.payment_status] for s in (sm.subcontract_expenses or [])],
    )

    ws8 = wb.create_sheet("8_NghiemThu_MauTN")
    _style_sheet(
        ws8,
        ["Số BB", "Phân loại", "Giai đoạn", "Nội dung biên bản nghiệm thu", "Tiêu chuẩn", "Ngày KH", "Ngày NT", "Trạng thái", "Kết luận"],
        [[r.record_no, r.category, r.stage, r.title, r.standard_ref, r.planned_date, r.inspect_date, r.status, r.conclusion] for r in sm.acceptance_records],
    )

    ws9 = wb.create_sheet("9_HopDong_PhatSinh_TT")
    _style_sheet(
        ws9,
        ["Đợt", "Nội dung đợt thanh toán", "Mốc nghiệm thu", "% HĐ", "Giá trị đợt (VNĐ)", "Đã thanh toán (VNĐ)", "Ngày TT", "Trạng thái"],
        [[m.stage_no, m.milestone_name, m.linked_acceptance, m.pct_contract, m.amount_due_vnd, m.amount_paid_vnd, m.paid_date, m.status] for m in sm.payment_milestones],
    )

    ws10 = wb.create_sheet("10_PhanTich_SoSanh")
    _style_sheet(
        ws10,
        ["Hạng mục", "Giai đoạn", "ĐVT", "KL Báo giá", "KL Thực tế", "ĐG Báo giá", "ĐG BQ Thực tế", "Báo giá (VNĐ)", "Thực chi (VNĐ)", "Lệch Trượt giá", "Lệch Khối lượng", "Tổng Chênh lệch (Thực−BG)", "Chẩn đoán"],
        [
            [
                r["Hạng mục"],
                r["Giai đoạn"],
                r["ĐVT"],
                r["KL Báo giá"],
                r["KL Thực tế"],
                r["ĐG Báo giá (VNĐ)"],
                r["ĐG BQ Thực tế (VNĐ)"],
                r["Báo giá (VNĐ)"],
                r["Thực chi (VNĐ)"],
                r["Lệch do Trượt giá (VNĐ)"],
                r["Lệch do Khối lượng (VNĐ)"],
                r["Chênh lệch Tổng (Thực−BG)"],
                r["Chẩn đoán"],
            ]
            for r in ana["item_variance_rows"]
        ],
    )

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
