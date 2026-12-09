"""Lắp dựng phần tử cột/dầm các tầng thân-mái và phân phối tải đứng, điểm, công-xôn vào FEM."""

from __future__ import annotations

from core.analysis.frame_solver import FrameMember
from core.analysis.load_transfer import _split_stairwell_region, build_bay_subpanels, classify_and_split_panel
from core.loads.dead_live_load import SlabLayer, calc_slab_loads, calc_slab_partition_wall_equiv_load, calc_stairwell_plan_loads, calc_wall_line_load, resolve_finishing_layers_for_preset
from models.project_model import ProjectInfo, WallSegment, get_wall_height_on_story_beam_m, make_beam_full_id, make_column_axis_id, make_column_full_id
from typing import Any, Callable, Dict, List, Set, Tuple
from core.analysis.frame_loads_helper import (FrameBuildConfig, _merge_member_point_loads, _rebalance_non_negative_nodal, _rect_overlap_area, _split_slab_load_to_beam_and_col)


def _assemble_superstructure_and_roof(ctx: Dict[str, Any]) -> None:
    """Pha 2: Dựng cột tầng, dầm tầng (tải ô sàn, cầu thang, tường, ban công, DP) & tải nút 4 cấp."""
    info = ctx["info"]
    cfg = ctx["cfg"]
    finishing_layers = ctx["finishing_layers"]
    dir_u = ctx["dir_u"]
    perp_dir = ctx["perp_dir"]
    ax_idx = ctx["ax_idx"]
    frame_axis_label = ctx["frame_axis_label"]
    spans = ctx["spans"]
    perp_spans = ctx["perp_spans"]
    x_coords = ctx["x_coords"]
    y_coords = ctx["y_coords"]
    axis_labels = ctx["axis_labels"]
    n_perp_axes = ctx["n_perp_axes"]
    left_perp = ctx["left_perp"]
    right_perp = ctx["right_perp"]
    trib_width_m = ctx["trib_width_m"]
    gamma_n = ctx["gamma_n"]
    use_lt_sync = ctx["use_lt_sync"]
    conc = ctx["conc"]
    custom_presets = ctx["custom_presets"]
    balcony_rail_std = ctx["balcony_rail_std"]
    parapet_h = ctx["parapet_h"]
    default_beam_sw_std = ctx["default_beam_sw_std"]
    default_beam_sw_des = ctx["default_beam_sw_des"]
    _col_xy_labels = ctx["_col_xy_labels"]
    node_grid = ctx["node_grid"]
    members = ctx["members"]
    beam_meta = ctx["beam_meta"]
    col_meta = ctx["col_meta"]
    beam_loc_map = ctx["beam_loc_map"]
    col_canon_sec = ctx["col_canon_sec"]
    lt_col_map = ctx["lt_col_map"]
    t1_psi_by_axis = ctx["t1_psi_by_axis"]
    dp_pts_by_beam = ctx["dp_pts_by_beam"]
    special_by_story_bay = ctx["special_by_story_bay"]
    udl_TT = ctx["udl_TT"]
    udl_HT = ctx["udl_HT"]
    udl_TT_std = ctx["udl_TT_std"]
    udl_HT_std = ctx["udl_HT_std"]
    udl_HT_odd = ctx["udl_HT_odd"]
    udl_HT_even = ctx["udl_HT_even"]
    pt_TT = ctx["pt_TT"]
    pt_HT = ctx["pt_HT"]
    pt_TT_std = ctx["pt_TT_std"]
    pt_HT_std = ctx["pt_HT_std"]
    pt_HT_odd = ctx["pt_HT_odd"]
    pt_HT_even = ctx["pt_HT_even"]
    beam_load_details = ctx["beam_load_details"]
    nodal_TT = ctx["nodal_TT"]
    nodal_HT = ctx["nodal_HT"]
    nodal_TT_std = ctx["nodal_TT_std"]
    nodal_HT_std = ctx["nodal_HT_std"]
    cantilever_loads = ctx["cantilever_loads"]

    for s_idx, story in enumerate(info.stories):
        top_level = s_idx + 1
        st_walls = info.get_story_walls(story) if cfg.use_wall_layout else []
        wall_by_eid: Dict[str, WallSegment] = {}
        for w in st_walls:
            w_dir = str(w.direction).upper()
            if w_dir == "DP" or (w.beam_id and not w.beam_id.startswith(("BX-", "BY-"))):
                continue
            g_key = w.beam_id if w.beam_id else f"B{w_dir}-{w.axis_label}-{w.span_index}"
            wall_by_eid[g_key] = w

        active_all_edges: Set[str] = {b.beam_id for b in story.beams if b.active}

        h_wall_full = max(0.0, story.height_m - cfg.beam_h_mm / 1000.0)
        h_wall_roof = parapet_h if story.is_roof else h_wall_full
        fallback_wall_beam = calc_wall_line_load(
            h_wall_roof, cfg.wall_thickness_mm, opening_ratio=cfg.wall_opening_ratio
        )
        fallback_wall_perp = calc_wall_line_load(
            h_wall_roof, cfg.perp_beam_wall_mm, opening_ratio=0.1
        )

        n_frame_cols = len(x_coords)
        frame_beam_half_dead_des = [0.0] * n_frame_cols
        frame_beam_half_live_des = [0.0] * n_frame_cols
        frame_beam_half_dead_std = [0.0] * n_frame_cols
        frame_beam_half_live_std = [0.0] * n_frame_cols

        # ---------------------------------------------------------------------
        # 1. CỘT TẦNG — ĐỒNG BỘ TIẾT DIỆN GIẬT CẤP & ĐẢO TRỤC b <-> h KHI GIẢI KHUNG Y
        # ---------------------------------------------------------------------
        for c_idx in range(n_frame_cols):
            n_bot = node_grid[(s_idx, c_idx)]
            n_top = node_grid[(top_level, c_idx)]
            xl, yl = _col_xy_labels(c_idx)
            col_axis_lbl = make_column_axis_id(xl, yl)
            if hasattr(info, "is_column_active") and not info.is_column_active(col_axis_lbl, story_index=s_idx):
                continue
            col_id = make_column_full_id(xl, yl, s_idx)
            col_meta[col_id] = col_axis_lbl

            if cfg.use_story_sections and story.column_sections and col_axis_lbl in story.column_sections:
                col_b_canon, col_h_canon = info.get_oriented_column_section_mm(story, col_axis_lbl, story_index=s_idx)
            else:
                _b0, _h0 = int(cfg.col_b_mm), int(cfg.col_h_mm)
                col_b_canon, col_h_canon = (_h0, _b0) if (hasattr(info, "get_column_orientation_deg") and info.get_column_orientation_deg(col_axis_lbl, story_index=s_idx) == 90) else (_b0, _h0)

            col_canon_sec[col_id] = (col_b_canon, col_h_canon)

            fem_col_b = col_b_canon if dir_u == "X" else col_h_canon
            fem_col_h = col_h_canon if dir_u == "X" else col_b_canon

            members.append(
                FrameMember(
                    id=col_id,
                    node_i=n_bot,
                    node_j=n_top,
                    member_type="column",
                    story_name=story.name,
                    b_mm=fem_col_b,
                    h_mm=fem_col_h,
                    E_MPa=conc.Eb,
                )
            )
            udl_TT[col_id] = 0.0
            udl_HT[col_id] = 0.0
            udl_TT_std[col_id] = 0.0
            udl_HT_std[col_id] = 0.0

            if not use_lt_sync:
                col_sw_std = (col_b_canon / 1000.0) * (col_h_canon / 1000.0) * 25.0
                col_self_std = col_sw_std * story.height_m
                col_self_des = col_self_std * 1.1

                perp_beam_std, perp_beam_des = 0.0, 0.0
                for p_span_idx, p_span_len in [(ax_idx - 1, left_perp), (ax_idx, right_perp)]:
                    if p_span_len <= 0:
                        continue
                    p_bm = info.find_grid_beam(story, perp_dir, axis_labels[c_idx], p_span_idx) if cfg.use_story_sections else None
                    if p_bm is not None:
                        if p_bm.active:
                            p_sw_s = (p_bm.b_mm / 1000.0) * (p_bm.h_mm / 1000.0) * 25.0
                            perp_beam_std += p_sw_s * (p_span_len / 2.0)
                            perp_beam_des += p_sw_s * 1.1 * (p_span_len / 2.0)
                    else:
                        perp_beam_std += default_beam_sw_std * (p_span_len / 2.0)
                        perp_beam_des += default_beam_sw_des * (p_span_len / 2.0)

                is_edge_col = c_idx == 0 or c_idx == n_frame_cols - 1
                perp_wall_std, perp_wall_des = 0.0, 0.0
                if wall_by_eid:
                    for p_span_idx, p_span_len in [(ax_idx - 1, left_perp), (ax_idx, right_perp)]:
                        if p_span_len <= 0:
                            continue
                        p_bm = info.find_grid_beam(story, perp_dir, axis_labels[c_idx], p_span_idx) if cfg.use_story_sections else None
                        if p_bm is not None and not p_bm.active:
                            continue
                        p_eid = f"B{perp_dir}-{axis_labels[c_idx]}-{p_span_idx}"
                        w_seg = wall_by_eid.get(p_eid)
                        if w_seg and w_seg.thickness_mm > 0:
                            if story.is_roof and not is_edge_col and not story.walls:
                                continue
                            p_h_mm = p_bm.h_mm if p_bm is not None else cfg.beam_h_mm
                            h_w = get_wall_height_on_story_beam_m(info, s_idx, p_h_mm, is_edge_col, w_seg.custom_height_m)
                            op_r = 0.0 if (story.is_roof and is_edge_col and w_seg.custom_height_m <= 0.0) else w_seg.opening_ratio
                            wl = calc_wall_line_load(
                                h_w,
                                w_seg.thickness_mm,
                                brick_type=w_seg.brick_type,
                                opening_ratio=op_r,
                            )
                            perp_wall_std += wl["gk_kN_m"] * (p_span_len / 2.0)
                            perp_wall_des += wl["gd_kN_m"] * (p_span_len / 2.0)
                else:
                    if is_edge_col:
                        perp_wall_std = fallback_wall_perp["gk_kN_m"] * trib_width_m
                        perp_wall_des = fallback_wall_perp["gd_kN_m"] * trib_width_m

                fx, fy, mz = nodal_TT[n_top]
                nodal_TT[n_top] = (fx, fy - (col_self_des + perp_beam_des + perp_wall_des), mz)
                fxs, fys, mzs = nodal_TT_std[n_top]
                nodal_TT_std[n_top] = (fxs, fys - (col_self_std + perp_beam_std + perp_wall_std), mzs)

        # ---------------------------------------------------------------------
        # 2. DẦM TẦNG — ĐỒNG BỘ TẢI Ô SÀN RIÊNG, CẦU THANG, TƯỜNG NGĂN, BAN CÔNG & DP
        # ---------------------------------------------------------------------
        is_frame_edge = ax_idx == 0 or ax_idx == n_perp_axes - 1

        def _calc_bay_load_on_grid_edge(
            bay_ix: int,
            bay_iy: int,
            edge_id: str,
            span_m: float,
            perp_m: float,
        ) -> Tuple[float, float, float, float, float, float, float, float]:
            mode = info.get_bay_mode(story, bay_ix, bay_iy)
            sw_rect = info.get_stairwell_rect_in_bay(s_idx, bay_ix, bay_iy)
            if (mode == "Trống" and sw_rect is None) or perp_m <= 1e-6:
                return 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0

            bay_key = f"{bay_ix}-{bay_iy}"
            bay_area = max(span_m * perp_m, 1e-6)
            sw_area = 0.0
            if sw_rect is not None:
                sw_area = max(0.0, (sw_rect[2] - sw_rect[0]) * (sw_rect[3] - sw_rect[1]))
            gt_void_area_f = sum(
                max(0.0, float(op.get("width_m", 0.0) or 0.0)) * max(0.0, float(op.get("length_m", 0.0) or 0.0))
                for op in (getattr(story, "slab_openings", None) or [])
                if isinstance(op, dict) and str(op.get("bay_key", "")) == bay_key
            )
            _base_rem_fa = 0.0 if mode in ("Trống", "Cầu thang") else max(0.0, bay_area - sw_area)
            rem_slab_area = max(0.0, _base_rem_fa - gt_void_area_f)
            _gt_scale_fa = (rem_slab_area / _base_rem_fa) if _base_rem_fa > 1e-6 else 0.0

            # Tải riêng phần ô sàn (nếu còn diện tích sàn)
            slab_gd = slab_qd = slab_gk = slab_qk = 0.0
            if rem_slab_area > 1e-6:
                hs_bay = info.get_bay_thickness_mm(story, bay_ix, bay_iy) if cfg.use_story_sections else cfg.slab_thickness_mm
                bay_cfg = info.get_bay_load_config(story, bay_key)
                panel_fin = resolve_finishing_layers_for_preset(bay_cfg.finishing_preset, custom_presets, finishing_layers)
                eff_usage = bay_cfg.usage_code if bay_cfg.usage_code else ("I1_SAN_THUONG" if mode == "Sân thượng" else story.usage)
                qk_ov = bay_cfg.qk_override_kN_m2 if bay_cfg.qk_override_kN_m2 >= 0.0 else None
                sl = calc_slab_loads(
                    hs_bay,
                    eff_usage,
                    panel_fin,
                    partition_load_kN_m2=bay_cfg.partition_equiv_kN_m2,
                    extra_dead_kN_m2=bay_cfg.extra_dead_kN_m2,
                    qk_override_kN_m2=qk_ov,
                )
                pw_res = calc_slab_partition_wall_equiv_load(info.get_bay_partition_walls(story, bay_key), rem_slab_area)
                slab_gd = sl["total_gd"] + pw_res["equiv_gd_kN_m2"]
                slab_gk = sl["total_gk"] + pw_res["equiv_gk_kN_m2"]
                slab_qd = sl["qd"]
                slab_qk = sl["qk"]

            # Tải đặc biệt đặt lên ô (quy đổi đều lên toàn ô)
            sp_bkt = special_by_story_bay.get((s_idx, bay_key))
            spec_gd_m2 = (sp_bkt["gd"] / bay_area) if sp_bkt else 0.0
            spec_qd_m2 = (sp_bkt["qd"] / bay_area) if sp_bkt else 0.0
            spec_gk_m2 = (sp_bkt["gk"] / bay_area) if sp_bkt else 0.0
            spec_qk_m2 = (sp_bkt["qk"] / bay_area) if sp_bkt else 0.0

            if not use_lt_sync:
                eff_gd = (slab_gd * rem_slab_area) / bay_area + spec_gd_m2
                eff_qd = (slab_qd * rem_slab_area) / bay_area + spec_qd_m2
                eff_gk = (slab_gk * rem_slab_area) / bay_area + spec_gk_m2
                eff_qk = (slab_qk * rem_slab_area) / bay_area + spec_qk_m2
                if sw_rect is not None and sw_area > 1e-6:
                    _sw_dir0 = str(info.stairwell.span_direction or "Y").upper()
                    _sw_dcn0 = (sw_rect[2] - sw_rect[0]) if _sw_dir0 == "Y" else (sw_rect[3] - sw_rect[1])
                    st_ld = calc_stairwell_plan_loads(
                        story.height_m, info.stairwell, finishing_layers,
                        well_area_m2=sw_area, well_span_dcn_m=_sw_dcn0,
                    )
                    eff_gd += (st_ld["total_gd"] * sw_area) / bay_area
                    eff_qd += (st_ld["qd"] * sw_area) / bay_area
                    eff_gk += (st_ld["total_gk"] * sw_area) / bay_area
                    eff_qk += (st_ld["qk"] * sw_area) / bay_area
                u_gd, p_gd = _split_slab_load_to_beam_and_col(eff_gd, span_m, perp_m)
                u_qd, p_qd = _split_slab_load_to_beam_and_col(eff_qd, span_m, perp_m)
                u_gs, p_gs = _split_slab_load_to_beam_and_col(eff_gk, span_m, perp_m)
                u_qs, p_qs = _split_slab_load_to_beam_and_col(eff_qk, span_m, perp_m)
                return u_gd, u_qd, u_gs, u_qs, p_gd, p_qd, p_gs, p_qs

            sw_dir = str(info.stairwell.span_direction or "Y").upper()
            sw_type_code = str(getattr(info.stairwell, "stair_type_code", "2_ve_chu_U") or "2_ve_chu_U")
            sw_dcn_span = ((sw_rect[2] - sw_rect[0]) if sw_dir == "Y" else (sw_rect[3] - sw_rect[1])) if sw_rect is not None else None
            st_ld = (
                calc_stairwell_plan_loads(
                    story.height_m, info.stairwell, finishing_layers,
                    well_area_m2=sw_area, well_span_dcn_m=sw_dcn_span,
                )
                if (sw_rect is not None and sw_area > 1e-6)
                else None
            )

            subpanels = build_bay_subpanels(info, story, bay_ix, bay_iy)
            u_gd_tot, u_qd_tot, u_gs_tot, u_qs_tot = 0.0, 0.0, 0.0, 0.0

            for sp in subpanels:
                bot_ok = sp["bot_id"] in active_all_edges
                top_ok = sp["top_id"] in active_all_edges
                left_ok = sp["left_id"] in active_all_edges
                right_ok = sp["right_id"] in active_all_edges

                _, a_b, a_t, a_l, a_r = classify_and_split_panel(
                    sp["lx_m"], sp["ly_m"], bot_ok=bot_ok, top_ok=top_ok, left_ok=left_ok, right_ok=right_ok
                )
                edge_area_map = {
                    sp["bot_id"]: a_b,
                    sp["top_id"]: a_t,
                    sp["left_id"]: a_l,
                    sp["right_id"]: a_r,
                }
                a_edge_std = edge_area_map.get(edge_id, 0.0)
                a_tot_sp = a_b + a_t + a_l + a_r

                ov_a = (
                    _rect_overlap_area(
                        sp["x0"], sp["y0"], sp["x1"], sp["y1"],
                        sw_rect[0], sw_rect[1], sw_rect[2], sw_rect[3],
                    )
                    if sw_rect is not None
                    else 0.0
                )
                sp_rem = max(0.0, sp["area_m2"] - ov_a) * _gt_scale_fa

                # A. Đóng góp từ phần sàn thường & tải đặc biệt trên ô con
                if a_edge_std > 1e-9 and a_tot_sp > 1e-9:
                    all_four = bot_ok and top_ok and left_ok and right_ok
                    if rem_slab_area > 1e-6 and sp_rem > 1e-9:
                        if all_four and ov_a <= 1e-9:
                            sp_par = sp["lx_m"] if dir_u == "X" else sp["ly_m"]
                            sp_perp = sp["ly_m"] if dir_u == "X" else sp["lx_m"]
                            len_ratio = sp_par / max(span_m, 1e-6)
                            ug_d, _ = _split_slab_load_to_beam_and_col(slab_gd, sp_par, sp_perp)
                            uq_d, _ = _split_slab_load_to_beam_and_col(slab_qd, sp_par, sp_perp)
                            ug_s, _ = _split_slab_load_to_beam_and_col(slab_gk, sp_par, sp_perp)
                            uq_s, _ = _split_slab_load_to_beam_and_col(slab_qk, sp_par, sp_perp)
                            u_gd_tot += ug_d * len_ratio
                            u_qd_tot += uq_d * len_ratio
                            u_gs_tot += ug_s * len_ratio
                            u_qs_tot += uq_s * len_ratio
                        else:
                            a_eff = a_edge_std * (sp_rem / a_tot_sp)
                            u_gd_tot += (slab_gd * a_eff) / max(span_m, 1e-6)
                            u_qd_tot += (slab_qd * a_eff) / max(span_m, 1e-6)
                            u_gs_tot += (slab_gk * a_eff) / max(span_m, 1e-6)
                            u_qs_tot += (slab_qk * a_eff) / max(span_m, 1e-6)

                    if sp_bkt is not None:
                        u_gd_tot += (spec_gd_m2 * a_edge_std) / max(span_m, 1e-6)
                        u_qd_tot += (spec_qd_m2 * a_edge_std) / max(span_m, 1e-6)
                        u_gs_tot += (spec_gk_m2 * a_edge_std) / max(span_m, 1e-6)
                        u_qs_tot += (spec_qk_m2 * a_edge_std) / max(span_m, 1e-6)

                # B. Đóng góp từ vùng cầu thang giao với ô con (đồng bộ 100% sơ đồ 5 dạng thang từ Tab 2)
                if st_ld is not None and ov_a > 1e-9:
                    _, st_b, st_t, st_l, st_r = _split_stairwell_region(
                        sp["lx_m"],
                        sp["ly_m"],
                        ov_a,
                        bot_ok=bot_ok,
                        top_ok=top_ok,
                        left_ok=left_ok,
                        right_ok=right_ok,
                        span_direction=sw_dir,
                        stair_type_code=sw_type_code,
                    )
                    st_edge_map = {
                        sp["bot_id"]: st_b,
                        sp["top_id"]: st_t,
                        sp["left_id"]: st_l,
                        sp["right_id"]: st_r,
                    }
                    st_edge_a = st_edge_map.get(edge_id, 0.0)

                    if st_edge_a > 1e-9:
                        u_gd_tot += (st_ld["total_gd"] * st_edge_a) / max(span_m, 1e-6)
                        u_qd_tot += (st_ld["qd"] * st_edge_a) / max(span_m, 1e-6)
                        u_gs_tot += (st_ld["total_gk"] * st_edge_a) / max(span_m, 1e-6)
                        u_qs_tot += (st_ld["qk"] * st_edge_a) / max(span_m, 1e-6)

            return u_gd_tot, u_qd_tot, u_gs_tot, u_qs_tot, 0.0, 0.0, 0.0, 0.0

        def _calc_balcony_unit_loads(bc_key: str, bc_h: int) -> Dict[str, float]:
            bc_cfg = info.get_bay_load_config(story, bc_key)
            bc_fin = resolve_finishing_layers_for_preset(bc_cfg.finishing_preset, custom_presets, finishing_layers)
            bc_usage = bc_cfg.usage_code if bc_cfg.usage_code else "A1_BAN_CONG"
            bc_qk_ov = bc_cfg.qk_override_kN_m2 if bc_cfg.qk_override_kN_m2 >= 0.0 else None
            return calc_slab_loads(
                bc_h,
                bc_usage,
                bc_fin,
                partition_load_kN_m2=bc_cfg.partition_equiv_kN_m2,
                extra_dead_kN_m2=bc_cfg.extra_dead_kN_m2,
                qk_override_kN_m2=bc_qk_ov,
            )

        bc_g_des_line, bc_q_des_line, bc_g_std_line, bc_q_std_line = 0.0, 0.0, 0.0, 0.0
        if dir_u == "X":
            tot_w_x = max(info.grid.total_width_m, 1e-6)
            if ax_idx == 0 and story.front_cantilever_m > 0:
                bc_len = float(story.front_cantilever_m)
                bc_h = int(getattr(story, "front_cantilever_h_mm", info.preliminary.slab_h_mm))
                sl_bc = _calc_balcony_unit_loads("BC-FRONT", bc_h)
                sp_bc = special_by_story_bay.get((s_idx, "BC-FRONT"))
                bc_g_des_line += sl_bc["total_gd"] * bc_len + balcony_rail_std * 1.1 + ((sp_bc["gd"] / tot_w_x) if sp_bc else 0.0)
                bc_q_des_line += sl_bc["qd"] * bc_len + ((sp_bc["qd"] / tot_w_x) if sp_bc else 0.0)
                bc_g_std_line += sl_bc["total_gk"] * bc_len + balcony_rail_std + ((sp_bc["gk"] / tot_w_x) if sp_bc else 0.0)
                bc_q_std_line += sl_bc["qk"] * bc_len + ((sp_bc["qk"] / tot_w_x) if sp_bc else 0.0)
            if ax_idx == n_perp_axes - 1 and story.rear_cantilever_m > 0:
                bc_len = float(story.rear_cantilever_m)
                bc_h = int(getattr(story, "rear_cantilever_h_mm", info.preliminary.slab_h_mm))
                sl_bc = _calc_balcony_unit_loads("BC-REAR", bc_h)
                sp_bc = special_by_story_bay.get((s_idx, "BC-REAR"))
                bc_g_des_line += sl_bc["total_gd"] * bc_len + balcony_rail_std * 1.1 + ((sp_bc["gd"] / tot_w_x) if sp_bc else 0.0)
                bc_q_des_line += sl_bc["qd"] * bc_len + ((sp_bc["qd"] / tot_w_x) if sp_bc else 0.0)
                bc_g_std_line += sl_bc["total_gk"] * bc_len + balcony_rail_std + ((sp_bc["gk"] / tot_w_x) if sp_bc else 0.0)
                bc_q_std_line += sl_bc["qk"] * bc_len + ((sp_bc["qk"] / tot_w_x) if sp_bc else 0.0)
        elif dir_u == "Y":
            tot_l_y = max(info.grid.total_length_m, 1e-6)
            _lc_y = float(getattr(story, "left_cantilever_m", 0.0) or 0.0)
            _rc_y = float(getattr(story, "right_cantilever_m", 0.0) or 0.0)
            if ax_idx == 0 and _lc_y > 1e-4:
                bc_h = int(getattr(story, "left_cantilever_h_mm", info.preliminary.slab_h_mm))
                sl_bc = _calc_balcony_unit_loads("BC-LEFT", bc_h)
                sp_bc = special_by_story_bay.get((s_idx, "BC-LEFT"))
                bc_g_des_line += sl_bc["total_gd"] * _lc_y + balcony_rail_std * 1.1 + ((sp_bc["gd"] / tot_l_y) if sp_bc else 0.0)
                bc_q_des_line += sl_bc["qd"] * _lc_y + ((sp_bc["qd"] / tot_l_y) if sp_bc else 0.0)
                bc_g_std_line += sl_bc["total_gk"] * _lc_y + balcony_rail_std + ((sp_bc["gk"] / tot_l_y) if sp_bc else 0.0)
                bc_q_std_line += sl_bc["qk"] * _lc_y + ((sp_bc["qk"] / tot_l_y) if sp_bc else 0.0)
            if ax_idx == n_perp_axes - 1 and _rc_y > 1e-4:
                bc_h = int(getattr(story, "right_cantilever_h_mm", info.preliminary.slab_h_mm))
                sl_bc = _calc_balcony_unit_loads("BC-RIGHT", bc_h)
                sp_bc = special_by_story_bay.get((s_idx, "BC-RIGHT"))
                bc_g_des_line += sl_bc["total_gd"] * _rc_y + balcony_rail_std * 1.1 + ((sp_bc["gd"] / tot_l_y) if sp_bc else 0.0)
                bc_q_des_line += sl_bc["qd"] * _rc_y + ((sp_bc["qd"] / tot_l_y) if sp_bc else 0.0)
                bc_g_std_line += sl_bc["total_gk"] * _rc_y + balcony_rail_std + ((sp_bc["gk"] / tot_l_y) if sp_bc else 0.0)
                bc_q_std_line += sl_bc["qk"] * _rc_y + ((sp_bc["qk"] / tot_l_y) if sp_bc else 0.0)

        for b_idx, span_m in enumerate(spans):
            n_left = node_grid[(top_level, b_idx)]
            n_right = node_grid[(top_level, b_idx + 1)]
            grid_eid = f"B{dir_u}-{frame_axis_label}-{b_idx}"

            st_beam = info.find_grid_beam(story, dir_u, frame_axis_label, b_idx)
            if st_beam is not None:
                base_lbl = st_beam.label
                b_type = st_beam.beam_type
                b_active = bool(st_beam.active)
                bm_b = st_beam.b_mm if cfg.use_story_sections else cfg.beam_b_mm
                bm_h = st_beam.h_mm if cfg.use_story_sections else cfg.beam_h_mm
            else:
                prefix = "DC" if dir_u == "X" else "DD"
                base_lbl = f"{prefix}-{frame_axis_label}({axis_labels[b_idx]}-{axis_labels[b_idx + 1]})"
                b_type = "Dầm chính" if dir_u == "X" else "Dầm dọc"
                b_active = True
                bm_b, bm_h = cfg.beam_b_mm, cfg.beam_h_mm

            if not b_active:
                if not use_lt_sync:
                    if bc_g_des_line > 0 or bc_q_des_line > 0:
                        for n_end in (n_left, n_right):
                            fx, fy, mz = nodal_TT[n_end]
                            nodal_TT[n_end] = (fx, fy - 0.5 * bc_g_des_line * span_m, mz)
                            fxq, fyq, mzq = nodal_HT[n_end]
                            nodal_HT[n_end] = (fxq, fyq - 0.5 * bc_q_des_line * span_m, mzq)
                            fxs, fys, mzs = nodal_TT_std[n_end]
                            nodal_TT_std[n_end] = (fxs, fys - 0.5 * bc_g_std_line * span_m, mzs)
                            fxqs, fyqs, mzqs = nodal_HT_std[n_end]
                            nodal_HT_std[n_end] = (fxqs, fyqs - 0.5 * bc_q_std_line * span_m, mzqs)
                continue

            beam_id = make_beam_full_id(base_lbl, s_idx)
            beam_loc_map[beam_id] = (s_idx, b_idx)
            beam_meta[beam_id] = {
                "beam_type": b_type,
                "axis_label": f"Trục {frame_axis_label}",
                "base_label": base_lbl,
                "active": True,
            }

            if dir_u == "X":
                l_res = _calc_bay_load_on_grid_edge(b_idx, ax_idx - 1, grid_eid, span_m, left_perp) if ax_idx > 0 else (0.0,) * 8
                r_res = _calc_bay_load_on_grid_edge(b_idx, ax_idx, grid_eid, span_m, right_perp) if ax_idx < len(perp_spans) else (0.0,) * 8
            else:
                l_res = _calc_bay_load_on_grid_edge(ax_idx - 1, b_idx, grid_eid, span_m, left_perp) if ax_idx > 0 else (0.0,) * 8
                r_res = _calc_bay_load_on_grid_edge(ax_idx, b_idx, grid_eid, span_m, right_perp) if ax_idx < len(perp_spans) else (0.0,) * 8

            dp_pts_raw = dp_pts_by_beam.get((s_idx, grid_eid), [])
            beam_pt_tt: List[Tuple[float, float]] = []
            beam_pt_ht: List[Tuple[float, float]] = []
            beam_pt_tt_std: List[Tuple[float, float]] = []
            beam_pt_ht_std: List[Tuple[float, float]] = []
            dp_end_dd_l = dp_end_dd_r = dp_end_ld_l = dp_end_ld_r = 0.0
            dp_end_ds_l = dp_end_ds_r = dp_end_ls_l = dp_end_ls_r = 0.0
            dp_g_des_line = dp_q_des_line = dp_g_std_line = dp_q_std_line = 0.0
            for item_dp in dp_pts_raw:
                a_dp = float(item_dp["a_m"])
                dd_p, ld_p = float(item_dp["dead_des"]), float(item_dp["live_des"])
                ds_p, ls_p = float(item_dp["dead_std"]), float(item_dp["live_std"])
                if 0.02 < a_dp < (span_m - 0.02):
                    if dd_p > 1e-9:
                        beam_pt_tt.append((a_dp, dd_p))
                    if ld_p > 1e-9:
                        beam_pt_ht.append((a_dp, ld_p))
                    if ds_p > 1e-9:
                        beam_pt_tt_std.append((a_dp, ds_p))
                    if ls_p > 1e-9:
                        beam_pt_ht_std.append((a_dp, ls_p))
                    w_l = (span_m - a_dp) / max(span_m, 1e-6)
                    w_r = a_dp / max(span_m, 1e-6)
                    dp_end_dd_l += dd_p * w_l
                    dp_end_dd_r += dd_p * w_r
                    dp_end_ld_l += ld_p * w_l
                    dp_end_ld_r += ld_p * w_r
                    dp_end_ds_l += ds_p * w_l
                    dp_end_ds_r += ds_p * w_r
                    dp_end_ls_l += ls_p * w_l
                    dp_end_ls_r += ls_p * w_r
                else:
                    dp_g_des_line += dd_p / max(span_m, 1e-6)
                    dp_q_des_line += ld_p / max(span_m, 1e-6)
                    dp_g_std_line += ds_p / max(span_m, 1e-6)
                    dp_q_std_line += ls_p / max(span_m, 1e-6)

            h_wall_this = max(0.0, story.height_m - bm_h / 1000.0)
            wall_desc = f"Mặc định {cfg.wall_thickness_mm}mm"
            if wall_by_eid:
                w_seg = wall_by_eid.get(grid_eid)
                if w_seg and w_seg.thickness_mm > 0 and (not story.is_roof or is_frame_edge or bool(story.walls)):
                    h_w = get_wall_height_on_story_beam_m(info, s_idx, bm_h, is_frame_edge, w_seg.custom_height_m)
                    op_r = 0.0 if (story.is_roof and is_frame_edge and w_seg.custom_height_m <= 0.0) else w_seg.opening_ratio
                    wl = calc_wall_line_load(
                        h_w, w_seg.thickness_mm, brick_type=w_seg.brick_type, opening_ratio=op_r
                    )
                    wall_des_beam = wl["gd_kN_m"]
                    wall_std_beam = wl["gk_kN_m"]
                    wall_desc = f"Tường {w_seg.thickness_mm}mm, H={h_w:.2f}m, cửa {int(op_r * 100)}%"
                else:
                    wall_des_beam, wall_std_beam = 0.0, 0.0
                    wall_desc = "Không tường"
            else:
                wall_des_beam = fallback_wall_beam["gd_kN_m"]
                wall_std_beam = fallback_wall_beam["gk_kN_m"]

            beam_sw_std = (bm_b / 1000.0) * (bm_h / 1000.0) * 25.0
            beam_sw_des = beam_sw_std * 1.1

            members.append(
                FrameMember(
                    id=beam_id,
                    node_i=n_left,
                    node_j=n_right,
                    member_type="beam",
                    story_name=story.name,
                    b_mm=bm_b,
                    h_mm=bm_h,
                    E_MPa=conc.Eb,
                )
            )

            g_slab_beam_des = round(l_res[0] + r_res[0] + bc_g_des_line + dp_g_des_line, 4)
            q_slab_beam_des = round(l_res[1] + r_res[1] + bc_q_des_line + dp_q_des_line, 4)
            g_slab_beam_std = round(l_res[2] + r_res[2] + bc_g_std_line + dp_g_std_line, 4)
            q_slab_beam_std = round(l_res[3] + r_res[3] + bc_q_std_line + dp_q_std_line, 4)

            g_tot_beam_des = round(beam_sw_des + wall_des_beam + g_slab_beam_des, 4)
            g_tot_beam_std = round(beam_sw_std + wall_std_beam + g_slab_beam_std, 4)

            udl_TT[beam_id] = g_tot_beam_des
            udl_HT[beam_id] = q_slab_beam_des
            udl_TT_std[beam_id] = g_tot_beam_std
            udl_HT_std[beam_id] = q_slab_beam_std
            udl_HT_odd[beam_id] = q_slab_beam_des if (b_idx % 2 == 0) else 0.0
            udl_HT_even[beam_id] = q_slab_beam_des if (b_idx % 2 == 1) else 0.0

            pt_TT[beam_id] = beam_pt_tt
            pt_HT[beam_id] = beam_pt_ht
            pt_TT_std[beam_id] = beam_pt_tt_std
            pt_HT_std[beam_id] = beam_pt_ht_std
            pt_HT_odd[beam_id] = beam_pt_ht if (b_idx % 2 == 0) else []
            pt_HT_even[beam_id] = beam_pt_ht if (b_idx % 2 == 1) else []

            for end_c_idx in (b_idx, b_idx + 1):
                frame_beam_half_dead_des[end_c_idx] += 0.5 * g_tot_beam_des * span_m
                frame_beam_half_live_des[end_c_idx] += 0.5 * q_slab_beam_des * span_m
                frame_beam_half_dead_std[end_c_idx] += 0.5 * g_tot_beam_std * span_m
                frame_beam_half_live_std[end_c_idx] += 0.5 * q_slab_beam_std * span_m
            frame_beam_half_dead_des[b_idx] += dp_end_dd_l
            frame_beam_half_dead_des[b_idx + 1] += dp_end_dd_r
            frame_beam_half_live_des[b_idx] += dp_end_ld_l
            frame_beam_half_live_des[b_idx + 1] += dp_end_ld_r
            frame_beam_half_dead_std[b_idx] += dp_end_ds_l
            frame_beam_half_dead_std[b_idx + 1] += dp_end_ds_r
            frame_beam_half_live_std[b_idx] += dp_end_ls_l
            frame_beam_half_live_std[b_idx + 1] += dp_end_ls_r

            beam_load_details.append(
                {
                    "beam_id": beam_id,
                    "beam_type": b_type,
                    "story_name": story.name,
                    "span_m": span_m,
                    "section": f"{bm_b}×{bm_h}",
                    "g_self_kN_m": round(beam_sw_des, 3),
                    "g_wall_kN_m": round(wall_des_beam, 3),
                    "wall_desc": wall_desc,
                    "g_slab_kN_m": round(g_slab_beam_des, 3),
                    "g_total_TT_kN_m": round(g_tot_beam_des, 3),
                    "q_total_HT_kN_m": round(q_slab_beam_des, 3),
                    "q_ULS1_kN_m": round((g_tot_beam_des + q_slab_beam_des) * gamma_n, 3),
                }
            )

            if not use_lt_sync:
                for n_end in (n_left, n_right):
                    fx, fy, mz = nodal_TT[n_end]
                    nodal_TT[n_end] = (fx, fy - (l_res[4] + r_res[4]), mz)
                    fxq, fyq, mzq = nodal_HT[n_end]
                    nodal_HT[n_end] = (fxq, fyq - (l_res[5] + r_res[5]), mzq)
                    fxs, fys, mzs = nodal_TT_std[n_end]
                    nodal_TT_std[n_end] = (fxs, fys - (l_res[6] + r_res[6]), mzs)
                    fxqs, fyqs, mzqs = nodal_HT_std[n_end]
                    nodal_HT_std[n_end] = (fxqs, fyqs - (l_res[7] + r_res[7]), mzqs)

        # ---------------------------------------------------------------------
        # 3. ĐỒNG BỘ TẢI NÚT ĐẦU CỘT TỪ BÁO CÁO TRUYỀN TẢI 4 CẤP (TAB 2)
        #    + MÔ-MEN CÔNG-XÔN BAN CÔNG (+ LAN CAN) TẠI NÚT BIÊN KHUNG DỌC Y
        # ---------------------------------------------------------------------
        if use_lt_sync and lt_col_map:
            raw_rem_d_des: List[float] = []
            raw_rem_l_des: List[float] = []
            raw_rem_d_std: List[float] = []
            raw_rem_l_std: List[float] = []
            for c_idx in range(n_frame_cols):
                xl, yl = _col_xy_labels(c_idx)
                ax = make_column_axis_id(xl, yl)
                c_lt = lt_col_map.get((s_idx, ax))
                if c_lt is not None:
                    psi_eff = (
                        t1_psi_by_axis.get(ax, 1.0)
                        if (info.use_live_load_reduction and not story.is_roof)
                        else 1.0
                    )
                    tgt_d_des = (c_lt.from_beams_dead_des_kN + c_lt.col_self_des_kN) / max(gamma_n, 1e-6)
                    tgt_l_des = (c_lt.from_beams_live_des_kN * psi_eff) / max(gamma_n, 1e-6)
                    tgt_d_std = c_lt.from_beams_dead_std_kN + c_lt.col_self_std_kN
                    tgt_l_std = c_lt.from_beams_live_std_kN * psi_eff
                else:
                    tgt_d_des = tgt_l_des = tgt_d_std = tgt_l_std = 0.0
                raw_rem_d_des.append(tgt_d_des - frame_beam_half_dead_des[c_idx])
                raw_rem_l_des.append(tgt_l_des - frame_beam_half_live_des[c_idx])
                raw_rem_d_std.append(tgt_d_std - frame_beam_half_dead_std[c_idx])
                raw_rem_l_std.append(tgt_l_std - frame_beam_half_live_std[c_idx])

            bal_d_des = _rebalance_non_negative_nodal(raw_rem_d_des)
            bal_l_des = _rebalance_non_negative_nodal(raw_rem_l_des)
            bal_d_std = _rebalance_non_negative_nodal(raw_rem_d_std)
            bal_l_std = _rebalance_non_negative_nodal(raw_rem_l_std)

            for c_idx in range(n_frame_cols):
                n_top = node_grid[(top_level, c_idx)]
                fx, fy, mz = nodal_TT[n_top]
                nodal_TT[n_top] = (fx, fy - bal_d_des[c_idx], mz)
                fxq, fyq, mzq = nodal_HT[n_top]
                nodal_HT[n_top] = (fxq, fyq - bal_l_des[c_idx], mzq)
                fxs, fys, mzs = nodal_TT_std[n_top]
                nodal_TT_std[n_top] = (fxs, fys - bal_d_std[c_idx], mzs)
                fxqs, fyqs, mzqs = nodal_HT_std[n_top]
                nodal_HT_std[n_top] = (fxqs, fyqs - bal_l_std[c_idx], mzqs)

        if dir_u == "Y" and trib_width_m > 0:
            y_cantilevers: List[Tuple[str, int, float, int, float]] = []
            if story.front_cantilever_m > 0:
                y_cantilevers.append(
                    ("BC-FRONT", 0, float(story.front_cantilever_m), int(getattr(story, "front_cantilever_h_mm", info.preliminary.slab_h_mm)), +1.0)
                )
            if story.rear_cantilever_m > 0:
                y_cantilevers.append(
                    ("BC-REAR", n_frame_cols - 1, float(story.rear_cantilever_m), int(getattr(story, "rear_cantilever_h_mm", info.preliminary.slab_h_mm)), -1.0)
                )

            tot_w_x = max(info.grid.total_width_m, 1e-6)
            for bc_key, c_end_idx, bc_len, bc_h, m_sign in y_cantilevers:
                sl_bc = _calc_balcony_unit_loads(bc_key, bc_h)
                sp_bc = special_by_story_bay.get((s_idx, bc_key))
                w_share = trib_width_m / tot_w_x
                area_bc = trib_width_m * bc_len

                p_rail_std = balcony_rail_std * trib_width_m
                p_rail_des = p_rail_std * 1.1
                p_sp_gd = (sp_bc["gd"] * w_share) if sp_bc else 0.0
                p_sp_qd = (sp_bc["qd"] * w_share) if sp_bc else 0.0
                p_sp_gk = (sp_bc["gk"] * w_share) if sp_bc else 0.0
                p_sp_qk = (sp_bc["qk"] * w_share) if sp_bc else 0.0

                p_gd = sl_bc["total_gd"] * area_bc + p_rail_des + p_sp_gd
                p_qd = sl_bc["qd"] * area_bc + p_sp_qd
                p_gs = sl_bc["total_gk"] * area_bc + p_rail_std + p_sp_gk
                p_qs = sl_bc["qk"] * area_bc + p_sp_qk

                cantilever_loads.append(
                    {
                        "side": "left" if c_end_idx == 0 else "right",
                        "story_index": s_idx,
                        "story_name": story.name,
                        "y_m": y_coords[top_level],
                        "len_m": bc_len,
                        "q_tt_des": round(p_gd / max(bc_len, 1e-6), 3),
                        "q_ht_des": round(p_qd / max(bc_len, 1e-6), 3),
                        "q_tt_std": round(p_gs / max(bc_len, 1e-6), 3),
                        "q_ht_std": round(p_qs / max(bc_len, 1e-6), 3),
                    }
                )
                m_gd = m_sign * ((sl_bc["total_gd"] * area_bc + p_sp_gd) * (bc_len / 2.0) + p_rail_des * bc_len)
                m_qd = m_sign * (p_qd * (bc_len / 2.0))
                m_gs = m_sign * ((sl_bc["total_gk"] * area_bc + p_sp_gk) * (bc_len / 2.0) + p_rail_std * bc_len)
                m_qs = m_sign * (p_qs * (bc_len / 2.0))

                n_top = node_grid[(top_level, c_end_idx)]
                add_v_gd = 0.0 if use_lt_sync else p_gd
                add_v_qd = 0.0 if use_lt_sync else p_qd
                add_v_gs = 0.0 if use_lt_sync else p_gs
                add_v_qs = 0.0 if use_lt_sync else p_qs

                fx, fy, mz = nodal_TT[n_top]
                nodal_TT[n_top] = (fx, fy - add_v_gd, mz + m_gd)
                fxq, fyq, mzq = nodal_HT[n_top]
                nodal_HT[n_top] = (fxq, fyq - add_v_qd, mzq + m_qd)
                fxs, fys, mzs = nodal_TT_std[n_top]
                nodal_TT_std[n_top] = (fxs, fys - add_v_gs, mzs + m_gs)
                fxqs, fyqs, mzqs = nodal_HT_std[n_top]
                nodal_HT_std[n_top] = (fxqs, fyqs - add_v_qs, mzqs + m_qs)

        elif dir_u == "X" and trib_width_m > 0:
            x_cantilevers: List[Tuple[str, int, float, int, float]] = []
            _lc_x = float(getattr(story, "left_cantilever_m", 0.0) or 0.0)
            _rc_x = float(getattr(story, "right_cantilever_m", 0.0) or 0.0)
            if _lc_x > 1e-4:
                x_cantilevers.append(("BC-LEFT", 0, _lc_x, int(getattr(story, "left_cantilever_h_mm", info.preliminary.slab_h_mm)), +1.0))
            if _rc_x > 1e-4:
                x_cantilevers.append(("BC-RIGHT", n_frame_cols - 1, _rc_x, int(getattr(story, "right_cantilever_h_mm", info.preliminary.slab_h_mm)), -1.0))
            tot_l_y = max(info.grid.total_length_m, 1e-6)
            for bc_key, c_end_idx, bc_len, bc_h, m_sign in x_cantilevers:
                sl_bc = _calc_balcony_unit_loads(bc_key, bc_h)
                sp_bc = special_by_story_bay.get((s_idx, bc_key))
                w_share = trib_width_m / tot_l_y
                area_bc = trib_width_m * bc_len
                p_rail_std = balcony_rail_std * trib_width_m
                p_rail_des = p_rail_std * 1.1
                p_sp_gd = (sp_bc["gd"] * w_share) if sp_bc else 0.0
                p_sp_qd = (sp_bc["qd"] * w_share) if sp_bc else 0.0
                p_sp_gk = (sp_bc["gk"] * w_share) if sp_bc else 0.0
                p_sp_qk = (sp_bc["qk"] * w_share) if sp_bc else 0.0
                p_gd = sl_bc["total_gd"] * area_bc + p_rail_des + p_sp_gd
                p_qd = sl_bc["qd"] * area_bc + p_sp_qd
                p_gs = sl_bc["total_gk"] * area_bc + p_rail_std + p_sp_gk
                p_qs = sl_bc["qk"] * area_bc + p_sp_qk
                cantilever_loads.append(
                    {
                        "side": "left" if c_end_idx == 0 else "right",
                        "story_index": s_idx,
                        "story_name": story.name,
                        "y_m": y_coords[top_level],
                        "len_m": bc_len,
                        "q_tt_des": round(p_gd / max(bc_len, 1e-6), 3),
                        "q_ht_des": round(p_qd / max(bc_len, 1e-6), 3),
                        "q_tt_std": round(p_gs / max(bc_len, 1e-6), 3),
                        "q_ht_std": round(p_qs / max(bc_len, 1e-6), 3),
                    }
                )
                m_gd = m_sign * ((sl_bc["total_gd"] * area_bc + p_sp_gd) * (bc_len / 2.0) + p_rail_des * bc_len)
                m_qd = m_sign * (p_qd * (bc_len / 2.0))
                m_gs = m_sign * ((sl_bc["total_gk"] * area_bc + p_sp_gk) * (bc_len / 2.0) + p_rail_std * bc_len)
                m_qs = m_sign * (p_qs * (bc_len / 2.0))
                n_top = node_grid[(top_level, c_end_idx)]
                add_v_gd = 0.0 if use_lt_sync else p_gd
                add_v_qd = 0.0 if use_lt_sync else p_qd
                add_v_gs = 0.0 if use_lt_sync else p_gs
                add_v_qs = 0.0 if use_lt_sync else p_qs
                fx, fy, mz = nodal_TT[n_top]
                nodal_TT[n_top] = (fx, fy - add_v_gd, mz + m_gd)
                fxq, fyq, mzq = nodal_HT[n_top]
                nodal_HT[n_top] = (fxq, fyq - add_v_qd, mzq + m_qd)
                fxs, fys, mzs = nodal_TT_std[n_top]
                nodal_TT_std[n_top] = (fxs, fys - add_v_gs, mzs + m_gs)
                fxqs, fyqs, mzqs = nodal_HT_std[n_top]
                nodal_HT_std[n_top] = (fxqs, fyqs - add_v_qs, mzqs + m_qs)
