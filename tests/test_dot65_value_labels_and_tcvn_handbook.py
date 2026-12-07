"""Kiểm thử hồi quy Đợt 65: Trị số trực tiếp trên biểu đồ M/V/N (Zamil & Phố Thép), Cẩm nang TCVN 4 lớp & Hình M trong Word/PDF."""

from __future__ import annotations

import ast
import io
from pathlib import Path

import docx
from streamlit.testing.v1 import AppTest

from core.steel.townhouse_fem import run_steel_townhouse_fem
from core.steel.zamil_fem import run_zamil_fem_analysis
from exporters.steel_pdf_exporter import export_steel_townhouse_pdf_bytes, export_zamil_pdf_bytes
from exporters.steel_report_figures import (
    render_townhouse_moment_diagram_png,
    render_zamil_moment_diagram_png,
)
from exporters.steel_townhouse_exporters import export_steel_townhouse_word_bytes
from exporters.steel_zamil_exporters import export_zamil_word_bytes
from models.project_model import ProjectInfo
from ui.components.steel_townhouse_plots import plot_steel_townhouse_fem_diagram
from ui.components.steel_zamil_plots import plot_zamil_internal_force_diagram

APP_FILE = Path(__file__).resolve().parents[1] / "app.py"


def test_dot65_moment_shear_axial_diagrams_display_value_labels_and_toggle():
    """Biểu đồ M, V, N của cả Zamil & Nhà phố Thép hiển thị trị số trực tiếp khi show_values=True và ẩn sạch khi False."""
    info = ProjectInfo(project_name="Test 65 Labels", wind_zone="II", terrain_category="B")

    zfem = run_zamil_fem_analysis(info, info.steel_zamil)
    for dt in ("M", "V", "N"):
        fig_on = plot_zamil_internal_force_diagram(zfem, "ULS-1", dt, show_values=True)
        fig_off = plot_zamil_internal_force_diagram(zfem, "ULS-1", dt, show_values=False)
        assert len(fig_on.layout.annotations) >= 4, f"Zamil {dt} thiếu nhãn trị số!"
        assert len(fig_off.layout.annotations) == 0
        # Mọi nhãn phải sạch, không đóng khung border
        for ann in fig_on.layout.annotations:
            assert ann.borderwidth in (None, 0)

    tfem = run_steel_townhouse_fem(info, info.steel_townhouse)
    for d in ("X", "Y"):
        for dt in ("M", "V", "N"):
            fig_on = plot_steel_townhouse_fem_diagram(tfem, d, "ULS-1", dt, show_values=True)
            fig_off = plot_steel_townhouse_fem_diagram(tfem, d, "ULS-1", dt, show_values=False)
            assert len(fig_on.layout.annotations) >= 4, f"Nhà phố {d}-{dt} thiếu nhãn trị số!"
            assert len(fig_off.layout.annotations) == 0


def test_dot65_moment_diagram_png_embedded_in_word_and_pdf():
    """Ảnh PNG biểu đồ Mô-men có trị số được sinh chuẩn và nhúng vào Word 12pt (>=3 hình) + PDF A4."""
    info = ProjectInfo(project_name="Test 65 Word PDF", wind_zone="II", terrain_category="B")
    zfem = run_zamil_fem_analysis(info, info.steel_zamil)
    tfem = run_steel_townhouse_fem(info, info.steel_townhouse)

    assert render_zamil_moment_diagram_png(zfem).startswith(b"\x89PNG")
    assert render_townhouse_moment_diagram_png(tfem).startswith(b"\x89PNG")

    z_doc = docx.Document(io.BytesIO(export_zamil_word_bytes(info)))
    t_doc = docx.Document(io.BytesIO(export_steel_townhouse_word_bytes(info)))
    assert len(z_doc.inline_shapes) >= 3
    assert len(t_doc.inline_shapes) >= 3

    assert export_zamil_pdf_bytes(info).startswith(b"%PDF-")
    assert export_steel_townhouse_pdf_bytes(info).startswith(b"%PDF-")


def test_dot65_e2e_4layer_tcvn_handbooks_and_show_values_checkbox():
    """E2E: Cả Bước 3 & Bước 4 của Zamil & Nhà phố Thép hiển thị Cẩm nang TCVN 4 lớp + công tắc trị số + 100% help=."""
    at = AppTest.from_file(str(APP_FILE), default_timeout=90.0).run(timeout=90.0)
    assert not at.exception

    next(b for b in at.button if b.key == "home_enter_steel_btn_0").click().run(timeout=90.0)
    next(b for b in at.button if b.key == "steel_enter_zamil_0").click().run(timeout=90.0)
    assert any("Cẩm nang 4 lớp — Hướng dẫn chọn Hình học" in e.label for e in at.expander)

    next(b for b in at.button if b.key == "zamil_top_step_2_0").click().run(timeout=90.0)
    assert not at.exception
    assert any(cb.key == "zm_s3_show_vals_0" for cb in at.checkbox)
    assert any("Cẩm nang Giải thích Phân tích" in e.label for e in at.expander)

    next(b for b in at.button if b.key == "sb_steel_sub_multi").click().run(timeout=90.0)
    next(b for b in at.button if b.key == "multi_top_step_2_0").click().run(timeout=90.0)
    assert not at.exception
    assert any(cb.key == "st_s3_show_vals_0" for cb in at.checkbox)
    assert any("Cẩm nang Phân tích 2D" in e.label for e in at.expander)

    widget_names = {"button", "download_button", "selectbox", "radio", "number_input", "text_input", "checkbox"}
    for rel in ("ui/components/steel_zamil_step3_4.py", "ui/components/steel_townhouse_step3_4.py"):
        tree = ast.parse(Path(rel).read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in widget_names:
                kw_names = {kw.arg for kw in node.keywords}
                assert "help" in kw_names, f"{rel}:L{node.lineno} thiếu help="
