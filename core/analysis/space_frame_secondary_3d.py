"""Lắp trực tiếp Dầm phụ / Dầm console / Dầm môi & Lệch tâm cứng (Rigid Offset) vào Khung 3D (6 DOF) — Đợt 103B.

Thuần Python (0 import streamlit, 0 import ui).
- Giữ lưới nút khung 3D trực giao trên hệ trục (không bẻ xéo dầm), áp Rigid Offset (Insertion Point) per-story.
- Tự hội tụ nút & chia nhỏ (sub-mesh) dầm khung đỡ tại giao điểm dầm phụ; nối khép kín dầm console ↔ dầm môi.
- Bảo toàn 100% tổng tải đứng công trình (khử trùng tải tập trung quy đổi cũ & bù tải nút thừa).
"""

from __future__ import annotations

import math
import re
from collections import deque
from typing import Any, Dict, List, Optional, Sequence, Tuple

from core.analysis.space_frame_solver_3d import FrameMember3D, FrameNode3D
from core.geometry.layout_resolver import (
    infer_default_beam_position_role,
    resolve_beam_placement,
    resolve_column_placement,
)
from models.project_model import make_beam_full_id, make_column_axis_id


def _pt_seg_proj(px: float, py: float, x1: float, y1: float, x2: float, y2: float) -> Tuple[float, float, float, float]:
    """Chiếu điểm (px, py) lên đoạn thẳng (x1, y1)-(x2, y2). Trả về (dist, t, qx, qy)."""
    dx, dy = x2 - x1, y2 - y1
    l2 = dx * dx + dy * dy
    if l2 <= 1e-12:
        return math.hypot(px - x1, py - y1), 0.0, x1, y1
    t = max(0.0, min(1.0, ((px - x1) * dx + (py - y1) * dy) / l2))
    qx, qy = x1 + t * dx, y1 + t * dy
    return math.hypot(px - qx, py - qy), t, qx, qy


def _align_sec_line_to_grid(
    x1: float, y1: float, x2: float, y2: float, xs: Sequence[float], ys: Sequence[float]
) -> Tuple[float, float, float, float]:
    """Căn thẳng tim giải tích dầm phụ/console sát biên (≤ 220mm) về đúng lưới trục trực giao."""
    ax1, ay1, ax2, ay2 = float(x1), float(y1), float(x2), float(y2)
    if abs(ay2 - ay1) <= 0.03 and ys:
        my = 0.5 * (ay1 + ay2)
        near_y = next((float(gy) for gy in ys if abs(my - float(gy)) <= 0.22), None)
        if near_y is not None:
            ay1 = ay2 = near_y
    if abs(ax2 - ax1) <= 0.03 and xs:
        mx = 0.5 * (ax1 + ax2)
        near_x = next((float(gx) for gx in xs if abs(mx - float(gx)) <= 0.22), None)
        if near_x is not None:
            ax1 = ax2 = near_x
    return round(ax1, 4), round(ay1, 4), round(ax2, 4), round(ay2, 4)


def apply_orthogonal_rigid_offsets_3d(
    info: Any,
    members: List[FrameMember3D],
    node_by_id: Dict[int, FrameNode3D],
    member_story_idx: Dict[str, int],
    has_basement: bool = False,
) -> int:
    """Áp dụng lệch tâm cứng chuẩn ETABS (Insertion Point / Rigid Offset) cho cột & dầm lưới trên nút trục trực giao.

    Trả về số phần tử có độ lệch tâm khác 0 đã gắn vào mô hình 3D.
    """
    applied = 0
    stories = getattr(info, "stories", None) or []
    x_labels = list(info.grid.x_labels)
    y_labels = list(info.grid.y_labels)
    xs = list(info.grid.x_coords_m)
    ys = list(info.grid.y_coords_m)

    valid_axes = {make_column_axis_id(xl, yl) for xl in x_labels for yl in y_labels}

    # 1. Cột tầng & cổ móng: lấy đúng tâm cột thực từng tầng (tránh cắt nhầm dấu '-' ở mức âm L-1-2-E)
    for m in members:
        if m.custom_props is not None:
            continue
        ni = node_by_id.get(m.node_i)
        nj = node_by_id.get(m.node_j)
        if ni is None or nj is None:
            continue
        if m.member_type == "column":
            ax_lbl = re.sub(r"^L-?\d+-", "", str(ni.label or "").strip())
            if ax_lbl not in valid_axes:
                mid_s = str(m.id or "").strip()
                if mid_s.startswith(("CM-", "CH-")):
                    cand_ax = mid_s.split("-", 1)[1]
                    if cand_ax in valid_axes:
                        ax_lbl = cand_ax
            if ax_lbl not in valid_axes:
                ix = min(range(len(xs)), key=lambda k: abs(xs[k] - ni.x_m))
                iy = min(range(len(ys)), key=lambda k: abs(ys[k] - ni.y_m))
                ax_lbl = make_column_axis_id(x_labels[ix], y_labels[iy])
            s_idx = member_story_idx.get(m.id, -1 if has_basement else 0)
            st_ref = stories[s_idx] if (0 <= s_idx < len(stories)) else (stories[0] if stories else None)
            if st_ref is None:
                continue
            if s_idx == -1 and has_basement and hasattr(info, "get_basement_column_section_mm"):
                cb_c, ch_c = info.get_basement_column_section_mm(ax_lbl)
            else:
                cb_c, ch_c = info.get_column_section_mm(st_ref, ax_lbl)
            pl_c = resolve_column_placement(info, ax_lbl, int(cb_c), int(ch_c), use_eccentric=True, story_index=s_idx)
            ex = round(float(pl_c["x_center_m"]) - ni.x_m, 4)
            ey = round(float(pl_c["y_center_m"]) - ni.y_m, 4)
            if abs(ex) > 1e-4 or abs(ey) > 1e-4:
                m.ecc_i_m = (ex, ey, 0.0)
                m.ecc_j_m = (ex, ey, 0.0)
                applied += 1
        elif m.member_type == "beam":
            s_idx = member_story_idx.get(m.id, -1)
            if not (0 <= s_idx < len(stories)):
                continue
            st_ref = stories[s_idx]
            d_u = str(m.axis_dir or "X").upper()
            raw_x1, raw_y1, raw_x2, raw_y2 = ni.x_m, ni.y_m, nj.x_m, nj.y_m
            pos_r = ""
            for bm in getattr(st_ref, "beams", None) or []:
                if bm.is_secondary or not bm.active:
                    continue
                if make_beam_full_id(bm.label, s_idx) == m.id:
                    raw_x1, raw_y1, raw_x2, raw_y2 = float(bm.x1_m), float(bm.y1_m), float(bm.x2_m), float(bm.y2_m)
                    pos_r = str(getattr(bm, "position_role", "") or "")
                    break
            if not pos_r:
                pos_r = infer_default_beam_position_role(info, raw_x1, raw_y1, raw_x2, raw_y2, is_secondary=False)
            pl_b = resolve_beam_placement(
                info, raw_x1, raw_y1, raw_x2, raw_y2,
                b_mm=int(m.b_mm), position_role=pos_r, is_secondary=False,
            )
            ex = 0.0 if d_u == "X" else round(float(pl_b["x1_m"]) - ni.x_m, 4)
            ey = round(float(pl_b["y1_m"]) - ni.y_m, 4) if d_u == "X" else 0.0
            if abs(ex) > 1e-4 or abs(ey) > 1e-4:
                m.ecc_i_m = (ex, ey, 0.0)
                m.ecc_j_m = (ex, ey, 0.0)
                applied += 1
    return applied


def _remove_matching_point_load(
    pts_list: List[Tuple[float, float]], target_a_m: float, tol_m: float = 0.25
) -> Tuple[List[Tuple[float, float]], float]:
    """Loại bỏ tải tập trung phản lực dầm phụ trùng vị trí nút chia để tránh đếm trùng tải trọng."""
    kept: List[Tuple[float, float]] = []
    removed_sum = 0.0
    for a_m, p_val in pts_list or []:
        if abs(float(a_m) - float(target_a_m)) <= tol_m:
            removed_sum += float(p_val)
        else:
            kept.append((float(a_m), float(p_val)))
    return kept, removed_sum


def integrate_secondary_beams_into_3d_model(
    info: Any,
    res2d_ref: Any,
    nodes: List[FrameNode3D],
    node_by_id: Dict[int, FrameNode3D],
    node_grid: Dict[Tuple[int, int, int], int],
    members: List[FrameMember3D],
    level_z: Dict[int, float],
    E_MPa: float,
    gamma_n: float,
    udl_tt: Dict[str, float],
    udl_ht: Dict[str, float],
    udl_tt_std: Dict[str, float],
    udl_ht_std: Dict[str, float],
    pt_tt: Dict[str, List[Tuple[float, float]]],
    pt_ht: Dict[str, List[Tuple[float, float]]],
    pt_tt_std: Dict[str, List[Tuple[float, float]]],
    pt_ht_std: Dict[str, List[Tuple[float, float]]],
    nodal_tt: Dict[int, Tuple[float, float, float, float, float, float]],
    nodal_tt_std: Dict[int, Tuple[float, float, float, float, float, float]],
    nodal_ht: Dict[int, Tuple[float, float, float, float, float, float]],
    nodal_ht_std: Dict[int, Tuple[float, float, float, float, float, float]],
    beam_meta_map: Dict[str, Dict[str, Any]],
    finishing_layers: Any = None,
) -> Dict[str, Any]:
    """Lắp trực tiếp mọi dầm phụ / dầm console / dầm môi (is_secondary=True, active=True) vào hệ 3D 6-DOF."""
    xs = list(info.grid.x_coords_m)
    ys = list(info.grid.y_coords_m)
    nx, ny = len(xs), len(ys)
    stories = getattr(info, "stories", None) or []

    # Map tải trọng dầm phụ đã đồng bộ từ Bước 2 trong res2d_ref.secondary_beam_loads
    sec_load_by_id: Dict[str, Dict[str, Any]] = {
        str(d.get("beam_id", "")): d for d in (getattr(res2d_ref, "secondary_beam_loads", None) or [])
    }

    next_nid = max((n.id for n in nodes), default=0) + 1
    existing_member_ids = {m.id for m in members}

    sec_3d_ids: List[str] = []
    beam_split_map: Dict[str, List[str]] = {}
    beam_split_ranges: Dict[str, List[Tuple[str, float, float]]] = {}
    sec_bay_map: Dict[str, Tuple[int, int, int]] = {}  # sec_mid -> (story_index, bay_ix, bay_iy)
    balcony_live_adjustments: List[Dict[str, Any]] = []

    # Nhóm các dầm khung hiện có theo từng level (s_idx + 1) để phục vụ chiếu điểm & sub-meshing
    grid_beams_by_lvl: Dict[int, List[FrameMember3D]] = {}
    for m in members:
        if m.member_type == "beam":
            ni = node_by_id[m.node_i]
            grid_beams_by_lvl.setdefault(ni.level_idx, []).append(m)

    # Lưu điểm chia trên từng dầm khung đỡ: grid_mid -> [(dist_from_i, nid), ...]
    grid_splits: Dict[str, List[Tuple[float, int]]] = {}

    def _add_node(x_m: float, y_m: float, z_m: float, lvl: int, lbl: str) -> int:
        nonlocal next_nid
        nid = next_nid
        next_nid += 1
        nd = FrameNode3D(id=nid, x_m=round(x_m, 4), y_m=round(y_m, 4), z_m=round(z_m, 4), label=lbl, level_idx=lvl)
        nodes.append(nd)
        node_by_id[nid] = nd
        _z6 = (0.0, 0.0, 0.0, 0.0, 0.0, 0.0)
        nodal_tt[nid] = _z6
        nodal_tt_std[nid] = _z6
        nodal_ht[nid] = _z6
        nodal_ht_std[nid] = _z6
        return nid

    for s_idx, story in enumerate(stories):
        sec_bms = [b for b in (getattr(story, "beams", None) or []) if b.is_secondary and b.active and b.length_m >= 0.25]
        if not sec_bms:
            continue
        lvl = s_idx + 1
        z_lvl = float(level_z.get(lvl, 0.0))
        lvl_grid_nids = [node_grid[(lvl, ix, iy)] for ix in range(nx) for iy in range(ny) if (lvl, ix, iy) in node_grid]
        lvl_grid_set = set(lvl_grid_nids)
        lvl_grid_beams = grid_beams_by_lvl.get(lvl, [])

        # Căn thẳng tọa độ giải tích toàn bộ dầm phụ/console/môi của tầng này
        aligned_specs: List[Dict[str, Any]] = []
        for idx_s, bm in enumerate(sec_bms):
            ax1, ay1, ax2, ay2 = _align_sec_line_to_grid(bm.x1_m, bm.y1_m, bm.x2_m, bm.y2_m, xs, ys)
            if math.hypot(ax2 - ax1, ay2 - ay1) < 0.20:
                continue
            aligned_specs.append({"bm": bm, "x1": ax1, "y1": ay1, "x2": ax2, "y2": ay2, "idx": idx_s})

        # Chụm đầu dầm console/phụ giao với dầm môi (hoặc dầm phụ cắt ngang nhau) trước khi tạo nút
        for sp in aligned_specs:
            for end_k in (0, 1):
                px = sp["x1"] if end_k == 0 else sp["x2"]
                py = sp["y1"] if end_k == 0 else sp["y2"]
                # Nếu đầu này không nằm trên lưới trục -> thử chiếu gọn vào dầm phụ khác (VD: DP1 chụm tim DM3)
                near_grid = any(math.hypot(px - node_by_id[gn].x_m, py - node_by_id[gn].y_m) <= 0.28 for gn in lvl_grid_nids)
                if near_grid:
                    continue
                best_d, best_q = 0.22, None
                for other in aligned_specs:
                    if other is sp:
                        continue
                    d_o, _t_o, qx, qy = _pt_seg_proj(px, py, other["x1"], other["y1"], other["x2"], other["y2"])
                    if d_o <= best_d:
                        best_d = d_o
                        best_q = (round(qx, 4), round(qy, 4))
                if best_q is not None:
                    if end_k == 0:
                        sp["x1"], sp["y1"] = best_q
                    else:
                        sp["x2"], sp["y2"] = best_q

        # Giải quyết nút 3D cho 2 đầu mỗi dầm phụ (ưu tiên: nút trục -> nút phụ đã tạo -> chia dầm khung -> tạo nút mới)
        lvl_sec_nids: List[int] = []

        def _resolve_endpoint_node(px: float, py: float, tag_hint: str) -> int:
            # 1. Nút lưới trục khung chính
            best_gn, best_gd = None, 0.28
            for gn in lvl_grid_nids:
                nd = node_by_id[gn]
                d = math.hypot(px - nd.x_m, py - nd.y_m)
                if d <= best_gd:
                    best_gd, best_gn = d, gn
            if best_gn is not None:
                return best_gn

            # 2. Nút dầm phụ / nút chia đã tạo trên tầng
            best_sn, best_sd = None, 0.18
            for sn in lvl_sec_nids:
                nd = node_by_id[sn]
                d = math.hypot(px - nd.x_m, py - nd.y_m)
                if d <= best_sd:
                    best_sd, best_sn = d, sn
            if best_sn is not None:
                return best_sn

            # 3. Nằm trên thân dầm khung chính/dọc -> tạo nút chia (sub-mesh) trên dầm đỡ
            best_gm, best_dist, best_a, best_q = None, 0.22, 0.0, (px, py)
            for gm in lvl_grid_beams:
                ni, nj = node_by_id[gm.node_i], node_by_id[gm.node_j]
                g_len = math.hypot(nj.x_m - ni.x_m, nj.y_m - ni.y_m)
                if g_len < 0.30:
                    continue
                d, t, qx, qy = _pt_seg_proj(px, py, ni.x_m, ni.y_m, nj.x_m, nj.y_m)
                a_m = t * g_len
                if d <= best_dist and 0.15 < a_m < (g_len - 0.15):
                    best_dist, best_gm, best_a, best_q = d, gm, a_m, (qx, qy)
            if best_gm is not None:
                nid_new = _add_node(best_q[0], best_q[1], z_lvl, lvl, f"L{lvl}-SP-{tag_hint}")
                lvl_sec_nids.append(nid_new)
                grid_splits.setdefault(best_gm.id, []).append((best_a, nid_new))
                return nid_new

            # 4. Nút ngoài biên lưới (đầu mút dầm console / góc dầm môi)
            nid_tip = _add_node(px, py, z_lvl, lvl, f"L{lvl}-TIP-{tag_hint}")
            lvl_sec_nids.append(nid_tip)
            return nid_tip

        # Tạo danh sách ứng viên thanh phụ 3D cho tầng này
        candidates: List[Dict[str, Any]] = []
        for sp in aligned_specs:
            bm = sp["bm"]
            ni_id = _resolve_endpoint_node(sp["x1"], sp["y1"], f"{bm.label}i")
            nj_id = _resolve_endpoint_node(sp["x2"], sp["y2"], f"{bm.label}j")
            if ni_id == nj_id:
                continue
            ni_nd, nj_nd = node_by_id[ni_id], node_by_id[nj_id]
            seg_l = math.hypot(nj_nd.x_m - ni_nd.x_m, nj_nd.y_m - ni_nd.y_m)
            if seg_l < 0.20:
                continue
            candidates.append({"bm": bm, "ni": ni_id, "nj": nj_id, "len_m": seg_l})

        # Kiểm tra liên thông (BFS từ tập nút khung chính & nút chia trên dầm khung) -> loại thanh lơ lửng gây nổ ma trận
        split_nids_set = {nid_s for pairs in grid_splits.values() for _, nid_s in pairs}
        anchored_roots = lvl_grid_set | split_nids_set
        adj: Dict[int, List[int]] = {}
        deg: Dict[int, int] = {}
        for c in candidates:
            u, v = c["ni"], c["nj"]
            adj.setdefault(u, []).append(v)
            adj.setdefault(v, []).append(u)
            deg[u] = deg.get(u, 0) + 1
            deg[v] = deg.get(v, 0) + 1

        visited = set(anchored_roots)
        q = deque(anchored_roots)
        while q:
            cur = q.popleft()
            for nb in adj.get(cur, []):
                if nb not in visited:
                    visited.add(nb)
                    q.append(nb)

        # Chỉ nhận thanh có CẢ 2 nút liên thông về khung chính
        valid_cands = [c for c in candidates if c["ni"] in visited and c["nj"] in visited]
        if not valid_cands:
            continue

        # Đợt 106: Khử trùng tải & mô-men lật ban công trên dầm khung biên & nút cột biên khi có DCX/DM trực tiếp 3D
        from core.analysis.balcony_beam_load_transfer import compute_story_balcony_beam_loads

        bc_plan_3d = compute_story_balcony_beam_loads(info, story, s_idx, finishing_layers=finishing_layers)
        valid_full_ids_lvl = {make_beam_full_id(c_v["bm"].label, s_idx) for c_v in valid_cands}
        perim_removed_tt = 0.0
        perim_removed_tts = 0.0
        perim_removed_ht = 0.0
        perim_removed_hts = 0.0

        for sd in bc_plan_3d["side_deductions"]:
            if not any(fid in valid_full_ids_lvl for fid in sd["sec_full_ids"]):
                continue
            h_dir = sd["host_dir"]
            ax_i = int(sd["edge_axis_idx"])
            edge_nids_set = (
                {node_grid[(lvl, ix_e, ax_i)] for ix_e in range(nx) if (lvl, ix_e, ax_i) in node_grid}
                if h_dir == "X"
                else {node_grid[(lvl, ax_i, iy_e)] for iy_e in range(ny) if (lvl, ax_i, iy_e) in node_grid}
            )
            edge_g_beams = [
                gm for gm in lvl_grid_beams
                if str(gm.axis_dir).upper() == h_dir and gm.node_i in edge_nids_set and gm.node_j in edge_nids_set
            ]
            tot_edge_L = sum(
                math.hypot(node_by_id[gm.node_j].x_m - node_by_id[gm.node_i].x_m, node_by_id[gm.node_j].y_m - node_by_id[gm.node_i].y_m)
                for gm in edge_g_beams
            )
            adj_edge_udl_ht: Dict[str, float] = {}
            if tot_edge_L > 1e-4:
                for u_map_k, moved_k, acc_tag in (
                    (udl_tt, float(sd["moved_dead_des_kN"]), "tt"),
                    (udl_tt_std, float(sd["moved_dead_std_kN"]), "tts"),
                    (udl_ht, float(sd["moved_live_des_kN"]), "ht"),
                    (udl_ht_std, float(sd["moved_live_std_kN"]), "hts"),
                ):
                    if moved_k <= 1e-6:
                        continue
                    dw = moved_k / tot_edge_L
                    for gm in edge_g_beams:
                        gm_L = math.hypot(node_by_id[gm.node_j].x_m - node_by_id[gm.node_i].x_m, node_by_id[gm.node_j].y_m - node_by_id[gm.node_i].y_m)
                        cur_w = float(u_map_k.get(gm.id, 0.0))
                        take_w = min(cur_w, dw)
                        if take_w > 1e-9:
                            u_map_k[gm.id] = max(0.0, cur_w - take_w)
                            if acc_tag == "tt":
                                perim_removed_tt += take_w * gm_L
                            elif acc_tag == "tts":
                                perim_removed_tts += take_w * gm_L
                            elif acc_tag == "ht":
                                perim_removed_ht += take_w * gm_L
                                adj_edge_udl_ht[gm.id] = adj_edge_udl_ht.get(gm.id, 0.0) + take_w
                            else:
                                perim_removed_hts += take_w * gm_L

            # Trừ phần mô-men công-xôn tương ứng tại các nút cột biên (vì DCX 3D tự truyền mô-men thực)
            m_slot = int(sd["mom_slot"])
            m_sign = float(sd["mom_sign"])
            edge_nids_sorted = sorted(edge_nids_set)
            adj_node_mom_ht: Dict[int, float] = {}
            if edge_nids_sorted:
                for nmap_k, mom_k, is_ht_des in (
                    (nodal_tt, float(sd["moved_mom_dead_des_kNm"]), False),
                    (nodal_tt_std, float(sd["moved_mom_dead_std_kNm"]), False),
                    (nodal_ht, float(sd["moved_mom_live_des_kNm"]), True),
                    (nodal_ht_std, float(sd["moved_mom_live_std_kNm"]), False),
                ):
                    if mom_k <= 1e-6:
                        continue
                    # Trừ tỷ lệ vào các nút có mô-men cùng dấu với m_sign
                    cand_ns = [nid_e for nid_e in edge_nids_sorted if nmap_k[nid_e][m_slot] * m_sign > 1e-6]
                    tot_m_avail = sum(abs(nmap_k[nid_e][m_slot]) for nid_e in cand_ns)
                    if tot_m_avail > 1e-6:
                        take_m_tot = min(mom_k, tot_m_avail)
                        for nid_e in cand_ns:
                            cur_vec = list(nmap_k[nid_e])
                            dm_e = take_m_tot * (abs(cur_vec[m_slot]) / tot_m_avail)
                            cur_vec[m_slot] = cur_vec[m_slot] - m_sign * dm_e
                            nmap_k[nid_e] = tuple(cur_vec)  # type: ignore[assignment]
                            if is_ht_des:
                                adj_node_mom_ht[nid_e] = adj_node_mom_ht.get(nid_e, 0.0) + m_sign * dm_e

            balcony_live_adjustments.append(
                {
                    "story_index": s_idx,
                    "bc_key": sd["bc_key"],
                    "mom_slot": m_slot,
                    "edge_udl_ht_deduct": adj_edge_udl_ht,
                    "node_mom_ht_deduct": adj_node_mom_ht,
                    "sec_full_ids": list(sd["sec_full_ids"]),
                }
            )

        # Tổng tải đứng của toàn bộ thanh ban công trên tầng để phân bổ phần khử trùng dầm biên
        bc_sec_cands_tot_tt = 0.0
        bc_sec_cands_tot_tts = 0.0
        bc_sec_cands_tot_ht = 0.0
        bc_sec_cands_tot_hts = 0.0
        for c_pre in valid_cands:
            fid_pre = make_beam_full_id(c_pre["bm"].label, s_idx)
            rec_pre = bc_plan_3d["by_full_id"].get(fid_pre)
            if rec_pre is not None:
                sl_pre = c_pre["len_m"]
                bc_sec_cands_tot_tt += (float(rec_pre["g_slab_des_kN_m"]) + float(rec_pre["g_rail_des_kN_m"])) * sl_pre + float(rec_pre["tip_p_dead_des_kN"])
                bc_sec_cands_tot_tts += (float(rec_pre["g_slab_std_kN_m"]) + float(rec_pre["g_rail_std_kN_m"])) * sl_pre + float(rec_pre["tip_p_dead_std_kN"])
                bc_sec_cands_tot_ht += float(rec_pre["q_slab_des_kN_m"]) * sl_pre + float(rec_pre["tip_p_live_des_kN"])
                bc_sec_cands_tot_hts += float(rec_pre["q_slab_std_kN_m"]) * sl_pre + float(rec_pre["tip_p_live_std_kN"])

        # Bổ sung thành phần tử FrameMember3D + tải trọng UDL đồng bộ Bước 2 (không đếm trùng)
        for k_c, c in enumerate(valid_cands, start=1):
            bm = c["bm"]
            ni_id, nj_id, seg_l = c["ni"], c["nj"], c["len_m"]
            ni_nd, nj_nd = node_by_id[ni_id], node_by_id[nj_id]

            base_full_id = make_beam_full_id(bm.label, s_idx)
            sec_mid = base_full_id
            if sec_mid in existing_member_ids:
                sec_mid = f"{base_full_id}_3D{k_c}"
            existing_member_ids.add(sec_mid)

            # Bảo vệ ổn định cơ cấu End Release trong ma trận 3D
            raw_rel = str(getattr(bm, "end_release", "semi_fixed") or "semi_fixed")
            is_cant_type = (str(bm.beam_type) == "Dầm console") or (raw_rel == "cantilever")
            has_free_tip = ((ni_id not in anchored_roots and deg.get(ni_id, 0) <= 1) or (nj_id not in anchored_roots and deg.get(nj_id, 0) <= 1))
            eff_rel = "fixed_fixed" if (is_cant_type or has_free_tip) else raw_rel

            d_u = "X" if abs(nj_nd.x_m - ni_nd.x_m) >= abs(nj_nd.y_m - ni_nd.y_m) else "Y"
            members.append(
                FrameMember3D(
                    id=sec_mid,
                    node_i=ni_id,
                    node_j=nj_id,
                    member_type="beam",
                    story_name=story.name,
                    b_mm=int(bm.b_mm),
                    h_mm=int(bm.h_mm),
                    E_MPa=E_MPa,
                    axis_dir=d_u,
                    end_release=eff_rel,
                )
            )
            sec_3d_ids.append(sec_mid)

            # Xác định ô sàn chứa thanh để đồng bộ pattern hoạt tải 3D
            mx, my = 0.5 * (ni_nd.x_m + nj_nd.x_m), 0.5 * (ni_nd.y_m + nj_nd.y_m)
            bay_ix = max(0, min(len(xs) - 2, next((i for i in range(len(xs) - 1) if xs[i] - 0.05 <= mx <= xs[i + 1] + 0.05), 0)))
            bay_iy = max(0, min(len(ys) - 2, next((j for j in range(len(ys) - 1) if ys[j] - 0.05 <= my <= ys[j + 1] + 0.05), 0)))
            sec_bay_map[sec_mid] = (s_idx, bay_ix, bay_iy)

            # Trích tải trọng tính toán & tiêu chuẩn của thanh từ Bước 2 / res2d_ref.secondary_beam_loads + tải ban công Đợt 106
            det = sec_load_by_id.get(base_full_id)
            bc_rec_m = bc_plan_3d["by_full_id"].get(base_full_id)
            tip_p_tt = tip_p_tts = tip_p_ht = tip_p_hts = 0.0
            if det is not None:
                g_des_u = max(0.0, float(det.get("g_total_TT_kN_m", 0.0) or 0.0))
                q_des_u = max(0.0, float(det.get("q_total_HT_kN_m", 0.0) or 0.0))
                g_self_d = float(det.get("g_self_kN_m", 0.0) or 0.0)
                g_wall_d = float(det.get("g_wall_kN_m", 0.0) or 0.0)
                g_slab_d = float(det.get("g_slab_kN_m", 0.0) or 0.0)
                g_rail_d = float(det.get("g_rail_kN_m", 0.0) or 0.0)
                if det.get("is_balcony_beam_loaded") and bc_rec_m is not None:
                    g_std_u = round(
                        g_self_d / 1.1
                        + g_wall_d / 1.1
                        + float(bc_rec_m["g_slab_std_kN_m"])
                        + float(bc_rec_m["g_rail_std_kN_m"]),
                        4,
                    )
                    q_std_u = round(float(bc_rec_m["q_slab_std_kN_m"]), 4)
                else:
                    g_std_u = round(g_self_d / 1.1 + g_wall_d / 1.1 + g_rail_d / 1.1 + g_slab_d / 1.15, 4)
                    q_std_u = round(q_des_u / 1.3, 4)
            else:
                g_std_u = round((bm.b_mm / 1000.0) * (bm.h_mm / 1000.0) * 25.0, 4)
                g_des_u = round(g_std_u * 1.1, 4)
                q_des_u = 0.0
                q_std_u = 0.0
                if bc_rec_m is not None:
                    g_des_u = round(g_des_u + float(bc_rec_m["g_slab_des_kN_m"]) + float(bc_rec_m["g_rail_des_kN_m"]), 4)
                    g_std_u = round(g_std_u + float(bc_rec_m["g_slab_std_kN_m"]) + float(bc_rec_m["g_rail_std_kN_m"]), 4)
                    q_des_u = round(float(bc_rec_m["q_slab_des_kN_m"]), 4)
                    q_std_u = round(float(bc_rec_m["q_slab_std_kN_m"]), 4)

            if bc_rec_m is not None:
                tip_p_tt = float(bc_rec_m.get("tip_p_dead_des_kN", 0.0) or 0.0)
                tip_p_tts = float(bc_rec_m.get("tip_p_dead_std_kN", 0.0) or 0.0)
                tip_p_ht = float(bc_rec_m.get("tip_p_live_des_kN", 0.0) or 0.0)
                tip_p_hts = float(bc_rec_m.get("tip_p_live_std_kN", 0.0) or 0.0)
                if tip_p_tt > 1e-6 or tip_p_ht > 1e-6:
                    # Đặt tải tập trung lan can tại đầu mút tự do của DCX (nút không thuộc lưới khung)
                    a_tip = seg_l if (ni_id in anchored_roots and nj_id not in anchored_roots) else (0.0 if (nj_id in anchored_roots and ni_id not in anchored_roots) else seg_l)
                    if tip_p_tt > 1e-6:
                        pt_tt.setdefault(sec_mid, []).append((round(a_tip, 4), tip_p_tt))
                        pt_tt_std.setdefault(sec_mid, []).append((round(a_tip, 4), tip_p_tts))
                    if tip_p_ht > 1e-6:
                        pt_ht.setdefault(sec_mid, []).append((round(a_tip, 4), tip_p_ht))
                        pt_ht_std.setdefault(sec_mid, []).append((round(a_tip, 4), tip_p_hts))

            udl_tt[sec_mid] = g_des_u
            udl_ht[sec_mid] = q_des_u
            udl_tt_std[sec_mid] = g_std_u
            udl_ht_std[sec_mid] = q_std_u

            # Metadata phục vụ _build_beam_env (giữ beam_type='Dầm phụ' tương thích Bước 4-6 & ghi rõ loại thực + End Release)
            bay_lbl = f"Ô ({info.grid.x_labels[bay_ix]}-{info.grid.x_labels[bay_ix + 1]})×({info.grid.y_labels[bay_iy]}-{info.grid.y_labels[bay_iy + 1]})"
            beam_meta_map[sec_mid] = {
                "story_name": story.name,
                "span_m": round(seg_l, 3),
                "b_mm": int(bm.b_mm),
                "h_mm": int(bm.h_mm),
                "beam_type": "Dầm phụ",
                "real_beam_type": str(bm.beam_type),
                "end_release": eff_rel,
                "axis_label": bay_lbl,
                "base_label": str(bm.label),
                "active": True,
                "dir": d_u,
                "is_sec_3d": True,
                "orig_2d_id": base_full_id,
            }

            # Khử trùng tải tập trung cũ trên dầm khung đỡ (nếu đầu thanh gác lên nút chia) & bảo toàn tổng tải đứng
            removed_tt = removed_ht = removed_tts = removed_hts = 0.0
            for end_nid in (ni_id, nj_id):
                for gm_id, sp_list in grid_splits.items():
                    for a_sp, sp_nid in sp_list:
                        if sp_nid == end_nid:
                            pt_tt[gm_id], r1 = _remove_matching_point_load(pt_tt.get(gm_id, []), a_sp)
                            pt_ht[gm_id], r2 = _remove_matching_point_load(pt_ht.get(gm_id, []), a_sp)
                            pt_tt_std[gm_id], r3 = _remove_matching_point_load(pt_tt_std.get(gm_id, []), a_sp)
                            pt_ht_std[gm_id], r4 = _remove_matching_point_load(pt_ht_std.get(gm_id, []), a_sp)
                            removed_tt += r1
                            removed_ht += r2
                            removed_tts += r3
                            removed_hts += r4

            # Bù phần chênh tải tĩnh giữa tải đặt lên thanh 3D và phản lực tập trung cũ tại các nút cột gần nhất để ΣRz giữ đúng Bước 2
            anchor_cols = [nid_a for nid_a in (ni_id, nj_id) if nid_a in lvl_grid_set]
            if not anchor_cols:
                # Tìm 2 nút cột gần 2 đầu thanh nhất trên cùng tầng
                c1 = min(lvl_grid_nids, key=lambda gn: math.hypot(node_by_id[gn].x_m - ni_nd.x_m, node_by_id[gn].y_m - ni_nd.y_m))
                c2 = min(lvl_grid_nids, key=lambda gn: math.hypot(node_by_id[gn].x_m - nj_nd.x_m, node_by_id[gn].y_m - nj_nd.y_m))
                anchor_cols = list(dict.fromkeys([c1, c2]))

            def _balance_lvl_nodal(
                nmap_v: Dict[int, Tuple[float, float, float, float, float, float]],
                delta_kN: float,
            ) -> None:
                """Bù chính xác phần chênh tải đứng vào tải nút cùng tầng để bảo toàn 100% ΣRz Bước 2 ↔ FEM 3D."""
                if not anchor_cols or abs(delta_kN) <= 1e-5:
                    return
                if delta_kN < 0.0:
                    sh = delta_kN / len(anchor_cols)
                    for nid_a in anchor_cols:
                        fx, fy, fz, mx_n, my_n, mz_n = nmap_v[nid_a]
                        nmap_v[nid_a] = (fx, fy, fz + sh, mx_n, my_n, mz_n)
                    return
                rem = float(delta_kN)
                # Pass 1: ưu tiên trừ vào lực hướng xuống tại các nút cột neo
                sh1 = rem / len(anchor_cols)
                for nid_a in anchor_cols:
                    fx, fy, fz, mx_n, my_n, mz_n = nmap_v[nid_a]
                    take = min(sh1, max(0.0, -fz))
                    if take > 0.0:
                        nmap_v[nid_a] = (fx, fy, fz + take, mx_n, my_n, mz_n)
                        rem -= take
                # Pass 2: phần dư (nếu có) trừ tỷ lệ vào các nút cột khác trên cùng tầng có fz < 0
                if rem > 1e-5:
                    pool = [gn for gn in lvl_grid_nids if nmap_v[gn][2] < -1e-6]
                    tot_avail = sum(-nmap_v[gn][2] for gn in pool)
                    if tot_avail > 1e-6:
                        take_tot = min(rem, tot_avail)
                        for gn in pool:
                            fx, fy, fz, mx_n, my_n, mz_n = nmap_v[gn]
                            tk = take_tot * ((-fz) / tot_avail)
                            nmap_v[gn] = (fx, fy, fz + tk, mx_n, my_n, mz_n)
                        rem -= take_tot
                # Pass 3: phần dư nhỏ còn lại bù đều vào các nút cột neo (bảo toàn 100% tổng tải đứng tầng)
                if rem > 1e-5:
                    sh3 = rem / len(anchor_cols)
                    for nid_a in anchor_cols:
                        fx, fy, fz, mx_n, my_n, mz_n = nmap_v[nid_a]
                        nmap_v[nid_a] = (fx, fy, fz + sh3, mx_n, my_n, mz_n)

            # Trừ phần tải đã khử trùng trực tiếp trên dầm biên (theo tỷ trọng tải ban công của thanh này)
            ded_tt = ded_tts = ded_ht = ded_hts = 0.0
            if bc_rec_m is not None:
                my_bc_tt = (float(bc_rec_m["g_slab_des_kN_m"]) + float(bc_rec_m["g_rail_des_kN_m"])) * seg_l + tip_p_tt
                my_bc_tts = (float(bc_rec_m["g_slab_std_kN_m"]) + float(bc_rec_m["g_rail_std_kN_m"])) * seg_l + tip_p_tts
                my_bc_ht = float(bc_rec_m["q_slab_des_kN_m"]) * seg_l + tip_p_ht
                my_bc_hts = float(bc_rec_m["q_slab_std_kN_m"]) * seg_l + tip_p_hts
                if bc_sec_cands_tot_tt > 1e-6:
                    ded_tt = perim_removed_tt * (my_bc_tt / bc_sec_cands_tot_tt)
                if bc_sec_cands_tot_tts > 1e-6:
                    ded_tts = perim_removed_tts * (my_bc_tts / bc_sec_cands_tot_tts)
                if bc_sec_cands_tot_ht > 1e-6:
                    ded_ht = perim_removed_ht * (my_bc_ht / bc_sec_cands_tot_ht)
                if bc_sec_cands_tot_hts > 1e-6:
                    ded_hts = perim_removed_hts * (my_bc_hts / bc_sec_cands_tot_hts)

            _balance_lvl_nodal(nodal_tt, g_des_u * seg_l + tip_p_tt - removed_tt - ded_tt)
            _balance_lvl_nodal(nodal_tt_std, g_std_u * seg_l + tip_p_tts - removed_tts - ded_tts)
            _balance_lvl_nodal(nodal_ht, q_des_u * seg_l + tip_p_ht - removed_ht - ded_ht)
            _balance_lvl_nodal(nodal_ht_std, q_std_u * seg_l + tip_p_hts - removed_hts - ded_hts)

    # Thực hiện chia nhỏ (Sub-Meshing) các dầm khung đỡ có nút chia nội bộ
    if grid_splits:
        new_members: List[FrameMember3D] = []
        for m in members:
            if m.id not in grid_splits:
                new_members.append(m)
                continue
            ni_m = node_by_id[m.node_i]
            nj_m = node_by_id[m.node_j]
            full_len = math.hypot(nj_m.x_m - ni_m.x_m, nj_m.y_m - ni_m.y_m)
            # Khử trùng nút chia quá gần nhau & sắp tăng dần theo khoảng cách từ node_i
            raw_pts = sorted(grid_splits[m.id], key=lambda item: item[0])
            clean_pts: List[Tuple[float, int]] = []
            for a_v, sp_nid in raw_pts:
                if clean_pts and abs(a_v - clean_pts[-1][0]) < 0.08:
                    continue
                clean_pts.append((a_v, sp_nid))
            if not clean_pts:
                new_members.append(m)
                continue

            chain_nids = [m.node_i] + [sp_nid for _, sp_nid in clean_pts] + [m.node_j]
            chain_pos = [0.0] + [a_v for a_v, _ in clean_pts] + [full_len]
            sub_ids: List[str] = []
            sub_ranges: List[Tuple[str, float, float]] = []

            for seg_i in range(len(chain_nids) - 1):
                s_id = f"{m.id}__s{seg_i}"
                u_n, v_n = chain_nids[seg_i], chain_nids[seg_i + 1]
                s_a, s_b = chain_pos[seg_i], chain_pos[seg_i + 1]
                new_members.append(
                    FrameMember3D(
                        id=s_id,
                        node_i=u_n,
                        node_j=v_n,
                        member_type=m.member_type,
                        story_name=m.story_name,
                        b_mm=m.b_mm,
                        h_mm=m.h_mm,
                        E_MPa=m.E_MPa,
                        nu=m.nu,
                        axis_dir=m.axis_dir,
                        iy_scale=m.iy_scale,
                        iz_scale=m.iz_scale,
                        j_scale=m.j_scale,
                        custom_props=m.custom_props,
                        use_timoshenko=m.use_timoshenko,
                        rigid_i_m=(m.rigid_i_m if seg_i == 0 else 0.0),
                        rigid_j_m=(m.rigid_j_m if seg_i == len(chain_nids) - 2 else 0.0),
                        end_release=m.end_release,
                        ecc_i_m=m.ecc_i_m,
                        ecc_j_m=m.ecc_j_m,
                        parent_member_id=m.id,
                    )
                )
                sub_ids.append(s_id)
                sub_ranges.append((s_id, s_a, s_b))

                # Phân bổ UDL và các tải tập trung còn lại vào đúng đoạn con [s_a, s_b]
                udl_tt[s_id] = udl_tt.get(m.id, 0.0)
                udl_ht[s_id] = udl_ht.get(m.id, 0.0)
                udl_tt_std[s_id] = udl_tt_std.get(m.id, 0.0)
                udl_ht_std[s_id] = udl_ht_std.get(m.id, 0.0)
                for p_map in (pt_tt, pt_ht, pt_tt_std, pt_ht_std):
                    sub_pts = [
                        (round(a_p - s_a, 4), float(pv))
                        for a_p, pv in p_map.get(m.id, [])
                        if (s_a - 1e-4) <= a_p <= (s_b + 1e-4)
                    ]
                    if sub_pts:
                        p_map[s_id] = sub_pts

            beam_split_map[m.id] = sub_ids
            beam_split_ranges[m.id] = sub_ranges

        members[:] = new_members

    return {
        "sec_3d_ids": sec_3d_ids,
        "beam_split_map": beam_split_map,
        "beam_split_ranges": beam_split_ranges,
        "sec_bay_map": sec_bay_map,
        "balcony_live_adjustments": balcony_live_adjustments,
    }


def map_live_patterns_for_split_and_secondary_3d(
    live_pattern_cases: Dict[str, Dict[str, Any]],
    beam_split_ranges: Dict[str, List[Tuple[str, float, float]]],
    sec_bay_map: Dict[str, Tuple[int, int, int]],
    udl_ht: Dict[str, float],
    balcony_live_adjustments: Optional[List[Dict[str, Any]]] = None,
) -> None:
    """Đồng bộ 7 sơ đồ chất hoạt tải ô sàn 3D sang các đoạn dầm khung đã sub-mesh, dầm phụ 3D & dầm ban công DCX/DM."""
    if not beam_split_ranges and not sec_bay_map and not balcony_live_adjustments:
        return
    bc_sec_set = {
        fid for adj in (balcony_live_adjustments or []) for fid in (adj.get("sec_full_ids") or [])
    }
    for lp_case in (live_pattern_cases or {}).values():
        u_p = lp_case.get("udls") or {}
        p_p = lp_case.get("points") or {}
        n_p = lp_case.get("nodal") or {}
        act_panels = lp_case.get("active_panels") or []
        act_bay_keys = set()
        act_bc_sides = set()
        for p in act_panels:
            if isinstance(p, dict):
                si_p = int(p.get("story_index", -1))
                ix_p = int(p.get("ix", -1))
                iy_p = int(p.get("iy", -1))
                bk_p = str(p.get("bay_key", "") or "")
            else:
                si_p = int(getattr(p, "story_index", -1))
                ix_p = int(getattr(p, "ix", -1))
                iy_p = int(getattr(p, "iy", -1))
                bk_p = str(getattr(p, "bay_key", "") or "")
            act_bay_keys.add((si_p, ix_p, iy_p))
            for bc_pref in ("BC-FRONT", "BC-REAR", "BC-LEFT", "BC-RIGHT"):
                if bk_p.startswith(bc_pref):
                    act_bc_sides.add((si_p, bc_pref))

        # Khử trùng hoạt tải ban công trên dầm khung biên & nút cột biên trước khi nhân xuống đoạn sub-mesh
        for adj in balcony_live_adjustments or []:
            is_bc_on = (int(adj["story_index"]), str(adj["bc_key"])) in act_bc_sides
            if is_bc_on:
                for gm_id, dw in (adj.get("edge_udl_ht_deduct") or {}).items():
                    if gm_id in u_p:
                        u_p[gm_id] = max(0.0, float(u_p[gm_id]) - float(dw))
                m_slot = int(adj["mom_slot"])
                for nid_e, dm_signed in (adj.get("node_mom_ht_deduct") or {}).items():
                    if nid_e in n_p:
                        vec = list(n_p[nid_e])
                        vec[m_slot] = float(vec[m_slot]) - float(dm_signed)
                        n_p[nid_e] = tuple(vec)  # type: ignore[assignment]
            for sec_fid in adj.get("sec_full_ids") or []:
                u_p[sec_fid] = float(udl_ht.get(sec_fid, 0.0)) if is_bc_on else 0.0

        for parent_id, ranges in beam_split_ranges.items():
            pw = float(u_p.get(parent_id, 0.0))
            p_pts = list(p_p.get(parent_id, []))
            split_pos_list = [s_b for _, _, s_b in ranges[:-1]]
            for sp_a in split_pos_list:
                p_pts, _ = _remove_matching_point_load(p_pts, sp_a)
            for s_id, s_a, s_b in ranges:
                u_p[s_id] = pw
                sub_pts = [
                    (round(a_p - s_a, 4), float(pv))
                    for a_p, pv in p_pts
                    if (s_a - 1e-4) <= a_p <= (s_b + 1e-4)
                ]
                if sub_pts:
                    p_p[s_id] = sub_pts

        for sec_mid, bay_key in sec_bay_map.items():
            if sec_mid in bc_sec_set:
                continue
            u_p[sec_mid] = float(udl_ht.get(sec_mid, 0.0)) if (bay_key in act_bay_keys) else 0.0


def compute_orthogonal_col_xy_3d(
    info: Any,
    xs: Sequence[float],
    ys: Sequence[float],
    x_labels: Sequence[str],
    y_labels: Sequence[str],
    col_active_3d: Dict[Tuple[int, int], bool],
    use_ecc_fem_3d: bool,
) -> Dict[Tuple[int, int], Tuple[float, float]]:
    """Tạo tọa độ nút trục trực giao chuẩn ETABS (bảo toàn nhịp tim-tim thực, không bẻ xéo dầm)."""
    nx, ny = len(xs), len(ys)
    if use_ecc_fem_3d and getattr(info, "stories", None):
        t1_3d = info.stories[0]
        raw_cx: Dict[int, List[float]] = {ix: [] for ix in range(nx)}
        raw_cy: Dict[int, List[float]] = {iy: [] for iy in range(ny)}
        for ix in range(nx):
            for iy in range(ny):
                ax_lbl = make_column_axis_id(x_labels[ix], y_labels[iy])
                cb_c, ch_c = info.get_column_section_mm(t1_3d, ax_lbl)
                pl_c = resolve_column_placement(info, ax_lbl, cb_c, ch_c, use_eccentric=True)
                if col_active_3d.get((ix, iy), True):
                    raw_cx[ix].append(float(pl_c["x_center_m"]))
                    raw_cy[iy].append(float(pl_c["y_center_m"]))
        ortho_x = [
            round(sum(raw_cx[ix]) / len(raw_cx[ix]), 4) if raw_cx[ix] else float(xs[ix])
            for ix in range(nx)
        ]
        ortho_y = [
            round(sum(raw_cy[iy]) / len(raw_cy[iy]), 4) if raw_cy[iy] else float(ys[iy])
            for iy in range(ny)
        ]
        return {(ix, iy): (ortho_x[ix], ortho_y[iy]) for ix in range(nx) for iy in range(ny)}
    return {(ix, iy): (float(xs[ix]), float(ys[iy])) for ix in range(nx) for iy in range(ny)}
