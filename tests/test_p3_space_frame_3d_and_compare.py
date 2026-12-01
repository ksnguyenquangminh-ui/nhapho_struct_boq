"""Kiểm thử bộ giải Khung không gian 3D (6 DOF/nút), phân tích toàn nhà 3D và bộ so sánh 2D vs 3D."""

from __future__ import annotations

import math

import pytest

from core.analysis.building_analysis import analyze_full_building
from core.analysis.compare_2d_3d import compare_2d_vs_3d_analysis
from core.analysis.space_frame_analysis import analyze_full_building_3d
from core.analysis.space_frame_solver_3d import (
    FrameMember3D,
    FrameNode3D,
    solve_space_frame_3d,
)
from models.project_model import ProjectInfo


def test_space_frame_3d_fixed_beam_exact_analytical() -> None:
    """Dầm 2 đầu ngàm 3D chịu UDL w=20 kN/m, L=6m: M_gối = -wL^2/12 = -60, M_nhịp = wL^2/24 = 30, V = 60."""
    nodes = [
        FrameNode3D(1, 0.0, 0.0, 0.0, "N1", 0, (True, True, True, True, True, True)),
        FrameNode3D(2, 6.0, 0.0, 0.0, "N2", 0, (True, True, True, True, True, True)),
    ]
    members = [
        FrameMember3D("B1", 1, 2, "beam", "T2", b_mm=250, h_mm=500, E_MPa=30000.0, axis_dir="X"),
    ]
    sol = solve_space_frame_3d(nodes, members, {}, {"B1": 20.0}, combo_code="TEST-FIX")
    mf = sol.member_forces["B1"]

    assert sol.equilibrium_err_kN < 1e-3
    assert math.isclose(sol.total_base_Rz_kN, 120.0, rel_tol=1e-4)
    assert math.isclose(mf.M_left_kNm, -60.0, abs_tol=0.1)
    assert math.isclose(mf.M_right_kNm, -60.0, abs_tol=0.1)
    assert math.isclose(mf.M_mid_max_kNm, 30.0, abs_tol=0.1)
    assert math.isclose(mf.V_max_abs_kN, 60.0, abs_tol=0.1)


def test_space_frame_3d_simple_beam_exact_analytical() -> None:
    """Dầm đơn giản 3D khớp 2 đầu chịu UDL w=12 kN/m, L=5m: M_mid = wL^2/8 = 37.5 kNm."""
    nodes = [
        FrameNode3D(1, 0.0, 0.0, 0.0, "N1", 0, (True, True, True, True, False, True)),
        FrameNode3D(2, 5.0, 0.0, 0.0, "N2", 0, (False, True, True, True, False, True)),
    ]
    members = [
        FrameMember3D("B1", 1, 2, "beam", "T2", b_mm=200, h_mm=400, E_MPa=30000.0, axis_dir="X"),
    ]
    sol = solve_space_frame_3d(nodes, members, {}, {"B1": 12.0}, combo_code="TEST-PIN")
    mf = sol.member_forces["B1"]

    assert sol.equilibrium_err_kN < 1e-3
    assert math.isclose(mf.M_left_kNm, 0.0, abs_tol=0.05)
    assert math.isclose(mf.M_right_kNm, 0.0, abs_tol=0.05)
    assert math.isclose(mf.M_mid_max_kNm, 37.5, abs_tol=0.1)


def test_space_frame_3d_portal_biaxial_and_diaphragm() -> None:
    """Khung không gian 1 tầng 4 cột chịu đồng thời tải đứng + gió X + gió Y: cân bằng 6 thành phần & sàn cứng."""
    nodes = [
        FrameNode3D(1, 0.0, 0.0, 0.0, "B-1A", 0, (True, True, True, True, True, True)),
        FrameNode3D(2, 4.0, 0.0, 0.0, "B-2A", 0, (True, True, True, True, True, True)),
        FrameNode3D(3, 0.0, 5.0, 0.0, "B-1B", 0, (True, True, True, True, True, True)),
        FrameNode3D(4, 4.0, 5.0, 0.0, "B-2B", 0, (True, True, True, True, True, True)),
        FrameNode3D(5, 0.0, 0.0, 3.6, "T-1A", 1),
        FrameNode3D(6, 4.0, 0.0, 3.6, "T-2A", 1),
        FrameNode3D(7, 0.0, 5.0, 3.6, "T-1B", 1),
        FrameNode3D(8, 4.0, 5.0, 3.6, "T-2B", 1),
    ]
    members = [
        FrameMember3D("C1", 1, 5, "column", "T1", 250, 300, 30000.0, axis_dir="Z"),
        FrameMember3D("C2", 2, 6, "column", "T1", 250, 300, 30000.0, axis_dir="Z"),
        FrameMember3D("C3", 3, 7, "column", "T1", 250, 300, 30000.0, axis_dir="Z"),
        FrameMember3D("C4", 4, 8, "column", "T1", 250, 300, 30000.0, axis_dir="Z"),
        FrameMember3D("BX1", 5, 6, "beam", "T1", 200, 400, 30000.0, axis_dir="X"),
        FrameMember3D("BX2", 7, 8, "beam", "T1", 200, 400, 30000.0, axis_dir="X"),
        FrameMember3D("BY1", 5, 7, "beam", "T1", 200, 400, 30000.0, axis_dir="Y"),
        FrameMember3D("BY2", 6, 8, "beam", "T1", 200, 400, 30000.0, axis_dir="Y"),
    ]
    nodal = {5: (30.0, 20.0, 0.0, 0.0, 0.0, 0.0)}
    udls = {"BX1": 15.0, "BX2": 15.0, "BY1": 10.0, "BY2": 10.0}
    sol = solve_space_frame_3d(nodes, members, nodal, udls, combo_code="TEST-3D", diaphragm_levels=[1])

    assert sol.equilibrium_err_kN < 1e-2
    assert math.isclose(sol.total_base_Rz_kN, 2 * 15.0 * 4.0 + 2 * 10.0 * 5.0, rel_tol=1e-4)
    assert math.isclose(sol.total_base_Rx_kN, -30.0, abs_tol=1e-2)
    assert math.isclose(sol.total_base_Ry_kN, -20.0, abs_tol=1e-2)
    # Cột chịu đồng thời Mx và My
    assert sol.member_forces["C1"].Mx_col_max_kNm > 0.0
    assert sol.member_forces["C1"].My_col_max_kNm > 0.0


def test_full_building_3d_conservation_and_2d_vs_3d_comparison() -> None:
    """Phân tích toàn nhà 3D bảo toàn 100% tải đứng Tab 2, đồng bộ cấu kiện và so sánh 2D vs 3D đầy đủ."""
    info = ProjectInfo()
    info.stairwell.enabled = True
    info.ensure_story_layouts(force_reset=True)

    res2d = analyze_full_building(info, include_wind=True, use_wall_layout=True)
    res3d = analyze_full_building_3d(info, include_wind=True, use_wall_layout=True, rigid_diaphragm=True, res2d_ref=res2d)

    assert res3d.analysis_mode == "3D"
    assert res3d.lt_vs_fem_diff_pct < 0.25
    assert res3d.space_frame_summary["max_equilibrium_err_kN"] < 0.05
    assert len(res3d.all_beam_envelopes) == len(res2d.all_beam_envelopes)
    assert len(res3d.all_column_envelopes) == len(res2d.all_column_envelopes)
    assert len(res3d.all_support_envelopes) == len(res2d.all_support_envelopes)
    assert res3d.max_drift_x_mm > 0.0 and res3d.max_drift_y_mm > 0.0

    # So sánh 2D vs 3D
    cmp = compare_2d_vs_3d_analysis(info, res2d, res3d)
    assert len(cmp.kpi_rows) >= 8
    assert len(cmp.beam_rows) > 0
    assert len(cmp.column_rows) > 0
    assert len(cmp.support_rows) > 0
    assert len(cmp.notes) >= 4
    assert cmp.recommended_mode in ("2D", "3D")
    assert len(cmp.recommendation_reasons) >= 1
