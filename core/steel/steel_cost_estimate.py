"""Liên thông BOQ Nhà Thép sang Bảng Khái toán / Báo giá Đơn giá (.xlsx công thức sống)
và Xuất Phụ lục Chứng chỉ Kiểm chuẩn Độ chính xác Lõi tính toán (.docx 12pt Times New Roman)."""

from __future__ import annotations

import io
from datetime import datetime
from typing import Any, Dict, List, Optional

import docx
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Cm, Pt, RGBColor
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from models.project_model import ProjectInfo


def _default_unit_price_vnd(category: str, desc: str, unit: str) -> int:
    """Tra đơn giá tham khảo khu vực TP.HCM (vật tư + gia công CNC + lắp dựng, VNĐ) theo hạng mục BOQ."""
    cat_l = str(category or "").lower()
    desc_l = str(desc or "").lower()
    u_l = str(unit or "").strip().lower()

    if "chống cháy" in cat_l or "chống cháy" in desc_l:
        return 360_000
    if "chống gỉ" in cat_l or "chống gỉ" in desc_l:
        return 95_000
    if "bản đế" in desc_l or "mặt bích" in desc_l or "sườn tăng cứng" in desc_l:
        return 43_000
    if "bu-lông neo" in desc_l or "neo chân cột" in desc_l:
        return 95_000
    if "bu-lông" in cat_l or "bu-lông" in desc_l:
        return 32_000
    if "stud" in cat_l or "stud" in desc_l or "đinh chống cắt" in desc_l:
        return 18_000
    if "sàn deck" in cat_l or "tôn deck" in desc_l or "tôn sàn deck" in desc_l:
        return 265_000
    if "tôn mái" in desc_l or ("tôn" in cat_l and "mái" in desc_l):
        return 215_000
    if "tôn vách" in desc_l or ("tôn" in cat_l and "vách" in desc_l):
        return 195_000
    if "đào đất" in desc_l or "hố móng" in desc_l:
        return 185_000
    if "bê tông lót" in desc_l:
        return 1_150_000
    if "cọc btct" in desc_l or "cọc vuông" in desc_l or (u_l == "md" and "móng" in cat_l):
        return 280_000
    if "bê tông" in cat_l or "bê tông" in desc_l:
        return 1_550_000
    if "lưới thép" in desc_l or "cốt thép" in desc_l:
        return 26_500
    if "xà gồ" in desc_l or "kết cấu phụ" in cat_l:
        return 36_000
    if "giằng" in desc_l or "ty giằng" in desc_l:
        return 35_000
    if "cột" in desc_l or "kèo" in desc_l or "dầm" in desc_l or "khung chính" in cat_l or "thép" in cat_l:
        return 41_000

    # Dự phòng theo đơn vị tính
    if u_l == "kg":
        return 38_000
    if u_l in ("tấn", "tan"):
        return 38_000_000
    if u_l in ("m²", "m2"):
        return 220_000
    if u_l in ("m³", "m3"):
        return 1_550_000
    if u_l in ("bộ", "bo"):
        return 45_000
    if u_l in ("cái", "cai"):
        return 20_000
    return 120_000


def build_steel_cost_estimate(
    cb: Dict[str, Any],
    floor_area_m2: float = 0.0,
    custom_prices: Optional[Dict[int, float]] = None,
    vat_pct: float = 8.0,
    kind: str = "zamil",
) -> Dict[str, Any]:
    """Chuyển đổi trực tiếp BOQ Nhà Thép thành Bảng Khái toán / Báo giá có thuế VAT và đơn giá/m² sàn."""
    boq_rows = cb.get("boq_rows") or []
    kpi = cb.get("kpi") or {}

    area = float(floor_area_m2 or 0.0)
    if area <= 1e-3:
        area = float(kpi.get("floor_area_m2", kpi.get("total_floor_area_m2", 0.0)) or 0.0)
    if area <= 1e-3 and float(kpi.get("total_kg_per_m2", 0.0) or 0.0) > 1e-3:
        area = float(kpi.get("total_steel_kg", 0.0)) / float(kpi["total_kg_per_m2"])
    area = max(1.0, round(area, 1))

    cp = custom_prices or {}
    est_rows: List[Dict[str, Any]] = []
    subtotal_vnd = 0.0

    for idx, r in enumerate(boq_rows, 1):
        stt = int(r.get("STT", idx))
        cat = str(r.get("Hạng mục", ""))
        desc = str(r.get("Mô tả cấu kiện", ""))
        unit = str(r.get("ĐVT", ""))
        qty = float(r.get("Khối lượng", 0.0) or 0.0)
        unit_price = float(cp[stt]) if stt in cp else float(_default_unit_price_vnd(cat, desc, unit))
        unit_price = max(0.0, round(unit_price, 0))
        amount = round(qty * unit_price, 0)
        subtotal_vnd += amount
        est_rows.append(
            {
                "STT": stt,
                "Hạng mục": cat,
                "Mô tả cấu kiện": desc,
                "ĐVT": unit,
                "Khối lượng": round(qty, 2),
                "Đơn giá (VNĐ)": int(unit_price),
                "Thành tiền (VNĐ)": int(amount),
            }
        )

    vat_rate = max(0.0, float(vat_pct))
    vat_vnd = round(subtotal_vnd * (vat_rate / 100.0), 0)
    grand_total_vnd = round(subtotal_vnd + vat_vnd, 0)
    unit_cost_m2 = round(grand_total_vnd / area, 0)

    return {
        "kind": kind,
        "floor_area_m2": area,
        "vat_pct": vat_rate,
        "subtotal_vnd": int(subtotal_vnd),
        "vat_vnd": int(vat_vnd),
        "grand_total_vnd": int(grand_total_vnd),
        "unit_cost_per_m2_vnd": int(unit_cost_m2),
        "rows": est_rows,
    }


def export_steel_quotation_excel_bytes(
    info: ProjectInfo,
    est: Dict[str, Any],
    kind_label: str = "KHUNG ZAMIL — NHÀ XƯỞNG THÉP TIỀN CHẾ",
) -> bytes:
    """Xuất Bảng Khái toán & Báo giá Kết cấu Thép sang Excel (.xlsx) có công thức sống (=E*F, =SUM)."""
    wb = Workbook()
    ws = wb.active
    ws.title = "BaoGia_KetCauThep"

    thin = Side(border_style="thin", color="CBD5E1")
    bdr = Border(left=thin, right=thin, top=thin, bottom=thin)
    hdr_fill = PatternFill("solid", fgColor="1E3A5F")
    tot_fill = PatternFill("solid", fgColor="E2E8F0")
    f_title = Font(name="Calibri", size=14, bold=True, color="0F294A")
    f_sub = Font(name="Calibri", size=11, italic=True, color="334155")
    f_hdr = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
    f_body = Font(name="Calibri", size=11)
    f_bold = Font(name="Calibri", size=11, bold=True)

    ws.merge_cells("A1:G1")
    ws["A1"] = "CTY TNHH THIẾT KẾ VÀ THI CÔNG XÂY DỰNG NGUYỄN GIA"
    ws["A1"].font = f_title
    ws.merge_cells("A2:G2")
    ws["A2"] = f"BẢNG KHÁI TOÁN & BÁO GIÁ KẾT CẤU THÉP ({kind_label})"
    ws["A2"].font = f_bold
    ws.merge_cells("A3:G3")
    ws["A3"] = (
        f"Công trình: {info.project_name or 'Kết cấu Thép'}  |  Địa điểm: {info.location or 'TP. Hồ Chí Minh'}  |  "
        f"Tổng diện tích sàn: {est['floor_area_m2']:,.1f} m²  |  Ngày lập: {datetime.now().strftime('%d/%m/%Y')}"
    )
    ws["A3"].font = f_sub

    headers = ["STT", "Hạng mục", "Mô tả cấu kiện / Công tác", "ĐVT", "Khối lượng", "Đơn giá (VNĐ)", "Thành tiền (VNĐ)"]
    hdr_row = 5
    for col_i, h_txt in enumerate(headers, 1):
        c = ws.cell(row=hdr_row, column=col_i, value=h_txt)
        c.font = f_hdr
        c.fill = hdr_fill
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        c.border = bdr
    ws.row_dimensions[hdr_row].height = 26

    start_r = hdr_row + 1
    for offset, row in enumerate(est["rows"]):
        r_idx = start_r + offset
        vals = [row["STT"], row["Hạng mục"], row["Mô tả cấu kiện"], row["ĐVT"], row["Khối lượng"], row["Đơn giá (VNĐ)"], f"=ROUND(E{r_idx}*F{r_idx},0)"]
        for col_i, v in enumerate(vals, 1):
            c = ws.cell(row=r_idx, column=col_i, value=v)
            c.font = f_body
            c.border = bdr
            if col_i in (1, 4):
                c.alignment = Alignment(horizontal="center", vertical="center")
            elif col_i in (5, 6, 7):
                c.alignment = Alignment(horizontal="right", vertical="center")
                c.number_format = "#,##0.0" if col_i == 5 else "#,##0"
            else:
                c.alignment = Alignment(horizontal="left", vertical="center", wrap_text=True)

    end_r = start_r + max(len(est["rows"]), 1) - 1
    sub_r = end_r + 1
    vat_r = sub_r + 1
    tot_r = vat_r + 1
    m2_r = tot_r + 1

    summary_rows = [
        (sub_r, "CỘNG GIÁ TRỊ TRƯỚC THUẾ VAT", f"=SUM(G{start_r}:G{end_r})"),
        (vat_r, f"THUẾ GIÁ TRỊ GIA TĂNG VAT ({est['vat_pct']:.1f}%)", f"=ROUND(G{sub_r}*{est['vat_pct']/100.0:.4f},0)"),
        (tot_r, "TỔNG CỘNG GIÁ TRỊ SAU THUẾ (VNĐ)", f"=G{sub_r}+G{vat_r}"),
        (m2_r, f"SUẤT ĐẦU TƯ BÌNH QUÂN / m² SÀN ({est['floor_area_m2']:,.1f} m²)", f"=ROUND(G{tot_r}/{est['floor_area_m2']:.2f},0)"),
    ]
    for r_idx, lbl, formula in summary_rows:
        ws.merge_cells(start_row=r_idx, start_column=1, end_row=r_idx, end_column=6)
        c_lbl = ws.cell(row=r_idx, column=1, value=lbl)
        c_lbl.font = f_bold
        c_lbl.alignment = Alignment(horizontal="right", vertical="center")
        c_val = ws.cell(row=r_idx, column=7, value=formula)
        c_val.font = f_bold
        c_val.alignment = Alignment(horizontal="right", vertical="center")
        c_val.number_format = "#,##0"
        for col_i in range(1, 8):
            cell = ws.cell(row=r_idx, column=col_i)
            cell.border = bdr
            if r_idx in (tot_r, m2_r):
                cell.fill = tot_fill

    sig_r = m2_r + 2
    ws.merge_cells(start_row=sig_r, start_column=5, end_row=sig_r, end_column=7)
    ws.cell(row=sig_r, column=5, value="ĐẠI DIỆN ĐƠN VỊ TƯ VẤN & THI CÔNG").font = f_bold
    ws.cell(row=sig_r, column=5).alignment = Alignment(horizontal="center")
    ws.merge_cells(start_row=sig_r + 1, start_column=5, end_row=sig_r + 1, end_column=7)
    ws.cell(row=sig_r + 1, column=5, value="Giám Đốc. Kỹ Sư Nguyễn Quang Minh").font = f_sub
    ws.cell(row=sig_r + 1, column=5).alignment = Alignment(horizontal="center")

    col_widths = [7, 18, 48, 9, 14, 17, 20]
    for i, w in enumerate(col_widths, 1):
        ws.column_dimensions[get_column_letter(i)].width = w

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def export_verification_certificate_docx_bytes(
    info: ProjectInfo,
    rep: Dict[str, Any],
) -> bytes:
    """Xuất Phụ lục Chứng chỉ Kiểm chuẩn Độ chính xác Lõi tính toán (.docx 12pt Times New Roman) phục vụ thẩm tra."""
    doc = docx.Document()
    sec = doc.sections[0]
    sec.top_margin = Cm(2.0)
    sec.bottom_margin = Cm(2.0)
    sec.left_margin = Cm(2.2)
    sec.right_margin = Cm(1.8)

    def _p(text: str, *, bold: bool = False, italic: bool = False, size: float = 12.0, align: Any = WD_ALIGN_PARAGRAPH.LEFT, color: Optional[RGBColor] = None) -> None:
        p = doc.add_paragraph()
        p.alignment = align
        p.paragraph_format.space_before = Pt(2)
        p.paragraph_format.space_after = Pt(4)
        r = p.add_run(text)
        r.font.name = "Times New Roman"
        r.font.size = Pt(size)
        r.bold = bold
        r.italic = italic
        if color:
            r.font.color.rgb = color

    navy = RGBColor(15, 41, 74)
    _p("CTY TNHH THIẾT KẾ VÀ THI CÔNG XÂY DỰNG NGUYỄN GIA", bold=True, size=12.0, align=WD_ALIGN_PARAGRAPH.CENTER, color=navy)
    _p("PHỤ LỤC CHỨNG CHỈ KIỂM CHUẨN ĐỘ CHÍNH XÁC LÕI TÍNH TOÁN (QA/QC VERIFICATION)", bold=True, size=13.5, align=WD_ALIGN_PARAGRAPH.CENTER, color=navy)
    _p(
        f"Dự án: {info.project_name or 'Công trình Kết cấu Thép'} — Địa điểm: {info.location or 'TP. Hồ Chí Minh'} — Ngày lập: {datetime.now().strftime('%d/%m/%Y')}",
        italic=True,
        size=12.0,
        align=WD_ALIGN_PARAGRAPH.CENTER,
    )
    _p(
        f"Kết quả kiểm chuẩn độc lập đối chiếu giữa phần mềm nhapho_struct_boq với nghiệm giải tích tính tay, "
        f"TCVN 2737:2023, TCVN 5575:2024, EN 1993-1-8 và đối chuẩn SAP2000/ETABS: "
        f"ĐẠT {rep['passed_checks']}/{rep['total_checks']} chỉ tiêu — Sai số tương đối cực đại = {rep['max_rel_err_pct']:.4f}%.",
        bold=True,
        size=12.0,
    )

    headers = ["Mã", "Hạng mục kiểm chuẩn", "Chỉ tiêu đối chiếu", "Giải tích", "Phần mềm", "Sai số (%)", "KL"]
    tbl = doc.add_table(rows=1, cols=len(headers))
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    tbl.style = "Table Grid"
    for i, h_txt in enumerate(headers):
        cell = tbl.rows[0].cells[i]
        p = cell.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r = p.add_run(h_txt)
        r.font.name = "Times New Roman"
        r.font.size = Pt(11.0)
        r.bold = True

    for row in rep["rows"]:
        cells = tbl.add_row().cells
        vals = [
            row["id"],
            row["category"],
            f"{row['title']} ({row['unit']})",
            f"{row['exact_val']:.4f}",
            f"{row['app_val']:.4f}",
            f"{row['rel_err_pct']:.4f}%",
            "ĐẠT" if row["passed"] else "LỆCH",
        ]
        for i, v in enumerate(vals):
            p = cells[i].paragraphs[0]
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER if i in (0, 3, 4, 5, 6) else WD_ALIGN_PARAGRAPH.LEFT
            r = p.add_run(str(v))
            r.font.name = "Times New Roman"
            r.font.size = Pt(10.5)
            if i == 6:
                r.bold = True

    _p("", size=12.0)
    _p("XÁC NHẬN CHỦ TRÌ KIỂM CHUẨN", bold=True, size=12.0, align=WD_ALIGN_PARAGRAPH.RIGHT, color=navy)
    _p("Giám Đốc. Kỹ Sư Nguyễn Quang Minh", italic=True, size=12.0, align=WD_ALIGN_PARAGRAPH.RIGHT)

    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()
