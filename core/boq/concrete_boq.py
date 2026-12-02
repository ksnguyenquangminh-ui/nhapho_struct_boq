"""Bóc tách khối lượng bê tông kết cấu (m3) đồng bộ từng cấu kiện chi tiết (Cột giật cấp, DC/DD/DP, Ô sàn/Ban công)."""

import math
from typing import List, Tuple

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


def calc_concrete_boq(
    info: ProjectInfo,
    results: ProjectResults,
    settings: BOQSettings,
) -> Tuple[List[BOQLineItem], float]:
    """
    Tính khối lượng bê tông (m3) toàn công trình theo từng cấu kiện thực tế, có trừ giao nhau.
    Trả về: (danh sách BOQLineItem, thể tích bê tông ngầm dưới cốt ±0.000 để tính đắp đất).
    """
    items: List[BOQLineItem] = []
    founds = get_effective_foundations(info, results)
    waste = settings.waste_concrete_pct
    conc_grade = info.materials.concrete_grade

    submerged_concrete_net_m3 = 0.0

    # --- 1. BÊ TÔNG MÓNG ---
    v_found_net = 0.0
    avg_H_found = 0.0
    for f in founds:
        L_m, B_m, H_m = float(f["L_m"]), float(f["B_m"]), float(f["H_m"])
        avg_H_found += (float(f.get("beam_h_mm", 600)) / 1000.0) if f.get("foundation_type") == "Móng băng" else H_m
        if f.get("foundation_type") == "Móng băng":
            b_bm = float(f.get("beam_b_mm", 300)) / 1000.0
            h_bm = float(f.get("beam_h_mm", 600)) / 1000.0
            v_wing = L_m * B_m * H_m
            v_rib = L_m * b_bm * max(0.0, h_bm - H_m)
            v_found_net += v_wing + v_rib
        elif f.get("foundation_type") == "Móng đơn":
            v_found_net += L_m * B_m * H_m * 0.85
        else:
            v_found_net += L_m * B_m * H_m

    avg_H_found = (avg_H_found / len(founds)) if founds else 0.6
    submerged_concrete_net_m3 += v_found_net
    nf, gf = apply_waste(v_found_net, waste)
    items.append(
        BOQLineItem(
            category="Bê tông",
            story_name="Phần Móng",
            element_name=f"Bê tông {conc_grade} {info.soil.foundation_type} ({len(founds)} cấu kiện)",
            unit="m³",
            net_qty=nf,
            waste_pct=waste,
            gross_qty=gf,
            formula_note="Tính theo kích thước L×B×H từng cấu kiện móng (móng đơn vát hệ số 0.85)",
        )
    )

    # --- 2. CỘT TẦNG HẦM (CH-...) HOẶC CỔ CỘT (đọc đúng tiết diện & chiều cao thực) ---
    sub_cols, has_bm_boq, sub_col_lbl = get_sub_columns_detailed(info, results, settings)
    has_bm_aux = any(aux.get("kind") == "basement" for aux in (getattr(results, "aux_results", None) or []))
    h_neck_m = get_effective_neck_height_m(info, avg_H_found)
    v_neck_net = sum(
        (c["b_mm"] / 1000.0) * (c["h_mm"] / 1000.0) * h_neck_m
        for c in sub_cols
    )
    if not (has_bm_boq and has_bm_aux):
        submerged_concrete_net_m3 += v_neck_net
    uniq_sub_secs = sorted({f"{c['b_mm']}×{c['h_mm']}" for c in sub_cols})
    nn, gn = apply_waste(v_neck_net, waste)
    if has_bm_boq:
        _col_el_name = f"Bê tông {conc_grade} Cột {sub_col_lbl} ({len(sub_cols)} cột CH: {', '.join(uniq_sub_secs)})"
        _col_el_note = f"Cộng từng cột {sub_col_lbl} (CH-...) theo tiết diện Tab 1 × H_hầm={h_neck_m:.2f}m"
    else:
        _col_el_name = f"Bê tông {conc_grade} Cổ cột ({len(sub_cols)} cổ cột: {', '.join(uniq_sub_secs)})"
        _col_el_note = f"Cộng từng cổ cột theo tiết diện trục T1 × cao cổ {h_neck_m:.2f}m"
    items.append(
        BOQLineItem(
            category="Bê tông",
            story_name="Phần Móng",
            element_name=_col_el_name,
            unit="m³",
            net_qty=nn,
            waste_pct=waste,
            gross_qty=gn,
            formula_note=_col_el_note,
        )
    )

    # --- 3. GIẰNG MÓNG, ĐÀ KIỀNG / DẦM NẮP HẦM (substructure_v2 đã khử trùng) & SÀN TẦNG 1 / NẮP HẦM ---
    _dk_title = "Dầm nắp hầm / Đà kiềng" if has_bm_boq else "Đà kiềng"
    sub_boq = get_substructure_boq_details(info, sub_cols)
    if sub_boq.get("has_v2"):
        gm_d = sub_boq["tie"]
        dk_d = sub_boq["plinth"]
        if gm_d["count"] > 0 and gm_d["concrete_m3"] > 0:
            submerged_concrete_net_m3 += gm_d["concrete_m3"]
            ngm, ggm = apply_waste(gm_d["concrete_m3"], waste)
            items.append(
                BOQLineItem(
                    category="Bê tông",
                    story_name="Phần Móng",
                    element_name=f"Bê tông {conc_grade} Giằng móng ({gm_d['count']} đoạn: {', '.join(gm_d['sections'])})",
                    unit="m³",
                    net_qty=ngm,
                    waste_pct=waste,
                    gross_qty=ggm,
                    formula_note=f"Đồng bộ Tab Phần ngầm • L_net={gm_d['net_len_m']:.2f}m (đã trừ giao cột, H={sub_boq['neck_h_m']:.2f}m)",
                )
            )
        if dk_d["count"] > 0 and dk_d["concrete_m3"] > 0:
            if not (has_bm_boq and has_bm_aux):
                submerged_concrete_net_m3 += dk_d["concrete_m3"]
            ndk, gdk = apply_waste(dk_d["concrete_m3"], waste)
            dedup_note = f"; đã khử trùng {sub_boq['suppressed_plinth_count']} đoạn do H_cổ=0" if sub_boq["suppressed_plinth_count"] > 0 else ""
            items.append(
                BOQLineItem(
                    category="Bê tông",
                    story_name="Phần Móng",
                    element_name=f"Bê tông {conc_grade} {_dk_title} ({dk_d['count']} đoạn: {', '.join(dk_d['sections'])})",
                    unit="m³",
                    net_qty=ndk,
                    waste_pct=waste,
                    gross_qty=gdk,
                    formula_note=f"Đồng bộ Tab Phần ngầm (Cốt ±0.00) • L_net={dk_d['net_len_m']:.2f}m{dedup_note}",
                )
            )
    else:
        tie_info = get_tie_beam_lengths(info, sub_cols)
        dk_b_m = settings.tie_beam_b_mm / 1000.0
        dk_h_m = settings.tie_beam_h_mm / 1000.0
        len_dk_net = tie_info["net_len_m"]
        v_dk_net = len_dk_net * dk_b_m * dk_h_m
        if not (has_bm_boq and has_bm_aux):
            submerged_concrete_net_m3 += v_dk_net

        ndk, gdk = apply_waste(v_dk_net, waste)
        items.append(
            BOQLineItem(
                category="Bê tông",
                story_name="Phần Móng",
                element_name=f"Bê tông {conc_grade} {_dk_title} ({settings.tie_beam_b_mm}×{settings.tie_beam_h_mm})",
                unit="m³",
                net_qty=ndk,
                waste_pct=waste,
                gross_qty=gdk,
                formula_note=f"L_net={len_dk_net:.2f}m × {dk_b_m:.2f} × {dk_h_m:.2f}m ({tie_info['mode_note']})",
            )
        )

    gslab_boq = get_ground_slab_boq_details(info)
    if gslab_boq.get("has_ground_slab") and gslab_boq.get("has_concrete"):
        ns1, gs1 = apply_waste(gslab_boq["concrete_m3"], waste)
        th_lbl = "/".join(str(t) for t in gslab_boq["thicknesses_mm"])
        _s1_lbl = "Sàn Nắp hầm / Sàn Tầng 1" if has_bm_boq else "Sàn Tầng 1"
        items.append(
            BOQLineItem(
                category="Bê tông",
                story_name="Tầng 1 (Cốt ±0.00)",
                element_name=f"Bê tông {conc_grade} {_s1_lbl} ({gslab_boq['active_bays']} ô, h={th_lbl}mm)",
                unit="m³",
                net_qty=ns1,
                waste_pct=waste,
                gross_qty=gs1,
                formula_note=f"S={gslab_boq['area_m2']:.2f}m² • {gslab_boq['system']}",
            )
        )

    # --- 4. PHẦN THÂN THEO TỪNG TẦNG (CỘT GIẬT CẤP + DẦM DC/DD/DP + Ô SÀN & BAN CÔNG) ---
    for s_idx, story in enumerate(info.stories):
        st_name = story.name
        slab_lvl_name = get_story_slab_level_name(info.stories, s_idx)
        cols_st = get_story_columns_detailed(info, story, s_idx, results, settings)
        beams_st = get_story_beams_detailed(info, story, s_idx, results, settings)
        slabs_st, slab_from_des = get_story_slabs_detailed(info, story, results)
        h_slab_avg_m = get_story_slab_thickness_mm(st_name, results, settings, info=info) / 1000.0

        # 4.1 Cột tầng (tính suốt chiều cao tầng H_tầng theo đúng tiết diện riêng từng trục)
        v_col_net = sum(
            (c["b_mm"] / 1000.0) * (c["h_mm"] / 1000.0) * story.height_m
            for c in cols_st
        )
        uniq_c_secs = sorted({f"{c['b_mm']}×{c['h_mm']}" for c in cols_st})
        nc, gc = apply_waste(v_col_net, waste)
        items.append(
            BOQLineItem(
                category="Bê tông",
                story_name=st_name,
                element_name=f"Bê tông {conc_grade} Cột ({len(cols_st)} cột: {', '.join(uniq_c_secs)})",
                unit="m³",
                net_qty=nc,
                waste_pct=waste,
                gross_qty=gc,
                formula_note=f"Cộng từng cột theo tiết diện tầng × H={story.height_m}m",
            )
        )

        # 4.2 Dầm tầng (cộng từng đoạn DC + DD + DP đang bật, bỏ dầm tắt, trừ giao cột & chiều dày sàn)
        v_beam_net = 0.0
        len_beam_net = 0.0
        n_dc = sum(1 for b in beams_st if b["beam_type"] == "Dầm chính")
        n_dd = sum(1 for b in beams_st if b["beam_type"] == "Dầm dọc")
        n_dp = sum(1 for b in beams_st if b["is_secondary"])
        for bm in beams_st:
            b_m = bm["b_mm"] / 1000.0
            h_web_m = max(0.05, bm["h_mm"] / 1000.0 - h_slab_avg_m)
            len_beam_net += bm["net_len_m"]
            v_beam_net += bm["net_len_m"] * b_m * h_web_m

        nb, gb = apply_waste(v_beam_net, waste)
        items.append(
            BOQLineItem(
                category="Bê tông",
                story_name=slab_lvl_name,
                element_name=f"Bê tông {conc_grade} Dầm sàn ({n_dc} DC + {n_dd} DD + {n_dp} DP)",
                unit="m³",
                net_qty=nb,
                waste_pct=waste,
                gross_qty=gb,
                formula_note=f"Cộng {len(beams_st)} đoạn dầm bật (L_net={len_beam_net:.2f}m, trừ giao cột & dày sàn tb {int(h_slab_avg_m * 1000)}mm)",
            )
        )

        # 4.3 Bản sàn & Ban công tầng (trừ ô Trống & trừ tổng tiết diện cột thực tế của tầng)
        col_footprint_m2 = sum((c["b_mm"] / 1000.0) * (c["h_mm"] / 1000.0) for c in cols_st)
        if slabs_st:
            v_slab_gross = sum(
                float(p["lx_m"]) * float(p["ly_m"]) * (float(p["thickness_mm"]) / 1000.0)
                for p in slabs_st
            )
            slab_area_gross = sum(float(p["lx_m"]) * float(p["ly_m"]) for p in slabs_st)
            from core.boq import get_story_slab_unsubtracted_void_details

            unsub_void_m2, unsub_void_m3, tot_sw_void_m2 = get_story_slab_unsubtracted_void_details(
                info, story, s_idx, slabs_st
            )
            v_slab_net = max(0.0, v_slab_gross - col_footprint_m2 * h_slab_avg_m - unsub_void_m3)
            src_txt = "thiết kế Bước 4" if slab_from_des else "mặt bằng Tab 1 (trừ ô Trống + gồm BC)"
            sw_txt = (
                f" - đã trừ lỗ thang {tot_sw_void_m2:.2f}m²"
                if tot_sw_void_m2 > 1e-4
                else ""
            )
            slab_note = (
                f"{len(slabs_st)} ô ({src_txt}, S_tịnh={max(0.0, slab_area_gross - unsub_void_m2):.1f}m²{sw_txt}) "
                f"- trừ giao {len(cols_st)} cột ({col_footprint_m2:.2f}m²)"
            )
        else:
            v_slab_net = 0.0
            slab_note = "Tầng không có ô sàn bật (100% ô Trống)"

        ns, gs = apply_waste(v_slab_net, waste)
        items.append(
            BOQLineItem(
                category="Bê tông",
                story_name=slab_lvl_name,
                element_name=f"Bê tông {conc_grade} Bản sàn & Ban công (dày tb {int(h_slab_avg_m * 1000)}mm)",
                unit="m³",
                net_qty=ns,
                waste_pct=waste,
                gross_qty=gs,
                formula_note=slab_note,
            )
        )

    # --- 5. CẦU THANG BỘ (bản nghiêng + bậc tam giác + chiếu nghỉ + dầm chiếu nghỉ) ---
    sw_cfg = getattr(info, "stairwell", None)
    n_stair_stories = (
        max(1, int(sw_cfg.end_story_index) - int(sw_cfg.start_story_index) + 1)
        if (sw_cfg is not None and sw_cfg.enabled)
        else max(1, info.num_stories - 1)
    )
    if results.stair_results:
        st_r = results.stair_results[0]
        st_code = str(st_r.get("stair_type_code", "2_ve_chu_U"))
        n_fl = max(1, int(st_r.get("num_flights", 2) or 2))
        n_land = max(0, int(st_r.get("num_landings", 1) if st_r.get("num_landings") is not None else 1))
        has_dcn = bool(st_r.get("has_landing_beam", True)) and n_land > 0
        slope_rad = math.radians(float(st_r["slope_deg"]))
        len_inclined = float(st_r["flight_run_m"]) / max(math.cos(slope_rad), 0.5)
        w_fl = float(st_r["flight_width_m"])
        w_land = float(st_r["landing_width_m"])
        t_waist = float(st_r["waist_thickness_mm"]) / 1000.0
        n_steps_tot = float(st_r.get("total_steps", 21))
        h_step_m = float(st_r.get("step_rise_mm", 165.0)) / 1000.0
        b_step_m = float(st_r.get("step_tread_mm", 260.0)) / 1000.0
        well_w = float(st_r.get("well_width_m", 2.0 * w_fl + 0.2))
        dcn_h_m = float(st_r.get("landing_beam_h_mm", 300)) / 1000.0
        dcn_rib_h = max(0.05, dcn_h_m - t_waist)

        if st_code == "ban_gap_khuc":
            fold_ratio = (h_step_m + b_step_m) / max(b_step_m, 0.15)
            v_waist = n_fl * (float(st_r["flight_run_m"]) * fold_ratio * w_fl * t_waist)
            v_steps = 0.0
        else:
            v_waist = n_fl * (len_inclined * w_fl * t_waist)
            v_steps = n_steps_tot * 0.5 * h_step_m * b_step_m * w_fl
        land_span_w = w_fl if st_code == '2_ve_chu_L' else (2.0 * w_fl + 0.1)
        v_landing = (n_land * land_span_w * w_land * t_waist) if (n_land > 0 and w_land > 0) else 0.0
        v_dcn = (n_land * well_w * 0.20 * dcn_rib_h) if has_dcn else 0.0
        v_one_stair = v_waist + v_steps + v_landing + v_dcn
        v_stair_total = v_one_stair * n_stair_stories
        nst, gst = apply_waste(v_stair_total, waste)
        items.append(
            BOQLineItem(
                category="Bê tông",
                story_name="Cầu thang & Phụ",
                element_name=f"Bê tông {conc_grade} Cầu thang bộ + Bậc + DCN ({n_stair_stories} tầng thang)",
                unit="m³",
                net_qty=nst,
                waste_pct=waste,
                gross_qty=gst,
                formula_note=(
                    f"{n_stair_stories} tầng × {v_one_stair:.2f} m³/tầng "
                    f"(bản {v_waist:.2f} + bậc {v_steps:.2f} + chiếu nghỉ {v_landing:.2f} + DCN 200×{int(dcn_h_m * 1000)} {v_dcn:.2f})"
                ),
            )
        )

    # --- 6. CẤU KIỆN PHỤ (LANH TÔ & BỂ NGẦM) ---
    for aux in results.aux_results:
        if aux.get("kind") == "lintel":
            n_lin_tot = settings.num_lintels_per_floor * max(1, info.num_stories - 1)
            l_full = float(aux["clear_span_m"]) + (0.50 if float(aux["clear_span_m"]) >= 2.0 else 0.40)
            v_lin = n_lin_tot * l_full * (aux["b_mm"] / 1000.0) * (aux["h_mm"] / 1000.0)
            nl, gl = apply_waste(v_lin, waste)
            items.append(
                BOQLineItem(
                    category="Bê tông",
                    story_name="Cầu thang & Phụ",
                    element_name=f"Bê tông {conc_grade} Lanh tô cửa ({n_lin_tot} cấu kiện {aux['b_mm']}×{aux['h_mm']})",
                    unit="m³",
                    net_qty=nl,
                    waste_pct=waste,
                    gross_qty=gl,
                    formula_note=f"{n_lin_tot} cái × L={l_full:.2f}m × {aux['b_mm']}×{aux['h_mm']}mm",
                )
            )
        elif aux.get("kind") == "tank":
            tw = aux["wall_thick_mm"] / 1000.0
            tb = aux["bottom_thick_mm"] / 1000.0
            tt = aux["top_thick_mm"] / 1000.0
            L_o = aux["inner_L_m"] + 2.0 * tw
            B_o = aux["inner_B_m"] + 2.0 * tw
            H_o = aux["inner_H_m"] + tb + tt
            v_tank = (L_o * B_o * H_o) - (aux["inner_L_m"] * aux["inner_B_m"] * aux["inner_H_m"])
            ntk, gtk = apply_waste(v_tank, waste)
            items.append(
                BOQLineItem(
                    category="Bê tông",
                    story_name="Phần Móng",
                    element_name=f"Bê tông chống thấm {aux['tank_type']} ({aux['volume_m3']} m³)",
                    unit="m³",
                    net_qty=ntk,
                    waste_pct=waste,
                    gross_qty=gtk,
                    formula_note=f"Phủ bì ({L_o:.2f}×{B_o:.2f}×{H_o:.2f}) - Lọt lòng ({aux['volume_m3']}m³)",
                )
            )
        elif aux.get("kind") == "elevator":
            v_pit = float(aux.get("pit_concrete_m3", 0.0) or 0.0)
            v_sh = float(aux.get("shaft_concrete_m3", 0.0) or 0.0)
            v_oh = float(aux.get("overhead_beam_concrete_m3", 0.0) or 0.0)
            submerged_concrete_net_m3 += v_pit
            nev, gev = apply_waste(v_pit + v_sh + v_oh, waste)
            items.append(
                BOQLineItem(
                    category="Bê tông",
                    story_name="Cầu thang & Phụ",
                    element_name=f"Bê tông {conc_grade} Thang máy {aux['capacity_kg']}kg (Hố pit + Giếng thang + Dầm đỉnh)",
                    unit="m³",
                    net_qty=nev,
                    waste_pct=waste,
                    gross_qty=gev,
                    formula_note=f"Hố pit {v_pit:.2f} + Giếng ({aux['shaft_type_label']}) {v_sh:.2f} + Dầm đỉnh {v_oh:.2f} m³",
                )
            )
        elif aux.get("kind") == "basement":
            v_bw = float(aux.get("wall_concrete_m3", 0.0) or 0.0)
            v_bb = float(aux.get("bottom_concrete_m3", 0.0) or 0.0)
            v_br = float(aux.get("ramp_concrete_m3", 0.0) or 0.0)
            # Lưu ý: v_bw + v_bb đã nằm trọn trong khối tích phủ bì v_bsm_outer ở earthwork_boq -> không cộng trùng vào submerged_concrete_net_m3
            nbm, gbm = apply_waste(v_bw + v_bb + v_br, waste)
            items.append(
                BOQLineItem(
                    category="Bê tông",
                    story_name="Phần Móng",
                    element_name=f"Bê tông chống thấm {conc_grade}/W8 {aux['mode_label']} (Vách + Bản đáy + Ram dốc)",
                    unit="m³",
                    net_qty=nbm,
                    waste_pct=waste,
                    gross_qty=gbm,
                    formula_note=f"Vách {aux['wall_thick_mm']}mm ({v_bw:.2f}) + Bản đáy {aux['bottom_slab_mm']}mm ({v_bb:.2f}) + Ram dốc ({v_br:.2f}) m³",
                )
            )
        elif aux.get("kind") == "transfer_beam":
            v_pc = float(aux.get("col_concrete_m3", 0.0) or 0.0)
            npc, gpc = apply_waste(v_pc, waste)
            items.append(
                BOQLineItem(
                    category="Bê tông",
                    story_name="Cầu thang & Phụ",
                    element_name=f"Bê tông {conc_grade} Cột cấy {aux['col_id']} ({aux['col_b_mm']}×{aux['col_h_mm']}, {aux['story_range_label']})",
                    unit="m³",
                    net_qty=npc,
                    waste_pct=waste,
                    gross_qty=gpc,
                    formula_note=f"{aux['col_b_mm']/1000.0:.2f}×{aux['col_h_mm']/1000.0:.2f}×H={aux['total_col_height_m']}m trên {aux['transfer_beam_label']}",
                )
            )

    return items, round(submerged_concrete_net_m3, 3)
