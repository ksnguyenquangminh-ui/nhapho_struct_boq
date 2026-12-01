"""Truyền tải trọng toàn công trình theo 4 cấp bảo toàn tuyệt đối: Tĩnh/Hoạt tải -> Sàn/Thang/BC -> Dầm -> Cột -> Móng."""

from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Set, Tuple

from config.load_standards import IMPORTANCE_FACTORS
from config.materials import get_concrete
from core.loads.dead_live_load import (
    SlabLayer,
    calc_live_load_reduction_psi_n,
    calc_slab_loads,
    calc_slab_partition_wall_equiv_load,
    calc_stairwell_plan_loads,
    calc_wall_line_load,
    resolve_finishing_layers_for_preset,
)
from models.project_model import (
    ProjectInfo,
    StoryBeam,
    StoryConfig,
    WallSegment,
    get_wall_height_on_story_beam_m,
    make_beam_full_id,
    make_column_axis_id,
    make_column_full_id,
    make_foundation_id,
    make_slab_panel_id,
    make_story_tag,
)


@dataclass
class ColumnBaseLoad:
    axis_id: str
    position_type: str
    x_m: float
    y_m: float
    tributary_area_m2: float
    wall_length_m: float
    N_dead_std_kN: float
    N_live_std_kN: float
    N_std_total_kN: float
    N_design_total_kN: float
    suggested_col_size: str

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def ensure_layouts_preserving_walls(info: ProjectInfo) -> None:
    """Đảm bảo đủ dầm/ô sàn/cột từng tầng nhưng giữ nguyên fallback info.walls nếu story.walls đang rỗng."""
    empty_wall_story_indices = [idx for idx, st in enumerate(info.stories) if not st.walls]
    info.ensure_story_layouts()
    if info.walls and empty_wall_story_indices:
        for idx in empty_wall_story_indices:
            info.stories[idx].walls = []


# =============================================================================
# CÁC HÀM HÌNH HỌC CHIA Ô SÀN DÙNG CHUNG CHO TRUYỀN TẢI (TAB 2) & FEM (TAB 3)
# =============================================================================

def split_rect_panel_areas(lx_m: float, ly_m: float) -> Tuple[str, float, float]:
    """
    Chia diện tích 1 ô chữ nhật (lx × ly) về 2 cạnh phương X và 2 cạnh phương Y:
    - Nếu l2/l1 > 2.0: bản làm việc 1 phương (truyền 50%-50% về 2 cạnh dài).
    - Nếu l2/l1 <= 2.0: bản làm việc 2 phương theo phân vùng 45° (tam giác / hình thang).
    Luôn bảo toàn: 2*area_x_each + 2*area_y_each == lx_m * ly_m.
    """
    area = max(0.0, lx_m * ly_m)
    if area <= 1e-12:
        return "2 phương (45°)", 0.0, 0.0
    l1, l2 = min(lx_m, ly_m), max(lx_m, ly_m)
    ratio = l2 / max(l1, 1e-6)
    if ratio > 2.0:
        if lx_m >= ly_m:
            return "1 phương", 0.5 * area, 0.0
        return "1 phương", 0.0, 0.5 * area

    a_tri = (l1 * l1) / 4.0
    a_trap = (l1 * (2.0 * l2 - l1)) / 4.0
    if lx_m >= ly_m:
        return "2 phương (45°)", a_trap, a_tri
    return "2 phương (45°)", a_tri, a_trap


def classify_and_split_panel(
    lx_m: float,
    ly_m: float,
    bot_ok: bool = True,
    top_ok: bool = True,
    left_ok: bool = True,
    right_ok: bool = True,
) -> Tuple[str, float, float, float, float]:
    """
    Phân loại & chia diện tích truyền tải 1 ô sàn hình chữ nhật (lx × ly) chuẩn TCVN 5574:2018
    theo đúng số cạnh dầm đỡ đang bật (bot, top, left, right).
    Luôn bảo toàn: a_bot + a_top + a_left + a_right == lx_m * ly_m (khi có >= 1 cạnh bật).
    """
    area = max(0.0, lx_m * ly_m)
    if area <= 1e-12:
        return "2 phương (45°)", 0.0, 0.0, 0.0, 0.0

    n_act = int(bool(bot_ok)) + int(bool(top_ok)) + int(bool(left_ok)) + int(bool(right_ok))
    if n_act == 0:
        return "Không dầm biên", 0.0, 0.0, 0.0, 0.0

    if n_act == 1:
        return (
            "Công xôn (1 cạnh)",
            area if bot_ok else 0.0,
            area if top_ok else 0.0,
            area if left_ok else 0.0,
            area if right_ok else 0.0,
        )

    if n_act == 2:
        if bot_ok and top_ok:
            return "1 phương", 0.5 * area, 0.5 * area, 0.0, 0.0
        if left_ok and right_ok:
            return "1 phương", 0.0, 0.0, 0.5 * area, 0.5 * area
        if lx_m >= ly_m:
            a_v = 0.5 * ly_m * ly_m
            a_h = area - a_v
        else:
            a_h = 0.5 * lx_m * lx_m
            a_v = area - a_h
        return (
            "2 phương (2 cạnh kề)",
            a_h if bot_ok else 0.0,
            a_h if top_ok else 0.0,
            a_v if left_ok else 0.0,
            a_v if right_ok else 0.0,
        )

    if n_act == 3:
        if (not top_ok) or (not bot_ok):
            if ly_m >= 0.5 * lx_m:
                a_h = 0.25 * lx_m * lx_m
                a_v = 0.5 * (area - a_h)
            else:
                a_v = 0.5 * ly_m * ly_m
                a_h = area - 2.0 * a_v
            return (
                "2 phương (3 cạnh)",
                a_h if bot_ok else 0.0,
                a_h if top_ok else 0.0,
                a_v,
                a_v,
            )
        if lx_m >= 0.5 * ly_m:
            a_v = 0.25 * ly_m * ly_m
            a_h = 0.5 * (area - a_v)
        else:
            a_h = 0.5 * lx_m * lx_m
            a_v = area - 2.0 * a_h
        return (
            "2 phương (3 cạnh)",
            a_h,
            a_h,
            a_v if left_ok else 0.0,
            a_v if right_ok else 0.0,
        )

    mode, ax_each, ay_each = split_rect_panel_areas(lx_m, ly_m)
    return mode, ax_each, ax_each, ay_each, ay_each


def _rect_overlap_area(
    ax0: float, ay0: float, ax1: float, ay1: float,
    bx0: float, by0: float, bx1: float, by1: float,
) -> float:
    """Diện tích giao nhau giữa 2 hình chữ nhật trên mặt bằng."""
    ox = max(0.0, min(ax1, bx1) - max(ax0, bx0))
    oy = max(0.0, min(ay1, by1) - max(ay0, by0))
    return ox * oy


def _split_stairwell_region(
    lx_m: float,
    ly_m: float,
    region_area_m2: float,
    bot_ok: bool,
    top_ok: bool,
    left_ok: bool,
    right_ok: bool,
    span_direction: str = "Y",
    stair_type_code: str = "2_ve_chu_U",
) -> Tuple[str, float, float, float, float]:
    """
    Chia diện tích vùng cầu thang về các cạnh dầm đang bật theo đúng dạng cầu thang & phương vế:
    - 1_ve_thang, 2_ve_chu_U, ban_gap_khuc: truyền 1 phương (50%-50%) theo phương vế X hoặc Y.
    - 2_ve_chu_L, 3_ve_chu_U: truyền 2 phương biên về toàn bộ các cạnh dầm bao quanh ô thang.
    Luôn bảo toàn 100% diện tích khi có >= 1 cạnh dầm đang bật.
    """
    area = max(0.0, region_area_m2)
    if area <= 1e-12:
        return "Cầu thang", 0.0, 0.0, 0.0, 0.0

    sd = str(span_direction or "Y").upper()
    stc = str(stair_type_code or "2_ve_chu_U")

    # Thang chữ L (2 vế vuông góc) & Thang 3 vế ôm giếng trời -> truyền 2 phương về các dầm biên
    if stc in ("2_ve_chu_L", "3_ve_chu_U"):
        sp_mode, a_b, a_t, a_l, a_r = classify_and_split_panel(lx_m, ly_m, bot_ok, top_ok, left_ok, right_ok)
        tot = a_b + a_t + a_l + a_r
        if tot <= 1e-12:
            return "Không dầm biên", 0.0, 0.0, 0.0, 0.0
        scale = area / tot
        tag = "Thang chữ L" if stc == "2_ve_chu_L" else "Thang 3 vế U"
        return f"{tag} ({sp_mode})", a_b * scale, a_t * scale, a_l * scale, a_r * scale

    one_way_tag = (
        "Thang 1 vế I"
        if stc == "1_ve_thang"
        else ("Thang Ziczac" if stc == "ban_gap_khuc" else "Thang 2 vế U")
    )
    if sd == "Y" and bot_ok and top_ok:
        return f"{one_way_tag} (1P dọc Y)", 0.5 * area, 0.5 * area, 0.0, 0.0
    if sd == "X" and left_ok and right_ok:
        return f"{one_way_tag} (1P dọc X)", 0.0, 0.0, 0.5 * area, 0.5 * area

    sp_mode, a_b, a_t, a_l, a_r = classify_and_split_panel(lx_m, ly_m, bot_ok, top_ok, left_ok, right_ok)
    tot = a_b + a_t + a_l + a_r
    if tot <= 1e-12:
        return "Không dầm biên", 0.0, 0.0, 0.0, 0.0
    scale = area / tot
    return f"{one_way_tag} ({sp_mode})", a_b * scale, a_t * scale, a_l * scale, a_r * scale



def build_bay_subpanels(
    info: ProjectInfo,
    story: StoryConfig,
    ix: int,
    iy: int,
) -> List[Dict[str, Any]]:
    """
    Cắt 1 ô sàn lưới (ix, iy) theo các dầm phụ đang bật (is_secondary=True, active=True) nằm bên trong ô.
    Tổng diện tích các ô con luôn bằng đúng diện tích ô gốc (lx * ly).
    """
    grid = info.grid
    x0, x1 = grid.x_coords_m[ix], grid.x_coords_m[ix + 1]
    y0, y1 = grid.y_coords_m[iy], grid.y_coords_m[iy + 1]

    bx_bot = f"BX-{grid.y_labels[iy]}-{ix}"
    bx_top = f"BX-{grid.y_labels[iy + 1]}-{ix}"
    by_left = f"BY-{grid.x_labels[ix]}-{iy}"
    by_right = f"BY-{grid.x_labels[ix + 1]}-{iy}"

    horiz_cuts: List[Tuple[float, str]] = []
    vert_cuts: List[Tuple[float, str]] = []

    for bm in story.beams:
        if not bm.is_secondary or not bm.active:
            continue
        mx = 0.5 * (bm.x1_m + bm.x2_m)
        my = 0.5 * (bm.y1_m + bm.y2_m)
        if not (x0 - 1e-4 <= mx <= x1 + 1e-4 and y0 - 1e-4 <= my <= y1 + 1e-4):
            continue
        is_horiz = abs(bm.y2_m - bm.y1_m) <= abs(bm.x2_m - bm.x1_m)
        if is_horiz and (y0 + 0.05 < my < y1 - 0.05):
            horiz_cuts.append((my, bm.beam_id))
        elif (not is_horiz) and (x0 + 0.05 < mx < x1 - 0.05):
            vert_cuts.append((mx, bm.beam_id))

    horiz_cuts.sort(key=lambda t: t[0])
    vert_cuts.sort(key=lambda t: t[0])

    y_bounds: List[Tuple[float, str]] = [(y0, bx_bot)] + horiz_cuts + [(y1, bx_top)]
    x_bounds: List[Tuple[float, str]] = [(x0, by_left)] + vert_cuts + [(x1, by_right)]

    subpanels: List[Dict[str, Any]] = []
    for xi in range(len(x_bounds) - 1):
        sx0, left_id = x_bounds[xi]
        sx1, right_id = x_bounds[xi + 1]
        sub_lx = max(0.0, sx1 - sx0)
        if sub_lx <= 1e-5:
            continue
        for yi in range(len(y_bounds) - 1):
            sy0, bot_id = y_bounds[yi]
            sy1, top_id = y_bounds[yi + 1]
            sub_ly = max(0.0, sy1 - sy0)
            if sub_ly <= 1e-5:
                continue
            subpanels.append(
                {
                    "x0": sx0,
                    "x1": sx1,
                    "y0": sy0,
                    "y1": sy1,
                    "lx_m": sub_lx,
                    "ly_m": sub_ly,
                    "area_m2": sub_lx * sub_ly,
                    "bot_id": bot_id,
                    "top_id": top_id,
                    "left_id": left_id,
                    "right_id": right_id,
                }
            )
    return subpanels


def _find_supporting_grid_beam(
    x_m: float,
    y_m: float,
    info: ProjectInfo,
    active_grid_edges: Set[str],
) -> Tuple[str | None, float]:
    """Tìm đoạn dầm lưới (BX-... hoặc BY-...) đang bật mà đầu dầm phụ (x_m, y_m) gác lên."""
    grid = info.grid
    xs, ys = grid.x_coords_m, grid.y_coords_m
    tol = 1e-3

    for iy, yv in enumerate(ys):
        if abs(y_m - yv) <= tol:
            for ix in range(len(grid.x_spans_m)):
                if xs[ix] + tol < x_m < xs[ix + 1] - tol:
                    eid = f"BX-{grid.y_labels[iy]}-{ix}"
                    if eid in active_grid_edges:
                        return eid, round(x_m - xs[ix], 4)

    for ix, xv in enumerate(xs):
        if abs(x_m - xv) <= tol:
            for iy in range(len(grid.y_spans_m)):
                if ys[iy] + tol < y_m < ys[iy + 1] - tol:
                    eid = f"BY-{grid.x_labels[ix]}-{iy}"
                    if eid in active_grid_edges:
                        return eid, round(y_m - ys[iy], 4)

    return None, 0.0


# =============================================================================
# BỘ GIẢI SƠ ĐỒ TRUYỀN TẢI 4 CẤP TOÀN CÔNG TRÌNH (SÀN -> DẦM -> CỘT -> MÓNG)
# =============================================================================

@dataclass
class SlabLoadTransferItem:
    story_index: int
    story_tag: str
    story_name: str
    panel_id: str
    sub_type: str            # "Sàn chính" | "Sân thượng" | "Cầu thang" | "Ban công"
    bay_key: str             # "0-0" hoặc "BC-FRONT" / "BC-REAR"
    lx_m: float
    ly_m: float
    area_m2: float
    thickness_mm: int
    aspect_ratio: float
    work_mode: str
    gk_kN_m2: float
    gd_kN_m2: float
    qk_kN_m2: float
    qd_kN_m2: float
    total_std_kN: float
    total_des_kN: float
    area_to_x_edge_m2: float
    area_to_y_edge_m2: float
    finishing_preset: str = "Mặc định"
    partition_gk_kN_m2: float = 0.0
    extra_dead_kN_m2: float = 0.0


@dataclass
class BeamLoadTransferItem:
    story_index: int
    story_tag: str
    story_name: str
    beam_id: str
    full_id: str
    beam_type: str           # "Dầm chính" | "Dầm dọc" | "Dầm phụ"
    b_mm: int
    h_mm: int
    length_m: float
    trib_slab_area_m2: float
    g_self_std_kN_m: float
    g_self_des_kN_m: float
    g_wall_std_kN_m: float
    g_wall_des_kN_m: float
    g_slab_std_kN_m: float
    g_slab_des_kN_m: float
    q_slab_std_kN_m: float
    q_slab_des_kN_m: float
    total_line_std_kN_m: float
    total_line_des_kN_m: float
    total_std_kN: float
    total_des_kN: float
    end_node_i: str
    end_node_j: str
    reaction_each_end_std_kN: float
    reaction_each_end_des_kN: float
    g_special_std_kN_m: float = 0.0
    g_special_des_kN_m: float = 0.0


@dataclass
class ColumnStoryTransferItem:
    story_index: int
    story_tag: str
    story_name: str
    axis_id: str
    col_full_id: str
    position_type: str
    b_mm: int
    h_mm: int
    height_m: float
    trib_area_story_m2: float
    from_beams_dead_std_kN: float
    from_beams_dead_des_kN: float
    from_beams_live_std_kN: float
    from_beams_live_des_kN: float
    col_self_std_kN: float
    col_self_des_kN: float
    delta_std_kN: float
    delta_des_kN: float
    cum_dead_std_kN: float
    cum_live_std_kN: float
    cum_std_kN: float
    cum_des_kN: float
    psi_n: float = 1.0


@dataclass
class FoundationTransferItem:
    foundation_id: str
    foundation_type: str
    axes_included: str
    N_dead_std_kN: float
    N_live_std_kN: float
    N_std_total_kN: float
    N_design_total_kN: float
    share_pct: float


@dataclass
class BuildingLoadTransferReport:
    """Báo cáo tổng thể truyền tải trọng 4 cấp kèm đối chiếu bảo toàn 100% (0.0% sai số)."""
    slab_items: List[SlabLoadTransferItem] = field(default_factory=list)
    beam_items: List[BeamLoadTransferItem] = field(default_factory=list)
    column_story_items: List[ColumnStoryTransferItem] = field(default_factory=list)
    foundation_items: List[FoundationTransferItem] = field(default_factory=list)

    source_totals_std_kN: Dict[str, float] = field(default_factory=dict)
    source_totals_des_kN: Dict[str, float] = field(default_factory=dict)

    sankey_flows_std_kN: Dict[Tuple[str, str], float] = field(default_factory=dict)
    sankey_flows_des_kN: Dict[Tuple[str, str], float] = field(default_factory=dict)

    total_source_std_kN: float = 0.0
    total_source_des_kN: float = 0.0
    total_at_beams_plus_col_std_kN: float = 0.0
    total_at_beams_plus_col_des_kN: float = 0.0
    total_at_t1_cols_std_kN: float = 0.0
    total_at_t1_cols_des_kN: float = 0.0
    total_at_foundations_std_kN: float = 0.0
    total_at_foundations_des_kN: float = 0.0
    balance_err_std_kN: float = 0.0
    balance_err_des_kN: float = 0.0
    balance_ok: bool = True

    gamma_n: float = 1.0
    secondary_beam_support_reactions: List[Dict[str, Any]] = field(default_factory=list)

    # Mở rộng Đợt 1: Giảm hoạt tải ψ_n & tải đặc biệt
    live_load_reduction_applied: bool = False
    live_load_reduction_std_kN: float = 0.0
    live_load_reduction_des_kN: float = 0.0
    special_load_items: List[Dict[str, Any]] = field(default_factory=list)
    foundation_neck_height_m: float = 0.0
    neck_dead_std_by_axis: Dict[str, float] = field(default_factory=dict)
    neck_dead_des_by_axis: Dict[str, float] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def _add_flow(flow_map: Dict[Tuple[str, str], float], src: str, dst: str, val: float) -> None:
    if val <= 1e-9:
        return
    key = (src, dst)
    flow_map[key] = flow_map.get(key, 0.0) + float(val)


def _add_src(src_map: Dict[str, float], key: str, val: float) -> None:
    if val <= 1e-9:
        return
    src_map[key] = src_map.get(key, 0.0) + float(val)


def _distribute_point_to_grid_nodes(
    x_m: float,
    y_m: float,
    x_coords: List[float],
    y_coords: List[float],
    x_labels: List[str],
    y_labels: List[str],
) -> List[Tuple[str, float]]:
    """Phân bổ phản lực tại 1 điểm (x, y) về các nút trục cột bao quanh theo đòn bẩy (tổng hệ số == 1.0)."""
    nx = len(x_coords)
    ny = len(y_coords)

    ix = max(0, nx - 2)
    for i in range(nx - 1):
        if x_coords[i] - 1e-6 <= x_m <= x_coords[i + 1] + 1e-6:
            ix = i
            break
    iy = max(0, ny - 2)
    for j in range(ny - 1):
        if y_coords[j] - 1e-6 <= y_m <= y_coords[j + 1] + 1e-6:
            iy = j
            break

    dx = max(x_coords[ix + 1] - x_coords[ix], 1e-6)
    dy = max(y_coords[iy + 1] - y_coords[iy], 1e-6)
    tx = min(1.0, max(0.0, (x_m - x_coords[ix]) / dx))
    ty = min(1.0, max(0.0, (y_m - y_coords[iy]) / dy))

    corners = [
        (make_column_axis_id(x_labels[ix], y_labels[iy]), (1.0 - tx) * (1.0 - ty)),
        (make_column_axis_id(x_labels[ix + 1], y_labels[iy]), tx * (1.0 - ty)),
        (make_column_axis_id(x_labels[ix], y_labels[iy + 1]), (1.0 - tx) * ty),
        (make_column_axis_id(x_labels[ix + 1], y_labels[iy + 1]), tx * ty),
    ]
    return [(ax, w) for ax, w in corners if w > 1e-6]


def build_full_load_transfer_report(
    info: ProjectInfo,
    finishing_layers: List[SlabLayer] | None = None,
) -> BuildingLoadTransferReport:
    """
    Tính toán đầy đủ chuỗi truyền tải trọng 4 cấp của toàn công trình (đã nhân đồng bộ hệ số γ_n):
      Nguồn tải (BT sàn, Hoàn thiện, Hoạt tải, Tường dầm, Tường ngăn sàn, Lan can & Tải đặc biệt, BT dầm, BT cột)
      -> Cấp 1: Ô sàn, Cầu thang bộ (toàn ô / một phần ô) & Ban công (tải riêng từng ô + dầm phụ DP)
      -> Cấp 2: Hệ Dầm đang bật (Dầm chính X, Dầm dọc Y, Dầm phụ DP có tường & tải đặc biệt)
      -> Cấp 3: Hệ Cột cộng dồn từng tầng (T_mái -> ... -> T1, tùy chọn giảm hoạt tải ψ_n TCVN 2737 §8.3.3)
      -> Cấp 4: Hệ Móng (Đài cọc / Móng đơn / Móng băng)
    Bảo toàn tuyệt đối 100%: Tổng Nguồn == Tổng Móng (+ Giảm hoạt tải ψ_n nếu bật).
    """
    ensure_layouts_preserving_walls(info)
    gamma_n = float(IMPORTANCE_FACTORS.get(info.importance_class, 1.0))
    custom_presets = info.finishing_presets or {}
    parapet_height_m = max(0.0, float(info.parapet_height_m))
    balcony_railing_kN_m = 0.0  # Đã bỏ tải lan can theo cấu hình đồng bộ dự án
    use_live_red = bool(info.use_live_load_reduction)

    grid = info.grid
    x_spans = grid.x_spans_m
    y_spans = grid.y_spans_m
    x_labels = grid.x_labels
    y_labels = grid.y_labels
    x_coords = grid.x_coords_m
    y_coords = grid.y_coords_m
    nx_axes, ny_axes = len(x_labels), len(y_labels)

    axis_pos_type: Dict[str, str] = {}
    axis_to_x_label: Dict[str, str] = {}
    for ix, xl in enumerate(x_labels):
        for iy, yl in enumerate(y_labels):
            ax = make_column_axis_id(xl, yl)
            is_x_edge = (ix == 0) or (ix == nx_axes - 1)
            is_y_edge = (iy == 0) or (iy == ny_axes - 1)
            axis_pos_type[ax] = (
                "Cột góc" if (is_x_edge and is_y_edge) else ("Cột biên" if (is_x_edge or is_y_edge) else "Cột giữa")
            )
            axis_to_x_label[ax] = xl

    src_std: Dict[str, float] = {
        "BT bản thân sàn": 0.0,
        "Lớp hoàn thiện sàn": 0.0,
        "Hoạt tải sàn & BC": 0.0,
        "Tường xây trên dầm": 0.0,
        "BT bản thân dầm": 0.0,
        "BT bản thân cột": 0.0,
    }
    src_des: Dict[str, float] = {k: 0.0 for k in src_std}

    flow_std: Dict[Tuple[str, str], float] = {}
    flow_des: Dict[Tuple[str, str], float] = {}

    slab_items: List[SlabLoadTransferItem] = []
    beam_items: List[BeamLoadTransferItem] = []
    dp_support_reactions: List[Dict[str, Any]] = []
    special_load_items: List[Dict[str, Any]] = []

    # Chuẩn bị bản đồ lực tập trung chân Cột cấy -> Dầm chuyển (P2.3)
    planted_pts_by_story_beam: Dict[Tuple[int, str], List[Dict[str, Any]]] = {}
    for pc in getattr(info, "planted_columns", None) or []:
        if not bool(getattr(pc, "enabled", True)):
            continue
        p_geom = info.get_planted_column_geometry(pc)
        if p_geom is None:
            continue
        p_ld = info.calc_planted_column_base_loads(pc)
        if p_ld["total_std_kN"] <= 1e-6:
            continue
        t_si = int(p_geom["transfer_s_idx"])
        g_eid = str(p_geom["grid_beam_id"])
        rec_pc = {
            "col_id": pc.col_id,
            "story_index": t_si,
            "support_grid_beam_id": g_eid,
            "dist_from_start_m": float(p_geom["a_m"]),
            "pos_ratio": float(p_geom["pos_ratio"]),
            "R_dead_std_kN": float(p_ld["g_std_kN"]),
            "R_dead_des_kN": float(p_ld["g_des_kN"]),
            "R_live_std_kN": float(p_ld["q_std_kN"]),
            "R_live_des_kN": float(p_ld["q_des_kN"]),
            "source": "planted_column",
        }
        planted_pts_by_story_beam.setdefault((t_si, g_eid), []).append(rec_pc)
        dp_support_reactions.append(rec_pc)
    direct_slab_to_col_std = 0.0
    direct_slab_to_col_des = 0.0
    raw_beams_tot_std = 0.0
    raw_beams_tot_des = 0.0

    story_col_delta: List[Dict[str, Dict[str, float]]] = []

    for s_idx, story in enumerate(info.stories):
        s_tag = make_story_tag(s_idx)

        grid_beam_by_id: Dict[str, StoryBeam] = {
            b.beam_id: b for b in story.beams if not b.is_secondary
        }
        active_grid_edges: Set[str] = {
            bid for bid, bm in grid_beam_by_id.items() if bm.active
        }
        active_dp_ids: Set[str] = {
            b.beam_id for b in story.beams if b.is_secondary and b.active
        }
        active_all_edges: Set[str] = active_grid_edges | active_dp_ids

        edge_slab: Dict[str, Dict[str, float]] = {}

        def _ensure_edge(eid: str) -> Dict[str, float]:
            if eid not in edge_slab:
                edge_slab[eid] = {
                    "area": 0.0,
                    "g_std": 0.0,
                    "g_des": 0.0,
                    "q_std": 0.0,
                    "q_des": 0.0,
                    "g_spec_std": 0.0,
                    "g_spec_des": 0.0,
                    "q_spec_std": 0.0,
                    "q_spec_des": 0.0,
                    "from_main_std": 0.0,
                    "from_main_des": 0.0,
                    "from_bc_std": 0.0,
                    "from_bc_des": 0.0,
                    "from_stair_std": 0.0,
                    "from_stair_des": 0.0,
                }
            return edge_slab[eid]

        col_delta: Dict[str, Dict[str, float]] = {
            ax: {
                "trib_area": 0.0,
                "beam_dead_std": 0.0,
                "beam_dead_des": 0.0,
                "beam_live_std": 0.0,
                "beam_live_des": 0.0,
                "col_self_std": 0.0,
                "col_self_des": 0.0,
            }
            for ax in axis_pos_type
        }

        # ---------------------------------------------------------------------
        # CẤP 1: Ô SÀN, Ô CẦU THANG & BAN CÔNG -> CHIA DIỆN TÍCH TRUYỀN LÊN DẦM
        # ---------------------------------------------------------------------
        main_cnt = 0
        roof_cnt = 0
        stair_cnt = 0

        for ix, lx in enumerate(x_spans):
            for iy, ly in enumerate(y_spans):
                bay_key = f"{ix}-{iy}"
                mode = info.get_bay_mode(story, ix, iy)
                sw_rect = info.get_stairwell_rect_in_bay(s_idx, ix, iy)
                if mode == "Trống" and sw_rect is None:
                    continue

                area = lx * ly
                subpanels = build_bay_subpanels(info, story, ix, iy)
                bay_corners = [
                    make_column_axis_id(x_labels[cx_i], y_labels[cy_i])
                    for cx_i in (ix, ix + 1)
                    for cy_i in (iy, iy + 1)
                ]

                sw_area = 0.0
                if sw_rect is not None:
                    sx0, sy0, sx1, sy1 = sw_rect
                    sw_area = max(0.0, (sx1 - sx0) * (sy1 - sy0))
                rem_slab_area = 0.0 if mode in ("Trống", "Cầu thang") else max(0.0, area - sw_area)

                # --- 1A. PHẦN CẦU THANG TRONG Ô (TOÀN Ô HOẶC MỘT PHẦN Ô) ---
                if sw_rect is not None and sw_area > 1e-6:
                    stair_cnt += 1
                    sx0, sy0, sx1, sy1 = sw_rect
                    sw_lx = max(0.0, sx1 - sx0)
                    sw_ly = max(0.0, sy1 - sy0)
                    sw_dir_cur = str(info.stairwell.span_direction or "Y").upper()
                    sw_type_cur = str(getattr(info.stairwell, "stair_type_code", "2_ve_chu_U") or "2_ve_chu_U")
                    sw_dcn_span = sw_lx if sw_dir_cur == "Y" else sw_ly
                    st_ld = calc_stairwell_plan_loads(
                        story.height_m,
                        info.stairwell,
                        finishing_layers,
                        well_area_m2=sw_area,
                        well_span_dcn_m=sw_dcn_span,
                    )

                    p_self_std = st_ld["self_gk"] * sw_area
                    p_self_des = st_ld["self_gd"] * sw_area * gamma_n
                    p_fin_std = st_ld["finish_gk"] * sw_area
                    p_fin_des = st_ld["finish_gd"] * sw_area * gamma_n
                    p_live_std = st_ld["qk"] * sw_area
                    p_live_des = st_ld["qd"] * sw_area * gamma_n
                    st_g_std = p_self_std + p_fin_std
                    st_g_des = p_self_des + p_fin_des

                    src_std["BT bản thân sàn"] += p_self_std
                    src_des["BT bản thân sàn"] += p_self_des
                    src_std["Lớp hoàn thiện sàn"] += p_fin_std
                    src_des["Lớp hoàn thiện sàn"] += p_fin_des
                    src_std["Hoạt tải sàn & BC"] += p_live_std
                    src_des["Hoạt tải sàn & BC"] += p_live_des

                    stair_node = "Cầu thang bộ"
                    _add_flow(flow_std, "BT bản thân sàn", stair_node, p_self_std)
                    _add_flow(flow_des, "BT bản thân sàn", stair_node, p_self_des)
                    _add_flow(flow_std, "Lớp hoàn thiện sàn", stair_node, p_fin_std)
                    _add_flow(flow_des, "Lớp hoàn thiện sàn", stair_node, p_fin_des)
                    _add_flow(flow_std, "Hoạt tải sàn & BC", stair_node, p_live_std)
                    _add_flow(flow_des, "Hoạt tải sàn & BC", stair_node, p_live_des)

                    st_x_area = 0.0
                    st_y_area = 0.0
                    st_modes: List[str] = []

                    for sp in subpanels:
                        ov_area = _rect_overlap_area(
                            sp["x0"], sp["y0"], sp["x1"], sp["y1"],
                            sx0, sy0, sx1, sy1,
                        )
                        if ov_area <= 1e-9:
                            continue
                        st_mode, a_b, a_t, a_l, a_r = _split_stairwell_region(
                            sp["lx_m"],
                            sp["ly_m"],
                            ov_area,
                            bot_ok=(sp["bot_id"] in active_all_edges),
                            top_ok=(sp["top_id"] in active_all_edges),
                            left_ok=(sp["left_id"] in active_all_edges),
                            right_ok=(sp["right_id"] in active_all_edges),
                            span_direction=info.stairwell.span_direction,
                            stair_type_code=sw_type_cur,
                        )
                        st_modes.append(st_mode)
                        targets = [
                            (sp["bot_id"], a_b, "X"),
                            (sp["top_id"], a_t, "X"),
                            (sp["left_id"], a_l, "Y"),
                            (sp["right_id"], a_r, "Y"),
                        ]
                        if any(sub_a > 1e-9 for _, sub_a, _ in targets):
                            for eid, sub_a, axis_d in targets:
                                if sub_a <= 1e-9:
                                    continue
                                frac = sub_a / sw_area
                                if axis_d == "X":
                                    st_x_area += sub_a
                                else:
                                    st_y_area += sub_a
                                ed = _ensure_edge(eid)
                                g_s = st_g_std * frac
                                g_d = st_g_des * frac
                                q_s = p_live_std * frac
                                q_d = p_live_des * frac
                                ed["area"] += sub_a
                                ed["g_std"] += g_s
                                ed["g_des"] += g_d
                                ed["q_std"] += q_s
                                ed["q_des"] += q_d
                                ed["from_stair_std"] += g_s + q_s
                                ed["from_stair_des"] += g_d + q_d
                        else:
                            frac = ov_area / sw_area
                            g_s, g_d = st_g_std * frac, st_g_des * frac
                            q_s, q_d = p_live_std * frac, p_live_des * frac
                            direct_slab_to_col_std += g_s + q_s
                            direct_slab_to_col_des += g_d + q_d
                            for ax_c in bay_corners:
                                col_delta[ax_c]["beam_dead_std"] += 0.25 * g_s
                                col_delta[ax_c]["beam_dead_des"] += 0.25 * g_d
                                col_delta[ax_c]["beam_live_std"] += 0.25 * q_s
                                col_delta[ax_c]["beam_live_des"] += 0.25 * q_d
                                _add_flow(flow_std, stair_node, axis_pos_type[ax_c], 0.25 * (g_s + q_s))
                                _add_flow(flow_des, stair_node, axis_pos_type[ax_c], 0.25 * (g_d + q_d))

                    for ax_c in bay_corners:
                        col_delta[ax_c]["trib_area"] += 0.25 * sw_area

                    st_l1, st_l2 = min(sw_lx, sw_ly), max(sw_lx, sw_ly)
                    st_short = make_slab_panel_id("Cầu thang", stair_cnt)
                    eff_st_mode = st_modes[0] if len(st_modes) == 1 else f"{'/'.join(dict.fromkeys(st_modes))} (+DP)"
                    slab_items.append(
                        SlabLoadTransferItem(
                            story_index=s_idx,
                            story_tag=s_tag,
                            story_name=story.name,
                            panel_id=f"{st_short}-{s_tag}" if stair_cnt == 1 else f"{st_short}{stair_cnt}-{s_tag}",
                            sub_type="Cầu thang",
                            bay_key=bay_key,
                            lx_m=round(sw_lx, 2),
                            ly_m=round(sw_ly, 2),
                            area_m2=round(sw_area, 2),
                            thickness_mm=int(info.stairwell.waist_mm),
                            aspect_ratio=round(st_l2 / max(st_l1, 1e-6), 2),
                            work_mode=eff_st_mode,
                            gk_kN_m2=round(st_ld["total_gk"], 2),
                            gd_kN_m2=round(st_ld["total_gd"] * gamma_n, 2),
                            qk_kN_m2=round(st_ld["qk"], 2),
                            qd_kN_m2=round(st_ld["qd"] * gamma_n, 2),
                            total_std_kN=round(st_g_std + p_live_std, 2),
                            total_des_kN=round(st_g_des + p_live_des, 2),
                            area_to_x_edge_m2=round(0.5 * st_x_area, 2),
                            area_to_y_edge_m2=round(0.5 * st_y_area, 2),
                            finishing_preset=st_ld.get("stair_type_name", "Cầu thang bộ"),
                        )
                    )

                # --- 1B. PHẦN Ô SÀN CHÍNH / SÂN THƯỢNG (NẾU CÒN DIỆN TÍCH SÀN) ---
                if rem_slab_area <= 1e-6:
                    continue

                if mode == "Sân thượng":
                    roof_cnt += 1
                    p_short = make_slab_panel_id(mode, roof_cnt)
                else:
                    main_cnt += 1
                    p_short = make_slab_panel_id(mode, main_cnt)

                hs_mm = info.get_bay_thickness_mm(story, ix, iy)
                bay_cfg = info.get_bay_load_config(story, bay_key)
                panel_fin_layers = resolve_finishing_layers_for_preset(
                    bay_cfg.finishing_preset,
                    custom_presets=custom_presets,
                    fallback_layers=finishing_layers,
                )
                eff_usage = bay_cfg.usage_code if bay_cfg.usage_code else ("I1_SAN_THUONG" if mode == "Sân thượng" else story.usage)
                qk_ov = bay_cfg.qk_override_kN_m2 if bay_cfg.qk_override_kN_m2 >= 0.0 else None

                sl = calc_slab_loads(
                    hs_mm,
                    eff_usage,
                    panel_fin_layers,
                    partition_load_kN_m2=bay_cfg.partition_equiv_kN_m2,
                    extra_dead_kN_m2=bay_cfg.extra_dead_kN_m2,
                    qk_override_kN_m2=qk_ov,
                )

                # Quy đổi tường ngăn xây trực tiếp trên bản sàn (bảo toàn 100% Σ g_w * L_w)
                bay_pws = info.get_bay_partition_walls(story, bay_key)
                pw_res = calc_slab_partition_wall_equiv_load(bay_pws, rem_slab_area)

                p_self_std = sl["self_gk"] * rem_slab_area
                p_self_des = sl["self_gd"] * rem_slab_area * gamma_n
                p_fin_std = sl["finish_gk"] * rem_slab_area
                p_fin_des = sl["finish_gd"] * rem_slab_area * gamma_n
                p_part_std = sl["partition_gk"] * rem_slab_area + pw_res["total_gk_kN"]
                p_part_des = (sl["partition_gd"] * rem_slab_area + pw_res["total_gd_kN"]) * gamma_n
                p_extra_std = sl["extra_gk"] * rem_slab_area
                p_extra_des = sl["extra_gd"] * rem_slab_area * gamma_n
                p_live_std = sl["qk"] * rem_slab_area
                p_live_des = sl["qd"] * rem_slab_area * gamma_n

                bay_g_std = p_self_std + p_fin_std + p_part_std + p_extra_std
                bay_g_des = p_self_des + p_fin_des + p_part_des + p_extra_des

                src_std["BT bản thân sàn"] += p_self_std
                src_des["BT bản thân sàn"] += p_self_des
                src_std["Lớp hoàn thiện sàn"] += p_fin_std
                src_des["Lớp hoàn thiện sàn"] += p_fin_des
                src_std["Hoạt tải sàn & BC"] += p_live_std
                src_des["Hoạt tải sàn & BC"] += p_live_des
                _add_src(src_std, "Tường ngăn trên sàn", p_part_std)
                _add_src(src_des, "Tường ngăn trên sàn", p_part_des)
                _add_src(src_std, "Tải trọng đặc biệt", p_extra_std)
                _add_src(src_des, "Tải trọng đặc biệt", p_extra_des)

                slab_node_name = "Sàn chính & Sân thượng"
                _add_flow(flow_std, "BT bản thân sàn", slab_node_name, p_self_std)
                _add_flow(flow_des, "BT bản thân sàn", slab_node_name, p_self_des)
                _add_flow(flow_std, "Lớp hoàn thiện sàn", slab_node_name, p_fin_std)
                _add_flow(flow_des, "Lớp hoàn thiện sàn", slab_node_name, p_fin_des)
                _add_flow(flow_std, "Hoạt tải sàn & BC", slab_node_name, p_live_std)
                _add_flow(flow_des, "Hoạt tải sàn & BC", slab_node_name, p_live_des)
                _add_flow(flow_std, "Tường ngăn trên sàn", slab_node_name, p_part_std)
                _add_flow(flow_des, "Tường ngăn trên sàn", slab_node_name, p_part_des)
                _add_flow(flow_std, "Tải trọng đặc biệt", slab_node_name, p_extra_std)
                _add_flow(flow_des, "Tải trọng đặc biệt", slab_node_name, p_extra_des)

                tot_x_area = 0.0
                tot_y_area = 0.0
                sub_modes: List[str] = []

                for sp in subpanels:
                    ov_a = (
                        _rect_overlap_area(
                            sp["x0"], sp["y0"], sp["x1"], sp["y1"],
                            sw_rect[0], sw_rect[1], sw_rect[2], sw_rect[3],
                        )
                        if sw_rect is not None
                        else 0.0
                    )
                    sp_rem_area = max(0.0, sp["area_m2"] - ov_a)
                    if sp_rem_area <= 1e-9:
                        continue

                    sp_mode, a_bot, a_top, a_left, a_right = classify_and_split_panel(
                        sp["lx_m"],
                        sp["ly_m"],
                        bot_ok=(sp["bot_id"] in active_all_edges),
                        top_ok=(sp["top_id"] in active_all_edges),
                        left_ok=(sp["left_id"] in active_all_edges),
                        right_ok=(sp["right_id"] in active_all_edges),
                    )
                    sub_modes.append(sp_mode)
                    sp_tot_a = a_bot + a_top + a_left + a_right
                    if sp_tot_a > 1e-9:
                        scale_rem = sp_rem_area / sp_tot_a
                        targets = [
                            (sp["bot_id"], a_bot * scale_rem, "X"),
                            (sp["top_id"], a_top * scale_rem, "X"),
                            (sp["left_id"], a_left * scale_rem, "Y"),
                            (sp["right_id"], a_right * scale_rem, "Y"),
                        ]
                        for eid, sub_a, axis_d in targets:
                            if sub_a <= 1e-9:
                                continue
                            frac = sub_a / rem_slab_area
                            if axis_d == "X":
                                tot_x_area += sub_a
                            else:
                                tot_y_area += sub_a
                            ed = _ensure_edge(eid)
                            g_s = bay_g_std * frac
                            g_d = bay_g_des * frac
                            q_s = p_live_std * frac
                            q_d = p_live_des * frac
                            ed["area"] += sub_a
                            ed["g_std"] += g_s
                            ed["g_des"] += g_d
                            ed["q_std"] += q_s
                            ed["q_des"] += q_d
                            ed["from_main_std"] += g_s + q_s
                            ed["from_main_des"] += g_d + q_d
                    else:
                        frac = sp_rem_area / rem_slab_area
                        g_s, g_d = bay_g_std * frac, bay_g_des * frac
                        q_s, q_d = p_live_std * frac, p_live_des * frac
                        direct_slab_to_col_std += g_s + q_s
                        direct_slab_to_col_des += g_d + q_d
                        for ax_c in bay_corners:
                            col_delta[ax_c]["beam_dead_std"] += 0.25 * g_s
                            col_delta[ax_c]["beam_dead_des"] += 0.25 * g_d
                            col_delta[ax_c]["beam_live_std"] += 0.25 * q_s
                            col_delta[ax_c]["beam_live_des"] += 0.25 * q_d
                            _add_flow(flow_std, slab_node_name, axis_pos_type[ax_c], 0.25 * (g_s + q_s))
                            _add_flow(flow_des, slab_node_name, axis_pos_type[ax_c], 0.25 * (g_d + q_d))

                for ax_c in bay_corners:
                    col_delta[ax_c]["trib_area"] += 0.25 * rem_slab_area

                l1, l2 = min(lx, ly), max(lx, ly)
                ratio = round(l2 / max(l1, 1e-6), 2)
                eff_work_mode = sub_modes[0] if len(sub_modes) == 1 else f"{'/'.join(dict.fromkeys(sub_modes))} (+DP)"
                slab_items.append(
                    SlabLoadTransferItem(
                        story_index=s_idx,
                        story_tag=s_tag,
                        story_name=story.name,
                        panel_id=f"{p_short}-{s_tag}",
                        sub_type=mode,
                        bay_key=bay_key,
                        lx_m=round(lx, 2),
                        ly_m=round(ly, 2),
                        area_m2=round(rem_slab_area, 2),
                        thickness_mm=hs_mm,
                        aspect_ratio=ratio,
                        work_mode=eff_work_mode,
                        gk_kN_m2=round(bay_g_std / rem_slab_area, 2),
                        gd_kN_m2=round(bay_g_des / rem_slab_area, 2),
                        qk_kN_m2=round(sl["qk"], 2),
                        qd_kN_m2=round(sl["qd"] * gamma_n, 2),
                        total_std_kN=round(bay_g_std + p_live_std, 2),
                        total_des_kN=round(bay_g_des + p_live_des, 2),
                        area_to_x_edge_m2=round(0.5 * tot_x_area, 2),
                        area_to_y_edge_m2=round(0.5 * tot_y_area, 2),
                        finishing_preset=bay_cfg.finishing_preset,
                        partition_gk_kN_m2=round(p_part_std / rem_slab_area, 2),
                        extra_dead_kN_m2=round(p_extra_std / rem_slab_area, 2),
                    )
                )

        # Ban công mặt tiền & mặt hậu (kể cấu hình tải riêng từng ban công & tải lan can mép ngoài)
        bc_defs = []
        if story.front_cantilever_m > 0:
            bc_defs.append(
                (
                    "BC-FRONT",
                    f"BC-Truoc-{s_tag}",
                    float(story.front_cantilever_m),
                    int(getattr(story, "front_cantilever_h_mm", info.preliminary.slab_h_mm)),
                    0,
                )
            )
        if story.rear_cantilever_m > 0:
            bc_defs.append(
                (
                    "BC-REAR",
                    f"BC-Sau-{s_tag}",
                    float(story.rear_cantilever_m),
                    int(getattr(story, "rear_cantilever_h_mm", info.preliminary.slab_h_mm)),
                    ny_axes - 1,
                )
            )

        for bc_key, bc_id, bc_len, bc_h, y_edge_idx in bc_defs:
            bc_cfg = info.get_bay_load_config(story, bc_key)
            bc_fin_layers = resolve_finishing_layers_for_preset(
                bc_cfg.finishing_preset,
                custom_presets=custom_presets,
                fallback_layers=finishing_layers,
            )
            bc_usage = bc_cfg.usage_code if bc_cfg.usage_code else "A1_BAN_CONG"
            bc_qk_ov = bc_cfg.qk_override_kN_m2 if bc_cfg.qk_override_kN_m2 >= 0.0 else None
            sl_bc = calc_slab_loads(
                bc_h,
                bc_usage,
                bc_fin_layers,
                partition_load_kN_m2=bc_cfg.partition_equiv_kN_m2,
                extra_dead_kN_m2=bc_cfg.extra_dead_kN_m2,
                qk_override_kN_m2=bc_qk_ov,
            )
            bc_area_tot = grid.total_width_m * bc_len

            p_self_std = sl_bc["self_gk"] * bc_area_tot
            p_self_des = sl_bc["self_gd"] * bc_area_tot * gamma_n
            p_fin_std = sl_bc["finish_gk"] * bc_area_tot
            p_fin_des = sl_bc["finish_gd"] * bc_area_tot * gamma_n
            p_part_std = sl_bc["partition_gk"] * bc_area_tot
            p_part_des = sl_bc["partition_gd"] * bc_area_tot * gamma_n
            p_extra_std = sl_bc["extra_gk"] * bc_area_tot + balcony_railing_kN_m * grid.total_width_m
            p_extra_des = (sl_bc["extra_gd"] * bc_area_tot + balcony_railing_kN_m * grid.total_width_m * 1.1) * gamma_n
            p_live_std = sl_bc["qk"] * bc_area_tot
            p_live_des = sl_bc["qd"] * bc_area_tot * gamma_n

            src_std["BT bản thân sàn"] += p_self_std
            src_des["BT bản thân sàn"] += p_self_des
            src_std["Lớp hoàn thiện sàn"] += p_fin_std
            src_des["Lớp hoàn thiện sàn"] += p_fin_des
            src_std["Hoạt tải sàn & BC"] += p_live_std
            src_des["Hoạt tải sàn & BC"] += p_live_des
            _add_src(src_std, "Tường ngăn trên sàn", p_part_std)
            _add_src(src_des, "Tường ngăn trên sàn", p_part_des)
            _add_src(src_std, "Tải trọng đặc biệt", p_extra_std)
            _add_src(src_des, "Tải trọng đặc biệt", p_extra_des)

            bc_node = "Ban công"
            _add_flow(flow_std, "BT bản thân sàn", bc_node, p_self_std)
            _add_flow(flow_des, "BT bản thân sàn", bc_node, p_self_des)
            _add_flow(flow_std, "Lớp hoàn thiện sàn", bc_node, p_fin_std)
            _add_flow(flow_des, "Lớp hoàn thiện sàn", bc_node, p_fin_des)
            _add_flow(flow_std, "Hoạt tải sàn & BC", bc_node, p_live_std)
            _add_flow(flow_des, "Hoạt tải sàn & BC", bc_node, p_live_des)
            _add_flow(flow_std, "Tường ngăn trên sàn", bc_node, p_part_std)
            _add_flow(flow_des, "Tường ngăn trên sàn", bc_node, p_part_des)
            _add_flow(flow_std, "Tải trọng đặc biệt", bc_node, p_extra_std)
            _add_flow(flow_des, "Tải trọng đặc biệt", bc_node, p_extra_des)

            bc_g_tot_std = p_self_std + p_fin_std + p_part_std + p_extra_std
            bc_g_tot_des = p_self_des + p_fin_des + p_part_des + p_extra_des

            y_lbl_edge = y_labels[y_edge_idx]
            for ix, lx in enumerate(x_spans):
                sub_a = lx * bc_len
                frac_x = lx / max(grid.total_width_m, 1e-9)
                g_s = bc_g_tot_std * frac_x
                g_d = bc_g_tot_des * frac_x
                q_s = p_live_std * frac_x
                q_d = p_live_des * frac_x

                ax_l = make_column_axis_id(x_labels[ix], y_lbl_edge)
                ax_r = make_column_axis_id(x_labels[ix + 1], y_lbl_edge)
                col_delta[ax_l]["trib_area"] += 0.5 * sub_a
                col_delta[ax_r]["trib_area"] += 0.5 * sub_a

                edge_id = f"BX-{y_lbl_edge}-{ix}"
                if edge_id in active_grid_edges:
                    ed = _ensure_edge(edge_id)
                    ed["area"] += sub_a
                    ed["g_std"] += g_s
                    ed["g_des"] += g_d
                    ed["q_std"] += q_s
                    ed["q_des"] += q_d
                    ed["from_bc_std"] += g_s + q_s
                    ed["from_bc_des"] += g_d + q_d
                else:
                    direct_slab_to_col_std += g_s + q_s
                    direct_slab_to_col_des += g_d + q_d
                    for ax_end in (ax_l, ax_r):
                        col_delta[ax_end]["beam_dead_std"] += 0.5 * g_s
                        col_delta[ax_end]["beam_dead_des"] += 0.5 * g_d
                        col_delta[ax_end]["beam_live_std"] += 0.5 * q_s
                        col_delta[ax_end]["beam_live_des"] += 0.5 * q_d
                        _add_flow(flow_std, bc_node, axis_pos_type[ax_end], 0.5 * (g_s + q_s))
                        _add_flow(flow_des, bc_node, axis_pos_type[ax_end], 0.5 * (g_d + q_d))

            slab_items.append(
                SlabLoadTransferItem(
                    story_index=s_idx,
                    story_tag=s_tag,
                    story_name=story.name,
                    panel_id=bc_id,
                    sub_type="Ban công",
                    bay_key=bc_key,
                    lx_m=round(grid.total_width_m, 2),
                    ly_m=round(bc_len, 2),
                    area_m2=round(bc_area_tot, 2),
                    thickness_mm=bc_h,
                    aspect_ratio=round(grid.total_width_m / max(bc_len, 0.1), 2),
                    work_mode="Công xôn",
                    gk_kN_m2=round(bc_g_tot_std / max(bc_area_tot, 1e-6), 2),
                    gd_kN_m2=round(bc_g_tot_des / max(bc_area_tot, 1e-6), 2),
                    qk_kN_m2=round(sl_bc["qk"], 2),
                    qd_kN_m2=round(sl_bc["qd"] * gamma_n, 2),
                    total_std_kN=round(bc_g_tot_std + p_live_std, 2),
                    total_des_kN=round(bc_g_tot_des + p_live_des, 2),
                    area_to_x_edge_m2=round(bc_area_tot, 2),
                    area_to_y_edge_m2=0.0,
                    finishing_preset=bc_cfg.finishing_preset,
                    partition_gk_kN_m2=round(p_part_std / max(bc_area_tot, 1e-6), 2),
                    extra_dead_kN_m2=round(p_extra_std / max(bc_area_tot, 1e-6), 2),
                )
            )

        # Tải trọng đặc biệt đặt lên ô sàn / ban công của tầng s_idx (bồn nước mái, thang máy gia đình...)
        for sp_ld in info.get_effective_special_loads():
            if sp_ld.story_index != s_idx:
                continue
            g_s = max(0.0, float(sp_ld.gk_kN))
            q_s = max(0.0, float(sp_ld.qk_kN))
            if g_s + q_s <= 1e-9:
                continue
            g_d = g_s * float(sp_ld.gamma_f_g) * gamma_n
            q_d = q_s * float(sp_ld.gamma_f_q) * gamma_n

            _add_src(src_std, "Tải trọng đặc biệt", g_s + q_s)
            _add_src(src_des, "Tải trọng đặc biệt", g_d + q_d)

            sp_bk = str(sp_ld.bay_key or "")
            routed = False

            if sp_bk in ("BC-FRONT", "BC-REAR"):
                y_e_idx = 0 if sp_bk == "BC-FRONT" else (ny_axes - 1)
                y_lbl_e = y_labels[y_e_idx]
                _add_flow(flow_std, "Tải trọng đặc biệt", "Ban công", g_s + q_s)
                _add_flow(flow_des, "Tải trọng đặc biệt", "Ban công", g_d + q_d)
                for ix, lx in enumerate(x_spans):
                    frac_x = lx / max(grid.total_width_m, 1e-9)
                    eid = f"BX-{y_lbl_e}-{ix}"
                    if eid in active_grid_edges:
                        ed = _ensure_edge(eid)
                        ed["g_spec_std"] += g_s * frac_x
                        ed["g_spec_des"] += g_d * frac_x
                        ed["q_spec_std"] += q_s * frac_x
                        ed["q_spec_des"] += q_d * frac_x
                        ed["from_bc_std"] += (g_s + q_s) * frac_x
                        ed["from_bc_des"] += (g_d + q_d) * frac_x
                    else:
                        direct_slab_to_col_std += (g_s + q_s) * frac_x
                        direct_slab_to_col_des += (g_d + q_d) * frac_x
                        for ax_end in (
                            make_column_axis_id(x_labels[ix], y_lbl_e),
                            make_column_axis_id(x_labels[ix + 1], y_lbl_e),
                        ):
                            col_delta[ax_end]["beam_dead_std"] += 0.5 * g_s * frac_x
                            col_delta[ax_end]["beam_dead_des"] += 0.5 * g_d * frac_x
                            col_delta[ax_end]["beam_live_std"] += 0.5 * q_s * frac_x
                            col_delta[ax_end]["beam_live_des"] += 0.5 * q_d * frac_x
                            _add_flow(flow_std, "Ban công", axis_pos_type[ax_end], 0.5 * (g_s + q_s) * frac_x)
                            _add_flow(flow_des, "Ban công", axis_pos_type[ax_end], 0.5 * (g_d + q_d) * frac_x)
                routed = True
            elif "-" in sp_bk:
                parts = sp_bk.split("-")
                if len(parts) == 2 and parts[0].isdigit() and parts[1].isdigit():
                    b_ix, b_iy = int(parts[0]), int(parts[1])
                    if 0 <= b_ix < len(x_spans) and 0 <= b_iy < len(y_spans):
                        sp_subs = build_bay_subpanels(info, story, b_ix, b_iy)
                        bay_area = max(x_spans[b_ix] * y_spans[b_iy], 1e-9)
                        _add_flow(flow_std, "Tải trọng đặc biệt", "Sàn chính & Sân thượng", g_s + q_s)
                        _add_flow(flow_des, "Tải trọng đặc biệt", "Sàn chính & Sân thượng", g_d + q_d)
                        b_corners = [
                            make_column_axis_id(x_labels[cx_i], y_labels[cy_i])
                            for cx_i in (b_ix, b_ix + 1)
                            for cy_i in (b_iy, b_iy + 1)
                        ]
                        for sp_sub in sp_subs:
                            _, a_b, a_t, a_l, a_r = classify_and_split_panel(
                                sp_sub["lx_m"],
                                sp_sub["ly_m"],
                                bot_ok=(sp_sub["bot_id"] in active_all_edges),
                                top_ok=(sp_sub["top_id"] in active_all_edges),
                                left_ok=(sp_sub["left_id"] in active_all_edges),
                                right_ok=(sp_sub["right_id"] in active_all_edges),
                            )
                            t_list = [
                                (sp_sub["bot_id"], a_b),
                                (sp_sub["top_id"], a_t),
                                (sp_sub["left_id"], a_l),
                                (sp_sub["right_id"], a_r),
                            ]
                            if any(a_v > 1e-9 for _, a_v in t_list):
                                for eid, a_v in t_list:
                                    if a_v <= 1e-9:
                                        continue
                                    f_r = a_v / bay_area
                                    ed = _ensure_edge(eid)
                                    ed["g_spec_std"] += g_s * f_r
                                    ed["g_spec_des"] += g_d * f_r
                                    ed["q_spec_std"] += q_s * f_r
                                    ed["q_spec_des"] += q_d * f_r
                                    ed["from_main_std"] += (g_s + q_s) * f_r
                                    ed["from_main_des"] += (g_d + q_d) * f_r
                            else:
                                f_r = sp_sub["area_m2"] / bay_area
                                direct_slab_to_col_std += (g_s + q_s) * f_r
                                direct_slab_to_col_des += (g_d + q_d) * f_r
                                for ax_c in b_corners:
                                    col_delta[ax_c]["beam_dead_std"] += 0.25 * g_s * f_r
                                    col_delta[ax_c]["beam_dead_des"] += 0.25 * g_d * f_r
                                    col_delta[ax_c]["beam_live_std"] += 0.25 * q_s * f_r
                                    col_delta[ax_c]["beam_live_des"] += 0.25 * q_d * f_r
                                    _add_flow(flow_std, "Sàn chính & Sân thượng", axis_pos_type[ax_c], 0.25 * (g_s + q_s) * f_r)
                                    _add_flow(flow_des, "Sàn chính & Sân thượng", axis_pos_type[ax_c], 0.25 * (g_d + q_d) * f_r)
                        routed = True

            if not routed:
                nodes = _distribute_point_to_grid_nodes(
                    0.5 * grid.total_width_m, 0.5 * grid.total_length_m, x_coords, y_coords, x_labels, y_labels
                )
                direct_slab_to_col_std += g_s + q_s
                direct_slab_to_col_des += g_d + q_d
                for ax_n, wt in nodes:
                    col_delta[ax_n]["beam_dead_std"] += g_s * wt
                    col_delta[ax_n]["beam_dead_des"] += g_d * wt
                    col_delta[ax_n]["beam_live_std"] += q_s * wt
                    col_delta[ax_n]["beam_live_des"] += q_d * wt
                    _add_flow(flow_std, "Tải trọng đặc biệt", axis_pos_type[ax_n], (g_s + q_s) * wt)
                    _add_flow(flow_des, "Tải trọng đặc biệt", axis_pos_type[ax_n], (g_d + q_d) * wt)

            special_load_items.append(
                {
                    "load_id": sp_ld.load_id,
                    "story_index": s_idx,
                    "story_name": story.name,
                    "name": sp_ld.name,
                    "bay_key": sp_bk,
                    "gk_kN": round(g_s, 2),
                    "qk_kN": round(q_s, 2),
                    "total_std_kN": round(g_s + q_s, 2),
                    "total_des_kN": round(g_d + q_d, 2),
                }
            )

        # ---------------------------------------------------------------------
        # CẤP 2: HỆ DẦM ĐANG BẬT (DẦM CHÍNH X, DẦM DỌC Y, DẦM PHỤ DP) -> CỘT
        # ---------------------------------------------------------------------
        st_walls = info.get_story_walls(story)
        wall_by_grid_beam: Dict[str, WallSegment] = {}
        wall_by_dp_beam: Dict[str, WallSegment] = {}
        for w in st_walls:
            w_dir = str(w.direction).upper()
            if w_dir == "DP" or (w.beam_id and not w.beam_id.startswith(("BX-", "BY-"))):
                dp_key = w.beam_id if w.beam_id else w.axis_label
                wall_by_dp_beam[dp_key] = w
            else:
                g_key = w.beam_id if w.beam_id else f"B{w_dir}-{w.axis_label}-{w.span_index}"
                wall_by_grid_beam[g_key] = w

        grid_edges: List[Tuple[str, str, str, float, str, str, bool]] = []
        for iy, y_lbl in enumerate(y_labels):
            is_perim_x = (iy == 0) or (iy == ny_axes - 1)
            for ix, span_x in enumerate(x_spans):
                grid_edges.append(
                    (
                        f"BX-{y_lbl}-{ix}",
                        f"DC-{y_lbl}({x_labels[ix]}-{x_labels[ix + 1]})",
                        "Dầm chính",
                        span_x,
                        make_column_axis_id(x_labels[ix], y_lbl),
                        make_column_axis_id(x_labels[ix + 1], y_lbl),
                        is_perim_x,
                    )
                )
        for ix, x_lbl in enumerate(x_labels):
            is_perim_y = (ix == 0) or (ix == nx_axes - 1)
            for iy, span_y in enumerate(y_spans):
                grid_edges.append(
                    (
                        f"BY-{x_lbl}-{iy}",
                        f"DD-{x_lbl}({y_labels[iy]}-{y_labels[iy + 1]})",
                        "Dầm dọc",
                        span_y,
                        make_column_axis_id(x_lbl, y_labels[iy]),
                        make_column_axis_id(x_lbl, y_labels[iy + 1]),
                        is_perim_y,
                    )
                )

        # 2A. Tuyến dầm lưới ĐANG BẬT
        for eid, def_lbl, def_btype, span_m, node_i, node_j, is_perim in grid_edges:
            bm = grid_beam_by_id.get(eid)
            if bm is None or not bool(bm.active):
                continue

            b_mm = int(bm.b_mm)
            h_mm = int(bm.h_mm)
            b_type = bm.beam_type if bm is not None else def_btype
            b_lbl = bm.label if bm is not None else def_lbl

            g_self_std_m = (b_mm / 1000.0) * (h_mm / 1000.0) * 25.0
            g_self_des_m = g_self_std_m * 1.1 * gamma_n
            p_self_std = g_self_std_m * span_m
            p_self_des = g_self_des_m * span_m

            w_seg = wall_by_grid_beam.get(eid)
            g_wall_std_m, g_wall_des_m = 0.0, 0.0
            if w_seg is not None and w_seg.thickness_mm > 0:
                if not (story.is_roof and not is_perim and not story.walls):
                    h_bm_for_w = h_mm if h_mm > 0 else info.preliminary.main_beam_h_mm
                    h_w = get_wall_height_on_story_beam_m(info, s_idx, h_bm_for_w, is_perim, w_seg.custom_height_m)
                    wl = calc_wall_line_load(
                        h_w,
                        w_seg.thickness_mm,
                        brick_type=w_seg.brick_type,
                        opening_ratio=0.0 if (story.is_roof and is_perim and w_seg.custom_height_m <= 0.0) else w_seg.opening_ratio,
                    )
                    g_wall_std_m = wl["gk_kN_m"]
                    g_wall_des_m = wl["gd_kN_m"] * gamma_n
            p_wall_std = g_wall_std_m * span_m
            p_wall_des = g_wall_des_m * span_m

            ed = edge_slab.get(eid)
            trib_a = ed["area"] if ed else 0.0
            p_slab_g_std = ed["g_std"] if ed else 0.0
            p_slab_g_des = ed["g_des"] if ed else 0.0
            p_slab_q_std = ed["q_std"] if ed else 0.0
            p_slab_q_des = ed["q_des"] if ed else 0.0
            p_spec_g_std = ed["g_spec_std"] if ed else 0.0
            p_spec_g_des = ed["g_spec_des"] if ed else 0.0
            p_spec_q_std = ed["q_spec_std"] if ed else 0.0
            p_spec_q_des = ed["q_spec_des"] if ed else 0.0

            # Cộng tải tập trung Cột cấy đặt lên đúng đoạn dầm chuyển này (phân phối đòn bẩy về 2 gối khớp FEM)
            pc_list = planted_pts_by_story_beam.get((s_idx, eid), [])
            p_pc_g_std = p_pc_g_des = p_pc_q_std = p_pc_q_des = 0.0
            pc_end_i_gd_s = pc_end_j_gd_s = pc_end_i_gd_d = pc_end_j_gd_d = 0.0
            pc_end_i_q_s = pc_end_j_q_s = pc_end_i_q_d = pc_end_j_q_d = 0.0
            for pc_rec in pc_list:
                gs_pc = float(pc_rec["R_dead_std_kN"])
                gd_pc = float(pc_rec["R_dead_des_kN"]) * gamma_n
                qs_pc = float(pc_rec["R_live_std_kN"])
                qd_pc = float(pc_rec["R_live_des_kN"]) * gamma_n
                r_pc = max(0.0, min(1.0, float(pc_rec["pos_ratio"])))
                wl_pc, wr_pc = 1.0 - r_pc, r_pc
                p_pc_g_std += gs_pc
                p_pc_g_des += gd_pc
                p_pc_q_std += qs_pc
                p_pc_q_des += qd_pc
                pc_end_i_gd_s += gs_pc * wl_pc
                pc_end_j_gd_s += gs_pc * wr_pc
                pc_end_i_gd_d += gd_pc * wl_pc
                pc_end_j_gd_d += gd_pc * wr_pc
                pc_end_i_q_s += qs_pc * wl_pc
                pc_end_j_q_s += qs_pc * wr_pc
                pc_end_i_q_d += qd_pc * wl_pc
                pc_end_j_q_d += qd_pc * wr_pc
                _add_src(src_std, "Tải trọng đặc biệt", gs_pc + qs_pc)
                _add_src(src_des, "Tải trọng đặc biệt", gd_pc + qd_pc)

            p_dead_base_std = p_self_std + p_wall_std + p_slab_g_std + p_spec_g_std
            p_dead_base_des = p_self_des + p_wall_des + p_slab_g_des + p_spec_g_des
            p_live_base_std = p_slab_q_std + p_spec_q_std
            p_live_base_des = p_slab_q_des + p_spec_q_des

            p_dead_std = p_dead_base_std + p_pc_g_std
            p_dead_des = p_dead_base_des + p_pc_g_des
            p_live_std = p_live_base_std + p_pc_q_std
            p_live_des = p_live_base_des + p_pc_q_des
            p_tot_std = p_dead_std + p_live_std
            p_tot_des = p_dead_des + p_live_des

            raw_beams_tot_std += p_tot_std
            raw_beams_tot_des += p_tot_des

            src_std["BT bản thân dầm"] += p_self_std
            src_des["BT bản thân dầm"] += p_self_des
            src_std["Tường xây trên dầm"] += p_wall_std
            src_des["Tường xây trên dầm"] += p_wall_des

            beam_group = b_type if b_type in ("Dầm chính", "Dầm dọc", "Dầm phụ") else "Dầm chính"
            _add_flow(flow_std, "BT bản thân dầm", beam_group, p_self_std)
            _add_flow(flow_des, "BT bản thân dầm", beam_group, p_self_des)
            _add_flow(flow_std, "Tường xây trên dầm", beam_group, p_wall_std)
            _add_flow(flow_des, "Tường xây trên dầm", beam_group, p_wall_des)
            if p_pc_g_std + p_pc_q_std > 1e-9:
                _add_flow(flow_std, "Tải trọng đặc biệt", beam_group, p_pc_g_std + p_pc_q_std)
                _add_flow(flow_des, "Tải trọng đặc biệt", beam_group, p_pc_g_des + p_pc_q_des)
            if ed:
                _add_flow(flow_std, "Sàn chính & Sân thượng", beam_group, ed["from_main_std"])
                _add_flow(flow_des, "Sàn chính & Sân thượng", beam_group, ed["from_main_des"])
                _add_flow(flow_std, "Ban công", beam_group, ed["from_bc_std"])
                _add_flow(flow_des, "Ban công", beam_group, ed["from_bc_des"])
                _add_flow(flow_std, "Cầu thang bộ", beam_group, ed["from_stair_std"])
                _add_flow(flow_des, "Cầu thang bộ", beam_group, ed["from_stair_des"])

            for end_ax, pc_gd_s, pc_gd_d, pc_q_s, pc_q_d in (
                (node_i, pc_end_i_gd_s, pc_end_i_gd_d, pc_end_i_q_s, pc_end_i_q_d),
                (node_j, pc_end_j_gd_s, pc_end_j_gd_d, pc_end_j_q_s, pc_end_j_q_d),
            ):
                col_delta[end_ax]["beam_dead_std"] += 0.5 * p_dead_base_std + pc_gd_s
                col_delta[end_ax]["beam_dead_des"] += 0.5 * p_dead_base_des + pc_gd_d
                col_delta[end_ax]["beam_live_std"] += 0.5 * p_live_base_std + pc_q_s
                col_delta[end_ax]["beam_live_des"] += 0.5 * p_live_base_des + pc_q_d
                _add_flow(flow_std, beam_group, axis_pos_type[end_ax], 0.5 * (p_dead_base_std + p_live_base_std) + pc_gd_s + pc_q_s)
                _add_flow(flow_des, beam_group, axis_pos_type[end_ax], 0.5 * (p_dead_base_des + p_live_base_des) + pc_gd_d + pc_q_d)

            beam_items.append(
                BeamLoadTransferItem(
                    story_index=s_idx,
                    story_tag=s_tag,
                    story_name=story.name,
                    beam_id=eid,
                    full_id=make_beam_full_id(b_lbl, s_idx),
                    beam_type=beam_group,
                    b_mm=b_mm,
                    h_mm=h_mm,
                    length_m=round(span_m, 2),
                    trib_slab_area_m2=round(trib_a, 2),
                    g_self_std_kN_m=round(g_self_std_m, 2),
                    g_self_des_kN_m=round(g_self_des_m, 2),
                    g_wall_std_kN_m=round(g_wall_std_m, 2),
                    g_wall_des_kN_m=round(g_wall_des_m, 2),
                    g_slab_std_kN_m=round(p_slab_g_std / max(span_m, 1e-6), 2),
                    g_slab_des_kN_m=round(p_slab_g_des / max(span_m, 1e-6), 2),
                    q_slab_std_kN_m=round(p_live_std / max(span_m, 1e-6), 2),
                    q_slab_des_kN_m=round(p_live_des / max(span_m, 1e-6), 2),
                    total_line_std_kN_m=round(p_tot_std / max(span_m, 1e-6), 2),
                    total_line_des_kN_m=round(p_tot_des / max(span_m, 1e-6), 2),
                    total_std_kN=round(p_tot_std, 2),
                    total_des_kN=round(p_tot_des, 2),
                    end_node_i=node_i,
                    end_node_j=node_j,
                    reaction_each_end_std_kN=round(0.5 * p_tot_std, 2),
                    reaction_each_end_des_kN=round(0.5 * p_tot_des, 2),
                    g_special_std_kN_m=round(p_spec_g_std / max(span_m, 1e-6), 2),
                    g_special_des_kN_m=round(p_spec_g_des / max(span_m, 1e-6), 2),
                )
            )

        # 2B. Dầm phụ DP (tự trọng + tường xây trên DP + tải sàn/thang + tải đặc biệt)
        for bm in story.beams:
            if not bm.is_secondary or not bm.active:
                continue
            span_m = bm.length_m
            if span_m <= 1e-4:
                continue

            g_self_std_m = (bm.b_mm / 1000.0) * (bm.h_mm / 1000.0) * 25.0
            g_self_des_m = g_self_std_m * 1.1 * gamma_n
            p_self_std = g_self_std_m * span_m
            p_self_des = g_self_des_m * span_m

            g_wall_std_m, g_wall_des_m = 0.0, 0.0
            dp_w_seg = wall_by_dp_beam.get(bm.beam_id) or wall_by_dp_beam.get(bm.label)
            if dp_w_seg is not None and dp_w_seg.thickness_mm > 0:
                h_w = get_wall_height_on_story_beam_m(info, s_idx, bm.h_mm, False, dp_w_seg.custom_height_m)
                wl = calc_wall_line_load(
                    h_w,
                    dp_w_seg.thickness_mm,
                    brick_type=dp_w_seg.brick_type,
                    opening_ratio=dp_w_seg.opening_ratio,
                )
                g_wall_std_m = wl["gk_kN_m"]
                g_wall_des_m = wl["gd_kN_m"] * gamma_n
            p_wall_std = g_wall_std_m * span_m
            p_wall_des = g_wall_des_m * span_m

            ed = edge_slab.get(bm.beam_id)
            trib_a = ed["area"] if ed else 0.0
            p_slab_g_std = ed["g_std"] if ed else 0.0
            p_slab_g_des = ed["g_des"] if ed else 0.0
            p_slab_q_std = ed["q_std"] if ed else 0.0
            p_slab_q_des = ed["q_des"] if ed else 0.0
            p_spec_g_std = ed["g_spec_std"] if ed else 0.0
            p_spec_g_des = ed["g_spec_des"] if ed else 0.0
            p_spec_q_std = ed["q_spec_std"] if ed else 0.0
            p_spec_q_des = ed["q_spec_des"] if ed else 0.0

            p_dead_std = p_self_std + p_wall_std + p_slab_g_std + p_spec_g_std
            p_dead_des = p_self_des + p_wall_des + p_slab_g_des + p_spec_g_des
            p_live_std = p_slab_q_std + p_spec_q_std
            p_live_des = p_slab_q_des + p_spec_q_des
            p_tot_std = p_dead_std + p_live_std
            p_tot_des = p_dead_des + p_live_des

            raw_beams_tot_std += p_tot_std
            raw_beams_tot_des += p_tot_des

            src_std["BT bản thân dầm"] += p_self_std
            src_des["BT bản thân dầm"] += p_self_des
            src_std["Tường xây trên dầm"] += p_wall_std
            src_des["Tường xây trên dầm"] += p_wall_des

            _add_flow(flow_std, "BT bản thân dầm", "Dầm phụ", p_self_std)
            _add_flow(flow_des, "BT bản thân dầm", "Dầm phụ", p_self_des)
            _add_flow(flow_std, "Tường xây trên dầm", "Dầm phụ", p_wall_std)
            _add_flow(flow_des, "Tường xây trên dầm", "Dầm phụ", p_wall_des)
            if ed:
                _add_flow(flow_std, "Sàn chính & Sân thượng", "Dầm phụ", ed["from_main_std"])
                _add_flow(flow_des, "Sàn chính & Sân thượng", "Dầm phụ", ed["from_main_des"])
                _add_flow(flow_std, "Ban công", "Dầm phụ", ed["from_bc_std"])
                _add_flow(flow_des, "Ban công", "Dầm phụ", ed["from_bc_des"])
                _add_flow(flow_std, "Cầu thang bộ", "Dầm phụ", ed["from_stair_std"])
                _add_flow(flow_des, "Cầu thang bộ", "Dầm phụ", ed["from_stair_des"])

            end1_nodes = _distribute_point_to_grid_nodes(bm.x1_m, bm.y1_m, x_coords, y_coords, x_labels, y_labels)
            end2_nodes = _distribute_point_to_grid_nodes(bm.x2_m, bm.y2_m, x_coords, y_coords, x_labels, y_labels)
            for node_list in (end1_nodes, end2_nodes):
                for ax_n, wt in node_list:
                    col_delta[ax_n]["beam_dead_std"] += 0.5 * p_dead_std * wt
                    col_delta[ax_n]["beam_dead_des"] += 0.5 * p_dead_des * wt
                    col_delta[ax_n]["beam_live_std"] += 0.5 * p_live_std * wt
                    col_delta[ax_n]["beam_live_des"] += 0.5 * p_live_des * wt
                    _add_flow(flow_std, "Dầm phụ", axis_pos_type[ax_n], 0.5 * p_tot_std * wt)
                    _add_flow(flow_des, "Dầm phụ", axis_pos_type[ax_n], 0.5 * p_tot_des * wt)

            for end_idx, (ex, ey) in enumerate(((bm.x1_m, bm.y1_m), (bm.x2_m, bm.y2_m))):
                sup_eid, pos_a = _find_supporting_grid_beam(ex, ey, info, active_grid_edges)
                dp_support_reactions.append(
                    {
                        "story_index": s_idx,
                        "story_name": story.name,
                        "dp_beam_id": bm.beam_id,
                        "dp_full_id": make_beam_full_id(bm.label, s_idx),
                        "end_index": end_idx,
                        "x_m": round(ex, 4),
                        "y_m": round(ey, 4),
                        "support_grid_beam_id": sup_eid,
                        "dist_from_start_m": pos_a,
                        "R_dead_std_kN": round(0.5 * p_dead_std, 4),
                        "R_dead_des_kN": round(0.5 * p_dead_des / max(gamma_n, 1e-6), 4),
                        "R_live_std_kN": round(0.5 * p_live_std, 4),
                        "R_live_des_kN": round(0.5 * p_live_des / max(gamma_n, 1e-6), 4),
                    }
                )

            beam_items.append(
                BeamLoadTransferItem(
                    story_index=s_idx,
                    story_tag=s_tag,
                    story_name=story.name,
                    beam_id=bm.beam_id,
                    full_id=make_beam_full_id(bm.label, s_idx),
                    beam_type="Dầm phụ",
                    b_mm=int(bm.b_mm),
                    h_mm=int(bm.h_mm),
                    length_m=round(span_m, 2),
                    trib_slab_area_m2=round(trib_a, 2),
                    g_self_std_kN_m=round(g_self_std_m, 2),
                    g_self_des_kN_m=round(g_self_des_m, 2),
                    g_wall_std_kN_m=round(g_wall_std_m, 2),
                    g_wall_des_kN_m=round(g_wall_des_m, 2),
                    g_slab_std_kN_m=round(p_slab_g_std / max(span_m, 1e-6), 2),
                    g_slab_des_kN_m=round(p_slab_g_des / max(span_m, 1e-6), 2),
                    q_slab_std_kN_m=round(p_live_std / max(span_m, 1e-6), 2),
                    q_slab_des_kN_m=round(p_live_des / max(span_m, 1e-6), 2),
                    total_line_std_kN_m=round(p_tot_std / max(span_m, 1e-6), 2),
                    total_line_des_kN_m=round(p_tot_des / max(span_m, 1e-6), 2),
                    total_std_kN=round(p_tot_std, 2),
                    total_des_kN=round(p_tot_des, 2),
                    end_node_i=end1_nodes[0][0] if end1_nodes else "",
                    end_node_j=end2_nodes[0][0] if end2_nodes else "",
                    reaction_each_end_std_kN=round(0.5 * p_tot_std, 2),
                    reaction_each_end_des_kN=round(0.5 * p_tot_des, 2),
                    g_special_std_kN_m=round(p_spec_g_std / max(span_m, 1e-6), 2),
                    g_special_des_kN_m=round(p_spec_g_des / max(span_m, 1e-6), 2),
                )
            )

        # Trọng lượng bản thân Cột tầng s_idx
        for ix, xl in enumerate(x_labels):
            for iy, yl in enumerate(y_labels):
                ax = make_column_axis_id(xl, yl)
                cb, ch = info.get_column_section_mm(story, ax)
                c_std = (cb / 1000.0) * (ch / 1000.0) * 25.0 * story.height_m
                c_des = c_std * 1.1 * gamma_n
                col_delta[ax]["col_self_std"] = c_std
                col_delta[ax]["col_self_des"] = c_des
                src_std["BT bản thân cột"] += c_std
                src_des["BT bản thân cột"] += c_des
                _add_flow(flow_std, "BT bản thân cột", axis_pos_type[ax], c_std)
                _add_flow(flow_des, "BT bản thân cột", axis_pos_type[ax], c_des)

        story_col_delta.append(col_delta)

    # -------------------------------------------------------------------------
    # CẤP 3: CỘNG DỒN LỰC DỌC CỘT TỪ TẦNG MÁI XUỐNG TẦNG TRỆT (HỖ TRỢ ψ_n)
    # -------------------------------------------------------------------------
    n_stories = len(info.stories)
    cum_col: Dict[str, Dict[str, float]] = {
        ax: {
            "dead_std": 0.0,
            "dead_des": 0.0,
            "live_std": 0.0,
            "live_des": 0.0,
            "live_red_std": 0.0,
            "live_red_des": 0.0,
            "live_nonred_std": 0.0,
            "live_nonred_des": 0.0,
            "trib_area": 0.0,
            "trib_red_area": 0.0,
            "n_red": 0.0,
        }
        for ax in axis_pos_type
    }
    base_eff_col: Dict[str, Dict[str, float]] = {}
    col_items_rev: List[ColumnStoryTransferItem] = []

    for s_idx in range(n_stories - 1, -1, -1):
        story = info.stories[s_idx]
        s_tag = make_story_tag(s_idx)
        c_del = story_col_delta[s_idx]
        is_nonred_story = bool(story.is_roof)

        for ix, xl in enumerate(x_labels):
            for iy, yl in enumerate(y_labels):
                ax = make_column_axis_id(xl, yl)
                d = c_del[ax]
                cb, ch = info.get_column_section_mm(story, ax)

                d_dead_std = d["beam_dead_std"] + d["col_self_std"]
                d_dead_des = d["beam_dead_des"] + d["col_self_des"]
                d_live_std = d["beam_live_std"]
                d_live_des = d["beam_live_des"]

                cum_col[ax]["dead_std"] += d_dead_std
                cum_col[ax]["dead_des"] += d_dead_des
                cum_col[ax]["live_std"] += d_live_std
                cum_col[ax]["live_des"] += d_live_des
                cum_col[ax]["trib_area"] += d["trib_area"]

                if is_nonred_story:
                    cum_col[ax]["live_nonred_std"] += d_live_std
                    cum_col[ax]["live_nonred_des"] += d_live_des
                else:
                    cum_col[ax]["live_red_std"] += d_live_std
                    cum_col[ax]["live_red_des"] += d_live_des
                    cum_col[ax]["trib_red_area"] += d["trib_area"]
                    cum_col[ax]["n_red"] += 1.0

                n_red = int(cum_col[ax]["n_red"])
                avg_trib = cum_col[ax]["trib_red_area"] / max(n_red, 1)
                psi_n = calc_live_load_reduction_psi_n(n_red, avg_trib) if (use_live_red and n_red >= 2) else 1.0

                # Mục 8.3.3.2 TCVN 2737:2023: chỉ giảm hoạt tải các tầng sàn có mái, giữ nguyên 100% hoạt tải sân thượng/mái
                eff_live_std = cum_col[ax]["live_nonred_std"] + cum_col[ax]["live_red_std"] * psi_n
                eff_live_des = cum_col[ax]["live_nonred_des"] + cum_col[ax]["live_red_des"] * psi_n
                cum_std = cum_col[ax]["dead_std"] + eff_live_std
                cum_des = cum_col[ax]["dead_des"] + eff_live_des

                if s_idx == 0:
                    base_eff_col[ax] = {
                        "dead_std": cum_col[ax]["dead_std"],
                        "dead_des": cum_col[ax]["dead_des"],
                        "live_std": eff_live_std,
                        "live_des": eff_live_des,
                        "red_std": cum_col[ax]["live_std"] - eff_live_std,
                        "red_des": cum_col[ax]["live_des"] - eff_live_des,
                    }

                col_items_rev.append(
                    ColumnStoryTransferItem(
                        story_index=s_idx,
                        story_tag=s_tag,
                        story_name=story.name,
                        axis_id=ax,
                        col_full_id=make_column_full_id(xl, yl, s_idx),
                        position_type=axis_pos_type[ax],
                        b_mm=cb,
                        h_mm=ch,
                        height_m=round(story.height_m, 2),
                        trib_area_story_m2=round(d["trib_area"], 2),
                        from_beams_dead_std_kN=round(d["beam_dead_std"], 2),
                        from_beams_dead_des_kN=round(d["beam_dead_des"], 2),
                        from_beams_live_std_kN=round(d["beam_live_std"], 2),
                        from_beams_live_des_kN=round(d["beam_live_des"], 2),
                        col_self_std_kN=round(d["col_self_std"], 2),
                        col_self_des_kN=round(d["col_self_des"], 2),
                        delta_std_kN=round(d_dead_std + d_live_std, 2),
                        delta_des_kN=round(d_dead_des + d_live_des, 2),
                        cum_dead_std_kN=round(cum_col[ax]["dead_std"], 2),
                        cum_live_std_kN=round(eff_live_std, 2),
                        cum_std_kN=round(cum_std, 2),
                        cum_des_kN=round(cum_des, 2),
                        psi_n=psi_n,
                    )
                )

    column_story_items = sorted(col_items_rev, key=lambda c: (c.story_index, c.axis_id))

    # -------------------------------------------------------------------------
    # BỔ SUNG PHẦN NGẦM & TẦNG 1: CỔ MÓNG, GIẰNG MÓNG, ĐÀ KIỀNG (substructure_v2),
    # TƯỜNG TẦNG 1 TRÊN ĐÀ KIỀNG & SÀN TẦNG 1 CHỊU LỰC (NẾU BẬT)
    # -------------------------------------------------------------------------
    from ui.components.p2_ground_loads import compute_substructure_nodal_loads

    sub_loads = compute_substructure_nodal_loads(info, finishing_layers=finishing_layers, gamma_n=gamma_n)
    neck_h_m = float(sub_loads["neck_h_m"])
    neck_dead_std_by_axis: Dict[str, float] = {}
    neck_dead_des_by_axis: Dict[str, float] = {}
    tot_neck_dk_std = 0.0
    tot_neck_dk_des = 0.0

    for xl in x_labels:
        for yl in y_labels:
            ax = make_column_axis_id(xl, yl)
            sw_s = float(sub_loads["neck_sw_std"].get(ax, 0.0))
            sw_d = float(sub_loads["neck_sw_des"].get(ax, 0.0))
            w1_s = float(sub_loads["t1_wall_std"].get(ax, 0.0))
            w1_d = float(sub_loads["t1_wall_des"].get(ax, 0.0))
            s1g_s = float(sub_loads["slab1_dead_std"].get(ax, 0.0))
            s1g_d = float(sub_loads["slab1_dead_des"].get(ax, 0.0))
            s1q_s = float(sub_loads["slab1_live_std"].get(ax, 0.0))
            s1q_d = float(sub_loads["slab1_live_des"].get(ax, 0.0))

            ax_dead_s = sw_s + w1_s + s1g_s
            ax_dead_d = sw_d + w1_d + s1g_d
            if ax_dead_s > 1e-9 or ax_dead_d > 1e-9:
                neck_dead_std_by_axis[ax] = round(ax_dead_s, 4)
                neck_dead_des_by_axis[ax] = round(ax_dead_d, 4)
            tot_neck_dk_std += ax_dead_s + s1q_s
            tot_neck_dk_des += ax_dead_d + s1q_d

            if ax in base_eff_col:
                base_eff_col[ax]["dead_std"] += ax_dead_s
                base_eff_col[ax]["dead_des"] += ax_dead_d
                base_eff_col[ax]["live_std"] += s1q_s
                base_eff_col[ax]["live_des"] += s1q_d

            if sw_s > 1e-9 or sw_d > 1e-9:
                _add_flow(flow_std, "BT cổ móng, GM & đà kiềng", axis_pos_type[ax], sw_s)
                _add_flow(flow_des, "BT cổ móng, GM & đà kiềng", axis_pos_type[ax], sw_d)
            if w1_s > 1e-9 or w1_d > 1e-9:
                _add_flow(flow_std, "Tường Tầng 1 (trên ĐK/GM)", axis_pos_type[ax], w1_s)
                _add_flow(flow_des, "Tường Tầng 1 (trên ĐK/GM)", axis_pos_type[ax], w1_d)
            if (s1g_s + s1q_s) > 1e-9 or (s1g_d + s1q_d) > 1e-9:
                _add_flow(flow_std, "Sàn Tầng 1 (chịu lực trên ĐK)", axis_pos_type[ax], s1g_s + s1q_s)
                _add_flow(flow_des, "Sàn Tầng 1 (chịu lực trên ĐK)", axis_pos_type[ax], s1g_d + s1q_d)

    if sub_loads["tot_neck_sw_std"] > 1e-9:
        src_std["BT cổ móng, GM & đà kiềng"] = sub_loads["tot_neck_sw_std"]
        src_des["BT cổ móng, GM & đà kiềng"] = sub_loads["tot_neck_sw_des"]
    if sub_loads["tot_t1_wall_std"] > 1e-9:
        src_std["Tường Tầng 1 (trên ĐK/GM)"] = sub_loads["tot_t1_wall_std"]
        src_des["Tường Tầng 1 (trên ĐK/GM)"] = sub_loads["tot_t1_wall_des"]
    if (sub_loads["tot_slab1_dead_std"] + sub_loads["tot_slab1_live_std"]) > 1e-9:
        src_std["Sàn Tầng 1 (chịu lực trên ĐK)"] = sub_loads["tot_slab1_dead_std"] + sub_loads["tot_slab1_live_std"]
        src_des["Sàn Tầng 1 (chịu lực trên ĐK)"] = sub_loads["tot_slab1_dead_des"] + sub_loads["tot_slab1_live_des"]

    # -------------------------------------------------------------------------
    # CẤP 4: TRUYỀN XUỐNG MÓNG & KIỂM CHỨNG CÂN BẰNG 100%
    # -------------------------------------------------------------------------
    ftype = info.soil.foundation_type
    fnd_buckets: Dict[str, Dict[str, Any]] = {}
    tot_red_std = 0.0
    tot_red_des = 0.0

    for ix, xl in enumerate(x_labels):
        for iy, yl in enumerate(y_labels):
            ax = make_column_axis_id(xl, yl)
            b_eff = base_eff_col.get(
                ax,
                {"dead_std": 0.0, "dead_des": 0.0, "live_std": 0.0, "live_des": 0.0, "red_std": 0.0, "red_des": 0.0},
            )
            f_id = make_foundation_id(ftype, xl if ftype == "Móng băng" else ax)
            if f_id not in fnd_buckets:
                fnd_buckets[f_id] = {
                    "axes": [],
                    "dead_std": 0.0,
                    "live_std": 0.0,
                    "std": 0.0,
                    "des": 0.0,
                }
            c_tot_std = b_eff["dead_std"] + b_eff["live_std"]
            c_tot_des = b_eff["dead_des"] + b_eff["live_des"]
            fnd_buckets[f_id]["axes"].append(ax)
            fnd_buckets[f_id]["dead_std"] += b_eff["dead_std"]
            fnd_buckets[f_id]["live_std"] += b_eff["live_std"]
            fnd_buckets[f_id]["std"] += c_tot_std
            fnd_buckets[f_id]["des"] += c_tot_des

            tot_red_std += b_eff["red_std"]
            tot_red_des += b_eff["red_des"]

            sankey_fnd_target = (
                f_id if (ftype == "Móng băng" or len(axis_pos_type) <= 10) else f"Móng Trục {axis_to_x_label[ax]}"
            )
            _add_flow(flow_std, axis_pos_type[ax], sankey_fnd_target, c_tot_std)
            _add_flow(flow_des, axis_pos_type[ax], sankey_fnd_target, c_tot_des)
            if b_eff["red_std"] > 1e-9 or b_eff["red_des"] > 1e-9:
                _add_flow(flow_std, axis_pos_type[ax], "Giảm hoạt tải ψ_n (TCVN 2737)", b_eff["red_std"])
                _add_flow(flow_des, axis_pos_type[ax], "Giảm hoạt tải ψ_n (TCVN 2737)", b_eff["red_des"])

    tot_fnd_std_raw = sum(v["std"] for v in fnd_buckets.values())
    tot_fnd_des_raw = sum(v["des"] for v in fnd_buckets.values())

    foundation_items: List[FoundationTransferItem] = []
    for f_id, bkt in fnd_buckets.items():
        foundation_items.append(
            FoundationTransferItem(
                foundation_id=f_id,
                foundation_type=ftype,
                axes_included=", ".join(bkt["axes"]),
                N_dead_std_kN=round(bkt["dead_std"], 2),
                N_live_std_kN=round(bkt["live_std"], 2),
                N_std_total_kN=round(bkt["std"], 2),
                N_design_total_kN=round(bkt["des"], 2),
                share_pct=round(100.0 * bkt["des"] / max(tot_fnd_des_raw, 1e-6), 1),
            )
        )

    tot_src_std = sum(src_std.values())
    tot_src_des = sum(src_des.values())
    tot_beams_col_std = raw_beams_tot_std + src_std["BT bản thân cột"] + direct_slab_to_col_std + tot_neck_dk_std
    tot_beams_col_des = raw_beams_tot_des + src_des["BT bản thân cột"] + direct_slab_to_col_des + tot_neck_dk_des

    err_std = round(abs(tot_src_std - (tot_fnd_std_raw + tot_red_std)), 3)
    err_des = round(abs(tot_src_des - (tot_fnd_des_raw + tot_red_des)), 3)

    return BuildingLoadTransferReport(
        slab_items=slab_items,
        beam_items=beam_items,
        column_story_items=column_story_items,
        foundation_items=foundation_items,
        source_totals_std_kN={k: round(v, 2) for k, v in src_std.items()},
        source_totals_des_kN={k: round(v, 2) for k, v in src_des.items()},
        sankey_flows_std_kN={k: round(v, 2) for k, v in flow_std.items()},
        sankey_flows_des_kN={k: round(v, 2) for k, v in flow_des.items()},
        total_source_std_kN=round(tot_src_std, 2),
        total_source_des_kN=round(tot_src_des, 2),
        total_at_beams_plus_col_std_kN=round(tot_beams_col_std, 2),
        total_at_beams_plus_col_des_kN=round(tot_beams_col_des, 2),
        total_at_t1_cols_std_kN=round(tot_fnd_std_raw, 2),
        total_at_t1_cols_des_kN=round(tot_fnd_des_raw, 2),
        total_at_foundations_std_kN=round(tot_fnd_std_raw, 2),
        total_at_foundations_des_kN=round(tot_fnd_des_raw, 2),
        balance_err_std_kN=err_std,
        balance_err_des_kN=err_des,
        balance_ok=(err_std <= 0.1 and err_des <= 0.1),
        gamma_n=gamma_n,
        secondary_beam_support_reactions=dp_support_reactions,
        live_load_reduction_applied=use_live_red,
        live_load_reduction_std_kN=round(tot_red_std, 2),
        live_load_reduction_des_kN=round(tot_red_des, 2),
        special_load_items=special_load_items,
        foundation_neck_height_m=neck_h_m,
        neck_dead_std_by_axis=neck_dead_std_by_axis,
        neck_dead_des_by_axis=neck_dead_des_by_axis,
    )


def compute_all_column_base_loads(
    info: ProjectInfo,
    slab_thickness_mm: int = 120,
    beam_b_mm: int = 200,
    beam_h_mm: int = 400,
    col_b_mm: int = 200,
    col_h_mm: int = 300,
    edge_wall_mm: int = 200,
    inner_wall_mm: int = 100,
    finishing_layers: List[SlabLayer] | None = None,
    k_eccentricity: float = 1.25,
) -> List[ColumnBaseLoad]:
    """
    Hàm tương thích ngược lấy tải trọng chân cột toàn mặt bằng đồng bộ 100% từ
    bộ giải truyền tải 4 cấp `build_full_load_transfer_report`.
    """
    _ = (slab_thickness_mm, beam_b_mm, beam_h_mm, col_b_mm, col_h_mm, edge_wall_mm, inner_wall_mm)
    report = build_full_load_transfer_report(info, finishing_layers=finishing_layers)
    conc = get_concrete(info.materials.concrete_grade)

    grid = info.grid
    x_labels = grid.x_labels
    y_labels = grid.y_labels
    x_coords = grid.x_coords_m
    y_coords = grid.y_coords_m
    n_stories = max(len(info.stories), 1)

    t1_by_axis = {c.axis_id: c for c in report.column_story_items if c.story_index == 0}

    trib_sum_by_axis: Dict[str, float] = {}
    for c in report.column_story_items:
        trib_sum_by_axis[c.axis_id] = trib_sum_by_axis.get(c.axis_id, 0.0) + c.trib_area_story_m2

    wall_len_by_axis: Dict[str, float] = {}
    for b in report.beam_items:
        if b.g_wall_std_kN_m > 0.0:
            half_l = 0.5 * b.length_m
            if b.end_node_i:
                wall_len_by_axis[b.end_node_i] = wall_len_by_axis.get(b.end_node_i, 0.0) + half_l
            if b.end_node_j:
                wall_len_by_axis[b.end_node_j] = wall_len_by_axis.get(b.end_node_j, 0.0) + half_l

    results: List[ColumnBaseLoad] = []
    for ix, xl in enumerate(x_labels):
        for iy, yl in enumerate(y_labels):
            ax = make_column_axis_id(xl, yl)
            c_t1 = t1_by_axis.get(ax)
            n_dead_std = round(c_t1.cum_dead_std_kN, 1) if c_t1 else 0.0
            n_live_std = round(c_t1.cum_live_std_kN, 1) if c_t1 else 0.0
            n_std_tot = round(c_t1.cum_std_kN, 1) if c_t1 else 0.0
            n_des_tot = round(c_t1.cum_des_kN, 1) if c_t1 else 0.0
            pos_type = c_t1.position_type if c_t1 else "Cột"

            req_area_mm2 = (k_eccentricity * n_des_tot * 1000.0) / max(conc.Rb, 1.0)
            if req_area_mm2 <= 40000:
                sug_size = "200×200"
            elif req_area_mm2 <= 60000:
                sug_size = "200×300"
            elif req_area_mm2 <= 75000:
                sug_size = "250×300"
            elif req_area_mm2 <= 90000:
                sug_size = "250×350"
            elif req_area_mm2 <= 105000:
                sug_size = "300×350"
            else:
                sug_size = "300×400+"

            results.append(
                ColumnBaseLoad(
                    axis_id=ax,
                    position_type=pos_type,
                    x_m=round(x_coords[ix], 3),
                    y_m=round(y_coords[iy], 3),
                    tributary_area_m2=round(trib_sum_by_axis.get(ax, 0.0) / n_stories, 2),
                    wall_length_m=round(wall_len_by_axis.get(ax, 0.0) / n_stories, 2),
                    N_dead_std_kN=n_dead_std,
                    N_live_std_kN=n_live_std,
                    N_std_total_kN=n_std_tot,
                    N_design_total_kN=n_des_tot,
                    suggested_col_size=sug_size,
                )
            )

    return results