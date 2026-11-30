"""
Lõi hợp nhất khối lượng cốt thép BOQ <-> Bảng Số hiệu thép (BBS) & Cắt thép 11.7m,
tính Khái toán Chi phí phần thô (VNĐ) và xuất Excel Báo giá + So sánh Phương án.
"""

import io
from typing import Any, Dict, List, Optional

from config.rebar_catalog import REBAR_CATALOG
from core.boq import BOQSettings
from core.boq.boq_aggregator import BOQReport
from core.rebar_bbs_cutting import COILED_MAX_DIAMETER_MM, optimize_rebar_cutting
from core.rebar_bbs_generator import generate_project_bbs_items
from models.project_model import ProjectInfo
from models.result_model import ProjectResults

_CONC_PRICE_MAP: Dict[str, int] = {
    "B15": 1_350_000,
    "B20": 1_450_000,
    "B25": 1_550_000,
    "B30": 1_680_000,
    "B35": 1_820_000,
    "B40": 1_960_000,
}

_PILE_PRICE_MAP: Dict[int, int] = {
    200: 320_000,
    250: 380_000,
    300: 480_000,
}


def sync_boq_report_with_bbs(
    info: ProjectInfo,
    results: ProjectResults,
    report: BOQReport,
    settings: Optional[BOQSettings] = None,
) -> Dict[str, Any]:
    """
    Đồng bộ 100% bảng đặt hàng cốt thép theo đường kính, KPI tổng cốt thép trong BOQReport
    và results.boq_summary theo đúng Bảng Số hiệu thép (BBS) + Tối ưu cắt thép cây 11.7m.
    """
    cfg = settings or BOQSettings()
    bbs_items = generate_project_bbs_items(
        info,
        results,
        tie_beam_b_mm=int(cfg.tie_beam_b_mm),
        tie_beam_h_mm=int(cfg.tie_beam_h_mm),
        tie_beam_d_mm=int(cfg.tie_beam_rebar_diam_mm),
    )
    if not bbs_items:
        return {
            "synced": False,
            "reason": "Chưa có dữ liệu thiết kế cốt thép Bước 4 để sinh BBS.",
        }

    cut_res = optimize_rebar_cutting(bbs_items)
    tots = cut_res["totals"]
    old_gross_kg = float(report.kpi.get("total_rebar_gross_kg", 0.0) or 0.0)
    new_net_kg = float(tots["design_kg"])
    new_gross_kg = float(tots["purchase_kg"])

    new_diam_table: List[Dict[str, Any]] = []
    rebar_by_d: Dict[str, float] = {}
    for row in cut_res.get("summary_rows", []):
        d_lbl = str(row["Đường kính"])
        d_mm = int(d_lbl.replace("Ø", ""))
        des_kg = float(row.get("KL thiết kế (kg)", row["KL cần mua (kg)"]))
        pur_kg = float(row["KL cần mua (kg)"])
        des_len = float(row["Tổng dài TK (m)"])
        n_stocks = int(row["Số cây 11.7m cần mua"])
        unit_w = REBAR_CATALOG[d_mm].weight_kg_per_m if d_mm in REBAR_CATALOG else round(0.0061654 * (d_mm ** 2), 3)

        if d_mm <= COILED_MAX_DIAMETER_MM:
            kind_lbl = f"Thép cuộn ({info.materials.stirrup_rebar_grade})"
            order_lbl = f"{pur_kg:,.1f} kg (cuộn)"
        else:
            grade_lbl = info.materials.slab_rebar_grade if d_mm <= 10 else info.materials.main_rebar_grade
            kind_lbl = f"Thép cây 11.7m ({grade_lbl})"
            order_lbl = f"{n_stocks:,} cây 11.7m"

        share_pct = round(100.0 * pur_kg / max(new_gross_kg, 1e-6), 1)
        new_diam_table.append(
            {
                "Đường kính": d_lbl,
                "Loại thép": kind_lbl,
                "Trọng lượng riêng (kg/m)": unit_w,
                "Tổng chiều dài (m)": round(des_len, 1),
                "Quy đổi đặt hàng": order_lbl,
                "Khối lượng tịnh (kg)": round(des_kg, 1),
                "Khối lượng tổng (kg)": round(pur_kg, 1),
                "Tỷ trọng (%)": share_pct,
            }
        )
        rebar_by_d[d_lbl] = round(pur_kg, 1)

    report.rebar_diameter_table = new_diam_table
    report.rebar_by_diameter_kg = dict(rebar_by_d)

    # Đồng bộ bảng chi tiết cấu kiện (report.rebar_items) khớp 100% tổng KL đặt mua BBS 11.7m
    if report.rebar_items:
        old_sum_net = sum(float(it.net_qty or 0.0) for it in report.rebar_items)
        old_sum_gross = sum(float(it.gross_qty or 0.0) for it in report.rebar_items)
        if old_sum_net > 1e-3 and old_sum_gross > 1e-3:
            sc_net = new_net_kg / old_sum_net
            sc_gross = new_gross_kg / old_sum_gross
            for it in report.rebar_items:
                it.net_qty = round(float(it.net_qty or 0.0) * sc_net, 1)
                it.gross_qty = round(float(it.gross_qty or 0.0) * sc_gross, 1)
                it.waste_pct = round(((it.gross_qty / max(it.net_qty, 1e-6)) - 1.0) * 100.0, 2)

    # Cập nhật KPI tổng hợp BOQ khớp 100% với BBS & Cắt thép 11.7m
    floor_area = max(float(report.kpi.get("total_floor_area_m2", info.total_floor_area_m2) or 1.0), 1.0)
    conc_gross = max(float(report.kpi.get("total_concrete_gross_m3", 0.0) or 0.0), 0.1)
    report.kpi["total_rebar_net_kg"] = round(new_net_kg, 1)
    report.kpi["total_rebar_gross_kg"] = round(new_gross_kg, 1)
    report.kpi["rebar_kg_per_m2"] = round(new_gross_kg / floor_area, 1)
    report.kpi["rebar_kg_per_m3_conc"] = round(new_gross_kg / conc_gross, 1)

    # Bù sai số làm tròn 0.1 kg vào hạng mục lớn nhất để sum(rebar_items) khớp tuyệt đối new_gross_kg
    if report.rebar_items:
        _cur_g_sum = round(sum(float(it.gross_qty or 0.0) for it in report.rebar_items), 1)
        _diff_g = round(new_gross_kg - _cur_g_sum, 1)
        if abs(_diff_g) >= 0.1:
            _biggest = max(report.rebar_items, key=lambda x: float(x.gross_qty or 0.0))
            _biggest.gross_qty = round(max(0.0, float(_biggest.gross_qty or 0.0) + _diff_g), 1)
            _biggest.waste_pct = round(((_biggest.gross_qty / max(_biggest.net_qty, 1e-6)) - 1.0) * 100.0, 2)

    # Tổng hợp lại cột Cốt thép theo tầng trực tiếp từ report.rebar_items (khớp 100% theo từng tầng)
    if report.story_summary_table and report.rebar_items:
        _rebar_by_lvl: Dict[str, float] = {}
        for _it in report.rebar_items:
            _rebar_by_lvl[_it.story_name] = round(_rebar_by_lvl.get(_it.story_name, 0.0) + float(_it.gross_qty or 0.0), 1)
        for r in report.story_summary_table:
            lvl_k = str(r.get("Hạng mục / Tầng", ""))
            new_r_kg = round(_rebar_by_lvl.get(lvl_k, 0.0), 1)
            c_m3 = float(r.get("Bê tông (m³)", 0.0) or 0.0)
            r["Cốt thép (kg)"] = new_r_kg
            r["Hàm lượng thép (kg/m³ BT)"] = round(new_r_kg / c_m3, 1) if c_m3 > 1e-3 else 0.0

    # Đồng bộ vào results.boq_summary để lưu kèm file JSON dự án
    results.boq_summary.total_rebar_kg = round(new_gross_kg, 1)
    results.boq_summary.rebar_by_diameter_kg = rebar_by_d

    return {
        "synced": True,
        "n_marks": len(bbs_items),
        "old_boq_kg": round(old_gross_kg, 1),
        "new_bbs_net_kg": round(new_net_kg, 1),
        "new_bbs_purchase_kg": round(new_gross_kg, 1),
        "diff_kg": round(new_gross_kg - old_gross_kg, 1),
        "overall_waste_pct": float(tots["overall_waste_pct"]),
        "reusable_kg": float(tots["reusable_kg"]),
    }


def get_default_unit_prices(info: ProjectInfo) -> List[Dict[str, Any]]:
    """Đơn giá vật tư & nhân công kết cấu phần thô tham chiếu khu vực TP.HCM / miền Nam (VNĐ)."""
    conc_grade = info.materials.concrete_grade
    conc_price = _CONC_PRICE_MAP.get(conc_grade, 1_550_000)
    pile_sec = int(info.soil.pile_section_mm or 250)
    pile_price = _PILE_PRICE_MAP.get(pile_sec, 380_000)

    return [
        {
            "key": "excavation",
            "item": "Đào đất hố móng, lấp đất & vận chuyển đất thừa",
            "unit": "m³",
            "unit_price_vnd": 220_000,
            "note": "Bao gồm đào máy + sửa thủ công đáy móng",
        },
        {
            "key": "lean_concrete",
            "item": f"Bê tông lót móng & đà kiềng ({info.materials.lean_concrete_grade})",
            "unit": "m³",
            "unit_price_vnd": 1_150_000,
            "note": "Vật tư + nhân công đổ đầm dày 100mm",
        },
        {
            "key": "pile",
            "item": f"Cọc ép BTCT {pile_sec}×{pile_sec} mm (cung cấp + ép tải/neo)",
            "unit": "md",
            "unit_price_vnd": pile_price,
            "note": "Áp dụng khi chọn giải pháp Móng cọc ép",
        },
        {
            "key": "concrete",
            "item": f"Bê tông kết cấu thương phẩm {conc_grade} (gồm bơm & nhân công đổ)",
            "unit": "m³",
            "unit_price_vnd": conc_price + 320_000,
            "note": f"BT tươi ~{conc_price:,} + bơm/nhân công đổ ~320,000",
        },
        {
            "key": "rebar_small",
            "item": f"Cốt thép cuộn ≤ Ø8 ({info.materials.stirrup_rebar_grade} — vật tư + gia công lắp dựng)",
            "unit": "kg",
            "unit_price_vnd": 22_500,
            "note": "Thép đai dầm, cột, đà kiềng, cấu tạo",
        },
        {
            "key": "rebar_large",
            "item": f"Cốt thép cây ≥ Ø10 ({info.materials.main_rebar_grade} — vật tư + gia công lắp dựng)",
            "unit": "kg",
            "unit_price_vnd": 23_500,
            "note": "Thép chịu lực móng, cột, dầm, sàn, thang",
        },
        {
            "key": "formwork",
            "item": "Ván khuôn phủ phim & hệ cây chống (vật tư luân chuyển + nhân công)",
            "unit": "m²",
            "unit_price_vnd": 215_000,
            "note": "Móng, đà kiềng, cột, dầm, sàn, cầu thang",
        },
    ]


def _split_rebar_small_large_kg(report: BOQReport) -> tuple[float, float]:
    """Tách tổng khối lượng thép <= Ø8 và >= Ø10 từ bảng tổng hợp đường kính."""
    small_kg = 0.0
    large_kg = 0.0
    for r in report.rebar_diameter_table or []:
        d_txt = str(r.get("Đường kính", "")).replace("Ø", "").strip()
        val = float(r.get("Khối lượng tổng (kg)", 0.0) or 0.0)
        if d_txt.isdigit() and int(d_txt) <= COILED_MAX_DIAMETER_MM:
            small_kg += val
        else:
            large_kg += val
    if small_kg + large_kg <= 1e-3:
        tot = float(report.kpi.get("total_rebar_gross_kg", 0.0) or 0.0)
        return round(tot * 0.18, 1), round(tot * 0.82, 1)
    return round(small_kg, 1), round(large_kg, 1)


def calc_structural_cost_estimate(
    info: ProjectInfo,
    report: BOQReport,
    unit_prices: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """Tính bảng khái toán chi phí kết cấu phần thô từ BOQReport + bảng đơn giá người dùng chỉnh."""
    kpi = report.kpi
    reb_s_kg, reb_l_kg = _split_rebar_small_large_kg(report)
    qty_map: Dict[str, float] = {
        "excavation": round(float(kpi.get("total_excavation_m3", 0.0) or 0.0), 2),
        "lean_concrete": round(float(kpi.get("total_lean_concrete_m3", 0.0) or 0.0), 2),
        "pile": round(float(kpi.get("total_pile_length_m", 0.0) or 0.0), 1),
        "concrete": round(float(kpi.get("total_concrete_gross_m3", 0.0) or 0.0), 2),
        "rebar_small": reb_s_kg,
        "rebar_large": reb_l_kg,
        "formwork": round(float(kpi.get("total_formwork_gross_m2", 0.0) or 0.0), 1),
    }

    rows: List[Dict[str, Any]] = []
    total_vnd = 0.0
    for up in unit_prices:
        k = str(up["key"])
        qty = float(qty_map.get(k, 0.0))
        price = max(0.0, float(up.get("unit_price_vnd", 0.0) or 0.0))
        amount = round(qty * price, 0)
        total_vnd += amount
        rows.append(
            {
                "key": k,
                "Hạng mục công việc": str(up["item"]),
                "ĐVT": str(up["unit"]),
                "Khối lượng": qty,
                "Đơn giá (VNĐ)": int(round(price)),
                "Thành tiền (VNĐ)": int(amount),
                "Ghi chú": str(up.get("note", "")),
            }
        )

    for r in rows:
        r["Tỷ trọng (%)"] = round(100.0 * r["Thành tiền (VNĐ)"] / max(total_vnd, 1.0), 1)

    floor_area = max(float(kpi.get("total_floor_area_m2", info.total_floor_area_m2) or 1.0), 1.0)
    cost_per_m2 = round(total_vnd / floor_area, 0)

    return {
        "rows": rows,
        "total_vnd": int(round(total_vnd)),
        "total_million_vnd": round(total_vnd / 1_000_000.0, 2),
        "cost_per_m2_vnd": int(cost_per_m2),
        "cost_per_m2_million": round(cost_per_m2 / 1_000_000.0, 2),
        "floor_area_m2": round(floor_area, 1),
    }


def build_scenario_snapshot(
    name: str,
    info: ProjectInfo,
    report: BOQReport,
    cost_res: Dict[str, Any],
) -> Dict[str, Any]:
    """Tạo bản chụp gọn của 1 phương án kết cấu để so sánh song song."""
    kpi = report.kpi
    return {
        "Phương án": name.strip() or f"{info.soil.foundation_type} - {info.materials.concrete_grade}",
        "Bê tông / Thép": f"{info.materials.concrete_grade} / {info.materials.main_rebar_grade}",
        "Giải pháp móng": info.soil.foundation_type,
        "S sàn (m²)": round(float(kpi.get("total_floor_area_m2", info.total_floor_area_m2)), 1),
        "Bê tông (m³)": round(float(kpi.get("total_concrete_gross_m3", 0.0)), 2),
        "Cốt thép (kg)": round(float(kpi.get("total_rebar_gross_kg", 0.0)), 1),
        "Định mức thép (kg/m²)": round(float(kpi.get("rebar_kg_per_m2", 0.0)), 1),
        "Ván khuôn (m²)": round(float(kpi.get("total_formwork_gross_m2", 0.0)), 1),
        "Cọc ép (md)": round(float(kpi.get("total_pile_length_m", 0.0)), 0),
        "Tổng chi phí (triệu VNĐ)": cost_res["total_million_vnd"],
        "Đơn giá KC (triệu/m²)": cost_res["cost_per_m2_million"],
        "_total_vnd": cost_res["total_vnd"],
    }


def export_cost_estimate_excel_bytes(
    info: ProjectInfo,
    cost_res: Dict[str, Any],
    scenarios: Optional[List[Dict[str, Any]]] = None,
) -> bytes:
    """Xuất file Excel Báo giá Khái toán Kết cấu phần thô & So sánh Phương án (có công thức =SUM)."""
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter

    wb = Workbook()
    ws = wb.active
    ws.title = "1_KhaiToan_KetCau"

    hdr_fill = PatternFill("solid", fgColor="0D5C2F")
    tot_fill = PatternFill("solid", fgColor="E6F4EC")
    hdr_font = Font(name="Times New Roman", size=11, bold=True, color="FFFFFF")
    title_font = Font(name="Times New Roman", size=13, bold=True, color="0D5C2F")
    body_font = Font(name="Times New Roman", size=10.5)
    bold_font = Font(name="Times New Roman", size=10.5, bold=True)
    thin = Side(border_style="thin", color="CBD5E1")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)

    ws.merge_cells("A1:G1")
    ws["A1"] = "BẢNG KHÁI TOÁN CHI PHÍ KẾT CẤU PHẦN THÔ (THAM CHIẾU CHỦ ĐẦU TƯ)"
    ws["A1"].font = title_font
    ws["A2"] = (
        f"Công trình: {info.project_name} | Địa điểm: {info.location} | "
        f"Quy mô: {info.num_stories} tầng ({cost_res['floor_area_m2']} m² sàn) | "
        f"BT {info.materials.concrete_grade} | {info.soil.foundation_type}"
    )
    ws["A2"].font = Font(name="Times New Roman", size=10, italic=True)

    headers = ["STT", "Hạng mục công việc", "ĐVT", "Khối lượng", "Đơn giá (VNĐ)", "Thành tiền (VNĐ)", "Tỷ trọng (%)"]
    hdr_row = 4
    for ci, h in enumerate(headers, start=1):
        c = ws.cell(hdr_row, ci, h)
        c.font = hdr_font
        c.fill = hdr_fill
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        c.border = border
    ws.row_dimensions[hdr_row].height = 26

    cur_r = hdr_row + 1
    tot_row = hdr_row + 1 + len(cost_res["rows"])
    for idx, r in enumerate(cost_res["rows"], start=1):
        ws.cell(cur_r, 1, idx).alignment = Alignment(horizontal="center")
        ws.cell(cur_r, 2, r["Hạng mục công việc"])
        ws.cell(cur_r, 3, r["ĐVT"]).alignment = Alignment(horizontal="center")
        c_q = ws.cell(cur_r, 4, r["Khối lượng"])
        c_p = ws.cell(cur_r, 5, r["Đơn giá (VNĐ)"])
        c_a = ws.cell(cur_r, 6, f"=ROUND(D{cur_r}*E{cur_r},0)")
        c_pct = ws.cell(cur_r, 7, f"=IF($F${tot_row}>0,ROUND(F{cur_r}/$F${tot_row}*100,1),0)")

        c_q.number_format = "#,##0.00"
        c_p.number_format = "#,##0"
        c_a.number_format = "#,##0"
        c_pct.number_format = "0.0"

        for ci in range(1, 8):
            cell = ws.cell(cur_r, ci)
            cell.font = body_font
            cell.border = border
        cur_r += 1

    # Dòng tổng cộng & đơn giá m² sàn
    ws.cell(cur_r, 2, "TỔNG CHI PHÍ KẾT CẤU PHẦN THÔ (VNĐ)").font = bold_font
    c_tot = ws.cell(cur_r, 6, f"=SUM(F{hdr_row + 1}:F{cur_r - 1})")
    c_tot.font = bold_font
    c_tot.number_format = "#,##0"
    ws.cell(cur_r, 7, 100.0).font = bold_font
    for ci in range(1, 8):
        ws.cell(cur_r, ci).fill = tot_fill
        ws.cell(cur_r, ci).border = border

    cur_r += 1
    ws.cell(cur_r, 2, f"SUẤT ĐẦU TƯ KẾT CẤU / m² SÀN ({cost_res['floor_area_m2']} m²)").font = bold_font
    c_m2 = ws.cell(cur_r, 6, f"=ROUND(F{cur_r - 1}/{cost_res['floor_area_m2']},0)")
    c_m2.font = bold_font
    c_m2.number_format = "#,##0"
    ws.cell(cur_r, 3, "VNĐ/m²").font = bold_font
    for ci in range(1, 8):
        ws.cell(cur_r, ci).border = border

    widths = [7, 48, 10, 14, 18, 22, 14]
    for ci, w in enumerate(widths, start=1):
        ws.column_dimensions[get_column_letter(ci)].width = w

    # Sheet 2: So sánh phương án (nếu đã lưu >= 1 phương án)
    if scenarios:
        ws2 = wb.create_sheet("2_SoSanh_PhuongAn")
        ws2.merge_cells("A1:K1")
        ws2["A1"] = "BẢNG SO SÁNH CÁC PHƯƠNG ÁN KẾT CẤU"
        ws2["A1"].font = title_font
        cols2 = [k for k in scenarios[0].keys() if not k.startswith("_")]
        for ci, h in enumerate(cols2, start=1):
            c = ws2.cell(3, ci, h)
            c.font = hdr_font
            c.fill = hdr_fill
            c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
            c.border = border
        for ri, sc in enumerate(scenarios, start=4):
            for ci, col_k in enumerate(cols2, start=1):
                c = ws2.cell(ri, ci, sc[col_k])
                c.font = body_font
                c.border = border
        for ci, h in enumerate(cols2, start=1):
            ws2.column_dimensions[get_column_letter(ci)].width = max(14, len(str(h)) + 4)

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
