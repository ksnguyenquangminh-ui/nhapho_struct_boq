"""Kiểm thử hồi quy Đợt 110B: Thống nhất Khung CAD Lưới trục dùng chung `struct_cad_editor` tại Tab Thông tin dự án."""

from __future__ import annotations

import ast
from pathlib import Path

from core.geometry.grid_cad_sync import (
    apply_grid_cad_commit,
    build_grid_cad_payload,
    normalize_grid_coords_to_spans,
)
from models.project_model import GridSystem, ProjectInfo
from ui.components.struct_cad_editor import render_struct_grid_cad_editor

ROOT = Path(__file__).resolve().parent.parent


def test_dot110b_pure_core_grid_cad_sync_and_roundtrip() -> None:
    src = (ROOT / "core/geometry/grid_cad_sync.py").read_text(encoding="utf-8")
    tree = ast.parse(src, filename="core/geometry/grid_cad_sync.py")
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                assert not alias.name.startswith(("streamlit", "ui.")), f"Cấm import {alias.name} trong core"
        elif isinstance(node, ast.ImportFrom):
            mod = str(node.module or "")
            assert not mod.startswith(("streamlit", "ui.")), f"Cấm import from {mod} trong core"

    info = ProjectInfo(grid=GridSystem(x_spans_m=[4.5, 4.0], y_spans_m=[4.2, 4.0, 4.5, 3.8]))
    info.ensure_story_layouts()

    pl = build_grid_cad_payload(info, locked=False)
    assert pl["mode"] == "grid"
    assert pl["layer_matrix"]["grid"]["editable"] is True and pl["layer_matrix"]["grid"]["visible"] is True
    for lyr in ("columns", "beams", "slabs", "walls", "stairs", "foundations"):
        assert pl["layer_matrix"][lyr]["visible"] is False and pl["layer_matrix"][lyr]["editable"] is False

    assert normalize_grid_coords_to_spans([-1.0, 3.5, 7.5]) == [4.5, 4.0]
    res = apply_grid_cad_commit(info, [0.0, 4.5, 8.5, 12.0], [0.0, 4.2, 8.2, 12.7])
    assert res["changed"] is True
    assert info.grid.x_spans_m == [4.5, 4.0, 3.5]
    assert info.grid.y_spans_m == [4.2, 4.0, 4.5]
    assert len(info.grid.x_labels) == 4 and len(info.grid.y_labels) == 4
    assert callable(render_struct_grid_cad_editor)


def test_dot110b_frontend_grid_layer_wiring_and_readonly_layers() -> None:
    grid_js = (ROOT / "ui/components/struct_cad_editor/frontend/layer_grid.js").read_text(encoding="utf-8")
    html = (ROOT / "ui/components/struct_cad_editor/frontend/index.html").read_text(encoding="utf-8")
    uni_js = (ROOT / "ui/components/struct_cad_editor/frontend/layer_unified_scene.js").read_text(encoding="utf-8")
    p1_src = (ROOT / "ui/pages/p1_project_setup.py").read_text(encoding="utf-8")

    for tok in (
        "StructGridLayer",
        "renderGridSVG",
        "renderGridInspector",
        "handleGridAddClick",
        "applyGridTransform",
        "deleteSelectedGridAxis",
        "renderGridAnd3LayerDimsSVG",
    ):
        assert tok in grid_js, f"Thiếu '{tok}' trong layer_grid.js"

    for tok in ("./layer_grid.js", "selGridAddDir", '"grid"', "StructGridLayer", "➕ Vẽ trục"):
        assert tok in html, f"Thiếu '{tok}' trong index.html"

    assert 'state.mode === "grid"' in uni_js and "Lưới trục chuẩn X–Y" in uni_js
    assert "render_p1_grid_cad_editor_panel" in p1_src
