"""Truyền tải Ban công 4 phía (Trước/Sau/Trái/Phải) & Tải trọng đặc biệt từng tầng (tách từ load_transfer_story_pass.py)."""

from __future__ import annotations

from typing import Any, Callable, Dict, List, Set, Tuple

from core.analysis.load_transfer_geometry import (
    SlabLoadTransferItem,
    _add_flow,
    _add_src,
    _distribute_point_to_grid_nodes,
    build_bay_subpanels,
    classify_and_split_panel,
)
from core.loads.dead_live_load import (
    SlabLayer,
    calc_slab_loads,
    resolve_finishing_layers_for_preset,
)
from models.project_model import ProjectInfo, StoryConfig, make_column_axis_id


def _transfer_story_balconies_and_special_loads(
    info: ProjectInfo,
    story: StoryConfig,
    s_idx: int,
    s_tag: str,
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
    active_grid_edges: Set[str],
    active_all_edges: Set[str],
    _ensure_edge: Callable[[str], Dict[str, float]],
    src_std: Dict[str, float],
    src_des: Dict[str, float],
    flow_std: Dict[Tuple[str, str], float],
    flow_des: Dict[Tuple[str, str], float],
    col_delta: Dict[str, Dict[str, float]],
    slab_items: List[SlabLoadTransferItem],
    special_load_items: List[Dict[str, Any]],
    direct_slab_to_col_std: float,
    direct_slab_to_col_des: float,
) -> Tuple[float, float]:
    """Xử lý truyền tải Ban công 4 phía (BC-FRONT/REAR/LEFT/RIGHT) & Tải trọng đặc biệt của tầng s_idx."""
    # Ban công mặt tiền & mặt hậu (kể cấu hình tải riêng từng ban công & tải lan can mép ngoài)
    bc_defs = []
    if story.front_cantilever_m > 0:
        bc_defs.append(
            (
                "BC-FRONT",
                f"BC-Truoc-{s_tag}",
                float(story.front_cantilever_m),
                int(getattr(story, "front_cantilever_h_mm", info.preliminary.slab_h_mm)),
                0,
            )
        )
    if story.rear_cantilever_m > 0:
        bc_defs.append(
            (
                "BC-REAR",
                f"BC-Sau-{s_tag}",
                float(story.rear_cantilever_m),
                int(getattr(story, "rear_cantilever_h_mm", info.preliminary.slab_h_mm)),
                ny_axes - 1,
            )
        )

    for bc_key, bc_id, bc_len, bc_h, y_edge_idx in bc_defs:
        bc_cfg = info.get_bay_load_config(story, bc_key)
        bc_fin_layers = resolve_finishing_layers_for_preset(
            bc_cfg.finishing_preset,
            custom_presets=custom_presets,
            fallback_layers=finishing_layers,
        )
        bc_usage = bc_cfg.usage_code if bc_cfg.usage_code else "A1_BAN_CONG"
        bc_qk_ov = bc_cfg.qk_override_kN_m2 if bc_cfg.qk_override_kN_m2 >= 0.0 else None
        sl_bc = calc_slab_loads(
            bc_h,
            bc_usage,
            bc_fin_layers,
            partition_load_kN_m2=bc_cfg.partition_equiv_kN_m2,
            extra_dead_kN_m2=bc_cfg.extra_dead_kN_m2,
            qk_override_kN_m2=bc_qk_ov,
        )
        bc_area_tot = grid.total_width_m * bc_len

        p_self_std = sl_bc["self_gk"] * bc_area_tot
        p_self_des = sl_bc["self_gd"] * bc_area_tot * gamma_n
        p_fin_std = sl_bc["finish_gk"] * bc_area_tot
        p_fin_des = sl_bc["finish_gd"] * bc_area_tot * gamma_n
        p_part_std = sl_bc["partition_gk"] * bc_area_tot
        p_part_des = sl_bc["partition_gd"] * bc_area_tot * gamma_n
        p_extra_std = sl_bc["extra_gk"] * bc_area_tot + balcony_railing_kN_m * grid.total_width_m
        p_extra_des = (sl_bc["extra_gd"] * bc_area_tot + balcony_railing_kN_m * grid.total_width_m * 1.1) * gamma_n
        p_live_std = sl_bc["qk"] * bc_area_tot
        p_live_des = sl_bc["qd"] * bc_area_tot * gamma_n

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

        bc_node = "Ban công"
        _add_flow(flow_std, "BT bản thân sàn", bc_node, p_self_std)
        _add_flow(flow_des, "BT bản thân sàn", bc_node, p_self_des)
        _add_flow(flow_std, "Lớp hoàn thiện sàn", bc_node, p_fin_std)
        _add_flow(flow_des, "Lớp hoàn thiện sàn", bc_node, p_fin_des)
        _add_flow(flow_std, "Hoạt tải sàn & BC", bc_node, p_live_std)
        _add_flow(flow_des, "Hoạt tải sàn & BC", bc_node, p_live_des)
        _add_flow(flow_std, "Tường ngăn trên sàn", bc_node, p_part_std)
        _add_flow(flow_des, "Tường ngăn trên sàn", bc_node, p_part_des)
        _add_flow(flow_std, "Tải trọng đặc biệt", bc_node, p_extra_std)
        _add_flow(flow_des, "Tải trọng đặc biệt", bc_node, p_extra_des)

        bc_g_tot_std = p_self_std + p_fin_std + p_part_std + p_extra_std
        bc_g_tot_des = p_self_des + p_fin_des + p_part_des + p_extra_des

        y_lbl_edge = y_labels[y_edge_idx]
        for ix, lx in enumerate(x_spans):
            sub_a = lx * bc_len
            frac_x = lx / max(grid.total_width_m, 1e-9)
            g_s = bc_g_tot_std * frac_x
            g_d = bc_g_tot_des * frac_x
            q_s = p_live_std * frac_x
            q_d = p_live_des * frac_x

            ax_l = make_column_axis_id(x_labels[ix], y_lbl_edge)
            ax_r = make_column_axis_id(x_labels[ix + 1], y_lbl_edge)
            col_delta[ax_l]["trib_area"] += 0.5 * sub_a
            col_delta[ax_r]["trib_area"] += 0.5 * sub_a

            edge_id = f"BX-{y_lbl_edge}-{ix}"
            if edge_id in active_grid_edges:
                ed = _ensure_edge(edge_id)
                ed["area"] += sub_a
                ed["g_std"] += g_s
                ed["g_des"] += g_d
                ed["q_std"] += q_s
                ed["q_des"] += q_d
                ed["from_bc_std"] += g_s + q_s
                ed["from_bc_des"] += g_d + q_d
            else:
                direct_slab_to_col_std += g_s + q_s
                direct_slab_to_col_des += g_d + q_d
                for ax_end in (ax_l, ax_r):
                    col_delta[ax_end]["beam_dead_std"] += 0.5 * g_s
                    col_delta[ax_end]["beam_dead_des"] += 0.5 * g_d
                    col_delta[ax_end]["beam_live_std"] += 0.5 * q_s
                    col_delta[ax_end]["beam_live_des"] += 0.5 * q_d
                    _add_flow(flow_std, bc_node, axis_pos_type[ax_end], 0.5 * (g_s + q_s))
                    _add_flow(flow_des, bc_node, axis_pos_type[ax_end], 0.5 * (g_d + q_d))

        slab_items.append(
            SlabLoadTransferItem(
                story_index=s_idx,
                story_tag=s_tag,
                story_name=story.name,
                panel_id=bc_id,
                sub_type="Ban công",
                bay_key=bc_key,
                lx_m=round(grid.total_width_m, 2),
                ly_m=round(bc_len, 2),
                area_m2=round(bc_area_tot, 2),
                thickness_mm=bc_h,
                aspect_ratio=round(grid.total_width_m / max(bc_len, 0.1), 2),
                work_mode="Công xôn",
                gk_kN_m2=round(bc_g_tot_std / max(bc_area_tot, 1e-6), 2),
                gd_kN_m2=round(bc_g_tot_des / max(bc_area_tot, 1e-6), 2),
                qk_kN_m2=round(sl_bc["qk"], 2),
                qd_kN_m2=round(sl_bc["qd"] * gamma_n, 2),
                total_std_kN=round(bc_g_tot_std + p_live_std, 2),
                total_des_kN=round(bc_g_tot_des + p_live_des, 2),
                area_to_x_edge_m2=round(bc_area_tot, 2),
                area_to_y_edge_m2=0.0,
                finishing_preset=bc_cfg.finishing_preset,
                partition_gk_kN_m2=round(p_part_std / max(bc_area_tot, 1e-6), 2),
                extra_dead_kN_m2=round(p_extra_std / max(bc_area_tot, 1e-6), 2),
            )
        )

    # Ban công hông trái & hông phải (nhà lô góc 2 mặt tiền — truyền lên dầm dọc biên trục 1 / trục cuối)
    bc_side_defs = []
    _lc_m = float(getattr(story, "left_cantilever_m", 0.0) or 0.0)
    _rc_m = float(getattr(story, "right_cantilever_m", 0.0) or 0.0)
    if _lc_m > 1e-4:
        bc_side_defs.append(
            ("BC-LEFT", f"BC-Trai-{s_tag}", _lc_m, int(getattr(story, "left_cantilever_h_mm", info.preliminary.slab_h_mm)), 0)
        )
    if _rc_m > 1e-4:
        bc_side_defs.append(
            ("BC-RIGHT", f"BC-Phai-{s_tag}", _rc_m, int(getattr(story, "right_cantilever_h_mm", info.preliminary.slab_h_mm)), nx_axes - 1)
        )

    for bc_key, bc_id, bc_len, bc_h, x_edge_idx in bc_side_defs:
        bc_cfg = info.get_bay_load_config(story, bc_key)
        bc_fin_layers = resolve_finishing_layers_for_preset(
            bc_cfg.finishing_preset, custom_presets=custom_presets, fallback_layers=finishing_layers
        )
        bc_usage = bc_cfg.usage_code if bc_cfg.usage_code else "A1_BAN_CONG"
        bc_qk_ov = bc_cfg.qk_override_kN_m2 if bc_cfg.qk_override_kN_m2 >= 0.0 else None
        sl_bc = calc_slab_loads(
            bc_h, bc_usage, bc_fin_layers,
            partition_load_kN_m2=bc_cfg.partition_equiv_kN_m2,
            extra_dead_kN_m2=bc_cfg.extra_dead_kN_m2,
            qk_override_kN_m2=bc_qk_ov,
        )
        bc_area_tot = grid.total_length_m * bc_len
        p_self_std = sl_bc["self_gk"] * bc_area_tot
        p_self_des = sl_bc["self_gd"] * bc_area_tot * gamma_n
        p_fin_std = sl_bc["finish_gk"] * bc_area_tot
        p_fin_des = sl_bc["finish_gd"] * bc_area_tot * gamma_n
        p_part_std = sl_bc["partition_gk"] * bc_area_tot
        p_part_des = sl_bc["partition_gd"] * bc_area_tot * gamma_n
        p_extra_std = sl_bc["extra_gk"] * bc_area_tot + balcony_railing_kN_m * grid.total_length_m
        p_extra_des = (sl_bc["extra_gd"] * bc_area_tot + balcony_railing_kN_m * grid.total_length_m * 1.1) * gamma_n
        p_live_std = sl_bc["qk"] * bc_area_tot
        p_live_des = sl_bc["qd"] * bc_area_tot * gamma_n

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

        bc_node = "Ban công"
        _add_flow(flow_std, "BT bản thân sàn", bc_node, p_self_std)
        _add_flow(flow_des, "BT bản thân sàn", bc_node, p_self_des)
        _add_flow(flow_std, "Lớp hoàn thiện sàn", bc_node, p_fin_std)
        _add_flow(flow_des, "Lớp hoàn thiện sàn", bc_node, p_fin_des)
        _add_flow(flow_std, "Hoạt tải sàn & BC", bc_node, p_live_std)
        _add_flow(flow_des, "Hoạt tải sàn & BC", bc_node, p_live_des)
        _add_flow(flow_std, "Tường ngăn trên sàn", bc_node, p_part_std)
        _add_flow(flow_des, "Tường ngăn trên sàn", bc_node, p_part_des)
        _add_flow(flow_std, "Tải trọng đặc biệt", bc_node, p_extra_std)
        _add_flow(flow_des, "Tải trọng đặc biệt", bc_node, p_extra_des)

        bc_g_tot_std = p_self_std + p_fin_std + p_part_std + p_extra_std
        bc_g_tot_des = p_self_des + p_fin_des + p_part_des + p_extra_des

        x_lbl_edge = x_labels[x_edge_idx]
        for iy_s, ly_s in enumerate(y_spans):
            sub_a = ly_s * bc_len
            frac_y = ly_s / max(grid.total_length_m, 1e-9)
            g_s, g_d = bc_g_tot_std * frac_y, bc_g_tot_des * frac_y
            q_s, q_d = p_live_std * frac_y, p_live_des * frac_y
            ax_b = make_column_axis_id(x_lbl_edge, y_labels[iy_s])
            ax_t = make_column_axis_id(x_lbl_edge, y_labels[iy_s + 1])
            col_delta[ax_b]["trib_area"] += 0.5 * sub_a
            col_delta[ax_t]["trib_area"] += 0.5 * sub_a
            edge_id = f"BY-{x_lbl_edge}-{iy_s}"
            if edge_id in active_grid_edges:
                ed = _ensure_edge(edge_id)
                ed["area"] += sub_a
                ed["g_std"] += g_s
                ed["g_des"] += g_d
                ed["q_std"] += q_s
                ed["q_des"] += q_d
                ed["from_bc_std"] += g_s + q_s
                ed["from_bc_des"] += g_d + q_d
            else:
                direct_slab_to_col_std += g_s + q_s
                direct_slab_to_col_des += g_d + q_d
                for ax_end in (ax_b, ax_t):
                    col_delta[ax_end]["beam_dead_std"] += 0.5 * g_s
                    col_delta[ax_end]["beam_dead_des"] += 0.5 * g_d
                    col_delta[ax_end]["beam_live_std"] += 0.5 * q_s
                    col_delta[ax_end]["beam_live_des"] += 0.5 * q_d
                    _add_flow(flow_std, bc_node, axis_pos_type[ax_end], 0.5 * (g_s + q_s))
                    _add_flow(flow_des, bc_node, axis_pos_type[ax_end], 0.5 * (g_d + q_d))

        slab_items.append(
            SlabLoadTransferItem(
                story_index=s_idx,
                story_tag=s_tag,
                story_name=story.name,
                panel_id=bc_id,
                sub_type="Ban công",
                bay_key=bc_key,
                lx_m=round(bc_len, 2),
                ly_m=round(grid.total_length_m, 2),
                area_m2=round(bc_area_tot, 2),
                thickness_mm=bc_h,
                aspect_ratio=round(grid.total_length_m / max(bc_len, 0.1), 2),
                work_mode="Công xôn",
                gk_kN_m2=round(bc_g_tot_std / max(bc_area_tot, 1e-6), 2),
                gd_kN_m2=round(bc_g_tot_des / max(bc_area_tot, 1e-6), 2),
                qk_kN_m2=round(sl_bc["qk"], 2),
                qd_kN_m2=round(sl_bc["qd"] * gamma_n, 2),
                total_std_kN=round(bc_g_tot_std + p_live_std, 2),
                total_des_kN=round(bc_g_tot_des + p_live_des, 2),
                area_to_x_edge_m2=0.0,
                area_to_y_edge_m2=round(bc_area_tot, 2),
                finishing_preset=bc_cfg.finishing_preset,
                partition_gk_kN_m2=round(p_part_std / max(bc_area_tot, 1e-6), 2),
                extra_dead_kN_m2=round(p_extra_std / max(bc_area_tot, 1e-6), 2),
            )
        )

    # Tải trọng đặc biệt đặt lên ô sàn / ban công của tầng s_idx (bồn nước mái, thang máy gia đình...)
    for sp_ld in info.get_effective_special_loads():
        if sp_ld.story_index != s_idx:
            continue
        g_s = max(0.0, float(sp_ld.gk_kN))
        q_s = max(0.0, float(sp_ld.qk_kN))
        if g_s + q_s <= 1e-9:
            continue
        g_d = g_s * float(sp_ld.gamma_f_g) * gamma_n
        q_d = q_s * float(sp_ld.gamma_f_q) * gamma_n

        _add_src(src_std, "Tải trọng đặc biệt", g_s + q_s)
        _add_src(src_des, "Tải trọng đặc biệt", g_d + q_d)

        sp_bk = str(sp_ld.bay_key or "")
        routed = False

        if sp_bk in ("BC-FRONT", "BC-REAR"):
            y_e_idx = 0 if sp_bk == "BC-FRONT" else (ny_axes - 1)
            y_lbl_e = y_labels[y_e_idx]
            _add_flow(flow_std, "Tải trọng đặc biệt", "Ban công", g_s + q_s)
            _add_flow(flow_des, "Tải trọng đặc biệt", "Ban công", g_d + q_d)
            for ix, lx in enumerate(x_spans):
                frac_x = lx / max(grid.total_width_m, 1e-9)
                eid = f"BX-{y_lbl_e}-{ix}"
                if eid in active_grid_edges:
                    ed = _ensure_edge(eid)
                    ed["g_spec_std"] += g_s * frac_x
                    ed["g_spec_des"] += g_d * frac_x
                    ed["q_spec_std"] += q_s * frac_x
                    ed["q_spec_des"] += q_d * frac_x
                    ed["from_bc_std"] += (g_s + q_s) * frac_x
                    ed["from_bc_des"] += (g_d + q_d) * frac_x
                else:
                    direct_slab_to_col_std += (g_s + q_s) * frac_x
                    direct_slab_to_col_des += (g_d + q_d) * frac_x
                    for ax_end in (
                        make_column_axis_id(x_labels[ix], y_lbl_e),
                        make_column_axis_id(x_labels[ix + 1], y_lbl_e),
                    ):
                        col_delta[ax_end]["beam_dead_std"] += 0.5 * g_s * frac_x
                        col_delta[ax_end]["beam_dead_des"] += 0.5 * g_d * frac_x
                        col_delta[ax_end]["beam_live_std"] += 0.5 * q_s * frac_x
                        col_delta[ax_end]["beam_live_des"] += 0.5 * q_d * frac_x
                        _add_flow(flow_std, "Ban công", axis_pos_type[ax_end], 0.5 * (g_s + q_s) * frac_x)
                        _add_flow(flow_des, "Ban công", axis_pos_type[ax_end], 0.5 * (g_d + q_d) * frac_x)
            routed = True
        elif sp_bk in ("BC-LEFT", "BC-RIGHT"):
            x_e_idx = 0 if sp_bk == "BC-LEFT" else (nx_axes - 1)
            x_lbl_e = x_labels[x_e_idx]
            _add_flow(flow_std, "Tải trọng đặc biệt", "Ban công", g_s + q_s)
            _add_flow(flow_des, "Tải trọng đặc biệt", "Ban công", g_d + q_d)
            for iy_e, ly_e in enumerate(y_spans):
                frac_y = ly_e / max(grid.total_length_m, 1e-9)
                eid = f"BY-{x_lbl_e}-{iy_e}"
                if eid in active_grid_edges:
                    ed = _ensure_edge(eid)
                    ed["g_spec_std"] += g_s * frac_y
                    ed["g_spec_des"] += g_d * frac_y
                    ed["q_spec_std"] += q_s * frac_y
                    ed["q_spec_des"] += q_d * frac_y
                    ed["from_bc_std"] += (g_s + q_s) * frac_y
                    ed["from_bc_des"] += (g_d + q_d) * frac_y
                else:
                    direct_slab_to_col_std += (g_s + q_s) * frac_y
                    direct_slab_to_col_des += (g_d + q_d) * frac_y
                    for ax_end in (
                        make_column_axis_id(x_lbl_e, y_labels[iy_e]),
                        make_column_axis_id(x_lbl_e, y_labels[iy_e + 1]),
                    ):
                        col_delta[ax_end]["beam_dead_std"] += 0.5 * g_s * frac_y
                        col_delta[ax_end]["beam_dead_des"] += 0.5 * g_d * frac_y
                        col_delta[ax_end]["beam_live_std"] += 0.5 * q_s * frac_y
                        col_delta[ax_end]["beam_live_des"] += 0.5 * q_d * frac_y
                        _add_flow(flow_std, "Ban công", axis_pos_type[ax_end], 0.5 * (g_s + q_s) * frac_y)
                        _add_flow(flow_des, "Ban công", axis_pos_type[ax_end], 0.5 * (g_d + q_d) * frac_y)
            routed = True
        elif "-" in sp_bk:
            parts = sp_bk.split("-")
            if len(parts) == 2 and parts[0].isdigit() and parts[1].isdigit():
                b_ix, b_iy = int(parts[0]), int(parts[1])
                if 0 <= b_ix < len(x_spans) and 0 <= b_iy < len(y_spans):
                    sp_subs = build_bay_subpanels(info, story, b_ix, b_iy)
                    bay_area = max(x_spans[b_ix] * y_spans[b_iy], 1e-9)
                    _add_flow(flow_std, "Tải trọng đặc biệt", "Sàn chính & Sân thượng", g_s + q_s)
                    _add_flow(flow_des, "Tải trọng đặc biệt", "Sàn chính & Sân thượng", g_d + q_d)
                    b_corners = [
                        make_column_axis_id(x_labels[cx_i], y_labels[cy_i])
                        for cx_i in (b_ix, b_ix + 1)
                        for cy_i in (b_iy, b_iy + 1)
                    ]
                    for sp_sub in sp_subs:
                        _, a_b, a_t, a_l, a_r = classify_and_split_panel(
                            sp_sub["lx_m"],
                            sp_sub["ly_m"],
                            bot_ok=(sp_sub["bot_id"] in active_all_edges),
                            top_ok=(sp_sub["top_id"] in active_all_edges),
                            left_ok=(sp_sub["left_id"] in active_all_edges),
                            right_ok=(sp_sub["right_id"] in active_all_edges),
                        )
                        t_list = [
                            (sp_sub["bot_id"], a_b),
                            (sp_sub["top_id"], a_t),
                            (sp_sub["left_id"], a_l),
                            (sp_sub["right_id"], a_r),
                        ]
                        if any(a_v > 1e-9 for _, a_v in t_list):
                            for eid, a_v in t_list:
                                if a_v <= 1e-9:
                                    continue
                                f_r = a_v / bay_area
                                ed = _ensure_edge(eid)
                                ed["g_spec_std"] += g_s * f_r
                                ed["g_spec_des"] += g_d * f_r
                                ed["q_spec_std"] += q_s * f_r
                                ed["q_spec_des"] += q_d * f_r
                                ed["from_main_std"] += (g_s + q_s) * f_r
                                ed["from_main_des"] += (g_d + q_d) * f_r
                        else:
                            f_r = sp_sub["area_m2"] / bay_area
                            direct_slab_to_col_std += (g_s + q_s) * f_r
                            direct_slab_to_col_des += (g_d + q_d) * f_r
                            for ax_c in b_corners:
                                col_delta[ax_c]["beam_dead_std"] += 0.25 * g_s * f_r
                                col_delta[ax_c]["beam_dead_des"] += 0.25 * g_d * f_r
                                col_delta[ax_c]["beam_live_std"] += 0.25 * q_s * f_r
                                col_delta[ax_c]["beam_live_des"] += 0.25 * q_d * f_r
                                _add_flow(flow_std, "Sàn chính & Sân thượng", axis_pos_type[ax_c], 0.25 * (g_s + q_s) * f_r)
                                _add_flow(flow_des, "Sàn chính & Sân thượng", axis_pos_type[ax_c], 0.25 * (g_d + q_d) * f_r)
                    routed = True

        if not routed:
            nodes = _distribute_point_to_grid_nodes(
                0.5 * grid.total_width_m, 0.5 * grid.total_length_m, x_coords, y_coords, x_labels, y_labels
            )
            direct_slab_to_col_std += g_s + q_s
            direct_slab_to_col_des += g_d + q_d
            for ax_n, wt in nodes:
                col_delta[ax_n]["beam_dead_std"] += g_s * wt
                col_delta[ax_n]["beam_dead_des"] += g_d * wt
                col_delta[ax_n]["beam_live_std"] += q_s * wt
                col_delta[ax_n]["beam_live_des"] += q_d * wt
                _add_flow(flow_std, "Tải trọng đặc biệt", axis_pos_type[ax_n], (g_s + q_s) * wt)
                _add_flow(flow_des, "Tải trọng đặc biệt", axis_pos_type[ax_n], (g_d + q_d) * wt)

        special_load_items.append(
            {
                "load_id": sp_ld.load_id,
                "story_index": s_idx,
                "story_name": story.name,
                "name": sp_ld.name,
                "bay_key": sp_bk,
                "gk_kN": round(g_s, 2),
                "qk_kN": round(q_s, 2),
                "total_std_kN": round(g_s + q_s, 2),
                "total_des_kN": round(g_d + q_d, 2),
            }
        )


    return direct_slab_to_col_std, direct_slab_to_col_des
