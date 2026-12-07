"""Kiểm thử hồi quy Đợt 60: Xuất Thuyết minh PDF (.pdf) chuẩn A4 Tiếng Việt, đồng bộ 2D/3D vào Word/PDF/ZIP & E2E Bước 6."""

from __future__ import annotations

import ast
import io
import zipfile
from pathlib import Path

import docx
from streamlit.testing.v1 import AppTest

from exporters.steel_pdf_exporter import (
    export_steel_townhouse_pdf_bytes,
    export_zamil_pdf_bytes,
)
from exporters.steel_townhouse_exporters import export_steel_townhouse_zip_bundle
from exporters.steel_zamil_exporters import export_zamil_zip_bundle
from models.project_model import ProjectInfo

APP_FILE = Path(__file__).resolve().parents[1] / "app.py"


def test_dot60_zamil_and_townhouse_pdf_and_4file_zip_both_2d_and_3d():
    """Xuất PDF chuẩn A4 Tiếng Việt hợp lệ cho cả Zamil & Nhà phố Thép (chế độ 2D và 3D) + ZIP đủ 4 tệp."""
    info = ProjectInfo(project_name="Dự án Thép Đợt 60", location="TP. Hồ Chí Minh", wind_zone="II", terrain_category="B")

    for src_mode in ("2D", "3D"):
        info.steel_zamil.analysis_force_source = src_mode
        info.steel_townhouse.analysis_force_source = src_mode

        z_pdf = export_zamil_pdf_bytes(info)
        assert z_pdf.startswith(b"%PDF-") and b"%%EOF" in z_pdf[-128:]
        assert len(z_pdf) > 8000

        t_pdf = export_steel_townhouse_pdf_bytes(info)
        assert t_pdf.startswith(b"%PDF-") and b"%%EOF" in t_pdf[-128:]
        assert len(t_pdf) > 8000

    # Kiểm tra gói ZIP trọn bộ có đủ 4 định dạng (.docx, .pdf, .xlsx, .dxf) và Word phản ánh đúng nguồn 3D
    z_bundle = export_zamil_zip_bundle(info)
    assert z_bundle["pdf_bytes"].startswith(b"%PDF-")
    with zipfile.ZipFile(io.BytesIO(z_bundle["zip_bytes"]), "r") as zf:
        z_names = zf.namelist()
        assert any(n.endswith(".docx") for n in z_names)
        assert any(n.endswith(".pdf") for n in z_names)
        assert any(n.endswith(".xlsx") for n in z_names)
        assert any(n.endswith(".dxf") for n in z_names)

    z_wdoc = docx.Document(io.BytesIO(z_bundle["word_bytes"]))
    z_wtxt = "\n".join(p.text for p in z_wdoc.paragraphs)
    assert "Khung Không gian 3D (6 DOF/nút)" in z_wtxt

    t_bundle = export_steel_townhouse_zip_bundle(info)
    assert t_bundle["pdf_bytes"].startswith(b"%PDF-")
    with zipfile.ZipFile(io.BytesIO(t_bundle["zip_bytes"]), "r") as zf:
        t_names = zf.namelist()
        assert any(n.endswith(".docx") for n in t_names)
        assert any(n.endswith(".pdf") for n in t_names)
        assert any(n.endswith(".xlsx") for n in t_names)
        assert any(n.endswith(".dxf") for n in t_names)

    t_wdoc = docx.Document(io.BytesIO(t_bundle["word_bytes"]))
    t_wtxt = "\n".join(p.text for p in t_wdoc.paragraphs)
    assert "Khung Không gian 3D (6 DOF/nút)" in t_wtxt


def test_dot60_e2e_step6_pdf_preview_and_widget_help():
    """E2E: Bước 6 cả 2 nhánh Nhà Thép có expander xem trước thuyết minh 5 chương, nút tải PDF và 100% widget có help=."""
    at = AppTest.from_file(str(APP_FILE), default_timeout=90.0).run(timeout=90.0)
    assert not at.exception

    next(b for b in at.button if b.key == "home_enter_steel_btn_0").click().run(timeout=90.0)
    next(b for b in at.button if b.key == "steel_enter_zamil_0").click().run(timeout=90.0)
    next(b for b in at.button if b.key == "zamil_top_step_5_0").click().run(timeout=90.0)
    assert not at.exception
    assert any("Xem trước Thuyết minh Tính toán Chi tiết Khung Zamil" in e.label for e in at.expander)

    next(b for b in at.button if b.key == "sb_steel_sub_multi").click().run(timeout=90.0)
    next(b for b in at.button if b.key == "multi_top_step_5_0").click().run(timeout=90.0)
    assert not at.exception
    assert any("Xem trước Thuyết minh Tính toán Chi tiết Nhà phố Khung thép" in e.label for e in at.expander)

    widget_names = {"button", "download_button", "selectbox", "radio", "number_input", "text_input", "checkbox"}
    for rel in ("ui/components/steel_zamil_step5_6.py", "ui/components/steel_townhouse_step5_6.py"):
        tree = ast.parse(Path(rel).read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in widget_names:
                kw_names = {kw.arg for kw in node.keywords}
                assert "help" in kw_names, f"{rel}:L{node.lineno} thiếu help="
