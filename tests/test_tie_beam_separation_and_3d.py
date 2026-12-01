"""Kiểm thử tách rõ Giằng móng (GM, đỉnh đài) vs Đà kiềng (ĐK, cốt ±0.00), tự giải thép từ nội lực & hiển thị 3D."""

from core.analysis.building_analysis import analyze_full_building
from models.project_model import ProjectInfo, get_tie_beam_role_meta
from ui.components.foundation_plan_2d import ensure_foundation_layout, plot_foundation_plan_2d
from ui.components.model_3d_viewer import (
    build_building_3d_model_with_catalog,
    build_interactive_3d_html,
)
from ui.pages.p4_rebar_design import design_neck_columns_and_tie_beams


def test_tie_beam_role_separation_and_2d_foundation_plan_label():
    info = ProjectInfo()
    info.soil.foundation_type = "Móng cọc ép"
    info.soil.foundation_neck_height_m = 1.0
    info.soil.tie_beam_enabled = True
    info.soil.tie_beam_b_mm = 300
    info.soil.tie_beam_h_mm = 500
    info.soil.tie_beam_placement = "Giằng móng (đỉnh đài/móng)"
    info.ensure_story_layouts(force_reset=True)

    meta_gm = get_tie_beam_role_meta(info)
    assert meta_gm["has_foundation_tie"] is True
    assert meta_gm["has_ground_tie"] is False
    assert meta_gm["plan_label"] == "Giằng móng"

    layout = ensure_foundation_layout(info)
    layout["tie_beam_b_mm"] = 300
    layout["tie_beam_h_mm"] = 500
    fig_plan, _ = plot_foundation_plan_2d(info, layout, dark_bg=True)
    trace_names = [str(tr.name or "") for tr in fig_plan.data]
    assert any("Giằng móng 300×500" in n for n in trace_names)
    assert not any("Đà kiềng 300×500" in n for n in trace_names)

    info.soil.tie_beam_placement = "Đà kiềng (cốt ±0.00)"
    meta_dk = get_tie_beam_role_meta(info)
    assert meta_dk["has_foundation_tie"] is False
    assert meta_dk["has_ground_tie"] is True
    assert meta_dk["plan_label"] == "Đà kiềng"


def test_tie_beam_auto_rebar_design_with_axial_tie_force():
    info = ProjectInfo()
    info.soil.foundation_type = "Móng cọc ép"
    info.soil.foundation_neck_height_m = 1.0
    info.soil.tie_beam_enabled = True
    info.soil.tie_beam_placement = "Giằng móng (đỉnh đài/móng)"
    info.soil.tie_beam_b_mm = 300
    info.soil.tie_beam_h_mm = 500
    info.soil.tie_beam_wall_load_kN_m = 6.0
    info.ensure_story_layouts(force_reset=True)

    full = analyze_full_building(info, include_wind=True, use_wall_layout=True)
    _, dk_res = design_neck_columns_and_tie_beams(info, full, [], psi_val=0.8)
    assert len(dk_res) == len(full.all_tie_beam_envelopes)
    assert all(r["beam_type"] == "Giằng móng" for r in dk_res)
    assert all(float(r.get("N_tie_kN", 0.0)) > 0.0 for r in dk_res)
    assert all(r["top_left"]["rebar_label"] and r["bot_mid"]["rebar_label"] for r in dk_res)


def test_3d_viewer_renders_foundation_tie_beams_at_pile_cap_level_and_separate_layer():
    info = ProjectInfo()
    info.soil.foundation_type = "Móng cọc ép"
    info.soil.foundation_neck_height_m = 1.0
    info.soil.tie_beam_enabled = True
    info.soil.tie_beam_b_mm = 300
    info.soil.tie_beam_h_mm = 500
    info.soil.tie_beam_placement = "Giằng móng (đỉnh đài/móng)"
    info.ensure_story_layouts(force_reset=True)

    fig_gm, cat_gm = build_building_3d_model_with_catalog(info, dark_bg=True)
    gm_els = [el for el in cat_gm if el["uid"].startswith("GM-")]
    expected_gm_segments = (
        len(info.grid.y_labels) * len(info.grid.x_spans_m)
        + len(info.grid.x_labels) * len(info.grid.y_spans_m)
    )
    assert len(gm_els) == expected_gm_segments
    assert all(el["group"] == "tie" for el in gm_els)
    # Đỉnh Giằng móng phải nằm đúng cao độ đỉnh đài cọc (-1.00 m), đáy -1.50 m
    assert all(abs(el["bbox"][5] - (-1.0)) < 1e-3 and abs(el["bbox"][2] - (-1.5)) < 1e-3 for el in gm_els)
    assert any(tr.name == "Hệ Giằng móng / Đà kiềng" for tr in fig_gm.data)

    html = build_interactive_3d_html(fig_gm, cat_gm, dark_bg=True)
    assert 'data-layer="tie"' in html
    assert "Giằng móng" in html
    assert 'data-layer="plinth"' in html
    assert "Đà kiềng" in html

    # Chế độ "Cả hai": phải vẽ đồng thời cả Giằng móng (GM-*) ở đỉnh đài lẫn Đà kiềng (DK-*) ở cốt ±0.00
    info.soil.tie_beam_placement = "Cả hai (Giằng móng đỉnh đài + Đà kiềng ±0.00)"
    _, cat_both = build_building_3d_model_with_catalog(info, dark_bg=True)
    assert any(el["uid"].startswith("GM-") for el in cat_both)
    assert any(el["uid"].startswith("DK-") for el in cat_both)
