"""Kiểm thử hồi quy Đợt 61: Cơ học nâng cao TCVN 5575:2024 (Phụ lục E μ, Bảng D.3 φ_e/φ_exy, P-Δ & Tension-Only 3D)."""

from __future__ import annotations

from core.steel.steel_advanced_mechanics import (
    calc_mu_multistory_sway_tcvn5575,
    calc_mu_single_story_sway_tcvn5575,
    calc_p_delta_stability,
    calc_phi_e_tcvn5575,
    check_web_stiffener_tcvn5575,
)
from core.steel.steel_space_frame_3d import run_zamil_space_frame_3d
from core.steel.townhouse_design import run_steel_townhouse_design
from core.steel.zamil_design import run_zamil_design_checks
from core.steel.zamil_geometry import calc_i_section_props
from models.project_model import ProjectInfo
from models.steel_zamil_model import SteelZamilConfig


def test_dot61_appendix_e_mu_and_table_d3_phi_e_benchmarks():
    """Kiểm chứng giới hạn giải tích Phụ lục E (μ) và đơn điệu chuẩn Bảng D.3 (φ_e, φ_exy)."""
    assert abs(calc_mu_single_story_sway_tcvn5575(10000.0, 8.0, 0.0, 24.0, is_base_fixed=True) - 2.0) < 0.01
    assert abs(calc_mu_single_story_sway_tcvn5575(10000.0, 8.0, 1e9, 24.0, is_base_fixed=True) - 1.0) < 0.01
    mu_fix = calc_mu_single_story_sway_tcvn5575(25000.0, 8.0, 20000.0, 24.0, is_base_fixed=True)
    mu_pin = calc_mu_single_story_sway_tcvn5575(25000.0, 8.0, 20000.0, 24.0, is_base_fixed=False)
    assert 1.1 <= mu_fix <= 1.9 and mu_pin > mu_fix >= 1.1

    assert abs(calc_mu_multistory_sway_tcvn5575(0.0, 0.0) - 1.0) < 0.01
    assert calc_mu_multistory_sway_tcvn5575(10.0, 1.5) > calc_mu_multistory_sway_tcvn5575(0.15, 1.5) > 1.1

    assert calc_phi_e_tcvn5575(1.0, 0.0) > calc_phi_e_tcvn5575(3.0, 0.0) > calc_phi_e_tcvn5575(5.0, 0.0)
    assert calc_phi_e_tcvn5575(2.0, 0.0) > calc_phi_e_tcvn5575(2.0, 1.0) > calc_phi_e_tcvn5575(2.0, 5.0) > calc_phi_e_tcvn5575(2.0, 25.0)

    slender_web = calc_i_section_props("Slender", 1000.0, 220.0, 6.0, 12.0)
    ws = check_web_stiffener_tcvn5575(slender_web, 206000.0, 310.0, 120.0, 180.0)
    assert ws["lam_w_bar"] > 3.2 and ws["a_max_mm"] > 0


def test_dot61_p_delta_and_tension_only_3d_bracing():
    """Kiểm chứng P-Δ (θ, B2) và thanh giằng chữ X phi tuyến Tension-Only (tắt toàn bộ giằng chịu nén)."""
    pd_stiff = calc_p_delta_stability(1000.0, 100.0, 15.0, 8.0)
    assert pd_stiff["theta"] < 0.10 and pd_stiff["B2"] == 1.0 and pd_stiff["ok"] is True

    pd_amp = calc_p_delta_stability(2500.0, 60.0, 35.0, 10.0)
    assert 0.10 < pd_amp["theta"] < 0.25 and pd_amp["B2"] > 1.15 and pd_amp["amplified"] is True

    pd_fail = calc_p_delta_stability(4000.0, 40.0, 40.0, 10.0)
    assert pd_fail["theta"] >= 0.25 and pd_fail["ok"] is False

    info = ProjectInfo(project_name="Test 61 Tension-Only", wind_zone="III", terrain_category="B")
    info.steel_zamil = SteelZamilConfig(num_spans=1, span_m=24.0, eave_height_m=8.0, num_bays=6, bay_spacing_m=6.0)
    z3 = run_zamil_space_frame_3d(info)
    assert z3["equilibrium_ok"] is True
    to_m = z3["tension_only_meta"]
    assert to_m["deactivated_comp_braces"] >= 2
    assert to_m["active_tension_braces"] >= 2
    uls_long_f = z3["combo_results"]["ULS-LONG"]["member_forces"]
    for m in z3["members"]:
        if m.group == "brace":
            assert uls_long_f[m.id]["N_i"] <= 0.05, f"Thanh giằng {m.id} vẫn chịu nén {uls_long_f[m.id]['N_i']} kN!"
    assert z3["brace_max_axial_kN"] > 10.0


def test_dot61_zamil_and_townhouse_design_expose_mu_phi_e_and_p_delta():
    """Kết quả Bước 4 cả Zamil & Nhà phố Thép trả về đủ μ tự động (PL.E), φ_e/φ_exy và chỉ số P-Δ."""
    info = ProjectInfo(project_name="Test 61 Full Design", wind_zone="II", terrain_category="B")
    z_des = run_zamil_design_checks(info)
    assert "p_delta" in z_des and "mu_x_auto" in z_des
    assert 1.0 <= z_des["mu_x_auto"] <= 3.2
    assert all("phi_e" in g and "phi_exy" in g and "web_stiffener" in g for g in z_des["group_summary"])

    t_des = run_steel_townhouse_design(info)
    assert "p_delta" in t_des and t_des["p_delta"]["B2_max"] >= 1.0
    assert all("mu_x" in c and "mu_y" in c and "phi_e" in c and "phi_exy" in c for c in t_des["column_checks"])
