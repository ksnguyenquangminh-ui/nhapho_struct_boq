"""Kiểm thử Đợt 28B: Tích hợp SSI 6 DOF, Cột ngắn chiếu nghỉ H/2 & Ngẫu lực giật cấp cột vào FEM 3D."""

from core.analysis.advanced_and_seismic_guides import build_advanced_mechanics_memo_section
from core.analysis.building_analysis import analyze_full_building
from core.analysis.space_frame_analysis import analyze_full_building_3d
from core.loads.dead_live_load import get_default_finishing_layers
from models.project_model import GridSystem, ProjectInfo


def _make_2story_project() -> ProjectInfo:
    info = ProjectInfo(grid=GridSystem(x_spans_m=[4.5], y_spans_m=[4.0, 4.0]))
    info.stories = info.stories[:2]
    info.stories[-1].is_roof = True
    info.ensure_story_layouts()
    return info


def test_3d_fem_with_ssi_6dof_springs_settlement_and_equilibrium():
    layers = get_default_finishing_layers()
    info = _make_2story_project()
    info.enable_ssi_foundation_springs = True

    res2d = analyze_full_building(info, finishing_layers=layers, include_wind=True)
    res3d = analyze_full_building_3d(info, finishing_layers=layers, include_wind=True, res2d_ref=res2d)

    assert res3d.space_frame_summary["ssi_enabled"] is True
    assert res3d.space_frame_summary["max_equilibrium_err_kN"] < 1.0
    assert len(res3d.all_support_envelopes) == 6
    assert all(s.N_max_kN > 10.0 for s in res3d.all_support_envelopes)

    ssi_sum = res3d.advanced_options["ssi_summary"]
    assert ssi_sum["enabled"] is True
    assert ssi_sum["max_settlement_mm"] > 0.0
    assert "SLS-1" in ssi_sum["memo_md"]


def test_3d_fem_with_short_column_h2_and_step_eccentricity_combined():
    layers = get_default_finishing_layers()
    info = _make_2story_project()
    # Bật cả 3 tính năng Đợt 28B đồng thời: Tâm cột SSOT + Giật cấp cột + Cột ngắn H/2 + SSI 6 DOF
    info.use_eccentric_fem_coords = True
    info.enable_short_column_fem_3d = True
    info.enable_ssi_foundation_springs = True
    info.stairwell.enabled = True
    info.stairwell.bay_ix = 0
    info.stairwell.bay_iy = 1
    info.stairwell.start_story_index = 0
    info.stairwell.end_story_index = 1

    # Giảm tiết diện cột góc 1-A từ T1 (250x400) lên T2 (200x300) để sinh ngẫu lực giật cấp
    info.set_column_section_mm(info.stories[0], "1-A", 250, 400)
    info.set_column_section_mm(info.stories[1], "1-A", 200, 300)

    res2d = analyze_full_building(info, finishing_layers=layers, include_wind=True)
    res3d = analyze_full_building_3d(info, finishing_layers=layers, include_wind=True, res2d_ref=res2d)

    assert res3d.space_frame_summary["max_equilibrium_err_kN"] < 1.0
    assert res3d.space_frame_summary["short_col_fem_enabled"] is True
    assert res3d.space_frame_summary["ssi_enabled"] is True
    assert len(res3d.all_column_envelopes) == 12  # 6 cột x 2 tầng vẫn bảo toàn 1-1 mã cột

    sc_sum = res3d.advanced_options["short_col_summary"]
    assert sc_sum["enabled"] is True
    assert len(sc_sum["dcn_ids"]) == 2
    assert sc_sum["max_V_short_kN"] > 0.0

    step_sum = res3d.advanced_options["step_ecc_summary"]
    assert step_sum["enabled"] is True
    assert step_sum["count"] >= 1
    assert step_sum["max_dM_kNm"] > 0.5

    # Thuyết minh tổng hợp tự động đầy đủ cả 3 mục chuẩn TCVN
    memo_all = build_advanced_mechanics_memo_section(info, full_building=res3d, mode="3D")
    assert "TCVN 5574:2018 §8.1.2.4" in memo_all
    assert "TCVN 9386:2012 §5.4.3" in memo_all
    assert "Lún đàn hồi SLS-1" in memo_all or "lún đàn hồi SLS-1" in memo_all
