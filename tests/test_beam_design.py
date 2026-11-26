"""Unit test kiểm chứng bộ giải khung FEM và module tính cốt thép dầm."""

from core.analysis.frame_solver import FrameMember, FrameNode, solve_frame_2d
from core.design.beam_design import design_beam


def test_fem_simply_supported_beam_exact_moment():
    """Kiểm chứng dầm đơn nhịp L=4m, tải đều w=10 kN/m -> M_mid = w*L^2/8 = 20 kN.m."""
    nodes = [
        FrameNode(0, 0.0, 0.0, restraints=(True, True, False)),
        FrameNode(1, 4.0, 0.0, restraints=(False, True, False)),
    ]
    members = [FrameMember("D1", 0, 1, "beam", "T1", 200, 400, 30000.0)]
    sol = solve_frame_2d(nodes, members, nodal_loads={}, member_udls={"D1": 10.0})
    mf = sol.member_forces["D1"]
    assert abs(mf.M_max_pos_kNm - 20.0) < 0.05
    assert abs(mf.V_max_abs_kN - 20.0) < 0.05


def test_beam_design_passes_typical_townhouse():
    res = design_beam(
        beam_id="D1-T1",
        story_name="Lầu 1",
        span_m=4.5,
        b_mm=200,
        h_mm=400,
        M_left_neg_kNm=75.0,
        M_mid_pos_kNm=55.0,
        M_right_neg_kNm=75.0,
        V_max_kN=95.0,
        concrete_grade="B25",
        main_rebar_grade="CB400-V",
        stirrup_rebar_grade="CB240-T",
    )
    assert res.overall_status == "ĐẠT"
    assert res.top_left.As_prov_mm2 >= res.top_left.As_req_mm2
    assert res.shear.ok
# --- BỔ SUNG VÀO CUỐI FILE tests/test_beam_design.py ---

from core.design.beam_design import _select_beam_longitudinal_rebar
from utils.plotting import _compute_beam_zone_coords


def test_rebar_detailing_follows_tcvn_5574_rules():
    """Kiểm chứng 2Ø20+1Ø18 trong dầm b=200mm đặt chung Hàng 1; tách Hàng 2 phải >= 2 thanh đối xứng."""
    m_pts, a_pts, in_l1 = _compute_beam_zone_coords(200, 400, 2, 20, 1, 18, is_top=False, cover=25)
    assert in_l1 is True
    assert len(a_pts) == 1
    assert abs(a_pts[0][0] - 100.0) < 1.0  # Nằm chính giữa Hàng 1

    # Với diện tích lớn buộc tách 2 lớp trong dầm b=200mm -> Hàng 2 phải >= 2 thanh (không bao giờ 1 thanh lẻ)
    n_m, d_m, n_a, d_a, _, _, flag_l1 = _select_beam_longitudinal_rebar(1050.0, b_mm=200, is_top=True)
    if not flag_l1:
        assert n_a >= 2