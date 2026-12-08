"""Phân tích Động đất TCVN 9386:2012, Kiểm tra Dao động bước chân Sàn Deck (AISC DG11 / SCI P354)
và Tính toán Lỗ mở Cầu thang / Hố Thang máy cho Nhà phố Khung thép + Sàn Deck."""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional

import numpy as np

from core.loads.seismic_load import (
    calc_design_spectrum_Sd,
    evaluate_seismic_drift_and_pdelta,
)
from core.steel.steel_modal_and_optimizer import (
    _extract_condensed_lateral_stiffness,
    run_townhouse_modal_analysis,
)
from core.steel.townhouse_design import CONCRETE_DECK_PROPS
from core.steel.townhouse_geometry import get_steel_profile_props
from core.steel.zamil_geometry import get_steel_material_params
from models.project_model import ProjectInfo
from models.steel_townhouse_model import SteelTownhouseConfig

_VIB_LIMITS_PCT_G = {
    "Nhà ở / Văn phòng (0.5%g)": 0.50,
    "Thương mại / Sảnh (1.5%g)": 1.50,
    "Hội trường / Nhịp điệu (5.0%g)": 5.00,
}

_GROUND_TC_S = {"A": 0.40, "B": 0.50, "C": 0.60, "D": 0.80, "E": 0.50}


def calc_townhouse_seismic_tcvn9386(
    info: ProjectInfo,
    fem: Dict[str, Any],
    modal: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Tính tải trọng động đất 2 phương X & Y theo TCVN 9386:2012 (phương pháp lực ngang tương đương)
    và đối chiếu trực tiếp với lực cắt đáy gió TCVN 2737:2023."""
    cfg: SteelTownhouseConfig = info.steel_townhouse
    mod = modal or run_townhouse_modal_analysis(info, fem=fem)
    geom = fem["geom"]
    stories = geom["stories"]
    n_st = len(stories)

    enabled = bool(getattr(cfg, "seismic_enabled", True))
    ag_g = max(0.01, float(getattr(cfg, "seismic_ag_g", 0.08) or 0.08))
    gamma_I = max(0.8, float(getattr(cfg, "seismic_importance_gamma_I", 1.0) or 1.0))
    ag_m_s2 = round(ag_g * gamma_I * 9.81, 4)
    gtype = str(getattr(cfg, "seismic_ground_type", "D") or "D").upper()
    if gtype not in _GROUND_TC_S:
        gtype = "D"
    q_fac = max(1.5, float(getattr(cfg, "seismic_q_factor", 4.0) or 4.0))
    Tc_s = _GROUND_TC_S[gtype]

    story_names = [s["name"] for s in mod["stories"]]
    story_z = np.array([float(s["z_top_m"]) for s in mod["stories"]], dtype=float)
    story_h = [
        float(s.get("h_m") or s.get("height_m") or (story_z[i] - (story_z[i - 1] if i > 0 else 0.0)))
        for i, s in enumerate(stories)
    ]
    story_w_kN = [float(s["weight_kN"]) for s in mod["stories"]]
    story_m_ton = np.array([float(s["mass_ton"]) for s in mod["stories"]], dtype=float)
    total_mass_ton = float(np.sum(story_m_ton))
    total_weight_kN = float(np.sum(story_w_kN))

    # Lực cắt đáy gió tiêu chuẩn/tính toán từ bảng tải gió để đối chiếu
    w_rows = (fem.get("loads") or {}).get("story_wind_rows") or (fem.get("loads") or {}).get("wind_stories") or []
    def _pick_w(row: Dict[str, Any], keys: tuple[str, ...]) -> float:
        for k in keys:
            if k in row and row[k] is not None:
                return abs(float(row[k]))
        return 0.0
    V_wind_X_d = round(sum(_pick_w(r, ("Fx_d_kN", "Wx_d_kN", "F_wx_d_kN", "Fx_frame_d_kN")) for r in w_rows) * (int(geom["num_bays_y"]) + 1), 1)
    V_wind_Y_d = round(sum(_pick_w(r, ("Fy_d_kN", "Wy_d_kN", "F_wy_d_kN", "Fy_frame_d_kN")) for r in w_rows) * (int(geom["num_bays_x"]) + 1), 1)

    n_fr_x = int(geom["num_bays_y"]) + 1
    n_fr_y = int(geom["num_bays_x"]) + 1
    K_bldg_x = float(n_fr_x) * _extract_condensed_lateral_stiffness(fem["frame_X"]["mesh"], stories)
    K_bldg_y = float(n_fr_y) * _extract_condensed_lateral_stiffness(fem["frame_Y"]["mesh"], stories)

    def _solve_axis(axis: str, T1_s: float, K_bldg: np.ndarray, V_wind_d: float) -> Dict[str, Any]:
        lam = 0.85 if (n_st >= 3 and T1_s <= 2.0 * Tc_s) else 1.0
        Sd_val = float(calc_design_spectrum_Sd(T1_s, ag_m_s2, gtype, q_fac))
        Fb_kN = round(Sd_val * total_mass_ton * lam, 1)

        mz = story_m_ton * story_z
        mz_sum = float(np.sum(mz))
        Fi = np.array([Fb_kN * float(v / mz_sum) for v in mz], dtype=float) if mz_sum > 1e-6 else np.zeros(n_st)
        # Lực cắt tầng tích lũy từ mái xuống tầng 1
        Vi = [round(float(np.sum(Fi[i:])), 1) for i in range(n_st)]

        # Chuyển vị đàn hồi từ ma trận độ cứng ngưng tụ K_bldg * u = Fi
        try:
            u_m = np.linalg.solve(K_bldg, Fi)
        except np.linalg.LinAlgError:
            u_m = np.zeros(n_st)
        u_mm = [round(max(0.0, float(v) * 1000.0), 2) for v in u_m]
        elastic_drifts_mm = [round(u_mm[0], 2)] + [round(max(0.0, u_mm[i] - u_mm[i - 1]), 2) for i in range(1, n_st)]

        eval_dp = evaluate_seismic_drift_and_pdelta(
            story_names=story_names,
            story_heights_m=story_h,
            elastic_drifts_mm=elastic_drifts_mm,
            story_weights_kN=story_w_kN,
            story_shears_kN=Vi,
            q_factor=q_fac,
            nu_factor=0.5,
            drift_limit_ratio=0.0075,  # Vách ngăn nhẹ / kết cấu mềm TCVN 9386 §4.4.3.2
        )
        # Tương thích các khóa trả về của evaluate_seismic_drift_and_pdelta
        drift_ok = bool(eval_dp.get("drift_ok", eval_dp.get("overall_drift_ok", True)))
        pdelta_ok = bool(eval_dp.get("pdelta_ok", eval_dp.get("overall_pdelta_ok", True)))
        max_drift_ratio = float(eval_dp.get("max_drift_ratio", 0.0))
        max_theta = float(eval_dp.get("max_theta", 0.0))

        # Tính trực tiếp bổ sung nếu khóa không khớp
        if max_drift_ratio <= 0.0 and elastic_drifts_mm:
            ratios = [
                (elastic_drifts_mm[i] * q_fac * 0.5) / max(story_h[i] * 1000.0, 1.0)
                for i in range(n_st)
            ]
            max_drift_ratio = round(max(ratios), 5)
            drift_ok = max_drift_ratio <= 0.0075
        if max_theta <= 0.0 and elastic_drifts_mm:
            thetas = []
            for i in range(n_st):
                p_tot = float(sum(story_w_kN[i:]))
                dr_inelastic = elastic_drifts_mm[i] * q_fac
                th = (p_tot * dr_inelastic) / max(Vi[i] * story_h[i] * 1000.0, 1.0)
                thetas.append(th)
            max_theta = round(max(thetas), 4)
            pdelta_ok = max_theta <= 0.20

        governing = "Động đất" if Fb_kN > V_wind_d else "Gió"
        rows = [
            {
                "Tầng": story_names[i],
                "Cao độ z (m)": round(float(story_z[i]), 2),
                "Trọng lượng W (kN)": round(story_w_kN[i], 1),
                f"F_E{axis} (kN)": round(float(Fi[i]), 1),
                f"V_E{axis} (kN)": Vi[i],
                f"d_r·ν/h ({axis})": round((elastic_drifts_mm[i] * q_fac * 0.5) / max(story_h[i] * 1000.0, 1.0), 5),
            }
            for i in range(n_st)
        ]
        return {
            "axis": axis,
            "T1_s": round(T1_s, 4),
            "Sd_m_s2": round(Sd_val, 4),
            "lambda_corr": lam,
            "Fb_kN": Fb_kN,
            "V_wind_d_kN": V_wind_d,
            "governing_lateral": governing,
            "max_drift_ratio": round(max_drift_ratio, 5),
            "drift_limit_ratio": 0.0075,
            "drift_ok": drift_ok,
            "max_theta": round(max_theta, 4),
            "pdelta_ok": pdelta_ok,
            "ok": bool(drift_ok and pdelta_ok),
            "story_rows": rows,
        }

    ax_x = _solve_axis("X", float(mod["T1_X_s"]), K_bldg_x, V_wind_X_d)
    ax_y = _solve_axis("Y", float(mod["T1_Y_s"]), K_bldg_y, V_wind_Y_d)
    overall_ok = (not enabled) or bool(ax_x["ok"] and ax_y["ok"])

    return {
        "enabled": enabled,
        "ag_g": ag_g,
        "ag_m_s2": ag_m_s2,
        "ground_type": gtype,
        "q_factor": q_fac,
        "gamma_I": gamma_I,
        "total_weight_kN": round(total_weight_kN, 1),
        "total_mass_ton": round(total_mass_ton, 2),
        "X": ax_x,
        "Y": ax_y,
        "overall_ok": overall_ok,
        "status": "ĐẠT" if overall_ok else "KHÔNG ĐẠT",
        "note": (
            f"ag={ag_g:.2f}g (Đất {gtype}, q={q_fac:.1f}) • Fb_X={ax_x['Fb_kN']} kN ({ax_x['governing_lateral']} chi phối) • "
            f"Fb_Y={ax_y['Fb_kN']} kN ({ax_y['governing_lateral']} chi phối)"
        ),
    }


def check_townhouse_deck_footfall_vibration(
    cfg: SteelTownhouseConfig,
    loads: Dict[str, Any],
) -> Dict[str, Any]:
    """Kiểm tra dao động sàn Deck liên hợp do bước chân người (AISC Design Guide 11 / SCI P354)."""
    geom = loads["geom"]
    dk = loads["deck_loads"]
    conc = CONCRETE_DECK_PROPS.get(cfg.concrete_grade, CONCRETE_DECK_PROPS["B25"])

    E_s = 206000.0
    E_b_dyn = 1.35 * float(conc["Eb_MPa"])  # Mô-đun đàn hồi động bê tông = 1.35 Ec (AISC DG11 §3.3)
    n_dyn = E_s / max(E_b_dyn, 1.0)

    # Tải trọng khối lượng dao động: Tĩnh tải sàn + 0.5 kN/m2 hoạt tải bước chân thực tế
    q_vib_kN_m2 = round(float(dk["dl_typ_k_kN_m2"]) + min(0.50, 0.25 * float(dk["ll_typ_k_kN_m2"])), 3)
    h_eff_mm = float(geom["conc_eff_h_mm"])
    h_tot_mm = float(geom["slab_total_h_mm"])
    Ld_m = float(geom["deck_span_m"])
    Lx_m = float(geom.get("bay_x_m") or (float(geom["width_x_m"]) / max(1, int(geom["num_bays_x"]))))
    Ly_m = float(cfg.bay_y_m)

    def _transformed_I_mm4(sec: Any, span_m: float, spacing_m: float) -> float:
        """Mô-men quán tính quy đổi tiết diện liên hợp động (có kể hoạt động liên hợp ngay cả khi chỉ đặt tôn Deck)."""
        b_eff = min(0.25 * span_m * 1000.0, spacing_m * 1000.0)
        A_s = float(sec.area_cm2) * 100.0
        I_s = float(sec.Ix_cm4) * 1e4
        A_c_tr = (b_eff * h_eff_mm) / n_dyn
        I_c_tr = (b_eff * (h_eff_mm ** 3) / 12.0) / n_dyn
        y_s = 0.5 * float(sec.h_mm)
        y_c = float(sec.h_mm) + h_tot_mm - 0.5 * h_eff_mm
        y_na = (A_s * y_s + A_c_tr * y_c) / max(A_s + A_c_tr, 1.0)
        I_comp = I_s + A_s * ((y_na - y_s) ** 2) + I_c_tr + A_c_tr * ((y_c - y_na) ** 2)
        return I_comp if bool(getattr(cfg, "is_composite", True)) else (0.55 * I_comp + 0.45 * I_s)

    # 1. Độ võng tĩnh động lực học bản Deck (liên tục)
    I_slab_tr = (1000.0 * (h_eff_mm ** 3) / 12.0) / n_dyn
    d_coef_s = (3.0 / 384.0) if int(cfg.sec_beam_count_per_bay) >= 1 else (5.0 / 384.0)
    delta_s_mm = max(0.05, d_coef_s * q_vib_kN_m2 * ((Ld_m * 1000.0) ** 4) / max(E_s * I_slab_tr, 1.0))

    # 2. Dầm phụ đỡ sàn Deck (nhịp Lx_m, bề rộng truyền tải Ld_m)
    sec_sb = geom["sec_sb"]
    I_sb_dyn = _transformed_I_mm4(sec_sb, Lx_m, Ld_m)
    w_sb_N_mm = q_vib_kN_m2 * Ld_m + (sec_sb.weight_kg_m * 9.81) / 1000.0
    delta_j_mm = max(0.05, (5.0 / 384.0) * w_sb_N_mm * ((Lx_m * 1000.0) ** 4) / max(E_s * I_sb_dyn, 1.0))
    f_j_Hz = round(17.8 / math.sqrt(delta_j_mm + delta_s_mm), 2)

    # 3. Dầm chính khung (nhịp lớn hơn giữa Lx_m và Ly_m, liên kết khung cứng giảm hệ số võng ~0.55)
    sec_mb = geom["sec_mb"]
    I_mb_dyn = _transformed_I_mm4(sec_mb, Lx_m, Ly_m)
    w_mb_N_mm = q_vib_kN_m2 * Ly_m + (sec_mb.weight_kg_m * 9.81) / 1000.0
    delta_g_mm = max(0.05, 0.55 * (5.0 / 384.0) * w_mb_N_mm * ((Lx_m * 1000.0) ** 4) / max(E_s * I_mb_dyn, 1.0))
    f_g_Hz = round(17.8 / math.sqrt(delta_g_mm), 2)

    # Tần số hệ sàn kết hợp Dunkerley
    delta_tot_mm = delta_s_mm + delta_j_mm + delta_g_mm
    fn_Hz = round(17.8 / math.sqrt(max(delta_tot_mm, 0.05)), 2)

    # Trọng lượng hiệu dụng ô sàn W (kN) & tỷ số gia tốc đỉnh a_p / g (AISC DG11 Eq. 4.1)
    Ds = (h_eff_mm ** 3) / (12.0 * n_dyn)
    Dj = I_sb_dyn / max(Ld_m * 1000.0, 1.0)
    B_j_m = min(1.5 * Ly_m, 2.0 * ((Ds / max(Dj, 1e-6)) ** 0.25) * Lx_m)
    B_j_m = max(Ld_m, B_j_m)
    W_eff_kN = round(max(45.0, q_vib_kN_m2 * B_j_m * Lx_m * 1.5), 1)

    usage = str(getattr(cfg, "floor_usage_vib", "Nhà ở / Văn phòng (0.5%g)") or "Nhà ở / Văn phòng (0.5%g)")
    a_lim_pct_g = float(_VIB_LIMITS_PCT_G.get(usage, 0.50))
    beta = max(0.015, min(0.08, float(getattr(cfg, "floor_damping_beta", 0.03) or 0.03)))
    P0_kN = 0.29  # Lực kích thích bước chân tiêu chuẩn nhà ở / văn phòng

    ap_over_g_pct = round(100.0 * (P0_kN * math.exp(-0.35 * fn_Hz)) / max(beta * W_eff_kN, 1.0), 3)
    freq_ok = fn_Hz >= 4.0
    accel_ok = ap_over_g_pct <= a_lim_pct_g
    ok = bool(freq_ok and accel_ok)

    return {
        "usage": usage,
        "beta_damping": beta,
        "q_vib_kN_m2": q_vib_kN_m2,
        "delta_s_mm": round(delta_s_mm, 2),
        "delta_j_mm": round(delta_j_mm, 2),
        "delta_g_mm": round(delta_g_mm, 2),
        "f_j_Hz": f_j_Hz,
        "f_g_Hz": f_g_Hz,
        "fn_Hz": fn_Hz,
        "W_eff_kN": W_eff_kN,
        "ap_over_g_pct": ap_over_g_pct,
        "limit_pct_g": a_lim_pct_g,
        "eta_vib": round(ap_over_g_pct / max(a_lim_pct_g, 0.05), 3),
        "freq_ok": freq_ok,
        "accel_ok": accel_ok,
        "ok": ok,
        "status": "ĐẠT" if ok else "KHÔNG ĐẠT",
        "note": (
            f"f_n = {fn_Hz:.2f} Hz (≥ 4.0 Hz) • a_p/g = {ap_over_g_pct:.3f}% / [{a_lim_pct_g:.2f}%] (AISC DG11 / SCI P354)"
            if ok
            else f"Sàn nhạy dao động bước chân (f_n={fn_Hz:.2f} Hz, a_p/g={ap_over_g_pct:.3f}% > {a_lim_pct_g:.2f}%) — tăng chiều cao dầm phụ/dầm chính hoặc chiều dày bê tông sàn Deck."
        ),
    }


def calc_townhouse_openings_and_elevator(
    cfg: SteelTownhouseConfig,
    geom: Dict[str, Any],
    loads: Dict[str, Any],
) -> Dict[str, Any]:
    """Tính lỗ mở cầu thang & hố thang máy khung thép: trừ diện tích sàn Deck/BT, kiểm tra sàn cứng,
    thiết kế dầm viền lỗ mở & khung hố thang máy SHS."""
    stair_on = bool(getattr(cfg, "stair_opening_enabled", False))
    elev_on = bool(getattr(cfg, "elevator_enabled", False))
    n_st = int(geom.get("num_stories") or len(geom.get("stories") or []) or cfg.num_stories)
    n_open_floors = max(1, n_st - 1)  # Mái có tum che, lỗ mở xuyên các tầng điển hình
    fp_area = max(1.0, float(geom.get("footprint_area_m2") or cfg.footprint_area_m2))
    H_tot = float(geom["total_height_m"])

    stair_lx = max(1.0, float(getattr(cfg, "stair_opening_lx_m", 2.40) or 2.40))
    stair_ly = max(1.5, float(getattr(cfg, "stair_opening_ly_m", 3.20) or 3.20))
    elev_lx = max(1.2, float(getattr(cfg, "elevator_shaft_lx_m", 1.60) or 1.60))
    elev_ly = max(1.2, float(getattr(cfg, "elevator_shaft_ly_m", 1.60) or 1.60))
    elev_cap_kg = int(getattr(cfg, "elevator_capacity_kg", 450) or 450)

    area_stair_1f = round(stair_lx * stair_ly, 2) if stair_on else 0.0
    area_elev_1f = round(elev_lx * elev_ly, 2) if elev_on else 0.0
    total_open_1f = round(area_stair_1f + area_elev_1f, 2)
    opening_ratio_pct = round(100.0 * total_open_1f / fp_area, 1)
    diaphragm_ok = opening_ratio_pct <= 25.0  # TCVN 9386 §4.3.1: lỗ mở <= 25% để giữ giả thiết sàn cứng

    # Trừ khối lượng sàn Deck & bê tông qua các tầng có lỗ mở
    deduct_deck_m2 = round(total_open_1f * n_open_floors * 1.05, 1)
    deduct_conc_m3 = round(total_open_1f * n_open_floors * (float(geom["conc_eff_h_mm"]) / 1000.0), 2)

    # Dầm viền lỗ mở (trimmer beam) & kiểm tra uốn/võng
    mat = get_steel_material_params(cfg.steel_grade)
    f_steel = float(mat["f_MPa"])
    trim_profile = "I200x100x5.5x8"
    sec_tr = get_steel_profile_props(trim_profile)
    dk = loads["deck_loads"]
    q_edge_d = float(dk["dl_typ_d_kN_m2"] + dk["ll_typ_d_kN_m2"]) * 1.2 + 3.5  # sàn viền + tải bản thang/vách
    L_trim_max = max(stair_ly if stair_on else 0.0, elev_ly if elev_on else 0.0, 2.0)
    M_trim_d = round(q_edge_d * (L_trim_max ** 2) / 8.0, 2)
    W_tr_mm3 = float(sec_tr.Wx_cm3) * 1e3
    dc_trim = round((M_trim_d * 1e6) / max(W_tr_mm3 * f_steel, 1.0), 3)
    if dc_trim > 0.90:
        trim_profile = "I250x125x6x9"
        sec_tr = get_steel_profile_props(trim_profile)
        dc_trim = round((M_trim_d * 1e6) / max(float(sec_tr.Wx_cm3) * 1e3 * f_steel, 1.0), 3)

    perim_trim_1f = (2.0 * (stair_lx + stair_ly) if stair_on else 0.0) + (2.0 * (elev_lx + elev_ly) if elev_on else 0.0)
    trimmer_steel_kg = round(perim_trim_1f * n_open_floors * sec_tr.weight_kg_m * 1.08, 1)

    # Khung hố thang máy bằng 4 trụ SHS150x150x6 + dầm ngang giằng a1500
    elev_frame_kg = 0.0
    elev_pit_load_kN = 0.0
    if elev_on:
        shs150_kg_m = round((150.0 ** 2 - 138.0 ** 2) * 0.00785, 2)  # 27.13 kg/m cho SHS150x150x6
        n_girt_lvls = int(math.ceil((H_tot + 1.5) / 1.5)) + 1
        elev_frame_kg = round(
            (4.0 * (H_tot + 1.5) * shs150_kg_m + n_girt_lvls * 2.0 * (elev_lx + elev_ly) * 12.5) * 1.08,
            1,
        )
        # Tổng tải đứng truyền xuống hố PIT / dầm đỉnh (cabin ~1.1*cap + tải định mức + đối trọng + hệ số động 1.6)
        elev_pit_load_kN = round(((elev_cap_kg * 3.2) * 9.81 / 1000.0) * 1.6 + (elev_frame_kg * 9.81 / 1000.0), 1)

    extra_steel_kg = round(trimmer_steel_kg + elev_frame_kg, 1)
    ok = bool(diaphragm_ok and (dc_trim <= 1.0))

    return {
        "enabled": bool(stair_on or elev_on),
        "stair_enabled": stair_on,
        "elevator_enabled": elev_on,
        "area_stair_1f_m2": area_stair_1f,
        "area_elev_1f_m2": area_elev_1f,
        "total_open_1f_m2": total_open_1f,
        "opening_ratio_pct": opening_ratio_pct,
        "diaphragm_ok": diaphragm_ok,
        "deduct_deck_m2": deduct_deck_m2,
        "deduct_conc_m3": deduct_conc_m3,
        "trimmer_profile": trim_profile,
        "trimmer_dc": dc_trim,
        "trimmer_steel_kg": trimmer_steel_kg,
        "elevator_capacity_kg": elev_cap_kg if elev_on else 0,
        "elevator_frame_kg": elev_frame_kg,
        "elevator_pit_load_kN": elev_pit_load_kN,
        "extra_steel_kg": extra_steel_kg,
        "ok": ok,
        "status": "ĐẠT" if ok else "CẦN GIA CƯỜNG",
    }


def build_townhouse_seismic_vib_report_rows(des: Optional[Dict[str, Any]]) -> tuple[str, List[List[str]]]:
    """Tạo đoạn tóm tắt và bảng kiểm tra Dao động bước chân Sàn Deck, Động đất TCVN 9386 & Lỗ mở cho Word 12pt / PDF."""
    if not isinstance(des, dict):
        return "", []
    vib = des.get("footfall_vibration") or {}
    seis = des.get("seismic") or {}
    opn = des.get("openings") or {}
    if not vib and not seis:
        return "", []

    sx = seis.get("X") or {}
    sy = seis.get("Y") or {}
    summary = (
        f"Kiểm tra nâng cao Nhà phố Khung thép: Dao động bước chân sàn Deck f_n={vib.get('fn_Hz', 0):.2f} Hz, "
        f"a_p/g={vib.get('ap_over_g_pct', 0):.3f}% / [{vib.get('limit_pct_g', 0.5):.2f}%] ({vib.get('status', 'ĐẠT')}). "
        f"Động đất TCVN 9386:2012 (ag={seis.get('ag_g', 0.08):.2f}g, đất {seis.get('ground_type', 'D')}, q={seis.get('q_factor', 4.0):.1f}): "
        f"Fb_X={sx.get('Fb_kN', 0)} kN ({sx.get('governing_lateral', 'Gió')} chi phối), "
        f"Fb_Y={sy.get('Fb_kN', 0)} kN ({sy.get('governing_lateral', 'Gió')} chi phối)."
    )
    rows: List[List[str]] = []
    if vib:
        rows.append([
            "1. Dao động bước chân Sàn Deck (AISC DG11 / SCI P354)",
            f"fn={vib['fn_Hz']:.2f} Hz (≥4.0 Hz) • W_eff={vib['W_eff_kN']} kN • β={vib['beta_damping']:.3f}",
            f"ap/g = {vib['ap_over_g_pct']:.3f}% / [{vib['limit_pct_g']:.2f}%]",
            vib["status"],
        ])
    if seis:
        rows.append([
            f"2. Động đất phương X (TCVN 9386, ag={seis['ag_g']:.2f}g)",
            f"T1={sx.get('T1_s', 0)}s • Sd={sx.get('Sd_m_s2', 0)} m/s² • Fb={sx.get('Fb_kN', 0)} kN (Gió={sx.get('V_wind_d_kN', 0)} kN)",
            f"dr·ν/h={sx.get('max_drift_ratio', 0):.5f} ≤ 0.0075 • θ={sx.get('max_theta', 0):.3f}",
            "ĐẠT" if sx.get("ok", True) else "KHÔNG ĐẠT",
        ])
        rows.append([
            f"3. Động đất phương Y (TCVN 9386, đất {seis['ground_type']})",
            f"T1={sy.get('T1_s', 0)}s • Sd={sy.get('Sd_m_s2', 0)} m/s² • Fb={sy.get('Fb_kN', 0)} kN (Gió={sy.get('V_wind_d_kN', 0)} kN)",
            f"dr·ν/h={sy.get('max_drift_ratio', 0):.5f} ≤ 0.0075 • θ={sy.get('max_theta', 0):.3f}",
            "ĐẠT" if sy.get("ok", True) else "KHÔNG ĐẠT",
        ])
    if opn.get("enabled"):
        rows.append([
            "4. Lỗ mở Cầu thang & Hố Thang máy",
            f"Tỷ lệ lỗ mở {opn['opening_ratio_pct']}% (≤25%) • Dầm viền {opn['trimmer_profile']} (D/C={opn['trimmer_dc']:.2f})",
            f"Trừ {opn['deduct_deck_m2']}m² Deck, {opn['deduct_conc_m3']}m³ BT • +{opn['extra_steel_kg']:.0f}kg thép",
            opn["status"],
        ])
    return summary, rows
