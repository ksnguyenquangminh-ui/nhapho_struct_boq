"""Kiểm thử P1.3 (nứt a_crc bản sàn & bản thang TCVN 5574:2018) và P1.4 (móng cọc nâng cao TCVN 10304:2025)."""

from core.design.foundation_design import design_pile_cap
from core.design.slab_design import design_slab_panel
from core.design.stair_design import design_staircase
from models.geometry_model import SlabPanel
from models.project_model import ProjectInfo
from utils.calc_notes import (
    build_foundation_calc_memo,
    build_slab_calc_memo,
    build_stair_calc_memo,
)


def test_p13_slab_crack_check_normal_and_thin_heavy_panel():
    p_ok = SlabPanel(
        id="S1",
        story_name="Tầng 2",
        lx_m=4.0,
        ly_m=4.5,
        thickness_mm=120,
        usage="A1_PHONG_O",
        edge_condition="4_ngam",
    )
    res_ok = design_slab_panel(p_ok, "B25", "CB300-V")
    assert res_ok.M_crc_kNm_m > 0.0
    assert res_ok.a_crc_allow_long_mm == 0.30
    assert res_ok.a_crc_allow_short_mm == 0.40
    assert res_ok.crack_ok is True
    assert res_ok.a_crc_long_mm <= 0.30

    p_heavy = SlabPanel(
        id="S2",
        story_name="Tầng 2",
        lx_m=4.6,
        ly_m=5.0,
        thickness_mm=80,
        usage="A1_PHONG_O",
        edge_condition="4_khop",
    )
    res_heavy = design_slab_panel(p_heavy, "B20", "CB300-V", extra_dead_kN_m2=6.0)
    assert res_heavy.a_crc_long_mm > res_ok.a_crc_long_mm
    assert res_heavy.a_crc_short_mm >= res_heavy.a_crc_long_mm

    memo = build_slab_calc_memo(ProjectInfo(), res_ok.to_dict())
    assert "a_{crc" in memo and "TCVN 5574:2018" in memo


def test_p13_stair_crack_check_across_types():
    for stype in ("2_ve_chu_U", "1_ve_thang", "2_ve_chu_L", "3_ve_chu_U", "ban_gap_khuc"):
        r = design_staircase(
            stair_id="THANG-1",
            story_name="Tầng 1 → Tầng 3",
            story_height_m=3.4,
            total_steps=21,
            step_tread_mm=260.0,
            flight_width_m=1.1,
            landing_width_m=1.1,
            stairwell_width_m=2.4,
            waist_thickness_mm=130,
            concrete_grade="B25",
            slab_rebar_grade="CB300-V",
            main_rebar_grade="CB400-V",
            stirrup_rebar_grade="CB240-T",
            stair_type_code=stype,
        )
        assert r.M_crc_kNm_m > 0.0
        assert r.a_crc_allow_long_mm == 0.30
        assert isinstance(r.crack_ok, bool)
        assert r.a_crc_short_mm >= r.a_crc_long_mm

    memo_st = build_stair_calc_memo(ProjectInfo(), r.to_dict())
    assert "a_{crc" in memo_st


def test_p14_pile_group_efficiency_decreases_with_more_piles():
    c2 = design_pile_cap("MC-2", "A-1", 400.0, 480.0, 15.0, 200, 300, 250, 400.0, 1.5, "B25", "CB400-V")
    c4 = design_pile_cap("MC-4", "A-2", 900.0, 1100.0, 30.0, 250, 300, 250, 400.0, 1.5, "B25", "CB400-V")
    c9 = design_pile_cap("MC-9", "B-2", 2400.0, 2900.0, 80.0, 300, 400, 250, 400.0, 1.5, "B25", "CB400-V")
    assert c2.pile_count == 2
    assert c4.pile_count == 4
    assert c9.pile_count >= 8
    assert 0.75 <= c9.pile_group_efficiency < c4.pile_group_efficiency < c2.pile_group_efficiency <= 1.0
    assert c4.P_allow_pile_group_kN == round(400.0 * c4.pile_group_efficiency, 1)


def test_p14_pile_uplift_failure_and_dowel_anchor_upgrade():
    cap_fail = design_pile_cap(
        "MC-UPLIFT",
        "A-1",
        N_std_kN=350.0,
        N_design_kN=420.0,
        M_design_kNm=220.0,
        col_b_mm=200,
        col_h_mm=350,
        pile_section_mm=250,
        pile_capacity_kN=400.0,
        Df_m=1.5,
        concrete_grade="B25",
        rebar_grade="CB400-V",
        N_min_design_kN=40.0,
        pile_uplift_capacity_kN=80.0,
    )
    assert cap_fail.P_min_pile_kN < 0.0
    assert cap_fail.P_uplift_max_kN > 80.0
    assert cap_fail.uplift_ok is False
    assert cap_fail.overall_status == "KHÔNG ĐẠT"
    assert cap_fail.pile_dowel_anchor_mm >= 40 * cap_fail.pile_dowel_diam_mm
    assert "kéo/nhổ" in cap_fail.note


def test_p14_pile_lateral_load_check_and_calc_memo():
    cap_ok = design_pile_cap(
        "MC-LAT-OK",
        "A-1",
        N_std_kN=500.0,
        N_design_kN=600.0,
        M_design_kNm=25.0,
        col_b_mm=200,
        col_h_mm=300,
        pile_section_mm=250,
        pile_capacity_kN=400.0,
        Df_m=1.5,
        concrete_grade="B25",
        rebar_grade="CB400-V",
        Hx_design_kN=25.0,
        Hy_design_kN=15.0,
    )
    assert cap_ok.H_design_kN > 28.0
    assert cap_ok.lateral_ok is True
    assert cap_ok.overall_status == "ĐẠT"

    cap_fail = design_pile_cap(
        "MC-LAT-FAIL",
        "A-1",
        N_std_kN=500.0,
        N_design_kN=600.0,
        M_design_kNm=25.0,
        col_b_mm=200,
        col_h_mm=300,
        pile_section_mm=250,
        pile_capacity_kN=400.0,
        Df_m=1.5,
        concrete_grade="B25",
        rebar_grade="CB400-V",
        Hx_design_kN=140.0,
        Hy_design_kN=60.0,
    )
    assert cap_fail.H_pile_max_kN > cap_fail.H_pile_allow_kN
    assert cap_fail.lateral_ok is False
    assert cap_fail.overall_status == "KHÔNG ĐẠT"
    assert "tải ngang" in cap_fail.note

    memo_f = build_foundation_calc_memo(ProjectInfo(), cap_ok.to_dict())
    assert "TCVN 10304:2025" in memo_f
    assert "H_{1c}" in memo_f and r"T_{\max}" in memo_f
