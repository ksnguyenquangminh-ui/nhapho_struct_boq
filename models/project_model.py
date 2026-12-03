"""Dataclass lưu lưới trục chuẩn dùng chung, mặt bằng Dầm - Sàn, Cầu thang, Cột & Tải trọng riêng từng tầng."""

from dataclasses import asdict, dataclass, field
from datetime import datetime
from typing import Any, Dict, List, Tuple
from models.site_management_model import SiteManagementData

BAY_MODES = ["Sàn chính", "Sân thượng", "Cầu thang", "Trống"]
BEAM_TYPES = ["Dầm chính", "Dầm dọc", "Dầm phụ"]
WALL_BRICK_TYPES = [
    "tuong_gach_ong_xay_vua",
    "tuong_gach_dac",
    "tuong_gach_nhe_aac",
    "vach_thach_cao_kinh",
]
STAIR_ANCHORS = ["Trái", "Phải", "Dưới", "Trên"]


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
    bay_modes: Dict[str, str] = field(default_factory=dict)
    bay_thickness_mm: Dict[str, int] = field(default_factory=dict)   # Chiều dày riêng từng ô sàn (mm)
    column_sections: Dict[str, List[int]] = field(default_factory=dict)  # {"1-A": [b_mm, h_mm]} riêng từng cột từng tầng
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


@dataclass
class ProjectInfo:
    project_name: str = "Nhà phố dân dụng 4 tầng"
    location: str = "TP. Hồ Chí Minh"
    client_name: str = ""
    engineer_name: str = ""
    wind_zone: str = "II"
    terrain_category: str = "C"
    importance_class: str = "C2 (Nhà ở dân dụng tiêu chuẩn < 7 tầng)"
    building_grade: str = "Tự động theo quy mô"
    created_at: str = field(default_factory=lambda: datetime.now().strftime("%Y-%m-%d %H:%M"))
    materials: MaterialSelection = field(default_factory=MaterialSelection)
    grid: GridSystem = field(default_factory=GridSystem)
    soil: SoilConfig = field(default_factory=SoilConfig)
    walls: List[WallSegment] = field(default_factory=list)
    preliminary: PreliminarySizingConfig = field(default_factory=PreliminarySizingConfig)
    foundation_prelim_dims: Dict[str, List[int]] = field(default_factory=dict)  # VD: {"DC-1-A": [n_coc, H_dai]}
    stairwell: StairwellConfig = field(default_factory=StairwellConfig)
    elevator: ElevatorConfig = field(default_factory=ElevatorConfig)
    basement: BasementConfig = field(default_factory=BasementConfig)
    planted_columns: List[PlantedColumnConfig] = field(default_factory=list)
    column_layout: Dict[str, Dict[str, Any]] = field(default_factory=dict)  # Định vị & bật/tắt từng cột (Cột góc/biên/giữa)
    column_draw_confirmed: bool = False       # Đã bấm 'Xác nhận vẽ cột' ở Tab Cột
    beam_draw_confirmed: Dict[str, bool] = field(default_factory=dict)   # Trạng thái đã bấm 'Xác nhận vẽ dầm' theo tầng
    slab_draw_confirmed: Dict[str, bool] = field(default_factory=dict)   # Trạng thái đã bấm 'Xác nhận vẽ sàn' theo tầng
    finishing_presets: Dict[str, List[Dict[str, Any]]] = field(default_factory=dict)
    wind_gf: float = 0.85
    wind_side_exposure: str = "Độc lập (không che chắn)"
    wind_neighbor_height_m: float = 0.0
    parapet_height_m: float = 1.0
    balcony_railing_kN_m: float = 0.0         # Tải đường tiêu chuẩn lan can đầu ban công (kN/m)
    use_live_load_reduction: bool = False     # Bật/tắt hệ số giảm hoạt tải theo số tầng ψ_n (TCVN 2737 §8.3.3)
    special_loads: List[SpecialLoadItem] = field(default_factory=list)
    analysis_mode: str = "2D"                # Nguồn nội lực FEM chuyển sang Bước 4–5–6 ("2D" | "3D")
    rigid_diaphragm_3d: bool = True           # Bật/tắt Sàn cứng (Master-Slave Rigid Diaphragm) cho mô hình 3D
    enable_timoshenko_rigid_zones: bool = False  # Bật/tắt biến dạng cắt Timoshenko & vùng nút cứng (TCVN 5574 & 9386 §4.3.1)
    rigid_zone_factor: float = 0.50              # Hệ số cứng hóa vùng nút giao dầm-cột (0.0..1.0; khuyến nghị 0.50 cho BTCT)
    enable_seismic_rsa_cqc: bool = False         # Bật/tắt Phân tích Phổ phản ứng đa Mode RSA-CQC/SRSS (TCVN 9386 §4.3.3.3)
    rsa_combination_rule: str = "CQC"            # Quy tắc tổ hợp đa mode ("CQC" | "SRSS")
    rsa_damping_ratio: float = 0.05              # Tỷ số cản nhớt kết cấu zeta (5% cho BTCT theo TCVN 9386 §3.2.2.2)
    enable_global_stability_check: bool = False  # Bật/tắt Kiểm tra Ổn định Chống lật & Chống trượt tổng thể (TCVN 2737/9362/9386)
    seismic: SeismicConfig = field(default_factory=SeismicConfig)
    site_management: SiteManagementData = field(default_factory=SiteManagementData)
    stories: List[StoryConfig] = field(
        default_factory=lambda: [
            StoryConfig("Tầng 1", 3.8, "A1_PHONG_O", False),
            StoryConfig("Tầng 2", 3.4, "A1_PHONG_O", False),
            StoryConfig("Tầng 3", 3.4, "A1_PHONG_O", False),
            StoryConfig("Tầng 4", 3.2, "I1_SAN_THUONG", True),
        ]
    )

    def get_bay_mode(self, story: StoryConfig, ix: int, iy: int) -> str:
        key = f"{ix}-{iy}"
        if story.bay_modes and key in story.bay_modes:
            return story.bay_modes[key]
        return "Sàn chính"

    def get_bay_thickness_mm(self, story: StoryConfig, ix: int, iy: int) -> int:
        key = f"{ix}-{iy}"
        if story.bay_thickness_mm and key in story.bay_thickness_mm:
            return int(story.bay_thickness_mm[key])
        return int(self.preliminary.slab_h_mm)

    def get_bay_load_config(self, story: StoryConfig, bay_key: str) -> SlabLoadConfig:
        """Lấy cấu hình Tĩnh/Hoạt tải riêng cho ô sàn (hoặc BC-FRONT / BC-REAR)."""
        if story.bay_loads and bay_key in story.bay_loads:
            return story.bay_loads[bay_key]
        return SlabLoadConfig()

    def get_bay_partition_walls(self, story: StoryConfig, bay_key: str) -> List[SlabPartitionWall]:
        """Trả về danh sách các đoạn tường ngăn đặt trực tiếp trên ô sàn bay_key."""
        return [w for w in story.slab_partition_walls if w.bay_key == bay_key and w.length_m > 0 and w.thickness_mm > 0]

    def is_stairwell_on_story(self, story_index: int) -> bool:
        sw = self.stairwell
        return bool(sw.enabled and sw.start_story_index <= story_index <= sw.end_story_index)

    def get_elevator_bay(self) -> Tuple[int, int]:
        """Trả về ô lưới (ix, iy) chứa giếng thang máy (ưu tiên lồng trong ô cầu thang nếu bật inside_stair_u3)."""
        ev = self.elevator
        nx = max(1, len(self.grid.x_spans_m))
        ny = max(1, len(self.grid.y_spans_m))
        if ev.inside_stair_u3 and self.stairwell.enabled:
            ix = max(0, min(int(self.stairwell.bay_ix), nx - 1))
            iy = max(0, min(int(self.stairwell.bay_iy), ny - 1))
            return ix, iy
        ix = max(0, min(int(ev.bay_ix), nx - 1))
        iy = max(0, min(int(ev.bay_iy), ny - 1))
        return ix, iy

    def is_elevator_on_story(self, story_index: int) -> bool:
        ev = self.elevator
        if not ev.enabled or not self.stories:
            return False
        s0 = max(0, min(int(ev.start_story_index), len(self.stories) - 1))
        s1 = max(s0, min(int(ev.end_story_index), len(self.stories) - 1))
        return s0 <= int(story_index) <= s1

    def get_elevator_rect_in_bay(self, story_index: int) -> Tuple[float, float, float, float] | None:
        """Trả về tọa độ (x0, y0, x1, y1) (m) của giếng thang máy tại tầng story_index, hoặc None nếu không bật."""
        if not self.is_elevator_on_story(story_index):
            return None
        ev = self.elevator
        ix, iy = self.get_elevator_bay()
        xs = self.grid.x_coords_m
        ys = self.grid.y_coords_m
        bx0, bx1 = xs[ix], xs[ix + 1]
        by0, by1 = ys[iy], ys[iy + 1]
        w = max(1.0, float(ev.shaft_w_m or 1.6))
        l = max(1.0, float(ev.shaft_l_m or 1.6))
        sw_rect = self.get_stairwell_rect_in_bay(story_index, ix, iy) if (ev.inside_stair_u3 and self.stairwell.enabled) else None
        if sw_rect is not None:
            rx0, ry0, rx1, ry1 = sw_rect
            w_use = min(w, max(0.9, (rx1 - rx0) * 0.62))
            l_use = min(l, max(0.9, (ry1 - ry0) * 0.62))
            cx = 0.5 * (rx0 + rx1)
            cy = 0.5 * (ry0 + ry1)
        else:
            w_use = min(w, max(0.9, (bx1 - bx0) - 0.2))
            l_use = min(l, max(0.9, (by1 - by0) - 0.2))
            cx = 0.5 * (bx0 + bx1)
            cy = 0.5 * (by0 + by1)
        return (round(cx - 0.5 * w_use, 3), round(cy - 0.5 * l_use, 3), round(cx + 0.5 * w_use, 3), round(cy + 0.5 * l_use, 3))

    def get_elevator_void_rect_in_bay(
        self, story_index: int, ix: int, iy: int
    ) -> Tuple[float, float, float, float] | None:
        """
        Trả về tọa độ lỗ mở sàn giếng thang máy (x0, y0, x1, y1) trong ô lưới (ix, iy) tại tầng story_index
        để trừ diện tích bản sàn (chỉ áp dụng khi thang máy đặt tại ô riêng, không lồng trong ô cầu thang bộ).
        """
        ev = self.elevator
        if not ev.enabled or not self.is_elevator_on_story(story_index):
            return None
        if ev.inside_stair_u3 and self.stairwell.enabled:
            return None
        if self.get_elevator_bay() != (int(ix), int(iy)):
            return None
        return self.get_elevator_rect_in_bay(story_index)

    def get_basement_elevations(self) -> Dict[str, Any]:
        """Quy ước cao độ thực tế thống nhất cho Bán hầm / Tầng hầm, Đỉnh móng, Giằng móng và Hố pit."""
        bm = getattr(self, "basement", None)
        enabled = bool(bm is not None and getattr(bm, "enabled", False))
        neck_raw = max(0.0, round(float(getattr(self.soil, "foundation_neck_height_m", 0.0) or 0.0), 4))
        if not enabled:
            return {
                "enabled": False,
                "mode": "ban_ham",
                "label": "Cổ móng",
                "clear_height_m": 0.0,
                "bottom_slab_m": 0.0,
                "z_top_m": 0.0,
                "z_floor_m": 0.0,
                "z_bottom_m": -neck_raw,
                "fem_sub_col_height_m": neck_raw,
                "foundation_top_depth_m": neck_raw,
                "z_pit_top_m": 0.0,
            }
        mode = str(getattr(bm, "mode", "ban_ham") or "ban_ham")
        lbl = "Bán hầm" if mode == "ban_ham" else "Tầng hầm"
        ch_m = max(1.80, round(float(getattr(bm, "clear_height_m", 2.40) or 2.40), 4))
        tb_m = max(0.20, round(float(getattr(bm, "bottom_slab_mm", 300) or 300) / 1000.0, 4))
        tot_d = round(ch_m + tb_m, 4)
        return {
            "enabled": True,
            "mode": mode,
            "label": lbl,
            "clear_height_m": ch_m,
            "bottom_slab_m": tb_m,
            "z_top_m": 0.0,
            "z_floor_m": -ch_m,
            "z_bottom_m": -tot_d,
            "fem_sub_col_height_m": ch_m,
            "foundation_top_depth_m": tot_d,
            "z_pit_top_m": -ch_m,
        }

    def get_basement_above_ground_m(self) -> float:
        """Chiều cao phần nổi trên mặt đất tự nhiên của Bán hầm (m); bằng 0 khi không hầm hoặc hầm chìm."""
        bm = getattr(self, "basement", None)
        if bm is None or not getattr(bm, "enabled", False):
            return 0.0
        mode = str(getattr(bm, "mode", "ban_ham") or "ban_ham")
        if mode == "ham_chim":
            return 0.0
        ch_m = max(1.80, min(4.20, float(getattr(bm, "clear_height_m", 2.40) or 2.40)))
        raw_buried = max(0.80, float(getattr(bm, "buried_depth_m", 1.60) or 1.60))
        buried_d = min(raw_buried, ch_m)
        return round(max(0.0, ch_m - buried_d), 3)

    def get_effective_foundation_embedment_m(self) -> float:
        """
        Chiều sâu chôn móng hiệu lực Df_eff (m) tính từ mặt sàn chịu tải ngay trên móng
        (mặt đất tự nhiên khi không hầm; mặt sàn tầng hầm khi bật hầm vì đất trong lòng hầm đã đào bỏ).
        """
        df_raw = max(0.50, round(float(getattr(self.soil, "foundation_depth_m", 1.50) or 1.50), 3))
        elevs = self.get_basement_elevations()
        if not elevs.get("enabled"):
            return df_raw
        ch_m = float(elevs.get("clear_height_m", 2.40) or 2.40)
        tb_m = float(elevs.get("bottom_slab_m", 0.30) or 0.30)
        if df_raw > ch_m + 0.40:
            return max(0.60, round(df_raw - ch_m, 3))
        return round(min(max(0.60, df_raw), max(0.90, tb_m + 0.65)), 3)

    def get_sub_column_role_labels(self) -> Dict[str, Any]:
        """Trả về bộ nhãn chuẩn đồng bộ giữa Cổ móng (khi không hầm) và Cột Tầng hầm / Bán hầm (khi bật hầm)."""
        elevs = self.get_basement_elevations()
        if elevs.get("enabled"):
            mode_lbl = str(elevs.get("label", "Tầng hầm"))
            ch_m = float(elevs.get("clear_height_m", 2.40) or 2.40)
            tb_m = float(elevs.get("bottom_slab_m", 0.30) or 0.30)
            return {
                "is_basement": True,
                "mode_label": mode_lbl,
                "col_label": f"Cột {mode_lbl}",
                "code_prefix": "CH",
                "height_sym": "H_hầm",
                "height_m": ch_m,
                "bottom_slab_m": tb_m,
                "plinth_label": "Dầm nắp hầm / Đà kiềng",
            }
        nh_m = max(0.0, round(float(getattr(self.soil, "foundation_neck_height_m", 0.0) or 0.0), 3))
        return {
            "is_basement": False,
            "mode_label": "Cổ móng",
            "col_label": "Cổ móng",
            "code_prefix": "CM",
            "height_sym": "H_cổ",
            "height_m": nh_m,
            "bottom_slab_m": 0.0,
            "plinth_label": "Đà kiềng",
        }

    def get_basement_column_section_mm(self, axis_id: str) -> Tuple[int, int]:
        """Lấy tiết diện (b_mm, h_mm) của cột tầng hầm tại nút axis_id (mặc định đồng bộ theo cột Tầng 1)."""
        bm = getattr(self, "basement", None)
        if bm is not None and getattr(bm, "column_sections", None) and axis_id in bm.column_sections:
            pair = bm.column_sections[axis_id]
            if len(pair) >= 2:
                return int(pair[0]), int(pair[1])
        if self.stories:
            return self.get_column_section_mm(self.stories[0], axis_id)
        return int(self.preliminary.col_b_mm), int(self.preliminary.col_h_mm)

    def set_basement_column_section_mm(self, axis_id: str, b_mm: int, h_mm: int) -> None:
        """Gán tiết diện (b_mm, h_mm) riêng cho cột tầng hầm tại nút axis_id."""
        if getattr(self, "basement", None) is not None:
            self.basement.column_sections[axis_id] = [int(b_mm), int(h_mm)]

    def get_planted_column_geometry(self, pc: PlantedColumnConfig) -> Dict[str, Any] | None:
        """Giải mã hình học & dầm chuyển đỡ 1 cột cấy theo hệ lưới và danh sách tầng hiện hành."""
        if not bool(getattr(pc, "enabled", True)) or len(self.stories) < 2:
            return None
        n_st = len(self.stories)
        t_idx = max(0, min(int(pc.transfer_story_index), n_st - 2))
        s_start = t_idx + 1
        s_end = max(s_start, min(int(pc.end_story_index), n_st - 1))

        dir_u = str(pc.beam_direction or "X").upper()
        if dir_u not in ("X", "Y"):
            dir_u = "X"
        x_spans = self.grid.x_spans_m
        y_spans = self.grid.y_spans_m
        x_labels = self.grid.x_labels
        y_labels = self.grid.y_labels
        x_coords = self.grid.x_coords_m
        y_coords = self.grid.y_coords_m

        if dir_u == "X":
            ax_lbl = pc.axis_label if pc.axis_label in y_labels else y_labels[0]
            iy = y_labels.index(ax_lbl)
            sp_idx = max(0, min(int(pc.span_index), len(x_spans) - 1))
            span_m = float(x_spans[sp_idx])
            r_pos = max(0.15, min(0.85, float(pc.pos_ratio or 0.50)))
            a_m = round(r_pos * span_m, 3)
            x_m = round(x_coords[sp_idx] + a_m, 3)
            y_m = round(y_coords[iy], 3)
            grid_eid = f"BX-{ax_lbl}-{sp_idx}"
            node_i = make_column_axis_id(x_labels[sp_idx], ax_lbl)
            node_j = make_column_axis_id(x_labels[sp_idx + 1], ax_lbl)
            def_b_lbl = f"DC-{ax_lbl}({x_labels[sp_idx]}-{x_labels[sp_idx + 1]})"
            def_b, def_h = int(self.preliminary.main_beam_b_mm), int(self.preliminary.main_beam_h_mm)
        else:
            ax_lbl = pc.axis_label if pc.axis_label in x_labels else x_labels[0]
            ix = x_labels.index(ax_lbl)
            sp_idx = max(0, min(int(pc.span_index), len(y_spans) - 1))
            span_m = float(y_spans[sp_idx])
            r_pos = max(0.15, min(0.85, float(pc.pos_ratio or 0.50)))
            a_m = round(r_pos * span_m, 3)
            x_m = round(x_coords[ix], 3)
            y_m = round(y_coords[sp_idx] + a_m, 3)
            grid_eid = f"BY-{ax_lbl}-{sp_idx}"
            node_i = make_column_axis_id(ax_lbl, y_labels[sp_idx])
            node_j = make_column_axis_id(ax_lbl, y_labels[sp_idx + 1])
            def_b_lbl = f"DD-{ax_lbl}({y_labels[sp_idx]}-{y_labels[sp_idx + 1]})"
            def_b, def_h = int(self.preliminary.sec_beam_b_mm), int(self.preliminary.sec_beam_h_mm)

        t_story = self.stories[t_idx]
        bm_obj = self.find_grid_beam(t_story, dir_u, ax_lbl, sp_idx)
        bm_b = int(bm_obj.b_mm) if bm_obj is not None else def_b
        bm_h = int(bm_obj.h_mm) if bm_obj is not None else def_h
        bm_lbl = (bm_obj.label if bm_obj is not None and bm_obj.label else def_b_lbl)
        t_beam_full_id = make_beam_full_id(bm_lbl, t_idx)

        range_lbl = (
            self.stories[s_start].name
            if s_start == s_end
            else f"{self.stories[s_start].name} → {self.stories[s_end].name}"
        )
        return {
            "grid_beam_id": grid_eid,
            "transfer_beam_id": t_beam_full_id,
            "transfer_beam_label": bm_lbl,
            "transfer_s_idx": t_idx,
            "transfer_story_name": get_story_slab_level_name(self.stories, t_idx),
            "start_s_idx": s_start,
            "end_s_idx": s_end,
            "story_range_label": range_lbl,
            "beam_direction": dir_u,
            "axis_label": ax_lbl,
            "span_index": sp_idx,
            "span_m": span_m,
            "pos_ratio": r_pos,
            "a_m": a_m,
            "pos_m": a_m,
            "x_m": x_m,
            "y_m": y_m,
            "node_i": node_i,
            "node_j": node_j,
            "beam_b_mm": bm_b,
            "beam_h_mm": bm_h,
            "col_b_mm": max(180, int(pc.b_mm or 200)),
            "col_h_mm": max(200, int(pc.h_mm or 300)),
        }

    def calc_planted_column_base_loads(self, pc: PlantedColumnConfig) -> Dict[str, float]:
        """Tính thống nhất tải tập trung chân cột cấy (chưa nhân γ_n) dùng chung cho Tab 2, FEM Tab 3 & Bước 4."""
        geom = self.get_planted_column_geometry(pc)
        if geom is None:
            return {
                "g_std_kN": 0.0, "g_des_kN": 0.0, "q_std_kN": 0.0, "q_des_kN": 0.0,
                "total_std_kN": 0.0, "total_des_kN": 0.0, "n_stories_above": 0, "total_height_m": 0.0,
            }
        s_start = int(geom["start_s_idx"])
        s_end = int(geom["end_s_idx"])
        cb_m = float(geom["col_b_mm"]) / 1000.0
        ch_m = float(geom["col_h_mm"]) / 1000.0
        trib_a = max(0.0, float(pc.trib_area_m2 or 0.0))
        h_s_m = max(0.10, float(self.preliminary.slab_h_mm or 120) / 1000.0)

        g_std = 0.0
        g_des = 0.0
        q_std = 0.0
        q_des = 0.0
        tot_h = 0.0

        for si in range(s_start, s_end + 1):
            st = self.stories[si]
            h_m = max(2.2, float(st.height_m or 3.4))
            tot_h += h_m
            # Tự trọng đoạn cột cấy
            g_col_k = cb_m * ch_m * h_m * 25.0
            g_std += g_col_k
            g_des += 1.10 * g_col_k
            # Tải sàn + hoàn thiện + tường quy đổi trên diện tích truyền tải cột cấy
            if trib_a > 1e-6:
                g_flr_k = (h_s_m * 25.0 + 1.50 + (0.50 if st.is_roof else 2.20)) * trib_a
                q_flr_k = (0.75 if st.is_roof else 1.50) * trib_a
                g_std += g_flr_k
                g_des += 1.15 * g_flr_k
                q_std += q_flr_k
                q_des += 1.30 * q_flr_k

        ex_g = max(0.0, float(pc.extra_gk_kN or 0.0))
        ex_q = max(0.0, float(pc.extra_qk_kN or 0.0))
        g_std += ex_g
        g_des += 1.15 * ex_g
        q_std += ex_q
        q_des += 1.30 * ex_q

        return {
            "g_std_kN": round(g_std, 2),
            "g_des_kN": round(g_des, 2),
            "q_std_kN": round(q_std, 2),
            "q_des_kN": round(q_des, 2),
            "total_std_kN": round(g_std + q_std, 2),
            "total_des_kN": round(g_des + q_des, 2),
            "n_stories_above": int(s_end - s_start + 1),
            "total_height_m": round(tot_h, 2),
        }

    def get_effective_special_loads(self) -> List[SpecialLoadItem]:
        """Trả về danh sách tải trọng đặc biệt người dùng khai báo + tải tự sinh từ Thang máy gia đình (nếu bật)."""
        out = list(self.special_loads or [])
        ev = self.elevator
        if not ev.enabled or not self.stories:
            return out
        ix, iy = self.get_elevator_bay()
        bay_key = f"{ix}-{iy}"
        s0 = max(0, min(int(ev.start_story_index), len(self.stories) - 1))
        s1 = max(s0, min(int(ev.end_story_index), len(self.stories) - 1))
        w = max(1.0, float(ev.shaft_w_m or 1.6))
        l = max(1.0, float(ev.shaft_l_m or 1.6))
        perim = 2.0 * (w + l)
        cap_kN = max(2.5, float(ev.capacity_kg or 450) * 0.01)
        cabin_dead_kN = 5.5 + 0.85 * cap_kN
        counterweight_kN = cabin_dead_kN + 0.45 * cap_kN
        machine_dead_kN = (6.5 if ev.machine_roomless else 10.5) + 0.35 * cap_kN
        for s_idx in range(s0, s1 + 1):
            h_st = max(2.2, float(self.stories[s_idx].height_m))
            if ev.shaft_type == "vach_btct":
                tw = max(0.14, float(ev.wall_thick_mm or 180) / 1000.0)
                # Trừ ~20% diện tích cửa tầng thang máy
                g_shaft = (perim * h_st * tw * 0.80) * 25.0
            else:
                bc = max(0.18, float(ev.col_size_mm or 200) / 1000.0)
                v_cols = 4.0 * (bc ** 2) * h_st
                v_ties = 2.0 * perim * (bc * 0.20)
                g_brick = max(0.0, (perim * h_st * 0.72) * 0.11 * 18.0)
                g_shaft = (v_cols + v_ties) * 25.0 + g_brick
            g_story = round(g_shaft + 1.5, 2)
            q_story = 0.0
            if s_idx == s1:
                # Tầng đỉnh giếng chịu thêm dầm đỉnh + máy kéo + tải treo cabin & đối trọng
                g_top = machine_dead_kN + cabin_dead_kN + counterweight_kN
                g_story = round(g_story + g_top, 2)
                q_story = round(cap_kN * 1.5, 2)
            out.append(
                SpecialLoadItem(
                    load_id=f"EV-S{s_idx + 1}",
                    name=f"Thang máy {ev.capacity_kg}kg ({self.stories[s_idx].name})",
                    story_index=s_idx,
                    bay_key=bay_key,
                    gk_kN=g_story,
                    qk_kN=q_story,
                    gamma_f_g=1.1,
                    gamma_f_q=1.3,
                )
            )
        return out

    def get_stairwell_rect_in_bay(
        self, story_index: int, ix: int, iy: int
    ) -> Tuple[float, float, float, float] | None:
        """
        Trả về tọa độ hình chữ nhật (x0, y0, x1, y1) của ô cầu thang nếu nằm trong ô lưới (ix, iy)
        tại tầng story_index; trả về None nếu ô không có cầu thang.
        """
        if story_index < 0 or story_index >= len(self.stories):
            return None
        xs = self.grid.x_coords_m
        ys = self.grid.y_coords_m
        if ix < 0 or ix >= len(self.grid.x_spans_m) or iy < 0 or iy >= len(self.grid.y_spans_m):
            return None

        bx0, bx1 = xs[ix], xs[ix + 1]
        by0, by1 = ys[iy], ys[iy + 1]
        story = self.stories[story_index]
        mode = self.get_bay_mode(story, ix, iy)

        sw = self.stairwell
        if self.is_stairwell_on_story(story_index) and sw.bay_ix == ix and sw.bay_iy == iy:
            if sw.full_bay:
                return (bx0, by0, bx1, by1)
            w_st = min(max(0.8, float(sw.width_m)), bx1 - bx0)
            l_st = min(max(0.8, float(sw.length_m)), by1 - by0)
            if sw.anchor == "Phải":
                return (round(bx1 - w_st, 3), by0, bx1, round(by0 + l_st, 3))
            if sw.anchor == "Trên":
                return (bx0, round(by1 - l_st, 3), round(bx0 + w_st, 3), by1)
            if sw.anchor == "Dưới":
                return (bx0, by0, round(bx0 + w_st, 3), round(by0 + l_st, 3))
            # Mặc định: "Trái"
            return (bx0, by0, round(bx0 + w_st, 3), round(by0 + l_st, 3))

        if mode == "Cầu thang":
            return (bx0, by0, bx1, by1)
        return None

    def analyze_bay_stairwell_geometry(
        self, story_index: int, ix: int, iy: int
    ) -> Dict[str, Any]:
        """
        Phân tích đồng bộ hình học lỗ mở cầu thang trong ô lưới (ix, iy) tại tầng story_index
        cho toàn bộ Bước 4 (Thiết kế sàn), Bước 5 (BOQ & BBS) và Bản vẽ 2D/DXF.
        - Trả về kích thước thiết kế thực tế của phần bản sàn còn lại (nếu lỗ cắt suốt 1 chiều ô),
          cờ chống trừ kép BOQ (`opening_deducted_in_dims`, `unsubtracted_void_m2`),
          hình chữ nhật sàn còn lại lớn nhất (`rem_rect`) và danh sách mép tự do cắt sàn (`free_edges`).
        """
        xs = self.grid.x_coords_m
        ys = self.grid.y_coords_m
        bx0, bx1 = float(xs[ix]), float(xs[ix + 1])
        by0, by1 = float(ys[iy]), float(ys[iy + 1])
        lx = max(0.0, bx1 - bx0)
        ly = max(0.0, by1 - by0)
        bay_area = lx * ly
        story = self.stories[story_index] if 0 <= story_index < len(self.stories) else None
        mode = self.get_bay_mode(story, ix, iy) if story is not None else "Sàn chính"
        sw_rect = self.get_stairwell_rect_in_bay(story_index, ix, iy)

        if mode in ("Trống", "Cầu thang"):
            return {
                "bay_rect": (bx0, by0, bx1, by1),
                "sw_rect": sw_rect if mode == "Cầu thang" else None,
                "bay_area_m2": round(bay_area, 4),
                "sw_area_m2": round(bay_area if mode == "Cầu thang" else 0.0, 4),
                "net_area_m2": 0.0,
                "is_full_opening": True,
                "is_strip_cut": False,
                "rem_rect": None,
                "design_lx_m": 0.0,
                "design_ly_m": 0.0,
                "opening_deducted_in_dims": False,
                "unsubtracted_void_m2": 0.0,
                "free_edges": [],
            }

        ev_void = self.get_elevator_void_rect_in_bay(story_index, ix, iy)
        ev_void_area = 0.0
        if ev_void is not None:
            ex0_v = max(bx0, min(bx1, float(ev_void[0])))
            ey0_v = max(by0, min(by1, float(ev_void[1])))
            ex1_v = max(ex0_v, min(bx1, float(ev_void[2])))
            ey1_v = max(ey0_v, min(by1, float(ev_void[3])))
            ev_void_area = max(0.0, (ex1_v - ex0_v) * (ey1_v - ey0_v))

        if sw_rect is None:
            net_ev = max(0.0, bay_area - ev_void_area)
            return {
                "bay_rect": (bx0, by0, bx1, by1),
                "sw_rect": None,
                "ev_void_rect": ev_void,
                "bay_area_m2": round(bay_area, 4),
                "sw_area_m2": 0.0,
                "elevator_opening_area_m2": round(ev_void_area, 4),
                "net_area_m2": round(net_ev, 4),
                "is_full_opening": (net_ev <= 1e-4),
                "is_strip_cut": False,
                "rem_rect": (bx0, by0, bx1, by1) if net_ev > 1e-4 else None,
                "design_lx_m": round(lx, 3) if net_ev > 1e-4 else 0.0,
                "design_ly_m": round(ly, 3) if net_ev > 1e-4 else 0.0,
                "opening_deducted_in_dims": False,
                "unsubtracted_void_m2": round(ev_void_area, 4),
                "free_edges": [],
            }

        rx0 = max(bx0, min(bx1, float(sw_rect[0])))
        ry0 = max(by0, min(by1, float(sw_rect[1])))
        rx1 = max(rx0, min(bx1, float(sw_rect[2])))
        ry1 = max(ry0, min(by1, float(sw_rect[3])))
        sw_area = max(0.0, (rx1 - rx0) * (ry1 - ry0))
        net_area = max(0.0, bay_area - sw_area)

        if net_area <= 1e-4:
            return {
                "bay_rect": (bx0, by0, bx1, by1),
                "sw_rect": (rx0, ry0, rx1, ry1),
                "bay_area_m2": round(bay_area, 4),
                "sw_area_m2": round(bay_area, 4),
                "net_area_m2": 0.0,
                "is_full_opening": True,
                "is_strip_cut": False,
                "rem_rect": None,
                "design_lx_m": 0.0,
                "design_ly_m": 0.0,
                "opening_deducted_in_dims": False,
                "unsubtracted_void_m2": 0.0,
                "free_edges": [],
            }

        tol = 0.06
        free_edges: List[Dict[str, Any]] = []
        if rx0 - bx0 > tol and (ry1 - ry0) > 0.10:
            free_edges.append({
                "side": "trái",
                "orientation": "Y",
                "x0": rx0, "y0": ry0, "x1": rx0, "y1": ry1,
                "length_m": round(ry1 - ry0, 3),
                "outward_dir": -1,
            })
        if bx1 - rx1 > tol and (ry1 - ry0) > 0.10:
            free_edges.append({
                "side": "phải",
                "orientation": "Y",
                "x0": rx1, "y0": ry0, "x1": rx1, "y1": ry1,
                "length_m": round(ry1 - ry0, 3),
                "outward_dir": 1,
            })
        if ry0 - by0 > tol and (rx1 - rx0) > 0.10:
            free_edges.append({
                "side": "dưới",
                "orientation": "X",
                "x0": rx0, "y0": ry0, "x1": rx1, "y1": ry0,
                "length_m": round(rx1 - rx0, 3),
                "outward_dir": -1,
            })
        if by1 - ry1 > tol and (rx1 - rx0) > 0.10:
            free_edges.append({
                "side": "trên",
                "orientation": "X",
                "x0": rx0, "y0": ry1, "x1": rx1, "y1": ry1,
                "length_m": round(rx1 - rx0, 3),
                "outward_dir": 1,
            })

        # Kiểm tra lỗ mở chạy suốt 1 chiều (chừa đúng 1 dải bản sàn chữ nhật còn lại)
        spans_full_y = (ry0 - by0 <= tol) and (by1 - ry1 <= tol)
        spans_full_x = (rx0 - bx0 <= tol) and (bx1 - rx1 <= tol)
        rem_candidates: List[Tuple[float, Tuple[float, float, float, float]]] = []
        if rx0 - bx0 > tol:
            r = (bx0, by0, rx0, by1)
            rem_candidates.append(((r[2] - r[0]) * (r[3] - r[1]), r))
        if bx1 - rx1 > tol:
            r = (rx1, by0, bx1, by1)
            rem_candidates.append(((r[2] - r[0]) * (r[3] - r[1]), r))
        if ry0 - by0 > tol:
            r = (bx0, by0, bx1, ry0)
            rem_candidates.append(((r[2] - r[0]) * (r[3] - r[1]), r))
        if by1 - ry1 > tol:
            r = (bx0, ry1, bx1, by1)
            rem_candidates.append(((r[2] - r[0]) * (r[3] - r[1]), r))

        rem_rect = max(rem_candidates, key=lambda it: it[0])[1] if rem_candidates else (bx0, by0, bx1, by1)
        is_strip_cut = False
        if spans_full_y and ((rx0 - bx0 <= tol) ^ (bx1 - rx1 <= tol)):
            is_strip_cut = True
            rem_rect = (rx1, by0, bx1, by1) if (rx0 - bx0 <= tol) else (bx0, by0, rx0, by1)
        elif spans_full_x and ((ry0 - by0 <= tol) ^ (by1 - ry1 <= tol)):
            is_strip_cut = True
            rem_rect = (bx0, ry1, bx1, by1) if (ry0 - by0 <= tol) else (bx0, by0, bx1, ry0)

        if is_strip_cut:
            des_lx = max(0.30, round(rem_rect[2] - rem_rect[0], 3))
            des_ly = max(0.30, round(rem_rect[3] - rem_rect[1], 3))
            opening_deducted = True
            unsub_void = 0.0
        else:
            des_lx = round(lx, 3)
            des_ly = round(ly, 3)
            opening_deducted = False
            unsub_void = round(sw_area, 4)

        return {
            "bay_rect": (bx0, by0, bx1, by1),
            "sw_rect": (rx0, ry0, rx1, ry1),
            "bay_area_m2": round(bay_area, 4),
            "sw_area_m2": round(sw_area, 4),
            "net_area_m2": round(net_area, 4),
            "is_full_opening": False,
            "is_strip_cut": is_strip_cut,
            "rem_rect": rem_rect,
            "design_lx_m": des_lx,
            "design_ly_m": des_ly,
            "opening_deducted_in_dims": opening_deducted,
            "unsubtracted_void_m2": unsub_void,
            "free_edges": free_edges,
        }

    def get_column_section_mm(self, story: StoryConfig, axis_id: str) -> Tuple[int, int]:
        """Lấy tiết diện (b_mm, h_mm) riêng của cột tại nút axis_id trong tầng story."""
        if story.column_sections and axis_id in story.column_sections:
            pair = story.column_sections[axis_id]
            if len(pair) >= 2:
                return int(pair[0]), int(pair[1])
        return int(self.preliminary.col_b_mm), int(self.preliminary.col_h_mm)

    def set_column_section_mm(self, story: StoryConfig, axis_id: str, b_mm: int, h_mm: int) -> None:
        """Gán tiết diện (b_mm, h_mm) riêng cho cột tại nút axis_id trong tầng story."""
        story.column_sections[axis_id] = [int(b_mm), int(h_mm)]

    def find_grid_beam(
        self, story: StoryConfig, direction: str, axis_label: str, span_index: int
    ) -> StoryBeam | None:
        """Tìm đúng đối tượng dầm trên lưới trục (BX-... hoặc BY-...) đã khai báo tại Tab 1."""
        target_id = f"B{direction.upper()}-{axis_label}-{span_index}"
        for b in story.beams:
            if b.beam_id == target_id:
                return b
        return None

    def get_story_walls(self, story: StoryConfig) -> List[WallSegment]:
        return story.walls if story.walls else self.walls

    def get_story_area_m2(self, story: StoryConfig) -> float:
        area = 0.0
        for ix, lx in enumerate(self.grid.x_spans_m):
            for iy, ly in enumerate(self.grid.y_spans_m):
                if self.get_bay_mode(story, ix, iy) != "Trống":
                    area += lx * ly
        area += self.grid.total_width_m * (max(0.0, story.front_cantilever_m) + max(0.0, story.rear_cantilever_m))
        return round(area, 2)

    def get_active_column_axes(self) -> List[str]:
        """Trả về danh sách các trục cột đang được chọn vẽ & tính toán."""
        from core.geometry.layout_resolver import get_active_column_axes as _get_act_cols
        return _get_act_cols(self)

    def is_column_active(self, axis_id: str) -> bool:
        """Kiểm tra giao trục axis_id có bố trí cột hay không."""
        from core.geometry.layout_resolver import is_column_active as _is_col_act
        return _is_col_act(self, axis_id)

    def get_column_placement(self, story: StoryConfig | None, axis_id: str, use_eccentric: bool = True) -> Dict[str, Any]:
        """Trả về vị trí hình học thực (tâm, độ lệch biên, hộp bao) của cột tại axis_id."""
        from core.geometry.layout_resolver import resolve_column_placement
        if story is not None:
            cb, ch = self.get_column_section_mm(story, axis_id)
        else:
            cb, ch = int(self.preliminary.col_b_mm), int(self.preliminary.col_h_mm)
        return resolve_column_placement(self, axis_id, cb, ch, use_eccentric=use_eccentric)

    def get_auto_elevator_shaft_dims(self) -> Dict[str, Any]:
        """Tự động tính kích thước giếng thang máy từ thang 3 vế khi tích 'Lồng tâm thang bộ'."""
        from core.geometry.layout_resolver import compute_auto_elevator_shaft_in_stair3
        return compute_auto_elevator_shaft_in_stair3(self)

    def ensure_story_layouts(self, force_reset: bool = False) -> None:
        """Đồng bộ ô sàn, chiều dày sàn, cột theo nút trục, tọa độ dầm lưới, cầu thang & tường theo lưới trục hiện tại."""
        valid_bay_keys = {
            f"{ix}-{iy}"
            for ix in range(len(self.grid.x_spans_m))
            for iy in range(len(self.grid.y_spans_m))
        }
        valid_load_keys = valid_bay_keys | {"BC-FRONT", "BC-REAR"}
        from core.geometry.layout_resolver import sync_column_layout_with_grid

        sync_column_layout_with_grid(self)
        valid_col_axes = {
            make_column_axis_id(x_lbl, y_lbl)
            for x_lbl in self.grid.x_labels
            for y_lbl in self.grid.y_labels
        }
        max_x = self.grid.total_width_m
        max_y = self.grid.total_length_m

        # Giới hạn chỉ số ô cầu thang & tầng áp dụng nằm gọn trong lưới trục hiện hành
        nx_bays = max(1, len(self.grid.x_spans_m))
        ny_bays = max(1, len(self.grid.y_spans_m))
        n_st = max(1, len(self.stories))
        self.stairwell.bay_ix = max(0, min(int(self.stairwell.bay_ix), nx_bays - 1))
        self.stairwell.bay_iy = max(0, min(int(self.stairwell.bay_iy), ny_bays - 1))
        self.stairwell.start_story_index = max(0, min(int(self.stairwell.start_story_index), n_st - 1))
        self.stairwell.end_story_index = max(
            self.stairwell.start_story_index,
            min(int(self.stairwell.end_story_index), n_st - 1),
        )

        # Đồng bộ danh sách tường chung (nếu dự án dùng self.walls)
        if self.walls:
            fresh_global_walls = generate_default_walls(self.grid, preset="typical")
            old_gw = {w.segment_id: w for w in self.walls}
            for nw in fresh_global_walls:
                if nw.segment_id in old_gw:
                    nw.thickness_mm = old_gw[nw.segment_id].thickness_mm
                    nw.opening_ratio = old_gw[nw.segment_id].opening_ratio
                    nw.brick_type = old_gw[nw.segment_id].brick_type
                    nw.custom_height_m = old_gw[nw.segment_id].custom_height_m
            self.walls = fresh_global_walls

        # Lọc tải đặc biệt nếu tầng/ô không còn hợp lệ
        if self.special_loads:
            self.special_loads = [
                sp
                for sp in self.special_loads
                if 0 <= sp.story_index < len(self.stories) and sp.bay_key in valid_load_keys
            ]

        for idx, story in enumerate(self.stories):
            # 1. Ô sàn & chiều dày riêng từng ô
            if force_reset or set(story.bay_modes.keys()) != valid_bay_keys:
                old_modes = dict(story.bay_modes)
                fresh = generate_default_bay_modes(self.grid, is_roof=story.is_roof)
                if not force_reset:
                    for k in valid_bay_keys:
                        if k in old_modes:
                            fresh[k] = old_modes[k]
                story.bay_modes = fresh

            if force_reset or set(story.bay_thickness_mm.keys()) != valid_bay_keys:
                old_th = dict(story.bay_thickness_mm)
                story.bay_thickness_mm = {
                    k: (int(old_th[k]) if (not force_reset and k in old_th) else int(self.preliminary.slab_h_mm))
                    for k in valid_bay_keys
                }

            if force_reset:
                story.front_cantilever_h_mm = int(self.preliminary.slab_h_mm)
                story.rear_cantilever_h_mm = int(self.preliminary.slab_h_mm)
                story.bay_loads = {}
                story.slab_partition_walls = []
            else:
                story.bay_loads = {k: v for k, v in story.bay_loads.items() if k in valid_load_keys}
                story.slab_partition_walls = [
                    pw for pw in story.slab_partition_walls if pw.bay_key in valid_bay_keys
                ]

            # 2. Tiết diện cột riêng từng nút trục trong tầng
            if force_reset or set(story.column_sections.keys()) != valid_col_axes:
                old_cols = dict(story.column_sections)
                story.column_sections = {
                    ax: (
                        [int(old_cols[ax][0]), int(old_cols[ax][1])]
                        if (not force_reset and ax in old_cols and len(old_cols[ax]) >= 2)
                        else [int(self.preliminary.col_b_mm), int(self.preliminary.col_h_mm)]
                    )
                    for ax in sorted(valid_col_axes)
                }

            # 3. Hệ dầm tầng: LUÔN đồng bộ tọa độ bám khít lưới trục mới, bảo toàn b/h/active & dầm phụ DP
            cur_grid_beams = [b for b in story.beams if not b.is_secondary]
            old_b_map = {b.beam_id: b for b in cur_grid_beams}
            fresh_beams = generate_default_story_beams(self.grid, self.preliminary)
            if not force_reset:
                for nb in fresh_beams:
                    if nb.beam_id in old_b_map:
                        ob = old_b_map[nb.beam_id]
                        nb.b_mm = ob.b_mm
                        nb.h_mm = ob.h_mm
                        nb.active = ob.active
                        nb.beam_type = ob.beam_type
                        nb.label = ob.label
                        if getattr(ob, "position_role", ""):
                            nb.position_role = ob.position_role

            cur_sec_beams: List[StoryBeam] = []
            if not force_reset:
                for sb in story.beams:
                    if not sb.is_secondary:
                        continue
                    sb.x1_m = round(min(max(0.0, sb.x1_m), max_x), 3)
                    sb.x2_m = round(min(max(0.0, sb.x2_m), max_x), 3)
                    sb.y1_m = round(min(max(0.0, sb.y1_m), max_y), 3)
                    sb.y2_m = round(min(max(0.0, sb.y2_m), max_y), 3)
                    if sb.length_m > 0.05:
                        cur_sec_beams.append(sb)
            story.beams = fresh_beams + cur_sec_beams

            # 4. Tường xây trên dầm: đồng bộ chiều dài cho cả dầm lưới & dầm phụ DP
            preset = "roof" if story.is_roof else "typical"
            old_by_id = {w.segment_id: w for w in story.walls}
            old_dp_by_bid = {
                (w.beam_id or w.segment_id): w
                for w in story.walls
                if w.direction == "DP" or (w.beam_id and not w.beam_id.startswith(("BX-", "BY-")))
            }
            new_walls = generate_default_walls(self.grid, preset=preset)
            if not force_reset and old_by_id:
                for nw in new_walls:
                    if nw.segment_id in old_by_id:
                        ow = old_by_id[nw.segment_id]
                        nw.thickness_mm = ow.thickness_mm
                        nw.opening_ratio = ow.opening_ratio
                        nw.brick_type = ow.brick_type
                        nw.custom_height_m = ow.custom_height_m

            # Tự sinh / cập nhật dòng tường cho từng dầm phụ DP đang có (mặc định 0mm = chưa xây tường)
            if not force_reset:
                for dp_i, dp_bm in enumerate(cur_sec_beams):
                    old_dp = old_dp_by_bid.get(dp_bm.beam_id)
                    new_walls.append(
                        WallSegment(
                            segment_id=f"DPW-{dp_bm.beam_id}",
                            direction="DP",
                            axis_label=dp_bm.label,
                            span_index=dp_i,
                            span_name=f"Dầm phụ {dp_bm.label}",
                            length_m=dp_bm.length_m,
                            thickness_mm=old_dp.thickness_mm if old_dp else 0,
                            opening_ratio=old_dp.opening_ratio if old_dp else 0.0,
                            brick_type=old_dp.brick_type if old_dp else "tuong_gach_ong_xay_vua",
                            beam_id=dp_bm.beam_id,
                            custom_height_m=old_dp.custom_height_m if old_dp else 0.0,
                        )
                    )
            story.walls = new_walls

    @property
    def num_stories(self) -> int:
        return len(self.stories)

    @property
    def total_height_m(self) -> float:
        return round(sum(s.height_m for s in self.stories), 2)

    @property
    def total_floor_area_m2(self) -> float:
        return round(sum(self.get_story_area_m2(s) for s in self.stories), 2)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @staticmethod
    def _safe_dc(dc_cls: Any, raw: Any) -> Any:
        """Khởi tạo dataclass an toàn: tự lọc bỏ các khóa cũ/lạ để tương thích ngược & tiến giữa các phiên bản JSON."""
        import dataclasses as _dc

        if not isinstance(raw, dict) or not raw:
            return dc_cls()
        allowed = {f.name for f in _dc.fields(dc_cls)}
        clean = {k: v for k, v in raw.items() if k in allowed}
        return dc_cls(**clean)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "ProjectInfo":
        if not isinstance(data, dict):
            data = {}
        materials = cls._safe_dc(MaterialSelection, data.get("materials", {}))
        grid = cls._safe_dc(GridSystem, data.get("grid", {}))
        soil = cls._safe_dc(SoilConfig, data.get("soil", {}))
        walls_raw = data.get("walls", [])
        walls = [cls._safe_dc(WallSegment, w) for w in walls_raw if isinstance(w, dict)] if isinstance(walls_raw, list) else []
        prelim_raw = data.get("preliminary", {})
        preliminary = cls._safe_dc(PreliminarySizingConfig, prelim_raw)
        fnd_prelim = {
            str(k): [int(v[0]), int(v[1])]
            for k, v in (data.get("foundation_prelim_dims") or {}).items()
            if isinstance(v, (list, tuple)) and len(v) >= 2
        }
        sw_raw = data.get("stairwell", {})
        stairwell = cls._safe_dc(StairwellConfig, sw_raw)
        ev_raw = data.get("elevator", {})
        elevator = cls._safe_dc(ElevatorConfig, ev_raw)
        bm_raw = data.get("basement", {})
        basement = cls._safe_dc(BasementConfig, bm_raw)
        planted_columns = [
            cls._safe_dc(PlantedColumnConfig, pc)
            for pc in (data.get("planted_columns") or [])
            if isinstance(pc, dict)
        ]
        fin_presets = data.get("finishing_presets", {})
        if not isinstance(fin_presets, dict):
            fin_presets = {}
        special_loads = [
            cls._safe_dc(SpecialLoadItem, sp)
            for sp in (data.get("special_loads") or [])
            if isinstance(sp, dict)
        ]

        stories: List[StoryConfig] = []
        for s in (data.get("stories") or []):
            if not isinstance(s, dict):
                continue
            s_walls = [cls._safe_dc(WallSegment, w) for w in (s.get("walls") or []) if isinstance(w, dict)]
            s_beams = [cls._safe_dc(StoryBeam, b) for b in (s.get("beams") or []) if isinstance(b, dict)]
            s_cols = {
                str(k): [int(v[0]), int(v[1])]
                for k, v in (s.get("column_sections") or {}).items()
                if isinstance(v, (list, tuple)) and len(v) >= 2
            }
            s_bay_loads = {
                str(k): cls._safe_dc(SlabLoadConfig, v)
                for k, v in (s.get("bay_loads") or {}).items()
                if isinstance(v, dict)
            }
            s_part_walls = [
                cls._safe_dc(SlabPartitionWall, pw)
                for pw in (s.get("slab_partition_walls") or [])
                if isinstance(pw, dict)
            ]
            stories.append(
                StoryConfig(
                    name=s.get("name", "Tầng"),
                    height_m=float(s.get("height_m", 3.4)),
                    usage=s.get("usage", "A1_PHONG_O"),
                    is_roof=bool(s.get("is_roof", False)),
                    front_cantilever_m=float(s.get("front_cantilever_m", 0.0)),
                    rear_cantilever_m=float(s.get("rear_cantilever_m", 0.0)),
                    front_cantilever_h_mm=int(s.get("front_cantilever_h_mm", preliminary.slab_h_mm)),
                    rear_cantilever_h_mm=int(s.get("rear_cantilever_h_mm", preliminary.slab_h_mm)),
                    bay_modes=dict(s.get("bay_modes", {})),
                    bay_thickness_mm={k: int(v) for k, v in s.get("bay_thickness_mm", {}).items()},
                    column_sections=s_cols,
                    beams=s_beams,
                    walls=s_walls,
                    bay_loads=s_bay_loads,
                    slab_partition_walls=s_part_walls,
                )
            )

        return cls(
            project_name=data.get("project_name", "Dự án mới"),
            location=data.get("location", "TP. Hồ Chí Minh"),
            client_name=data.get("client_name", ""),
            engineer_name=data.get("engineer_name", ""),
            wind_zone=data.get("wind_zone", "II"),
            terrain_category=data.get("terrain_category", "C"),
            importance_class=data.get("importance_class", "C2 (Nhà ở dân dụng tiêu chuẩn < 7 tầng)"),
            building_grade=data.get("building_grade", "Tự động theo quy mô"),
            created_at=data.get("created_at", datetime.now().strftime("%Y-%m-%d %H:%M")),
            materials=materials,
            grid=grid,
            soil=soil,
            walls=walls,
            preliminary=preliminary,
            foundation_prelim_dims=fnd_prelim,
            stairwell=stairwell,
            elevator=elevator,
            basement=basement,
            planted_columns=planted_columns,
            column_layout=(dict(data.get("column_layout") or {}) if isinstance(data.get("column_layout"), dict) else {}),
            column_draw_confirmed=bool(data.get("column_draw_confirmed", False)),
            beam_draw_confirmed=(dict(data.get("beam_draw_confirmed") or {}) if isinstance(data.get("beam_draw_confirmed"), dict) else {}),
            slab_draw_confirmed=(dict(data.get("slab_draw_confirmed") or {}) if isinstance(data.get("slab_draw_confirmed"), dict) else {}),
            finishing_presets=fin_presets,
            wind_gf=float(data.get("wind_gf", 0.85)),
            analysis_mode=(
                str(data.get("analysis_mode", "2D") or "2D").upper()
                if str(data.get("analysis_mode", "2D") or "2D").upper() in ("2D", "3D")
                else "2D"
            ),
            rigid_diaphragm_3d=bool(data.get("rigid_diaphragm_3d", True)),
            enable_timoshenko_rigid_zones=bool(data.get("enable_timoshenko_rigid_zones", False)),
            rigid_zone_factor=max(0.0, min(1.0, float(data.get("rigid_zone_factor", 0.50)))),
            enable_seismic_rsa_cqc=bool(data.get("enable_seismic_rsa_cqc", False)),
            rsa_combination_rule=(
                "SRSS" if str(data.get("rsa_combination_rule", "CQC") or "CQC").upper() == "SRSS" else "CQC"
            ),
            rsa_damping_ratio=max(0.01, min(0.15, float(data.get("rsa_damping_ratio", 0.05)))),
            enable_global_stability_check=bool(data.get("enable_global_stability_check", False)),
            seismic=SeismicConfig(
                enabled=bool((data.get("seismic") or {}).get("enabled", False)),
                region_key=str((data.get("seismic") or {}).get("region_key", "TP. Hồ Chí Minh (Nội thành, Tân Phú, Thủ Đức)")),
                agR_g=float((data.get("seismic") or {}).get("agR_g", 0.0806)),
                ground_type=str((data.get("seismic") or {}).get("ground_type", "C")),
                importance_class_eq=str((data.get("seismic") or {}).get("importance_class_eq", "II")),
                ductility_class=str((data.get("seismic") or {}).get("ductility_class", "DCM")),
                behavior_factor_q=float((data.get("seismic") or {}).get("behavior_factor_q", 3.0)),
                psi_2=float((data.get("seismic") or {}).get("psi_2", 0.30)),
                phi_eq=float((data.get("seismic") or {}).get("phi_eq", 0.80)),
                drift_nu=float((data.get("seismic") or {}).get("drift_nu", 0.50)),
                drift_limit_ratio=float((data.get("seismic") or {}).get("drift_limit_ratio", 0.005)),
                eccentricity_ratio=float((data.get("seismic") or {}).get("eccentricity_ratio", 0.05)),
            ),
            wind_side_exposure=str(data.get("wind_side_exposure", "Độc lập (không che chắn)") or "Độc lập (không che chắn)"),
            wind_neighbor_height_m=max(0.0, float(data.get("wind_neighbor_height_m", 0.0) or 0.0)),
            parapet_height_m=float(data.get("parapet_height_m", 1.0)),
            balcony_railing_kN_m=float(data.get("balcony_railing_kN_m", 0.0)),
            use_live_load_reduction=bool(data.get("use_live_load_reduction", False)),
            special_loads=special_loads,
            stories=stories,
            site_management=SiteManagementData.from_dict(data.get("site_management")),
        )

# --- PHAN CAP CONG TRINH THEO TT 34/2026/TT-BXD ---
BUILDING_GRADE_ORDER = ["Cấp IV", "Cấp III", "Cấp II", "Cấp I", "Cấp Đặc biệt"]
BUILDING_GRADE_OPTIONS = ["Tự động theo quy mô", "Cấp IV", "Cấp III", "Cấp II", "Cấp I"]


def classify_building_grade_tt34(info: "ProjectInfo"):
    """
    Tự động xác định Cấp công trình theo Mục 2.1.1 — Bảng 2 — Phụ lục II,
    Thông tư số 34/2026/TT-BXD (ban hành 25/06/2026, hiệu lực 01/07/2026).
    """
    raw_n_st = max(1, int(info.num_stories))
    # Ghi chú Bảng 2 TT 34/2026/TT-BXD: Tầng tum/mái có diện tích xây dựng có mái <= 30% S mái không tính vào số tầng cao
    footprint_a = max(float(info.grid.footprint_area_m2), 1e-6)
    tum_excluded = False
    if raw_n_st >= 2 and info.stories and info.stories[-1].is_roof:
        top_st = info.stories[-1]
        top_enclosed_a = sum(
            lx * ly
            for ix, lx in enumerate(info.grid.x_spans_m)
            for iy, ly in enumerate(info.grid.y_spans_m)
            if info.get_bay_mode(top_st, ix, iy) in ("Sàn chính", "Cầu thang")
        )
        if top_enclosed_a <= 0.30 * footprint_a + 1e-6:
            tum_excluded = True
    n_st = max(1, raw_n_st - 1) if tum_excluded else raw_n_st

    # Chiều cao công trình H tính đến điểm cao nhất (kể cả tường chắn mái parapet_height_m)
    parapet_h = max(0.0, float(getattr(info, "parapet_height_m", 0.0) or 0.0))
    total_h = round(float(info.total_height_m) + parapet_h, 2)

    # Tổng diện tích sàn có mái phục vụ phân cấp (không tính ô Sân thượng hở không mái)
    enclosed_s = 0.0
    for s_cfg in info.stories:
        for ix, lx in enumerate(info.grid.x_spans_m):
            for iy, ly in enumerate(info.grid.y_spans_m):
                if info.get_bay_mode(s_cfg, ix, iy) in ("Sàn chính", "Cầu thang"):
                    enclosed_s += lx * ly
        if not s_cfg.is_roof:
            enclosed_s += info.grid.total_width_m * (
                max(0.0, float(s_cfg.front_cantilever_m)) + max(0.0, float(s_cfg.rear_cantilever_m))
            )
    total_s = round(enclosed_s if enclosed_s > 0.0 else float(info.total_floor_area_m2), 2)
    all_spans = list(info.grid.x_spans_m) + list(info.grid.y_spans_m)
    max_span = max(all_spans) if all_spans else 0.0
    max_cant = max(
        [
            max(
                float(getattr(s, "front_cantilever_m", 0.0) or 0.0),
                float(getattr(s, "rear_cantilever_m", 0.0) or 0.0),
            )
            for s in info.stories
        ]
        or [0.0]
    )
    # Ghi chú 2l Bảng 2: kết cấu công xôn lấy giá trị nhịp bằng 50% giá trị quy định trong Bảng 2
    eff_span = max(max_span, 2.0 * max_cant)

    # a) Chiều cao công trình H (m): <=6 (IV), >6..28 (III), >28..75 (II), >75..H* (I), >H* (Đặc biệt)
    if total_h <= 6.0:
        g_h = "Cấp IV"
    elif total_h <= 28.0:
        g_h = "Cấp III"
    elif total_h <= 75.0:
        g_h = "Cấp II"
    elif total_h <= 200.0:
        g_h = "Cấp I"
    else:
        g_h = "Cấp Đặc biệt"

    # b) Số tầng cao: 1 (IV), 2..7 (III), 8..24 (II), 25..50 (I), >50 (Đặc biệt)
    if n_st <= 1:
        g_n = "Cấp IV"
    elif n_st <= 7:
        g_n = "Cấp III"
    elif n_st <= 24:
        g_n = "Cấp II"
    elif n_st <= 50:
        g_n = "Cấp I"
    else:
        g_n = "Cấp Đặc biệt"

    # c) Tổng diện tích sàn (m²): <1.000 (IV), 1.000..10.000 (III), >10.000..30.000 (II), >30.000 (I)
    if total_s < 1000.0:
        g_s = "Cấp IV"
    elif total_s <= 10000.0:
        g_s = "Cấp III"
    elif total_s <= 30000.0:
        g_s = "Cấp II"
    else:
        g_s = "Cấp I"

    # d) Nhịp kết cấu lớn nhất (m): <15 (IV), 15..<50 (III), 50..<100 (II), 100..200 (I), >200 (Đặc biệt)
    if eff_span < 15.0:
        g_l = "Cấp IV"
    elif eff_span < 50.0:
        g_l = "Cấp III"
    elif eff_span < 100.0:
        g_l = "Cấp II"
    elif eff_span <= 200.0:
        g_l = "Cấp I"
    else:
        g_l = "Cấp Đặc biệt"

    span_txt = f"{max_span:.2f} m" if max_span >= 2.0 * max_cant else f"{max_span:.2f} m (công xôn {max_cant:.2f} m)"
    criteria = [
        ("Số tầng cao (tầng nổi)", f"{n_st} tầng" + (" (trừ tum/mái ≤ 30%)" if tum_excluded else ""), g_n),
        ("Chiều cao công trình H (kể chắn mái)", f"{total_h:.2f} m", g_h),
        ("Tổng diện tích sàn có mái ∑S", f"{total_s:,.2f} m²", g_s),
        ("Nhịp kết cấu lớn nhất Lmax", span_txt, g_l),
    ]
    best_idx = max(BUILDING_GRADE_ORDER.index(c[2]) for c in criteria)
    auto_grade = BUILDING_GRADE_ORDER[best_idx]
    governing = [c[0] for c in criteria if c[2] == auto_grade]
    return auto_grade, criteria, governing


def resolve_effective_building_grade(info: "ProjectInfo") -> str:
    """Trả về cấp công trình hiệu lực đang áp dụng cho hồ sơ (theo TT 34/2026/TT-BXD)."""
    auto_grade, _, _ = classify_building_grade_tt34(info)
    raw = getattr(info, "building_grade", "Tự động theo quy mô")
    if not raw or raw == "Tự động theo quy mô" or raw not in BUILDING_GRADE_ORDER:
        return auto_grade
    return raw


def make_default_story_name(story_index: int) -> str:
    """Tên tầng chuẩn thống nhất: Tầng 1, Tầng 2, Tầng 3, ... (không dùng Tầng Trệt / Lầu X)."""
    return f"Tầng {int(story_index) + 1}"


def get_story_slab_level_name(stories: List[StoryConfig], story_index: int) -> str:
    """
    Tên mặt bằng Dầm – Sàn nằm tại ĐỈNH của đợt cột `story_index`:
    - Đợt cột Tầng 1 (idx=0) -> Sàn Tầng 2 (+3.80)
    - Đợt cột Tầng 2 (idx=1) -> Sàn Tầng 3 (+7.20)
    - Đợt cột Tầng 3 (idx=2) -> Sàn Tầng 4 (+10.60)
    - Đợt cột Tầng N (idx=N-1, trên cùng) -> Tầng Mái (+H)
    """
    if not stories or story_index < 0 or story_index >= len(stories):
        return ""
    if story_index == len(stories) - 1:
        return "Tầng Mái"
    return str(stories[story_index + 1].name).strip() or make_default_story_name(story_index + 1)


def get_story_scope_note(stories: List[StoryConfig], story_index: int) -> str:
    """Ghi chú phạm vi chiều cao mỗi tầng (VD: Tầng 1 → Tầng 2, ..., Tầng 4 → Tầng Mái)."""
    if not stories or story_index < 0 or story_index >= len(stories):
        return ""
    cur_name = str(stories[story_index].name).strip() or make_default_story_name(story_index)
    if story_index + 1 < len(stories):
        nxt_name = str(stories[story_index + 1].name).strip() or make_default_story_name(story_index + 1)
        return f"{cur_name} → {nxt_name}"
    return f"{cur_name} → Tầng Mái"

WIND_SIDE_EXPOSURE_OPTIONS = [
    "Độc lập (không che chắn)",
    "Liền kề 1 bên",
    "Liền kề 2 bên",
]


def get_effective_tie_beam_dims(info: "ProjectInfo") -> Tuple[int, int]:
    """Lấy tiết diện Giằng móng / Đà kiềng hiệu lực (b_mm, h_mm) đồng bộ từ SoilConfig & foundation_layout."""
    soil = getattr(info, "soil", None)
    if soil is None:
        return 200, 350
    b_mm = int(getattr(soil, "tie_beam_b_mm", 200) or 200)
    h_mm = int(getattr(soil, "tie_beam_h_mm", 350) or 350)
    lay = getattr(soil, "foundation_layout", None)
    if isinstance(lay, dict):
        if b_mm == 200 and h_mm == 350:
            lb = int(lay.get("tie_beam_b_mm", 0) or 0)
            lh = int(lay.get("tie_beam_h_mm", 0) or 0)
            if lb >= 150 and lh >= 200 and (lb != 200 or lh != 400):
                b_mm, h_mm = lb, lh
    return max(150, b_mm), max(200, h_mm)


TIE_BEAM_DIRECTION_OPTIONS: List[str] = [
    "Cả 2 phương (X & Y)",
    "Chỉ phương ngang X",
    "Chỉ phương dọc Y",
]

TIE_BEAM_PLACEMENT_OPTIONS: List[str] = [
    "Giằng móng (đỉnh đài/móng)",
    "Đà kiềng (cốt ±0.00)",
    "Cả hai (Giằng móng đỉnh đài + Đà kiềng ±0.00)",
]


def get_tie_beam_role_meta(info: "ProjectInfo") -> Dict[str, Any]:
    """Phân tách rõ vai trò & cao độ Giằng móng (đỉnh đài/móng) vs Đà kiềng (cốt ±0.00)."""
    soil = getattr(info, "soil", None)
    enabled = bool(getattr(soil, "tie_beam_enabled", True)) if soil is not None else True
    neck_h = max(0.0, float(getattr(soil, "foundation_neck_height_m", 1.0) or 0.0)) if soil is not None else 0.0
    raw_place = str(getattr(soil, "tie_beam_placement", "") or "").strip() if soil is not None else ""
    if raw_place not in TIE_BEAM_PLACEMENT_OPTIONS:
        raw_place = TIE_BEAM_PLACEMENT_OPTIONS[0]

    has_gm = enabled and (raw_place.startswith("Giằng móng") or raw_place.startswith("Cả hai"))
    has_dk = enabled and (raw_place.startswith("Đà kiềng") or raw_place.startswith("Cả hai"))
    if enabled and neck_h <= 1e-4:
        # Khi không có cổ móng (đỉnh đài nằm ngay sát cốt ±0.00), giằng móng kiêm đà kiềng
        has_gm = True
        has_dk = False

    if has_gm and has_dk:
        short_code = "GM+ĐK"
        display_name = "Giằng móng + Đà kiềng"
        plan_label = "Giằng móng"
        level_desc = f"Giằng móng đỉnh đài (-{neck_h:.2f}m) + Đà kiềng (±0.00m)"
    elif has_gm:
        short_code = "GM"
        display_name = "Giằng móng"
        plan_label = "Giằng móng"
        level_desc = f"Cốt đỉnh đài/móng (-{neck_h:.2f}m)" if neck_h > 1e-4 else "Cốt đỉnh đài/móng (±0.00m)"
    else:
        short_code = "ĐK"
        display_name = "Đà kiềng"
        plan_label = "Đà kiềng"
        level_desc = "Cốt nền Tầng 1 (±0.00m)"

    raw_dir = str(getattr(soil, "tie_beam_directions", "") or "").strip() if soil is not None else ""
    if raw_dir not in TIE_BEAM_DIRECTION_OPTIONS:
        raw_dir = TIE_BEAM_DIRECTION_OPTIONS[0]
    include_x = enabled and (raw_dir in ("Cả 2 phương (X & Y)", "Chỉ phương ngang X"))
    include_y = enabled and (raw_dir in ("Cả 2 phương (X & Y)", "Chỉ phương dọc Y"))
    if soil is not None and str(getattr(soil, "foundation_type", "")) == "Móng băng":
        include_y = False

    return {
        "enabled": enabled,
        "placement": raw_place,
        "directions": raw_dir,
        "include_x": include_x,
        "include_y": include_y,
        "has_foundation_tie": has_gm,
        "has_ground_tie": has_dk,
        "short_code": short_code,
        "display_name": display_name,
        "plan_label": plan_label,
        "level_desc": level_desc,
    }
