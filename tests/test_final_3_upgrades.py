"""Kiểm thử 3 nâng cấp kỹ thuật cuối: Lực tập trung thực DP trong FEM, γ_n Sàn/Thang và Thuyết minh Xoắn/Móng 2P."""

from core.analysis.beam_analysis import FrameBuildConfig, analyze_townhouse_frame
from core.analysis.frame_solver import FrameMember, FrameNode, solve_frame_2d
from core.design.beam_design import design_beam
from core.design.foundation_design import design_isolated_footing, design_pile_cap
from core.design.slab_design import design_slab_panel
from core.design.stair_design import design_staircase
from models.geometry_model import SlabPanel
from models.project_model import ProjectInfo, StoryBeam
from utils.calc_notes import build_beam_calc_memo, build_foundation_calc_memo, build_slab_calc_memo, build_stair_calc_memo


def test_frame_solver_point_load_exact_closed_form():
    # Dầm 2 đầu ngàm L = 4.0m chịu lực tập trung P = 40 kN tại giữa nhịp a = 2.0m
    # Nghiệm giải tích: Mi = -PL/8 = -20.0 kNm, M_mid = +PL/8 = +20.0 kNm, Vi = +20.0 kN, Vj = -20.0 kN
    nodes = [
        FrameNode(0, 0.0, 0.0, "N0", (True, True, True)),
        FrameNode(1, 4.0, 0.0, "N1", (True, True, True)),
    ]
    members = [FrameMember("B1", 0, 1, "beam", "T2", 200, 400, 30000.0)]
    sol = solve_frame_2d(
        nodes, members, nodal_loads={0: (0.0, 0.0, 0.0), 1: (0.0, 0.0, 0.0)},
        member_udls={"B1": 0.0},
        member_point_loads={"B1": [(2.0, 40.0)]},
    )
    mf = sol.member_forces["B1"]
    assert abs(mf.M_i_kNm - (-20.0)) < 0.05
    assert abs(mf.M_j_kNm - (-20.0)) < 0.05
    assert abs(mf.M_max_pos_kNm - 20.0) < 0.05
    assert abs(mf.V_i_kN - 20.0) < 0.05
    assert abs(mf.V_j_kN - (-20.0)) < 0.05

    # Dầm kê đơn giản (khớp-khớp) L = 6.0m chịu P = 30 kN tại a = 2.0m (b = 4.0m)
    # Nghiệm giải tích: Vi = Pb/L = 20 kN, Vj = -Pa/L = -10 kN, M_max = Pab/L = 40 kNm
    nodes_ss = [
        FrameNode(0, 0.0, 0.0, "N0", (True, True, False)),
        FrameNode(1, 6.0, 0.0, "N1", (False, True, False)),
    ]
    sol_ss = solve_frame_2d(
        nodes_ss, members, nodal_loads={0: (0.0, 0.0, 0.0), 1: (0.0, 0.0, 0.0)},
        member_udls={"B1": 0.0},
        member_point_loads={"B1": [(2.0, 30.0)]},
    )
    mf_ss = sol_ss.member_forces["B1"]
    assert abs(mf_ss.M_max_pos_kNm - 40.0) < 0.05
    assert abs(mf_ss.V_i_kN - 20.0) < 0.05
    assert abs(mf_ss.V_j_kN - (-10.0)) < 0.05


def test_beam_analysis_dp_point_load_passed_to_fem():
    info = ProjectInfo()
    info.ensure_story_layouts()
    # Thêm 1 dầm phụ dọc Y gác giữa nhịp dầm chính trục 1 & trục 2 ở Tầng 1
    st0 = info.stories[0]
    mid_x = 0.5 * info.grid.x_spans_m[0]
    y0, y1 = info.grid.y_coords_m[0], info.grid.y_coords_m[1]
    st0.beams.append(
        StoryBeam(
            beam_id="DP-TEST-1",
            label="DP-1",
            beam_type="Dầm phụ",
            x1_m=mid_x,
            y1_m=y0,
            x2_m=mid_x,
            y2_m=y1,
            b_mm=150,
            h_mm=300,
            active=True,
            is_secondary=True,
        )
    )
    bundle = analyze_townhouse_frame(info, FrameBuildConfig(direction="X", axis_index=0))
    uls1_pts = bundle.combo_applied_loads["ULS-1"].get("point_loads", {})
    assert any(len(v) > 0 for v in uls1_pts.values())


def test_gamma_n_scaling_slab_and_stair():
    panel = SlabPanel(id="S1", story_name="Tầng 2", lx_m=3.6, ly_m=4.5, thickness_mm=120, usage="A1_PHONG_O", edge_condition="4_ngam")
    s_c2 = design_slab_panel(panel, "B25", "CB300-V", gamma_n=1.0)
    s_c3 = design_slab_panel(panel, "B25", "CB300-V", gamma_n=1.15)
    assert abs(s_c3.q_design_kN_m2 - round(s_c2.q_design_kN_m2 * 1.15, 3)) <= 0.01
    assert s_c3.q_std_kN_m2 == s_c2.q_std_kN_m2
    assert s_c3.est_deflection_mm == s_c2.est_deflection_mm

    st_c2 = design_staircase("TH1", "T1-T4", 3.4, 21, 260.0, 1.1, 1.1, 2.4, 130, "B25", "CB300-V", "CB400-V", "CB240-T", gamma_n=1.0)
    st_c3 = design_staircase("TH1", "T1-T4", 3.4, 21, 260.0, 1.1, 1.1, 2.4, 130, "B25", "CB300-V", "CB400-V", "CB240-T", gamma_n=1.15)
    assert st_c3.M_span_kNm_m > st_c2.M_span_kNm_m
    # §8.2.3: C3 bố trí cốt thép >= C2 nên độ cứng sau nứt D_eff >= C2 -> võng SLS không tăng theo gamma_n
    assert st_c3.est_deflection_mm <= st_c2.est_deflection_mm


def test_calc_notes_include_torsion_biaxial_and_gamma_n():
    info = ProjectInfo()
    bm = design_beam("DC-1", "Tầng 2", 4.0, 200, 400, 45.0, 35.0, 45.0, 65.0, "B25", "CB400-V", "CB240-T", T_max_kNm=10.0).to_dict()
    bm_memo = build_beam_calc_memo(info, bm)
    assert "Kiểm tra Xoắn" in bm_memo and "sườn giữa" in bm_memo

    cap = design_pile_cap("MC-A1", "A-1", 800.0, 960.0, 40.0, 250, 300, 250, 400.0, 1.5, "B25", "CB400-V", Mx_design_kNm=35.0, My_design_kNm=25.0).to_dict()
    cap_memo = build_foundation_calc_memo(info, cap)
    assert "2 phương" in cap_memo and r"P_{\min}" in cap_memo and "dạng thang" not in cap_memo

    iso = design_isolated_footing("M-A1", "A-1", 400.0, 480.0, 30.0, 200, 300, 150.0, 1.5, "B25", "CB400-V", Mx_design_kNm=30.0, My_design_kNm=25.0).to_dict()
    iso_memo = build_foundation_calc_memo(info, iso)
    assert "2 phương" in iso_memo and r"p_{\min}" in iso_memo
