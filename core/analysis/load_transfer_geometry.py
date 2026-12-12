"""Hình học chia ô sàn, lỗ cầu thang, dầm phụ và các dataclass báo cáo truyền tải 4 cấp."""

from __future__ import annotations

from models.project_model import ProjectInfo, StoryConfig, make_column_axis_id
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Set, Tuple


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
    if stc in ("2_ve_chu_L", "3_ve_chu_U", "3_ve_chu_U_2cn_chia_bac", "3_ve_chu_U_1cn_chia_bac", "thang_tron", "thang_xoan_oc"):
        sp_mode, a_b, a_t, a_l, a_r = classify_and_split_panel(lx_m, ly_m, bot_ok, top_ok, left_ok, right_ok)
        tot = a_b + a_t + a_l + a_r
        if tot <= 1e-12:
            return "Không dầm biên", 0.0, 0.0, 0.0, 0.0
        scale = area / tot
        if stc == "2_ve_chu_L":
            tag = "Thang chữ L"
        elif stc == "thang_tron":
            tag = "Thang tròn"
        elif stc == "thang_xoan_oc":
            tag = "Thang xoắn ốc"
        else:
            tag = "Thang 3 vế U"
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



def prioritize_stair_dt_ct_targets(
    story: Any,
    sw_rect: Tuple[float, float, float, float],
    active_all_edges: set[str],
    targets: List[Tuple[str, float, str]],
    landing_dt_beam_id: str = "",
    foot_ct_beam_id: str = "",
) -> List[Tuple[str, float, str]]:
    """Ưu tiên truyền tải cầu thang trực tiếp vào Dầm chiếu tới (DT) và Dầm chân thang (CT) tiếp giáp ô thang (bảo toàn 100% diện tích)."""
    tot_a = sum(max(0.0, float(a)) for _, a, _ in targets)
    if tot_a <= 1e-12 or story is None:
        return targets
    sx0, sy0, sx1, sy1 = sw_rect
    tol = 0.35
    dt_hits: List[Tuple[str, str]] = []
    ct_hits: List[Tuple[str, str]] = []
    for bm in getattr(story, "beams", None) or []:
        if not getattr(bm, "active", True) or bm.beam_id not in active_all_edges:
            continue
        role = str(getattr(bm, "stair_beam_role", "") or "").strip().upper()
        if role not in ("DT", "CT") and bm.beam_id not in (landing_dt_beam_id, foot_ct_beam_id):
            continue
        bx0, bx1 = min(float(bm.x1_m), float(bm.x2_m)), max(float(bm.x1_m), float(bm.x2_m))
        by0, by1 = min(float(bm.y1_m), float(bm.y2_m)), max(float(bm.y1_m), float(bm.y2_m))
        touches = (bx1 >= sx0 - tol and bx0 <= sx1 + tol and by1 >= sy0 - tol and by0 <= sy1 + tol)
        if not touches:
            continue
        ax_d = "X" if abs(float(bm.y2_m) - float(bm.y1_m)) <= abs(float(bm.x2_m) - float(bm.x1_m)) else "Y"
        if role == "DT" or bm.beam_id == landing_dt_beam_id:
            dt_hits.append((str(bm.beam_id), ax_d))
        elif role == "CT" or bm.beam_id == foot_ct_beam_id:
            ct_hits.append((str(bm.beam_id), ax_d))
    if not dt_hits and not ct_hits:
        return targets
    chosen_dt = next((h for h in dt_hits if h[0] == landing_dt_beam_id), dt_hits[0] if dt_hits else None)
    chosen_ct = next((h for h in ct_hits if h[0] == foot_ct_beam_id), ct_hits[0] if ct_hits else None)
    if chosen_dt is not None and chosen_ct is not None and chosen_dt[0] != chosen_ct[0]:
        return [(chosen_dt[0], 0.5 * tot_a, chosen_dt[1]), (chosen_ct[0], 0.5 * tot_a, chosen_ct[1])]
    primary = chosen_dt or chosen_ct
    assert primary is not None
    pid, pax = primary
    cur_p = sum(float(a) for eid, a, _ in targets if eid == pid and a > 1e-12)
    if cur_p >= 0.45 * tot_a:
        return targets
    others = [(eid, float(a), ax) for eid, a, ax in targets if eid != pid and a > 1e-12]
    other_sum = sum(a for _, a, _ in others)
    if other_sum <= 1e-12:
        return [(pid, tot_a, pax)]
    scale_o = (0.5 * tot_a) / other_sum
    out: List[Tuple[str, float, str]] = [(pid, 0.5 * tot_a, pax)]
    out.extend((eid, a * scale_o, ax) for eid, a, ax in others)
    return out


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
