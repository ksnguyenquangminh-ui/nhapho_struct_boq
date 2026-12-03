"""Kiểm thử Đợt 18: Sơ đồ cắt thép cây 11.7m (DXF/PNG), Chế độ 3D X-ray soi lồng thép & Chuẩn hóa ảnh nền trắng in ấn."""

import io
from pathlib import Path

import ezdxf
import numpy as np
from PIL import Image

from core.boq import BOQSettings
from core.boq.grouping_and_sync import build_synchronized_boq_bundle
from core.design.beam_design import design_beam
from core.design.column_design import design_column
from exporters.dxf_shop_drawings import build_rebar_cutting_diagram_dxf_bytes
from exporters.report_figures import (
    ensure_white_print_png,
    render_rebar_cutting_diagram_png,
    render_structural_plan_png,
)
from models.project_model import ProjectInfo
from models.result_model import ProjectResults
from ui.components.model_3d_viewer import build_building_3d_model_with_catalog, build_interactive_3d_html


def test_dot18_cutting_diagram_dxf_and_white_png():
    """Sơ đồ cắt thép 11.7m xuất đúng bản vẽ DXF (KC-CAT) và ảnh PNG nền trắng in cho tổ sắt."""
    info = ProjectInfo()
    info.ensure_story_layouts()
    res = ProjectResults()
    res.beam_results = [
        design_beam("DC-1-T1", "Tầng 1", 4.5, 200, 400, 65.0, 45.0, 65.0, 70.0, "B25", "CB400-V", "CB240-T").to_dict(),
    ]
    res.column_results = [
        design_column("C1-T1", "Tầng 1", 3.8, 220, 300, [(500.0, 25.0)], "B25", "CB400-V").to_dict(),
    ]
    bundle = build_synchronized_boq_bundle(info, res, BOQSettings(), grouping_mode="pa2_by_story", sync_bbs_rebar=True)

    dxf_bytes = build_rebar_cutting_diagram_dxf_bytes(
        info, bundle["bbs_items"], cut_res=bundle["cutting_result"], sheet_code="KC-CAT", paper_size="A3"
    )
    doc = ezdxf.read(io.StringIO(dxf_bytes.decode("utf-8")))
    all_txt = "\n".join(e.dxf.text for e in doc.modelspace().query("TEXT"))
    assert "KC-CAT" in all_txt
    assert "SO DO CAT THEP CAY 11.7M" in all_txt

    png_bytes = render_rebar_cutting_diagram_png(info, bundle["cutting_result"])
    assert png_bytes is not None and len(png_bytes) > 4000
    arr = np.asarray(Image.open(io.BytesIO(png_bytes)).convert("RGB"))
    assert float(arr[4:12, 4:12].mean()) > 200.0


def test_dot18_3d_xray_rebar_cage_html_and_white_print_normalizer():
    """Mô hình 3D Three.js tích hợp nút X-ray soi lồng thép & ensure_white_print_png chuyển nền tối sang nền trắng."""
    info = ProjectInfo()
    info.ensure_story_layouts()
    fig, catalog = build_building_3d_model_with_catalog(info)
    html = build_interactive_3d_html(fig, catalog, dark_bg=True)
    assert 'id="chkXrayRebar"' in html
    assert "buildRebarXrayGeometry" in html
    assert "applyXrayMode" in html

    dark_img = Image.new("RGB", (120, 80), (11, 17, 32))
    buf = io.BytesIO()
    dark_img.save(buf, format="PNG")
    fixed_bytes = ensure_white_print_png(buf.getvalue())
    fixed_arr = np.asarray(Image.open(io.BytesIO(fixed_bytes)).convert("RGB"))
    assert float(fixed_arr[10:30, 10:30].mean()) > 200.0

    plan_png = ensure_white_print_png(render_structural_plan_png(info))
    plan_arr = np.asarray(Image.open(io.BytesIO(plan_png)).convert("RGB"))
    assert float(plan_arr[10:25, 10:25].mean()) > 200.0


def test_dot18_word_pdf_print_wiring_and_p6_cutting_zip():
    """Word/PDF đều đi qua ensure_white_print_png và Bước 5/6 đều gắn xuất sơ đồ cắt KC-CAT 11.7m."""
    root = Path(__file__).resolve().parent.parent
    assert "ensure_white_print_png" in (root / "exporters/word_report_primitives.py").read_text(encoding="utf-8")
    assert "ensure_white_print_png" in (root / "exporters/pdf_report_exporter.py").read_text(encoding="utf-8")
    assert "build_rebar_cutting_diagram_dxf_bytes" in (root / "ui/components/bbs_cutting_view.py").read_text(encoding="utf-8")
    assert "KC-CAT_SoDoCatThep_11m7" in (root / "ui/pages/p6_export.py").read_text(encoding="utf-8")
