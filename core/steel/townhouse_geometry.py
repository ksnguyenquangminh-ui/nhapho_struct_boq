"""Lõi hình học, đặc trưng thép hình H/I/SHS, cấu tạo Sàn Deck & sơ bộ tiết diện Nhà phố Khung thép nhiều tầng."""

from __future__ import annotations

import math
from typing import Any, Dict, List

from core.steel.zamil_geometry import (
    STEEL_DENSITY_KG_M3,
    ISectionProps,
    calc_i_section_props,
    get_steel_material_params,
)
from models.steel_townhouse_model import (
    DECK_PROFILE_CATALOG,
    STEEL_PROFILE_CATALOG,
    SteelTownhouseConfig,
)


def get_steel_profile_props(profile_name: str, label_override: str = "") -> ISectionProps:
    """Tính đặc trưng hình học chính xác cho tiết diện thép hình H/I hoặc thép hộp vuông SHS."""
    raw = STEEL_PROFILE_CATALOG.get(profile_name, STEEL_PROFILE_CATALOG["H250x250x9x14"])
    disp = label_override or profile_name
    if raw["shape"] == "BOX":
        h = float(raw["h_mm"])
        b = float(raw["bf_mm"])
        t = float(raw["tw_mm"])
        hi = max(20.0, h - 2.0 * t)
        bi = max(20.0, b - 2.0 * t)
        area_mm2 = h * b - hi * bi
        ix_mm4 = (b * (h ** 3) - bi * (hi ** 3)) / 12.0
        iy_mm4 = (h * (b ** 3) - hi * (bi ** 3)) / 12.0
        wx_mm3 = 2.0 * ix_mm4 / h
        wy_mm3 = 2.0 * iy_mm4 / b
        area_cm2 = area_mm2 / 100.0
        ix_cm4 = ix_mm4 / 1e4
        iy_cm4 = iy_mm4 / 1e4
        rx_cm = math.sqrt(max(ix_cm4 / max(area_cm2, 1e-6), 1e-6))
        ry_cm = math.sqrt(max(iy_cm4 / max(area_cm2, 1e-6), 1e-6))
        wt = (area_mm2 * 1e-6) * STEEL_DENSITY_KG_M3
        return ISectionProps(
            name=disp,
            h_mm=round(h, 1),
            bf_mm=round(b, 1),
            tw_mm=round(t, 1),
            tf_mm=round(t, 1),
            hw_mm=round(hi, 1),
            area_cm2=round(area_cm2, 2),
            Ix_cm4=round(ix_cm4, 1),
            Wx_cm3=round(wx_mm3 / 1e3, 1),
            ix_cm=round(rx_cm, 2),
            Iy_cm4=round(iy_cm4, 1),
            Wy_cm3=round(wy_mm3 / 1e3, 1),
            iy_cm=round(ry_cm, 2),
            weight_kg_m=round(wt, 2),
            slenderness_web=round(hi / t, 1),
            slenderness_flange=round(bi / t, 1),
        )
    return calc_i_section_props(disp, raw["h_mm"], raw["bf_mm"], raw["tw_mm"], raw["tf_mm"])


def suggest_preliminary_steel_townhouse_sections(cfg: SteelTownhouseConfig) -> Dict[str, Any]:
    """Đề xuất nhanh tiết diện cột H, dầm chính/dọc/phụ I và chiều dày sàn Deck theo số tầng & nhịp."""
    n = max(2, min(7, int(cfg.num_stories)))
    nx = 2 if int(cfg.num_bays_x) >= 2 else 1
    lx = max(3.0, float(cfg.width_x_m)) / nx
    ly = max(3.0, float(cfg.bay_y_m))

    col_p = "H200x200x8x12" if n <= 3 else ("H300x300x10x15" if n <= 5 else "H350x350x12x19")
    mb_p = "I250x125x6x9" if lx <= 4.5 else ("I300x150x6.5x9" if lx <= 6.0 else ("I350x175x7x11" if lx <= 7.5 else "I400x200x8x13"))
    tb_p = "I200x100x5.5x8" if ly <= 4.0 else ("I250x125x6x9" if ly <= 5.5 else "I300x150x6.5x9")
    sb_cnt = 1 if ly <= 5.2 else 2
    sb_p = "I200x100x5.5x8" if lx <= 4.2 else ("I250x125x6x9" if lx <= 6.0 else "I300x150x6.5x9")
    deck_t = 0.95 if (ly / (sb_cnt + 1)) <= 2.6 else 1.15
    slab_h = 120 if (ly / (sb_cnt + 1)) <= 2.6 else 130

    return {
        "col_profile": col_p,
        "main_beam_profile": mb_p,
        "tie_beam_profile": tb_p,
        "sec_beam_profile": sb_p,
        "sec_beam_count_per_bay": sb_cnt,
        "deck_thick_mm": deck_t,
        "slab_total_h_mm": slab_h,
    }


def build_steel_townhouse_geometry(cfg: SteelTownhouseConfig) -> Dict[str, Any]:
    """Dựng đầy đủ lưới trục, cao độ các tầng, nhịp sàn Deck, đặc trưng thép hình & khái toán khối lượng sơ bộ."""
    n_st = max(2, min(7, int(cfg.num_stories)))
    h1 = max(2.8, float(cfg.story_h1_m))
    ht = max(2.6, float(cfg.story_htyp_m))
    W_x = max(3.0, float(cfg.width_x_m))
    n_bx = 2 if int(cfg.num_bays_x) >= 2 else 1
    span_x = round(W_x / n_bx, 3)
    bay_y = max(3.0, float(cfg.bay_y_m))
    n_by = max(1, int(cfg.num_bays_y))
    L_y = round(bay_y * n_by, 2)
    bal_m = max(0.0, float(cfg.balcony_front_m))

    # Danh sách tầng từ Tầng 1 lên Tầng N (Mái)
    stories: List[Dict[str, Any]] = []
    elev = 0.0
    for i in range(1, n_st + 1):
        hi = h1 if i == 1 else ht
        elev_top = round(elev + hi, 3)
        is_roof = i == n_st
        stories.append(
            {
                "index": i,
                "name": f"Tầng {i} (Mái)" if is_roof else f"Tầng {i}",
                "height_m": round(hi, 2),
                "z_bot_m": round(elev, 2),
                "z_top_m": elev_top,
                "is_roof": is_roof,
                "floor_area_m2": round(W_x * (L_y + (bal_m if i >= 2 else 0.0)), 1),
            }
        )
        elev = elev_top

    x_coords = [round(i * span_x, 3) for i in range(n_bx + 1)]
    y_coords = [round(j * bay_y, 3) for j in range(n_by + 1)]
    n_cols_plan = len(x_coords) * len(y_coords)

    # Nhịp làm việc sàn Deck (tôn sóng gác vuông góc lên dầm chính & dầm phụ phương X -> nhịp chạy theo Y)
    sb_cnt = max(0, min(3, int(cfg.sec_beam_count_per_bay)))
    deck_span_m = round(bay_y / (sb_cnt + 1), 3)

    deck_meta = DECK_PROFILE_CATALOG.get(cfg.deck_profile, next(iter(DECK_PROFILE_CATALOG.values())))
    slab_h_mm = max(int(deck_meta["rib_h_mm"]) + 50, int(cfg.slab_total_h_mm))
    conc_eff_h_mm = max(50.0, float(slab_h_mm) - float(deck_meta["avg_conc_deduct_mm"]))
    deck_wt_kg_m2 = round(float(deck_meta["weight_kg_m2_per_mm"]) * float(cfg.deck_thick_mm), 2)

    # Đặc trưng tiết diện 4 cấu kiện chính
    sec_col = get_steel_profile_props(cfg.col_profile, f"Cột chính ({cfg.col_profile})")
    sec_mb = get_steel_profile_props(cfg.main_beam_profile, f"Dầm chính X ({cfg.main_beam_profile})")
    sec_tb = get_steel_profile_props(cfg.tie_beam_profile, f"Dầm dọc Y ({cfg.tie_beam_profile})")
    sec_sb = get_steel_profile_props(cfg.sec_beam_profile, f"Dầm phụ Deck ({cfg.sec_beam_profile})")

    # Ước tính sơ bộ khối lượng kết cấu thép & sàn Deck toàn nhà
    total_h_m = stories[-1]["z_top_m"]
    col_total_len_m = n_cols_plan * total_h_m
    mb_total_len_m = n_st * (n_by + 1) * W_x
    tb_total_len_m = n_st * (n_bx + 1) * (L_y + (bal_m if n_st >= 2 else 0.0))
    sb_total_len_m = n_st * (n_by * sb_cnt) * W_x

    steel_raw_kg = (
        col_total_len_m * sec_col.weight_kg_m
        + mb_total_len_m * sec_mb.weight_kg_m
        + tb_total_len_m * sec_tb.weight_kg_m
        + sb_total_len_m * sec_sb.weight_kg_m
    )
    est_steel_total_kg = round(steel_raw_kg * 1.12, 1)  # +12% bản mã, mặt bích, gân tăng cứng
    total_floor_area = round(sum(s["floor_area_m2"] for s in stories), 1)
    est_steel_kg_m2 = round(est_steel_total_kg / max(total_floor_area, 1.0), 1)
    est_deck_conc_m3 = round(total_floor_area * (conc_eff_h_mm / 1000.0), 2)

    return {
        "num_stories": n_st,
        "total_height_m": round(total_h_m, 2),
        "width_x_m": round(W_x, 2),
        "num_bays_x": n_bx,
        "span_x_m": span_x,
        "bay_y_m": round(bay_y, 2),
        "num_bays_y": n_by,
        "total_length_y_m": L_y,
        "balcony_front_m": round(bal_m, 2),
        "x_coords_m": x_coords,
        "y_coords_m": y_coords,
        "n_cols_plan": n_cols_plan,
        "stories": stories,
        "sec_beam_count_per_bay": sb_cnt,
        "deck_span_m": deck_span_m,
        "deck_meta": deck_meta,
        "slab_total_h_mm": slab_h_mm,
        "conc_eff_h_mm": round(conc_eff_h_mm, 1),
        "deck_sheet_kg_m2": deck_wt_kg_m2,
        "sections": [sec_col, sec_mb, sec_tb, sec_sb],
        "sec_col": sec_col,
        "sec_mb": sec_mb,
        "sec_tb": sec_tb,
        "sec_sb": sec_sb,
        "total_floor_area_m2": total_floor_area,
        "est_steel_total_kg": est_steel_total_kg,
        "est_steel_ton": round(est_steel_total_kg / 1000.0, 2),
        "est_steel_kg_m2": est_steel_kg_m2,
        "est_deck_conc_m3": est_deck_conc_m3,
        "material": get_steel_material_params(cfg.steel_grade),
    }
