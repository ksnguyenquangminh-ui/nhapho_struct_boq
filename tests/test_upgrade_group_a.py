"""Kiểm thử Gói Nâng cấp Nhóm A: Bối cảnh đô thị Tải Gió (A1) & Trợ lý 1-click Tăng tiết diện tự động (A2)."""

from core.analysis.building_analysis import analyze_full_building
from core.design.column_design import design_column
from core.design.section_upsizer import (
    apply_section_upsize_plan,
    apply_urban_wind_preset,
    suggest_drift_upsize_plan,
    suggest_failed_beams_upsize_plan,
    suggest_failed_columns_upsize_plan,
)
from core.loads.dead_live_load import get_default_finishing_layers
from core.loads.wind_load import calc_wind_loads_by_story
from models.project_model import ProjectInfo
from ui.pages.p1_project_setup import _resize_stories_count


def test_a1_urban_wind_preset_reduces_x_wind_and_preserves_y_wind():
    info = ProjectInfo(project_name="Test A1 Wind Preset")
    _resize_stories_count(info, 5)
    info.ensure_story_layouts(force_reset=False)

    fx_indep = sum(r.force_d_kN for r in calc_wind_loads_by_story(info, direction="X"))
    fy_indep = sum(r.force_d_kN for r in calc_wind_loads_by_story(info, direction="Y"))

    msg = apply_urban_wind_preset(info, "terraced_2")
    assert "Liền kề 2 bên" in info.wind_side_exposure
    assert info.wind_neighbor_height_m > 10.0
    assert "liền kề 2 bên" in msg.lower()

    fx_terr = sum(r.force_d_kN for r in calc_wind_loads_by_story(info, direction="X"))
    fy_terr = sum(r.force_d_kN for r in calc_wind_loads_by_story(info, direction="Y"))

    # Gió hông X giảm mạnh nhờ che chắn, còn gió mặt tiền Y giữ nguyên 100%
    assert fx_terr < fx_indep * 0.55
    assert abs(fy_terr - fy_indep) < 1e-4


def test_a2_drift_upsize_plan_lowers_building_drift_and_keeps_vertical_continuity():
    info = ProjectInfo(project_name="Test A2 Drift Upsize")
    _resize_stories_count(info, 5)
    info.ensure_story_layouts(force_reset=False)
    layers = get_default_finishing_layers()

    res_before = analyze_full_building(info, finishing_layers=layers)
    assert res_before.drift_x_ok is False

    plan = suggest_drift_upsize_plan(info, res_before)
    assert plan.has_changes
    upd = apply_section_upsize_plan(info, plan)
    assert upd["columns_updated"] > 0

    # Kiểm tra cột tầng dưới luôn >= cột tầng trên trên mọi trục
    for ax in info.stories[0].column_sections:
        for i in range(len(info.stories) - 1):
            b_lo, h_lo = info.stories[i].column_sections[ax]
            b_hi, h_hi = info.stories[i + 1].column_sections[ax]
            assert b_lo >= b_hi and h_lo >= h_hi

    res_after = analyze_full_building(info, finishing_layers=layers)
    assert res_after.max_drift_x_mm < res_before.max_drift_x_mm * 0.65


def test_a2_failed_columns_and_beams_upsize_plan():
    info = ProjectInfo(project_name="Test A2 Member Upsize")
    _resize_stories_count(info, 5)
    info.ensure_story_layouts(force_reset=False)
    layers = get_default_finishing_layers()
    full_res = analyze_full_building(info, finishing_layers=layers)

    col_results = []
    for c_env in full_res.all_column_envelopes:
        pairs = [
            (float(c_env.N_max_kN), float(getattr(c_env, "M_corr_Nmax_kNm", c_env.M_max_kNm))),
            (float(getattr(c_env, "N_corr_Mmax_kN", c_env.N_max_kN)), float(c_env.M_max_kNm)),
        ]
        cr = design_column(
            c_env.member_id, c_env.story_name, float(getattr(c_env, "height_m", 3.4)),
            c_env.b_mm, c_env.h_mm, pairs, info.materials.concrete_grade, info.materials.main_rebar_grade,
        ).to_dict()
        cr["axis_label"] = c_env.axis_label
        col_results.append(cr)

    col_plan = suggest_failed_columns_upsize_plan(info, col_results)
    assert col_plan.has_changes
    upd_c = apply_section_upsize_plan(info, col_plan)
    assert upd_c["columns_updated"] > 0

    # Test gợi ý tăng tiết diện Dầm không đạt
    sample_bm = info.stories[0].beams[0]
    old_b, old_h = sample_bm.b_mm, sample_bm.h_mm
    bad_beam = {
        "beam_id": f"{sample_bm.label}-T1",
        "story_name": info.stories[0].name,
        "beam_type": sample_bm.beam_type,
        "overall_status": "KHÔNG ĐẠT",
        "top_left": {"alpha_m": 0.48},
        "bot_mid": {"alpha_m": 0.25},
        "top_right": {"alpha_m": 0.48},
    }
    bm_plan = suggest_failed_beams_upsize_plan(info, [bad_beam])
    assert bm_plan.has_changes
    upd_b = apply_section_upsize_plan(info, bm_plan)
    assert upd_b["beams_updated"] == 1
    assert sample_bm.b_mm * sample_bm.h_mm > old_b * old_h
