"""Kiểm toán chuẩn TCVN 2737:2023 & cân bằng FEM Khung không gian 3D (Đợt 6.1 & 6.2)."""

import math

from core.analysis.building_analysis import analyze_full_building
from core.analysis.load_transfer import build_full_load_transfer_report
from core.analysis.space_frame_analysis import analyze_full_building_3d
from core.loads.dead_live_load import get_default_finishing_layers
from core.loads.wind_load import calc_semi_basement_wind_load, calc_wind_loads_by_story
from models.project_model import ProjectInfo


def _make_semi_basement_vach_project() -> ProjectInfo:
    info = ProjectInfo()
    info.basement.enabled = True
    info.basement.mode = "ban_ham"
    info.elevator.enabled = True
    info.elevator.shaft_type = "vach_btct"
    if hasattr(info, "sync_substructure_with_grid"):
        info.sync_substructure_with_grid()
    return info


def test_dot6_3d_tcvn2737_2023_wind_and_favorable_dead_combos() -> None:
    """Đảm bảo tổ hợp 3D khớp 100% TCVN 2737:2023 (Đ.7.1 ULS-2..5 và Đ.5.1 ULS-6/7 = 0.9*TT_tc)."""
    info = ProjectInfo()
    layers = get_default_finishing_layers()
    res2d = analyze_full_building(info, layers, include_wind=True, use_wall_layout=True)
    res3d = analyze_full_building_3d(
        info, layers, include_wind=True, use_wall_layout=True, rigid_diaphragm=True, res2d_ref=res2d
    )

    sf_mod = res3d.space_frame_model
    sols = sf_mod["combo_solutions"]
    tbl_map = {r["code"]: r for r in sf_mod["combo_table"]}

    rz_u1 = sols["ULS-1"].total_base_Rz_kN
    rz_u2x = sols["ULS-2X"].total_base_Rz_kN
    rz_u4x = sols["ULS-4X"].total_base_Rz_kN
    rz_u6x = sols["ULS-6X"].total_base_Rz_kN
    rz_sls1 = sols["SLS-1"].total_base_Rz_kN

    assert math.isclose(rz_u2x, rz_u1, rel_tol=1e-4), f"ULS-2X Rz={rz_u2x} phải bằng ULS-1 Rz={rz_u1}"
    assert rz_u6x < rz_u4x < rz_u1
    assert "HT: 1.00" in tbl_map["ULS-2X"]["factors"]
    assert "Gió X: +0.90" in tbl_map["ULS-2X"]["factors"]
    assert "HT: 0.90" in tbl_map["ULS-4X"]["factors"]
    assert "Gió X: +1.00" in tbl_map["ULS-4X"]["factors"]

    assert "TT_tc: 0.90" in tbl_map["ULS-6X"]["factors"]
    assert math.isclose(sols["ULS-6X"].total_base_Rz_kN, sols["ULS-7X"].total_base_Rz_kN, rel_tol=1e-5)
    assert math.isclose(sols["ULS-6X"].total_base_Rz_kN, sols["ULS-6Y"].total_base_Rz_kN, rel_tol=1e-5)
    assert 0.55 * rz_sls1 < rz_u6x < 0.90 * rz_sls1

    assert "solve_nodes" in sf_mod and "solve_members" in sf_mod
    assert "combo_nodal_loads" in sf_mod and "ULS-1" in sf_mod["combo_nodal_loads"]
    assert "SLS-1" in sf_mod["combo_nodal_loads"] and "SLS-WX" in sf_mod["combo_nodal_loads"]


def test_dot6_3d_equilibrium_and_wind_shear_standard_and_basement() -> None:
    """Kiểm tra cân bằng phản lực 3 phương & tổng lực cắt đáy gió trên nhà chuẩn và bán hầm + vách BTCT."""
    layers = get_default_finishing_layers()
    for info in (ProjectInfo(), _make_semi_basement_vach_project()):
        lt = build_full_load_transfer_report(info, layers)
        res2d = analyze_full_building(info, layers, include_wind=True, use_wall_layout=True)
        res3d = analyze_full_building_3d(
            info, layers, include_wind=True, use_wall_layout=True, rigid_diaphragm=True, res2d_ref=res2d
        )

        assert lt.total_at_foundations_des_kN > 0.0
        assert res3d.lt_vs_fem_diff_pct < 0.1
        assert res3d.space_frame_summary["max_equilibrium_err_kN"] < 1e-2

        wx_list = calc_wind_loads_by_story(info, direction="X")
        wy_list = calc_wind_loads_by_story(info, direction="Y")
        sb_wx = calc_semi_basement_wind_load(info, direction="X")
        sb_wy = calc_semi_basement_wind_load(info, direction="Y")
        exp_wx = sum(w.force_d_kN for w in wx_list) + (sb_wx.force_d_kN if sb_wx else 0.0)
        exp_wy = sum(w.force_d_kN for w in wy_list) + (sb_wy.force_d_kN if sb_wy else 0.0)
        gamma_n = float(res3d.space_frame_model.get("gamma_n", 1.0))

        got_wx = abs(res3d.space_frame_summary["base_shear_wx_kN"])
        got_wy = abs(res3d.space_frame_summary["base_shear_wy_kN"])
        assert math.isclose(got_wx, exp_wx * gamma_n, rel_tol=1e-2), f"Wind X mismatch: {got_wx} vs {exp_wx * gamma_n}"
        assert math.isclose(got_wy, exp_wy * gamma_n, rel_tol=1e-2), f"Wind Y mismatch: {got_wy} vs {exp_wy * gamma_n}"
