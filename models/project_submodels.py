"""Các dataclass thành phần (Vật liệu, Lưới trục, Dầm, Sàn, Tường, Cầu thang, Thang máy, Hầm, Cột cấy, Địa chất, Động đất) và hàm tạo mặc định."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime
from typing import Any, Dict, List, Tuple

BAY_MODES = ["Sàn chính", "Sân thượng", "Cầu thang", "Trống"]


BEAM_TYPES = ["Dầm chính", "Dầm dọc", "Dầm phụ", "Dầm console", "Dầm môi", "Dầm chuyển (đỡ cột)"]
STAIR_BEAM_ROLES = ["", "DT", "CT"]
STAIR_BEAM_ROLE_LABELS = {
    "": "Dầm thường",
    "DT": "Dầm chiếu tới (DT)",
    "CT": "Dầm chân thang (CT)",
}

BEAM_END_RELEASES = ["semi_fixed", "pin_pin", "fixed_fixed", "cantilever"]
BEAM_END_RELEASE_LABELS = {
    "semi_fixed": "Bán ngàm mặc định (M=wL²/8.5 | wL²/16)",
    "pin_pin": "Khớp 2 đầu — Pin-Pin (M=wL²/8, chống xoắn dầm đỡ)",
    "fixed_fixed": "Ngàm 2 đầu — Fixed-Fixed (M_gối=wL²/12, M_nhịp=wL²/24)",
    "cantilever": "Console — 1 đầu ngàm, 1 đầu tự do (M_ngàm=wL²/2)",
}


WALL_BRICK_TYPES = [
    "tuong_gach_ong_xay_vua",
    "tuong_gach_dac",
    "tuong_gach_nhe_aac",
    "vach_thach_cao_kinh",
    "tuong_gach_block_bt",
    "vach_thach_cao_khung_xuong",
    "vach_tam_cemboard_panel",
    "vach_kinh_cuong_luc",
]


STAIR_ANCHORS = ["Trái", "Phải", "Dưới", "Trên"]
STAIR_DT_ANCHORS = ["Trái", "Giữa", "Phải"]


def make_story_tag(story_index: int) -> str:
    """Ký hiệu chuẩn của tầng (0-based): T1, T2, T3..."""
    return f"T{story_index + 1}"


def make_column_axis_id(x_label: str, y_label: str) -> str:
    """Ký hiệu chuẩn tọa độ giao trục cột trên mặt bằng: 1-A, 2-B..."""
    return f"{x_label}-{y_label}"


def make_column_full_id(x_label: str, y_label: str, story_index: int) -> str:
    """Ký hiệu chuẩn cột toàn công trình: C1-A-T1, C2-B-T2..."""
    return f"C{x_label}-{y_label}-{make_story_tag(story_index)}"


def make_beam_full_id(beam_label: str, story_index: int) -> str:
    """Ký hiệu chuẩn dầm toàn công trình khớp 100% với Tab 1: DC-A(1-2)-T1, DD-1(A-B)-T1, DP1-T2..."""
    return f"{beam_label}-{make_story_tag(story_index)}"


def make_slab_panel_id(mode: str, panel_no: int) -> str:
    """Ký hiệu chuẩn ô sàn khớp giữa bản vẽ Tab 1 và bảng thiết kế Tab 4."""
    if mode == "Cầu thang":
        return "THANG"
    return f"ST{panel_no}" if mode == "Sân thượng" else f"S{panel_no}"


def make_foundation_id(foundation_type: str, axis_or_grid_label: str) -> str:
    """Ký hiệu chuẩn móng theo đúng trục cột: DC-1-A, M-1-A, MB-Trục 1."""
    if foundation_type == "Móng cọc ép":
        return f"DC-{axis_or_grid_label}"
    if foundation_type == "Móng băng":
        return f"MB-Trục {axis_or_grid_label}"
    return f"M-{axis_or_grid_label}"


def get_wall_height_on_story_beam_m(
    info: "ProjectInfo",
    story_index: int,
    beam_h_mm: int,
    is_perim: bool = False,
    custom_height_m: float = 0.0,
) -> float:
    """
    Chiều cao tính tải tường xây đặt trên dầm sàn ở đỉnh tầng `story_index`:
    - Nếu người dùng chỉ định custom_height_m > 0 -> dùng giá trị riêng.
    - Nếu tầng đang xét là tầng mái (is_roof=True): dầm biên lấy tường chắn mái parapet_height_m;
      dầm trong (nếu có xây tường) lấy theo chiều cao tầng trừ h_dầm.
    - Nếu có tầng phía trên (story_index + 1 < num_stories): tường đứng trên dầm sàn này thuộc tầng kế trên
      -> H_tường = H_{tầng kế trên} - h_dầm (phản ánh đúng cao độ thực tế nhà phố).
    """
    if float(custom_height_m or 0.0) > 0.0:
        return round(float(custom_height_m), 3)
    if not info.stories or story_index < 0 or story_index >= len(info.stories):
        return 0.0
    story = info.stories[story_index]
    h_bm_m = max(0.0, float(beam_h_mm) / 1000.0)
    if story.is_roof:
        if is_perim:
            return round(max(0.0, float(getattr(info, "parapet_height_m", 1.0) or 0.0)), 3)
        return round(max(0.0, float(story.height_m) - h_bm_m), 3)
    if story_index + 1 < len(info.stories):
        return round(max(0.0, float(info.stories[story_index + 1].height_m) - h_bm_m), 3)
    return round(max(0.0, float(story.height_m) - h_bm_m), 3)


@dataclass
class MaterialSelection:
    concrete_grade: str = "B25"
    lean_concrete_grade: str = "B7.5"
    main_rebar_grade: str = "CB400-V"
    slab_rebar_grade: str = "CB300-V"
    stirrup_rebar_grade: str = "CB240-T"


@dataclass
class GridSystem:
    """Hệ lưới trục chuẩn dùng chung toàn nhà: X là mặt tiền, Y là chiều sâu."""
    x_spans_m: List[float] = field(default_factory=lambda: [4.5])
    y_spans_m: List[float] = field(default_factory=lambda: [4.2, 4.0, 4.5, 3.8])

    @property
    def x_labels(self) -> List[str]:
        return [str(i + 1) for i in range(len(self.x_spans_m) + 1)]

    @property
    def y_labels(self) -> List[str]:
        return [chr(65 + i) for i in range(len(self.y_spans_m) + 1)]

    @property
    def x_coords_m(self) -> List[float]:
        coords = [0.0]
        for s in self.x_spans_m:
            coords.append(round(coords[-1] + s, 3))
        return coords

    @property
    def y_coords_m(self) -> List[float]:
        coords = [0.0]
        for s in self.y_spans_m:
            coords.append(round(coords[-1] + s, 3))
        return coords

    @property
    def total_width_m(self) -> float:
        return round(sum(self.x_spans_m), 3)

    @property
    def total_length_m(self) -> float:
        return round(sum(self.y_spans_m), 3)

    @property
    def footprint_area_m2(self) -> float:
        return round(self.total_width_m * self.total_length_m, 2)


@dataclass
class WallSegment:
    """Định nghĩa 1 đoạn tường xây nằm dọc theo tuyến dầm lưới (BX/BY) hoặc dầm phụ (DP)."""
    segment_id: str
    direction: str           # "X" | "Y" | "DP"
    axis_label: str
    span_index: int
    span_name: str
    length_m: float
    thickness_mm: int = 100  # 0 | 100 | 200
    opening_ratio: float = 0.15
    brick_type: str = "tuong_gach_ong_xay_vua"
    beam_id: str = ""        # Rỗng = tự suy ra B{direction}-{axis_label}-{span_index}; hoặc beam_id của DP
    custom_height_m: float = 0.0  # 0.0 = tự tính (H_tầng - h_dầm); > 0 = chiều cao tường do người dùng chỉ định


@dataclass
class SlabLoadConfig:
    """Cấu hình Tĩnh tải hoàn thiện, Hoạt tải & Tải bổ sung riêng cho từng ô sàn / ban công."""
    finishing_preset: str = "Mặc định"     # "Mặc định" | "Phòng ở (Chuẩn)" | "WC / Khu ướt (Chống thấm)" | ...
    usage_code: str = ""                   # "" = kế thừa công năng tầng (hoặc sân thượng / ban công)
    qk_override_kN_m2: float = -1.0        # < 0 = tra tự động TCVN 2737; >= 0 = ghi đè hoạt tải tiêu chuẩn
    extra_dead_kN_m2: float = 0.0          # Tĩnh tải bổ sung tiêu chuẩn (tôn nền, bồn hoa...) kN/m²
    partition_equiv_kN_m2: float = 0.0     # Tải tường ngăn quy đổi nhập trực tiếp trên ô sàn (tc, kN/m²)


@dataclass
class SlabPartitionWall:
    """Định nghĩa 1 đoạn tường ngăn xây trực tiếp trên bản sàn (không nằm trên dầm)."""
    wall_id: str
    bay_key: str             # "0-0", "0-1"...
    name: str = "Tường ngăn trên sàn"
    length_m: float = 2.0
    height_m: float = 3.0
    thickness_mm: int = 100  # 100 | 200
    opening_ratio: float = 0.15
    brick_type: str = "tuong_gach_ong_xay_vua"
    orientation: str = "X"   # "X" (ngang trong ô) | "Y" (dọc trong ô)
    offset_ratio: float = 0.5


@dataclass
class StairwellConfig:
    """Định vị ô Cầu thang bộ trên mặt bằng kết cấu & thông số đồng bộ Bước 1 -> 2 -> 3 -> 4 -> 5."""
    enabled: bool = False
    bay_ix: int = 0
    bay_iy: int = 1
    full_bay: bool = True
    width_m: float = 2.4
    length_m: float = 4.0
    anchor: str = "Trái"     # "Trái" | "Phải" | "Dưới" | "Trên" (áp dụng khi full_bay=False)
    span_direction: str = "Y"  # "Y" = tựa lên 2 dầm chính X (trên/dưới); "X" = tựa lên 2 dầm dọc Y (trái/phải)
    start_story_index: int = 0
    end_story_index: int = 2
    num_steps: int = 21
    tread_mm: float = 260.0
    waist_mm: int = 130
    flight_width_m: float = 1.1
    landing_width_m: float = 1.1
    landing_beam_h_mm: int = 300
    stair_type_code: str = "2_ve_chu_U"
    flight1_steps: int = 12
    middle_flight_steps: int = 3
    winder_landing_pos: str = "Dưới"       # "Dưới" | "Trên" (áp dụng cho thang 3 vế 1 CN chia bậc)
    winder_steps_per_landing: int = 2      # 2 hoặc 3 bậc chéo trên mỗi chiếu nghỉ chia bậc
    has_landing_beam: bool = True          # True = có dầm chiếu nghỉ (DCN); False = bản thang không DCN
    landing_dt_beam_id: str = ""           # Mã dầm chiếu tới (DT) ưu tiên neo & truyền tải
    foot_ct_beam_id: str = ""              # Mã dầm chân thang (CT) đỡ chân vế tầng dưới
    dt_anchor: str = "Giữa"                # "Trái" | "Giữa" | "Phải" dọc theo dầm chiếu tới (DT)
    dt_extend_side: int = 1                # +1 | -1: phía vươn của cầu thang so với dầm chiếu tới (DT)
    dt_offset_m: float = 0.0               # Dịch chuyển dọc theo trục dầm DT (m)
    mirror_flip: bool = False              # True = lật gương chiều lên (Trái <-> Phải / đổi chiều xoắn)


@dataclass
class ElevatorConfig:
    """Cấu hình Thang máy gia đình (Hố pit + Khung/Vách giếng thang + Dầm đỉnh móc treo) đồng bộ Bước 1 → 6."""
    enabled: bool = False
    capacity_kg: int = 450              # 300 / 350 / 450 / 630 kg
    shaft_type: str = "khung_btct"      # "khung_btct" (4 cột + dầm giằng) | "vach_btct" (vách BTCT liền khối)
    inside_stair_u3: bool = True        # Tự lồng vào tâm thang 3 vế chữ U khi bật cầu thang
    bay_ix: int = 0
    bay_iy: int = 1
    shaft_w_m: float = 1.60             # Rộng giếng thang theo phương X (m)
    shaft_l_m: float = 1.60             # Dài giếng thang theo phương Y (m)
    pit_depth_m: float = 1.40           # Độ sâu hố pit âm dưới cốt ±0.000 (m)
    pit_wall_mm: int = 200              # Chiều dày vách hố pit chống thấm (mm)
    pit_slab_mm: int = 250              # Chiều dày bản đáy hố pit (mm)
    wall_thick_mm: int = 180            # Chiều dày vách BTCT giếng thang (nếu shaft_type='vach_btct')
    col_size_mm: int = 200              # Tiết diện 4 cột góc giếng thang (nếu shaft_type='khung_btct')
    overhead_beam_b_mm: int = 200       # Bề rộng dầm đỉnh móc treo / máy kéo (mm)
    overhead_beam_h_mm: int = 350       # Chiều cao dầm đỉnh móc treo / máy kéo (mm)
    machine_roomless: bool = True       # True = Không phòng máy (MRL) | False = Có phòng máy (MR)
    start_story_index: int = 0
    end_story_index: int = 3
    anchor: str = "Giữa ô"              # "Giữa ô" | "Trái" | "Phải" | "Trước" | "Sau" (khi đặt giếng thang máy độc lập)


@dataclass
class BasementConfig:
    """Cấu hình Bán hầm / Tầng hầm BTCT (Tường chắn đất + Bản đáy chống thấm + Chống đẩy nổi) đồng bộ Bước 1 → 6."""
    enabled: bool = False
    mode: str = "ban_ham"                         # "ban_ham" (Bán hầm nổi 1 phần) | "ham_chim" (Tầng hầm chìm hoàn toàn)
    clear_height_m: float = 2.40                  # Chiều cao thông thủy tầng hầm (m)
    buried_depth_m: float = 1.60                  # Chiều sâu chôn đất tính từ mặt đất tự nhiên đến mặt sàn hầm (m)
    wall_thick_mm: int = 250                      # Chiều dày vách chắn đất BTCT chống thấm (mm)
    bottom_slab_mm: int = 300                     # Chiều dày bản đáy chống thấm BTCT (mm)
    surcharge_q_kPa: float = 10.0                 # Hoạt tải mặt đất ngoài hố hầm (kPa, tiêu chuẩn)
    soil_phi_deg: float = 24.0                    # Góc ma sát trong đất nền/đất đắp φ (độ)
    water_table_depth_m: float = -1.0             # < 0: tự đồng bộ theo info.soil.groundwater_depth_m; >= 0: nhập riêng (m)
    anti_uplift_method: str = "tu_trong_ket_cau"  # "tu_trong_ket_cau" | "coc_neo_chong_noi" | "van_giam_ap"
    anchor_pile_count: int = 0                    # 0 = tự lấy theo số nút trục cột; > 0 = chỉ định số cọc neo chống nổi
    anchor_pile_tension_kN: float = 120.0         # Sức chịu nhổ tính toán 1 cọc neo (kN)
    has_ramp: bool = True                         # Có ram dốc xe xuống hầm
    ramp_length_m: float = 5.50                   # Chiều dài ram dốc (m)
    ramp_width_m: float = 2.80                    # Bề rộng ram dốc (m)
    ramp_slab_mm: int = 180                       # Chiều dày bản ram dốc BTCT (mm)
    column_sections: Dict[str, List[int]] = field(default_factory=dict)  # Tiết diện riêng từng cột tầng hầm: {'1-A': [b, h]}
    column_layout: Dict[str, Dict[str, Any]] = field(default_factory=dict)  # Bố trí/bật-tắt riêng đợt cột tầng hầm
    custom_columns: List[Dict[str, Any]] = field(default_factory=list)     # Cột vẽ thêm ngoài lưới trục trên CAD tầng hầm


@dataclass
class PlantedColumnConfig:
    """Cấu hình Cột cấy bắt đầu từ Tầng 2+ đặt trên Dầm chuyển (P2.3) đồng bộ Bước 1 → 6."""
    col_id: str = "CC-1"
    enabled: bool = True
    transfer_story_index: int = 0          # Tầng chứa dầm chuyển đỡ chân cột cấy (0 = Đỉnh Tầng 1 / Sàn Tầng 2)
    end_story_index: int = 3               # Tầng trên cùng của cột cấy
    beam_direction: str = "X"              # "X" (Dầm chính BX) | "Y" (Dầm dọc BY)
    axis_label: str = "A"                  # Nhãn trục dầm chuyển (VD: "A" cho phương X, "1" cho phương Y)
    span_index: int = 0                    # Chỉ số nhịp trên trục đó (0, 1, ...)
    pos_ratio: float = 0.50                # Tỷ lệ vị trí chân cột cấy trên nhịp dầm chuyển [0.15 .. 0.85]
    b_mm: int = 200                        # Bề rộng cột cấy (mm)
    h_mm: int = 300                        # Chiều cao cột cấy (mm)
    trib_area_m2: float = 12.0             # Diện tích sàn truyền tải quy đổi mỗi tầng cho cột cấy (m²)
    extra_gk_kN: float = 0.0               # Tĩnh tải tập trung bổ sung (tiêu chuẩn, kN)
    extra_qk_kN: float = 0.0               # Hoạt tải tập trung bổ sung (tiêu chuẩn, kN)


@dataclass
class SpecialLoadItem:
    """Tải trọng đặc biệt đặt lên 1 ô sàn cụ thể (bồn nước mái, thiết bị thang máy, bể cảnh...)."""
    load_id: str
    name: str
    story_index: int
    bay_key: str
    gk_kN: float = 0.0
    qk_kN: float = 0.0
    gamma_f_g: float = 1.1
    gamma_f_q: float = 1.3


@dataclass
class StoryBeam:
    """Định nghĩa 1 đoạn dầm (dầm chính, dầm dọc hoặc dầm phụ) trên mặt bằng kết cấu của 1 tầng."""
    beam_id: str
    label: str               # Ví dụ: "DC-A(1-2)", "DD-1(A-B)", "DP1"
    beam_type: str           # "Dầm chính" | "Dầm dọc" | "Dầm phụ"
    x1_m: float
    y1_m: float
    x2_m: float
    y2_m: float
    b_mm: int = 200
    h_mm: int = 400
    active: bool = True
    is_secondary: bool = False  # True nếu là dầm phụ do người dùng thêm vào ô sàn
    position_role: str = ""     # "Dầm biên" | "Dầm giữa" ("" = tự suy theo biên lưới trục)
    end_release: str = "semi_fixed"  # "semi_fixed" | "pin_pin" | "fixed_fixed" | "cantilever"
    stair_beam_role: str = ""        # "" | "DT" (Dầm chiếu tới) | "CT" (Dầm chân thang)

    @property
    def length_m(self) -> float:
        return round(((self.x2_m - self.x1_m) ** 2 + (self.y2_m - self.y1_m) ** 2) ** 0.5, 2)


@dataclass
class PreliminarySizingConfig:
    slab_h_mm: int = 120
    main_beam_b_mm: int = 200
    main_beam_h_mm: int = 400
    sec_beam_b_mm: int = 200
    sec_beam_h_mm: int = 350
    col_b_mm: int = 200
    col_h_mm: int = 300


@dataclass
class StoryConfig:
    name: str
    height_m: float
    usage: str = "A1_PHONG_O"
    is_roof: bool = False
    front_cantilever_m: float = 0.0
    rear_cantilever_m: float = 0.0
    front_cantilever_h_mm: int = 120
    rear_cantilever_h_mm: int = 120
    left_cantilever_m: float = 0.0
    right_cantilever_m: float = 0.0
    left_cantilever_h_mm: int = 120
    right_cantilever_h_mm: int = 120
    slab_openings: List[Dict[str, Any]] = field(default_factory=list)  # Lỗ mở giếng trời / thông tầng 1 phần ô
    slab_subpanel_overrides: Dict[str, Dict[str, Any]] = field(default_factory=dict)  # Trạng thái/h/công năng các ô sàn con tách bởi dầm
    custom_slabs: List[Dict[str, Any]] = field(default_factory=list)     # Các ô sàn vẽ thêm qua 4 điểm trên CAD
    balcony_configs: Dict[str, Dict[str, Any]] = field(default_factory=dict)  # Chiều dài, vị trí bắt đầu, Dầm console & Dầm môi 4 phía BC
    bay_modes: Dict[str, str] = field(default_factory=dict)
    bay_functions: Dict[str, str] = field(default_factory=dict)      # Công năng phòng từng ô sàn (SSOT Kết cấu <-> MEP)
    bay_thickness_mm: Dict[str, int] = field(default_factory=dict)   # Chiều dày riêng từng ô sàn (mm)
    column_sections: Dict[str, List[int]] = field(default_factory=dict)  # {"1-A": [b_mm, h_mm]} riêng từng cột từng tầng
    column_layout: Dict[str, Dict[str, Any]] = field(default_factory=dict)  # Định vị/bật-tắt cột riêng từng tầng
    custom_columns: List[Dict[str, Any]] = field(default_factory=list)      # Cột vẽ thêm ngoài lưới trục / cột cấy trên CAD
    beams: List[StoryBeam] = field(default_factory=list)             # Hệ dầm riêng từng tầng
    walls: List[WallSegment] = field(default_factory=list)           # Tải tường trên dầm (lưới + dầm phụ)
    bay_loads: Dict[str, SlabLoadConfig] = field(default_factory=dict)   # Gán tĩnh tải/hoạt tải riêng từng ô sàn & BC
    slab_partition_walls: List[SlabPartitionWall] = field(default_factory=list)  # Tường ngăn đặt trực tiếp trên sàn


@dataclass
class SoilConfig:
    foundation_type: str = "Móng cọc ép"
    soil_bearing_R0_kPa: float = 120.0
    foundation_depth_m: float = 1.5
    foundation_neck_height_m: float = 1.0
    pile_section_mm: int = 250
    pile_capacity_kN: float = 400.0
    soil_input_mode: str = "quick_tcvn"
    soil_preset_key: str = "ASET_DEO_MEM"
    soil_gamma_avg_kN_m3: float = 18.5
    groundwater_depth_m: float = 3.0
    assumed_footing_b_m: float = 1.4
    soil_m1: float = 1.05
    soil_m2: float = 1.00
    soil_ktc: float = 1.00
    pile_length_m: float = 12.0
    pile_safety_factor: float = 2.5
    geotech_report_name: str = ""
    quick_R0_kPa: float = 120.0
    quick_pile_capacity_kN: float = 400.0
    soil_layers: List[Dict[str, Any]] = field(default_factory=list)
    foundation_layout: Dict[str, Any] = field(default_factory=dict)
    # Thông số Hệ Giằng móng (đỉnh đài/móng) & Đà kiềng (cốt ±0.00) đồng bộ Tab 1 -> Tab 6
    tie_beam_enabled: bool = True
    tie_beam_placement: str = "Giằng móng (đỉnh đài/móng)"
    tie_beam_directions: str = "Cả 2 phương (X & Y)"
    tie_beam_b_mm: int = 200
    tie_beam_h_mm: int = 350
    tie_beam_wall_load_kN_m: float = 0.0
    tie_beam_rebar_diam_mm: int = 16
    tie_beam_rebar_count: int = 4
    tie_beam_stirrup_spacing_mm: int = 150


def generate_default_bay_modes(grid: GridSystem, is_roof: bool = False) -> Dict[str, str]:
    default_mode = "Sân thượng" if is_roof else "Sàn chính"
    return {
        f"{ix}-{iy}": default_mode
        for ix in range(len(grid.x_spans_m))
        for iy in range(len(grid.y_spans_m))
    }


def generate_default_story_beams(
    grid: GridSystem,
    prelim: PreliminarySizingConfig | None = None,
) -> List[StoryBeam]:
    """Sinh tự động hệ dầm chính (phương X) và dầm dọc (phương Y) bám theo hệ lưới trục chuẩn."""
    pre = prelim or PreliminarySizingConfig()
    xs = grid.x_coords_m
    ys = grid.y_coords_m
    x_labels = grid.x_labels
    y_labels = grid.y_labels

    beams: List[StoryBeam] = []
    for iy, y_lbl in enumerate(y_labels):
        for ix in range(len(grid.x_spans_m)):
            beams.append(
                StoryBeam(
                    beam_id=f"BX-{y_lbl}-{ix}",
                    label=f"DC-{y_lbl}({x_labels[ix]}-{x_labels[ix + 1]})",
                    beam_type="Dầm chính",
                    x1_m=xs[ix],
                    y1_m=ys[iy],
                    x2_m=xs[ix + 1],
                    y2_m=ys[iy],
                    b_mm=pre.main_beam_b_mm,
                    h_mm=pre.main_beam_h_mm,
                    active=True,
                    is_secondary=False,
                    position_role=("Dầm biên" if (iy == 0 or iy == len(y_labels) - 1) else "Dầm giữa"),
                )
            )

    for ix, x_lbl in enumerate(x_labels):
        for iy in range(len(grid.y_spans_m)):
            beams.append(
                StoryBeam(
                    beam_id=f"BY-{x_lbl}-{iy}",
                    label=f"DD-{x_lbl}({y_labels[iy]}-{y_labels[iy + 1]})",
                    beam_type="Dầm dọc",
                    x1_m=xs[ix],
                    y1_m=ys[iy],
                    x2_m=xs[ix],
                    y2_m=ys[iy + 1],
                    b_mm=pre.sec_beam_b_mm,
                    h_mm=pre.sec_beam_h_mm,
                    active=True,
                    is_secondary=False,
                    position_role=("Dầm biên" if (ix == 0 or ix == len(x_labels) - 1) else "Dầm giữa"),
                )
            )
    return beams


def generate_default_walls(grid: GridSystem, preset: str = "typical") -> List[WallSegment]:
    walls: List[WallSegment] = []
    x_labels = grid.x_labels
    y_labels = grid.y_labels

    for iy, y_lbl in enumerate(y_labels):
        is_front = iy == 0
        is_back = iy == len(y_labels) - 1
        is_facade = is_front or is_back
        for ix, span in enumerate(grid.x_spans_m):
            if preset == "ground":
                thick = 200 if is_facade else 0
                opening = 0.50 if is_front else (0.20 if is_back else 0.0)
            elif preset == "roof":
                thick = 200 if is_facade else 0
                opening = 0.0
            else:
                thick = 200 if is_facade else 100
                opening = 0.30 if is_facade else 0.15

            walls.append(
                WallSegment(
                    segment_id=f"X-{y_lbl}-{ix}",
                    direction="X",
                    axis_label=y_lbl,
                    span_index=ix,
                    span_name=f"Trục {y_lbl} ({x_labels[ix]}–{x_labels[ix + 1]})",
                    length_m=span,
                    thickness_mm=thick,
                    opening_ratio=opening,
                    beam_id=f"BX-{y_lbl}-{ix}",
                )
            )

    for ix, x_lbl in enumerate(x_labels):
        is_side = (ix == 0) or (ix == len(x_labels) - 1)
        for iy, span in enumerate(grid.y_spans_m):
            if preset in ("roof", "ground"):
                thick = 200 if is_side else 0
                opening = 0.0
            else:
                thick = 200 if is_side else 100
                opening = 0.0 if is_side else 0.15

            walls.append(
                WallSegment(
                    segment_id=f"Y-{x_lbl}-{iy}",
                    direction="Y",
                    axis_label=x_lbl,
                    span_index=iy,
                    span_name=f"Trục {x_lbl} ({y_labels[iy]}–{y_labels[iy + 1]})",
                    length_m=span,
                    thickness_mm=thick,
                    opening_ratio=opening,
                    beam_id=f"BY-{x_lbl}-{iy}",
                )
            )
    return walls


@dataclass
class SeismicConfig:
    """Cấu hình tải trọng Động đất theo TCVN 9386:2012 (đồng bộ 6 bước)."""
    enabled: bool = False
    region_key: str = "TP. Hồ Chí Minh (Nội thành, Tân Phú, Thủ Đức)"
    agR_g: float = 0.0806               # Gia tốc nền tham chiếu a_gR (theo đơn vị g — Phụ lục H)
    ground_type: str = "C"              # Loại nền đất A | B | C | D | E (Bảng 3.1 & 3.2)
    importance_class_eq: str = "II"     # Cấp tầm quan trọng I..IV -> gamma_I (Bảng 4.3)
    ductility_class: str = "DCM"        # Cấp dẻo kết cấu: DCL | DCM (Bảng 5.1)
    behavior_factor_q: float = 3.0      # Hệ số ứng xử q (DCL=1.5; DCM=2.0..3.9)
    psi_2: float = 0.30                 # Hệ số tổ hợp gần thường xuyên (nhà ở Khu A = 0.30)
    phi_eq: float = 0.80                # Hệ số phi tính psi_Ei = phi * psi_2i (tầng giữa)
    drift_nu: float = 0.50              # Hệ số chiết giảm nu kiểm tra lệch tầng TTGHSD (§4.4.3.2)
    drift_limit_ratio: float = 0.005    # Giới hạn d_r*nu/h: 0.005 (tường gạch giòn) | 0.0075 | 0.010
    eccentricity_ratio: float = 0.05    # Độ lệch tâm ngẫu nhiên e_ai = 0.05*L_i (§4.3.2)


