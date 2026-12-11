"""Kiểm thử hồi quy Đợt 108B: Frontend Unified Layer Renderer, Menu 📑 Layers, Cross-Layer OSNAP & CAD Tổng hợp Tab Sơ bộ."""

from __future__ import annotations

from pathlib import Path

from core.geometry.unified_cad_scene import build_unified_level_scene
from models.project_model import ProjectInfo
from ui.components.struct_cad_editor import render_struct_overview_cad_editor

ROOT = Path(__file__).resolve().parent.parent


def test_dot108b_unified_layer_renderer_menu_and_cross_layer_osnap_assets() -> None:
    u_js = (ROOT / "ui/components/struct_cad_editor/frontend/layer_unified_scene.js").read_text(encoding="utf-8")
    html = (ROOT / "ui/components/struct_cad_editor/frontend/index.html").read_text(encoding="utf-8")
    osn = (ROOT / "ui/components/struct_cad_editor/frontend/cad_osnap_tools.js").read_text(encoding="utf-8")
    aux = (ROOT / "ui/components/struct_cad_editor/frontend/layer_aux_cad.js").read_text(encoding="utf-8")
    ws = (ROOT / "ui/components/p1_input_workspace.py").read_text(encoding="utf-8")

    for tok in (
        "StructUnifiedScene",
        "renderLayerMenuHTML",
        "injectReferenceOverlays",
        "renderOverviewSVG",
        "renderOverviewInspector",
        "collectCrossLayerOsnapPoints",
    ):
        assert tok in u_js, f"Thiếu '{tok}' trong layer_unified_scene.js"

    for tok in ("layer_unified_scene.js", "btnLayersDrop", "layersMenu", '"overview"', "injectReferenceOverlays"):
        assert tok in html, f"Thiếu '{tok}' trong index.html"

    assert "collectCrossLayerOsnapPoints" in osn
    assert 'stroke-dasharray="5 3"' in aux
    assert "render_struct_overview_cad_editor" in ws


def test_dot108b_overview_scene_payload_and_wrapper_callable() -> None:
    info = ProjectInfo(project_name="Dot108B_Overview")
    info.ensure_story_layouts()
    sc_g = build_unified_level_scene(info, -1, mode="overview", story_label="Cốt ±0.000", locked=True)
    sc_u = build_unified_level_scene(info, 0, mode="overview", story_label="Sàn Tầng 2", locked=True)

    assert sc_g["mode"] == "overview" and sc_u["mode"] == "overview"
    assert len(sc_g["scene_layers"]["beams"]) >= 8
    assert len(sc_u["scene_layers"]["beams"]) >= 10
    assert len(sc_u["scene_layers"]["columns"]) >= 6
    assert callable(render_struct_overview_cad_editor)
