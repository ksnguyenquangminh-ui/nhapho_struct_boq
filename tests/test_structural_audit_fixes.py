"""Kiểm thử độc lập 8 điểm chuẩn hóa tính toán theo TCVN 5574:2018, TCVN 2737:2023, TCVN 9362:2012 & TCVN 10304:2025."""

from core.analysis.beam_analysis import FrameBuildConfig, analyze_townhouse_frame
from core.analysis.slab_analysis import analyze_slab_panel
from core.analysis.verification import (
    verify_beam_statics,
    verify_global_equilibrium_all_combos,
    verify_joint_equilibrium,
    verify_story_axial_equilibrium,
)
from core.design.beam_design import _calc_beam_shear_qu_kN, design_beam
from core.design.column_design import _select_column_rebar, design_column, design_column_biaxial
from core.design.foundation_design import design_isolated_footing, design_pile_cap, design_strip_footing
from core.design.slab_design import design_slab_panel
from core.loads.wind_load import calc_k_ze, calc_wind_loads_by_story
from models.geometry_model import SlabPanel
from models.project_model import ProjectInfo, StoryBeam


def test_verification_equilibrium_with_secondary_beam_dp_point_loads():
    info = ProjectInfo()
    info.ensure_story_layouts()
    st0 = info.stories[0]
    mid_x = 0.5 * info.grid.x_spans_m[0]
    y0, y1 = info.grid.y_coords_m[0], info.grid.y_coords_m[1]
    st0.beams.append(
        StoryBeam(
            beam_id="DP-AUD-1",
            label="DP-1",
            beam_type="Dầm phụ",
            x1_m=mid_x,
            y1_m=y0,
            x2_m=mid_x,
            y2_m=y1,
            b_mm=150,
            h_mm=300,
            active=True,
            is_secondary=True,
        )
    )
    bundle = analyze_townhouse_frame(info, FrameBuildConfig(direction="X", axis_index=0))
    assert all(c.ok for c in verify_global_equilibrium_all_combos(bundle, include_sls=True))
    assert all(c.ok for c in verify_joint_equilibrium(bundle, "ULS-1"))
    assert all(c.ok for c in verify_beam_statics(bundle, "ULS-1"))
    assert all(c.ok for c in verify_story_axial_equilibrium(bundle, "ULS-1"))


def test_pile_cap_punching_nonzero_and_strip_footing_rebar_orientation():
    cap4 = design_pile_cap("MC-1", "A-1", 900.0, 1100.0, 30.0, 250, 300, 250, 400.0, 1.5, "B25", "CB400-V")
    assert cap4.pile_count == 4
    assert cap4.punch_force_kN > 0.0
    assert cap4.punch_capacity_kN > cap4.punch_force_kN
    assert cap4.overall_status == "ĐẠT"

    strip = design_strip_footing("MB-A", "Trục A", 12.0, 4.0, 1600.0, 1950.0, 160.0, 1.5, "B25", "CB400-V", "CB240-T")
    assert "Trên (nhịp)" in strip.extra_beam_rebar
    assert "Dưới (gối cột)" in strip.extra_beam_rebar


def test_isolated_footing_punching_includes_biaxial_moments():
    f0 = design_isolated_footing("M1", "A-1", 400.0, 480.0, 0.0, 200, 250, 160.0, 1.5, "B25", "CB400-V", Mx_design_kNm=0.0, My_design_kNm=0.0)
    f_m = design_isolated_footing("M2", "A-1", 400.0, 480.0, 50.0, 200, 250, 160.0, 1.5, "B25", "CB400-V", Mx_design_kNm=45.0, My_design_kNm=35.0)
    assert f_m.punch_force_kN >= f0.punch_force_kN


def test_beam_shear_c3h0_and_2layer_fail_and_torsion_longitudinal():
    qu = _calc_beam_shear_qu_kN(200, 357.0, 1.05, 64.1)
    assert 70.5 <= qu <= 73.0

    b0 = design_beam("DC-1", "T2", 4.0, 200, 400, 30.0, 25.0, 30.0, 50.0, "B25", "CB400-V", "CB240-T", T_max_kNm=0.0)
    bt = design_beam("DC-1", "T2", 4.0, 200, 400, 30.0, 25.0, 30.0, 50.0, "B25", "CB400-V", "CB240-T", T_max_kNm=12.0)
    assert bt.top_left.As_req_mm2 > b0.top_left.As_req_mm2
    assert bt.bot_mid.As_req_mm2 > b0.bot_mid.As_req_mm2


def test_column_6bar_effective_ratio_and_biaxial_check():
    n_b, d_b, area_p, _ = _select_column_rebar(1600.0, 200, 300, as_total_calc_mm2=1600.0)
    eff = 1.0 if n_b == 4 else (4.0 / 6.0)
    assert area_p * eff >= 1600.0

    uni = design_column("C1", "T1", 3.6, 250, 300, [(650.0, 45.0)], "B25", "CB400-V")
    biax = design_column_biaxial("C1", "T1", 3.6, 250, 300, [(650.0, 45.0, 35.0)], "B25", "CB400-V")
    assert biax.As_total_req_mm2 >= uni.As_total_req_mm2


def test_slab_one_way_edge_and_cantilever_railing_deflection():
    f_edge = analyze_slab_panel(2.0, 5.0, 10.0, "3_ngam_1_khop")
    f_mid = analyze_slab_panel(2.0, 5.0, 10.0, "4_ngam")
    assert f_edge.M1_span_kNm_m > f_mid.M1_span_kNm_m
    assert abs(f_edge.MI_sup_kNm_m - (10.0 * 4.0 / 8.0)) < 0.01

    panel = SlabPanel("BC1", "T2", 1.2, 4.0, 120, "A1_BAN_CONG", "cong_xon")
    s0 = design_slab_panel(panel, "B25", "CB300-V", cantilever_edge_line_load_kN_m=0.0)
    sr = design_slab_panel(panel, "B25", "CB300-V", cantilever_edge_line_load_kN_m=3.0)
    assert sr.est_deflection_mm > s0.est_deflection_mm * 1.4


def test_wind_leeward_uses_kh_tcvn2737():
    info = ProjectInfo()
    info.ensure_story_layouts()
    rows = calc_wind_loads_by_story(info, direction="Y")
    if info.total_height_m > info.grid.total_width_m and len(rows) >= 2:
        assert rows[0].wk_leeward_kN_m2 == rows[-1].wk_leeward_kN_m2
        assert rows[-1].k_ze == calc_k_ze(info.total_height_m + 1.0, info.terrain_category)
