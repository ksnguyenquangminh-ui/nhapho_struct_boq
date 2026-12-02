"""Xuất bảng thống kê cốt thép và BOQ toàn công trình ra file Excel (.xlsx)."""

import io
from typing import Any, List, Sequence

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from config.rebar_catalog import REBAR_CATALOG
from core.boq import BOQLineItem
from core.boq.boq_aggregator import BOQReport
from models.project_model import ProjectInfo, resolve_effective_building_grade

_FONT_NAME = "Times New Roman"
_THIN_SIDE = Side(border_style="thin", color="BFBFBF")
_BORDER = Border(left=_THIN_SIDE, right=_THIN_SIDE, top=_THIN_SIDE, bottom=_THIN_SIDE)
_HEADER_FILL = PatternFill(start_color="1F4E78", end_color="1F4E78", fill_type="solid")
_SUBHEADER_FILL = PatternFill(start_color="D9E1F2", end_color="D9E1F2", fill_type="solid")
_TOTAL_FILL = PatternFill(start_color="FFF2CC", end_color="FFF2CC", fill_type="solid")


def _style_cell(
    cell,
    bold: bool = False,
    size: int = 11,
    color: str = "000000",
    fill=None,
    align: str = "left",
    num_format: str | None = None,
    border: bool = True,
) -> None:
    cell.font = Font(name=_FONT_NAME, size=size, bold=bold, color=color)
    cell.alignment = Alignment(horizontal=align, vertical="center", wrap_text=True)
    if fill is not None:
        cell.fill = fill
    if num_format:
        cell.number_format = num_format
    if border:
        cell.border = _BORDER


def _autofit_columns(ws, max_widths: dict[int, float] | None = None) -> None:
    for col in ws.columns:
        col_idx = col[0].column
        col_letter = get_column_letter(col_idx)
        max_len = 0
        for cell in col:
            val = "" if cell.value is None else str(cell.value)
            if val.startswith("="):
                val = "123456.78"
            max_len = max(max_len, len(val))
        cap = (max_widths or {}).get(col_idx, 48)
        ws.column_dimensions[col_letter].width = max(11, min(max_len + 4, cap))


def _write_boq_detail_sheet(
    wb: Workbook,
    sheet_title: str,
    header_title: str,
    items: Sequence[BOQLineItem],
    add_sum_row: bool = True,
) -> None:
    ws = wb.create_sheet(title=sheet_title)
    ws.merge_cells("A1:H1")
    ws["A1"] = header_title
    _style_cell(ws["A1"], bold=True, size=14, color="1F4E78", align="center", border=False)
    ws.row_dimensions[1].height = 28

    headers = [
        "STT",
        "Tầng / Giai đoạn",
        "Hạng mục chi tiết",
        "ĐVT",
        "KL Tịnh",
        "Hao hụt (%)",
        "KL Tổng",
        "Diễn giải công thức đo bóc",
    ]
    ws.row_dimensions[3].height = 24
    for idx, h in enumerate(headers, start=1):
        c = ws.cell(row=3, column=idx, value=h)
        _style_cell(c, bold=True, color="FFFFFF", fill=_HEADER_FILL, align="center")

    start_row = 4
    for i, item in enumerate(items, start=1):
        r = start_row + i - 1
        vals = [
            i,
            item.story_name,
            item.element_name,
            item.unit,
            item.net_qty,
            item.waste_pct,
            item.gross_qty,
            item.formula_note,
        ]
        aligns = ["center", "left", "left", "center", "right", "right", "right", "left"]
        formats = [None, None, None, None, "#,##0.00", "0.0", "#,##0.00", None]
        for col_i, (v, al, nf) in enumerate(zip(vals, aligns, formats), start=1):
            c = ws.cell(row=r, column=col_i, value=v)
            _style_cell(c, align=al, num_format=nf)

    if add_sum_row and items:
        end_row = start_row + len(items) - 1
        tot_r = end_row + 1
        ws.merge_cells(f"A{tot_r}:D{tot_r}")
        ws.cell(row=tot_r, column=1, value="TỔNG CỘNG")
        for col_i in range(1, 9):
            _style_cell(ws.cell(row=tot_r, column=col_i), bold=True, fill=_TOTAL_FILL, align="center")

        c_net = ws.cell(row=tot_r, column=5, value=f"=SUM(E{start_row}:E{end_row})")
        _style_cell(c_net, bold=True, fill=_TOTAL_FILL, align="right", num_format="#,##0.00")
        c_gross = ws.cell(row=tot_r, column=7, value=f"=SUM(G{start_row}:G{end_row})")
        _style_cell(c_gross, bold=True, fill=_TOTAL_FILL, align="right", num_format="#,##0.00")

    ws.freeze_panes = "A4"
    _autofit_columns(ws, max_widths={3: 45, 8: 55})


def export_boq_to_excel_bytes(info: ProjectInfo, report: BOQReport) -> bytes:
    """Xuất toàn bộ bảng BOQ & thống kê cốt thép sang file .xlsx (trả về bytes)."""
    wb = Workbook()

    # --- SHEET 1: TỔNG HỢP ---
    ws1 = wb.active
    ws1.title = "01_Tong_hop"

    ws1.merge_cells("A1:E1")
    ws1["A1"] = f"BẢNG TỔNG HỢP KHỐI LƯỢNG KẾT CẤU (BOQ) — {info.project_name.upper()}"
    _style_cell(ws1["A1"], bold=True, size=14, color="1F4E78", align="center", border=False)
    ws1.row_dimensions[1].height = 30

    _neck_h_ex = max(0.0, float(getattr(info.soil, "foundation_neck_height_m", 1.0) or 0.0))
    _w_exp_ex = str(getattr(info, "wind_side_exposure", "Độc lập (không che chắn)") or "Độc lập (không che chắn)")
    _w_nb_ex = max(0.0, float(getattr(info, "wind_neighbor_height_m", 0.0) or 0.0))
    _w_txt_ex = (
        f"Vùng {info.wind_zone} (ĐH {info.terrain_category}) | {_w_exp_ex}"
        + (f" ({_w_nb_ex:.1f}m)" if _w_exp_ex != "Độc lập (không che chắn)" and _w_nb_ex > 1e-4 else "")
    )
    meta_rows = [
        (
            "Địa điểm:",
            info.location,
            "Quy mô & Cấp CT:",
            f"{info.num_stories} tầng (H = {info.total_height_m} m) | {resolve_effective_building_grade(info)}",
        ),
        ("Chủ đầu tư:", info.client_name or "-", "Diện tích sàn XD:", f"{info.total_floor_area_m2} m²"),
        (
            "Kỹ sư thiết kế:",
            info.engineer_name or "-",
            f"Móng & {info.get_sub_column_role_labels()['col_label']}:" if hasattr(info, "get_sub_column_role_labels") else "Móng & Cổ móng:",
            (
                f"{info.soil.foundation_type} (Df_eff = {info.get_effective_foundation_embedment_m():.2f} m | {info.get_sub_column_role_labels()['col_label']} = {info.get_sub_column_role_labels()['height_m']:.2f} m)"
                if (hasattr(info, "get_sub_column_role_labels") and info.get_sub_column_role_labels().get("is_basement"))
                else f"{info.soil.foundation_type} (Df = {info.soil.foundation_depth_m} m | Cổ móng = {_neck_h_ex:.2f} m)"
            ),
        ),
        (
            "Vật liệu chính:",
            f"BT {info.materials.concrete_grade} | Thép {info.materials.main_rebar_grade} / {info.materials.slab_rebar_grade}",
            "Gió & Che chắn X:",
            _w_txt_ex,
        ),
        (
            "Tiêu chuẩn:",
            "TCVN 5574:2018; TCVN 2737:2023; TCVN 10304:2025; TT 34/2026",
            "Hệ tầng chuẩn:",
            " → ".join([s.name for s in info.stories] + ["Tầng Mái"]) if info.stories else "-",
        ),
    ]
    for idx, (k1, v1, k2, v2) in enumerate(meta_rows, start=3):
        _style_cell(ws1.cell(row=idx, column=1, value=k1), bold=True, fill=_SUBHEADER_FILL)
        _style_cell(ws1.cell(row=idx, column=2, value=v1))
        _style_cell(ws1.cell(row=idx, column=3, value=k2), bold=True, fill=_SUBHEADER_FILL)
        ws1.merge_cells(start_row=idx, start_column=4, end_row=idx, end_column=5)
        _style_cell(ws1.cell(row=idx, column=4, value=v2))
        _style_cell(ws1.cell(row=idx, column=5), border=True)

    # Bảng chỉ số định mức kinh tế - kỹ thuật
    kpi = report.kpi
    kpi_title_r = 3 + len(meta_rows) + 1
    kpi_hdr_r = kpi_title_r + 1
    kpi_data_r = kpi_hdr_r + 1
    ws1.cell(row=kpi_title_r, column=1, value="I. CHỈ SỐ TỔNG HỢP & ĐỊNH MỨC KINH TẾ - KỸ THUẬT")
    _style_cell(ws1.cell(row=kpi_title_r, column=1), bold=True, size=12, color="1F4E78", border=False)

    kpi_headers = ["Hạng mục chính", "Khối lượng tổng", "ĐVT", "Định mức / m² sàn", "Ghi chú"]
    for ci, h in enumerate(kpi_headers, start=1):
        _style_cell(ws1.cell(row=kpi_hdr_r, column=ci, value=h), bold=True, color="FFFFFF", fill=_HEADER_FILL, align="center")

    kpi_rows: List[tuple[Any, ...]] = [
        ("Đào đất hố móng, đà kiềng & bể ngầm", kpi["total_excavation_m3"], "m³", "-", "Chưa gồm hệ số nở rời"),
        (f"Bê tông lót {info.materials.lean_concrete_grade}", kpi["total_lean_concrete_m3"], "m³", "-", "Đã gồm hao hụt"),
        (f"Bê tông kết cấu {info.materials.concrete_grade}", kpi["total_concrete_gross_m3"], "m³", f"{kpi['concrete_m3_per_m2']:.3f} m³/m²", "Đã trừ giao nhau"),
        ("Cốt thép kết cấu toàn nhà", kpi["total_rebar_gross_kg"], "kg", f"{kpi['rebar_kg_per_m2']:.1f} kg/m²", f"~ {kpi['rebar_kg_per_m3_conc']:.1f} kg/m³ BT"),
        ("Ván khuôn kết cấu toàn nhà", kpi["total_formwork_gross_m2"], "m²", f"{kpi['formwork_m2_per_m2']:.2f} m²/m²", "Đã trừ đáy dầm & cột"),
    ]
    if kpi["total_pile_length_m"] > 0:
        kpi_rows.append(
            (
                f"Cọc ép BTCT {info.soil.pile_section_mm}×{info.soil.pile_section_mm}",
                kpi["total_pile_length_m"],
                "md",
                "-",
                f"{int(report.earthwork_summary.get('total_pile_count', 0))} tim cọc",
            )
        )

    for offset, row_vals in enumerate(kpi_rows):
        r = kpi_data_r + offset
        aligns = ["left", "right", "center", "center", "left"]
        fmts = [None, "#,##0.00", None, None, None]
        for ci, (val, al, nf) in enumerate(zip(row_vals, aligns, fmts), start=1):
            _style_cell(ws1.cell(row=r, column=ci, value=val), align=al, num_format=nf)

    # Bảng tổng hợp theo từng tầng
    st_title_r = kpi_data_r + len(kpi_rows) + 2
    ws1.cell(row=st_title_r, column=1, value="II. PHÂN BỔ KHỐI LƯỢNG CHÍNH THEO TẦNG / GIAI ĐOẠN")
    _style_cell(ws1.cell(row=st_title_r, column=1), bold=True, size=12, color="1F4E78", border=False)

    st_hdr_r = st_title_r + 1
    st_headers = ["Hạng mục / Tầng", "Bê tông (m³)", "Cốt thép (kg)", "Ván khuôn (m²)", "Hàm lượng thép (kg/m³ BT)"]
    for ci, h in enumerate(st_headers, start=1):
        _style_cell(ws1.cell(row=st_hdr_r, column=ci, value=h), bold=True, color="FFFFFF", fill=_HEADER_FILL, align="center")

    s_start = st_hdr_r + 1
    for i, s_row in enumerate(report.story_summary_table):
        r = s_start + i
        vals = [
            s_row["Hạng mục / Tầng"],
            s_row["Bê tông (m³)"],
            s_row["Cốt thép (kg)"],
            s_row["Ván khuôn (m²)"],
            s_row["Hàm lượng thép (kg/m³ BT)"],
        ]
        for ci, val in enumerate(vals, start=1):
            al = "left" if ci == 1 else "right"
            nf = None if ci == 1 else ("#,##0.0" if ci in (3, 5) else "#,##0.00")
            _style_cell(ws1.cell(row=r, column=ci, value=val), align=al, num_format=nf)

    if report.story_summary_table:
        s_end = s_start + len(report.story_summary_table) - 1
        t_r = s_end + 1
        _style_cell(ws1.cell(row=t_r, column=1, value="TỔNG CỘNG TOÀN NHÀ"), bold=True, fill=_TOTAL_FILL)
        _style_cell(ws1.cell(row=t_r, column=2, value=f"=SUM(B{s_start}:B{s_end})"), bold=True, fill=_TOTAL_FILL, align="right", num_format="#,##0.00")
        _style_cell(ws1.cell(row=t_r, column=3, value=f"=SUM(C{s_start}:C{s_end})"), bold=True, fill=_TOTAL_FILL, align="right", num_format="#,##0.0")
        _style_cell(ws1.cell(row=t_r, column=4, value=f"=SUM(D{s_start}:D{s_end})"), bold=True, fill=_TOTAL_FILL, align="right", num_format="#,##0.00")
        _style_cell(ws1.cell(row=t_r, column=5, value=f"=IF(B{t_r}>0, C{t_r}/B{t_r}, 0)"), bold=True, fill=_TOTAL_FILL, align="right", num_format="#,##0.0")

    _autofit_columns(ws1, max_widths={1: 38, 2: 24, 5: 34})

    # --- SHEET 2: ĐẶT HÀNG THÉP THEO ĐƯỜNG KÍNH ---
    ws2 = wb.create_sheet(title="02_Dat_hang_Thep")
    ws2.merge_cells("A1:G1")
    ws2["A1"] = "BẢNG TỔNG HỢP ĐẶT HÀNG CỐT THÉP THEO ĐƯỜNG KÍNH (ĐÃ GỒM HAO HỤT)"
    _style_cell(ws2["A1"], bold=True, size=14, color="1F4E78", align="center", border=False)
    ws2.row_dimensions[1].height = 28

    d_headers = [
        "Đường kính",
        "Loại thép",
        "Trọng lượng riêng (kg/m)",
        "Tổng chiều dài (m)",
        "Quy đổi đặt hàng (11.7m/cây)",
        "Khối lượng tổng (kg)",
        "Tỷ trọng (%)",
    ]
    for ci, h in enumerate(d_headers, start=1):
        _style_cell(ws2.cell(row=3, column=ci, value=h), bold=True, color="FFFFFF", fill=_HEADER_FILL, align="center")

    d_start = 4
    d_tot_row = d_start + len(report.rebar_diameter_table)
    for idx, d_row in enumerate(report.rebar_diameter_table):
        r = d_start + idx
        d_num = int(str(d_row.get("Đường kính", "0")).replace("Ø", "").replace("D", "").strip() or 0)
        uw_def = REBAR_CATALOG[d_num].weight_kg_per_m if d_num in REBAR_CATALOG else round(0.0061654 * (d_num ** 2), 3)
        vals = [
            d_row["Đường kính"],
            d_row["Loại thép"],
            d_row.get("Trọng lượng riêng (kg/m)", uw_def),
            d_row["Tổng chiều dài (m)"],
            d_row["Quy đổi đặt hàng"],
            d_row["Khối lượng tổng (kg)"],
            f"=IF($F${d_tot_row}>0,ROUND(F{r}/$F${d_tot_row}*100,1),0)",
        ]
        aligns = ["center", "left", "right", "right", "center", "right", "right"]
        fmts = [None, None, "0.000", "#,##0.0", None, "#,##0.0", "0.0"]
        for ci, (val, al, nf) in enumerate(zip(vals, aligns, fmts), start=1):
            _style_cell(ws2.cell(row=r, column=ci, value=val), align=al, num_format=nf)

    if report.rebar_diameter_table:
        d_end = d_start + len(report.rebar_diameter_table) - 1
        tot_r = d_end + 1
        ws2.merge_cells(f"A{tot_r}:E{tot_r}")
        ws2.cell(row=tot_r, column=1, value="TỔNG KHỐI LƯỢNG CỐT THÉP")
        for ci in range(1, 8):
            _style_cell(ws2.cell(row=tot_r, column=ci), bold=True, fill=_TOTAL_FILL, align="center")
        _style_cell(ws2.cell(row=tot_r, column=6, value=f"=SUM(F{d_start}:F{d_end})"), bold=True, fill=_TOTAL_FILL, align="right", num_format="#,##0.0")
        _style_cell(ws2.cell(row=tot_r, column=7, value=f"=SUM(G{d_start}:G{d_end})"), bold=True, fill=_TOTAL_FILL, align="right", num_format="0.0")
    ws2.freeze_panes = "A4"
    _autofit_columns(ws2)

    # --- SHEET 3 -> 6: CHI TIẾT TỪNG HẠNG MỤC ---
    _write_boq_detail_sheet(
        wb, "03_Dao_dap_BT_lot", "CHI TIẾT CÔNG TÁC ĐÀO ĐẮP, BÊ TÔNG LÓT & CỌC ÉP", report.earthwork_items, add_sum_row=False
    )
    _write_boq_detail_sheet(
        wb, "04_Be_tong", f"CHI TIẾT BÊ TÔNG KẾT CẤU {info.materials.concrete_grade} (m³)", report.concrete_items, add_sum_row=True
    )
    _write_boq_detail_sheet(
        wb, "05_Cot_thep_Chi_tiet", "CHI TIẾT CỐT THÉP THEO TỪNG CẤU KIỆN & TẦNG (kg)", report.rebar_items, add_sum_row=True
    )
    _write_boq_detail_sheet(
        wb, "06_Van_khuon", "CHI TIẾT VÁN KHUÔN KẾT CẤU TOÀN CÔNG TRÌNH (m²)", report.formwork_items, add_sum_row=True
    )

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()