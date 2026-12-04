"""
core/design/column_fiber_biaxial.py
Kiểm tra cốt thép cột chịu nén lệch tâm xiên 2 phương (N, Mx, My) bằng phương pháp
Tích phân Thớ Phi tuyến (Fiber Section Integration) theo Mục 8.1.2.7 — TCVN 5574:2018.
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Tuple

from config.materials import get_concrete, get_rebar


def _column_bar_positions_centered(
    b_mm: float,
    h_mm: float,
    rebar_count: int,
    cover_a_mm: float,
) -> List[Tuple[float, float]]:
    """
    Tọa độ (x_mm, y_mm) của từng thanh thép dọc quanh tâm tiết diện (0, 0):
    - Trục x nằm dọc cạnh h_mm (mô-men Mx gây uốn dọc trục x, căng thớ ±h/2).
    - Trục y nằm dọc cạnh b_mm (mô-men My gây uốn dọc trục y, căng thớ ±b/2).
    """
    hx = max(20.0, 0.5 * h_mm - cover_a_mm)
    hy = max(20.0, 0.5 * b_mm - cover_a_mm)
    pts: List[Tuple[float, float]] = [
        (-hx, -hy),
        (+hx, -hy),
        (-hx, +hy),
        (+hx, +hy),
    ]
    n_tot = max(4, int(rebar_count or 4))
    rem = max(0, n_tot - 4)
    if rem <= 0:
        return pts

    n_x_mid = 0
    n_y_mid = 0
    while rem >= 2:
        if h_mm >= b_mm:
            if n_x_mid <= n_y_mid + 1:
                n_x_mid += 1
            else:
                n_y_mid += 1
        else:
            if n_y_mid <= n_x_mid + 1:
                n_y_mid += 1
            else:
                n_x_mid += 1
        rem -= 2

    for i in range(1, n_x_mid + 1):
        xv = -hx + (2.0 * hx) * (i / float(n_x_mid + 1))
        pts.append((xv, -hy))
        pts.append((xv, +hy))
    for j in range(1, n_y_mid + 1):
        yv = -hy + (2.0 * hy) * (j / float(n_y_mid + 1))
        pts.append((-hx, yv))
        pts.append((+hx, yv))
    return pts


def _concrete_stress_tcvn(eps: float, Rb_MPa: float, eps_b0: float = 0.0020, eps_b2: float = 0.0035) -> float:
    """Biểu đồ ứng suất – biến dạng bê tông 2 đoạn thẳng (TCVN 5574:2018 §6.1.4.2): nén dương."""
    if eps <= 0.0:
        return 0.0
    if eps >= eps_b0:
        return Rb_MPa
    return Rb_MPa * (eps / eps_b0)


def _steel_stress_tcvn(eps: float, Rs_MPa: float, Rsc_MPa: float, Es_MPa: float) -> float:
    """Biểu đồ ứng suất – biến dạng cốt thép song tuyến (nén dương, kéo âm)."""
    sig = Es_MPa * eps
    if sig > Rsc_MPa:
        return Rsc_MPa
    if sig < -Rs_MPa:
        return -Rs_MPa
    return sig


def evaluate_column_biaxial_fiber_tcvn5574(
    b_mm: int,
    h_mm: int,
    rebar_count: int,
    rebar_diam_mm: int,
    N_design_kN: float,
    Mx_design_kNm: float,
    My_design_kNm: float,
    concrete_grade: str,
    main_rebar_grade: str,
    cover_a_mm: float = 40.0,
    n_grid: int = 16,
) -> Dict[str, Any]:
    """
    Tính chính xác sức kháng nén uốn xiên 3D (N, Mx, My) bằng tích phân thớ phi tuyến (§8.1.2.7):
    - Xác định góc mặt phẳng uốn thực theta = atan2(|My|, |Mx|).
    - Quét góc trục trung hòa tại trạng thái biến dạng cực hạn eps_c,max = eps_b2 = 0.0035.
    - Trả về Mu_res_fiber_kNm, Mu_x_fiber_kNm, Mu_y_fiber_kNm, dc_fiber, ok và thuyết minh Markdown.
    """
    conc = get_concrete(concrete_grade)
    reb = get_rebar(main_rebar_grade)
    Rb = float(conc.Rb)
    Rs = float(reb.Rs)
    Rsc = float(reb.Rsc)
    Es = float(reb.Es)
    eps_b2 = 0.0035

    b_f = max(150.0, float(b_mm))
    h_f = max(150.0, float(h_mm))
    a_cov = max(25.0, min(float(cover_a_mm), 0.35 * min(b_f, h_f)))
    d_bar = max(10.0, float(rebar_diam_mm or 16))
    a_bar = math.pi * (d_bar ** 2) / 4.0

    nx = max(10, int(n_grid))
    ny = max(10, int(n_grid))
    dx = h_f / nx
    dy = b_f / ny
    dA = dx * dy
    conc_fibers: List[Tuple[float, float]] = [
        (-0.5 * h_f + (i + 0.5) * dx, -0.5 * b_f + (j + 0.5) * dy)
        for i in range(nx)
        for j in range(ny)
    ]
    bar_pts = _column_bar_positions_centered(b_f, h_f, int(rebar_count or 4), a_cov)

    N_target_N = float(N_design_kN) * 1000.0
    Mx_req = abs(float(Mx_design_kNm))
    My_req = abs(float(My_design_kNm))
    M_res_req = math.hypot(Mx_req, My_req)

    N_comp_max_N = Rb * b_f * h_f + len(bar_pts) * a_bar * Rsc
    N_tens_min_N = -len(bar_pts) * a_bar * Rs

    if N_target_N > N_comp_max_N:
        dc_val = round(N_target_N / max(N_comp_max_N, 1.0), 3)
        return {
            "method": "Tích phân thớ phi tuyến (TCVN 5574:2018 §8.1.2.7)",
            "N_design_kN": round(float(N_design_kN), 2),
            "Mx_design_kNm": round(Mx_req, 2),
            "My_design_kNm": round(My_req, 2),
            "M_res_design_kNm": round(M_res_req, 2),
            "Mu_x_fiber_kNm": 0.0,
            "Mu_y_fiber_kNm": 0.0,
            "Mu_res_fiber_kNm": 0.0,
            "N_max_fiber_kN": round(N_comp_max_N / 1000.0, 1),
            "dc_fiber": dc_val,
            "ok": False,
            "na_angle_deg": 0.0,
            "n_fibers": nx * ny,
            "n_bars": len(bar_pts),
            "memo_md": f"Lực nén $N_{{Ed}} = {N_design_kN:.1f}\\text{{ kN}} > N_{{u,\\max}} = {N_comp_max_N/1000.0:.1f}\\text{{ kN}}$ — **KHÔNG ĐẠT**.",
        }

    def _eval_section_at_angle(alpha_rad: float) -> Tuple[float, float, float]:
        ca = math.cos(alpha_rad)
        sa = math.sin(alpha_rad)
        u_max = 0.5 * h_f * abs(ca) + 0.5 * b_f * abs(sa)
        u_min = -u_max
        span_u = max(1.0, u_max - u_min)

        def _internal_forces(c_depth: float) -> Tuple[float, float, float]:
            inv_c = 1.0 / max(c_depth, 1e-4)
            n_sum = 0.0
            mx_sum = 0.0
            my_sum = 0.0
            for xf, yf in conc_fibers:
                dist = u_max - (xf * ca + yf * sa)
                eps = eps_b2 * (1.0 - dist * inv_c)
                if eps > 0.0:
                    fc = _concrete_stress_tcvn(eps, Rb)
                    f_cell = fc * dA
                    n_sum += f_cell
                    mx_sum += f_cell * xf
                    my_sum += f_cell * yf
            for xb, yb in bar_pts:
                dist = u_max - (xb * ca + yb * sa)
                eps = eps_b2 * (1.0 - dist * inv_c)
                fs = _steel_stress_tcvn(eps, Rs, Rsc, Es)
                if eps > 0.0:
                    fs -= _concrete_stress_tcvn(eps, Rb)
                f_bar = fs * a_bar
                n_sum += f_bar
                mx_sum += f_bar * xb
                my_sum += f_bar * yb
            return n_sum, mx_sum / 1e6, my_sum / 1e6

        c_lo = 1e-2
        c_hi = span_u * 8.0
        n_lo, mx_lo, my_lo = _internal_forces(c_lo)
        n_hi, mx_hi, my_hi = _internal_forces(c_hi)
        if N_target_N <= n_lo:
            return abs(mx_lo), abs(my_lo), abs(N_target_N - n_lo)
        if N_target_N >= n_hi:
            return abs(mx_hi), abs(my_hi), abs(N_target_N - n_hi)

        lo, hi = c_lo, c_hi
        mx_res, my_res, n_res = mx_lo, my_lo, n_lo
        for _ in range(36):
            mid = 0.5 * (lo + hi)
            n_m, mx_m, my_m = _internal_forces(mid)
            mx_res, my_res, n_res = mx_m, my_m, n_m
            if abs(n_m - N_target_N) <= max(50.0, 1e-4 * abs(N_target_N)):
                break
            if n_m < N_target_N:
                lo = mid
            else:
                hi = mid
        return abs(mx_res), abs(my_res), abs(n_res - N_target_N)

    if My_req <= 1e-5:
        mux, muy, _ = _eval_section_at_angle(0.0)
        best_alpha_deg = 0.0
        m_cap_dir = mux
    elif Mx_req <= 1e-5:
        mux, muy, _ = _eval_section_at_angle(0.5 * math.pi)
        best_alpha_deg = 90.0
        m_cap_dir = muy
    else:
        theta_req = math.atan2(My_req, Mx_req)
        n_ang = 19
        pts_env: List[Tuple[float, float, float, float]] = []
        for k in range(n_ang):
            ang = (0.5 * math.pi) * (k / float(n_ang - 1))
            mx_k, my_k, _ = _eval_section_at_angle(ang)
            th_k = math.atan2(my_k, max(mx_k, 1e-9))
            pts_env.append((ang, th_k, mx_k, my_k))

        mux, muy, best_alpha_deg = pts_env[0][2], pts_env[0][3], 0.0
        found_seg = False
        for k in range(len(pts_env) - 1):
            a0, t0, x0, y0 = pts_env[k]
            a1, t1, x1, y1 = pts_env[k + 1]
            if (t0 - 1e-6) <= theta_req <= (t1 + 1e-6):
                ux_r, uy_r = math.cos(theta_req), math.sin(theta_req)
                det = (x1 - x0) * (-uy_r) - (y1 - y0) * (-ux_r)
                if abs(det) > 1e-9:
                    s_param = (-x0 * (-uy_r) + y0 * (-ux_r)) / det
                    s_param = max(0.0, min(1.0, s_param))
                else:
                    s_param = 0.5
                mux = x0 + s_param * (x1 - x0)
                muy = y0 + s_param * (y1 - y0)
                best_alpha_deg = math.degrees(a0 + s_param * (a1 - a0))
                found_seg = True
                break
        if not found_seg:
            nearest = min(pts_env, key=lambda p: abs(p[1] - theta_req))
            mux, muy, best_alpha_deg = nearest[2], nearest[3], math.degrees(nearest[0])
        m_cap_dir = math.hypot(mux, muy)

    dc_fiber = round(M_res_req / max(m_cap_dir, 1e-6), 3) if M_res_req > 1e-6 else 0.0
    ok = (N_target_N >= N_tens_min_N - 1e-3) and (dc_fiber <= 1.0 + 1e-4)

    memo_md = (
        f"#### 🔬 Thuyết minh Kiểm tra Nén lệch tâm xiên 3D — Tích phân Thớ Phi tuyến (TCVN 5574:2018 §8.1.2.7)\n\n"
        f"- **Mô hình tiết diện thớ:** Tiết diện cột ${b_mm}\\times {h_mm}\\text{{ mm}}$ chia lưới **${nx}\\times {ny} = {nx*ny}$ thớ bê tông** "
        f"({concrete_grade}, $R_b = {Rb}\\text{{ MPa}}$, $\\varepsilon_{{b2}} = 0.0035$) + **${len(bar_pts)}$ thanh thép $\\varnothing {int(d_bar)}$** "
        f"({main_rebar_grade}, $R_s = {Rs}\\text{{ MPa}}$, $R_{{sc}} = {Rsc}\\text{{ MPa}}$, $a_0 = {a_cov:.0f}\\text{{ mm}}$).\n"
        f"- **Nội lực kiểm tra:** $N_{{Ed}} = {N_design_kN:.1f}\\text{{ kN}}$; $M_{{x}} = {Mx_req:.2f}\\text{{ kN·m}}$; $M_{{y}} = {My_req:.2f}\\text{{ kN·m}}$ "
        f"$\\Rightarrow M_{{\\text{{tổng}}}} = \\sqrt{{M_x^2 + M_y^2}} = \\mathbf{{{M_res_req:.2f}\\text{{ kN·m}}}}$.\n"
        f"- **Khả năng chịu uốn đồng thời tại góc trục trung hòa $\\alpha = {best_alpha_deg:.1f}^\\circ$:** "
        f"$M_{{ux,\\text{{fiber}}}} = {mux:.2f}\\text{{ kN·m}}$, $M_{{uy,\\text{{fiber}}}} = {muy:.2f}\\text{{ kN·m}}$ "
        f"$\\Rightarrow M_{{u,\\text{{fiber}}}} = \\mathbf{{{m_cap_dir:.2f}\\text{{ kN·m}}}}$.\n"
        f"- **Hệ số làm việc (D/C):** $\\dfrac{{M_{{\\text{{tổng}}}}}}{{M_{{u,\\text{{fiber}}}}}} = \\mathbf{{{dc_fiber:.3f}}}$ "
        f"$\\Rightarrow$ **{'✅ ĐẠT (≤ 1.00)' if ok else '❌ KHÔNG ĐẠT (> 1.00 — cần tăng thép hoặc tiết diện cột)'}**."
    )

    return {
        "method": "Tích phân thớ phi tuyến (TCVN 5574:2018 §8.1.2.7)",
        "N_design_kN": round(float(N_design_kN), 2),
        "Mx_design_kNm": round(Mx_req, 2),
        "My_design_kNm": round(My_req, 2),
        "M_res_design_kNm": round(M_res_req, 2),
        "Mu_x_fiber_kNm": round(mux, 2),
        "Mu_y_fiber_kNm": round(muy, 2),
        "Mu_res_fiber_kNm": round(m_cap_dir, 2),
        "N_max_fiber_kN": round(N_comp_max_N / 1000.0, 1),
        "dc_fiber": dc_fiber,
        "ok": ok,
        "na_angle_deg": round(best_alpha_deg, 1),
        "n_fibers": nx * ny,
        "n_bars": len(bar_pts),
        "memo_md": memo_md,
    }
