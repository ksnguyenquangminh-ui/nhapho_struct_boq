"""Kiểm thử hồi quy Đợt P3.1: Tách module layered_plan_2d, dxf_sketch_exporter và p2_loads giữ facade 100%."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def test_p31_facade_and_submodule_line_budgets():
    facades = [
        "utils/layered_plan_2d.py",
        "exporters/dxf_sketch_exporter.py",
        "ui/pages/p2_loads.py",
    ]
    submodules = [
        "utils/layered_plan_primitives.py",
        "utils/layered_plan_substructure.py",
        "exporters/dxf_primitives.py",
        "exporters/dxf_sheets.py",
        "ui/components/p2_load_helpers.py",
        "ui/components/p2_slab_wall_tabs.py",
        "ui/components/p2_transfer_wind_tabs.py",
    ]
    for rel in facades:
        p = ROOT / rel
        assert p.exists(), f"Missing facade: {rel}"
        n = len(p.read_text(encoding="utf-8").splitlines())
        assert n <= 520, f"Facade {rel} still too large: {n} lines"
    for rel in submodules:
        p = ROOT / rel
        assert p.exists(), f"Missing submodule: {rel}"
        n = len(p.read_text(encoding="utf-8").splitlines())
        assert n <= 1150, f"Submodule {rel} exceeds budget: {n} lines"


def test_p31_backward_compatible_exports_and_smoke():
    from utils.layered_plan_2d import (
        CAD_BG,
        plot_layered_story_plan,
        plot_substructure_cad_tcvn,
        plot_substructure_elevation_2d,
    )
    from exporters.dxf_sketch_exporter import (
        _cad_text,
        export_per_story_dxf_sheets_map,
        export_sketches_to_dxf_bytes,
    )
    from ui.pages.p2_loads import (
        _compute_lt_cache_key,
        _ensure_slab_layers,
        _invalidate_load_caches,
        _render_load_transfer_fragment,
        _render_slab_loads_fragment,
        _render_walls_fragment,
        _render_wind_fragment,
        render,
    )
    from models.project_model import ProjectInfo
    from models.result_model import ProjectResults

    assert isinstance(CAD_BG, str) and CAD_BG.startswith("#")
    assert callable(plot_layered_story_plan)
    assert callable(plot_substructure_cad_tcvn)
    assert callable(plot_substructure_elevation_2d)
    assert _cad_text("Ø16×200") == "D16x200"
    assert callable(render)
    assert callable(_render_slab_loads_fragment)
    assert callable(_render_walls_fragment)
    assert callable(_render_load_transfer_fragment)
    assert callable(_render_wind_fragment)
    assert callable(_compute_lt_cache_key)
    assert callable(_ensure_slab_layers)
    assert callable(_invalidate_load_caches)

    info = ProjectInfo()
    info.ensure_story_layouts()
    dxf_bytes = export_sketches_to_dxf_bytes(info, ProjectResults(), include_per_story_sheets=False)
    assert len(dxf_bytes) > 1000
    sheets = export_per_story_dxf_sheets_map(info, ProjectResults())
    assert "KC-01_TongThe_ChiTiet.dxf" in sheets
