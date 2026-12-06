"""Kiểm thử Đợt 50A: Khóa đồng bộ Báo giá G8 <-> Hợp đồng Word/UI, Nhân bản HM/Tầng & Import Excel (.xlsx)."""

from __future__ import annotations

import io
from pathlib import Path

from docx import Document

from core.quote_norms_engine import compute_detailed_quote_breakdown
from exporters.site_contract_word_exporter import export_construction_contract_word_bytes
from models.project_model import ProjectInfo
from ui.components.p7_quote_library_dialogs import (
    append_norms_with_quantities,
    build_quote_excel_import_template_bytes,
    clone_floor_zone_items,
    import_quote_items_from_excel_bytes,
)

REPO_ROOT = Path(__file__).resolve().parent.parent


def _docx_all_text(raw_bytes: bytes) -> str:
    doc = Document(io.BytesIO(raw_bytes))
    parts = [p.text for p in doc.paragraphs]
    for tbl in doc.tables:
        for row in tbl.rows:
            for cell in row.cells:
                parts.append(cell.text)
    return "\n".join(parts)


def test_dot50a_contract_word_and_ui_sync_g8_thkp_and_exclude_unchecked_items() -> None:
    """Hợp đồng Word & UI phải khớp 100% Tổng G8 (gồm CP chung, Dự phòng, Lợi nhuận, VAT), ẩn mục bỏ tích & in Diễn giải KL."""
    tab_src = (REPO_ROOT / "ui/components/p7_quote_contract_tab.py").read_text(encoding="utf-8")
    assert "compute_detailed_quote_breakdown(" in tab_src

    info = ProjectInfo(project_name="Nhà phố 50A Đồng Bộ Hợp Đồng")
    sm = info.site_management
    sm.mode = "standalone"
    sm.quote_condition_factor = 1.05
    sm.quote_overhead_pct = 5.0
    sm.quote_contingency_pct = 3.0
    sm.quote_profit_pct = 10.0
    sm.quote_discount_vnd = 10_000_000.0
    sm.quote_vat_pct = 8.0

    created, warns = append_norms_with_quantities(
        sm,
        [
            {"norm_code": "NG-BTP-B225", "qty_formula": "5*12*0.12", "floor_zone": "Tầng 1"},
            {"norm_code": "AE.22213", "qty_formula": "2*(4.5+12)*3.4", "floor_zone": "Tầng 2"},
            {"norm_code": "NG-BTC-LOT", "qty": 10.0, "floor_zone": "Móng & Phần ngầm"},
        ],
        num_stories=4,
    )
    assert warns == []
    assert len(created) == 3

    # Bỏ tích dòng thứ 3 -> không được xuất hiện trong Phụ lục 01 Hợp đồng
    created[2].item_name = "MỤC BỎ TÍCH KHÔNG IN HỢP ĐỒNG"
    created[2].included = False

    bd = compute_detailed_quote_breakdown(sm, total_floor_area_m2=240.0)
    sm.contract.original_value_vnd = float(bd["grand_total_vnd"])

    ct_bytes = export_construction_contract_word_bytes(info)
    ct_txt = _docx_all_text(ct_bytes)

    assert "MỤC BỎ TÍCH KHÔNG IN HỢP ĐỒNG" not in ct_txt
    assert "khớp 100% giá trị Hợp đồng tại Điều 4.1" in ct_txt
    assert "Lợi nhuận nhà thầu" in ct_txt
    assert "Diễn giải KL: 5*12*0.12" in ct_txt
    assert "Cộng Tầng 1" in ct_txt and "Cộng Tầng 2" in ct_txt


def test_dot50a_clone_floor_zone_preserves_formula_and_applies_high_floor_uplift() -> None:
    """Nhân bản Tầng 2 -> Tầng 3, Tầng 4 giữ công thức Diễn giải KL và tự tăng phụ cấp nhân công tầng cao."""
    info = ProjectInfo(project_name="Nhà phố 5 tầng Nhân bản")
    sm = info.site_management
    sm.mode = "standalone"
    sm.quote_high_floor_pct = 10.0

    created, _ = append_norms_with_quantities(
        sm,
        [{"norm_code": "AE.22213", "qty_formula": "2*(5+12)*3.4", "floor_zone": "Tầng 2"}],
        num_stories=5,
    )
    assert len(created) == 1
    lab_t2 = created[0].labor_unit_price_vnd

    cloned = clone_floor_zone_items(sm, "Tầng 2", ["Tầng 3", "Tầng 4"], num_stories=5)
    assert len(cloned) == 2
    assert [c.floor_zone for c in cloned] == ["Tầng 3", "Tầng 4"]
    assert all(c.qty_formula == "2*(5+12)*3.4" for c in cloned)
    assert cloned[0].labor_unit_price_vnd > lab_t2
    assert cloned[1].labor_unit_price_vnd >= cloned[0].labor_unit_price_vnd


def test_dot50a_excel_template_and_import_roundtrip() -> None:
    """Tạo file Excel mẫu -> Nạp lại tự tính Diễn giải KL, tự chiết tính G8 cho Mã ĐM và giữ giá khoán tay."""
    info = ProjectInfo(project_name="Nhập Excel 50A")
    sm = info.site_management
    sm.mode = "standalone"

    tpl_bytes = build_quote_excel_import_template_bytes()
    assert len(tpl_bytes) > 3_000

    imported, warns = import_quote_items_from_excel_bytes(tpl_bytes, sm, num_stories=4, replace_existing=True)
    assert warns == []
    assert len(imported) == 3

    # Dòng 1 & 2 có mã định mức, không nhập giá tay -> tự chiết tính G8 và tính sống Diễn giải KL
    assert imported[0].norm_code == "NG-BTP-B225"
    assert imported[0].price_mode == "auto_g8"
    assert abs(imported[0].base_qty - 7.2) < 1e-6
    assert imported[0].total_vnd > 0

    assert imported[1].norm_code == "AE.22213"
    assert abs(imported[1].base_qty - 104.28) < 1e-6
    assert imported[1].price_mode == "auto_g8"

    # Dòng 3 không mã ĐM, có giá khoán tay -> giữ nguyên manual & đúng tổng giá
    assert imported[2].price_mode == "manual"
    assert abs(imported[2].base_qty - 4.5) < 1e-6
    assert abs(imported[2].effective_unit_price_vnd - 5_000_000.0) < 1.0
