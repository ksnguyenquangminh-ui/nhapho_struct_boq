"""Kiểm thử hồi quy Đợt 67: Khái toán/Báo giá Đơn giá Nhà Thép (.xlsx công thức sống) & Chứng chỉ Kiểm chuẩn QA/QC trên UI."""

from __future__ import annotations

import ast
import io
from pathlib import Path

import docx
from openpyxl import load_workbook
from streamlit.testing.v1 import AppTest

from core.steel.steel_accuracy_benchmark import run_full_accuracy_verification_suite
from core.steel.steel_cost_estimate import (
    build_steel_cost_estimate,
    export_steel_quotation_excel_bytes,
    export_verification_certificate_docx_bytes,
)
from core.steel.townhouse_connections_boq import build_steel_townhouse_connections_and_boq
from core.steel.zamil_connections_boq import build_zamil_connections_and_boq
from models.project_model import ProjectInfo

APP_FILE = Path(__file__).resolve().parents[1] / "app.py"


def test_dot67_steel_cost_estimate_formulas_and_verification_certificate_docx():
    """Khái toán Zamil & Nhà phố Thép tính đúng thành tiền/VAT, xuất Excel công thức sống & Chứng chỉ Kiểm chuẩn .docx 12pt."""
    info = ProjectInfo(project_name="Dự án Thép Đợt 67", location="TP. Hồ Chí Minh", wind_zone="II", terrain_category="B")

    # 1. Zamil Cost Estimate + Custom Unit Price + Excel Formulas
    z_cb = build_zamil_connections_and_boq(info)
    est_z = build_steel_cost_estimate(z_cb, floor_area_m2=1152.0, vat_pct=8.0, kind="zamil")
    assert len(est_z["rows"]) >= 8
    assert all(r["Đơn giá (VNĐ)"] > 0 for r in est_z["rows"])
    assert est_z["vat_vnd"] == round(est_z["subtotal_vnd"] * 0.08)
    assert est_z["grand_total_vnd"] == est_z["subtotal_vnd"] + est_z["vat_vnd"]
    assert est_z["unit_cost_per_m2_vnd"] > 500_000

    # Đổi đơn giá dòng 1 tăng thêm 10.000 đ/kg -> tổng tiền phải tăng tương ứng
    est_z_hi = build_steel_cost_estimate(z_cb, floor_area_m2=1152.0, custom_prices={1: est_z["rows"][0]["Đơn giá (VNĐ)"] + 10_000}, vat_pct=10.0)
    assert est_z_hi["grand_total_vnd"] > est_z["grand_total_vnd"]

    xl_bytes = export_steel_quotation_excel_bytes(info, est_z)
    wb = load_workbook(io.BytesIO(xl_bytes), data_only=False)
    ws = wb["BaoGia_KetCauThep"]
    formulas = [str(cell.value) for row in ws.iter_rows() for cell in row if isinstance(cell.value, str) and cell.value.startswith("=")]
    assert any("SUM(" in f for f in formulas)
    assert any("ROUND(E6*F6,0)" in f for f in formulas)

    # 2. Townhouse Steel Cost Estimate
    t_cb = build_steel_townhouse_connections_and_boq(info)
    est_t = build_steel_cost_estimate(t_cb, floor_area_m2=360.0, vat_pct=8.0, kind="townhouse_steel")
    assert len(est_t["rows"]) >= 10 and est_t["grand_total_vnd"] > 500_000_000

    # 3. Verification Certificate DOCX (19 tiêu chí + Times New Roman 12pt)
    rep = run_full_accuracy_verification_suite()
    cert_bytes = export_verification_certificate_docx_bytes(info, rep)
    cdoc = docx.Document(io.BytesIO(cert_bytes))
    full_txt = "\n".join(p.text for p in cdoc.paragraphs)
    assert "CHỨNG CHỈ KIỂM CHUẨN ĐỘ CHÍNH XÁC" in full_txt
    assert f"{rep['passed_checks']}/{rep['total_checks']}" in full_txt
    assert len(cdoc.tables) == 1 and len(cdoc.tables[0].rows) == rep["total_checks"] + 1


def test_dot67_e2e_step5_quotation_and_step6_verification_ui_and_help():
    """E2E: Bước 5 có Khái toán/Báo giá, Bước 6 có Chứng chỉ Kiểm chuẩn 19/19 trên cả 2 nhánh Nhà Thép & 100% help=."""
    at = AppTest.from_file(str(APP_FILE), default_timeout=90.0).run(timeout=90.0)
    assert not at.exception

    next(b for b in at.button if b.key == "home_enter_steel_btn_0").click().run(timeout=90.0)
    next(b for b in at.button if b.key == "steel_enter_zamil_0").click().run(timeout=90.0)
    next(b for b in at.button if b.key == "zamil_top_step_4_0").click().run(timeout=90.0)
    assert not at.exception
    assert any(sb.key == "zm_s5_vat_0" for sb in at.selectbox)

    next(b for b in at.button if b.key == "zamil_top_step_5_0").click().run(timeout=90.0)
    assert not at.exception
    assert any("Chứng chỉ Kiểm chuẩn Độ chính xác" in e.label for e in at.expander)

    next(b for b in at.button if b.key == "sb_steel_sub_multi").click().run(timeout=90.0)
    next(b for b in at.button if b.key == "multi_top_step_4_0").click().run(timeout=90.0)
    assert not at.exception
    assert any(sb.key == "st_s5_vat_0" for sb in at.selectbox)

    next(b for b in at.button if b.key == "multi_top_step_5_0").click().run(timeout=90.0)
    assert not at.exception
    assert any("Chứng chỉ Kiểm chuẩn Độ chính xác" in e.label for e in at.expander)

    widget_names = {"button", "download_button", "selectbox", "radio", "number_input", "text_input", "checkbox"}
    for rel in ("ui/components/steel_zamil_step5_6.py", "ui/components/steel_townhouse_step5_6.py"):
        tree = ast.parse(Path(rel).read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in widget_names:
                kw_names = {kw.arg for kw in node.keywords}
                assert "help" in kw_names, f"{rel}:L{node.lineno} thiếu help="
