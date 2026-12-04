"""Tổng hợp truyền tải Cấp 3–4: Cộng dồn cột theo tầng (ψ_n), phần ngầm & quy tải về chân móng."""

from __future__ import annotations

from core.loads.dead_live_load import SlabLayer, calc_live_load_reduction_psi_n
from models.project_model import ProjectInfo, make_column_axis_id, make_column_full_id, make_foundation_id, make_story_tag
from typing import Any, Dict, List, Tuple
from core.analysis.load_transfer_geometry import (BeamLoadTransferItem, BuildingLoadTransferReport, ColumnStoryTransferItem, FoundationTransferItem, SlabLoadTransferItem, _add_flow)


def _rollup_columns_and_build_report(
    info: ProjectInfo,
    finishing_layers: List[SlabLayer] | None,
    gamma_n: float,
    use_live_red: bool,
    x_labels: List[str],
    y_labels: List[str],
    axis_pos_type: Dict[str, str],
    axis_to_x_label: Dict[str, str],
    src_std: Dict[str, float],
    src_des: Dict[str, float],
    flow_std: Dict[Tuple[str, str], float],
    flow_des: Dict[Tuple[str, str], float],
    slab_items: List[SlabLoadTransferItem],
    beam_items: List[BeamLoadTransferItem],
    special_load_items: List[Dict[str, Any]],
    dp_support_reactions: List[Dict[str, Any]],
    story_col_delta: List[Dict[str, Dict[str, float]]],
    direct_slab_to_col_std: float,
    direct_slab_to_col_des: float,
    raw_beams_tot_std: float,
    raw_beams_tot_des: float,
) -> BuildingLoadTransferReport:
    """Thực thi Cấp 3–4: Cộng dồn lực dọc cột từ mái xuống trệt (kèm ψ_n), phần ngầm và tổng hợp tải móng."""
    # -------------------------------------------------------------------------
    # CẤP 3: CỘNG DỒN LỰC DỌC CỘT TỪ TẦNG MÁI XUỐNG TẦNG TRỆT (HỖ TRỢ ψ_n)
    # -------------------------------------------------------------------------
    n_stories = len(info.stories)
    cum_col: Dict[str, Dict[str, float]] = {
        ax: {
            "dead_std": 0.0,
            "dead_des": 0.0,
            "live_std": 0.0,
            "live_des": 0.0,
            "live_red_std": 0.0,
            "live_red_des": 0.0,
            "live_nonred_std": 0.0,
            "live_nonred_des": 0.0,
            "trib_area": 0.0,
            "trib_red_area": 0.0,
            "n_red": 0.0,
        }
        for ax in axis_pos_type
    }
    base_eff_col: Dict[str, Dict[str, float]] = {}
    col_items_rev: List[ColumnStoryTransferItem] = []

    for s_idx in range(n_stories - 1, -1, -1):
        story = info.stories[s_idx]
        s_tag = make_story_tag(s_idx)
        c_del = story_col_delta[s_idx]
        is_nonred_story = bool(story.is_roof)

        for ix, xl in enumerate(x_labels):
            for iy, yl in enumerate(y_labels):
                ax = make_column_axis_id(xl, yl)
                if hasattr(info, "is_column_active") and not info.is_column_active(ax, story_index=s_idx):
                    continue
                d = c_del[ax]
                cb, ch = info.get_column_section_mm(story, ax)

                d_dead_std = d["beam_dead_std"] + d["col_self_std"]
                d_dead_des = d["beam_dead_des"] + d["col_self_des"]
                d_live_std = d["beam_live_std"]
                d_live_des = d["beam_live_des"]

                cum_col[ax]["dead_std"] += d_dead_std
                cum_col[ax]["dead_des"] += d_dead_des
                cum_col[ax]["live_std"] += d_live_std
                cum_col[ax]["live_des"] += d_live_des
                cum_col[ax]["trib_area"] += d["trib_area"]

                if is_nonred_story:
                    cum_col[ax]["live_nonred_std"] += d_live_std
                    cum_col[ax]["live_nonred_des"] += d_live_des
                else:
                    cum_col[ax]["live_red_std"] += d_live_std
                    cum_col[ax]["live_red_des"] += d_live_des
                    cum_col[ax]["trib_red_area"] += d["trib_area"]
                    cum_col[ax]["n_red"] += 1.0

                n_red = int(cum_col[ax]["n_red"])
                avg_trib = cum_col[ax]["trib_red_area"] / max(n_red, 1)
                psi_n = calc_live_load_reduction_psi_n(n_red, avg_trib) if (use_live_red and n_red >= 2) else 1.0

                # Mục 8.3.3.2 TCVN 2737:2023: chỉ giảm hoạt tải các tầng sàn có mái, giữ nguyên 100% hoạt tải sân thượng/mái
                eff_live_std = cum_col[ax]["live_nonred_std"] + cum_col[ax]["live_red_std"] * psi_n
                eff_live_des = cum_col[ax]["live_nonred_des"] + cum_col[ax]["live_red_des"] * psi_n
                cum_std = cum_col[ax]["dead_std"] + eff_live_std
                cum_des = cum_col[ax]["dead_des"] + eff_live_des

                if s_idx == 0:
                    base_eff_col[ax] = {
                        "dead_std": cum_col[ax]["dead_std"],
                        "dead_des": cum_col[ax]["dead_des"],
                        "live_std": eff_live_std,
                        "live_des": eff_live_des,
                        "red_std": cum_col[ax]["live_std"] - eff_live_std,
                        "red_des": cum_col[ax]["live_des"] - eff_live_des,
                    }

                col_items_rev.append(
                    ColumnStoryTransferItem(
                        story_index=s_idx,
                        story_tag=s_tag,
                        story_name=story.name,
                        axis_id=ax,
                        col_full_id=make_column_full_id(xl, yl, s_idx),
                        position_type=axis_pos_type[ax],
                        b_mm=cb,
                        h_mm=ch,
                        height_m=round(story.height_m, 2),
                        trib_area_story_m2=round(d["trib_area"], 2),
                        from_beams_dead_std_kN=round(d["beam_dead_std"], 2),
                        from_beams_dead_des_kN=round(d["beam_dead_des"], 2),
                        from_beams_live_std_kN=round(d["beam_live_std"], 2),
                        from_beams_live_des_kN=round(d["beam_live_des"], 2),
                        col_self_std_kN=round(d["col_self_std"], 2),
                        col_self_des_kN=round(d["col_self_des"], 2),
                        delta_std_kN=round(d_dead_std + d_live_std, 2),
                        delta_des_kN=round(d_dead_des + d_live_des, 2),
                        cum_dead_std_kN=round(cum_col[ax]["dead_std"], 2),
                        cum_live_std_kN=round(eff_live_std, 2),
                        cum_std_kN=round(cum_std, 2),
                        cum_des_kN=round(cum_des, 2),
                        psi_n=psi_n,
                    )
                )

    column_story_items = sorted(col_items_rev, key=lambda c: (c.story_index, c.axis_id))

    # -------------------------------------------------------------------------
    # BỔ SUNG PHẦN NGẦM & TẦNG 1: CỔ MÓNG, GIẰNG MÓNG, ĐÀ KIỀNG (substructure_v2),
    # TƯỜNG TẦNG 1 TRÊN ĐÀ KIỀNG & SÀN TẦNG 1 CHỊU LỰC (NẾU BẬT)
    # -------------------------------------------------------------------------
    from ui.components.p2_ground_loads import compute_substructure_nodal_loads

    sub_loads = compute_substructure_nodal_loads(info, finishing_layers=finishing_layers, gamma_n=gamma_n)
    neck_h_m = float(sub_loads["neck_h_m"])
    neck_dead_std_by_axis: Dict[str, float] = {}
    neck_dead_des_by_axis: Dict[str, float] = {}
    tot_neck_dk_std = 0.0
    tot_neck_dk_des = 0.0

    _xs_ru = list(info.grid.x_coords_m)
    _ys_ru = list(info.grid.y_coords_m)
    _act_coords_ru = [
        (make_column_axis_id(x_labels[ix_a], y_labels[iy_a]), float(_xs_ru[ix_a]), float(_ys_ru[iy_a]))
        for ix_a in range(len(x_labels))
        for iy_a in range(len(y_labels))
        if (not hasattr(info, "is_column_active") or info.is_column_active(make_column_axis_id(x_labels[ix_a], y_labels[iy_a])))
    ]

    for ix_r, xl in enumerate(x_labels):
        for iy_r, yl in enumerate(y_labels):
            ax = make_column_axis_id(xl, yl)
            sw_s = float(sub_loads["neck_sw_std"].get(ax, 0.0))
            sw_d = float(sub_loads["neck_sw_des"].get(ax, 0.0))
            w1_s = float(sub_loads["t1_wall_std"].get(ax, 0.0))
            w1_d = float(sub_loads["t1_wall_des"].get(ax, 0.0))
            s1g_s = float(sub_loads["slab1_dead_std"].get(ax, 0.0))
            s1g_d = float(sub_loads["slab1_dead_des"].get(ax, 0.0))
            s1q_s = float(sub_loads["slab1_live_std"].get(ax, 0.0))
            s1q_d = float(sub_loads["slab1_live_des"].get(ax, 0.0))

            ax_dead_s = sw_s + w1_s + s1g_s
            ax_dead_d = sw_d + w1_d + s1g_d
            tot_neck_dk_std += ax_dead_s + s1q_s
            tot_neck_dk_des += ax_dead_d + s1q_d

            if not hasattr(info, "is_column_active") or info.is_column_active(ax) or not _act_coords_ru:
                targets_ru = [(ax, 1.0)]
            else:
                x0_r, y0_r = float(_xs_ru[ix_r]), float(_ys_ru[iy_r])
                same_ln = [
                    (a_k, max(0.2, ((xa - x0_r) ** 2 + (ya - y0_r) ** 2) ** 0.5))
                    for a_k, xa, ya in _act_coords_ru
                    if abs(xa - x0_r) < 1e-4 or abs(ya - y0_r) < 1e-4
                ]
                cands_ru = sorted(same_ln, key=lambda t: t[1])[:4] if same_ln else sorted(
                    [(a_k, max(0.2, ((xa - x0_r) ** 2 + (ya - y0_r) ** 2) ** 0.5)) for a_k, xa, ya in _act_coords_ru],
                    key=lambda t: t[1],
                )[:2]
                inv_s = sum(1.0 / d for _, d in cands_ru)
                targets_ru = [(a_k, (1.0 / d) / max(inv_s, 1e-9)) for a_k, d in cands_ru]

            for dst_ax, wt in targets_ru:
                if ax_dead_s > 1e-9 or ax_dead_d > 1e-9:
                    neck_dead_std_by_axis[dst_ax] = round(neck_dead_std_by_axis.get(dst_ax, 0.0) + ax_dead_s * wt, 4)
                    neck_dead_des_by_axis[dst_ax] = round(neck_dead_des_by_axis.get(dst_ax, 0.0) + ax_dead_d * wt, 4)
                if dst_ax in base_eff_col:
                    base_eff_col[dst_ax]["dead_std"] += ax_dead_s * wt
                    base_eff_col[dst_ax]["dead_des"] += ax_dead_d * wt
                    base_eff_col[dst_ax]["live_std"] += s1q_s * wt
                    base_eff_col[dst_ax]["live_des"] += s1q_d * wt
                if sw_s > 1e-9 or sw_d > 1e-9:
                    _add_flow(flow_std, "BT cổ móng, GM & đà kiềng", axis_pos_type[dst_ax], sw_s * wt)
                    _add_flow(flow_des, "BT cổ móng, GM & đà kiềng", axis_pos_type[dst_ax], sw_d * wt)
                if w1_s > 1e-9 or w1_d > 1e-9:
                    _add_flow(flow_std, "Tường Tầng 1 (trên ĐK/GM)", axis_pos_type[dst_ax], w1_s * wt)
                    _add_flow(flow_des, "Tường Tầng 1 (trên ĐK/GM)", axis_pos_type[dst_ax], w1_d * wt)
                if (s1g_s + s1q_s) > 1e-9 or (s1g_d + s1q_d) > 1e-9:
                    _add_flow(flow_std, "Sàn Tầng 1 (chịu lực trên ĐK)", axis_pos_type[dst_ax], (s1g_s + s1q_s) * wt)
                    _add_flow(flow_des, "Sàn Tầng 1 (chịu lực trên ĐK)", axis_pos_type[dst_ax], (s1g_d + s1q_d) * wt)

    if sub_loads["tot_neck_sw_std"] > 1e-9:
        src_std["BT cổ móng, GM & đà kiềng"] = sub_loads["tot_neck_sw_std"]
        src_des["BT cổ móng, GM & đà kiềng"] = sub_loads["tot_neck_sw_des"]
    if sub_loads["tot_t1_wall_std"] > 1e-9:
        src_std["Tường Tầng 1 (trên ĐK/GM)"] = sub_loads["tot_t1_wall_std"]
        src_des["Tường Tầng 1 (trên ĐK/GM)"] = sub_loads["tot_t1_wall_des"]
    if (sub_loads["tot_slab1_dead_std"] + sub_loads["tot_slab1_live_std"]) > 1e-9:
        src_std["Sàn Tầng 1 (chịu lực trên ĐK)"] = sub_loads["tot_slab1_dead_std"] + sub_loads["tot_slab1_live_std"]
        src_des["Sàn Tầng 1 (chịu lực trên ĐK)"] = sub_loads["tot_slab1_dead_des"] + sub_loads["tot_slab1_live_des"]

    # -------------------------------------------------------------------------
    # CẤP 4: TRUYỀN XUỐNG MÓNG & KIỂM CHỨNG CÂN BẰNG 100%
    # -------------------------------------------------------------------------
    ftype = info.soil.foundation_type
    fnd_buckets: Dict[str, Dict[str, Any]] = {}
    tot_red_std = 0.0
    tot_red_des = 0.0

    for ix, xl in enumerate(x_labels):
        for iy, yl in enumerate(y_labels):
            ax = make_column_axis_id(xl, yl)
            if hasattr(info, "is_column_active") and not info.is_column_active(ax):
                continue
            b_eff = base_eff_col.get(
                ax,
                {"dead_std": 0.0, "dead_des": 0.0, "live_std": 0.0, "live_des": 0.0, "red_std": 0.0, "red_des": 0.0},
            )
            f_id = make_foundation_id(ftype, xl if ftype == "Móng băng" else ax)
            if f_id not in fnd_buckets:
                fnd_buckets[f_id] = {
                    "axes": [],
                    "dead_std": 0.0,
                    "live_std": 0.0,
                    "std": 0.0,
                    "des": 0.0,
                }
            c_tot_std = b_eff["dead_std"] + b_eff["live_std"]
            c_tot_des = b_eff["dead_des"] + b_eff["live_des"]
            fnd_buckets[f_id]["axes"].append(ax)
            fnd_buckets[f_id]["dead_std"] += b_eff["dead_std"]
            fnd_buckets[f_id]["live_std"] += b_eff["live_std"]
            fnd_buckets[f_id]["std"] += c_tot_std
            fnd_buckets[f_id]["des"] += c_tot_des

            tot_red_std += b_eff["red_std"]
            tot_red_des += b_eff["red_des"]

            sankey_fnd_target = (
                f_id if (ftype == "Móng băng" or len(axis_pos_type) <= 10) else f"Móng Trục {axis_to_x_label[ax]}"
            )
            _add_flow(flow_std, axis_pos_type[ax], sankey_fnd_target, c_tot_std)
            _add_flow(flow_des, axis_pos_type[ax], sankey_fnd_target, c_tot_des)
            if b_eff["red_std"] > 1e-9 or b_eff["red_des"] > 1e-9:
                _add_flow(flow_std, axis_pos_type[ax], "Giảm hoạt tải ψ_n (TCVN 2737)", b_eff["red_std"])
                _add_flow(flow_des, axis_pos_type[ax], "Giảm hoạt tải ψ_n (TCVN 2737)", b_eff["red_des"])

    tot_fnd_std_raw = sum(v["std"] for v in fnd_buckets.values())
    tot_fnd_des_raw = sum(v["des"] for v in fnd_buckets.values())

    foundation_items: List[FoundationTransferItem] = []
    for f_id, bkt in fnd_buckets.items():
        foundation_items.append(
            FoundationTransferItem(
                foundation_id=f_id,
                foundation_type=ftype,
                axes_included=", ".join(bkt["axes"]),
                N_dead_std_kN=round(bkt["dead_std"], 2),
                N_live_std_kN=round(bkt["live_std"], 2),
                N_std_total_kN=round(bkt["std"], 2),
                N_design_total_kN=round(bkt["des"], 2),
                share_pct=round(100.0 * bkt["des"] / max(tot_fnd_des_raw, 1e-6), 1),
            )
        )

    tot_src_std = sum(src_std.values())
    tot_src_des = sum(src_des.values())
    tot_beams_col_std = raw_beams_tot_std + src_std["BT bản thân cột"] + direct_slab_to_col_std + tot_neck_dk_std
    tot_beams_col_des = raw_beams_tot_des + src_des["BT bản thân cột"] + direct_slab_to_col_des + tot_neck_dk_des

    err_std = round(abs(tot_src_std - (tot_fnd_std_raw + tot_red_std)), 3)
    err_des = round(abs(tot_src_des - (tot_fnd_des_raw + tot_red_des)), 3)

    return BuildingLoadTransferReport(
        slab_items=slab_items,
        beam_items=beam_items,
        column_story_items=column_story_items,
        foundation_items=foundation_items,
        source_totals_std_kN={k: round(v, 2) for k, v in src_std.items()},
        source_totals_des_kN={k: round(v, 2) for k, v in src_des.items()},
        sankey_flows_std_kN={k: round(v, 2) for k, v in flow_std.items()},
        sankey_flows_des_kN={k: round(v, 2) for k, v in flow_des.items()},
        total_source_std_kN=round(tot_src_std, 2),
        total_source_des_kN=round(tot_src_des, 2),
        total_at_beams_plus_col_std_kN=round(tot_beams_col_std, 2),
        total_at_beams_plus_col_des_kN=round(tot_beams_col_des, 2),
        total_at_t1_cols_std_kN=round(tot_fnd_std_raw, 2),
        total_at_t1_cols_des_kN=round(tot_fnd_des_raw, 2),
        total_at_foundations_std_kN=round(tot_fnd_std_raw, 2),
        total_at_foundations_des_kN=round(tot_fnd_des_raw, 2),
        balance_err_std_kN=err_std,
        balance_err_des_kN=err_des,
        balance_ok=(err_std <= 0.1 and err_des <= 0.1),
        gamma_n=gamma_n,
        secondary_beam_support_reactions=dp_support_reactions,
        live_load_reduction_applied=use_live_red,
        live_load_reduction_std_kN=round(tot_red_std, 2),
        live_load_reduction_des_kN=round(tot_red_des, 2),
        special_load_items=special_load_items,
        foundation_neck_height_m=neck_h_m,
        neck_dead_std_by_axis=neck_dead_std_by_axis,
        neck_dead_des_by_axis=neck_dead_des_by_axis,
    )
