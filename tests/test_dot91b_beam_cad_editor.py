"""Kiểm thử Đợt 91B: Khung CAD Kết cấu Tương tác đa lớp — Layer Dầm (layer_beams.js + render_struct_beam_cad_editor)."""

from __future__ import annotations

from pathlib import Path

from ui.components.struct_cad_editor import render_struct_beam_cad_editor, render_struct_column_cad_editor

ROOT = Path(__file__).resolve().parents[1]


def test_dot91b_beam_cad_editor_assets_and_dual_layer_support() -> None:
    assert callable(render_struct_column_cad_editor)
    assert callable(render_struct_beam_cad_editor)

    html = (ROOT / "ui/components/struct_cad_editor/frontend/index.html").read_text(encoding="utf-8")
    js_bm = (ROOT / "ui/components/struct_cad_editor/frontend/layer_beams.js").read_text(encoding="utf-8")

    # 1. Nạp đồng thời cả 2 lớp Cột & Dầm, hỗ trợ vẽ dầm 2 điểm & thuộc tính dầm
    assert "./layer_columns.js" in html
    assert "./layer_beams.js" in html
    assert "renderBeamInspector" in html
    assert "beamDrawStart" in html
    assert "insBmLbl" in html
    assert "insBmPos" in html

    # 2. Layer Dầm có đánh giá < Sơ bộ, kiểm tra gối tựa, bắt điểm cột/dầm & vẽ dầm
    assert "evalBeamSizeWarn" in js_bm
    assert "classifySupport" in js_bm
    assert "snapBeamPoint" in js_bm
    assert "⚠ Không gối" in js_bm
    assert "⚠ < SB" in js_bm
