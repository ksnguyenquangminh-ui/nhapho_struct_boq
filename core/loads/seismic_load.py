"""
Tính toán Tải trọng Động đất (TCVN 9386:2012), Phân tích Dao động riêng 3D (Modal Eigenvalue),
Tâm khối lượng (CM) – Tâm cứng (CR), Kiểm tra lệch tầng d_r*nu, Hiệu ứng bậc 2 P-Delta (theta)
và Kiểm tra Kháng chấn theo năng lực DCM (Cột khỏe – Dầm yếu, nu_d <= 0.65).
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

from models.project_model import ProjectInfo

G_ACCEL = 9.81

# Phụ lục H — TCVN 9386:2012: Gia tốc nền tham chiếu a_gR (theo đơn vị g) các địa bàn phổ biến
SEISMIC_REGION_PRESETS: Dict[str, Dict[str, Any]] = {
    "TP. Hồ Chí Minh (Nội thành, Tân Phú, Thủ Đức)": {"agR_g": 0.0806, "zone_note": "Vùng động đất trung bình yếu (I ≈ VI–VII)"},
    "TP. Hồ Chí Minh (Cần Giờ, Nhà Bè)": {"agR_g": 0.0725, "zone_note": "Vùng động đất yếu–TB (nền đất yếu D/E)"},
    "Hà Nội (Nội thành: Hoàn Kiếm, Ba Đình, Cầu Giấy, Đống Đa)": {"agR_g": 0.0977, "zone_note": "Vùng động đất trung bình (I ≈ VII)"},
    "Hà Nội (Đông Anh, Sóc Sơn, Ba Vì)": {"agR_g": 0.1140, "zone_note": "Đới đứt gãy sông Hồng — động đất đáng kể"},
    "Đà Nẵng (Hải Châu, Thanh Khê, Sơn Trà)": {"agR_g": 0.0680, "zone_note": "Vùng động đất yếu (I ≈ VI)"},
    "Hải Phòng (Hồng Bàng, Ngô Quyền, Kiến An)": {"agR_g": 0.0950, "zone_note": "Vùng động đất trung bình (I ≈ VII)"},
    "Cần Thơ (Ninh Kiều, Cái Răng)": {"agR_g": 0.0450, "zone_note": "Vùng động đất rất yếu (chú ý nền đất yếu D/E)"},
    "Bình Dương (Thủ Dầu Một, Dĩ An, Thuận An)": {"agR_g": 0.0780, "zone_note": "Vùng động đất yếu–TB (I ≈ VI–VII)"},
    "Đồng Nai (Biên Hòa, Long Thành)": {"agR_g": 0.0820, "zone_note": "Vùng động đất yếu–TB (I ≈ VI–VII)"},
    "Bà Rịa – Vũng Tàu (TP. Vũng Tàu, Bà Rịa)": {"agR_g": 0.0860, "zone_note": "Vùng động đất trung bình yếu"},
    "Khánh Hòa (TP. Nha Trang)": {"agR_g": 0.0785, "zone_note": "Vùng động đất yếu–TB"},
    "Lâm Đồng (TP. Đà Lạt, Bảo Lộc)": {"agR_g": 0.0810, "zone_note": "Vùng động đất yếu–TB"},
    "Thừa Thiên Huế (TP. Huế)": {"agR_g": 0.0640, "zone_note": "Vùng động đất yếu"},
    "Quảng Ninh (Hạ Long, Cẩm Phả, Móng Cái)": {"agR_g": 0.1050, "zone_note": "Vùng động đất trung bình"},
    "Thanh Hóa (TP. Thanh Hóa)": {"agR_g": 0.0890, "zone_note": "Vùng động đất trung bình"},
    "Nghệ An (TP. Vinh)": {"agR_g": 0.0920, "zone_note": "Vùng động đất trung bình"},
    "Đắk Lắk (TP. Buôn Ma Thuột)": {"agR_g": 0.0650, "zone_note": "Vùng động đất yếu"},
    "Lào Cai (TP. Lào Cai, Sa Pa)": {"agR_g": 0.1550, "zone_note": "Vùng động đất mạnh (I ≈ VIII)"},
    "Sơn La (TP. Sơn La, Mộc Châu)": {"agR_g": 0.1780, "zone_note": "Vùng động đất mạnh (I ≈ VIII)"},
    "Điện Biên (TP. Điện Biên Phủ, Tuần Giáo)": {"agR_g": 0.2150, "zone_note": "Vùng động đất rất mạnh (I ≈ VIII–IX)"},
    "Lai Châu (TP. Lai Châu)": {"agR_g": 0.1950, "zone_note": "Vùng động đất mạnh (I ≈ VIII)"},
    "Tùy chỉnh (nhập trực tiếp a_gR theo Phụ lục H)": {"agR_g": 0.0806, "zone_note": "Nhập trực tiếp a_gR (g) theo địa điểm cụ thể"},
}

# Bảng 3.2 — TCVN 9386:2012 (Phổ phản ứng đàn hồi Loại 1)
SEISMIC_GROUND_PARAMS: Dict[str, Dict[str, Any]] = {
    "A": {
        "S": 1.00, "TB": 0.15, "TC": 0.40, "TD": 2.00,
        "desc": "Đá hoặc nền dạng đá (vs,30 > 800 m/s)",
    },
    "B": {
        "S": 1.20, "TB": 0.15, "TC": 0.50, "TD": 2.00,
        "desc": "Cát rất chặt, sỏi cuội hoặc sét rất cứng (360 < vs,30 ≤ 800 m/s, N_SPT > 50)",
    },
    "C": {
        "S": 1.15, "TB": 0.20, "TC": 0.60, "TD": 2.00,
        "desc": "Cát chặt vừa/chặt, sét cứng/dẻo cứng dày (180 < vs,30 ≤ 360 m/s, N_SPT = 15–50)",
    },
    "D": {
        "S": 1.35, "TB": 0.20, "TC": 0.80, "TD": 2.00,
        "desc": "Đất rời đến chặt vừa, đất dính mềm đến dẻo mềm (vs,30 < 180 m/s, N_SPT < 15)",
    },
    "E": {
        "S": 1.40, "TB": 0.15, "TC": 0.50, "TD": 2.00,
        "desc": "Lớp đất yếu bề mặt (C/D dày 5–20 m) nằm trực tiếp trên đá cứng (loại A)",
    },
}

# Bảng 4.3 — TCVN 9386:2012: Hệ số tầm quan trọng gamma_I
SEISMIC_IMPORTANCE_CLASSES: Dict[str, Dict[str, Any]] = {
    "I": {"gamma_I": 0.80, "label": "Cấp I (γ_I = 0.80) — Công trình ít quan trọng / nhà tạm"},
    "II": {"gamma_I": 1.00, "label": "Cấp II (γ_I = 1.00) — Nhà ở dân dụng, nhà phố phổ thông"},
    "III": {"gamma_I": 1.20, "label": "Cấp III (γ_I = 1.20) — Công trình tập trung đông người, trường học"},
    "IV": {"gamma_I": 1.40, "label": "Cấp IV (γ_I = 1.40) — Công trình thiết yếu (bệnh viện, cứu hỏa)"},
}

# Bảng 5.1 — TCVN 9386:2012: Cấp dẻo kết cấu & hệ số ứng xử q gợi ý cho khung BTCT
SEISMIC_DUCTILITY_CLASSES: Dict[str, Dict[str, Any]] = {
    "DCL": {
        "q_default": 1.5,
        "q_range": (1.5, 1.5),
        "desc": "Cấp dẻo thấp (DCL — q = 1.5): Không yêu cầu cấu tạo kháng chấn đặc biệt, phù hợp vùng động đất yếu (a_g·S ≤ 0.08g).",
    },
    "DCM": {
        "q_default": 3.0,
        "q_range": (2.0, 3.9),
        "desc": "Cấp dẻo trung bình (DCM — q = 3.0..3.9): Khung BTCT nhà phố nhiều tầng có kiểm soát Cột khỏe–Dầm yếu, ν_d ≤ 0.65 & thắt đai vùng tới hạn.",
    },
}


@dataclass
class StorySeismicLoad:
    story_name: str
    level_idx: int
    elevation_m: float
    mass_t: float                 # Khối lượng hữu hiệu m_i = (G_k + psi_Ei * Q_k) / g (tấn)
    weight_kN: float              # Trọng lượng hữu hiệu W_i = m_i * g (kN)
    dead_k_kN: float
    live_k_kN: float
    psi_Ei: float
    force_kN: float               # Lực ngang động đất tầng F_i (kN)
    story_shear_kN: float         # Lực cắt tầng V_i cộng dồn từ mái xuống (kN)
    accidental_torsion_kNm: float # Mô-men xoắn ngẫu nhiên M_zi = F_i * e_ai (kNm)
    mode_shape_val: float = 0.0   # Tỷ lệ dạng dao động (z_i hoặc phi_1i)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class SeismicDirectionResult:
    direction: str
    region_key: str
    agR_g: float
    gamma_I: float
    ag_g: float
    ag_m_s2: float
    ground_type: str
    S: float
    TB: float
    TC: float
    TD: float
    ductility_class: str
    q_factor: float
    seismic_level: str            # "Rất yếu (miễn tính)" | "Yếu (có thể DCL)" | "Trung bình/Mạnh (nên DCM)"
    T1_emp_s: float
    T1_used_s: float
    T1_source: str
    Sd_T1_m_s2: float
    Sd_T1_g: float
    Se_T1_g: float
    lambda_factor: float
    total_mass_t: float
    total_weight_kN: float
    base_shear_Fb_kN: float
    base_shear_ratio_pct: float   # F_b / W_tot (%)
    eccentricity_m: float
    story_rows: List[StorySeismicLoad] = field(default_factory=list)
    semi_basement_row: Optional[StorySeismicLoad] = None

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        return d


def suggest_ground_type_from_soil(info: ProjectInfo) -> Tuple[str, str]:
    """Tự động gợi ý loại nền đất A–E (Bảng 3.1 TCVN 9386:2012) từ dữ liệu địa chất Bước 1."""
    soil = getattr(info, "soil", None)
    if soil is None:
        return "C", "Mặc định nền đất loại C (đất chặt vừa / sét dẻo cứng phổ biến đô thị)."
    layers = list(getattr(soil, "soil_layers", None) or [])
    if layers:
        spts = [float(ly.get("spt_N", 12) or 12) for ly in layers[:4]]
        avg_n = sum(spts) / max(len(spts), 1)
        if avg_n >= 50:
            return "B", f"Địa chất Bước 1 có SPT TB ≈ {avg_n:.0f} (≥ 50) → gợi ý nền đất loại B."
        if avg_n >= 15:
            return "C", f"Địa chất Bước 1 có SPT TB ≈ {avg_n:.0f} (15–50) → gợi ý nền đất loại C."
        return "D", f"Địa chất Bước 1 có SPT TB ≈ {avg_n:.0f} (< 15) → gợi ý nền đất loại D (đất yếu/mềm)."
    pkey = str(getattr(soil, "soil_preset_key", "") or "").upper()
    r0 = float(getattr(soil, "soil_bearing_R0_kPa", 120.0) or 120.0)
    if "YEU" in pkey or "BUN" in pkey or "DEO_MEM" in pkey or r0 < 130.0:
        return "D", f"Địa chất Bước 1 (R₀ = {r0:.0f} kPa, {pkey or 'đất mềm'}) → gợi ý nền đất loại D."
    if r0 >= 240.0 or "CHAT" in pkey:
        return "B", f"Địa chất Bước 1 (R₀ = {r0:.0f} kPa, đất tốt/chặt) → gợi ý nền đất loại B."
    return "C", f"Địa chất Bước 1 (R₀ = {r0:.0f} kPa) → gợi ý nền đất loại C."


def match_region_from_location(location_str: str) -> str:
    """Tìm địa bàn động đất gần nhất theo chuỗi địa điểm công trình Bước 1."""
    loc = str(location_str or "").lower()
    mapping = [
        ("hồ chí minh", "TP. Hồ Chí Minh (Nội thành, Tân Phú, Thủ Đức)"),
        ("hcm", "TP. Hồ Chí Minh (Nội thành, Tân Phú, Thủ Đức)"),
        ("tphcm", "TP. Hồ Chí Minh (Nội thành, Tân Phú, Thủ Đức)"),
        ("hà nội", "Hà Nội (Nội thành: Hoàn Kiếm, Ba Đình, Cầu Giấy, Đống Đa)"),
        ("đà nẵng", "Đà Nẵng (Hải Châu, Thanh Khê, Sơn Trà)"),
        ("hải phòng", "Hải Phòng (Hồng Bàng, Ngô Quyền, Kiến An)"),
        ("cần thơ", "Cần Thơ (Ninh Kiều, Cái Răng)"),
        ("bình dương", "Bình Dương (Thủ Dầu Một, Dĩ An, Thuận An)"),
        ("đồng nai", "Đồng Nai (Biên Hòa, Long Thành)"),
        ("vũng tàu", "Bà Rịa – Vũng Tàu (TP. Vũng Tàu, Bà Rịa)"),
        ("nha trang", "Khánh Hòa (TP. Nha Trang)"),
        ("đà lạt", "Lâm Đồng (TP. Đà Lạt, Bảo Lộc)"),
        ("huế", "Thừa Thiên Huế (TP. Huế)"),
        ("quảng ninh", "Quảng Ninh (Hạ Long, Cẩm Phả, Móng Cái)"),
        ("điện biên", "Điện Biên (TP. Điện Biên Phủ, Tuần Giáo)"),
        ("sơn la", "Sơn La (TP. Sơn La, Mộc Châu)"),
        ("lai châu", "Lai Châu (TP. Lai Châu)"),
        ("lào cai", "Lào Cai (TP. Lào Cai, Sa Pa)"),
    ]
    for kw, key in mapping:
        if kw in loc:
            return key
    return "TP. Hồ Chí Minh (Nội thành, Tân Phú, Thủ Đức)"


def calc_elastic_spectrum_Se(T_s: float, ag_m_s2: float, ground_type: str = "C", eta: float = 1.0) -> float:
    """Phổ phản ứng đàn hồi ngang S_e(T) (m/s²) theo Mục 3.2.2.2 — TCVN 9386:2012."""
    gp = SEISMIC_GROUND_PARAMS.get(str(ground_type).upper(), SEISMIC_GROUND_PARAMS["C"])
    S, TB, TC, TD = gp["S"], gp["TB"], gp["TC"], gp["TD"]
    T = max(0.0, float(T_s))
    if T <= TB:
        return ag_m_s2 * S * (1.0 + (T / TB) * (eta * 2.5 - 1.0))
    if T <= TC:
        return ag_m_s2 * S * eta * 2.5
    if T <= TD:
        return ag_m_s2 * S * eta * 2.5 * (TC / T)
    return ag_m_s2 * S * eta * 2.5 * (TC * TD / max(T * T, 1e-6))


def calc_design_spectrum_Sd(
    T_s: float,
    ag_m_s2: float,
    ground_type: str = "C",
    q_factor: float = 3.0,
    beta: float = 0.20,
) -> float:
    """Phổ phản ứng thiết kế S_d(T) (m/s²) theo Mục 3.2.2.5 — TCVN 9386:2012."""
    gp = SEISMIC_GROUND_PARAMS.get(str(ground_type).upper(), SEISMIC_GROUND_PARAMS["C"])
    S, TB, TC, TD = gp["S"], gp["TB"], gp["TC"], gp["TD"]
    q = max(1.0, float(q_factor))
    T = max(0.0, float(T_s))
    floor_val = beta * ag_m_s2
    if T <= TB:
        val = ag_m_s2 * S * (2.0 / 3.0 + (T / TB) * (2.5 / q - 2.0 / 3.0))
        return max(val, 0.0)
    if T <= TC:
        return ag_m_s2 * S * (2.5 / q)
    if T <= TD:
        val = ag_m_s2 * S * (2.5 / q) * (TC / T)
        return max(val, floor_val)
    val = ag_m_s2 * S * (2.5 / q) * (TC * TD / max(T * T, 1e-6))
    return max(val, floor_val)


def build_spectrum_curve(
    ag_m_s2: float,
    ground_type: str = "C",
    q_factor: float = 3.0,
    T_max: float = 2.5,
    n_pts: int = 120,
) -> Tuple[List[float], List[float], List[float]]:
    """Trả về (T_list, Se_g_list, Sd_g_list) phục vụ vẽ biểu đồ phổ phản ứng TCVN 9386:2012."""
    gp = SEISMIC_GROUND_PARAMS.get(str(ground_type).upper(), SEISMIC_GROUND_PARAMS["C"])
    pts = sorted(set([0.0, gp["TB"], gp["TC"], gp["TD"]] + [round(i * T_max / n_pts, 4) for i in range(n_pts + 1)]))
    pts = [t for t in pts if 0.0 <= t <= T_max + 1e-9]
    se_g = [round(calc_elastic_spectrum_Se(t, ag_m_s2, ground_type) / G_ACCEL, 5) for t in pts]
    sd_g = [round(calc_design_spectrum_Sd(t, ag_m_s2, ground_type, q_factor) / G_ACCEL, 5) for t in pts]
    return pts, se_g, sd_g


def calc_seismic_story_masses(
    info: ProjectInfo,
    finishing_layers: Optional[List[Any]] = None,
    lt_report: Any = None,
) -> Tuple[List[Dict[str, Any]], Optional[Dict[str, Any]]]:
    """
    Tính khối lượng hữu hiệu tham gia động đất từng tầng m_i = (G_k,i + psi_Ei * Q_k,i) / g
    đồng bộ 100% từ Báo cáo Truyền tải 4 cấp Bước 2 (TCVN 9386:2012 §4.2.4).
    """
    from core.analysis.load_transfer import build_full_load_transfer_report

    rep = lt_report if lt_report is not None else build_full_load_transfer_report(info, finishing_layers=finishing_layers)
    eq = getattr(info, "seismic", None)
    psi_2 = float(getattr(eq, "psi_2", 0.30) if eq is not None else 0.30)
    phi_mid = float(getattr(eq, "phi_eq", 0.80) if eq is not None else 0.80)

    n_st = len(info.stories)
    dead_by_s: Dict[int, float] = {i: 0.0 for i in range(n_st)}
    live_by_s: Dict[int, float] = {i: 0.0 for i in range(n_st)}

    for item in getattr(rep, "column_story_items", []) or []:
        si = int(getattr(item, "story_index", -1))
        if 0 <= si < n_st:
            dead_by_s[si] += max(0.0, float(getattr(item, "story_dead_std_kN", 0.0) or 0.0))
            live_by_s[si] += max(0.0, float(getattr(item, "story_live_std_kN", 0.0) or 0.0))

    above_g = float(info.get_basement_above_ground_m()) if hasattr(info, "get_basement_above_ground_m") else 0.0
    elev = round(above_g, 3)
    rows: List[Dict[str, Any]] = []
    for s_idx, st_cfg in enumerate(info.stories):
        elev = round(elev + float(st_cfg.height_m), 3)
        is_top = (s_idx == n_st - 1) or bool(getattr(st_cfg, "is_roof", False))
        # TCVN 9386:2012 Bảng 4.2: tầng mái phi = 1.0; các tầng dưới có công năng tương quan phi = 0.8 (hoặc 0.5)
        phi_use = 1.0 if is_top else phi_mid
        psi_ei = round(phi_use * psi_2, 3)
        gk = round(dead_by_s.get(s_idx, 0.0), 2)
        qk = round(live_by_s.get(s_idx, 0.0), 2)
        # Fallback tối thiểu nếu báo cáo rỗng
        if gk <= 1e-3:
            area_fp = float(info.grid.total_width_m * info.grid.total_length_m)
            gk = round(7.5 * area_fp, 2)
            qk = round(1.5 * area_fp, 2)
        w_kN = round(gk + psi_ei * qk, 2)
        m_t = round(w_kN / G_ACCEL, 3)
        rows.append(
            {
                "story_index": s_idx,
                "level_idx": s_idx + 1,
                "story_name": st_cfg.name,
                "elevation_m": elev,
                "dead_k_kN": gk,
                "live_k_kN": qk,
                "psi_Ei": psi_ei,
                "weight_kN": w_kN,
                "mass_t": m_t,
            }
        )

    semi_bm: Optional[Dict[str, Any]] = None
    if above_g > 0.05:
        # Phần nổi Bán hầm tại cốt nắp hầm ±0.00 (cao độ above_g trên mặt đất tự nhiên)
        tot_t1 = float(getattr(rep, "total_at_t1_cols_std_kN", 0.0) or 0.0)
        tot_fnd = float(getattr(rep, "total_at_foundations_std_kN", 0.0) or 0.0)
        extra_sub = max(0.0, tot_fnd - tot_t1)
        if extra_sub > 1.0:
            # Lấy phần khối lượng sàn nắp hầm + 50% phần nổi vách/cột hầm
            frac_above = min(0.75, max(0.25, above_g / max(float(getattr(info.basement, "clear_height_m", 2.4) or 2.4), 1.5)))
            gk0 = round(extra_sub * frac_above, 2)
            w0 = gk0
            semi_bm = {
                "story_index": -1,
                "level_idx": 0,
                "story_name": "Nắp Bán hầm (±0.00)",
                "elevation_m": round(above_g, 3),
                "dead_k_kN": gk0,
                "live_k_kN": 0.0,
                "psi_Ei": 0.0,
                "weight_kN": w0,
                "mass_t": round(w0 / G_ACCEL, 3),
            }
    return rows, semi_bm


def calc_seismic_loads_by_story(
    info: ProjectInfo,
    direction: str = "X",
    finishing_layers: Optional[List[Any]] = None,
    lt_report: Any = None,
    T1_override_s: Optional[float] = None,
    mode_shape_override: Optional[List[float]] = None,
) -> SeismicDirectionResult:
    """
    Tính lực ngang động đất từng tầng theo phương pháp Lực ngang tương đương (TCVN 9386:2012 §4.3.3.2),
    có hỗ trợ truyền trực tiếp chu kỳ T1 và dạng dao động cơ bản từ Bộ giải Modal 3D.
    """
    dir_u = "X" if str(direction).upper() == "X" else "Y"
    eq = getattr(info, "seismic", None)

    region_key = str(getattr(eq, "region_key", "TP. Hồ Chí Minh (Nội thành, Tân Phú, Thủ Đức)") if eq else "TP. Hồ Chí Minh (Nội thành, Tân Phú, Thủ Đức)")
    agR_g = max(0.0, float(getattr(eq, "agR_g", 0.0806) if eq else 0.0806))
    ground_type = str(getattr(eq, "ground_type", "C") if eq else "C").upper()
    if ground_type not in SEISMIC_GROUND_PARAMS:
        ground_type = "C"
    imp_cls = str(getattr(eq, "importance_class_eq", "II") if eq else "II").upper()
    if imp_cls not in SEISMIC_IMPORTANCE_CLASSES:
        imp_cls = "II"
    gamma_I = float(SEISMIC_IMPORTANCE_CLASSES[imp_cls]["gamma_I"])
    duct_cls = str(getattr(eq, "ductility_class", "DCM") if eq else "DCM").upper()
    if duct_cls not in SEISMIC_DUCTILITY_CLASSES:
        duct_cls = "DCM"
    q_factor = max(1.0, float(getattr(eq, "behavior_factor_q", 3.0) if eq else 3.0))
    if duct_cls == "DCL":
        q_factor = min(q_factor, 1.5)
    ecc_ratio = max(0.0, float(getattr(eq, "eccentricity_ratio", 0.05) if eq else 0.05))

    gp = SEISMIC_GROUND_PARAMS[ground_type]
    S, TB, TC, TD = gp["S"], gp["TB"], gp["TC"], gp["TD"]
    ag_g = round(gamma_I * agR_g, 5)
    ag_m_s2 = round(ag_g * G_ACCEL, 5)
    ag_S_g = ag_g * S

    if ag_S_g <= 0.04:
        seis_lvl = "Rất yếu (a_g·S ≤ 0.04g — miễn thiết kế kháng chấn theo §3.2.1)"
    elif ag_S_g <= 0.08:
        seis_lvl = "Động đất yếu (0.04g < a_g·S ≤ 0.08g — áp dụng DCL hoặc DCM)"
    else:
        seis_lvl = "Động đất trung bình/mạnh (a_g·S > 0.08g — khuyến nghị DCM)"

    above_g = float(info.get_basement_above_ground_m()) if hasattr(info, "get_basement_above_ground_m") else 0.0
    H_tot = max(2.5, float(info.total_height_m) + above_g)

    # C_t = 0.075 cho khung BTCT không gian; C_t = 0.050 nếu có lõi vách BTCT (TCVN 9386:2012 §4.3.3.2.2)
    _ev = getattr(info, "elevator", None)
    _has_core = bool(_ev is not None and getattr(_ev, "enabled", False) and str(getattr(_ev, "shaft_type", "")) == "vach_btct")
    Ct = 0.050 if _has_core else 0.075
    T1_emp = round(Ct * (H_tot ** 0.75), 4)

    if T1_override_s is not None and float(T1_override_s) > 0.02:
        # Thiên an toàn: khống chế T1_Modal không vượt quá 1.25 * T1_emp để tránh giảm quá mức lực cắt đáy
        t_mod = float(T1_override_s)
        T1_used = round(min(t_mod, 1.25 * T1_emp), 4)
        T1_src = (
            f"Modal 3D (T₁={t_mod:.3f}s, khống chế ≤ 1.25·T₁,emp={1.25 * T1_emp:.3f}s)"
            if t_mod > 1.25 * T1_emp
            else f"Modal 3D (T₁={t_mod:.3f}s)"
        )
    else:
        T1_used = T1_emp
        T1_src = f"Kinh nghiệm TCVN 9386 §4.3.3.2 (C_t={Ct}·H^0.75)"

    Sd_val = calc_design_spectrum_Sd(T1_used, ag_m_s2, ground_type, q_factor)
    Se_val = calc_elastic_spectrum_Se(T1_used, ag_m_s2, ground_type)

    n_st = len(info.stories)
    lam = 0.85 if (n_st > 2 and T1_used <= 2.0 * TC) else 1.00

    mass_rows, semi_bm = calc_seismic_story_masses(info, finishing_layers=finishing_layers, lt_report=lt_report)
    all_nodes = ([semi_bm] if semi_bm is not None else []) + mass_rows

    tot_m = sum(r["mass_t"] for r in all_nodes)
    tot_w = sum(r["weight_kN"] for r in all_nodes)
    Fb = round(Sd_val * tot_m * lam, 2)
    fb_ratio = round((Fb / max(tot_w, 1e-6)) * 100.0, 2)

    # Bề rộng công trình vuông góc với phương động đất (để tính độ lệch tâm ngẫu nhiên e_ai = 0.05 * L_i)
    L_perp = float(info.grid.total_length_m if dir_u == "X" else info.grid.total_width_m)
    e_acc = round(ecc_ratio * L_perp, 3)

    # Hệ số phân phối lực ngang s_i * m_i (mặc định s_i = z_i, hoặc dạng dao động Modal nếu truyền vào)
    use_mode_shape = (
        mode_shape_override is not None
        and len(mode_shape_override) == len(mass_rows)
        and sum(abs(v) for v in mode_shape_override) > 1e-6
    )
    shapes: List[float] = []
    if semi_bm is not None:
        shapes.append(float(semi_bm["elevation_m"]))
    if use_mode_shape:
        max_phi = max(abs(float(v)) for v in mode_shape_override) or 1.0
        for idx_r, r in enumerate(mass_rows):
            # Kết hợp chuẩn hóa tỷ lệ dạng dao động (giữ không âm cho mode 1)
            shapes.append(max(0.05, abs(float(mode_shape_override[idx_r])) / max_phi) * H_tot)
    else:
        for r in mass_rows:
            shapes.append(float(r["elevation_m"]))

    denom_sm = sum(shapes[i] * all_nodes[i]["mass_t"] for i in range(len(all_nodes)))
    forces = [
        round(Fb * (shapes[i] * all_nodes[i]["mass_t"]) / max(denom_sm, 1e-6), 2)
        for i in range(len(all_nodes))
    ]
    # Khớp chính xác tổng lực tầng = Fb (chênh làm tròn đưa về tầng mái)
    if forces:
        forces[-1] = round(forces[-1] + (Fb - sum(forces)), 2)

    # Cộng dồn lực cắt tầng V_i từ mái xuống dưới
    shears = [0.0] * len(all_nodes)
    run_v = 0.0
    for i in range(len(all_nodes) - 1, -1, -1):
        run_v += forces[i]
        shears[i] = round(run_v, 2)

    built: List[StorySeismicLoad] = []
    for i, r in enumerate(all_nodes):
        built.append(
            StorySeismicLoad(
                story_name=r["story_name"],
                level_idx=int(r["level_idx"]),
                elevation_m=float(r["elevation_m"]),
                mass_t=float(r["mass_t"]),
                weight_kN=float(r["weight_kN"]),
                dead_k_kN=float(r["dead_k_kN"]),
                live_k_kN=float(r["live_k_kN"]),
                psi_Ei=float(r["psi_Ei"]),
                force_kN=forces[i],
                story_shear_kN=shears[i],
                accidental_torsion_kNm=round(forces[i] * e_acc, 2),
                mode_shape_val=round(shapes[i] / max(H_tot, 1.0), 4),
            )
        )

    semi_row = built[0] if semi_bm is not None else None
    story_rows = built[1:] if semi_bm is not None else built

    return SeismicDirectionResult(
        direction=dir_u,
        region_key=region_key,
        agR_g=round(agR_g, 5),
        gamma_I=gamma_I,
        ag_g=ag_g,
        ag_m_s2=ag_m_s2,
        ground_type=ground_type,
        S=S,
        TB=TB,
        TC=TC,
        TD=TD,
        ductility_class=duct_cls,
        q_factor=q_factor,
        seismic_level=seis_lvl,
        T1_emp_s=T1_emp,
        T1_used_s=T1_used,
        T1_source=T1_src,
        Sd_T1_m_s2=round(Sd_val, 4),
        Sd_T1_g=round(Sd_val / G_ACCEL, 4),
        Se_T1_g=round(Se_val / G_ACCEL, 4),
        lambda_factor=lam,
        total_mass_t=round(tot_m, 2),
        total_weight_kN=round(tot_w, 2),
        base_shear_Fb_kN=Fb,
        base_shear_ratio_pct=fb_ratio,
        eccentricity_m=e_acc,
        story_rows=story_rows,
        semi_basement_row=semi_row,
    )


def solve_building_modal_3d(
    solve_nodes: List[Any],
    members_cracked: List[Any],
    node_grid: Dict[Tuple[int, int, int], int],
    info: ProjectInfo,
    mass_rows: List[Dict[str, Any]],
    diaph_lvls: List[int],
    nodal_springs: Optional[Dict[int, Tuple[float, float, float, float, float, float]]] = None,
) -> Dict[str, Any]:
    """
    Bộ giải Dao động riêng 3D chuẩn động lực học (Modal Eigenvalue: ([K_lat] - omega^2 [M]) Phi = 0):
    - Ngưng tụ độ mềm 3N×3N trực tiếp từ mô hình FEM 3D độ cứng nứt (0.5·Ib, 0.7·Ic) có đủ Sàn cứng,
      lõi vách thang máy vach_btct và lò xo vách hầm.
    - Trả về đầy đủ các mode (T_k, f_k, tỷ lệ khối lượng tham gia hiệu dụng Mx/My/MRz, dạng ưu thế),
      chu kỳ T1_X, T1_Y và tọa độ Tâm khối lượng (CM) – Tâm cứng (CR) từng tầng.
    """
    from core.analysis.space_frame_solver_3d import solve_space_frame_3d

    n_st = len(info.stories)
    if n_st == 0 or not mass_rows:
        return {"ok": False, "modes": [], "cm_cr_rows": []}

    xs = list(info.grid.x_coords_m)
    ys = list(info.grid.y_coords_m)
    nx, ny = len(xs), len(ys)
    W = max(1.0, float(xs[-1] - xs[0]))
    L = max(1.0, float(ys[-1] - ys[0]))
    x_cm = 0.5 * (xs[0] + xs[-1])
    y_cm = 0.5 * (ys[0] + ys[-1])

    # Đảm bảo sàn cứng bật ở mọi tầng 1..n_st khi ngưng tụ 3 DOF/tầng (u_x, u_y, theta_z)
    lvls_m = sorted(set(list(diaph_lvls or []) + list(range(1, n_st + 1))))

    # Chọn 1 nút đại diện gần tâm nhất và 2 nút góc ở mỗi tầng để đặt tải đơn vị & đo (u_x, u_y, theta_z)
    # Tổng lực Fx=1 đặt tại nút đại diện + mô-men Mz bổ sung quy đổi chính xác về tâm CM (x_cm, y_cm)
    ref_nids: Dict[int, Tuple[int, float, float]] = {}
    for s_idx in range(n_st):
        lvl = s_idx + 1
        nid_ref = node_grid[(lvl, 0, 0)]
        ref_nids[lvl] = (nid_ref, float(xs[0]), float(ys[0]))

    def _extract_floor_disp(sol: Any, lvl: int) -> Tuple[float, float, float]:
        """Trích chuyển vị tâm sàn (u_x_CM, u_y_CM, theta_z) của tầng `lvl`."""
        n00 = node_grid[(lvl, 0, 0)]
        n10 = node_grid[(lvl, nx - 1, 0)]
        n01 = node_grid[(lvl, 0, ny - 1)]
        u00 = sol.displacements[n00]
        u10 = sol.displacements[n10]
        u01 = sol.displacements[n01]
        # Góc xoay mặt bằng sàn theta_z trung bình từ cạnh X và cạnh Y
        th_x = (u10[1] - u00[1]) / max(W, 1e-6)
        th_y = -(u01[0] - u00[0]) / max(L, 1e-6)
        th_z = 0.5 * (th_x + th_y)
        # Quy đổi chuyển vị từ góc (xs[0], ys[0]) về đúng tâm CM (x_cm, y_cm)
        ux_cm = float(u00[0]) - th_z * (y_cm - ys[0])
        uy_cm = float(u00[1]) + th_z * (x_cm - xs[0])
        return ux_cm, uy_cm, th_z

    ndof = 3 * n_st
    F_mat = np.zeros((ndof, ndof), dtype=float)
    z6 = (0.0, 0.0, 0.0, 0.0, 0.0, 0.0)
    base_nodal = {n.id: z6 for n in solve_nodes}

    # Lập ma trận độ mềm F_mat (3N x 3N) bằng 3N lần giải tĩnh đơn vị tại tâm CM từng tầng
    for j_st in range(n_st):
        lvl_j = j_st + 1
        nid_j, xj, yj = ref_nids[lvl_j]
        # 3 tải tổng quát đơn vị tại tâm CM: (Fx=1 kN), (Fy=1 kN), (Mz=1 kNm)
        # Quy đổi tương đương về nút nid_j: Mz_at_nid = Mz_cm + (x_cm - xj)*Fy - (y_cm - yj)*Fx
        unit_cases = [
            (1.0, 0.0, -(y_cm - yj)),  # Fx=1 tại CM
            (0.0, 1.0, +(x_cm - xj)),  # Fy=1 tại CM
            (0.0, 0.0, 1.0),           # Mz=1 tại CM
        ]
        for comp_idx, (fx_u, fy_u, mz_u) in enumerate(unit_cases):
            n_ld = dict(base_nodal)
            n_ld[nid_j] = (fx_u, fy_u, 0.0, 0.0, 0.0, mz_u)
            sol_u = solve_space_frame_3d(
                nodes=solve_nodes,
                members=members_cracked,
                nodal_loads=n_ld,
                member_udls={},
                combo_code=f"MODAL-U{lvl_j}-{comp_idx}",
                member_point_loads={},
                diaphragm_levels=lvls_m,
                nodal_springs=nodal_springs,
            )
            col_idx = 3 * j_st + comp_idx
            for i_st in range(n_st):
                ux_i, uy_i, tz_i = _extract_floor_disp(sol_u, i_st + 1)
                F_mat[3 * i_st + 0, col_idx] = ux_i
                F_mat[3 * i_st + 1, col_idx] = uy_i
                F_mat[3 * i_st + 2, col_idx] = tz_i

    # Đối xứng hóa ma trận độ mềm & nghịch đảo lấy ma trận độ cứng ngưng tụ K_lat
    F_sym = 0.5 * (F_mat + F_mat.T)
    K_lat = np.linalg.inv(F_sym)
    K_lat = 0.5 * (K_lat + K_lat.T)

    # Tính Tâm khối lượng (CM) & Tâm cứng (CR) từng tầng từ chuyển vị tương đối khi đặt lực đơn vị tại từng tầng
    cm_cr_rows: List[Dict[str, Any]] = []
    for s_idx in range(n_st):
        c_fx = 3 * s_idx + 0
        c_fy = 3 * s_idx + 1
        c_mz = 3 * s_idx + 2
        th_fx = F_sym[c_mz, c_fx] - (F_sym[3 * (s_idx - 1) + 2, c_fx] if s_idx > 0 else 0.0)
        th_fy = F_sym[c_mz, c_fy] - (F_sym[3 * (s_idx - 1) + 2, c_fy] if s_idx > 0 else 0.0)
        th_mz = F_sym[c_mz, c_mz] - (F_sym[3 * (s_idx - 1) + 2, c_mz] if s_idx > 0 else 0.0)
        if abs(th_mz) > 1e-12:
            y_cr = y_cm + (th_fx / th_mz)
            x_cr = x_cm - (th_fy / th_mz)
        else:
            x_cr, y_cr = x_cm, y_cm
        # Chặn trong phạm vi mặt bằng mở rộng để tránh nhiễu số học
        x_cr = max(xs[0] - 0.5 * W, min(xs[-1] + 0.5 * W, x_cr))
        y_cr = max(ys[0] - 0.5 * L, min(ys[-1] + 0.5 * L, y_cr))
        ex = abs(x_cm - x_cr)
        ey = abs(y_cm - y_cr)
        cm_cr_rows.append(
            {
                "story_name": info.stories[s_idx].name,
                "x_CM_m": round(x_cm, 3),
                "y_CM_m": round(y_cm, 3),
                "x_CR_m": round(x_cr, 3),
                "y_CR_m": round(y_cr, 3),
                "ex_m": round(ex, 3),
                "ey_m": round(ey, 3),
                "ex_pct": round(ex / W * 100.0, 2),
                "ey_pct": round(ey / L * 100.0, 2),
            }
        )

    # Ma trận khối lượng đường chéo M (tấn và tấn·m²)
    m_diag = np.zeros(ndof, dtype=float)
    tot_m_trans = 0.0
    tot_j_rot = 0.0
    for s_idx in range(n_st):
        m_i = max(1.0, float(mass_rows[s_idx]["mass_t"]))
        j_i = m_i * (W * W + L * L) / 12.0
        m_diag[3 * s_idx + 0] = m_i
        m_diag[3 * s_idx + 1] = m_i
        m_diag[3 * s_idx + 2] = j_i
        tot_m_trans += m_i
        tot_j_rot += j_i

    inv_sqrt_m = 1.0 / np.sqrt(m_diag)
    A_eig = (K_lat * inv_sqrt_m[:, None]) * inv_sqrt_m[None, :]
    A_eig = 0.5 * (A_eig + A_eig.T)
    eigvals, eigvecs = np.linalg.eigh(A_eig)

    # Vector ảnh hưởng phương X, Y, Rz
    r_x = np.zeros(ndof, dtype=float)
    r_y = np.zeros(ndof, dtype=float)
    r_rz = np.zeros(ndof, dtype=float)
    for s_idx in range(n_st):
        r_x[3 * s_idx + 0] = 1.0
        r_y[3 * s_idx + 1] = 1.0
        r_rz[3 * s_idx + 2] = 1.0

    modes: List[Dict[str, Any]] = []
    cum_ux, cum_uy, cum_rz = 0.0, 0.0, 0.0
    best_x = (-1.0, None, None)
    best_y = (-1.0, None, None)

    for k in range(ndof):
        lam_k = float(eigvals[k])
        if lam_k <= 1e-9:
            continue
        omega_k = math.sqrt(lam_k)
        T_k = (2.0 * math.pi) / omega_k
        f_k = 1.0 / T_k
        phi_k = inv_sqrt_m * eigvecs[:, k]

        # Hệ số tham gia dạng dao động Gamma = Phi^T * M * r (do Phi đã chuẩn hóa Phi^T*M*Phi = 1)
        g_x = float(np.dot(phi_k, m_diag * r_x))
        g_y = float(np.dot(phi_k, m_diag * r_y))
        g_rz = float(np.dot(phi_k, m_diag * r_rz))

        pct_x = (g_x * g_x) / max(tot_m_trans, 1e-6) * 100.0
        pct_y = (g_y * g_y) / max(tot_m_trans, 1e-6) * 100.0
        pct_rz = (g_rz * g_rz) / max(tot_j_rot, 1e-6) * 100.0
        cum_ux += pct_x
        cum_uy += pct_y
        cum_rz += pct_rz

        if pct_x >= pct_y and pct_x >= pct_rz:
            dom = "Tịnh tiến X"
        elif pct_y >= pct_x and pct_y >= pct_rz:
            dom = "Tịnh tiến Y"
        else:
            dom = "Xoắn Z (Rz)"

        phi_x_st = [round(float(phi_k[3 * s + 0]), 5) for s in range(n_st)]
        phi_y_st = [round(float(phi_k[3 * s + 1]), 5) for s in range(n_st)]
        if pct_x > best_x[0]:
            best_x = (pct_x, T_k, phi_x_st)
        if pct_y > best_y[0]:
            best_y = (pct_y, T_k, phi_y_st)

        modes.append(
            {
                "mode": len(modes) + 1,
                "T_s": round(T_k, 4),
                "freq_Hz": round(f_k, 3),
                "omega_rad_s": round(omega_k, 2),
                "UX_pct": round(pct_x, 2),
                "UY_pct": round(pct_y, 2),
                "RZ_pct": round(pct_rz, 2),
                "Sum_UX_pct": round(min(100.0, cum_ux), 2),
                "Sum_UY_pct": round(min(100.0, cum_uy), 2),
                "Sum_RZ_pct": round(min(100.0, cum_rz), 2),
                "dominant": dom,
                "phi_x": phi_x_st,
                "phi_y": phi_y_st,
            }
        )

    return {
        "ok": bool(modes),
        "n_modes": len(modes),
        "T1_s": modes[0]["T_s"] if modes else 0.0,
        "T2_s": modes[1]["T_s"] if len(modes) > 1 else 0.0,
        "T3_s": modes[2]["T_s"] if len(modes) > 2 else 0.0,
        "T1_X_s": round(best_x[1], 4) if best_x[1] is not None else 0.0,
        "T1_Y_s": round(best_y[1], 4) if best_y[1] is not None else 0.0,
        "phi1_X": best_x[2],
        "phi1_Y": best_y[2],
        "sum_UX_pct": round(min(100.0, cum_ux), 2),
        "sum_UY_pct": round(min(100.0, cum_uy), 2),
        "sum_RZ_pct": round(min(100.0, cum_rz), 2),
        "modes": modes,
        "cm_cr_rows": cm_cr_rows,
    }


def evaluate_seismic_drift_and_pdelta(
    story_names: List[str],
    story_heights_m: List[float],
    elastic_drifts_mm: List[float],
    story_weights_kN: List[float],
    story_shears_kN: List[float],
    q_factor: float = 3.0,
    nu_factor: float = 0.50,
    drift_limit_ratio: float = 0.005,
    pdelta_drifts_mm: Optional[List[float]] = None,
) -> Dict[str, Any]:
    """
    Kiểm tra chuyển vị lệch tầng động đất (TCVN 9386:2012 §4.4.3.2: d_r * nu <= [0.005..0.010]*h)
    và Hệ số nhạy hiệu ứng bậc 2 P-Delta (§4.4.2.2: theta = P_tot * d_r / (V_tot * h)).
    """
    n = min(len(story_names), len(story_heights_m), len(elastic_drifts_mm))
    rows: List[Dict[str, Any]] = []
    max_dr_nu_ratio = 0.0
    max_theta = 0.0
    all_drift_ok = True
    all_pdelta_ok = True

    # Cộng dồn trọng lượng trọng lực P_tot từ mái xuống tầng đang xét
    p_tot_list = [0.0] * n
    run_p = 0.0
    for i in range(n - 1, -1, -1):
        run_p += float(story_weights_kN[i]) if i < len(story_weights_kN) else 0.0
        p_tot_list[i] = run_p

    for i in range(n):
        h_m = max(1.5, float(story_heights_m[i]))
        h_mm = h_m * 1000.0
        d_el = max(0.0, float(elastic_drifts_mm[i]))
        d_el_pd = (
            max(0.0, float(pdelta_drifts_mm[i]))
            if (pdelta_drifts_mm is not None and i < len(pdelta_drifts_mm))
            else d_el
        )
        # TCVN 9386:2012 §4.3.4: chuyển vị thiết kế d_r = q_d * d_e (q_d = q)
        d_r = q_factor * d_el
        d_r_pd = q_factor * d_el_pd
        dr_nu = d_r * nu_factor
        lim_mm = drift_limit_ratio * h_mm
        d_ok = dr_nu <= lim_mm + 1e-4
        ratio_h = dr_nu / h_mm
        max_dr_nu_ratio = max(max_dr_nu_ratio, ratio_h)

        v_tot = max(1e-3, abs(float(story_shears_kN[i])) if i < len(story_shears_kN) else 0.0)
        p_tot = p_tot_list[i]
        # TCVN 9386:2012 §4.4.2.2: hiệu ứng P-Delta dùng chuyển vị lệch tầng trung bình tâm sàn (không dính xoắn mép)
        theta = (p_tot * (d_r_pd / 1000.0)) / (v_tot * h_m) if v_tot > 0.1 else 0.0
        max_theta = max(max_theta, theta)
        if theta <= 0.10:
            pd_status = "ĐẠT (Bỏ qua P-Δ, θ ≤ 0.10)"
            pd_ok = True
        elif theta <= 0.20:
            amp = 1.0 / max(1.0 - theta, 0.5)
            pd_status = f"LƯU Ý (Nhân ×{amp:.2f}, 0.10 < θ ≤ 0.20)"
            pd_ok = True
        else:
            pd_status = "KHÔNG ĐẠT (θ > 0.20 — tăng độ cứng khung)"
            pd_ok = False

        all_drift_ok = all_drift_ok and d_ok
        all_pdelta_ok = all_pdelta_ok and pd_ok
        rows.append(
            {
                "story_name": story_names[i],
                "height_m": round(h_m, 2),
                "d_el_mm": round(d_el, 2),
                "d_r_mm": round(d_r, 2),
                "dr_nu_mm": round(dr_nu, 2),
                "limit_mm": round(lim_mm, 2),
                "drift_ok": d_ok,
                "P_tot_kN": round(p_tot, 1),
                "V_tot_kN": round(v_tot, 1),
                "theta": round(theta, 4),
                "pdelta_ok": pd_ok,
                "pdelta_note": pd_status,
            }
        )

    return {
        "rows": rows,
        "max_dr_nu_ratio": round(max_dr_nu_ratio, 5),
        "limit_ratio": drift_limit_ratio,
        "drift_ok": all_drift_ok,
        "max_theta": round(max_theta, 4),
        "pdelta_ok": all_pdelta_ok,
        "pdelta_amp_factor": round(1.0 / (1.0 - max_theta), 3) if (0.10 < max_theta <= 0.20) else 1.0,
    }


def evaluate_capacity_design_dcm(
    info: ProjectInfo,
    beam_results: List[Dict[str, Any]],
    column_results: List[Dict[str, Any]],
    full_res: Any = None,
) -> Dict[str, Any]:
    """
    Kiểm tra thiết kế kháng chấn theo năng lực cấp dẻo DCM (Chương 5 — TCVN 9386:2012):
    1. Tỷ số lực nén quy đổi cột nu_d = N_Ed / (R_b * b * h) <= 0.65 (§5.4.3.2.1 — dùng lực dọc tổ hợp động đất EQ nếu có).
    2. Điều kiện Cột khỏe – Dầm yếu tại nút khung: ΣM_Rc >= 1.3 * ΣM_Rb (§5.2.3.3 — phân biệt nút biên 1 đầu dầm & nút giữa M- + M+).
    """
    from config.materials import get_concrete, get_rebar
    from core.design.advanced_tcvn_checks import check_column_biaxial_tcvn5574

    conc = get_concrete(info.materials.concrete_grade)
    rebar = get_rebar(info.materials.main_rebar_grade)
    Rb, Rs = float(conc.Rb), float(rebar.Rs)

    # Trích lực dọc thực tế trong tổ hợp động đất EQ (nếu full_res có lời giải EQ)
    eq_n_max_by_cid: Dict[str, float] = {}
    eq_n_min_by_cid: Dict[str, float] = {}
    if full_res is not None:
        sf_m = getattr(full_res, "space_frame_model", None) or {}
        sols_3d = sf_m.get("combo_solutions") or {}
        for code_k, sol_k in sols_3d.items():
            if not str(code_k).startswith("EQ-"):
                continue
            for cid_k, mf_k in (getattr(sol_k, "member_forces", None) or {}).items():
                nv = float(getattr(mf_k, "N_max_comp_kN", 0.0) or 0.0)
                eq_n_max_by_cid[cid_k] = max(eq_n_max_by_cid.get(cid_k, -1e9), nv)
                eq_n_min_by_cid[cid_k] = min(eq_n_min_by_cid.get(cid_k, 1e9), nv)
        if not eq_n_max_by_cid:
            for bun in (getattr(full_res, "frame_bundles", None) or {}).values():
                for code_k, sol_k in (getattr(bun, "solutions", None) or {}).items():
                    if not str(code_k).startswith("EQ-"):
                        continue
                    for cid_k, mf_k in (getattr(sol_k, "member_forces", None) or {}).items():
                        nv = float(getattr(mf_k, "N_max_comp_kN", 0.0) or 0.0)
                        eq_n_max_by_cid[cid_k] = max(eq_n_max_by_cid.get(cid_k, -1e9), nv)
                        eq_n_min_by_cid[cid_k] = min(eq_n_min_by_cid.get(cid_k, 1e9), nv)

    # 1. Kiểm tra nu_d <= 0.65 trên toàn bộ cột
    nu_rows: List[Dict[str, Any]] = []
    col_mr_map: Dict[Tuple[str, str], Tuple[float, float]] = {}  # (story, axis) -> (M_ux, M_uy)
    nu_fail_cnt = 0
    for c in column_results or []:
        b_mm = float(c.get("b_mm", 200) or 200)
        h_mm = float(c.get("h_mm", 300) or 300)
        cid_c = str(c.get("col_id", "") or "")
        n_uls = float(c.get("N_design_kN", 0.0) or 0.0)
        n_ed_nu = eq_n_max_by_cid.get(cid_c, float(c.get("N_eq_kN", n_uls) or n_uls))
        n_ed_mr = eq_n_min_by_cid.get(cid_c, n_ed_nu)
        nu_d = round((max(0.0, n_ed_nu) * 1000.0) / max(Rb * b_mm * h_mm, 1.0), 3)
        ok_nu = nu_d <= 0.65 + 1e-4
        if not ok_nu:
            nu_fail_cnt += 1
        c_eval = dict(c)
        c_eval["N_design_kN"] = n_ed_mr
        bx = check_column_biaxial_tcvn5574(c_eval, info.materials.concrete_grade, info.materials.main_rebar_grade)
        mux = float(bx.get("Mux_N_kNm", 0.0) or 0.0)
        muy = float(bx.get("Muy_N_kNm", 0.0) or 0.0)
        col_mr_map[(str(c.get("story_name", "")), str(c.get("axis_label", "")))] = (mux, muy)
        nu_rows.append(
            {
                "col_id": cid_c,
                "story_name": c.get("story_name", ""),
                "section": f"{int(b_mm)}×{int(h_mm)}",
                "N_d_kN": round(n_ed_nu, 1),
                "nu_d": nu_d,
                "ok": ok_nu,
                "Mux_kNm": round(mux, 1),
                "Muy_kNm": round(muy, 1),
            }
        )

    # 2. Tính khả năng chịu uốn M_Rb- (trên) & M_Rb+ (dưới) của dầm tại đầu gối theo cốt thép thực tế
    beam_mr_by_story_dir: Dict[Tuple[str, str], List[Tuple[float, float]]] = {}
    for b in beam_results or []:
        if str(b.get("beam_type", "")) == "Dầm phụ":
            continue
        b_mm = float(b.get("b_mm", 200) or 200)
        h_mm = float(b.get("h_mm", 400) or 400)
        h0 = max(120.0, h_mm - 43.0)
        tl = b.get("top_left") or {}
        tr = b.get("top_right") or {}
        bm = b.get("bot_mid") or {}
        as_sup = max(float(tl.get("As_prov_mm2", 0.0) or 0.0), float(tr.get("As_prov_mm2", 0.0) or 0.0))
        # Lớp dưới vào gối lấy thép chạy suốt (main_count * area) hoặc As_prov nếu không tách add
        _b_mc = int(bm.get("main_count", 0) or 0)
        _b_md = int(bm.get("main_diam_mm", 0) or 0)
        as_bot_sup = (_b_mc * math.pi * (_b_md ** 2) / 4.0) if (_b_mc > 0 and _b_md > 0) else float(bm.get("As_prov_mm2", 0.0) or 0.0)
        def _mrd(as_v: float) -> float:
            if as_v <= 1.0:
                return 0.0
            x = min(0.5 * h0, (Rs * as_v) / max(Rb * b_mm, 1.0))
            return (Rs * as_v * (h0 - 0.5 * x)) / 1e6

        m_top = _mrd(as_sup)
        m_bot = _mrd(as_bot_sup)
        bdir = "X" if str(b.get("beam_type", "")) == "Dầm chính" else "Y"
        beam_mr_by_story_dir.setdefault((str(b.get("story_name", "")), bdir), []).append((m_top, m_bot))

    # Kiểm tra nút theo đúng số đầu dầm thực tế tại nút biên (1 đầu) vs nút giữa (2 đầu: M- trái + M+ phải) (§5.2.3.3)
    x_lbls = list(info.grid.x_labels or [])
    y_lbls = list(info.grid.y_labels or [])
    scwb_rows: List[Dict[str, Any]] = []
    scwb_fail_cnt = 0
    story_names = [s.name for s in info.stories]
    for s_idx in range(max(0, len(story_names) - 1)):
        st_lo = story_names[s_idx]
        st_hi = story_names[s_idx + 1]
        for bdir in ("X", "Y"):
            m_b_list = beam_mr_by_story_dir.get((st_lo, bdir), [])
            if not m_b_list:
                continue
            m_top_max = max(p[0] for p in m_b_list)
            m_bot_max = max(p[1] for p in m_b_list)
            n_spans_dir = len(info.grid.x_spans_m) if bdir == "X" else len(info.grid.y_spans_m)
            worst_ratio = 99.0
            worst_ax = ""
            worst_sum_mrc = 0.0
            worst_sum_mrb = 0.0
            for ax in sorted({k[1] for k in col_mr_map if k[0] == st_lo}):
                parts = str(ax).split("-", 1)
                xl_c = parts[0] if len(parts) == 2 else ""
                yl_c = parts[1] if len(parts) == 2 else ""
                if bdir == "X":
                    is_edge = (n_spans_dir < 2) or (not x_lbls) or (xl_c in (x_lbls[0], x_lbls[-1]))
                else:
                    is_edge = (n_spans_dir < 2) or (not y_lbls) or (yl_c in (y_lbls[0], y_lbls[-1]))
                sum_mrb_ax = max(m_top_max, m_bot_max) if is_edge else (m_top_max + m_bot_max)
                m_lo = col_mr_map.get((st_lo, ax), (0.0, 0.0))[0 if bdir == "X" else 1]
                m_hi = col_mr_map.get((st_hi, ax), (0.0, 0.0))[0 if bdir == "X" else 1]
                s_mrc = m_lo + m_hi
                r_val = s_mrc / max(sum_mrb_ax, 1e-3)
                if r_val < worst_ratio:
                    worst_ratio = r_val
                    worst_ax = ax
                    worst_sum_mrc = s_mrc
                    worst_sum_mrb = sum_mrb_ax
            ok_scwb = worst_ratio >= 1.30 - 1e-3
            if not ok_scwb:
                scwb_fail_cnt += 1
            scwb_rows.append(
                {
                    "story_name": st_lo,
                    "direction": bdir,
                    "axis_id": worst_ax,
                    "sum_MRc_kNm": round(worst_sum_mrc, 1),
                    "sum_MRb_kNm": round(worst_sum_mrb, 1),
                    "ratio": round(worst_ratio, 2),
                    "ok": ok_scwb,
                    "status": "✅ ĐẠT (≥ 1.30)" if ok_scwb else "⚠️ CẦN TĂNG CỘT (< 1.30)",
                }
            )

    return {
        "nu_rows": nu_rows,
        "nu_fail_count": nu_fail_cnt,
        "max_nu_d": round(max((r["nu_d"] for r in nu_rows), default=0.0), 3),
        "scwb_rows": scwb_rows,
        "scwb_fail_count": scwb_fail_cnt,
        "min_scwb_ratio": round(min((r["ratio"] for r in scwb_rows), default=2.0), 2),
        "all_ok": (nu_fail_cnt == 0) and (scwb_fail_cnt == 0),
    }
