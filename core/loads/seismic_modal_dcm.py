"""Phân tích dao động riêng 3D, kiểm tra chuyển vị P-Δ & Thiết kế kháng chấn DCM TCVN 9386:2012 (tách từ seismic_load.py)."""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

from core.loads.seismic_load import (
    SeismicDirectionResult,
    StorySeismicLoad,
    calc_design_spectrum_Sd,
    calc_seismic_story_masses,
)
from models.project_model import ProjectInfo


def solve_building_modal_3d(
    solve_nodes: List[Any],
    members_cracked: List[Any],
    node_grid: Dict[Tuple[int, int, int], int],
    info: ProjectInfo,
    mass_rows: List[Dict[str, Any]],
    diaph_lvls: List[int],
    nodal_springs: Optional[Dict[int, Tuple[float, float, float, float, float, float]]] = None,
) -> Dict[str, Any]:
    """
    Bộ giải Dao động riêng 3D chuẩn động lực học (Modal Eigenvalue: ([K_lat] - omega^2 [M]) Phi = 0):
    - Ngưng tụ độ mềm 3N×3N trực tiếp từ mô hình FEM 3D độ cứng nứt (0.5·Ib, 0.7·Ic) có đủ Sàn cứng,
      lõi vách thang máy vach_btct và lò xo vách hầm.
    - Trả về đầy đủ các mode (T_k, f_k, tỷ lệ khối lượng tham gia hiệu dụng Mx/My/MRz, dạng ưu thế),
      chu kỳ T1_X, T1_Y và tọa độ Tâm khối lượng (CM) – Tâm cứng (CR) từng tầng.
    """
    from core.analysis.space_frame_solver_3d import solve_space_frame_3d

    n_st = len(info.stories)
    if n_st == 0 or not mass_rows:
        return {"ok": False, "modes": [], "cm_cr_rows": []}

    xs = list(info.grid.x_coords_m)
    ys = list(info.grid.y_coords_m)
    nx, ny = len(xs), len(ys)
    W = max(1.0, float(xs[-1] - xs[0]))
    L = max(1.0, float(ys[-1] - ys[0]))
    x_cm = 0.5 * (xs[0] + xs[-1])
    y_cm = 0.5 * (ys[0] + ys[-1])

    # Đảm bảo sàn cứng bật ở mọi tầng 1..n_st khi ngưng tụ 3 DOF/tầng (u_x, u_y, theta_z)
    lvls_m = sorted(set(list(diaph_lvls or []) + list(range(1, n_st + 1))))

    # Chọn 1 nút đại diện gần tâm nhất và 2 nút góc ở mỗi tầng để đặt tải đơn vị & đo (u_x, u_y, theta_z)
    # Tổng lực Fx=1 đặt tại nút đại diện + mô-men Mz bổ sung quy đổi chính xác về tâm CM (x_cm, y_cm)
    ref_nids: Dict[int, Tuple[int, float, float]] = {}
    for s_idx in range(n_st):
        lvl = s_idx + 1
        nid_ref = node_grid[(lvl, 0, 0)]
        ref_nids[lvl] = (nid_ref, float(xs[0]), float(ys[0]))

    def _extract_floor_disp(sol: Any, lvl: int) -> Tuple[float, float, float]:
        """Trích chuyển vị tâm sàn (u_x_CM, u_y_CM, theta_z) của tầng `lvl`."""
        n00 = node_grid[(lvl, 0, 0)]
        n10 = node_grid[(lvl, nx - 1, 0)]
        n01 = node_grid[(lvl, 0, ny - 1)]
        u00 = sol.displacements[n00]
        u10 = sol.displacements[n10]
        u01 = sol.displacements[n01]
        # Góc xoay mặt bằng sàn theta_z trung bình từ cạnh X và cạnh Y
        th_x = (u10[1] - u00[1]) / max(W, 1e-6)
        th_y = -(u01[0] - u00[0]) / max(L, 1e-6)
        th_z = 0.5 * (th_x + th_y)
        # Quy đổi chuyển vị từ góc (xs[0], ys[0]) về đúng tâm CM (x_cm, y_cm)
        ux_cm = float(u00[0]) - th_z * (y_cm - ys[0])
        uy_cm = float(u00[1]) + th_z * (x_cm - xs[0])
        return ux_cm, uy_cm, th_z

    ndof = 3 * n_st
    F_mat = np.zeros((ndof, ndof), dtype=float)
    z6 = (0.0, 0.0, 0.0, 0.0, 0.0, 0.0)
    base_nodal = {n.id: z6 for n in solve_nodes}

    # Lập ma trận độ mềm F_mat (3N x 3N) bằng 3N lần giải tĩnh đơn vị tại tâm CM từng tầng
    for j_st in range(n_st):
        lvl_j = j_st + 1
        nid_j, xj, yj = ref_nids[lvl_j]
        # 3 tải tổng quát đơn vị tại tâm CM: (Fx=1 kN), (Fy=1 kN), (Mz=1 kNm)
        # Quy đổi tương đương về nút nid_j: Mz_at_nid = Mz_cm + (x_cm - xj)*Fy - (y_cm - yj)*Fx
        unit_cases = [
            (1.0, 0.0, -(y_cm - yj)),  # Fx=1 tại CM
            (0.0, 1.0, +(x_cm - xj)),  # Fy=1 tại CM
            (0.0, 0.0, 1.0),           # Mz=1 tại CM
        ]
        for comp_idx, (fx_u, fy_u, mz_u) in enumerate(unit_cases):
            n_ld = dict(base_nodal)
            n_ld[nid_j] = (fx_u, fy_u, 0.0, 0.0, 0.0, mz_u)
            sol_u = solve_space_frame_3d(
                nodes=solve_nodes,
                members=members_cracked,
                nodal_loads=n_ld,
                member_udls={},
                combo_code=f"MODAL-U{lvl_j}-{comp_idx}",
                member_point_loads={},
                diaphragm_levels=lvls_m,
                nodal_springs=nodal_springs,
            )
            col_idx = 3 * j_st + comp_idx
            for i_st in range(n_st):
                ux_i, uy_i, tz_i = _extract_floor_disp(sol_u, i_st + 1)
                F_mat[3 * i_st + 0, col_idx] = ux_i
                F_mat[3 * i_st + 1, col_idx] = uy_i
                F_mat[3 * i_st + 2, col_idx] = tz_i

    # Đối xứng hóa ma trận độ mềm & nghịch đảo lấy ma trận độ cứng ngưng tụ K_lat
    F_sym = 0.5 * (F_mat + F_mat.T)
    K_lat = np.linalg.inv(F_sym)
    K_lat = 0.5 * (K_lat + K_lat.T)

    # Tính Tâm khối lượng (CM) & Tâm cứng (CR) từng tầng từ chuyển vị tương đối khi đặt lực đơn vị tại từng tầng
    cm_cr_rows: List[Dict[str, Any]] = []
    for s_idx in range(n_st):
        c_fx = 3 * s_idx + 0
        c_fy = 3 * s_idx + 1
        c_mz = 3 * s_idx + 2
        th_fx = F_sym[c_mz, c_fx] - (F_sym[3 * (s_idx - 1) + 2, c_fx] if s_idx > 0 else 0.0)
        th_fy = F_sym[c_mz, c_fy] - (F_sym[3 * (s_idx - 1) + 2, c_fy] if s_idx > 0 else 0.0)
        th_mz = F_sym[c_mz, c_mz] - (F_sym[3 * (s_idx - 1) + 2, c_mz] if s_idx > 0 else 0.0)
        if abs(th_mz) > 1e-12:
            y_cr = y_cm + (th_fx / th_mz)
            x_cr = x_cm - (th_fy / th_mz)
        else:
            x_cr, y_cr = x_cm, y_cm
        # Chặn trong phạm vi mặt bằng mở rộng để tránh nhiễu số học
        x_cr = max(xs[0] - 0.5 * W, min(xs[-1] + 0.5 * W, x_cr))
        y_cr = max(ys[0] - 0.5 * L, min(ys[-1] + 0.5 * L, y_cr))
        ex = abs(x_cm - x_cr)
        ey = abs(y_cm - y_cr)
        cm_cr_rows.append(
            {
                "story_name": info.stories[s_idx].name,
                "x_CM_m": round(x_cm, 3),
                "y_CM_m": round(y_cm, 3),
                "x_CR_m": round(x_cr, 3),
                "y_CR_m": round(y_cr, 3),
                "ex_m": round(ex, 3),
                "ey_m": round(ey, 3),
                "ex_pct": round(ex / W * 100.0, 2),
                "ey_pct": round(ey / L * 100.0, 2),
            }
        )

    # Ma trận khối lượng đường chéo M (tấn và tấn·m²)
    m_diag = np.zeros(ndof, dtype=float)
    tot_m_trans = 0.0
    tot_j_rot = 0.0
    for s_idx in range(n_st):
        m_i = max(1.0, float(mass_rows[s_idx]["mass_t"]))
        j_i = m_i * (W * W + L * L) / 12.0
        m_diag[3 * s_idx + 0] = m_i
        m_diag[3 * s_idx + 1] = m_i
        m_diag[3 * s_idx + 2] = j_i
        tot_m_trans += m_i
        tot_j_rot += j_i

    inv_sqrt_m = 1.0 / np.sqrt(m_diag)
    A_eig = (K_lat * inv_sqrt_m[:, None]) * inv_sqrt_m[None, :]
    A_eig = 0.5 * (A_eig + A_eig.T)
    eigvals, eigvecs = np.linalg.eigh(A_eig)

    # Vector ảnh hưởng phương X, Y, Rz
    r_x = np.zeros(ndof, dtype=float)
    r_y = np.zeros(ndof, dtype=float)
    r_rz = np.zeros(ndof, dtype=float)
    for s_idx in range(n_st):
        r_x[3 * s_idx + 0] = 1.0
        r_y[3 * s_idx + 1] = 1.0
        r_rz[3 * s_idx + 2] = 1.0

    modes: List[Dict[str, Any]] = []
    cum_ux, cum_uy, cum_rz = 0.0, 0.0, 0.0
    best_x = (-1.0, None, None)
    best_y = (-1.0, None, None)

    for k in range(ndof):
        lam_k = float(eigvals[k])
        if lam_k <= 1e-9:
            continue
        omega_k = math.sqrt(lam_k)
        T_k = (2.0 * math.pi) / omega_k
        f_k = 1.0 / T_k
        phi_k = inv_sqrt_m * eigvecs[:, k]

        # Hệ số tham gia dạng dao động Gamma = Phi^T * M * r (do Phi đã chuẩn hóa Phi^T*M*Phi = 1)
        g_x = float(np.dot(phi_k, m_diag * r_x))
        g_y = float(np.dot(phi_k, m_diag * r_y))
        g_rz = float(np.dot(phi_k, m_diag * r_rz))

        pct_x = (g_x * g_x) / max(tot_m_trans, 1e-6) * 100.0
        pct_y = (g_y * g_y) / max(tot_m_trans, 1e-6) * 100.0
        pct_rz = (g_rz * g_rz) / max(tot_j_rot, 1e-6) * 100.0
        cum_ux += pct_x
        cum_uy += pct_y
        cum_rz += pct_rz

        if pct_x >= pct_y and pct_x >= pct_rz:
            dom = "Tịnh tiến X"
        elif pct_y >= pct_x and pct_y >= pct_rz:
            dom = "Tịnh tiến Y"
        else:
            dom = "Xoắn Z (Rz)"

        phi_x_st = [round(float(phi_k[3 * s + 0]), 5) for s in range(n_st)]
        phi_y_st = [round(float(phi_k[3 * s + 1]), 5) for s in range(n_st)]
        if pct_x > best_x[0]:
            best_x = (pct_x, T_k, phi_x_st)
        if pct_y > best_y[0]:
            best_y = (pct_y, T_k, phi_y_st)

        modes.append(
            {
                "mode": len(modes) + 1,
                "T_s": round(T_k, 4),
                "freq_Hz": round(f_k, 3),
                "omega_rad_s": round(omega_k, 2),
                "UX_pct": round(pct_x, 2),
                "UY_pct": round(pct_y, 2),
                "RZ_pct": round(pct_rz, 2),
                "Sum_UX_pct": round(min(100.0, cum_ux), 2),
                "Sum_UY_pct": round(min(100.0, cum_uy), 2),
                "Sum_RZ_pct": round(min(100.0, cum_rz), 2),
                "dominant": dom,
                "phi_x": phi_x_st,
                "phi_y": phi_y_st,
            }
        )

    return {
        "ok": bool(modes),
        "n_modes": len(modes),
        "T1_s": modes[0]["T_s"] if modes else 0.0,
        "T2_s": modes[1]["T_s"] if len(modes) > 1 else 0.0,
        "T3_s": modes[2]["T_s"] if len(modes) > 2 else 0.0,
        "T1_X_s": round(best_x[1], 4) if best_x[1] is not None else 0.0,
        "T1_Y_s": round(best_y[1], 4) if best_y[1] is not None else 0.0,
        "phi1_X": best_x[2],
        "phi1_Y": best_y[2],
        "sum_UX_pct": round(min(100.0, cum_ux), 2),
        "sum_UY_pct": round(min(100.0, cum_uy), 2),
        "sum_RZ_pct": round(min(100.0, cum_rz), 2),
        "modes": modes,
        "cm_cr_rows": cm_cr_rows,
    }


def evaluate_seismic_drift_and_pdelta(
    story_names: List[str],
    story_heights_m: List[float],
    elastic_drifts_mm: List[float],
    story_weights_kN: List[float],
    story_shears_kN: List[float],
    q_factor: float = 3.0,
    nu_factor: float = 0.50,
    drift_limit_ratio: float = 0.005,
    pdelta_drifts_mm: Optional[List[float]] = None,
) -> Dict[str, Any]:
    """
    Kiểm tra chuyển vị lệch tầng động đất (TCVN 9386:2012 §4.4.3.2: d_r * nu <= [0.005..0.010]*h)
    và Hệ số nhạy hiệu ứng bậc 2 P-Delta (§4.4.2.2: theta = P_tot * d_r / (V_tot * h)).
    """
    n = min(len(story_names), len(story_heights_m), len(elastic_drifts_mm))
    rows: List[Dict[str, Any]] = []
    max_dr_nu_ratio = 0.0
    max_theta = 0.0
    all_drift_ok = True
    all_pdelta_ok = True

    # Cộng dồn trọng lượng trọng lực P_tot từ mái xuống tầng đang xét
    p_tot_list = [0.0] * n
    run_p = 0.0
    for i in range(n - 1, -1, -1):
        run_p += float(story_weights_kN[i]) if i < len(story_weights_kN) else 0.0
        p_tot_list[i] = run_p

    for i in range(n):
        h_m = max(1.5, float(story_heights_m[i]))
        h_mm = h_m * 1000.0
        d_el = max(0.0, float(elastic_drifts_mm[i]))
        d_el_pd = (
            max(0.0, float(pdelta_drifts_mm[i]))
            if (pdelta_drifts_mm is not None and i < len(pdelta_drifts_mm))
            else d_el
        )
        # TCVN 9386:2012 §4.3.4: chuyển vị thiết kế d_r = q_d * d_e (q_d = q)
        d_r = q_factor * d_el
        d_r_pd = q_factor * d_el_pd
        dr_nu = d_r * nu_factor
        lim_mm = drift_limit_ratio * h_mm
        d_ok = dr_nu <= lim_mm + 1e-4
        ratio_h = dr_nu / h_mm
        max_dr_nu_ratio = max(max_dr_nu_ratio, ratio_h)

        v_tot = max(1e-3, abs(float(story_shears_kN[i])) if i < len(story_shears_kN) else 0.0)
        p_tot = p_tot_list[i]
        # TCVN 9386:2012 §4.4.2.2: hiệu ứng P-Delta dùng chuyển vị lệch tầng trung bình tâm sàn (không dính xoắn mép)
        theta = (p_tot * (d_r_pd / 1000.0)) / (v_tot * h_m) if v_tot > 0.1 else 0.0
        max_theta = max(max_theta, theta)
        if theta <= 0.10:
            pd_status = "ĐẠT (Bỏ qua P-Δ, θ ≤ 0.10)"
            pd_ok = True
        elif theta <= 0.20:
            amp = 1.0 / max(1.0 - theta, 0.5)
            pd_status = f"LƯU Ý (Nhân ×{amp:.2f}, 0.10 < θ ≤ 0.20)"
            pd_ok = True
        else:
            pd_status = "KHÔNG ĐẠT (θ > 0.20 — tăng độ cứng khung)"
            pd_ok = False

        all_drift_ok = all_drift_ok and d_ok
        all_pdelta_ok = all_pdelta_ok and pd_ok
        rows.append(
            {
                "story_name": story_names[i],
                "height_m": round(h_m, 2),
                "d_el_mm": round(d_el, 2),
                "d_r_mm": round(d_r, 2),
                "dr_nu_mm": round(dr_nu, 2),
                "limit_mm": round(lim_mm, 2),
                "drift_ok": d_ok,
                "P_tot_kN": round(p_tot, 1),
                "V_tot_kN": round(v_tot, 1),
                "theta": round(theta, 4),
                "pdelta_ok": pd_ok,
                "pdelta_note": pd_status,
            }
        )

    return {
        "rows": rows,
        "max_dr_nu_ratio": round(max_dr_nu_ratio, 5),
        "limit_ratio": drift_limit_ratio,
        "drift_ok": all_drift_ok,
        "max_theta": round(max_theta, 4),
        "pdelta_ok": all_pdelta_ok,
        "pdelta_amp_factor": round(1.0 / (1.0 - max_theta), 3) if (0.10 < max_theta <= 0.20) else 1.0,
    }


def evaluate_capacity_design_dcm(
    info: ProjectInfo,
    beam_results: List[Dict[str, Any]],
    column_results: List[Dict[str, Any]],
    full_res: Any = None,
) -> Dict[str, Any]:
    """
    Kiểm tra thiết kế kháng chấn theo năng lực cấp dẻo DCM (Chương 5 — TCVN 9386:2012):
    1. Tỷ số lực nén quy đổi cột nu_d = N_Ed / (R_b * b * h) <= 0.65 (§5.4.3.2.1 — dùng lực dọc tổ hợp động đất EQ nếu có).
    2. Điều kiện Cột khỏe – Dầm yếu tại nút khung: ΣM_Rc >= 1.3 * ΣM_Rb (§5.2.3.3 — phân biệt nút biên 1 đầu dầm & nút giữa M- + M+).
    """
    from config.materials import get_concrete, get_rebar
    from core.design.advanced_tcvn_checks import check_column_biaxial_tcvn5574

    conc = get_concrete(info.materials.concrete_grade)
    rebar = get_rebar(info.materials.main_rebar_grade)
    Rb, Rs = float(conc.Rb), float(rebar.Rs)

    # Trích lực dọc thực tế trong tổ hợp động đất EQ (nếu full_res có lời giải EQ)
    eq_n_max_by_cid: Dict[str, float] = {}
    eq_n_min_by_cid: Dict[str, float] = {}
    if full_res is not None:
        sf_m = getattr(full_res, "space_frame_model", None) or {}
        sols_3d = sf_m.get("combo_solutions") or {}
        for code_k, sol_k in sols_3d.items():
            if not str(code_k).startswith("EQ-"):
                continue
            for cid_k, mf_k in (getattr(sol_k, "member_forces", None) or {}).items():
                nv = float(getattr(mf_k, "N_max_comp_kN", 0.0) or 0.0)
                eq_n_max_by_cid[cid_k] = max(eq_n_max_by_cid.get(cid_k, -1e9), nv)
                eq_n_min_by_cid[cid_k] = min(eq_n_min_by_cid.get(cid_k, 1e9), nv)
        if not eq_n_max_by_cid:
            for bun in (getattr(full_res, "frame_bundles", None) or {}).values():
                for code_k, sol_k in (getattr(bun, "solutions", None) or {}).items():
                    if not str(code_k).startswith("EQ-"):
                        continue
                    for cid_k, mf_k in (getattr(sol_k, "member_forces", None) or {}).items():
                        nv = float(getattr(mf_k, "N_max_comp_kN", 0.0) or 0.0)
                        eq_n_max_by_cid[cid_k] = max(eq_n_max_by_cid.get(cid_k, -1e9), nv)
                        eq_n_min_by_cid[cid_k] = min(eq_n_min_by_cid.get(cid_k, 1e9), nv)

    # 1. Kiểm tra nu_d <= 0.65 trên toàn bộ cột
    nu_rows: List[Dict[str, Any]] = []
    col_mr_map: Dict[Tuple[str, str], Tuple[float, float]] = {}  # (story, axis) -> (M_ux, M_uy)
    nu_fail_cnt = 0
    for c in column_results or []:
        b_mm = float(c.get("b_mm", 200) or 200)
        h_mm = float(c.get("h_mm", 300) or 300)
        cid_c = str(c.get("col_id", "") or "")
        n_uls = float(c.get("N_design_kN", 0.0) or 0.0)
        n_ed_nu = eq_n_max_by_cid.get(cid_c, float(c.get("N_eq_kN", n_uls) or n_uls))
        n_ed_mr = eq_n_min_by_cid.get(cid_c, n_ed_nu)
        nu_d = round((max(0.0, n_ed_nu) * 1000.0) / max(Rb * b_mm * h_mm, 1.0), 3)
        ok_nu = nu_d <= 0.65 + 1e-4
        if not ok_nu:
            nu_fail_cnt += 1
        c_eval = dict(c)
        c_eval["N_design_kN"] = n_ed_mr
        bx = check_column_biaxial_tcvn5574(c_eval, info.materials.concrete_grade, info.materials.main_rebar_grade)
        mux = float(bx.get("Mux_N_kNm", 0.0) or 0.0)
        muy = float(bx.get("Muy_N_kNm", 0.0) or 0.0)
        col_mr_map[(str(c.get("story_name", "")), str(c.get("axis_label", "")))] = (mux, muy)
        nu_rows.append(
            {
                "col_id": cid_c,
                "story_name": c.get("story_name", ""),
                "section": f"{int(b_mm)}×{int(h_mm)}",
                "N_d_kN": round(n_ed_nu, 1),
                "nu_d": nu_d,
                "ok": ok_nu,
                "Mux_kNm": round(mux, 1),
                "Muy_kNm": round(muy, 1),
            }
        )

    # 2. Tính khả năng chịu uốn M_Rb- (trên) & M_Rb+ (dưới) của dầm tại đầu gối theo cốt thép thực tế
    beam_mr_by_story_dir: Dict[Tuple[str, str], List[Tuple[float, float]]] = {}
    for b in beam_results or []:
        if str(b.get("beam_type", "")) == "Dầm phụ":
            continue
        b_mm = float(b.get("b_mm", 200) or 200)
        h_mm = float(b.get("h_mm", 400) or 400)
        h0 = max(120.0, h_mm - 43.0)
        tl = b.get("top_left") or {}
        tr = b.get("top_right") or {}
        bm = b.get("bot_mid") or {}
        as_sup = max(float(tl.get("As_prov_mm2", 0.0) or 0.0), float(tr.get("As_prov_mm2", 0.0) or 0.0))
        # Lớp dưới vào gối lấy thép chạy suốt (main_count * area) hoặc As_prov nếu không tách add
        _b_mc = int(bm.get("main_count", 0) or 0)
        _b_md = int(bm.get("main_diam_mm", 0) or 0)
        as_bot_sup = (_b_mc * math.pi * (_b_md ** 2) / 4.0) if (_b_mc > 0 and _b_md > 0) else float(bm.get("As_prov_mm2", 0.0) or 0.0)
        def _mrd(as_v: float) -> float:
            if as_v <= 1.0:
                return 0.0
            x = min(0.5 * h0, (Rs * as_v) / max(Rb * b_mm, 1.0))
            return (Rs * as_v * (h0 - 0.5 * x)) / 1e6

        m_top = _mrd(as_sup)
        m_bot = _mrd(as_bot_sup)
        bdir = "X" if str(b.get("beam_type", "")) == "Dầm chính" else "Y"
        beam_mr_by_story_dir.setdefault((str(b.get("story_name", "")), bdir), []).append((m_top, m_bot))

    # Kiểm tra nút theo đúng số đầu dầm thực tế tại nút biên (1 đầu) vs nút giữa (2 đầu: M- trái + M+ phải) (§5.2.3.3)
    x_lbls = list(info.grid.x_labels or [])
    y_lbls = list(info.grid.y_labels or [])
    scwb_rows: List[Dict[str, Any]] = []
    scwb_fail_cnt = 0
    story_names = [s.name for s in info.stories]
    for s_idx in range(max(0, len(story_names) - 1)):
        st_lo = story_names[s_idx]
        st_hi = story_names[s_idx + 1]
        for bdir in ("X", "Y"):
            m_b_list = beam_mr_by_story_dir.get((st_lo, bdir), [])
            if not m_b_list:
                continue
            m_top_max = max(p[0] for p in m_b_list)
            m_bot_max = max(p[1] for p in m_b_list)
            n_spans_dir = len(info.grid.x_spans_m) if bdir == "X" else len(info.grid.y_spans_m)
            worst_ratio = 99.0
            worst_ax = ""
            worst_sum_mrc = 0.0
            worst_sum_mrb = 0.0
            for ax in sorted({k[1] for k in col_mr_map if k[0] == st_lo}):
                parts = str(ax).split("-", 1)
                xl_c = parts[0] if len(parts) == 2 else ""
                yl_c = parts[1] if len(parts) == 2 else ""
                if bdir == "X":
                    is_edge = (n_spans_dir < 2) or (not x_lbls) or (xl_c in (x_lbls[0], x_lbls[-1]))
                else:
                    is_edge = (n_spans_dir < 2) or (not y_lbls) or (yl_c in (y_lbls[0], y_lbls[-1]))
                sum_mrb_ax = max(m_top_max, m_bot_max) if is_edge else (m_top_max + m_bot_max)
                m_lo = col_mr_map.get((st_lo, ax), (0.0, 0.0))[0 if bdir == "X" else 1]
                m_hi = col_mr_map.get((st_hi, ax), (0.0, 0.0))[0 if bdir == "X" else 1]
                s_mrc = m_lo + m_hi
                r_val = s_mrc / max(sum_mrb_ax, 1e-3)
                if r_val < worst_ratio:
                    worst_ratio = r_val
                    worst_ax = ax
                    worst_sum_mrc = s_mrc
                    worst_sum_mrb = sum_mrb_ax
            ok_scwb = worst_ratio >= 1.30 - 1e-3
            if not ok_scwb:
                scwb_fail_cnt += 1
            scwb_rows.append(
                {
                    "story_name": st_lo,
                    "direction": bdir,
                    "axis_id": worst_ax,
                    "sum_MRc_kNm": round(worst_sum_mrc, 1),
                    "sum_MRb_kNm": round(worst_sum_mrb, 1),
                    "ratio": round(worst_ratio, 2),
                    "ok": ok_scwb,
                    "status": "✅ ĐẠT (≥ 1.30)" if ok_scwb else "⚠️ CẦN TĂNG CỘT (< 1.30)",
                }
            )

    return {
        "nu_rows": nu_rows,
        "nu_fail_count": nu_fail_cnt,
        "max_nu_d": round(max((r["nu_d"] for r in nu_rows), default=0.0), 3),
        "scwb_rows": scwb_rows,
        "scwb_fail_count": scwb_fail_cnt,
        "min_scwb_ratio": round(min((r["ratio"] for r in scwb_rows), default=2.0), 2),
        "all_ok": (nu_fail_cnt == 0) and (scwb_fail_cnt == 0),
    }
