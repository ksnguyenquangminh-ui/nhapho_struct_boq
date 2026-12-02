"""Module tính toán Địa chất & Nền móng theo TCVN 9362:2012 và TCVN 10304:2025."""

import io
import json
import math
import unicodedata
from typing import Any, Dict, List, Tuple

import pandas as pd

from config.load_standards import PILE_IMPORTANCE_FACTORS

# Bảng tra nhanh 9 loại đất tiêu chuẩn theo Phụ lục B (Bảng B.1 & B.3) — TCVN 9362:2012
TCVN9362_SOIL_PRESETS: Dict[str, Dict[str, Any]] = {
    "CAT_THO_CHAT": {
        "label": "Cát thô / Cát vừa — Chặt (R₀ = 400 kPa)",
        "group": "Cát",
        "R0_kPa": 400.0,
        "R0_range": "400 ÷ 500",
        "gamma": 19.5,
        "phi": 36.0,
        "c": 1.0,
        "e": 0.55,
        "IL": 0.0,
        "E0": 32.0,
        "spt_N": 30,
        "rec_foundation": "Móng đơn / Móng băng",
        "note": "Bảng B.1 TCVN 9362:2012 — Đất rất tốt, ít lún, chịu tải cao.",
    },
    "CAT_VUA_CHAT_VUA": {
        "label": "Cát vừa / Cát nhỏ — Chặt vừa, ít ẩm (R₀ = 250 kPa)",
        "group": "Cát",
        "R0_kPa": 250.0,
        "R0_range": "250 ÷ 300",
        "gamma": 18.8,
        "phi": 32.0,
        "c": 2.0,
        "e": 0.65,
        "IL": 0.0,
        "E0": 22.0,
        "spt_N": 18,
        "rec_foundation": "Móng đơn / Móng băng",
        "note": "Bảng B.1 TCVN 9362:2012 — Đất tốt, phổ biến vùng cát ổn định.",
    },
    "CAT_MIN_AM": {
        "label": "Cát mịn / Cát bụi — Chặt vừa, bão hòa nước (R₀ = 150 kPa)",
        "group": "Cát",
        "R0_kPa": 150.0,
        "R0_range": "150 ÷ 200",
        "gamma": 18.2,
        "phi": 27.0,
        "c": 3.0,
        "e": 0.72,
        "IL": 0.0,
        "E0": 14.0,
        "spt_N": 10,
        "rec_foundation": "Móng băng (nhà 2–4 tầng)",
        "note": "Bảng B.1 TCVN 9362:2012 — Chú ý hạ mực nước ngầm khi đào hố móng.",
    },
    "CAT_XOP": {
        "label": "Cát mịn / Cát bụi — Rời xốp, bão hòa nước (R₀ = 100 kPa)",
        "group": "Cát",
        "R0_kPa": 100.0,
        "R0_range": "100 ÷ 120",
        "gamma": 17.5,
        "phi": 24.0,
        "c": 1.0,
        "e": 0.85,
        "IL": 0.0,
        "E0": 8.0,
        "spt_N": 5,
        "rec_foundation": "Móng băng (≤ 2 tầng) / Móng cọc ép",
        "note": "Bảng B.1 TCVN 9362:2012 — Dễ chảy cát khi đào sâu dưới MNN.",
    },
    "SET_CUNG": {
        "label": "Sét / Á sét — Cứng đến Nửa cứng, IL ≤ 0.25 (R₀ = 250 kPa)",
        "group": "Sét / Á sét",
        "R0_kPa": 250.0,
        "R0_range": "250 ÷ 300",
        "gamma": 19.2,
        "phi": 20.0,
        "c": 32.0,
        "e": 0.65,
        "IL": 0.20,
        "E0": 18.0,
        "spt_N": 16,
        "rec_foundation": "Móng đơn / Móng băng",
        "note": "Bảng B.3 TCVN 9362:2012 — Nền sét tốt (Thủ Đức, Gò Vấp, Đồng Nai, đồi cao).",
    },
    "ASET_DEO_CUNG": {
        "label": "Á sét / Sét — Dẻo cứng, 0.25 < IL ≤ 0.50 (R₀ = 180 kPa)",
        "group": "Sét / Á sét",
        "R0_kPa": 180.0,
        "R0_range": "180 ÷ 220",
        "gamma": 18.8,
        "phi": 17.0,
        "c": 24.0,
        "e": 0.75,
        "IL": 0.40,
        "E0": 13.0,
        "spt_N": 11,
        "rec_foundation": "Móng đơn / Móng băng (2–4 tầng)",
        "note": "Bảng B.3 TCVN 9362:2012 — Nền trung bình khá, phổ biến nội thành.",
    },
    "ASET_DEO_MEM": {
        "label": "Á sét / Sét — Dẻo mềm, 0.50 < IL ≤ 0.75 (R₀ = 120 kPa)",
        "group": "Sét / Á sét",
        "R0_kPa": 120.0,
        "R0_range": "120 ÷ 150",
        "gamma": 18.2,
        "phi": 13.0,
        "c": 16.0,
        "e": 0.85,
        "IL": 0.65,
        "E0": 8.5,
        "spt_N": 6,
        "rec_foundation": "Móng băng (2–3 tầng) / Cọc ép (≥ 4 tầng)",
        "note": "Bảng B.3 TCVN 9362:2012 — Nền trung bình yếu, cần kiểm soát lún lệch.",
    },
    "ASET_DEO_CHAY": {
        "label": "Sét pha / Á sét — Dẻo chảy, 0.75 < IL ≤ 1.00 (R₀ = 90 kPa)",
        "group": "Đất yếu",
        "R0_kPa": 90.0,
        "R0_range": "80 ÷ 100",
        "gamma": 17.4,
        "phi": 9.0,
        "c": 11.0,
        "e": 0.98,
        "IL": 0.88,
        "E0": 5.0,
        "spt_N": 4,
        "rec_foundation": "Móng cọc ép (khuyến nghị)",
        "note": "Bảng B.3 TCVN 9362:2012 — Độ lún lớn, nhà ≥ 3 tầng nên dùng cọc ép.",
    },
    "BUN_DAT_YEU": {
        "label": "Bùn sét / Đất san lấp yếu, IL > 1.00 (R₀ = 60 kPa)",
        "group": "Đất yếu",
        "R0_kPa": 60.0,
        "R0_range": "50 ÷ 70",
        "gamma": 16.0,
        "phi": 5.0,
        "c": 7.0,
        "e": 1.35,
        "IL": 1.25,
        "E0": 2.5,
        "spt_N": 2,
        "rec_foundation": "Bắt buộc Móng cọc ép / Cừ tràm (nhà 1 tầng)",
        "note": "Nền đất yếu ven sông/kênh rạch (Q.7, Nhà Bè, Bình Chánh, ĐBSCL).",
    },
}

DEFAULT_GEOTECH_LAYERS_GOOD: List[Dict[str, Any]] = [
    {
        "layer_no": "Lớp 1",
        "name": "Đất san lấp / Á sét pha cát",
        "soil_type": "Sét / Á sét",
        "thickness_m": 1.2,
        "gamma_kN_m3": 17.8,
        "phi_deg": 12.0,
        "c_kPa": 12.0,
        "e_void": 0.88,
        "IL": 0.65,
        "E0_MPa": 7.0,
        "spt_N": 5,
    },
    {
        "layer_no": "Lớp 2",
        "name": "Sét pha nâu vàng — Dẻo cứng",
        "soil_type": "Sét / Á sét",
        "thickness_m": 4.8,
        "gamma_kN_m3": 19.0,
        "phi_deg": 17.5,
        "c_kPa": 24.5,
        "e_void": 0.72,
        "IL": 0.38,
        "E0_MPa": 13.5,
        "spt_N": 12,
    },
    {
        "layer_no": "Lớp 3",
        "name": "Cát pha sét — Chặt vừa",
        "soil_type": "Cát",
        "thickness_m": 6.0,
        "gamma_kN_m3": 19.4,
        "phi_deg": 28.0,
        "c_kPa": 6.0,
        "e_void": 0.64,
        "IL": 0.0,
        "E0_MPa": 20.0,
        "spt_N": 19,
    },
    {
        "layer_no": "Lớp 4",
        "name": "Cát hạt trung — Chặt",
        "soil_type": "Cát",
        "thickness_m": 10.0,
        "gamma_kN_m3": 19.8,
        "phi_deg": 33.0,
        "c_kPa": 2.0,
        "e_void": 0.56,
        "IL": 0.0,
        "E0_MPa": 30.0,
        "spt_N": 28,
    },
]

DEFAULT_GEOTECH_LAYERS_SOFT: List[Dict[str, Any]] = [
    {
        "layer_no": "Lớp 1",
        "name": "Đất san lấp hỗn hợp",
        "soil_type": "Đất yếu",
        "thickness_m": 1.5,
        "gamma_kN_m3": 17.0,
        "phi_deg": 10.0,
        "c_kPa": 8.0,
        "e_void": 0.95,
        "IL": 0.80,
        "E0_MPa": 4.5,
        "spt_N": 4,
    },
    {
        "layer_no": "Lớp 2",
        "name": "Bùn sét xám đen — Chảy",
        "soil_type": "Đất yếu",
        "thickness_m": 6.5,
        "gamma_kN_m3": 15.8,
        "phi_deg": 4.5,
        "c_kPa": 7.5,
        "e_void": 1.55,
        "IL": 1.35,
        "E0_MPa": 2.2,
        "spt_N": 2,
    },
    {
        "layer_no": "Lớp 3",
        "name": "Á sét xám vàng — Dẻo cứng",
        "soil_type": "Sét / Á sét",
        "thickness_m": 4.5,
        "gamma_kN_m3": 18.8,
        "phi_deg": 16.0,
        "c_kPa": 22.0,
        "e_void": 0.76,
        "IL": 0.42,
        "E0_MPa": 12.0,
        "spt_N": 11,
    },
    {
        "layer_no": "Lớp 4",
        "name": "Cát pha / Cát mịn — Chặt vừa đến Chặt",
        "soil_type": "Cát",
        "thickness_m": 12.0,
        "gamma_kN_m3": 19.6,
        "phi_deg": 31.0,
        "c_kPa": 3.0,
        "e_void": 0.60,
        "IL": 0.0,
        "E0_MPa": 24.0,
        "spt_N": 24,
    },
]


def get_default_geotech_layers(soft_soil: bool = False) -> List[Dict[str, Any]]:
    src = DEFAULT_GEOTECH_LAYERS_SOFT if soft_soil else DEFAULT_GEOTECH_LAYERS_GOOD
    return [dict(r) for r in src]


def _is_sandy(soil_type: str, name: str = "") -> bool:
    txt = f"{soil_type} {name}".lower()
    return any(k in txt for k in ("cát", "cat", "sand", "sỏi", "soi", "cuội", "rời"))


def _normalize_layers(layers: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    z_top = 0.0
    for idx, raw in enumerate(layers or []):
        try:
            h = float(raw.get("thickness_m", 0.0) or 0.0)
        except Exception:
            h = 0.0
        if h <= 0.0:
            continue
        z_bot = round(z_top + h, 3)
        item = {
            "layer_no": str(raw.get("layer_no") or f"Lớp {idx + 1}").strip(),
            "name": str(raw.get("name") or f"Lớp đất {idx + 1}").strip(),
            "soil_type": str(raw.get("soil_type") or "Sét / Á sét").strip(),
            "thickness_m": round(h, 3),
            "z_top_m": round(z_top, 3),
            "z_bot_m": z_bot,
            "gamma_kN_m3": max(10.0, float(raw.get("gamma_kN_m3", 18.5) or 18.5)),
            "phi_deg": max(0.0, min(45.0, float(raw.get("phi_deg", 14.0) or 0.0))),
            "c_kPa": max(0.0, float(raw.get("c_kPa", 15.0) or 0.0)),
            "e_void": max(0.2, float(raw.get("e_void", 0.80) or 0.80)),
            "IL": float(raw.get("IL", 0.50) if raw.get("IL") is not None else 0.50),
            "E0_MPa": max(1.0, float(raw.get("E0_MPa", 10.0) or 10.0)),
            "spt_N": max(0, int(round(float(raw.get("spt_N", 8) or 0)))),
        }
        out.append(item)
        z_top = z_bot
    return out


def calc_tcvn9362_abd(phi_deg: float) -> Tuple[float, float, float]:
    """Tính hệ số không thứ nguyên A, B, D (Mγ, Mq, Mc) theo Bảng 14 — TCVN 9362:2012."""
    phi = max(0.0, min(45.0, float(phi_deg)))
    if phi < 0.01:
        return 0.00, 1.00, 3.14
    rad = math.radians(phi)
    cot_phi = 1.0 / math.tan(rad)
    denom = cot_phi + rad - (math.pi / 2.0)
    A = round(0.25 * math.pi / denom, 2)
    B = round(1.0 + math.pi / denom, 2)
    D = round(math.pi * cot_phi / denom, 2)
    return A, B, D


def _weighted_gamma_interval(norm_layers: List[Dict[str, Any]], z_start: float, z_end: float, gwl_m: float) -> float:
    """Tính dung trọng trung bình trong khoảng độ sâu [z_start, z_end], kể đẩy nổi dưới mực nước ngầm."""
    if z_end <= z_start or not norm_layers:
        return 18.5
    total_h = 0.0
    sum_gh = 0.0
    for ly in norm_layers:
        a = max(z_start, ly["z_top_m"])
        b = min(z_end, ly["z_bot_m"])
        if b <= a:
            continue
        g_nat = ly["gamma_kN_m3"]
        g_sub = max(7.0, g_nat - 10.0)
        if gwl_m <= a:
            sum_gh += g_sub * (b - a)
        elif gwl_m >= b:
            sum_gh += g_nat * (b - a)
        else:
            sum_gh += g_nat * (gwl_m - a) + g_sub * (b - gwl_m)
        total_h += (b - a)

    if total_h < (z_end - z_start - 1e-6):
        rem = (z_end - z_start) - total_h
        last_g = norm_layers[-1]["gamma_kN_m3"]
        eff_g = max(7.0, last_g - 10.0) if z_end > gwl_m else last_g
        sum_gh += eff_g * rem
        total_h += rem
    return round(sum_gh / max(total_h, 1e-6), 2)


def calc_bearing_from_geotech(
    layers: List[Dict[str, Any]],
    df_m: float,
    b_m: float = 1.4,
    gwl_m: float = 3.0,
    m1: float = 1.05,
    m2: float = 1.00,
    ktc: float = 1.00,
) -> Dict[str, Any]:
    """Tính cường độ tính toán đất nền R theo Công thức (15) — Mục 4.6.9 — TCVN 9362:2012."""
    norm = _normalize_layers(layers)
    if not norm:
        norm = _normalize_layers(DEFAULT_GEOTECH_LAYERS_GOOD)

    df = max(0.5, float(df_m))
    b = max(0.6, float(b_m))
    gwl = max(0.0, float(gwl_m))
    m1_v = max(0.8, float(m1))
    m2_v = max(0.8, float(m2))
    ktc_v = max(0.8, float(ktc))

    total_depth = norm[-1]["z_bot_m"]
    bearing_layer = norm[-1]
    for ly in norm:
        if ly["z_top_m"] <= df < ly["z_bot_m"]:
            bearing_layer = ly
            break

    gamma_above = _weighted_gamma_interval(norm, 0.0, df, gwl)
    # Mục 4.6.9 TCVN 9362:2012: γ_II tính trung bình trong phạm vi độ sâu z = b/2 dưới đáy móng (khi b < 10m)
    z_below_depth = (0.5 * b) if b < 10.0 else 5.0
    gamma_below = _weighted_gamma_interval(norm, df, df + z_below_depth, gwl)
    phi_ii = bearing_layer["phi_deg"]
    c_ii = bearing_layer["c_kPa"]
    A, B, D = calc_tcvn9362_abd(phi_ii)

    R_val = (m1_v * m2_v / ktc_v) * (A * b * gamma_below + B * df * gamma_above + D * c_ii)
    R_val = round(max(35.0, R_val), 1)
    # Cường độ tính đổi trừ trọng lượng trung bình khối bê tông móng + đất đắp (γ_tb = 20 kN/m³)
    R_net = round(max(20.0, R_val - 20.0 * df), 1)

    warnings: List[str] = []
    if df > total_depth:
        warnings.append(f"Chiều sâu chôn móng Df = {df:.2f} m lớn hơn chiều sâu hố khoan ({total_depth:.2f} m).")
    if bearing_layer["IL"] > 0.75 or bearing_layer["spt_N"] <= 4 or R_val < 95.0:
        warnings.append(
            f"Lớp đất đặt móng ({bearing_layer['layer_no']} — {bearing_layer['name']}) khá yếu "
            f"(R = {R_val:.1f} kPa, N₃₀ = {bearing_layer['spt_N']}). Cân nhắc chuyển sang Móng cọc ép."
        )

    memo_md = (
        f"**1. Lớp đất đặt đáy móng tại độ sâu $D_f = {df:.2f}\\text{{ m}}$:** "
        f"`{bearing_layer['layer_no']} — {bearing_layer['name']}` "
        f"($\\varphi_{{II}} = {phi_ii:.1f}^\\circ$, $c_{{II}} = {c_ii:.1f}\\text{{ kPa}}$, "
        f"$\\gamma_{{II}} = {gamma_below:.2f}\\text{{ kN/m}}^3$, $\\gamma_{{II}}' = {gamma_above:.2f}\\text{{ kN/m}}^3$, MNN = ${gwl:.2f}\\text{{ m}}$).\n\n"
        f"**2. Hệ số tra Bảng 14 — TCVN 9362:2012 theo $\\varphi_{{II}} = {phi_ii:.1f}^\\circ$:** "
        f"$A = {A:.2f}$, $B = {B:.2f}$, $D = {D:.2f}$.\n\n"
        f"**3. Cường độ tính toán đất nền $R$ (Công thức 15 — Mục 4.6.9 — TCVN 9362:2012):**\n"
        f"$$R = \\frac{{m_1 \\cdot m_2}}{{k_{{tc}}}}\\left(A \\cdot b \\cdot \\gamma_{{II}} + B \\cdot D_f \\cdot \\gamma_{{II}}' + D \\cdot c_{{II}}\\right) "
        f"= \\frac{{{m1_v:.2f} \\times {m2_v:.2f}}}{{{ktc_v:.2f}}}\\left({A:.2f} \\times {b:.2f} \\times {gamma_below:.2f} + {B:.2f} \\times {df:.2f} \\times {gamma_above:.2f} + {D:.2f} \\times {c_ii:.1f}\\right) = \\mathbf{{{R_val:.1f}\\text{{ kPa}}}}$$\n\n"
        f"**4. Cường độ tính đổi $R_{{net}}$ (Cường độ hữu ích sơ bộ đáy móng — Mục 4.6.7 TCVN 9362:2012):** "
        f"Từ điều kiện $p_{{tb}} = N^{{tc}}/F + \\gamma_{{tb}} \\cdot D_f \\le R$ với dung trọng trung bình khối BT móng + đất đắp $\\gamma_{{tb}} = 20.0\\text{{ kN/m}}^3$:\n"
        f"$$R_{{net}} = \\max(20.0,\\; R - \\gamma_{{tb}} \\cdot D_f) = {R_val:.1f} - 20.0 \\times {df:.2f} = \\mathbf{{{R_net:.1f}\\text{{ kPa}}}}$$"
    )

    return {
        "R_kPa": R_val,
        "R_net_kPa": R_net,
        "gamma_ii_above": gamma_above,
        "gamma_ii_below": gamma_below,
        "phi_ii": phi_ii,
        "c_ii": c_ii,
        "A": A,
        "B": B,
        "D": D,
        "bearing_layer": bearing_layer,
        "total_depth_m": total_depth,
        "warnings": warnings,
        "memo_md": memo_md,
    }


def _calc_cohesive_adhesion_alpha(cu_kPa: float) -> float:
    """Hệ số bám dính thành cọc đóng/ép α_p trong đất dính theo cường độ không thoát nước c_u (TCVN 10304 / AIJ)."""
    cu = max(0.0, float(cu_kPa))
    if cu <= 25.0:
        return 1.0
    if cu <= 75.0:
        return round(1.0 - 0.30 * (cu - 25.0) / 50.0, 3)
    if cu <= 200.0:
        return round(0.70 - 0.20 * (cu - 75.0) / 125.0, 3)
    return 0.50


def calc_pile_capacity_spt(
    layers: List[Dict[str, Any]],
    df_m: float,
    pile_len_m: float = 12.0,
    pile_sec_mm: int = 250,
    safety_factor: float = 2.5,
    pile_concrete_Rb_MPa: float = 14.5,
    importance_class: str | None = None,
    gamma_k: float | None = None,
    pile_rebar_Rsc_MPa: float = 350.0,
) -> Dict[str, Any]:
    """
    Tính sức chịu tải 1 cọc ép BTCT theo chỉ số SPT N30 (Phụ lục D / phương pháp AIJ — TCVN 10304:2025):
    - Đất cát: f_i = min(100, 10·N/3) kPa; q_b = min(15000, 300·N_p) kPa.
    - Đất dính: c_u = 6.25·N kPa; f_i = min(100, α_p·c_u) kPa; q_b = min(3000, 6·c_u = 37.5·N_p) kPa.
    - Bùn sét chảy (I_L > 1.0 hoặc Đất yếu có N <= 2): loại bỏ ma sát dương (f_i = 0) & cảnh báo ma sát âm.
    - Ngàm mũi cọc vào lớp chịu lực L_b < 5d: chiết giảm sức kháng mũi tuyến tính (tối thiểu 0.4).
    - Tích hợp hệ số tầm quan trọng γ_n của móng cọc (TCVN 10304:2025: C1=1.00, C2=1.15, C3=1.20).
    """
    norm = _normalize_layers(layers)
    if not norm:
        norm = _normalize_layers(DEFAULT_GEOTECH_LAYERS_SOFT)

    df = max(0.5, float(df_m))
    Lp = max(3.0, float(pile_len_m))
    z_tip = round(df + Lp, 3)
    a_m = max(0.15, float(pile_sec_mm) / 1000.0)
    A_b = a_m * a_m
    u_m = 4.0 * a_m

    gn_pile = float(PILE_IMPORTANCE_FACTORS.get(importance_class, 1.15)) if importance_class else 1.15
    if gamma_k is not None:
        fs_eff = round(max(1.4, float(gamma_k)) * gn_pile, 3)
        fs_formula_tex = f"\\gamma_k \\cdot \\gamma_n = {max(1.4, float(gamma_k)):.2f} \\times {gn_pile:.2f} = {fs_eff:.2f}"
    elif importance_class is not None:
        fs_eff = round(max(1.4, float(safety_factor)) * (gn_pile / 1.15), 3)
        fs_formula_tex = f"FS_0 \\cdot (\\gamma_n/1.15) = {max(1.4, float(safety_factor)):.2f} \\times ({gn_pile:.2f}/1.15) = {fs_eff:.2f}"
    else:
        fs_eff = max(1.4, float(safety_factor))
        fs_formula_tex = f"FS = {fs_eff:.2f}"

    total_depth = norm[-1]["z_bot_m"]
    detail_rows: List[Dict[str, Any]] = []
    q_skin_total = 0.0
    soft_mud_len = 0.0
    has_fill_above_mud = False

    def _eval_skin_layer(ly: Dict[str, Any]) -> Tuple[float, str, bool]:
        sandy = _is_sandy(ly["soil_type"], ly["name"])
        n_val = int(ly["spt_N"])
        is_mud = (not sandy) and (float(ly.get("IL", 0.5)) > 1.0 or (ly["soil_type"] == "Đất yếu" and n_val <= 2))
        if is_mud:
            return 0.0, "Bùn chảy (I_L>1 / N≤2): bỏ qua ma sát dương", True
        if sandy:
            f_v = min(100.0, round(10.0 * n_val / 3.0, 2)) if n_val > 0 else max(10.0, float(ly["c_kPa"]))
            return f_v, "min(100, 10·N/3) [Cát]", False
        cu_v = (6.25 * n_val) if n_val > 0 else max(8.0, float(ly["c_kPa"]))
        ap = _calc_cohesive_adhesion_alpha(cu_v)
        f_v = min(100.0, round(ap * cu_v, 2))
        return f_v, f"α_p({ap:.2f})·6.25·N [Đất dính]", False

    for ly in norm:
        seg_top = max(df, ly["z_top_m"])
        seg_bot = min(z_tip, ly["z_bot_m"])
        if seg_bot <= seg_top:
            continue
        seg_len = round(seg_bot - seg_top, 3)
        f_i, formula_txt, is_mud = _eval_skin_layer(ly)
        if is_mud:
            soft_mud_len += seg_len
            if ly["z_top_m"] > 0.2:
                has_fill_above_mud = True
        qs_i = round(u_m * f_i * seg_len, 1)
        q_skin_total += qs_i
        detail_rows.append(
            {
                "Lớp đất": f"{ly['layer_no']} — {ly['name']}",
                "Đoạn cọc qua lớp (m)": f"{seg_top:.2f} → {seg_bot:.2f} (l={seg_len:.2f}m)",
                "SPT N₃₀": ly["spt_N"],
                "Ma sát fᵢ (kPa)": f_i,
                "Công thức": formula_txt,
                "Q_thành,i (kN)": qs_i,
            }
        )

    if z_tip > total_depth:
        ly_last = norm[-1]
        rem_len = round(z_tip - max(df, total_depth), 3)
        if rem_len > 0:
            f_i, _, is_mud = _eval_skin_layer(ly_last)
            if is_mud:
                soft_mud_len += rem_len
            qs_i = round(u_m * f_i * rem_len, 1)
            q_skin_total += qs_i
            detail_rows.append(
                {
                    "Lớp đất": f"{ly_last['layer_no']} (ngoại suy)",
                    "Đoạn cọc qua lớp (m)": f"{max(df, total_depth):.2f} → {z_tip:.2f} (l={rem_len:.2f}m)",
                    "SPT N₃₀": ly_last["spt_N"],
                    "Ma sát fᵢ (kPa)": f_i,
                    "Công thức": "Ngoại suy lớp cuối",
                    "Q_thành,i (kN)": qs_i,
                }
            )

    tip_layer = norm[-1]
    for ly in norm:
        if ly["z_top_m"] <= z_tip <= ly["z_bot_m"]:
            tip_layer = ly
            break

    tip_sandy = _is_sandy(tip_layer["soil_type"], tip_layer["name"])
    n_tip = int(tip_layer["spt_N"])
    if tip_sandy:
        q_b_raw = min(15000.0, 300.0 * n_tip) if n_tip > 0 else 1500.0
        qb_note = "300·N_p (đất cát, cọc ép)"
    else:
        cu_tip = (6.25 * n_tip) if n_tip > 0 else max(15.0, float(tip_layer["c_kPa"]))
        q_b_raw = min(3000.0, round(6.0 * cu_tip, 1))
        qb_note = "6·c_u = 37.5·N_p (đất dính, cọc ép)"

    embed_m = round(max(0.0, z_tip - float(tip_layer["z_top_m"])), 2)
    min_embed_m = round(5.0 * a_m, 2)
    embed_factor = 1.0
    if float(tip_layer["z_top_m"]) > df and embed_m < min_embed_m:
        embed_factor = round(max(0.4, min(1.0, embed_m / max(min_embed_m, 1e-6))), 2)
    q_b = round(q_b_raw * embed_factor, 1)

    q_tip = round(q_b * A_b, 1)
    q_skin_total = round(q_skin_total, 1)
    R_cu = round(q_tip + q_skin_total, 1)
    P_soil = round(R_cu / fs_eff, 1)

    # Sức chịu tải vật liệu cọc BTCT vuông (4Ø14 cho cọc 200/250, 4Ø16 cho cọc 300), xét uốn dọc qua bùn dày
    ast_m2 = 8.04e-4 if pile_sec_mm >= 300 else 6.16e-4
    phi_buck = 0.85 if soft_mud_len >= 3.0 else 0.95
    P_mat = round(phi_buck * 0.85 * (pile_concrete_Rb_MPa * A_b * 1000.0 + float(pile_rebar_Rsc_MPa) * ast_m2 * 1000.0), 1)
    P_design = round(min(P_soil, P_mat), 1)

    warnings: List[str] = []
    if z_tip > total_depth:
        warnings.append(f"Mũi cọc (-{z_tip:.2f} m) vượt quá chiều sâu hố khoan ({total_depth:.2f} m) — đang ngoại suy theo lớp cuối.")
    if embed_factor < 1.0:
        warnings.append(
            f"Mũi cọc mới cắm sâu L_b = {embed_m:.2f} m < 5d = {min_embed_m:.2f} m vào lớp chịu lực "
            f"({tip_layer['layer_no']}) — đã chiết giảm sức kháng mũi hệ số {embed_factor:.2f}."
        )
    if soft_mud_len > 0.0:
        msg_mud = f"Cọc xuyên qua {soft_mud_len:.1f} m bùn sét chảy (I_L > 1.0): đã bỏ ma sát thành dương"
        if has_fill_above_mud:
            msg_mud += " — lưu ý kiểm tra thêm ma sát âm do lớp đất san lấp phía trên"
        warnings.append(msg_mud + ".")
    if n_tip < 15:
        warnings.append(f"Mũi cọc đang dừng ở lớp đất có SPT N₃₀ = {n_tip} (< 15). Nên tăng chiều dài cọc cắm sâu vào lớp đất tốt hơn.")

    embed_txt = f" (chiết giảm ngàm L_b={embed_m:.2f}m < 5d: ×{embed_factor:.2f})" if embed_factor < 1.0 else ""
    memo_md = (
        f"**1. Thông số cọc:** Cọc BTCT vuông `{pile_sec_mm}×{pile_sec_mm} mm` ($A_b = {A_b:.4f}\\text{{ m}}^2$, $u = {u_m:.2f}\\text{{ m}}$), "
        f"chiều dài $L_p = {Lp:.1f}\\text{{ m}}$, mũi cọc tại độ sâu `-{z_tip:.2f} m` trong `{tip_layer['layer_no']} — {tip_layer['name']}` ($N_p = {n_tip}$).\n\n"
        f"**2. Sức chịu tải cực hạn theo SPT (Phụ lục D / phương pháp AIJ — TCVN 10304:2025):**\n"
        f"- Sức kháng mũi: $Q_{{mũi}} = q_b \\cdot A_b = {q_b:,.1f} \\times {A_b:.4f} = \\mathbf{{{q_tip:.1f}\\text{{ kN}}}}$ (*{qb_note}*{embed_txt}).\n"
        f"- Ma sát thành bên: $Q_{{thành}} = u \\sum f_i l_i = \\mathbf{{{q_skin_total:.1f}\\text{{ kN}}}}$ *(đã loại bỏ ma sát dương tầng bùn chảy)*.\n"
        f"- Sức chịu tải cực hạn: $R_{{c,u}} = Q_{{mũi}} + Q_{{thành}} = \\mathbf{{{R_cu:.1f}\\text{{ kN}}}}$.\n\n"
        f"**3. Sức chịu tải thiết kế 1 cọc (TCVN 10304:2025 — $\\gamma_n = {gn_pile:.2f}$):**\n"
        f"- Theo đất nền ($FS_{{eff}} = {fs_formula_tex}$): $P_{{đất}} = R_{{c,u}} / FS_{{eff}} = \\mathbf{{{P_soil:.1f}\\text{{ kN}}}}$.\n"
        f"- Theo vật liệu cọc ($\\varphi = {phi_buck:.2f}, \\gamma_{{cb}} = 0.85, R_{{sc}} = {pile_rebar_Rsc_MPa:.0f}\\text{{ MPa}}$): $P_{{vl}} \\approx \\mathbf{{{P_mat:.1f}\\text{{ kN}}}}$.\n"
        f"- **Giá trị đồng bộ tính móng:** $P_{{tk}} = \\min(P_{{đất}}, P_{{vl}}) = \\mathbf{{{P_design:.1f}\\text{{ kN}}}}$.\n"
    )

    return {
        "Q_tip_kN": q_tip,
        "Q_skin_kN": q_skin_total,
        "R_cu_kN": R_cu,
        "P_soil_kN": P_soil,
        "P_mat_kN": P_mat,
        "P_design_kN": P_design,
        "tip_layer": tip_layer,
        "tip_depth_m": z_tip,
        "detail_rows": detail_rows,
        "warnings": warnings,
        "memo_md": memo_md,
        "gamma_n_pile": gn_pile,
        "eff_safety_factor": fs_eff,
        "embed_depth_m": embed_m,
        "embed_factor": embed_factor,
    }



def _strip_accents_key(text: str) -> str:
    s = unicodedata.normalize("NFD", str(text).lower())
    s = "".join(ch for ch in s if unicodedata.category(ch) != "Mn")
    return "".join(ch for ch in s if ch.isalnum())


def parse_geotech_upload(file_bytes: bytes, filename: str) -> List[Dict[str, Any]]:
    """Đọc file hồ sơ địa chất ngoài (.xlsx, .xls, .csv, .json) thành danh sách lớp đất chuẩn hóa."""
    fname = filename.lower()
    if fname.endswith(".json"):
        raw = json.loads(file_bytes.decode("utf-8-sig"))
        rows = raw.get("soil_layers", raw.get("layers", raw)) if isinstance(raw, dict) else raw
        if not isinstance(rows, list):
            raise ValueError("File JSON phải chứa danh sách các lớp đất (list) hoặc khóa 'soil_layers'.")
        df = pd.DataFrame(rows)
    elif fname.endswith(".csv"):
        try:
            df = pd.read_csv(io.BytesIO(file_bytes), encoding="utf-8-sig")
        except Exception:
            df = pd.read_csv(io.BytesIO(file_bytes), encoding="latin1")
    elif fname.endswith((".xlsx", ".xls")):
        df = pd.read_excel(io.BytesIO(file_bytes))
    else:
        raise ValueError("Định dạng chưa hỗ trợ. Vui lòng dùng file .xlsx, .csv hoặc .json.")

    if df.empty:
        raise ValueError("File hồ sơ địa chất không có dữ liệu lớp đất.")

    col_aliases = {
        "layer_no": ("layerno", "lop", "lopdat", "stt", "kyhieu", "layer"),
        "name": ("name", "tendat", "tenlop", "mota", "tenvatrangthai", "description", "soilname"),
        "soil_type": ("soiltype", "loaidat", "nhomdat", "group", "type"),
        "thickness_m": ("thicknessm", "thickness", "chieuday", "beday", "day", "hm", "h", "chieudaym"),
        "gamma_kN_m3": ("gammaknm3", "gamma", "dungtrong", "gammakn", "unitweight", "gammatn"),
        "phi_deg": ("phideg", "phi", "gocmasat", "masat", "gocchiu", "friction"),
        "c_kPa": ("ckpa", "c", "lucdinh", "cohesion", "ckn"),
        "e_void": ("evoid", "e", "hesorong", "voidratio"),
        "IL": ("il", "doset", "b", "liquidityindex"),
        "E0_MPa": ("e0mpa", "e0", "modun", "modunbiendang", "esmpa"),
        "spt_N": ("sptn", "spt", "n30", "n", "chisospt", "buaspt"),
    }

    norm_cols = {_strip_accents_key(c): c for c in df.columns}
    mapped: Dict[str, Any] = {}
    for target, aliases in col_aliases.items():
        for a in aliases:
            if a in norm_cols:
                mapped[target] = norm_cols[a]
                break
        if target not in mapped:
            for k_norm, orig_c in norm_cols.items():
                if any(a in k_norm for a in aliases if len(a) >= 3):
                    mapped[target] = orig_c
                    break

    def _f(row: Any, key: str, default: float) -> float:
        col = mapped.get(key)
        if col is None or pd.isna(row[col]):
            return default
        val = str(row[col]).strip().replace(",", ".")
        return float(val)

    layers: List[Dict[str, Any]] = []
    for idx, row in df.iterrows():
        h_val = _f(row, "thickness_m", 0.0)
        if h_val <= 0.0:
            continue
        lno = str(row[mapped["layer_no"]]).strip() if mapped.get("layer_no") and pd.notna(row[mapped["layer_no"]]) else f"Lớp {idx + 1}"
        lname = str(row[mapped["name"]]).strip() if mapped.get("name") and pd.notna(row[mapped["name"]]) else f"Lớp đất {idx + 1}"
        ltype = str(row[mapped["soil_type"]]).strip() if mapped.get("soil_type") and pd.notna(row[mapped["soil_type"]]) else ("Cát" if _is_sandy("", lname) else "Sét / Á sét")
        layers.append(
            {
                "layer_no": lno,
                "name": lname,
                "soil_type": ltype,
                "thickness_m": round(h_val, 3),
                "gamma_kN_m3": round(_f(row, "gamma_kN_m3", 18.5), 2),
                "phi_deg": round(_f(row, "phi_deg", 14.0), 1),
                "c_kPa": round(_f(row, "c_kPa", 15.0), 1),
                "e_void": round(_f(row, "e_void", 0.80), 2),
                "IL": round(_f(row, "IL", 0.50), 2),
                "E0_MPa": round(_f(row, "E0_MPa", 10.0), 1),
                "spt_N": max(0, int(round(_f(row, "spt_N", 8.0)))),
            }
        )

    if not layers:
        raise ValueError("Không đọc được lớp đất hợp lệ nào (kiểm tra cột Chiều dày h > 0).")
    return layers


def build_geotech_template_df() -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "Lớp": r["layer_no"],
                "Tên đất & Trạng thái": r["name"],
                "Loại đất": r["soil_type"],
                "Chiều dày h (m)": r["thickness_m"],
                "Dung trọng γ (kN/m³)": r["gamma_kN_m3"],
                "Góc ma sát φ (độ)": r["phi_deg"],
                "Lực dính c (kPa)": r["c_kPa"],
                "Hệ số rỗng e": r["e_void"],
                "Độ sệt IL": r["IL"],
                "Mô-đun E0 (MPa)": r["E0_MPa"],
                "SPT N30": r["spt_N"],
            }
            for r in DEFAULT_GEOTECH_LAYERS_GOOD
        ]
    )


def build_geotech_template_csv() -> bytes:
    return build_geotech_template_df().to_csv(index=False).encode("utf-8-sig")


def build_geotech_template_xlsx() -> bytes:
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        build_geotech_template_df().to_excel(writer, index=False, sheet_name="HoSoDiaChat")
    return buf.getvalue()
