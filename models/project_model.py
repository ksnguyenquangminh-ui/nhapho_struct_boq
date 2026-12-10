"""Dataclass chính ProjectInfo và Facade tương thích ngược cho toàn bộ mô hình dữ liệu dự án."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from models.steel_townhouse_model import SteelTownhouseConfig
from models.steel_zamil_model import SteelZamilConfig
from datetime import datetime
from typing import Any, Dict, List, Tuple

from models.project_submodels import (  # noqa: F401
    BAY_MODES,
    BEAM_TYPES,
    WALL_BRICK_TYPES,
    STAIR_ANCHORS,
    make_story_tag,
    make_column_axis_id,
    make_column_full_id,
    make_beam_full_id,
    make_slab_panel_id,
    make_foundation_id,
    get_wall_height_on_story_beam_m,
    MaterialSelection,
    GridSystem,
    WallSegment,
    SlabLoadConfig,
    SlabPartitionWall,
    StairwellConfig,
    ElevatorConfig,
    BasementConfig,
    PlantedColumnConfig,
    SpecialLoadItem,
    StoryBeam,
    PreliminarySizingConfig,
    StoryConfig,
    SoilConfig,
    generate_default_bay_modes,
    generate_default_story_beams,
    generate_default_walls,
    SeismicConfig,
)
from models.project_standards_meta import (  # noqa: F401
    BUILDING_GRADE_ORDER,
    BUILDING_GRADE_OPTIONS,
    classify_building_grade_tt34,
    resolve_effective_building_grade,
    make_default_story_name,
    get_story_slab_level_name,
    get_story_scope_note,
    WIND_SIDE_EXPOSURE_OPTIONS,
    get_effective_tie_beam_dims,
    TIE_BEAM_DIRECTION_OPTIONS,
    TIE_BEAM_PLACEMENT_OPTIONS,
    get_tie_beam_role_meta,
)
from models.project_info_helpers import (
    _pi_analyze_bay_stairwell_geometry,
    _pi_calc_planted_column_base_loads,
    _pi_ensure_story_layouts,
    _pi_from_dict,
    _pi_get_effective_special_loads,
    _pi_get_planted_column_geometry,
    _pi_get_stairwell_rect_in_bay,
)

@dataclass
class ProjectInfo:
    project_name: str = "Nhà phố dân dụng 4 tầng"

    location: str = "TP. Hồ Chí Minh"

    address: str = ""

    project_type: str = "Xây mới nhà phố"  # Xây mới nhà phố | Sửa chữa – Cải tạo

    client_name: str = ""

    client_phone: str = ""

    design_unit: str = "CÔNG TY TNHH THIẾT KẾ VÀ THI CÔNG XÂY DỰNG NGUYỄN GIA"

    engineer_name: str = ""

    contractor_name: str = "CÔNG TY TNHH THIẾT KẾ VÀ THI CÔNG XÂY DỰNG NGUYỄN GIA"

    supervisor_name: str = ""

    permit_number: str = ""

    prelim_area_m2: float = 0.0
    land_area_m2: float = 0.0                                          # Diện tích khu đất (m²)
    building_density_pct: float = 100.0                                # Mật độ xây dựng thuần (%)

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
    column_draw_confirmed_by_story: Dict[str, bool] = field(default_factory=dict)  # Trạng thái đã bấm 'Xác nhận vẽ cột' riêng từng tầng
    column_cad_locked_by_story: Dict[str, bool] = field(default_factory=dict)      # Trạng thái đã bấm 'Chốt bản vẽ' cột từng tầng

    beam_draw_confirmed: Dict[str, bool] = field(default_factory=dict)   # Trạng thái đã bấm 'Xác nhận vẽ dầm' theo tầng
    beam_cad_locked_by_story: Dict[str, bool] = field(default_factory=dict)  # Trạng thái đã bấm 'Chốt bản vẽ' dầm từng tầng

    slab_draw_confirmed: Dict[str, bool] = field(default_factory=dict)   # Trạng thái đã bấm 'Xác nhận vẽ sàn' theo tầng
    slab_cad_locked_by_story: Dict[str, bool] = field(default_factory=dict)  # Trạng thái đã bấm 'Chốt bản vẽ' sàn từng tầng

    finishing_presets: Dict[str, List[Dict[str, Any]]] = field(default_factory=dict)

    wind_gf: float = 0.85

    wind_side_exposure: str = "Độc lập (không che chắn)"

    wind_neighbor_height_m: float = 0.0
    wind_neighbor_left_height_m: float = -1.0   # -1.0 = kế thừa wind_neighbor_height_m (tương thích ngược)
    wind_neighbor_right_height_m: float = -1.0  # -1.0 = kế thừa wind_neighbor_height_m (tương thích ngược)
    wind_neighbor_one_side: str = "left"        # "left" hoặc "right" khi chọn Liền kề 1 bên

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

    use_eccentric_fem_coords: bool = False       # Bật/tắt dùng tọa độ tâm cột thực lệch biên SSOT trong FEM 2D/3D (False = trục lưới thiên an toàn)
    enable_short_column_fem_3d: bool = False     # Bật/tắt chèn nút trung gian H/2 & DCN cho Cột ngắn chiếu nghỉ trong FEM 3D (TCVN 9386 §5.4.3)
    enable_ssi_foundation_springs: bool = False  # Bật/tắt Gối lò xo nền đàn hồi SSI 6 DOF (TCVN 9362 & TCVN 10304)

    seismic: SeismicConfig = field(default_factory=SeismicConfig)

    steel_zamil: SteelZamilConfig = field(default_factory=SteelZamilConfig)
    steel_townhouse: SteelTownhouseConfig = field(default_factory=SteelTownhouseConfig)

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
            anc_ev = str(getattr(ev, "anchor", "Giữa ô") or "Giữa ô")
            pad_e = 0.10
            cx = 0.5 * (bx0 + bx1)
            cy = 0.5 * (by0 + by1)
            if anc_ev == "Trái":
                cx = bx0 + pad_e + 0.5 * w_use
            elif anc_ev == "Phải":
                cx = bx1 - pad_e - 0.5 * w_use
            elif anc_ev == "Trước":
                cy = by0 + pad_e + 0.5 * l_use
            elif anc_ev == "Sau":
                cy = by1 - pad_e - 0.5 * l_use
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
        return _pi_get_planted_column_geometry(self, pc)

    def calc_planted_column_base_loads(self, pc: PlantedColumnConfig) -> Dict[str, float]:
        return _pi_calc_planted_column_base_loads(self, pc)

    def get_effective_special_loads(self) -> List[SpecialLoadItem]:
        return _pi_get_effective_special_loads(self)

    def get_stairwell_rect_in_bay(
        self, story_index: int, ix: int, iy: int
    ) -> Tuple[float, float, float, float] | None:
        return _pi_get_stairwell_rect_in_bay(self, story_index, ix, iy)

    def analyze_bay_stairwell_geometry(
        self, story_index: int, ix: int, iy: int
    ) -> Dict[str, Any]:
        return _pi_analyze_bay_stairwell_geometry(self, story_index, ix, iy)

    def get_column_section_mm(self, story: StoryConfig, axis_id: str) -> Tuple[int, int]:
        """Lấy tiết diện (b_mm, h_mm) riêng của cột tại nút axis_id trong tầng story."""
        if story.column_sections and axis_id in story.column_sections:
            pair = story.column_sections[axis_id]
            if len(pair) >= 2:
                return int(pair[0]), int(pair[1])
        return int(self.preliminary.col_b_mm), int(self.preliminary.col_h_mm)

    def get_column_orientation_deg(self, axis_id: str, story_index: int | None = None) -> int:
        from core.geometry.layout_resolver import _lookup_column_rec

        rec = _lookup_column_rec(self, axis_id, story_index=story_index)
        if isinstance(rec, dict) and int(rec.get("orientation_deg", 0) or 0) == 90:
            return 90
        return 0

    def get_oriented_column_section_mm(
        self, story: StoryConfig, axis_id: str, story_index: int | None = None
    ) -> Tuple[int, int]:
        """Trả về (dim_Y_mm, dim_X_mm) đã áp dụng góc xoay cột 0°/90° (tôn trọng cấu hình riêng từng tầng)."""
        cb, ch = self.get_column_section_mm(story, axis_id)
        st_i = story_index
        if st_i is None:
            for idx_s, s_it in enumerate(self.stories):
                if s_it is story:
                    st_i = idx_s
                    break
        return (ch, cb) if self.get_column_orientation_deg(axis_id, story_index=st_i) == 90 else (cb, ch)

    def get_oriented_basement_column_section_mm(self, axis_id: str) -> Tuple[int, int]:
        cb, ch = self.get_basement_column_section_mm(axis_id)
        return (ch, cb) if self.get_column_orientation_deg(axis_id, story_index=-1) == 90 else (cb, ch)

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
        _bc_cfgs = getattr(story, "balcony_configs", None) or {}
        def _bc_eff_len(bc_id: str, host_l: float) -> float:
            _c = _bc_cfgs.get(bc_id) if isinstance(_bc_cfgs, dict) else None
            if isinstance(_c, dict) and float(_c.get("length_m", 0.0) or 0.0) > 0.05:
                return min(host_l, max(0.3, float(_c.get("length_m", host_l))))
            return host_l
        area += _bc_eff_len("BC-FRONT", self.grid.total_width_m) * max(0.0, story.front_cantilever_m)
        area += _bc_eff_len("BC-REAR", self.grid.total_width_m) * max(0.0, story.rear_cantilever_m)
        area += _bc_eff_len("BC-LEFT", self.grid.total_length_m) * max(0.0, float(getattr(story, "left_cantilever_m", 0.0) or 0.0))
        area += _bc_eff_len("BC-RIGHT", self.grid.total_length_m) * max(0.0, float(getattr(story, "right_cantilever_m", 0.0) or 0.0))
        for _cs in getattr(story, "custom_slabs", None) or []:
            if isinstance(_cs, dict) and bool(_cs.get("active", True)):
                area += max(0.0, float(_cs.get("area_m2", 0.0) or 0.0))
        for op in getattr(story, "slab_openings", None) or []:
            if isinstance(op, dict):
                area = max(0.0, area - max(0.0, float(op.get("width_m", 0.0) or 0.0)) * max(0.0, float(op.get("length_m", 0.0) or 0.0)))
        return round(area, 2)

    def get_active_column_axes(self, story_index: int | None = None) -> List[str]:
        from core.geometry.layout_resolver import get_active_column_axes as _get_act_cols

        return _get_act_cols(self, story_index=story_index)

    def is_column_active(self, axis_id: str, story_index: int | None = None) -> bool:
        from core.geometry.layout_resolver import is_column_active as _is_col_act

        return _is_col_act(self, axis_id, story_index=story_index)

    def get_story_column_layout(self, story_index: int) -> Dict[str, Dict[str, Any]]:
        from core.geometry.layout_resolver import sync_story_column_layout

        return sync_story_column_layout(self, int(story_index))

    def is_column_draw_confirmed(self, story_index: int | None = None) -> bool:
        by_st = getattr(self, "column_draw_confirmed_by_story", None)
        if story_index is not None and isinstance(by_st, dict) and by_st:
            return bool(by_st.get(str(int(story_index)), False))
        return bool(getattr(self, "column_draw_confirmed", False))

    def set_column_draw_confirmed(self, story_index: int, value: bool = True) -> None:
        if not isinstance(getattr(self, "column_draw_confirmed_by_story", None), dict):
            self.column_draw_confirmed_by_story = {}
        self.column_draw_confirmed_by_story[str(int(story_index))] = bool(value)
        if value:
            self.column_draw_confirmed = True

    def is_column_cad_locked(self, story_index: int) -> bool:
        lk = getattr(self, "column_cad_locked_by_story", None)
        if isinstance(lk, dict) and str(int(story_index)) in lk:
            return bool(lk[str(int(story_index))])
        return False

    def set_column_cad_locked(self, story_index: int, value: bool = True) -> None:
        if not isinstance(getattr(self, "column_cad_locked_by_story", None), dict):
            self.column_cad_locked_by_story = {}
        self.column_cad_locked_by_story[str(int(story_index))] = bool(value)

    def is_beam_cad_locked(self, story_index: int) -> bool:
        lk = getattr(self, "beam_cad_locked_by_story", None)
        if isinstance(lk, dict) and str(int(story_index)) in lk:
            return bool(lk[str(int(story_index))])
        return False

    def set_beam_cad_locked(self, story_index: int, value: bool = True) -> None:
        if not isinstance(getattr(self, "beam_cad_locked_by_story", None), dict):
            self.beam_cad_locked_by_story = {}
        self.beam_cad_locked_by_story[str(int(story_index))] = bool(value)

    def is_slab_cad_locked(self, story_index: int) -> bool:
        lk = getattr(self, "slab_cad_locked_by_story", None)
        if isinstance(lk, dict) and str(int(story_index)) in lk:
            return bool(lk[str(int(story_index))])
        return False

    def set_slab_cad_locked(self, story_index: int, value: bool = True) -> None:
        if not isinstance(getattr(self, "slab_cad_locked_by_story", None), dict):
            self.slab_cad_locked_by_story = {}
        self.slab_cad_locked_by_story[str(int(story_index))] = bool(value)

    def find_floating_columns(self) -> List[Dict[str, Any]]:
        """Phát hiện cột lơ lửng: cột bật ở tầng trên nhưng bị bỏ ở tầng ngay bên dưới."""
        warnings: List[Dict[str, Any]] = []
        n_st = len(self.stories)
        if n_st < 2:
            return warnings
        has_bm = bool(getattr(self, "basement", None) is not None and self.basement.enabled)
        start_lo = -1 if has_bm else 0
        for lo_idx in range(start_lo, n_st - 1):
            hi_idx = lo_idx + 1
            lo_name = "Tầng hầm" if lo_idx == -1 else self.stories[lo_idx].name
            hi_name = self.stories[hi_idx].name
            for xl in self.grid.x_labels:
                for yl in self.grid.y_labels:
                    ax = make_column_axis_id(xl, yl)
                    if self.is_column_active(ax, story_index=hi_idx) and not self.is_column_active(ax, story_index=lo_idx):
                        warnings.append(
                            {
                                "axis_id": ax,
                                "lower_story_index": lo_idx,
                                "upper_story_index": hi_idx,
                                "lower_story_name": lo_name,
                                "upper_story_name": hi_name,
                            }
                        )
        return warnings

    def get_column_placement(
        self,
        story: StoryConfig | None,
        axis_id: str,
        use_eccentric: bool = True,
        story_index: int | None = None,
    ) -> Dict[str, Any]:
        from core.geometry.layout_resolver import resolve_column_placement

        st_i = story_index
        if story is not None:
            cb, ch = self.get_column_section_mm(story, axis_id)
            if st_i is None:
                for idx_s, s_it in enumerate(self.stories):
                    if s_it is story:
                        st_i = idx_s
                        break
        else:
            cb, ch = self.preliminary.col_b_mm, self.preliminary.col_h_mm
        return resolve_column_placement(self, axis_id, cb, ch, use_eccentric=use_eccentric, story_index=st_i)

    def get_auto_elevator_shaft_dims(self) -> Dict[str, Any]:
        """Tự động tính kích thước giếng thang máy từ thang 3 vế khi tích 'Lồng tâm thang bộ'."""
        from core.geometry.layout_resolver import compute_auto_elevator_shaft_in_stair3
        return compute_auto_elevator_shaft_in_stair3(self)

    def ensure_story_layouts(self, force_reset: bool = False) -> None:
        return _pi_ensure_story_layouts(self, force_reset)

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
        return _pi_from_dict(cls, data)

