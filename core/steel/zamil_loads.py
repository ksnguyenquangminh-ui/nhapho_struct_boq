"""Tính toán Tải trọng Nhà xưởng Khung Zamil theo TCVN 2737:2023 (DL, LL, Gió 2 mái dốc Cpe/Cpi & Cầu trục)."""

from __future__ import annotations

import math
from typing import Any, Dict, List, Tuple

from config.load_standards import (
    WIND_CONVERSION_20Y_TO_10Y,
    WIND_GAMMA_F,
    WIND_ZONES_W0_DAN_M2,
)
from core.loads.wind_load import calc_aerodynamic_coeffs, calc_k_ze
from core.steel.zamil_geometry import build_zamil_geometry_summary
from models.project_model import ProjectInfo, resolve_effective_building_grade
from models.steel_zamil_model import SteelZamilConfig


def _resolve_w0_kN_m2(wind_zone: str) -> Tuple[float, float]:
    """Trả về (W0_daN_m2, W0_kN_m2) an toàn từ bảng chuẩn TCVN 2737:2023."""
    raw = WIND_ZONES_W0_DAN_M2.get(str(wind_zone), 95.0)
    if isinstance(raw, dict):
        w0_dan = float(raw.get("w0", raw.get("W0", 95.0)) or 95.0)
    else:
        w0_dan = float(raw or 95.0)
    return round(w0_dan, 1), round(w0_dan / 100.0, 3)


def _interp_piecewise(x: float, pts: List[Tuple[float, float]]) -> float:
    if x <= pts[0][0]:
        return pts[0][1]
    if x >= pts[-1][0]:
        return pts[-1][1]
    for i in range(len(pts) - 1):
        x0, y0 = pts[i]
        x1, y1 = pts[i + 1]
        if x0 <= x <= x1:
            t = (x - x0) / max(x1 - x0, 1e-9)
            return y0 + t * (y1 - y0)
    return pts[-1][1]


def calc_pitched_roof_cpe_tcvn2737(alpha_deg: float) -> Dict[str, float]:
    """
    Nội suy hệ số khí động ngoài c_pe cho nhà xưởng 2 mái dốc theo góc dốc alpha (TCVN 2737:2023 Bảng F.5a):
    - H_suction (vùng H mái đón gió, trường hợp hút): âm khi alpha < 35°
    - H_pressure (vùng H mái đón gió, trường hợp đẩy): dương khi alpha > 5°
    - J_leeward (vùng J mái khuất gió): luôn hút âm
    Quy ước dấu: dương (+) là áp lực ĐẨY hướng vào mặt kết cấu; âm (-) là lực HÚT hướng ra ngoài.
    """
    a = max(0.0, min(60.0, float(alpha_deg)))
    c_h_suc = _interp_piecewise(a, [(5.0, -0.60), (15.0, -0.30), (30.0, -0.20), (45.0, 0.00), (60.0, 0.00)])
    c_h_prs = _interp_piecewise(a, [(5.0, 0.00), (15.0, 0.20), (30.0, 0.50), (45.0, 0.70), (60.0, 0.70)])
    c_j_lee = _interp_piecewise(a, [(5.0, -0.60), (15.0, -0.40), (30.0, -0.40), (45.0, -0.20), (60.0, -0.20)])
    return {
        "alpha_deg": round(a, 2),
        "c_pe_H_suction": round(c_h_suc, 3),
        "c_pe_H_pressure": round(c_h_prs, 3),
        "c_pe_J_leeward": round(c_j_lee, 3),
    }


def _calc_crane_loads(cfg: SteelZamilConfig) -> Dict[str, Any]:
    """Tính tải cầu trục truyền vào 1 vai cột khung điển hình theo đường ảnh hưởng dầm cầu trục đơn giản."""
    if not cfg.crane_enabled:
        return {"enabled": False}

    B = max(3.0, float(cfg.bay_spacing_m))
    wb = max(1.0, min(B - 0.1, float(cfg.crane_wheel_base_m)))
    p_max_k = max(5.0, float(cfg.crane_wheel_pmax_k_kN))
    p_min_k = max(2.0, float(cfg.crane_wheel_pmin_k_kN))
    ecc = max(0.20, float(cfg.crane_eccentricity_m))
    gamma_cr = 1.20  # TCVN 2737:2023 Mục 9.2

    # Đường ảnh hưởng gối tựa 2 nhịp dầm cầu trục đơn giản: 1 bánh đặt ngay tại vai cột (y=1.0), bánh 2 cách wb (y = 1 - wb/B)
    y2 = max(0.0, 1.0 - wb / B)
    d_max_k = round(p_max_k * (1.0 + y2), 2)
    d_min_k = round(p_min_k * (1.0 + y2), 2)
    d_max_d = round(d_max_k * gamma_cr, 2)
    d_min_d = round(d_min_k * gamma_cr, 2)

    # Lực hãm ngang T_k tác dụng tại cao độ đỉnh ray (TCVN 2737:2023 §9.4: lấy 0.05..0.10*(Q+G_xe)/n_bánh -> xấp xỉ 0.08*D_max cho dầm cầu trục)
    duty_k = 0.10 if "A6" in str(cfg.crane_duty_class) else (0.08 if "A5" in str(cfg.crane_duty_class) else 0.05)
    t_max_k = round(d_max_k * duty_k, 2)
    t_max_d = round(t_max_k * gamma_cr, 2)

    m_ecc_max_k = round(d_max_k * ecc, 2)
    m_ecc_max_d = round(d_max_d * ecc, 2)
    m_ecc_min_d = round(d_min_d * ecc, 2)

    return {
        "enabled": True,
        "capacity_ton": float(cfg.crane_capacity_ton),
        "duty_class": str(cfg.crane_duty_class),
        "bracket_height_m": round(min(float(cfg.crane_bracket_height_m), float(cfg.eave_height_m) - 0.8), 2),
        "eccentricity_m": round(ecc, 2),
        "gamma_f": gamma_cr,
        "influence_sum_y": round(1.0 + y2, 3),
        "D_max_k_kN": d_max_k,
        "D_min_k_kN": d_min_k,
        "D_max_d_kN": d_max_d,
        "D_min_d_kN": d_min_d,
        "T_max_k_kN": t_max_k,
        "T_max_d_kN": t_max_d,
        "M_ecc_max_k_kNm": m_ecc_max_k,
        "M_ecc_max_d_kNm": m_ecc_max_d,
        "M_ecc_min_d_kNm": m_ecc_min_d,
    }


def build_zamil_load_combinations(has_crane: bool = False) -> List[Dict[str, Any]]:
    """Danh mục tổ hợp tải trọng ULS & SLS chuẩn cho Khung Zamil (TCVN 2737:2023 & TCVN 5575:2024)."""
    combos: List[Dict[str, Any]] = [
        {"code": "ULS-1", "state": "ULS", "desc": "1.0·DL + 1.0·LL_FULL (Tĩnh tải + Hoạt tải đủ mái)", "factors": {"DL": 1.0, "LL_FULL": 1.0}},
        {"code": "ULS-2", "state": "ULS", "desc": "1.0·DL + 1.0·LL_LEFT (Tĩnh tải + Hoạt tải lệch mái trái)", "factors": {"DL": 1.0, "LL_LEFT": 1.0}},
        {"code": "ULS-3", "state": "ULS", "desc": "1.0·DL + 1.0·W_UPLIFT_X+ (Tĩnh tải + Gió ngang bốc mái Cpi=+0.2)", "factors": {"DL": 1.0, "W_UPLIFT_X+": 1.0}},
        {"code": "ULS-4", "state": "ULS", "desc": "0.9·DL + 1.0·W_UPLIFT_X+ (Kiểm tra nhổ móng & đảo dấu mô-men kèo!)", "factors": {"DL": 0.9, "W_UPLIFT_X+": 1.0}},
        {"code": "ULS-5", "state": "ULS", "desc": "1.0·DL + 1.0·W_PRESS_X+ (Tĩnh tải + Gió ngang hút trong Cpi=-0.3)", "factors": {"DL": 1.0, "W_PRESS_X+": 1.0}},
        {"code": "ULS-6", "state": "ULS", "desc": "1.0·DL + 0.9·LL_FULL + 0.9·W_PRESS_X+ (Tổ hợp cơ bản 2 tải tạm)", "factors": {"DL": 1.0, "LL_FULL": 0.9, "W_PRESS_X+": 0.9}},
        {"code": "ULS-7", "state": "ULS", "desc": "1.0·DL + 0.9·LL_FULL + 0.9·W_UPLIFT_X+ (Tổ hợp cơ bản mái + gió bốc)", "factors": {"DL": 1.0, "LL_FULL": 0.9, "W_UPLIFT_X+": 0.9}},
    ]
    if has_crane:
        combos.extend(
            [
                {"code": "ULS-8", "state": "ULS", "desc": "1.0·DL + 1.0·CRANE_L + 0.9·LL_FULL (Cầu trục biên trái + Hoạt tải mái)", "factors": {"DL": 1.0, "CRANE_L": 1.0, "LL_FULL": 0.9}},
                {"code": "ULS-9", "state": "ULS", "desc": "1.0·DL + 1.0·CRANE_L + 0.9·W_PRESS_X+ (Cầu trục biên trái + Gió ngang)", "factors": {"DL": 1.0, "CRANE_L": 1.0, "W_PRESS_X+": 0.9}},
                {"code": "ULS-10", "state": "ULS", "desc": "1.0·DL + 0.9·CRANE_L + 0.9·LL_FULL + 0.7·W_PRESS_X+ (Đa tải trọng)", "factors": {"DL": 1.0, "CRANE_L": 0.9, "LL_FULL": 0.9, "W_PRESS_X+": 0.7}},
            ]
        )
    combos.extend(
        [
            {"code": "SLS-1", "state": "SLS", "desc": "1.0·DL_k + 1.0·LL_k (Kiểm tra độ võng đứng đỉnh kèo ≤ L/200)", "factors": {"DL_k": 1.0, "LL_k": 1.0}},
            {"code": "SLS-2", "state": "SLS", "desc": "1.0·DL_k + 1.0·W_PRESS_k (Kiểm tra chuyển vị ngang đỉnh cột ≤ H/60)", "factors": {"DL_k": 1.0, "W_PRESS_k": 1.0}},
            {"code": "SLS-3", "state": "SLS", "desc": "1.0·DL_k + 1.0·W_UPLIFT_k (Kiểm tra chuyển vị ngang khi gió bốc mái)", "factors": {"DL_k": 1.0, "W_UPLIFT_k": 1.0}},
        ]
    )
    if has_crane:
        combos.append(
            {"code": "SLS-4", "state": "SLS", "desc": "1.0·CRANE_k + 0.7·W_k (Kiểm tra chuyển vị ngang cao độ ray cầu trục)", "factors": {"CRANE_k": 1.0, "W_PRESS_k": 0.7}}
        )
    return combos


def calc_zamil_loads_bundle(info: ProjectInfo, cfg: SteelZamilConfig | None = None) -> Dict[str, Any]:
    """Tính trọn bộ tải trọng (DL, LL, Gió TCVN 2737:2023 Cpe/Cpi, Cầu trục & Tổ hợp) cho Khung Zamil."""
    zcfg = cfg or getattr(info, "steel_zamil", None) or SteelZamilConfig()
    geom = build_zamil_geometry_summary(zcfg)
    B = max(3.0, float(zcfg.bay_spacing_m))
    cos_a = math.cos(math.radians(geom["roof_angle_deg"]))

    # 1. Tĩnh tải (DL) — γ_f = 1.05 cho kết cấu thép & tấm lợp nhẹ (TCVN 2737:2023 Bảng 1)
    gamma_dl = 1.05
    roof_dl_area_k = float(zcfg.roof_dead_kN_m2) + float(zcfg.extra_hang_kN_m2)
    # Tải mái quy về 1m hình chiếu ngang (đứng xuống theo phương Z): (g_mái / cos α) * B + tự trọng kèo / cos α
    q_dl_roof_k = round((roof_dl_area_k * B + geom["rafter_sw_kN_m"]) / max(cos_a, 0.5), 3)
    q_dl_roof_d = round(q_dl_roof_k * gamma_dl, 3)

    # Tĩnh tải tôn vách + xà gồ vách truyền dọc trục cột biên (kN/m chiều cao cột)
    q_dl_wall_k = round(float(zcfg.wall_dead_kN_m2) * B + geom["col_sw_kN_m"], 3)
    q_dl_wall_d = round(q_dl_wall_k * gamma_dl, 3)

    # 2. Hoạt tải mái sửa chữa (LL — TCVN 2737:2023 Bảng 4 & Bảng 2: γ_f = 1.30 khi p_k < 2.0 kN/m²)
    gamma_ll = 1.30
    q_ll_roof_k = round(float(zcfg.roof_live_kN_m2) * B, 3)
    q_ll_roof_d = round(q_ll_roof_k * gamma_ll, 3)

    # 3. Tải trọng Gió nhà xưởng 2 mái dốc (TCVN 2737:2023 Mục 10 & Phụ lục F.4, F.5, F.14)
    w_zone = str(getattr(info, "wind_zone", "II") or "II")
    terrain = str(getattr(info, "terrain_category", "B") or "B")
    w0_dan, w0_kN = _resolve_w0_kN_m2(w_zone)
    w3s_10 = round(w0_kN * float(WIND_CONVERSION_20Y_TO_10Y), 4)
    ze_m = round(geom["ridge_height_m"], 2)
    k_ze = calc_k_ze(ze_m, terrain)
    gf = max(0.85, min(1.20, float(zcfg.wind_gust_Gf or 0.85)))
    gamma_w = float(WIND_GAMMA_F)  # 2.1 theo TCVN 2737:2023

    # Hệ số tầm quan trọng công trình γ_n theo TT 34/2026 & TCVN 2737
    grade = resolve_effective_building_grade(info)
    gamma_n = 1.0 if "III" in grade else (0.95 if "IV" in grade else 1.10)

    w_base_k = round(w3s_10 * k_ze * gf, 4)          # kN/m² (c=1.0)
    w_base_d = round(w_base_k * gamma_w * gamma_n, 4)

    c_wall_d, c_wall_e = calc_aerodynamic_coeffs(geom["ridge_height_m"], geom["total_width_m"])
    roof_cpe = calc_pitched_roof_cpe_tcvn2737(geom["roof_angle_deg"])
    cpi_pos = float(zcfg.wind_cpi_pos)
    cpi_neg = float(zcfg.wind_cpi_neg)

    def _build_wind_case(case_code: str, title: str, cpi: float, c_h: float, c_j: float) -> Dict[str, Any]:
        # Quy ước: c_net = c_pe - c_pi (dương = đẩy vào trong mặt kết cấu; âm = hút ra ngoài)
        c_d_net = round(c_wall_d - cpi, 3)
        c_e_net = round(c_wall_e - cpi, 3)
        c_h_net = round(c_h - cpi, 3)
        c_j_net = round(c_j - cpi, 3)
        return {
            "case_code": case_code,
            "title": title,
            "c_pi": cpi,
            "c_net": {
                "wall_D": c_d_net,
                "wall_E": c_e_net,
                "roof_H": c_h_net,
                "roof_J": c_j_net,
            },
            "q_k_kN_m": {
                "wall_D": round(w_base_k * c_d_net * B, 3),
                "wall_E": round(w_base_k * c_e_net * B, 3),
                "roof_H": round(w_base_k * c_h_net * B, 3),
                "roof_J": round(w_base_k * c_j_net * B, 3),
            },
            "q_d_kN_m": {
                "wall_D": round(w_base_d * c_d_net * B, 3),
                "wall_E": round(w_base_d * c_e_net * B, 3),
                "roof_H": round(w_base_d * c_h_net * B, 3),
                "roof_J": round(w_base_d * c_j_net * B, 3),
            },
        }

    wind_cases = [
        _build_wind_case(
            "W_UPLIFT_X+",
            f"Gió ngang bốc mái mạnh (Cpe hút + Cpi={cpi_pos:+.2f})",
            cpi_pos,
            roof_cpe["c_pe_H_suction"],
            roof_cpe["c_pe_J_leeward"],
        ),
        _build_wind_case(
            "W_PRESS_X+",
            f"Gió ngang hút trong nhà (Cpe đẩy + Cpi={cpi_neg:+.2f})",
            cpi_neg,
            roof_cpe["c_pe_H_pressure"],
            roof_cpe["c_pe_J_leeward"],
        ),
    ]

    crane = _calc_crane_loads(zcfg)
    combos = build_zamil_load_combinations(has_crane=crane["enabled"])

    return {
        "geom": geom,
        "bay_spacing_m": B,
        "building_grade": grade,
        "gamma_n": gamma_n,
        "dead_load": {
            "gamma_f": gamma_dl,
            "roof_area_k_kN_m2": round(roof_dl_area_k, 3),
            "q_roof_k_kN_m": q_dl_roof_k,
            "q_roof_d_kN_m": q_dl_roof_d,
            "q_wall_col_k_kN_m": q_dl_wall_k,
            "q_wall_col_d_kN_m": q_dl_wall_d,
        },
        "live_load": {
            "gamma_f": gamma_ll,
            "roof_area_k_kN_m2": round(float(zcfg.roof_live_kN_m2), 3),
            "q_roof_k_kN_m": q_ll_roof_k,
            "q_roof_d_kN_m": q_ll_roof_d,
        },
        "wind_meta": {
            "wind_zone": w_zone,
            "terrain_category": terrain,
            "W0_daN_m2": w0_dan,
            "W0_kN_m2": w0_kN,
            "W3s10_kN_m2": w3s_10,
            "ze_m": ze_m,
            "k_ze": k_ze,
            "G_f": gf,
            "gamma_f": gamma_w,
            "w_base_k_kN_m2": w_base_k,
            "w_base_d_kN_m2": w_base_d,
            "c_pe_wall_D": c_wall_d,
            "c_pe_wall_E": c_wall_e,
            **roof_cpe,
        },
        "wind_cases": wind_cases,
        "crane": crane,
        "combinations": combos,
    }
