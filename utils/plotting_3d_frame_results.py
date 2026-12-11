"""Biểu đồ chuyển vị & nội lực khung không gian 3D (tách từ plotting_3d_frame.py)."""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import plotly.graph_objects as go

from utils.plotting_3d_frame import (
    _build_story_beam_type_lookup,
    _classify_member_group,
    _detect_submesh_node_ids,
    _scene_layout,
)


def _filter_members_3d(
    info: ProjectInfo,
    members: List[Any],
    node_map: Dict[int, Any],
    scope_filter: str,
    meta_map: Optional[Dict[str, Any]] = None,
) -> List[Any]:
    """Lọc danh sách thanh 3D theo chế độ xem (Toàn nhà / Thanh phụ DP-DCX-DM / Từng tầng / Từng trục X hoặc Y)."""
    if not scope_filter or scope_filter == "Toàn nhà 3D":
        return members
    if "Dầm phụ" in scope_filter and "Console" in scope_filter:
        sbt = _build_story_beam_type_lookup(info)
        deg_f: Dict[int, int] = {}
        for m in members:
            deg_f[m.node_i] = deg_f.get(m.node_i, 0) + 1
            deg_f[m.node_j] = deg_f.get(m.node_j, 0) + 1
        sec_only = [
            m for m in members
            if _classify_member_group(m, meta_map=meta_map, node_deg=deg_f, story_beam_types=sbt) in ("beam_sec", "beam_console", "beam_edge")
        ]
        return sec_only if sec_only else members
    if scope_filter.startswith("Tầng: "):
        st_name = scope_filter.replace("Tầng: ", "", 1).strip()
        return [m for m in members if str(m.story_name) == st_name]
    if scope_filter.startswith("Khung X — Trục "):
        y_lbl = scope_filter.replace("Khung X — Trục ", "", 1).strip()
        if y_lbl in info.grid.y_labels:
            y_tgt = float(info.grid.y_coords_m[info.grid.y_labels.index(y_lbl)])
            return [
                m for m in members
                if abs(node_map[m.node_i].y_m - y_tgt) < 1e-3 and abs(node_map[m.node_j].y_m - y_tgt) < 1e-3
            ]
    if scope_filter.startswith("Khung Y — Trục "):
        x_lbl = scope_filter.replace("Khung Y — Trục ", "", 1).strip()
        if x_lbl in info.grid.x_labels:
            x_tgt = float(info.grid.x_coords_m[info.grid.x_labels.index(x_lbl)])
            return [
                m for m in members
                if abs(node_map[m.node_i].x_m - x_tgt) < 1e-3 and abs(node_map[m.node_j].x_m - x_tgt) < 1e-3
            ]
    return members


def _eval_member_profile_3d(
    m: Any,
    mf: Any,
    diagram_type: str,
    w_down: float,
    pts: List[Tuple[float, float]],
    n_seg: int = 12,
) -> Tuple[List[float], List[float], Tuple[float, float, float]]:
    """
    Trả về (ts, vals, offset_dir_3d) dọc theo thanh 3D (t in [0, 1]):
    - Dầm:
      + M: đường cong parabol M(x) = My_i + Vz_i*x - 0.5*w*x^2 - sum(P*(x-a)); vẽ căng thớ (M>0 xuống -Z, M<0 lên +Z)
      + V: V(x) = Vz_i - w*x - sum(P) dọc +Z
      + N: lực dọc N dọc +Z
      + T: mô-men xoắn T dọc +Z
    - Cột:
      + M: mô-men uốn My_i -> -My_j dọc phương X (nếu lớn hơn Mz) hoặc Mz dọc phương Y
      + V: lực cắt phương chủ đạo (Vz dọc X hoặc Vy dọc Y)
      + N: lực nén dọc trục dọc +X
      + T: mô-men xoắn dọc +X
    """
    L = max(1e-6, float(mf.length_m))
    ts = [i / float(n_seg) for i in range(n_seg + 1)]
    vals: List[float] = []

    if m.member_type == "beam":
        # Hướng dựng biểu đồ cho dầm: theo phương đứng Z (riêng M quy ước căng thớ: dương vẽ xuống -Z, âm vẽ lên +Z)
        off_dir = (0.0, 0.0, -1.0) if diagram_type == "M" else (0.0, 0.0, 1.0)
        for t in ts:
            x = t * L
            if diagram_type == "M":
                v = float(mf.My_i_kNm) + float(mf.Vz_i_kN) * x - 0.5 * w_down * x * x
                for a_m, p_down in pts:
                    if x > a_m:
                        v -= p_down * (x - a_m)
                vals.append(v)
            elif diagram_type == "V":
                v = float(mf.Vz_i_kN) - w_down * x
                for a_m, p_down in pts:
                    if x > a_m:
                        v -= p_down
                vals.append(v)
            elif diagram_type == "N":
                vals.append(float(mf.N_i_kN) * (1.0 - t) + float(mf.N_j_kN) * t)
            else:  # T
                vals.append(float(mf.T_kNm))
        return ts, vals, off_dir

    # Cột / Cổ móng
    use_y_plane = (float(mf.My_col_max_kNm) > float(mf.Mx_col_max_kNm) + 1e-4) if diagram_type in ("M", "V") else False
    off_dir = (0.0, 1.0, 0.0) if use_y_plane else (1.0, 0.0, 0.0)
    for t in ts:
        if diagram_type == "M":
            if use_y_plane:
                v0, v1 = float(mf.Mz_i_kNm), -float(mf.Mz_j_kNm)
            else:
                v0, v1 = float(mf.My_i_kNm), -float(mf.My_j_kNm)
            vals.append(v0 * (1.0 - t) + v1 * t)
        elif diagram_type == "V":
            v = float(mf.Vy_i_kN) if use_y_plane else float(mf.Vz_i_kN)
            vals.append(v)
        elif diagram_type == "N":
            vals.append(float(mf.N_i_kN) * (1.0 - t) + float(mf.N_j_kN) * t)
        else:  # T
            vals.append(float(mf.T_kNm))
    return ts, vals, off_dir


def plot_space_frame_deformed_3d(
    info: ProjectInfo,
    sf_model: Dict[str, Any],
    combo_code: str = "BAO",
    scope_filter: str = "Toàn nhà 3D",
    dark_bg: bool = True,
    height: int = 560,
) -> Tuple[go.Figure, List[Dict[str, Any]]]:
    """
    Vẽ Biểu đồ Biến dạng khung không gian 3D phóng đại (Deformed Shape — tương tự ETABS):
    - Khung gốc (chưa biến dạng) vẽ nét đứt mờ.
    - Khung biến dạng phóng đại (tự chuẩn hóa tỷ lệ khuếch đại) vẽ nét liền nổi bật.
    - Tô màu các nút khung theo tổng độ lớn chuyển vị |u| = sqrt(ux² + uy² + uz²) (mm) để quan sát trực diện xoắn tầng & võng dầm.
    """
    nodes = list(sf_model.get("solve_nodes") or sf_model.get("nodes") or [])
    members = list(sf_model.get("solve_members") or sf_model.get("members") or [])
    sols = sf_model.get("combo_solutions") or {}
    node_map = {n.id: n for n in nodes}

    # Chọn tổ hợp hiển thị (khi đang chọn BAO -> tự ưu tiên tổ hợp gió / động đất có chuyển vị ngang rõ nhất)
    chosen_combo = combo_code
    if combo_code == "BAO" or combo_code not in sols:
        pref_order = ("SLS-WX", "SLS-WY", "ULS-4X", "ULS-4Y", "ULS-2X", "ULS-2Y", "EQ-1X", "EQ-1Y", "ULS-1")
        chosen_combo = next((c for c in pref_order if c in sols), next(iter(sols.keys()), ""))
    sol = sols.get(chosen_combo)
    if sol is None or not getattr(sol, "displacements", None):
        fig_empty = go.Figure()
        fig_empty.update_layout(**_scene_layout(dark_bg, "Chưa có dữ liệu chuyển vị 3D", height=height))
        return fig_empty, []

    filt_members = _filter_members_3d(info, members, node_map, scope_filter, meta_map=sf_model.get("beam_meta_map") or {})
    active_nids = {m.node_i for m in filt_members} | {m.node_j for m in filt_members}
    disp = sol.displacements

    max_u_m = 0.0
    for nid in active_nids:
        if nid in disp:
            ux, uy, uz = float(disp[nid][0]), float(disp[nid][1]), float(disp[nid][2])
            max_u_m = max(max_u_m, math.sqrt(ux * ux + uy * uy + uz * uz))

    span_ref = max(3.0, float(info.grid.total_width_m), float(info.grid.total_length_m), float(info.total_height_m))
    scale_fac = (0.085 * span_ref) / max_u_m if max_u_m > 1e-7 else 1.0
    scale_fac = min(max(scale_fac, 1.0), 500.0)

    def _def_xyz(nid: int) -> Tuple[float, float, float]:
        n = node_map[nid]
        if nid not in disp:
            return n.x_m, n.y_m, n.z_m
        ux, uy, uz = float(disp[nid][0]), float(disp[nid][1]), float(disp[nid][2])
        return n.x_m + ux * scale_fac, n.y_m + uy * scale_fac, n.z_m + uz * scale_fac

    fig = go.Figure()

    # 1. Khung gốc nét đứt mờ
    ox, oy, oz = [], [], []
    dx, dy, dz = [], [], []
    for m in filt_members:
        if m.node_i not in node_map or m.node_j not in node_map:
            continue
        ni, nj = node_map[m.node_i], node_map[m.node_j]
        ox.extend([ni.x_m, nj.x_m, None])
        oy.extend([ni.y_m, nj.y_m, None])
        oz.extend([ni.z_m, nj.z_m, None])
        xi, yi, zi = _def_xyz(m.node_i)
        xj, yj, zj = _def_xyz(m.node_j)
        dx.extend([xi, xj, None])
        dy.extend([yi, yj, None])
        dz.extend([zi, zj, None])

    fig.add_trace(
        go.Scatter3d(
            x=ox, y=oy, z=oz,
            mode="lines",
            line=dict(color="rgba(148,163,184,0.35)" if dark_bg else "rgba(100,116,139,0.35)", width=1.6, dash="dash"),
            name="Khung gốc chưa biến dạng",
            hoverinfo="skip",
        )
    )
    fig.add_trace(
        go.Scatter3d(
            x=dx, y=dy, z=dz,
            mode="lines",
            line=dict(color="#38BDF8" if dark_bg else "#0284C7", width=3.4),
            name=f"Khung biến dạng (×{scale_fac:.0f})",
            hoverinfo="skip",
        )
    )

    # 2. Nút biến dạng tô màu theo biên độ |u| (mm)
    nx_p, ny_p, nz_p, u_mag_mm, n_hover = [], [], [], [], []
    top_rows: List[Dict[str, Any]] = []
    for nid in sorted(active_nids):
        if nid not in node_map or nid not in disp:
            continue
        n = node_map[nid]
        ux_mm = float(disp[nid][0]) * 1000.0
        uy_mm = float(disp[nid][1]) * 1000.0
        uz_mm = float(disp[nid][2]) * 1000.0
        umag = math.sqrt(ux_mm ** 2 + uy_mm ** 2 + uz_mm ** 2)
        px, py, pz = _def_xyz(nid)
        nx_p.append(px)
        ny_p.append(py)
        nz_p.append(pz)
        u_mag_mm.append(round(umag, 2))
        n_hover.append(
            f"<b>Nút {n.label}</b> (z={n.z_m:+.2f}m)<br>"
            f"ux = {ux_mm:+.2f} mm | uy = {uy_mm:+.2f} mm | uz = {uz_mm:+.2f} mm<br>"
            f"Tổng |u| = <b>{umag:.2f} mm</b>"
        )
        top_rows.append(
            {
                "🤖 Nút": n.label,
                "🤖 Cao độ z (m)": round(n.z_m, 2),
                "🤖 ux (mm)": round(ux_mm, 2),
                "🤖 uy (mm)": round(uy_mm, 2),
                "🤖 uz (mm)": round(uz_mm, 2),
                "🤖 Tổng |u| (mm)": round(umag, 2),
            }
        )

    if nx_p:
        fig.add_trace(
            go.Scatter3d(
                x=nx_p, y=ny_p, z=nz_p,
                mode="markers",
                marker=dict(
                    size=5.5,
                    color=u_mag_mm,
                    colorscale="Turbo",
                    colorbar=dict(title="|u| (mm)", thickness=12, len=0.6),
                    showscale=True,
                ),
                text=n_hover,
                hoverinfo="text",
                name="Biên độ chuyển vị nút |u| (mm)",
            )
        )

    top_rows.sort(key=lambda r: float(r["🤖 Tổng |u| (mm)"]), reverse=True)
    title_str = (
        f"Biến dạng Khung không gian 3D — Tổ hợp {chosen_combo} "
        f"(u_max = {max_u_m * 1000.0:.2f} mm • Phóng đại ×{scale_fac:.0f} | {scope_filter})"
    )
    fig.update_layout(**_scene_layout(dark_bg, title_str, height=height))
    return fig, top_rows[:30]


def plot_space_frame_diagram_3d(
    info: ProjectInfo,
    sf_model: Dict[str, Any],
    combo_code: str = "BAO",
    diagram_type: str = "M",
    scope_filter: str = "Toàn nhà 3D",
    dark_bg: bool = True,
    height: int = 540,
) -> Tuple[go.Figure, List[Dict[str, Any]]]:
    """
    Vẽ Biểu đồ Nội lực 3D (M / V / N / T) trực tiếp trên khung không gian 3D.
    Trả về (fig, top_rows) để hiển thị đồng thời bảng Top cấu kiện có nội lực chi phối lớn nhất.
    """
    if str(diagram_type).upper() == "D":
        return plot_space_frame_deformed_3d(info=info, sf_model=sf_model, combo_code=combo_code, scope_filter=scope_filter, dark_bg=dark_bg, height=height)
    nodes = sf_model.get("nodes") or []
    members_all = sf_model.get("members") or []
    node_map = {n.id: n for n in nodes}
    solutions: Dict[str, Any] = sf_model.get("combo_solutions") or {}
    uls_codes: List[str] = sf_model.get("uls_combo_codes") or list(solutions.keys())
    combo_loads: Dict[str, Any] = sf_model.get("combo_member_loads") or {}

    meta_map = sf_model.get("beam_meta_map") or {}
    story_bt_map = _build_story_beam_type_lookup(info)
    node_deg_all: Dict[int, int] = {}
    for m_a in members_all:
        node_deg_all[m_a.node_i] = node_deg_all.get(m_a.node_i, 0) + 1
        node_deg_all[m_a.node_j] = node_deg_all.get(m_a.node_j, 0) + 1
    members = _filter_members_3d(info, members_all, node_map, scope_filter, meta_map=meta_map)
    grp_vn = {
        "beam_x": "Dầm chính",
        "beam_y": "Dầm dọc",
        "beam_sec": "Dầm phụ",
        "beam_console": "Dầm console",
        "beam_edge": "Dầm môi",
        "tie": "Đà kiềng",
        "col": "Cột",
        "neck": "Cổ móng/Hầm",
    }
    rel_vn_s = {"fixed_fixed": "Ngàm", "pin_pin": "Khớp M=0", "semi_fixed": "Bán ngàm", "cantilever": "Console"}
    is_env = str(combo_code).startswith("BAO")
    d_type = str(diagram_type).upper()

    meta_map = {
        "M": ("Mô-men uốn M", "kNm", "#F97316", "#38BDF8"),
        "V": ("Lực cắt Q", "kN", "#10B981", "#F59E0B"),
        "N": ("Lực dọc N", "kN", "#A855F7", "#EC4899"),
        "T": ("Mô-men xoắn không gian T", "kNm", "#EAB308", "#EF4444"),
    }
    d_name, d_unit, col_pos, col_neg = meta_map.get(d_type, meta_map["M"])

    # Tính trước biên dạng cho mọi thanh để tìm max chuẩn hóa tỷ lệ vẽ
    profiles: List[Tuple[Any, List[float], List[float], List[float], Tuple[float, float, float], str]] = []
    # Tuple: (member, ts, vals_max, vals_min_or_empty, off_dir, gov_combo_str)
    max_abs = 0.0
    summary_rows: List[Dict[str, Any]] = []

    for m in members:
        if is_env:
            ts_ref: List[float] = []
            vmax: List[float] = []
            vmin: List[float] = []
            off_ref = (0.0, 0.0, -1.0)
            gov_c = uls_codes[0] if uls_codes else ""
            gov_val = -1.0
            for c_code in uls_codes:
                sol = solutions.get(c_code)
                if sol is None or m.id not in sol.member_forces:
                    continue
                mf = sol.member_forces[m.id]
                u_map, p_map = combo_loads.get(c_code, ({}, {}))
                ts, vals, off_d = _eval_member_profile_3d(m, mf, d_type, float(u_map.get(m.id, 0.0)), p_map.get(m.id, []), n_seg=10)
                if not ts_ref:
                    ts_ref = ts
                    vmax = list(vals)
                    vmin = list(vals)
                    off_ref = off_d
                else:
                    for idx_t, vv in enumerate(vals):
                        if vv > vmax[idx_t]:
                            vmax[idx_t] = vv
                        if vv < vmin[idx_t]:
                            vmin[idx_t] = vv
                cur_m = max(abs(x) for x in vals)
                if cur_m > gov_val:
                    gov_val = cur_m
                    gov_c = c_code
            if ts_ref:
                max_abs = max(max_abs, max(abs(x) for x in vmax), max(abs(x) for x in vmin))
                profiles.append((m, ts_ref, vmax, vmin, off_ref, gov_c))
                summary_rows.append(
                    {
                        "Mã thanh": m.id,
                        "Loại": grp_vn.get(_classify_member_group(m, meta_map=meta_map, node_deg=node_deg_all, story_beam_types=story_bt_map), "Dầm" if m.member_type == "beam" else "Cột"),
                        "Liên kết": rel_vn_s.get(str(getattr(m, "end_release", "fixed_fixed") or "fixed_fixed").lower(), "Ngàm") if m.member_type == "beam" else "Ngàm",
                        "Tầng": m.story_name,
                        "Tiết diện": f"{m.b_mm}×{m.h_mm}",
                        f"Max (+) ({d_unit})": round(max(vmax), 2),
                        f"Min (-) ({d_unit})": round(min(vmin), 2),
                        f"|Max| ({d_unit})": round(max(max(abs(x) for x in vmax), max(abs(x) for x in vmin)), 2),
                        "Tổ hợp chi phối": gov_c,
                    }
                )
        else:
            sol = solutions.get(combo_code)
            if sol is None or m.id not in sol.member_forces:
                continue
            mf = sol.member_forces[m.id]
            u_map, p_map = combo_loads.get(combo_code, ({}, {}))
            ts, vals, off_d = _eval_member_profile_3d(m, mf, d_type, float(u_map.get(m.id, 0.0)), p_map.get(m.id, []), n_seg=12)
            m_peak = max(abs(x) for x in vals)
            max_abs = max(max_abs, m_peak)
            profiles.append((m, ts, vals, [], off_d, combo_code))
            summary_rows.append(
                {
                    "Mã thanh": m.id,
                    "Loại": grp_vn.get(_classify_member_group(m, meta_map=meta_map, node_deg=node_deg_all, story_beam_types=story_bt_map), "Dầm" if m.member_type == "beam" else "Cột"),
                    "Liên kết": rel_vn_s.get(str(getattr(m, "end_release", "fixed_fixed") or "fixed_fixed").lower(), "Ngàm") if m.member_type == "beam" else "Ngàm",
                    "Tầng": m.story_name,
                    "Tiết diện": f"{m.b_mm}×{m.h_mm}",
                    f"Đầu i ({d_unit})": round(vals[0], 2),
                    f"Giữa ({d_unit})": round(vals[len(vals) // 2], 2),
                    f"Đầu j ({d_unit})": round(vals[-1], 2),
                    f"|Max| ({d_unit})": round(m_peak, 2),
                }
            )

    fig = go.Figure()

    # 1. Khung dây kết cấu (tách nét nổi cho hệ DP/DCX/DM + hiện Khớp đầu thanh & Nút chia Sub-mesh)
    fx, fy, fz = [], [], []
    sx_f, sy_f, sz_f = [], [], []
    rx_d, ry_d, rz_d, rt_d = [], [], [], []
    for m in members:
        ni, nj = node_map.get(m.node_i), node_map.get(m.node_j)
        if ni is None or nj is None:
            continue
        g_k = _classify_member_group(m, meta_map=meta_map, node_deg=node_deg_all, story_beam_types=story_bt_map)
        if g_k in ("beam_sec", "beam_console", "beam_edge"):
            sx_f.extend([ni.x_m, nj.x_m, None])
            sy_f.extend([ni.y_m, nj.y_m, None])
            sz_f.extend([ni.z_m, nj.z_m, None])
        else:
            fx.extend([ni.x_m, nj.x_m, None])
            fy.extend([ni.y_m, nj.y_m, None])
            fz.extend([ni.z_m, nj.z_m, None])
        rel_k = str(getattr(m, "end_release", "fixed_fixed") or "fixed_fixed").lower()
        L_seg = math.sqrt((nj.x_m - ni.x_m) ** 2 + (nj.y_m - ni.y_m) ** 2 + (nj.z_m - ni.z_m) ** 2)
        if m.member_type == "beam" and rel_k in ("pin_pin", "semi_fixed") and L_seg > 0.15:
            tf = min(0.12, 0.22 / L_seg)
            for t_p in (tf, 1.0 - tf):
                rx_d.append(ni.x_m + t_p * (nj.x_m - ni.x_m))
                ry_d.append(ni.y_m + t_p * (nj.y_m - ni.y_m))
                rz_d.append(ni.z_m + t_p * (nj.z_m - ni.z_m))
                rt_d.append(f"○ Khớp {m.id} ({rel_vn_s.get(rel_k, rel_k)})")
    if fx:
        fig.add_trace(
            go.Scatter3d(
                x=fx, y=fy, z=fz,
                mode="lines",
                line=dict(color="rgba(148,163,184,0.55)" if dark_bg else "rgba(71,85,105,0.48)", width=2.4),
                name="Trục phần tử khung 3D",
                hoverinfo="skip",
            )
        )
    if sx_f:
        fig.add_trace(
            go.Scatter3d(
                x=sx_f, y=sy_f, z=sz_f,
                mode="lines",
                line=dict(color="#2DD4BF" if dark_bg else "#0D9488", width=3.2),
                name="Trục Dầm phụ / Console / Môi",
                hoverinfo="skip",
            )
        )
    if rx_d:
        fig.add_trace(
            go.Scatter3d(
                x=rx_d, y=ry_d, z=rz_d,
                mode="markers",
                marker=dict(size=5.5, symbol="circle-open", color="#FB923C", line=dict(color="#FB923C", width=2.2)),
                name="Khớp đầu thanh (M=0)",
                text=rt_d,
                hoverinfo="text",
            )
        )
    sub_nids_d = _detect_submesh_node_ids(nodes, members_all)
    used_nids_d = {m.node_i for m in members} | {m.node_j for m in members}
    sub_pts_d = [node_map[nid] for nid in sorted(sub_nids_d & used_nids_d) if nid in node_map]
    if sub_pts_d:
        fig.add_trace(
            go.Scatter3d(
                x=[n.x_m for n in sub_pts_d],
                y=[n.y_m for n in sub_pts_d],
                z=[n.z_m for n in sub_pts_d],
                mode="markers",
                marker=dict(size=4.5, symbol="square", color="#FACC15", line=dict(color="#0F172A", width=0.9)),
                name=f"Nút Sub-mesh ({len(sub_pts_d)})",
                text=[f"Nút Sub-mesh {n.label}" for n in sub_pts_d],
                hoverinfo="text",
            )
        )

    h_story_avg = (info.total_height_m / max(1, info.num_stories)) if info.num_stories else 3.4
    diag_scale = (0.38 * h_story_avg) / max(max_abs, 1e-6)

    # 2. Vẽ đường biên dạng biểu đồ + các vạch tung độ (hatching) trên khung 3D
    c1_x, c1_y, c1_z, c1_t = [], [], [], []
    c2_x, c2_y, c2_z, c2_t = [], [], [], []
    h1_x, h1_y, h1_z = [], [], []
    lbl_x, lbl_y, lbl_z, lbl_t = [], [], [], []

    for m, ts, v_main, v_min, (ox, oy, oz), gov_c in profiles:
        ni, nj = node_map.get(m.node_i), node_map.get(m.node_j)
        if ni is None or nj is None:
            continue
        # Biên chính (hoặc bao Max)
        for idx_t, (t, val) in enumerate(zip(ts, v_main)):
            bx = ni.x_m + t * (nj.x_m - ni.x_m)
            by = ni.y_m + t * (nj.y_m - ni.y_m)
            bz = ni.z_m + t * (nj.z_m - ni.z_m)
            dx = val * diag_scale
            px, py, pz = bx + ox * dx, by + oy * dx, bz + oz * dx
            c1_x.append(px)
            c1_y.append(py)
            c1_z.append(pz)
            c1_t.append(f"{m.id} ({gov_c}): {d_type} = {val:+.2f} {d_unit}")
            if idx_t % 2 == 0 or idx_t == len(ts) - 1:
                h1_x.extend([bx, px, None])
                h1_y.extend([by, py, None])
                h1_z.extend([bz, pz, None])
        c1_x.append(None)
        c1_y.append(None)
        c1_z.append(None)
        c1_t.append("")

        # Biên bao Min (khi đang xem chế độ BAO)
        if v_min:
            for idx_t, (t, val) in enumerate(zip(ts, v_min)):
                bx = ni.x_m + t * (nj.x_m - ni.x_m)
                by = ni.y_m + t * (nj.y_m - ni.y_m)
                bz = ni.z_m + t * (nj.z_m - ni.z_m)
                dx = val * diag_scale
                px, py, pz = bx + ox * dx, by + oy * dx, bz + oz * dx
                c2_x.append(px)
                c2_y.append(py)
                c2_z.append(pz)
                c2_t.append(f"{m.id} (BAO Min): {d_type} = {val:+.2f} {d_unit}")
                if idx_t % 3 == 0 or idx_t == len(ts) - 1:
                    h1_x.extend([bx, px, None])
                    h1_y.extend([by, py, None])
                    h1_z.extend([bz, pz, None])
            c2_x.append(None)
            c2_y.append(None)
            c2_z.append(None)
            c2_t.append("")

        # Nhãn trị số đỉnh trên từng thanh (khi lọc trục/tầng hoặc với các thanh có trị số đáng kể)
        all_v_here = list(v_main) + list(v_min)
        if all_v_here:
            peak_val = max(all_v_here, key=lambda v: abs(v))
            if abs(peak_val) >= (0.05 * max_abs if scope_filter != "Toàn nhà 3D" else 0.35 * max_abs):
                if peak_val in v_main:
                    t_pk = ts[v_main.index(peak_val)]
                else:
                    t_pk = ts[v_min.index(peak_val)]
                bx = ni.x_m + t_pk * (nj.x_m - ni.x_m)
                by = ni.y_m + t_pk * (nj.y_m - ni.y_m)
                bz = ni.z_m + t_pk * (nj.z_m - ni.z_m)
                dx = peak_val * diag_scale
                lbl_x.append(bx + ox * dx)
                lbl_y.append(by + oy * dx)
                lbl_z.append(bz + oz * dx)
                lbl_t.append(f"{peak_val:.1f}")

    if h1_x:
        fig.add_trace(
            go.Scatter3d(
                x=h1_x, y=h1_y, z=h1_z,
                mode="lines",
                line=dict(color="rgba(249,115,22,0.40)" if d_type == "M" else "rgba(16,185,129,0.38)", width=1.4),
                showlegend=False,
                hoverinfo="skip",
            )
        )
    if c1_x:
        fig.add_trace(
            go.Scatter3d(
                x=c1_x, y=c1_y, z=c1_z,
                mode="lines",
                line=dict(color=col_pos, width=3.4),
                name=(f"{d_name} — Bao Max (+)" if is_env else f"{d_name} ({combo_code})"),
                text=c1_t,
                hoverinfo="text",
            )
        )
    if c2_x:
        fig.add_trace(
            go.Scatter3d(
                x=c2_x, y=c2_y, z=c2_z,
                mode="lines",
                line=dict(color=col_neg, width=3.0),
                name=f"{d_name} — Bao Min (-)",
                text=c2_t,
                hoverinfo="text",
            )
        )
    if lbl_t and len(lbl_t) <= 60:
        fig.add_trace(
            go.Scatter3d(
                x=lbl_x, y=lbl_y, z=lbl_z,
                mode="text",
                text=lbl_t,
                textfont=dict(size=9.5, color="#FDE047" if dark_bg else "#9A3412"),
                showlegend=False,
                hoverinfo="skip",
            )
        )

    summary_rows.sort(key=lambda r: float(r.get(f"|Max| ({d_unit})", 0.0)), reverse=True)
    mode_lbl = f"ĐƯỜNG BAO ({len(uls_codes)} tổ hợp ULS)" if is_env else combo_code
    fig.update_layout(
        **_scene_layout(
            dark_bg,
            f"Biểu đồ 3D {d_name} ({d_unit}) — {mode_lbl} | Phạm vi: {scope_filter} (Max = {max_abs:.2f} {d_unit})",
            height=height,
        )
    )
    return fig, summary_rows
