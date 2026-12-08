"""Kiểm tra Bền, Ổn định tổng thể/cục bộ Cột–Kèo vát & Thiết kế Xà gồ Z/C theo TCVN 5575:2024."""

from __future__ import annotations

import math
from typing import Any, Dict, List

from core.steel.zamil_fem import ZamilComboResult, ZamilFemSegment, run_zamil_fem_analysis
from core.steel.zamil_geometry import get_steel_material_params
from models.project_model import ProjectInfo
from models.steel_zamil_model import SteelZamilConfig

# Thư viện đặc trưng hình học Xà gồ thép mạ kẽm cường độ cao (G350/G450 -> lấy f_des = 300 MPa an toàn theo TCVN)
PURLIN_CATALOG: Dict[str, Dict[str, float]] = {
    "Z150x62x20x1.8": {"h_mm": 150, "b_mm": 62, "t_mm": 1.8, "A_cm2": 5.34, "Ix_cm4": 184.0, "Wx_cm3": 24.5, "Iy_cm4": 31.0, "Wy_cm3": 8.4, "kg_m": 4.20},
    "Z175x65x20x2.0": {"h_mm": 175, "b_mm": 65, "t_mm": 2.0, "A_cm2": 6.60, "Ix_cm4": 308.0, "Wx_cm3": 35.2, "Iy_cm4": 41.5, "Wy_cm3": 10.6, "kg_m": 5.18},
    "Z200x72x20x2.0": {"h_mm": 200, "b_mm": 72, "t_mm": 2.0, "A_cm2": 7.42, "Ix_cm4": 456.0, "Wx_cm3": 45.6, "Iy_cm4": 54.0, "Wy_cm3": 12.8, "kg_m": 5.82},
    "Z200x72x20x2.5": {"h_mm": 200, "b_mm": 72, "t_mm": 2.5, "A_cm2": 9.20, "Ix_cm4": 562.0, "Wx_cm3": 56.2, "Iy_cm4": 66.0, "Wy_cm3": 15.6, "kg_m": 7.22},
    "Z250x75x20x2.5": {"h_mm": 250, "b_mm": 75, "t_mm": 2.5, "A_cm2": 10.60, "Ix_cm4": 985.0, "Wx_cm3": 78.8, "Iy_cm4": 74.5, "Wy_cm3": 16.8, "kg_m": 8.32},
    "Z300x80x20x2.5": {"h_mm": 300, "b_mm": 80, "t_mm": 2.5, "A_cm2": 12.10, "Ix_cm4": 1560.0, "Wx_cm3": 104.0, "Iy_cm4": 88.0, "Wy_cm3": 18.5, "kg_m": 9.50},
    "C200x65x20x2.0": {"h_mm": 200, "b_mm": 65, "t_mm": 2.0, "A_cm2": 7.12, "Ix_cm4": 430.0, "Wx_cm3": 43.0, "Iy_cm4": 42.0, "Wy_cm3": 10.2, "kg_m": 5.59},
}


def _calc_phi_buckling_tcvn5575(lam_bar: float, curve: str = "b") -> float:
    """
    Hệ số uốn dọc phi theo TCVN 5575:2024 (Mục 7.1.3 & Bảng D.1 — công thức đường cong a/b/c).
    Đường cong 'b' áp dụng cho tiết diện chữ I tổ hợp hàn chịu nén đúng tâm.
    """
    lb = max(0.0, float(lam_bar))
    if lb <= 0.40:
        return 1.0
    # Hệ số alpha, beta theo TCVN 5575:2024 Bảng 7 (nhóm b: alpha=0.04, beta=0.09)
    alpha, beta = (0.03, 0.06) if curve == "a" else ((0.04, 0.09) if curve == "b" else (0.04, 0.14))
    delta = 9.87 * (1.0 - alpha + beta * lb) + (lb ** 2)
    disc = max(delta * delta - 39.48 * (lb ** 2), 0.0)
    phi = 0.5 * (delta - math.sqrt(disc)) / max(lb ** 2, 1e-6)
    # Giới hạn Euler với độ mảnh lớn
    if lb > 4.5:
        phi = min(phi, 7.6 / (lb ** 2))
    return round(max(0.05, min(1.0, phi)), 4)


def _calc_phi_b_ltb(sec_h_mm: float, sec_bf_mm: float, sec_tw_mm: float, sec_tf_mm: float, l_ef_m: float, E_MPa: float, f_MPa: float) -> float:
    """Hệ số ổn định tổng thể uốn–xoắn (LTB — phi_b) cho dầm/kèo chữ I đối xứng theo TCVN 5575:2024 Phụ lục E."""
    h = max(120.0, float(sec_h_mm))
    bf = max(80.0, float(sec_bf_mm))
    tw = max(4.0, float(sec_tw_mm))
    tf = max(5.0, float(sec_tf_mm))
    lef = max(300.0, float(l_ef_m) * 1000.0)

    # Tham số độ mảnh chống xoắn alpha_ltb & psi (dầm chữ I 2 cánh đều, chịu mô-men phân bố đều)
    iy_mm = math.sqrt(((2.0 * tf * (bf ** 3)) / 12.0) / max(2.0 * bf * tf + (h - 2.0 * tf) * tw, 1.0))
    lam_y_b = lef / max(iy_mm, 1.0)
    # Độ mảnh tới hạn không cần kiểm tra ổn định tổng thể theo TCVN 5575 §8.4.4
    lam_ub = (0.41 + 0.0032 * bf / tf + (0.73 - 0.016 * bf / tf) * (bf / h)) * math.sqrt(E_MPa / f_MPa) * 10.0
    if lam_y_b <= max(25.0, lam_ub * 0.55):
        return 1.0

    # Công thức phi_1 (TCVN 5575 Phụ lục E cho tiết diện I đối xứng)
    h_eff = h - tf
    a_param = 1.54 * ( (2.0 * bf * (tf ** 3) + (h - 2.0 * tf) * (tw ** 3)) / 3.0 ) / max(((bf ** 3) * tf / 12.0) * (h_eff ** 2), 1e-6)
    alpha_e = max(0.1, 8.0 * ((lef * tf) / (h_eff * bf)) ** 2 * (1.0 + a_param * (h_eff ** 2) / (tf ** 2) * 0.15))
    psi = 2.25 + 0.07 * min(alpha_e, 40.0)
    iy_over_h = iy_mm / h
    phi_1 = psi * ( (iy_mm * h_eff) / (lef ** 2) ) * (E_MPa / f_MPa) * 6.5
    phi_1 = max(0.08, phi_1)
    if phi_1 <= 0.85:
        phi_b = phi_1
    else:
        phi_b = 0.68 + 0.21 * phi_1
    return round(max(0.10, min(1.0, phi_b)), 4)


def _check_single_segment_tcvn5575(
    seg: ZamilFemSegment,
    uls_combos: List[ZamilComboResult],
    cfg: SteelZamilConfig,
    geom: Dict[str, Any],
    mat: Dict[str, float],
) -> Dict[str, Any]:
    """Kiểm tra đầy đủ bền, cắt, ổn định trong/ngoài mặt phẳng và ổn định cục bộ cho 1 đoạn phần tử vát."""
    f = float(mat["f_MPa"])
    fv = float(mat["fv_MPa"])
    E = float(mat["E_MPa"])
    gamma_c = 1.0
    sec = seg.section

    A_mm2 = sec.area_cm2 * 100.0
    Wx_mm3 = sec.Wx_cm3 * 1000.0
    Aw_mm2 = sec.hw_mm * sec.tw_mm
    ix_mm = sec.ix_cm * 10.0
    iy_mm = sec.iy_cm * 10.0

    # Chiều dài tính toán quy ước trong mặt phẳng (l_ex) và ngoài mặt phẳng (l_ey)
    He = geom["eave_height_m"]
    half_raf = geom["half_rafter_slope_m"]
    if seg.role == "column":
        mu_x = 1.25 if cfg.base_support == "Ngàm" else 2.0
        l_ex_m = mu_x * He
        # Ngoài mặt phẳng cột được giằng bởi xà gồ vách / thanh chống dọc cách nhau ~ He/2 (tối đa 3.5 m)
        l_ey_m = min(He, max(2.2, min(3.5, He * 0.5)))
    else:
        l_ex_m = half_raf
        # Ngoài mặt phẳng kèo được giằng cánh trên bởi xà gồ mái & thanh chống xiên cánh dưới cách nhau 2 bước xà gồ
        l_ey_m = min(half_raf, max(2.4, 2.0 * float(cfg.purlin_spacing_m)))

    lam_x = (l_ex_m * 1000.0) / max(ix_mm, 1.0)
    lam_y = (l_ey_m * 1000.0) / max(iy_mm, 1.0)
    lam_bar_x = lam_x * math.sqrt(f / E)
    lam_bar_y = lam_y * math.sqrt(f / E)

    phi_x = _calc_phi_buckling_tcvn5575(lam_bar_x, curve="b")
    phi_y = _calc_phi_buckling_tcvn5575(lam_bar_y, curve="b")
    phi_b = _calc_phi_b_ltb(sec.h_mm, sec.bf_mm, sec.tw_mm, sec.tf_mm, l_ey_m, E, f)

    best_dc = -1.0
    best_detail: Dict[str, Any] = {}

    for cr in uls_combos:
        sf = cr.segment_forces[seg.seg_id]
        # Kiểm tra cả 2 đầu và giữa đoạn với M cực đại & N tương ứng
        M_abs_Nmm = sf.M_max_abs_kNm * 1e6
        V_abs_N = sf.V_max_abs_kN * 1e3
        N_comp_N = max(0.0, sf.N_comp_max_kN) * 1e3
        N_abs_N = max(abs(sf.N_i_kN), abs(sf.N_j_kN)) * 1e3

        # 1. Bền kéo/nén uốn
        eta_strength = (N_abs_N / (A_mm2 * f * gamma_c)) + (M_abs_Nmm / (Wx_mm3 * f * gamma_c))

        # 2. Cắt bản bụng
        eta_shear = V_abs_N / max(Aw_mm2 * fv * gamma_c, 1.0)

        # 3. Ổn định tổng thể trong mặt phẳng (TCVN 5575 §9.2.2)
        if N_comp_N > 1.0:
            # Tương tác nén uốn trong mặt phẳng quy đổi theo phi_x (kết hợp độ lệch tâm m_x)
            eta_stab_in = (N_comp_N / (phi_x * A_mm2 * f * gamma_c)) + (M_abs_Nmm / (Wx_mm3 * f * gamma_c))
        else:
            eta_stab_in = M_abs_Nmm / (Wx_mm3 * f * gamma_c)

        # 4. Ổn định ngoài mặt phẳng & uốn-xoắn LTB (TCVN 5575 §9.2.4)
        if N_comp_N > 1.0:
            eta_stab_out = (N_comp_N / (phi_y * A_mm2 * f * gamma_c)) + (M_abs_Nmm / (phi_b * Wx_mm3 * f * gamma_c))
        else:
            eta_stab_out = M_abs_Nmm / (phi_b * Wx_mm3 * f * gamma_c)

        dc_combo = max(eta_strength, eta_shear, eta_stab_in, eta_stab_out)
        if dc_combo > best_dc:
            best_dc = dc_combo
            gov_mode = max(
                [
                    ("Bền (N+M)", eta_strength),
                    ("Cắt bản bụng", eta_shear),
                    ("Ổn định trong MP", eta_stab_in),
                    ("Ổn định ngoài MP / LTB", eta_stab_out),
                ],
                key=lambda x: x[1],
            )[0]
            best_detail = {
                "gov_combo": cr.combo_code,
                "gov_mode": gov_mode,
                "N_kN": sf.N_comp_max_kN if sf.N_comp_max_kN > abs(sf.N_tens_min_kN) else sf.N_tens_min_kN,
                "M_kNm": sf.M_max_abs_kNm,
                "V_kN": sf.V_max_abs_kN,
                "eta_strength": round(eta_strength, 3),
                "eta_shear": round(eta_shear, 3),
                "eta_stab_in": round(eta_stab_in, 3),
                "eta_stab_out": round(eta_stab_out, 3),
                "dc_ratio": round(dc_combo, 3),
            }

    # 5. Kiểm tra ổn định cục bộ bản bụng & bản cánh (TCVN 5575:2024 §8.5 & §9.4)
    lim_flange = round(0.5 * math.sqrt(E / f), 1)                 # bo/tf <= 0.5*sqrt(E/f) ~ 13.0 (Q345)
    lim_web_unstiff = round(3.2 * math.sqrt(E / f), 1)            # hw/tw <= 3.2*sqrt(E/f) ~ 82.5 không cần sườn ngang
    lim_web_stiff = round(5.5 * math.sqrt(E / f), 1)              # có sườn tăng cứng ngang
    flange_ok = sec.slenderness_flange <= lim_flange
    web_needs_stiffener = sec.slenderness_web > lim_web_unstiff
    web_ok = sec.slenderness_web <= lim_web_stiff

    overall_ok = (best_detail["dc_ratio"] <= 1.0) and flange_ok and web_ok
    local_note = "Đạt bản bụng & cánh"
    if not flange_ok:
        local_note = f"Cánh mảnh (bo/tf={sec.slenderness_flange}>{lim_flange}) — cần tăng tf"
    elif not web_ok:
        local_note = f"Bụng quá mảnh (hw/tw={sec.slenderness_web}>{lim_web_stiff}) — cần tăng tw"
    elif web_needs_stiffener:
        local_note = f"Đạt (bố trí sườn tăng cứng bụng a≤2hw vì hw/tw={sec.slenderness_web}>{lim_web_unstiff})"

    return {
        "seg_id": seg.seg_id,
        "group_code": seg.group_code,
        "group_label": seg.group_label,
        "role": seg.role,
        "section_label": sec.label,
        "h_mid_mm": sec.h_mm,
        "lam_x": round(lam_x, 1),
        "lam_y": round(lam_y, 1),
        "phi_x": phi_x,
        "phi_y": phi_y,
        "phi_b": phi_b,
        **best_detail,
        "flange_ok": flange_ok,
        "web_ok": web_ok,
        "web_needs_stiffener": web_needs_stiffener,
        "local_note": local_note,
        "status": "ĐẠT" if overall_ok else "KHÔNG ĐẠT",
        "ok": overall_ok,
    }


def design_zamil_purlin(info: ProjectInfo, loads: Dict[str, Any], cfg: SteelZamilConfig | None = None, n_sag_rods: int = 1) -> Dict[str, Any]:
    """Thiết kế & kiểm tra Xà gồ mái Z/C mạ kẽm (uốn xiên 2 phương, ty giằng & gió bốc mái) theo TCVN 5575:2024."""
    zcfg = cfg or getattr(info, "steel_zamil", None) or SteelZamilConfig()
    prof_name = zcfg.purlin_profile if zcfg.purlin_profile in PURLIN_CATALOG else "Z200x72x20x2.0"
    cat = PURLIN_CATALOG[prof_name]

    B = max(3.0, float(zcfg.bay_spacing_m))
    a_p = max(0.8, float(zcfg.purlin_spacing_m))
    alpha_rad = math.radians(loads["geom"]["roof_angle_deg"])
    cos_a = math.cos(alpha_rad)
    sin_a = math.sin(alpha_rad)

    # Thép xà gồ mạ kẽm cường độ cao (G350/G450 -> cường độ tính toán an toàn f = 300 MPa, E = 206000 MPa)
    f_p = 300.0
    E_p = 206000.0

    # Tải trọng tác dụng lên 1m dài xà gồ mái (kN/m)
    dl_area_k = loads["dead_load"]["roof_area_k_kN_m2"]
    ll_area_k = loads["live_load"]["roof_area_k_kN_m2"]
    g_p_k = (cat["kg_m"] * 9.81) / 1000.0

    # Trường hợp 1: Tải trọng đè xuống (DL + LL)
    q_down_k = (dl_area_k * a_p + g_p_k) + (ll_area_k * a_p)
    q_down_d = 1.05 * (dl_area_k * a_p + g_p_k) + 1.30 * (ll_area_k * a_p)
    qx_down_d = q_down_d * cos_a
    qy_down_d = q_down_d * sin_a

    # Trường hợp 2: Gió bốc mái (0.9 DL + W_UPLIFT trên mái H — chỉ tác dụng vuông góc mặt mái theo phương x)
    w_up_h_d = loads["wind_cases"][0]["q_d_kN_m"]["roof_H"] / B * a_p   # < 0 là lực hút bốc lên
    qx_up_d = 0.9 * 1.05 * (dl_area_k * a_p + g_p_k) * cos_a + w_up_h_d

    # Xà gồ liên tục chập gối (Z) lấy hệ số mô-men 1/10 (dầm C đơn giản lấy 1/8)
    m_coef = 10.0 if prof_name.startswith("Z") else 8.0
    Mx_down = qx_down_d * (B ** 2) / m_coef
    Mx_up = abs(qx_up_d) * (B ** 2) / m_coef

    # Ty giằng chống uốn theo phương dốc mái (chia nhịp phụ l_y = B / (n_sag_rods + 1))
    n_rods = max(0, min(2, int(n_sag_rods)))
    ly = B / (n_rods + 1)
    My_down = qy_down_d * (ly ** 2) / (8.0 if n_rods == 0 else 10.0)

    sig_down = (Mx_down * 1e6) / (cat["Wx_cm3"] * 1e3) + (My_down * 1e6) / (cat["Wy_cm3"] * 1e3)
    # Gió bốc mái làm cánh trong (không gắn tôn) chịu nén -> hệ số chiết giảm ổn định uốn cánh tự do ~ 0.78
    sig_up = (Mx_up * 1e6) / (0.78 * cat["Wx_cm3"] * 1e3)
    sig_max = max(sig_down, sig_up)
    eta_strength = sig_max / f_p

    # Kiểm tra độ võng SLS theo phương chính (f <= B/150, dầm liên tục Z hệ số 3/384; C đơn giản 5/384)
    qx_k = q_down_k * cos_a  # kN/m = N/mm
    Ix_mm4 = cat["Ix_cm4"] * 1e4
    B_mm = B * 1000.0
    defl_coef = (3.0 / 384.0) if prof_name.startswith("Z") else (5.0 / 384.0)
    f_mm = defl_coef * qx_k * (B_mm ** 4) / (E_p * Ix_mm4)
    f_lim_mm = B_mm / 150.0
    eta_defl = f_mm / f_lim_mm

    ok = (eta_strength <= 1.0) and (eta_defl <= 1.0)
    return {
        "profile": prof_name,
        "bay_spacing_m": B,
        "purlin_spacing_m": a_p,
        "n_sag_rods": n_rods,
        "f_design_MPa": f_p,
        "Mx_down_kNm": round(Mx_down, 3),
        "My_down_kNm": round(My_down, 3),
        "Mx_uplift_kNm": round(Mx_up, 3),
        "sigma_down_MPa": round(sig_down, 1),
        "sigma_uplift_MPa": round(sig_up, 1),
        "eta_strength": round(eta_strength, 3),
        "deflection_mm": round(f_mm, 2),
        "deflection_limit_mm": round(f_lim_mm, 2),
        "eta_deflection": round(eta_defl, 3),
        "weight_kg_m": cat["kg_m"],
        "status": "ĐẠT" if ok else "KHÔNG ĐẠT",
        "ok": ok,
    }


def run_zamil_design_checks(
    info: ProjectInfo,
    fem_result: Dict[str, Any] | None = None,
    cfg: SteelZamilConfig | None = None,
    force_source: str | None = None,
    fem_3d: Dict[str, Any] | None = None,
) -> Dict[str, Any]:
    """Chạy đồng bộ kiểm tra bền – ổn định TCVN 5575:2024 theo nguồn nội lực 2D hoặc Khung Không gian 3D."""
    zcfg = cfg or getattr(info, "steel_zamil", None) or SteelZamilConfig()
    src = str(force_source or getattr(zcfg, "analysis_force_source", "2D") or "2D").upper()
    if src not in ("2D", "3D"):
        src = "2D"
    fem = fem_result or run_zamil_fem_analysis(info, zcfg)
    mesh = fem["mesh"]
    geom = mesh["geom"]
    mat = get_steel_material_params(zcfg.steel_grade)
    uls_combos = [r for r in fem["combo_results"].values() if r.state == "ULS"]

    segment_checks: List[Dict[str, Any]] = [
        _check_single_segment_tcvn5575(seg, uls_combos, zcfg, geom, mat)
        for seg in mesh["segments"]
    ]

    # Khi người dùng chọn nguồn nội lực 3D -> cập nhật nội lực & mô-men ngoài mặt phẳng Mz từ bộ giải Không gian 3D
    if src == "3D":
        from core.steel.steel_space_frame_3d import run_zamil_space_frame_3d
        f3d = fem_3d or run_zamil_space_frame_3d(info, zcfg, fem_2d=fem)
        g3_map = f3d["group_envelope_3d"]
        seg_by_id = {s.seg_id: s for s in mesh["segments"]}
        f_MPa, fv_MPa = float(mat["f_MPa"]), float(mat["fv_MPa"])
        for chk in segment_checks:
            g3 = g3_map.get(chk["group_code"])
            if not g3:
                continue
            sec = seg_by_id[chk["seg_id"]].section
            A_mm2 = sec.area_cm2 * 100.0
            Wx_mm3 = sec.Wx_cm3 * 1000.0
            Wy_mm3 = sec.Wy_cm3 * 1000.0
            Aw_mm2 = sec.hw_mm * sec.tw_mm
            # Hiệu chỉnh nội lực tại đoạn theo tỷ số 3D/2D của nhóm (giữ phân bố vát) + cộng uốn ngoài MP Mz 3D
            g2_rec = next((x for x in fem["group_envelope"] if x["group_code"] == chk["group_code"]), None)
            m_scale = (g3["M_max_abs_kNm"] / max(g2_rec["M_max_abs_kNm"], 1.0)) if (g2_rec and g2_rec["M_max_abs_kNm"] > 1.0) else 1.0
            v_scale = (g3["V_max_abs_kN"] / max(g2_rec["V_max_abs_kN"], 1.0)) if (g2_rec and g2_rec["V_max_abs_kN"] > 1.0) else 1.0
            M_3d = round(chk["M_kNm"] * m_scale, 2)
            V_3d = round(chk["V_kN"] * v_scale, 2)
            N_3d = round(max(abs(chk["N_kN"]), g3["N_comp_max_kN"]), 2)
            Mz_out = round(float(g3["Mz_out_max_kNm"]), 2)

            eta_mz = (Mz_out * 1e6) / max(Wy_mm3 * f_MPa, 1.0)
            eta_str = (N_3d * 1e3) / (A_mm2 * f_MPa) + (M_3d * 1e6) / (Wx_mm3 * f_MPa) + eta_mz
            eta_shr = (V_3d * 1e3) / max(Aw_mm2 * fv_MPa, 1.0)
            eta_in = (N_3d * 1e3) / (chk["phi_x"] * A_mm2 * f_MPa) + (M_3d * 1e6) / (Wx_mm3 * f_MPa) + eta_mz
            eta_out = (N_3d * 1e3) / (chk["phi_y"] * A_mm2 * f_MPa) + (M_3d * 1e6) / (chk["phi_b"] * Wx_mm3 * f_MPa) + eta_mz
            dc_new = max(eta_str, eta_shr, eta_in, eta_out)
            chk["gov_combo"] = f"{g3['gov_combo']} (3D)"
            chk["N_kN"] = N_3d
            chk["M_kNm"] = M_3d
            chk["V_kN"] = V_3d
            chk["eta_strength"] = round(eta_str, 3)
            chk["eta_shear"] = round(eta_shr, 3)
            chk["eta_stab_in"] = round(eta_in, 3)
            chk["eta_stab_out"] = round(eta_out, 3)
            chk["dc_ratio"] = round(dc_new, 3)
            chk["ok"] = (dc_new <= 1.0) and chk["flange_ok"] and chk["web_ok"]
            chk["status"] = "ĐẠT" if chk["ok"] else "KHÔNG ĐẠT"

    # NÂNG CẤP ĐỢT 61 — Cơ học TCVN 5575:2024: Hệ số μ Phụ lục E, P-Δ (θ, B2), φ_e / φ_exy Bảng D.3 & Sườn bụng mảnh
    from core.steel.steel_advanced_mechanics import (
        calc_mu_single_story_sway_tcvn5575,
        calc_p_delta_stability,
        calc_phi_exy_tcvn5575,
        check_web_stiffener_tcvn5575,
    )
    from core.steel.zamil_geometry import calc_i_section_props

    sec_col_avg = calc_i_section_props("C1_avg", 0.5 * (zcfg.col_h_bot_mm + zcfg.col_h_top_mm), zcfg.col_bf_mm, zcfg.col_tw_mm, zcfg.col_tf_mm)
    sec_raf_avg = calc_i_section_props("R_avg", 0.5 * (zcfg.rafter_h_eave_mm + zcfg.rafter_h_ridge_mm), zcfg.rafter_bf_mm, zcfg.rafter_tw_mm, zcfg.rafter_tf_mm)
    mu_x_auto = calc_mu_single_story_sway_tcvn5575(
        sec_col_avg.Ix_cm4, float(geom["eave_height_m"]), sec_raf_avg.Ix_cm4, float(geom["span_m"]),
        is_base_fixed=(str(zcfg.base_support) == "Ngàm"),
    )

    uls_wind_list = [r for r in uls_combos if "W_" in r.combo_code]
    gov_w_uls = max(uls_wind_list, key=lambda r: r.max_eave_drift_mm) if uls_wind_list else uls_combos[0]
    P_tot_uls = sum(max(0.0, gov_w_uls.reactions[nid][1]) for nid in gov_w_uls.reactions)
    V_lat_uls = sum(abs(gov_w_uls.reactions[nid][0]) for nid in gov_w_uls.reactions)
    p_delta_info = calc_p_delta_stability(
        P_tot_uls, max(V_lat_uls, 1.0), gov_w_uls.max_eave_drift_mm, float(geom["eave_height_m"]),
        label=f"Khung Zamil ({gov_w_uls.combo_code})",
    )
    B2_amp = float(p_delta_info["B2"])

    seg_by_id_adv = {s.seg_id: s for s in mesh["segments"]}
    f_M, fv_M, E_M = float(mat["f_MPa"]), float(mat["fv_MPa"]), float(mat["E_MPa"])
    g3_adv_map = (fem_3d["group_envelope_3d"] if (src == "3D" and fem_3d is not None) else {})
    web_stiff_notes: List[str] = []

    for chk in segment_checks:
        seg_obj = seg_by_id_adv[chk["seg_id"]]
        sec = seg_obj.section
        is_col_grp = str(chk["group_code"]).startswith("C")
        if is_col_grp:
            lam_x_new = round((mu_x_auto * float(geom["eave_height_m"]) * 1000.0) / max(sec.ix_cm * 10.0, 1.0), 1)
            phi_x_new = _calc_phi_buckling_tcvn5575(lam_x_new * math.sqrt(f_M / E_M), curve="b")
            chk["lam_x"] = lam_x_new
            chk["phi_x"] = phi_x_new
            chk["mu_x"] = mu_x_auto
        else:
            chk["mu_x"] = 1.0

        M_eff = round(abs(float(chk["M_kNm"])) * B2_amp, 2)
        Mz_out = float(g3_adv_map.get(chk["group_code"], {}).get("Mz_out_max_kNm", 0.0)) if src == "3D" else 0.0
        N_val = max(0.0, float(chk["N_kN"]))
        chk["M_kNm"] = M_eff

        exy = calc_phi_exy_tcvn5575(
            N_val, M_eff, Mz_out, sec,
            float(chk["lam_x"]), float(chk["lam_y"]), float(chk["phi_y"]), float(chk["phi_b"]),
            E_M, f_M, is_box=False,
        )
        ws = check_web_stiffener_tcvn5575(sec, E_M, f_M, float(chk["V_kN"]), fv_M)
        if ws["a_max_mm"] > 0 and ws["stiffener_req"] not in web_stiff_notes:
            web_stiff_notes.append(f"{chk['group_code']}: {ws['stiffener_req']}")

        A_mm2 = sec.area_cm2 * 100.0
        Wx_mm3 = sec.Wx_cm3 * 1000.0
        Wy_mm3 = sec.Wy_cm3 * 1000.0
        Aw_mm2 = sec.hw_mm * sec.tw_mm
        eta_str = (abs(float(chk["N_kN"])) * 1e3) / (A_mm2 * f_M) + (M_eff * 1e6) / (Wx_mm3 * f_M) + (Mz_out * 1e6) / max(Wy_mm3 * f_M, 1.0)
        eta_shr = max((abs(float(chk["V_kN"])) * 1e3) / max(Aw_mm2 * fv_M, 1.0), ws["eta_web_shear_buck"])

        chk["phi_e"] = exy["phi_e_x"]
        chk["phi_exy"] = exy["phi_exy"]
        chk["eta_strength"] = round(eta_str, 3)
        chk["eta_shear"] = round(eta_shr, 3)
        chk["eta_stab_in"] = exy["eta_stab_in_tcvn"]
        chk["eta_stab_out"] = exy["eta_stab_out_tcvn"]
        chk["web_stiffener"] = ws["stiffener_req"]

        modes = [
            ("Bền", chk["eta_strength"]),
            ("Cắt/ÔĐ bụng", chk["eta_shear"]),
            ("ÔĐ trong MP (φ_e)", chk["eta_stab_in"]),
            ("ÔĐ ngoài MP (φ_exy)", chk["eta_stab_out"]),
        ]
        g_mode, g_dc = max(modes, key=lambda kv: kv[1])
        chk["gov_mode"] = g_mode
        chk["dc_ratio"] = round(g_dc, 3)
        chk["ok"] = (g_dc <= 1.0) and chk["flange_ok"] and chk["web_ok"] and ws["ok"]
        chk["status"] = "ĐẠT" if chk["ok"] else "KHÔNG ĐẠT"

    # Gom tóm tắt theo từng nhóm cấu kiện chính (lấy đoạn có D/C lớn nhất trong nhóm)
    group_summary: Dict[str, Dict[str, Any]] = {}
    for chk in segment_checks:
        g = chk["group_code"]
        if g not in group_summary or chk["dc_ratio"] > group_summary[g]["dc_ratio"]:
            group_summary[g] = dict(chk)

    purlin = design_zamil_purlin(info, fem["loads"], zcfg, n_sag_rods=1 if zcfg.bay_spacing_m <= 6.5 else 2)
    max_dc = max((c["dc_ratio"] for c in segment_checks), default=0.0)
    n_fail = sum(1 for c in segment_checks if not c["ok"])
    all_frame_ok = (n_fail == 0) and fem["serviceability"]["drift_ok"] and fem["serviceability"]["defl_ok"]

    # Gợi ý kỹ thuật cụ thể nếu có hạng mục không đạt
    advice: List[str] = []
    if not fem["serviceability"]["drift_ok"]:
        advice.append("Chuyển vị ngang đỉnh cột vượt giới hạn — nên đổi chân cột sang «Ngàm» hoặc tăng chiều cao vai cột / bề dày cánh cột.")
    if not fem["serviceability"]["defl_ok"]:
        advice.append("Độ võng đứng đỉnh kèo vượt L/200 — nên tăng chiều cao đoạn kèo giữa/đỉnh hoặc bề dày cánh kèo.")
    for g_rec in group_summary.values():
        if not g_rec["ok"]:
            advice.append(
                f"{g_rec['group_label']} ({g_rec['section_label']}) chưa đạt ({g_rec['gov_mode']}, D/C={g_rec['dc_ratio']:.2f}) — tăng chiều cao tiết diện hoặc bề dày cánh/bụng."
            )
    if not purlin["ok"]:
        advice.append(f"Xà gồ {purlin['profile']} chưa đạt (bền D/C={purlin['eta_strength']:.2f}, võng {purlin['deflection_mm']}/{purlin['deflection_limit_mm']} mm) — tăng tiết diện xà gồ hoặc giảm bước xà gồ.")

    return {
        "force_source": src,
        "mu_x_auto": mu_x_auto,
        "p_delta": p_delta_info,
        "web_stiffener_notes": web_stiff_notes,
        "material": mat,
        "segment_checks": segment_checks,
        "group_summary": list(group_summary.values()),
        "purlin": purlin,
        "max_dc_ratio": round(max_dc, 3),
        "n_segments_total": len(segment_checks),
        "n_segments_fail": n_fail,
        "overall_ok": all_frame_ok and purlin["ok"],
        "overall_status": "ĐẠT" if (all_frame_ok and purlin["ok"]) else "CẦN ĐIỀU CHỈNH",
        "advice": advice,
    }
