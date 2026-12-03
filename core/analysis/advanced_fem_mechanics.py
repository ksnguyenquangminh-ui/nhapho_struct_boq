"""
core/analysis/advanced_fem_mechanics.py
Các mô-đun cơ học kết cấu nâng cao tùy chọn Bật/Tắt (Đợt 11):
1. Biến dạng cắt Timoshenko (Phi_y, Phi_z) & Vùng nút cứng đầu thanh (Rigid End-Zones) cho FEM 2D & 3D
   (TCVN 5574:2018 & TCVN 9386:2012 §4.3.1).
2. Phân tích Phổ phản ứng đa Mode RSA – CQC / SRSS trên nền Modal Eigenvalue 3D
   (TCVN 9386:2012 §4.3.3.3).
3. Kiểm tra Ổn định Chống lật & Chống trượt tổng thể toàn công trình dưới Gió & Động đất
   (TCVN 2737:2023 §5.1, TCVN 9362:2012 §4.6.20, TCVN 10304:2025, TCVN 9386:2012 §4.4.2).
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

from core.loads.seismic_load import G_ACCEL, calc_design_spectrum_Sd

SHEAR_KAPPA_RECT = 5.0 / 6.0  # Hệ số phân bố ứng suất cắt tiết diện chữ nhật (Timoshenko)


# ==============================================================================
# 1. BIẾN DẠNG CẮT TIMOSHENKO & VÙNG NÚT CỨNG (RIGID END-ZONES) — 2D & 3D
# ==============================================================================
def calc_timoshenko_phi(E: float, G: float, I: float, A: float, L0: float, kappa: float = SHEAR_KAPPA_RECT) -> float:
    """Tham số biến dạng cắt không thứ nguyên Phi = 12*E*I / (kappa*G*A*L0^2)."""
    if L0 <= 1e-6 or A <= 1e-9 or G <= 1e-6:
        return 0.0
    a_s = max(1e-9, float(kappa) * float(A))
    return float((12.0 * E * I) / (G * a_s * (L0 ** 2)))


def clamp_rigid_offsets(L: float, rigid_i_m: float, rigid_j_m: float) -> Tuple[float, float, float]:
    """Khống chế tổng vùng nút cứng <= 0.45*L để bảo đảm chiều dài làm việc tịnh L0 >= 0.55*L."""
    ai = max(0.0, float(rigid_i_m or 0.0))
    aj = max(0.0, float(rigid_j_m or 0.0))
    tot = ai + aj
    max_tot = 0.45 * L
    if tot > max_tot and tot > 1e-9:
        sc = max_tot / tot
        ai *= sc
        aj *= sc
    L0 = max(1e-6, L - ai - aj)
    return ai, aj, L0


def build_rigid_transform_2d(ai: float, aj: float) -> np.ndarray:
    """Ma trận chiếu 6×6 chuyển chuyển vị tâm nút sang 2 đầu đoạn làm việc tịnh (u0 = H2 @ u)."""
    H = np.eye(6, dtype=float)
    H[1, 2] = ai
    H[4, 5] = -aj
    return H


def local_stiffness_2d_timoshenko(
    E: float,
    G: float,
    A: float,
    I: float,
    L: float,
    use_timoshenko: bool = True,
    rigid_i_m: float = 0.0,
    rigid_j_m: float = 0.0,
) -> Tuple[np.ndarray, float, float, float, float]:
    """
    Trả về (k_loc_6x6, ai, aj, L0, phi) cho phần tử thanh phẳng 2D có xét Timoshenko & vùng nút cứng.
    Khi use_timoshenko=False và ai=aj=0, ma trận khớp tuyệt đối với Euler-Bernoulli chuẩn.
    """
    ai, aj, L0 = clamp_rigid_offsets(L, rigid_i_m, rigid_j_m)
    phi = calc_timoshenko_phi(E, G, I, A, L0) if use_timoshenko else 0.0
    ea_l = E * A / L0
    c_den = 1.0 + phi
    ei_l3 = (E * I) / (c_den * (L0 ** 3))
    k0 = np.array(
        [
            [ea_l, 0.0, 0.0, -ea_l, 0.0, 0.0],
            [0.0, 12.0 * ei_l3, 6.0 * ei_l3 * L0, 0.0, -12.0 * ei_l3, 6.0 * ei_l3 * L0],
            [0.0, 6.0 * ei_l3 * L0, (4.0 + phi) * ei_l3 * L0 * L0, 0.0, -6.0 * ei_l3 * L0, (2.0 - phi) * ei_l3 * L0 * L0],
            [-ea_l, 0.0, 0.0, ea_l, 0.0, 0.0],
            [0.0, -12.0 * ei_l3, -6.0 * ei_l3 * L0, 0.0, 12.0 * ei_l3, -6.0 * ei_l3 * L0],
            [0.0, 6.0 * ei_l3 * L0, (2.0 - phi) * ei_l3 * L0 * L0, 0.0, -6.0 * ei_l3 * L0, (4.0 + phi) * ei_l3 * L0 * L0],
        ],
        dtype=float,
    )
    if ai > 1e-9 or aj > 1e-9:
        H = build_rigid_transform_2d(ai, aj)
        return H.T @ k0 @ H, ai, aj, L0, phi
    return k0, ai, aj, L0, phi


def fixed_end_udl_2d_rigid(w_perp_down: float, w_axial: float, L: float, ai: float, aj: float) -> np.ndarray:
    """Lực ngàm cố định địa phương 2D cho UDL có xét vùng nút cứng (bảo toàn 100% cân bằng lực & mô-men)."""
    L0 = max(1e-6, L - ai - aj)
    f0 = np.array(
        [
            -w_axial * L0 / 2.0,
            w_perp_down * L0 / 2.0,
            w_perp_down * (L0 ** 2) / 12.0,
            -w_axial * L0 / 2.0,
            w_perp_down * L0 / 2.0,
            -w_perp_down * (L0 ** 2) / 12.0,
        ],
        dtype=float,
    )
    if ai <= 1e-9 and aj <= 1e-9:
        return f0
    H = build_rigid_transform_2d(ai, aj)
    f_tot = H.T @ f0
    # Tải phân bố nằm trực tiếp trên 2 đoạn đầu nút cứng truyền thẳng về 2 nút i, j
    f_tot[0] += -w_axial * ai
    f_tot[1] += w_perp_down * ai
    f_tot[2] += 0.5 * w_perp_down * (ai ** 2)
    f_tot[3] += -w_axial * aj
    f_tot[4] += w_perp_down * aj
    f_tot[5] += -0.5 * w_perp_down * (aj ** 2)
    return f_tot


def fixed_end_point_2d_timoshenko_rigid(
    p_perp_down: float,
    p_axial: float,
    a_m: float,
    L: float,
    ai: float,
    aj: float,
    phi: float = 0.0,
) -> np.ndarray:
    """Lực ngàm cố định địa phương 2D cho lực tập trung có xét biến dạng cắt Timoshenko & vùng nút cứng."""
    if abs(p_perp_down) <= 1e-12 and abs(p_axial) <= 1e-12:
        return np.zeros(6, dtype=float)
    if a_m <= ai + 1e-9:
        return np.array([-p_axial, p_perp_down, p_perp_down * a_m, 0.0, 0.0, 0.0], dtype=float)
    if a_m >= L - aj - 1e-9:
        b_rem = max(0.0, L - a_m)
        return np.array([0.0, 0.0, 0.0, -p_axial, p_perp_down, -p_perp_down * b_rem], dtype=float)
    L0 = max(1e-6, L - ai - aj)
    a0 = a_m - ai
    b0 = L0 - a0
    c_den = 1.0 + max(0.0, float(phi))
    mi0 = p_perp_down * (a0 * b0 / (L0 * L0)) * ((b0 + 0.5 * phi * L0) / c_den)
    mj0 = -p_perp_down * (a0 * b0 / (L0 * L0)) * ((a0 + 0.5 * phi * L0) / c_den)
    vi0 = (p_perp_down * b0 + mi0 + mj0) / L0
    vj0 = p_perp_down - vi0
    f0 = np.array([-p_axial * b0 / L0, vi0, mi0, -p_axial * a0 / L0, vj0, mj0], dtype=float)
    if ai > 1e-9 or aj > 1e-9:
        return build_rigid_transform_2d(ai, aj).T @ f0
    return f0


def build_rigid_transform_3d(ai: float, aj: float) -> np.ndarray:
    """Ma trận chiếu 12×12 chuyển chuyển vị tâm nút sang 2 đầu đoạn làm việc tịnh (u0 = H3 @ u)."""
    H = np.eye(12, dtype=float)
    # Đầu i dịch +ai theo +x': v_i0 = v_i + ai*rz_i; w_i0 = w_i - ai*ry_i
    H[1, 5] = ai
    H[2, 4] = -ai
    # Đầu j dịch -aj theo +x': v_j0 = v_j - aj*rz_j; w_j0 = w_j + aj*ry_j
    H[7, 11] = -aj
    H[8, 10] = aj
    return H


def local_stiffness_3d_timoshenko(
    E: float,
    G: float,
    A: float,
    Iy: float,
    Iz: float,
    J: float,
    L: float,
    use_timoshenko: bool = True,
    rigid_i_m: float = 0.0,
    rigid_j_m: float = 0.0,
) -> Tuple[np.ndarray, float, float, float, float, float]:
    """
    Ma trận độ cứng địa phương 12×12 cho phần tử thanh không gian 3D có xét biến dạng cắt Timoshenko
    (Phi_z trong mặt phẳng x'-y', Phi_y trong mặt phẳng x'-z') & vùng nút cứng (ai, aj).
    """
    ai, aj, L0 = clamp_rigid_offsets(L, rigid_i_m, rigid_j_m)
    phi_z = calc_timoshenko_phi(E, G, Iz, A, L0) if use_timoshenko else 0.0
    phi_y = calc_timoshenko_phi(E, G, Iy, A, L0) if use_timoshenko else 0.0

    k0 = np.zeros((12, 12), dtype=float)
    L2 = L0 * L0
    L3 = L2 * L0

    # 1. Dọc trục (0, 6)
    ea_l = E * A / L0
    k0[0, 0] = k0[6, 6] = ea_l
    k0[0, 6] = k0[6, 0] = -ea_l

    # 2. Xoắn St. Venant (3, 9)
    gj_l = G * J / L0
    k0[3, 3] = k0[9, 9] = gj_l
    k0[3, 9] = k0[9, 3] = -gj_l

    # 3. Uốn trong mặt phẳng x'-y' (v=1,7; rz=5,11) -> Iz, Phi_z
    eiz = E * Iz / (1.0 + phi_z)
    k0[1, 1] = k0[7, 7] = 12.0 * eiz / L3
    k0[1, 7] = k0[7, 1] = -12.0 * eiz / L3
    k0[1, 5] = k0[5, 1] = k0[1, 11] = k0[11, 1] = 6.0 * eiz / L2
    k0[7, 5] = k0[5, 7] = k0[7, 11] = k0[11, 7] = -6.0 * eiz / L2
    k0[5, 5] = k0[11, 11] = (4.0 + phi_z) * eiz / L0
    k0[5, 11] = k0[11, 5] = (2.0 - phi_z) * eiz / L0

    # 4. Uốn trong mặt phẳng x'-z' (w=2,8; ry=4,10) -> Iy, Phi_y
    eiy = E * Iy / (1.0 + phi_y)
    k0[2, 2] = k0[8, 8] = 12.0 * eiy / L3
    k0[2, 8] = k0[8, 2] = -12.0 * eiy / L3
    k0[2, 4] = k0[4, 2] = k0[2, 10] = k0[10, 2] = -6.0 * eiy / L2
    k0[8, 4] = k0[4, 8] = k0[8, 10] = k0[10, 8] = 6.0 * eiy / L2
    k0[4, 4] = k0[10, 10] = (4.0 + phi_y) * eiy / L0
    k0[4, 10] = k0[10, 4] = (2.0 - phi_y) * eiy / L0

    if ai > 1e-9 or aj > 1e-9:
        H = build_rigid_transform_3d(ai, aj)
        return H.T @ k0 @ H, ai, aj, L0, phi_y, phi_z
    return k0, ai, aj, L0, phi_y, phi_z


def fixed_end_udl_3d_rigid(w_down: float, L: float, ai: float, aj: float) -> np.ndarray:
    """Lực ngàm cố định địa phương 3D cho tải UDL hướng -z' có xét vùng nút cứng."""
    f0 = np.zeros(12, dtype=float)
    if abs(w_down) <= 1e-12:
        return f0
    L0 = max(1e-6, L - ai - aj)
    f0[2] = w_down * L0 / 2.0
    f0[4] = -w_down * L0 * L0 / 12.0
    f0[8] = w_down * L0 / 2.0
    f0[10] = w_down * L0 * L0 / 12.0
    if ai <= 1e-9 and aj <= 1e-9:
        return f0
    f_tot = build_rigid_transform_3d(ai, aj).T @ f0
    f_tot[2] += w_down * ai
    f_tot[4] += -0.5 * w_down * (ai ** 2)
    f_tot[8] += w_down * aj
    f_tot[10] += 0.5 * w_down * (aj ** 2)
    return f_tot


def fixed_end_point_3d_timoshenko_rigid(
    p_down: float,
    a_m: float,
    L: float,
    ai: float,
    aj: float,
    phi_y: float = 0.0,
) -> np.ndarray:
    """Lực ngàm cố định địa phương 3D cho lực tập trung hướng -z' có xét Timoshenko & vùng nút cứng."""
    f = np.zeros(12, dtype=float)
    if abs(p_down) <= 1e-12 or L <= 1e-9:
        return f
    a = max(0.0, min(L, float(a_m)))
    if a <= ai + 1e-9:
        f[2] = p_down
        f[4] = -p_down * a
        return f
    if a >= L - aj - 1e-9:
        b_rem = max(0.0, L - a)
        f[8] = p_down
        f[10] = p_down * b_rem
        return f
    L0 = max(1e-6, L - ai - aj)
    a0 = a - ai
    b0 = L0 - a0
    c_den = 1.0 + max(0.0, float(phi_y))
    my_i0 = -p_down * (a0 * b0 / (L0 * L0)) * ((b0 + 0.5 * phi_y * L0) / c_den)
    my_j0 = p_down * (a0 * b0 / (L0 * L0)) * ((a0 + 0.5 * phi_y * L0) / c_den)
    vz_i0 = (p_down * b0 - my_i0 - my_j0) / L0
    vz_j0 = p_down - vz_i0
    f[2], f[4], f[8], f[10] = vz_i0, my_i0, vz_j0, my_j0
    if ai > 1e-9 or aj > 1e-9:
        return build_rigid_transform_3d(ai, aj).T @ f
    return f


def build_timoshenko_rigid_zone_memo(
    enabled: bool,
    rigid_zone_factor: float = 0.50,
    nu: float = 0.20,
    sample_beam_b_mm: int = 200,
    sample_beam_h_mm: int = 400,
    sample_beam_L_m: float = 4.5,
    sample_col_h_mm: int = 300,
) -> str:
    """Thuyết minh chi tiết lý thuyết & giải thích thông số Biến dạng cắt Timoshenko + Vùng nút cứng (TCVN)."""
    if not enabled:
        return "Đang **TẮT** biến dạng cắt Timoshenko & Vùng nút cứng (dùng phần tử thanh Euler–Bernoulli tâm-đến-tâm tiêu chuẩn)."
    rz = max(0.0, min(1.0, float(rigid_zone_factor)))
    a_off = 0.5 * (sample_col_h_mm / 1000.0) * rz
    L0 = max(1.0, sample_beam_L_m - 2.0 * a_off)
    # Ví dụ minh họa cho dầm b×h nhịp L: Phi = 12*E*I / (kappa*G*A*L0^2) = 2*(1+nu)/kappa * (h/L0)^2
    phi_ex = (2.0 * (1.0 + nu) / SHEAR_KAPPA_RECT) * ((sample_beam_h_mm / 1000.0) / L0) ** 2
    lines = [
        "**Thuyết minh Kỹ thuật — Biến dạng cắt Timoshenko & Vùng nút cứng (TCVN 5574:2018 & TCVN 9386:2012 §4.3.1)**",
        f"1. **Cơ sở tiêu chuẩn áp dụng:**",
        "   - **TCVN 5574:2018 (Mục 6.1.3 & 8.2):** Kể biến dạng cắt của cấu kiện bê tông cốt thép có tỷ số chiều cao/nhịp lớn (dầm cao, dầm chuyển, cột ngắn) với hệ số Poisson $\\nu = 0.20$, mô-đun cắt $G = \\frac{E_b}{2(1+\\nu)} \\approx 0.417\\,E_b$.",
        "   - **TCVN 9386:2012 (Mục 4.3.1) & thực hành mô hình hóa khung BTCT:** Xét độ cứng thực tế tại vùng giao nút dầm–cột thông qua hệ số vùng nút cứng $\\rho_{rz}$ (thông thường $\\rho_{rz} = 0.50$ kể đến biến dạng đàn hồi/nứt cục bộ trong lõi nút).",
        "2. **Công thức ma trận độ cứng phần tử thanh Timoshenko + Vùng nút cứng:**",
        "   - Tham số biến dạng cắt không thứ nguyên: $\\Phi = \\frac{12 E I}{\\kappa G A L_0^2}$ với $\\kappa = \\frac{5}{6}$ (tiết diện chữ nhật), $A_s = \\kappa b h$.",
        "   - Độ cứng uốn điều chỉnh: $k_{vv} = \\frac{12 E I}{(1+\\Phi)L_0^3}$; $k_{\\theta\\theta} = \\frac{(4+\\Phi) E I}{(1+\\Phi)L_0}$; $k_{\\theta_i\\theta_j} = \\frac{(2-\\Phi) E I}{(1+\\Phi)L_0}$.",
        f"   - Chiều dài vùng nút cứng đầu thanh: $a_i = \\rho_{{rz}} \\cdot \\frac{{h_{{\\text{{gối}},i}}}}{{2}}$, $a_j = \\rho_{{rz}} \\cdot \\frac{{h_{{\\text{{gối}},j}}}}{{2}}$, chiều dài làm việc tịnh $L_0 = L - a_i - a_j$, ma trận quy đổi về tâm nút $[k]_{{\\text{{eff}}}} = [H_R]^T [k(L_0)] [H_R]$.",
        f"3. **Ví dụ kiểm chứng thông số đang áp dụng ($\\rho_{{rz}} = {rz:.2f}$, dầm {sample_beam_b_mm}×{sample_beam_h_mm} mm, $L = {sample_beam_L_m:.2f}\\text{{ m}}$, cột {sample_col_h_mm} mm):**",
        f"   - Đoạn nút cứng mỗi đầu: $a_i = a_j = {rz:.2f} \\times {sample_col_h_mm/2000.0:.3f} = {a_off:.3f}\\text{{ m}} \\Rightarrow L_0 = {L0:.3f}\\text{{ m}}$; tham số cắt $\\Phi = {phi_ex:.4f}$.",
        "**Giải thích ký hiệu thông số:**",
        "- $\\Phi$: Tham số biến dạng cắt Timoshenko (khi $h/L$ lớn như dầm chuyển hoặc cột ngắn, $\\Phi$ tăng làm mềm độ cứng cắt thực tế; khi thanh mảnh $\\Phi \\to 0$ quay về Euler–Bernoulli).",
        "- $\\kappa = 5/6$: Hệ số diện tích chịu cắt hiệu dụng của tiết diện chữ nhật đặc.",
        "- $\\rho_{rz} \\in [0, 1]$: Hệ số cứng hóa vùng nút giao dầm–cột (`0.0` = không xét nút cứng; `0.5` = khuyến nghị cho khung BTCT có nứt nút; `1.0` = ngàm cứng tuyệt đối tới mép cột).",
        "- $L_0$ (m): Nhịp làm việc tịnh của thanh sau khi trừ đoạn nút cứng 2 đầu (khống chế $a_i + a_j \\le 0.45 L$).",
    ]
    return "\n".join(lines)


# ==============================================================================
# 2. PHÂN TÍCH PHỔ PHẢN ỨNG ĐA MODE RSA — CQC / SRSS (TCVN 9386:2012 §4.3.3.3)
# ==============================================================================
def calc_cqc_correlation_matrix(omegas: List[float], zeta: float = 0.05) -> np.ndarray:
    """Ma trận tương quan modal CQC (Wilson – Der Kiureghian, 1981) chuẩn TCVN 9386:2012 §4.3.3.3.2."""
    n = len(omegas)
    rho = np.eye(n, dtype=float)
    z = max(0.005, min(0.25, float(zeta)))
    for i in range(n):
        wi = max(1e-6, float(omegas[i]))
        for j in range(i + 1, n):
            wj = max(1e-6, float(omegas[j]))
            r = wj / wi
            num = 8.0 * (z ** 2) * (1.0 + r) * (r ** 1.5)
            den = ((1.0 - r * r) ** 2) + 4.0 * (z ** 2) * r * ((1.0 + r) ** 2)
            val = float(num / max(den, 1e-12))
            rho[i, j] = val
            rho[j, i] = val
    return rho


def _combine_modal_values(vals: List[float], rho_mat: np.ndarray, rule: str = "CQC") -> float:
    """Tổ hợp đáp ứng đa mode theo CQC hoặc SRSS (trả về giá trị dương >= 0)."""
    v = np.asarray(vals, dtype=float)
    if v.size == 0:
        return 0.0
    if str(rule).upper() == "SRSS":
        return float(math.sqrt(max(0.0, float(np.dot(v, v)))))
    q = float(v @ rho_mat @ v)
    return float(math.sqrt(max(0.0, q)))


def solve_seismic_rsa_3d(
    info: Any,
    solve_nodes: List[Any],
    solve_members: List[Any],
    node_grid: Dict[Tuple[int, int, int], int],
    diaph_lvls: List[int],
    nodal_springs: Optional[Dict[int, Tuple[float, float, float, float, float, float]]],
    modal_3d: Dict[str, Any],
    mass_rows: List[Dict[str, Any]],
    eq_res_x: Any,
    eq_res_y: Any,
    x_shares: List[float],
    y_shares: List[float],
    rule: str = "CQC",
    zeta: float = 0.05,
    max_modes: int = 9,
) -> Dict[str, Any]:
    """
    Phân tích Phổ phản ứng đa Mode (RSA — CQC / SRSS) theo TCVN 9386:2012 §4.3.3.3:
    - Dùng các mode dao động riêng từ Modal 3D (mặc định tối đa 9 mode hoặc toàn bộ 3N mode).
    - Với từng mode k và từng phương kích thích X/Y, lập lực quán tính tầng f_ik = Gamma_k * m_i * Phi_ik * Sd(T_k)
      và giải trực tiếp mô hình 3D để nhận phản ứng lực cắt tầng, chuyển vị & nội lực từng thanh.
    - Tổ hợp các mode bằng CQC (Wilson–Der Kiureghian, zeta=5%) hoặc SRSS, kiểm tra chặn dưới 85% Fb_ELF.
    """
    from core.analysis.space_frame_solver_3d import solve_space_frame_3d

    if not modal_3d or not modal_3d.get("ok") or not modal_3d.get("modes") or not mass_rows:
        return {"enabled": False, "ok": False, "note": "Cần có kết quả Modal 3D để chạy RSA."}

    modes_all = list(modal_3d["modes"])[: max(1, int(max_modes))]
    n_modes = len(modes_all)
    n_st = len(info.stories)
    nx = len(info.grid.x_coords_m)
    ny = len(info.grid.y_coords_m)
    W = max(1.0, float(info.grid.total_width_m))
    L = max(1.0, float(info.grid.total_length_m))

    ag_m_s2 = float(eq_res_x.ag_m_s2)
    ground_type = str(eq_res_x.ground_type)
    q_factor = float(eq_res_x.q_factor)
    rule_u = "SRSS" if str(rule).upper() == "SRSS" else "CQC"

    omegas = [float(m.get("omega_rad_s", 2.0 * math.pi / max(float(m["T_s"]), 1e-4))) for m in modes_all]
    rho_mat = calc_cqc_correlation_matrix(omegas, zeta=zeta)

    # Khối lượng từng tầng (tấn)
    m_st = [max(1.0, float(mass_rows[s]["mass_t"])) for s in range(n_st)]
    j_st = [m_st[s] * (W * W + L * L) / 12.0 for s in range(n_st)]

    # Giải đáp ứng từng mode k theo phương X và phương Y
    z6 = (0.0, 0.0, 0.0, 0.0, 0.0, 0.0)
    base_nodal = {n.id: z6 for n in solve_nodes}
    mode_sols_x: List[Any] = []
    mode_sols_y: List[Any] = []
    mode_table_rows: List[Dict[str, Any]] = []
    story_shear_x_modes: List[List[float]] = [[] for _ in range(n_st)]
    story_shear_y_modes: List[List[float]] = [[] for _ in range(n_st)]
    base_vx_modes: List[float] = []
    base_vy_modes: List[float] = []

    for mk in modes_all:
        T_k = float(mk["T_s"])
        Sd_k = float(calc_design_spectrum_Sd(T_k, ag_m_s2, ground_type, q_factor))
        phi_x = [float(v) for v in (mk.get("phi_x") or [0.0] * n_st)]
        phi_y = [float(v) for v in (mk.get("phi_y") or [0.0] * n_st)]
        # Tính lại hệ số tham gia Gamma_k từ dạng dao động chuẩn hóa (phi đã chuẩn hóa Phi^T*M*Phi = 1)
        # Lưu ý: giữ dấu của Gamma_k theo phi_x/phi_y để tổ hợp CQC chính xác dấu các mode liên kết
        gamma_x = sum(m_st[s] * phi_x[s] for s in range(n_st))
        gamma_y = sum(m_st[s] * phi_y[s] for s in range(n_st))

        # Lực quán tính tầng mode k cho kích thích X và Y (kN = tấn * m/s²)
        fx_st = [gamma_x * m_st[s] * phi_x[s] * Sd_k for s in range(n_st)]
        fy_st = [gamma_y * m_st[s] * phi_y[s] * Sd_k for s in range(n_st)]

        # Cộng dồn lực cắt tầng từ mái xuống
        run_vx, run_vy = 0.0, 0.0
        vx_k = [0.0] * n_st
        vy_k = [0.0] * n_st
        for s in range(n_st - 1, -1, -1):
            run_vx += fx_st[s]
            run_vy += fy_st[s]
            vx_k[s] = run_vx
            vy_k[s] = run_vy
            story_shear_x_modes[s].append(run_vx)
            story_shear_y_modes[s].append(run_vy)
        base_vx_modes.append(vx_k[0])
        base_vy_modes.append(vy_k[0])

        # Phân bố lực mode k vào biên mặt bằng 3D và giải tĩnh
        n_ld_x = dict(base_nodal)
        n_ld_y = dict(base_nodal)
        for s in range(n_st):
            lvl = s + 1
            for iy, sh in enumerate(y_shares):
                nid = node_grid[(lvl, 0, iy)]
                c = n_ld_x[nid]
                n_ld_x[nid] = (c[0] + fx_st[s] * sh, c[1], c[2], c[3], c[4], c[5])
            for ix, sh in enumerate(x_shares):
                nid = node_grid[(lvl, ix, 0)]
                c = n_ld_y[nid]
                n_ld_y[nid] = (c[0], c[1] + fy_st[s] * sh, c[2], c[3], c[4], c[5])

        sol_kx = solve_space_frame_3d(
            solve_nodes, solve_members, n_ld_x, {}, f"RSA-X-M{mk['mode']}", {}, diaph_lvls, nodal_springs=nodal_springs
        )
        sol_ky = solve_space_frame_3d(
            solve_nodes, solve_members, n_ld_y, {}, f"RSA-Y-M{mk['mode']}", {}, diaph_lvls, nodal_springs=nodal_springs
        )
        mode_sols_x.append(sol_kx)
        mode_sols_y.append(sol_ky)
        mode_table_rows.append(
            {
                "mode": int(mk["mode"]),
                "T_s": round(T_k, 4),
                "Sd_g": round(Sd_k / G_ACCEL, 4),
                "UX_pct": float(mk.get("UX_pct", 0.0)),
                "UY_pct": float(mk.get("UY_pct", 0.0)),
                "RZ_pct": float(mk.get("RZ_pct", 0.0)),
                "Vb_X_kN": round(abs(vx_k[0]), 2),
                "Vb_Y_kN": round(abs(vy_k[0]), 2),
            }
        )

    vb_rsa_x = round(_combine_modal_values(base_vx_modes, rho_mat, rule_u), 2)
    vb_rsa_y = round(_combine_modal_values(base_vy_modes, rho_mat, rule_u), 2)
    fb_elf_x = float(eq_res_x.base_shear_Fb_kN)
    fb_elf_y = float(eq_res_y.base_shear_Fb_kN)

    # Điều kiện chặn dưới lực cắt đáy thiết kế RSA >= 0.85 * Fb_ELF (khống chế không giảm quá sâu)
    scale_x = round(max(1.0, (0.85 * fb_elf_x) / max(vb_rsa_x, 1e-3)), 3) if fb_elf_x > 1e-3 else 1.0
    scale_y = round(max(1.0, (0.85 * fb_elf_y) / max(vb_rsa_y, 1e-3)), 3) if fb_elf_y > 1e-3 else 1.0
    vb_rsa_x_scaled = round(vb_rsa_x * scale_x, 2)
    vb_rsa_y_scaled = round(vb_rsa_y * scale_y, 2)

    story_rows: List[Dict[str, Any]] = []
    for s in range(n_st):
        vx_c = round(_combine_modal_values(story_shear_x_modes[s], rho_mat, rule_u) * scale_x, 2)
        vy_c = round(_combine_modal_values(story_shear_y_modes[s], rho_mat, rule_u) * scale_y, 2)
        elf_vx = float(eq_res_x.story_rows[s].story_shear_kN) if s < len(eq_res_x.story_rows) else 0.0
        elf_vy = float(eq_res_y.story_rows[s].story_shear_kN) if s < len(eq_res_y.story_rows) else 0.0
        story_rows.append(
            {
                "story_name": info.stories[s].name,
                "V_RSA_X_kN": vx_c,
                "V_ELF_X_kN": round(elf_vx, 2),
                "diff_X_pct": round((vx_c - elf_vx) / max(elf_vx, 1e-3) * 100.0, 1) if elf_vx > 1e-3 else 0.0,
                "V_RSA_Y_kN": vy_c,
                "V_ELF_Y_kN": round(elf_vy, 2),
                "diff_Y_pct": round((vy_c - elf_vy) / max(elf_vy, 1e-3) * 100.0, 1) if elf_vy > 1e-3 else 0.0,
            }
        )

    # Tổ hợp nội lực thanh theo CQC/SRSS cho từng phương X & Y (phục vụ hợp nhất vào bao nội lực 3D)
    beam_rsa_forces: Dict[str, Dict[str, float]] = {}
    col_rsa_forces: Dict[str, Dict[str, float]] = {}
    for m in solve_members:
        mid = m.id
        if m.member_type == "beam":
            ml_x = _combine_modal_values([s.member_forces[mid].M_left_kNm for s in mode_sols_x], rho_mat, rule_u) * scale_x
            mr_x = _combine_modal_values([s.member_forces[mid].M_right_kNm for s in mode_sols_x], rho_mat, rule_u) * scale_x
            v_x = _combine_modal_values([s.member_forces[mid].V_max_abs_kN for s in mode_sols_x], rho_mat, rule_u) * scale_x
            t_x = _combine_modal_values([s.member_forces[mid].T_kNm for s in mode_sols_x], rho_mat, rule_u) * scale_x
            ml_y = _combine_modal_values([s.member_forces[mid].M_left_kNm for s in mode_sols_y], rho_mat, rule_u) * scale_y
            mr_y = _combine_modal_values([s.member_forces[mid].M_right_kNm for s in mode_sols_y], rho_mat, rule_u) * scale_y
            v_y = _combine_modal_values([s.member_forces[mid].V_max_abs_kN for s in mode_sols_y], rho_mat, rule_u) * scale_y
            t_y = _combine_modal_values([s.member_forces[mid].T_kNm for s in mode_sols_y], rho_mat, rule_u) * scale_y
            # Tổ hợp 2 phương vuông góc (1.0·Ex + 0.3·Ey & 0.3·Ex + 1.0·Ey) theo TCVN 9386:2012 §4.3.3.5.2
            beam_rsa_forces[mid] = {
                "M_left_eq": round(max(ml_x + 0.3 * ml_y, 0.3 * ml_x + ml_y), 3),
                "M_right_eq": round(max(mr_x + 0.3 * mr_y, 0.3 * mr_x + mr_y), 3),
                "V_eq": round(max(v_x + 0.3 * v_y, 0.3 * v_x + v_y), 3),
                "T_eq": round(max(t_x + 0.3 * t_y, 0.3 * t_x + t_y), 3),
            }
        elif m.member_type == "column":
            n_x = _combine_modal_values([s.member_forces[mid].N_i_kN for s in mode_sols_x], rho_mat, rule_u) * scale_x
            mx_x = _combine_modal_values([s.member_forces[mid].Mx_col_max_kNm for s in mode_sols_x], rho_mat, rule_u) * scale_x
            my_x = _combine_modal_values([s.member_forces[mid].My_col_max_kNm for s in mode_sols_x], rho_mat, rule_u) * scale_x
            vx_x = _combine_modal_values([s.member_forces[mid].Vx_col_max_kN for s in mode_sols_x], rho_mat, rule_u) * scale_x
            vy_x = _combine_modal_values([s.member_forces[mid].Vy_col_max_kN for s in mode_sols_x], rho_mat, rule_u) * scale_x
            n_y = _combine_modal_values([s.member_forces[mid].N_i_kN for s in mode_sols_y], rho_mat, rule_u) * scale_y
            mx_y = _combine_modal_values([s.member_forces[mid].Mx_col_max_kNm for s in mode_sols_y], rho_mat, rule_u) * scale_y
            my_y = _combine_modal_values([s.member_forces[mid].My_col_max_kNm for s in mode_sols_y], rho_mat, rule_u) * scale_y
            vx_y = _combine_modal_values([s.member_forces[mid].Vx_col_max_kN for s in mode_sols_y], rho_mat, rule_u) * scale_y
            vy_y = _combine_modal_values([s.member_forces[mid].Vy_col_max_kN for s in mode_sols_y], rho_mat, rule_u) * scale_y
            col_rsa_forces[mid] = {
                "N_eq": round(max(n_x + 0.3 * n_y, 0.3 * n_x + n_y), 3),
                "Mx_eq": round(max(mx_x + 0.3 * mx_y, 0.3 * mx_x + mx_y), 3),
                "My_eq": round(max(my_x + 0.3 * my_y, 0.3 * my_x + my_y), 3),
                "Vx_eq": round(max(vx_x + 0.3 * vx_y, 0.3 * vx_x + vx_y), 3),
                "Vy_eq": round(max(vy_x + 0.3 * vy_y, 0.3 * vy_x + vy_y), 3),
            }

    sum_ux = round(sum(float(m.get("UX_pct", 0.0)) for m in modes_all), 2)
    sum_uy = round(sum(float(m.get("UY_pct", 0.0)) for m in modes_all), 2)
    mass_ok = (sum_ux >= 90.0 - 1e-3) and (sum_uy >= 90.0 - 1e-3)

    res_dict = {
        "enabled": True,
        "ok": True,
        "rule": rule_u,
        "damping_zeta": round(float(zeta), 3),
        "n_modes_used": n_modes,
        "sum_UX_pct": min(100.0, sum_ux),
        "sum_UY_pct": min(100.0, sum_uy),
        "mass_90_ok": mass_ok,
        "Vb_RSA_X_raw_kN": vb_rsa_x,
        "Vb_RSA_Y_raw_kN": vb_rsa_y,
        "Vb_ELF_X_kN": round(fb_elf_x, 2),
        "Vb_ELF_Y_kN": round(fb_elf_y, 2),
        "scale_factor_X": scale_x,
        "scale_factor_Y": scale_y,
        "Vb_RSA_X_scaled_kN": vb_rsa_x_scaled,
        "Vb_RSA_Y_scaled_kN": vb_rsa_y_scaled,
        "mode_rows": mode_table_rows,
        "story_rows": story_rows,
        "beam_rsa_forces": beam_rsa_forces,
        "col_rsa_forces": col_rsa_forces,
    }
    res_dict["memo_md"] = build_rsa_cqc_memo(res_dict)
    return res_dict


def build_rsa_cqc_memo(rsa_res: Dict[str, Any]) -> str:
    """Thuyết minh chi tiết Phân tích Phổ phản ứng đa Mode RSA – CQC / SRSS theo TCVN 9386:2012 §4.3.3.3."""
    if not rsa_res or not rsa_res.get("ok"):
        return "Chưa bật hoặc chưa đủ dữ liệu Modal 3D để chạy Phân tích Phổ phản ứng đa Mode RSA."
    rule = str(rsa_res.get("rule", "CQC"))
    zeta = float(rsa_res.get("damping_zeta", 0.05))
    lines = [
        f"**Thuyết minh Kỹ thuật — Phân tích Phổ phản ứng đa Mode RSA ({rule}) theo TCVN 9386:2012 §4.3.3.3**",
        "1. **Cơ sở tiêu chuẩn áp dụng (TCVN 9386:2012 — Thiết kế công trình chịu động đất):**",
        f"   - **§4.3.3.3.1(3) Điều kiện số dạng dao động:** Tổng khối lượng hữu hiệu tham gia theo mỗi phương phải $\\ge 90\\%$ — đạt $\\sum M_{{\\text{{eff}},X}} = {rsa_res['sum_UX_pct']:.1f}\\%$, $\\sum M_{{\\text{{eff}},Y}} = {rsa_res['sum_UY_pct']:.1f}\\%$ ({rsa_res['n_modes_used']} mode) $\\Rightarrow$ **{'✅ ĐẠT ≥ 90%' if rsa_res['mass_90_ok'] else '⚠️ CẦN XÉT THÊM MODE'}**.",
        f"   - **§4.3.3.3.2 Quy tắc tổ hợp các dạng dao động ({rule}):** "
        + (
            f"Áp dụng quy tắc **CQC (Complete Quadratic Combination)** với tỷ số cản nhớt $\\zeta = {zeta:.2f}$ ({int(zeta*100)}\\%): "
            r"$R_{\text{RSA}} = \sqrt{\sum_i \sum_j \rho_{ij} R_i R_j}$, hệ số tương quan $\rho_{ij} = \frac{8\zeta^2(1+r)r^{3/2}}{(1-r^2)^2 + 4\zeta^2 r(1+r)^2}$ ($r = T_i/T_j$) — bắt buộc khi các mode liên kết xoắn có chu kỳ gần nhau ($T_j/T_i > 0.9$)."
            if rule == "CQC"
            else r"Áp dụng quy tắc **SRSS** $R_{\text{RSA}} = \sqrt{\sum_k R_k^2}$ (áp dụng khi các dạng dao động độc lập, $T_j \le 0.9\,T_i$)."
        ),
        "   - **§4.3.3.5.2 Tổ hợp 2 phương vuông góc:** Hợp nhất tác động đồng thời $\\max(1.0\\,E_X + 0.3\\,E_Y;\\; 0.3\\,E_X + 1.0\\,E_Y)$ rồi tổ hợp cùng tĩnh tải + $\\psi_2$ hoạt tải ($G_k + \\psi_2 Q_k \\pm E_{\\text{RSA}}$).",
        "2. **Đối chiếu Lực cắt đáy RSA vs Lực ngang tương đương (ELF) & Hệ số chặn dưới 85%:**",
        f"   - Phương X: $V_{{b,\\text{{RSA,gốc}}}} = {rsa_res['Vb_RSA_X_raw_kN']:.1f}\\text{{ kN}}$ vs $F_{{b,\\text{{ELF}}}} = {rsa_res['Vb_ELF_X_kN']:.1f}\\text{{ kN}}$ $\\Rightarrow$ hệ số chặn dưới $k_{{\\text{{scale}},X}} = \\max(1.0, 0.85 F_b / V_{{b,\\text{{RSA}}}}) = \\mathbf{{{rsa_res['scale_factor_X']:.3f}}}$ $\\Rightarrow V_{{b,\\text{{RSA,tk}}}} = \\mathbf{{{rsa_res['Vb_RSA_X_scaled_kN']:.1f}\\text{{ kN}}}}$.",
        f"   - Phương Y: $V_{{b,\\text{{RSA,gốc}}}} = {rsa_res['Vb_RSA_Y_raw_kN']:.1f}\\text{{ kN}}$ vs $F_{{b,\\text{{ELF}}}} = {rsa_res['Vb_ELF_Y_kN']:.1f}\\text{{ kN}}$ $\\Rightarrow$ hệ số chặn dưới $k_{{\\text{{scale}},Y}} = \\mathbf{{{rsa_res['scale_factor_Y']:.3f}}}$ $\\Rightarrow V_{{b,\\text{{RSA,tk}}}} = \\mathbf{{{rsa_res['Vb_RSA_Y_scaled_kN']:.1f}\\text{{ kN}}}}$.",
        "**Giải thích ký hiệu thông số:**",
        "- $T_k$ (s), $S_d(T_k)$ (g): Chu kỳ dao động riêng và gia tốc phổ thiết kế của dạng dao động thứ $k$ (đã chia hệ số ứng xử $q$).",
        "- $\\Gamma_k = \\Phi_k^T M r$: Hệ số tham gia dạng dao động thứ $k$; $M_{\\text{eff},k} = \\Gamma_k^2$: Khối lượng hữu hiệu tham gia dao động.",
        "- $\\zeta$: Tỷ số cản nhớt kết cấu (5% cho kết cấu BTCT toàn khối theo TCVN 9386:2012 §3.2.2.2); $\\rho_{ij}$: Hệ số tương quan CQC giữa 2 mode $i, j$.",
        "- $k_{\\text{scale}}$: Hệ số chuẩn hóa bảo đảm tổng lực cắt đáy RSA không nhỏ hơn $85\\%$ lực cắt đáy tĩnh tương đương $F_b$.",
    ]
    return "\n".join(lines)


# ==============================================================================
# 3. KIỂM TRA ỔN ĐỊNH CHỐNG LẬT & CHỐNG TRƯỢT TỔNG THỂ (TCVN 2737, 9362, 10304, 9386)
# ==============================================================================
def evaluate_global_stability(
    info: Any,
    finishing_layers: Optional[List[Any]] = None,
    lt_report: Any = None,
    include_wind: bool = True,
    include_seismic: bool = False,
    eq_res_x: Any = None,
    eq_res_y: Any = None,
) -> Dict[str, Any]:
    """
    Kiểm tra Ổn định Chống lật (K_lat = M_giu / M_lat) & Chống trượt (K_truot = F_giu / V_day)
    tổng thể toàn công trình theo cả 2 phương X và Y cho Gió (TCVN 2737:2023 §5.1) và Động đất (TCVN 9386:2012).
    """
    from core.analysis.load_transfer import build_full_load_transfer_report
    from core.loads.seismic_load import calc_seismic_loads_by_story
    from core.loads.wind_load import calc_semi_basement_wind_load, calc_wind_loads_by_story

    rep = lt_report if lt_report is not None else build_full_load_transfer_report(info, finishing_layers=finishing_layers)

    # 1. Tổng tĩnh tải tiêu chuẩn chống lật/trượt G_k (kN) — chỉ lấy phần tĩnh tải (không lấy hoạt tải có lợi!)
    g_dead_std = 0.0
    for item in getattr(rep, "column_story_items", []) or []:
        g_dead_std += max(0.0, float(getattr(item, "story_dead_std_kN", 0.0) or 0.0))
    # Cộng thêm phần ngầm (sàn T1, đà kiềng, cổ móng, vách hầm) theo hiệu tổng móng - cột T1
    tot_t1_std = float(getattr(rep, "total_at_t1_cols_std_kN", 0.0) or 0.0)
    tot_fnd_std = float(getattr(rep, "total_at_foundations_std_kN", 0.0) or 0.0)
    g_dead_std += max(0.0, tot_fnd_std - tot_t1_std)
    if g_dead_std <= 1.0:
        g_dead_std = max(100.0, 0.78 * float(getattr(rep, "total_at_foundations_std_kN", 500.0) or 500.0))

    W_x = max(1.0, float(info.grid.total_width_m))
    L_y = max(1.0, float(info.grid.total_length_m))
    df_eff = (
        float(info.get_effective_foundation_embedment_m())
        if hasattr(info, "get_effective_foundation_embedment_m")
        else float(getattr(info.soil, "foundation_depth_m", 1.5) or 1.5)
    )
    above_g = float(info.get_basement_above_ground_m()) if hasattr(info, "get_basement_above_ground_m") else 0.0
    bm = getattr(info, "basement", None)
    has_bm = bool(bm is not None and getattr(bm, "enabled", False))
    buried_bm = (
        max(0.8, float(getattr(bm, "buried_depth_m", 1.6) or 1.6))
        if has_bm
        else 0.0
    )

    # 2. Lực chống trượt nền móng theo loại móng (TCVN 9362:2012 §4.6.20 / TCVN 10304:2025 Phụ lục A)
    fnd_type = str(getattr(info.soil, "foundation_type", "Móng cọc ép") or "Móng cọc ép")
    phi_soil = 22.0
    c_soil = 10.0
    gamma_soil = max(15.0, float(getattr(info.soil, "soil_gamma_avg_kN_m3", 18.5) or 18.5))
    glayers = getattr(info.soil, "geotech_layers", None) or []
    if glayers:
        # Tìm lớp đất tại cao độ đáy móng
        z_acc = 0.0
        for ly in glayers:
            thk = float(ly.get("thickness_m", ly.get("thick_m", 3.0)) or 3.0)
            z_acc += thk
            phi_soil = max(8.0, min(40.0, float(ly.get("phi_deg", ly.get("phi", 22.0)) or 22.0)))
            c_soil = max(0.0, float(ly.get("c_kPa", ly.get("c", 10.0)) or 10.0))
            if z_acc >= df_eff:
                break

    # Sức kháng đất bị động chiết giảm của vách tầng hầm (nếu có hầm, lấy bảo thủ 30% Kp * 0.5*gamma*h^2 * B_perp)
    kp_bm = math.tan(math.radians(45.0 + 0.5 * phi_soil)) ** 2
    f_pass_x = 0.30 * 0.5 * kp_bm * gamma_soil * (buried_bm ** 2) * L_y if has_bm else 0.0
    f_pass_y = 0.30 * 0.5 * kp_bm * gamma_soil * (buried_bm ** 2) * W_x if has_bm else 0.0

    if "cọc" in fnd_type.lower():
        n_cols = max(4, len(info.grid.x_labels) * len(info.grid.y_labels))
        p_cap = max(100.0, float(getattr(info.soil, "pile_capacity_kN", 350.0) or 350.0))
        p_sec = int(getattr(info.soil, "pile_section_mm", 250) or 250)
        # Ước tính tổng số cọc tối thiểu toàn nhà
        n_piles_tot = max(2 * n_cols, int(math.ceil((1.15 * float(getattr(rep, "total_at_foundations_des_kN", g_dead_std * 1.25) or g_dead_std * 1.25)) / p_cap)))
        h_1pile = min(35.0 * ((p_sec / 250.0) ** 2), 0.12 * p_cap) * 0.85
        f_slide_base_x = n_piles_tot * h_1pile + f_pass_x
        f_slide_base_y = n_piles_tot * h_1pile + f_pass_y
        slide_basis = f"Móng cọc ép ({n_piles_tot} cọc × H_1c={h_1pile:.1f} kN" + (" + đất bị động vách hầm)" if has_bm else ")")
    else:
        mu_fric = math.tan(math.radians((2.0 / 3.0) * phi_soil))
        f_slide_base_x = 0.90 * g_dead_std * mu_fric + f_pass_x
        f_slide_base_y = 0.90 * g_dead_std * mu_fric + f_pass_y
        slide_basis = f"Ma sát đáy móng nông μ=tan(2φ/3)={mu_fric:.3f} (φ={phi_soil:.0f}°)" + (" + đất bị động vách hầm" if has_bm else "")

    # Mô-men giữ chống lật (lấy hệ số tải có lợi 0.90 theo TCVN 2737:2023 §5.1)
    m_resist_x = round(0.90 * g_dead_std * (0.5 * W_x), 1)
    m_resist_y = round(0.90 * g_dead_std * (0.5 * L_y), 1)

    parapet_h = float(getattr(info, "parapet_height_m", 1.0) or 1.0)
    gf = float(getattr(info, "wind_gf", 0.85) or 0.85)

    cases: List[Dict[str, Any]] = []

    def _eval_case(load_name: str, direction: str, forces_z: List[Tuple[float, float]], k_ot_lim: float, k_sl_lim: float, std_ref: str) -> None:
        v_base = sum(abs(f) for f, _ in forces_z)
        m_ot = sum(abs(f) * (z + df_eff) for f, z in forces_z)
        m_res = m_resist_x if direction == "X" else m_resist_y
        f_res = f_slide_base_x if direction == "X" else f_slide_base_y
        k_ot = round(m_res / m_ot, 2) if m_ot > 1e-3 else 99.0
        k_sl = round(f_res / v_base, 2) if v_base > 1e-3 else 99.0
        ot_ok = k_ot >= k_ot_lim - 1e-4
        sl_ok = k_sl >= k_sl_lim - 1e-4
        cases.append(
            {
                "load_case": load_name,
                "direction": direction,
                "V_base_kN": round(v_base, 1),
                "M_overturn_kNm": round(m_ot, 1),
                "M_resist_kNm": round(m_res, 1),
                "K_overturn": k_ot,
                "K_overturn_lim": k_ot_lim,
                "overturn_ok": ot_ok,
                "F_slide_resist_kN": round(f_res, 1),
                "K_slide": k_sl,
                "K_slide_lim": k_sl_lim,
                "slide_ok": sl_ok,
                "ok": ot_ok and sl_ok,
                "standard_ref": std_ref,
            }
        )

    if include_wind:
        for d_u in ("X", "Y"):
            w_rows = calc_wind_loads_by_story(info, direction=d_u, gust_factor_Gf=gf, parapet_height_m=parapet_h)
            fz = [(float(r.force_d_kN), float(r.elevation_m)) for r in w_rows]
            w_bm = calc_semi_basement_wind_load(info, direction=d_u, gust_factor_Gf=gf, parapet_height_m=parapet_h)
            if w_bm is not None:
                fz.append((float(w_bm.force_d_kN), float(w_bm.elevation_m)))
            _eval_case("Gió tính toán (ULS)", d_u, fz, k_ot_lim=1.50, k_sl_lim=1.30, std_ref="TCVN 2737:2023 §5.1")

    if include_seismic:
        eqx = eq_res_x if eq_res_x is not None else calc_seismic_loads_by_story(info, direction="X", finishing_layers=finishing_layers, lt_report=rep)
        eqy = eq_res_y if eq_res_y is not None else calc_seismic_loads_by_story(info, direction="Y", finishing_layers=finishing_layers, lt_report=rep)
        for d_u, eq_obj in (("X", eqx), ("Y", eqy)):
            fz = [(float(r.force_kN), float(r.elevation_m)) for r in (eq_obj.story_rows or [])]
            if getattr(eq_obj, "semi_basement_row", None) is not None:
                fz.append((float(eq_obj.semi_basement_row.force_kN), float(eq_obj.semi_basement_row.elevation_m)))
            _eval_case("Động đất (TCVN 9386)", d_u, fz, k_ot_lim=1.25, k_sl_lim=1.15, std_ref="TCVN 9386:2012 §4.4.2")

    min_k_ot = min((c["K_overturn"] for c in cases), default=99.0)
    min_k_sl = min((c["K_slide"] for c in cases), default=99.0)
    all_ok = all(bool(c["ok"]) for c in cases) if cases else True

    out_res = {
        "enabled": True,
        "ok": all_ok,
        "G_dead_std_kN": round(g_dead_std, 1),
        "W_x_m": round(W_x, 2),
        "L_y_m": round(L_y, 2),
        "Df_eff_m": round(df_eff, 2),
        "M_resist_X_kNm": m_resist_x,
        "M_resist_Y_kNm": m_resist_y,
        "F_slide_resist_X_kN": round(f_slide_base_x, 1),
        "F_slide_resist_Y_kN": round(f_slide_base_y, 1),
        "slide_basis": slide_basis,
        "min_K_overturn": min_k_ot,
        "min_K_slide": min_k_sl,
        "cases": cases,
    }
    out_res["memo_md"] = build_global_stability_memo(out_res)
    return out_res


def build_global_stability_memo(stab: Dict[str, Any]) -> str:
    """Thuyết minh chi tiết Kiểm tra Ổn định Chống lật & Chống trượt tổng thể theo TCVN."""
    if not stab or not stab.get("enabled"):
        return "Đang **TẮT** kiểm tra ổn định chống lật & chống trượt tổng thể."
    cases = stab.get("cases") or []
    case_lines = []
    for c in cases:
        case_lines.append(
            f"   - **{c['load_case']} — Phương {c['direction']} ({c['standard_ref']}):** "
            f"$V_{{\\text{{đáy}}}} = {c['V_base_kN']:.1f}\\text{{ kN}}$, $M_{{\\text{{lật}}}} = {c['M_overturn_kNm']:,.1f}\\text{{ kN·m}}$ "
            f"$\\Rightarrow K_{{\\text{{lật}}}} = \\frac{{{c['M_resist_kNm']:,.1f}}}{{{max(c['M_overturn_kNm'], 0.1):,.1f}}} = \\mathbf{{{c['K_overturn']:.2f}}} {'\\ge' if c['overturn_ok'] else '<'} {c['K_overturn_lim']:.2f}$; "
            f"$K_{{\\text{{trượt}}}} = \\frac{{{c['F_slide_resist_kN']:,.1f}}}{{{max(c['V_base_kN'], 0.1):,.1f}}} = \\mathbf{{{c['K_slide']:.2f}}} {'\\ge' if c['slide_ok'] else '<'} {c['K_slide_lim']:.2f}$ "
            f"$\\Rightarrow$ **{'✅ ĐẠT' if c['ok'] else '❌ KHÔNG ĐẠT'}**."
        )
    lines = [
        "**Thuyết minh Kỹ thuật — Kiểm tra Ổn định Chống lật & Chống trượt tổng thể (TCVN 2737:2023 • TCVN 9362:2012 • TCVN 10304:2025 • TCVN 9386:2012)**",
        "1. **Cơ sở tiêu chuẩn & Hệ số an toàn yêu cầu:**",
        "   - **TCVN 2737:2023 (§5.1):** Tĩnh tải có lợi giữ ổn định lấy hệ số độ tin cậy $\\gamma_f = 0.90$, bỏ qua hoạt tải đứng có lợi; yêu cầu $K_{\\text{lật}} \\ge 1.50$, $K_{\\text{trượt}} \\ge 1.30$ dưới tải Gió tính toán.",
        "   - **TCVN 9386:2012 (§4.4.2):** Với tổ hợp đặc biệt Động đất yêu cầu $K_{\\text{lật}} \\ge 1.25$, $K_{\\text{trượt}} \\ge 1.15$.",
        "   - **TCVN 9362:2012 (§4.6.20) & TCVN 10304:2025 (Phụ lục A):** Sức kháng trượt lấy từ ma sát đáy móng nông ($\\mu = \\tan(2\\varphi/3)$) hoặc tổng sức chịu tải ngang nhóm cọc, cộng thêm 30% áp lực đất bị động vách hầm (nếu có).",
        f"2. **Thông số giữ ổn định công trình:** Tổng tĩnh tải tiêu chuẩn $G_k = \\mathbf{{{stab['G_dead_std_kN']:,.1f}\\text{{ kN}}}}$, mặt bằng $B_X \\times L_Y = {stab['W_x_m']:.2f} \\times {stab['L_y_m']:.2f}\\text{{ m}}$, chiều sâu ngàm đáy móng $D_{{f,\\text{{eff}}}} = {stab['Df_eff_m']:.2f}\\text{{ m}}$.",
        f"   - Mô-men giữ chống lật: $M_{{\\text{{giữ}},X}} = 0.90 \\cdot G_k \\cdot \\frac{{B_X}}{{2}} = \\mathbf{{{stab['M_resist_X_kNm']:,.1f}\\text{{ kN·m}}}}$; $M_{{\\text{{giữ}},Y}} = 0.90 \\cdot G_k \\cdot \\frac{{L_Y}}{{2}} = \\mathbf{{{stab['M_resist_Y_kNm']:,.1f}\\text{{ kN·m}}}}$.",
        f"   - Lực chống trượt thiết kế: $F_{{\\text{{giữ}},X}} = {stab['F_slide_resist_X_kN']:,.1f}\\text{{ kN}}$, $F_{{\\text{{giữ}},Y}} = {stab['F_slide_resist_Y_kN']:,.1f}\\text{{ kN}}$ *({stab['slide_basis']})*.",
        "3. **Kết quả kiểm tra từng trường hợp tải ngang:**",
        *case_lines,
        "**Giải thích ký hiệu thông số:**",
        "- $G_k$ (kN): Tổng tĩnh tải tiêu chuẩn toàn công trình truyền xuống đáy móng (không kể hoạt tải để thiên an toàn).",
        "- $M_{\\text{lật}} = \\sum F_i (z_i + D_{f,\\text{eff}})$ (kN·m): Tổng mô-men lật quanh mép ngoài móng do tải ngang gió/động đất tại các tầng.",
        "- $K_{\\text{lật}} = M_{\\text{giữ}} / M_{\\text{lật}}$ và $K_{\\text{trượt}} = F_{\\text{giữ}} / V_{\\text{đáy}}$: Hệ số ổn định chống lật và chống trượt tổng thể.",
    ]
    return "\n".join(lines)
