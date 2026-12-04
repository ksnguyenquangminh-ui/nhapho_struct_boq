"""Đồ họa 3D tương tác cho Khung không gian FEM 3D: Sơ đồ tính, Sơ đồ truyền tải & Biểu đồ Nội lực M-Q-N-T."""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import plotly.graph_objects as go

from models.project_model import ProjectInfo, make_column_axis_id


def _scene_layout(dark_bg: bool, title: str, height: int = 500) -> Dict[str, Any]:
    bg = "#0B1120" if dark_bg else "#FFFFFF"
    grid_c = "rgba(148,163,184,0.22)" if dark_bg else "rgba(100,116,139,0.22)"
    txt_c = "#F1F5F9" if dark_bg else "#0F172A"
    return dict(
        title=dict(text=title, font=dict(size=13.5, color=txt_c), x=0.01),
        paper_bgcolor=bg,
        plot_bgcolor=bg,
        font=dict(color=txt_c),
        height=height,
        margin=dict(l=6, r=6, t=42, b=10),
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=-0.02,
            xanchor="left",
            x=0.0,
            font=dict(size=10, color=txt_c),
            bgcolor="rgba(0,0,0,0)",
        ),
        scene=dict(
            bgcolor=bg,
            aspectmode="data",
            xaxis=dict(title="X (m)", gridcolor=grid_c, showbackground=False, zerolinecolor=grid_c),
            yaxis=dict(title="Y (m)", gridcolor=grid_c, showbackground=False, zerolinecolor=grid_c),
            zaxis=dict(title="Cao độ Z (m)", gridcolor=grid_c, showbackground=False, zerolinecolor=grid_c),
            camera=dict(eye=dict(x=1.45, y=-1.65, z=0.92)),
        ),
    )


def build_preview_space_frame_geometry(info: ProjectInfo, rigid_diaphragm: bool = True) -> Dict[str, Any]:
    """Dựng nhanh lưới nút/thanh 3D từ ProjectInfo để hiển thị Sơ đồ tính 3D ngay cả trước khi bấm giải."""
    from core.analysis.space_frame_solver_3d import FrameMember3D, FrameNode3D

    info.ensure_story_layouts()
    xs = list(info.grid.x_coords_m)
    ys = list(info.grid.y_coords_m)
    x_labels = list(info.grid.x_labels)
    y_labels = list(info.grid.y_labels)
    nx, ny = len(xs), len(ys)
    _bm_pv = getattr(info, "basement", None)
    if _bm_pv is not None and bool(getattr(_bm_pv, "enabled", False)):
        neck_h = max(1.80, round(float(getattr(_bm_pv, "clear_height_m", 2.40) or 2.40), 3))
    else:
        neck_h = max(0.0, round(float(getattr(info.soil, "foundation_neck_height_m", 0.0) or 0.0), 3))
    has_neck = neck_h > 1e-4

    level_z: Dict[int, float] = {}
    if has_neck:
        level_z[-1] = -neck_h
    level_z[0] = 0.0
    z_acc = 0.0
    for idx, st_c in enumerate(info.stories):
        z_acc += float(st_c.height_m)
        level_z[idx + 1] = round(z_acc, 4)

    base_lvl = -1 if has_neck else 0
    all_lvls = sorted(level_z.keys())
    nodes: List[FrameNode3D] = []
    ng: Dict[Tuple[int, int, int], int] = {}
    nid = 1
    for lvl in all_lvls:
        rest = (True,) * 6 if lvl == base_lvl else (False,) * 6
        for iy in range(ny):
            for ix in range(nx):
                ax = make_column_axis_id(x_labels[ix], y_labels[iy])
                nodes.append(FrameNode3D(nid, float(xs[ix]), float(ys[iy]), float(level_z[lvl]), f"L{lvl}-{ax}", lvl, rest))
                ng[(lvl, ix, iy)] = nid
                nid += 1

    members: List[FrameMember3D] = []
    _has_bm_pv = bool(_bm_pv is not None and getattr(_bm_pv, "enabled", False))
    _bm_st_pv = ("Bán hầm" if str(getattr(_bm_pv, "mode", "ban_ham") or "ban_ham") == "ban_ham" else "Tầng hầm") if _has_bm_pv else "Cổ móng"
    def _col_on_pv(ax_c: str, si_c: int) -> bool:
        return bool(info.is_column_active(ax_c, story_index=si_c)) if hasattr(info, "is_column_active") else True

    if has_neck and info.stories:
        st0 = info.stories[0]
        _nk_si = -1 if _has_bm_pv else 0
        for iy in range(ny):
            for ix in range(nx):
                ax = make_column_axis_id(x_labels[ix], y_labels[iy])
                if not _col_on_pv(ax, _nk_si):
                    continue
                cb, ch = info.get_basement_column_section_mm(ax) if (_has_bm_pv and hasattr(info, "get_basement_column_section_mm")) else info.get_column_section_mm(st0, ax)
                _nk_pv_id = f"CH-{ax}" if _has_bm_pv else f"CM-{ax}"
                members.append(FrameMember3D(_nk_pv_id, ng[(-1, ix, iy)], ng[(0, ix, iy)], "column", _bm_st_pv, cb, ch, 30000.0, axis_dir="Z"))
        dk_b = int(getattr(info.soil, "tie_beam_b_mm", 200) or 200)
        dk_h = int(getattr(info.soil, "tie_beam_h_mm", 350) or 350)
        for iy in range(ny):
            for ix in range(nx - 1):
                if _col_on_pv(make_column_axis_id(x_labels[ix], y_labels[iy]), _nk_si) and _col_on_pv(make_column_axis_id(x_labels[ix + 1], y_labels[iy]), _nk_si):
                    members.append(FrameMember3D(f"DK-X-{y_labels[iy]}-{ix+1}", ng[(0, ix, iy)], ng[(0, ix + 1, iy)], "beam", "Đà kiềng", dk_b, dk_h, 30000.0, axis_dir="X"))
        for ix in range(nx):
            for iy in range(ny - 1):
                if _col_on_pv(make_column_axis_id(x_labels[ix], y_labels[iy]), _nk_si) and _col_on_pv(make_column_axis_id(x_labels[ix], y_labels[iy + 1]), _nk_si):
                    members.append(FrameMember3D(f"DK-Y-{x_labels[ix]}-{iy+1}", ng[(0, ix, iy)], ng[(0, ix, iy + 1)], "beam", "Đà kiềng", dk_b, dk_h, 30000.0, axis_dir="Y"))

    for s_idx, story in enumerate(info.stories):
        for iy in range(ny):
            for ix in range(nx):
                ax = make_column_axis_id(x_labels[ix], y_labels[iy])
                if not _col_on_pv(ax, s_idx):
                    continue
                cb, ch = info.get_column_section_mm(story, ax)
                members.append(FrameMember3D(f"C{s_idx+1}-{ax}", ng[(s_idx, ix, iy)], ng[(s_idx + 1, ix, iy)], "column", story.name, cb, ch, 30000.0, axis_dir="Z"))
        lvl = s_idx + 1
        for iy in range(ny):
            for ix in range(nx - 1):
                bm_x = info.find_grid_beam(story, "X", y_labels[iy], ix)
                if bm_x is not None and not bm_x.active:
                    continue
                bx_b = int(bm_x.b_mm) if bm_x is not None else info.preliminary.main_beam_b_mm
                bx_h = int(bm_x.h_mm) if bm_x is not None else info.preliminary.main_beam_h_mm
                members.append(FrameMember3D(f"DC{s_idx+1}-{y_labels[iy]}-{ix+1}", ng[(lvl, ix, iy)], ng[(lvl, ix + 1, iy)], "beam", story.name, bx_b, bx_h, 30000.0, axis_dir="X"))
        for ix in range(nx):
            for iy in range(ny - 1):
                bm_y = info.find_grid_beam(story, "Y", x_labels[ix], iy)
                if bm_y is not None and not bm_y.active:
                    continue
                by_b = int(bm_y.b_mm) if bm_y is not None else info.preliminary.sec_beam_b_mm
                by_h = int(bm_y.h_mm) if bm_y is not None else info.preliminary.sec_beam_h_mm
                members.append(FrameMember3D(f"DD{s_idx+1}-{x_labels[ix]}-{iy+1}", ng[(lvl, ix, iy)], ng[(lvl, ix, iy + 1)], "beam", story.name, by_b, by_h, 30000.0, axis_dir="Y"))

    _used_pv_nids = {m.node_i for m in members} | {m.node_j for m in members}
    nodes = [n for n in nodes if n.id in _used_pv_nids]

    return {
        "nodes": nodes,
        "members": members,
        "diaphragm_levels": [lv for lv in all_lvls if lv >= 1] if rigid_diaphragm else [],
        "level_z": level_z,
        "rigid_diaphragm": bool(rigid_diaphragm),
    }


def _classify_member_group(m: Any) -> str:
    mid = str(m.id)
    if m.member_type == "column":
        return "neck" if (mid.startswith("CM-") or mid.startswith("CH-") or m.story_name in ("Cổ móng", "Tầng hầm", "Bán hầm")) else "col"
    if mid.startswith("DK") or "Đà kiềng" in str(m.story_name):
        return "tie"
    return "beam_x" if str(getattr(m, "axis_dir", "X")).upper() == "X" else "beam_y"


def plot_space_frame_geometry_3d(
    info: ProjectInfo,
    sf_model: Dict[str, Any],
    dark_bg: bool = True,
    show_diaphragm: bool = True,
    height: int = 480,
) -> go.Figure:
    """Vẽ Mô hình Sơ đồ tính FEM Khung không gian 3D (nút, ngàm đáy, thanh phân loại tiết diện & sàn cứng Diaphragm)."""
    nodes = sf_model.get("nodes") or []
    members = sf_model.get("members") or []
    diaph_lvls = sf_model.get("diaphragm_levels") or []
    node_map = {n.id: n for n in nodes}

    fig = go.Figure()

    _ch_bm_m = next((m for m in members if str(m.id).startswith("CH-") or str(m.story_name) in ("Tầng hầm", "Bán hầm")), None)
    _nk_leg_3d = f"Cột {_ch_bm_m.story_name} (CH)" if _ch_bm_m is not None else "Cổ móng (CM)"
    _dk_leg_3d = "Dầm nắp hầm / Đà kiềng cốt ±0.00 (DK)" if _ch_bm_m is not None else "Đà kiềng cốt ±0.00 (DK)"
    groups: Dict[str, Tuple[str, str, float]] = {
        "col": ("Cột khung BTCT", "#38BDF8" if dark_bg else "#0284C7", 4.2),
        "neck": (_nk_leg_3d, "#C084FC" if dark_bg else "#7E22CE", 4.6),
        "beam_x": ("Dầm chính phương X (DC)", "#F59E0B" if dark_bg else "#D97706", 3.4),
        "beam_y": ("Dầm dọc phương Y (DD)", "#10B981" if dark_bg else "#059669", 3.0),
        "tie": (_dk_leg_3d, "#FB7185" if dark_bg else "#E11D48", 3.2),
    }

    for gkey, (gname, gcol, gwid) in groups.items():
        gx, gy, gz, gtxt = [], [], [], []
        for m in members:
            if _classify_member_group(m) != gkey:
                continue
            ni = node_map.get(m.node_i)
            nj = node_map.get(m.node_j)
            if ni is None or nj is None:
                continue
            L_m = math.sqrt((nj.x_m - ni.x_m) ** 2 + (nj.y_m - ni.y_m) ** 2 + (nj.z_m - ni.z_m) ** 2)
            tip = f"{m.id} ({m.story_name}) | {m.b_mm}×{m.h_mm}mm | L={L_m:.2f}m"
            gx.extend([ni.x_m, nj.x_m, None])
            gy.extend([ni.y_m, nj.y_m, None])
            gz.extend([ni.z_m, nj.z_m, None])
            gtxt.extend([tip, tip, ""])
        if gx:
            fig.add_trace(
                go.Scatter3d(
                    x=gx, y=gy, z=gz,
                    mode="lines",
                    line=dict(color=gcol, width=gwid),
                    name=gname,
                    text=gtxt,
                    hoverinfo="text",
                )
            )

    # Nút ngàm đáy móng & Nút khung tự do
    sup_x, sup_y, sup_z, sup_t = [], [], [], []
    free_x, free_y, free_z, free_t = [], [], [], []
    for n in nodes:
        if any(n.restraints):
            sup_x.append(n.x_m)
            sup_y.append(n.y_m)
            sup_z.append(n.z_m)
            sup_t.append(f"Ngàm {n.label} ({n.x_m:.2f}, {n.y_m:.2f}, {n.z_m:.2f}m) — 6 DOF cố định")
        else:
            free_x.append(n.x_m)
            free_y.append(n.y_m)
            free_z.append(n.z_m)
            free_t.append(f"Nút {n.label} ({n.x_m:.2f}, {n.y_m:.2f}, {n.z_m:.2f}m) — 6 DOF tự do")

    if sup_x:
        fig.add_trace(
            go.Scatter3d(
                x=sup_x, y=sup_y, z=sup_z,
                mode="markers",
                marker=dict(size=6.5, symbol="diamond", color="#EF4444", line=dict(color="#FFFFFF", width=1.0)),
                name=f"Gối ngàm đáy ({len(sup_x)} nút)",
                text=sup_t,
                hoverinfo="text",
            )
        )
    if free_x:
        fig.add_trace(
            go.Scatter3d(
                x=free_x, y=free_y, z=free_z,
                mode="markers",
                marker=dict(size=2.8, color="#E2E8F0" if dark_bg else "#334155"),
                name=f"Nút khung ({len(free_x)})",
                text=free_t,
                hoverinfo="text",
            )
        )

    # Tâm & đường liên kết Sàn cứng (Rigid Diaphragm)
    if show_diaphragm and diaph_lvls:
        dx_l, dy_l, dz_l = [], [], []
        mx_p, my_p, mz_p, mt_p = [], [], [], []
        for lv in diaph_lvls:
            lvl_ns = [n for n in nodes if n.level_idx == lv]
            if len(lvl_ns) < 2:
                continue
            cx = sum(n.x_m for n in lvl_ns) / len(lvl_ns)
            cy = sum(n.y_m for n in lvl_ns) / len(lvl_ns)
            cz = lvl_ns[0].z_m
            mx_p.append(cx)
            my_p.append(cy)
            mz_p.append(cz)
            mt_p.append(f"Tâm Sàn cứng Diaphragm Tầng {lv} (z={cz:+.2f}m)")
            for n in lvl_ns:
                dx_l.extend([cx, n.x_m, None])
                dy_l.extend([cy, n.y_m, None])
                dz_l.extend([cz, n.z_m, None])
        if dx_l:
            fig.add_trace(
                go.Scatter3d(
                    x=dx_l, y=dy_l, z=dz_l,
                    mode="lines",
                    line=dict(color="rgba(168,85,247,0.38)", width=1.4, dash="dot"),
                    name="Liên kết Sàn cứng (Rigid Diaphragm)",
                    hoverinfo="skip",
                )
            )
            fig.add_trace(
                go.Scatter3d(
                    x=mx_p, y=my_p, z=mz_p,
                    mode="markers",
                    marker=dict(size=5.0, symbol="cross", color="#A855F7"),
                    name="Tâm Master Diaphragm",
                    text=mt_p,
                    hoverinfo="text",
                )
            )

    diaph_tag = "Sàn cứng Diaphragm: BẬT" if (show_diaphragm and diaph_lvls) else "Sàn cứng Diaphragm: TẮT"
    fig.update_layout(
        **_scene_layout(
            dark_bg,
            f"1. Sơ đồ tính FEM Khung không gian 3D ({len(nodes)} nút • {len(members)} thanh • {6*len(nodes):,} DOF | {diaph_tag})",
            height=height,
        )
    )
    return fig


def plot_space_frame_load_3d(
    info: ProjectInfo,
    sf_model: Dict[str, Any],
    load_case: str = "TT",
    dark_bg: bool = True,
    height: int = 480,
) -> go.Figure:
    """
    Vẽ Mô hình Sơ đồ Truyền tải 3D theo từng trường hợp tải (TT, HT, ULS-1, Gió ±X/±Y, SLS-1...):
    - Khung dây 3D nền mảnh.
    - Tải phân bố đều q (kN/m) vẽ dạng dải đứng màu cam/vàng trực tiếp phía trên từng thanh dầm X & dầm Y.
    - Tải tập trung trên thanh (dầm phụ DP / cột cấy) vẽ mũi tên đứng màu đỏ.
    - Tải gió ngang (Fx, Fy) vẽ mũi tên ngang màu xanh cyan tại các nút biên đón gió.
    """
    nodes = sf_model.get("nodes") or []
    members = sf_model.get("members") or []
    node_map = {n.id: n for n in nodes}
    blc = (sf_model.get("basic_load_cases") or {}).get(load_case) or {}
    case_lbl = str(blc.get("label", load_case))
    udls: Dict[str, float] = blc.get("udls") or {}
    points: Dict[str, List[Tuple[float, float]]] = blc.get("points") or {}
    nodal: Dict[int, Tuple[float, float, float, float, float, float]] = blc.get("nodal") or {}
    active_panels: List[Dict[str, Any]] = blc.get("active_panels") or []

    fig = go.Figure()

    # 1. Khung dây kết cấu nền mảnh
    fx, fy, fz = [], [], []
    for m in members:
        ni, nj = node_map.get(m.node_i), node_map.get(m.node_j)
        if ni is None or nj is None:
            continue
        fx.extend([ni.x_m, nj.x_m, None])
        fy.extend([ni.y_m, nj.y_m, None])
        fz.extend([ni.z_m, nj.z_m, None])
    fig.add_trace(
        go.Scatter3d(
            x=fx, y=fy, z=fz,
            mode="lines",
            line=dict(color="rgba(148,163,184,0.48)" if dark_bg else "rgba(71,85,105,0.42)", width=2.2),
            name="Khung dây kết cấu 3D",
            hoverinfo="skip",
        )
    )

    # 1b. Vẽ trực quan các Ô SÀN đang chất Hoạt tải (Mesh3d bán trong suốt + viền + nhãn cường độ kN/m²)
    if active_panels:
        mx: List[float] = []
        my: List[float] = []
        mz: List[float] = []
        mi: List[int] = []
        mj: List[int] = []
        mk: List[int] = []
        bx: List[Optional[float]] = []
        by: List[Optional[float]] = []
        bz: List[Optional[float]] = []
        bt: List[str] = []
        plx: List[float] = []
        ply: List[float] = []
        plz: List[float] = []
        plt: List[str] = []

        for ap in active_panels:
            x0, y0, x1, y1 = float(ap["x0"]), float(ap["y0"]), float(ap["x1"]), float(ap["y1"])
            zv = float(ap["z_m"]) + 0.02
            q_m2 = float(ap.get("q_kN_m2", 0.0) or 0.0)
            tot_kN = float(ap.get("total_kN", 0.0) or 0.0)
            st_nm = str(ap.get("story_name", ""))
            sub_t = str(ap.get("sub_type", "Ô sàn"))
            b_idx0 = len(mx)
            mx.extend([x0, x1, x1, x0])
            my.extend([y0, y0, y1, y1])
            mz.extend([zv, zv, zv, zv])
            mi.extend([b_idx0, b_idx0])
            mj.extend([b_idx0 + 1, b_idx0 + 2])
            mk.extend([b_idx0 + 2, b_idx0 + 3])

            tip_p = f"{sub_t} ({st_nm} • Ô {ap.get('bay_key','')}): p_ht = {q_m2:.2f} kN/m² (Tổng {tot_kN:.1f} kN)"
            bx.extend([x0, x1, x1, x0, x0, None])
            by.extend([y0, y0, y1, y1, y0, None])
            bz.extend([zv, zv, zv, zv, zv, None])
            bt.extend([tip_p, tip_p, tip_p, tip_p, tip_p, ""])

            plx.append(0.5 * (x0 + x1))
            ply.append(0.5 * (y0 + y1))
            plz.append(zv + 0.04)
            plt.append(f"{q_m2:.2f}")

        fig.add_trace(
            go.Mesh3d(
                x=mx, y=my, z=mz,
                i=mi, j=mj, k=mk,
                color="#22C55E" if dark_bg else "#10B981",
                opacity=0.34,
                name=f"Ô sàn đang chất Hoạt tải ({len(active_panels)} ô • kN/m²)",
                hoverinfo="skip",
                showlegend=True,
            )
        )
        fig.add_trace(
            go.Scatter3d(
                x=bx, y=by, z=bz,
                mode="lines",
                line=dict(color="#4ADE80" if dark_bg else "#047857", width=2.2),
                showlegend=False,
                text=bt,
                hoverinfo="text",
            )
        )
        if len(plt) <= 45:
            fig.add_trace(
                go.Scatter3d(
                    x=plx, y=ply, z=plz,
                    mode="text",
                    text=plt,
                    textfont=dict(size=9.5, color="#86EFAC" if dark_bg else "#065F46"),
                    showlegend=False,
                    hoverinfo="skip",
                )
            )

    # Quy đổi tỷ lệ chiều cao vẽ tải theo chiều cao tầng trung bình
    h_story_avg = (info.total_height_m / max(1, info.num_stories)) if info.num_stories else 3.4
    max_w = max((abs(v) for v in udls.values()), default=0.0)
    udl_scale = (0.34 * h_story_avg) / max(max_w, 1.0)

    # 2. Tải phân bố đều UDL trên dầm X & dầm Y
    ux, uy, uz, utxt = [], [], [], []
    lbl_x, lbl_y, lbl_z, lbl_t = [], [], [], []
    for m in members:
        if m.member_type != "beam":
            continue
        w = float(udls.get(m.id, 0.0) or 0.0)
        if abs(w) <= 1e-4:
            continue
        ni, nj = node_map.get(m.node_i), node_map.get(m.node_j)
        if ni is None or nj is None:
            continue
        dz = abs(w) * udl_scale
        tip = f"{m.id} ({m.story_name}): q = {w:.2f} kN/m"
        # Đường đỉnh biểu đồ tải + 5 vạch đứng chỉ hướng tải xuống dầm
        ux.extend([ni.x_m, nj.x_m, None])
        uy.extend([ni.y_m, nj.y_m, None])
        uz.extend([ni.z_m + dz, nj.z_m + dz, None])
        utxt.extend([tip, tip, ""])
        for frac in (0.0, 0.25, 0.50, 0.75, 1.0):
            px = ni.x_m + frac * (nj.x_m - ni.x_m)
            py = ni.y_m + frac * (nj.y_m - ni.y_m)
            pz = ni.z_m + frac * (nj.z_m - ni.z_m)
            ux.extend([px, px, None])
            uy.extend([py, py, None])
            uz.extend([pz + dz, pz, None])
            utxt.extend([tip, tip, ""])
        lbl_x.append(0.5 * (ni.x_m + nj.x_m))
        lbl_y.append(0.5 * (ni.y_m + nj.y_m))
        lbl_z.append(0.5 * (ni.z_m + nj.z_m) + dz + 0.06)
        lbl_t.append(f"{w:.1f}")

    if ux:
        fig.add_trace(
            go.Scatter3d(
                x=ux, y=uy, z=uz,
                mode="lines",
                line=dict(color="#F59E0B", width=2.6),
                name=f"Tải phân bố đều trên dầm (max {max_w:.1f} kN/m)",
                text=utxt,
                hoverinfo="text",
            )
        )
        # Chỉ hiện chữ gọn nếu số nhãn <= 45 để không rối
        if len(lbl_t) <= 45:
            fig.add_trace(
                go.Scatter3d(
                    x=lbl_x, y=lbl_y, z=lbl_z,
                    mode="text",
                    text=lbl_t,
                    textfont=dict(size=9, color="#FDE047" if dark_bg else "#B45309"),
                    showlegend=False,
                    hoverinfo="skip",
                )
            )

    # 3. Tải tập trung trên thanh dầm (dầm phụ DP / cột cấy)
    max_pt = max((abs(p) for pts in points.values() for _, p in pts), default=0.0)
    pt_scale = (0.48 * h_story_avg) / max(max_pt, 1.0)
    px_l, py_l, pz_l, pt_t = [], [], [], []
    px_m, py_m, pz_m, ptm_t = [], [], [], []
    for m in members:
        pts = points.get(m.id) or []
        if not pts:
            continue
        ni, nj = node_map.get(m.node_i), node_map.get(m.node_j)
        if ni is None or nj is None:
            continue
        L_m = max(1e-6, math.sqrt((nj.x_m - ni.x_m) ** 2 + (nj.y_m - ni.y_m) ** 2 + (nj.z_m - ni.z_m) ** 2))
        for a_m, p_val in pts:
            if abs(p_val) <= 1e-4:
                continue
            frac = max(0.0, min(1.0, float(a_m) / L_m))
            x0 = ni.x_m + frac * (nj.x_m - ni.x_m)
            y0 = ni.y_m + frac * (nj.y_m - ni.y_m)
            z0 = ni.z_m + frac * (nj.z_m - ni.z_m)
            dz = max(0.35, abs(p_val) * pt_scale)
            tip = f"Tải tập trung trên {m.id}: P = {p_val:.1f} kN (a={a_m:.2f}m)"
            px_l.extend([x0, x0, None])
            py_l.extend([y0, y0, None])
            pz_l.extend([z0 + dz, z0, None])
            pt_t.extend([tip, tip, ""])
            px_m.append(x0)
            py_m.append(y0)
            pz_m.append(z0 + dz)
            ptm_t.append(f"P={p_val:.1f}kN")

    if px_l:
        fig.add_trace(
            go.Scatter3d(
                x=px_l, y=py_l, z=pz_l,
                mode="lines",
                line=dict(color="#EF4444", width=4.0),
                name=f"Tải tập trung DP/Cột cấy (max {max_pt:.1f} kN)",
                text=pt_t,
                hoverinfo="text",
            )
        )
        fig.add_trace(
            go.Scatter3d(
                x=px_m, y=py_m, z=pz_m,
                mode="markers+text",
                marker=dict(size=4.5, color="#EF4444"),
                text=ptm_t,
                textfont=dict(size=8.5, color="#FCA5A5" if dark_bg else "#B91C1C"),
                showlegend=False,
                hoverinfo="skip",
            )
        )

    # 4. Lực gió ngang tại các nút đón gió (Fx, Fy)
    max_w_nod = max((max(abs(v[0]), abs(v[1])) for v in nodal.values()), default=0.0)
    if max_w_nod > 1e-4:
        span_ref = max(info.grid.total_width_m, info.grid.total_length_m, 4.0)
        w_scale = (0.28 * span_ref) / max_w_nod
        wx_l, wy_l, wz_l, wt_l = [], [], [], []
        wx_t, wy_t, wz_t, wtxt_t = [], [], [], []
        for nid, vec in nodal.items():
            fx_n, fy_n = float(vec[0]), float(vec[1])
            if abs(fx_n) <= 1e-4 and abs(fy_n) <= 1e-4:
                continue
            nd = node_map.get(nid)
            if nd is None:
                continue
            dx = fx_n * w_scale
            dy = fy_n * w_scale
            mag = math.hypot(fx_n, fy_n)
            tip = f"Gió tại {nd.label}: Fx={fx_n:+.2f} kN, Fy={fy_n:+.2f} kN"
            # Vẽ mũi tên hướng vào nút (từ nd - d -> nd)
            wx_l.extend([nd.x_m - dx, nd.x_m, None])
            wy_l.extend([nd.y_m - dy, nd.y_m, None])
            wz_l.extend([nd.z_m, nd.z_m, None])
            wt_l.extend([tip, tip, ""])
            wx_t.append(nd.x_m - dx)
            wy_t.append(nd.y_m - dy)
            wz_t.append(nd.z_m)
            wtxt_t.append(f"{mag:.1f}kN")
        if wx_l:
            fig.add_trace(
                go.Scatter3d(
                    x=wx_l, y=wy_l, z=wz_l,
                    mode="lines",
                    line=dict(color="#06B6D4", width=4.5),
                    name=f"Lực gió nút tầng (max {max_w_nod:.1f} kN)",
                    text=wt_l,
                    hoverinfo="text",
                )
            )
            fig.add_trace(
                go.Scatter3d(
                    x=wx_t, y=wy_t, z=wz_t,
                    mode="markers+text",
                    marker=dict(size=4.5, color="#06B6D4"),
                    text=wtxt_t,
                    textfont=dict(size=8.5, color="#67E8F9" if dark_bg else "#0E7490"),
                    showlegend=False,
                    hoverinfo="skip",
                )
            )

    # 5. Tải nút đứng bổ sung (tự trọng cột + tải truyền trực tiếp nút) nếu có
    nod_z_vals = [abs(float(v[2])) for v in nodal.values() if float(v[2]) < -0.5]
    if nod_z_vals and max_w_nod <= 1e-4:
        nz_x, nz_y, nz_z, nz_t = [], [], [], []
        for nid, vec in nodal.items():
            fz_n = float(vec[2])
            if fz_n >= -0.5:
                continue
            nd = node_map.get(nid)
            if nd is None:
                continue
            nz_x.append(nd.x_m)
            nz_y.append(nd.y_m)
            nz_z.append(nd.z_m)
            nz_t.append(f"Tải nút đứng tại {nd.label}: Fz = {abs(fz_n):.1f} kN")
        if nz_x:
            fig.add_trace(
                go.Scatter3d(
                    x=nz_x, y=nz_y, z=nz_z,
                    mode="markers",
                    marker=dict(size=4.2, color="#A855F7"),
                    name=f"Tải nút đứng bảo toàn Tab 2 ({len(nz_x)} nút)",
                    text=nz_t,
                    hoverinfo="text",
                )
            )

    fig.update_layout(
        **_scene_layout(
            dark_bg,
            f"2. Sơ đồ Truyền tải 3D — {case_lbl}",
            height=height,
        )
    )
    return fig


def _filter_members_3d(
    info: ProjectInfo,
    members: List[Any],
    node_map: Dict[int, Any],
    scope_filter: str,
) -> List[Any]:
    """Lọc danh sách thanh 3D theo chế độ xem (Toàn nhà / Từng tầng / Từng trục X hoặc Y)."""
    if not scope_filter or scope_filter == "Toàn nhà 3D":
        return members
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

    filt_members = _filter_members_3d(info, members, node_map, scope_filter)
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

    members = _filter_members_3d(info, members_all, node_map, scope_filter)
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
                        "Loại": "Dầm" if m.member_type == "beam" else "Cột",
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
                    "Loại": "Dầm" if m.member_type == "beam" else "Cột",
                    "Tầng": m.story_name,
                    "Tiết diện": f"{m.b_mm}×{m.h_mm}",
                    f"Đầu i ({d_unit})": round(vals[0], 2),
                    f"Giữa ({d_unit})": round(vals[len(vals) // 2], 2),
                    f"Đầu j ({d_unit})": round(vals[-1], 2),
                    f"|Max| ({d_unit})": round(m_peak, 2),
                }
            )

    fig = go.Figure()

    # 1. Khung dây kết cấu mảnh
    fx, fy, fz = [], [], []
    for m in members:
        ni, nj = node_map.get(m.node_i), node_map.get(m.node_j)
        if ni is None or nj is None:
            continue
        fx.extend([ni.x_m, nj.x_m, None])
        fy.extend([ni.y_m, nj.y_m, None])
        fz.extend([ni.z_m, nj.z_m, None])
    fig.add_trace(
        go.Scatter3d(
            x=fx, y=fy, z=fz,
            mode="lines",
            line=dict(color="rgba(148,163,184,0.55)" if dark_bg else "rgba(71,85,105,0.48)", width=2.4),
            name="Trục phần tử khung 3D",
            hoverinfo="skip",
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
