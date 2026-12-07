"""Bộ giải FEM 2D cho Khung Zamil tiết diện chữ I tổ hợp vát (TCVN 2737:2023 & TCVN 5575:2024)."""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, Dict, List, Tuple

import numpy as np

from core.analysis.frame_solver import (
    FrameNode,
    _local_stiffness_matrix,
    _transformation_matrix,
)
from core.steel.zamil_geometry import (
    ISectionProps,
    build_zamil_geometry_summary,
    calc_i_section_props,
)
from core.steel.zamil_loads import calc_zamil_loads_bundle
from models.project_model import ProjectInfo
from models.steel_zamil_model import SteelZamilConfig


@dataclass
class ZamilFemSegment:
    """Một đoạn phần tử khung Zamil rời rạc với tiết diện chữ I đại diện ở giữa đoạn."""

    seg_id: str
    group_code: str           # "C1_L" | "C1_R" | "C2" | "R1_L" | "R2_L" | "R2_R" | "R1_R"
    group_label: str
    role: str                 # "column" | "rafter"
    span_idx: int             # 0 hoặc 1 (đối với khung 2 nhịp)
    half_side: str            # "left" | "right" | "mid"
    node_i: int
    node_j: int
    x_i: float
    y_i: float
    x_j: float
    y_j: float
    length_m: float
    h_i_mm: float
    h_j_mm: float
    section: ISectionProps
    E_MPa: float
    wall_face: str = ""       # "wall_D" | "wall_E" | "roof_H" | "roof_J" | ""

    @property
    def area_m2(self) -> float:
        return self.section.area_cm2 * 1e-4

    @property
    def inertia_m4(self) -> float:
        return self.section.Ix_cm4 * 1e-8

    @property
    def E_kN_m2(self) -> float:
        return self.E_MPa * 1000.0


@dataclass
class ZamilSegmentForce:
    seg_id: str
    group_code: str
    role: str
    N_i_kN: float             # > 0 là nén, < 0 là kéo
    N_j_kN: float
    V_i_kN: float
    V_j_kN: float
    M_i_kNm: float            # > 0 căng thớ dưới/trong, < 0 căng thớ trên/ngoài
    M_j_kNm: float
    M_mid_kNm: float
    M_max_abs_kNm: float
    V_max_abs_kN: float
    N_comp_max_kN: float
    N_tens_min_kN: float


@dataclass
class ZamilComboResult:
    combo_code: str
    state: str
    desc: str
    displacements: Dict[int, Tuple[float, float, float]]  # node_id -> (ux_m, uy_m, rz_rad)
    reactions: Dict[int, Tuple[float, float, float]]      # node_id -> (Rx_kN, Ry_kN, Mz_kNm)
    segment_forces: Dict[str, ZamilSegmentForce]
    max_eave_drift_mm: float
    max_ridge_deflection_mm: float
    eq_err_Fx_kN: float
    eq_err_Fy_kN: float


def build_zamil_fem_mesh(cfg: SteelZamilConfig) -> Dict[str, Any]:
    """Rời rạc hóa khung Zamil 1–2 nhịp thành mạng nút & phần tử vát (tự chèn nút vai cầu trục nếu bật)."""
    geom = build_zamil_geometry_summary(cfg)
    E_MPa = float(geom["material"]["E_MPa"])
    L = geom["span_m"]
    n_sp = geom["num_spans"]
    He = geom["eave_height_m"]
    Hr = geom["ridge_height_m"]
    hx = geom["haunch_x_m"]
    slope = (Hr - He) / (0.5 * L)
    is_fixed = str(cfg.base_support) == "Ngàm"
    base_restraint = (True, True, is_fixed)

    nodes: List[FrameNode] = []
    coord_to_nid: Dict[Tuple[int, int], int] = {}

    def _get_or_add_node(x: float, y: float, label: str = "", restraint: Tuple[bool, bool, bool] = (False, False, False)) -> int:
        key = (int(round(x * 1000.0)), int(round(y * 1000.0)))
        if key in coord_to_nid:
            nid = coord_to_nid[key]
            if any(restraint):
                nodes[nid].restraints = (
                    nodes[nid].restraints[0] or restraint[0],
                    nodes[nid].restraints[1] or restraint[1],
                    nodes[nid].restraints[2] or restraint[2],
                )
            if label and not nodes[nid].label:
                nodes[nid].label = label
            return nid
        nid = len(nodes)
        nodes.append(FrameNode(id=nid, x_m=round(x, 4), y_m=round(y, 4), label=label, restraints=restraint))
        coord_to_nid[key] = nid
        return nid

    segments: List[ZamilFemSegment] = []

    def _add_tapered_chain(
        prefix: str,
        group_code: str,
        group_label: str,
        role: str,
        span_idx: int,
        half_side: str,
        p0: Tuple[float, float],
        p1: Tuple[float, float],
        h0_mm: float,
        h1_mm: float,
        bf_mm: float,
        tw_mm: float,
        tf_mm: float,
        fracs: List[float],
        wall_face: str = "",
        start_restraint: Tuple[bool, bool, bool] = (False, False, False),
        start_label: str = "",
        end_label: str = "",
    ) -> List[int]:
        pts_nids: List[int] = []
        for idx, t in enumerate(fracs):
            x = p0[0] + t * (p1[0] - p0[0])
            y = p0[1] + t * (p1[1] - p0[1])
            lbl = start_label if idx == 0 else (end_label if idx == len(fracs) - 1 else "")
            rst = start_restraint if idx == 0 else (False, False, False)
            pts_nids.append(_get_or_add_node(x, y, label=lbl, restraint=rst))

        for k in range(len(fracs) - 1):
            t0, t1 = fracs[k], fracs[k + 1]
            tm = 0.5 * (t0 + t1)
            hi = h0_mm + t0 * (h1_mm - h0_mm)
            hj = h0_mm + t1 * (h1_mm - h0_mm)
            hm = h0_mm + tm * (h1_mm - h0_mm)
            ni = nodes[pts_nids[k]]
            nj = nodes[pts_nids[k + 1]]
            seg_len = math.hypot(nj.x_m - ni.x_m, nj.y_m - ni.y_m)
            sec = calc_i_section_props(f"{prefix}-{k + 1}", hm, bf_mm, tw_mm, tf_mm)
            segments.append(
                ZamilFemSegment(
                    seg_id=f"{prefix}-{k + 1}",
                    group_code=group_code,
                    group_label=group_label,
                    role=role,
                    span_idx=span_idx,
                    half_side=half_side,
                    node_i=ni.id,
                    node_j=nj.id,
                    x_i=ni.x_m,
                    y_i=ni.y_m,
                    x_j=nj.x_m,
                    y_j=nj.y_m,
                    length_m=round(seg_len, 4),
                    h_i_mm=round(hi, 1),
                    h_j_mm=round(hj, 1),
                    section=sec,
                    E_MPa=E_MPa,
                    wall_face=wall_face,
                )
            )
        return pts_nids

    # Điểm chia dọc cột biên (4 đoạn + chèn cao độ vai cầu trục nếu bật)
    col_fracs = [0.0, 0.25, 0.50, 0.75, 1.0]
    crane_z = min(float(cfg.crane_bracket_height_m), He - 0.8) if cfg.crane_enabled else -1.0
    if cfg.crane_enabled and 0.1 * He < crane_z < 0.95 * He:
        tc = round(crane_z / He, 4)
        if all(abs(tc - f) > 0.03 for f in col_fracs):
            col_fracs.append(tc)
            col_fracs.sort()

    # 1. Cột biên trái (Tường D)
    left_col_nids = _add_tapered_chain(
        "C1L", "C1_L", "Cột biên trái (C1)", "column", 0, "left",
        (0.0, 0.0), (0.0, He),
        cfg.col_h_bot_mm, cfg.col_h_top_mm, cfg.col_bf_mm, cfg.col_tw_mm, cfg.col_tf_mm,
        col_fracs, wall_face="wall_D", start_restraint=base_restraint,
        start_label="Chân cột trái", end_label="Vai cột trái",
    )

    # 2. Cột biên phải (Tường E)
    W = geom["total_width_m"]
    right_col_nids = _add_tapered_chain(
        "C1R", "C1_R", "Cột biên phải (C1)", "column", n_sp - 1, "right",
        (W, 0.0), (W, He),
        cfg.col_h_bot_mm, cfg.col_h_top_mm, cfg.col_bf_mm, cfg.col_tw_mm, cfg.col_tf_mm,
        col_fracs, wall_face="wall_E", start_restraint=base_restraint,
        start_label="Chân cột phải", end_label="Vai cột phải",
    )

    # 3. Cột giữa (khi khung 2 nhịp)
    mid_col_nids: List[int] = []
    if n_sp == 2:
        mid_col_nids = _add_tapered_chain(
            "C2M", "C2", "Cột giữa (C2)", "column", 0, "mid",
            (L, 0.0), (L, He),
            cfg.mid_col_h_mm, cfg.mid_col_h_mm, cfg.mid_col_bf_mm, cfg.mid_col_tw_mm, cfg.mid_col_tf_mm,
            col_fracs, wall_face="", start_restraint=base_restraint,
            start_label="Chân cột giữa", end_label="Vai cột giữa",
        )

    # 4. Kèo mái vát cho từng nhịp (4 đoạn nách R1 + 4 đoạn giữa–đỉnh R2 mỗi nửa mái)
    f4 = [0.0, 0.25, 0.50, 0.75, 1.0]
    eave_nids: List[int] = [left_col_nids[-1], right_col_nids[-1]]
    ridge_nids: List[int] = []
    for sp_i in range(n_sp):
        x0 = sp_i * L
        xm = x0 + 0.5 * L
        x1 = x0 + L
        z_h = He + hx * slope
        tag = "" if n_sp == 1 else f"S{sp_i + 1}_"

        # Nửa trái nhịp: mái H (đón gió khi gió thổi +X)
        _add_tapered_chain(
            f"{tag}R1L", "R1_L", "Kèo nách trái (R1)", "rafter", sp_i, "left",
            (x0, He), (x0 + hx, z_h),
            cfg.rafter_h_eave_mm, cfg.rafter_h_mid_mm, cfg.rafter_bf_mm, cfg.rafter_tw_mm, cfg.rafter_tf_mm,
            f4, wall_face="roof_H",
        )
        r2l_nids = _add_tapered_chain(
            f"{tag}R2L", "R2_L", "Kèo giữa–đỉnh trái (R2)", "rafter", sp_i, "left",
            (x0 + hx, z_h), (xm, Hr),
            cfg.rafter_h_mid_mm, cfg.rafter_h_ridge_mm, cfg.rafter_bf_mm, cfg.rafter_tw_mm, cfg.rafter_tf_mm,
            f4, wall_face="roof_H", end_label=f"Đỉnh mái {sp_i + 1}" if n_sp == 2 else "Đỉnh mái",
        )
        ridge_nids.append(r2l_nids[-1])

        # Nửa phải nhịp: mái J (khuất gió khi gió thổi +X)
        _add_tapered_chain(
            f"{tag}R2R", "R2_R", "Kèo giữa–đỉnh phải (R2)", "rafter", sp_i, "right",
            (xm, Hr), (x1 - hx, z_h),
            cfg.rafter_h_ridge_mm, cfg.rafter_h_mid_mm, cfg.rafter_bf_mm, cfg.rafter_tw_mm, cfg.rafter_tf_mm,
            f4, wall_face="roof_J",
        )
        _add_tapered_chain(
            f"{tag}R1R", "R1_R", "Kèo nách phải (R1)", "rafter", sp_i, "right",
            (x1 - hx, z_h), (x1, He),
            cfg.rafter_h_mid_mm, cfg.rafter_h_eave_mm, cfg.rafter_bf_mm, cfg.rafter_tw_mm, cfg.rafter_tf_mm,
            f4, wall_face="roof_J",
        )

    base_nids = [left_col_nids[0], right_col_nids[0]] + ([mid_col_nids[0]] if mid_col_nids else [])
    crane_left_nid = None
    crane_right_nid = None
    if cfg.crane_enabled and crane_z > 0:
        crane_left_nid = min(left_col_nids, key=lambda nid: abs(nodes[nid].y_m - crane_z))
        crane_right_nid = min(right_col_nids, key=lambda nid: abs(nodes[nid].y_m - crane_z))

    return {
        "geom": geom,
        "nodes": nodes,
        "segments": segments,
        "base_nids": base_nids,
        "eave_nids": eave_nids,
        "ridge_nids": ridge_nids,
        "crane_left_nid": crane_left_nid,
        "crane_right_nid": crane_right_nid,
    }


def _solve_basic_case(
    nodes: List[FrameNode],
    segments: List[ZamilFemSegment],
    seg_global_loads: Dict[str, Tuple[float, float]],   # seg_id -> (fx_kN_per_m_len, fy_kN_per_m_len)
    nodal_loads: Dict[int, Tuple[float, float, float]],  # node_id -> (Fx_kN, Fy_kN, Mz_kNm)
) -> Dict[str, Any]:
    """
    Giải 1 trường hợp tải cơ bản bằng phương pháp phần tử hữu hạn độ cứng trực tiếp 2D:
    - Tải phân bố đều trên từng phần tử theo vector toàn cục (fx, fy) kN/m chiều dài phần tử.
    - Bảo đảm cân bằng tĩnh học tổng thể và nội lực hai đầu thanh chính xác tuyệt đối.
    """
    n_nodes = len(nodes)
    n_dof = 3 * n_nodes
    K = np.zeros((n_dof, n_dof), dtype=float)
    F = np.zeros(n_dof, dtype=float)

    total_applied_Fx = 0.0
    total_applied_Fy = 0.0

    for nid, (fx, fy, mz) in nodal_loads.items():
        F[3 * nid + 0] += fx
        F[3 * nid + 1] += fy
        F[3 * nid + 2] += mz
        total_applied_Fx += fx
        total_applied_Fy += fy

    elem_cache = []
    for seg in segments:
        ni, nj = nodes[seg.node_i], nodes[seg.node_j]
        dx = nj.x_m - ni.x_m
        dy = nj.y_m - ni.y_m
        L = math.hypot(dx, dy)
        c, s = dx / L, dy / L

        k_loc = _local_stiffness_matrix(seg.E_kN_m2, seg.area_m2, seg.inertia_m4, L)
        T = _transformation_matrix(c, s)
        k_glob = T.T @ k_loc @ T

        dofs = [
            3 * seg.node_i, 3 * seg.node_i + 1, 3 * seg.node_i + 2,
            3 * seg.node_j, 3 * seg.node_j + 1, 3 * seg.node_j + 2,
        ]
        for a in range(6):
            for b in range(6):
                K[dofs[a], dofs[b]] += k_glob[a, b]

        fx_l, fy_l = seg_global_loads.get(seg.seg_id, (0.0, 0.0))
        total_applied_Fx += fx_l * L
        total_applied_Fy += fy_l * L

        # Chiếu tải phân bố toàn cục lên hệ địa phương phần tử (+x_loc dọc thanh i->j; +y_loc vuông góc trái)
        q_ax = fx_l * c + fy_l * s
        q_perp = -fx_l * s + fy_l * c

        # Lực nút tương đương cùng chiều tải trong hệ địa phương
        f_eq_loc = np.array(
            [
                q_ax * L / 2.0,
                q_perp * L / 2.0,
                q_perp * (L ** 2) / 12.0,
                q_ax * L / 2.0,
                q_perp * L / 2.0,
                -q_perp * (L ** 2) / 12.0,
            ],
            dtype=float,
        )
        f_eq_glob = T.T @ f_eq_loc
        for a in range(6):
            F[dofs[a]] += f_eq_glob[a]

        elem_cache.append((seg, L, k_loc, T, dofs, f_eq_loc, q_perp))

    fixed_dofs = []
    free_dofs = []
    for n in nodes:
        for local_d, is_fix in enumerate(n.restraints):
            g = 3 * n.id + local_d
            if is_fix:
                fixed_dofs.append(g)
            else:
                free_dofs.append(g)

    U = np.zeros(n_dof, dtype=float)
    if free_dofs:
        K_ff = K[np.ix_(free_dofs, free_dofs)]
        F_f = F[free_dofs]
        U_f = np.linalg.solve(K_ff, F_f)
        U[free_dofs] = U_f

    R_all = K @ U - F
    displacements: Dict[int, Tuple[float, float, float]] = {
        n.id: (float(U[3 * n.id]), float(U[3 * n.id + 1]), float(U[3 * n.id + 2]))
        for n in nodes
    }
    reactions: Dict[int, Tuple[float, float, float]] = {}
    for n in nodes:
        if any(n.restraints):
            reactions[n.id] = (
                float(R_all[3 * n.id]),
                float(R_all[3 * n.id + 1]),
                float(R_all[3 * n.id + 2]),
            )

    # Nội lực phần tử: f_int_loc = k_loc @ u_loc - f_eq_loc
    seg_forces: Dict[str, Tuple[float, float, float, float, float, float, float]] = {}
    for seg, L, k_loc, T, dofs, f_eq_loc, q_perp in elem_cache:
        u_glob = U[dofs]
        u_loc = T @ u_glob
        f_loc = k_loc @ u_loc - f_eq_loc
        # Quy ước nội lực mặt cắt:
        # N > 0 nén: N_i = +f_loc[0], N_j = -f_loc[3]
        # V: V_i = +f_loc[1], V_j = -f_loc[4]
        # M (dương căng thớ dưới/phải của vector i->j): M_i = -f_loc[2], M_j = +f_loc[5]
        # Với tải vuông góc q_perp (theo +y_loc hướng lên trên), mô-men giữa nhịp cộng thêm (-q_perp * L^2 / 8)
        n_i = float(f_loc[0])
        n_j = float(-f_loc[3])
        v_i = float(f_loc[1])
        v_j = float(-f_loc[4])
        m_i = float(-f_loc[2])
        m_j = float(f_loc[5])
        m_mid = 0.5 * (m_i + m_j) - q_perp * (L ** 2) / 8.0
        seg_forces[seg.seg_id] = (n_i, n_j, v_i, v_j, m_i, m_j, float(m_mid))

    return {
        "displacements": displacements,
        "reactions": reactions,
        "seg_forces": seg_forces,
        "applied_Fx": total_applied_Fx,
        "applied_Fy": total_applied_Fy,
    }


def _build_basic_case_loads(
    mesh: Dict[str, Any],
    loads: Dict[str, Any],
    case_key: str,
    is_sls: bool,
) -> Tuple[Dict[str, Tuple[float, float]], Dict[int, Tuple[float, float, float]]]:
    """Ánh xạ 1 trường hợp tải cơ bản (DL, LL_FULL, LL_LEFT, W_UPLIFT_X+, W_PRESS_X+, CRANE_L) sang tải trên từng đoạn."""
    segments: List[ZamilFemSegment] = mesh["segments"]
    cos_a = math.cos(math.radians(loads["geom"]["roof_angle_deg"]))
    sin_a = math.sin(math.radians(loads["geom"]["roof_angle_deg"]))

    seg_loads: Dict[str, Tuple[float, float]] = {}
    nodal_loads: Dict[int, Tuple[float, float, float]] = {}

    if case_key == "DL":
        q_roof = loads["dead_load"]["q_roof_k_kN_m" if is_sls else "q_roof_d_kN_m"]
        q_col = loads["dead_load"]["q_wall_col_k_kN_m" if is_sls else "q_wall_col_d_kN_m"]
        for seg in segments:
            if seg.role == "rafter":
                # Quy tải từ 1m hình chiếu ngang sang 1m chiều dài kèo nghiêng: q_len = q_proj * cos(a)
                seg_loads[seg.seg_id] = (0.0, -q_roof * cos_a)
            else:
                seg_loads[seg.seg_id] = (0.0, -q_col)

    elif case_key == "LL_FULL":
        q_ll = loads["live_load"]["q_roof_k_kN_m" if is_sls else "q_roof_d_kN_m"]
        for seg in segments:
            if seg.role == "rafter":
                seg_loads[seg.seg_id] = (0.0, -q_ll * cos_a)

    elif case_key == "LL_LEFT":
        q_ll = loads["live_load"]["q_roof_k_kN_m" if is_sls else "q_roof_d_kN_m"]
        for seg in segments:
            if seg.role == "rafter" and seg.half_side == "left":
                seg_loads[seg.seg_id] = (0.0, -q_ll * cos_a)

    elif case_key in ("W_UPLIFT_X+", "W_PRESS_X+"):
        w_obj = next(w for w in loads["wind_cases"] if w["case_code"] == case_key)
        q_map = w_obj["q_k_kN_m" if is_sls else "q_d_kN_m"]
        for seg in segments:
            if seg.wall_face == "wall_D":
                seg_loads[seg.seg_id] = (float(q_map["wall_D"]), 0.0)
            elif seg.wall_face == "wall_E":
                seg_loads[seg.seg_id] = (-float(q_map["wall_E"]), 0.0)
            elif seg.wall_face == "roof_H":
                # Pháp tuyến hướng từ ngoài vào mái H là (+sin a, -cos a)
                qh = float(q_map["roof_H"])
                seg_loads[seg.seg_id] = (qh * sin_a, -qh * cos_a)
            elif seg.wall_face == "roof_J":
                # Pháp tuyến hướng từ ngoài vào mái J là (-sin a, -cos a)
                qj = float(q_map["roof_J"])
                seg_loads[seg.seg_id] = (-qj * sin_a, -qj * cos_a)

    elif case_key == "CRANE_L" and loads["crane"].get("enabled"):
        cr = loads["crane"]
        d_max = cr["D_max_k_kN" if is_sls else "D_max_d_kN"]
        d_min = cr["D_min_k_kN" if is_sls else "D_min_d_kN"]
        t_max = cr["T_max_k_kN" if is_sls else "T_max_d_kN"]
        ecc = cr["eccentricity_m"]
        lnid = mesh.get("crane_left_nid")
        rnid = mesh.get("crane_right_nid")
        if lnid is not None:
            # Cột trái: tải đứng D_max lệch vào trong (+X) gây mô-men cùng chiều kim đồng hồ (-Mz)
            nodal_loads[lnid] = (t_max, -d_max, -d_max * ecc)
        if rnid is not None:
            # Cột phải: tải đứng D_min lệch vào trong (-X) gây mô-men ngược chiều kim đồng hồ (+Mz)
            nodal_loads[rnid] = (0.0, -d_min, +d_min * ecc)

    return seg_loads, nodal_loads


def run_zamil_fem_analysis(info: ProjectInfo, cfg: SteelZamilConfig | None = None) -> Dict[str, Any]:
    """Chạy trọn bộ giải FEM 2D khung Zamil vát cho tất cả tổ hợp ULS & SLS, kiểm chứng cân bằng & chuyển vị."""
    zcfg = cfg or getattr(info, "steel_zamil", None) or SteelZamilConfig()
    loads = calc_zamil_loads_bundle(info, zcfg)
    mesh = build_zamil_fem_mesh(zcfg)
    nodes: List[FrameNode] = mesh["nodes"]
    segments: List[ZamilFemSegment] = mesh["segments"]

    # 1. Giải các trường hợp tải cơ bản (ULS và SLS riêng biệt)
    uls_basic_keys = ["DL", "LL_FULL", "LL_LEFT", "W_UPLIFT_X+", "W_PRESS_X+"]
    sls_basic_keys = ["DL", "LL_FULL", "W_UPLIFT_X+", "W_PRESS_X+"]
    if loads["crane"].get("enabled"):
        uls_basic_keys.append("CRANE_L")
        sls_basic_keys.append("CRANE_L")

    basic_uls: Dict[str, Dict[str, Any]] = {}
    for k in uls_basic_keys:
        sl, nl = _build_basic_case_loads(mesh, loads, k, is_sls=False)
        basic_uls[k] = _solve_basic_case(nodes, segments, sl, nl)

    basic_sls: Dict[str, Dict[str, Any]] = {}
    for k in sls_basic_keys:
        sl, nl = _build_basic_case_loads(mesh, loads, k, is_sls=True)
        basic_sls[k] = _solve_basic_case(nodes, segments, sl, nl)

    # Ánh xạ tên factor trong SLS (DL_k -> DL, W_PRESS_k -> W_PRESS_X+, ...)
    sls_alias = {
        "DL_k": "DL",
        "LL_k": "LL_FULL",
        "W_PRESS_k": "W_PRESS_X+",
        "W_UPLIFT_k": "W_UPLIFT_X+",
        "CRANE_k": "CRANE_L",
    }

    # 2. Tổ hợp siêu vị toàn bộ ULS & SLS
    combo_results: Dict[str, ZamilComboResult] = {}
    for c_def in loads["combinations"]:
        code = c_def["code"]
        state = c_def["state"]
        desc = c_def["desc"]
        factors = c_def["factors"]
        src_pool = basic_sls if state == "SLS" else basic_uls

        disp: Dict[int, Tuple[float, float, float]] = {n.id: (0.0, 0.0, 0.0) for n in nodes}
        reac: Dict[int, Tuple[float, float, float]] = {nid: (0.0, 0.0, 0.0) for nid in mesh["base_nids"]}
        s_acc: Dict[str, List[float]] = {seg.seg_id: [0.0] * 7 for seg in segments}
        app_fx = 0.0
        app_fy = 0.0

        for f_key, coef in factors.items():
            bk = sls_alias.get(f_key, f_key) if state == "SLS" else f_key
            if bk not in src_pool:
                continue
            b_sol = src_pool[bk]
            app_fx += coef * b_sol["applied_Fx"]
            app_fy += coef * b_sol["applied_Fy"]
            for nid, (ux, uy, rz) in b_sol["displacements"].items():
                px, py, pz = disp[nid]
                disp[nid] = (px + coef * ux, py + coef * uy, pz + coef * rz)
            for nid, (rx, ry, rm) in b_sol["reactions"].items():
                px, py, pm = reac[nid]
                reac[nid] = (px + coef * rx, py + coef * ry, pm + coef * rm)
            for sid, tup in b_sol["seg_forces"].items():
                acc = s_acc[sid]
                for i_t in range(7):
                    acc[i_t] += coef * tup[i_t]

        seg_f_map: Dict[str, ZamilSegmentForce] = {}
        for seg in segments:
            ni, nj, vi, vj, mi, mj, mm = s_acc[seg.seg_id]
            seg_f_map[seg.seg_id] = ZamilSegmentForce(
                seg_id=seg.seg_id,
                group_code=seg.group_code,
                role=seg.role,
                N_i_kN=round(ni, 2),
                N_j_kN=round(nj, 2),
                V_i_kN=round(vi, 2),
                V_j_kN=round(vj, 2),
                M_i_kNm=round(mi, 2),
                M_j_kNm=round(mj, 2),
                M_mid_kNm=round(mm, 2),
                M_max_abs_kNm=round(max(abs(mi), abs(mj), abs(mm)), 2),
                V_max_abs_kN=round(max(abs(vi), abs(vj)), 2),
                N_comp_max_kN=round(max(ni, nj), 2),
                N_tens_min_kN=round(min(ni, nj), 2),
            )

        max_drift_mm = max((abs(disp[nid][0]) * 1000.0 for nid in mesh["eave_nids"]), default=0.0)
        max_defl_mm = max((abs(disp[nid][1]) * 1000.0 for nid in mesh["ridge_nids"]), default=0.0)

        sum_rx = sum(v[0] for v in reac.values())
        sum_ry = sum(v[1] for v in reac.values())
        err_fx = abs(app_fx + sum_rx)
        err_fy = abs(app_fy + sum_ry)

        combo_results[code] = ZamilComboResult(
            combo_code=code,
            state=state,
            desc=desc,
            displacements=disp,
            reactions=reac,
            segment_forces=seg_f_map,
            max_eave_drift_mm=round(max_drift_mm, 2),
            max_ridge_deflection_mm=round(max_defl_mm, 2),
            eq_err_Fx_kN=round(err_fx, 5),
            eq_err_Fy_kN=round(err_fy, 5),
        )

    # 3. Kiểm soát chuyển vị SLS (TCVN 5575:2024 Bảng 1)
    He_mm = mesh["geom"]["eave_height_m"] * 1000.0
    L_mm = mesh["geom"]["span_m"] * 1000.0
    if zcfg.crane_enabled:
        drift_denom = 180.0 if "A6" in str(zcfg.crane_duty_class) else 100.0
    else:
        drift_denom = 60.0
    drift_limit_mm = round(He_mm / drift_denom, 2)
    defl_limit_mm = round(L_mm / 200.0, 2)

    sls_list = [r for r in combo_results.values() if r.state == "SLS"]
    gov_drift_combo = max(sls_list, key=lambda r: r.max_eave_drift_mm)
    gov_defl_combo = max(sls_list, key=lambda r: r.max_ridge_deflection_mm)

    # 4. Bao phản lực chân cột ULS (phục vụ thiết kế bu-lông neo & móng ở Đợt 56C)
    uls_list = [r for r in combo_results.values() if r.state == "ULS"]
    base_envelope: List[Dict[str, Any]] = []
    for nid in mesh["base_nids"]:
        n_obj = nodes[nid]
        rx_vals = [(r.combo_code, r.reactions[nid][0]) for r in uls_list]
        ry_vals = [(r.combo_code, r.reactions[nid][1]) for r in uls_list]
        mz_vals = [(r.combo_code, r.reactions[nid][2]) for r in uls_list]
        # Ry > 0 là lực đẩy lên của gối đỡ chống lực nén xuống; Ry < 0 là lực kéo xuống của gối chống nhổ móng!
        max_comp = max(ry_vals, key=lambda x: x[1])
        min_uplift = min(ry_vals, key=lambda x: x[1])
        max_vx = max(rx_vals, key=lambda x: abs(x[1]))
        max_mz = max(mz_vals, key=lambda x: abs(x[1]))
        base_envelope.append(
            {
                "node_id": nid,
                "label": n_obj.label or f"Gối {nid}",
                "N_comp_max_kN": round(max_comp[1], 2),
                "N_comp_combo": max_comp[0],
                "N_uplift_kN": round(min(0.0, min_uplift[1]), 2),
                "N_uplift_combo": min_uplift[0],
                "Vx_max_kN": round(max_vx[1], 2),
                "Vx_combo": max_vx[0],
                "Mz_max_kNm": round(max_mz[1], 2),
                "Mz_combo": max_mz[0],
            }
        )

    # 5. Bao nội lực theo nhóm cấu kiện (C1_L, C1_R, C2, R1_L, R2_L, R2_R, R1_R)
    group_envelope: Dict[str, Dict[str, Any]] = {}
    for seg in segments:
        g = seg.group_code
        if g not in group_envelope:
            group_envelope[g] = {
                "group_code": g,
                "group_label": seg.group_label,
                "role": seg.role,
                "M_max_abs_kNm": 0.0,
                "M_combo": "",
                "V_max_abs_kN": 0.0,
                "V_combo": "",
                "N_comp_max_kN": 0.0,
                "N_tens_min_kN": 0.0,
            }
        rec = group_envelope[g]
        for cr in uls_list:
            sf = cr.segment_forces[seg.seg_id]
            if sf.M_max_abs_kNm > rec["M_max_abs_kNm"]:
                rec["M_max_abs_kNm"] = sf.M_max_abs_kNm
                rec["M_combo"] = cr.combo_code
            if sf.V_max_abs_kN > rec["V_max_abs_kN"]:
                rec["V_max_abs_kN"] = sf.V_max_abs_kN
                rec["V_combo"] = cr.combo_code
            rec["N_comp_max_kN"] = max(rec["N_comp_max_kN"], sf.N_comp_max_kN)
            rec["N_tens_min_kN"] = min(rec["N_tens_min_kN"], sf.N_tens_min_kN)

    max_eq_err = max((max(r.eq_err_Fx_kN, r.eq_err_Fy_kN) for r in combo_results.values()), default=0.0)

    return {
        "mesh": mesh,
        "loads": loads,
        "combo_results": combo_results,
        "base_envelope": base_envelope,
        "group_envelope": list(group_envelope.values()),
        "serviceability": {
            "drift_max_mm": gov_drift_combo.max_eave_drift_mm,
            "drift_limit_mm": drift_limit_mm,
            "drift_ratio_str": f"H/{int(drift_denom)}",
            "drift_combo": gov_drift_combo.combo_code,
            "drift_ok": gov_drift_combo.max_eave_drift_mm <= drift_limit_mm,
            "defl_max_mm": gov_defl_combo.max_ridge_deflection_mm,
            "defl_limit_mm": defl_limit_mm,
            "defl_ratio_str": "L/200",
            "defl_combo": gov_defl_combo.combo_code,
            "defl_ok": gov_defl_combo.max_ridge_deflection_mm <= defl_limit_mm,
        },
        "equilibrium_ok": max_eq_err < 1e-2,
        "max_equilibrium_err_kN": round(max_eq_err, 5),
    }
