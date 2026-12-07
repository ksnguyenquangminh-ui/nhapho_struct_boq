"""Bộ giải FEM Khung thép Không gian 3D (6 DOF/nút) cho Khung Zamil & Nhà phố Khung thép nhiều tầng."""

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
    frame_idx: int = 0         # Số thứ tự khung (cho Zamil) hoặc tầng (cho Nhà phố)
    wall_face: str = ""        # "wall_D" | "wall_E" | "roof_H" | "roof_J" | ""
    span_side: str = ""        # "left" | "right" | ""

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

    # Dọc trục (0, 6) & Xoắn (3, 9)
    ea = E * A / L
    gj = G * J / L
    k[0, 0] = k[6, 6] = ea
    k[0, 6] = k[6, 0] = -ea
    k[3, 3] = k[9, 9] = gj
    k[3, 9] = k[9, 3] = -gj

    # Uốn mặt phẳng x'-y' (u_y, r_z -> 1, 5, 7, 11; quán tính Iz)
    eiz = E * Iz
    k[1, 1] = k[7, 7] = 12.0 * eiz / L3
    k[1, 7] = k[7, 1] = -12.0 * eiz / L3
    k[1, 5] = k[5, 1] = k[1, 11] = k[11, 1] = 6.0 * eiz / L2
    k[7, 5] = k[5, 7] = k[7, 11] = k[11, 7] = -6.0 * eiz / L2
    k[5, 5] = k[11, 11] = 4.0 * eiz / L
    k[5, 11] = k[11, 5] = 2.0 * eiz / L

    # Uốn mặt phẳng x'-z' (u_z, r_y -> 2, 4, 8, 10; quán tính Iy; dấu khớp ry = -du_z/dx)
    eiy = E * Iy
    k[2, 2] = k[8, 8] = 12.0 * eiy / L3
    k[2, 8] = k[8, 2] = -12.0 * eiy / L3
    k[2, 4] = k[4, 2] = k[2, 10] = k[10, 2] = -6.0 * eiy / L2
    k[8, 4] = k[4, 8] = k[8, 10] = k[10, 8] = 6.0 * eiy / L2
    k[4, 4] = k[10, 10] = 4.0 * eiy / L
    k[4, 10] = k[10, 4] = 2.0 * eiy / L

    return k


def solve_steel_space_frame_3d_batch(
    nodes: List[FrameNode3D],
    members: List[SteelMember3D],
    cases_loads: Dict[str, Tuple[Dict[str, Tuple[float, float, float]], Dict[int, Tuple[float, float, float, float, float, float]]]],
) -> Dict[str, Dict[str, Any]]:
    """
    Giải đồng thời nhiều trường hợp tải cơ bản cho 1 khung không gian 3D (chỉ phân tích ma trận độ cứng K_ff 1 lần).
    - member_loads: {mem_id: (wx, wy, wz)} tải phân bố đều toàn cục kN/m chiều dài thanh.
    - nodal_loads: {node_id: (Fx, Fy, Fz, Mx, My, Mz)} tải nút toàn cục (kN, kN·m).
    """
    n_nodes = len(nodes)
    n_dof = 6 * n_nodes
    case_names = list(cases_loads.keys())
    n_cases = len(case_names)

    K = np.zeros((n_dof, n_dof), dtype=float)
    F_mat = np.zeros((n_dof, n_cases), dtype=float)
    applied_totals = {cn: [0.0, 0.0, 0.0] for cn in case_names}

    # Lắp ma trận độ cứng toàn cục 1 lần duy nhất
    elem_cache = []
    for m in members:
        ni, nj = nodes[m.node_i], nodes[m.node_j]
        L, R = _local_axes_3d(ni, nj)
        T = _transformation_3d(R)
        k_loc = _local_stiffness_3d_rhr(m.E_kN_m2, m.G_kN_m2, m.A_m2, m.Iy_m4, m.Iz_m4, m.J_m4, L)
        k_glob = T.T @ k_loc @ T
        dofs = [6 * m.node_i + d for d in range(6)] + [6 * m.node_j + d for d in range(6)]
        K[np.ix_(dofs, dofs)] += k_glob
        elem_cache.append((m, L, R, T, k_loc, dofs))

    # Lắp vector tải cho từng trường hợp cơ bản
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

            wl = R @ wg  # (qx, qy, qz) trong hệ địa phương thanh
            qx, qy, qz = float(wl[0]), float(wl[1]), float(wl[2])
            f_eq = np.array(
                [
                    qx * L / 2.0,
                    qy * L / 2.0,
                    qz * L / 2.0,
                    0.0,
                    -qz * (L ** 2) / 12.0,
                    qy * (L ** 2) / 12.0,
                    qx * L / 2.0,
                    qy * L / 2.0,
                    qz * L / 2.0,
                    0.0,
                    qz * (L ** 2) / 12.0,
                    -qy * (L ** 2) / 12.0,
                ],
                dtype=float,
            )
            F_mat[dofs, c_idx] += T.T @ f_eq
            elem_feq_by_case[cn][m.id] = (f_eq, qy, qz)

    free_dofs = [6 * n.id + d for n in nodes for d, is_fix in enumerate(n.restraints) if not is_fix]
    U_mat = np.zeros((n_dof, n_cases), dtype=float)
    if free_dofs and n_cases > 0:
        K_ff = K[np.ix_(free_dofs, free_dofs)]
        U_mat[free_dofs, :] = np.linalg.solve(K_ff, F_mat[free_dofs, :])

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
            # Mô-men uốn mặt phẳng x'-z' (quanh y' — trục mạnh): My_i = +f4, My_j = -f10
            my_i, my_j = float(f_loc[4]), float(-f_loc[10])
            my_mid = 0.5 * (my_i + my_j) - qz * (L ** 2) / 8.0
            # Mô-men uốn mặt phẳng x'-y' (quanh z' — trục yếu): Mz_i = -f5, Mz_j = +f11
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


def _combine_3d_cases(
    nodes: List[FrameNode3D],
    members: List[SteelMember3D],
    basic_pool: Dict[str, Dict[str, Any]],
    combos: List[Dict[str, Any]],
    alias_map: Optional[Dict[str, str]] = None,
) -> Dict[str, Dict[str, Any]]:
    """Siêu vị các trường hợp tải cơ bản 3D thành danh mục tổ hợp ULS/SLS kèm kiểm chứng cân bằng 3 phương."""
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
                "N_comp_max": round(max(f["N_i"], f["N_j"]), 2),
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
            "eq_err_max_kN": round(max(eq_errs), 5),
        }
    return res


# ==============================================================================
# 1. GIẢI KHUNG KHÔNG GIAN 3D CHO KHUNG ZAMIL (KÈM GIẰNG CHỮ X & GIÓ DỌC HỒI)
# ==============================================================================
def run_zamil_space_frame_3d(
    info: ProjectInfo,
    cfg: SteelZamilConfig | None = None,
    fem_2d: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Dựng & giải toàn bộ hệ không gian 3D Khung Zamil (tất cả khung vát + thanh chống dọc + giằng chữ X + gió dọc hồi)."""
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

    # Đặc trưng tiết diện đại diện cho cột vát (2 đoạn), kèo nách R1, kèo giữa R2, cột giữa, chống dọc & giằng X
    s_col_lo = _section_to_3d_props(calc_i_section_props("C1_lo", 0.75 * zcfg.col_h_bot_mm + 0.25 * zcfg.col_h_top_mm, zcfg.col_bf_mm, zcfg.col_tw_mm, zcfg.col_tf_mm))
    s_col_hi = _section_to_3d_props(calc_i_section_props("C1_hi", 0.25 * zcfg.col_h_bot_mm + 0.75 * zcfg.col_h_top_mm, zcfg.col_bf_mm, zcfg.col_tw_mm, zcfg.col_tf_mm))
    s_r1 = _section_to_3d_props(calc_i_section_props("R1", 0.5 * (zcfg.rafter_h_eave_mm + zcfg.rafter_h_mid_mm), zcfg.rafter_bf_mm, zcfg.rafter_tw_mm, zcfg.rafter_tf_mm))
    s_r2 = _section_to_3d_props(calc_i_section_props("R2", 0.5 * (zcfg.rafter_h_mid_mm + zcfg.rafter_h_ridge_mm), zcfg.rafter_bf_mm, zcfg.rafter_tw_mm, zcfg.rafter_tf_mm))
    s_c2 = _section_to_3d_props(calc_i_section_props("C2", zcfg.mid_col_h_mm, zcfg.mid_col_bf_mm, zcfg.mid_col_tw_mm, zcfg.mid_col_tf_mm))
    # Thanh chống dọc (thép hộp/ống Ø114×4 -> A=13.8 cm², I=210 cm⁴) và thanh giằng chữ X (Ø20 -> A=3.14 cm²)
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

        # Cột biên trái (2 đoạn vát)
        n_bl = _node(0.0, y, 0.0, f"{ft}-BL", base_rst)
        n_ml = _node(0.0, y, 0.5 * He)
        n_el = _node(0.0, y, He, f"{ft}-EL")
        members.append(SteelMember3D(f"{ft}-C1L-1", "column", "Cột biên trái", n_bl, n_ml, *s_col_lo, E_MPa=E_MPa, frame_idx=fi, wall_face="wall_D"))
        members.append(SteelMember3D(f"{ft}-C1L-2", "column", "Cột biên trái", n_ml, n_el, *s_col_hi, E_MPa=E_MPa, frame_idx=fi, wall_face="wall_D"))

        # Cột biên phải (2 đoạn vát)
        n_br = _node(W, y, 0.0, f"{ft}-BR", base_rst)
        n_mr = _node(W, y, 0.5 * He)
        n_er = _node(W, y, He, f"{ft}-ER")
        members.append(SteelMember3D(f"{ft}-C1R-1", "column", "Cột biên phải", n_br, n_mr, *s_col_lo, E_MPa=E_MPa, frame_idx=fi, wall_face="wall_E"))
        members.append(SteelMember3D(f"{ft}-C1R-2", "column", "Cột biên phải", n_mr, n_er, *s_col_hi, E_MPa=E_MPa, frame_idx=fi, wall_face="wall_E"))

        e_list = [n_el]
        b_list = [n_bl]
        if n_sp == 2:
            n_bm = _node(L, y, 0.0, f"{ft}-BM", base_rst)
            n_em = _node(L, y, He, f"{ft}-EM")
            members.append(SteelMember3D(f"{ft}-C2", "column", "Cột giữa C2", n_bm, n_em, *s_c2, E_MPa=E_MPa, frame_idx=fi))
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
            members.append(SteelMember3D(f"{ft}-S{sp_i+1}-R1L", "rafter", "Kèo nách trái", na, nhl, *s_r1, E_MPa=E_MPa, frame_idx=fi, wall_face="roof_H", span_side="left"))
            members.append(SteelMember3D(f"{ft}-S{sp_i+1}-R2L", "rafter", "Kèo đỉnh trái", nhl, nr, *s_r2, E_MPa=E_MPa, frame_idx=fi, wall_face="roof_H", span_side="left"))
            members.append(SteelMember3D(f"{ft}-S{sp_i+1}-R2R", "rafter", "Kèo đỉnh phải", nr, nhr, *s_r2, E_MPa=E_MPa, frame_idx=fi, wall_face="roof_J", span_side="right"))
            members.append(SteelMember3D(f"{ft}-S{sp_i+1}-R1R", "rafter", "Kèo nách phải", nhr, nb, *s_r1, E_MPa=E_MPa, frame_idx=fi, wall_face="roof_J", span_side="right"))
        ridge_nodes_by_frame.append(r_list)

    # Thanh chống dọc vai & đỉnh chạy suốt dọc nhà
    for bi in range(n_bays):
        for k_e in range(len(eave_nodes_by_frame[bi])):
            members.append(SteelMember3D(f"ES-{bi+1}-{k_e+1}", "strut", "Thanh chống dọc vai", eave_nodes_by_frame[bi][k_e], eave_nodes_by_frame[bi + 1][k_e], *s_strut, E_MPa=E_MPa, frame_idx=bi))
        for k_r in range(len(ridge_nodes_by_frame[bi])):
            members.append(SteelMember3D(f"RS-{bi+1}-{k_r+1}", "strut", "Thanh chống dọc đỉnh", ridge_nodes_by_frame[bi][k_r], ridge_nodes_by_frame[bi + 1][k_r], *s_strut, E_MPa=E_MPa, frame_idx=bi))

    # Hệ giằng cột & giằng mái chữ X tại khoang biên & khoang giữa
    brace_bays = sorted({0, n_bays - 1} if n_bays >= 2 else {0})
    if n_bays >= 7:
        brace_bays.append(n_bays // 2)
    for bi in brace_bays:
        # Giằng cột 2 biên trái & phải
        for side_i, side_tag in [(0, "L"), (-1, "R")]:
            members.append(SteelMember3D(f"BC-{bi+1}-{side_tag}1", "brace", "Giằng cột X", base_nodes_by_frame[bi][side_i], eave_nodes_by_frame[bi + 1][side_i], *s_brace, E_MPa=E_MPa, frame_idx=bi))
            members.append(SteelMember3D(f"BC-{bi+1}-{side_tag}2", "brace", "Giằng cột X", eave_nodes_by_frame[bi][side_i], base_nodes_by_frame[bi + 1][side_i], *s_brace, E_MPa=E_MPa, frame_idx=bi))
        # Giằng mái chữ X
        for sp_i in range(n_sp):
            e_l0, e_l1 = eave_nodes_by_frame[bi][sp_i], eave_nodes_by_frame[bi + 1][sp_i]
            r_0, r_1 = ridge_nodes_by_frame[bi][sp_i], ridge_nodes_by_frame[bi + 1][sp_i]
            e_r0, e_r1 = eave_nodes_by_frame[bi][sp_i + 1], eave_nodes_by_frame[bi + 1][sp_i + 1]
            members.append(SteelMember3D(f"BR-{bi+1}-S{sp_i+1}-1", "brace", "Giằng mái X", e_l0, r_1, *s_brace, E_MPa=E_MPa, frame_idx=bi))
            members.append(SteelMember3D(f"BR-{bi+1}-S{sp_i+1}-2", "brace", "Giằng mái X", r_0, e_l1, *s_brace, E_MPa=E_MPa, frame_idx=bi))
            members.append(SteelMember3D(f"BR-{bi+1}-S{sp_i+1}-3", "brace", "Giằng mái X", r_0, e_r1, *s_brace, E_MPa=E_MPa, frame_idx=bi))
            members.append(SteelMember3D(f"BR-{bi+1}-S{sp_i+1}-4", "brace", "Giằng mái X", e_r0, r_1, *s_brace, E_MPa=E_MPa, frame_idx=bi))

    # Gán tải cho 1 khung hồi (hệ số 0.5) và khung giữa (1.0)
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
            # Gió dọc nhà thổi vào tường đầu hồi (Y=0 đẩy +0.8, Y=L_tot hút -0.5 -> tổng c=1.3), truyền vào vai & đỉnh 2 khung đầu hồi
            wm = loads["wind_meta"]
            w_base = wm["w_base_k_kN_m2" if is_sls else "w_base_d_kN_m2"]
            gable_area_m2 = W * He + n_sp * 0.5 * L * (Hr - He)
            # Nửa trên diện tích đầu hồi truyền vào hệ vai/đỉnh khung (nửa dưới xuống nền móng)
            F_long_top_kN = w_base * 1.20 * (0.55 * gable_area_m2)
            # Phân phối đều lực gió dọc lên các nút vai & đỉnh của khung hồi đầu (fi=0) và cuối (fi=n_frames-1)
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
        {"code": "ULS-LONG", "state": "ULS", "desc": "1.0·DL + 1.0·W_LONG_Y+ (Gió dọc nhà thổi đầu hồi — kiểm tra hệ giằng X!)", "factors": {"DL": 1.0, "W_LONG_Y+": 1.0}},
        {"code": "SLS-1", "state": "SLS", "desc": "1.0·DL_k + 1.0·LL_k (Độ võng kèo 3D)", "factors": {"DL_k": 1.0, "LL_FULL_k": 1.0}},
        {"code": "SLS-2", "state": "SLS", "desc": "1.0·DL_k + 1.0·W_PRESS_k (Chuyển vị ngang X 3D)", "factors": {"DL_k": 1.0, "W_PRESS_X+_k": 1.0}},
        {"code": "SLS-LONG", "state": "SLS", "desc": "1.0·DL_k + 1.0·W_LONG_k (Chuyển vị dọc nhà Y 3D)", "factors": {"DL_k": 1.0, "W_LONG_Y+_k": 1.0}},
    ]
    combo_results = _combine_3d_cases(nodes, members, solved_all, combos_3d)

    # Đối chiếu 2D vs 3D tại khung điển hình giữa nhà
    mid_fi = n_frames // 2
    mid_mems = [m for m in members if m.frame_idx == mid_fi and m.group in ("column", "rafter")]
    uls_list = [v for v in combo_results.values() if v["state"] == "ULS"]

    m3d_max = max((c["member_forces"][m.id]["My_max_abs"] for c in uls_list for m in mid_mems), default=0.0)
    t3d_max = max((c["member_forces"][m.id]["T_max_abs"] for c in uls_list for m in mid_mems), default=0.0)
    brace_mems = [m for m in members if m.group == "brace"]
    brace_n_max = max((combo_results["ULS-LONG"]["member_forces"][m.id]["N_abs_max"] for m in brace_mems), default=0.0)
    drift_x_3d = combo_results["SLS-2"]["max_ux_mm"]
    drift_y_3d = combo_results["SLS-LONG"]["max_uy_mm"]

    m2d_max = max((g["M_max_abs_kNm"] for g in f2d["group_envelope"]), default=0.0)
    drift_x_2d = f2d["serviceability"]["drift_max_mm"]
    max_eq_err = max((c["eq_err_max_kN"] for c in combo_results.values()), default=0.0)

    return {
        "kind": "zamil",
        "nodes": nodes,
        "members": members,
        "combo_results": combo_results,
        "n_nodes": len(nodes),
        "n_members": len(members),
        "n_dofs": 6 * len(nodes),
        "equilibrium_ok": bool(max_eq_err < 1e-2),
        "max_equilibrium_err_kN": float(round(max_eq_err, 5)),
        "brace_max_axial_kN": round(brace_n_max, 2),
        "max_torsion_kNm": round(t3d_max, 2),
        "drift_x_3d_mm": drift_x_3d,
        "drift_y_3d_mm": drift_y_3d,
        "compare_2d_3d": [
            {"Chỉ tiêu đối chiếu": "Mô-men uốn lớn nhất khung điển hình (ULS)", "Khung 2D": f"{m2d_max:.1f} kN·m", "Không gian 3D": f"{m3d_max:.1f} kN·m", "Ghi chú 3D": "Xét làm việc đồng thời qua thanh chống dọc & giằng mái"},
            {"Chỉ tiêu đối chiếu": "Chuyển vị ngang đỉnh vai cột phương X (SLS)", "Khung 2D": f"{drift_x_2d:.2f} mm", "Không gian 3D": f"{drift_x_3d:.2f} mm", "Ghi chú 3D": f"Hiệu ứng giằng 3D giữa các khung biên & khung giữa"},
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
    """Dựng & giải toàn bộ khung không gian 3D (6 DOF/nút) Nhà phố Khung thép nhiều tầng kèm tổ hợp đồng thời 2 phương."""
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
        # Cột
        for ix in range(len(xs)):
            for iy in range(len(ys)):
                members.append(
                    SteelMember3D(
                        f"C-{chr(65+ix)}{iy+1}-T{s_idx}", "column", f"Cột {st_obj['name']}",
                        grid_nid[(ix, iy, s_idx - 1)], grid_nid[(ix, iy, s_idx)],
                        *p_col, E_MPa=E_MPa, frame_idx=s_idx,
                    )
                )
        # Dầm chính X
        for iy in range(len(ys)):
            for ix in range(len(xs) - 1):
                members.append(
                    SteelMember3D(
                        f"BX-{iy+1}-{ix+1}-T{s_idx}", "main_beam", f"Dầm chính X {st_obj['name']}",
                        grid_nid[(ix, iy, s_idx)], grid_nid[(ix + 1, iy, s_idx)],
                        *p_mb, E_MPa=E_MPa, frame_idx=s_idx,
                        span_side="edge" if iy in (0, len(ys) - 1) else "mid",
                    )
                )
        # Dầm dọc Y
        for ix in range(len(xs)):
            for iy in range(len(ys) - 1):
                members.append(
                    SteelMember3D(
                        f"BY-{chr(65+ix)}-{iy+1}-T{s_idx}", "tie_beam", f"Dầm dọc Y {st_obj['name']}",
                        grid_nid[(ix, iy, s_idx)], grid_nid[(ix, iy + 1, s_idx)],
                        *p_tb, E_MPa=E_MPa, frame_idx=s_idx,
                        span_side="edge" if ix in (0, len(xs) - 1) else "mid",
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
    col_mems = [m for m in members if m.group == "column"]
    col_n_3d = max((c["member_forces"][m.id]["N_comp_max"] for c in uls_list for m in col_mems), default=0.0)
    col_mx_3d = max((c["member_forces"][m.id]["My_max_abs"] for c in uls_list for m in col_mems), default=0.0)
    col_my_3d = max((c["member_forces"][m.id]["Mz_max_abs"] for c in uls_list for m in col_mems), default=0.0)
    max_t_3d = max((c["member_forces"][m.id]["T_max_abs"] for c in uls_list for m in members), default=0.0)

    drift_x_3d = combo_results["SLS-2"]["max_ux_mm"]
    drift_y_3d = combo_results["SLS-3"]["max_uy_mm"]
    srv2 = f2d["serviceability"]
    be2 = f2d["base_envelope_2way"]
    max_eq_err = max((c["eq_err_max_kN"] for c in combo_results.values()), default=0.0)

    return {
        "kind": "townhouse_steel",
        "nodes": nodes,
        "members": members,
        "combo_results": combo_results,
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
        "compare_2d_3d": [
            {"Chỉ tiêu đối chiếu": "Lực nén chân cột lớn nhất (ULS)", "Khung 2D": f"{be2['N_comp_max_kN']:.1f} kN", "Không gian 3D": f"{col_n_3d:.1f} kN", "Ghi chú 3D": "Phân phối tải thực giữa cột biên & cột giữa theo độ cứng không gian"},
            {"Chỉ tiêu đối chiếu": "Chuyển vị đỉnh phương X (SLS-2)", "Khung 2D": f"{srv2['top_drift_x_mm']:.2f} mm", "Không gian 3D": f"{drift_x_3d:.2f} mm", "Ghi chú 3D": f"Giới hạn [H/300] = {srv2['top_limit_mm']:.1f} mm"},
            {"Chỉ tiêu đối chiếu": "Chuyển vị đỉnh phương Y (SLS-3)", "Khung 2D": f"{srv2['top_drift_y_mm']:.2f} mm", "Không gian 3D": f"{drift_y_3d:.2f} mm", "Ghi chú 3D": f"Giới hạn [H/300] = {srv2['top_limit_mm']:.1f} mm"},
            {"Chỉ tiêu đối chiếu": "Mô-men uốn cột 2 phương Mx / My & Xoắn T (3D)", "Khung 2D": f"{be2['Mx_max_kNm']:.1f} / {be2['My_max_kNm']:.1f} kN·m", "Không gian 3D": f"{col_mx_3d:.1f} / {col_my_3d:.1f} (T={max_t_3d:.2f})", "Ghi chú 3D": "Xét đồng thời uốn 2 phương & hiệu ứng xoắn không gian"},
        ],
    }
