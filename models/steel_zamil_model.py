"""Mô hình dữ liệu cấu hình Khung Zamil (Nhà xưởng thép tiền chế 1 tầng vượt nhịp) — TCVN 5575:2024 & TCVN 2737:2023."""

from __future__ import annotations

import logging
from dataclasses import asdict, dataclass
from typing import Any, Dict

logger = logging.getLogger(__name__)

# Danh mục mác thép kết cấu phổ biến theo TCVN 5575:2024 (t <= 20 mm)
STEEL_GRADE_PRESETS: Dict[str, Dict[str, float]] = {
    "SS400 / Q235B (CCT34)": {"fy_MPa": 235.0, "fu_MPa": 400.0, "f_MPa": 210.0, "fv_MPa": 122.0, "E_MPa": 206000.0, "G_MPa": 79000.0},
    "SS490 / CCT38": {"fy_MPa": 275.0, "fu_MPa": 490.0, "f_MPa": 250.0, "fv_MPa": 145.0, "E_MPa": 206000.0, "G_MPa": 79000.0},
    "Q345B / SM490 / A572 Gr.50": {"fy_MPa": 345.0, "fu_MPa": 490.0, "f_MPa": 310.0, "fv_MPa": 180.0, "E_MPa": 206000.0, "G_MPa": 79000.0},
}

# Bảng tra nhanh tham số cầu trục tiêu chuẩn (sức nâng Q -> áp lực bánh xe tiêu chuẩn sơ bộ)
CRANE_PRESETS_TON: Dict[float, Dict[str, float]] = {
    2.0: {"P_max_k_kN": 18.0, "P_min_k_kN": 7.0, "wheel_base_m": 2.0, "trolley_bridge_kN": 22.0},
    3.0: {"P_max_k_kN": 25.0, "P_min_k_kN": 9.0, "wheel_base_m": 2.4, "trolley_bridge_kN": 30.0},
    5.0: {"P_max_k_kN": 42.0, "P_min_k_kN": 14.0, "wheel_base_m": 2.8, "trolley_bridge_kN": 52.0},
    10.0: {"P_max_k_kN": 78.0, "P_min_k_kN": 24.0, "wheel_base_m": 3.2, "trolley_bridge_kN": 95.0},
    15.0: {"P_max_k_kN": 112.0, "P_min_k_kN": 34.0, "wheel_base_m": 3.6, "trolley_bridge_kN": 135.0},
    20.0: {"P_max_k_kN": 145.0, "P_min_k_kN": 44.0, "wheel_base_m": 4.0, "trolley_bridge_kN": 175.0},
}


@dataclass
class SteelZamilConfig:
    """Thông số hình học, tiết diện vát, cầu trục và tải trọng cho 1 khung Zamil điển hình."""

    # 1. Hình học tổng thể khung Zamil
    num_spans: int = 1                     # 1 nhịp (khung thoáng) hoặc 2 nhịp (có cột giữa)
    span_m: float = 24.0                   # Nhịp mỗi khẩu độ L (m) — tổng rộng = span_m * num_spans
    eave_height_m: float = 8.0             # Chiều cao vai cột He (m)
    roof_slope_pct: float = 10.0           # Độ dốc mái i (%) — phổ biến 10%..15%
    bay_spacing_m: float = 6.0             # Bước khung dọc nhà B (m)
    num_bays: int = 8                      # Số bước gian dọc nhà
    base_support: str = "Khớp"             # "Khớp" (Pinned) hoặc "Ngàm" (Fixed)
    steel_grade: str = "Q345B / SM490 / A572 Gr.50"

    # 2. Tiết diện chữ I tổ hợp hàn vát (mm)
    # Cột biên C1: vát từ chân (col_h_bot_mm) lên vai cột (col_h_top_mm)
    col_h_bot_mm: int = 350
    col_h_top_mm: int = 650
    col_bf_mm: int = 220
    col_tw_mm: int = 6
    col_tf_mm: int = 10

    # Kèo vát đoạn nách R1 (từ vai cột đi vào chiều dài haunch_len_m)
    haunch_len_m: float = 4.0
    rafter_h_eave_mm: int = 650
    rafter_h_mid_mm: int = 380
    rafter_h_ridge_mm: int = 420
    rafter_bf_mm: int = 200
    rafter_tw_mm: int = 6
    rafter_tf_mm: int = 10

    # Cột giữa C2 (khi num_spans == 2, tiết diện đều)
    mid_col_h_mm: int = 400
    mid_col_bf_mm: int = 220
    mid_col_tw_mm: int = 8
    mid_col_tf_mm: int = 12

    # Xà gồ mái & vách (tham chiếu sơ bộ)
    purlin_spacing_m: float = 1.4
    purlin_profile: str = "Z200x72x20x2.0"

    # 3. Tải trọng nhà xưởng (TCVN 2737:2023)
    roof_dead_kN_m2: float = 0.25          # Tôn mái + cách nhiệt + xà gồ + giằng + MEP (tiêu chuẩn)
    wall_dead_kN_m2: float = 0.15          # Tôn vách + xà gồ vách (tiêu chuẩn)
    roof_live_kN_m2: float = 0.30          # Hoạt tải mái sửa chữa (TCVN 2737 Bảng 4: 0.30 kN/m2)
    extra_hang_kN_m2: float = 0.10         # Tải treo trần / solar / ống chữa cháy bổ sung (tiêu chuẩn)
    wind_gust_Gf: float = 0.85             # Hệ số hiệu ứng giật Gf (TCVN 2737:2023 §10.2.7)
    wind_cpi_pos: float = 0.20             # Hệ số áp lực trong dương (+0.20 gây bốc mái mạnh)
    wind_cpi_neg: float = -0.30            # Hệ số áp lực trong âm (-0.30 tăng áp lực đẩy vào trong)

    # 4. Cầu trục (tùy chọn)
    crane_enabled: bool = False
    crane_capacity_ton: float = 5.0
    crane_duty_class: str = "A5 (Trung bình)"
    crane_bracket_height_m: float = 5.8
    crane_eccentricity_m: float = 0.50
    crane_wheel_pmax_k_kN: float = 42.0
    crane_wheel_pmin_k_kN: float = 14.0
    crane_wheel_base_m: float = 2.8
    analysis_force_source: str = "2D"      # Nguồn nội lực thiết kế Bước 4-6: "2D" | "3D"

    # Cấu hình liên thông Thiết kế Móng, Cổ móng & Đà kiềng (TCVN 9362 / TCVN 10304 / TCVN 5574)
    foundation_type: str = "Móng đơn"      # "Móng đơn" | "Móng cọc ép"
    soil_R0_kPa: float = 180.0             # Cường độ quy ước nền đất R0 (kPa)
    foundation_Df_m: float = 1.50          # Chiều sâu chôn móng từ mặt đất tự nhiên (m)
    pedestal_above_gl_m: float = 0.30      # Chiều cao cổ móng nổi trên cốt ±0.000 (m)
    foundation_concrete_grade: str = "B25" # Mác bê tông móng, cổ móng & đà kiềng
    foundation_rebar_grade: str = "CB400-V"# Mác thép chủ phần ngầm
    pile_section_mm: int = 250             # Tiết diện cọc vuông BTCT (mm)
    pile_capacity_kN: float = 350.0        # Sức chịu tải nén thiết kế 1 cọc P_tk (kN)
    pile_length_m: float = 12.0            # Chiều dài 1 cọc (m)
    pile_uplift_capacity_kN: float = 90.0  # Sức chịu nhổ thiết kế 1 cọc (kN)
    pile_lateral_capacity_kN: float = 40.0 # Sức chịu tải ngang thiết kế 1 cọc (kN)
    tie_beam_b_mm: int = 250               # Bề rộng đà kiềng (mm)
    tie_beam_h_mm: int = 400               # Chiều cao đà kiềng (mm)
    include_foundation_in_boq: bool = True # Cộng dồn khối lượng phần ngầm vào BOQ Bước 5

    @property
    def total_width_m(self) -> float:
        return round(max(6.0, float(self.span_m)) * max(1, int(self.num_spans)), 2)

    @property
    def total_length_m(self) -> float:
        return round(max(3.0, float(self.bay_spacing_m)) * max(1, int(self.num_bays)), 2)

    @property
    def ridge_rise_m(self) -> float:
        half_span = 0.5 * max(6.0, float(self.span_m))
        return round(half_span * (max(2.0, float(self.roof_slope_pct)) / 100.0), 3)

    @property
    def ridge_height_m(self) -> float:
        return round(max(3.5, float(self.eave_height_m)) + self.ridge_rise_m, 3)

    @property
    def floor_area_m2(self) -> float:
        return round(self.total_width_m * self.total_length_m, 1)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Any) -> "SteelZamilConfig":
        if not isinstance(data, dict):
            return cls()
        valid = set(cls.__dataclass_fields__.keys())
        clean = {k: v for k, v in data.items() if k in valid}
        try:
            return cls(**clean)
        except Exception:
            cfg = cls()
            for k, v in clean.items():
                try:
                    setattr(cfg, k, v)
                except Exception as exc:
                    logger.debug("Bỏ qua trường SteelZamilConfig.%s=%r: %s", k, v, exc)
            return cfg
