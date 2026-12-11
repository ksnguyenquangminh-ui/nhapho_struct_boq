"""Đồ họa 3D tương tác cho Khung không gian FEM 3D: Sơ đồ tính, Sơ đồ truyền tải & Biểu đồ Nội lực M-Q-N-T."""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import plotly.graph_objects as go

from models.project_model import ProjectInfo, make_beam_full_id, make_column_axis_id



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

    # Đợt 104B: Bổ sung Dầm phụ (DP), Dầm console (DCX), Dầm môi (DM), nút Sub-mesh & Rigid Offset vào Preview 3D
    from core.analysis.space_frame_secondary_3d import _align_sec_line_to_grid, apply_orthogonal_rigid_offsets_3d

    node_by_id = {n.id: n for n in nodes}
    member_story_idx: Dict[str, int] = {}
    beam_meta_map: Dict[str, Dict[str, Any]] = {}
    for m_p in members:
        if m_p.member_type == "column" and m_p.story_name in ("Cổ móng", "Tầng hầm", "Bán hầm"):
            member_story_idx[m_p.id] = -1 if _has_bm_pv else 0
        else:
            st_i = next((i for i, st_c in enumerate(info.stories) if st_c.name == m_p.story_name), 0)
            member_story_idx[m_p.id] = st_i

    if bool(getattr(info, "use_eccentric_fem_coords", False)):
        apply_orthogonal_rigid_offsets_3d(
            info=info,
            members=members,
            node_by_id=node_by_id,
            member_story_idx=member_story_idx,
            has_basement=_has_bm_pv,
        )

    next_nid = max((n.id for n in nodes), default=0) + 1
    grid_splits: Dict[str, List[Tuple[float, int]]] = {}
    existing_mids = {m.id for m in members}

    def _find_or_add_pv_node(lvl_k: int, px: float, py: float, pz: float, tag: str) -> int:
        nonlocal next_nid
        for nd in nodes:
            if nd.level_idx == lvl_k and math.hypot(nd.x_m - px, nd.y_m - py) <= 0.16:
                return nd.id
        nd_new = FrameNode3D(next_nid, round(px, 4), round(py, 4), round(pz, 4), tag, lvl_k, (False,) * 6)
        nodes.append(nd_new)
        node_by_id[next_nid] = nd_new
        next_nid += 1
        return nd_new.id

    for s_idx, story in enumerate(info.stories):
        lvl = s_idx + 1
        z_lvl = float(level_z[lvl])
        lvl_grid_beams = [
            m for m in members
            if m.member_type == "beam" and m.story_name == story.name and node_by_id[m.node_i].level_idx == lvl
        ]
        sec_bms = [b for b in (getattr(story, "beams", None) or []) if getattr(b, "active", True) and getattr(b, "is_secondary", False)]
        for k_s, bm in enumerate(sec_bms, start=1):
            ax1, ay1, ax2, ay2 = _align_sec_line_to_grid(float(bm.x1_m), float(bm.y1_m), float(bm.x2_m), float(bm.y2_m), xs, ys)
            seg_l = math.hypot(ax2 - ax1, ay2 - ay1)
            if seg_l < 0.15:
                continue
            end_nids: List[int] = []
            for end_i, (px, py) in enumerate(((ax1, ay1), (ax2, ay2)), start=1):
                hit_host = None
                hit_a = 0.0
                for gm in lvl_grid_beams:
                    gni, gnj = node_by_id[gm.node_i], node_by_id[gm.node_j]
                    dx, dy = gnj.x_m - gni.x_m, gnj.y_m - gni.y_m
                    l2 = dx * dx + dy * dy
                    if l2 < 1e-6:
                        continue
                    t_p = ((px - gni.x_m) * dx + (py - gni.y_m) * dy) / l2
                    if 0.04 < t_p < 0.96:
                        cx, cy = gni.x_m + t_p * dx, gni.y_m + t_p * dy
                        if math.hypot(px - cx, py - cy) <= 0.22:
                            hit_host = gm.id
                            hit_a = math.sqrt(l2) * t_p
                            px, py = cx, cy
                            break
                tag_n = f"SUB-L{lvl}-{k_s}_{end_i}" if hit_host else f"SEC-L{lvl}-{k_s}_{end_i}"
                nid_e = _find_or_add_pv_node(lvl, px, py, z_lvl, tag_n)
                if hit_host:
                    grid_splits.setdefault(hit_host, []).append((hit_a, nid_e))
                end_nids.append(nid_e)
            if end_nids[0] == end_nids[1]:
                continue
            sec_mid = make_beam_full_id(bm.label, s_idx)
            if sec_mid in existing_mids:
                sec_mid = f"{sec_mid}_PV{k_s}"
            existing_mids.add(sec_mid)
            raw_rel = str(getattr(bm, "end_release", "semi_fixed") or "semi_fixed")
            d_u = "X" if abs(ax2 - ax1) >= abs(ay2 - ay1) else "Y"
            members.append(
                FrameMember3D(
                    id=sec_mid,
                    node_i=end_nids[0],
                    node_j=end_nids[1],
                    member_type="beam",
                    story_name=story.name,
                    b_mm=int(bm.b_mm),
                    h_mm=int(bm.h_mm),
                    E_MPa=30000.0,
                    axis_dir=d_u,
                    end_release=("cantilever" if str(bm.beam_type) == "Dầm console" else raw_rel),
                )
            )
            beam_meta_map[sec_mid] = {"real_beam_type": str(bm.beam_type), "is_sec_3d": True, "end_release": raw_rel}

    if grid_splits:
        new_mems: List[FrameMember3D] = []
        for m in members:
            if m.id not in grid_splits:
                new_mems.append(m)
                continue
            pts_sp = sorted(grid_splits[m.id], key=lambda item: item[0])
            clean_sp: List[Tuple[float, int]] = []
            for a_v, sp_nid in pts_sp:
                if clean_sp and abs(a_v - clean_sp[-1][0]) < 0.08:
                    continue
                clean_sp.append((a_v, sp_nid))
            chain = [m.node_i] + [sp_n for _, sp_n in clean_sp] + [m.node_j]
            for seg_i in range(len(chain) - 1):
                new_mems.append(
                    FrameMember3D(
                        id=f"{m.id}__s{seg_i}",
                        node_i=chain[seg_i],
                        node_j=chain[seg_i + 1],
                        member_type=m.member_type,
                        story_name=m.story_name,
                        b_mm=m.b_mm,
                        h_mm=m.h_mm,
                        E_MPa=m.E_MPa,
                        axis_dir=m.axis_dir,
                        end_release=m.end_release,
                        ecc_i_m=m.ecc_i_m,
                        ecc_j_m=m.ecc_j_m,
                        parent_member_id=m.id,
                    )
                )
        members = new_mems

    _used_pv_nids = {m.node_i for m in members} | {m.node_j for m in members}
    nodes = [n for n in nodes if n.id in _used_pv_nids]

    return {
        "nodes": nodes,
        "members": members,
        "beam_meta_map": beam_meta_map,
        "diaphragm_levels": [lv for lv in all_lvls if lv >= 1] if rigid_diaphragm else [],
        "level_z": level_z,
        "rigid_diaphragm": bool(rigid_diaphragm),
    }


def _build_story_beam_type_lookup(info: ProjectInfo) -> Dict[str, str]:
    out: Dict[str, str] = {}
    for s_idx, st_c in enumerate(getattr(info, "stories", None) or []):
        for bm in getattr(st_c, "beams", None) or []:
            if getattr(bm, "active", True):
                out[make_beam_full_id(bm.label, s_idx)] = str(getattr(bm, "beam_type", "") or "")
    return out


def _classify_member_group(
    m: Any,
    meta_map: Optional[Dict[str, Any]] = None,
    node_deg: Optional[Dict[int, int]] = None,
    story_beam_types: Optional[Dict[str, str]] = None,
) -> str:
    mid = str(m.id)
    mid_u = mid.upper()
    if m.member_type == "column":
        return "neck" if (mid_u.startswith("CM-") or mid_u.startswith("CH-") or m.story_name in ("Cổ móng", "Tầng hầm", "Bán hầm")) else "col"
    if mid_u.startswith("DK") or "Đà kiềng" in str(m.story_name):
        return "tie"
    meta = (meta_map or {}).get(mid) or {}
    base_mid = mid.split("_3D")[0].split("_PV")[0]
    real_bt = str(meta.get("real_beam_type") or (story_beam_types or {}).get(mid) or (story_beam_types or {}).get(base_mid) or "").lower()
    rel = str(getattr(m, "end_release", "fixed_fixed") or "fixed_fixed").lower()
    is_console_deg = bool(node_deg and (node_deg.get(m.node_i, 2) <= 1 or node_deg.get(m.node_j, 2) <= 1))
    if "console" in real_bt or rel == "cantilever" or mid_u.startswith("DCX") or is_console_deg:
        return "beam_console"
    if "môi" in real_bt or "moi" in real_bt or mid_u.startswith("DM"):
        return "beam_edge"
    if bool(meta.get("is_sec_3d")) or "phụ" in real_bt or mid_u.startswith("DP") or (not mid_u.startswith("DC") and not mid_u.startswith("DD") and not mid_u.startswith("DCN")):
        return "beam_sec"
    return "beam_x" if str(getattr(m, "axis_dir", "X")).upper() == "X" else "beam_y"


def _detect_submesh_node_ids(nodes: List[Any], members: List[Any]) -> set:
    """Nhận diện các nút chia Sub-mesh nội bộ trên dầm khung đỡ và nút phụ tạo từ Đợt 103."""
    sub_ids = set()
    parent_touch: Dict[Tuple[str, int], int] = {}
    for m in members:
        pid = str(getattr(m, "parent_member_id", "") or "")
        if pid:
            parent_touch[(pid, m.node_i)] = parent_touch.get((pid, m.node_i), 0) + 1
            parent_touch[(pid, m.node_j)] = parent_touch.get((pid, m.node_j), 0) + 1
    for (_pid, nid), cnt in parent_touch.items():
        if cnt >= 2:
            sub_ids.add(nid)
    for n in nodes:
        lbl_u = str(getattr(n, "label", "") or "").upper()
        if lbl_u.startswith(("SUB-", "SP-", "SPLIT-")):
            sub_ids.add(n.id)
    return sub_ids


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

    meta_map = sf_model.get("beam_meta_map") or {}
    story_bt_map = _build_story_beam_type_lookup(info)
    node_deg: Dict[int, int] = {}
    for m in members:
        node_deg[m.node_i] = node_deg.get(m.node_i, 0) + 1
        node_deg[m.node_j] = node_deg.get(m.node_j, 0) + 1
    submesh_nids = _detect_submesh_node_ids(nodes, members)

    _ch_bm_m = next((m for m in members if str(m.id).startswith("CH-") or str(m.story_name) in ("Tầng hầm", "Bán hầm")), None)
    _nk_leg_3d = f"Cột {_ch_bm_m.story_name} (CH)" if _ch_bm_m is not None else "Cổ móng (CM)"
    _dk_leg_3d = "Dầm nắp hầm / Đà kiềng cốt ±0.00 (DK)" if _ch_bm_m is not None else "Đà kiềng cốt ±0.00 (DK)"
    groups: Dict[str, Tuple[str, str, float]] = {
        "col": ("Cột khung BTCT", "#38BDF8" if dark_bg else "#0284C7", 4.2),
        "neck": (_nk_leg_3d, "#C084FC" if dark_bg else "#7E22CE", 4.6),
        "beam_x": ("Dầm chính phương X (DC)", "#F59E0B" if dark_bg else "#D97706", 3.4),
        "beam_y": ("Dầm dọc phương Y (DD)", "#10B981" if dark_bg else "#059669", 3.0),
        "beam_sec": ("Dầm phụ (DP)", "#2DD4BF" if dark_bg else "#0D9488", 3.4),
        "beam_console": ("Dầm console (DCX)", "#FB923C" if dark_bg else "#EA580C", 3.9),
        "beam_edge": ("Dầm môi (DM)", "#E879F9" if dark_bg else "#C026D3", 3.4),
        "tie": (_dk_leg_3d, "#FB7185" if dark_bg else "#E11D48", 3.2),
    }

    rel_lbl_map = {
        "fixed_fixed": "Ngàm cứng",
        "pin_pin": "Khớp 2 đầu (M=0)",
        "semi_fixed": "Bán ngàm",
        "cantilever": "Console (ngàm 1 đầu)",
    }

    rel_x, rel_y, rel_z, rel_t = [], [], [], []
    off_x, off_y, off_z, off_t = [], [], [], []
    ecc_line_x, ecc_line_y, ecc_line_z = [], [], []

    for gkey, (gname, gcol, gwid) in groups.items():
        gx, gy, gz, gtxt = [], [], [], []
        for m in members:
            if _classify_member_group(m, meta_map=meta_map, node_deg=node_deg, story_beam_types=story_bt_map) != gkey:
                continue
            ni = node_map.get(m.node_i)
            nj = node_map.get(m.node_j)
            if ni is None or nj is None:
                continue
            L_m = math.sqrt((nj.x_m - ni.x_m) ** 2 + (nj.y_m - ni.y_m) ** 2 + (nj.z_m - ni.z_m) ** 2)
            rel_k = str(getattr(m, "end_release", "fixed_fixed") or "fixed_fixed").lower()
            pid = str(getattr(m, "parent_member_id", "") or "")
            ei = getattr(m, "ecc_i_m", (0.0, 0.0, 0.0)) or (0.0, 0.0, 0.0)
            ej = getattr(m, "ecc_j_m", (0.0, 0.0, 0.0)) or (0.0, 0.0, 0.0)
            has_ecc = any(abs(float(v)) > 1e-4 for v in (*ei, *ej))
            extra_bits = []
            if m.member_type == "beam" and rel_k != "fixed_fixed":
                extra_bits.append(f"Liên kết: {rel_lbl_map.get(rel_k, rel_k)}")
            if pid:
                extra_bits.append(f"Sub-mesh của {pid}")
            if has_ecc:
                extra_bits.append(f"Rigid Offset e=({round(float(ei[0])*1000)}, {round(float(ei[1])*1000)})mm")
            tail = (" | " + " • ".join(extra_bits)) if extra_bits else ""
            tip = f"{m.id} ({m.story_name}) | {m.b_mm}×{m.h_mm}mm | L={L_m:.2f}m{tail}"
            gx.extend([ni.x_m, nj.x_m, None])
            gy.extend([ni.y_m, nj.y_m, None])
            gz.extend([ni.z_m, nj.z_m, None])
            gtxt.extend([tip, tip, ""])

            if m.member_type == "beam" and rel_k in ("pin_pin", "semi_fixed") and L_m > 0.15:
                frac = min(0.12, 0.22 / L_m)
                for tf in (frac, 1.0 - frac):
                    rel_x.append(ni.x_m + tf * (nj.x_m - ni.x_m))
                    rel_y.append(ni.y_m + tf * (nj.y_m - ni.y_m))
                    rel_z.append(ni.z_m + tf * (nj.z_m - ni.z_m))
                    rel_t.append(f"○ Khớp đầu thanh {m.id} — {rel_lbl_map.get(rel_k, rel_k)}")

            if has_ecc:
                ex_i, ey_i, ez_i = float(ei[0]), float(ei[1]), float(ei[2])
                ex_j, ey_j, ez_j = float(ej[0]), float(ej[1]), float(ej[2])
                if abs(ex_i) > 1e-4 or abs(ey_i) > 1e-4 or abs(ez_i) > 1e-4:
                    off_x.extend([ni.x_m, ni.x_m + ex_i, None])
                    off_y.extend([ni.y_m, ni.y_m + ey_i, None])
                    off_z.extend([ni.z_m, ni.z_m + ez_i, None])
                    ot_i = f"Rigid Offset đầu i ({m.id}): e=({round(ex_i*1000)}, {round(ey_i*1000)})mm"
                    off_t.extend([ot_i, ot_i, ""])
                if abs(ex_j) > 1e-4 or abs(ey_j) > 1e-4 or abs(ez_j) > 1e-4:
                    off_x.extend([nj.x_m, nj.x_m + ex_j, None])
                    off_y.extend([nj.y_m, nj.y_m + ey_j, None])
                    off_z.extend([nj.z_m, nj.z_m + ez_j, None])
                    ot_j = f"Rigid Offset đầu j ({m.id}): e=({round(ex_j*1000)}, {round(ey_j*1000)})mm"
                    off_t.extend([ot_j, ot_j, ""])
                ecc_line_x.extend([ni.x_m + ex_i, nj.x_m + ex_j, None])
                ecc_line_y.extend([ni.y_m + ey_i, nj.y_m + ey_j, None])
                ecc_line_z.extend([ni.z_m + ez_i, nj.z_m + ez_j, None])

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

    if rel_x:
        fig.add_trace(
            go.Scatter3d(
                x=rel_x, y=rel_y, z=rel_z,
                mode="markers",
                marker=dict(size=6.0, symbol="circle-open", color="#FB923C", line=dict(color="#FB923C", width=2.4)),
                name=f"Khớp đầu thanh End Release ({len(rel_x) // 2} thanh)",
                text=rel_t,
                hoverinfo="text",
            )
        )
    if off_x:
        fig.add_trace(
            go.Scatter3d(
                x=off_x, y=off_y, z=off_z,
                mode="lines",
                line=dict(color="#F43F5E", width=4.0),
                name="Liên kết cứng lệch tâm (Rigid Offset)",
                text=off_t,
                hoverinfo="text",
            )
        )
        fig.add_trace(
            go.Scatter3d(
                x=ecc_line_x, y=ecc_line_y, z=ecc_line_z,
                mode="lines",
                line=dict(color="rgba(244,63,94,0.45)", width=1.8, dash="dot"),
                name="Tim thực phần tử (sau Rigid Offset)",
                hoverinfo="skip",
            )
        )

    # Nút ngàm đáy móng, Nút chia Sub-mesh & Nút khung tự do
    sup_x, sup_y, sup_z, sup_t = [], [], [], []
    sub_x, sub_y, sub_z, sub_t = [], [], [], []
    free_x, free_y, free_z, free_t = [], [], [], []
    for n in nodes:
        if any(n.restraints):
            sup_x.append(n.x_m)
            sup_y.append(n.y_m)
            sup_z.append(n.z_m)
            sup_t.append(f"Ngàm {n.label} ({n.x_m:.2f}, {n.y_m:.2f}, {n.z_m:.2f}m) — 6 DOF cố định")
        elif n.id in submesh_nids:
            sub_x.append(n.x_m)
            sub_y.append(n.y_m)
            sub_z.append(n.z_m)
            sub_t.append(f"Nút chia Sub-mesh {n.label} ({n.x_m:.2f}, {n.y_m:.2f}, {n.z_m:.2f}m) — giao cắt dầm phụ/console")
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
    if sub_x:
        fig.add_trace(
            go.Scatter3d(
                x=sub_x, y=sub_y, z=sub_z,
                mode="markers",
                marker=dict(size=5.0, symbol="square", color="#FACC15", line=dict(color="#0F172A", width=1.0)),
                name=f"Nút chia Sub-mesh ({len(sub_x)})",
                text=sub_t,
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


from utils.plotting_3d_frame_results import (  # noqa: E402, F401
    _eval_member_profile_3d,
    _filter_members_3d,
    plot_space_frame_deformed_3d,
    plot_space_frame_diagram_3d,
)
