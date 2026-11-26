"""Unit test kiểm chứng module thiết kế Móng, Cầu thang và Cấu kiện phụ (Giai đoạn 4)."""

from core.design.aux_elements import design_lintel, design_underground_tank
from core.design.foundation_design import (
    design_isolated_footing,
    design_pile_cap,
    design_strip_footing,
)
from core.design.stair_design import design_two_flight_staircase


def test_isolated_footing_design():
    res = design_isolated_footing(
        foundation_id="M1",
        axis_id="1-B",
        N_std_kN=420.0,
        N_design_kN=500.0,
        M_design_kNm=25.0,
        col_b_mm=200,
        col_h_mm=300,
        R0_kPa=150.0,
        Df_m=1.5,
        concrete_grade="B25",
        rebar_grade="CB400-V",
    )
    assert res.overall_status == "ĐẠT"
    assert res.punch_ok
    assert res.L_m >= 1.5 and res.B_m >= 1.5


def test_pile_cap_design():
    res = design_pile_cap(
        foundation_id="DC1",
        axis_id="2-B",
        N_std_kN=780.0,
        N_design_kN=920.0,
        M_design_kNm=45.0,
        col_b_mm=250,
        col_h_mm=300,
        pile_section_mm=250,
        pile_capacity_kN=400.0,
        Df_m=1.6,
        concrete_grade="B25",
        rebar_grade="CB400-V",
    )
    assert res.overall_status == "ĐẠT"
    assert res.pile_count >= 3
    assert res.punch_ok


def test_strip_footing_design():
    res = design_strip_footing(
        foundation_id="MB-1",
        axis_id="Trục 1",
        total_length_m=16.5,
        avg_span_m=4.1,
        total_N_std_kN=1800.0,
        total_N_design_kN=2150.0,
        R0_kPa=130.0,
        Df_m=1.5,
        concrete_grade="B25",
        rebar_grade="CB400-V",
        stirrup_grade="CB240-T",
    )
    assert res.overall_status == "ĐẠT"
    assert res.B_m >= 1.0


def test_two_flight_staircase_design():
    res = design_two_flight_staircase(
        stair_id="THANG-1",
        story_name="Tầng Trệt",
        story_height_m=3.4,
        total_steps=21,
        step_tread_mm=260,
        flight_width_m=1.1,
        landing_width_m=1.1,
        stairwell_width_m=2.4,
        waist_thickness_mm=130,
        concrete_grade="B25",
        slab_rebar_grade="CB300-V",
        main_rebar_grade="CB400-V",
        stirrup_rebar_grade="CB240-T",
    )
    assert res.overall_status == "ĐẠT"
    assert res.deflection_ok
    assert res.landing_beam_status == "ĐẠT"


def test_aux_lintel_and_tank():
    lin = design_lintel("LT-1", 1.4, 200, 1.2, 200, "B25", "CB400-V", "CB240-T")
    assert lin.overall_status == "ĐẠT"

    tank = design_underground_tank(
        "BE-1", "Bể tự hoại 3 ngăn", 2.6, 1.6, 1.6, 200, 200, 150, groundwater_depth_m=1.2
    )
    assert tank.buoyancy_ok
    assert tank.overall_status == "ĐẠT"