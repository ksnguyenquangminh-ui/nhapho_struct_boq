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


from core.loads.seismic_modal_dcm import (  # noqa: E402, F401
    evaluate_capacity_design_dcm,
    evaluate_seismic_drift_and_pdelta,
    solve_building_modal_3d,
)
