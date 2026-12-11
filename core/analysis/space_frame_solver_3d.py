"""Bộ giải FEM Khung không gian 3D (6 bậc tự do/nút: ux, uy, uz, rx, ry, rz) hỗ trợ Sàn cứng (Rigid Diaphragm)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

import numpy as np


@dataclass
class FrameNode3D:
    id: int
    x_m: float
    y_m: float
    z_m: float
    label: str = ""
    level_idx: int = 0
    restraints: Tuple[bool, bool, bool, bool, bool, bool] = (False, False, False, False, False, False)


@dataclass
class FrameMember3D:
    id: str
    node_i: int
    node_j: int
    member_type: str       # "beam" | "column"
    story_name: str
    b_mm: int              # Bề rộng dầm; hoặc cạnh phương X của cột
    h_mm: int              # Chiều cao dầm; hoặc cạnh phương Y của cột
    E_MPa: float
    nu: float = 0.20
    axis_dir: str = "X"    # "X" | "Y" | "Z"
    iy_scale: float = 1.0  # Hệ số chiết giảm độ cứng uốn mặt phẳng x'-z' (0.5 dầm, 0.7 cột cho SLS gió)
    iz_scale: float = 1.0  # Hệ số chiết giảm độ cứng uốn mặt phẳng x'-y'
    j_scale: float = 1.0   # Hệ số chiết giảm độ cứng xoắn
    custom_props: Optional[Tuple[float, float, float, float]] = None  # (A, Iy, Iz, J) cho lõi vách tương đương
    use_timoshenko: bool = False
    rigid_i_m: float = 0.0
    rigid_j_m: float = 0.0
    end_release: str = "fixed_fixed"  # "fixed_fixed" | "pin_pin" | "semi_fixed" | "cantilever"
    ecc_i_m: Tuple[float, float, float] = (0.0, 0.0, 0.0)
    ecc_j_m: Tuple[float, float, float] = (0.0, 0.0, 0.0)
    parent_member_id: str = ""

    @property
    def area_m2(self) -> float:
        return (self.b_mm / 1000.0) * (self.h_mm / 1000.0)

    @property
    def E_kN_m2(self) -> float:
        return self.E_MPa * 1000.0

    @property
    def G_kN_m2(self) -> float:
        return self.E_kN_m2 / (2.0 * (1.0 + self.nu))

    def section_properties(self) -> Tuple[float, float, float, float]:
        """Trả về (A, Iy_local, Iz_local, J) tính theo đơn vị m^2 và m^4."""
        if self.custom_props is not None:
            a_c, iy_c, iz_c, j_c = self.custom_props
            return (
                float(a_c),
                float(iy_c) * self.iy_scale,
                float(iz_c) * self.iz_scale,
                float(j_c) * self.j_scale,
            )
        b = self.b_mm / 1000.0
        h = self.h_mm / 1000.0
        A = b * h
        if self.member_type in ("column", "wall"):
            # Cột thẳng đứng (x' = +Z, y' = +Y, z' = -X), quy ước đồng bộ khung 2D X/Y:
            # - Uốn phương X (trong mặt phẳng x'-z', xoay quanh y'): cạnh h nằm dọc X, cạnh b nằm dọc Y -> Iy = b * h^3 / 12
            # - Uốn phương Y (trong mặt phẳng x'-y', xoay quanh z'): cạnh b nằm dọc Y, cạnh h nằm dọc X -> Iz = h * b^3 / 12
            Iy = (b * (h ** 3) / 12.0) * self.iy_scale
            Iz = (h * (b ** 3) / 12.0) * self.iz_scale
        else:
            # Dầm nằm ngang (z' = +Z hướng lên, y' = z' x x' nằm ngang):
            # - Uốn đứng (trong mặt phẳng x'-z', xoay quanh y'): chiều cao tiết diện h, bề rộng b -> Iy = b * h^3 / 12
            # - Uốn ngang (trong mặt phẳng x'-y', xoay quanh z'): Iz = h * b^3 / 12
            Iy = (b * (h ** 3) / 12.0) * self.iy_scale
            Iz = (h * (b ** 3) / 12.0) * self.iz_scale

        a_long = max(b, h)
        c_short = min(b, h)
        ratio = c_short / max(a_long, 1e-9)
        J_raw = a_long * (c_short ** 3) * (1.0 / 3.0 - 0.21 * ratio * (1.0 - (ratio ** 4) / 12.0))
        J = max(J_raw, 1e-9) * self.j_scale
        return A, Iy, Iz, J


@dataclass
class MemberForce3D:
    member_id: str
    member_type: str
    story_name: str
    length_m: float
    # Nội lực tại đầu thanh (kN, kNm)
    N_i_kN: float
    N_j_kN: float
    Vy_i_kN: float     # Lực cắt phương y' (dầm: cắt ngang; cột: cắt phương Y)
    Vy_j_kN: float
    Vz_i_kN: float     # Lực cắt phương z' (dầm: cắt đứng; cột: cắt phương X)
    Vz_j_kN: float
    T_kNm: float       # Mô-men xoắn St. Venant dọc trục x'
    My_i_kNm: float    # Mô-men uốn quanh y' (dầm: uốn đứng; cột: uốn phương X)
    My_j_kNm: float
    Mz_i_kNm: float    # Mô-men uốn quanh z' (dầm: uốn ngang; cột: uốn phương Y)
    Mz_j_kNm: float
    # Giá trị bao tiện dụng cho dầm & cột
    M_left_kNm: float = 0.0
    M_right_kNm: float = 0.0
    M_mid_max_kNm: float = 0.0
    M_max_abs_kNm: float = 0.0
    V_max_abs_kN: float = 0.0
    N_max_comp_kN: float = 0.0
    Mx_col_max_kNm: float = 0.0
    My_col_max_kNm: float = 0.0
    Vx_col_max_kN: float = 0.0
    Vy_col_max_kN: float = 0.0


@dataclass
class FrameSolution3D:
    combo_code: str
    displacements: Dict[int, Tuple[float, float, float, float, float, float]]  # (ux, uy, uz, rx, ry, rz)
    reactions: Dict[int, Tuple[float, float, float, float, float, float]]      # (Rx, Ry, Rz, Mx, My, Mz)
    member_forces: Dict[str, MemberForce3D]
    max_drift_x_mm: float = 0.0
    max_drift_y_mm: float = 0.0
    equilibrium_err_kN: float = 0.0
    total_base_Rz_kN: float = 0.0
    total_base_Rx_kN: float = 0.0
    total_base_Ry_kN: float = 0.0


def _local_axes_3d(ni: FrameNode3D, nj: FrameNode3D) -> Tuple[float, np.ndarray]:
    """Trả về chiều dài L và ma trận xoay 3x3 R (hàng là các vector đơn vị x', y', z' trong hệ toàn cục)."""
    dx = nj.x_m - ni.x_m
    dy = nj.y_m - ni.y_m
    dz = nj.z_m - ni.z_m
    L = float(np.sqrt(dx * dx + dy * dy + dz * dz))
    if L <= 1e-9:
        raise ValueError(f"Chiều dài phần tử 3D quá nhỏ giữa nút {ni.id} và {nj.id}")

    ex = np.array([dx / L, dy / L, dz / L], dtype=float)
    if abs(ex[2]) > 0.999:
        # Thanh thẳng đứng (cột / cổ móng): y' = +Y toàn cục, z' = x' x y' = (-sgn(ex_z), 0, 0)
        ey = np.array([0.0, 1.0, 0.0], dtype=float)
        ez = np.cross(ex, ey)
        ez = ez / np.linalg.norm(ez)
    else:
        # Thanh nằm ngang / nghiêng (dầm): z' hướng lên (+Z toàn cục), y' = z' x x'
        up = np.array([0.0, 0.0, 1.0], dtype=float)
        ey = np.cross(up, ex)
        ey = ey / np.linalg.norm(ey)
        ez = np.cross(ex, ey)
        ez = ez / np.linalg.norm(ez)

    R = np.vstack([ex, ey, ez])
    return L, R


def _local_stiffness_3d(E: float, G: float, A: float, Iy: float, Iz: float, J: float, L: float) -> np.ndarray:
    """Ma trận độ cứng địa phương 12x12 cho phần tử thanh không gian Euler-Bernoulli 3D."""
    k = np.zeros((12, 12), dtype=float)
    L2 = L * L
    L3 = L2 * L

    # 1. Dọc trục (0, 6)
    ea_l = E * A / L
    k[0, 0] = k[6, 6] = ea_l
    k[0, 6] = k[6, 0] = -ea_l

    # 2. Xoắn St. Venant (3, 9)
    gj_l = G * J / L
    k[3, 3] = k[9, 9] = gj_l
    k[3, 9] = k[9, 3] = -gj_l

    # 3. Uốn trong mặt phẳng x'-y' (v = 1, 7; rz = 5, 11) -> Iz, v' = +rz
    eiz = E * Iz
    k[1, 1] = k[7, 7] = 12.0 * eiz / L3
    k[1, 7] = k[7, 1] = -12.0 * eiz / L3
    k[1, 5] = k[5, 1] = k[1, 11] = k[11, 1] = 6.0 * eiz / L2
    k[7, 5] = k[5, 7] = k[7, 11] = k[11, 7] = -6.0 * eiz / L2
    k[5, 5] = k[11, 11] = 4.0 * eiz / L
    k[5, 11] = k[11, 5] = 2.0 * eiz / L

    # 4. Uốn trong mặt phẳng x'-z' (w = 2, 8; ry = 4, 10) -> Iy, w' = -ry
    eiy = E * Iy
    k[2, 2] = k[8, 8] = 12.0 * eiy / L3
    k[2, 8] = k[8, 2] = -12.0 * eiy / L3
    k[2, 4] = k[4, 2] = k[2, 10] = k[10, 2] = -6.0 * eiy / L2
    k[8, 4] = k[4, 8] = k[8, 10] = k[10, 8] = 6.0 * eiy / L2
    k[4, 4] = k[10, 10] = 4.0 * eiy / L
    k[4, 10] = k[10, 4] = 2.0 * eiy / L

    return k


def _transformation_3d(R: np.ndarray) -> np.ndarray:
    """Ma trận biến đổi 12x12 từ tọa độ toàn cục sang địa phương (khối chéo R)."""
    T = np.zeros((12, 12), dtype=float)
    for blk in range(4):
        s = blk * 3
        T[s : s + 3, s : s + 3] = R
    return T


def _fixed_end_udl_local_3d(w_down: float, L: float) -> np.ndarray:
    """Vector phản lực ngàm đầu thanh địa phương cho tải UDL hướng -z' (w_down > 0, kN/m)."""
    f = np.zeros(12, dtype=float)
    if abs(w_down) <= 1e-12:
        return f
    f[2] = w_down * L / 2.0
    f[4] = -w_down * L * L / 12.0
    f[8] = w_down * L / 2.0
    f[10] = w_down * L * L / 12.0
    return f


def _fixed_end_point_local_3d(p_down: float, a_m: float, L: float) -> np.ndarray:
    """Vector phản lực ngàm đầu thanh địa phương cho tải tập trung hướng -z' tại vị trí a_m từ nút i."""
    f = np.zeros(12, dtype=float)
    if abs(p_down) <= 1e-12 or L <= 1e-9:
        return f
    a = max(0.0, min(L, float(a_m)))
    b = L - a
    L2 = L * L
    L3 = L2 * L
    f[2] = p_down * (b * b * (3.0 * a + b)) / L3
    f[4] = -p_down * (a * b * b) / L2
    f[8] = p_down * (a * a * (a + 3.0 * b)) / L3
    f[10] = p_down * (a * a * b) / L2
    return f


def solve_space_frame_3d(
    nodes: List[FrameNode3D],
    members: List[FrameMember3D],
    nodal_loads: Dict[int, Tuple[float, float, float, float, float, float]],
    member_udls: Dict[str, float],
    combo_code: str = "ULS-1",
    member_point_loads: Optional[Dict[str, List[Tuple[float, float]]]] = None,
    diaphragm_levels: Optional[List[int]] = None,
    nodal_springs: Optional[Dict[int, Tuple[float, float, float, float, float, float]]] = None,
) -> FrameSolution3D:
    """
    Giải hệ khung không gian 3D bằng phương pháp độ cứng trực tiếp (6 DOF/nút).
    Hỗ trợ tùy chọn ràng buộc Sàn cứng trong mặt phẳng (Master-Slave Rigid Diaphragm) theo tầng.
    """
    node_map = {n.id: idx for idx, n in enumerate(nodes)}
    n_nodes = len(nodes)
    n_dof = 6 * n_nodes

    K = np.zeros((n_dof, n_dof), dtype=float)
    F = np.zeros(n_dof, dtype=float)

    for nid, loads in nodal_loads.items():
        if nid not in node_map:
            continue
        idx = node_map[nid]
        for d in range(6):
            F[6 * idx + d] += float(loads[d])

    elem_cache: List[Tuple[FrameMember3D, float, np.ndarray, np.ndarray, Optional[np.ndarray], np.ndarray, float, List[Tuple[float, float]], List[int]]] = []
    pts_map = member_point_loads or {}

    for m in members:
        i_idx = node_map[m.node_i]
        j_idx = node_map[m.node_j]
        ni = nodes[i_idx]
        nj = nodes[j_idx]

        L, R = _local_axes_3d(ni, nj)
        A, Iy, Iz, J = m.section_properties()
        _use_tim3 = bool(getattr(m, "use_timoshenko", False)) and (m.custom_props is None)
        _ri3 = float(getattr(m, "rigid_i_m", 0.0) or 0.0) if m.custom_props is None else 0.0
        _rj3 = float(getattr(m, "rigid_j_m", 0.0) or 0.0) if m.custom_props is None else 0.0
        if _use_tim3 or _ri3 > 1e-9 or _rj3 > 1e-9:
            from core.analysis.advanced_fem_mechanics import (
                fixed_end_point_3d_timoshenko_rigid,
                fixed_end_udl_3d_rigid,
                local_stiffness_3d_timoshenko,
            )
            k_loc, _ai3, _aj3, _l03, _phiy3, _phiz3 = local_stiffness_3d_timoshenko(
                m.E_kN_m2, m.G_kN_m2, A, Iy, Iz, J, L,
                use_timoshenko=_use_tim3, rigid_i_m=_ri3, rigid_j_m=_rj3,
            )
        else:
            k_loc = _local_stiffness_3d(m.E_kN_m2, m.G_kN_m2, A, Iy, Iz, J, L)
            _ai3, _aj3, _phiy3 = 0.0, 0.0, 0.0
        w_down = float(member_udls.get(m.id, 0.0)) if m.member_type == "beam" else 0.0
        m_pts = list(pts_map.get(m.id, [])) if m.member_type == "beam" else []

        if _ai3 > 1e-9 or _aj3 > 1e-9:
            f_fix_loc = fixed_end_udl_3d_rigid(w_down, L, _ai3, _aj3)
        else:
            f_fix_loc = _fixed_end_udl_local_3d(w_down, L)
        for a_m, p_down in m_pts:
            if _use_tim3 or _ai3 > 1e-9 or _aj3 > 1e-9:
                f_fix_loc = f_fix_loc + fixed_end_point_3d_timoshenko_rigid(p_down, a_m, L, _ai3, _aj3, phi_y=_phiy3)
            else:
                f_fix_loc += _fixed_end_point_local_3d(p_down, a_m, L)

        # Khử tĩnh học (Static Condensation) cho giải phóng liên kết đầu thanh (End Releases: pin_pin / semi_fixed)
        _end_rel = str(getattr(m, "end_release", "fixed_fixed") or "fixed_fixed")
        if m.member_type == "beam" and _end_rel in ("pin_pin", "semi_fixed"):
            from core.analysis.eccentricity_and_release_3d import (
                condense_local_stiffness_and_fef_3d,
                resolve_release_dofs_from_mode,
            )
            _rel_dofs, _rel_alpha = resolve_release_dofs_from_mode(_end_rel)
            k_loc, f_fix_loc = condense_local_stiffness_and_fef_3d(k_loc, f_fix_loc, _rel_dofs, _rel_alpha)

        T = _transformation_3d(R)
        k_glob = T.T @ k_loc @ T
        f_fix_glob = T.T @ f_fix_loc

        # Biến đổi lệch tâm cứng chuẩn ETABS (Insertion Point / Rigid Offset) khi phần tử có lệch tâm khác 0
        _ecc_i = tuple(getattr(m, "ecc_i_m", (0.0, 0.0, 0.0)) or (0.0, 0.0, 0.0))
        _ecc_j = tuple(getattr(m, "ecc_j_m", (0.0, 0.0, 0.0)) or (0.0, 0.0, 0.0))
        T_off: Optional[np.ndarray] = None
        if any(abs(float(v)) > 1e-6 for v in (*_ecc_i, *_ecc_j)):
            from core.analysis.eccentricity_and_release_3d import apply_rigid_offset_3d
            k_glob, f_fix_glob, T_off = apply_rigid_offset_3d(k_glob, f_fix_glob, _ecc_i, _ecc_j)

        f_eq_glob = -f_fix_glob

        dofs = [6 * i_idx + d for d in range(6)] + [6 * j_idx + d for d in range(6)]
        for a_loc, a_glob in enumerate(dofs):
            F[a_glob] += f_eq_glob[a_loc]
            for b_loc, b_glob in enumerate(dofs):
                K[a_glob, b_glob] += k_glob[a_loc, b_loc]

        elem_cache.append((m, L, k_loc, T, T_off, f_fix_loc, w_down, m_pts, dofs))

    # Lắp độ cứng gối đàn hồi (vách chắn đất tầng hầm / liên kết nền) vào đường chéo K
    if nodal_springs:
        for nid, sp in nodal_springs.items():
            if nid not in node_map:
                continue
            idx = node_map[nid]
            for d in range(6):
                kv = float(sp[d])
                if kv > 0.0:
                    K[6 * idx + d, 6 * idx + d] += kv

    # Xác định bậc tự do bị ngàm (fixed)
    fixed_set = set()
    for n in nodes:
        idx = node_map[n.id]
        for d in range(6):
            if n.restraints[d]:
                fixed_set.add(6 * idx + d)

    # Nếu bật Sàn cứng (Rigid Diaphragm): biến đổi Master-Slave cho các nút tự do thuộc cùng tầng
    #   ux_i = ux_M - (y_i - y_M) * rz_M
    #   uy_i = uy_M + (x_i - x_M) * rz_M
    #   rz_i = rz_M
    # Còn uz_i, rx_i, ry_i vẫn hoàn toàn độc lập tại từng nút.
    connected_node_ids = {m.node_i for m in members} | {m.node_j for m in members}
    diaph_set = set(diaphragm_levels or [])
    level_nodes: Dict[int, List[FrameNode3D]] = {}
    for n in nodes:
        if n.level_idx in diaph_set and (n.id in connected_node_ids) and not any(n.restraints):
            level_nodes.setdefault(n.level_idx, []).append(n)

    # Xây dựng ma trận chiếu P (n_dof x n_reduced) sao cho U_full = P @ U_red
    slave_dof_map: Dict[int, List[Tuple[int, float]]] = {}
    master_dofs_by_level: Dict[int, Tuple[int, int, int]] = {}  # level -> (col_ux, col_uy, col_rz)
    red_cols: List[int] = []  # Lưu mapping cột reduced -> nguồn

    # Các bậc tự do thuộc diaphragm (ux, uy, rz của nút trong tầng >= 2 nút) sẽ thay bằng 3 bậc master/tầng
    diaph_replaced_dofs = set()
    valid_diaph_levels: List[int] = []
    for lvl in sorted(level_nodes.keys()):
        lnodes = level_nodes[lvl]
        if len(lnodes) >= 2:
            valid_diaph_levels.append(lvl)
            for n in lnodes:
                idx = node_map[n.id]
                diaph_replaced_dofs.add(6 * idx + 0)
                diaph_replaced_dofs.add(6 * idx + 1)
                diaph_replaced_dofs.add(6 * idx + 5)

    free_indep_dofs = [d for d in range(n_dof) if d not in fixed_set and d not in diaph_replaced_dofs]
    n_indep = len(free_indep_dofs)
    n_red = n_indep + 3 * len(valid_diaph_levels)

    P = np.zeros((n_dof, n_red), dtype=float)
    for col_i, dof_g in enumerate(free_indep_dofs):
        P[dof_g, col_i] = 1.0

    for k_lvl, lvl in enumerate(valid_diaph_levels):
        lnodes = level_nodes[lvl]
        xc = float(np.mean([n.x_m for n in lnodes]))
        yc = float(np.mean([n.y_m for n in lnodes]))
        c_ux = n_indep + 3 * k_lvl + 0
        c_uy = n_indep + 3 * k_lvl + 1
        c_rz = n_indep + 3 * k_lvl + 2
        master_dofs_by_level[lvl] = (c_ux, c_uy, c_rz)
        for n in lnodes:
            idx = node_map[n.id]
            dx_c = n.x_m - xc
            dy_c = n.y_m - yc
            P[6 * idx + 0, c_ux] = 1.0
            P[6 * idx + 0, c_rz] = -dy_c
            P[6 * idx + 1, c_uy] = 1.0
            P[6 * idx + 1, c_rz] = dx_c
            P[6 * idx + 5, c_rz] = 1.0

    K_red = P.T @ K @ P
    F_red = P.T @ F

    try:
        U_red = np.linalg.solve(K_red, F_red)
    except np.linalg.LinAlgError:
        U_red = np.linalg.lstsq(K_red, F_red, rcond=None)[0]

    U = P @ U_red
    R_vec = K @ U - F

    displacements: Dict[int, Tuple[float, float, float, float, float, float]] = {}
    reactions: Dict[int, Tuple[float, float, float, float, float, float]] = {}
    max_ux = 0.0
    max_uy = 0.0
    tot_Rx = 0.0
    tot_Ry = 0.0
    tot_Rz = 0.0

    for n in nodes:
        idx = node_map[n.id]
        u_tup = tuple(float(U[6 * idx + d]) for d in range(6))
        displacements[n.id] = u_tup  # type: ignore[assignment]
        max_ux = max(max_ux, abs(u_tup[0]) * 1000.0)
        max_uy = max(max_uy, abs(u_tup[1]) * 1000.0)
        sp_n = nodal_springs.get(n.id) if nodal_springs else None
        has_sp_n = sp_n is not None and any(float(v) > 0.0 for v in sp_n)
        if any(n.restraints) or has_sp_n:
            r_list = []
            for d in range(6):
                if n.restraints[d]:
                    r_list.append(float(R_vec[6 * idx + d]))
                elif sp_n is not None and float(sp_n[d]) > 0.0:
                    r_list.append(-float(sp_n[d]) * float(U[6 * idx + d]))
                else:
                    r_list.append(0.0)
            r_tup = tuple(r_list)
            reactions[n.id] = r_tup  # type: ignore[assignment]
            tot_Rx += r_tup[0]
            tot_Ry += r_tup[1]
            tot_Rz += r_tup[2]

    # Kiểm tra cân bằng tổng lực ngoài vs phản lực đáy
    ext_Fx = sum(float(v[0]) for v in nodal_loads.values())
    ext_Fy = sum(float(v[1]) for v in nodal_loads.values())
    ext_Fz = sum(float(v[2]) for v in nodal_loads.values())
    for m, L, _, _, _, _, w_down, m_pts, _ in elem_cache:
        if m.member_type == "beam":
            ext_Fz -= w_down * L
            ext_Fz -= sum(float(p) for _, p in m_pts)
    eq_err = float(max(abs(tot_Rx + ext_Fx), abs(tot_Ry + ext_Fy), abs(tot_Rz + ext_Fz)))

    # Trích xuất nội lực từng thanh
    member_forces: Dict[str, MemberForce3D] = {}
    for m, L, k_loc, T, T_off, f_fix_loc, w_down, m_pts, dofs in elem_cache:
        u_elem = U[dofs]
        u_elem_phys = (T_off @ u_elem) if T_off is not None else u_elem
        u_loc = T @ u_elem_phys
        f_loc = k_loc @ u_loc + f_fix_loc

        # Quy ước f_loc: [Fx_i, Fy_i, Fz_i, Mx_i, My_i, Mz_i, Fx_j, Fy_j, Fz_j, Mx_j, My_j, Mz_j]
        N_i = -float(f_loc[0])   # dương là lực nén (N_i = +Fx_i nếu hướng vào thanh -> ngược trục +x' là kéo)
        # Kiểm tra dấu nén: khi đầu j đẩy xuống (-Z = -x' đối với cột đi lên), f_loc[6] < 0, f_loc[0] > 0 -> N = +f_loc[0] là nén!
        N_i_comp = float(f_loc[0])
        N_j_comp = -float(f_loc[6])
        Vy_i = float(f_loc[1])
        Vy_j = -float(f_loc[7])
        Vz_i = float(f_loc[2])
        Vz_j = -float(f_loc[8])
        T_val = float(max(abs(f_loc[3]), abs(f_loc[9])))
        My_i = float(f_loc[4])
        My_j = float(f_loc[10])
        Mz_i = float(f_loc[5])
        Mz_j = float(f_loc[11])

        if m.member_type == "beam":
            # Mô-men uốn đứng dọc dầm: M(0) = My_i (âm = căng thớ trên), M(x) = My_i + Vz_i*x - w*x^2/2 - sum(P*(x-a))
            m_left = My_i
            m_right = -My_j  # Tại x = L: M(L) = -My_j (âm = căng thớ trên)
            xs_sample = list(np.linspace(0.0, L, 25))
            for a_m, _ in m_pts:
                if 0.0 < a_m < L:
                    xs_sample.append(a_m)
            m_vals = []
            for x in xs_sample:
                mx = My_i + Vz_i * x - 0.5 * w_down * x * x
                for a_m, p_down in m_pts:
                    if x > a_m:
                        mx -= p_down * (x - a_m)
                m_vals.append(mx)
            m_mid_pos = max(0.0, float(max(m_vals)))
            m_max_abs = float(max(abs(v) for v in m_vals))
            v_max_abs = float(max(abs(Vz_i), abs(Vz_j)))
            member_forces[m.id] = MemberForce3D(
                member_id=m.id,
                member_type="beam",
                story_name=m.story_name,
                length_m=round(L, 4),
                N_i_kN=round(N_i_comp, 2),
                N_j_kN=round(N_j_comp, 2),
                Vy_i_kN=round(Vy_i, 2),
                Vy_j_kN=round(Vy_j, 2),
                Vz_i_kN=round(Vz_i, 2),
                Vz_j_kN=round(Vz_j, 2),
                T_kNm=round(T_val, 3),
                My_i_kNm=round(My_i, 2),
                My_j_kNm=round(My_j, 2),
                Mz_i_kNm=round(Mz_i, 2),
                Mz_j_kNm=round(Mz_j, 2),
                M_left_kNm=round(m_left, 2),
                M_right_kNm=round(m_right, 2),
                M_mid_max_kNm=round(m_mid_pos, 2),
                M_max_abs_kNm=round(m_max_abs, 2),
                V_max_abs_kN=round(v_max_abs, 2),
                N_max_comp_kN=round(max(N_i_comp, N_j_comp), 2),
            )
        else:
            # Cột / Cổ móng:
            # - Uốn phương X (trong mặt phẳng x'-z', xoay quanh y'): Mx_col = max(|My_i|, |My_j|), Vx_col = max(|Vz_i|, |Vz_j|)
            # - Uốn phương Y (trong mặt phẳng x'-y', xoay quanh z'): My_col = max(|Mz_i|, |Mz_j|), Vy_col = max(|Vy_i|, |Vy_j|)
            mx_col = float(max(abs(My_i), abs(My_j)))
            my_col = float(max(abs(Mz_i), abs(Mz_j)))
            vx_col = float(max(abs(Vz_i), abs(Vz_j)))
            vy_col = float(max(abs(Vy_i), abs(Vy_j)))
            member_forces[m.id] = MemberForce3D(
                member_id=m.id,
                member_type="column",
                story_name=m.story_name,
                length_m=round(L, 4),
                N_i_kN=round(N_i_comp, 2),
                N_j_kN=round(N_j_comp, 2),
                Vy_i_kN=round(Vy_i, 2),
                Vy_j_kN=round(Vy_j, 2),
                Vz_i_kN=round(Vz_i, 2),
                Vz_j_kN=round(Vz_j, 2),
                T_kNm=round(T_val, 3),
                My_i_kNm=round(My_i, 2),
                My_j_kNm=round(My_j, 2),
                Mz_i_kNm=round(Mz_i, 2),
                Mz_j_kNm=round(Mz_j, 2),
                M_left_kNm=round(My_i, 2),
                M_right_kNm=round(My_j, 2),
                M_mid_max_kNm=0.0,
                M_max_abs_kNm=round(max(mx_col, my_col), 2),
                V_max_abs_kN=round(max(vx_col, vy_col), 2),
                N_max_comp_kN=round(max(N_i_comp, N_j_comp), 2),
                Mx_col_max_kNm=round(mx_col, 2),
                My_col_max_kNm=round(my_col, 2),
                Vx_col_max_kN=round(vx_col, 2),
                Vy_col_max_kN=round(vy_col, 2),
            )

    # Tổng hợp tự động nội lực cho các dầm khung bị chia nhỏ (sub-mesh) tại nút giao dầm phụ
    _parent_groups: Dict[str, List[str]] = {}
    for m in members:
        _pid = str(getattr(m, "parent_member_id", "") or "")
        if _pid and m.id in member_forces:
            _parent_groups.setdefault(_pid, []).append(m.id)
    for _pid, _sids in _parent_groups.items():
        if _pid in member_forces or not _sids:
            continue
        _sub_mfs = [member_forces[sid] for sid in _sids]
        _f0, _fl = _sub_mfs[0], _sub_mfs[-1]
        member_forces[_pid] = MemberForce3D(
            member_id=_pid,
            member_type=_f0.member_type,
            story_name=_f0.story_name,
            length_m=round(sum(x.length_m for x in _sub_mfs), 4),
            N_i_kN=_f0.N_i_kN,
            N_j_kN=_fl.N_j_kN,
            Vy_i_kN=_f0.Vy_i_kN,
            Vy_j_kN=_fl.Vy_j_kN,
            Vz_i_kN=_f0.Vz_i_kN,
            Vz_j_kN=_fl.Vz_j_kN,
            T_kNm=round(max(abs(x.T_kNm) for x in _sub_mfs), 3),
            My_i_kNm=_f0.My_i_kNm,
            My_j_kNm=_fl.My_j_kNm,
            Mz_i_kNm=_f0.Mz_i_kNm,
            Mz_j_kNm=_fl.Mz_j_kNm,
            M_left_kNm=_f0.M_left_kNm,
            M_right_kNm=_fl.M_right_kNm,
            M_mid_max_kNm=round(max(x.M_mid_max_kNm for x in _sub_mfs), 2),
            M_max_abs_kNm=round(max(x.M_max_abs_kNm for x in _sub_mfs), 2),
            V_max_abs_kN=round(max(x.V_max_abs_kN for x in _sub_mfs), 2),
            N_max_comp_kN=round(max(x.N_max_comp_kN for x in _sub_mfs), 2),
        )

    return FrameSolution3D(
        combo_code=combo_code,
        displacements=displacements,
        reactions=reactions,
        member_forces=member_forces,
        max_drift_x_mm=round(max_ux, 2),
        max_drift_y_mm=round(max_uy, 2),
        equilibrium_err_kN=round(eq_err, 4),
        total_base_Rz_kN=round(tot_Rz, 2),
        total_base_Rx_kN=round(tot_Rx, 2),
        total_base_Ry_kN=round(tot_Ry, 2),
    )
