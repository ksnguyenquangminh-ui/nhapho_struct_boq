"""Kiểm thử hồi quy Đợt 57C: Liên kết Nhà phố Khung thép, BOQ Thép/Deck/Stud, Xuất Word 12pt / Excel / DXF / ZIP & E2E 6 bước."""

from __future__ import annotations

import ast
import io
import zipfile
from pathlib import Path

import docx
import ezdxf
from openpyxl import load_workbook
from streamlit.testing.v1 import AppTest

from core.steel.townhouse_connections_boq import build_steel_townhouse_connections_and_boq
from exporters.steel_townhouse_exporters import export_steel_townhouse_zip_bundle
from models.project_model import ProjectInfo
from models.steel_townhouse_model import SteelTownhouseConfig

APP_FILE = Path(__file__).resolve().parents[1] / "app.py"


def test_dot57c_connections_and_boq_1bay_and_2bay():
    """Thiết kế 4 liên kết điển hình & BOQ Thép/Deck/Stud hợp lý cho nhà phố 4 tầng (1 nhịp) & 6 tầng (2 nhịp)."""
    info1 = ProjectInfo(project_name="Nhà phố Thép 4 tầng 5x13.5m", wind_zone="II", terrain_category="C")
    info1.steel_townhouse = SteelTownhouseConfig(num_stories=4, width_x_m=5.0, num_bays_x=1, bay_y_m=4.5, num_bays_y=3, base_support="Ngàm")
    cb1 = build_steel_townhouse_connections_and_boq(info1)
    assert len(cb1["connections"]) == 4
    assert cb1["base_conn"]["bolt_qty"] == 8
    assert cb1["kpi"]["qty_studs"] > 100
    assert 20.0 <= cb1["kpi"]["frame_kg_per_m2"] <= 95.0
    assert cb1["kpi"]["deck_conc_m3"] > 15.0

    info2 = ProjectInfo(project_name="Nhà phố Thép 6 tầng 9x15m", wind_zone="II", terrain_category="C")
    info2.steel_townhouse = SteelTownhouseConfig(num_stories=6, width_x_m=9.0, num_bays_x=2, bay_y_m=5.0, num_bays_y=3, base_support="Khớp", is_composite=False)
    cb2 = build_steel_townhouse_connections_and_boq(info2)
    assert cb2["base_conn"]["bolt_qty"] == 4
    assert cb2["kpi"]["qty_studs"] == 0
    assert cb2["kpi"]["frame_steel_kg"] > cb1["kpi"]["frame_steel_kg"]


def test_dot57c_word_12pt_excel_sum_dxf_3sheets_and_zip():
    """Xuất trọn bộ Word 12pt, Excel 4 sheet có =SUM(, AutoCAD DXF 3 tờ A3 (KT-01..KT-03) và gói ZIP."""
    info = ProjectInfo(project_name="Nhà phố Thép Test 57C", location="TP. Hồ Chí Minh", wind_zone="II", terrain_category="C")
    bundle = export_steel_townhouse_zip_bundle(info)

    # 1. Word 12pt
    wdoc = docx.Document(io.BytesIO(bundle["word_bytes"]))
    full_txt = "\n".join(p.text for p in wdoc.paragraphs)
    assert "NHÀ PHỐ KHUNG THÉP & SÀN DECK" in full_txt
    assert "TCVN 5575:2024" in full_txt
    assert "CHƯƠNG 5. THIẾT KẾ LIÊN KẾT" in full_txt
    for p in wdoc.paragraphs:
        for r in p.runs:
            if r.text.strip() and r.font.size is not None:
                assert r.font.size.pt >= 12.0, f"Phát hiện cỡ chữ < 12pt: {r.font.size.pt}"

    # 2. Excel 4 sheet + công thức SUM
    wb = load_workbook(io.BytesIO(bundle["excel_bytes"]), data_only=False)
    assert wb.sheetnames == ["01_Tong_hop_NhaPhoThep", "02_Kiem_tra_Cau_kien", "03_Lien_ket", "04_BOQ_Thep_Deck"]
    ws4 = wb["04_BOQ_Thep_Deck"]
    formulas = [str(cell.value or "") for row in ws4.iter_rows() for cell in row]
    assert any("=SUM(" in f for f in formulas)

    # 3. AutoCAD DXF 3 tờ A3
    ddoc = ezdxf.read(io.StringIO(bundle["dxf_bytes"].decode("utf-8", errors="ignore")))
    texts = " ".join(e.dxf.text for e in ddoc.modelspace().query("TEXT"))
    assert "MẶT ĐỨNG KHUNG THÉP NHÀ PHỐ NHIỀU TẦNG" in texts
    assert "CHI TIẾT CHÂN CỘT THÉP" in texts
    assert "CHI TIẾT NÚT KHUNG DẦM" in texts
    assert "CHI TIẾT SÀN DECK & ĐINH STUD" in texts

    # 4. Gói ZIP đủ 3 định dạng
    with zipfile.ZipFile(io.BytesIO(bundle["zip_bytes"]), "r") as zf:
        names = zf.namelist()
        assert any(n.endswith(".docx") for n in names)
        assert any(n.endswith(".xlsx") for n in names)
        assert any(n.endswith(".dxf") for n in names)


def test_dot57c_e2e_steel_townhouse_steps_5_and_6_and_widget_help():
    """E2E: Chạy thẳng tới Bước 5 (Liên kết & BOQ) và Bước 6 (Xuất Hồ sơ Nhà phố Khung thép) sạch 0 lỗi + đủ help=."""
    at = AppTest.from_file(str(APP_FILE), default_timeout=90.0).run(timeout=90.0)
    assert not at.exception

    next(b for b in at.button if b.key == "home_enter_steel_btn_0").click().run(timeout=90.0)
    next(b for b in at.button if b.key == "steel_enter_multi_0").click().run(timeout=90.0)

    next(b for b in at.button if b.key == "multi_top_step_4_0").click().run(timeout=90.0)
    assert not at.exception
    assert any(s.key == "st_s5_anchor_grade_0" for s in at.selectbox)

    next(b for b in at.button if b.key == "multi_next_to_step6_0").click().run(timeout=90.0)
    assert not at.exception

    widget_names = {"button", "download_button", "selectbox", "radio", "number_input", "text_input", "checkbox"}
    tree = ast.parse(Path("ui/components/steel_townhouse_step5_6.py").read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in widget_names:
            kw_names = {kw.arg for kw in node.keywords}
            assert "help" in kw_names, f"steel_townhouse_step5_6.py:L{node.lineno} thiếu help="
