"""Bộ giải khung phẳng 2D theo phương pháp phần tử hữu hạn (độ cứng trực tiếp FEM) — Hỗ trợ UDL & Lực tập trung trên thanh."""

from dataclasses import dataclass, field
from typing import Dict, List, Tuple

import numpy as np


@dataclass
class FrameNode:
    id: int
    x_m: float
    y_m: float
    label: str = ""
    restraints: Tuple[bool, bool, bool] = (False, False, False)  # (ux, uy, rz)


@dataclass
class FrameMember:
    id: str
    node_i: int
    node_j: int
    member_type: str       # "beam" | "column"
    story_name: str
    b_mm: int
    h_mm: int
    E_MPa: float
    udl_kN_m: float = 0.0  # Tải phân bố đều hướng thẳng đứng xuống dưới trên dầm (kN/m)
    custom_area_m2: float | None = None
    custom_inertia_m4: float | None = None
    use_timoshenko: bool = False
    rigid_i_m: float = 0.0
    rigid_j_m: float = 0.0
    nu: float = 0.20

    @property
    def area_m2(self) -> float:
        if self.custom_area_m2 is not None:
            return float(self.custom_area_m2)
        return (self.b_mm / 1000.0) * (self.h_mm / 1000.0)

    @property
    def inertia_m4(self) -> float:
        if self.custom_inertia_m4 is not None:
            return float(self.custom_inertia_m4)
        return (self.b_mm / 1000.0) * ((self.h_mm / 1000.0) ** 3) / 12.0

    @property
    def E_kN_m2(self) -> float:
        return self.E_MPa * 1000.0


@dataclass
class MemberForceResult:
    member_id: str
    member_type: str
    story_name: str
    length_m: float
    N_i_kN: float          # Lực dọc đầu i (>0 là nén)
    N_j_kN: float
    V_i_kN: float          # Lực cắt đầu i
    V_j_kN: float          # Lực cắt đầu j
    M_i_kNm: float         # Mô men uốn đầu i (quy ước dầm: <0 căng trên, >0 căng dưới)
    M_j_kNm: float         # Mô men uốn đầu j
    M_max_pos_kNm: float   # Mô men dương lớn nhất trong nhịp
    M_min_neg_kNm: float   # Mô men âm cực trị (nhỏ nhất)
    V_max_abs_kN: float    # |V| lớn nhất trên cấu kiện
    N_max_comp_kN: float   # Lực nén lớn nhất
    x_pts: List[float] = field(default_factory=list)
    M_pts: List[float] = field(default_factory=list)
    V_pts: List[float] = field(default_factory=list)
    N_pts: List[float] = field(default_factory=list)


@dataclass
class FrameSolution:
    combo_code: str
    displacements: Dict[int, Tuple[float, float, float]]     # node_id -> (ux_m, uy_m, rz_rad)
    reactions: Dict[int, Tuple[float, float, float]]         # node_id -> (Rx_kN, Ry_kN, Mz_kNm)
    member_forces: Dict[str, MemberForceResult]
    max_drift_mm: float
    spring_reactions: Dict[int, Tuple[float, float, float]] = field(default_factory=dict)


def _local_stiffness_matrix(E: float, A: float, I: float, L: float) -> np.ndarray:
    ea_l = E * A / L
    ei_l3 = E * I / (L ** 3)
    return np.array(
        [
            [ea_l, 0.0, 0.0, -ea_l, 0.0, 0.0],
            [0.0, 12 * ei_l3, 6 * ei_l3 * L, 0.0, -12 * ei_l3, 6 * ei_l3 * L],
            [0.0, 6 * ei_l3 * L, 4 * ei_l3 * L * L, 0.0, -6 * ei_l3 * L, 2 * ei_l3 * L * L],
            [-ea_l, 0.0, 0.0, ea_l, 0.0, 0.0],
            [0.0, -12 * ei_l3, -6 * ei_l3 * L, 0.0, 12 * ei_l3, -6 * ei_l3 * L],
            [0.0, 6 * ei_l3 * L, 2 * ei_l3 * L * L, 0.0, -6 * ei_l3 * L, 4 * ei_l3 * L * L],
        ],
        dtype=float,
    )


def _transformation_matrix(c: float, s: float) -> np.ndarray:
    t_sub = np.array([[c, s, 0.0], [-s, c, 0.0], [0.0, 0.0, 1.0]], dtype=float)
    T = np.zeros((6, 6), dtype=float)
    T[0:3, 0:3] = t_sub
    T[3:6, 3:6] = t_sub
    return T


def _fixed_end_forces_local(w_perp_down: float, w_axial: float, L: float) -> np.ndarray:
    """Lực đầu phần tử ngàm cứng cho tải phân bố đều (UDL) trong hệ tọa độ địa phương."""
    return np.array(
        [
            -w_axial * L / 2.0,
            w_perp_down * L / 2.0,
            w_perp_down * (L ** 2) / 12.0,
            -w_axial * L / 2.0,
            w_perp_down * L / 2.0,
            -w_perp_down * (L ** 2) / 12.0,
        ],
        dtype=float,
    )


def _fixed_end_forces_point_local(p_perp_down: float, p_axial: float, a: float, L: float) -> np.ndarray:
    """
    Lực đầu phần tử ngàm cứng cho lực tập trung đặt tại khoảng cách a từ nút i (b = L - a):
    - Vi = P * b^2 * (3a + b) / L^3; Mi = +P * a * b^2 / L^2
    - Vj = P * a^2 * (a + 3b) / L^3; Mj = -P * a^2 * b / L^2
    """
    b = L - a
    L2 = L * L
    L3 = L2 * L
    return np.array(
        [
            -p_axial * b / L,
            p_perp_down * (b * b) * (3.0 * a + b) / L3,
            p_perp_down * a * (b * b) / L2,
            -p_axial * a / L,
            p_perp_down * (a * a) * (a + 3.0 * b) / L3,
            -p_perp_down * (a * a) * b / L2,
        ],
        dtype=float,
    )


def solve_frame_2d(
    nodes: List[FrameNode],
    members: List[FrameMember],
    nodal_loads: Dict[int, Tuple[float, float, float]],
    member_udls: Dict[str, float] | None = None,
    combo_code: str = "CASE",
    n_samples: int = 21,
    member_point_loads: Dict[str, List[Tuple[float, float]]] | None = None,
    nodal_springs: Dict[int, Tuple[float, float, float]] | None = None,
) -> FrameSolution:
    """
    Giải hệ khung phẳng 2D bằng phương pháp độ cứng trực tiếp.
    - nodal_loads: {node_id: (Fx_kN, Fy_kN, Mz_kNm)} (+X phải, +Y lên, +Mz ngược kim đồng hồ).
    - member_udls: {member_id: w_kN_m} tải phân bố đều thẳng đứng hướng xuống (-Y).
    - member_point_loads: {member_id: [(a_m, P_kN_down), ...]} tải tập trung hướng xuống (-Y) tại vị trí a_m từ nút i.
    """
    node_map = {n.id: idx for idx, n in enumerate(nodes)}
    n_nodes = len(nodes)
    n_dof = 3 * n_nodes

    K_global = np.zeros((n_dof, n_dof), dtype=float)
    F_global = np.zeros(n_dof, dtype=float)

    for nid, (fx, fy, mz) in nodal_loads.items():
        if nid not in node_map:
            continue
        idx = node_map[nid]
        F_global[3 * idx + 0] += fx
        F_global[3 * idx + 1] += fy
        F_global[3 * idx + 2] += mz

    elem_cache = []
    for m in members:
        ni = nodes[node_map[m.node_i]]
        nj = nodes[node_map[m.node_j]]
        dx = nj.x_m - ni.x_m
        dy = nj.y_m - ni.y_m
        L = float(np.hypot(dx, dy))
        if L <= 1e-6:
            raise ValueError(f"Phần tử {m.id} có chiều dài bằng 0.")
        c, s = dx / L, dy / L

        _use_tim = bool(getattr(m, "use_timoshenko", False))
        _ri = float(getattr(m, "rigid_i_m", 0.0) or 0.0)
        _rj = float(getattr(m, "rigid_j_m", 0.0) or 0.0)
        if _use_tim or _ri > 1e-9 or _rj > 1e-9:
            from core.analysis.advanced_fem_mechanics import (
                fixed_end_point_2d_timoshenko_rigid,
                fixed_end_udl_2d_rigid,
                local_stiffness_2d_timoshenko,
            )
            _g_kN_m2 = m.E_kN_m2 / (2.0 * (1.0 + float(getattr(m, "nu", 0.20) or 0.20)))
            k_loc, _ai_eff, _aj_eff, _l0_eff, _phi_eff = local_stiffness_2d_timoshenko(
                m.E_kN_m2, _g_kN_m2, m.area_m2, m.inertia_m4, L,
                use_timoshenko=_use_tim, rigid_i_m=_ri, rigid_j_m=_rj,
            )
        else:
            k_loc = _local_stiffness_matrix(m.E_kN_m2, m.area_m2, m.inertia_m4, L)
            _ai_eff, _aj_eff, _phi_eff = 0.0, 0.0, 0.0
        T = _transformation_matrix(c, s)
        k_glob = T.T @ k_loc @ T

        w_global_down = member_udls.get(m.id, m.udl_kN_m) if member_udls is not None else m.udl_kN_m
        w_perp_down = w_global_down * c
        w_axial = -w_global_down * s
        if _ai_eff > 1e-9 or _aj_eff > 1e-9:
            f_fix_loc = fixed_end_udl_2d_rigid(w_perp_down, w_axial, L, _ai_eff, _aj_eff)
        else:
            f_fix_loc = _fixed_end_forces_local(w_perp_down, w_axial, L)

        loc_pts: List[Tuple[float, float, float]] = []
        raw_pts = member_point_loads.get(m.id, []) if member_point_loads is not None else []
        for a_m, p_down in raw_pts:
            if abs(p_down) <= 1e-9 or not (0.0 < a_m < L):
                continue
            p_perp = p_down * c
            p_ax = -p_down * s
            if _use_tim or _ai_eff > 1e-9 or _aj_eff > 1e-9:
                f_fix_loc = f_fix_loc + fixed_end_point_2d_timoshenko_rigid(
                    p_perp, p_ax, float(a_m), L, _ai_eff, _aj_eff, phi=_phi_eff
                )
            else:
                f_fix_loc = f_fix_loc + _fixed_end_forces_point_local(p_perp, p_ax, float(a_m), L)
            loc_pts.append((float(a_m), float(p_perp), float(p_ax)))

        f_eq_glob = -(T.T @ f_fix_loc)

        idx_i = node_map[m.node_i]
        idx_j = node_map[m.node_j]
        dofs = [
            3 * idx_i,
            3 * idx_i + 1,
            3 * idx_i + 2,
            3 * idx_j,
            3 * idx_j + 1,
            3 * idx_j + 2,
        ]

        for a in range(6):
            F_global[dofs[a]] += f_eq_glob[a]
            for b in range(6):
                K_global[dofs[a], dofs[b]] += k_glob[a, b]

        elem_cache.append((m, L, c, s, k_loc, T, f_fix_loc, w_perp_down, w_axial, loc_pts, dofs))

    if nodal_springs:
        for nid, sp in nodal_springs.items():
            if nid not in node_map:
                continue
            idx = node_map[nid]
            for k_dir in range(3):
                k_val = float(sp[k_dir])
                if k_val > 0.0:
                    K_global[3 * idx + k_dir, 3 * idx + k_dir] += k_val

    fixed_dofs = []
    for idx, n in enumerate(nodes):
        for k_dir in range(3):
            if n.restraints[k_dir]:
                fixed_dofs.append(3 * idx + k_dir)

    free_dofs = [d for d in range(n_dof) if d not in fixed_dofs]

    U = np.zeros(n_dof, dtype=float)
    if free_dofs:
        K_ff = K_global[np.ix_(free_dofs, free_dofs)]
        F_f = F_global[free_dofs]
        U[free_dofs] = np.linalg.solve(K_ff, F_f)

    R_vec = K_global @ U - F_global
    displacements: Dict[int, Tuple[float, float, float]] = {}
    reactions: Dict[int, Tuple[float, float, float]] = {}
    spring_reactions: Dict[int, Tuple[float, float, float]] = {}
    max_ux = 0.0

    for idx, n in enumerate(nodes):
        ux, uy, rz = float(U[3 * idx]), float(U[3 * idx + 1]), float(U[3 * idx + 2])
        displacements[n.id] = (ux, uy, rz)
        max_ux = max(max_ux, abs(ux))
        if any(n.restraints):
            reactions[n.id] = (
                round(float(R_vec[3 * idx]), 2),
                round(float(R_vec[3 * idx + 1]), 2),
                round(float(R_vec[3 * idx + 2]), 2),
            )

    if nodal_springs:
        for nid, sp in nodal_springs.items():
            if nid not in node_map:
                continue
            idx = node_map[nid]
            n = nodes[idx]
            r_sp = [0.0, 0.0, 0.0]
            for k_dir in range(3):
                k_val = float(sp[k_dir])
                if k_val > 0.0 and not n.restraints[k_dir]:
                    r_sp[k_dir] = round(-k_val * float(U[3 * idx + k_dir]), 3)
            if any(abs(v) > 1e-6 for v in r_sp):
                spring_reactions[nid] = (r_sp[0], r_sp[1], r_sp[2])

    member_forces: Dict[str, MemberForceResult] = {}
    for m, L, c, s, k_loc, T, f_fix_loc, w_perp_down, w_axial, loc_pts, dofs in elem_cache:
        u_e_glob = U[dofs]
        f_loc = k_loc @ (T @ u_e_glob) + f_fix_loc

        N_i = float(f_loc[0])
        N_j = float(-f_loc[3])
        V_i = float(f_loc[1])
        M_i_end = float(f_loc[2])

        if not loc_pts:
            xs = [float(x) for x in np.linspace(0.0, L, n_samples)]
            M_vals = [-M_i_end + V_i * x - 0.5 * w_perp_down * (x ** 2) for x in xs]
            V_vals = [V_i - w_perp_down * x for x in xs]
            N_vals = [N_i + (N_j - N_i) * (x / L) for x in xs]
        else:
            raw_xs = [float(x) for x in np.linspace(0.0, L, n_samples)]
            for a_m, _, _ in loc_pts:
                raw_xs.extend([max(0.0, a_m - 1e-6), a_m, min(L, a_m + 1e-6)])
            xs = sorted(raw_xs)
            M_vals = []
            V_vals = []
            N_vals = []
            for x in xs:
                mx = -M_i_end + V_i * x - 0.5 * w_perp_down * (x ** 2)
                vx = V_i - w_perp_down * x
                nx = N_i + w_axial * x
                for a_m, p_perp, p_ax in loc_pts:
                    if x > a_m:
                        mx -= p_perp * (x - a_m)
                        vx -= p_perp
                        nx += p_ax
                M_vals.append(mx)
                V_vals.append(vx)
                N_vals.append(nx)

        member_forces[m.id] = MemberForceResult(
            member_id=m.id,
            member_type=m.member_type,
            story_name=m.story_name,
            length_m=round(L, 3),
            N_i_kN=round(N_i, 2),
            N_j_kN=round(N_j, 2),
            V_i_kN=round(V_vals[0], 2),
            V_j_kN=round(V_vals[-1], 2),
            M_i_kNm=round(M_vals[0], 2),
            M_j_kNm=round(M_vals[-1], 2),
            M_max_pos_kNm=round(max(M_vals), 2),
            M_min_neg_kNm=round(min(M_vals), 2),
            V_max_abs_kN=round(max(abs(v) for v in V_vals), 2),
            N_max_comp_kN=round(max(N_vals), 2),
            x_pts=[round(float(x), 4) for x in xs],
            M_pts=[round(float(v), 3) for v in M_vals],
            V_pts=[round(float(v), 3) for v in V_vals],
            N_pts=[round(float(v), 3) for v in N_vals],
        )

    return FrameSolution(
        combo_code=combo_code,
        displacements=displacements,
        reactions=reactions,
        member_forces=member_forces,
        max_drift_mm=round(max_ux * 1000.0, 2),
        spring_reactions=spring_reactions,
    )
