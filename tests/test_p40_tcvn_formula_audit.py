"""Kiểm thử giải tích bằng tay Đợt Hotfix Công thức P4.0 (TCVN 5574:2018, 2737:2023 & 10304:2025)."""

from __future__ import annotations

import math

from config.materials import calc_xi_R, get_concrete, get_rebar
from core.analysis.beam_analysis import FrameBuildConfig, analyze_townhouse_frame
from core.design.advanced_tcvn_checks import _CONC_SLS_TABLE
from core.design.beam_design import design_beam
from core.design.column_design import _solve_symmetrical_as_one_face, design_column
from core.design.foundation_design import design_pile_cap
from models.project_model import ProjectInfo


def test_p40_column_small_eccentricity_exact_equilibrium():
    """Kiểm chứng cân bằng đồng thời (N, M) cho cột nén lệch tâm bé — tránh thiếu thép 10-18%."""
    conc = get_concrete("B25")
    rebar = get_rebar("CB400-V")
    xi_r = calc_xi_R(rebar.name)
    b_mm, h_mm, a_mm = 200, 300, 43.0
    h0_mm = h_mm - a_mm

    # N = 600 kN -> x1 = 206.9 mm > xi_R * h0 = 137.1 mm (Lệch tâm bé), M = 90 kNm
    as_face, _lam, eta, case_name, stab_ok = _solve_symmetrical_as_one_face(
        N_kN=600.0,
        M_kNm=90.0,
        b_mm=b_mm,
        h_mm=h_mm,
        h0_mm=h0_mm,
        a_mm=a_mm,
        l0_mm=2400.0,
        Rb_MPa=conc.Rb,
        Eb_MPa=conc.Eb,
        Rs_MPa=rebar.Rs,
        Rsc_MPa=rebar.Rsc,
        Es_MPa=rebar.Es,
        xi_R=xi_r,
    )
    assert stab_ok is True
    assert case_name == "Lệch tâm bé"
    assert as_face > 800.0  # Lỗi cũ cho ~724 mm² (thiếu ~15%)

    # Kiểm chứng lại cân bằng lực dọc & mô-men độc lập với nghiệm As vừa tìm được
    N_N = 600_000.0
    e0_mm = max(90e6 / N_N, max(2400.0 / 600.0, h_mm / 30.0, 10.0))
    e_mm = eta * e0_mm + 0.5 * h_mm - a_mm

    def _sig_s(x_v: float) -> float:
        return max(-rebar.Rsc, min(rebar.Rs, rebar.Es * 0.0035 * (0.8 * h0_mm / x_v - 1.0)))

    lo, hi = 1.0, float(h_mm)
    for _ in range(50):
        mid = 0.5 * (lo + hi)
        if conc.Rb * b_mm * mid + (rebar.Rsc - _sig_s(mid)) * as_face < N_N:
            lo = mid
        else:
            hi = mid
    x_eq = 0.5 * (lo + hi)
    n_check = conc.Rb * b_mm * x_eq + (rebar.Rsc - _sig_s(x_eq)) * as_face
    m_cap = conc.Rb * b_mm * x_eq * (h0_mm - 0.5 * x_eq) + rebar.Rsc * as_face * (h0_mm - a_mm)

    assert abs(n_check - N_N) / N_N < 1e-3
    assert m_cap >= N_N * e_mm * 0.999

    # Kiểm tra cả vùng nén toàn tiết diện (N > Rb*b*h = 870 kN) và thép CB500-V (Rsc < Rs)
    r_cb500 = get_rebar("CB500-V")
    as_hi_n, _, _, case_hi, ok_hi = _solve_symmetrical_as_one_face(
        N_kN=1100.0,
        M_kNm=35.0,
        b_mm=b_mm,
        h_mm=h_mm,
        h0_mm=h0_mm,
        a_mm=a_mm,
        l0_mm=2400.0,
        Rb_MPa=conc.Rb,
        Eb_MPa=conc.Eb,
        Rs_MPa=r_cb500.Rs,
        Rsc_MPa=r_cb500.Rsc,
        Es_MPa=r_cb500.Es,
        xi_R=calc_xi_R("CB500-V"),
    )
    assert ok_hi is True and case_hi == "Lệch tâm bé" and as_hi_n > 350.0


def test_p40_pile_cap_3_piles_checks_both_y_sides():
    """Đài 3 cọc bất đối xứng theo Y (1 cọc phía +Y, 2 cọc phía -Y) phải kiểm tra đủ 2 phía."""
    res_3 = design_pile_cap(
        foundation_id="M1",
        axis_id="A-1",
        N_std_kN=720.0,
        N_design_kN=880.0,
        M_design_kNm=20.0,
        col_b_mm=220,
        col_h_mm=300,
        pile_section_mm=250,
        pile_capacity_kN=380.0,
        Df_m=1.2,
        concrete_grade="B25",
        rebar_grade="CB400-V",
        Mx_design_kNm=20.0,
        My_design_kNm=35.0,
    )
    assert res_3.pile_count == 3
    assert res_3.punch_ok is True
    assert res_3.overall_status == "ĐẠT"

    # Đối chiếu đài 4 cọc đối xứng vẫn hoạt động ổn định
    res_4 = design_pile_cap(
        foundation_id="M2",
        axis_id="A-2",
        N_std_kN=1050.0,
        N_design_kN=1250.0,
        M_design_kNm=30.0,
        col_b_mm=250,
        col_h_mm=350,
        pile_section_mm=250,
        pile_capacity_kN=380.0,
        Df_m=1.2,
        concrete_grade="B25",
        rebar_grade="CB400-V",
        Mx_design_kNm=30.0,
        My_design_kNm=25.0,
    )
    assert res_4.pile_count == 4
    assert res_4.overall_status == "ĐẠT"


def test_p40_beam_2layer_alpha_m_and_heavy_torsion_side_rebar():
    """Dầm tách 2 lớp phải báo đúng alpha_m theo h0_2l; dầm xoắn nặng không được fallback về 2Ø12."""
    # 1. Dầm 200x400 chịu mô-men lớn buộc tách 2 lớp
    res_2l = design_beam(
        beam_id="D-2L",
        story_name="Tầng 2",
        span_m=4.5,
        b_mm=200,
        h_mm=400,
        M_left_neg_kNm=115.0,
        M_mid_pos_kNm=70.0,
        M_right_neg_kNm=115.0,
        V_max_kN=95.0,
        concrete_grade="B25",
        main_rebar_grade="CB400-V",
        stirrup_rebar_grade="CB240-T",
    )
    if not res_2l.top_left.add_in_layer1 and res_2l.top_left.ok:
        conc = get_concrete("B25")
        h0_2l = 400.0 - (25.0 + 18.0 + 22.0)
        exp_alpha = (115.0 * 1e6) / (conc.Rb * 200.0 * (h0_2l ** 2))
        assert math.isclose(res_2l.top_left.alpha_m, exp_alpha, rel_tol=1e-2)

    # 2. Dầm chịu xoắn nặng (0.5 * Asl_t > 2Ø20 = 628.3 mm²) không được rớt về 2Ø12
    res_tor = design_beam(
        beam_id="D-TOR",
        story_name="Tầng 2",
        span_m=4.5,
        b_mm=350,
        h_mm=600,
        M_left_neg_kNm=80.0,
        M_mid_pos_kNm=60.0,
        M_right_neg_kNm=80.0,
        V_max_kN=90.0,
        concrete_grade="B30",
        main_rebar_grade="CB400-V",
        stirrup_rebar_grade="CB300-V",
        T_max_kNm=85.0,
    )
    assert res_tor.torsion.needs_torsion_rebar is True
    assert res_tor.torsion.Asl_torsion_mm2 > 1300.0
    assert not res_tor.torsion.side_rebar_label.startswith("2Ø12")
    assert res_tor.torsion.side_rebar_label.startswith("4Ø")


def test_p40_materials_b40_and_b225_sync():
    """Đồng bộ B40 (TCVN 5574:2018 Bảng 6-7-10) và Rbn B22.5 = 16.5 MPa."""
    b40 = get_concrete("B40")
    assert b40.Rbn == 29.0 and b40.Rbtn == 2.10
    assert b40.Rb == 22.0 and b40.Rbt == 1.40 and b40.Eb == 36000.0

    b225 = get_concrete("B22.5")
    assert b225.Rbn == 16.5
    assert _CONC_SLS_TABLE["B22.5"][0] == b225.Rbn


def test_p40_uls6_uls7_uses_09_characteristic_dead_load():
    """Tổ hợp ULS-6/7 phải dùng đúng 0.9 * tĩnh tải tiêu chuẩn (Điều 5.1 TCVN 2737:2023)."""
    info = ProjectInfo()
    info.ensure_story_layouts()
    bundle = analyze_townhouse_frame(info, FrameBuildConfig(direction="X", axis_index=0, include_wind=True))
    sol_u1 = bundle.combo_solutions["ULS-1"]
    sol_u6 = bundle.combo_solutions["ULS-6"]
    sol_u7 = bundle.combo_solutions["ULS-7"]
    def _sum_ry(sol) -> float:
        reac = getattr(sol, "reactions", None) or getattr(sol, "support_reactions", None) or {}
        return sum(float(v[1]) for v in reac.values())

    ry_u1 = _sum_ry(sol_u1)
    ry_u6 = _sum_ry(sol_u6)
    ry_u7 = _sum_ry(sol_u7)
    assert math.isclose(ry_u6, ry_u7, rel_tol=1e-4)
    # Tổng phản lực đứng ULS-6/7 phải nhỏ hơn rõ rệt so với ULS-1 (chỉ gồm 0.9*TT_tc, không hoạt tải)
    assert 0.45 * ry_u1 < ry_u6 < 0.85 * ry_u1
