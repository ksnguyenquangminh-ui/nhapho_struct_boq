"""
Mô hình chất Hoạt tải theo từng Ô sàn cho Khung không gian FEM 3D (chuẩn ETABS / TCVN 2737:2023):
- Mỗi ô sàn (s_idx, ix, iy) (gồm sàn chính, sân thượng, cầu thang, ban công, tải đặc biệt và sàn Tầng 1 trên đà kiềng nếu có)
  lưu sẵn hình học 3D (x0, y0, x1, y1, z) và phần tải hoạt tải truyền bảo toàn 100% xuống 4 dầm bao quanh / nút cột.
- Khi lắp ghép bất kỳ mẫu chất tải nào (Toàn phần, Cách ô lẻ/chẵn, Bàn cờ 3D 1/2, Cách tầng lẻ/chẵn, 2 ô kề gối giữa):
  chỉ cộng các ô sàn đang bật => KHÔNG BAO GIỜ lẫn tĩnh tải, KHÔNG BAO GIỜ sinh lực nút bù âm,
  và Sơ đồ Truyền tải 3D khớp chính xác 100% với tải nạp vào bộ giải FEM 3D.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Tuple

from core.analysis.load_transfer import BuildingLoadTransferReport
from core.analysis.load_transfer_geometry import (
    _find_supporting_grid_beam,
    _rect_overlap_area,
    _split_stairwell_region,
    prioritize_stair_dt_ct_targets,
    build_bay_subpanels,
    classify_and_split_panel,
)
from core.loads.dead_live_load import (
    SlabLayer,
    calc_slab_loads,
    calc_stairwell_plan_loads,
    resolve_finishing_layers_for_preset,
)
from models.project_model import ProjectInfo


@dataclass
class SlabLivePanel3D:
    story_index: int        # -1 = Sàn Tầng 1 trên Đà kiềng (cốt ±0.00); 0..N-1 = các tầng thân
    story_name: str
    ix: int                 # Chỉ số ô phương X (0..nx_spans-1)
    iy: int                 # Chỉ số ô phương Y (0..ny_spans-1); ban công dùng chỉ số ô kề sát
    bay_key: str
    sub_type: str           # "Sàn chính" | "Sân thượng" | "Cầu thang" | "Ban công" | "Sàn Tầng 1"
    x0: float
    y0: float
    x1: float
    y1: float
    z_m: float
    area_m2: float
    qk_kN_m2: float         # Cường độ hoạt tải tiêu chuẩn (kN/m²)
    qd_kN_m2: float         # Cường độ hoạt tải tính toán (kN/m², chưa nhân gamma_n)
    total_live_std_kN: float
    total_live_des_kN: float
    # Phần tải truyền từ RIÊNG ô sàn này xuống dầm & nút 3D (đơn vị kN/m, kN, kNm)
    beam_udls_des: Dict[str, float] = field(default_factory=dict)
    beam_udls_std: Dict[str, float] = field(default_factory=dict)
    beam_pts_des: Dict[str, List[Tuple[float, float]]] = field(default_factory=dict)
    beam_pts_std: Dict[str, List[Tuple[float, float]]] = field(default_factory=dict)
    nodal_fz_des: Dict[int, float] = field(default_factory=dict)   # dương = hướng xuống (-Z)
    nodal_fz_std: Dict[int, float] = field(default_factory=dict)
    nodal_mx_des: Dict[int, float] = field(default_factory=dict)   # mô-men công-xôn quanh trục X (ban công Y)
    nodal_mx_std: Dict[int, float] = field(default_factory=dict)
    nodal_my_des: Dict[int, float] = field(default_factory=dict)   # mô-men công-xôn quanh trục Y (ban công hông X)
    nodal_my_std: Dict[int, float] = field(default_factory=dict)
    is_balcony: bool = False


def _merge_pts_dict(
    dst: Dict[str, List[Tuple[float, float]]],
    mid: str,
    a_m: float,
    p_val: float,
) -> None:
    if abs(p_val) <= 1e-9:
        return
    lst = dst.setdefault(mid, [])
    for idx, (a0, p0) in enumerate(lst):
        if abs(a0 - a_m) <= 0.03:
            lst[idx] = (a0, p0 + p_val)
            return
    lst.append((round(float(a_m), 4), float(p_val)))


def build_3d_slab_live_panels(
    info: ProjectInfo,
    members: List[Any],
    nodes: List[Any],
    node_grid: Dict[Tuple[int, int, int], int],
    level_z: Dict[int, float],
    finishing_layers: List[SlabLayer] | None = None,
    lt_report: Optional[BuildingLoadTransferReport] = None,
    gamma_n: float = 1.0,
    udl_ht_2d: Optional[Dict[str, float]] = None,
    udl_ht_std_2d: Optional[Dict[str, float]] = None,
    tie_ids: Optional[List[str]] = None,
    has_neck: bool = False,
) -> List[SlabLivePanel3D]:
    """
    Xây dựng danh sách toàn bộ ô sàn mang hoạt tải trong không gian 3D và ánh xạ bảo toàn 100%
    phần hoạt tải của từng ô xuống đúng các thanh dầm 3D (DC, DD, DK) và nút cột 3D.
    """
    xs = list(info.grid.x_coords_m)
    ys = list(info.grid.y_coords_m)
    x_spans = list(info.grid.x_spans_m)
    y_spans = list(info.grid.y_spans_m)
    nx = len(xs)
    ny = len(ys)
    node_by_id = {n.id: n for n in nodes}

    # Lập bản đồ tra cứu nhanh thanh dầm 3D theo (level_idx, axis_dir, axis_idx, span_idx) -> (member_id, length_m, ni_id, nj_id)
    beam_3d_lookup: Dict[Tuple[int, str, int, int], Tuple[str, float, int, int]] = {}
    beam_len_map: Dict[str, float] = {}
    for m in members:
        if m.member_type != "beam":
            continue
        ni = node_by_id[m.node_i]
        nj = node_by_id[m.node_j]
        L_m = math.sqrt((nj.x_m - ni.x_m) ** 2 + (nj.y_m - ni.y_m) ** 2 + (nj.z_m - ni.z_m) ** 2)
        beam_len_map[m.id] = max(L_m, 1e-6)
        lvl = ni.level_idx
        d_u = str(getattr(m, "axis_dir", "X")).upper()
        if d_u == "X":
            iy_a = min(range(ny), key=lambda k: abs(ys[k] - ni.y_m))
            ix1 = min(range(nx), key=lambda k: abs(xs[k] - ni.x_m))
            ix2 = min(range(nx), key=lambda k: abs(xs[k] - nj.x_m))
            beam_3d_lookup[(lvl, "X", iy_a, min(ix1, ix2))] = (m.id, beam_len_map[m.id], m.node_i, m.node_j)
        else:
            ix_a = min(range(nx), key=lambda k: abs(xs[k] - ni.x_m))
            iy1 = min(range(ny), key=lambda k: abs(ys[k] - ni.y_m))
            iy2 = min(range(ny), key=lambda k: abs(ys[k] - nj.y_m))
            beam_3d_lookup[(lvl, "Y", ix_a, min(iy1, iy2))] = (m.id, beam_len_map[m.id], m.node_i, m.node_j)

    # Trích cường độ hoạt tải chuẩn từ lt_report.slab_items (đồng bộ 100% Tab 2)
    lt_slab_map: Dict[Tuple[int, str, str], Any] = {}
    if lt_report is not None:
        for sl_it in lt_report.slab_items:
            key = (int(sl_it.story_index), str(sl_it.bay_key), str(sl_it.sub_type))
            lt_slab_map[key] = sl_it

    # Gom tải trọng đặc biệt có hoạt tải (gồm cả Thang máy từ get_effective_special_loads)
    spec_live_by_bay: Dict[Tuple[int, str], Tuple[float, float]] = {}
    for sp_l in info.get_effective_special_loads():
        qk_v = max(0.0, float(getattr(sp_l, "qk_kN", 0.0) or 0.0))
        if qk_v <= 1e-9:
            continue
        gf_q = float(getattr(sp_l, "gamma_f_q", 1.3) or 1.3)
        k_sp = (int(sp_l.story_index), str(sp_l.bay_key))
        prev_s, prev_d = spec_live_by_bay.get(k_sp, (0.0, 0.0))
        spec_live_by_bay[k_sp] = (prev_s + qk_v, prev_d + qk_v * gf_q)

    custom_presets = getattr(info, "finishing_presets", None) or {}
    panels: List[SlabLivePanel3D] = []

    # -------------------------------------------------------------------------
    # A. CÁC TẦNG THÂN (s_idx = 0..N-1, tương ứng level = s_idx + 1)
    # -------------------------------------------------------------------------
    for s_idx, story in enumerate(info.stories):
        lvl = s_idx + 1
        z_m = float(level_z.get(lvl, 0.0))
        grid_beam_by_id = {b.beam_id: b for b in story.beams if not b.is_secondary}
        dp_by_id = {b.beam_id: b for b in story.beams if b.is_secondary and b.active}

        # Map story.beam_id ("BX-...", "BY-...") -> (m3d_id, L_m, ni, nj) từ tọa độ (x1_m, y1_m, x2_m, y2_m)
        edge_to_3d: Dict[str, Tuple[str, float, int, int]] = {}
        for bid, bm in grid_beam_by_id.items():
            if not bm.active:
                continue
            is_x = abs(float(bm.y2_m) - float(bm.y1_m)) <= abs(float(bm.x2_m) - float(bm.x1_m))
            if is_x:
                iy_a = min(range(ny), key=lambda k: abs(ys[k] - 0.5 * (float(bm.y1_m) + float(bm.y2_m))))
                ix1 = min(range(nx), key=lambda k: abs(xs[k] - float(bm.x1_m)))
                ix2 = min(range(nx), key=lambda k: abs(xs[k] - float(bm.x2_m)))
                entry = beam_3d_lookup.get((lvl, "X", iy_a, min(ix1, ix2)))
            else:
                ix_a = min(range(nx), key=lambda k: abs(xs[k] - 0.5 * (float(bm.x1_m) + float(bm.x2_m))))
                iy1 = min(range(ny), key=lambda k: abs(ys[k] - float(bm.y1_m)))
                iy2 = min(range(ny), key=lambda k: abs(ys[k] - float(bm.y2_m)))
                entry = beam_3d_lookup.get((lvl, "Y", ix_a, min(iy1, iy2)))
            if entry is not None:
                edge_to_3d[bid] = entry

        active_all_edges = set(edge_to_3d.keys()) | set(dp_by_id.keys())

        def _distribute_force_to_edge(
            panel_obj: SlabLivePanel3D,
            eid: str,
            q_std_kN: float,
            q_des_kN: float,
            corner_nids: List[int],
        ) -> None:
            if q_std_kN <= 1e-12 and q_des_kN <= 1e-12:
                return
            if eid in edge_to_3d:
                m3_id, L_m, _, _ = edge_to_3d[eid]
                panel_obj.beam_udls_std[m3_id] = panel_obj.beam_udls_std.get(m3_id, 0.0) + q_std_kN / L_m
                panel_obj.beam_udls_des[m3_id] = panel_obj.beam_udls_des.get(m3_id, 0.0) + q_des_kN / L_m
                return
            if eid in dp_by_id:
                dp = dp_by_id[eid]
                # Truyền phản lực 2 đầu dầm phụ DP (50% - 50%) làm tải tập trung lên 2 dầm chính đỡ nó
                sup_hits: List[Tuple[str, float]] = []
                for px, py in ((float(dp.x1_m), float(dp.y1_m)), (float(dp.x2_m), float(dp.y2_m))):
                    sup_id, _ = _find_supporting_grid_beam(px, py, info, set(edge_to_3d.keys()))
                    if sup_id and sup_id in edge_to_3d:
                        m3_id, L_m, ni_id, nj_id = edge_to_3d[sup_id]
                        ni_n = node_by_id[ni_id]
                        nj_n = node_by_id[nj_id]
                        # Chiếu tọa độ điểm gối lên trục thanh 3D từ node_i -> node_j
                        dx, dy = nj_n.x_m - ni_n.x_m, nj_n.y_m - ni_n.y_m
                        a_proj = ((px - ni_n.x_m) * dx + (py - ni_n.y_m) * dy) / max(L_m, 1e-6)
                        a_proj = max(0.0, min(L_m, a_proj))
                        sup_hits.append((m3_id, a_proj))
                if sup_hits:
                    share = 1.0 / float(len(sup_hits))
                    for m3_id, a_proj in sup_hits:
                        _merge_pts_dict(panel_obj.beam_pts_std, m3_id, a_proj, q_std_kN * share)
                        _merge_pts_dict(panel_obj.beam_pts_des, m3_id, a_proj, q_des_kN * share)
                    return
            # Fallback bảo toàn lực về 4 nút góc ô sàn nếu không có dầm đỡ bật
            share_c = 1.0 / max(len(corner_nids), 1)
            for cn in corner_nids:
                panel_obj.nodal_fz_std[cn] = panel_obj.nodal_fz_std.get(cn, 0.0) + q_std_kN * share_c
                panel_obj.nodal_fz_des[cn] = panel_obj.nodal_fz_des.get(cn, 0.0) + q_des_kN * share_c

        for ix, lx in enumerate(x_spans):
            for iy, ly in enumerate(y_spans):
                bay_key = f"{ix}-{iy}"
                mode = info.get_bay_mode(story, ix, iy)
                sw_rect = info.get_stairwell_rect_in_bay(s_idx, ix, iy)
                if mode == "Trống" and sw_rect is None:
                    continue

                area = lx * ly
                sw_area = 0.0
                if sw_rect is not None:
                    sx0, sy0, sx1, sy1 = sw_rect
                    sw_area = max(0.0, (sx1 - sx0) * (sy1 - sy0))
                ev_void_rect = info.get_elevator_void_rect_in_bay(s_idx, ix, iy)
                ev_void_area = 0.0
                if ev_void_rect is not None:
                    ex0_v, ey0_v, ex1_v, ey1_v = ev_void_rect
                    raw_ev_a = max(0.0, (ex1_v - ex0_v) * (ey1_v - ey0_v))
                    ov_sw_ev = (
                        _rect_overlap_area(ex0_v, ey0_v, ex1_v, ey1_v, sw_rect[0], sw_rect[1], sw_rect[2], sw_rect[3])
                        if sw_rect is not None
                        else 0.0
                    )
                    ev_void_area = max(0.0, raw_ev_a - ov_sw_ev)
                gt_void_3d = sum(
                    max(0.0, float(op.get("width_m", 0.0) or 0.0)) * max(0.0, float(op.get("length_m", 0.0) or 0.0))
                    for op in (getattr(story, "slab_openings", None) or [])
                    if isinstance(op, dict) and str(op.get("bay_key", "")) == bay_key
                )
                _base_rem_3d = 0.0 if mode in ("Trống", "Cầu thang") else max(0.0, area - sw_area - ev_void_area)
                rem_slab_area = max(0.0, _base_rem_3d - gt_void_3d)
                _gt_scale_3d = (rem_slab_area / _base_rem_3d) if _base_rem_3d > 1e-6 else 0.0
                subpanels = build_bay_subpanels(info, story, ix, iy)
                corner_nids = [
                    node_grid[(lvl, cx_i, cy_i)]
                    for cx_i in (ix, ix + 1)
                    for cy_i in (iy, iy + 1)
                ]

                panel_obj = SlabLivePanel3D(
                    story_index=s_idx,
                    story_name=story.name,
                    ix=ix,
                    iy=iy,
                    bay_key=bay_key,
                    sub_type=("Cầu thang" if rem_slab_area <= 1e-6 else mode),
                    x0=float(xs[ix]),
                    y0=float(ys[iy]),
                    x1=float(xs[ix + 1]),
                    y1=float(ys[iy + 1]),
                    z_m=z_m,
                    area_m2=round(sw_area + rem_slab_area, 3),
                    qk_kN_m2=0.0,
                    qd_kN_m2=0.0,
                    total_live_std_kN=0.0,
                    total_live_des_kN=0.0,
                )

                # 1. Phần Cầu thang trong ô (nếu có)
                if sw_rect is not None and sw_area > 1e-6:
                    sx0, sy0, sx1, sy1 = sw_rect
                    sw_lx = max(0.0, sx1 - sx0)
                    sw_ly = max(0.0, sy1 - sy0)
                    sw_dir_cur = str(info.stairwell.span_direction or "Y").upper()
                    sw_type_cur = str(getattr(info.stairwell, "stair_type_code", "2_ve_chu_U") or "2_ve_chu_U")
                    sw_dcn_span = sw_lx if sw_dir_cur == "Y" else sw_ly
                    lt_st = lt_slab_map.get((s_idx, bay_key, "Cầu thang"))
                    if lt_st is not None:
                        st_qk = float(lt_st.qk_kN_m2)
                        st_qd = float(lt_st.qd_kN_m2) / max(gamma_n, 1e-6)
                    else:
                        st_ld = calc_stairwell_plan_loads(
                            story.height_m, info.stairwell, finishing_layers,
                            well_area_m2=sw_area, well_span_dcn_m=sw_dcn_span,
                        )
                        st_qk = float(st_ld["qk"])
                        st_qd = float(st_ld["qd"])
                    p_st_std = st_qk * sw_area
                    p_st_des = st_qd * sw_area
                    panel_obj.total_live_std_kN += p_st_std
                    panel_obj.total_live_des_kN += p_st_des

                    for sp in subpanels:
                        ov_a = _rect_overlap_area(sp["x0"], sp["y0"], sp["x1"], sp["y1"], sx0, sy0, sx1, sy1)
                        if ov_a <= 1e-9:
                            continue
                        _, a_b, a_t, a_l, a_r = _split_stairwell_region(
                            sp["lx_m"], sp["ly_m"], ov_a,
                            bot_ok=(sp["bot_id"] in active_all_edges),
                            top_ok=(sp["top_id"] in active_all_edges),
                            left_ok=(sp["left_id"] in active_all_edges),
                            right_ok=(sp["right_id"] in active_all_edges),
                            span_direction=info.stairwell.span_direction,
                            stair_type_code=sw_type_cur,
                        )
                        _prio_t = prioritize_stair_dt_ct_targets(
                            story,
                            sw_rect,
                            active_all_edges,
                            [(sp["bot_id"], a_b, "X"), (sp["top_id"], a_t, "X"), (sp["left_id"], a_l, "Y"), (sp["right_id"], a_r, "Y")],
                            landing_dt_beam_id=str(getattr(info.stairwell, "landing_dt_beam_id", "") or ""),
                            foot_ct_beam_id=str(getattr(info.stairwell, "foot_ct_beam_id", "") or ""),
                        )
                        targets = [(eid, sub_a) for eid, sub_a, _ in _prio_t]
                        if any(sub_a > 1e-9 for _, sub_a in targets):
                            for eid, sub_a in targets:
                                if sub_a > 1e-9:
                                    frac = sub_a / sw_area
                                    _distribute_force_to_edge(panel_obj, eid, p_st_std * frac, p_st_des * frac, corner_nids)
                        else:
                            frac = ov_a / sw_area
                            for cn in corner_nids:
                                panel_obj.nodal_fz_std[cn] = panel_obj.nodal_fz_std.get(cn, 0.0) + 0.25 * p_st_std * frac
                                panel_obj.nodal_fz_des[cn] = panel_obj.nodal_fz_des.get(cn, 0.0) + 0.25 * p_st_des * frac

                # 2. Phần Ô sàn chính / Sân thượng
                if rem_slab_area > 1e-6:
                    lt_sl = lt_slab_map.get((s_idx, bay_key, mode))
                    if lt_sl is not None:
                        sl_qk = float(lt_sl.qk_kN_m2)
                        sl_qd = float(lt_sl.qd_kN_m2) / max(gamma_n, 1e-6)
                    else:
                        hs_mm = info.get_bay_thickness_mm(story, ix, iy)
                        bay_cfg = info.get_bay_load_config(story, bay_key)
                        p_fin = resolve_finishing_layers_for_preset(
                            bay_cfg.finishing_preset, custom_presets=custom_presets, fallback_layers=finishing_layers
                        )
                        eff_u = bay_cfg.usage_code if bay_cfg.usage_code else ("I1_SAN_THUONG" if mode == "Sân thượng" else story.usage)
                        qk_ov = bay_cfg.qk_override_kN_m2 if bay_cfg.qk_override_kN_m2 >= 0.0 else None
                        sl_d = calc_slab_loads(hs_mm, eff_u, p_fin, qk_override_kN_m2=qk_ov)
                        sl_qk = float(sl_d["qk"])
                        sl_qd = float(sl_d["qd"])

                    p_sl_std = sl_qk * rem_slab_area
                    p_sl_des = sl_qd * rem_slab_area
                    panel_obj.total_live_std_kN += p_sl_std
                    panel_obj.total_live_des_kN += p_sl_des

                    for sp in subpanels:
                        ov_a = (
                            _rect_overlap_area(sp["x0"], sp["y0"], sp["x1"], sp["y1"], sw_rect[0], sw_rect[1], sw_rect[2], sw_rect[3])
                            if sw_rect is not None
                            else 0.0
                        )
                        ov_ev = (
                            _rect_overlap_area(
                                sp["x0"], sp["y0"], sp["x1"], sp["y1"],
                                ev_void_rect[0], ev_void_rect[1], ev_void_rect[2], ev_void_rect[3],
                            )
                            if ev_void_rect is not None
                            else 0.0
                        )
                        if sw_rect is not None and ev_void_rect is not None:
                            ix_lo = max(sp["x0"], sw_rect[0], ev_void_rect[0])
                            iy_lo = max(sp["y0"], sw_rect[1], ev_void_rect[1])
                            ix_hi = min(sp["x1"], sw_rect[2], ev_void_rect[2])
                            iy_hi = min(sp["y1"], sw_rect[3], ev_void_rect[3])
                            ov_ev = max(0.0, ov_ev - max(0.0, ix_hi - ix_lo) * max(0.0, iy_hi - iy_lo))
                        sp_rem_a = max(0.0, sp["area_m2"] - ov_a - ov_ev) * _gt_scale_3d
                        if sp_rem_a <= 1e-9:
                            continue
                        _, a_bot, a_top, a_left, a_right = classify_and_split_panel(
                            sp["lx_m"], sp["ly_m"],
                            bot_ok=(sp["bot_id"] in active_all_edges),
                            top_ok=(sp["top_id"] in active_all_edges),
                            left_ok=(sp["left_id"] in active_all_edges),
                            right_ok=(sp["right_id"] in active_all_edges),
                        )
                        sp_tot_a = a_bot + a_top + a_left + a_right
                        if sp_tot_a > 1e-9:
                            sc = sp_rem_a / sp_tot_a
                            for eid, sub_a in (
                                (sp["bot_id"], a_bot * sc),
                                (sp["top_id"], a_top * sc),
                                (sp["left_id"], a_left * sc),
                                (sp["right_id"], a_right * sc),
                            ):
                                if sub_a > 1e-9:
                                    frac = sub_a / rem_slab_area
                                    _distribute_force_to_edge(panel_obj, eid, p_sl_std * frac, p_sl_des * frac, corner_nids)
                        else:
                            frac = sp_rem_a / rem_slab_area
                            for cn in corner_nids:
                                panel_obj.nodal_fz_std[cn] = panel_obj.nodal_fz_std.get(cn, 0.0) + 0.25 * p_sl_std * frac
                                panel_obj.nodal_fz_des[cn] = panel_obj.nodal_fz_des.get(cn, 0.0) + 0.25 * p_sl_des * frac

                # 3. Tải đặc biệt có hoạt tải trên ô này (VD: tải treo thang máy ở tầng đỉnh)
                sp_q_std, sp_q_des = spec_live_by_bay.get((s_idx, bay_key), (0.0, 0.0))
                if sp_q_std > 1e-9 or sp_q_des > 1e-9:
                    panel_obj.total_live_std_kN += sp_q_std
                    panel_obj.total_live_des_kN += sp_q_des
                    # Truyền đều theo 4 cạnh chính của ô lưới (giống load_transfer)
                    bay_grid_edges = []
                    for d_u, a_i, sp_i in (("X", iy, ix), ("X", iy + 1, ix), ("Y", ix, iy), ("Y", ix + 1, iy)):
                        entry = beam_3d_lookup.get((lvl, d_u, a_i, sp_i))
                        if entry is not None:
                            bay_grid_edges.append(entry)
                    if bay_grid_edges:
                        sh = 1.0 / float(len(bay_grid_edges))
                        for m3_id, L_m, _, _ in bay_grid_edges:
                            panel_obj.beam_udls_std[m3_id] = panel_obj.beam_udls_std.get(m3_id, 0.0) + (sp_q_std * sh) / L_m
                            panel_obj.beam_udls_des[m3_id] = panel_obj.beam_udls_des.get(m3_id, 0.0) + (sp_q_des * sh) / L_m
                    else:
                        for cn in corner_nids:
                            panel_obj.nodal_fz_std[cn] = panel_obj.nodal_fz_std.get(cn, 0.0) + 0.25 * sp_q_std
                            panel_obj.nodal_fz_des[cn] = panel_obj.nodal_fz_des.get(cn, 0.0) + 0.25 * sp_q_des

                if panel_obj.total_live_des_kN > 1e-6 and panel_obj.area_m2 > 1e-6:
                    panel_obj.qk_kN_m2 = round(panel_obj.total_live_std_kN / panel_obj.area_m2, 3)
                    panel_obj.qd_kN_m2 = round(panel_obj.total_live_des_kN / panel_obj.area_m2, 3)
                    panels.append(panel_obj)

        # 4. Ban công mặt tiền & mặt hậu (từng nhịp X)
        bc_defs = []
        if float(getattr(story, "front_cantilever_m", 0.0) or 0.0) > 1e-4:
            bc_defs.append(("BC-FRONT", float(story.front_cantilever_m), int(getattr(story, "front_cantilever_h_mm", info.preliminary.slab_h_mm)), 0, 0, +1.0))
        if float(getattr(story, "rear_cantilever_m", 0.0) or 0.0) > 1e-4:
            bc_defs.append(("BC-REAR", float(story.rear_cantilever_m), int(getattr(story, "rear_cantilever_h_mm", info.preliminary.slab_h_mm)), ny - 1, max(0, len(y_spans) - 1), -1.0))

        for bc_key, bc_len, bc_h, y_edge_idx, iy_adj, mom_sign in bc_defs:
            lt_bc = lt_slab_map.get((s_idx, bc_key, "Ban công"))
            if lt_bc is not None:
                bc_qk = float(lt_bc.qk_kN_m2)
                bc_qd = float(lt_bc.qd_kN_m2) / max(gamma_n, 1e-6)
            else:
                bc_cfg = info.get_bay_load_config(story, bc_key)
                bc_fin = resolve_finishing_layers_for_preset(
                    bc_cfg.finishing_preset, custom_presets=custom_presets, fallback_layers=finishing_layers
                )
                eff_u_bc = bc_cfg.usage_code if bc_cfg.usage_code else "H_BAN_CONG"
                qk_ov_bc = bc_cfg.qk_override_kN_m2 if bc_cfg.qk_override_kN_m2 >= 0.0 else None
                bc_sl = calc_slab_loads(bc_h, eff_u_bc, bc_fin, qk_override_kN_m2=qk_ov_bc)
                bc_qk = float(bc_sl["qk"])
                bc_qd = float(bc_sl["qd"])

            y0_bc = -bc_len if y_edge_idx == 0 else float(ys[-1])
            y1_bc = 0.0 if y_edge_idx == 0 else float(ys[-1]) + bc_len
            for ix, lx in enumerate(x_spans):
                bc_area = lx * bc_len
                p_bc_std = bc_qk * bc_area
                p_bc_des = bc_qd * bc_area
                bc_panel = SlabLivePanel3D(
                    story_index=s_idx,
                    story_name=story.name,
                    ix=ix,
                    iy=iy_adj,
                    bay_key=f"{bc_key}-{ix}",
                    sub_type="Ban công",
                    x0=float(xs[ix]),
                    y0=y0_bc,
                    x1=float(xs[ix + 1]),
                    y1=y1_bc,
                    z_m=z_m,
                    area_m2=round(bc_area, 3),
                    qk_kN_m2=round(bc_qk, 3),
                    qd_kN_m2=round(bc_qd, 3),
                    total_live_std_kN=p_bc_std,
                    total_live_des_kN=p_bc_des,
                    is_balcony=True,
                )
                edge_entry = beam_3d_lookup.get((lvl, "X", y_edge_idx, ix))
                n_left = node_grid[(lvl, ix, y_edge_idx)]
                n_right = node_grid[(lvl, ix + 1, y_edge_idx)]
                if edge_entry is not None:
                    m3_id, L_m, _, _ = edge_entry
                    bc_panel.beam_udls_std[m3_id] = p_bc_std / L_m
                    bc_panel.beam_udls_des[m3_id] = p_bc_des / L_m
                else:
                    bc_panel.nodal_fz_std[n_left] = 0.5 * p_bc_std
                    bc_panel.nodal_fz_std[n_right] = 0.5 * p_bc_std
                    bc_panel.nodal_fz_des[n_left] = 0.5 * p_bc_des
                    bc_panel.nodal_fz_des[n_right] = 0.5 * p_bc_des
                # Mô-men công-xôn ban công chia đều về 2 nút cột biên của nhịp X
                m_std_half = mom_sign * (0.5 * p_bc_std * (0.5 * bc_len))
                m_des_half = mom_sign * (0.5 * p_bc_des * (0.5 * bc_len))
                bc_panel.nodal_mx_std[n_left] = m_std_half
                bc_panel.nodal_mx_std[n_right] = m_std_half
                bc_panel.nodal_mx_des[n_left] = m_des_half
                bc_panel.nodal_mx_des[n_right] = m_des_half
                panels.append(bc_panel)

        # 4b. Ban công hông trái & hông phải (lô góc — từng nhịp Y)
        bc_side_3d = []
        _lc_3 = float(getattr(story, "left_cantilever_m", 0.0) or 0.0)
        _rc_3 = float(getattr(story, "right_cantilever_m", 0.0) or 0.0)
        if _lc_3 > 1e-4:
            bc_side_3d.append(("BC-LEFT", _lc_3, int(getattr(story, "left_cantilever_h_mm", info.preliminary.slab_h_mm)), 0, 0, -1.0))
        if _rc_3 > 1e-4:
            bc_side_3d.append(("BC-RIGHT", _rc_3, int(getattr(story, "right_cantilever_h_mm", info.preliminary.slab_h_mm)), nx - 1, max(0, len(x_spans) - 1), +1.0))

        for bc_key, bc_len, bc_h, x_edge_idx, ix_adj, mom_sign_y in bc_side_3d:
            lt_bc = lt_slab_map.get((s_idx, bc_key, "Ban công"))
            if lt_bc is not None:
                bc_qk = float(lt_bc.qk_kN_m2)
                bc_qd = float(lt_bc.qd_kN_m2) / max(gamma_n, 1e-6)
            else:
                bc_cfg = info.get_bay_load_config(story, bc_key)
                bc_fin = resolve_finishing_layers_for_preset(
                    bc_cfg.finishing_preset, custom_presets=custom_presets, fallback_layers=finishing_layers
                )
                eff_u_bc = bc_cfg.usage_code if bc_cfg.usage_code else "A1_BAN_CONG"
                qk_ov_bc = bc_cfg.qk_override_kN_m2 if bc_cfg.qk_override_kN_m2 >= 0.0 else None
                bc_sl = calc_slab_loads(bc_h, eff_u_bc, bc_fin, qk_override_kN_m2=qk_ov_bc)
                bc_qk = float(bc_sl["qk"])
                bc_qd = float(bc_sl["qd"])

            x0_bc = -bc_len if x_edge_idx == 0 else float(xs[-1])
            x1_bc = 0.0 if x_edge_idx == 0 else float(xs[-1]) + bc_len
            for iy_s, ly_s in enumerate(y_spans):
                bc_area = ly_s * bc_len
                p_bc_std = bc_qk * bc_area
                p_bc_des = bc_qd * bc_area
                bc_panel = SlabLivePanel3D(
                    story_index=s_idx,
                    story_name=story.name,
                    ix=ix_adj,
                    iy=iy_s,
                    bay_key=f"{bc_key}-{iy_s}",
                    sub_type="Ban công",
                    x0=x0_bc,
                    y0=float(ys[iy_s]),
                    x1=x1_bc,
                    y1=float(ys[iy_s + 1]),
                    z_m=z_m,
                    area_m2=round(bc_area, 3),
                    qk_kN_m2=round(bc_qk, 3),
                    qd_kN_m2=round(bc_qd, 3),
                    total_live_std_kN=p_bc_std,
                    total_live_des_kN=p_bc_des,
                    is_balcony=True,
                )
                edge_entry = beam_3d_lookup.get((lvl, "Y", x_edge_idx, iy_s))
                n_bot = node_grid[(lvl, x_edge_idx, iy_s)]
                n_top = node_grid[(lvl, x_edge_idx, iy_s + 1)]
                if edge_entry is not None:
                    m3_id, L_m, _, _ = edge_entry
                    bc_panel.beam_udls_std[m3_id] = p_bc_std / L_m
                    bc_panel.beam_udls_des[m3_id] = p_bc_des / L_m
                else:
                    bc_panel.nodal_fz_std[n_bot] = 0.5 * p_bc_std
                    bc_panel.nodal_fz_std[n_top] = 0.5 * p_bc_std
                    bc_panel.nodal_fz_des[n_bot] = 0.5 * p_bc_des
                    bc_panel.nodal_fz_des[n_top] = 0.5 * p_bc_des
                m_std_half = mom_sign_y * (0.5 * p_bc_std * (0.5 * bc_len))
                m_des_half = mom_sign_y * (0.5 * p_bc_des * (0.5 * bc_len))
                bc_panel.nodal_my_std[n_bot] = m_std_half
                bc_panel.nodal_my_std[n_top] = m_std_half
                bc_panel.nodal_my_des[n_bot] = m_des_half
                bc_panel.nodal_my_des[n_top] = m_des_half
                panels.append(bc_panel)

    # -------------------------------------------------------------------------
    # B. SÀN TẦNG 1 TRÊN HỆ ĐÀ KIỀNG (cốt ±0.00, s_idx = -1, chỉ khi có cổ móng & đà kiềng mang hoạt tải)
    # -------------------------------------------------------------------------
    if has_neck and tie_ids and udl_ht_2d:
        tot_dk_ht_des = sum(float(udl_ht_2d.get(tid, 0.0) or 0.0) * beam_len_map.get(tid, 0.0) for tid in tie_ids)
        if tot_dk_ht_des > 1e-4:
            # Lấy cường độ hoạt tải Sàn Tầng 1 từ cấu hình sàn Tầng 1 (hoặc suy ra theo diện tích mặt bằng)
            try:
                from ui.components.p1_ground_slab import get_or_sync_ground_slab
                gcfg = get_or_sync_ground_slab(info)
            except Exception:
                gcfg = {}
            t1_story = info.stories[0] if info.stories else None
            t1_usage = t1_story.usage if t1_story is not None else "A1_PHONG_O"
            sl_t1_def = calc_slab_loads(120, t1_usage, finishing_layers)
            q_t1_qk = float(sl_t1_def["qk"])
            q_t1_qd = float(sl_t1_def["qd"])

            for ix, lx in enumerate(x_spans):
                for iy, ly in enumerate(y_spans):
                    b_key = f"{ix}-{iy}"
                    b_mode = (gcfg.get("bay_modes") or {}).get(b_key, "Sàn chính") if isinstance(gcfg, dict) else "Sàn chính"
                    if b_mode == "Trống":
                        continue
                    area_g = lx * ly
                    p_g_std = q_t1_qk * area_g
                    p_g_des = q_t1_qd * area_g
                    e_bot = beam_3d_lookup.get((0, "X", iy, ix))
                    e_top = beam_3d_lookup.get((0, "X", iy + 1, ix))
                    e_left = beam_3d_lookup.get((0, "Y", ix, iy))
                    e_right = beam_3d_lookup.get((0, "Y", ix + 1, iy))
                    _, a_b, a_t, a_l, a_r = classify_and_split_panel(
                        lx, ly,
                        bot_ok=(e_bot is not None),
                        top_ok=(e_top is not None),
                        left_ok=(e_left is not None),
                        right_ok=(e_right is not None),
                    )
                    tot_a_g = a_b + a_t + a_l + a_r
                    if tot_a_g <= 1e-9:
                        continue
                    g_panel = SlabLivePanel3D(
                        story_index=-1,
                        story_name="Sàn Tầng 1 (±0.00)",
                        ix=ix,
                        iy=iy,
                        bay_key=f"G-{ix}-{iy}",
                        sub_type="Sàn Tầng 1",
                        x0=float(xs[ix]),
                        y0=float(ys[iy]),
                        x1=float(xs[ix + 1]),
                        y1=float(ys[iy + 1]),
                        z_m=0.0,
                        area_m2=round(area_g, 3),
                        qk_kN_m2=round(q_t1_qk, 3),
                        qd_kN_m2=round(q_t1_qd, 3),
                        total_live_std_kN=p_g_std,
                        total_live_des_kN=p_g_des,
                    )
                    for entry, sub_a in ((e_bot, a_b), (e_top, a_t), (e_left, a_l), (e_right, a_r)):
                        if entry is not None and sub_a > 1e-9:
                            m3_id, L_m, _, _ = entry
                            frac = sub_a / tot_a_g
                            g_panel.beam_udls_std[m3_id] = g_panel.beam_udls_std.get(m3_id, 0.0) + (p_g_std * frac) / L_m
                            g_panel.beam_udls_des[m3_id] = g_panel.beam_udls_des.get(m3_id, 0.0) + (p_g_des * frac) / L_m
                    panels.append(g_panel)

    # -------------------------------------------------------------------------
    # C. HOẠT TẢI TẬP TRUNG CỘT CẤY / DẦM CHUYỂN (planted_columns)
    #    Bảo toàn 100% lực tập trung hoạt tải cột cấy truyền lên dầm chuyển trong FEM 3D
    # -------------------------------------------------------------------------
    planted_list = getattr(info, "planted_columns", None) or []
    if planted_list:
        node_by_id_loc = {n.id: n for n in nodes}
        x_lbls_pc = list(info.grid.x_labels)
        y_lbls_pc = list(info.grid.y_labels)
        for pc in planted_list:
            if not bool(getattr(pc, "enabled", True)):
                continue
            p_geom = info.get_planted_column_geometry(pc) if hasattr(info, "get_planted_column_geometry") else None
            if not p_geom:
                continue
            p_ld = info.calc_planted_column_base_loads(pc) if hasattr(info, "calc_planted_column_base_loads") else None
            if not p_ld:
                continue
            q_std_pc = max(0.0, float(p_ld.get("q_std_kN", 0.0) or 0.0))
            q_des_raw = max(0.0, float(p_ld.get("q_des_kN", 0.0) or 0.0))
            if q_std_pc <= 1e-6 and q_des_raw <= 1e-6:
                continue
            # calc_planted_column_base_loads luôn trả tải chưa nhân gamma_n (combo_defs 3D sẽ nhân gamma_n đúng 1 lần)
            q_des_pc = q_des_raw

            tr_s_idx = int(p_geom.get("transfer_s_idx", getattr(pc, "transfer_story_index", 0)) or 0)
            a_m_pc = float(p_geom.get("a_m", 0.0) or 0.0)
            b_dir_pc = str(getattr(pc, "beam_direction", "X") or "X").upper()
            ax_lbl_pc = str(getattr(pc, "axis_label", "") or "")
            sp_idx_pc = int(getattr(pc, "span_index", 0) or 0)
            if b_dir_pc == "X":
                ax_idx_pc = y_lbls_pc.index(ax_lbl_pc) if ax_lbl_pc in y_lbls_pc else 0
            else:
                ax_idx_pc = x_lbls_pc.index(ax_lbl_pc) if ax_lbl_pc in x_lbls_pc else 0

            entry_pc = beam_3d_lookup.get((tr_s_idx + 1, b_dir_pc, ax_idx_pc, sp_idx_pc))
            if entry_pc is None:
                continue
            m3_id_pc, L_m_pc, ni_id_pc, nj_id_pc = entry_pc
            ni_n = node_by_id_loc.get(ni_id_pc)
            nj_n = node_by_id_loc.get(nj_id_pc)
            frac_pc = max(0.0, min(1.0, a_m_pc / max(L_m_pc, 1e-6)))
            px_pc = float(ni_n.x_m + frac_pc * (nj_n.x_m - ni_n.x_m)) if (ni_n and nj_n) else 0.0
            py_pc = float(ni_n.y_m + frac_pc * (nj_n.y_m - ni_n.y_m)) if (ni_n and nj_n) else 0.0
            z_pc = float(ni_n.z_m) if ni_n else float(level_z.get(tr_s_idx + 1, 0.0))
            ix_pc = min(max(0, sp_idx_pc if b_dir_pc == "X" else min(ax_idx_pc, len(x_spans) - 1)), len(x_spans) - 1)
            iy_pc = min(max(0, sp_idx_pc if b_dir_pc == "Y" else min(ax_idx_pc, len(y_spans) - 1)), len(y_spans) - 1)
            st_nm_pc = info.stories[tr_s_idx].name if 0 <= tr_s_idx < len(info.stories) else f"Tầng {tr_s_idx + 1}"
            pc_panel = SlabLivePanel3D(
                story_index=tr_s_idx,
                story_name=st_nm_pc,
                ix=ix_pc,
                iy=iy_pc,
                bay_key=f"PC-{getattr(pc, 'col_id', 'CC')}",
                sub_type="Cột cấy",
                x0=round(px_pc - 0.25, 3),
                y0=round(py_pc - 0.25, 3),
                x1=round(px_pc + 0.25, 3),
                y1=round(py_pc + 0.25, 3),
                z_m=z_pc,
                area_m2=0.25,
                qk_kN_m2=round(q_std_pc / 0.25, 2),
                qd_kN_m2=round(q_des_pc / 0.25, 2),
                total_live_std_kN=q_std_pc,
                total_live_des_kN=q_des_pc,
                beam_pts_des={m3_id_pc: [(round(a_m_pc, 4), q_des_pc)]},
                beam_pts_std={m3_id_pc: [(round(a_m_pc, 4), q_std_pc)]},
            )
            panels.append(pc_panel)

    return panels


def assemble_3d_live_pattern(
    panels: List[SlabLivePanel3D],
    nodes: List[Any],
    beam_ids_all: List[str],
    panel_pred: Optional[Callable[[SlabLivePanel3D], bool]] = None,
    std_mode: bool = False,
    scale: float = 1.0,
) -> Tuple[
    Dict[str, float],
    Dict[str, List[Tuple[float, float]]],
    Dict[int, Tuple[float, float, float, float, float, float]],
    List[Dict[str, Any]],
]:
    """
    Lắp ghép đồng bộ tải phân bố trên dầm, tải tập trung DP, tải nút (nếu có) và danh sách ô sàn đang bật
    từ tập ô sàn thỏa mãn `panel_pred`. Đảm bảo 100% bảo toàn lực và đồng nhất Sơ đồ ↔ Bộ giải FEM 3D.
    """
    udls: Dict[str, float] = {mid: 0.0 for mid in beam_ids_all}
    pts: Dict[str, List[Tuple[float, float]]] = {}
    nodal_fz: Dict[int, float] = {n.id: 0.0 for n in nodes}
    nodal_mx: Dict[int, float] = {n.id: 0.0 for n in nodes}
    nodal_my: Dict[int, float] = {n.id: 0.0 for n in nodes}
    active_panels_vis: List[Dict[str, Any]] = []

    for p in panels:
        if panel_pred is not None and not panel_pred(p):
            continue
        u_src = p.beam_udls_std if std_mode else p.beam_udls_des
        p_src = p.beam_pts_std if std_mode else p.beam_pts_des
        fz_src = p.nodal_fz_std if std_mode else p.nodal_fz_des
        mx_src = p.nodal_mx_std if std_mode else p.nodal_mx_des
        my_src = p.nodal_my_std if std_mode else p.nodal_my_des

        for mid, w in u_src.items():
            if mid in udls:
                udls[mid] += float(w) * scale
        for mid, plist in p_src.items():
            for a_m, pv in plist:
                _merge_pts_dict(pts, mid, a_m, float(pv) * scale)
        for nid, fz in fz_src.items():
            if nid in nodal_fz:
                nodal_fz[nid] += float(fz) * scale
        for nid, mx in mx_src.items():
            if nid in nodal_mx:
                nodal_mx[nid] += float(mx) * scale
        for nid, my in my_src.items():
            if nid in nodal_my:
                nodal_my[nid] += float(my) * scale

        q_vis = (p.qk_kN_m2 if std_mode else p.qd_kN_m2) * scale
        active_panels_vis.append(
            {
                "story_index": p.story_index,
                "story_name": p.story_name,
                "ix": p.ix,
                "iy": p.iy,
                "bay_key": p.bay_key,
                "sub_type": p.sub_type,
                "x0": p.x0,
                "y0": p.y0,
                "x1": p.x1,
                "y1": p.y1,
                "z_m": p.z_m,
                "q_kN_m2": round(q_vis, 2),
                "total_kN": round((p.total_live_std_kN if std_mode else p.total_live_des_kN) * scale, 2),
            }
        )

    nodal_out: Dict[int, Tuple[float, float, float, float, float, float]] = {
        n.id: (0.0, 0.0, -nodal_fz[n.id], nodal_mx[n.id], nodal_my[n.id], 0.0)
        for n in nodes
    }
    return udls, pts, nodal_out, active_panels_vis
