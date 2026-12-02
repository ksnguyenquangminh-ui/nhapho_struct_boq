"""Kiểm thử hồi quy Đợt 2 — Nâng cấp FEM 2D/3D (Vách chắn hầm, Lõi vách thang máy, Drift L0 & Cột ngắn chiếu nghỉ)."""

from __future__ import annotations

from core.analysis.building_analysis import analyze_full_building
from core.analysis.space_frame_analysis import analyze_full_building_3d
from models.project_model import ProjectInfo
from ui.components.p4_design_helpers import _design_column_two_directions


def test_batch2_basement_wall_springs_diaphragm_l0_and_drift_baseline():
    """Khi bật Tầng hầm chìm: vách chắn đất + sàn cứng nắp hầm L0 kiềm chế lắc ngang tầng hầm, Drift T1 đúng Δu1 = u1 - u0."""
    info_bm = ProjectInfo()
    info_bm.ensure_story_layouts(force_reset=True)
    info_bm.basement.enabled = True
    info_bm.basement.mode = "ham_chim"
    info_bm.basement.clear_height_m = 2.8
    info_bm.basement.buried_depth_m = 2.8
    info_bm.basement.wall_thick_mm = 250
    info_bm.basement.bottom_slab_mm = 350

    res2d = analyze_full_building(info_bm, include_wind=True)
    res3d = analyze_full_building_3d(info_bm, res2d_ref=res2d, include_wind=True, rigid_diaphragm=True)

    # Bảo toàn tuyệt đối cân bằng lực & tải đứng với Truyền tải Tab 2
    assert res3d.space_frame_summary["max_equilibrium_err_kN"] < 0.05
    assert res3d.lt_vs_fem_diff_pct < 0.35

    # Xác nhận đã bật lò xo vách chắn đất & Diaphragm cốt nắp hầm level 0
    assert res3d.space_frame_summary["basement_wall_springs_kx_kN_m"] > 1e5
    assert res3d.space_frame_summary["basement_wall_springs_ky_kN_m"] > 1e5
    assert res3d.space_frame_summary["basement_R_top_earth_kN_m"] > 5.0
    assert 0 in (res3d.space_frame_model or {}).get("diaphragm_levels", [])

    # Chuyển vị ngang tầng 1 & toàn nhà không bị phóng đại giả do tầng hầm cao 2.8m
    assert len(res3d.story_drift_x) == len(info_bm.stories)
    for st_cfg, dr in zip(info_bm.stories, res3d.story_drift_x):
        assert abs(dr.limit_mm - round(st_cfg.height_m * 1000.0 / 300.0, 2)) < 0.02
        assert dr.delta_ux_mm >= 0.0

    # So sánh với nhà không hầm: có vách chắn đất hầm chìm thì Drift phương X/Y không nhảy vọt bất thường
    info_no = ProjectInfo()
    info_no.ensure_story_layouts(force_reset=True)
    res2d_no = analyze_full_building(info_no, include_wind=True)
    res3d_no = analyze_full_building_3d(info_no, res2d_ref=res2d_no, include_wind=True, rigid_diaphragm=True)
    assert res3d.max_drift_x_mm <= res3d_no.max_drift_x_mm * 1.15
    assert res3d.max_drift_y_mm <= res3d_no.max_drift_y_mm * 1.15


def test_batch2_elevator_shearwall_core_reduces_drift_and_models_torsion():
    """Khi chọn Lõi vách BTCT (vach_btct): độ cứng lõi làm giảm rõ rệt Drift 2D & 3D và bảo toàn cân bằng lực 0.0 kN."""
    info_fr = ProjectInfo()
    info_fr.ensure_story_layouts(force_reset=True)
    info_fr.elevator.enabled = True
    info_fr.elevator.shaft_type = "khung_btct"
    info_fr.elevator.inside_stair_u3 = False
    info_fr.elevator.bay_ix = 0
    info_fr.elevator.bay_iy = 0

    res2d_fr = analyze_full_building(info_fr, include_wind=True)
    res3d_fr = analyze_full_building_3d(info_fr, res2d_ref=res2d_fr, include_wind=True, rigid_diaphragm=True)

    info_wl = ProjectInfo()
    info_wl.ensure_story_layouts(force_reset=True)
    info_wl.elevator.enabled = True
    info_wl.elevator.shaft_type = "vach_btct"
    info_wl.elevator.wall_thick_mm = 200
    info_wl.elevator.inside_stair_u3 = False
    info_wl.elevator.bay_ix = 0
    info_wl.elevator.bay_iy = 0

    res2d_wl = analyze_full_building(info_wl, include_wind=True)
    res3d_wl = analyze_full_building_3d(info_wl, res2d_ref=res2d_wl, include_wind=True, rigid_diaphragm=True)

    assert res3d_wl.space_frame_summary["elevator_core_modeled"] is True
    assert res3d_wl.space_frame_summary["elevator_core_Ix_m4"] > 0.05
    assert res3d_wl.space_frame_summary["max_equilibrium_err_kN"] < 0.05
    assert res3d_wl.lt_vs_fem_diff_pct < 0.35
    assert len(res3d_wl.all_column_envelopes) == len(res2d_wl.all_column_envelopes)
    assert len(res3d_wl.all_support_envelopes) == len(res2d_wl.all_support_envelopes)

    # Lõi vách BTCT phải làm giảm rõ rệt chuyển vị gió so với khung thang máy 4 cột rời
    assert res3d_wl.max_drift_x_mm < res3d_fr.max_drift_x_mm * 0.85
    assert res3d_wl.max_drift_y_mm < res3d_fr.max_drift_y_mm * 0.85
    assert res2d_wl.max_drift_x_mm < res2d_fr.max_drift_x_mm * 0.90


def test_batch2_stairwell_short_column_shear_and_stirrup_detailing():
    """Cột biên ôm dầm chiếu nghỉ cầu thang được gắn cờ cột ngắn & thắt dày đai Ø8/Ø10a100 suốt thân cột."""
    info = ProjectInfo()
    info.ensure_story_layouts(force_reset=True)
    info.stairwell.enabled = True
    info.stairwell.bay_ix = 0
    info.stairwell.bay_iy = 1
    info.stairwell.full_bay = True
    info.stairwell.start_story_index = 0
    info.stairwell.end_story_index = 2

    res2d = analyze_full_building(info, include_wind=True)
    res3d = analyze_full_building_3d(info, res2d_ref=res2d, include_wind=True)

    # Trục cột thuộc ô thang (0, 1) tại Tầng 1 phải nhận cờ short_column_stair = True
    ax_stair = f"{info.grid.x_labels[0]}-{info.grid.y_labels[1]}"
    c_env_sc = next(c for c in res3d.all_column_envelopes if c.axis_label == ax_stair and c.story_name == info.stories[0].name)
    d_sc = _design_column_two_directions(c_env_sc, info, psi_val=0.8)
    assert d_sc.get("short_column_stair") is True
    assert "a100" in str(d_sc.get("stirrup_label", ""))
    assert "chiếu nghỉ" in str(d_sc.get("note", "")).lower()

    # Tầng mái (ngoài phạm vi end_story_index=2) không bị gắn cờ cột ngắn cầu thang
    c_env_top = next(c for c in res3d.all_column_envelopes if c.axis_label == ax_stair and c.story_name == info.stories[-1].name)
    d_top = _design_column_two_directions(c_env_top, info, psi_val=0.8)
    assert not d_top.get("short_column_stair", False)
