"""Kiểm thử Đợt 45B — Bảng nhập trực tiếp 9 cột gọn, cập nhật giá hàng loạt mọi tầng & Xuất Word/Excel theo từng tầng."""

from __future__ import annotations

import io
from pathlib import Path

from docx import Document
from openpyxl import load_workbook

from core.boq import BOQSettings
from core.boq.boq_aggregator import aggregate_project_boq
from core.quote_norms_engine import generate_floor_detailed_new_build_items
from core.site_management import resolve_effective_site_profile
from exporters.site_docs_exporter import (
    export_quotation_word_bytes,
    export_site_management_excel_bytes,
)
from models.project_model import ProjectInfo
from models.result_model import ProjectResults

REPO_ROOT = Path(__file__).resolve().parent.parent


def _docx_all_text(raw_bytes: bytes) -> str:
    doc = Document(io.BytesIO(raw_bytes))
    parts = [p.text for p in doc.paragraphs]
    for tbl in doc.tables:
        for row in tbl.rows:
            for cell in row.cells:
                parts.append(cell.text)
    return "\n".join(parts)


def test_dot45b_ui_uses_compact_data_editor_filters_and_bulk_updater():
    src = (REPO_ROOT / "ui/components/p7_quote_pro_panel.py").read_text(encoding="utf-8")
    for tok in (
        "st.data_editor(",
        "Lọc theo Tầng / Khu vực:",
        "Lọc theo Nhóm công tác:",
        "Hiện cột Mã ĐM, Hệ số & Định mức",
        "Cập nhật nhanh Đơn giá hàng loạt",
        "generate_floor_detailed_new_build_items(",
        "generate_floor_detailed_renovation_items(",
        "quote_show_split_in_export",
    ):
        assert tok in src, f"Thiếu tính năng '{tok}' trong ui/components/p7_quote_pro_panel.py"


def test_dot45b_word_and_excel_floor_grouping_excluded_filter_and_merged_price_mode():
    """Word nhóm dòng theo từng tầng kèm cộng con, ẩn mục bỏ tích, hỗ trợ chế độ gộp 1 cột Đơn giá gửi Khách hàng; Excel có cột Tầng."""
    info = ProjectInfo()
    info.ensure_story_layouts()
    res = ProjectResults()
    boq = aggregate_project_boq(info, res, BOQSettings())

    sm = info.site_management
    sm.mode = "linked"
    pf = resolve_effective_site_profile(info, boq_report=boq)
    sm.quote_items = generate_floor_detailed_new_build_items(info, boq, pf)

    # Tạm bỏ tích 1 dòng riêng biệt để kiểm chứng bản in Word không hiển thị dòng bỏ tích
    hidden_item = sm.quote_items[0]
    hidden_item.item_name = "HẠNG MỤC BỎ TÍCH KIỂM THỬ"
    hidden_item.included = False

    # 1. Chế độ tách VT/NC/Máy (mặc định)
    sm.quote_show_split_in_export = True
    w_split = _docx_all_text(export_quotation_word_bytes(info, boq_report=boq))
    assert "HẠNG MỤC BỎ TÍCH KIỂM THỬ" not in w_split
    assert "Cộng Tầng 1" in w_split
    assert "TỔNG HỢP CHI PHÍ TRỰC TIẾP THEO TỪNG TẦNG / KHU VỰC" in w_split
    assert "ĐG Vật tư" in w_split and "ĐG Nhân công" in w_split

    # 2. Chế độ gộp 1 cột Đơn giá gửi Khách hàng
    sm.quote_show_split_in_export = False
    w_merged = _docx_all_text(export_quotation_word_bytes(info, boq_report=boq))
    assert "Đơn giá (đ)" in w_merged
    assert "ĐG Vật tư" not in w_merged
    assert "Cộng Tầng 1" in w_merged

    # 3. Excel có cột Tầng / Khu vực và Tính giá
    wb = load_workbook(io.BytesIO(export_site_management_excel_bytes(info, boq_report=boq)))
    ws2 = wb["2_BaoGia_Tho_HoanThien"]
    hdrs = [ws2.cell(1, c).value for c in range(1, 21)]
    assert "Tầng / Khu vực" in hdrs and "Tính giá" in hdrs
    assert "ĐG Vật tư (VNĐ)" in hdrs and "ĐG Nhân công (VNĐ)" in hdrs and "Mã ĐM" in hdrs
