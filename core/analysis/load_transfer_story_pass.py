"""Vòng lặp truyền tải trọng từng tầng Cấp 1–2 (Sàn/Thang/Tường -> Dầm phụ -> Dầm chính -> Nút cột)."""

from __future__ import annotations

from core.loads.dead_live_load import SlabLayer, calc_slab_loads, calc_slab_partition_wall_equiv_load, calc_stairwell_plan_loads, calc_wall_line_load, resolve_finishing_layers_for_preset
from models.project_model import ProjectInfo, StoryBeam, WallSegment, get_wall_height_on_story_beam_m, make_beam_full_id, make_column_axis_id, make_slab_panel_id, make_story_tag
from typing import Any, Dict, List, Set, Tuple
from core.analysis.load_transfer_geometry import prioritize_stair_dt_ct_targets
from core.analysis.load_transfer_geometry import (BeamLoadTransferItem, SlabLoadTransferItem, _add_flow, _add_src, _distribute_point_to_grid_nodes, _find_supporting_grid_beam, _rect_overlap_area, _split_stairwell_region, build_bay_subpanels, classify_and_split_panel)


def _run_story_load_transfer_pass(
    info: ProjectInfo,
    finishing_layers: List[SlabLayer] | None,
    gamma_n: float,
    grid: Any,
    x_coords: List[float],
    y_coords: List[float],
    x_spans: List[float],
    y_spans: List[float],
    x_labels: List[str],
    y_labels: List[str],
    nx_axes: int,
    ny_axes: int,
    axis_pos_type: Dict[str, str],
    balcony_railing_kN_m: float,
    custom_presets: Any,
    src_std: Dict[str, float],
    src_des: Dict[str, float],
    flow_std: Dict[Tuple[str, str], float],
    flow_des: Dict[Tuple[str, str], float],
    slab_items: List[SlabLoadTransferItem],
    beam_items: List[BeamLoadTransferItem],
    special_load_items: List[Dict[str, Any]],
    dp_support_reactions: List[Dict[str, Any]],
    planted_pts_by_story_beam: Dict[Tuple[int, str], List[Dict[str, Any]]],
    story_col_delta: List[Dict[str, Dict[str, float]]],
    direct_slab_to_col_std: float = 0.0,
    direct_slab_to_col_des: float = 0.0,
    raw_beams_tot_std: float = 0.0,
    raw_beams_tot_des: float = 0.0,
) -> Tuple[float, float, float, float]:
    """Thực thi vòng lặp truyền tải từng tầng (Cấp 1 Sàn/Tường/Thang -> Cấp 2 Dầm phụ/Dầm chính -> Nút cột)."""
    for s_idx, story in enumerate(info.stories):
        s_tag = make_story_tag(s_idx)

        grid_beam_by_id: Dict[str, StoryBeam] = {
            b.beam_id: b for b in story.beams if not b.is_secondary
        }
        active_grid_edges: Set[str] = {
            bid for bid, bm in grid_beam_by_id.items() if bm.active
        }
        active_dp_ids: Set[str] = {
            b.beam_id for b in story.beams if b.is_secondary and b.active
        }
        active_all_edges: Set[str] = active_grid_edges | active_dp_ids

        edge_slab: Dict[str, Dict[str, float]] = {}

        def _ensure_edge(eid: str) -> Dict[str, float]:
            if eid not in edge_slab:
                edge_slab[eid] = {
                    "area": 0.0,
                    "g_std": 0.0,
                    "g_des": 0.0,
                    "q_std": 0.0,
                    "q_des": 0.0,
                    "g_spec_std": 0.0,
                    "g_spec_des": 0.0,
                    "q_spec_std": 0.0,
                    "q_spec_des": 0.0,
                    "from_main_std": 0.0,
                    "from_main_des": 0.0,
                    "from_bc_std": 0.0,
                    "from_bc_des": 0.0,
                    "from_stair_std": 0.0,
                    "from_stair_des": 0.0,
                }
            return edge_slab[eid]

        col_delta: Dict[str, Dict[str, float]] = {
            ax: {
                "trib_area": 0.0,
                "beam_dead_std": 0.0,
                "beam_dead_des": 0.0,
                "beam_live_std": 0.0,
                "beam_live_des": 0.0,
                "col_self_std": 0.0,
                "col_self_des": 0.0,
            }
            for ax in axis_pos_type
        }

        # ---------------------------------------------------------------------
        # CẤP 1: Ô SÀN, Ô CẦU THANG & BAN CÔNG -> CHIA DIỆN TÍCH TRUYỀN LÊN DẦM
        # ---------------------------------------------------------------------
        main_cnt = 0
        roof_cnt = 0
        stair_cnt = 0

        for ix, lx in enumerate(x_spans):
            for iy, ly in enumerate(y_spans):
                bay_key = f"{ix}-{iy}"
                mode = info.get_bay_mode(story, ix, iy)
                sw_rect = info.get_stairwell_rect_in_bay(s_idx, ix, iy)
                if mode == "Trống" and sw_rect is None:
                    continue

                area = lx * ly
                subpanels = build_bay_subpanels(info, story, ix, iy)
                bay_corners = [
                    make_column_axis_id(x_labels[cx_i], y_labels[cy_i])
                    for cx_i in (ix, ix + 1)
                    for cy_i in (iy, iy + 1)
                ]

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
                gt_void_area = sum(
                    max(0.0, float(op.get("width_m", 0.0) or 0.0)) * max(0.0, float(op.get("length_m", 0.0) or 0.0))
                    for op in (getattr(story, "slab_openings", None) or [])
                    if isinstance(op, dict) and str(op.get("bay_key", "")) == bay_key
                )
                base_rem_no_gt = 0.0 if mode in ("Trống", "Cầu thang") else max(0.0, area - sw_area - ev_void_area)
                rem_slab_area = max(0.0, base_rem_no_gt - gt_void_area)
                gt_area_scale = (rem_slab_area / base_rem_no_gt) if base_rem_no_gt > 1e-6 else 0.0

                # --- 1A. PHẦN CẦU THANG TRONG Ô (TOÀN Ô HOẶC MỘT PHẦN Ô) ---
                if sw_rect is not None and sw_area > 1e-6:
                    stair_cnt += 1
                    sx0, sy0, sx1, sy1 = sw_rect
                    sw_lx = max(0.0, sx1 - sx0)
                    sw_ly = max(0.0, sy1 - sy0)
                    sw_dir_cur = str(info.stairwell.span_direction or "Y").upper()
                    sw_type_cur = str(getattr(info.stairwell, "stair_type_code", "2_ve_chu_U") or "2_ve_chu_U")
                    sw_dcn_span = sw_lx if sw_dir_cur == "Y" else sw_ly
                    st_ld = calc_stairwell_plan_loads(
                        story.height_m,
                        info.stairwell,
                        finishing_layers,
                        well_area_m2=sw_area,
                        well_span_dcn_m=sw_dcn_span,
                    )

                    p_self_std = st_ld["self_gk"] * sw_area
                    p_self_des = st_ld["self_gd"] * sw_area * gamma_n
                    p_fin_std = st_ld["finish_gk"] * sw_area
                    p_fin_des = st_ld["finish_gd"] * sw_area * gamma_n
                    p_live_std = st_ld["qk"] * sw_area
                    p_live_des = st_ld["qd"] * sw_area * gamma_n
                    st_g_std = p_self_std + p_fin_std
                    st_g_des = p_self_des + p_fin_des

                    src_std["BT bản thân sàn"] += p_self_std
                    src_des["BT bản thân sàn"] += p_self_des
                    src_std["Lớp hoàn thiện sàn"] += p_fin_std
                    src_des["Lớp hoàn thiện sàn"] += p_fin_des
                    src_std["Hoạt tải sàn & BC"] += p_live_std
                    src_des["Hoạt tải sàn & BC"] += p_live_des

                    stair_node = "Cầu thang bộ"
                    _add_flow(flow_std, "BT bản thân sàn", stair_node, p_self_std)
                    _add_flow(flow_des, "BT bản thân sàn", stair_node, p_self_des)
                    _add_flow(flow_std, "Lớp hoàn thiện sàn", stair_node, p_fin_std)
                    _add_flow(flow_des, "Lớp hoàn thiện sàn", stair_node, p_fin_des)
                    _add_flow(flow_std, "Hoạt tải sàn & BC", stair_node, p_live_std)
                    _add_flow(flow_des, "Hoạt tải sàn & BC", stair_node, p_live_des)

                    st_x_area = 0.0
                    st_y_area = 0.0
                    st_modes: List[str] = []

                    for sp in subpanels:
                        ov_area = _rect_overlap_area(
                            sp["x0"], sp["y0"], sp["x1"], sp["y1"],
                            sx0, sy0, sx1, sy1,
                        )
                        if ov_area <= 1e-9:
                            continue
                        st_mode, a_b, a_t, a_l, a_r = _split_stairwell_region(
                            sp["lx_m"],
                            sp["ly_m"],
                            ov_area,
                            bot_ok=(sp["bot_id"] in active_all_edges),
                            top_ok=(sp["top_id"] in active_all_edges),
                            left_ok=(sp["left_id"] in active_all_edges),
                            right_ok=(sp["right_id"] in active_all_edges),
                            span_direction=info.stairwell.span_direction,
                            stair_type_code=sw_type_cur,
                        )
                        st_modes.append(st_mode)
                        targets = prioritize_stair_dt_ct_targets(
                            story,
                            sw_rect,
                            active_all_edges,
                            [
                                (sp["bot_id"], a_b, "X"),
                                (sp["top_id"], a_t, "X"),
                                (sp["left_id"], a_l, "Y"),
                                (sp["right_id"], a_r, "Y"),
                            ],
                            landing_dt_beam_id=str(getattr(info.stairwell, "landing_dt_beam_id", "") or ""),
                            foot_ct_beam_id=str(getattr(info.stairwell, "foot_ct_beam_id", "") or ""),
                        )
                        if any(sub_a > 1e-9 for _, sub_a, _ in targets):
                            for eid, sub_a, axis_d in targets:
                                if sub_a <= 1e-9:
                                    continue
                                frac = sub_a / sw_area
                                if axis_d == "X":
                                    st_x_area += sub_a
                                else:
                                    st_y_area += sub_a
                                ed = _ensure_edge(eid)
                                g_s = st_g_std * frac
                                g_d = st_g_des * frac
                                q_s = p_live_std * frac
                                q_d = p_live_des * frac
                                ed["area"] += sub_a
                                ed["g_std"] += g_s
                                ed["g_des"] += g_d
                                ed["q_std"] += q_s
                                ed["q_des"] += q_d
                                ed["from_stair_std"] += g_s + q_s
                                ed["from_stair_des"] += g_d + q_d
                        else:
                            frac = ov_area / sw_area
                            g_s, g_d = st_g_std * frac, st_g_des * frac
                            q_s, q_d = p_live_std * frac, p_live_des * frac
                            direct_slab_to_col_std += g_s + q_s
                            direct_slab_to_col_des += g_d + q_d
                            for ax_c in bay_corners:
                                col_delta[ax_c]["beam_dead_std"] += 0.25 * g_s
                                col_delta[ax_c]["beam_dead_des"] += 0.25 * g_d
                                col_delta[ax_c]["beam_live_std"] += 0.25 * q_s
                                col_delta[ax_c]["beam_live_des"] += 0.25 * q_d
                                _add_flow(flow_std, stair_node, axis_pos_type[ax_c], 0.25 * (g_s + q_s))
                                _add_flow(flow_des, stair_node, axis_pos_type[ax_c], 0.25 * (g_d + q_d))

                    for ax_c in bay_corners:
                        col_delta[ax_c]["trib_area"] += 0.25 * sw_area

                    st_l1, st_l2 = min(sw_lx, sw_ly), max(sw_lx, sw_ly)
                    st_short = make_slab_panel_id("Cầu thang", stair_cnt)
                    eff_st_mode = st_modes[0] if len(st_modes) == 1 else f"{'/'.join(dict.fromkeys(st_modes))} (+DP)"
                    slab_items.append(
                        SlabLoadTransferItem(
                            story_index=s_idx,
                            story_tag=s_tag,
                            story_name=story.name,
                            panel_id=f"{st_short}-{s_tag}" if stair_cnt == 1 else f"{st_short}{stair_cnt}-{s_tag}",
                            sub_type="Cầu thang",
                            bay_key=bay_key,
                            lx_m=round(sw_lx, 2),
                            ly_m=round(sw_ly, 2),
                            area_m2=round(sw_area, 2),
                            thickness_mm=int(info.stairwell.waist_mm),
                            aspect_ratio=round(st_l2 / max(st_l1, 1e-6), 2),
                            work_mode=eff_st_mode,
                            gk_kN_m2=round(st_ld["total_gk"], 2),
                            gd_kN_m2=round(st_ld["total_gd"] * gamma_n, 2),
                            qk_kN_m2=round(st_ld["qk"], 2),
                            qd_kN_m2=round(st_ld["qd"] * gamma_n, 2),
                            total_std_kN=round(st_g_std + p_live_std, 2),
                            total_des_kN=round(st_g_des + p_live_des, 2),
                            area_to_x_edge_m2=round(0.5 * st_x_area, 2),
                            area_to_y_edge_m2=round(0.5 * st_y_area, 2),
                            finishing_preset=st_ld.get("stair_type_name", "Cầu thang bộ"),
                        )
                    )

                # --- 1B. PHẦN Ô SÀN CHÍNH / SÂN THƯỢNG (NẾU CÒN DIỆN TÍCH SÀN) ---
                if rem_slab_area <= 1e-6:
                    continue

                if mode == "Sân thượng":
                    roof_cnt += 1
                    p_short = make_slab_panel_id(mode, roof_cnt)
                else:
                    main_cnt += 1
                    p_short = make_slab_panel_id(mode, main_cnt)

                hs_mm = info.get_bay_thickness_mm(story, ix, iy)
                bay_cfg = info.get_bay_load_config(story, bay_key)
                panel_fin_layers = resolve_finishing_layers_for_preset(
                    bay_cfg.finishing_preset,
                    custom_presets=custom_presets,
                    fallback_layers=finishing_layers,
                )
                eff_usage = bay_cfg.usage_code if bay_cfg.usage_code else ("I1_SAN_THUONG" if mode == "Sân thượng" else story.usage)
                qk_ov = bay_cfg.qk_override_kN_m2 if bay_cfg.qk_override_kN_m2 >= 0.0 else None

                sl = calc_slab_loads(
                    hs_mm,
                    eff_usage,
                    panel_fin_layers,
                    partition_load_kN_m2=bay_cfg.partition_equiv_kN_m2,
                    extra_dead_kN_m2=bay_cfg.extra_dead_kN_m2,
                    qk_override_kN_m2=qk_ov,
                )

                # Quy đổi tường ngăn xây trực tiếp trên bản sàn (bảo toàn 100% Σ g_w * L_w)
                bay_pws = info.get_bay_partition_walls(story, bay_key)
                pw_res = calc_slab_partition_wall_equiv_load(bay_pws, rem_slab_area)

                p_self_std = sl["self_gk"] * rem_slab_area
                p_self_des = sl["self_gd"] * rem_slab_area * gamma_n
                p_fin_std = sl["finish_gk"] * rem_slab_area
                p_fin_des = sl["finish_gd"] * rem_slab_area * gamma_n
                p_part_std = sl["partition_gk"] * rem_slab_area + pw_res["total_gk_kN"]
                p_part_des = (sl["partition_gd"] * rem_slab_area + pw_res["total_gd_kN"]) * gamma_n
                p_extra_std = sl["extra_gk"] * rem_slab_area
                p_extra_des = sl["extra_gd"] * rem_slab_area * gamma_n
                p_live_std = sl["qk"] * rem_slab_area
                p_live_des = sl["qd"] * rem_slab_area * gamma_n

                bay_g_std = p_self_std + p_fin_std + p_part_std + p_extra_std
                bay_g_des = p_self_des + p_fin_des + p_part_des + p_extra_des

                src_std["BT bản thân sàn"] += p_self_std
                src_des["BT bản thân sàn"] += p_self_des
                src_std["Lớp hoàn thiện sàn"] += p_fin_std
                src_des["Lớp hoàn thiện sàn"] += p_fin_des
                src_std["Hoạt tải sàn & BC"] += p_live_std
                src_des["Hoạt tải sàn & BC"] += p_live_des
                _add_src(src_std, "Tường ngăn trên sàn", p_part_std)
                _add_src(src_des, "Tường ngăn trên sàn", p_part_des)
                _add_src(src_std, "Tải trọng đặc biệt", p_extra_std)
                _add_src(src_des, "Tải trọng đặc biệt", p_extra_des)

                slab_node_name = "Sàn chính & Sân thượng"
                _add_flow(flow_std, "BT bản thân sàn", slab_node_name, p_self_std)
                _add_flow(flow_des, "BT bản thân sàn", slab_node_name, p_self_des)
                _add_flow(flow_std, "Lớp hoàn thiện sàn", slab_node_name, p_fin_std)
                _add_flow(flow_des, "Lớp hoàn thiện sàn", slab_node_name, p_fin_des)
                _add_flow(flow_std, "Hoạt tải sàn & BC", slab_node_name, p_live_std)
                _add_flow(flow_des, "Hoạt tải sàn & BC", slab_node_name, p_live_des)
                _add_flow(flow_std, "Tường ngăn trên sàn", slab_node_name, p_part_std)
                _add_flow(flow_des, "Tường ngăn trên sàn", slab_node_name, p_part_des)
                _add_flow(flow_std, "Tải trọng đặc biệt", slab_node_name, p_extra_std)
                _add_flow(flow_des, "Tải trọng đặc biệt", slab_node_name, p_extra_des)

                tot_x_area = 0.0
                tot_y_area = 0.0
                sub_modes: List[str] = []

                for sp in subpanels:
                    ov_a = (
                        _rect_overlap_area(
                            sp["x0"], sp["y0"], sp["x1"], sp["y1"],
                            sw_rect[0], sw_rect[1], sw_rect[2], sw_rect[3],
                        )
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
                    sp_rem_area = max(0.0, sp["area_m2"] - ov_a - ov_ev) * gt_area_scale
                    if sp_rem_area <= 1e-9:
                        continue

                    sp_mode, a_bot, a_top, a_left, a_right = classify_and_split_panel(
                        sp["lx_m"],
                        sp["ly_m"],
                        bot_ok=(sp["bot_id"] in active_all_edges),
                        top_ok=(sp["top_id"] in active_all_edges),
                        left_ok=(sp["left_id"] in active_all_edges),
                        right_ok=(sp["right_id"] in active_all_edges),
                    )
                    sub_modes.append(sp_mode)
                    sp_tot_a = a_bot + a_top + a_left + a_right
                    if sp_tot_a > 1e-9:
                        scale_rem = sp_rem_area / sp_tot_a
                        targets = [
                            (sp["bot_id"], a_bot * scale_rem, "X"),
                            (sp["top_id"], a_top * scale_rem, "X"),
                            (sp["left_id"], a_left * scale_rem, "Y"),
                            (sp["right_id"], a_right * scale_rem, "Y"),
                        ]
                        for eid, sub_a, axis_d in targets:
                            if sub_a <= 1e-9:
                                continue
                            frac = sub_a / rem_slab_area
                            if axis_d == "X":
                                tot_x_area += sub_a
                            else:
                                tot_y_area += sub_a
                            ed = _ensure_edge(eid)
                            g_s = bay_g_std * frac
                            g_d = bay_g_des * frac
                            q_s = p_live_std * frac
                            q_d = p_live_des * frac
                            ed["area"] += sub_a
                            ed["g_std"] += g_s
                            ed["g_des"] += g_d
                            ed["q_std"] += q_s
                            ed["q_des"] += q_d
                            ed["from_main_std"] += g_s + q_s
                            ed["from_main_des"] += g_d + q_d
                    else:
                        frac = sp_rem_area / rem_slab_area
                        g_s, g_d = bay_g_std * frac, bay_g_des * frac
                        q_s, q_d = p_live_std * frac, p_live_des * frac
                        direct_slab_to_col_std += g_s + q_s
                        direct_slab_to_col_des += g_d + q_d
                        for ax_c in bay_corners:
                            col_delta[ax_c]["beam_dead_std"] += 0.25 * g_s
                            col_delta[ax_c]["beam_dead_des"] += 0.25 * g_d
                            col_delta[ax_c]["beam_live_std"] += 0.25 * q_s
                            col_delta[ax_c]["beam_live_des"] += 0.25 * q_d
                            _add_flow(flow_std, slab_node_name, axis_pos_type[ax_c], 0.25 * (g_s + q_s))
                            _add_flow(flow_des, slab_node_name, axis_pos_type[ax_c], 0.25 * (g_d + q_d))

                for ax_c in bay_corners:
                    col_delta[ax_c]["trib_area"] += 0.25 * rem_slab_area

                l1, l2 = min(lx, ly), max(lx, ly)
                ratio = round(l2 / max(l1, 1e-6), 2)
                eff_work_mode = sub_modes[0] if len(sub_modes) == 1 else f"{'/'.join(dict.fromkeys(sub_modes))} (+DP)"
                slab_items.append(
                    SlabLoadTransferItem(
                        story_index=s_idx,
                        story_tag=s_tag,
                        story_name=story.name,
                        panel_id=f"{p_short}-{s_tag}",
                        sub_type=mode,
                        bay_key=bay_key,
                        lx_m=round(lx, 2),
                        ly_m=round(ly, 2),
                        area_m2=round(rem_slab_area, 2),
                        thickness_mm=hs_mm,
                        aspect_ratio=ratio,
                        work_mode=eff_work_mode,
                        gk_kN_m2=round(bay_g_std / rem_slab_area, 2),
                        gd_kN_m2=round(bay_g_des / rem_slab_area, 2),
                        qk_kN_m2=round(sl["qk"], 2),
                        qd_kN_m2=round(sl["qd"] * gamma_n, 2),
                        total_std_kN=round(bay_g_std + p_live_std, 2),
                        total_des_kN=round(bay_g_des + p_live_des, 2),
                        area_to_x_edge_m2=round(0.5 * tot_x_area, 2),
                        area_to_y_edge_m2=round(0.5 * tot_y_area, 2),
                        finishing_preset=bay_cfg.finishing_preset,
                        partition_gk_kN_m2=round(p_part_std / rem_slab_area, 2),
                        extra_dead_kN_m2=round(p_extra_std / rem_slab_area, 2),
                    )
                )

        from core.analysis.load_transfer_balcony_special import _transfer_story_balconies_and_special_loads

        direct_slab_to_col_std, direct_slab_to_col_des = _transfer_story_balconies_and_special_loads(
            info=info,
            story=story,
            s_idx=s_idx,
            s_tag=s_tag,
            finishing_layers=finishing_layers,
            gamma_n=gamma_n,
            grid=grid,
            x_coords=x_coords,
            y_coords=y_coords,
            x_spans=x_spans,
            y_spans=y_spans,
            x_labels=x_labels,
            y_labels=y_labels,
            nx_axes=nx_axes,
            ny_axes=ny_axes,
            axis_pos_type=axis_pos_type,
            balcony_railing_kN_m=balcony_railing_kN_m,
            custom_presets=custom_presets,
            active_grid_edges=active_grid_edges,
            active_all_edges=active_all_edges,
            _ensure_edge=_ensure_edge,
            src_std=src_std,
            src_des=src_des,
            flow_std=flow_std,
            flow_des=flow_des,
            col_delta=col_delta,
            slab_items=slab_items,
            special_load_items=special_load_items,
            direct_slab_to_col_std=direct_slab_to_col_std,
            direct_slab_to_col_des=direct_slab_to_col_des,
        )

        # ---------------------------------------------------------------------
        # CẤP 2: HỆ DẦM ĐANG BẬT (DẦM CHÍNH X, DẦM DỌC Y, DẦM PHỤ DP) -> CỘT
        # ---------------------------------------------------------------------
        st_walls = info.get_story_walls(story)
        wall_by_grid_beam: Dict[str, WallSegment] = {}
        wall_by_dp_beam: Dict[str, WallSegment] = {}
        for w in st_walls:
            w_dir = str(w.direction).upper()
            if w_dir == "DP" or (w.beam_id and not w.beam_id.startswith(("BX-", "BY-"))):
                dp_key = w.beam_id if w.beam_id else w.axis_label
                wall_by_dp_beam[dp_key] = w
            else:
                g_key = w.beam_id if w.beam_id else f"B{w_dir}-{w.axis_label}-{w.span_index}"
                wall_by_grid_beam[g_key] = w

        grid_edges: List[Tuple[str, str, str, float, str, str, bool]] = []
        for iy, y_lbl in enumerate(y_labels):
            is_perim_x = (iy == 0) or (iy == ny_axes - 1)
            for ix, span_x in enumerate(x_spans):
                grid_edges.append(
                    (
                        f"BX-{y_lbl}-{ix}",
                        f"DC-{y_lbl}({x_labels[ix]}-{x_labels[ix + 1]})",
                        "Dầm chính",
                        span_x,
                        make_column_axis_id(x_labels[ix], y_lbl),
                        make_column_axis_id(x_labels[ix + 1], y_lbl),
                        is_perim_x,
                    )
                )
        for ix, x_lbl in enumerate(x_labels):
            is_perim_y = (ix == 0) or (ix == nx_axes - 1)
            for iy, span_y in enumerate(y_spans):
                grid_edges.append(
                    (
                        f"BY-{x_lbl}-{iy}",
                        f"DD-{x_lbl}({y_labels[iy]}-{y_labels[iy + 1]})",
                        "Dầm dọc",
                        span_y,
                        make_column_axis_id(x_lbl, y_labels[iy]),
                        make_column_axis_id(x_lbl, y_labels[iy + 1]),
                        is_perim_y,
                    )
                )

        # 2A. Tuyến dầm lưới ĐANG BẬT
        for eid, def_lbl, def_btype, span_m, node_i, node_j, is_perim in grid_edges:
            bm = grid_beam_by_id.get(eid)
            if bm is None or not bool(bm.active):
                continue

            b_mm = int(bm.b_mm)
            h_mm = int(bm.h_mm)
            b_type = bm.beam_type if bm is not None else def_btype
            b_lbl = bm.label if bm is not None else def_lbl

            g_self_std_m = (b_mm / 1000.0) * (h_mm / 1000.0) * 25.0
            g_self_des_m = g_self_std_m * 1.1 * gamma_n
            p_self_std = g_self_std_m * span_m
            p_self_des = g_self_des_m * span_m

            w_seg = wall_by_grid_beam.get(eid)
            g_wall_std_m, g_wall_des_m = 0.0, 0.0
            if w_seg is not None and w_seg.thickness_mm > 0:
                if not (story.is_roof and not is_perim and not story.walls):
                    h_bm_for_w = h_mm if h_mm > 0 else info.preliminary.main_beam_h_mm
                    h_w = get_wall_height_on_story_beam_m(info, s_idx, h_bm_for_w, is_perim, w_seg.custom_height_m)
                    wl = calc_wall_line_load(
                        h_w,
                        w_seg.thickness_mm,
                        brick_type=w_seg.brick_type,
                        opening_ratio=0.0 if (story.is_roof and is_perim and w_seg.custom_height_m <= 0.0) else w_seg.opening_ratio,
                    )
                    g_wall_std_m = wl["gk_kN_m"]
                    g_wall_des_m = wl["gd_kN_m"] * gamma_n
            p_wall_std = g_wall_std_m * span_m
            p_wall_des = g_wall_des_m * span_m

            ed = edge_slab.get(eid)
            trib_a = ed["area"] if ed else 0.0
            p_slab_g_std = ed["g_std"] if ed else 0.0
            p_slab_g_des = ed["g_des"] if ed else 0.0
            p_slab_q_std = ed["q_std"] if ed else 0.0
            p_slab_q_des = ed["q_des"] if ed else 0.0
            p_spec_g_std = ed["g_spec_std"] if ed else 0.0
            p_spec_g_des = ed["g_spec_des"] if ed else 0.0
            p_spec_q_std = ed["q_spec_std"] if ed else 0.0
            p_spec_q_des = ed["q_spec_des"] if ed else 0.0

            # Cộng tải tập trung Cột cấy đặt lên đúng đoạn dầm chuyển này (phân phối đòn bẩy về 2 gối khớp FEM)
            pc_list = planted_pts_by_story_beam.get((s_idx, eid), [])
            p_pc_g_std = p_pc_g_des = p_pc_q_std = p_pc_q_des = 0.0
            pc_end_i_gd_s = pc_end_j_gd_s = pc_end_i_gd_d = pc_end_j_gd_d = 0.0
            pc_end_i_q_s = pc_end_j_q_s = pc_end_i_q_d = pc_end_j_q_d = 0.0
            for pc_rec in pc_list:
                gs_pc = float(pc_rec["R_dead_std_kN"])
                gd_pc = float(pc_rec["R_dead_des_kN"]) * gamma_n
                qs_pc = float(pc_rec["R_live_std_kN"])
                qd_pc = float(pc_rec["R_live_des_kN"]) * gamma_n
                r_pc = max(0.0, min(1.0, float(pc_rec["pos_ratio"])))
                wl_pc, wr_pc = 1.0 - r_pc, r_pc
                p_pc_g_std += gs_pc
                p_pc_g_des += gd_pc
                p_pc_q_std += qs_pc
                p_pc_q_des += qd_pc
                pc_end_i_gd_s += gs_pc * wl_pc
                pc_end_j_gd_s += gs_pc * wr_pc
                pc_end_i_gd_d += gd_pc * wl_pc
                pc_end_j_gd_d += gd_pc * wr_pc
                pc_end_i_q_s += qs_pc * wl_pc
                pc_end_j_q_s += qs_pc * wr_pc
                pc_end_i_q_d += qd_pc * wl_pc
                pc_end_j_q_d += qd_pc * wr_pc
                _add_src(src_std, "Tải trọng đặc biệt", gs_pc + qs_pc)
                _add_src(src_des, "Tải trọng đặc biệt", gd_pc + qd_pc)

            p_dead_base_std = p_self_std + p_wall_std + p_slab_g_std + p_spec_g_std
            p_dead_base_des = p_self_des + p_wall_des + p_slab_g_des + p_spec_g_des
            p_live_base_std = p_slab_q_std + p_spec_q_std
            p_live_base_des = p_slab_q_des + p_spec_q_des

            p_dead_std = p_dead_base_std + p_pc_g_std
            p_dead_des = p_dead_base_des + p_pc_g_des
            p_live_std = p_live_base_std + p_pc_q_std
            p_live_des = p_live_base_des + p_pc_q_des
            p_tot_std = p_dead_std + p_live_std
            p_tot_des = p_dead_des + p_live_des

            raw_beams_tot_std += p_tot_std
            raw_beams_tot_des += p_tot_des

            src_std["BT bản thân dầm"] += p_self_std
            src_des["BT bản thân dầm"] += p_self_des
            src_std["Tường xây trên dầm"] += p_wall_std
            src_des["Tường xây trên dầm"] += p_wall_des

            beam_group = b_type if b_type in ("Dầm chính", "Dầm dọc", "Dầm phụ") else "Dầm chính"
            _add_flow(flow_std, "BT bản thân dầm", beam_group, p_self_std)
            _add_flow(flow_des, "BT bản thân dầm", beam_group, p_self_des)
            _add_flow(flow_std, "Tường xây trên dầm", beam_group, p_wall_std)
            _add_flow(flow_des, "Tường xây trên dầm", beam_group, p_wall_des)
            if p_pc_g_std + p_pc_q_std > 1e-9:
                _add_flow(flow_std, "Tải trọng đặc biệt", beam_group, p_pc_g_std + p_pc_q_std)
                _add_flow(flow_des, "Tải trọng đặc biệt", beam_group, p_pc_g_des + p_pc_q_des)
            if ed:
                _add_flow(flow_std, "Sàn chính & Sân thượng", beam_group, ed["from_main_std"])
                _add_flow(flow_des, "Sàn chính & Sân thượng", beam_group, ed["from_main_des"])
                _add_flow(flow_std, "Ban công", beam_group, ed["from_bc_std"])
                _add_flow(flow_des, "Ban công", beam_group, ed["from_bc_des"])
                _add_flow(flow_std, "Cầu thang bộ", beam_group, ed["from_stair_std"])
                _add_flow(flow_des, "Cầu thang bộ", beam_group, ed["from_stair_des"])

            for end_ax, pc_gd_s, pc_gd_d, pc_q_s, pc_q_d in (
                (node_i, pc_end_i_gd_s, pc_end_i_gd_d, pc_end_i_q_s, pc_end_i_q_d),
                (node_j, pc_end_j_gd_s, pc_end_j_gd_d, pc_end_j_q_s, pc_end_j_q_d),
            ):
                col_delta[end_ax]["beam_dead_std"] += 0.5 * p_dead_base_std + pc_gd_s
                col_delta[end_ax]["beam_dead_des"] += 0.5 * p_dead_base_des + pc_gd_d
                col_delta[end_ax]["beam_live_std"] += 0.5 * p_live_base_std + pc_q_s
                col_delta[end_ax]["beam_live_des"] += 0.5 * p_live_base_des + pc_q_d
                _add_flow(flow_std, beam_group, axis_pos_type[end_ax], 0.5 * (p_dead_base_std + p_live_base_std) + pc_gd_s + pc_q_s)
                _add_flow(flow_des, beam_group, axis_pos_type[end_ax], 0.5 * (p_dead_base_des + p_live_base_des) + pc_gd_d + pc_q_d)

            beam_items.append(
                BeamLoadTransferItem(
                    story_index=s_idx,
                    story_tag=s_tag,
                    story_name=story.name,
                    beam_id=eid,
                    full_id=make_beam_full_id(b_lbl, s_idx),
                    beam_type=beam_group,
                    b_mm=b_mm,
                    h_mm=h_mm,
                    length_m=round(span_m, 2),
                    trib_slab_area_m2=round(trib_a, 2),
                    g_self_std_kN_m=round(g_self_std_m, 2),
                    g_self_des_kN_m=round(g_self_des_m, 2),
                    g_wall_std_kN_m=round(g_wall_std_m, 2),
                    g_wall_des_kN_m=round(g_wall_des_m, 2),
                    g_slab_std_kN_m=round(p_slab_g_std / max(span_m, 1e-6), 2),
                    g_slab_des_kN_m=round(p_slab_g_des / max(span_m, 1e-6), 2),
                    q_slab_std_kN_m=round(p_live_std / max(span_m, 1e-6), 2),
                    q_slab_des_kN_m=round(p_live_des / max(span_m, 1e-6), 2),
                    total_line_std_kN_m=round(p_tot_std / max(span_m, 1e-6), 2),
                    total_line_des_kN_m=round(p_tot_des / max(span_m, 1e-6), 2),
                    total_std_kN=round(p_tot_std, 2),
                    total_des_kN=round(p_tot_des, 2),
                    end_node_i=node_i,
                    end_node_j=node_j,
                    reaction_each_end_std_kN=round(0.5 * p_tot_std, 2),
                    reaction_each_end_des_kN=round(0.5 * p_tot_des, 2),
                    g_special_std_kN_m=round(p_spec_g_std / max(span_m, 1e-6), 2),
                    g_special_des_kN_m=round(p_spec_g_des / max(span_m, 1e-6), 2),
                )
            )

        # 2B. Dầm phụ DP (tự trọng + tường xây trên DP + tải sàn/thang + tải đặc biệt)
        for bm in story.beams:
            if not bm.is_secondary or not bm.active:
                continue
            span_m = bm.length_m
            if span_m <= 1e-4:
                continue

            g_self_std_m = (bm.b_mm / 1000.0) * (bm.h_mm / 1000.0) * 25.0
            g_self_des_m = g_self_std_m * 1.1 * gamma_n
            p_self_std = g_self_std_m * span_m
            p_self_des = g_self_des_m * span_m

            g_wall_std_m, g_wall_des_m = 0.0, 0.0
            dp_w_seg = wall_by_dp_beam.get(bm.beam_id) or wall_by_dp_beam.get(bm.label)
            if dp_w_seg is not None and dp_w_seg.thickness_mm > 0:
                h_w = get_wall_height_on_story_beam_m(info, s_idx, bm.h_mm, False, dp_w_seg.custom_height_m)
                wl = calc_wall_line_load(
                    h_w,
                    dp_w_seg.thickness_mm,
                    brick_type=dp_w_seg.brick_type,
                    opening_ratio=dp_w_seg.opening_ratio,
                )
                g_wall_std_m = wl["gk_kN_m"]
                g_wall_des_m = wl["gd_kN_m"] * gamma_n
            p_wall_std = g_wall_std_m * span_m
            p_wall_des = g_wall_des_m * span_m

            ed = edge_slab.get(bm.beam_id)
            trib_a = ed["area"] if ed else 0.0
            p_slab_g_std = ed["g_std"] if ed else 0.0
            p_slab_g_des = ed["g_des"] if ed else 0.0
            p_slab_q_std = ed["q_std"] if ed else 0.0
            p_slab_q_des = ed["q_des"] if ed else 0.0
            p_spec_g_std = ed["g_spec_std"] if ed else 0.0
            p_spec_g_des = ed["g_spec_des"] if ed else 0.0
            p_spec_q_std = ed["q_spec_std"] if ed else 0.0
            p_spec_q_des = ed["q_spec_des"] if ed else 0.0

            p_dead_std = p_self_std + p_wall_std + p_slab_g_std + p_spec_g_std
            p_dead_des = p_self_des + p_wall_des + p_slab_g_des + p_spec_g_des
            p_live_std = p_slab_q_std + p_spec_q_std
            p_live_des = p_slab_q_des + p_spec_q_des
            p_tot_std = p_dead_std + p_live_std
            p_tot_des = p_dead_des + p_live_des

            raw_beams_tot_std += p_tot_std
            raw_beams_tot_des += p_tot_des

            src_std["BT bản thân dầm"] += p_self_std
            src_des["BT bản thân dầm"] += p_self_des
            src_std["Tường xây trên dầm"] += p_wall_std
            src_des["Tường xây trên dầm"] += p_wall_des

            _add_flow(flow_std, "BT bản thân dầm", "Dầm phụ", p_self_std)
            _add_flow(flow_des, "BT bản thân dầm", "Dầm phụ", p_self_des)
            _add_flow(flow_std, "Tường xây trên dầm", "Dầm phụ", p_wall_std)
            _add_flow(flow_des, "Tường xây trên dầm", "Dầm phụ", p_wall_des)
            if ed:
                _add_flow(flow_std, "Sàn chính & Sân thượng", "Dầm phụ", ed["from_main_std"])
                _add_flow(flow_des, "Sàn chính & Sân thượng", "Dầm phụ", ed["from_main_des"])
                _add_flow(flow_std, "Ban công", "Dầm phụ", ed["from_bc_std"])
                _add_flow(flow_des, "Ban công", "Dầm phụ", ed["from_bc_des"])
                _add_flow(flow_std, "Cầu thang bộ", "Dầm phụ", ed["from_stair_std"])
                _add_flow(flow_des, "Cầu thang bộ", "Dầm phụ", ed["from_stair_des"])

            end1_nodes = _distribute_point_to_grid_nodes(bm.x1_m, bm.y1_m, x_coords, y_coords, x_labels, y_labels)
            end2_nodes = _distribute_point_to_grid_nodes(bm.x2_m, bm.y2_m, x_coords, y_coords, x_labels, y_labels)
            for node_list in (end1_nodes, end2_nodes):
                for ax_n, wt in node_list:
                    col_delta[ax_n]["beam_dead_std"] += 0.5 * p_dead_std * wt
                    col_delta[ax_n]["beam_dead_des"] += 0.5 * p_dead_des * wt
                    col_delta[ax_n]["beam_live_std"] += 0.5 * p_live_std * wt
                    col_delta[ax_n]["beam_live_des"] += 0.5 * p_live_des * wt
                    _add_flow(flow_std, "Dầm phụ", axis_pos_type[ax_n], 0.5 * p_tot_std * wt)
                    _add_flow(flow_des, "Dầm phụ", axis_pos_type[ax_n], 0.5 * p_tot_des * wt)

            for end_idx, (ex, ey) in enumerate(((bm.x1_m, bm.y1_m), (bm.x2_m, bm.y2_m))):
                sup_eid, pos_a = _find_supporting_grid_beam(ex, ey, info, active_grid_edges)
                dp_support_reactions.append(
                    {
                        "story_index": s_idx,
                        "story_name": story.name,
                        "dp_beam_id": bm.beam_id,
                        "dp_full_id": make_beam_full_id(bm.label, s_idx),
                        "end_index": end_idx,
                        "x_m": round(ex, 4),
                        "y_m": round(ey, 4),
                        "support_grid_beam_id": sup_eid,
                        "dist_from_start_m": pos_a,
                        "R_dead_std_kN": round(0.5 * p_dead_std, 4),
                        "R_dead_des_kN": round(0.5 * p_dead_des / max(gamma_n, 1e-6), 4),
                        "R_live_std_kN": round(0.5 * p_live_std, 4),
                        "R_live_des_kN": round(0.5 * p_live_des / max(gamma_n, 1e-6), 4),
                    }
                )

            beam_items.append(
                BeamLoadTransferItem(
                    story_index=s_idx,
                    story_tag=s_tag,
                    story_name=story.name,
                    beam_id=bm.beam_id,
                    full_id=make_beam_full_id(bm.label, s_idx),
                    beam_type="Dầm phụ",
                    b_mm=int(bm.b_mm),
                    h_mm=int(bm.h_mm),
                    length_m=round(span_m, 2),
                    trib_slab_area_m2=round(trib_a, 2),
                    g_self_std_kN_m=round(g_self_std_m, 2),
                    g_self_des_kN_m=round(g_self_des_m, 2),
                    g_wall_std_kN_m=round(g_wall_std_m, 2),
                    g_wall_des_kN_m=round(g_wall_des_m, 2),
                    g_slab_std_kN_m=round(p_slab_g_std / max(span_m, 1e-6), 2),
                    g_slab_des_kN_m=round(p_slab_g_des / max(span_m, 1e-6), 2),
                    q_slab_std_kN_m=round(p_live_std / max(span_m, 1e-6), 2),
                    q_slab_des_kN_m=round(p_live_des / max(span_m, 1e-6), 2),
                    total_line_std_kN_m=round(p_tot_std / max(span_m, 1e-6), 2),
                    total_line_des_kN_m=round(p_tot_des / max(span_m, 1e-6), 2),
                    total_std_kN=round(p_tot_std, 2),
                    total_des_kN=round(p_tot_des, 2),
                    end_node_i=end1_nodes[0][0] if end1_nodes else "",
                    end_node_j=end2_nodes[0][0] if end2_nodes else "",
                    reaction_each_end_std_kN=round(0.5 * p_tot_std, 2),
                    reaction_each_end_des_kN=round(0.5 * p_tot_des, 2),
                    g_special_std_kN_m=round(p_spec_g_std / max(span_m, 1e-6), 2),
                    g_special_des_kN_m=round(p_spec_g_des / max(span_m, 1e-6), 2),
                )
            )

        # Trọng lượng bản thân Cột tầng s_idx (chỉ tính các cột đang bật active)
        for ix, xl in enumerate(x_labels):
            for iy, yl in enumerate(y_labels):
                ax = make_column_axis_id(xl, yl)
                if hasattr(info, "is_column_active") and not info.is_column_active(ax, story_index=s_idx):
                    continue
                cb, ch = info.get_column_section_mm(story, ax)
                c_std = (cb / 1000.0) * (ch / 1000.0) * 25.0 * story.height_m
                c_des = c_std * 1.1 * gamma_n
                col_delta[ax]["col_self_std"] = c_std
                col_delta[ax]["col_self_des"] = c_des
                src_std["BT bản thân cột"] += c_std
                src_des["BT bản thân cột"] += c_des
                _add_flow(flow_std, "BT bản thân cột", axis_pos_type[ax], c_std)
                _add_flow(flow_des, "BT bản thân cột", axis_pos_type[ax], c_des)

        # Điều hướng tải trọng đặt tại các giao trục đã bỏ cột sang cột hoạt động gần nhất (bảo toàn 100% lực)
        if hasattr(info, "is_column_active"):
            active_axes_coords = [
                (make_column_axis_id(x_labels[ix], y_labels[iy]), float(x_coords[ix]), float(y_coords[iy]))
                for ix in range(nx_axes)
                for iy in range(ny_axes)
                if info.is_column_active(make_column_axis_id(x_labels[ix], y_labels[iy]), story_index=s_idx)
            ]
            if active_axes_coords and len(active_axes_coords) < nx_axes * ny_axes:
                for ix in range(nx_axes):
                    for iy in range(ny_axes):
                        ax = make_column_axis_id(x_labels[ix], y_labels[iy])
                        if info.is_column_active(ax, story_index=s_idx):
                            continue
                        d_in = col_delta[ax]
                        if (
                            d_in["beam_dead_std"] <= 1e-9
                            and d_in["beam_live_std"] <= 1e-9
                            and d_in["trib_area"] <= 1e-9
                        ):
                            continue
                        x0_i, y0_i = float(x_coords[ix]), float(y_coords[iy])
                        # Ưu tiên dò theo dầm lưới active trên 4 hướng (-X, +X, -Y, +Y) và DỪNG tại cột hoạt động đầu tiên mỗi hướng
                        # (Đảm bảo đầu tự do dầm công-xôn dồn 100% về đúng cột ngàm, không chia loãng sang cột phía sau)
                        beam_cands: List[Tuple[str, float]] = []
                        for _dx_s in (-1, 1):
                            _cx = ix
                            while True:
                                _nx = _cx + _dx_s
                                if not (0 <= _nx < nx_axes):
                                    break
                                _eid_x = f"BX-{y_labels[iy]}-{min(_cx, _nx)}"
                                if _eid_x not in active_grid_edges:
                                    break
                                _ax_nb = make_column_axis_id(x_labels[_nx], y_labels[iy])
                                if info.is_column_active(_ax_nb, story_index=s_idx):
                                    beam_cands.append((_ax_nb, max(0.2, abs(float(x_coords[_nx]) - x0_i))))
                                    break
                                _cx = _nx
                        for _dy_s in (-1, 1):
                            _cy = iy
                            while True:
                                _ny = _cy + _dy_s
                                if not (0 <= _ny < ny_axes):
                                    break
                                _eid_y = f"BY-{x_labels[ix]}-{min(_cy, _ny)}"
                                if _eid_y not in active_grid_edges:
                                    break
                                _ax_nb = make_column_axis_id(x_labels[ix], y_labels[_ny])
                                if info.is_column_active(_ax_nb, story_index=s_idx):
                                    beam_cands.append((_ax_nb, max(0.2, abs(float(y_coords[_ny]) - y0_i))))
                                    break
                                _cy = _ny

                        if beam_cands:
                            cands = beam_cands
                        else:
                            same_line = [
                                (a_k, max(0.2, ((xa - x0_i) ** 2 + (ya - y0_i) ** 2) ** 0.5))
                                for a_k, xa, ya in active_axes_coords
                                if abs(xa - x0_i) < 1e-4 or abs(ya - y0_i) < 1e-4
                            ]
                            cands = sorted(same_line, key=lambda t: t[1])[:4] if same_line else sorted(
                                [(a_k, max(0.2, ((xa - x0_i) ** 2 + (ya - y0_i) ** 2) ** 0.5)) for a_k, xa, ya in active_axes_coords],
                                key=lambda t: t[1],
                            )[:2]
                        inv_sum = sum(1.0 / dist for _, dist in cands)
                        for a_dst, dist in cands:
                            w_share = (1.0 / dist) / max(inv_sum, 1e-9)
                            for fld in ("trib_area", "beam_dead_std", "beam_dead_des", "beam_live_std", "beam_live_des"):
                                col_delta[a_dst][fld] += d_in[fld] * w_share
                        for fld in ("trib_area", "beam_dead_std", "beam_dead_des", "beam_live_std", "beam_live_des"):
                            d_in[fld] = 0.0

        story_col_delta.append(col_delta)

    return (
        direct_slab_to_col_std,
        direct_slab_to_col_des,
        raw_beams_tot_std,
        raw_beams_tot_des,
    )
