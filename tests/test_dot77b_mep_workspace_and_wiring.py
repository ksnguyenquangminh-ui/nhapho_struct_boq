"""Kiểm thử Đợt 77B: Tích hợp 2D/3D trực tiếp theo từng tab MEP, bảng thiết bị & sơ đồ đấu nối đặc biệt."""

from __future__ import annotations

from core.mep import build_mep_input_standalone, run_full_mep_design
from ui.components.mep_special_wiring_diagrams import (
    plot_roof_tank_pump_3d,
    plot_roof_tank_pump_solar_2d,
    plot_room_zoning_floor_plan,
    plot_stair_switch_wiring_2d,
    plot_stair_switch_wiring_3d,
    plot_wet_zone_rcbo_wiring_2d,
)
from ui.components.mep_standards_guides import build_electrical_equipment_schedule_df


def test_electrical_equipment_schedule_covers_all_rooms() -> None:
    mep_in = build_mep_input_standalone(width_m=5.0, length_m=16.0, num_stories=4)
    full_res = run_full_mep_design(mep_in)
    df_eq = build_electrical_equipment_schedule_df(full_res)
    assert len(df_eq) == len(mep_in.rooms)
    assert "Công tắc" in df_eq.columns
    assert "Thiết bị công suất lớn" in df_eq.columns
    assert any("đảo chiều" in str(v).lower() for v in df_eq["Công tắc"])


def test_special_wiring_2d_and_3d_figures_render_cleanly() -> None:
    mep_in = build_mep_input_standalone(width_m=5.0, length_m=16.0, num_stories=4, has_solar_water_heater=True)
    full_res = run_full_mep_design(mep_in)

    figs = [
        plot_room_zoning_floor_plan(mep_in, 0),
        plot_stair_switch_wiring_2d("2way"),
        plot_stair_switch_wiring_2d("3way"),
        plot_stair_switch_wiring_3d(4),
        plot_roof_tank_pump_solar_2d(full_res.water_supply, has_solar=True, has_booster=True),
        plot_roof_tank_pump_3d(mep_in, full_res.water_supply),
        plot_wet_zone_rcbo_wiring_2d(),
    ]
    for fig in figs:
        assert len(fig.data) >= 2
        assert fig.layout.title.text
