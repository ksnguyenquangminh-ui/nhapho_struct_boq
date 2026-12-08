"""Tính Tải trọng Sàn Deck, Dầm–Cột và Gió từng tầng 2 phương X–Y cho Nhà phố Khung thép (TCVN 2737:2023)."""

from __future__ import annotations

from typing import Any, Dict, List

from config.load_standards import (
    WIND_CONVERSION_20Y_TO_10Y,
    WIND_GAMMA_F,
    WIND_ZONES_W0_DAN_M2,
)
from core.loads.wind_load import (
    calc_aerodynamic_coeffs,
    calc_equivalent_height_ze,
    calc_k_ze,
)
from core.steel.townhouse_geometry import build_steel_townhouse_geometry
from models.project_model import ProjectInfo, resolve_effective_building_grade
from models.steel_townhouse_model import SteelTownhouseConfig


def _resolve_w0(wind_zone: str) -> tuple[float, float]:
    raw = WIND_ZONES_W0_DAN_M2.get(str(wind_zone), 95.0)
    w0_dan = float(raw.get("w0", raw.get("W0", 95.0)) if isinstance(raw, dict) else (raw or 95.0))
    return round(w0_dan, 1), round(w0_dan / 100.0, 3)


def build_steel_townhouse_combinations() -> List[Dict[str, Any]]:
    """Danh mục 10 tổ hợp ULS & SLS tiêu chuẩn cho Nhà phố Khung thép nhiều tầng (TCVN 2737:2023)."""
    return [
        {"code": "ULS-1", "state": "ULS", "desc": "1.0·DL + 1.0·LL (Tải trọng đứng cơ bản — chi phối dầm sàn & cột giữa)", "factors": {"DL": 1.0, "LL": 1.0}},
        {"code": "ULS-2", "state": "ULS", "desc": "1.0·DL + 1.0·WX+ (Tĩnh tải + Gió thổi phương X+ mặt hông)", "factors": {"DL": 1.0, "WX": 1.0}},
        {"code": "ULS-3", "state": "ULS", "desc": "1.0·DL + 1.0·WX- (Tĩnh tải + Gió thổi phương X-)", "factors": {"DL": 1.0, "WX": -1.0}},
        {"code": "ULS-4", "state": "ULS", "desc": "1.0·DL + 1.0·WY+ (Tĩnh tải + Gió thổi phương Y+ mặt tiền)", "factors": {"DL": 1.0, "WY": 1.0}},
        {"code": "ULS-5", "state": "ULS", "desc": "1.0·DL + 1.0·WY- (Tĩnh tải + Gió thổi phương Y- mặt hậu)", "factors": {"DL": 1.0, "WY": -1.0}},
        {"code": "ULS-6", "state": "ULS", "desc": "1.0·DL + 0.9·LL + 0.9·WX+ (Tổ hợp 2 tải tạm phương X)", "factors": {"DL": 1.0, "LL": 0.9, "WX": 0.9}},
        {"code": "ULS-7", "state": "ULS", "desc": "1.0·DL + 0.9·LL + 0.9·WY+ (Tổ hợp 2 tải tạm phương Y)", "factors": {"DL": 1.0, "LL": 0.9, "WY": 0.9}},
        {"code": "SLS-1", "state": "SLS", "desc": "1.0·DL_k + 1.0·LL_k (Kiểm tra độ võng dầm thép ≤ L/250 & sàn Deck)", "factors": {"DL_k": 1.0, "LL_k": 1.0}},
        {"code": "SLS-2", "state": "SLS", "desc": "1.0·DL_k + 1.0·WX_k (Kiểm tra chuyển vị đỉnh khung X ≤ H/300 & lệch tầng)", "factors": {"DL_k": 1.0, "WX_k": 1.0}},
        {"code": "SLS-3", "state": "SLS", "desc": "1.0·DL_k + 1.0·WY_k (Kiểm tra chuyển vị đỉnh khung Y ≤ H/300 & lệch tầng)", "factors": {"DL_k": 1.0, "WY_k": 1.0}},
    ]


def calc_steel_townhouse_loads(info: ProjectInfo, cfg: SteelTownhouseConfig | None = None) -> Dict[str, Any]:
    """Tính trọn bộ tải trọng sàn Deck, tải truyền lên hệ dầm và tải gió tầng 2 phương X–Y theo TCVN 2737:2023."""
    scfg = cfg or getattr(info, "steel_townhouse", None) or SteelTownhouseConfig()
    geom = build_steel_townhouse_geometry(scfg)

    # 1. Tải trọng bản Sàn Deck (kN/m²)
    g_conc_k = round((geom["conc_eff_h_mm"] / 1000.0) * 25.0, 3)   # Bê tông cốt thép 25 kN/m³
    g_deck_k = round((geom["deck_sheet_kg_m2"] * 9.81) / 1000.0, 3)
    g_fin_k = round(float(scfg.finish_dead_kN_m2), 3)
    g_part_k = round(float(scfg.partition_eq_kN_m2), 3)

    # Giai đoạn thi công đổ bê tông ướt (tôn Deck tự gánh: BT ướt + tôn + hoạt tải thi công 1.5 kN/m²)
    q_wet_k = round(g_conc_k + g_deck_k + 1.50, 3)
    q_wet_d = round(1.10 * g_conc_k + 1.05 * g_deck_k + 1.30 * 1.50, 3)

    # Giai đoạn sử dụng — Tầng điển hình & Tầng mái
    dl_typ_k = round(g_conc_k + g_deck_k + g_fin_k + g_part_k, 3)
    dl_typ_d = round(1.10 * g_conc_k + 1.05 * g_deck_k + 1.20 * (g_fin_k + g_part_k), 3)

    dl_roof_k = round(g_conc_k + g_deck_k + g_fin_k * 0.85, 3)
    dl_roof_d = round(1.10 * g_conc_k + 1.05 * g_deck_k + 1.20 * (g_fin_k * 0.85), 3)

    ll_typ_k = round(float(scfg.live_floor_kN_m2), 3)
    gamma_ll_typ = 1.20 if ll_typ_k >= 2.0 else 1.30
    ll_typ_d = round(ll_typ_k * gamma_ll_typ, 3)

    ll_roof_k = round(float(scfg.live_roof_kN_m2), 3)
    ll_roof_d = round(ll_roof_k * 1.30, 3)

    # 2. Tải phân bố quy đổi lên Dầm phụ Deck, Dầm chính phương X & Dầm dọc biên Y (kN/m)
    L_deck = geom["deck_span_m"]
    sw_sb_k = round((geom["sec_sb"].weight_kg_m * 9.81) / 1000.0, 3)
    sw_mb_k = round((geom["sec_mb"].weight_kg_m * 9.81) / 1000.0, 3)
    sw_tb_k = round((geom["sec_tb"].weight_kg_m * 9.81) / 1000.0, 3)

    # Dầm phụ đỡ 2 nửa nhịp sàn Deck (bề rộng truyền tải = L_deck)
    q_sb_dl_k = round(dl_typ_k * L_deck + sw_sb_k, 3)
    q_sb_dl_d = round(dl_typ_d * L_deck + 1.05 * sw_sb_k, 3)
    q_sb_ll_k = round(ll_typ_k * L_deck, 3)
    q_sb_ll_d = round(ll_typ_d * L_deck, 3)

    # Dầm chính khung ngang phương X (trục giữa điển hình chịu tổng bề rộng truyền tải = bay_y, gồm cả phản lực dầm phụ + tải sàn trực tiếp)
    bay_y = geom["bay_y_m"]
    q_mb_dl_typ_k = round(dl_typ_k * bay_y + sw_mb_k + sw_sb_k * geom["sec_beam_count_per_bay"], 3)
    q_mb_dl_typ_d = round(dl_typ_d * bay_y + 1.05 * (sw_mb_k + sw_sb_k * geom["sec_beam_count_per_bay"]), 3)
    q_mb_ll_typ_k = round(ll_typ_k * bay_y, 3)
    q_mb_ll_typ_d = round(ll_typ_d * bay_y, 3)

    q_mb_dl_roof_k = round(dl_roof_k * bay_y + sw_mb_k + sw_sb_k * geom["sec_beam_count_per_bay"], 3)
    q_mb_dl_roof_d = round(dl_roof_d * bay_y + 1.05 * (sw_mb_k + sw_sb_k * geom["sec_beam_count_per_bay"]), 3)
    q_mb_ll_roof_k = round(ll_roof_k * bay_y, 3)
    q_mb_ll_roof_d = round(ll_roof_d * bay_y, 3)

    # Dầm dọc biên phương Y (đỡ tường bao ngoài + tự trọng dầm dọc)
    q_tb_wall_k = round(float(scfg.ext_wall_kN_m) + sw_tb_k, 3)
    q_tb_wall_d = round(1.15 * float(scfg.ext_wall_kN_m) + 1.05 * sw_tb_k, 3)

    # 3. Tải trọng Gió từng tầng 2 phương X & Y (TCVN 2737:2023)
    w_zone = str(getattr(info, "wind_zone", "II") or "II")
    terrain = str(getattr(info, "terrain_category", "C") or "C")
    w0_dan, w0_kN = _resolve_w0(w_zone)
    w3s_10 = round(w0_kN * float(WIND_CONVERSION_20Y_TO_10Y), 4)
    gf = max(0.85, min(1.50, float(scfg.wind_gust_Gf or 0.85)))
    gamma_w = float(WIND_GAMMA_F)
    grade = resolve_effective_building_grade(info)
    gamma_n = 1.0 if "III" in grade else (0.95 if "IV" in grade else 1.10)

    H_tot = geom["total_height_m"]
    W_x = geom["width_x_m"]
    L_y = geom["total_length_y_m"]

    # Gió phương X (thổi vào mặt hông dài L_y, chiều sâu theo gió d = W_x)
    cd_x, ce_x = calc_aerodynamic_coeffs(H_tot, W_x)
    c_tot_x = round(cd_x - ce_x, 3)
    # Gió phương Y (thổi vào mặt tiền rộng W_x, chiều sâu theo gió d = L_y)
    cd_y, ce_y = calc_aerodynamic_coeffs(H_tot, L_y)
    c_tot_y = round(cd_y - ce_y, 3)

    n_frames_x = geom["num_bays_y"] + 1
    n_frames_y = geom["num_bays_x"] + 1

    story_wind_rows: List[Dict[str, Any]] = []
    stories = geom["stories"]
    for idx, st_obj in enumerate(stories):
        z_top = st_obj["z_top_m"]
        h_below = st_obj["height_m"]
        h_above = stories[idx + 1]["height_m"] if (idx + 1) < len(stories) else 0.0
        # Cộng thêm tường chắn mái 1.0 m ở tầng trên cùng
        h_trib = round(0.5 * h_below + (0.5 * h_above if h_above > 0 else 1.0), 3)

        ze_x = round(calc_equivalent_height_ze(z_top, H_tot, L_y), 2)
        k_x = calc_k_ze(ze_x, terrain)
        wx_area_k = w3s_10 * k_x * c_tot_x * gf
        fx_total_k = round(wx_area_k * L_y * h_trib, 2)
        fx_total_d = round(fx_total_k * gamma_w * gamma_n, 2)

        ze_y = round(calc_equivalent_height_ze(z_top, H_tot, W_x), 2)
        k_y = calc_k_ze(ze_y, terrain)
        wy_area_k = w3s_10 * k_y * c_tot_y * gf
        fy_total_k = round(wy_area_k * W_x * h_trib, 2)
        fy_total_d = round(fy_total_k * gamma_w * gamma_n, 2)

        story_wind_rows.append(
            {
                "story_index": st_obj["index"],
                "story_name": st_obj["name"],
                "z_top_m": z_top,
                "h_trib_m": h_trib,
                "ze_x_m": ze_x,
                "k_ze_x": k_x,
                "Fx_total_k_kN": fx_total_k,
                "Fx_total_d_kN": fx_total_d,
                "Fx_frame_d_kN": round(fx_total_d / max(n_frames_x, 1), 2),
                "ze_y_m": ze_y,
                "k_ze_y": k_y,
                "Fy_total_k_kN": fy_total_k,
                "Fy_total_d_kN": fy_total_d,
                "Fy_frame_d_kN": round(fy_total_d / max(n_frames_y, 1), 2),
            }
        )

    base_shear_x_d = round(sum(r["Fx_total_d_kN"] for r in story_wind_rows), 2)
    base_shear_y_d = round(sum(r["Fy_total_d_kN"] for r in story_wind_rows), 2)

    return {
        "geom": geom,
        "building_grade": grade,
        "gamma_n": gamma_n,
        "deck_loads": {
            "g_conc_k_kN_m2": g_conc_k,
            "g_deck_k_kN_m2": g_deck_k,
            "g_fin_k_kN_m2": g_fin_k,
            "g_part_k_kN_m2": g_part_k,
            "q_wet_k_kN_m2": q_wet_k,
            "q_wet_d_kN_m2": q_wet_d,
            "dl_typ_k_kN_m2": dl_typ_k,
            "dl_typ_d_kN_m2": dl_typ_d,
            "dl_roof_k_kN_m2": dl_roof_k,
            "dl_roof_d_kN_m2": dl_roof_d,
            "ll_typ_k_kN_m2": ll_typ_k,
            "ll_typ_d_kN_m2": ll_typ_d,
            "ll_roof_k_kN_m2": ll_roof_k,
            "ll_roof_d_kN_m2": ll_roof_d,
        },
        "beam_line_loads": {
            "q_sb_dl_k": q_sb_dl_k,
            "q_sb_dl_d": q_sb_dl_d,
            "q_sb_ll_k": q_sb_ll_k,
            "q_sb_ll_d": q_sb_ll_d,
            "q_mb_dl_typ_k": q_mb_dl_typ_k,
            "q_mb_dl_typ_d": q_mb_dl_typ_d,
            "q_mb_ll_typ_k": q_mb_ll_typ_k,
            "q_mb_ll_typ_d": q_mb_ll_typ_d,
            "q_mb_dl_roof_k": q_mb_dl_roof_k,
            "q_mb_dl_roof_d": q_mb_dl_roof_d,
            "q_mb_ll_roof_k": q_mb_ll_roof_k,
            "q_mb_ll_roof_d": q_mb_ll_roof_d,
            "q_tb_wall_k": q_tb_wall_k,
            "q_tb_wall_d": q_tb_wall_d,
        },
        "wind_meta": {
            "wind_zone": w_zone,
            "terrain_category": terrain,
            "W0_daN_m2": w0_dan,
            "W0_kN_m2": w0_kN,
            "W3s10_kN_m2": w3s_10,
            "G_f": gf,
            "gamma_f": gamma_w,
            "c_tot_x": c_tot_x,
            "c_tot_y": c_tot_y,
            "base_shear_x_d_kN": base_shear_x_d,
            "base_shear_y_d_kN": base_shear_y_d,
        },
        "story_wind_rows": story_wind_rows,
        "combinations": build_steel_townhouse_combinations(),
    }
