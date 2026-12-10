"""Kiểm thử Đợt 92B: Khung CAD Kết cấu Tương tác 3 lớp — Layer Sàn (layer_slabs.js + render_struct_slab_cad_editor)."""

from __future__ import annotations

from pathlib import Path

from ui.components.struct_cad_editor import (
    render_struct_beam_cad_editor,
    render_struct_column_cad_editor,
    render_struct_slab_cad_editor,
)

ROOT = Path(__file__).resolve().parents[1]


def test_dot92b_slab_cad_editor_assets_and_triple_layer_support() -> None:
    assert callable(render_struct_column_cad_editor)
    assert callable(render_struct_beam_cad_editor)
    assert callable(render_struct_slab_cad_editor)

    html = (ROOT / "ui/components/struct_cad_editor/frontend/index.html").read_text(encoding="utf-8")
    js_sl = (ROOT / "ui/components/struct_cad_editor/frontend/layer_slabs.js").read_text(encoding="utf-8")

    # 1. Nạp đồng thời cả 3 lớp Cột, Dầm, Sàn & truyền đúng panels/openings khi chốt bản vẽ
    assert "./layer_columns.js" in html
    assert "./layer_beams.js" in html
    assert "./layer_slabs.js" in html
    assert "StructSlabLayer.renderSlabsSVG" in html
    assert "StructSlabLayer.renderSlabInspector" in html
    assert "outPayload.panels = state.panels" in html

    # 2. Layer Sàn có cảnh báo < Sơ bộ, phương chịu lực 2 phương/1 phương/Console, ban công & lỗ mở 2Ø12
    assert "evalSlabWarn" in js_sl
    assert "recomputeBalconyGeom" in js_sl
    assert "2_way" in js_sl
    assert "cantilever" in js_sl
    assert "⚠ < SB" in js_sl
    assert "Gia cường 2Ø12" in js_sl
