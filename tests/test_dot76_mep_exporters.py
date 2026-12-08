"""Kiểm thử Đợt 76: Bộ xuất Hồ sơ Kỹ thuật MEP (AutoCAD DXF, Excel BOQ, Word 12.0pt, PDF 12.0pt & ZIP)."""

from __future__ import annotations

import ast
import io
import zipfile
from pathlib import Path

import ezdxf
from docx import Document
from openpyxl import load_workbook
from streamlit.testing.v1 import AppTest

from core.mep import build_mep_input_standalone, run_full_mep_design
from exporters.mep_dxf_exporter import MEP_DXF_LAYERS, export_mep_dxf_bytes
from exporters.mep_excel_exporter import export_mep_excel_bytes
from exporters.mep_word_pdf_exporter import (
    UNIFORM_FONT_PT,
    export_mep_full_zip_bytes,
    export_mep_pdf_bytes,
    export_mep_word_bytes,
)
from models.project_model import ProjectInfo

ROOT = Path(__file__).resolve().parents[1]
APP_FILE = ROOT / "app.py"


def _build_sample_mep():
    info = ProjectInfo()
    info.project_name = "Nhà phố 4 tầng MEP Đợt 76"
    info.client_name = "Ông Nguyễn Văn A"
    mep_in = build_mep_input_standalone(
        project_name=info.project_name,
        width_m=5.0,
        length_m=16.0,
        num_stories=4,
        has_basement=True,
        has_elevator=True,
    )
    return info, run_full_mep_design(mep_in)


def test_dot76_mep_dxf_layers_and_entities() -> None:
    """DXF MEP nạp sạch qua ezdxf, đủ 15 Layer chuẩn và đầy đủ thực thể 4 bản vẽ."""
    info, full = _build_sample_mep()
    dxf_bytes = export_mep_dxf_bytes(full, info=info)
    assert len(dxf_bytes) > 15_000

    doc = ezdxf.read(io.StringIO(dxf_bytes.decode("utf-8")))
    layer_names = {lay.dxf.name for lay in doc.layers}
    for req_layer in MEP_DXF_LAYERS:
        assert req_layer in layer_names, f"Thiếu layer DXF: {req_layer}"
    assert len(list(doc.modelspace())) >= 100


def test_dot76_mep_word_strict_12pt_and_pdf_multipage() -> None:
    """Word MEP đồng nhất 100% cỡ chữ 12.0pt; PDF MEP hợp lệ và nhiều trang."""
    info, full = _build_sample_mep()
    word_b = export_mep_word_bytes(full, info=info)
    assert len(word_b) > 25_000

    doc = Document(io.BytesIO(word_b))
    assert doc.styles["Normal"].font.size.pt == UNIFORM_FONT_PT
    assert len(doc.tables) >= 4
    for p in doc.paragraphs:
        for r in p.runs:
            if r.font.size is not None:
                assert abs(r.font.size.pt - 12.0) < 1e-6
    for t in doc.tables:
        for row in t.rows:
            for cell in row.cells:
                for p in cell.paragraphs:
                    for r in p.runs:
                        if r.font.size is not None:
                            assert abs(r.font.size.pt - 12.0) < 1e-6

    pdf_b = export_mep_pdf_bytes(full, info=info)
    assert pdf_b.startswith(b"%PDF-")
    assert len(pdf_b) > 25_000
    assert pdf_b.count(b"/Type /Page") >= 2


def test_dot76_mep_excel_and_zip_bundle() -> None:
    """Excel MEP đủ 4 sheet + công thức BOQ; ZIP gom đủ 4 định dạng."""
    info, full = _build_sample_mep()
    xl_b = export_mep_excel_bytes(full, info=info)
    wb = load_workbook(io.BytesIO(xl_b))
    assert wb.sheetnames == [
        "1_TongHop_KPI_QA",
        "2_Dien_ChieuSang_LoDay",
        "3_Cap_Thoat_Nuoc",
        "4_BOQ_DuToan_MEP",
    ]
    ws_boq = wb["4_BOQ_DuToan_MEP"]
    last_formula = str(ws_boq.cell(row=ws_boq.max_row, column=8).value or "")
    assert last_formula.startswith("=SUM(H2:H")

    zip_b, bundle = export_mep_full_zip_bytes(full, info=info)
    assert len(zip_b) > 30_000
    assert bundle["word_bytes"] and bundle["pdf_bytes"] and bundle["excel_bytes"] and bundle["dxf_bytes"]
    with zipfile.ZipFile(io.BytesIO(zip_b), "r") as zf:
        names = zf.namelist()
        assert len(names) == 4
        assert any(n.endswith(".docx") for n in names)
        assert any(n.endswith(".pdf") for n in names)
        assert any(n.endswith(".xlsx") for n in names)
        assert any(n.endswith(".dxf") for n in names)


def test_dot76_step6_mep_download_buttons_and_hygiene() -> None:
    """Kiểm tra Bước 6 MEP hiển thị đủ nút tải trên UI và vệ sinh mã nguồn exporter sạch 100%."""
    at = AppTest.from_file(str(APP_FILE), default_timeout=90.0)
    at.run(timeout=90.0)
    next(b for b in at.button if b.key == "home_enter_mep_btn_0").click().run(timeout=90.0)
    next(b for b in at.button if b.key == "mep_top_step_0_5").click().run(timeout=90.0)
    assert len(at.exception) == 0
    assert "_mep_export_cache_0" in at.session_state

    exp_files = [
        ROOT / "exporters" / "mep_dxf_exporter.py",
        ROOT / "exporters" / "mep_excel_exporter.py",
        ROOT / "exporters" / "mep_word_pdf_exporter.py",
    ]
    bom = bytes([0xEF, 0xBB, 0xBF])
    for fp in exp_files:
        raw = fp.read_bytes()
        assert not raw.startswith(bom), f"BOM found in {fp}"
        tree = ast.parse(raw.decode("utf-8"), filename=str(fp))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    assert alias.name != "streamlit" and not alias.name.startswith("streamlit.")
            elif isinstance(node, ast.ImportFrom):
                mod = node.module or ""
                assert mod != "streamlit" and not mod.startswith("streamlit.")
            elif isinstance(node, ast.ExceptHandler):
                if len(node.body) == 1 and isinstance(node.body[0], ast.Pass):
                    raise AssertionError(f"Silent except...pass in {fp}:{node.lineno}")
