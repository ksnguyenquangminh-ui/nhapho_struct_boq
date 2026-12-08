"""Mô hình dữ liệu Nhà phố Khung thép nhiều tầng + Sàn Deck liên hợp (TCVN 5575:2024 & TCVN 2737:2023)."""

from __future__ import annotations

import logging
from dataclasses import asdict, dataclass
from typing import Any, Dict

logger = logging.getLogger(__name__)

# Thư viện thép hình cán nóng & thép hộp vuông phổ biến cho nhà phố khung thép (mm)
STEEL_PROFILE_CATALOG: Dict[str, Dict[str, Any]] = {
    "H150x150x7x10": {"shape": "I", "h_mm": 150, "bf_mm": 150, "tw_mm": 7.0, "tf_mm": 10.0},
    "H200x200x8x12": {"shape": "I", "h_mm": 200, "bf_mm": 200, "tw_mm": 8.0, "tf_mm": 12.0},
    "H250x250x9x14": {"shape": "I", "h_mm": 250, "bf_mm": 250, "tw_mm": 9.0, "tf_mm": 14.0},
    "H300x300x10x15": {"shape": "I", "h_mm": 300, "bf_mm": 300, "tw_mm": 10.0, "tf_mm": 15.0},
    "H350x350x12x19": {"shape": "I", "h_mm": 350, "bf_mm": 350, "tw_mm": 12.0, "tf_mm": 19.0},
    "H400x400x13x21": {"shape": "I", "h_mm": 400, "bf_mm": 400, "tw_mm": 13.0, "tf_mm": 21.0},
    "I200x100x5.5x8": {"shape": "I", "h_mm": 200, "bf_mm": 100, "tw_mm": 5.5, "tf_mm": 8.0},
    "I250x125x6x9": {"shape": "I", "h_mm": 250, "bf_mm": 125, "tw_mm": 6.0, "tf_mm": 9.0},
    "I300x150x6.5x9": {"shape": "I", "h_mm": 300, "bf_mm": 150, "tw_mm": 6.5, "tf_mm": 9.0},
    "I350x175x7x11": {"shape": "I", "h_mm": 350, "bf_mm": 175, "tw_mm": 7.0, "tf_mm": 11.0},
    "I400x200x8x13": {"shape": "I", "h_mm": 400, "bf_mm": 200, "tw_mm": 8.0, "tf_mm": 13.0},
    "I450x200x9x14": {"shape": "I", "h_mm": 450, "bf_mm": 200, "tw_mm": 9.0, "tf_mm": 14.0},
    "I500x200x10x16": {"shape": "I", "h_mm": 500, "bf_mm": 200, "tw_mm": 10.0, "tf_mm": 16.0},
    "SHS200x200x8": {"shape": "BOX", "h_mm": 200, "bf_mm": 200, "tw_mm": 8.0, "tf_mm": 8.0},
    "SHS250x250x10": {"shape": "BOX", "h_mm": 250, "bf_mm": 250, "tw_mm": 10.0, "tf_mm": 10.0},
    "SHS300x300x12": {"shape": "BOX", "h_mm": 300, "bf_mm": 300, "tw_mm": 12.0, "tf_mm": 12.0},
    "SHS350x350x14": {"shape": "BOX", "h_mm": 350, "bf_mm": 350, "tw_mm": 14.0, "tf_mm": 14.0},
}

COLUMN_PROFILE_OPTIONS = [
    "H200x200x8x12",
    "H250x250x9x14",
    "H300x300x10x15",
    "H350x350x12x19",
    "H400x400x13x21",
    "SHS200x200x8",
    "SHS250x250x10",
    "SHS300x300x12",
    "SHS350x350x14",
]

BEAM_PROFILE_OPTIONS = [
    "I200x100x5.5x8",
    "I250x125x6x9",
    "I300x150x6.5x9",
    "I350x175x7x11",
    "I400x200x8x13",
    "I450x200x9x14",
    "I500x200x10x16",
    "H200x200x8x12",
    "H250x250x9x14",
]

# Danh mục tôn Sàn Deck phổ biến tại Việt Nam (sóng cao 50mm & 75mm, thép mạ kẽm G300/G350)
DECK_PROFILE_CATALOG: Dict[str, Dict[str, float]] = {
    "H50W1000 (Sóng cao 50mm, khổ 1000mm)": {
        "rib_h_mm": 50.0,
        "pitch_mm": 333.0,
        "avg_conc_deduct_mm": 24.0,
        "fy_MPa": 300.0,
        "Ix_cm4_m_per_mm": 42.0,
        "Wx_cm3_m_per_mm": 14.5,
        "weight_kg_m2_per_mm": 10.6,
    },
    "H75W900 (Sóng cao 75mm, khổ 900mm)": {
        "rib_h_mm": 75.0,
        "pitch_mm": 300.0,
        "avg_conc_deduct_mm": 36.0,
        "fy_MPa": 300.0,
        "Ix_cm4_m_per_mm": 92.0,
        "Wx_cm3_m_per_mm": 22.8,
        "weight_kg_m2_per_mm": 11.8,
    },
}


@dataclass
class SteelTownhouseConfig:
    """Thông số hình học, tiết diện thép hình, sàn Deck liên hợp & tải trọng Nhà phố Khung thép nhiều tầng."""

    # 1. Quy mô & lưới trục nhà phố khung thép
    num_stories: int = 4                         # Số tầng nổi (2..7 tầng)
    story_h1_m: float = 3.8                      # Chiều cao tầng 1 (m)
    story_htyp_m: float = 3.4                    # Chiều cao tầng điển hình (m)
    width_x_m: float = 5.0                       # Tổng mặt tiền theo phương X (m)
    num_bays_x: int = 1                          # 1 nhịp ngang (phổ biến 4–7m) hoặc 2 nhịp (8–12m)
    bay_y_m: float = 4.5                         # Bước cột dọc nhà theo phương Y (m)
    num_bays_y: int = 3                          # Số bước gian dọc nhà (tổng sâu = bay_y_m * num_bays_y)
    balcony_front_m: float = 1.2                 # Độ vươn ban công mặt tiền từ tầng 2 (m)
    base_support: str = "Ngàm"                   # "Ngàm" (khuyến nghị cho nhà nhiều tầng) hoặc "Khớp"
    steel_grade: str = "Q345B / SM490 / A572 Gr.50"

    # 2. Tiết diện khung thép (thép hình H/I/hộp)
    col_profile: str = "H350x350x12x19"          # Cột chính khung thép (đạt 100% mặc định 4 tầng)
    main_beam_profile: str = "I300x150x6.5x9"    # Dầm chính khung ngang phương X
    tie_beam_profile: str = "I300x150x6.5x9"       # Dầm dọc liên kết khung phương Y
    sec_beam_profile: str = "I250x125x6x9"       # Dầm phụ chia nhịp sàn Deck (đạt võng ≤ L/250 mặc định)
    sec_beam_count_per_bay: int = 1              # Số dầm phụ trong mỗi bước gian Y (1 -> nhịp Deck = bay_y/2)

    # 3. Cấu tạo Sàn Deck liên hợp thép – bê tông
    deck_profile: str = "H50W1000 (Sóng cao 50mm, khổ 1000mm)"
    deck_thick_mm: float = 0.95                  # Chiều dày tôn Deck (0.75 / 0.95 / 1.15 mm)
    slab_total_h_mm: int = 120                   # Tổng chiều dày sàn Deck + BT (mm)
    concrete_grade: str = "B25"                  # Cấp bền bê tông đổ sàn Deck (B20 / B25 / B30)
    mesh_rebar: str = "Ø8a150"                   # Lưới thép chống nứt mặt trên sàn Deck
    is_composite: bool = True                    # Bật tính làm việc liên hợp bằng đinh chống cắt Stud
    stud_diam_mm: int = 22                       # Đường kính đinh chống cắt (16 / 19 mm)
    stud_height_mm: int = 100                    # Chiều cao đinh chống cắt (mm)
    stud_spacing_mm: int = 150                   # Khoảng cách đinh Stud trên dầm chính/phụ (mm)

    # 4. Tải trọng tầng (TCVN 2737:2023)
    finish_dead_kN_m2: float = 1.20              # Lớp hoàn thiện sàn + trần thạch cao + MEP (tiêu chuẩn)
    partition_eq_kN_m2: float = 1.00             # Tường ngăn nhẹ (gạch AAC/thạch cao) quy đổi đều trên sàn (tiêu chuẩn)
    ext_wall_kN_m: float = 4.50                  # Tải tường bao ngoài (gạch nhẹ/kính) phân bố trên dầm biên (tiêu chuẩn)
    live_floor_kN_m2: float = 2.00               # Hoạt tải sử dụng tầng ở/văn phòng (TCVN 2737 Bảng 4)
    live_roof_kN_m2: float = 0.75                # Hoạt tải sàn mái/sân thượng (TCVN 2737 Bảng 4)
    wind_gust_Gf: float = 0.85                   # Hệ số hiệu ứng giật gió Gf (TCVN 2737:2023 §10.2.7)
    analysis_force_source: str = "2D"            # Nguồn nội lực thiết kế Bước 4-6: "2D" | "3D"

    # Cấu hình liên thông Thiết kế Móng, Cổ móng & Đà kiềng (TCVN 9362 / TCVN 10304 / TCVN 5574)
    foundation_type: str = "Móng đơn"            # "Móng đơn" | "Móng cọc ép"
    soil_R0_kPa: float = 180.0                   # Cường độ quy ước nền đất R0 (kPa)
    foundation_Df_m: float = 1.60                # Chiều sâu chôn móng từ cốt ±0.000 (m)
    pedestal_above_gl_m: float = 0.15            # Chiều cao cổ móng nhô trên nền trệt (m)
    foundation_concrete_grade: str = "B25"       # Mác bê tông móng, cổ móng & đà kiềng
    foundation_rebar_grade: str = "CB400-V"      # Mác thép chủ phần ngầm
    pile_section_mm: int = 250                   # Tiết diện cọc vuông BTCT (mm)
    pile_capacity_kN: float = 350.0              # Sức chịu tải nén thiết kế 1 cọc P_tk (kN)
    pile_length_m: float = 12.0                  # Chiều dài 1 cọc (m)
    pile_uplift_capacity_kN: float = 120.0       # Sức chịu nhổ thiết kế 1 cọc (kN)
    pile_lateral_capacity_kN: float = 40.0       # Sức chịu tải ngang thiết kế 1 cọc (kN)
    tie_beam_b_mm: int = 250                     # Bề rộng đà kiềng (mm)
    tie_beam_h_mm: int = 450                     # Chiều cao đà kiềng (mm)
    include_foundation_in_boq: bool = True       # Cộng dồn khối lượng phần ngầm vào BOQ Bước 5

    # Động đất TCVN 9386:2012, Dao động bước chân sàn Deck & Lỗ mở Cầu thang / Thang máy (Đợt 70B)
    seismic_enabled: bool = True                 # Bật tính toán & kiểm tra Động đất TCVN 9386:2012
    seismic_ag_g: float = 0.08                   # Gia tốc nền thiết kế ag/g (TP.HCM ~0.07-0.08g, Hà Nội ~0.10-0.12g)
    seismic_ground_type: str = "D"               # Loại nền đất A / B / C / D / E (TCVN 9386 Bảng 3.1)
    seismic_q_factor: float = 4.0                # Hệ số ứng xử q khung thép chịu mô-men (DCM: q = 4.0)
    seismic_importance_gamma_I: float = 1.0      # Hệ số tầm quan trọng γ_I (Nhà dân dụng cấp II = 1.0)
    floor_usage_vib: str = "Nhà ở / Văn phòng (0.5%g)"  # Chế độ kiểm tra dao động bước chân (AISC DG11 / SCI P354)
    floor_damping_beta: float = 0.03             # Tỷ số cản nhớt hệ sàn Deck có vách ngăn (0.025 - 0.05)
    stair_opening_enabled: bool = False          # Khai báo lỗ mở cầu thang xuyên tầng
    stair_opening_lx_m: float = 2.40             # Chiều rộng lỗ mở cầu thang phương X (m)
    stair_opening_ly_m: float = 3.20             # Chiều dài lỗ mở cầu thang phương Y (m)
    elevator_enabled: bool = False               # Khai báo hố thang máy gia đình khung thép
    elevator_shaft_lx_m: float = 1.60            # Chiều rộng hố thang máy phương X (m)
    elevator_shaft_ly_m: float = 1.60            # Chiều sâu hố thang máy phương Y (m)
    elevator_capacity_kg: int = 450              # Tải trọng thang máy (350 / 450 / 630 kg)

    @property
    def total_length_y_m(self) -> float:
        return round(max(3.0, float(self.bay_y_m)) * max(1, int(self.num_bays_y)), 2)

    @property
    def total_height_m(self) -> float:
        n = max(2, min(7, int(self.num_stories)))
        return round(max(2.8, float(self.story_h1_m)) + (n - 1) * max(2.6, float(self.story_htyp_m)), 2)

    @property
    def footprint_area_m2(self) -> float:
        return round(max(3.0, float(self.width_x_m)) * self.total_length_y_m, 1)

    @property
    def total_floor_area_m2(self) -> float:
        n = max(2, min(7, int(self.num_stories)))
        bal = max(0.0, float(self.balcony_front_m)) * max(3.0, float(self.width_x_m)) * max(0, n - 1)
        return round(self.footprint_area_m2 * n + bal, 1)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Any) -> "SteelTownhouseConfig":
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
                    logger.debug("Bỏ qua trường SteelTownhouseConfig.%s=%r: %s", k, v, exc)
            return cfg
