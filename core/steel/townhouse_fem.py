"""Bộ giải FEM 2D cho Nhà phố Khung thép nhiều tầng theo 2 phương X & Y (TCVN 2737:2023 & TCVN 5575:2024)."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Dict, List, Tuple

import numpy as np

from core.analysis.frame_solver import (
    FrameNode,
    _local_stiffness_matrix,
    _transformation_matrix,
)
from core.steel.townhouse_loads import calc_steel_townhouse_loads
from core.steel.zamil_geometry import ISectionProps
from models.project_model import ProjectInfo
from models.steel_townhouse_model import SteelTownhouseConfig


@dataclass
class TownhouseMember:
    mem_id: str
    role: str                 # "column" | "beam"
    direction: str            # "X" | "Y"
    story_index: int          # 1..N
    story_name: str
    bay_or_axis: int
    node_i: int
    node_j: int
    x_i: float
    y_i: float
    x_j: float
    y_j: float
    length_m: float
    section: ISectionProps
    use_weak_axis: bool
    E_MPa: float

    @property
    def area_m2(self) -> float:
        return self.section.area_cm2 * 1e-4

    @property
    def inertia_m4(self) -> float:
        i_cm4 = self.section.Iy_cm4 if self.use_weak_axis else self.section.Ix_cm4
        return i_cm4 * 1e-8

    @property
    def E_kN_m2(self) -> float:
        return self.E_MPa * 1000.0


@dataclass
class TownhouseMemberForce:
    mem_id: str
    role: str
    story_index: int
    story_name: str
    N_i_kN: float             # > 0 nén
    N_j_kN: float
    V_i_kN: float
    V_j_kN: float
    M_i_kNm: float            # < 0 căng trên, > 0 căng dưới
    M_j_kNm: float
    M_mid_kNm: float
    M_max_abs_kNm: float
    V_max_abs_kN: float
    N_comp_max_kN: float
    N_tens_min_kN: float
    mid_deflection_mm: float


@dataclass
class TownhouseComboSolution:
    combo_code: str
    state: str
    desc: str
    direction: str
    displacements: Dict[int, Tuple[float, float, float]]
    reactions: Dict[int, Tuple[float, float, float]]
    member_forces: Dict[str, TownhouseMemberForce]
    top_drift_mm: float
    max_interstory_drift_ratio: float
    story_drifts: List[Dict[str, Any]]
    max_beam_deflection_mm: float
    eq_err_Fx_kN: float
    eq_err_Fy_kN: float


def _build_plane_frame_mesh(
    cfg: SteelTownhouseConfig,
    geom: Dict[str, Any],
    direction: str,
) -> Dict[str, Any]:
    """Dựng mạng nút & phần tử cho 1 khung phẳng nhiều tầng theo phương X hoặc phương Y."""
    dir_u = direction.upper()
    E_MPa = float(geom["material"]["E_MPa"])
    coords = geom["x_coords_m"] if dir_u == "X" else geom["y_coords_m"]
    stories = geom["stories"]
    is_fixed = str(cfg.base_support) == "Ngàm"
    base_rst = (True, True, is_fixed)

    nodes: List[FrameNode] = []
    grid_nid: Dict[Tuple[int, int], int] = {}  # (col_idx, level_idx 0..N) -> node_id

    for lvl in range(len(stories) + 1):
        z_m = 0.0 if lvl == 0 else stories[lvl - 1]["z_top_m"]
        for c_idx, x_m in enumerate(coords):
            nid = len(nodes)
            lbl = f"Trục {chr(65 + c_idx) if dir_u == 'X' else (c_idx + 1)}-L{lvl}"
            rst = base_rst if lvl == 0 else (False, False, False)
            nodes.append(FrameNode(id=nid, x_m=round(x_m, 4), y_m=round(z_m, 4), label=lbl, restraints=rst))
            grid_nid[(c_idx, lvl)] = nid

    members: List[TownhouseMember] = []
    sec_col = geom["sec_col"]
    sec_beam = geom["sec_mb"] if dir_u == "X" else geom["sec_tb"]

    # 1. Cột từng tầng
    for s_idx, st_obj in enumerate(stories, 1):
        for c_idx in range(len(coords)):
            ni = nodes[grid_nid[(c_idx, s_idx - 1)]]
            nj = nodes[grid_nid[(c_idx, s_idx)]]
            members.append(
                TownhouseMember(
                    mem_id=f"C{dir_u}-{c_idx + 1}-T{s_idx}",
                    role="column",
                    direction=dir_u,
                    story_index=s_idx,
                    story_name=st_obj["name"],
                    bay_or_axis=c_idx + 1,
                    node_i=ni.id,
                    node_j=nj.id,
                    x_i=ni.x_m,
                    y_i=ni.y_m,
                    x_j=nj.x_m,
                    y_j=nj.y_m,
                    length_m=round(nj.y_m - ni.y_m, 4),
                    section=sec_col,
                    use_weak_axis=(dir_u == "Y"),
                    E_MPa=E_MPa,
                )
            )

    # 2. Dầm từng tầng
    for s_idx, st_obj in enumerate(stories, 1):
        for b_idx in range(len(coords) - 1):
            ni = nodes[grid_nid[(b_idx, s_idx)]]
            nj = nodes[grid_nid[(b_idx + 1, s_idx)]]
            members.append(
                TownhouseMember(
                    mem_id=f"B{dir_u}-{b_idx + 1}-T{s_idx}",
                    role="beam",
                    direction=dir_u,
                    story_index=s_idx,
                    story_name=st_obj["name"],
                    bay_or_axis=b_idx + 1,
                    node_i=ni.id,
                    node_j=nj.id,
                    x_i=ni.x_m,
                    y_i=ni.y_m,
                    x_j=nj.x_m,
                    y_j=nj.y_m,
                    length_m=round(nj.x_m - ni.x_m, 4),
                    section=sec_beam,
                    use_weak_axis=False,
                    E_MPa=E_MPa,
                )
            )

    return {
        "direction": dir_u,
        "nodes": nodes,
        "members": members,
        "grid_nid": grid_nid,
        "n_cols": len(coords),
        "n_levels": len(stories),
        "base_nids": [grid_nid[(c, 0)] for c in range(len(coords))],
        "left_story_nids": [grid_nid[(0, lvl)] for lvl in range(1, len(stories) + 1)],
    }


def _solve_plane_case(
    nodes: List[FrameNode],
    members: List[TownhouseMember],
    beam_down_udls: Dict[str, float],                     # mem_id -> w_down > 0 (kN/m)
    nodal_loads: Dict[int, Tuple[float, float, float]],   # node_id -> (Fx, Fy, Mz)
) -> Dict[str, Any]:
    """Giải 1 trường hợp tải cơ bản cho khung phẳng nhiều tầng bằng độ cứng trực tiếp 2D."""
    n_nodes = len(nodes)
    n_dof = 3 * n_nodes
    K = np.zeros((n_dof, n_dof), dtype=float)
    F = np.zeros(n_dof, dtype=float)

    app_fx = 0.0
    app_fy = 0.0
    for nid, (fx, fy, mz) in nodal_loads.items():
        F[3 * nid + 0] += fx
        F[3 * nid + 1] += fy
        F[3 * nid + 2] += mz
        app_fx += fx
        app_fy += fy

    elem_cache = []
    for m in members:
        ni, nj = nodes[m.node_i], nodes[m.node_j]
        dx = nj.x_m - ni.x_m
        dy = nj.y_m - ni.y_m
        L = math.hypot(dx, dy)
        c, s = dx / L, dy / L

        k_loc = _local_stiffness_matrix(m.E_kN_m2, m.area_m2, m.inertia_m4, L)
        T = _transformation_matrix(c, s)
        k_glob = T.T @ k_loc @ T
        dofs = [
            3 * m.node_i, 3 * m.node_i + 1, 3 * m.node_i + 2,
            3 * m.node_j, 3 * m.node_j + 1, 3 * m.node_j + 2,
        ]
        for a in range(6):
            for b in range(6):
                K[dofs[a], dofs[b]] += k_glob[a, b]

        w_down = float(beam_down_udls.get(m.mem_id, 0.0))
        app_fy += -w_down * L
        # Dầm ngang: c=1, s=0 -> q_ax=0, q_perp=-w_down; Cột đứng: c=0, s=1 -> q_ax=-w_down, q_perp=0
        q_ax = -w_down * s
        q_perp = -w_down * c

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

        elem_cache.append((m, L, k_loc, T, dofs, f_eq_loc, q_perp, w_down))

    free_dofs = []
    for n in nodes:
        for ld, is_fix in enumerate(n.restraints):
            if not is_fix:
                free_dofs.append(3 * n.id + ld)

    U = np.zeros(n_dof, dtype=float)
    if free_dofs:
        U[free_dofs] = np.linalg.solve(K[np.ix_(free_dofs, free_dofs)], F[free_dofs])

    R_all = K @ U - F
    displacements = {n.id: (float(U[3 * n.id]), float(U[3 * n.id + 1]), float(U[3 * n.id + 2])) for n in nodes}
    reactions = {n.id: (float(R_all[3 * n.id]), float(R_all[3 * n.id + 1]), float(R_all[3 * n.id + 2])) for n in nodes if any(n.restraints)}

    # Nội lực & độ võng tương đối giữa nhịp cho dầm
    mem_forces: Dict[str, Tuple[float, float, float, float, float, float, float, float]] = {}
    for m, L, k_loc, T, dofs, f_eq_loc, q_perp, w_down in elem_cache:
        u_loc = T @ U[dofs]
        f_loc = k_loc @ u_loc - f_eq_loc
        n_i = float(f_loc[0])
        n_j = float(-f_loc[3])
        v_i = float(f_loc[1])
        v_j = float(-f_loc[4])
        m_i = float(-f_loc[2])
        m_j = float(f_loc[5])
        m_mid = 0.5 * (m_i + m_j) - q_perp * (L ** 2) / 8.0

        # Độ võng tương đối giữa nhịp hướng xuống (m) cho phần tử dầm ngang
        if m.role == "beam":
            rz_i = float(u_loc[2])
            rz_j = float(u_loc[5])
            ei = max(m.E_kN_m2 * m.inertia_m4, 1e-6)
            defl_m = (w_down * (L ** 4)) / (384.0 * ei) - (L / 8.0) * (rz_i - rz_j)
        else:
            defl_m = 0.0
        mem_forces[m.mem_id] = (n_i, n_j, v_i, v_j, m_i, m_j, float(m_mid), float(defl_m))

    return {
        "displacements": displacements,
        "reactions": reactions,
        "mem_forces": mem_forces,
        "applied_Fx": app_fx,
        "applied_Fy": app_fy,
    }


def _solve_one_direction(
    cfg: SteelTownhouseConfig,
    loads: Dict[str, Any],
    direction: str,
) -> Dict[str, Any]:
    """Giải trọn bộ các tổ hợp ULS/SLS liên quan cho khung phẳng phương X hoặc phương Y."""
    dir_u = direction.upper()
    geom = loads["geom"]
    mesh = _build_plane_frame_mesh(cfg, geom, dir_u)
    nodes: List[FrameNode] = mesh["nodes"]
    members: List[TownhouseMember] = mesh["members"]
    stories = geom["stories"]
    bl = loads["beam_line_loads"]
    sw_col_k = (geom["sec_col"].weight_kg_m * 9.81) / 1000.0
    n_frames_dir = (geom["num_bays_y"] + 1) if dir_u == "X" else (geom["num_bays_x"] + 1)

    def _case_loads(case_key: str, is_sls: bool) -> Tuple[Dict[str, float], Dict[int, Tuple[float, float, float]]]:
        udls: Dict[str, float] = {}
        n_loads: Dict[int, Tuple[float, float, float]] = {}

        if case_key == "DL":
            for m in members:
                if m.role == "column":
                    udls[m.mem_id] = sw_col_k if is_sls else (1.05 * sw_col_k)
                else:
                    is_roof = m.story_index == geom["num_stories"]
                    if dir_u == "X":
                        udls[m.mem_id] = bl["q_mb_dl_roof_k" if (is_roof and is_sls) else ("q_mb_dl_roof_d" if is_roof else ("q_mb_dl_typ_k" if is_sls else "q_mb_dl_typ_d"))]
                    else:
                        # Khung dọc biên Y đỡ tường bao ngoài + 1 phần nhỏ dải sàn biên
                        udls[m.mem_id] = (bl["q_tb_wall_k"] if is_sls else bl["q_tb_wall_d"]) * (0.35 if is_roof else 1.0)
            # Trên khung X, cộng tải tường bao biên truyền từ dầm dọc vào 2 cột biên để lực nén cột N đầy đủ không bỏ sót
            if dir_u == "X":
                q_wall = bl["q_tb_wall_k"] if is_sls else bl["q_tb_wall_d"]
                for s_idx in range(1, geom["num_stories"] + 1):
                    w_pt = q_wall * geom["bay_y_m"] * (0.35 if s_idx == geom["num_stories"] else 1.0)
                    for c_edge in (0, mesh["n_cols"] - 1):
                        nid = mesh["grid_nid"][(c_edge, s_idx)]
                        prev = n_loads.get(nid, (0.0, 0.0, 0.0))
                        n_loads[nid] = (prev[0], prev[1] - w_pt, prev[2])

        elif case_key == "LL":
            for m in members:
                if m.role == "beam":
                    is_roof = m.story_index == geom["num_stories"]
                    if dir_u == "X":
                        udls[m.mem_id] = bl["q_mb_ll_roof_k" if (is_roof and is_sls) else ("q_mb_ll_roof_d" if is_roof else ("q_mb_ll_typ_k" if is_sls else "q_mb_ll_typ_d"))]
                    else:
                        udls[m.mem_id] = 0.0

        elif case_key == ("WX" if dir_u == "X" else "WY"):
            for r in loads["story_wind_rows"]:
                s_idx = r["story_index"]
                if dir_u == "X":
                    f_w = (r["Fx_total_k_kN"] / max(n_frames_dir, 1)) if is_sls else r["Fx_frame_d_kN"]
                else:
                    f_w = (r["Fy_total_k_kN"] / max(n_frames_dir, 1)) if is_sls else r["Fy_frame_d_kN"]
                nid = mesh["grid_nid"][(0, s_idx)]
                prev = n_loads.get(nid, (0.0, 0.0, 0.0))
                n_loads[nid] = (prev[0] + f_w, prev[1], prev[2])

        return udls, n_loads

    w_key = "WX" if dir_u == "X" else "WY"
    basic_uls = {k: _solve_plane_case(nodes, members, *_case_loads(k, False)) for k in ("DL", "LL", w_key)}
    basic_sls = {k: _solve_plane_case(nodes, members, *_case_loads(k, True)) for k in ("DL", "LL", w_key)}
    sls_alias = {"DL_k": "DL", "LL_k": "LL", "WX_k": "WX", "WY_k": "WY"}

    combo_solutions: Dict[str, TownhouseComboSolution] = {}
    for c_def in loads["combinations"]:
        code = c_def["code"]
        state = c_def["state"]
        factors = c_def["factors"]
        # Lọc các tổ hợp có liên quan trực tiếp đến phương đang giải
        other_w = "WY" if dir_u == "X" else "WX"
        if any(k.startswith(other_w) for k in factors):
            continue

        pool = basic_sls if state == "SLS" else basic_uls
        disp = {n.id: (0.0, 0.0, 0.0) for n in nodes}
        reac = {nid: (0.0, 0.0, 0.0) for nid in mesh["base_nids"]}
        m_acc = {m.mem_id: [0.0] * 8 for m in members}
        app_fx = 0.0
        app_fy = 0.0

        for fk, coef in factors.items():
            bk = sls_alias.get(fk, fk) if state == "SLS" else fk
            if bk not in pool:
                continue
            bs = pool[bk]
            app_fx += coef * bs["applied_Fx"]
            app_fy += coef * bs["applied_Fy"]
            for nid, (ux, uy, rz) in bs["displacements"].items():
                px, py, pz = disp[nid]
                disp[nid] = (px + coef * ux, py + coef * uy, pz + coef * rz)
            for nid, (rx, ry, rm) in bs["reactions"].items():
                px, py, pm = reac[nid]
                reac[nid] = (px + coef * rx, py + coef * ry, pm + coef * rm)
            for mid, tup in bs["mem_forces"].items():
                acc = m_acc[mid]
                for idx_t in range(8):
                    acc[idx_t] += coef * tup[idx_t]

        m_forces: Dict[str, TownhouseMemberForce] = {}
        max_beam_defl_mm = 0.0
        for m in members:
            ni, nj, vi, vj, mi, mj, mm, dm = m_acc[m.mem_id]
            d_mm = round(abs(dm) * 1000.0, 2)
            if m.role == "beam":
                max_beam_defl_mm = max(max_beam_defl_mm, d_mm)
            m_forces[m.mem_id] = TownhouseMemberForce(
                mem_id=m.mem_id,
                role=m.role,
                story_index=m.story_index,
                story_name=m.story_name,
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
                mid_deflection_mm=d_mm,
            )

        # Chuyển vị ngang từng tầng & độ lệch tầng tương đối (inter-story drift)
        story_drifts: List[Dict[str, Any]] = []
        prev_ux_mm = 0.0
        max_is_ratio = 0.0
        for s_idx, st_obj in enumerate(stories, 1):
            nid = mesh["grid_nid"][(0, s_idx)]
            ux_mm = abs(disp[nid][0]) * 1000.0
            delta_mm = abs(ux_mm - prev_ux_mm)
            h_mm = st_obj["height_m"] * 1000.0
            ratio = delta_mm / max(h_mm, 1.0)
            max_is_ratio = max(max_is_ratio, ratio)
            story_drifts.append(
                {
                    "story_index": s_idx,
                    "story_name": st_obj["name"],
                    "height_m": st_obj["height_m"],
                    "disp_mm": round(ux_mm, 2),
                    "drift_mm": round(delta_mm, 2),
                    "drift_limit_mm": round(h_mm / 300.0, 2),
                    "drift_ratio": round(ratio, 5),
                    "ok": delta_mm <= (h_mm / 300.0),
                }
            )
            prev_ux_mm = ux_mm

        top_drift_mm = story_drifts[-1]["disp_mm"] if story_drifts else 0.0
        err_fx = abs(app_fx + sum(v[0] for v in reac.values()))
        err_fy = abs(app_fy + sum(v[1] for v in reac.values()))

        combo_solutions[code] = TownhouseComboSolution(
            combo_code=code,
            state=state,
            desc=c_def["desc"],
            direction=dir_u,
            displacements=disp,
            reactions=reac,
            member_forces=m_forces,
            top_drift_mm=round(top_drift_mm, 2),
            max_interstory_drift_ratio=round(max_is_ratio, 5),
            story_drifts=story_drifts,
            max_beam_deflection_mm=round(max_beam_defl_mm, 2),
            eq_err_Fx_kN=round(err_fx, 5),
            eq_err_Fy_kN=round(err_fy, 5),
        )

    return {"mesh": mesh, "combo_solutions": combo_solutions}


def run_steel_townhouse_fem(info: ProjectInfo, cfg: SteelTownhouseConfig | None = None) -> Dict[str, Any]:
    """Chạy giải FEM 2 phương X & Y cho Nhà phố Khung thép nhiều tầng, kiểm tra chuyển vị đỉnh & lệch tầng."""
    scfg = cfg or getattr(info, "steel_townhouse", None) or SteelTownhouseConfig()
    loads = calc_steel_townhouse_loads(info, scfg)
    geom = loads["geom"]

    sol_x = _solve_one_direction(scfg, loads, "X")
    sol_y = _solve_one_direction(scfg, loads, "Y")

    # Kiểm soát chuyển vị SLS (TCVN 5575:2024 & nhà dân dụng nhiều tầng: đỉnh <= H/300, lệch tầng <= h/300, dầm <= L/250)
    H_mm = geom["total_height_m"] * 1000.0
    top_limit_mm = round(H_mm / 300.0, 2)
    beam_limit_mm = round((geom["span_x_m"] * 1000.0) / 250.0, 2)

    sls_x = [c for c in sol_x["combo_solutions"].values() if c.state == "SLS"]
    sls_y = [c for c in sol_y["combo_solutions"].values() if c.state == "SLS"]
    gov_drift_x = max(sls_x, key=lambda r: r.top_drift_mm)
    gov_drift_y = max(sls_y, key=lambda r: r.top_drift_mm)
    gov_beam_x = max(sls_x, key=lambda r: r.max_beam_deflection_mm)

    max_eq_err = max(
        [max(c.eq_err_Fx_kN, c.eq_err_Fy_kN) for c in sol_x["combo_solutions"].values()]
        + [max(c.eq_err_Fx_kN, c.eq_err_Fy_kN) for c in sol_y["combo_solutions"].values()],
        default=0.0,
    )

    # Tổng hợp phản lực chân cột lớn nhất từ 2 phương X & Y (cho Đợt 57C tính bản đế & bu-lông neo)
    uls_x = [c for c in sol_x["combo_solutions"].values() if c.state == "ULS"]
    uls_y = [c for c in sol_y["combo_solutions"].values() if c.state == "ULS"]

    max_N_comp = max((r.reactions[nid][1] for r in uls_x for nid in sol_x["mesh"]["base_nids"]), default=0.0)
    min_N_uplift = min((r.reactions[nid][1] for r in uls_x for nid in sol_x["mesh"]["base_nids"]), default=0.0)
    max_Vx = max((abs(r.reactions[nid][0]) for r in uls_x for nid in sol_x["mesh"]["base_nids"]), default=0.0)
    max_Mx = max((abs(r.reactions[nid][2]) for r in uls_x for nid in sol_x["mesh"]["base_nids"]), default=0.0)
    max_Vy = max((abs(r.reactions[nid][0]) for r in uls_y for nid in sol_y["mesh"]["base_nids"]), default=0.0)
    max_My = max((abs(r.reactions[nid][2]) for r in uls_y for nid in sol_y["mesh"]["base_nids"]), default=0.0)

    drift_x_ok = (gov_drift_x.top_drift_mm <= top_limit_mm) and all(s["ok"] for s in gov_drift_x.story_drifts)
    drift_y_ok = (gov_drift_y.top_drift_mm <= top_limit_mm) and all(s["ok"] for s in gov_drift_y.story_drifts)
    beam_defl_ok = gov_beam_x.max_beam_deflection_mm <= beam_limit_mm

    return {
        "loads": loads,
        "geom": geom,
        "frame_X": sol_x,
        "frame_Y": sol_y,
        "serviceability": {
            "top_limit_mm": top_limit_mm,
            "top_drift_x_mm": gov_drift_x.top_drift_mm,
            "top_drift_x_combo": gov_drift_x.combo_code,
            "story_drifts_x": gov_drift_x.story_drifts,
            "drift_x_ok": drift_x_ok,
            "top_drift_y_mm": gov_drift_y.top_drift_mm,
            "top_drift_y_combo": gov_drift_y.combo_code,
            "story_drifts_y": gov_drift_y.story_drifts,
            "drift_y_ok": drift_y_ok,
            "beam_defl_x_mm": gov_beam_x.max_beam_deflection_mm,
            "beam_limit_mm": beam_limit_mm,
            "beam_defl_ok": beam_defl_ok,
        },
        "base_envelope_2way": {
            "N_comp_max_kN": round(max_N_comp, 1),
            "N_uplift_kN": round(min(0.0, min_N_uplift), 1),
            "Vx_max_kN": round(max_Vx, 1),
            "Vy_max_kN": round(max_Vy, 1),
            "Mx_max_kNm": round(max_Mx, 1),
            "My_max_kNm": round(max_My, 1),
        },
        "equilibrium_ok": max_eq_err < 1e-2,
        "max_equilibrium_err_kN": round(max_eq_err, 5),
    }
