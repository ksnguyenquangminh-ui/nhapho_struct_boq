"""Kiểm thử Đợt 1: Ván khuôn đáy sàn đúng tầng (Tầng 2..Tầng Mái) & Tách M+ gối do gió khỏi M+ nhịp dầm."""

from core.analysis.building_analysis import analyze_full_building
from core.boq.boq_aggregator import aggregate_project_boq
from core.design.beam_design import design_beam
from core.loads.dead_live_load import get_default_finishing_layers
from models.project_model import ProjectInfo
from models.result_model import ProjectResults
from ui.pages.p1_project_setup import _resize_stories_count


def test_formwork_slab_aligned_to_roof_level_not_story1():
    info = ProjectInfo(project_name="Test Formwork Roof Sync")
    _resize_stories_count(info, 5)
    info.ensure_story_layouts(force_reset=False)
    boq = aggregate_project_boq(info, ProjectResults())
    by_lvl = {r["Hạng mục / Tầng"]: r for r in boq.story_summary_table}

    # Tầng 1 chỉ có cột -> ván khuôn phải nhỏ (< 55 m²), không bị cộng nhầm đáy sàn Tầng 2 (~70 m²)
    assert by_lvl["Tầng 1"]["Ván khuôn (m²)"] < 55.0
    # Tầng Mái có cả dầm mái + đáy sàn mái -> ván khuôn phải > 95 m²
    assert by_lvl["Tầng Mái"]["Ván khuôn (m²)"] > 95.0


def test_beam_envelope_separates_wind_support_positive_moment_from_midspan():
    info = ProjectInfo(project_name="Test Beam M+ Separation")
    _resize_stories_count(info, 5)
    info.ensure_story_layouts(force_reset=False)
    full_res = analyze_full_building(info, finishing_layers=get_default_finishing_layers())

    dc_c1 = next(b for b in full_res.all_beam_envelopes if b.member_id == "DC-C(1-2)-T1")
    # Khi gió ngang lớn đảo dấu đầu gối, M+ gối > M+ vùng giữa nhịp (0.15L..0.85L)
    assert max(dc_c1.M_left_pos_kNm, dc_c1.M_right_pos_kNm) > dc_c1.M_mid_pos_kNm
    assert dc_c1.M_mid_pos_kNm <= max(dc_c1.M_left_pos_kNm, dc_c1.M_right_pos_kNm) - 20.0

    # Thiết kế dầm có M+ gối (gió) lớn hơn M+ nhịp -> phải chạy suốt lớp dưới (add_count == 0) neo vào cột
    res = design_beam(
        beam_id="DC-TEST",
        story_name="Tầng 1",
        span_m=4.5,
        b_mm=220,
        h_mm=450,
        M_left_neg_kNm=110.0,
        M_mid_pos_kNm=32.0,
        M_right_neg_kNm=110.0,
        V_max_kN=95.0,
        concrete_grade="B25",
        main_rebar_grade="CB400-V",
        stirrup_rebar_grade="CB240-T",
        M_left_pos_kNm=85.0,
        M_right_pos_kNm=85.0,
    )
    assert res.overall_status == "ĐẠT"
    assert res.bot_mid.add_count == 0
    assert res.bot_mid.moment_kNm == 85.0
    assert "chạy suốt" in res.bot_mid.note
