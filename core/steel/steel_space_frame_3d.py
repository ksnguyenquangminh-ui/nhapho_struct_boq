"""Bộ giải FEM Khung thép Không gian 3D (6 DOF/nút) & So sánh 2D–3D chi tiết cho Khung Zamil và Nhà phố Khung thép."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

from core.analysis.space_frame_solver_3d import FrameNode3D, _local_axes_3d, _transformation_3d
from core.steel.townhouse_fem import run_steel_townhouse_fem
from core.steel.zamil_fem import run_zamil_fem_analysis
from core.steel.zamil_geometry import ISectionProps, calc_i_section_props
from models.project_model import ProjectInfo
from models.steel_townhouse_model import SteelTownhouseConfig
from models.steel_zamil_model import SteelZamilConfig


@dataclass
class SteelMember3D:
    id: str
    group: str                 # "column" | "rafter" | "main_beam" | "tie_beam" | "strut" | "brace"
    label: str
    node_i: int
    node_j: int
    A_m2: float
    Iy_m4: float               # Quán tính uốn trong mặt phẳng x'-z' (quanh trục y' — trục mạnh)
    Iz_m4: float               # Quán tính uốn trong mặt phẳng x'-y' (quanh trục z' — trục yếu)
    J_m4: float                # Độ cứng xoắn St. Venant
    E_MPa: float = 206000.0
    nu: float = 0.30
    frame_idx: int = 0         # Số thứ tự khung (Zamil) hoặc tầng (Nhà phố)
    wall_face: str = ""        # "wall_D" | "wall_E" | "roof_H" | "roof_J" | ""
    span_side: str = ""        # "left" | "right" | "edge" | "mid" | ""
    design_group: str = ""     # Mã nhóm đồng bộ với Bước 4: "C1_L" | "C1_R" | "C2" | "R1_L" | "R2_L" | "R2_R" | "R1_R"

    @property
    def E_kN_m2(self) -> float:
        return self.E_MPa * 1000.0

    @property
    def G_kN_m2(self) -> float:
        return self.E_kN_m2 / (2.0 * (1.0 + self.nu))


def _section_to_3d_props(sec: ISectionProps, is_box: bool = False) -> Tuple[float, float, float, float]:
    """Chuyển đặc trưng ISectionProps sang (A_m2, Iy_m4_strong, Iz_m4_weak, J_m4)."""
    A = sec.area_cm2 * 1e-4
    Iy = sec.Ix_cm4 * 1e-8
    Iz = sec.Iy_cm4 * 1e-8
    if is_box:
        h = sec.h_mm / 1000.0
        b = sec.bf_mm / 1000.0
        t = sec.tw_mm / 1000.0
        J = (2.0 * ((h - t) ** 2) * ((b - t) ** 2) * t) / max((h - t) + (b - t), 1e-6)
    else:
        bf = sec.bf_mm / 1000.0
        tf = sec.tf_mm / 1000.0
        hw = sec.hw_mm / 1000.0
        tw = sec.tw_mm / 1000.0
        J = (2.0 * bf * (tf ** 3) + hw * (tw ** 3)) / 3.0
    return A, Iy, Iz, max(J, 1e-9)


def _local_stiffness_3d_rhr(E: float, G: float, A: float, Iy: float, Iz: float, J: float, L: float) -> np.ndarray:
    """Ma trận độ cứng địa phương 12x12 theo quy tắc bàn tay phải (ry = -du_z/dx, rz = +du_y/dx)."""
    k = np.zeros((12, 12), dtype=float)
    L2 = L * L
    L3 = L2 * L

    ea = E * A / L
    gj = G * J / L
    k[0, 0] = k[6, 6] = ea
    k[0, 6] = k[6, 0] = -ea
    k[3, 3] = k[9, 9] = gj
    k[3, 9] = k[9, 3] = -gj

    eiz = E * Iz
    k[1, 1] = k[7, 7] = 12.0 * eiz / L3
    k[1, 7] = k[7, 1] = -12.0 * eiz / L3
    k[1, 5] = k[5, 1] = k[1, 11] = k[11, 1] = 6.0 * eiz / L2
    k[7, 5] = k[5, 7] = k[7, 11] = k[11, 7] = -6.0 * eiz / L2
    k[5, 5] = k[11, 11] = 4.0 * eiz / L
    k[5, 11] = k[11, 5] = 2.0 * eiz / L

    eiy = E * Iy
    k[2, 2] = k[8, 8] = 12.0 * eiy / L3
    k[2, 8] = k[8, 2] = -12.0 * eiy / L3
    k[2, 4] = k[4, 2] = k[2, 10] = k[10, 2] = -6.0 * eiy / L2
    k[8, 4] = k[4, 8] = k[8, 10] = k[10, 8] = 6.0 * eiy / L2
    k[4, 4] = k[10, 10] = 4.0 * eiy / L
    k[4, 10] = k[10, 4] = 2.0 * eiy / L
    return k


def _pct_diff(v2d: float, v3d: float) -> float:
    denom = max(abs(float(v2d)), 1e-6)
    if abs(float(v2d)) < 1e-4:
        return 0.0
    return round(((float(v3d) - float(v2d)) / denom) * 100.0, 1)


def _truss_pin_ended_stiffness_3d(E: float, A: float, L: float) -> np.ndarray:
    """Ma trận độ cứng 12x12 giải phóng khớp 2 đầu (chỉ chịu dọc trục EA/L) cho thanh giằng chữ X."""
    k = np.zeros((12, 12), dtype=float)
    ea = E * A / L
    k[0, 0] = k[6, 6] = ea
    k[0, 6] = k[6, 0] = -ea
    return k


def solve_steel_space_frame_3d_batch(
    nodes: List[FrameNode3D],
    members: List[SteelMember3D],
    cases_loads: Dict[str, Tuple[Dict[str, Tuple[float, float, float]], Dict[int, Tuple[float, float, float, float, float, float]]]],
    inactive_member_ids: Optional[set[str]] = None,
) -> Dict[str, Dict[str, Any]]:
    """Giải đồng thời nhiều trường hợp tải cơ bản cho khung không gian 3D (6 DOF/nút, 1 lần phân tích K_ff)."""
    n_nodes = len(nodes)
    n_dof = 6 * n_nodes
    case_names = list(cases_loads.keys())
    n_cases = len(case_names)

    K = np.zeros((n_dof, n_dof), dtype=float)
    F_mat = np.zeros((n_dof, n_cases), dtype=float)
    applied_totals = {cn: [0.0, 0.0, 0.0] for cn in case_names}

    inactive = inactive_member_ids or set()
    elem_cache = []
    for m in members:
        ni, nj = nodes[m.node_i], nodes[m.node_j]
        L, R = _local_axes_3d(ni, nj)
        T = _transformation_3d(R)
        if m.id in inactive:
            k_loc = _truss_pin_ended_stiffness_3d(m.E_kN_m2 * 1e-7, m.A_m2, L)
        elif m.group == "brace":
            k_loc = _truss_pin_ended_stiffness_3d(m.E_kN_m2, m.A_m2, L)
        else:
            k_loc = _local_stiffness_3d_rhr(m.E_kN_m2, m.G_kN_m2, m.A_m2, m.Iy_m4, m.Iz_m4, m.J_m4, L)
        k_glob = T.T @ k_loc @ T
        dofs = [6 * m.node_i + d for d in range(6)] + [6 * m.node_j + d for d in range(6)]
        K[np.ix_(dofs, dofs)] += k_glob
        elem_cache.append((m, L, R, T, k_loc, dofs))

    elem_feq_by_case: Dict[str, Dict[str, Tuple[np.ndarray, float, float]]] = {cn: {} for cn in case_names}
    for c_idx, cn in enumerate(case_names):
        m_loads, n_loads = cases_loads[cn]
        for nid, f6 in n_loads.items():
            for d in range(6):
                F_mat[6 * nid + d, c_idx] += float(f6[d])
            applied_totals[cn][0] += float(f6[0])
            applied_totals[cn][1] += float(f6[1])
            applied_totals[cn][2] += float(f6[2])

        for m, L, R, T, _, dofs in elem_cache:
            w_glob = m_loads.get(m.id)
            if w_glob is None or (abs(w_glob[0]) + abs(w_glob[1]) + abs(w_glob[2])) < 1e-12:
                elem_feq_by_case[cn][m.id] = (np.zeros(12, dtype=float), 0.0, 0.0)
                continue
            wg = np.array(w_glob, dtype=float)
            applied_totals[cn][0] += wg[0] * L
            applied_totals[cn][1] += wg[1] * L
            applied_totals[cn][2] += wg[2] * L

            wl = R @ wg
            qx, qy, qz = float(wl[0]), float(wl[1]), float(wl[2])
            f_eq = np.array(
                [
                    qx * L / 2.0, qy * L / 2.0, qz * L / 2.0, 0.0, -qz * (L ** 2) / 12.0, qy * (L ** 2) / 12.0,
                    qx * L / 2.0, qy * L / 2.0, qz * L / 2.0, 0.0, qz * (L ** 2) / 12.0, -qy * (L ** 2) / 12.0,
                ],
                dtype=float,
            )
            F_mat[dofs, c_idx] += T.T @ f_eq
            elem_feq_by_case[cn][m.id] = (f_eq, qy, qz)

    free_dofs = [6 * n.id + d for n in nodes for d, is_fix in enumerate(n.restraints) if not is_fix]
    U_mat = np.zeros((n_dof, n_cases), dtype=float)
    if free_dofs and n_cases > 0:
        U_mat[free_dofs, :] = np.linalg.solve(K[np.ix_(free_dofs, free_dofs)], F_mat[free_dofs, :])

    R_mat = K @ U_mat - F_mat

    out: Dict[str, Dict[str, Any]] = {}
    for c_idx, cn in enumerate(case_names):
        U = U_mat[:, c_idx]
        R_v = R_mat[:, c_idx]
        disp = {n.id: tuple(float(U[6 * n.id + d]) for d in range(6)) for n in nodes}
        reac = {n.id: tuple(float(R_v[6 * n.id + d]) for d in range(6)) for n in nodes if any(n.restraints)}

        m_forces: Dict[str, Dict[str, float]] = {}
        for m, L, _, T, k_loc, dofs in elem_cache:
            f_eq, qy, qz = elem_feq_by_case[cn][m.id]
            f_loc = k_loc @ (T @ U[dofs]) - f_eq
            n_i, n_j = float(f_loc[0]), float(-f_loc[6])
            vy_i, vy_j = float(f_loc[1]), float(-f_loc[7])
            vz_i, vz_j = float(f_loc[2]), float(-f_loc[8])
            t_val = float(f_loc[3])
            my_i, my_j = float(f_loc[4]), float(-f_loc[10])
            my_mid = 0.5 * (my_i + my_j) - qz * (L ** 2) / 8.0
            mz_i, mz_j = float(-f_loc[5]), float(f_loc[11])
            mz_mid = 0.5 * (mz_i + mz_j) - qy * (L ** 2) / 8.0

            m_forces[m.id] = {
                "N_i": n_i, "N_j": n_j,
                "Vy_i": vy_i, "Vy_j": vy_j,
                "Vz_i": vz_i, "Vz_j": vz_j,
                "T": t_val,
                "My_i": my_i, "My_j": my_j, "My_mid": float(my_mid),
                "Mz_i": mz_i, "Mz_j": mz_j, "Mz_mid": float(mz_mid),
            }

        out[cn] = {
            "displacements": disp,
            "reactions": reac,
            "member_forces": m_forces,
            "applied": tuple(applied_totals[cn]),
        }
    return out


def solve_tension_only_3d_combo(
    nodes: List[FrameNode3D],
    members: List[SteelMember3D],
    m_loads: Dict[str, Tuple[float, float, float]],
    n_loads: Dict[int, Tuple[float, float, float, float, float, float]],
    combo_code: str,
    state: str,
    desc: str,
    max_iter: int = 6,
) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    """Giải lặp phi tuyến Tension-Only cho thanh giằng chữ X (loại bỏ giằng mảnh chịu nén, dồn 100% sang giằng kéo)."""
    brace_ids = {m.id for m in members if m.group == "brace"}
    inactive: set[str] = set()
    sol_raw: Dict[str, Any] = {}
    iters_used = 1
    for it in range(1, max_iter + 1):
        iters_used = it
        sol_raw = solve_steel_space_frame_3d_batch(nodes, members, {combo_code: (m_loads, n_loads)}, inactive_member_ids=inactive)[combo_code]
        # Quy ước nội lực: N_i > 0 là NÉN, N_i < 0 là KÉO -> loại thanh giằng có N_i > +1e-2 kN
        new_inactive = set(inactive)
        for bid in brace_ids:
            ni_val = sol_raw["member_forces"][bid]["N_i"]
            if ni_val > 1e-2:
                new_inactive.add(bid)
        if new_inactive == inactive:
            break
        inactive = new_inactive

    c_res = _combine_3d_cases(
        nodes,
        members,
        {combo_code: sol_raw},
        [{"code": combo_code, "state": state, "desc": desc, "factors": {combo_code: 1.0}}],
    )[combo_code]
    meta = {
        "iterations": iters_used,
        "total_braces": len(brace_ids),
        "active_tension_braces": len(brace_ids) - len(inactive),
        "deactivated_comp_braces": len(inactive),
        "inactive_ids": sorted(inactive),
    }
    return c_res, meta


def _combine_3d_cases(
    nodes: List[FrameNode3D],
    members: List[SteelMember3D],
    basic_pool: Dict[str, Dict[str, Any]],
    combos: List[Dict[str, Any]],
    alias_map: Optional[Dict[str, str]] = None,
) -> Dict[str, Dict[str, Any]]:
    """Siêu vị các trường hợp tải cơ bản 3D thành tổ hợp ULS/SLS, giữ đủ nội lực 2 đầu+giữa để vẽ biểu đồ 3D."""
    res: Dict[str, Dict[str, Any]] = {}
    base_nids = [n.id for n in nodes if any(n.restraints)]

    for c_def in combos:
        code = c_def["code"]
        state = c_def["state"]
        disp = {n.id: [0.0] * 6 for n in nodes}
        reac = {nid: [0.0] * 6 for nid in base_nids}
        mf_acc = {
            m.id: {k: 0.0 for k in ("N_i", "N_j", "Vy_i", "Vy_j", "Vz_i", "Vz_j", "T", "My_i", "My_j", "My_mid", "Mz_i", "Mz_j", "Mz_mid")}
            for m in members
        }
        app = [0.0, 0.0, 0.0]

        for fk, coef in c_def["factors"].items():
            bk = (alias_map or {}).get(fk, fk)
            if bk not in basic_pool:
                continue
            bs = basic_pool[bk]
            for j in range(3):
                app[j] += coef * bs["applied"][j]
            for nid, tup in bs["displacements"].items():
                d_arr = disp[nid]
                for j in range(6):
                    d_arr[j] += coef * tup[j]
            for nid, tup in bs["reactions"].items():
                r_arr = reac[nid]
                for j in range(6):
                    r_arr[j] += coef * tup[j]
            for mid, fd in bs["member_forces"].items():
                acc = mf_acc[mid]
                for k, v in fd.items():
                    acc[k] += coef * v

        sum_r = [sum(reac[nid][j] for nid in base_nids) for j in range(3)]
        eq_errs = [abs(app[j] + sum_r[j]) for j in range(3)]

        m_summary: Dict[str, Dict[str, float]] = {}
        for m in members:
            f = mf_acc[m.id]
            m_summary[m.id] = {
                "N_i": round(f["N_i"], 2), "N_j": round(f["N_j"], 2),
                "Vy_i": round(f["Vy_i"], 2), "Vy_j": round(f["Vy_j"], 2),
                "Vz_i": round(f["Vz_i"], 2), "Vz_j": round(f["Vz_j"], 2),
                "T": round(f["T"], 2),
                "My_i": round(f["My_i"], 2), "My_j": round(f["My_j"], 2), "My_mid": round(f["My_mid"], 2),
                "Mz_i": round(f["Mz_i"], 2), "Mz_j": round(f["Mz_j"], 2), "Mz_mid": round(f["Mz_mid"], 2),
                "N_comp_max": round(max(f["N_i"], f["N_j"]), 2),
                "N_tens_min": round(min(f["N_i"], f["N_j"]), 2),
                "N_abs_max": round(max(abs(f["N_i"]), abs(f["N_j"])), 2),
                "My_max_abs": round(max(abs(f["My_i"]), abs(f["My_j"]), abs(f["My_mid"])), 2),
                "Mz_max_abs": round(max(abs(f["Mz_i"]), abs(f["Mz_j"]), abs(f["Mz_mid"])), 2),
                "V_max_abs": round(max(abs(f["Vy_i"]), abs(f["Vy_j"]), abs(f["Vz_i"]), abs(f["Vz_j"])), 2),
                "T_max_abs": round(abs(f["T"]), 2),
            }

        max_ux_mm = max((abs(disp[n.id][0]) * 1000.0 for n in nodes), default=0.0)
        max_uy_mm = max((abs(disp[n.id][1]) * 1000.0 for n in nodes), default=0.0)
        max_uz_mm = max((abs(disp[n.id][2]) * 1000.0 for n in nodes), default=0.0)

        res[code] = {
            "combo_code": code,
            "state": state,
            "desc": c_def["desc"],
            "displacements": {nid: tuple(v) for nid, v in disp.items()},
            "reactions": {nid: tuple(v) for nid, v in reac.items()},
            "member_forces": m_summary,
            "max_ux_mm": round(max_ux_mm, 2),
            "max_uy_mm": round(max_uy_mm, 2),
            "max_uz_mm": round(max_uz_mm, 2),
            "eq_err_max_kN": float(round(max(eq_errs), 5)),
        }
    return res


def _build_base_reactions_3d_table(nodes: List[FrameNode3D], combo_results: Dict[str, Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Tổng hợp bao phản lực gối 3D 6 thành phần (Rx, Ry, Rz nén/nhổ, Mx, My, Mz) trên các tổ hợp ULS."""
    uls = [c for c in combo_results.values() if c["state"] == "ULS"]
    base_nodes = [n for n in nodes if any(n.restraints)]
    rows: List[Dict[str, Any]] = []
    for n in base_nodes:
        nid = n.id
        rz_vals = [(c["combo_code"], c["reactions"][nid][2]) for c in uls]
        rx_vals = [(c["combo_code"], c["reactions"][nid][0]) for c in uls]
        ry_vals = [(c["combo_code"], c["reactions"][nid][1]) for c in uls]
        mx_vals = [(c["combo_code"], c["reactions"][nid][3]) for c in uls]
        my_vals = [(c["combo_code"], c["reactions"][nid][4]) for c in uls]
        mz_vals = [(c["combo_code"], c["reactions"][nid][5]) for c in uls]
        rz_max = max(rz_vals, key=lambda x: x[1])
        rz_min = min(rz_vals, key=lambda x: x[1])
        rx_m = max(rx_vals, key=lambda x: abs(x[1]))
        ry_m = max(ry_vals, key=lambda x: abs(x[1]))
        mx_m = max(mx_vals, key=lambda x: abs(x[1]))
        my_m = max(my_vals, key=lambda x: abs(x[1]))
        mz_m = max(mz_vals, key=lambda x: abs(x[1]))
        rows.append(
            {
                "node_id": nid,
                "label": n.label or f"Gối {nid}",
                "coords_m": f"({n.x_m:.1f}, {n.y_m:.1f})",
                "Rz_comp_kN": round(rz_max[1], 1),
                "Rz_uplift_kN": round(min(0.0, rz_min[1]), 1),
                "Rx_max_kN": round(rx_m[1], 1),
                "Ry_max_kN": round(ry_m[1], 1),
                "Mx_max_kNm": round(mx_m[1], 1),
                "My_max_kNm": round(my_m[1], 1),
                "Mz_max_kNm": round(mz_m[1], 1),
                "gov_combo": rz_max[0],
            }
        )
    return rows


# ==============================================================================
# 1. GIẢI KHUNG KHÔNG GIAN 3D CHO KHUNG ZAMIL
# ==============================================================================
def run_zamil_space_frame_3d(
    info: ProjectInfo,
    cfg: SteelZamilConfig | None = None,
    fem_2d: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Dựng & giải toàn bộ hệ không gian 3D Khung Zamil (khung vát + chống dọc + giằng chữ X + gió dọc hồi) và đối chiếu 2D–3D."""
    zcfg = cfg or getattr(info, "steel_zamil", None) or SteelZamilConfig()
    f2d = fem_2d or run_zamil_fem_analysis(info, zcfg)
    loads = f2d["loads"]
    geom = loads["geom"]

    L = float(geom["span_m"])
    n_sp = int(geom["num_spans"])
    W = float(geom["total_width_m"])
    He = float(geom["eave_height_m"])
    Hr = float(geom["ridge_height_m"])
    hx = float(geom["haunch_x_m"])
    B = float(zcfg.bay_spacing_m)
    n_bays = max(1, int(zcfg.num_bays))
    n_frames = n_bays + 1
    slope = (Hr - He) / (0.5 * L)
    cos_a = math.cos(math.radians(geom["roof_angle_deg"]))
    sin_a = math.sin(math.radians(geom["roof_angle_deg"]))

    E_MPa = float(geom["material"]["E_MPa"])
    is_fixed = str(zcfg.base_support) == "Ngàm"
    base_rst = (True, True, True, is_fixed, is_fixed, is_fixed)

    s_col_lo = _section_to_3d_props(calc_i_section_props("C1_lo", 0.75 * zcfg.col_h_bot_mm + 0.25 * zcfg.col_h_top_mm, zcfg.col_bf_mm, zcfg.col_tw_mm, zcfg.col_tf_mm))
    s_col_hi = _section_to_3d_props(calc_i_section_props("C1_hi", 0.25 * zcfg.col_h_bot_mm + 0.75 * zcfg.col_h_top_mm, zcfg.col_bf_mm, zcfg.col_tw_mm, zcfg.col_tf_mm))
    s_r1 = _section_to_3d_props(calc_i_section_props("R1", 0.5 * (zcfg.rafter_h_eave_mm + zcfg.rafter_h_mid_mm), zcfg.rafter_bf_mm, zcfg.rafter_tw_mm, zcfg.rafter_tf_mm))
    s_r2 = _section_to_3d_props(calc_i_section_props("R2", 0.5 * (zcfg.rafter_h_mid_mm + zcfg.rafter_h_ridge_mm), zcfg.rafter_bf_mm, zcfg.rafter_tw_mm, zcfg.rafter_tf_mm))
    s_c2 = _section_to_3d_props(calc_i_section_props("C2", zcfg.mid_col_h_mm, zcfg.mid_col_bf_mm, zcfg.mid_col_tw_mm, zcfg.mid_col_tf_mm))
    s_strut = (13.8e-4, 210e-8, 210e-8, 420e-8)
    s_brace = (3.14e-4, 1.5e-8, 1.5e-8, 3.0e-8)

    nodes: List[FrameNode3D] = []
    coord_map: Dict[Tuple[int, int, int], int] = {}

    def _node(x: float, y: float, z: float, lbl: str = "", rst: Tuple[bool, ...] = (False,) * 6) -> int:
        key = (int(round(x * 1000)), int(round(y * 1000)), int(round(z * 1000)))
        if key in coord_map:
            nid = coord_map[key]
            if any(rst):
                nodes[nid].restraints = tuple(nodes[nid].restraints[j] or rst[j] for j in range(6))  # type: ignore
            return nid
        nid = len(nodes)
        nodes.append(FrameNode3D(id=nid, x_m=round(x, 4), y_m=round(y, 4), z_m=round(z, 4), label=lbl, restraints=rst))  # type: ignore
        coord_map[key] = nid
        return nid

    members: List[SteelMember3D] = []
    eave_nodes_by_frame: List[List[int]] = []
    ridge_nodes_by_frame: List[List[int]] = []
    base_nodes_by_frame: List[List[int]] = []

    for fi in range(n_frames):
        y = round(fi * B, 3)
        ft = f"K{fi + 1}"

        n_bl = _node(0.0, y, 0.0, f"{ft}-BL", base_rst)
        n_ml = _node(0.0, y, 0.5 * He)
        n_el = _node(0.0, y, He, f"{ft}-EL")
        members.append(SteelMember3D(f"{ft}-C1L-1", "column", "Cột biên trái", n_bl, n_ml, *s_col_lo, E_MPa=E_MPa, frame_idx=fi, wall_face="wall_D", design_group="C1_L"))
        members.append(SteelMember3D(f"{ft}-C1L-2", "column", "Cột biên trái", n_ml, n_el, *s_col_hi, E_MPa=E_MPa, frame_idx=fi, wall_face="wall_D", design_group="C1_L"))

        n_br = _node(W, y, 0.0, f"{ft}-BR", base_rst)
        n_mr = _node(W, y, 0.5 * He)
        n_er = _node(W, y, He, f"{ft}-ER")
        members.append(SteelMember3D(f"{ft}-C1R-1", "column", "Cột biên phải", n_br, n_mr, *s_col_lo, E_MPa=E_MPa, frame_idx=fi, wall_face="wall_E", design_group="C1_R"))
        members.append(SteelMember3D(f"{ft}-C1R-2", "column", "Cột biên phải", n_mr, n_er, *s_col_hi, E_MPa=E_MPa, frame_idx=fi, wall_face="wall_E", design_group="C1_R"))

        e_list = [n_el]
        b_list = [n_bl]
        if n_sp == 2:
            n_bm = _node(L, y, 0.0, f"{ft}-BM", base_rst)
            n_em = _node(L, y, He, f"{ft}-EM")
            members.append(SteelMember3D(f"{ft}-C2", "column", "Cột giữa C2", n_bm, n_em, *s_c2, E_MPa=E_MPa, frame_idx=fi, design_group="C2"))
            e_list.append(n_em)
            b_list.append(n_bm)
        e_list.append(n_er)
        b_list.append(n_br)
        eave_nodes_by_frame.append(e_list)
        base_nodes_by_frame.append(b_list)

        r_list = []
        for sp_i in range(n_sp):
            x0, xm, x1 = sp_i * L, sp_i * L + 0.5 * L, (sp_i + 1) * L
            zh = He + hx * slope
            na = _node(x0, y, He)
            nhl = _node(x0 + hx, y, zh)
            nr = _node(xm, y, Hr, f"{ft}-R{sp_i + 1}")
            nhr = _node(x1 - hx, y, zh)
            nb = _node(x1, y, He)
            r_list.append(nr)
            members.append(SteelMember3D(f"{ft}-S{sp_i+1}-R1L", "rafter", "Kèo nách trái", na, nhl, *s_r1, E_MPa=E_MPa, frame_idx=fi, wall_face="roof_H", span_side="left", design_group="R1_L"))
            members.append(SteelMember3D(f"{ft}-S{sp_i+1}-R2L", "rafter", "Kèo đỉnh trái", nhl, nr, *s_r2, E_MPa=E_MPa, frame_idx=fi, wall_face="roof_H", span_side="left", design_group="R2_L"))
            members.append(SteelMember3D(f"{ft}-S{sp_i+1}-R2R", "rafter", "Kèo đỉnh phải", nr, nhr, *s_r2, E_MPa=E_MPa, frame_idx=fi, wall_face="roof_J", span_side="right", design_group="R2_R"))
            members.append(SteelMember3D(f"{ft}-S{sp_i+1}-R1R", "rafter", "Kèo nách phải", nhr, nb, *s_r1, E_MPa=E_MPa, frame_idx=fi, wall_face="roof_J", span_side="right", design_group="R1_R"))
        ridge_nodes_by_frame.append(r_list)

    for bi in range(n_bays):
        for k_e in range(len(eave_nodes_by_frame[bi])):
            members.append(SteelMember3D(f"ES-{bi+1}-{k_e+1}", "strut", "Thanh chống dọc vai", eave_nodes_by_frame[bi][k_e], eave_nodes_by_frame[bi + 1][k_e], *s_strut, E_MPa=E_MPa, frame_idx=bi, design_group="STRUT"))
        for k_r in range(len(ridge_nodes_by_frame[bi])):
            members.append(SteelMember3D(f"RS-{bi+1}-{k_r+1}", "strut", "Thanh chống dọc đỉnh", ridge_nodes_by_frame[bi][k_r], ridge_nodes_by_frame[bi + 1][k_r], *s_strut, E_MPa=E_MPa, frame_idx=bi, design_group="STRUT"))

    brace_bays = sorted({0, n_bays - 1} if n_bays >= 2 else {0})
    if n_bays >= 7:
        brace_bays.append(n_bays // 2)
    for bi in brace_bays:
        for side_i, side_tag in [(0, "L"), (-1, "R")]:
            members.append(SteelMember3D(f"BC-{bi+1}-{side_tag}1", "brace", "Giằng cột X", base_nodes_by_frame[bi][side_i], eave_nodes_by_frame[bi + 1][side_i], *s_brace, E_MPa=E_MPa, frame_idx=bi, design_group="BRACE"))
            members.append(SteelMember3D(f"BC-{bi+1}-{side_tag}2", "brace", "Giằng cột X", eave_nodes_by_frame[bi][side_i], base_nodes_by_frame[bi + 1][side_i], *s_brace, E_MPa=E_MPa, frame_idx=bi, design_group="BRACE"))
        for sp_i in range(n_sp):
            e_l0, e_l1 = eave_nodes_by_frame[bi][sp_i], eave_nodes_by_frame[bi + 1][sp_i]
            r_0, r_1 = ridge_nodes_by_frame[bi][sp_i], ridge_nodes_by_frame[bi + 1][sp_i]
            e_r0, e_r1 = eave_nodes_by_frame[bi][sp_i + 1], eave_nodes_by_frame[bi + 1][sp_i + 1]
            members.append(SteelMember3D(f"BR-{bi+1}-S{sp_i+1}-1", "brace", "Giằng mái X", e_l0, r_1, *s_brace, E_MPa=E_MPa, frame_idx=bi, design_group="BRACE"))
            members.append(SteelMember3D(f"BR-{bi+1}-S{sp_i+1}-2", "brace", "Giằng mái X", r_0, e_l1, *s_brace, E_MPa=E_MPa, frame_idx=bi, design_group="BRACE"))
            members.append(SteelMember3D(f"BR-{bi+1}-S{sp_i+1}-3", "brace", "Giằng mái X", r_0, e_r1, *s_brace, E_MPa=E_MPa, frame_idx=bi, design_group="BRACE"))
            members.append(SteelMember3D(f"BR-{bi+1}-S{sp_i+1}-4", "brace", "Giằng mái X", e_r0, r_1, *s_brace, E_MPa=E_MPa, frame_idx=bi, design_group="BRACE"))

    def _build_zamil_3d_case(case_key: str, is_sls: bool) -> Tuple[Dict[str, Tuple[float, float, float]], Dict[int, Tuple[float, float, float, float, float, float]]]:
        ml: Dict[str, Tuple[float, float, float]] = {}
        nl: Dict[int, Tuple[float, float, float, float, float, float]] = {}
        if case_key == "DL":
            qr = loads["dead_load"]["q_roof_k_kN_m" if is_sls else "q_roof_d_kN_m"]
            qc = loads["dead_load"]["q_wall_col_k_kN_m" if is_sls else "q_wall_col_d_kN_m"]
            for m in members:
                trib = 0.5 if m.frame_idx in (0, n_frames - 1) else 1.0
                if m.group == "rafter":
                    ml[m.id] = (0.0, 0.0, -qr * cos_a * trib)
                elif m.group == "column":
                    ml[m.id] = (0.0, 0.0, -qc * trib)
        elif case_key == "LL_FULL":
            ql = loads["live_load"]["q_roof_k_kN_m" if is_sls else "q_roof_d_kN_m"]
            for m in members:
                if m.group == "rafter":
                    trib = 0.5 if m.frame_idx in (0, n_frames - 1) else 1.0
                    ml[m.id] = (0.0, 0.0, -ql * cos_a * trib)
        elif case_key in ("W_UPLIFT_X+", "W_PRESS_X+"):
            w_obj = next(w for w in loads["wind_cases"] if w["case_code"] == case_key)
            qm = w_obj["q_k_kN_m" if is_sls else "q_d_kN_m"]
            for m in members:
                trib = 0.5 if m.frame_idx in (0, n_frames - 1) else 1.0
                if m.wall_face == "wall_D":
                    ml[m.id] = (float(qm["wall_D"]) * trib, 0.0, 0.0)
                elif m.wall_face == "wall_E":
                    ml[m.id] = (-float(qm["wall_E"]) * trib, 0.0, 0.0)
                elif m.wall_face == "roof_H":
                    qh = float(qm["roof_H"]) * trib
                    ml[m.id] = (qh * sin_a, 0.0, -qh * cos_a)
                elif m.wall_face == "roof_J":
                    qj = float(qm["roof_J"]) * trib
                    ml[m.id] = (-qj * sin_a, 0.0, -qj * cos_a)
        elif case_key == "W_LONG_Y+":
            wm = loads["wind_meta"]
            w_base = wm["w_base_k_kN_m2" if is_sls else "w_base_d_kN_m2"]
            gable_area_m2 = W * He + n_sp * 0.5 * L * (Hr - He)
            F_long_top_kN = w_base * 1.20 * (0.55 * gable_area_m2)
            front_nodes = eave_nodes_by_frame[0] + ridge_nodes_by_frame[0]
            back_nodes = eave_nodes_by_frame[-1] + ridge_nodes_by_frame[-1]
            for nid in front_nodes:
                nl[nid] = (0.0, (0.62 * F_long_top_kN) / len(front_nodes), 0.0, 0.0, 0.0, 0.0)
            for nid in back_nodes:
                nl[nid] = (0.0, (0.38 * F_long_top_kN) / len(back_nodes), 0.0, 0.0, 0.0, 0.0)
        return ml, nl

    basic_cases_uls = {k: _build_zamil_3d_case(k, False) for k in ("DL", "LL_FULL", "W_UPLIFT_X+", "W_PRESS_X+", "W_LONG_Y+")}
    basic_cases_sls = {f"{k}_k": _build_zamil_3d_case(k, True) for k in ("DL", "LL_FULL", "W_UPLIFT_X+", "W_PRESS_X+", "W_LONG_Y+")}
    solved_all = solve_steel_space_frame_3d_batch(nodes, members, {**basic_cases_uls, **basic_cases_sls})

    combos_3d = [
        {"code": "ULS-1", "state": "ULS", "desc": "1.0·DL + 1.0·LL (Khung không gian 3D)", "factors": {"DL": 1.0, "LL_FULL": 1.0}},
        {"code": "ULS-3", "state": "ULS", "desc": "1.0·DL + 1.0·W_UPLIFT_X+ (Gió ngang bốc mái 3D)", "factors": {"DL": 1.0, "W_UPLIFT_X+": 1.0}},
        {"code": "ULS-4", "state": "ULS", "desc": "0.9·DL + 1.0·W_UPLIFT_X+ (Kiểm tra nhổ móng 3D)", "factors": {"DL": 0.9, "W_UPLIFT_X+": 1.0}},
        {"code": "ULS-5", "state": "ULS", "desc": "1.0·DL + 1.0·W_PRESS_X+ (Gió ngang hút trong 3D)", "factors": {"DL": 1.0, "W_PRESS_X+": 1.0}},
        {"code": "ULS-LONG", "state": "ULS", "desc": "1.0·DL + 1.0·W_LONG_Y+ (Gió dọc đầu hồi — kiểm tra hệ giằng X!)", "factors": {"DL": 1.0, "W_LONG_Y+": 1.0}},
        {"code": "ULS-3D-COMB", "state": "ULS", "desc": "1.0·DL + 0.9·LL + 0.9·W_PRESS_X+ + 0.3·W_LONG_Y+ (Tác dụng không gian 2 phương)", "factors": {"DL": 1.0, "LL_FULL": 0.9, "W_PRESS_X+": 0.9, "W_LONG_Y+": 0.3}},
        {"code": "SLS-1", "state": "SLS", "desc": "1.0·DL_k + 1.0·LL_k (Độ võng kèo 3D)", "factors": {"DL_k": 1.0, "LL_FULL_k": 1.0}},
        {"code": "SLS-2", "state": "SLS", "desc": "1.0·DL_k + 1.0·W_PRESS_k (Chuyển vị ngang X 3D)", "factors": {"DL_k": 1.0, "W_PRESS_X+_k": 1.0}},
        {"code": "SLS-LONG", "state": "SLS", "desc": "1.0·DL_k + 1.0·W_LONG_k (Chuyển vị dọc nhà Y 3D)", "factors": {"DL_k": 1.0, "W_LONG_Y+_k": 1.0}},
    ]
    combo_results = _combine_3d_cases(nodes, members, solved_all, combos_3d)

    # Giải lại chính xác bằng bộ giải phi tuyến Tension-Only cho các tổ hợp có gió dọc đầu hồi (ULS-LONG, SLS-LONG, ULS-3D-COMB)
    def _merge_loads_for_factors(factors: Dict[str, float]) -> Tuple[Dict[str, Tuple[float, float, float]], Dict[int, Tuple[float, float, float, float, float, float]]]:
        pool_raw = {**basic_cases_uls, **basic_cases_sls}
        ml_out: Dict[str, List[float]] = {}
        nl_out: Dict[int, List[float]] = {}
        for fk, cf in factors.items():
            if fk not in pool_raw:
                continue
            m_l, n_l = pool_raw[fk]
            for mid, vec in m_l.items():
                acc = ml_out.setdefault(mid, [0.0, 0.0, 0.0])
                for j in range(3):
                    acc[j] += cf * vec[j]
            for nid, vec6 in n_l.items():
                acc6 = nl_out.setdefault(nid, [0.0] * 6)
                for j in range(6):
                    acc6[j] += cf * vec6[j]
        return (
            {k: (v[0], v[1], v[2]) for k, v in ml_out.items()},
            {k: tuple(v) for k, v in nl_out.items()},  # type: ignore
        )

    tension_only_meta: Dict[str, Any] = {"iterations": 1, "total_braces": 0, "active_tension_braces": 0, "deactivated_comp_braces": 0}
    for c_def in combos_3d:
        if c_def["code"] in ("ULS-LONG", "SLS-LONG", "ULS-3D-COMB"):
            ml_c, nl_c = _merge_loads_for_factors(c_def["factors"])
            c_nl, meta_nl = solve_tension_only_3d_combo(nodes, members, ml_c, nl_c, c_def["code"], c_def["state"], c_def["desc"])
            combo_results[c_def["code"]] = c_nl
            if c_def["code"] == "ULS-LONG":
                tension_only_meta = meta_nl

    uls_list = [v for v in combo_results.values() if v["state"] == "ULS"]

    # Bao nội lực 3D theo nhóm cấu kiện của khung giữa điển hình (phục vụ Bước 4 & so sánh 2D vs 3D)
    mid_fi = n_frames // 2
    mid_mems = [m for m in members if m.frame_idx == mid_fi and m.group in ("column", "rafter")]
    group_env_3d: Dict[str, Dict[str, Any]] = {}
    for m in mid_mems:
        dg = m.design_group
        if dg not in group_env_3d:
            group_env_3d[dg] = {"design_group": dg, "label": m.label, "M_max_abs_kNm": 0.0, "Mz_out_max_kNm": 0.0, "V_max_abs_kN": 0.0, "N_comp_max_kN": 0.0, "N_tens_min_kN": 0.0, "T_max_kNm": 0.0, "gov_combo": "ULS-1"}
        rec = group_env_3d[dg]
        for cr in uls_list:
            f = cr["member_forces"][m.id]
            if f["My_max_abs"] > rec["M_max_abs_kNm"]:
                rec["M_max_abs_kNm"] = f["My_max_abs"]
                rec["gov_combo"] = cr["combo_code"]
            rec["Mz_out_max_kNm"] = max(rec["Mz_out_max_kNm"], f["Mz_max_abs"])
            rec["V_max_abs_kN"] = max(rec["V_max_abs_kN"], f["V_max_abs"])
            rec["N_comp_max_kN"] = max(rec["N_comp_max_kN"], f["N_comp_max"])
            rec["N_tens_min_kN"] = min(rec["N_tens_min_kN"], f["N_tens_min"])
            rec["T_max_kNm"] = max(rec["T_max_kNm"], f["T_max_abs"])

    base_reac_3d = _build_base_reactions_3d_table(nodes, combo_results)
    # Phản lực bao chân cột khung giữa 3D
    mid_base_nids = set(base_nodes_by_frame[mid_fi])
    mid_base_3d = [r for r in base_reac_3d if r["node_id"] in mid_base_nids] or base_reac_3d

    m3d_max = max((r["M_max_abs_kNm"] for r in group_env_3d.values()), default=0.0)
    t3d_max = max((r["T_max_kNm"] for r in group_env_3d.values()), default=0.0)
    brace_mems = [m for m in members if m.group == "brace"]
    brace_n_max = max((abs(min(0.0, combo_results["ULS-LONG"]["member_forces"][m.id]["N_i"])) for m in brace_mems), default=0.0)
    # Kiểm tra ứng suất kéo thanh giằng Ø20 (A=3.14 cm2, f=210 MPa thép tròn CT3/CB240)
    brace_cap_kN = round((314.0 * 210.0) / 1e3, 1)
    brace_dc = round(brace_n_max / max(brace_cap_kN, 1.0), 3)
    drift_x_3d = combo_results["SLS-2"]["max_ux_mm"]
    drift_y_3d = combo_results["SLS-LONG"]["max_uy_mm"]
    defl_z_3d = combo_results["SLS-1"]["max_uz_mm"]

    # So sánh chi tiết 2D vs 3D kèm % chênh lệch
    g2d_map = {g["group_code"]: g for g in f2d["group_envelope"]}
    col_m_2d = max(g2d_map.get("C1_L", {}).get("M_max_abs_kNm", 0.0), g2d_map.get("C1_R", {}).get("M_max_abs_kNm", 0.0))
    col_m_3d = max(group_env_3d.get("C1_L", {}).get("M_max_abs_kNm", 0.0), group_env_3d.get("C1_R", {}).get("M_max_abs_kNm", 0.0))
    raf_m_2d = max(g2d_map.get("R1_L", {}).get("M_max_abs_kNm", 0.0), g2d_map.get("R1_R", {}).get("M_max_abs_kNm", 0.0))
    raf_m_3d = max(group_env_3d.get("R1_L", {}).get("M_max_abs_kNm", 0.0), group_env_3d.get("R1_R", {}).get("M_max_abs_kNm", 0.0))
    v_2d = max((g["V_max_abs_kN"] for g in f2d["group_envelope"]), default=0.0)
    v_3d = max((r["V_max_abs_kN"] for r in group_env_3d.values()), default=0.0)
    n_comp_2d = max((b["N_comp_max_kN"] for b in f2d["base_envelope"]), default=0.0)
    n_comp_3d = max((b["Rz_comp_kN"] for b in mid_base_3d), default=0.0)
    n_up_2d = abs(min((b["N_uplift_kN"] for b in f2d["base_envelope"]), default=0.0))
    n_up_3d = abs(min((b["Rz_uplift_kN"] for b in mid_base_3d), default=0.0))
    m2d_max = max((g["M_max_abs_kNm"] for g in f2d["group_envelope"]), default=0.0)
    drift_x_2d = f2d["serviceability"]["drift_max_mm"]
    defl_z_2d = f2d["serviceability"]["defl_max_mm"]

    detailed_compare = [
        {"Chỉ tiêu so sánh": "Mô-men uốn Cột biên C1 (kN·m)", "2D": round(col_m_2d, 1), "3D": round(col_m_3d, 1), "Chênh lệch (%)": _pct_diff(col_m_2d, col_m_3d), "Nhận xét kỹ thuật": "Khung 3D có thanh chống dọc chia sẻ tải sang khung biên"},
        {"Chỉ tiêu so sánh": "Mô-men uốn Kèo nách R1 (kN·m)", "2D": round(raf_m_2d, 1), "3D": round(raf_m_3d, 1), "Chênh lệch (%)": _pct_diff(raf_m_2d, raf_m_3d), "Nhận xét kỹ thuật": "3D xét thêm mô-men ngoài MP Mz khi có gió dọc hồi"},
        {"Chỉ tiêu so sánh": "Lực cắt cực đại khung chính (kN)", "2D": round(v_2d, 1), "3D": round(v_3d, 1), "Chênh lệch (%)": _pct_diff(v_2d, v_3d), "Nhận xét kỹ thuật": "Tương đồng sát giữa khung phẳng 2D và khung giữa 3D"},
        {"Chỉ tiêu so sánh": "Phản lực nén chân cột max (kN)", "2D": round(n_comp_2d, 1), "3D": round(n_comp_3d, 1), "Chênh lệch (%)": _pct_diff(n_comp_2d, n_comp_3d), "Nhận xét kỹ thuật": "Ảnh hưởng trực tiếp tới kích thước bản đế & móng"},
        {"Chỉ tiêu so sánh": "Lực nhổ gió chân cột |N_nhổ| (kN)", "2D": round(n_up_2d, 1), "3D": round(n_up_3d, 1), "Chênh lệch (%)": _pct_diff(n_up_2d, n_up_3d), "Nhận xét kỹ thuật": "Tổ hợp 0.9·DL + W_UPLIFT_X+ kiểm tra bu-lông neo"},
        {"Chỉ tiêu so sánh": "Chuyển vị ngang đỉnh vai X (mm)", "2D": round(drift_x_2d, 2), "3D": round(drift_x_3d, 2), "Chênh lệch (%)": _pct_diff(drift_x_2d, drift_x_3d), "Nhận xét kỹ thuật": "Hệ giằng mái X giúp tăng độ cứng tổng thể phương ngang"},
        {"Chỉ tiêu so sánh": "Độ võng đứng đỉnh kèo (mm)", "2D": round(defl_z_2d, 2), "3D": round(defl_z_3d, 2), "Chênh lệch (%)": _pct_diff(defl_z_2d, defl_z_3d), "Nhận xét kỹ thuật": "Giới hạn TCVN 5575:2024 [L/200]"},
    ]

    max_eq_err = max((c["eq_err_max_kN"] for c in combo_results.values()), default=0.0)
    recommend_source = "3D" if (brace_n_max > 15.0 or abs(_pct_diff(col_m_2d, col_m_3d)) > 5.0) else "2D"
    recommend_reason = (
        f"Khuyến nghị chọn **Nội lực Không gian 3D** vì nhà xưởng có hiệu ứng phân phối tải không gian qua giằng X & gió dọc hồi (lực thanh giằng {brace_n_max:.1f} kN, chênh lệch mô-men cột {abs(_pct_diff(col_m_2d, col_m_3d)):.1f}%)."
        if recommend_source == "3D"
        else "Khung phẳng 2D và khung giữa 3D rất sát nhau (<5%); có thể dùng **2D** (thiên an toàn nhẹ cho khung điển hình) hoặc **3D** để kể thêm mô-men ngoài mặt phẳng Mz."
    )

    return {
        "kind": "zamil",
        "nodes": nodes,
        "members": members,
        "combo_results": combo_results,
        "group_envelope_3d": group_env_3d,
        "base_reactions_3d": base_reac_3d,
        "mid_base_reactions_3d": mid_base_3d,
        "mid_frame_idx": mid_fi,
        "n_nodes": len(nodes),
        "n_members": len(members),
        "n_dofs": 6 * len(nodes),
        "equilibrium_ok": bool(max_eq_err < 1e-2),
        "max_equilibrium_err_kN": float(round(max_eq_err, 5)),
        "brace_max_axial_kN": round(brace_n_max, 2),
        "brace_tension_cap_kN": brace_cap_kN,
        "brace_dc_ratio": brace_dc,
        "tension_only_meta": tension_only_meta,
        "max_torsion_kNm": round(t3d_max, 2),
        "drift_x_3d_mm": drift_x_3d,
        "drift_y_3d_mm": drift_y_3d,
        "defl_z_3d_mm": defl_z_3d,
        "recommend_source": recommend_source,
        "recommend_reason": recommend_reason,
        "detailed_compare_2d_3d": detailed_compare,
        "compare_2d_3d": [
            {"Chỉ tiêu đối chiếu": "Mô-men uốn lớn nhất khung điển hình (ULS)", "Khung 2D": f"{m2d_max:.1f} kN·m", "Không gian 3D": f"{m3d_max:.1f} kN·m", "Ghi chú 3D": f"Chênh lệch {_pct_diff(m2d_max, m3d_max):+.1f}% (xét thanh chống dọc & giằng X)"},
            {"Chỉ tiêu đối chiếu": "Chuyển vị ngang đỉnh vai cột phương X (SLS)", "Khung 2D": f"{drift_x_2d:.2f} mm", "Không gian 3D": f"{drift_x_3d:.2f} mm", "Ghi chú 3D": f"Chênh lệch {_pct_diff(drift_x_2d, drift_x_3d):+.1f}%"},
            {"Chỉ tiêu đối chiếu": "Chuyển vị dọc nhà phương Y dưới Gió hồi (SLS)", "Khung 2D": "Không xét", "Không gian 3D": f"{drift_y_3d:.2f} mm", "Ghi chú 3D": "Chỉ mô hình không gian 3D mới giải được gió dọc hồi"},
            {"Chỉ tiêu đối chiếu": "Lực dọc lớn nhất trong thanh Giằng X (ULS-LONG)", "Khung 2D": "Không xét", "Không gian 3D": f"{brace_n_max:.1f} kN", "Ghi chú 3D": "Kiểm tra thanh giằng mái/cột Ø20 chịu kéo khi gió dọc"},
        ],
    }


# ==============================================================================
# 2. GIẢI KHUNG KHÔNG GIAN 3D CHO NHÀ PHỐ KHUNG THÉP NHIỀU TẦNG
# ==============================================================================
def run_steel_townhouse_space_frame_3d(
    info: ProjectInfo,
    cfg: SteelTownhouseConfig | None = None,
    fem_2d: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Dựng & giải toàn bộ khung không gian 3D (6 DOF/nút) Nhà phố Khung thép nhiều tầng và so sánh chi tiết 2D–3D."""
    scfg = cfg or getattr(info, "steel_townhouse", None) or SteelTownhouseConfig()
    f2d = fem_2d or run_steel_townhouse_fem(info, scfg)
    loads = f2d["loads"]
    geom = f2d["geom"]

    xs = geom["x_coords_m"]
    ys = geom["y_coords_m"]
    stories = geom["stories"]
    E_MPa = float(geom["material"]["E_MPa"])
    is_fixed = str(scfg.base_support) == "Ngàm"
    base_rst = (True, True, True, is_fixed, is_fixed, is_fixed)

    is_box_col = scfg.col_profile.startswith("SHS")
    p_col = _section_to_3d_props(geom["sec_col"], is_box=is_box_col)
    p_mb = _section_to_3d_props(geom["sec_mb"], is_box=False)
    p_tb = _section_to_3d_props(geom["sec_tb"], is_box=False)

    nodes: List[FrameNode3D] = []
    grid_nid: Dict[Tuple[int, int, int], int] = {}

    for lvl in range(len(stories) + 1):
        z = 0.0 if lvl == 0 else stories[lvl - 1]["z_top_m"]
        for ix, x in enumerate(xs):
            for iy, y in enumerate(ys):
                nid = len(nodes)
                rst = base_rst if lvl == 0 else (False,) * 6
                nodes.append(FrameNode3D(id=nid, x_m=x, y_m=y, z_m=z, label=f"{chr(65+ix)}{iy+1}-L{lvl}", level_idx=lvl, restraints=rst))  # type: ignore
                grid_nid[(ix, iy, lvl)] = nid

    members: List[SteelMember3D] = []
    for s_idx, st_obj in enumerate(stories, 1):
        for ix in range(len(xs)):
            for iy in range(len(ys)):
                members.append(
                    SteelMember3D(
                        f"C-{chr(65+ix)}{iy+1}-T{s_idx}", "column", f"Cột {st_obj['name']}",
                        grid_nid[(ix, iy, s_idx - 1)], grid_nid[(ix, iy, s_idx)],
                        *p_col, E_MPa=E_MPa, frame_idx=s_idx, design_group=f"COL_T{s_idx}",
                    )
                )
        for iy in range(len(ys)):
            for ix in range(len(xs) - 1):
                members.append(
                    SteelMember3D(
                        f"BX-{iy+1}-{ix+1}-T{s_idx}", "main_beam", f"Dầm chính X {st_obj['name']}",
                        grid_nid[(ix, iy, s_idx)], grid_nid[(ix + 1, iy, s_idx)],
                        *p_mb, E_MPa=E_MPa, frame_idx=s_idx,
                        span_side="edge" if iy in (0, len(ys) - 1) else "mid", design_group="MAIN_BEAM",
                    )
                )
        for ix in range(len(xs)):
            for iy in range(len(ys) - 1):
                members.append(
                    SteelMember3D(
                        f"BY-{chr(65+ix)}-{iy+1}-T{s_idx}", "tie_beam", f"Dầm dọc Y {st_obj['name']}",
                        grid_nid[(ix, iy, s_idx)], grid_nid[(ix, iy + 1, s_idx)],
                        *p_tb, E_MPa=E_MPa, frame_idx=s_idx,
                        span_side="edge" if ix in (0, len(xs) - 1) else "mid", design_group="TIE_BEAM",
                    )
                )

    bl = loads["beam_line_loads"]
    sw_col_k = (geom["sec_col"].weight_kg_m * 9.81) / 1000.0
    n_st = geom["num_stories"]

    def _build_th_3d_case(case_key: str, is_sls: bool) -> Tuple[Dict[str, Tuple[float, float, float]], Dict[int, Tuple[float, float, float, float, float, float]]]:
        ml: Dict[str, Tuple[float, float, float]] = {}
        nl: Dict[int, Tuple[float, float, float, float, float, float]] = {}
        if case_key == "DL":
            for m in members:
                if m.group == "column":
                    ml[m.id] = (0.0, 0.0, -(sw_col_k if is_sls else 1.05 * sw_col_k))
                elif m.group == "main_beam":
                    is_roof = m.frame_idx == n_st
                    trib = 0.5 if m.span_side == "edge" else 1.0
                    q = bl["q_mb_dl_roof_k" if (is_roof and is_sls) else ("q_mb_dl_roof_d" if is_roof else ("q_mb_dl_typ_k" if is_sls else "q_mb_dl_typ_d"))]
                    ml[m.id] = (0.0, 0.0, -q * trib)
                elif m.group == "tie_beam" and m.span_side == "edge":
                    is_roof = m.frame_idx == n_st
                    q = (bl["q_tb_wall_k"] if is_sls else bl["q_tb_wall_d"]) * (0.35 if is_roof else 1.0)
                    ml[m.id] = (0.0, 0.0, -q)
        elif case_key == "LL":
            for m in members:
                if m.group == "main_beam":
                    is_roof = m.frame_idx == n_st
                    trib = 0.5 if m.span_side == "edge" else 1.0
                    q = bl["q_mb_ll_roof_k" if (is_roof and is_sls) else ("q_mb_ll_roof_d" if is_roof else ("q_mb_ll_typ_k" if is_sls else "q_mb_ll_typ_d"))]
                    ml[m.id] = (0.0, 0.0, -q * trib)
        elif case_key == "WX":
            for r in loads["story_wind_rows"]:
                s_idx = r["story_index"]
                fx_tot = r["Fx_total_k_kN"] if is_sls else r["Fx_total_d_kN"]
                for iy in range(len(ys)):
                    w_share = (0.5 if iy in (0, len(ys) - 1) else 1.0) / max(len(ys) - 1, 1)
                    nid = grid_nid[(0, iy, s_idx)]
                    nl[nid] = (fx_tot * w_share, 0.0, 0.0, 0.0, 0.0, 0.0)
        elif case_key == "WY":
            for r in loads["story_wind_rows"]:
                s_idx = r["story_index"]
                fy_tot = r["Fy_total_k_kN"] if is_sls else r["Fy_total_d_kN"]
                for ix in range(len(xs)):
                    w_share = (0.5 if ix in (0, len(xs) - 1) else 1.0) / max(len(xs) - 1, 1)
                    nid = grid_nid[(ix, 0, s_idx)]
                    nl[nid] = (0.0, fy_tot * w_share, 0.0, 0.0, 0.0, 0.0)
        return ml, nl

    basic_uls = {k: _build_th_3d_case(k, False) for k in ("DL", "LL", "WX", "WY")}
    basic_sls = {f"{k}_k": _build_th_3d_case(k, True) for k in ("DL", "LL", "WX", "WY")}
    solved_all = solve_steel_space_frame_3d_batch(nodes, members, {**basic_uls, **basic_sls})

    combos_3d = [
        {"code": "ULS-1", "state": "ULS", "desc": "1.0·DL + 1.0·LL (Khung không gian 3D)", "factors": {"DL": 1.0, "LL": 1.0}},
        {"code": "ULS-2", "state": "ULS", "desc": "1.0·DL + 1.0·WX+ (Gió phương X không gian)", "factors": {"DL": 1.0, "WX": 1.0}},
        {"code": "ULS-4", "state": "ULS", "desc": "1.0·DL + 1.0·WY+ (Gió phương Y không gian)", "factors": {"DL": 1.0, "WY": 1.0}},
        {"code": "ULS-3D-BIAX", "state": "ULS", "desc": "1.0·DL + 0.9·LL + 0.9·WX + 0.3·WY (Tác dụng đồng thời 2 phương & xoắn 3D)", "factors": {"DL": 1.0, "LL": 0.9, "WX": 0.9, "WY": 0.3}},
        {"code": "SLS-1", "state": "SLS", "desc": "1.0·DL_k + 1.0·LL_k (Võng không gian 3D)", "factors": {"DL_k": 1.0, "LL_k": 1.0}},
        {"code": "SLS-2", "state": "SLS", "desc": "1.0·DL_k + 1.0·WX_k (Chuyển vị đỉnh X 3D)", "factors": {"DL_k": 1.0, "WX_k": 1.0}},
        {"code": "SLS-3", "state": "SLS", "desc": "1.0·DL_k + 1.0·WY_k (Chuyển vị đỉnh Y 3D)", "factors": {"DL_k": 1.0, "WY_k": 1.0}},
    ]
    combo_results = _combine_3d_cases(nodes, members, solved_all, combos_3d)
    uls_list = [v for v in combo_results.values() if v["state"] == "ULS"]

    # Trích bao nội lực 3D từng tầng cho Cột & cho Dầm chính / Dầm dọc (phục vụ Bước 4 & 5)
    col_env_by_story: Dict[int, Dict[str, Any]] = {}
    for st_obj in stories:
        s_i = st_obj["index"]
        s_cols = [m for m in members if m.group == "column" and m.frame_idx == s_i]
        n_m, mx_m, my_m, v_m, g_c = 0.0, 0.0, 0.0, 0.0, "ULS-1"
        for cr in uls_list:
            for m in s_cols:
                f = cr["member_forces"][m.id]
                if f["N_comp_max"] > n_m:
                    n_m = f["N_comp_max"]
                if f["My_max_abs"] > mx_m:
                    mx_m = f["My_max_abs"]
                    g_c = cr["combo_code"]
                my_m = max(my_m, f["Mz_max_abs"])
                v_m = max(v_m, f["V_max_abs"])
        col_env_by_story[s_i] = {"N_kN": round(n_m, 1), "Mx_kNm": round(mx_m, 1), "My_kNm": round(my_m, 1), "V_kN": round(v_m, 1), "gov_combo": g_c}

    def _beam_env_3d(grp: str) -> Dict[str, float]:
        bms = [m for m in members if m.group == grp]
        m_pos = max((max(0.0, cr["member_forces"][m.id]["My_mid"]) for cr in uls_list for m in bms), default=0.0)
        m_neg = max((max(abs(min(0.0, cr["member_forces"][m.id]["My_i"])), abs(min(0.0, cr["member_forces"][m.id]["My_j"]))) for cr in uls_list for m in bms), default=0.0)
        v_max = max((cr["member_forces"][m.id]["V_max_abs"] for cr in uls_list for m in bms), default=0.0)
        return {"M_pos_kNm": round(m_pos, 1), "M_neg_kNm": round(m_neg, 1), "V_max_kN": round(v_max, 1)}

    mb_env_3d = _beam_env_3d("main_beam")
    tb_env_3d = _beam_env_3d("tie_beam")
    base_reac_3d = _build_base_reactions_3d_table(nodes, combo_results)

    col_n_3d = max((v["N_kN"] for v in col_env_by_story.values()), default=0.0)
    col_mx_3d = max((v["Mx_kNm"] for v in col_env_by_story.values()), default=0.0)
    col_my_3d = max((v["My_kNm"] for v in col_env_by_story.values()), default=0.0)
    max_t_3d = max((c["member_forces"][m.id]["T_max_abs"] for c in uls_list for m in members), default=0.0)
    drift_x_3d = combo_results["SLS-2"]["max_ux_mm"]
    drift_y_3d = combo_results["SLS-3"]["max_uy_mm"]

    # Đối chiếu chi tiết 2D vs 3D
    uls_x_2d = [c for c in f2d["frame_X"]["combo_solutions"].values() if c.state == "ULS"]
    mb_mems_2d = [m.mem_id for m in f2d["frame_X"]["mesh"]["members"] if m.role == "beam"]
    mb_m_2d = max((cr.member_forces[mid].M_max_abs_kNm for cr in uls_x_2d for mid in mb_mems_2d), default=0.0)
    mb_m_3d = max(mb_env_3d["M_pos_kNm"], mb_env_3d["M_neg_kNm"])

    uls_y_2d = [c for c in f2d["frame_Y"]["combo_solutions"].values() if c.state == "ULS"]
    tb_mems_2d = [m.mem_id for m in f2d["frame_Y"]["mesh"]["members"] if m.role == "beam"]
    tb_m_2d = max((cr.member_forces[mid].M_max_abs_kNm for cr in uls_y_2d for mid in tb_mems_2d), default=0.0)
    tb_m_3d = max(tb_env_3d["M_pos_kNm"], tb_env_3d["M_neg_kNm"])

    srv2 = f2d["serviceability"]
    be2 = f2d["base_envelope_2way"]

    detailed_compare = [
        {"Chỉ tiêu so sánh": "Lực nén chân cột max N (kN)", "2D": round(be2["N_comp_max_kN"], 1), "3D": round(col_n_3d, 1), "Chênh lệch (%)": _pct_diff(be2["N_comp_max_kN"], col_n_3d), "Nhận xét kỹ thuật": "3D truyền tải thực từ đồng thời dầm X + dầm dọc Y vào cột"},
        {"Chỉ tiêu so sánh": "Mô-men uốn cột phương X — Mx (kN·m)", "2D": round(be2["Mx_max_kNm"], 1), "3D": round(col_mx_3d, 1), "Chênh lệch (%)": _pct_diff(be2["Mx_max_kNm"], col_mx_3d), "Nhận xét kỹ thuật": "Gồm cả tổ hợp đồng thời 2 phương ULS-3D-BIAX"},
        {"Chỉ tiêu so sánh": "Mô-men uốn cột phương Y — My (kN·m)", "2D": round(be2["My_max_kNm"], 1), "3D": round(col_my_3d, 1), "Chênh lệch (%)": _pct_diff(be2["My_max_kNm"], col_my_3d), "Nhận xét kỹ thuật": "Phân phối mô-men uốn trục yếu theo độ cứng thực không gian"},
        {"Chỉ tiêu so sánh": "Mô-men uốn Dầm chính X max (kN·m)", "2D": round(mb_m_2d, 1), "3D": round(mb_m_3d, 1), "Chênh lệch (%)": _pct_diff(mb_m_2d, mb_m_3d), "Nhận xét kỹ thuật": "Tương tác nút khung 3D giữa dầm chính & dầm dọc biên"},
        {"Chỉ tiêu so sánh": "Mô-men uốn Dầm dọc Y max (kN·m)", "2D": round(tb_m_2d, 1), "3D": round(tb_m_3d, 1), "Chênh lệch (%)": _pct_diff(tb_m_2d, tb_m_3d), "Nhận xét kỹ thuật": "3D xét thêm độ cứng khung ngang liên kết dọc nhà"},
        {"Chỉ tiêu so sánh": "Chuyển vị đỉnh phương X (mm)", "2D": round(srv2["top_drift_x_mm"], 2), "3D": round(drift_x_3d, 2), "Chênh lệch (%)": _pct_diff(srv2["top_drift_x_mm"], drift_x_3d), "Nhận xét kỹ thuật": f"Giới hạn [H/300] = {srv2['top_limit_mm']} mm"},
        {"Chỉ tiêu so sánh": "Chuyển vị đỉnh phương Y (mm)", "2D": round(srv2["top_drift_y_mm"], 2), "3D": round(drift_y_3d, 2), "Chênh lệch (%)": _pct_diff(srv2["top_drift_y_mm"], drift_y_3d), "Nhận xét kỹ thuật": f"Giới hạn [H/300] = {srv2['top_limit_mm']} mm"},
    ]

    max_eq_err = max((c["eq_err_max_kN"] for c in combo_results.values()), default=0.0)
    recommend_source = "3D"
    recommend_reason = (
        f"Khuyến nghị chọn **Nội lực Không gian 3D** cho Nhà phố Khung thép nhiều tầng vì xét đồng thời nén uốn 2 phương (`ULS-3D-BIAX`), "
        f"phân phối tải thực giữa cột biên–cột giữa và hiệu ứng xoắn không gian ($T_{{\\max}} = {max_t_3d:.2f}\\text{{ kN\\cdot m}}$)."
    )

    return {
        "kind": "townhouse_steel",
        "nodes": nodes,
        "members": members,
        "combo_results": combo_results,
        "col_env_by_story": col_env_by_story,
        "mb_env_3d": mb_env_3d,
        "tb_env_3d": tb_env_3d,
        "base_reactions_3d": base_reac_3d,
        "n_nodes": len(nodes),
        "n_members": len(members),
        "n_dofs": 6 * len(nodes),
        "equilibrium_ok": bool(max_eq_err < 1e-2),
        "max_equilibrium_err_kN": float(round(max_eq_err, 5)),
        "col_N_max_3d_kN": round(col_n_3d, 1),
        "col_Mx_max_3d_kNm": round(col_mx_3d, 1),
        "col_My_max_3d_kNm": round(col_my_3d, 1),
        "max_torsion_kNm": round(max_t_3d, 2),
        "drift_x_3d_mm": drift_x_3d,
        "drift_y_3d_mm": drift_y_3d,
        "recommend_source": recommend_source,
        "recommend_reason": recommend_reason,
        "detailed_compare_2d_3d": detailed_compare,
        "compare_2d_3d": [
            {"Chỉ tiêu đối chiếu": "Lực nén chân cột lớn nhất (ULS)", "Khung 2D": f"{be2['N_comp_max_kN']:.1f} kN", "Không gian 3D": f"{col_n_3d:.1f} kN", "Ghi chú 3D": f"Chênh lệch {_pct_diff(be2['N_comp_max_kN'], col_n_3d):+.1f}%"},
            {"Chỉ tiêu đối chiếu": "Chuyển vị đỉnh phương X (SLS-2)", "Khung 2D": f"{srv2['top_drift_x_mm']:.2f} mm", "Không gian 3D": f"{drift_x_3d:.2f} mm", "Ghi chú 3D": f"Chênh lệch {_pct_diff(srv2['top_drift_x_mm'], drift_x_3d):+.1f}% ([H/300]={srv2['top_limit_mm']} mm)"},
            {"Chỉ tiêu đối chiếu": "Chuyển vị đỉnh phương Y (SLS-3)", "Khung 2D": f"{srv2['top_drift_y_mm']:.2f} mm", "Không gian 3D": f"{drift_y_3d:.2f} mm", "Ghi chú 3D": f"Chênh lệch {_pct_diff(srv2['top_drift_y_mm'], drift_y_3d):+.1f}%"},
            {"Chỉ tiêu đối chiếu": "Mô-men uốn cột 2 phương Mx / My & Xoắn T (3D)", "Khung 2D": f"{be2['Mx_max_kNm']:.1f} / {be2['My_max_kNm']:.1f} kN·m", "Không gian 3D": f"{col_mx_3d:.1f} / {col_my_3d:.1f} (T={max_t_3d:.2f})", "Ghi chú 3D": "Xét đồng thời uốn 2 phương & xoắn không gian"},
        ],
    }
