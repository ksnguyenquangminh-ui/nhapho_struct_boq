"""Kiểm thử hồi quy Đợt 56C: Liên kết Khung Zamil, BOQ Thép, Xuất Word 12pt / Excel / AutoCAD DXF / ZIP & E2E 6 bước."""

from __future__ import annotations

import ast
import io
import zipfile
from pathlib import Path

import docx
import ezdxf
from openpyxl import load_workbook
from streamlit.testing.v1 import AppTest

from core.steel.zamil_connections_boq import build_zamil_connections_and_boq
from exporters.steel_zamil_exporters import export_zamil_zip_bundle
from models.project_model import ProjectInfo
from models.steel_zamil_model import SteelZamilConfig

APP_FILE = Path(__file__).resolve().parents[1] / "app.py"


def test_dot56c_connections_and_boq_1span_and_2span():
    """Thiết kế 3 liên kết Chân cột / Nách / Đỉnh và BOQ thép hợp lý cho cả 1 nhịp (Khớp) & 2 nhịp (Ngàm)."""
    info1 = ProjectInfo(project_name="Nhà xưởng Zamil 1 nhịp 24x48", wind_zone="II", terrain_category="B")
    info1.steel_zamil = SteelZamilConfig(num_spans=1, span_m=24.0, eave_height_m=8.0, base_support="Khớp", num_bays=8, bay_spacing_m=6.0)
    cb1 = build_zamil_connections_and_boq(info1)
    assert cb1["base_conn"]["bolt_qty"] == 4
    assert cb1["eave_conn"]["bolt_qty"] >= 10
    assert cb1["ridge_conn"]["bolt_qty"] >= 8
    assert 15.0 <= cb1["kpi"]["total_kg_per_m2"] <= 80.0
    assert cb1["kpi"]["roof_sheet_m2"] > 1000.0

    info2 = ProjectInfo(project_name="Nhà xưởng Zamil 2 nhịp 40x60", wind_zone="III", terrain_category="B")
    info2.steel_zamil = SteelZamilConfig(num_spans=2, span_m=20.0, eave_height_m=9.0, base_support="Ngàm", num_bays=10, bay_spacing_m=6.0)
    cb2 = build_zamil_connections_and_boq(info2)
    assert cb2["base_conn"]["bolt_qty"] == 8
    assert cb2["kpi"]["total_steel_kg"] > cb1["kpi"]["total_steel_kg"]


def test_dot56c_word_12pt_excel_formulas_dxf_3sheets_and_zip():
    """Xuất trọn bộ Word 12pt, Excel có công thức SUM, AutoCAD DXF 3 tờ A3 (KT-01..KT-03) và gói ZIP."""
    info = ProjectInfo(project_name="Nhà xưởng Test 56C", location="TP. Hồ Chí Minh", wind_zone="II", terrain_category="B")
    info.steel_zamil = SteelZamilConfig(num_spans=1, span_m=24.0, eave_height_m=8.0, base_support="Ngàm")
    bundle = export_zamil_zip_bundle(info)

    # 1. Word 12pt
    wdoc = docx.Document(io.BytesIO(bundle["word_bytes"]))
    full_txt = "\n".join(p.text for p in wdoc.paragraphs)
    assert "KHUNG THÉP TIỀN CHẾ (ZAMIL)" in full_txt
    assert "TCVN 5575:2024" in full_txt
    assert "CHƯƠNG 5. THIẾT KẾ LIÊN KẾT" in full_txt
    for p in wdoc.paragraphs:
        for r in p.runs:
            if r.text.strip() and r.font.size is not None:
                assert r.font.size.pt >= 12.0, f"Phát hiện cỡ chữ < 12pt: {r.font.size.pt}"

    # 2. Excel 4 sheet + công thức SUM
    wb = load_workbook(io.BytesIO(bundle["excel_bytes"]), data_only=False)
    assert wb.sheetnames == ["01_Tong_hop_Zamil", "02_Noi_luc_Kiem_tra", "03_Lien_ket", "04_BOQ_Thep_Ton"]
    ws4 = wb["04_BOQ_Thep_Ton"]
    formulas = [str(cell.value or "") for row in ws4.iter_rows() for cell in row]
    assert any("=SUM(" in f for f in formulas)

    # 3. AutoCAD DXF 3 tờ A3
    ddoc = ezdxf.read(io.StringIO(bundle["dxf_bytes"].decode("utf-8", errors="ignore")))
    texts = " ".join(e.dxf.text for e in ddoc.modelspace().query("TEXT"))
    assert "MẶT ĐỨNG KHUNG ZAMIL ĐIỂN HÌNH" in texts
    assert "CHI TIẾT CHÂN CỘT" in texts
    assert "CHI TIẾT NÚT NÁCH KHUNG" in texts
    assert "CHI TIẾT NÚT ĐỈNH KÈO" in texts

    # 4. Gói ZIP đủ 3 định dạng
    with zipfile.ZipFile(io.BytesIO(bundle["zip_bytes"]), "r") as zf:
        names = zf.namelist()
        assert any(n.endswith(".docx") for n in names)
        assert any(n.endswith(".xlsx") for n in names)
        assert any(n.endswith(".dxf") for n in names)


def test_dot56c_e2e_zamil_steps_5_and_6_and_widget_help():
    """E2E: Chạy thẳng tới Bước 5 (Liên kết & BOQ) và Bước 6 (Xuất Hồ sơ Khung Zamil) sạch 0 lỗi + đủ help=."""
    at = AppTest.from_file(str(APP_FILE), default_timeout=90.0).run(timeout=90.0)
    assert not at.exception

    next(b for b in at.button if b.key == "home_enter_steel_btn_0").click().run(timeout=90.0)
    next(b for b in at.button if b.key == "steel_enter_zamil_0").click().run(timeout=90.0)

    # Nhảy sang Bước 5
    next(b for b in at.button if b.key == "zamil_top_step_4_0").click().run(timeout=90.0)
    assert not at.exception
    assert any(s.key == "zm_s5_anchor_grade_0" for s in at.selectbox)

    # Sang Bước 6
    next(b for b in at.button if b.key == "zamil_next_to_step6_0").click().run(timeout=90.0)
    assert not at.exception

    widget_names = {"button", "download_button", "selectbox", "radio", "number_input", "text_input", "checkbox"}
    tree = ast.parse(Path("ui/components/steel_zamil_step5_6.py").read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in widget_names:
            kw_names = {kw.arg for kw in node.keywords}
            assert "help" in kw_names, f"steel_zamil_step5_6.py:L{node.lineno} thiếu help="
