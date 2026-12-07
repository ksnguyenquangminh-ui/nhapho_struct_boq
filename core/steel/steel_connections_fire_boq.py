"""Kiểm tra Liên kết nâng cao (Component Method: Prying Action, Panel Zone Shear, Bolt Bearing, Concrete Breakout)
và Bóc tách Diện tích Sơn chống gỉ / Sơn chống cháy PCCC (hệ số tiết diện Ap/V theo QCVN 06:2022/BXD & EN 1993-1-2)."""

from __future__ import annotations

import math
from typing import Any, Dict, List

from core.steel.zamil_geometry import ISectionProps, calc_i_section_props
from models.steel_townhouse_model import SteelTownhouseConfig
from models.steel_zamil_model import SteelZamilConfig


# ==============================================================================
# A. COMPONENT METHOD — KIỂM TRA LIÊN KẾT NÂNG CAO
# ==============================================================================
def check_endplate_prying_and_bearing(
    T_bolt_kN: float,
    V_bolt_kN: float,
    d_bolt_mm: int,
    t_plate_mm: int,
    f_plate_MPa: float,
    ftb_MPa: float,
    Abn_mm2: float,
    B_plate_mm: int,
    m_mm: float = 42.0,
    e_mm: float = 40.0,
) -> Dict[str, Any]:
    """Kiểm tra T-stub mặt bích 3 chế độ (Prying Action EN 1993-1-8 Bảng 6.2) & Ép mặt lỗ bu-lông (TCVN 5575:2024)."""
    tp = max(8.0, float(t_plate_mm))
    m = max(25.0, float(m_mm))
    e = max(25.0, float(e_mm))
    n = min(e, 1.25 * m)

    # Chiều dài hữu hiệu T-stub 1 hàng bu-lông (2 bu-lông / hàng)
    l_eff = min(float(B_plate_mm), 2.0 * math.pi * m, 4.0 * m + 1.25 * e)
    l_eff = max(110.0, l_eff)

    # Mô-men dẻo bản mặt bích M_pl,Rd (N·mm) và sức kháng kéo 1 cặp bu-lông (kN)
    M_pl_Rd_kNm = (0.25 * l_eff * (tp ** 2) * f_plate_MPa) / 1e6
    Ft_row_Rd_kN = (2.0 * Abn_mm2 * ftb_MPa * 0.90) / 1e3

    # 3 chế độ phá hoại T-stub (EN 1993-1-8 §6.2.4):
    F_mode1_kN = (4.0 * M_pl_Rd_kNm) / (m / 1000.0)
    F_mode2_kN = (2.0 * M_pl_Rd_kNm + (n / 1000.0) * Ft_row_Rd_kN) / ((m + n) / 1000.0)
    F_mode3_kN = Ft_row_Rd_kN

    modes = [
        ("Mode 1 — Chảy dẻo hoàn toàn mặt bích", F_mode1_kN),
        ("Mode 2 — Lực đòn bẩy Prying + Kéo bu-lông", F_mode2_kN),
        ("Mode 3 — Kéo bu-lông thuần túy", F_mode3_kN),
    ]
    gov_mode, F_T_Rd_kN = min(modes, key=lambda kv: kv[1])

    T_row_Ed_kN = max(0.0, 2.0 * float(T_bolt_kN))
    eta_tstub = T_row_Ed_kN / max(F_T_Rd_kN, 1.0)
    # Ước lượng lực đòn bẩy Q_prying khi Mode 1 hoặc Mode 2 chi phối
    prying_amp = F_mode3_kN / max(F_T_Rd_kN, 1.0)
    Q_prying_kN = max(0.0, 0.5 * T_row_Ed_kN * (prying_amp - 1.0)) if F_T_Rd_kN < F_mode3_kN else 0.0

    # Ép mặt thành lỗ bu-lông (TCVN 5575:2024 Mục 11.1: N_bp = d * t_p * f_bp * γ_b, f_bp ≈ 1.65 * f)
    f_bp_MPa = 1.65 * f_plate_MPa
    N_bp_kN = (float(d_bolt_mm) * tp * f_bp_MPa * 0.90) / 1e3
    eta_bearing = abs(float(V_bolt_kN)) / max(N_bp_kN, 1.0)

    return {
        "l_eff_mm": round(l_eff, 1),
        "F_mode1_kN": round(F_mode1_kN, 1),
        "F_mode2_kN": round(F_mode2_kN, 1),
        "F_mode3_kN": round(F_mode3_kN, 1),
        "F_T_Rd_kN": round(F_T_Rd_kN, 1),
        "T_row_Ed_kN": round(T_row_Ed_kN, 1),
        "Q_prying_kN": round(Q_prying_kN, 1),
        "prying_mode": gov_mode,
        "eta_tstub": round(eta_tstub, 3),
        "N_bp_kN": round(N_bp_kN, 1),
        "eta_bearing": round(eta_bearing, 3),
        "ok": bool(eta_tstub <= 1.0 and eta_bearing <= 1.0),
    }


def check_panel_zone_shear(
    M_beam_kNm: float,
    h_beam_mm: float,
    tf_beam_mm: float,
    V_col_kN: float,
    h_col_mm: float,
    tw_col_mm: float,
    bf_col_mm: float,
    tf_col_mm: float,
    fv_col_MPa: float,
    f_col_MPa: float,
) -> Dict[str, Any]:
    """Kiểm tra cắt vùng bụng cột nút khung cứng (Panel Zone Shear — EN 1993-1-8 §6.2.6.1 / TCVN 5575:2024)."""
    z_m = max(0.15, (float(h_beam_mm) - float(tf_beam_mm)) / 1000.0)
    V_from_M = abs(float(M_beam_kNm)) / z_m
    # Trừ lực cắt cột ngược chiều (bảo thủ giữ ít nhất 75% V_from_M)
    V_wp_Ed_kN = max(0.75 * V_from_M, V_from_M - 0.5 * abs(float(V_col_kN)))

    # Diện tích chịu cắt vùng bụng cột Avc (mm2)
    Avc_mm2 = max(100.0, (float(h_col_mm) - 2.0 * float(tf_col_mm)) * float(tw_col_mm))
    V_wp_Rd_kN = (0.90 * Avc_mm2 * float(fv_col_MPa)) / 1e3
    eta_pz = V_wp_Ed_kN / max(V_wp_Rd_kN, 1.0)

    # Nếu vượt 1.0 -> tính bề dày bản ốp tăng cường bụng cột (doubler plate t_dp)
    if eta_pz > 1.0:
        t_dp_req = float(tw_col_mm) * (eta_pz - 1.0)
        t_dp_mm = max(6, int(math.ceil(t_dp_req / 2.0) * 2))
        Avc_reinf = Avc_mm2 + (float(h_col_mm) - 2.0 * float(tf_col_mm)) * float(t_dp_mm)
        eta_after = V_wp_Ed_kN / max((0.90 * Avc_reinf * float(fv_col_MPa)) / 1e3, 1.0)
        note = f"Cần hàn bản ốp bụng cột t_dp={t_dp_mm} mm (D/C sau gia cường={eta_after:.2f})"
    else:
        t_dp_mm = 0
        eta_after = eta_pz
        note = "Bụng cột tự đủ chịu cắt vùng nút (kèm sườn ngang cánh)"

    return {
        "V_wp_Ed_kN": round(V_wp_Ed_kN, 1),
        "V_wp_Rd_kN": round(V_wp_Rd_kN, 1),
        "eta_panel_zone": round(eta_pz, 3),
        "doubler_plate_t_mm": t_dp_mm,
        "eta_after_doubler": round(eta_after, 3),
        "note": note,
        "ok": bool(eta_pz <= 1.0),
    }


def check_anchor_concrete_breakout(
    T_group_kN: float,
    n_tens_bolts: int,
    anchor_len_mm: int,
    L_bp_mm: int,
    B_bp_mm: int,
    fck_MPa: float = 20.0,
) -> Dict[str, Any]:
    """Kiểm tra phá hoại hình nón bê tông cổ móng (Concrete Cone Breakout — EN 1992-4 §7.2.1.4)."""
    hef = max(250.0, float(anchor_len_mm) - 100.0)
    # Kháng kéo phá hoại hình nón 1 bu-lông đơn trong bê tông có vết nứt (k_cr = 7.7, γ_Mc = 1.5)
    N_Rk_c0_kN = (7.7 * math.sqrt(max(fck_MPa, 12.0)) * (hef ** 1.5)) / 1e3
    N_Rd_c0_kN = N_Rk_c0_kN / 1.5

    # Diện tích hình chiếu nón cơ sở A_c,N^0 = (3·hef)^2 và diện tích thực tế cổ móng (mở rộng mỗi phía 120mm)
    s_cr = 3.0 * hef
    c_cr = 1.5 * hef
    footing_flare = 2.0 * max(0.0, hef - 300.0)
    ped_L = float(L_bp_mm) + 240.0 + footing_flare
    ped_B = float(B_bp_mm) + 240.0 + footing_flare
    s_bolts = max(120.0, float(B_bp_mm) - 120.0)
    c_edge = max(150.0, 0.5 * (ped_B - s_bolts))

    # Hình chiếu nón bị giới hạn bởi biên cổ móng
    w_proj = min(ped_B, s_bolts + 2.0 * min(c_edge, c_cr))
    l_proj = min(ped_L, 2.0 * min(0.5 * ped_L, c_cr))
    A_cN = w_proj * l_proj
    A_cN0 = s_cr * s_cr
    psi_s = min(1.0, 0.7 + 0.3 * (c_edge / c_cr))
    N_Rd_c_kN = N_Rd_c0_kN * min(float(max(1, n_tens_bolts)), A_cN / max(A_cN0, 1.0)) * psi_s

    T_ed = max(0.0, float(T_group_kN))
    eta_cb = T_ed / max(N_Rd_c_kN, 1.0)
    return {
        "hef_mm": round(hef, 0),
        "N_Rd_c_kN": round(N_Rd_c_kN, 1),
        "T_group_Ed_kN": round(T_ed, 1),
        "eta_breakout": round(eta_cb, 3),
        "ok": bool(eta_cb <= 1.0),
    }


# ==============================================================================
# B. BÓC TÁCH DIỆN TÍCH SƠN CHỐNG GỈ & SƠN CHỐNG CHÁY PCCC (HỆ SỐ Ap/V)
# ==============================================================================
def _recommend_intumescent_dft_mm(ap_v: float) -> tuple[float, float]:
    """Tra chiều dày màng sơn chống cháy khô tham khảo (DFT, mm) cho bậc chịu lửa R60 & R90 theo Ap/V (m⁻¹)."""
    if ap_v <= 100.0:
        return 0.50, 0.90
    if ap_v <= 150.0:
        return 0.75, 1.30
    if ap_v <= 200.0:
        return 1.05, 1.75
    if ap_v <= 260.0:
        return 1.40, 2.25
    return 1.75, 2.80


def calc_section_fire_surface_params(sec: ISectionProps, exposed_sides: int = 4, is_box: bool = False) -> Dict[str, float]:
    """Tính chu vi lộ lửa Hp (m), hệ số tiết diện Ap/V (m⁻¹) & chiều dày sơn chống cháy tham khảo (R60/R90)."""
    if is_box:
        hp_mm = 4.0 * sec.h_mm if exposed_sides >= 4 else 3.0 * sec.h_mm
    else:
        # Tiết diện chữ I/H: 4 mặt = 2h + 4bf - 2tw; 3 mặt (dầm đỡ sàn Deck) = 2h + 3bf - 2tw
        hp_mm = (2.0 * sec.h_mm + 4.0 * sec.bf_mm - 2.0 * sec.tw_mm) if exposed_sides >= 4 else (2.0 * sec.h_mm + 3.0 * sec.bf_mm - 2.0 * sec.tw_mm)
    hp_m = hp_mm / 1000.0
    area_m2 = max(sec.area_cm2 * 1e-4, 1e-6)
    ap_v = hp_m / area_m2
    dft_60, dft_90 = _recommend_intumescent_dft_mm(ap_v)
    return {
        "Hp_m": round(hp_m, 3),
        "Ap_V": round(ap_v, 1),
        "dft_r60_mm": dft_60,
        "dft_r90_mm": dft_90,
    }


def calc_zamil_surface_and_fire_boq(
    cfg: SteelZamilConfig,
    geom: Dict[str, Any],
    plates_and_stiff_kg: float = 0.0,
) -> Dict[str, Any]:
    """Tính chính xác diện tích sơn chống gỉ & sơn chống cháy PCCC (m² + Ap/V) toàn bộ Khung Zamil."""
    n_frames = int(geom["num_frames"])
    n_sp = int(geom["num_spans"])
    He = float(geom["eave_height_m"])
    half_slope = float(geom["half_rafter_slope_m"])
    hx_slope = float(geom["haunch_x_m"]) / max(math.cos(math.radians(geom["roof_angle_deg"])), 0.7)
    mid_slope = max(0.5, half_slope - hx_slope)

    sec_c1 = calc_i_section_props("C1_tb", 0.5 * (cfg.col_h_bot_mm + cfg.col_h_top_mm), cfg.col_bf_mm, cfg.col_tw_mm, cfg.col_tf_mm)
    sec_r1 = calc_i_section_props("R1_tb", 0.5 * (cfg.rafter_h_eave_mm + cfg.rafter_h_mid_mm), cfg.rafter_bf_mm, cfg.rafter_tw_mm, cfg.rafter_tf_mm)
    sec_r2 = calc_i_section_props("R2_tb", 0.5 * (cfg.rafter_h_mid_mm + cfg.rafter_h_ridge_mm), cfg.rafter_bf_mm, cfg.rafter_tw_mm, cfg.rafter_tf_mm)

    rows: List[Dict[str, Any]] = []
    for name, sec, total_len_m in [
        ("Cột biên vát C1", sec_c1, n_frames * 2.0 * He),
        ("Kèo nách vát R1", sec_r1, n_frames * n_sp * 2.0 * hx_slope),
        ("Kèo giữa–đỉnh R2", sec_r2, n_frames * n_sp * 2.0 * mid_slope),
    ]:
        fp = calc_section_fire_surface_params(sec, exposed_sides=4, is_box=False)
        area_m2 = round(fp["Hp_m"] * total_len_m, 1)
        rows.append(
            {
                "Cấu kiện": name,
                "Lộ lửa": "4 mặt",
                "Chu vi Hp (m)": fp["Hp_m"],
                "Tổng dài (m)": round(total_len_m, 1),
                "Diện tích sơn (m²)": area_m2,
                "Hệ số Ap/V (m⁻¹)": fp["Ap_V"],
                "DFT R60 / R90 (mm)": f"{fp['dft_r60_mm']:.2f} / {fp['dft_r90_mm']:.2f}",
            }
        )

    if n_sp == 2:
        sec_c2 = calc_i_section_props("C2", cfg.mid_col_h_mm, cfg.mid_col_bf_mm, cfg.mid_col_tw_mm, cfg.mid_col_tf_mm)
        fp_c2 = calc_section_fire_surface_params(sec_c2, exposed_sides=4, is_box=False)
        len_c2 = n_frames * He
        rows.append(
            {
                "Cấu kiện": "Cột giữa C2",
                "Lộ lửa": "4 mặt",
                "Chu vi Hp (m)": fp_c2["Hp_m"],
                "Tổng dài (m)": round(len_c2, 1),
                "Diện tích sơn (m²)": round(fp_c2["Hp_m"] * len_c2, 1),
                "Hệ số Ap/V (m⁻¹)": fp_c2["Ap_V"],
                "DFT R60 / R90 (mm)": f"{fp_c2['dft_r60_mm']:.2f} / {fp_c2['dft_r90_mm']:.2f}",
            }
        )

    # Bản đế, mặt bích & sườn tăng cứng (2 mặt thép tấm dày TB 12mm => ~21.2 m²/tấn)
    plates_area_m2 = round((plates_and_stiff_kg / 1000.0) * 21.2, 1)
    if plates_area_m2 > 0:
        rows.append(
            {
                "Cấu kiện": "Bản đế, mặt bích & sườn tăng cứng",
                "Lộ lửa": "2 mặt tấm",
                "Chu vi Hp (m)": 0.0,
                "Tổng dài (m)": 0.0,
                "Diện tích sơn (m²)": plates_area_m2,
                "Hệ số Ap/V (m⁻¹)": 167.0,
                "DFT R60 / R90 (mm)": "1.05 / 1.75",
            }
        )

    total_m2 = round(sum(float(r["Diện tích sơn (m²)"]) for r in rows), 1)
    max_apv = max((float(r["Hệ số Ap/V (m⁻¹)"]) for r in rows), default=150.0)
    avg_apv = round(sum(float(r["Hệ số Ap/V (m⁻¹)"]) * float(r["Diện tích sơn (m²)"]) for r in rows) / max(total_m2, 1.0), 1)
    dft_60, dft_90 = _recommend_intumescent_dft_mm(max_apv)
    main_steel_kg = float(geom.get("total_main_steel_kg", float(geom.get("frame_main_steel_kg", 0.0)) * n_frames))
    main_ton = max(0.1, (main_steel_kg + plates_and_stiff_kg) / 1000.0)

    return {
        "total_rust_paint_m2": total_m2,
        "total_fire_paint_m2": total_m2,
        "max_Ap_V": round(max_apv, 1),
        "avg_Ap_V": avg_apv,
        "dft_r60_mm": dft_60,
        "dft_r90_mm": dft_90,
        "m2_per_ton": round(total_m2 / main_ton, 1),
        "member_rows": rows,
    }


def calc_townhouse_surface_and_fire_boq(
    cfg: SteelTownhouseConfig,
    geom: Dict[str, Any],
    plates_stiff_kg: float = 0.0,
    frame_steel_kg: float = 1000.0,
) -> Dict[str, Any]:
    """Tính diện tích sơn chống gỉ & sơn chống cháy PCCC (m² + Ap/V) Nhà phố Khung thép (Cột 4 mặt, Dầm đỡ Deck 3 mặt)."""
    n_st = int(geom["num_stories"])
    n_bx = int(geom["num_bays_x"])
    n_by = int(geom["num_bays_y"])
    W_x = float(geom["width_x_m"])
    L_y = float(geom["total_length_y_m"])
    bal_m = float(geom["balcony_front_m"])
    H_tot = float(geom["total_height_m"])
    sb_cnt = int(geom["sec_beam_count_per_bay"])
    n_cols = int(geom["n_cols_plan"])
    is_box_col = str(cfg.col_profile).startswith("SHS")

    items = [
        (f"Cột thép chính ({cfg.col_profile})", geom["sec_col"], 4, is_box_col, n_cols * H_tot),
        (f"Dầm chính khung X ({cfg.main_beam_profile})", geom["sec_mb"], 3, False, n_st * (n_by + 1) * W_x),
        (f"Dầm dọc biên Y ({cfg.tie_beam_profile})", geom["sec_tb"], 3, False, n_st * (n_bx + 1) * (L_y + (bal_m if n_st >= 2 else 0.0))),
        (f"Dầm phụ Sàn Deck ({cfg.sec_beam_profile})", geom["sec_sb"], 3, False, n_st * (n_by * sb_cnt) * W_x),
    ]

    rows: List[Dict[str, Any]] = []
    rust_tot = 0.0
    fire_tot = 0.0
    for name, sec, sides, is_box, tot_len in items:
        fp_fire = calc_section_fire_surface_params(sec, exposed_sides=sides, is_box=is_box)
        fp_rust = calc_section_fire_surface_params(sec, exposed_sides=4, is_box=is_box)
        a_rust = round(fp_rust["Hp_m"] * tot_len, 1)
        a_fire = round(fp_fire["Hp_m"] * tot_len, 1)
        rust_tot += a_rust
        fire_tot += a_fire
        rows.append(
            {
                "Cấu kiện": name,
                "Lộ lửa": f"{sides} mặt" + (" (đỡ Deck)" if sides == 3 else ""),
                "Chu vi lộ lửa Hp (m)": fp_fire["Hp_m"],
                "Tổng dài (m)": round(tot_len, 1),
                "Sơn chống gỉ (m²)": a_rust,
                "Sơn chống cháy (m²)": a_fire,
                "Hệ số Ap/V (m⁻¹)": fp_fire["Ap_V"],
                "DFT R60 / R90 (mm)": f"{fp_fire['dft_r60_mm']:.2f} / {fp_fire['dft_r90_mm']:.2f}",
            }
        )

    plates_m2 = round((plates_stiff_kg / 1000.0) * 21.2, 1)
    if plates_m2 > 0:
        rust_tot += plates_m2
        fire_tot += plates_m2
        rows.append(
            {
                "Cấu kiện": "Bản đế, mặt bích, ốp nối cột & gân tăng cứng",
                "Lộ lửa": "2 mặt tấm",
                "Chu vi lộ lửa Hp (m)": 0.0,
                "Tổng dài (m)": 0.0,
                "Sơn chống gỉ (m²)": plates_m2,
                "Sơn chống cháy (m²)": plates_m2,
                "Hệ số Ap/V (m⁻¹)": 167.0,
                "DFT R60 / R90 (mm)": "1.05 / 1.75",
            }
        )

    rust_tot = round(rust_tot, 1)
    fire_tot = round(fire_tot, 1)
    max_apv = max((float(r["Hệ số Ap/V (m⁻¹)"]) for r in rows), default=150.0)
    avg_apv = round(sum(float(r["Hệ số Ap/V (m⁻¹)"]) * float(r["Sơn chống cháy (m²)"]) for r in rows) / max(fire_tot, 1.0), 1)
    dft_60, dft_90 = _recommend_intumescent_dft_mm(max_apv)

    return {
        "total_rust_paint_m2": rust_tot,
        "total_fire_paint_m2": fire_tot,
        "max_Ap_V": round(max_apv, 1),
        "avg_Ap_V": avg_apv,
        "dft_r60_mm": dft_60,
        "dft_r90_mm": dft_90,
        "m2_per_ton": round(rust_tot / max(frame_steel_kg / 1000.0, 0.1), 1),
        "member_rows": rows,
    }
