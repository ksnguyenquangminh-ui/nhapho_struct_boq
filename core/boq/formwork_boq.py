"""Bóc tách diện tích ván khuôn (m2) đồng bộ từng cấu kiện chi tiết (Cột giật cấp, DC/DD/DP, Sàn/BC, Thang+DCN, Lanh tô, Bể)."""

import math
from typing import List

from core.boq import (
    BOQLineItem,
    BOQSettings,
    apply_waste,
    get_effective_foundations,
    get_story_beams_detailed,
    get_story_columns_detailed,
    get_story_slab_thickness_mm,
    get_story_slabs_detailed,
    get_effective_neck_height_m,
    get_ground_slab_boq_details,
    get_sub_columns_detailed,
    get_substructure_boq_details,
    get_tie_beam_lengths,
)
from models.project_model import ProjectInfo, get_story_slab_level_name
from models.result_model import ProjectResults


def calc_formwork_boq(
    info: ProjectInfo,
    results: ProjectResults,
    settings: BOQSettings,
) -> List[BOQLineItem]:
    """Tính diện tích ván khuôn (m2) từng cấu kiện thực tế theo từng tầng."""
    items: List[BOQLineItem] = []
    founds = get_effective_foundations(info, results)
    waste = settings.waste_formwork_pct

    # --- 1. VÁN KHUÔN MÓNG (thành bên) ---
    fw_found = 0.0
    avg_H_found = 0.0
    for f in founds:
        L_m, B_m, H_m = float(f["L_m"]), float(f["B_m"]), float(f["H_m"])
        avg_H_found += (float(f.get("beam_h_mm", 600)) / 1000.0) if f.get("foundation_type") == "Móng băng" else H_m
        if f.get("foundation_type") == "Móng băng":
            h_bm = float(f.get("beam_h_mm", 600)) / 1000.0
            fw_found += 2.0 * (L_m + B_m) * H_m + 2.0 * L_m * max(0.0, h_bm - H_m)
        elif f.get("foundation_type") == "Móng đơn":
            fw_found += 2.0 * (L_m + B_m) * (0.55 * H_m)
        else:
            fw_found += 2.0 * (L_m + B_m) * H_m

    avg_H_found = (avg_H_found / len(founds)) if founds else 0.6
    nf, gf = apply_waste(fw_found, waste)
    items.append(
        BOQLineItem(
            category="Ván khuôn",
            story_name="Phần Móng",
            element_name=f"Ván khuôn thành {info.soil.foundation_type} ({len(founds)} cấu kiện)",
            unit="m²",
            net_qty=nf,
            waste_pct=waste,
            gross_qty=gf,
            formula_note="Chu vi 2×(L+B) × chiều cao thành móng/đài (có kể sườn dầm móng băng)",
        )
    )

    # --- 2. VÁN KHUÔN CỘT TẦNG HẦM (CH-...) HOẶC CỔ CỘT & GIẰNG MÓNG / ĐÀ KIỀNG ---
    sub_cols, has_bm_fw, sub_col_lbl = get_sub_columns_detailed(info, results, settings)
    h_neck_m = get_effective_neck_height_m(info, avg_H_found)
    fw_neck = sum(
        2.0 * (c["b_mm"] / 1000.0 + c["h_mm"] / 1000.0) * h_neck_m
        for c in sub_cols
    )
    nn, gn = apply_waste(fw_neck, waste)
    if has_bm_fw:
        _fw_col_nm = f"Ván khuôn Cột {sub_col_lbl} ({len(sub_cols)} cột CH theo tiết diện Tab 1)"
        _fw_col_nt = f"Cộng chu vi từng cột {sub_col_lbl} (CH-...) × H_hầm={h_neck_m:.2f}m"
    else:
        _fw_col_nm = f"Ván khuôn Cổ cột ({len(sub_cols)} cổ cột theo tiết diện trục T1)"
        _fw_col_nt = f"Cộng chu vi từng cổ cột T1 × cao cổ {h_neck_m:.2f}m"
    items.append(
        BOQLineItem(
            category="Ván khuôn",
            story_name="Phần Móng",
            element_name=_fw_col_nm,
            unit="m²",
            net_qty=nn,
            waste_pct=waste,
            gross_qty=gn,
            formula_note=_fw_col_nt,
        )
    )

    sub_boq = get_substructure_boq_details(info, sub_cols)
    if sub_boq.get("has_v2"):
        gm_d = sub_boq["tie"]
        dk_d = sub_boq["plinth"]
        if gm_d["count"] > 0 and gm_d["formwork_m2"] > 0:
            ngm, ggm = apply_waste(gm_d["formwork_m2"], waste)
            items.append(
                BOQLineItem(
                    category="Ván khuôn",
                    story_name="Phần Móng",
                    element_name=f"Ván khuôn 2 thành Giằng móng ({gm_d['count']} đoạn: {', '.join(gm_d['sections'])})",
                    unit="m²",
                    net_qty=ngm,
                    waste_pct=waste,
                    gross_qty=ggm,
                    formula_note=f"2 thành × h thực từng đoạn × L_net={gm_d['net_len_m']:.2f}m (đồng bộ Tab Phần ngầm)",
                )
            )
        if dk_d["count"] > 0 and dk_d["formwork_m2"] > 0:
            # Khi bật hầm: dầm nắp hầm ở cốt ±0.00 lơ lửng trên khoảng rỗng hầm -> cộng thêm ván khuôn mặt đáy b*L_net
            _fw_dk_bot = (
                sum((float(sg["b_mm"]) / 1000.0) * float(sg["net_len_m"]) for sg in dk_d["segments"])
                if has_bm_fw
                else 0.0
            )
            ndk, gdk = apply_waste(dk_d["formwork_m2"] + _fw_dk_bot, waste)
            items.append(
                BOQLineItem(
                    category="Ván khuôn",
                    story_name="Phần Móng",
                    element_name=(
                        f"Ván khuôn 2 thành + đáy Dầm nắp hầm / Đà kiềng ({dk_d['count']} đoạn: {', '.join(dk_d['sections'])})"
                        if has_bm_fw
                        else f"Ván khuôn 2 thành Đà kiềng ({dk_d['count']} đoạn: {', '.join(dk_d['sections'])})"
                    ),
                    unit="m²",
                    net_qty=ndk,
                    waste_pct=waste,
                    gross_qty=gdk,
                    formula_note=(
                        f"(2 thành + đáy dầm) × L_net={dk_d['net_len_m']:.2f}m (Cốt ±0.00 trên tầng hầm)"
                        if has_bm_fw
                        else f"2 thành × h thực từng đoạn × L_net={dk_d['net_len_m']:.2f}m (Cốt ±0.00)"
                    ),
                )
            )
    else:
        tie_info = get_tie_beam_lengths(info, sub_cols)
        dk_b_m = settings.tie_beam_b_mm / 1000.0
        dk_h_m = settings.tie_beam_h_mm / 1000.0
        len_dk_net = tie_info["net_len_m"]
        fw_dk = (2.0 * dk_h_m + (dk_b_m if has_bm_fw else 0.0)) * len_dk_net
        ndk, gdk = apply_waste(fw_dk, waste)
        items.append(
            BOQLineItem(
                category="Ván khuôn",
                story_name="Phần Móng",
                element_name=(
                    f"Ván khuôn 2 thành + đáy Dầm nắp hầm / Đà kiềng ({settings.tie_beam_b_mm}×{settings.tie_beam_h_mm}mm)"
                    if has_bm_fw
                    else f"Ván khuôn 2 thành Đà kiềng (h={settings.tie_beam_h_mm}mm)"
                ),
                unit="m²",
                net_qty=ndk,
                waste_pct=waste,
                gross_qty=gdk,
                formula_note=f"{'(2 thành + đáy)' if has_bm_fw else '2 thành'} × {dk_h_m:.2f}m × L_net={len_dk_net:.2f}m ({tie_info['mode_note']})",
            )
        )

    gslab_boq = get_ground_slab_boq_details(info)
    if gslab_boq.get("has_ground_slab") and gslab_boq.get("formwork_m2", 0.0) > 0:
        ns1, gs1 = apply_waste(gslab_boq["formwork_m2"], waste)
        _s1_fw_nm = (
            f"Ván khuôn đáy Sàn Nắp hầm / Sàn Tầng 1 ({gslab_boq['active_bays']} ô)"
            if has_bm_fw
            else f"Ván khuôn đáy Sàn Tầng 1 trên đà kiềng ({gslab_boq['active_bays']} ô)"
        )
        items.append(
            BOQLineItem(
                category="Ván khuôn",
                story_name="Tầng 1 (Cốt ±0.00)",
                element_name=_s1_fw_nm,
                unit="m²",
                net_qty=ns1,
                waste_pct=waste,
                gross_qty=gs1,
                formula_note=f"S={gslab_boq['area_m2']:.2f}m² • Sàn BTCT chịu lực cốt ±0.00",
            )
        )

    # --- 3. VÁN KHUÔN PHẦN THÂN THEO TẦNG (CỘT GIẬT CẤP + DẦM DC/DD/DP + ĐÁY SÀN & BAN CÔNG) ---
    for s_idx, story in enumerate(info.stories):
        st_name = story.name
        slab_lvl_name = get_story_slab_level_name(info.stories, s_idx)
        cols_st = get_story_columns_detailed(info, story, s_idx, results, settings)
        beams_st = get_story_beams_detailed(info, story, s_idx, results, settings)
        slabs_st, slab_from_des = get_story_slabs_detailed(info, story, results)
        h_slab_avg_m = get_story_slab_thickness_mm(st_name, results, settings, info=info) / 1000.0

        # 3.1 Ván khuôn Cột (chiều cao thông thủy đến đáy dầm lớn nhất tầng)
        h_beam_max_m = max(
            (bm["h_mm"] / 1000.0 for bm in beams_st),
            default=info.preliminary.main_beam_h_mm / 1000.0,
        )
        h_col_clear = max(0.5, story.height_m - h_beam_max_m)
        fw_col = sum(
            2.0 * (c["b_mm"] / 1000.0 + c["h_mm"] / 1000.0) * h_col_clear
            for c in cols_st
        )
        uniq_c_secs = sorted({f"{c['b_mm']}×{c['h_mm']}" for c in cols_st})
        nc, gc = apply_waste(fw_col, waste)
        items.append(
            BOQLineItem(
                category="Ván khuôn",
                story_name=st_name,
                element_name=f"Ván khuôn Cột ({len(cols_st)} cột: {', '.join(uniq_c_secs)})",
                unit="m²",
                net_qty=nc,
                waste_pct=waste,
                gross_qty=gc,
                formula_note=f"Cộng chu vi từng cột tầng × cao thông thủy {h_col_clear:.2f}m",
            )
        )

        # 3.2 Ván khuôn Dầm (2 thành dưới sàn + đáy dầm cho toàn bộ DC + DD + DP đang bật)
        fw_beam = 0.0
        len_beam_net = 0.0
        beam_bottom_area = 0.0
        n_dc = sum(1 for b in beams_st if b["beam_type"] == "Dầm chính")
        n_dd = sum(1 for b in beams_st if b["beam_type"] == "Dầm dọc")
        n_dp = sum(1 for b in beams_st if b["is_secondary"])
        for bm in beams_st:
            b_m = bm["b_mm"] / 1000.0
            h_web_m = max(0.05, bm["h_mm"] / 1000.0 - h_slab_avg_m)
            len_beam_net += bm["net_len_m"]
            beam_bottom_area += bm["net_len_m"] * b_m
            fw_beam += bm["net_len_m"] * (2.0 * h_web_m + b_m)

        nb, gb = apply_waste(fw_beam, waste)
        items.append(
            BOQLineItem(
                category="Ván khuôn",
                story_name=slab_lvl_name,
                element_name=f"Ván khuôn Dầm ({n_dc} DC + {n_dd} DD + {n_dp} DP)",
                unit="m²",
                net_qty=nb,
                waste_pct=waste,
                gross_qty=gb,
                formula_note=f"Cộng {len(beams_st)} đoạn dầm bật (L_net={len_beam_net:.2f}m: 2 thành dưới sàn + đáy dầm)",
            )
        )

        # 3.3 Ván khuôn Đáy sàn & Ban công (trừ ô Trống, trừ diện tích đáy dầm & cột thực tế)
        col_footprint_m2 = sum((c["b_mm"] / 1000.0) * (c["h_mm"] / 1000.0) for c in cols_st)
        area_gross = sum(float(p["lx_m"]) * float(p["ly_m"]) for p in slabs_st)
        from core.boq import get_story_slab_unsubtracted_void_details

        unsub_void_m2, _, tot_sw_void_m2 = get_story_slab_unsubtracted_void_details(
            info, story, s_idx, slabs_st
        )
        deduct_beams_cols = beam_bottom_area + col_footprint_m2 + unsub_void_m2
        fw_slab_edge = 0.0
        if slabs_st:
            fw_slab_edge += 2.0 * (info.grid.total_width_m + info.grid.total_length_m) * h_slab_avg_m
            if story.front_cantilever_m > 0:
                h_fc = float(getattr(story, "front_cantilever_h_mm", int(h_slab_avg_m * 1000))) / 1000.0
                fw_slab_edge += (2.0 * story.front_cantilever_m + info.grid.total_width_m) * h_fc
            if story.rear_cantilever_m > 0:
                h_rc = float(getattr(story, "rear_cantilever_h_mm", int(h_slab_avg_m * 1000))) / 1000.0
                fw_slab_edge += (2.0 * story.rear_cantilever_m + info.grid.total_width_m) * h_rc
            _lc_fw = float(getattr(story, "left_cantilever_m", 0.0) or 0.0)
            if _lc_fw > 0.01:
                h_lc = float(getattr(story, "left_cantilever_h_mm", int(h_slab_avg_m * 1000)) or int(h_slab_avg_m * 1000)) / 1000.0
                fw_slab_edge += (2.0 * _lc_fw + info.grid.total_length_m) * h_lc
            _rgc_fw = float(getattr(story, "right_cantilever_m", 0.0) or 0.0)
            if _rgc_fw > 0.01:
                h_rgc = float(getattr(story, "right_cantilever_h_mm", int(h_slab_avg_m * 1000)) or int(h_slab_avg_m * 1000)) / 1000.0
                fw_slab_edge += (2.0 * _rgc_fw + info.grid.total_length_m) * h_rgc
            for _op_fw in (getattr(story, "slab_openings", None) or []):
                _ow = float(_op_fw.get("width_m", 0.0) or 0.0) if isinstance(_op_fw, dict) else 0.0
                _ol = float(_op_fw.get("length_m", 0.0) or 0.0) if isinstance(_op_fw, dict) else 0.0
                if _ow > 0.05 and _ol > 0.05:
                    fw_slab_edge += 2.0 * (_ow + _ol) * h_slab_avg_m
        fw_slab = max(0.0, area_gross - deduct_beams_cols) + fw_slab_edge
        src_txt = "thiết kế Bước 4" if slab_from_des else "mặt bằng Tab 1 (trừ ô Trống + gồm BC)"
        ns, gs = apply_waste(fw_slab, waste)
        items.append(
            BOQLineItem(
                category="Ván khuôn",
                story_name=slab_lvl_name,
                element_name="Ván khuôn Đáy sàn & Ban công (đã trừ đáy dầm & cột)",
                unit="m²",
                net_qty=ns,
                waste_pct=waste,
                gross_qty=gs,
                formula_note=(
                    f"S_sàn ({area_gross:.1f}m², {src_txt}"
                    + (f", đã trừ lỗ thang {tot_sw_void_m2:.1f}m²" if tot_sw_void_m2 > 1e-4 else "")
                    + f") - S_đáy dầm & cột ({deduct_beams_cols:.1f}m²)"
                ),
            )
        )

    # --- 4. VÁN KHUÔN CẦU THANG + DẦM CHIẾU NGHỈ (DCN), LANH TÔ & BỂ NGẦM ---
    sw_cfg = getattr(info, "stairwell", None)
    n_stair_stories = (
        max(1, int(sw_cfg.end_story_index) - int(sw_cfg.start_story_index) + 1)
        if (sw_cfg is not None and sw_cfg.enabled)
        else max(1, info.num_stories - 1)
    )
    if results.stair_results:
        st_r = results.stair_results[0]
        n_fl = max(1, int(st_r.get("num_flights", 2) or 2))
        n_land = max(0, int(st_r.get("num_landings", 1) if st_r.get("num_landings") is not None else 1))
        has_dcn = bool(st_r.get("has_landing_beam", True)) and n_land > 0
        slope_rad = math.radians(float(st_r["slope_deg"]))
        len_inc = float(st_r["flight_run_m"]) / max(math.cos(slope_rad), 0.5)
        w_fl = float(st_r["flight_width_m"])
        w_land = float(st_r["landing_width_m"])
        t_waist = float(st_r.get("waist_thickness_mm", 130)) / 1000.0
        well_w = float(st_r.get("well_width_m", 2.0 * w_fl + 0.2))
        dcn_h_m = float(st_r.get("landing_beam_h_mm", 300)) / 1000.0
        dcn_rib_h = max(0.05, dcn_h_m - t_waist)

        fw_dcn = (n_land * well_w * (2.0 * dcn_rib_h + 0.20)) if has_dcn else 0.0
        st_code = str(st_r.get("stair_type_code", "2_ve_chu_U"))
        land_span_w = w_fl if st_code == "2_ve_chu_L" else (2.0 * w_fl + 0.1)
        fw_land = (n_land * land_span_w * w_land) if (n_land > 0 and w_land > 0) else 0.0
        if st_code == "ban_gap_khuc":
            h_st_m = float(st_r.get("step_rise_mm", 165.0)) / 1000.0
            b_st_m = float(st_r.get("step_tread_mm", 260.0)) / 1000.0
            fold_ratio = (h_st_m + b_st_m) / max(b_st_m, 0.15)
            fw_flight_bot = n_fl * float(st_r["flight_run_m"]) * fold_ratio * w_fl
        else:
            fw_flight_bot = n_fl * len_inc * w_fl
        fw_one_stair = (
            fw_flight_bot
            + fw_land
            + float(st_r["total_steps"]) * (float(st_r["step_rise_mm"]) / 1000.0) * w_fl
            + fw_dcn
        )
        nst, gst = apply_waste(fw_one_stair * n_stair_stories, waste)
        items.append(
            BOQLineItem(
                category="Ván khuôn",
                story_name="Cầu thang & Phụ",
                element_name=f"Ván khuôn Cầu thang bộ & DCN ({n_stair_stories} tầng thang)",
                unit="m²",
                net_qty=nst,
                waste_pct=waste,
                gross_qty=gst,
                formula_note=(
                    f"{n_stair_stories} tầng × {fw_one_stair:.2f} m²/tầng "
                    f"(đáy nghiêng + chiếu nghỉ + cổ bậc + DCN 200×{int(dcn_h_m * 1000)}: {fw_dcn:.2f}m²)"
                ),
            )
        )

    for aux in results.aux_results:
        if aux.get("kind") == "lintel":
            n_lin_tot = settings.num_lintels_per_floor * max(1, info.num_stories - 1)
            clear_l = float(aux["clear_span_m"])
            l_full = clear_l + (0.50 if clear_l >= 2.0 else 0.40)
            b_m = float(aux["b_mm"]) / 1000.0
            h_m = float(aux["h_mm"]) / 1000.0
            # 2 mặt thành suốt chiều dài lanh tô + 1 mặt đáy trong phạm vi thông thủy cửa
            fw_lin = n_lin_tot * (2.0 * l_full * h_m + clear_l * b_m)
            nl, gl = apply_waste(fw_lin, waste)
            items.append(
                BOQLineItem(
                    category="Ván khuôn",
                    story_name="Cầu thang & Phụ",
                    element_name=f"Ván khuôn Lanh tô cửa ({n_lin_tot} cấu kiện {aux['b_mm']}×{aux['h_mm']})",
                    unit="m²",
                    net_qty=nl,
                    waste_pct=waste,
                    gross_qty=gl,
                    formula_note=f"{n_lin_tot} cái × (2 thành {l_full:.2f}×{h_m:.2f} + đáy cửa {clear_l:.2f}×{b_m:.2f})",
                )
            )
        elif aux.get("kind") == "tank":
            tw = aux["wall_thick_mm"] / 1000.0
            L_i, B_i, H_i = aux["inner_L_m"], aux["inner_B_m"], aux["inner_H_m"]
            L_o, B_o = L_i + 2.0 * tw, B_i + 2.0 * tw
            fw_tank = 2.0 * (L_i + B_i) * H_i + 2.0 * (L_o + B_o) * H_i + L_i * B_i
            ntk, gtk = apply_waste(fw_tank, waste)
            items.append(
                BOQLineItem(
                    category="Ván khuôn",
                    story_name="Phần Móng",
                    element_name=f"Ván khuôn {aux['tank_type']} (thành trong/ngoài + nắp)",
                    unit="m²",
                    net_qty=ntk,
                    waste_pct=waste,
                    gross_qty=gtk,
                    formula_note=f"2 mặt thành + đáy nắp ({L_i}×{B_i}×{H_i}m)",
                )
            )
        elif aux.get("kind") == "elevator":
            fw_ev = float(aux.get("total_formwork_m2", 0.0) or 0.0)
            nev, gev = apply_waste(fw_ev, waste)
            items.append(
                BOQLineItem(
                    category="Ván khuôn",
                    story_name="Cầu thang & Phụ",
                    element_name=f"Ván khuôn Thang máy {aux['capacity_kg']}kg (Hố pit + Giếng thang + Dầm đỉnh)",
                    unit="m²",
                    net_qty=nev,
                    waste_pct=waste,
                    gross_qty=gev,
                    formula_note=f"Hố pit -{aux['pit_depth_m']}m + Giếng cao {aux['total_shaft_height_m']}m + Dầm đỉnh {aux['overhead_beam_size']}",
                )
            )
        elif aux.get("kind") == "basement":
            fw_bm = float(aux.get("total_formwork_m2", 0.0) or 0.0)
            nbm, gbm = apply_waste(fw_bm, waste)
            items.append(
                BOQLineItem(
                    category="Ván khuôn",
                    story_name="Phần Móng",
                    element_name=f"Ván khuôn {aux['mode_label']} (2 mặt vách chắn + thành đáy + ram dốc)",
                    unit="m²",
                    net_qty=nbm,
                    waste_pct=waste,
                    gross_qty=gbm,
                    formula_note=f"Hầm {aux['plan_W_m']}×{aux['plan_L_m']}×{aux['clear_height_m']}m (Vách {aux['wall_thick_mm']}mm, Đáy {aux['bottom_slab_mm']}mm)",
                )
            )
        elif aux.get("kind") == "transfer_beam":
            fw_pc = float(aux.get("col_formwork_m2", 0.0) or 0.0)
            npc, gpc = apply_waste(fw_pc, waste)
            items.append(
                BOQLineItem(
                    category="Ván khuôn",
                    story_name="Cầu thang & Phụ",
                    element_name=f"Ván khuôn Cột cấy {aux['col_id']} ({aux['col_b_mm']}×{aux['col_h_mm']}, {aux['story_range_label']})",
                    unit="m²",
                    net_qty=npc,
                    waste_pct=waste,
                    gross_qty=gpc,
                    formula_note=f"Chu vi {2*(aux['col_b_mm']+aux['col_h_mm'])/1000.0:.2f}m × H={aux['total_col_height_m']}m",
                )
            )

    return items
