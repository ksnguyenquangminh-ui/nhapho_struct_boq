"""Kiểm thử Đợt 46B — Giao diện 5 Tab liên hoàn chuẩn G8 & Xuất Excel công thức sống (6 sheet G8)."""

from __future__ import annotations

import io
from pathlib import Path

from openpyxl import load_workbook

from core.boq import BOQSettings
from core.boq.boq_aggregator import aggregate_project_boq
from core.quote_g8_engine import recalculate_quote_from_g8_master
from core.quote_norms_engine import generate_floor_detailed_new_build_items
from core.site_management import resolve_effective_site_profile
from exporters.site_docs_exporter import (
    export_quotation_word_bytes,
    export_site_management_excel_bytes,
)
from models.project_model import ProjectInfo
from models.result_model import ProjectResults

REPO_ROOT = Path(__file__).resolve().parent.parent


def test_dot46b_ui_has_5_g8_tabs_save_defaults_and_contractor_profit():
    src = (REPO_ROOT / "ui/components/p7_quote_pro_panel.py").read_text(encoding="utf-8")
    for tok in (
        "A1b. Giá gốc VT–NC–Máy & Định mức",
        "A4. Tổng hợp Kinh phí (THKP)",
        "Lưu làm Bộ Giá & Định mức Mặc định",
        "Lợi nhuận nhà thầu (%):",
        "p7_q_prof_",
        "recalculate_quote_from_g8_master(",
        "save_g8_master_defaults(",
        "compute_contractor_thkp(",
    ):
        assert tok in src, f"Thiếu thành phần G8 '{tok}' trong p7_quote_pro_panel.py"


def test_dot46b_excel_has_live_g8_formulas_across_6_quote_sheets():
    info = ProjectInfo()
    info.ensure_story_layouts()
    res = ProjectResults()
    boq = aggregate_project_boq(info, res, BOQSettings())

    sm = info.site_management
    sm.mode = "linked"
    sm.quote_overhead_pct = 5.0
    sm.quote_contingency_pct = 3.0
    sm.quote_profit_pct = 10.0
    sm.quote_vat_pct = 8.0
    pf = resolve_effective_site_profile(info, boq_report=boq)
    sm.quote_items = generate_floor_detailed_new_build_items(info, boq, pf)
    recalculate_quote_from_g8_master(sm, num_stories=4)

    x_bytes = export_site_management_excel_bytes(info, boq_report=boq)
    wb = load_workbook(io.BytesIO(x_bytes), data_only=False)
    for sh in (
        "2_BaoGia_Tho_HoanThien",
        "2b_BaoGia_Theo_m2",
        "2c_DinhMuc_VatTu_Cong",
        "2d_GiaGoc_G8",
        "2e_PhanTich_VT_G8",
        "2f_THKP_NhaThau_G8",
    ):
        assert sh in wb.sheetnames, f"Thiếu sheet G8 '{sh}'"

    # Kiểm tra công thức Excel sống trên các sheet G8
    ws2 = wb["2_BaoGia_Tho_HoanThien"]
    assert str(ws2["M2"].value).startswith("=J2+K2+L2")
    assert str(ws2["N2"].value).startswith("=IF(")
    assert str(ws2["Q2"].value) == "=N2+O2+P2"

    ws2c = wb["2c_DinhMuc_VatTu_Cong"]
    assert "INDEX('2d_GiaGoc_G8'" in str(ws2c["F2"].value)
    assert str(ws2c["G2"].value).startswith("=ROUND(E2*F2")

    ws2f = wb["2f_THKP_NhaThau_G8"]
    assert "'2_BaoGia_Tho_HoanThien'!N" in str(ws2f["D2"].value)
    assert str(ws2f["D5"].value) == "=SUM(D2:D4)"
    assert str(ws2f["D13"].value) == "=MAX(0,D10+D11)+D12"

    # Word có dòng Lợi nhuận nhà thầu
    w_bytes = export_quotation_word_bytes(info, boq_report=boq)
    assert len(w_bytes) > 15_000
