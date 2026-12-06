"""Kiểm thử Đợt 44C — Xuất Word, Excel & ZIP Bảng Báo Giá Thi Công Chuyên Nghiệp (Xây mới & Sửa chữa Cải tạo)."""

from __future__ import annotations

import io
import zipfile

from docx import Document
from openpyxl import load_workbook

from core.quote_norms_engine import (
    QUOTE_PROJECT_TYPES,
    generate_default_m2_area_items,
    generate_detailed_new_build_finishing_items,
    generate_detailed_new_build_rough_items,
    generate_renovation_quote_items,
)
from core.site_management import resolve_effective_site_profile
from exporters.site_docs_exporter import (
    export_quotation_word_bytes,
    export_site_management_excel_bytes,
    export_site_management_zip_bytes,
)
from models.project_model import ProjectInfo


def _docx_all_text(raw_bytes: bytes) -> str:
    doc = Document(io.BytesIO(raw_bytes))
    parts = [p.text for p in doc.paragraphs]
    for tbl in doc.tables:
        for row in tbl.rows:
            for cell in row.cells:
                parts.append(cell.text)
    return "\n".join(parts)


def test_dot44c_export_new_build_word_excel_and_zip():
    """Báo giá Xây mới xuất Word đủ cột VT/NC/Máy + Bảng m² + Phụ lục định mức; Excel có đủ 3 sheet báo giá."""
    info = ProjectInfo()
    info.ensure_story_layouts()
    sm = info.site_management
    sm.mode = "standalone"
    sm.quote_project_type = QUOTE_PROJECT_TYPES[0]
    sm.quote_overhead_pct = 4.0
    sm.quote_contingency_pct = 3.0
    sm.quote_vat_pct = 8.0
    pf = resolve_effective_site_profile(info)
    sm.quote_items = generate_detailed_new_build_rough_items(info, None, pf) + generate_detailed_new_build_finishing_items(pf)
    sm.quote_area_items = generate_default_m2_area_items(info, pf)

    w_bytes = export_quotation_word_bytes(info)
    assert len(w_bytes) > 15_000
    w_txt = _docx_all_text(w_bytes)
    for tok in (
        "BẢNG BÁO GIÁ THI CÔNG XÂY DỰNG CÔNG TRÌNH",
        "ĐG Vật tư",
        "ĐG Nhân công",
        "ĐG Máy",
        "BẢNG BÁO GIÁ THEO m² XÂY DỰNG QUY ĐỔI",
        "TỔNG HỢP HAO PHÍ VẬT TƯ, NGÀY CÔNG & CA MÁY",
        "AE.22213",
    ):
        assert tok in w_txt, f"Thiếu '{tok}' trong file Word báo giá Xây mới"

    x_bytes = export_site_management_excel_bytes(info)
    wb = load_workbook(io.BytesIO(x_bytes))
    assert "2_BaoGia_Tho_HoanThien" in wb.sheetnames
    assert "2b_BaoGia_Theo_m2" in wb.sheetnames
    assert "2c_DinhMuc_VatTu_Cong" in wb.sheetnames
    ws2_hdr = [wb["2_BaoGia_Tho_HoanThien"].cell(1, c).value for c in range(1, 21)]
    assert "ĐG Vật tư (VNĐ)" in ws2_hdr and "ĐG Nhân công (VNĐ)" in ws2_hdr and "Mã ĐM" in ws2_hdr
    assert wb["2b_BaoGia_Theo_m2"].max_row >= 6
    assert wb["2c_DinhMuc_VatTu_Cong"].max_row >= 10

    z_bytes = export_site_management_zip_bytes(info, slug="NhaPhoPro")
    with zipfile.ZipFile(io.BytesIO(z_bytes), "r") as zf:
        assert any(name.startswith("01_BangBaoGia_") for name in zf.namelist())


def test_dot44c_export_renovation_word_has_demolition_and_strengthening_phases():
    """Báo giá Sửa chữa – Cải tạo xuất Word đúng tiêu đề cải tạo và đủ giai đoạn Phá dỡ / Gia cố / Hoàn thiện."""
    info = ProjectInfo()
    info.ensure_story_layouts()
    sm = info.site_management
    sm.mode = "standalone"
    sm.quote_project_type = QUOTE_PROJECT_TYPES[1]
    sm.quote_condition_factor = 1.12
    sm.quote_condition_label = "Hẻm nhỏ (< 2.5m) / khu dân cư đông đúc"
    pf = resolve_effective_site_profile(info)
    sm.quote_items = generate_renovation_quote_items(pf)

    w_bytes = export_quotation_word_bytes(info)
    w_txt = _docx_all_text(w_bytes)
    for tok in (
        "BẢNG BÁO GIÁ THI CÔNG SỬA CHỮA – CẢI TẠO CÔNG TRÌNH",
        "PHÁ DỠ & CHUẨN BỊ",
        "GIA CỐ & CẢI TẠO",
        "PHẦN HOÀN THIỆN",
        "SC.07",
        "SC.08",
    ):
        assert tok in w_txt, f"Thiếu '{tok}' trong file Word báo giá Sửa chữa – Cải tạo"
