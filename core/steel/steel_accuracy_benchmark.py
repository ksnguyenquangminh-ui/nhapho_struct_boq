"""Bộ 8 Bài toán Kiểm chuẩn Độ chính xác Tính toán Độc lập (Hand-Calculation & SAP2000/ETABS Verification Suite)
cho ứng dụng nhapho_struct_boq."""

from __future__ import annotations

import math
from typing import Any, Dict, List

from core.analysis.space_frame_solver_3d import FrameNode3D
from core.steel.steel_advanced_mechanics import (
    calc_mu_single_story_sway_tcvn5575,
    calc_p_delta_stability,
    calc_phi_e_tcvn5575,
)
from core.steel.steel_connections_fire_boq import (
    calc_section_fire_surface_params,
    check_endplate_prying_and_bearing,
    check_panel_zone_shear,
)
from core.steel.steel_space_frame_3d import (
    SteelMember3D,
    solve_steel_space_frame_3d_batch,
    solve_tension_only_3d_combo,
)
from core.steel.zamil_fem import run_zamil_fem_analysis
from core.steel.zamil_geometry import calc_i_section_props
from exporters.steel_shop_drawing_dxf import (
    build_townhouse_shop_drawing_data,
    build_zamil_shop_drawing_data,
)
from models.project_model import ProjectInfo


def _rec(
    bm_id: str,
    category: str,
    title: str,
    exact_val: float,
    app_val: float,
    unit: str,
    tol_pct: float,
    note: str,
) -> Dict[str, Any]:
    denom = max(abs(exact_val), 1e-9)
    rel_err = abs(app_val - exact_val) / denom * 100.0 if abs(exact_val) > 1e-9 else abs(app_val) * 100.0
    return {
        "id": bm_id,
        "category": category,
        "title": title,
        "exact_val": round(exact_val, 4),
        "app_val": round(app_val, 4),
        "unit": unit,
        "rel_err_pct": round(rel_err, 4),
        "tol_pct": tol_pct,
        "passed": bool(rel_err <= tol_pct),
        "note": note,
    }


def run_full_accuracy_verification_suite() -> Dict[str, Any]:
    """Chạy trọn bộ 8 bài toán kiểm chuẩn giải tích độc lập và trả về báo cáo sai số định lượng."""
    rows: List[Dict[str, Any]] = []

    # BM-01: Tải trọng gió TCVN 2737:2023 (γ_f = 2.1) & Cân bằng tĩnh học Zamil 2D
    info = ProjectInfo(project_name="Benchmark Accuracy 64", location="TP. Hồ Chí Minh", wind_zone="II", terrain_category="B")
    zfem = run_zamil_fem_analysis(info, info.steel_zamil)
    wm = zfem["loads"]["wind_meta"]
    ratio_gf = float(wm["w_base_d_kN_m2"]) / max(float(wm["w_base_k_kN_m2"]), 1e-6)
    rows.append(_rec("BM-01a", "Tải trọng TCVN 2737", "Hệ số vượt tải gió γ_f = W_d / W_k", 2.1000, ratio_gf, "-", 0.25, "TCVN 2737:2023 §10.2 (γ_f = 2.1)"))
    rows.append(_rec("BM-01b", "Cân bằng FEM 2D", "Sai số cân bằng lực toàn khung Zamil (ΣF=0)", 0.0000, float(zfem["max_equilibrium_err_kN"]), "kN", 0.05, "Kiểm chứng ΣFx = ΣFy = 0 trên mọi tổ hợp"))

    # BM-02: Khung cổng 2 khớp Kleinlogel / SAP2000 (L=12m, H=6m, q=20 kN/m)
    L, H, q = 12.0, 6.0, 20.0
    A, Iy, Iz, J, E_MPa = 1.0, 1.0e-3, 1.0e-3, 1.0e-3, 200000.0
    pin = (True, True, True, False, False, False)
    n_p = [
        FrameNode3D(0, 0.0, 0.0, 0.0, restraints=pin),
        FrameNode3D(1, 0.0, 0.0, H, restraints=(False, True, False, True, False, True)),
        FrameNode3D(2, L, 0.0, H, restraints=(False, True, False, True, False, True)),
        FrameNode3D(3, L, 0.0, 0.0, restraints=pin),
    ]
    m_p = [
        SteelMember3D("CL", "column", "CL", 0, 1, A, Iy, Iz, J, E_MPa=E_MPa),
        SteelMember3D("BM", "main_beam", "BM", 1, 2, A, Iy, Iz, J, E_MPa=E_MPa),
        SteelMember3D("CR", "column", "CR", 3, 2, A, Iy, Iz, J, E_MPa=E_MPa),
    ]
    sol_p = solve_steel_space_frame_3d_batch(n_p, m_p, {"Q": ({"BM": (0.0, 0.0, -q)}, {})})["Q"]
    H_exact = (q * L ** 2) / (4.0 * H * (2.0 * (H / L) + 3.0))
    rows.append(_rec("BM-02a", "FEM Khung cổng (SAP2000)", "Lực đẩy ngang chân cột H = qL² / 4H(2k+3)", H_exact, abs(sol_p["reactions"][0][0]), "kN", 0.50, "Kleinlogel: H = 30.0 kN"))
    rows.append(_rec("BM-02b", "FEM Khung cổng (SAP2000)", "Mô-men nách khung M_nách = H·h", H_exact * H, abs(sol_p["member_forces"]["BM"]["My_i"]), "kN·m", 0.50, "Kleinlogel: M = 180.0 kN·m"))

    # BM-03: Công-xôn 3D 6-DOF chịu đồng thời (Fx, Fy, Fz, Tx)
    Lc = 5.0
    Ac, Iyc, Izc, Jc = 0.012, 2.5e-4, 0.8e-4, 1.2e-5
    Ec_kN = E_MPa * 1000.0
    Gc_kN = Ec_kN / (2.0 * 1.3)
    Fx, Fy, Fz, Tx = 100.0, 30.0, -50.0, 20.0
    nc = [FrameNode3D(0, 0.0, 0.0, 0.0, restraints=(True,) * 6), FrameNode3D(1, Lc, 0.0, 0.0, restraints=(False,) * 6)]
    mc = [SteelMember3D("CANT", "main_beam", "Cant", 0, 1, Ac, Iyc, Izc, Jc, E_MPa=E_MPa)]
    sol_c = solve_steel_space_frame_3d_batch(nc, mc, {"C3D": ({}, {1: (Fx, Fy, Fz, Tx, 0.0, 0.0)})})["C3D"]
    uz_exact = abs(Fz) * (Lc ** 3) / (3.0 * Ec_kN * Iyc) * 1000.0
    uy_exact = abs(Fy) * (Lc ** 3) / (3.0 * Ec_kN * Izc) * 1000.0
    rx_exact = abs(Tx) * Lc / (Gc_kN * Jc)
    rows.append(_rec("BM-03a", "FEM 3D 6-DOF (SBVL)", "Độ võng đứng đầu công-xôn uz = Pz·L³ / 3EIy", uz_exact, abs(sol_c["displacements"][1][2]) * 1000.0, "mm", 0.05, "Chính xác uốn trục mạnh 3D"))
    rows.append(_rec("BM-03b", "FEM 3D 6-DOF (SBVL)", "Chuyển vị ngang công-xôn uy = Py·L³ / 3EIz", uy_exact, abs(sol_c["displacements"][1][1]) * 1000.0, "mm", 0.05, "Chính xác uốn trục yếu 3D"))
    rows.append(_rec("BM-03c", "FEM 3D 6-DOF (SBVL)", "Góc xoắn St. Venant θx = Tx·L / GJ", rx_exact, abs(sol_c["displacements"][1][3]), "rad", 0.05, "Chính xác độ cứng xoắn 6-DOF"))

    # BM-04: Dầm liên tục 2 nhịp đều (Clapeyron: L=6m, q=25 kN/m)
    Lb, qb = 6.0, 25.0
    n_b = [
        FrameNode3D(0, 0.0, 0.0, 0.0, restraints=(True, True, True, True, False, True)),
        FrameNode3D(1, Lb, 0.0, 0.0, restraints=(False, True, True, True, False, True)),
        FrameNode3D(2, 2.0 * Lb, 0.0, 0.0, restraints=(False, True, True, True, False, True)),
    ]
    m_b = [
        SteelMember3D("S1", "main_beam", "S1", 0, 1, 0.05, 5e-4, 5e-4, 1e-4, E_MPa=E_MPa),
        SteelMember3D("S2", "main_beam", "S2", 1, 2, 0.05, 5e-4, 5e-4, 1e-4, E_MPa=E_MPa),
    ]
    sol_b = solve_steel_space_frame_3d_batch(n_b, m_b, {"Q2": ({"S1": (0.0, 0.0, -qb), "S2": (0.0, 0.0, -qb)}, {})})["Q2"]
    M_sup_exact = qb * (Lb ** 2) / 8.0
    R_mid_exact = 10.0 * qb * Lb / 8.0
    rows.append(_rec("BM-04a", "Dầm liên tục (Clapeyron)", "Mô-men gối giữa 2 nhịp M = qL²/8", M_sup_exact, abs(sol_b["member_forces"]["S1"]["My_j"]), "kN·m", 0.05, "Phương trình 3 mô-men"))
    rows.append(_rec("BM-04b", "Dầm liên tục (Clapeyron)", "Phản lực gối giữa R = 10qL/8", R_mid_exact, abs(sol_b["reactions"][1][2]), "kN", 0.05, "Cân bằng tải 2 nhịp đều"))

    # BM-05: Hệ giằng X phi tuyến Tension-Only (đảo 2 chiều gió +X và -X)
    Hb, Lb_x, P_x = 4.0, 6.0, 100.0
    cos_a = Lb_x / math.hypot(Lb_x, Hb)
    bn = [
        FrameNode3D(0, 0.0, 0.0, 0.0, restraints=(True,) * 6),
        FrameNode3D(1, Lb_x, 0.0, 0.0, restraints=(True,) * 6),
        FrameNode3D(2, 0.0, 0.0, Hb, restraints=(False, True, False, True, True, True)),
        FrameNode3D(3, Lb_x, 0.0, Hb, restraints=(False, True, False, True, True, True)),
    ]
    bm = [
        SteelMember3D("CL", "strut", "C", 0, 2, 0.01, 1e-9, 1e-9, 1e-9, E_MPa=E_MPa),
        SteelMember3D("CR", "strut", "C", 1, 3, 0.01, 1e-9, 1e-9, 1e-9, E_MPa=E_MPa),
        SteelMember3D("TOP", "strut", "Top", 2, 3, 0.01, 1e-6, 1e-6, 1e-6, E_MPa=E_MPa),
        SteelMember3D("BR1", "brace", "Diag1", 0, 3, 0.001, 1e-9, 1e-9, 1e-9, E_MPa=E_MPa),
        SteelMember3D("BR2", "brace", "Diag2", 1, 2, 0.001, 1e-9, 1e-9, 1e-9, E_MPa=E_MPa),
    ]
    res_pos, _ = solve_tension_only_3d_combo(bn, bm, {}, {2: (P_x, 0.0, 0.0, 0.0, 0.0, 0.0)}, "P+", "ULS", "+X")
    res_neg, _ = solve_tension_only_3d_combo(bn, bm, {}, {3: (-P_x, 0.0, 0.0, 0.0, 0.0, 0.0)}, "P-", "ULS", "-X")
    N_exact = P_x / cos_a
    rows.append(_rec("BM-05a", "Phi tuyến Tension-Only", "Lực kéo thanh giằng BR1 dưới gió +X (P/cosα)", N_exact, abs(res_pos["member_forces"]["BR1"]["N_i"]), "kN", 0.50, "BR2 nén tự động tắt về 0"))
    rows.append(_rec("BM-05b", "Phi tuyến Tension-Only", "Đảo chiều gió -X -> BR2 gánh trọn P/cosα", N_exact, abs(res_neg["member_forces"]["BR2"]["N_i"]), "kN", 0.50, "BR1 tự tắt, BR2 chịu kéo đối xứng"))

    # BM-06: Ổn định Thép TCVN 5575:2024 (Phụ lục E μ, Bảng D.3 φ_e & P-Δ B2)
    mu_exact = math.sqrt((0.80 + 0.56) / (0.80 + 0.14))
    mu_app = calc_mu_single_story_sway_tcvn5575(10000.0, 8.0, 16000.0, 16.0, is_base_fixed=True)
    pd_app = calc_p_delta_stability(2000.0, 50.0, 30.0, 8.0)
    phi_e_app = calc_phi_e_tcvn5575(2.0, 1.0)
    rows.append(_rec("BM-06a", "TCVN 5575:2024 PL.E", "Hệ số chiều dài tính toán μ (n=0.80, Ngàm)", mu_exact, mu_app, "-", 0.15, "μ = √((n+0.56)/(n+0.14))"))
    rows.append(_rec("BM-06b", "Ổn định bậc 2 P-Δ", "Hệ số khuếch đại bậc 2 B2 = 1/(1-θ) tại θ=0.15", 1.0 / 0.85, pd_app["B2"], "-", 0.15, "P=2000kN, V=50kN, Δ=30mm, H=8m"))
    rows.append(_rec("BM-06c", "TCVN 5575:2024 Bảng D.3", "Tra nội suy 2D φ_e tại (λ_bar=2.0, m_ef=1.0)", 0.4400, phi_e_app, "-", 0.05, "Khớp chính xác nút lưới Bảng D.3"))

    # BM-07: Liên kết Component Method (Prying T-stub & Panel Zone Shear)
    pr = check_endplate_prying_and_bearing(60.0, 20.0, 20, 16, 310.0, 400.0, 245.0, 260, m_mm=42.0, e_mm=40.0)
    f1_exact = (4.0 * (0.25 * 218.0 * (16.0 ** 2) * 310.0 / 1e6)) / 0.042
    pz = check_panel_zone_shear(300.0, 500.0, 14.0, 40.0, 400.0, 8.0, 200.0, 12.0, 180.0, 310.0)
    vwp_rd_exact = (0.90 * (400.0 - 24.0) * 8.0 * 180.0) / 1e3
    rows.append(_rec("BM-07a", "Component Method", "T-stub Mode 1 sức kháng chảy dẻo F_T,1,Rd", f1_exact, pr["F_mode1_kN"], "kN", 0.20, "EN 1993-1-8 Bảng 6.2 (l_eff=218mm)"))
    rows.append(_rec("BM-07b", "Component Method", "Sức kháng cắt vùng bụng cột V_wp,Rd", vwp_rd_exact, pz["V_wp_Rd_kN"], "kN", 0.20, "0.9·Avc·fv = 487.3 kN"))

    # BM-08: BOQ Sơn PCCC (Ap/V 3 mặt vs 4 mặt) & Hình học CNC Shop Drawing
    sec_h300 = calc_i_section_props("H300", 300.0, 300.0, 10.0, 15.0)
    hp4_exact = (2 * 300 + 4 * 300 - 2 * 10) / 1000.0
    hp3_exact = (2 * 300 + 3 * 300 - 2 * 10) / 1000.0
    apv4_exact = hp4_exact / (sec_h300.area_cm2 * 1e-4)
    p4 = calc_section_fire_surface_params(sec_h300, exposed_sides=4)
    p3 = calc_section_fire_surface_params(sec_h300, exposed_sides=3)
    rows.append(_rec("BM-08a", "BOQ PCCC (QCVN 06)", "Chu vi lộ lửa 3 mặt dầm đỡ Deck (H300×300)", hp3_exact, p3["Hp_m"], "m", 0.15, "Hp,3 = 2h + 3bf - 2tw = 1.480 m"))
    rows.append(_rec("BM-08b", "BOQ PCCC (QCVN 06)", "Hệ số tiết diện Ap/V 4 mặt (H300×300)", apv4_exact, p4["Ap_V"], "m⁻¹", 0.15, "Ap/V = Hp / A"))

    z_sd = build_zamil_shop_drawing_data(info)
    t_sd = build_townhouse_shop_drawing_data(info)
    all_plates = z_sd["plates"] + t_sd["plates"]
    all_ok_cnt = sum(1 for p in all_plates if p["spacing_ok"])
    rows.append(_rec("BM-08c", "Shop Drawing CNC", "Tỷ lệ bản mã đạt khoảng cách lỗ TCVN Bảng 38", float(len(all_plates)), float(all_ok_cnt), "bản mã", 0.01, "100% bản mã Zamil + Nhà phố đạt e≥1.5d0, p≥2.5d0"))

    n_pass = sum(1 for r in rows if r["passed"])
    max_err = max((r["rel_err_pct"] for r in rows), default=0.0)
    return {
        "total_checks": len(rows),
        "passed_checks": n_pass,
        "all_passed": (n_pass == len(rows)),
        "max_rel_err_pct": round(max_err, 4),
        "rows": rows,
    }
