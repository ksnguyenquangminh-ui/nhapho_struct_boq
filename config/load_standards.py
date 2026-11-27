"""Hệ số độ tin cậy, hoạt tải nhà ở, thông số gió và giới hạn độ võng theo TCVN 2737:2023."""

from dataclasses import dataclass
from typing import Dict


@dataclass(frozen=True)
class LiveLoadPreset:
    code: str
    name: str
    qk_kN_m2: float        # Hoạt tải tiêu chuẩn (kN/m2)
    gamma_f: float         # Hệ số độ tin cậy về tải trọng
    long_term_ratio: float # Tỷ số phần dài hạn (theo Mục 8.3.3 TCVN 2737:2023)


# TCVN 2737:2023 - Bảng 4 (Khu vực nhà ở dân dụng & công trình thấp tầng)
# Mục 8.3.5a TCVN 2737:2023: toàn bộ hoạt tải phân bố đều Bảng 4/Bảng 5 lấy thống nhất gamma_f = 1.3
LIVE_LOAD_PRESETS: Dict[str, LiveLoadPreset] = {
    "A1_PHONG_O": LiveLoadPreset("A1", "Phòng ngủ, phòng khách, bếp, WC", 1.5, 1.3, 0.35),
    "A1_BAN_CONG": LiveLoadPreset("A1-BC", "Ban công, lô gia nhà ở", 2.0, 1.3, 0.35),
    "A1_CAU_THANG": LiveLoadPreset("A1-CT", "Cầu thang bộ, hành lang nhà ở", 3.0, 1.3, 0.35),
    "I1_SAN_THUONG": LiveLoadPreset("I1", "Sân thượng có sử dụng (Khu vực I)", 2.0, 1.3, 0.35),
    "I2_MAI_KHONG_SD": LiveLoadPreset("H", "Mái BTCT không sử dụng — Khu vực H (chỉ sửa chữa)", 0.30, 1.3, 0.0),
    "F_GARA_XE_CON": LiveLoadPreset("F", "Gara xe ô tô con <= 30 kN (Bảng 5)", 3.5, 1.3, 0.35),
}

# Trọng lượng riêng vật liệu phổ biến (kN/m3) & Hệ số độ tin cậy gamma_f (Bảng 1 - TCVN 2737:2023)
MATERIAL_UNIT_WEIGHTS: Dict[str, Dict[str, float]] = {
    "be_tong_cot_thep": {"gamma_kN_m3": 25.0, "gamma_f": 1.1},
    "be_tong_lot": {"gamma_kN_m3": 22.0, "gamma_f": 1.1},
    "vua_xi_mang": {"gamma_kN_m3": 18.0, "gamma_f": 1.3},
    "gach_lat_ceramic": {"gamma_kN_m3": 20.0, "gamma_f": 1.1},
    "tuong_gach_ong_xay_vua": {"gamma_kN_m3": 18.0, "gamma_f": 1.1},
    "tuong_gach_dac": {"gamma_kN_m3": 20.0, "gamma_f": 1.1},
    "dat_tu_nhien": {"gamma_kN_m3": 18.0, "gamma_f": 1.15},
}

# TCVN 2737:2023 - Bảng 7: Áp lực gió cơ sở W0 (chu kỳ lặp 20 năm)
WIND_ZONES_W0_DAN_M2: Dict[str, float] = {
    "I": 65.0,
    "II": 95.0,
    "III": 125.0,
    "IV": 155.0,
    "V": 185.0,
}

# Hệ số chuyển đổi & độ tin cậy tải trọng gió (TCVN 2737:2023 Mục 10.1.6 & 10.2.1)
WIND_CONVERSION_20Y_TO_10Y: float = 0.852
WIND_GAMMA_F: float = 2.1

# Dạng địa hình (Bảng 8 - TCVN 2737:2023)
TERRAIN_DESCRIPTIONS: Dict[str, str] = {
    "A": "Địa hình trống trải (ven biển, đồng bằng không vật cản)",
    "B": "Địa hình tương đối trống trải (ngoại ô, khu dân cư thưa, nhà thấp <= 10m)",
    "C": "Địa hình bị che chắn mạnh (nội đô TP.HCM, nhà phố san sát cao > 10m)",
}

# Hệ số tầm quan trọng công trình gamma_n (Phụ lục H - TCVN 2737:2023)
IMPORTANCE_FACTORS: Dict[str, float] = {
    "C1 (Công trình cấp thấp / nhà tạm)": 0.87,
    "C2 (Nhà ở dân dụng tiêu chuẩn < 7 tầng)": 1.00,
    "C3 (Công trình quan trọng đặc biệt)": 1.15,
}

# Hệ số tầm quan trọng công trình cho Móng cọc gamma_n (TCVN 10304:2025 & QCVN 03:2022/BXD)
PILE_IMPORTANCE_FACTORS: Dict[str, float] = {
    "C1 (Công trình cấp thấp / nhà tạm)": 1.00,
    "C2 (Nhà ở dân dụng tiêu chuẩn < 7 tầng)": 1.15,
    "C3 (Công trình quan trọng đặc biệt)": 1.20,
}

# Giới hạn độ võng [f/L] cơ bản (Phụ lục G - TCVN 2737:2023)
DEFLECTION_LIMITS: Dict[str, float] = {
    "san_dam_L_le_1m": 1 / 120,
    "san_dam_L_3m": 1 / 150,
    "san_dam_L_6m": 1 / 200,
    "san_dam_L_gt_6m": 1 / 250,
    "cong_xon_ban_cong": 1 / 150,  # Tính với 2*L_cantilever
}