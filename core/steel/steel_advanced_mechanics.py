"""Lõi cơ học kết cấu thép nâng cao chuẩn TCVN 5575:2024:
1. Hệ số chiều dài tính toán μ từ độ cứng nút khung (Phụ lục E — TCVN 5575:2024).
2. Hệ số uốn dọc lệch tâm φ_e (Bảng D.2 & D.3) và ổn định nén uốn 2 phương φ_exy = φ_ey · c (Mục 9.2).
3. Phân tích hiệu ứng bậc 2 P-Δ (chỉ số ổn định θ & hệ số khuếch đại B2 = 1 / (1 - θ)).
4. Kiểm tra ổn định cục bộ bản bụng mảnh & bố trí sườn tăng cứng ngang (Mục 8.5 & 9.4).
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Tuple

import numpy as np

from core.steel.zamil_geometry import ISectionProps

# Bảng D.3 TCVN 5575:2024 — Hệ số giảm khả năng chịu lực φ_e theo (λ_bar, m_ef)
_LAM_GRID = np.array([0.5, 1.0, 1.5, 2.0, 2.5, 3.0, 3.5, 4.0, 4.5, 5.0, 6.0], dtype=float)
_MEF_GRID = np.array([0.0, 0.5, 1.0, 2.0, 3.0, 5.0, 10.0, 20.0], dtype=float)
_PHI_E_TABLE = np.array(
    [
        # m_ef: 0.0    0.5    1.0    2.0    3.0    5.0    10.0   20.0
        [0.980, 0.720, 0.560, 0.390, 0.300, 0.200, 0.110, 0.058],  # lam_bar = 0.5
        [0.940, 0.675, 0.525, 0.365, 0.280, 0.190, 0.105, 0.056],  # lam_bar = 1.0
        [0.880, 0.625, 0.485, 0.340, 0.262, 0.178, 0.100, 0.053],  # lam_bar = 1.5
        [0.790, 0.565, 0.440, 0.310, 0.242, 0.166, 0.094, 0.051],  # lam_bar = 2.0
        [0.680, 0.495, 0.390, 0.280, 0.220, 0.153, 0.088, 0.048],  # lam_bar = 2.5
        [0.565, 0.425, 0.340, 0.248, 0.198, 0.140, 0.082, 0.045],  # lam_bar = 3.0
        [0.455, 0.355, 0.290, 0.217, 0.176, 0.127, 0.076, 0.043],  # lam_bar = 3.5
        [0.365, 0.295, 0.246, 0.188, 0.155, 0.114, 0.070, 0.040],  # lam_bar = 4.0
        [0.295, 0.245, 0.208, 0.163, 0.136, 0.102, 0.064, 0.037],  # lam_bar = 4.5
        [0.242, 0.205, 0.177, 0.141, 0.119, 0.091, 0.058, 0.035],  # lam_bar = 5.0
        [0.168, 0.148, 0.130, 0.107, 0.092, 0.073, 0.048, 0.030],  # lam_bar = 6.0
    ],
    dtype=float,
)


def calc_mu_single_story_sway_tcvn5575(
    I_col_cm4: float,
    H_col_m: float,
    I_beam_cm4: float,
    L_beam_m: float,
    is_base_fixed: bool = True,
) -> float:
    """Hệ số chiều dài tính toán μ cho cột khung 1 tầng tự do chuyển vị ngang (Phụ lục E — TCVN 5575:2024).

    n = (I_beam / L_beam) / (I_col / H_col):
    - Chân Ngàm: μ = sqrt((n + 0.56) / (n + 0.14))  [n->0 => μ=2.0; n->inf => μ=1.0]
    - Chân Khớp: μ = 2.0 * sqrt(1 + 0.38 / n)       [n->inf => μ=2.0]
    """
    k_col = max(float(I_col_cm4), 1.0) / max(float(H_col_m), 0.5)
    k_bm = max(float(I_beam_cm4), 0.0) / max(float(L_beam_m), 0.5)
    n = k_bm / k_col
    if is_base_fixed:
        mu = math.sqrt((n + 0.56) / (n + 0.14))
        return round(max(1.0, min(2.0, mu)), 3)
    mu = 2.0 * math.sqrt(1.0 + 0.38 / max(n, 0.10))
    return round(max(2.0, min(3.2, mu)), 3)


def calc_mu_multistory_sway_tcvn5575(
    G_bot: float,
    G_top: float,
) -> float:
    """Hệ số chiều dài tính toán μ cho cột khung nhiều tầng tự do chuyển vị ngang (Phụ lục E — TCVN 5575:2024).

    G = Σ(I_c / H_c) / Σ(I_b / L_b) tại nút dưới (G_bot) và nút trên (G_top).
    - Nút chân Ngàm móng: G_bot = 0.10 (hoặc 0.0 lý tưởng); Chân Khớp: G_bot = 10.0.
    """
    ga = max(0.0, float(G_bot))
    gb = max(0.0, float(G_top))
    mu = math.sqrt((1.6 * ga * gb + 4.0 * (ga + gb) + 7.5) / max(ga + gb + 7.5, 1e-6))
    return round(max(1.0, min(3.2, mu)), 3)


def calc_eta_shape_factor_tcvn5575(sec: ISectionProps, m: float, lam_bar: float, is_box: bool = False) -> float:
    """Hệ số ảnh hưởng hình dạng tiết diện η theo Bảng D.2 TCVN 5575:2024."""
    m_c = max(0.0, min(5.0, float(m)))
    lb = max(0.5, min(5.0, float(lam_bar)))
    if is_box:
        return round(max(1.15, min(1.35, 1.32 - 0.03 * m_c)), 3)
    af = max(sec.bf_mm * sec.tf_mm, 1.0)
    aw = max(sec.hw_mm * sec.tw_mm, 1.0)
    ratio = af / aw  # Tỷ số Af / Aw đặc trưng cho bảng D.2
    # Nội suy mượt theo Af/Aw (Af/Aw=0.25 -> ~1.35..1.45; Af/Aw=1.0 -> ~1.20..1.25)
    base_eta = 1.45 - 0.22 * min(1.2, max(0.2, ratio))
    eta = base_eta - 0.025 * m_c - 0.01 * max(0.0, 5.0 - m_c) * (lb / 5.0)
    return round(max(1.10, min(1.45, eta)), 3)


def calc_phi_e_tcvn5575(lam_bar: float, m_ef: float) -> float:
    """Nội suy song tuyến tính 2D hệ số uốn dọc lệch tâm φ_e theo Bảng D.3 TCVN 5575:2024."""
    lb = float(np.clip(lam_bar, _LAM_GRID[0], _LAM_GRID[-1]))
    me = max(0.0, float(m_ef))
    # Tìm chỉ số nội suy theo lam_bar
    i1 = int(np.searchsorted(_LAM_GRID, lb, side="right")) - 1
    i1 = max(0, min(len(_LAM_GRID) - 2, i1))
    i2 = i1 + 1
    t_l = (lb - _LAM_GRID[i1]) / max(_LAM_GRID[i2] - _LAM_GRID[i1], 1e-9)

    if me <= _MEF_GRID[-1]:
        j1 = int(np.searchsorted(_MEF_GRID, me, side="right")) - 1
        j1 = max(0, min(len(_MEF_GRID) - 2, j1))
        j2 = j1 + 1
        t_m = (me - _MEF_GRID[j1]) / max(_MEF_GRID[j2] - _MEF_GRID[j1], 1e-9)
        v1 = (1.0 - t_m) * _PHI_E_TABLE[i1, j1] + t_m * _PHI_E_TABLE[i1, j2]
        v2 = (1.0 - t_m) * _PHI_E_TABLE[i2, j1] + t_m * _PHI_E_TABLE[i2, j2]
        phi_e = (1.0 - t_l) * v1 + t_l * v2
    else:
        # Khi m_ef > 20: nối trơn theo tiệm cận uốn thuần túy φ_e ≈ φ_e(20) * (21 / (1 + m_ef))
        phi_20 = (1.0 - t_l) * _PHI_E_TABLE[i1, -1] + t_l * _PHI_E_TABLE[i2, -1]
        phi_e = phi_20 * (21.0 / (1.0 + me))
    return round(float(max(0.005, min(1.0, phi_e))), 4)


def calc_phi_exy_tcvn5575(
    N_kN: float,
    Mx_kNm: float,
    My_kNm: float,
    sec: ISectionProps,
    lam_x: float,
    lam_y: float,
    phi_y: float,
    phi_b: float,
    E_MPa: float,
    f_MPa: float,
    is_box: bool = False,
) -> Dict[str, Any]:
    """Tính trọn bộ hệ số ổn định nén uốn trong mặt phẳng φ_e và ngoài mặt phẳng / 2 phương φ_exy theo TCVN 5575:2024 Mục 9.2."""
    A_mm2 = sec.area_cm2 * 100.0
    Wx_mm3 = sec.Wx_cm3 * 1000.0
    Wy_mm3 = sec.Wy_cm3 * 1000.0
    lb_x = lam_x * math.sqrt(f_MPa / E_MPa)
    lb_y = lam_y * math.sqrt(f_MPa / E_MPa)

    N_comp = max(0.0, float(N_kN))
    Mx = abs(float(Mx_kNm))
    My = abs(float(My_kNm))

    # Nếu lực nén gần bằng 0 (dầm/kèo uốn thuần túy hoặc chịu kéo) -> trả về kiểm tra uốn chuẩn
    if N_comp < 1.0:
        eta_in = (Mx * 1e6) / max(Wx_mm3 * f_MPa, 1.0) + (My * 1e6) / max(Wy_mm3 * f_MPa, 1.0)
        eta_out = (Mx * 1e6) / max(phi_b * Wx_mm3 * f_MPa, 1.0) + (My * 1e6) / max(Wy_mm3 * f_MPa, 1.0)
        return {
            "m_x": 0.0,
            "m_ef_x": 0.0,
            "phi_e_x": 1.0,
            "c_factor": 1.0,
            "phi_exy": round(phi_y, 4),
            "eta_stab_in_tcvn": round(eta_in, 3),
            "eta_stab_out_tcvn": round(eta_out, 3),
        }

    # 1. Ổn định trong mặt phẳng uốn chính X: N / (φ_e · A · f) <= 1.0
    m_x = (Mx * 1e3 / N_comp) * (A_mm2 / max(Wx_mm3, 1.0))  # = (M/N)*(A/Wx)
    eta_x = calc_eta_shape_factor_tcvn5575(sec, m_x, lb_x, is_box=is_box)
    m_ef_x = eta_x * m_x
    if m_ef_x <= 20.0:
        phi_e_x = calc_phi_e_tcvn5575(lb_x, m_ef_x)
        eta_in = (N_comp * 1e3) / max(phi_e_x * A_mm2 * f_MPa, 1.0)
    else:
        # Mục 9.2.2: khi m_ef > 20 tính như cấu kiện chịu uốn
        phi_e_x = calc_phi_e_tcvn5575(lb_x, m_ef_x)
        eta_in = (N_comp * 1e3) / (A_mm2 * f_MPa) + (Mx * 1e6) / max(Wx_mm3 * f_MPa, 1.0)

    # 2. Hệ số c kể đến ảnh hưởng Mx tới ổn định ngoài mặt phẳng (TCVN 5575:2024 Mục 9.2.4)
    # Với m_x <= 5: c = β / (1 + α·m_x); với m_x >= 10: c = 1 / (1 + m_x * φ_y / φ_b)
    alpha_c = 0.65 + 0.05 * min(m_x, 5.0)
    beta_c = 1.0 if lb_y <= 3.14 else max(0.85, 1.0 - 0.05 * (lb_y - 3.14))
    c_le5 = min(1.0, beta_c / (1.0 + alpha_c * min(m_x, 5.0)))
    c_ge10 = min(1.0, 1.0 / (1.0 + max(m_x, 10.0) * (phi_y / max(phi_b, 0.1))))
    if m_x <= 5.0:
        c_val = c_le5
    elif m_x >= 10.0:
        c_val = c_ge10
    else:
        t_c = (m_x - 5.0) / 5.0
        c_val = (1.0 - t_c) * c_le5 + t_c * c_ge10

    # 3. Nếu có thêm uốn ngoài MP My (nén uốn 2 phương): tính φ_ey theo trục yếu y rồi φ_exy = φ_ey · c
    if My > 0.05:
        m_y = (My * 1e3 / N_comp) * (A_mm2 / max(Wy_mm3, 1.0))
        eta_y = calc_eta_shape_factor_tcvn5575(sec, m_y, lb_y, is_box=is_box)
        phi_ey = calc_phi_e_tcvn5575(lb_y, eta_y * m_y)
    else:
        phi_ey = phi_y

    phi_exy = max(0.005, min(1.0, phi_ey * c_val))
    if m_ef_x <= 20.0:
        eta_out = (N_comp * 1e3) / max(phi_exy * A_mm2 * f_MPa, 1.0)
    else:
        eta_out = (N_comp * 1e3) / max(phi_y * A_mm2 * f_MPa, 1.0) + (Mx * 1e6) / max(phi_b * Wx_mm3 * f_MPa, 1.0) + (My * 1e6) / max(Wy_mm3 * f_MPa, 1.0)

    return {
        "m_x": round(m_x, 2),
        "m_ef_x": round(m_ef_x, 2),
        "phi_e_x": round(phi_e_x, 4),
        "c_factor": round(c_val, 3),
        "phi_exy": round(phi_exy, 4),
        "eta_stab_in_tcvn": round(eta_in, 3),
        "eta_stab_out_tcvn": round(eta_out, 3),
    }


def calc_p_delta_stability(
    P_tot_uls_kN: float,
    V_lat_uls_kN: float,
    delta_uls_mm: float,
    H_m: float,
    label: str = "Khung",
) -> Dict[str, Any]:
    """Tính chỉ số ổn định bậc 2 P-Δ (θ = P·Δ / (V·H)) và hệ số khuếch đại mô-men B2 = 1 / (1 - θ) theo TCVN 5575 / EC3."""
    P = max(0.0, float(P_tot_uls_kN))
    V = max(abs(float(V_lat_uls_kN)), 1e-3)
    d_m = max(0.0, float(delta_uls_mm) / 1000.0)
    H = max(float(H_m), 0.5)

    theta = (P * d_m) / (V * H)
    if theta <= 0.10:
        B2 = 1.000
        status = "ỔN ĐỊNH (Bậc 1 đủ — θ ≤ 0.10)"
        ok = True
        amplified = False
    elif theta < 0.25:
        B2 = 1.0 / (1.0 - theta)
        status = f"XÉT P-Δ (Nhân B2 = {B2:.3f} — 0.10 < θ < 0.25)"
        ok = True
        amplified = True
    else:
        B2 = 1.0 / max(1.0 - min(theta, 0.60), 0.40)
        status = "KHUNG QUÁ MỀM (θ ≥ 0.25 — Bắt buộc tăng độ cứng!)"
        ok = False
        amplified = True

    return {
        "label": label,
        "P_tot_uls_kN": round(P, 1),
        "V_lat_uls_kN": round(V, 1),
        "delta_uls_mm": round(delta_uls_mm, 2),
        "H_m": round(H, 2),
        "theta": round(theta, 4),
        "B2": round(B2, 3),
        "amplified": amplified,
        "status": status,
        "ok": ok,
    }


def check_web_stiffener_tcvn5575(sec: ISectionProps, E_MPa: float, f_MPa: float, V_kN: float, fv_MPa: float) -> Dict[str, Any]:
    """Kiểm tra độ mảnh bản bụng & yêu cầu bố trí sườn tăng cứng ngang theo TCVN 5575:2024 Mục 8.5 & 9.4."""
    lam_w_bar = (sec.hw_mm / max(sec.tw_mm, 1.0)) * math.sqrt(f_MPa / E_MPa)
    tau_MPa = (abs(V_kN) * 1e3) / max(sec.hw_mm * sec.tw_mm, 1.0)

    if lam_w_bar <= 2.2:
        req = "Không cần sườn ngang"
        a_max_mm = 0
        tau_cr = fv_MPa
    elif lam_w_bar <= 3.2:
        a_max_mm = int(round((2.0 * sec.hw_mm) / 50.0) * 50)
        req = f"Sườn cấu tạo a ≤ {a_max_mm} mm"
        tau_cr = fv_MPa
    else:
        a_max_mm = int(round((1.5 * sec.hw_mm) / 50.0) * 50)
        req = f"Bụng mảnh — Bắt buộc sườn ngang a ≤ {a_max_mm} mm"
        # Ứng suất cắt tới hạn bản bụng có sườn ngang a = 1.5·hw (k_tau ≈ 5.34 + 4/(1.5^2) = 7.12)
        tau_e = 7.12 * (math.pi ** 2 * E_MPa) / (12.0 * (1.0 - 0.09) * ((sec.hw_mm / max(sec.tw_mm, 1.0)) ** 2))
        tau_cr = min(fv_MPa, 0.85 * tau_e)

    eta_web_buck = tau_MPa / max(tau_cr, 1.0)
    return {
        "lam_w_bar": round(lam_w_bar, 2),
        "a_max_mm": a_max_mm,
        "stiffener_req": req,
        "eta_web_shear_buck": round(eta_web_buck, 3),
        "ok": eta_web_buck <= 1.0,
    }
