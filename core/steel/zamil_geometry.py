"""Lõi hình học, đặc trưng tiết diện chữ I tổ hợp vát & sơ bộ kích thước Khung Zamil (TCVN 5575:2024)."""

from __future__ import annotations

import copy
import math
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple

from models.steel_zamil_model import STEEL_GRADE_PRESETS, SteelZamilConfig

STEEL_UNIT_WEIGHT_KN_M3 = 78.5
STEEL_DENSITY_KG_M3 = 7850.0


@dataclass
class ISectionProps:
    name: str
    h_mm: float
    bf_mm: float
    tw_mm: float
    tf_mm: float
    hw_mm: float
    area_cm2: float
    Ix_cm4: float
    Wx_cm3: float
    ix_cm: float
    Iy_cm4: float
    Wy_cm3: float
    iy_cm: float
    weight_kg_m: float
    slenderness_web: float
    slenderness_flange: float

    @property
    def label(self) -> str:
        return f"H{int(round(self.h_mm))}×{int(round(self.bf_mm))}×{int(round(self.tw_mm))}×{int(round(self.tf_mm))}"


def calc_i_section_props(
    name: str,
    h_mm: float,
    bf_mm: float,
    tw_mm: float,
    tf_mm: float,
) -> ISectionProps:
    """Tính chính xác đặc trưng hình học tiết diện chữ I tổ hợp đối xứng."""
    h = max(120.0, float(h_mm))
    bf = max(80.0, float(bf_mm))
    tw = max(4.0, float(tw_mm))
    tf = max(5.0, float(tf_mm))
    hw = max(40.0, h - 2.0 * tf)

    area_mm2 = 2.0 * bf * tf + hw * tw
    ix_mm4 = (bf * (h ** 3) - (bf - tw) * (hw ** 3)) / 12.0
    wx_mm3 = 2.0 * ix_mm4 / h
    iy_mm4 = (2.0 * tf * (bf ** 3) + hw * (tw ** 3)) / 12.0
    wy_mm3 = 2.0 * iy_mm4 / bf

    area_cm2 = area_mm2 / 100.0
    ix_cm4 = ix_mm4 / 1e4
    wx_cm3 = wx_mm3 / 1e3
    iy_cm4 = iy_mm4 / 1e4
    wy_cm3 = wy_mm3 / 1e3
    rx_cm = math.sqrt(max(ix_cm4 / max(area_cm2, 1e-6), 1e-6))
    ry_cm = math.sqrt(max(iy_cm4 / max(area_cm2, 1e-6), 1e-6))
    wt_kg_m = (area_mm2 * 1e-6) * STEEL_DENSITY_KG_M3

    lam_w = hw / tw
    lam_f = max(0.0, 0.5 * (bf - tw)) / tf

    return ISectionProps(
        name=name,
        h_mm=round(h, 1),
        bf_mm=round(bf, 1),
        tw_mm=round(tw, 1),
        tf_mm=round(tf, 1),
        hw_mm=round(hw, 1),
        area_cm2=round(area_cm2, 2),
        Ix_cm4=round(ix_cm4, 1),
        Wx_cm3=round(wx_cm3, 1),
        ix_cm=round(rx_cm, 2),
        Iy_cm4=round(iy_cm4, 1),
        Wy_cm3=round(wy_cm3, 1),
        iy_cm=round(ry_cm, 2),
        weight_kg_m=round(wt_kg_m, 2),
        slenderness_web=round(lam_w, 1),
        slenderness_flange=round(lam_f, 1),
    )


def get_steel_material_params(grade_name: str) -> Dict[str, float]:
    return dict(STEEL_GRADE_PRESETS.get(grade_name, STEEL_GRADE_PRESETS["Q345B / SM490 / A572 Gr.50"]))


def suggest_preliminary_zamil_sections(
    cfg: SteelZamilConfig,
    info: Optional[Any] = None,
) -> Dict[str, Any]:
    """Gợi ý kích thước sơ bộ cột, kèo vát & xà gồ Zamil; nếu truyền info sẽ hội tụ nhanh theo FEM 2D & TCVN 5575:2024."""
    L = max(10.0, float(cfg.span_m))
    He = max(4.0, float(cfg.eave_height_m))
    B_bay = max(4.0, float(getattr(cfg, "bay_spacing_m", 6.0) or 6.0))
    p_sp = max(0.8, float(getattr(cfg, "purlin_spacing_m", 1.4) or 1.4))
    has_crane = bool(cfg.crane_enabled)
    q_cr = float(cfg.crane_capacity_ton or 5.0) if has_crane else 0.0
    bay_ratio = max(1.0, B_bay / 6.0)

    def _round50(v: float, lo: int, hi: int) -> int:
        return max(lo, min(hi, int(round(v / 50.0) * 50)))

    mat = get_steel_material_params(cfg.steel_grade)
    lim_web = 3.2 * math.sqrt(float(mat["E_MPa"]) / max(float(mat["f_MPa"]), 100.0))

    def _safe_tw(h_mm: int, tf_mm: int, extra_crane: bool = False) -> int:
        tw_need = (h_mm - 2 * tf_mm) / max(lim_web, 60.0)
        for cand in (6, 8, 10, 12, 14, 16):
            if cand >= tw_need and (not extra_crane or cand >= 8):
                return cand
        return 16

    h_eave = _round50(
        (L * 1000.0 / (32.0 if has_crane else 36.0)) * (bay_ratio ** 0.35) + (50.0 if q_cr >= 10.0 else 0.0),
        400,
        1400,
    )
    h_bot = _round50(min(h_eave, max(0.50 * h_eave, He * 1000.0 / 22.0)), 250, 850)
    h_mid = _round50(min(h_eave, (L * 1000.0 / 60.0) * (bay_ratio ** 0.3)), 250, 850)
    h_ridge = h_mid

    col_bf = 280 if (h_eave >= 950 or (L >= 32.0 and B_bay >= 7.0)) else (250 if h_eave >= 750 else (220 if h_eave >= 550 else 180))
    col_tf = 16 if (h_eave >= 950 and B_bay >= 7.0) else (12 if (h_eave >= 750 or q_cr >= 10.0) else (10 if h_eave >= 550 else 8))
    col_tw = _safe_tw(h_eave, col_tf, extra_crane=(q_cr >= 10.0))

    raf_bf = 250 if (h_eave >= 950 and B_bay >= 7.0) else (220 if h_eave >= 750 else (200 if h_eave >= 550 else 180))
    raf_tf = 14 if (h_eave >= 950 and B_bay >= 7.0) else (12 if h_eave >= 750 else (10 if h_eave >= 550 else 8))
    raf_tw = _safe_tw(h_eave, raf_tf, extra_crane=False)

    haunch_len = round(max(2.0, min(0.22 * L, 0.18 * L)), 1)
    if B_bay >= 7.5 and p_sp >= 1.35:
        purlin_prof = "Z300x80x20x2.5"
    elif B_bay >= 6.8 or p_sp >= 1.55:
        purlin_prof = "Z250x75x20x2.5"
    else:
        purlin_prof = "Z200x72x20x2.0"

    res: Dict[str, Any] = {
        "col_h_bot_mm": h_bot,
        "col_h_top_mm": h_eave,
        "col_bf_mm": col_bf,
        "col_tw_mm": col_tw,
        "col_tf_mm": col_tf,
        "haunch_len_m": haunch_len,
        "rafter_h_eave_mm": h_eave,
        "rafter_h_mid_mm": h_mid,
        "rafter_h_ridge_mm": h_ridge,
        "rafter_bf_mm": raf_bf,
        "rafter_tw_mm": raf_tw,
        "rafter_tf_mm": raf_tf,
        "mid_col_h_mm": _round50(max(350.0, h_bot * 1.1), 300, 750),
        "purlin_profile": purlin_prof,
    }

    # Khi có ngữ cảnh ProjectInfo (vùng gió, địa hình, tải trọng), hội tụ nhanh qua FEM 2D & TCVN 5575:2024
    if info is not None:
        from core.steel.zamil_design import PURLIN_CATALOG, run_zamil_design_checks
        from core.steel.zamil_fem import run_zamil_fem_analysis

        purlin_order = [
            "Z150x62x20x1.8",
            "Z175x65x20x2.0",
            "Z200x72x20x2.0",
            "Z200x72x20x2.5",
            "Z250x75x20x2.5",
            "Z300x80x20x2.5",
        ]
        purlin_order = [p for p in purlin_order if p in PURLIN_CATALOG]
        bf_steps = [180, 200, 220, 250, 280, 300, 320, 350, 400]
        tf_steps = [8, 10, 12, 14, 16, 18, 20, 22, 25]

        def _next_step(val: int, steps: List[int]) -> int:
            for s in steps:
                if s > val:
                    return s
            return steps[-1]

        c_try = copy.deepcopy(cfg)
        for k, v in res.items():
            setattr(c_try, k, v)

        for _ in range(7):
            fem_t = run_zamil_fem_analysis(info, c_try)
            des_t = run_zamil_design_checks(info, fem_result=fem_t, cfg=c_try)
            srv_t = fem_t.get("serviceability") or {}
            pur_t = des_t.get("purlin") or {}
            checks_t = des_t.get("group_summary") or des_t.get("segment_checks") or []
            col_max_dc = max(
                (
                    float(m.get("dc_ratio", 0.0))
                    for m in checks_t
                    if str(m.get("role", "")).lower() == "column"
                    or "cột" in str(m.get("group_label", "")).lower()
                ),
                default=0.0,
            )
            raf_max_dc = max(
                (
                    float(m.get("dc_ratio", 0.0))
                    for m in checks_t
                    if str(m.get("role", "")).lower() == "rafter"
                    or "kèo" in str(m.get("group_label", "")).lower()
                ),
                default=0.0,
            )
            max_dc = float(des_t.get("max_dc_ratio", 0.0))
            drift_ok = bool(srv_t.get("drift_ok", True))
            defl_ok = bool(srv_t.get("defl_ok", True))
            pur_ok = bool(pur_t.get("ok", True))

            if des_t.get("overall_ok") and max_dc <= 0.96 and drift_ok and defl_ok and pur_ok:
                break

            changed = False
            # 1. Nâng xà gồ nếu chưa đạt
            if not pur_ok and c_try.purlin_profile in purlin_order:
                idx_p = purlin_order.index(c_try.purlin_profile)
                if idx_p + 1 < len(purlin_order):
                    c_try.purlin_profile = purlin_order[idx_p + 1]
                    changed = True

            # 2. Chuyển chân cột sang Ngàm nếu chuyển vị ngang vượt ngưỡng trên khung cao
            if (not drift_ok) and str(c_try.base_support) == "Khớp" and He >= 9.0:
                c_try.base_support = "Ngàm"
                c_try.col_h_bot_mm = _round50(max(float(c_try.col_h_bot_mm), 0.75 * float(c_try.col_h_top_mm)), 300, 1200)
                changed = True

            # 3. Tăng kích thước cột nếu quá tải hoặc chuyển vị ngang chưa đạt
            if col_max_dc > 0.96 or (not drift_ok):
                if c_try.col_h_top_mm < 1350:
                    c_try.col_h_top_mm = min(1400, int(c_try.col_h_top_mm) + 100)
                    c_try.col_h_bot_mm = min(c_try.col_h_top_mm, max(int(c_try.col_h_bot_mm) + 50, int(0.55 * c_try.col_h_top_mm)))
                    changed = True
                new_cbf = _next_step(int(c_try.col_bf_mm), bf_steps)
                new_ctf = _next_step(int(c_try.col_tf_mm), tf_steps)
                if new_cbf != c_try.col_bf_mm or new_ctf != c_try.col_tf_mm:
                    c_try.col_bf_mm = new_cbf
                    c_try.col_tf_mm = new_ctf
                    changed = True
                c_try.col_tw_mm = max(int(c_try.col_tw_mm), _safe_tw(int(c_try.col_h_top_mm), int(c_try.col_tf_mm), extra_crane=(q_cr >= 10.0)))

            # 4. Tăng kích thước kèo nách & kèo giữa nếu quá tải hoặc võng mái chưa đạt
            if raf_max_dc > 0.96 or (not defl_ok):
                if c_try.rafter_h_eave_mm < 1350:
                    c_try.rafter_h_eave_mm = min(1400, max(int(c_try.col_h_top_mm), int(c_try.rafter_h_eave_mm) + 100))
                    c_try.rafter_h_mid_mm = min(c_try.rafter_h_eave_mm, int(c_try.rafter_h_mid_mm) + 100)
                    c_try.rafter_h_ridge_mm = c_try.rafter_h_mid_mm
                    changed = True
                new_rbf = _next_step(int(c_try.rafter_bf_mm), bf_steps)
                new_rtf = _next_step(int(c_try.rafter_tf_mm), tf_steps)
                if new_rbf != c_try.rafter_bf_mm or new_rtf != c_try.rafter_tf_mm:
                    c_try.rafter_bf_mm = new_rbf
                    c_try.rafter_tf_mm = new_rtf
                    changed = True
                c_try.rafter_tw_mm = max(int(c_try.rafter_tw_mm), _safe_tw(int(c_try.rafter_h_eave_mm), int(c_try.rafter_tf_mm), extra_crane=False))

            # Đồng bộ h_nách cột và kèo tránh lệch vai lớn
            max_eave = max(int(c_try.col_h_top_mm), int(c_try.rafter_h_eave_mm))
            c_try.col_h_top_mm = max_eave
            c_try.rafter_h_eave_mm = max_eave
            c_try.col_tw_mm = max(int(c_try.col_tw_mm), _safe_tw(max_eave, int(c_try.col_tf_mm), extra_crane=(q_cr >= 10.0)))
            c_try.rafter_tw_mm = max(int(c_try.rafter_tw_mm), _safe_tw(max_eave, int(c_try.rafter_tf_mm), extra_crane=False))

            if not changed:
                break

        for k in list(res.keys()):
            res[k] = getattr(c_try, k)
        if str(c_try.base_support) != str(cfg.base_support):
            res["base_support"] = c_try.base_support

    return res


def build_zamil_geometry_summary(cfg: SteelZamilConfig) -> Dict[str, Any]:
    """Dựng đầy đủ tọa độ khung, chiều dài cấu kiện, đặc trưng các tiết diện đặc trưng & tự trọng khung chính."""
    L = max(6.0, float(cfg.span_m))
    n_sp = 2 if int(cfg.num_spans) >= 2 else 1
    He = max(3.5, float(cfg.eave_height_m))
    slope_dec = max(0.02, float(cfg.roof_slope_pct) / 100.0)
    alpha_rad = math.atan(slope_dec)
    alpha_deg = math.degrees(alpha_rad)
    half_L = 0.5 * L
    rise = half_L * slope_dec
    Hr = He + rise
    haunch_x = max(1.0, min(float(cfg.haunch_len_m), half_L - 1.0))

    # Tọa độ tim trục các nút chính của khung (1 nhịp: 5 nút; 2 nhịp: 9 nút)
    key_nodes: List[Dict[str, Any]] = []
    if n_sp == 1:
        key_nodes = [
            {"id": "N1", "role": "Chân cột trái", "x_m": 0.0, "z_m": 0.0},
            {"id": "N2", "role": "Vai cột trái", "x_m": 0.0, "z_m": He},
            {"id": "N3", "role": "Đỉnh mái", "x_m": half_L, "z_m": Hr},
            {"id": "N4", "role": "Vai cột phải", "x_m": L, "z_m": He},
            {"id": "N5", "role": "Chân cột phải", "x_m": L, "z_m": 0.0},
        ]
    else:
        key_nodes = [
            {"id": "N1", "role": "Chân cột trái", "x_m": 0.0, "z_m": 0.0},
            {"id": "N2", "role": "Vai cột trái", "x_m": 0.0, "z_m": He},
            {"id": "N3", "role": "Đỉnh mái nhịp 1", "x_m": half_L, "z_m": Hr},
            {"id": "N4", "role": "Vai cột giữa", "x_m": L, "z_m": He},
            {"id": "N5", "role": "Chân cột giữa", "x_m": L, "z_m": 0.0},
            {"id": "N6", "role": "Đỉnh mái nhịp 2", "x_m": L + half_L, "z_m": Hr},
            {"id": "N7", "role": "Vai cột phải", "x_m": 2.0 * L, "z_m": He},
            {"id": "N8", "role": "Chân cột phải", "x_m": 2.0 * L, "z_m": 0.0},
        ]

    # Các tiết diện đặc trưng
    sec_col_bot = calc_i_section_props("Cột biên — Chân cột", cfg.col_h_bot_mm, cfg.col_bf_mm, cfg.col_tw_mm, cfg.col_tf_mm)
    sec_col_top = calc_i_section_props("Cột biên — Vai cột", cfg.col_h_top_mm, cfg.col_bf_mm, cfg.col_tw_mm, cfg.col_tf_mm)
    sec_raf_eave = calc_i_section_props("Kèo mái — Đầu nách", cfg.rafter_h_eave_mm, cfg.rafter_bf_mm, cfg.rafter_tw_mm, cfg.rafter_tf_mm)
    sec_raf_mid = calc_i_section_props("Kèo mái — Cuối nách / Giữa", cfg.rafter_h_mid_mm, cfg.rafter_bf_mm, cfg.rafter_tw_mm, cfg.rafter_tf_mm)
    sec_raf_ridge = calc_i_section_props("Kèo mái — Đỉnh mái", cfg.rafter_h_ridge_mm, cfg.rafter_bf_mm, cfg.rafter_tw_mm, cfg.rafter_tf_mm)
    sections = [sec_col_bot, sec_col_top, sec_raf_eave, sec_raf_mid, sec_raf_ridge]
    sec_mid_col = None
    if n_sp == 2:
        sec_mid_col = calc_i_section_props("Cột giữa C2", cfg.mid_col_h_mm, cfg.mid_col_bf_mm, cfg.mid_col_tw_mm, cfg.mid_col_tf_mm)
        sections.append(sec_mid_col)

    # Trọng lượng bản thân 1 khung chính (tính theo tích phân hình thang diện tích đoạn vát)
    col_wt_avg = 0.5 * (sec_col_bot.weight_kg_m + sec_col_top.weight_kg_m)
    col_total_kg = 2.0 * col_wt_avg * He + (sec_mid_col.weight_kg_m * He if sec_mid_col else 0.0)

    len_haunch_slope = haunch_x / math.cos(alpha_rad)
    len_mid_slope = max(0.5, (half_L - haunch_x) / math.cos(alpha_rad))
    raf_haunch_wt = 0.5 * (sec_raf_eave.weight_kg_m + sec_raf_mid.weight_kg_m)
    raf_mid_wt = 0.5 * (sec_raf_mid.weight_kg_m + sec_raf_ridge.weight_kg_m)
    one_half_rafter_kg = raf_haunch_wt * len_haunch_slope + raf_mid_wt * len_mid_slope
    rafter_total_kg = (2.0 * n_sp) * one_half_rafter_kg
    frame_steel_kg = round(col_total_kg + rafter_total_kg, 1)

    total_slope_len_1frame = (2.0 * n_sp) * (half_L / math.cos(alpha_rad))
    rafter_sw_kN_m = round(((rafter_total_kg / max(total_slope_len_1frame, 1.0)) * 9.81) / 1000.0, 3)
    col_sw_kN_m = round((col_wt_avg * 9.81) / 1000.0, 3)

    # Ước tính sơ bộ định mức khung chính trên m² sàn (cộng thêm ~12% bản mã/gân tăng cứng)
    n_frames = max(2, int(cfg.num_bays) + 1)
    est_main_steel_ton = round((frame_steel_kg * n_frames * 1.12) / 1000.0, 2)
    kg_per_m2 = round((est_main_steel_ton * 1000.0) / max(cfg.floor_area_m2, 1.0), 1)

    return {
        "num_spans": n_sp,
        "span_m": L,
        "total_width_m": round(L * n_sp, 2),
        "total_length_m": cfg.total_length_m,
        "eave_height_m": He,
        "ridge_height_m": round(Hr, 3),
        "ridge_rise_m": round(rise, 3),
        "roof_slope_pct": round(slope_dec * 100.0, 1),
        "roof_angle_deg": round(alpha_deg, 2),
        "haunch_x_m": round(haunch_x, 2),
        "half_rafter_slope_m": round(half_L / math.cos(alpha_rad), 3),
        "num_frames": n_frames,
        "floor_area_m2": cfg.floor_area_m2,
        "roof_area_m2": round(total_slope_len_1frame * cfg.total_length_m, 1),
        "key_nodes": key_nodes,
        "sections": sections,
        "col_sw_kN_m": col_sw_kN_m,
        "rafter_sw_kN_m": rafter_sw_kN_m,
        "frame_main_steel_kg": frame_steel_kg,
        "est_total_main_steel_ton": est_main_steel_ton,
        "est_main_steel_kg_m2": kg_per_m2,
        "material": get_steel_material_params(cfg.steel_grade),
    }
