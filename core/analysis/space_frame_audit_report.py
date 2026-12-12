"""Thuyết minh chi tiết & Kiểm chứng tính toán nội lực Khung không gian 3D (6 DOF/nút, 12×12) chuẩn Thẩm tra."""

from __future__ import annotations

import io
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

from core.analysis.space_frame_solver_3d import (
    FrameMember3D,
    FrameNode3D,
    FrameSolution3D,
    _fixed_end_point_local_3d,
    _fixed_end_udl_local_3d,
    _local_axes_3d,
    _local_stiffness_3d,
    _transformation_3d,
)
from models.project_model import ProjectInfo



def _get_sf_model(res3d: Any) -> Dict[str, Any]:
    if isinstance(res3d, dict):
        return res3d
    return dict(getattr(res3d, "space_frame_model", None) or {})


def _get_nodes_and_members(sf_model: Dict[str, Any]) -> Tuple[List[FrameNode3D], List[FrameMember3D]]:
    nodes = list(sf_model.get("solve_nodes") or sf_model.get("nodes") or [])
    members = list(sf_model.get("solve_members") or sf_model.get("members") or [])
    return nodes, members


def pick_default_3d_combo(sf_model: Dict[str, Any], prefer: str = "ULS-1") -> str:
    sols = sf_model.get("combo_solutions") or {}
    if prefer in sols:
        return prefer
    return next(iter(sols.keys()), "")


def pick_default_3d_wind_combo(sf_model: Dict[str, Any], fallback: str = "ULS-1") -> str:
    sols = sf_model.get("combo_solutions") or {}
    for code in ("ULS-4X", "ULS-2X", "ULS-4Y", "ULS-2Y", "ULS-6X", "ULS-6Y"):
        if code in sols:
            return code
    return pick_default_3d_combo(sf_model, fallback)


def pick_governing_3d_beam_id(sf_model: Dict[str, Any], combo_code: str) -> Optional[str]:
    sols = sf_model.get("combo_solutions") or {}
    sol: Optional[FrameSolution3D] = sols.get(combo_code)
    _, members = _get_nodes_and_members(sf_model)
    beams = [m for m in members if m.member_type == "beam"]
    if not beams:
        return None
    if sol is None:
        return beams[0].id
    best_id = beams[0].id
    best_m = -1.0
    for m in beams:
        mf = sol.member_forces.get(m.id)
        if mf is not None and mf.M_max_abs_kNm > best_m:
            best_m = mf.M_max_abs_kNm
            best_id = m.id
    return best_id


def pick_governing_3d_col_id(sf_model: Dict[str, Any], combo_code: str) -> Optional[str]:
    sols = sf_model.get("combo_solutions") or {}
    sol: Optional[FrameSolution3D] = sols.get(combo_code)
    _, members = _get_nodes_and_members(sf_model)
    cols = [m for m in members if m.member_type in ("column", "wall") and not str(m.id).startswith("CORE_")]
    if not cols:
        cols = [m for m in members if m.member_type in ("column", "wall")]
    if not cols:
        return None
    if sol is None:
        return cols[0].id
    best_id = cols[0].id
    best_score = -1.0
    for m in cols:
        mf = sol.member_forces.get(m.id)
        if mf is not None:
            sc = max(mf.Mx_col_max_kNm, mf.My_col_max_kNm) + 0.02 * max(0.0, mf.N_max_comp_kN)
            if sc > best_score:
                best_score = sc
                best_id = m.id
    return best_id


def build_3d_stiffness_summary_rows(sf_model: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Bảng 1: Tóm tắt đặc trưng hình học & độ cứng 3D (A, Iy, Iz, J, EA, EIy, EIz, GJ) đưa vào ma trận [K] 12×12."""
    _, members = _get_nodes_and_members(sf_model)
    grouped: Dict[Tuple[str, int, int, float, bool], Dict[str, Any]] = {}
    for m in members:
        is_core = m.custom_props is not None or str(m.id).startswith("CORE_")
        kind = "Lõi vách BTCT" if is_core else ("Dầm khung 3D" if m.member_type == "beam" else "Cột / Cổ móng 3D")
        key = (kind, int(m.b_mm), int(m.h_mm), round(float(m.E_MPa), 1), is_core)
        A, Iy, Iz, J = m.section_properties()
        if key not in grouped:
            grouped[key] = {
                "Nhóm cấu kiện": kind,
                "Tiết diện b×h (mm)": f"{m.b_mm}×{m.h_mm}" + (" (Hộp lõi)" if is_core else ""),
                "Số thanh": 0,
                "Eb (MPa)": round(float(m.E_MPa), 0),
                "A (cm²)": round(A * 1e4, 1),
                "Iy (cm⁴)": round(Iy * 1e8, 0),
                "Iz (cm⁴)": round(Iz * 1e8, 0),
                "J xoắn (cm⁴)": round(J * 1e8, 0),
                "EA (MN)": round(m.E_kN_m2 * A / 1000.0, 1),
                "EIy (kN·m²)": round(m.E_kN_m2 * Iy, 1),
                "EIz (kN·m²)": round(m.E_kN_m2 * Iz, 1),
                "GJ (kN·m²)": round(m.G_kN_m2 * J, 1),
            }
        grouped[key]["Số thanh"] += 1
    return list(grouped.values())


def build_3d_nodes_audit_rows(sf_model: Dict[str, Any], combo_code: str) -> List[Dict[str, Any]]:
    """Bảng 2: Danh mục toàn bộ Nút 3D, tọa độ (x,y,z), liên kết/Diaphragm, tải nút, chuyển vị 6 DOF & phản lực gối."""
    sols = sf_model.get("combo_solutions") or {}
    sol: Optional[FrameSolution3D] = sols.get(combo_code)
    if sol is None:
        return []
    nodes, _ = _get_nodes_and_members(sf_model)
    diaph_set = set(sf_model.get("diaphragm_levels") or [])
    nodal_loads = (sf_model.get("combo_nodal_loads") or {}).get(combo_code, {})
    springs = sf_model.get("nodal_springs") or {}

    rows: List[Dict[str, Any]] = []
    for n in sorted(nodes, key=lambda item: (item.level_idx, item.y_m, item.x_m, item.id)):
        u = sol.displacements.get(n.id, (0.0, 0.0, 0.0, 0.0, 0.0, 0.0))
        r = sol.reactions.get(n.id, (0.0, 0.0, 0.0, 0.0, 0.0, 0.0))
        f = nodal_loads.get(n.id, (0.0, 0.0, 0.0, 0.0, 0.0, 0.0))
        if all(n.restraints):
            bc = "Ngàm chân (6 DOF)"
        elif any(n.restraints):
            bc = "Gối hạn chế"
        elif n.level_idx in diaph_set:
            bc = f"Diaphragm L{n.level_idx}" + (" + Lò xo vách" if n.id in springs else "")
        else:
            bc = "Tự do (6 DOF)" + (" + Lò xo vách" if n.id in springs else "")

        has_rxn = any(n.restraints)
        rows.append(
            {
                "ID": n.id,
                "Nút": n.label or f"N{n.id}",
                "Tọa độ (x,y,z) m": f"({n.x_m:.2f}, {n.y_m:.2f}, {n.z_m:.2f})",
                "Liên kết": bc,
                "Tải Fx/Fy/Fz (kN)": f"{f[0]:+.1f} / {f[1]:+.1f} / {f[2]:+.1f}",
                "ux (mm)": round(u[0] * 1000.0, 3),
                "uy (mm)": round(u[1] * 1000.0, 3),
                "uz (mm)": round(u[2] * 1000.0, 3),
                "rx / ry / rz (mrad)": f"{u[3]*1000:+.3f} / {u[4]*1000:+.3f} / {u[5]*1000:+.3f}",
                "Phản lực Rx/Ry/Rz (kN)": f"{r[0]:+.1f} / {r[1]:+.1f} / {r[2]:+.1f}" if has_rxn else "—",
                "Phản lực Mx/My/Mz (kNm)": f"{r[3]:+.1f} / {r[4]:+.1f} / {r[5]:+.1f}" if has_rxn else "—",
            }
        )
    return rows


def build_3d_members_audit_rows(sf_model: Dict[str, Any], combo_code: str) -> List[Dict[str, Any]]:
    """Bảng 3: Danh mục toàn bộ Phần tử 3D, đặc trưng độ cứng (Iy, Iz, J), tải gán & nội lực 3D."""
    sols = sf_model.get("combo_solutions") or {}
    sol: Optional[FrameSolution3D] = sols.get(combo_code)
    if sol is None:
        return []
    nodes, members = _get_nodes_and_members(sf_model)
    nmap = {n.id: n for n in nodes}
    c_u, c_p = (sf_model.get("combo_member_loads") or {}).get(combo_code, ({}, {}))

    rows: List[Dict[str, Any]] = []
    for m in members:
        mf = sol.member_forces.get(m.id)
        if mf is None:
            continue
        ni = nmap.get(m.node_i)
        nj = nmap.get(m.node_j)
        A, Iy, Iz, J = m.section_properties()
        w_val = float(c_u.get(m.id, 0.0)) if m.member_type == "beam" else 0.0
        pts = c_p.get(m.id, []) if m.member_type == "beam" else []
        pts_txt = ", ".join(f"{p:.1f}@{a:.2f}m" for a, p in pts) if pts else "—"
        rows.append(
            {
                "Phần tử": m.id,
                "Loại": "Dầm" if m.member_type == "beam" else "Cột/Vách",
                "Tầng": m.story_name,
                "Nút i → j": f"{ni.label if ni else m.node_i} → {nj.label if nj else m.node_j}",
                "L (m)": round(mf.length_m, 2),
                "b×h (mm)": f"{m.b_mm}×{m.h_mm}",
                "Iy / Iz (cm⁴)": f"{Iy*1e8:.0f} / {Iz*1e8:.0f}",
                "J (cm⁴)": round(J * 1e8, 0),
                "w (kN/m)": round(w_val, 2),
                "Tải tập trung P": pts_txt,
                "N_i (kN)": round(mf.N_i_kN, 2),
                "Vz_i / Vz_j (kN)": f"{mf.Vz_i_kN:+.1f} / {mf.Vz_j_kN:+.1f}",
                "T xoắn (kNm)": round(mf.T_kNm, 3),
                "My_i / M⁺ / My_j (kNm)": (
                    f"{mf.M_left_kNm:+.2f} / {mf.M_mid_max_kNm:+.2f} / {mf.M_right_kNm:+.2f}"
                    if m.member_type == "beam"
                    else f"{mf.My_i_kNm:+.2f} / — / {mf.My_j_kNm:+.2f}"
                ),
                "Mz_i / Mz_j (kNm)": f"{mf.Mz_i_kNm:+.2f} / {mf.Mz_j_kNm:+.2f}",
            }
        )
    return rows


def build_3d_beam_hand_check(sf_model: Dict[str, Any], beam_id: str, combo_code: str) -> Dict[str, Any]:
    """Kiểm chứng thay số trực tiếp 12×12 từ chuyển vị nút 3D ra nội lực (My, Vz, T, M⁺) cho 1 nhịp dầm 3D."""
    sols = sf_model.get("combo_solutions") or {}
    sol: Optional[FrameSolution3D] = sols.get(combo_code)
    nodes, members = _get_nodes_and_members(sf_model)
    nmap = {n.id: n for n in nodes}
    m = next((x for x in members if x.id == beam_id and x.member_type == "beam"), None)
    if sol is None or m is None:
        return {}
    mf = sol.member_forces.get(beam_id)
    if mf is None:
        return {}

    ni, nj = nmap[m.node_i], nmap[m.node_j]
    L, R = _local_axes_3d(ni, nj)
    A, Iy, Iz, J = m.section_properties()
    E = m.E_kN_m2
    G = m.G_kN_m2
    _use_t3 = bool(getattr(m, "use_timoshenko", False)) and (m.custom_props is None)
    _ri3 = float(getattr(m, "rigid_i_m", 0.0) or 0.0) if m.custom_props is None else 0.0
    _rj3 = float(getattr(m, "rigid_j_m", 0.0) or 0.0) if m.custom_props is None else 0.0
    if _use_t3 or _ri3 > 1e-9 or _rj3 > 1e-9:
        from core.analysis.advanced_fem_mechanics import (
            fixed_end_point_3d_timoshenko_rigid,
            fixed_end_udl_3d_rigid,
            local_stiffness_3d_timoshenko,
        )
        k_loc, _ai3, _aj3, _l03, _phiy3, _phiz3 = local_stiffness_3d_timoshenko(
            E, G, A, Iy, Iz, J, L, use_timoshenko=_use_t3, rigid_i_m=_ri3, rigid_j_m=_rj3
        )
    else:
        k_loc = _local_stiffness_3d(E, G, A, Iy, Iz, J, L)
        _ai3, _aj3, _l03, _phiy3 = 0.0, 0.0, L, 0.0
    # _local_stiffness_3d_for_member(marker)
    T = _transformation_3d(R)

    c_u, c_p = (sf_model.get("combo_member_loads") or {}).get(combo_code, ({}, {}))
    w_down = float(c_u.get(m.id, 0.0))
    pts = list(c_p.get(m.id, []))

    if _ai3 > 1e-9 or _aj3 > 1e-9:
        f_fix = fixed_end_udl_3d_rigid(w_down, L, _ai3, _aj3)
    else:
        f_fix = _fixed_end_udl_local_3d(w_down, L)
    for a_m, p_down in pts:
        if _use_t3 or _ai3 > 1e-9 or _aj3 > 1e-9:
            f_fix = f_fix + fixed_end_point_3d_timoshenko_rigid(float(p_down), float(a_m), L, _ai3, _aj3, phi_y=_phiy3)
        else:
            f_fix = f_fix + _fixed_end_point_local_3d(float(p_down), float(a_m), L)

    _end_rel_b = str(getattr(m, "end_release", "fixed_fixed") or "fixed_fixed")
    if _end_rel_b in ("pin_pin", "semi_fixed"):
        from core.analysis.eccentricity_and_release_3d import (
            condense_local_stiffness_and_fef_3d,
            resolve_release_dofs_from_mode,
        )
        _rd_b, _ra_b = resolve_release_dofs_from_mode(_end_rel_b)
        k_loc, f_fix = condense_local_stiffness_and_fef_3d(k_loc, f_fix, _rd_b, _ra_b)

    ui_g = np.array(sol.displacements.get(m.node_i, (0.0,) * 6), dtype=float)
    uj_g = np.array(sol.displacements.get(m.node_j, (0.0,) * 6), dtype=float)
    u_elem = np.concatenate([ui_g, uj_g])
    _ecc_bi = tuple(getattr(m, "ecc_i_m", (0.0, 0.0, 0.0)) or (0.0, 0.0, 0.0))
    _ecc_bj = tuple(getattr(m, "ecc_j_m", (0.0, 0.0, 0.0)) or (0.0, 0.0, 0.0))
    if any(abs(float(v)) > 1e-6 for v in (*_ecc_bi, *_ecc_bj)):
        from core.analysis.eccentricity_and_release_3d import build_rigid_offset_transform_3d
        u_elem = build_rigid_offset_transform_3d(_ecc_bi, _ecc_bj) @ u_elem
    u_loc = T @ u_elem
    f_el = k_loc @ u_loc
    f_loc = f_el + f_fix

    vz_i_hand = float(f_loc[2])
    vz_j_hand = -float(f_loc[8])
    m_left_hand = float(f_loc[4])
    m_right_hand = -float(f_loc[10])
    t_hand = float(abs(k_loc[3, 3] * (u_loc[9] - u_loc[3])))

    m_half = m_left_hand + vz_i_hand * (0.5 * L) - 0.5 * w_down * (0.5 * L) ** 2
    for a_m, p_down in pts:
        if 0.5 * L > a_m:
            m_half -= float(p_down) * (0.5 * L - float(a_m))
    m0_fem = m_half - 0.5 * (m_left_hand + m_right_hand)
    m0_theory = w_down * L * L / 8.0 + sum(float(p) * min(float(a), L - float(a)) * 0.5 for a, p in pts)
    dv_fem = vz_i_hand - vz_j_hand
    dv_theory = w_down * L + sum(float(p) for _, p in pts)

    err_m_left = abs(m_left_hand - mf.M_left_kNm)
    err_m_right = abs(m_right_hand - mf.M_right_kNm)
    err_vz_i = abs(vz_i_hand - mf.Vz_i_kN)
    err_t = abs(t_hand - mf.T_kNm)
    err_m0 = abs(m0_fem - m0_theory)
    err_dv = abs(dv_fem - dv_theory)

    return {
        "beam_id": beam_id,
        "story_name": m.story_name,
        "combo_code": combo_code,
        "node_i_label": ni.label or f"N{ni.id}",
        "node_j_label": nj.label or f"N{nj.id}",
        "L_m": L,
        "b_mm": m.b_mm,
        "h_mm": m.h_mm,
        "E_kN_m2": E,
        "G_kN_m2": G,
        "A_m2": A,
        "Iy_m4": Iy,
        "Iz_m4": Iz,
        "J_m4": J,
        "EIy_kNm2": E * Iy,
        "GJ_kNm2": G * J,
        "w_kN_m": w_down,
        "point_loads": pts,
        "u_loc": u_loc.tolist(),
        "f_fix": f_fix.tolist(),
        "f_el": f_el.tolist(),
        "f_loc": f_loc.tolist(),
        "k_my_i_terms": [
            ("k[4,2]·u'zi", float(k_loc[4, 2]), float(u_loc[2]), float(k_loc[4, 2] * u_loc[2])),
            ("k[4,4]·r'yi", float(k_loc[4, 4]), float(u_loc[4]), float(k_loc[4, 4] * u_loc[4])),
            ("k[4,8]·u'zj", float(k_loc[4, 8]), float(u_loc[8]), float(k_loc[4, 8] * u_loc[8])),
            ("k[4,10]·r'yj", float(k_loc[4, 10]), float(u_loc[10]), float(k_loc[4, 10] * u_loc[10])),
        ],
        "k_my_j_terms": [
            ("k[10,2]·u'zi", float(k_loc[10, 2]), float(u_loc[2]), float(k_loc[10, 2] * u_loc[2])),
            ("k[10,4]·r'yi", float(k_loc[10, 4]), float(u_loc[4]), float(k_loc[10, 4] * u_loc[4])),
            ("k[10,8]·u'zj", float(k_loc[10, 8]), float(u_loc[8]), float(k_loc[10, 8] * u_loc[8])),
            ("k[10,10]·r'yj", float(k_loc[10, 10]), float(u_loc[10]), float(k_loc[10, 10] * u_loc[10])),
        ],
        "m_left_hand": m_left_hand,
        "m_right_hand": m_right_hand,
        "vz_i_hand": vz_i_hand,
        "vz_j_hand": vz_j_hand,
        "t_hand": t_hand,
        "m_left_fem": mf.M_left_kNm,
        "m_right_fem": mf.M_right_kNm,
        "m_mid_fem": mf.M_mid_max_kNm,
        "vz_i_fem": mf.Vz_i_kN,
        "vz_j_fem": mf.Vz_j_kN,
        "t_fem": mf.T_kNm,
        "m0_fem": m0_fem,
        "m0_theory": m0_theory,
        "dv_fem": dv_fem,
        "dv_theory": dv_theory,
        "max_err": max(err_m_left, err_m_right, err_vz_i, err_t, err_m0, err_dv),
        "ok": max(err_m_left, err_m_right, err_vz_i, err_t, err_m0, err_dv) < 0.15,
    }


def build_3d_column_hand_check(sf_model: Dict[str, Any], col_id: str, combo_code: str) -> Dict[str, Any]:
    """Kiểm chứng thay số 12×12 cho 1 đoạn cột 3D chịu nén lệch tâm xiên 2 phương (N, Mx, My, Vx, Vy, T)."""
    sols = sf_model.get("combo_solutions") or {}
    sol: Optional[FrameSolution3D] = sols.get(combo_code)
    nodes, members = _get_nodes_and_members(sf_model)
    nmap = {n.id: n for n in nodes}
    m = next((x for x in members if x.id == col_id and x.member_type in ("column", "wall")), None)
    if sol is None or m is None:
        return {}
    mf = sol.member_forces.get(col_id)
    if mf is None:
        return {}

    ni, nj = nmap[m.node_i], nmap[m.node_j]
    L, R = _local_axes_3d(ni, nj)
    A, Iy, Iz, J = m.section_properties()
    E = m.E_kN_m2
    G = m.G_kN_m2
    _use_ct3 = bool(getattr(m, "use_timoshenko", False)) and (m.custom_props is None)
    _cri3 = float(getattr(m, "rigid_i_m", 0.0) or 0.0) if m.custom_props is None else 0.0
    _crj3 = float(getattr(m, "rigid_j_m", 0.0) or 0.0) if m.custom_props is None else 0.0
    if _use_ct3 or _cri3 > 1e-9 or _crj3 > 1e-9:
        from core.analysis.advanced_fem_mechanics import local_stiffness_3d_timoshenko
        k_loc, _, _, _, _, _ = local_stiffness_3d_timoshenko(
            E, G, A, Iy, Iz, J, L, use_timoshenko=_use_ct3, rigid_i_m=_cri3, rigid_j_m=_crj3
        )
    else:
        k_loc = _local_stiffness_3d(E, G, A, Iy, Iz, J, L)
    # _col_tim3_marker
    T = _transformation_3d(R)

    ui_g = np.array(sol.displacements.get(m.node_i, (0.0,) * 6), dtype=float)
    uj_g = np.array(sol.displacements.get(m.node_j, (0.0,) * 6), dtype=float)
    u_elem = np.concatenate([ui_g, uj_g])
    _ecc_ci = tuple(getattr(m, "ecc_i_m", (0.0, 0.0, 0.0)) or (0.0, 0.0, 0.0))
    _ecc_cj = tuple(getattr(m, "ecc_j_m", (0.0, 0.0, 0.0)) or (0.0, 0.0, 0.0))
    if any(abs(float(v)) > 1e-6 for v in (*_ecc_ci, *_ecc_cj)):
        from core.analysis.eccentricity_and_release_3d import build_rigid_offset_transform_3d
        u_elem = build_rigid_offset_transform_3d(_ecc_ci, _ecc_cj) @ u_elem
    u_loc = T @ u_elem
    f_loc = k_loc @ u_loc

    n_hand = float(f_loc[0])
    vx_i_hand = float(f_loc[2])
    vy_i_hand = float(f_loc[1])
    mx_bot_hand = float(f_loc[4])
    mx_top_hand = float(f_loc[10])
    my_bot_hand = float(f_loc[5])
    my_top_hand = float(f_loc[11])
    t_hand = float(max(abs(f_loc[3]), abs(f_loc[9])))

    eq_col_x = min(abs(vx_i_hand * L - (mx_bot_hand + mx_top_hand)), abs(vx_i_hand * L + (mx_bot_hand + mx_top_hand)))
    eq_col_y = min(abs(vy_i_hand * L - (my_bot_hand + my_top_hand)), abs(vy_i_hand * L + (my_bot_hand + my_top_hand)))

    max_err = max(
        abs(n_hand - mf.N_i_kN),
        abs(mx_bot_hand - mf.My_i_kNm),
        abs(mx_top_hand - mf.My_j_kNm),
        abs(my_bot_hand - mf.Mz_i_kNm),
        abs(my_top_hand - mf.Mz_j_kNm),
        abs(t_hand - mf.T_kNm),
        eq_col_x,
        eq_col_y,
    )

    return {
        "col_id": col_id,
        "story_name": m.story_name,
        "combo_code": combo_code,
        "node_i_label": ni.label or f"N{ni.id}",
        "node_j_label": nj.label or f"N{nj.id}",
        "H_m": L,
        "b_mm": m.b_mm,
        "h_mm": m.h_mm,
        "E_kN_m2": E,
        "G_kN_m2": G,
        "A_m2": A,
        "Iy_m4": Iy,
        "Iz_m4": Iz,
        "J_m4": J,
        "EA_kN": E * A,
        "EIy_kNm2": E * Iy,
        "EIz_kNm2": E * Iz,
        "GJ_kNm2": G * J,
        "ui_glob": ui_g.tolist(),
        "uj_glob": uj_g.tolist(),
        "u_loc": u_loc.tolist(),
        "n_hand": n_hand,
        "n_fem": mf.N_i_kN,
        "mx_bot_hand": mx_bot_hand,
        "mx_top_hand": mx_top_hand,
        "mx_bot_fem": mf.My_i_kNm,
        "mx_top_fem": mf.My_j_kNm,
        "my_bot_hand": my_bot_hand,
        "my_top_hand": my_top_hand,
        "my_bot_fem": mf.Mz_i_kNm,
        "my_top_fem": mf.Mz_j_kNm,
        "vx_hand": abs(vx_i_hand),
        "vx_fem": mf.Vx_col_max_kN,
        "vy_hand": abs(vy_i_hand),
        "vy_fem": mf.Vy_col_max_kN,
        "t_hand": t_hand,
        "t_fem": mf.T_kNm,
        "eq_col_x": eq_col_x,
        "eq_col_y": eq_col_y,
        "max_err": max_err,
        "ok": max_err < 0.15,
    }


def build_3d_joint_equilibrium_check(sf_model: Dict[str, Any], combo_code: str) -> Dict[str, Any]:
    """Kiểm tra cân bằng lực & mô-men 6 DOF tại 1 nút khung 3D điển hình (và cân bằng tầng Diaphragm)."""
    sols = sf_model.get("combo_solutions") or {}
    sol: Optional[FrameSolution3D] = sols.get(combo_code)
    if sol is None:
        return {}
    nodes, members = _get_nodes_and_members(sf_model)
    nmap = {n.id: n for n in nodes}
    diaph_set = set(sf_model.get("diaphragm_levels") or [])
    c_u, c_p = (sf_model.get("combo_member_loads") or {}).get(combo_code, ({}, {}))
    nodal_loads = (sf_model.get("combo_nodal_loads") or {}).get(combo_code, {})

    incident: Dict[int, List[FrameMember3D]] = {}
    for m in members:
        incident.setdefault(m.node_i, []).append(m)
        incident.setdefault(m.node_j, []).append(m)

    cand_nodes = [n for n in nodes if not any(n.restraints) and n.level_idx >= 1 and len(incident.get(n.id, [])) >= 3]
    if not cand_nodes:
        cand_nodes = [n for n in nodes if not any(n.restraints)]
    if not cand_nodes:
        return {}
    target = max(cand_nodes, key=lambda n: (len(incident.get(n.id, [])), -n.level_idx))
    is_diaph = target.level_idx in diaph_set

    rows: List[Dict[str, Any]] = []
    sum_f_int = np.zeros(6, dtype=float)

    for m in incident.get(target.id, []):
        ni, nj = nmap[m.node_i], nmap[m.node_j]
        L, R = _local_axes_3d(ni, nj)
        A, Iy, Iz, J = m.section_properties()
        _ut_j3 = bool(getattr(m, "use_timoshenko", False)) and (m.custom_props is None)
        _ri_j3 = float(getattr(m, "rigid_i_m", 0.0) or 0.0) if m.custom_props is None else 0.0
        _rj_j3 = float(getattr(m, "rigid_j_m", 0.0) or 0.0) if m.custom_props is None else 0.0
        if _ut_j3 or _ri_j3 > 1e-9 or _rj_j3 > 1e-9:
            from core.analysis.advanced_fem_mechanics import (
                fixed_end_point_3d_timoshenko_rigid,
                fixed_end_udl_3d_rigid,
                local_stiffness_3d_timoshenko,
            )

            k_loc, _ai_j3, _aj_j3, _, _phiy_j3, _ = local_stiffness_3d_timoshenko(
                m.E_kN_m2, m.G_kN_m2, A, Iy, Iz, J, L, use_timoshenko=_ut_j3, rigid_i_m=_ri_j3, rigid_j_m=_rj_j3
            )
        else:
            k_loc = _local_stiffness_3d(m.E_kN_m2, m.G_kN_m2, A, Iy, Iz, J, L)
            _ai_j3, _aj_j3, _phiy_j3 = 0.0, 0.0, 0.0
        # _jnt_tim3_marker
        T = _transformation_3d(R)

        f_fix = np.zeros(12, dtype=float)
        if m.member_type == "beam":
            w_down = float(c_u.get(m.id, 0.0))
            f_fix = (
                fixed_end_udl_3d_rigid(w_down, L, _ai_j3, _aj_j3)
                if (_ai_j3 > 1e-9 or _aj_j3 > 1e-9)
                else _fixed_end_udl_local_3d(w_down, L)
            )
            for a_m, p_down in c_p.get(m.id, []):
                if _ut_j3 or _ai_j3 > 1e-9 or _aj_j3 > 1e-9:
                    f_fix = f_fix + fixed_end_point_3d_timoshenko_rigid(
                        float(p_down), float(a_m), L, _ai_j3, _aj_j3, phi_y=_phiy_j3
                    )
                else:
                    f_fix = f_fix + _fixed_end_point_local_3d(float(p_down), float(a_m), L)

        _end_rel_j = str(getattr(m, "end_release", "fixed_fixed") or "fixed_fixed")
        if m.member_type == "beam" and _end_rel_j in ("pin_pin", "semi_fixed"):
            from core.analysis.eccentricity_and_release_3d import (
                condense_local_stiffness_and_fef_3d,
                resolve_release_dofs_from_mode,
            )
            _rd_j, _ra_j = resolve_release_dofs_from_mode(_end_rel_j)
            k_loc, f_fix = condense_local_stiffness_and_fef_3d(k_loc, f_fix, _rd_j, _ra_j)

        ui_g = np.array(sol.displacements.get(m.node_i, (0.0,) * 6), dtype=float)
        uj_g = np.array(sol.displacements.get(m.node_j, (0.0,) * 6), dtype=float)
        u_elem_j = np.concatenate([ui_g, uj_g])
        _ecc_ji = tuple(getattr(m, "ecc_i_m", (0.0, 0.0, 0.0)) or (0.0, 0.0, 0.0))
        _ecc_jj = tuple(getattr(m, "ecc_j_m", (0.0, 0.0, 0.0)) or (0.0, 0.0, 0.0))
        T_off_j = None
        if any(abs(float(v)) > 1e-6 for v in (*_ecc_ji, *_ecc_jj)):
            from core.analysis.eccentricity_and_release_3d import build_rigid_offset_transform_3d
            T_off_j = build_rigid_offset_transform_3d(_ecc_ji, _ecc_jj)
            u_elem_j = T_off_j @ u_elem_j
        u_loc = T @ u_elem_j
        f_loc = k_loc @ u_loc + f_fix
        f_glob = T.T @ f_loc
        if T_off_j is not None:
            f_glob = T_off_j.T @ f_glob

        end_vec = f_glob[:6] if m.node_i == target.id else f_glob[6:]
        end_tag = "Đầu i" if m.node_i == target.id else "Đầu j"
        sum_f_int += end_vec
        rows.append(
            {
                "Phần tử giao nút": f"{m.id} ({end_tag})",
                "Loại": "Dầm" if m.member_type == "beam" else "Cột",
                "Fx (kN)": round(float(end_vec[0]), 2),
                "Fy (kN)": round(float(end_vec[1]), 2),
                "Fz (kN)": round(float(end_vec[2]), 2),
                "Mx (kNm)": round(float(end_vec[3]), 2),
                "My (kNm)": round(float(end_vec[4]), 2),
                "Mz (kNm)": round(float(end_vec[5]), 2),
            }
        )

    f_ext = np.array(nodal_loads.get(target.id, (0.0,) * 6), dtype=float)
    res_vec = sum_f_int - f_ext
    rows.append(
        {
            "Phần tử giao nút": "Σ Nội lực các thanh (K·u + f_ngàm)",
            "Loại": "Tổng nội lực",
            "Fx (kN)": round(float(sum_f_int[0]), 2),
            "Fy (kN)": round(float(sum_f_int[1]), 2),
            "Fz (kN)": round(float(sum_f_int[2]), 2),
            "Mx (kNm)": round(float(sum_f_int[3]), 2),
            "My (kNm)": round(float(sum_f_int[4]), 2),
            "Mz (kNm)": round(float(sum_f_int[5]), 2),
        }
    )
    rows.append(
        {
            "Phần tử giao nút": "Ngoại lực đặt trực tiếp tại nút",
            "Loại": "Ngoại lực",
            "Fx (kN)": round(float(f_ext[0]), 2),
            "Fy (kN)": round(float(f_ext[1]), 2),
            "Fz (kN)": round(float(f_ext[2]), 2),
            "Mx (kNm)": round(float(f_ext[3]), 2),
            "My (kNm)": round(float(f_ext[4]), 2),
            "Mz (kNm)": round(float(f_ext[5]), 2),
        }
    )
    rows.append(
        {
            "Phần tử giao nút": "Sai số Δ = ΣNội lực − Ngoại lực",
            "Loại": "Kiểm chứng" + (" (Fx/Fy/Mz truyền qua Sàn cứng)" if is_diaph else ""),
            "Fx (kN)": round(float(res_vec[0]), 4),
            "Fy (kN)": round(float(res_vec[1]), 4),
            "Fz (kN)": round(float(res_vec[2]), 4),
            "Mx (kNm)": round(float(res_vec[3]), 4),
            "My (kNm)": round(float(res_vec[4]), 4),
            "Mz (kNm)": round(float(res_vec[5]), 4),
        }
    )

    free_dof_err = float(max(abs(res_vec[2]), abs(res_vec[3]), abs(res_vec[4])))
    if not is_diaph:
        free_dof_err = float(max(free_dof_err, abs(res_vec[0]), abs(res_vec[1]), abs(res_vec[5])))

    return {
        "node_id": target.id,
        "node_label": target.label or f"N{target.id}",
        "level_idx": target.level_idx,
        "is_diaphragm": is_diaph,
        "combo_code": combo_code,
        "rows": rows,
        "err_Fz_kN": abs(float(res_vec[2])),
        "err_Mx_kNm": abs(float(res_vec[3])),
        "err_My_kNm": abs(float(res_vec[4])),
        "diaph_transfer_Fx_kN": float(res_vec[0]),
        "diaph_transfer_Fy_kN": float(res_vec[1]),
        "free_dof_err": free_dof_err,
        "ok": free_dof_err < 0.05,
    }


def build_space_frame_calc_memo(*args: Any, **kwargs: Any) -> Any:
    from core.analysis.space_frame_audit_word import build_space_frame_calc_memo as _fn
    return _fn(*args, **kwargs)


def append_space_frame_3d_word_section(*args: Any, **kwargs: Any) -> Any:
    from core.analysis.space_frame_audit_word import append_space_frame_3d_word_section as _fn
    return _fn(*args, **kwargs)


def export_space_frame_audit_word_bytes(*args: Any, **kwargs: Any) -> Any:
    from core.analysis.space_frame_audit_word import export_space_frame_audit_word_bytes as _fn
    return _fn(*args, **kwargs)
