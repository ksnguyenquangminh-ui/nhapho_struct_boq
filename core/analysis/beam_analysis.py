"""Lập sơ đồ khung phẳng 2D đồng bộ 100% hình học, truyền tải 4 cấp (Tab 2) & tiết diện từng tầng (Tab 1)."""

from dataclasses import dataclass, field
from typing import Any, Dict, List, Set, Tuple

from config.load_standards import IMPORTANCE_FACTORS, WIND_GAMMA_F
from config.materials import get_concrete
from core.analysis.frame_solver import FrameMember, FrameNode, FrameSolution, solve_frame_2d
from core.analysis.load_transfer import (
    BuildingLoadTransferReport,
    build_bay_subpanels,
    build_full_load_transfer_report,
    _split_stairwell_region,
    classify_and_split_panel,
    ensure_layouts_preserving_walls,
)
from core.loads.dead_live_load import (
    SlabLayer,
    calc_slab_loads,
    calc_slab_partition_wall_equiv_load,
    calc_stairwell_plan_loads,
    calc_wall_line_load,
    resolve_finishing_layers_for_preset,
)
from core.loads.load_combinations import get_standard_combinations
from core.loads.wind_load import calc_wind_loads_by_story
from models.project_model import (
    ProjectInfo,
    WallSegment,
    get_wall_height_on_story_beam_m,
    make_beam_full_id,
    make_column_axis_id,
    make_column_full_id,
)


@dataclass
class FrameBuildConfig:
    direction: str = "X"
    axis_index: int = 1
    slab_thickness_mm: int = 120
    beam_b_mm: int = 200
    beam_h_mm: int = 400
    col_b_mm: int = 200
    col_h_mm: int = 300
    wall_thickness_mm: int = 100
    wall_opening_ratio: float = 0.15
    perp_beam_wall_mm: int = 200
    include_wind: bool = True
    use_wall_layout: bool = True
    use_story_sections: bool = True  # Tự động lấy tiết diện từng dầm, cột từng tầng & chiều dày từng ô sàn từ Tab 1
    tie_beam_b_mm: int = 200
    tie_beam_h_mm: int = 350
    include_foundation_neck: bool = True


@dataclass
class BeamEnvelope:
    member_id: str
    story_name: str
    span_m: float
    b_mm: int
    h_mm: int
    M_left_neg_kNm: float
    M_right_neg_kNm: float
    M_mid_pos_kNm: float
    V_max_kN: float
    governing_combo: str
    beam_type: str = "Dầm chính"
    axis_label: str = ""
    base_label: str = ""
    active: bool = True
    M_left_pos_kNm: float = 0.0
    M_right_pos_kNm: float = 0.0


@dataclass
class ColumnEnvelope:
    member_id: str
    axis_label: str
    story_name: str
    height_m: float
    b_mm: int
    h_mm: int
    N_max_kN: float
    M_corr_Nmax_kNm: float
    M_max_kNm: float
    N_corr_Mmax_kN: float
    V_max_kN: float
    governing_combo: str
    # Bổ sung nội lực tách riêng 2 phương X & Y (mặc định 0 để tương thích ngược hoàn toàn)
    Mx_max_kNm: float = 0.0
    My_max_kNm: float = 0.0
    N_corr_Mx_kN: float = 0.0
    N_corr_My_kN: float = 0.0
    Vx_max_kN: float = 0.0
    Vy_max_kN: float = 0.0
    N_lt_kN: float = 0.0
    N_min_kN: float = 0.0
    M_corr_Nmin_kNm: float = 0.0


@dataclass
class StoryDriftCheck:
    story_name: str
    elevation_m: float
    story_height_m: float
    ux_top_mm: float
    delta_ux_mm: float
    limit_mm: float
    drift_ratio_inv: float
    ok: bool


@dataclass
class SupportReactionEnvelope:
    node_id: int
    axis_label: str
    N_max_kN: float
    M_max_kNm: float
    H_max_kN: float
    governing_combo: str
    # Bổ sung phản lực 2 phương (ULS & SLS) cho thiết kế Móng đồng bộ TCVN 9362 & 10304
    N_std_kN: float = 0.0
    Mx_max_kNm: float = 0.0
    My_max_kNm: float = 0.0
    Hx_max_kN: float = 0.0
    Hy_max_kN: float = 0.0
    Mx_std_kNm: float = 0.0
    My_std_kNm: float = 0.0
    N_lt_std_kN: float = 0.0
    N_lt_des_kN: float = 0.0
    N_min_kN: float = 0.0


@dataclass
class FrameAnalysisBundle:
    config: FrameBuildConfig
    nodes: List[FrameNode]
    members: List[FrameMember]
    combo_solutions: Dict[str, FrameSolution]
    beam_envelopes: List[BeamEnvelope]
    column_envelopes: List[ColumnEnvelope]
    support_envelopes: List[SupportReactionEnvelope]
    max_wind_drift_mm: float = 0.0
    drift_limit_mm: float = 0.0
    beam_load_details: List[Dict[str, Any]] = field(default_factory=list)
    combo_applied_loads: Dict[str, Dict[str, Any]] = field(default_factory=dict)
    frame_title: str = ""
    sls_gravity_solution: FrameSolution | None = None
    basic_load_cases: Dict[str, Dict[str, Any]] = field(default_factory=dict)
    neck_column_envelopes: List[ColumnEnvelope] = field(default_factory=list)
    tie_beam_envelopes: List[BeamEnvelope] = field(default_factory=list)
    foundation_neck_height_m: float = 0.0
    story_drift_checks: List[StoryDriftCheck] = field(default_factory=list)

def _rect_overlap_area(
    ax0: float, ay0: float, ax1: float, ay1: float,
    bx0: float, by0: float, bx1: float, by1: float,
) -> float:
    return max(0.0, min(ax1, bx1) - max(ax0, bx0)) * max(0.0, min(ay1, by1) - max(ay0, by0))


def _split_slab_load_to_beam_and_col(
    q_kN_m2: float, span_beam_m: float, perp_span_m: float
) -> Tuple[float, float]:
    """
    Quy đổi tải nửa ô sàn (span_beam_m × perp_span_m/2) sang:
    - udl_beam (kN/m): tải phân bố đều tương đương mô-men trên dầm (tách rõ sàn 1 phương r>2 & 2 phương r<=2).
    - p_col_each (kN): phần tải còn lại truyền qua dầm vuông góc vào mỗi đầu cột.
    Bảo toàn tuyệt đối: udl_beam * span_beam_m + 2 * p_col_each == 0.5 * q_kN_m2 * span_beam_m * perp_span_m.
    """
    if perp_span_m <= 1e-6 or span_beam_m <= 1e-6 or abs(q_kN_m2) <= 1e-9:
        return 0.0, 0.0

    half_total_load_kN = q_kN_m2 * span_beam_m * (perp_span_m / 2.0)
    l1, l2 = min(span_beam_m, perp_span_m), max(span_beam_m, perp_span_m)
    ratio = l2 / max(l1, 1e-6)

    if ratio > 2.0:
        if span_beam_m >= perp_span_m:
            udl_beam = q_kN_m2 * (perp_span_m / 2.0)
        else:
            udl_beam = 0.0
    elif span_beam_m <= perp_span_m:
        udl_beam = q_kN_m2 * span_beam_m / 3.0
    else:
        beta = perp_span_m / (2.0 * span_beam_m)
        udl_beam = (q_kN_m2 * perp_span_m / 2.0) * (1.0 - (4.0 / 3.0) * (beta ** 2))

    beam_applied_kN = udl_beam * span_beam_m
    remaining_kN = max(0.0, half_total_load_kN - beam_applied_kN)
    return round(udl_beam, 4), round(remaining_kN / 2.0, 4)


def _rebalance_non_negative_nodal(raw_vals: List[float]) -> List[float]:
    """Đảm bảo mọi lực nút hướng xuống >= 0 trong khi vẫn bảo toàn chính xác tổng lực của cả tầng."""
    if not raw_vals:
        return []
    total = sum(raw_vals)
    if total <= 0.0:
        return [0.0 for _ in raw_vals]
    if all(v >= 0.0 for v in raw_vals):
        return list(raw_vals)

    deficit = sum(-v for v in raw_vals if v < 0.0)
    pos_sum = sum(v for v in raw_vals if v > 0.0)
    if pos_sum <= 1e-9:
        return [0.0 for _ in raw_vals]

    out: List[float] = []
    for v in raw_vals:
        if v <= 0.0:
            out.append(0.0)
        else:
            out.append(max(0.0, v - deficit * (v / pos_sum)))
    return out



def _merge_member_point_loads(
    pts_a: List[Tuple[float, float]],
    f_a: float,
    pts_b: List[Tuple[float, float]],
    f_b: float,
) -> List[Tuple[float, float]]:
    """Gộp các lực tập trung cùng tọa độ a_m (sai số <= 1mm) trên 1 thanh dầm."""
    merged: List[List[float]] = []
    for pts, fac in ((pts_a, f_a), (pts_b, f_b)):
        if abs(fac) <= 1e-9 or not pts:
            continue
        for a_m, p_kN in pts:
            val = float(fac) * float(p_kN)
            if abs(val) <= 1e-9:
                continue
            found = False
            for item in merged:
                if abs(item[0] - float(a_m)) <= 1e-3:
                    item[1] += val
                    found = True
                    break
            if not found:
                merged.append([float(a_m), val])
    return [(round(a, 4), round(p, 4)) for a, p in sorted(merged, key=lambda t: t[0]) if abs(p) > 1e-6]


def analyze_townhouse_frame(
    info: ProjectInfo,
    cfg: FrameBuildConfig,
    finishing_layers: List[SlabLayer] | None = None,
    lt_report: BuildingLoadTransferReport | None = None,
) -> FrameAnalysisBundle:
    """
    Dựng và giải khung phẳng 2D theo phương X/Y đồng bộ 100% từ Tab 1 & Tab 2:
    - Tải riêng từng ô sàn (Preset hoàn thiện, hoạt tải, tường ngăn trên sàn, tải đặc biệt)
    - Ô cầu thang (toàn ô hoặc một phần ô) truyền theo đúng phương vế thang X/Y
    - Dầm phụ DP (kể cả tường trên DP), ban công + tải lan can & mô-men công-xôn
    - Không dựng phần tử dầm đã tắt (active=False) vào ma trận độ cứng FEM
    - Tự động đảo trục tiết diện cột b <-> h khi giải khung dọc phương Y
    - Đồng bộ Gf, chiều cao tường chắn mái parapet_height_m & chiều cao tường tùy chỉnh.
    """
    ensure_layouts_preserving_walls(info)
    conc = get_concrete(info.materials.concrete_grade)
    gamma_n = float(IMPORTANCE_FACTORS.get(info.importance_class, 1.0))
    custom_presets = info.finishing_presets or {}
    parapet_h = max(0.0, float(info.parapet_height_m))
    balcony_rail_std = 0.0  # Đã bỏ tải lan can theo cấu hình đồng bộ dự án

    use_lt_sync = bool(cfg.use_story_sections and cfg.use_wall_layout)
    if use_lt_sync and lt_report is None:
        lt_report = build_full_load_transfer_report(info, finishing_layers=finishing_layers)

    lt_col_map = (
        {(c.story_index, c.axis_id): c for c in lt_report.column_story_items}
        if (use_lt_sync and lt_report is not None)
        else {}
    )
    t1_psi_by_axis = (
        {c.axis_id: float(c.psi_n) for c in lt_report.column_story_items if c.story_index == 0}
        if (use_lt_sync and lt_report is not None)
        else {}
    )
    dp_react_by_beam: Dict[Tuple[int, str], Dict[str, float]] = {}
    if use_lt_sync and lt_report is not None:
        for r_dp in lt_report.secondary_beam_support_reactions:
            sup_eid = r_dp.get("support_grid_beam_id")
            if not sup_eid:
                continue
            key = (int(r_dp["story_index"]), str(sup_eid))
            if key not in dp_react_by_beam:
                dp_react_by_beam[key] = {"dead_des": 0.0, "live_des": 0.0, "dead_std": 0.0, "live_std": 0.0}
            dp_react_by_beam[key]["dead_des"] += float(r_dp.get("R_dead_des_kN", 0.0))
            dp_react_by_beam[key]["live_des"] += float(r_dp.get("R_live_des_kN", 0.0))
            dp_react_by_beam[key]["dead_std"] += float(r_dp.get("R_dead_std_kN", 0.0))
            dp_react_by_beam[key]["live_std"] += float(r_dp.get("R_live_std_kN", 0.0))
    dp_pts_by_beam: Dict[Tuple[int, str], List[Dict[str, float]]] = {}
    if use_lt_sync and lt_report is not None:
        for r_dp in lt_report.secondary_beam_support_reactions:
            sup_eid = r_dp.get("support_grid_beam_id")
            if not sup_eid:
                continue
            key = (int(r_dp["story_index"]), str(sup_eid))
            dp_pts_by_beam.setdefault(key, []).append(
                {
                    "a_m": float(r_dp.get("dist_from_start_m", 0.0)),
                    "dead_des": float(r_dp.get("R_dead_des_kN", 0.0)),
                    "live_des": float(r_dp.get("R_live_des_kN", 0.0)),
                    "dead_std": float(r_dp.get("R_dead_std_kN", 0.0)),
                    "live_std": float(r_dp.get("R_live_std_kN", 0.0)),
                }
            )

    if not (use_lt_sync and lt_report is not None):
        for pc in getattr(info, "planted_columns", None) or []:
            if not bool(getattr(pc, "enabled", True)):
                continue
            p_geom = info.get_planted_column_geometry(pc)
            if p_geom is None:
                continue
            p_ld = info.calc_planted_column_base_loads(pc)
            if p_ld["total_std_kN"] <= 1e-6:
                continue
            dp_pts_by_beam.setdefault((int(p_geom["transfer_s_idx"]), str(p_geom["grid_beam_id"])), []).append(
                {
                    "a_m": float(p_geom["a_m"]),
                    "dead_des": float(p_ld["g_des_kN"]),
                    "live_des": float(p_ld["q_des_kN"]),
                    "dead_std": float(p_ld["g_std_kN"]),
                    "live_std": float(p_ld["q_std_kN"]),
                }
            )

    special_by_story_bay: Dict[Tuple[int, str], Dict[str, float]] = {}
    for sp_ld in info.get_effective_special_loads():
        k_sp = (int(sp_ld.story_index), str(sp_ld.bay_key))
        bkt = special_by_story_bay.setdefault(k_sp, {"gk": 0.0, "gd": 0.0, "qk": 0.0, "qd": 0.0})
        g_k = max(0.0, float(sp_ld.gk_kN))
        q_k = max(0.0, float(sp_ld.qk_kN))
        bkt["gk"] += g_k
        bkt["gd"] += g_k * float(sp_ld.gamma_f_g)
        bkt["qk"] += q_k
        bkt["qd"] += q_k * float(sp_ld.gamma_f_q)

    dir_u = cfg.direction.upper()
    perp_dir = "Y" if dir_u == "X" else "X"
    if dir_u == "X":
        spans = info.grid.x_spans_m
        axis_labels = info.grid.x_labels
        perp_spans = info.grid.y_spans_m
        perp_labels = info.grid.y_labels
        wind_dir = "X"
    else:
        spans = info.grid.y_spans_m
        axis_labels = info.grid.y_labels
        perp_spans = info.grid.x_spans_m
        perp_labels = info.grid.x_labels
        wind_dir = "Y"

    n_perp_axes = len(perp_spans) + 1
    ax_idx = max(0, min(cfg.axis_index, n_perp_axes - 1))
    frame_axis_label = perp_labels[ax_idx]
    frame_title = f"Khung {'ngang X' if dir_u == 'X' else 'dọc Y'} — Trục {frame_axis_label}"

    left_perp = perp_spans[ax_idx - 1] if ax_idx > 0 else 0.0
    right_perp = perp_spans[ax_idx] if ax_idx < len(perp_spans) else 0.0
    trib_width_m = (left_perp + right_perp) / 2.0
    total_perp_width = sum(perp_spans)
    wind_share_ratio = trib_width_m / total_perp_width if total_perp_width > 0 else 1.0

    x_coords = [0.0]
    for s in spans:
        x_coords.append(round(x_coords[-1] + s, 3))

    y_coords = [0.0]
    for st_cfg in info.stories:
        y_coords.append(round(y_coords[-1] + st_cfg.height_m, 3))

    def _col_xy_labels(c_idx: int) -> Tuple[str, str]:
        return (axis_labels[c_idx], frame_axis_label) if dir_u == "X" else (frame_axis_label, axis_labels[c_idx])

    neck_h_m = (
        max(0.0, round(float(getattr(info.soil, "foundation_neck_height_m", 0.0) or 0.0), 3))
        if getattr(cfg, "include_foundation_neck", True)
        else 0.0
    )
    has_neck = neck_h_m > 1e-4
    base_level = -1 if has_neck else 0

    nodes: List[FrameNode] = []
    node_grid: Dict[Tuple[int, int], int] = {}
    node_story_col: Dict[int, Tuple[int, int]] = {}
    nid = 0

    if has_neck:
        for c_idx, x_val in enumerate(x_coords):
            xl, yl = _col_xy_labels(c_idx)
            nodes.append(
                FrameNode(
                    id=nid,
                    x_m=x_val,
                    y_m=round(-neck_h_m, 3),
                    label=f"{make_column_axis_id(xl, yl)}-M",
                    restraints=(True, True, True),
                )
            )
            node_grid[(-1, c_idx)] = nid
            nid += 1

    for s_idx, y_val in enumerate(y_coords):
        for c_idx, x_val in enumerate(x_coords):
            is_base = (s_idx == 0) and (not has_neck)
            xl, yl = _col_xy_labels(c_idx)
            nodes.append(
                FrameNode(
                    id=nid,
                    x_m=x_val,
                    y_m=y_val,
                    label=f"{make_column_axis_id(xl, yl)}-T{s_idx}",
                    restraints=(True, True, True) if is_base else (False, False, False),
                )
            )
            node_grid[(s_idx, c_idx)] = nid
            if s_idx > 0:
                node_story_col[nid] = (s_idx - 1, c_idx)
            nid += 1

    members: List[FrameMember] = []
    beam_meta: Dict[str, Dict[str, Any]] = {}
    beam_loc_map: Dict[str, Tuple[int, int]] = {}
    col_meta: Dict[str, str] = {}
    col_canon_sec: Dict[str, Tuple[int, int]] = {}

    udl_TT: Dict[str, float] = {}
    udl_HT: Dict[str, float] = {}
    udl_TT_std: Dict[str, float] = {}
    udl_HT_std: Dict[str, float] = {}
    udl_HT_odd: Dict[str, float] = {}
    udl_HT_even: Dict[str, float] = {}
    pt_TT: Dict[str, List[Tuple[float, float]]] = {}
    pt_HT: Dict[str, List[Tuple[float, float]]] = {}
    pt_TT_std: Dict[str, List[Tuple[float, float]]] = {}
    pt_HT_std: Dict[str, List[Tuple[float, float]]] = {}
    pt_HT_odd: Dict[str, List[Tuple[float, float]]] = {}
    pt_HT_even: Dict[str, List[Tuple[float, float]]] = {}

    beam_load_details: List[Dict[str, Any]] = []
    nodal_TT: Dict[int, Tuple[float, float, float]] = {n.id: (0.0, 0.0, 0.0) for n in nodes}
    nodal_HT: Dict[int, Tuple[float, float, float]] = {n.id: (0.0, 0.0, 0.0) for n in nodes}
    nodal_TT_std: Dict[int, Tuple[float, float, float]] = {n.id: (0.0, 0.0, 0.0) for n in nodes}
    nodal_HT_std: Dict[int, Tuple[float, float, float]] = {n.id: (0.0, 0.0, 0.0) for n in nodes}
    nodal_WIND_L: Dict[int, Tuple[float, float, float]] = {n.id: (0.0, 0.0, 0.0) for n in nodes}
    nodal_WIND_R: Dict[int, Tuple[float, float, float]] = {n.id: (0.0, 0.0, 0.0) for n in nodes}
    cantilever_loads: List[Dict[str, Any]] = []

    default_beam_sw_std = (cfg.beam_b_mm / 1000.0) * (cfg.beam_h_mm / 1000.0) * 25.0
    default_beam_sw_des = default_beam_sw_std * 1.1

    # -------------------------------------------------------------------------
    # 0. ĐỐT CỘT CỔ MÓNG (Móng -> Tầng 1) & HỆ ĐÀ KIỀNG / GIẰNG MÓNG TẠI CỐT ±0.00
    #    (Đồng bộ trực tiếp substructure_v2, tường T1 & sàn T1 cho CẢ H_cổ > 0 lẫn H_cổ = 0)
    # -------------------------------------------------------------------------
    _sub_nodal_for_env = None
    if info.stories:
        from models.project_model import get_effective_tie_beam_dims
        from ui.components.p2_ground_loads import (
            _default_t1_wall_height_m,
            _nearest_grid_axis_id,
            compute_substructure_nodal_loads,
            get_ground_slab_bay_load_cfg,
            get_or_sync_ground_wall_configs,
            resolve_substructure_for_project,
        )
        from ui.components.p1_ground_slab import get_or_sync_ground_slab

        st0_cfg = info.stories[0]
        soil_lay_fem = getattr(info.soil, "foundation_layout", None) or {}
        has_v2_sub = isinstance(soil_lay_fem.get("substructure_v2"), dict)

        dk_enabled = bool(getattr(info.soil, "tie_beam_enabled", True))
        soil_dk_b, soil_dk_h = get_effective_tie_beam_dims(info)
        dk_b_mm = soil_dk_b if (int(getattr(cfg, "tie_beam_b_mm", 200) or 200) == 200 and soil_dk_b != 200) else int(getattr(cfg, "tie_beam_b_mm", soil_dk_b) or soil_dk_b)
        dk_h_mm = soil_dk_h if (int(getattr(cfg, "tie_beam_h_mm", 350) or 350) == 350 and soil_dk_h != 350) else int(getattr(cfg, "tie_beam_h_mm", soil_dk_h) or soil_dk_h)
        dk_wall_std = max(0.0, float(getattr(info.soil, "tie_beam_wall_load_kN_m", 0.0) or 0.0)) if dk_enabled else 0.0
        dk_sw_std = ((dk_b_mm / 1000.0) * (dk_h_mm / 1000.0) * 25.0 + dk_wall_std) if dk_enabled else 0.0
        dk_sw_des = dk_sw_std * 1.1

        # 0a. Dựng đốt cột Cổ móng tại tất cả trục khung (chỉ khi H_cổ > 0)
        if has_neck:
            for c_idx in range(len(x_coords)):
                n_m = node_grid[(-1, c_idx)]
                n_g = node_grid[(0, c_idx)]
                xl, yl = _col_xy_labels(c_idx)
                col_axis_lbl = make_column_axis_id(xl, yl)
                cm_id = f"CM-{col_axis_lbl}"
                col_meta[cm_id] = col_axis_lbl

                if cfg.use_story_sections and st0_cfg.column_sections and col_axis_lbl in st0_cfg.column_sections:
                    cb_c, ch_c = info.get_column_section_mm(st0_cfg, col_axis_lbl)
                else:
                    cb_c, ch_c = int(cfg.col_b_mm), int(cfg.col_h_mm)
                col_canon_sec[cm_id] = (cb_c, ch_c)

                fem_cm_b = cb_c if dir_u == "X" else ch_c
                fem_cm_h = ch_c if dir_u == "X" else cb_c
                members.append(
                    FrameMember(
                        id=cm_id,
                        node_i=n_m,
                        node_j=n_g,
                        member_type="column",
                        story_name="Cổ móng",
                        b_mm=fem_cm_b,
                        h_mm=fem_cm_h,
                        E_MPa=conc.Eb,
                    )
                )
                udl_TT[cm_id] = 0.0
                udl_HT[cm_id] = 0.0
                udl_TT_std[cm_id] = 0.0
                udl_HT_std[cm_id] = 0.0
                udl_HT_odd[cm_id] = 0.0
                udl_HT_even[cm_id] = 0.0

        # 0b. Dựng hệ Đà kiềng (và Giằng móng đồng cốt khi H_cổ = 0) + tải Phần ngầm / T1
        if has_v2_sub:
            _res_sub = resolve_substructure_for_project(info)
            _sub_nodal = compute_substructure_nodal_loads(info, finishing_layers=finishing_layers, gamma_n=1.0)
            _sub_nodal_for_env = _sub_nodal
            _gw_cfgs = get_or_sync_ground_wall_configs(info) if cfg.use_wall_layout else {}

            # Gom tất cả dầm ở cốt ±0.00: gồm Đà kiềng + (Giằng móng nếu H_cổ = 0, đã tự khử trùng)
            _datum_by_edge: Dict[Tuple[str, str], Tuple[str, Any]] = {}
            for _pb in _res_sub.active_plinth_beams:
                _ax1 = _nearest_grid_axis_id(info, _pb.x1_m, _pb.y1_m)
                _ax2 = _nearest_grid_axis_id(info, _pb.x2_m, _pb.y2_m)
                _datum_by_edge[tuple(sorted((_ax1, _ax2)))] = ("DK", _pb)
            if _res_sub.same_elevation:
                for _tb in _res_sub.active_tie_beams:
                    _ax1 = _nearest_grid_axis_id(info, _tb.x1_m, _tb.y1_m)
                    _ax2 = _nearest_grid_axis_id(info, _tb.x2_m, _tb.y2_m)
                    _datum_by_edge[tuple(sorted((_ax1, _ax2)))] = ("GM", _tb)

            # Tải Sàn Tầng 1 chịu lực (nếu bật) phân bổ 50/50 theo 2 cặp cạnh X-Y
            _gslab_edge_loads: Dict[Tuple[str, str], List[float]] = {}
            if _sub_nodal["slab1_structural"]:
                from core.loads.dead_live_load import (
                    calc_slab_loads as _calc_slab_loads_g,
                    get_default_finishing_layers as _get_default_fl_g,
                    resolve_finishing_layers_for_preset as _resolve_fl_g,
                )
                _ly_g = finishing_layers if finishing_layers is not None else _get_default_fl_g()
                _gcfg = get_or_sync_ground_slab(info)
                _bm_g = _gcfg.get("bay_modes") or {}
                _bh_g = _gcfg.get("bay_thickness_mm") or {}
                for _ix, _lx in enumerate(info.grid.x_spans_m):
                    for _iy, _ly in enumerate(info.grid.y_spans_m):
                        _bk = f"{_ix}-{_iy}"
                        if str(_bm_g.get(_bk, "Sàn chính")) == "Trống":
                            continue
                        _hs_mm = int(_bh_g.get(_bk, _gcfg.get("default_h_mm", 100)) or 100)
                        _bl_c = get_ground_slab_bay_load_cfg(info, _bk)
                        _p_ly = _resolve_fl_g(_bl_c["finishing_preset"], info.finishing_presets, _ly_g)
                        _eff_u = _bl_c["usage_code"] if _bl_c["usage_code"] else st0_cfg.usage
                        _qk_ov = _bl_c["qk_override_kN_m2"] if _bl_c["qk_override_kN_m2"] >= 0 else None
                        _sl1 = _calc_slab_loads_g(_hs_mm, _eff_u, _p_ly, _bl_c["partition_equiv_kN_m2"], _bl_c["extra_dead_kN_m2"], _qk_ov)
                        _area = float(_lx) * float(_ly)
                        _c00 = make_column_axis_id(info.grid.x_labels[_ix], info.grid.y_labels[_iy])
                        _c10 = make_column_axis_id(info.grid.x_labels[_ix + 1], info.grid.y_labels[_iy])
                        _c01 = make_column_axis_id(info.grid.x_labels[_ix], info.grid.y_labels[_iy + 1])
                        _c11 = make_column_axis_id(info.grid.x_labels[_ix + 1], info.grid.y_labels[_iy + 1])
                        for _ea, _eb, _elen in (
                            (_c00, _c10, float(_lx)),
                            (_c01, _c11, float(_lx)),
                            (_c00, _c01, float(_ly)),
                            (_c10, _c11, float(_ly)),
                        ):
                            _ek = tuple(sorted((_ea, _eb)))
                            _acc = _gslab_edge_loads.setdefault(_ek, [0.0, 0.0, 0.0, 0.0])
                            if _elen > 1e-6:
                                _acc[0] += 0.25 * float(_sl1["total_gk"]) * _area / _elen
                                _acc[1] += 0.25 * float(_sl1["total_gd"]) * _area / _elen
                                _acc[2] += 0.25 * float(_sl1["qk"]) * _area / _elen
                                _acc[3] += 0.25 * float(_sl1["qd"]) * _area / _elen

            _inplane_dead_std: Dict[str, float] = {}
            _inplane_dead_des: Dict[str, float] = {}
            _inplane_live_std: Dict[str, float] = {}
            _inplane_live_des: Dict[str, float] = {}

            for b_idx in range(len(spans)):
                _xl_l, _yl_l = _col_xy_labels(b_idx)
                _xl_r, _yl_r = _col_xy_labels(b_idx + 1)
                _ax_l = make_column_axis_id(_xl_l, _yl_l)
                _ax_r = make_column_axis_id(_xl_r, _yl_r)
                _edge_k = tuple(sorted((_ax_l, _ax_r)))
                _hit = _datum_by_edge.get(_edge_k)
                if _hit is None:
                    continue
                _kind_tag, _seg_obj = _hit

                n_l = node_grid[(0, b_idx)]
                n_r = node_grid[(0, b_idx + 1)]
                dk_base = f"{_kind_tag}-{frame_axis_label}({axis_labels[b_idx]}-{axis_labels[b_idx + 1]})"
                dk_id = dk_base
                _seg_b = int(_seg_obj.b_mm)
                _seg_h = int(_seg_obj.h_mm)
                _seg_len = float(spans[b_idx])

                _seg_sw_std = (_seg_b / 1000.0) * (_seg_h / 1000.0) * 25.0
                _seg_sw_des = _seg_sw_std * 1.1

                _w_std_m, _w_des_m = 0.0, 0.0
                if cfg.use_wall_layout and _sub_nodal["has_v2_walls"]:
                    _seg_raw_id = getattr(_seg_obj, "segment_id", None) or getattr(_seg_obj, "pair_id", "")
                    _wc = _gw_cfgs.get(f"{_kind_tag}:{_seg_raw_id}", {})
                    _th_w = int(_wc.get("thickness_mm", 0) or 0)
                    if _th_w > 0:
                        _seg_meta = {
                            "axis_dir": str(_seg_obj.axis_dir).upper(),
                            "axis_line": str(_seg_obj.axis_line),
                        }
                        _ch_w = float(_wc.get("custom_height_m", 0.0) or 0.0)
                        _eff_hw = _ch_w if _ch_w > 0.05 else _default_t1_wall_height_m(info, _seg_meta)
                        _wl1 = calc_wall_line_load(
                            _eff_hw,
                            _th_w,
                            brick_type=str(_wc.get("brick_type", "tuong_gach_ong_xay_vua")),
                            opening_ratio=float(_wc.get("opening_ratio", 0.0) or 0.0),
                        )
                        _w_std_m = float(_wl1["gk_kN_m"])
                        _w_des_m = float(_wl1["gd_kN_m"])
                elif dk_wall_std > 1e-6:
                    _w_std_m = dk_wall_std
                    _w_des_m = dk_wall_std * 1.1

                _s1_g_std, _s1_g_des, _s1_q_std, _s1_q_des = _gslab_edge_loads.get(_edge_k, [0.0, 0.0, 0.0, 0.0])
                _q_tt_std = _seg_sw_std + _w_std_m + _s1_g_std
                _q_tt_des = _seg_sw_des + _w_des_m + _s1_g_des

                members.append(
                    FrameMember(
                        id=dk_id,
                        node_i=n_l,
                        node_j=n_r,
                        member_type="beam",
                        story_name="Cổ móng",
                        b_mm=_seg_b,
                        h_mm=_seg_h,
                        E_MPa=conc.Eb,
                    )
                )
                beam_meta[dk_id] = {
                    "beam_type": "Giằng móng" if _kind_tag == "GM" else "Đà kiềng",
                    "axis_label": f"Trục {frame_axis_label}",
                    "base_label": dk_base,
                    "active": True,
                }
                udl_TT[dk_id] = _q_tt_des
                udl_HT[dk_id] = _s1_q_des
                udl_TT_std[dk_id] = _q_tt_std
                udl_HT_std[dk_id] = _s1_q_std
                udl_HT_odd[dk_id] = _s1_q_des if (b_idx % 2 == 0) else 0.0
                udl_HT_even[dk_id] = _s1_q_des if (b_idx % 2 == 1) else 0.0

                for _ax_end in (_ax_l, _ax_r):
                    _inplane_dead_std[_ax_end] = _inplane_dead_std.get(_ax_end, 0.0) + 0.5 * _q_tt_std * _seg_len
                    _inplane_dead_des[_ax_end] = _inplane_dead_des.get(_ax_end, 0.0) + 0.5 * _q_tt_des * _seg_len
                    _inplane_live_std[_ax_end] = _inplane_live_std.get(_ax_end, 0.0) + 0.5 * _s1_q_std * _seg_len
                    _inplane_live_des[_ax_end] = _inplane_live_des.get(_ax_end, 0.0) + 0.5 * _s1_q_des * _seg_len

            # Bù chính xác phần Cổ móng + Giằng móng + ĐK/Tường T1/Sàn T1 phương vuông góc vào nút n_g
            for c_idx in range(len(x_coords)):
                n_g = node_grid[(0, c_idx)]
                xl, yl = _col_xy_labels(c_idx)
                col_axis_lbl = make_column_axis_id(xl, yl)

                _tot_d_std = (
                    float(_sub_nodal["neck_sw_std"].get(col_axis_lbl, 0.0))
                    + (float(_sub_nodal["t1_wall_std"].get(col_axis_lbl, 0.0)) if cfg.use_wall_layout else 0.0)
                    + float(_sub_nodal["slab1_dead_std"].get(col_axis_lbl, 0.0))
                )
                _tot_d_des = (
                    float(_sub_nodal["neck_sw_des"].get(col_axis_lbl, 0.0))
                    + (float(_sub_nodal["t1_wall_des"].get(col_axis_lbl, 0.0)) if cfg.use_wall_layout else 0.0)
                    + float(_sub_nodal["slab1_dead_des"].get(col_axis_lbl, 0.0))
                )
                _tot_l_std = float(_sub_nodal["slab1_live_std"].get(col_axis_lbl, 0.0))
                _tot_l_des = float(_sub_nodal["slab1_live_des"].get(col_axis_lbl, 0.0))

                _rem_d_std = max(0.0, _tot_d_std - _inplane_dead_std.get(col_axis_lbl, 0.0))
                _rem_d_des = max(0.0, _tot_d_des - _inplane_dead_des.get(col_axis_lbl, 0.0))
                _rem_l_std = max(0.0, _tot_l_std - _inplane_live_std.get(col_axis_lbl, 0.0))
                _rem_l_des = max(0.0, _tot_l_des - _inplane_live_des.get(col_axis_lbl, 0.0))

                fx, fy, mz = nodal_TT[n_g]
                nodal_TT[n_g] = (fx, fy - _rem_d_des, mz)
                fxs, fys, mzs = nodal_TT_std[n_g]
                nodal_TT_std[n_g] = (fxs, fys - _rem_d_std, mzs)
                if _rem_l_des > 1e-9 or _rem_l_std > 1e-9:
                    fhx, fhy, mhz = nodal_HT[n_g]
                    nodal_HT[n_g] = (fhx, fhy - _rem_l_des, mhz)
                    fhxs, fhys, mhzs = nodal_HT_std[n_g]
                    nodal_HT_std[n_g] = (fhxs, fhys - _rem_l_std, mhzs)
        elif has_neck:
            # Nhánh tương thích ngược khi dự án cũ chưa khởi tạo substructure_v2
            for c_idx in range(len(x_coords)):
                n_g = node_grid[(0, c_idx)]
                xl, yl = _col_xy_labels(c_idx)
                col_axis_lbl = make_column_axis_id(xl, yl)
                cb_c, ch_c = col_canon_sec[f"CM-{col_axis_lbl}"]
                cm_self_std = (cb_c / 1000.0) * (ch_c / 1000.0) * 25.0 * neck_h_m
                perp_dk_std = dk_sw_std * trib_width_m
                node_nk_std = cm_self_std + perp_dk_std
                node_nk_des = node_nk_std * 1.1

                fx, fy, mz = nodal_TT[n_g]
                nodal_TT[n_g] = (fx, fy - node_nk_des, mz)
                fxs, fys, mzs = nodal_TT_std[n_g]
                nodal_TT_std[n_g] = (fxs, fys - node_nk_std, mzs)

            for b_idx in (range(len(spans)) if dk_enabled else []):
                n_l = node_grid[(0, b_idx)]
                n_r = node_grid[(0, b_idx + 1)]
                dk_base = f"DK-{frame_axis_label}({axis_labels[b_idx]}-{axis_labels[b_idx + 1]})"
                dk_id = dk_base
                members.append(
                    FrameMember(
                        id=dk_id,
                        node_i=n_l,
                        node_j=n_r,
                        member_type="beam",
                        story_name="Cổ móng",
                        b_mm=dk_b_mm,
                        h_mm=dk_h_mm,
                        E_MPa=conc.Eb,
                    )
                )
                beam_meta[dk_id] = {
                    "beam_type": "Đà kiềng",
                    "axis_label": f"Trục {frame_axis_label}",
                    "base_label": dk_base,
                    "active": True,
                }
                udl_TT[dk_id] = dk_sw_des
                udl_HT[dk_id] = 0.0
                udl_TT_std[dk_id] = dk_sw_std
                udl_HT_std[dk_id] = 0.0
                udl_HT_odd[dk_id] = 0.0
                udl_HT_even[dk_id] = 0.0
    for s_idx, story in enumerate(info.stories):
        top_level = s_idx + 1
        st_walls = info.get_story_walls(story) if cfg.use_wall_layout else []
        wall_by_eid: Dict[str, WallSegment] = {}
        for w in st_walls:
            w_dir = str(w.direction).upper()
            if w_dir == "DP" or (w.beam_id and not w.beam_id.startswith(("BX-", "BY-"))):
                continue
            g_key = w.beam_id if w.beam_id else f"B{w_dir}-{w.axis_label}-{w.span_index}"
            wall_by_eid[g_key] = w

        active_all_edges: Set[str] = {b.beam_id for b in story.beams if b.active}

        h_wall_full = max(0.0, story.height_m - cfg.beam_h_mm / 1000.0)
        h_wall_roof = parapet_h if story.is_roof else h_wall_full
        fallback_wall_beam = calc_wall_line_load(
            h_wall_roof, cfg.wall_thickness_mm, opening_ratio=cfg.wall_opening_ratio
        )
        fallback_wall_perp = calc_wall_line_load(
            h_wall_roof, cfg.perp_beam_wall_mm, opening_ratio=0.1
        )

        n_frame_cols = len(x_coords)
        frame_beam_half_dead_des = [0.0] * n_frame_cols
        frame_beam_half_live_des = [0.0] * n_frame_cols
        frame_beam_half_dead_std = [0.0] * n_frame_cols
        frame_beam_half_live_std = [0.0] * n_frame_cols

        # ---------------------------------------------------------------------
        # 1. CỘT TẦNG — ĐỒNG BỘ TIẾT DIỆN GIẬT CẤP & ĐẢO TRỤC b <-> h KHI GIẢI KHUNG Y
        # ---------------------------------------------------------------------
        for c_idx in range(n_frame_cols):
            n_bot = node_grid[(s_idx, c_idx)]
            n_top = node_grid[(top_level, c_idx)]
            xl, yl = _col_xy_labels(c_idx)
            col_axis_lbl = make_column_axis_id(xl, yl)
            col_id = make_column_full_id(xl, yl, s_idx)
            col_meta[col_id] = col_axis_lbl

            if cfg.use_story_sections and story.column_sections and col_axis_lbl in story.column_sections:
                col_b_canon, col_h_canon = info.get_column_section_mm(story, col_axis_lbl)
            else:
                col_b_canon, col_h_canon = int(cfg.col_b_mm), int(cfg.col_h_mm)

            col_canon_sec[col_id] = (col_b_canon, col_h_canon)

            fem_col_b = col_b_canon if dir_u == "X" else col_h_canon
            fem_col_h = col_h_canon if dir_u == "X" else col_b_canon

            members.append(
                FrameMember(
                    id=col_id,
                    node_i=n_bot,
                    node_j=n_top,
                    member_type="column",
                    story_name=story.name,
                    b_mm=fem_col_b,
                    h_mm=fem_col_h,
                    E_MPa=conc.Eb,
                )
            )
            udl_TT[col_id] = 0.0
            udl_HT[col_id] = 0.0
            udl_TT_std[col_id] = 0.0
            udl_HT_std[col_id] = 0.0

            if not use_lt_sync:
                col_sw_std = (col_b_canon / 1000.0) * (col_h_canon / 1000.0) * 25.0
                col_self_std = col_sw_std * story.height_m
                col_self_des = col_self_std * 1.1

                perp_beam_std, perp_beam_des = 0.0, 0.0
                for p_span_idx, p_span_len in [(ax_idx - 1, left_perp), (ax_idx, right_perp)]:
                    if p_span_len <= 0:
                        continue
                    p_bm = info.find_grid_beam(story, perp_dir, axis_labels[c_idx], p_span_idx) if cfg.use_story_sections else None
                    if p_bm is not None:
                        if p_bm.active:
                            p_sw_s = (p_bm.b_mm / 1000.0) * (p_bm.h_mm / 1000.0) * 25.0
                            perp_beam_std += p_sw_s * (p_span_len / 2.0)
                            perp_beam_des += p_sw_s * 1.1 * (p_span_len / 2.0)
                    else:
                        perp_beam_std += default_beam_sw_std * (p_span_len / 2.0)
                        perp_beam_des += default_beam_sw_des * (p_span_len / 2.0)

                is_edge_col = c_idx == 0 or c_idx == n_frame_cols - 1
                perp_wall_std, perp_wall_des = 0.0, 0.0
                if wall_by_eid:
                    for p_span_idx, p_span_len in [(ax_idx - 1, left_perp), (ax_idx, right_perp)]:
                        if p_span_len <= 0:
                            continue
                        p_bm = info.find_grid_beam(story, perp_dir, axis_labels[c_idx], p_span_idx) if cfg.use_story_sections else None
                        if p_bm is not None and not p_bm.active:
                            continue
                        p_eid = f"B{perp_dir}-{axis_labels[c_idx]}-{p_span_idx}"
                        w_seg = wall_by_eid.get(p_eid)
                        if w_seg and w_seg.thickness_mm > 0:
                            if story.is_roof and not is_edge_col and not story.walls:
                                continue
                            p_h_mm = p_bm.h_mm if p_bm is not None else cfg.beam_h_mm
                            h_w = get_wall_height_on_story_beam_m(info, s_idx, p_h_mm, is_edge_col, w_seg.custom_height_m)
                            op_r = 0.0 if (story.is_roof and is_edge_col and w_seg.custom_height_m <= 0.0) else w_seg.opening_ratio
                            wl = calc_wall_line_load(
                                h_w,
                                w_seg.thickness_mm,
                                brick_type=w_seg.brick_type,
                                opening_ratio=op_r,
                            )
                            perp_wall_std += wl["gk_kN_m"] * (p_span_len / 2.0)
                            perp_wall_des += wl["gd_kN_m"] * (p_span_len / 2.0)
                else:
                    if is_edge_col:
                        perp_wall_std = fallback_wall_perp["gk_kN_m"] * trib_width_m
                        perp_wall_des = fallback_wall_perp["gd_kN_m"] * trib_width_m

                fx, fy, mz = nodal_TT[n_top]
                nodal_TT[n_top] = (fx, fy - (col_self_des + perp_beam_des + perp_wall_des), mz)
                fxs, fys, mzs = nodal_TT_std[n_top]
                nodal_TT_std[n_top] = (fxs, fys - (col_self_std + perp_beam_std + perp_wall_std), mzs)

        # ---------------------------------------------------------------------
        # 2. DẦM TẦNG — ĐỒNG BỘ TẢI Ô SÀN RIÊNG, CẦU THANG, TƯỜNG NGĂN, BAN CÔNG & DP
        # ---------------------------------------------------------------------
        is_frame_edge = ax_idx == 0 or ax_idx == n_perp_axes - 1

        def _calc_bay_load_on_grid_edge(
            bay_ix: int,
            bay_iy: int,
            edge_id: str,
            span_m: float,
            perp_m: float,
        ) -> Tuple[float, float, float, float, float, float, float, float]:
            mode = info.get_bay_mode(story, bay_ix, bay_iy)
            sw_rect = info.get_stairwell_rect_in_bay(s_idx, bay_ix, bay_iy)
            if (mode == "Trống" and sw_rect is None) or perp_m <= 1e-6:
                return 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0

            bay_key = f"{bay_ix}-{bay_iy}"
            bay_area = max(span_m * perp_m, 1e-6)
            sw_area = 0.0
            if sw_rect is not None:
                sw_area = max(0.0, (sw_rect[2] - sw_rect[0]) * (sw_rect[3] - sw_rect[1]))
            rem_slab_area = 0.0 if mode in ("Trống", "Cầu thang") else max(0.0, bay_area - sw_area)

            # Tải riêng phần ô sàn (nếu còn diện tích sàn)
            slab_gd = slab_qd = slab_gk = slab_qk = 0.0
            if rem_slab_area > 1e-6:
                hs_bay = info.get_bay_thickness_mm(story, bay_ix, bay_iy) if cfg.use_story_sections else cfg.slab_thickness_mm
                bay_cfg = info.get_bay_load_config(story, bay_key)
                panel_fin = resolve_finishing_layers_for_preset(bay_cfg.finishing_preset, custom_presets, finishing_layers)
                eff_usage = bay_cfg.usage_code if bay_cfg.usage_code else ("I1_SAN_THUONG" if mode == "Sân thượng" else story.usage)
                qk_ov = bay_cfg.qk_override_kN_m2 if bay_cfg.qk_override_kN_m2 >= 0.0 else None
                sl = calc_slab_loads(
                    hs_bay,
                    eff_usage,
                    panel_fin,
                    partition_load_kN_m2=bay_cfg.partition_equiv_kN_m2,
                    extra_dead_kN_m2=bay_cfg.extra_dead_kN_m2,
                    qk_override_kN_m2=qk_ov,
                )
                pw_res = calc_slab_partition_wall_equiv_load(info.get_bay_partition_walls(story, bay_key), rem_slab_area)
                slab_gd = sl["total_gd"] + pw_res["equiv_gd_kN_m2"]
                slab_gk = sl["total_gk"] + pw_res["equiv_gk_kN_m2"]
                slab_qd = sl["qd"]
                slab_qk = sl["qk"]

            # Tải đặc biệt đặt lên ô (quy đổi đều lên toàn ô)
            sp_bkt = special_by_story_bay.get((s_idx, bay_key))
            spec_gd_m2 = (sp_bkt["gd"] / bay_area) if sp_bkt else 0.0
            spec_qd_m2 = (sp_bkt["qd"] / bay_area) if sp_bkt else 0.0
            spec_gk_m2 = (sp_bkt["gk"] / bay_area) if sp_bkt else 0.0
            spec_qk_m2 = (sp_bkt["qk"] / bay_area) if sp_bkt else 0.0

            if not use_lt_sync:
                eff_gd = (slab_gd * rem_slab_area) / bay_area + spec_gd_m2
                eff_qd = (slab_qd * rem_slab_area) / bay_area + spec_qd_m2
                eff_gk = (slab_gk * rem_slab_area) / bay_area + spec_gk_m2
                eff_qk = (slab_qk * rem_slab_area) / bay_area + spec_qk_m2
                if sw_rect is not None and sw_area > 1e-6:
                    _sw_dir0 = str(info.stairwell.span_direction or "Y").upper()
                    _sw_dcn0 = (sw_rect[2] - sw_rect[0]) if _sw_dir0 == "Y" else (sw_rect[3] - sw_rect[1])
                    st_ld = calc_stairwell_plan_loads(
                        story.height_m, info.stairwell, finishing_layers,
                        well_area_m2=sw_area, well_span_dcn_m=_sw_dcn0,
                    )
                    eff_gd += (st_ld["total_gd"] * sw_area) / bay_area
                    eff_qd += (st_ld["qd"] * sw_area) / bay_area
                    eff_gk += (st_ld["total_gk"] * sw_area) / bay_area
                    eff_qk += (st_ld["qk"] * sw_area) / bay_area
                u_gd, p_gd = _split_slab_load_to_beam_and_col(eff_gd, span_m, perp_m)
                u_qd, p_qd = _split_slab_load_to_beam_and_col(eff_qd, span_m, perp_m)
                u_gs, p_gs = _split_slab_load_to_beam_and_col(eff_gk, span_m, perp_m)
                u_qs, p_qs = _split_slab_load_to_beam_and_col(eff_qk, span_m, perp_m)
                return u_gd, u_qd, u_gs, u_qs, p_gd, p_qd, p_gs, p_qs

            sw_dir = str(info.stairwell.span_direction or "Y").upper()
            sw_type_code = str(getattr(info.stairwell, "stair_type_code", "2_ve_chu_U") or "2_ve_chu_U")
            sw_dcn_span = ((sw_rect[2] - sw_rect[0]) if sw_dir == "Y" else (sw_rect[3] - sw_rect[1])) if sw_rect is not None else None
            st_ld = (
                calc_stairwell_plan_loads(
                    story.height_m, info.stairwell, finishing_layers,
                    well_area_m2=sw_area, well_span_dcn_m=sw_dcn_span,
                )
                if (sw_rect is not None and sw_area > 1e-6)
                else None
            )

            subpanels = build_bay_subpanels(info, story, bay_ix, bay_iy)
            u_gd_tot, u_qd_tot, u_gs_tot, u_qs_tot = 0.0, 0.0, 0.0, 0.0

            for sp in subpanels:
                bot_ok = sp["bot_id"] in active_all_edges
                top_ok = sp["top_id"] in active_all_edges
                left_ok = sp["left_id"] in active_all_edges
                right_ok = sp["right_id"] in active_all_edges

                _, a_b, a_t, a_l, a_r = classify_and_split_panel(
                    sp["lx_m"], sp["ly_m"], bot_ok=bot_ok, top_ok=top_ok, left_ok=left_ok, right_ok=right_ok
                )
                edge_area_map = {
                    sp["bot_id"]: a_b,
                    sp["top_id"]: a_t,
                    sp["left_id"]: a_l,
                    sp["right_id"]: a_r,
                }
                a_edge_std = edge_area_map.get(edge_id, 0.0)
                a_tot_sp = a_b + a_t + a_l + a_r

                ov_a = (
                    _rect_overlap_area(
                        sp["x0"], sp["y0"], sp["x1"], sp["y1"],
                        sw_rect[0], sw_rect[1], sw_rect[2], sw_rect[3],
                    )
                    if sw_rect is not None
                    else 0.0
                )
                sp_rem = max(0.0, sp["area_m2"] - ov_a)

                # A. Đóng góp từ phần sàn thường & tải đặc biệt trên ô con
                if a_edge_std > 1e-9 and a_tot_sp > 1e-9:
                    all_four = bot_ok and top_ok and left_ok and right_ok
                    if rem_slab_area > 1e-6 and sp_rem > 1e-9:
                        if all_four and ov_a <= 1e-9:
                            sp_par = sp["lx_m"] if dir_u == "X" else sp["ly_m"]
                            sp_perp = sp["ly_m"] if dir_u == "X" else sp["lx_m"]
                            len_ratio = sp_par / max(span_m, 1e-6)
                            ug_d, _ = _split_slab_load_to_beam_and_col(slab_gd, sp_par, sp_perp)
                            uq_d, _ = _split_slab_load_to_beam_and_col(slab_qd, sp_par, sp_perp)
                            ug_s, _ = _split_slab_load_to_beam_and_col(slab_gk, sp_par, sp_perp)
                            uq_s, _ = _split_slab_load_to_beam_and_col(slab_qk, sp_par, sp_perp)
                            u_gd_tot += ug_d * len_ratio
                            u_qd_tot += uq_d * len_ratio
                            u_gs_tot += ug_s * len_ratio
                            u_qs_tot += uq_s * len_ratio
                        else:
                            a_eff = a_edge_std * (sp_rem / a_tot_sp)
                            u_gd_tot += (slab_gd * a_eff) / max(span_m, 1e-6)
                            u_qd_tot += (slab_qd * a_eff) / max(span_m, 1e-6)
                            u_gs_tot += (slab_gk * a_eff) / max(span_m, 1e-6)
                            u_qs_tot += (slab_qk * a_eff) / max(span_m, 1e-6)

                    if sp_bkt is not None:
                        u_gd_tot += (spec_gd_m2 * a_edge_std) / max(span_m, 1e-6)
                        u_qd_tot += (spec_qd_m2 * a_edge_std) / max(span_m, 1e-6)
                        u_gs_tot += (spec_gk_m2 * a_edge_std) / max(span_m, 1e-6)
                        u_qs_tot += (spec_qk_m2 * a_edge_std) / max(span_m, 1e-6)

                # B. Đóng góp từ vùng cầu thang giao với ô con (đồng bộ 100% sơ đồ 5 dạng thang từ Tab 2)
                if st_ld is not None and ov_a > 1e-9:
                    _, st_b, st_t, st_l, st_r = _split_stairwell_region(
                        sp["lx_m"],
                        sp["ly_m"],
                        ov_a,
                        bot_ok=bot_ok,
                        top_ok=top_ok,
                        left_ok=left_ok,
                        right_ok=right_ok,
                        span_direction=sw_dir,
                        stair_type_code=sw_type_code,
                    )
                    st_edge_map = {
                        sp["bot_id"]: st_b,
                        sp["top_id"]: st_t,
                        sp["left_id"]: st_l,
                        sp["right_id"]: st_r,
                    }
                    st_edge_a = st_edge_map.get(edge_id, 0.0)

                    if st_edge_a > 1e-9:
                        u_gd_tot += (st_ld["total_gd"] * st_edge_a) / max(span_m, 1e-6)
                        u_qd_tot += (st_ld["qd"] * st_edge_a) / max(span_m, 1e-6)
                        u_gs_tot += (st_ld["total_gk"] * st_edge_a) / max(span_m, 1e-6)
                        u_qs_tot += (st_ld["qk"] * st_edge_a) / max(span_m, 1e-6)

            return u_gd_tot, u_qd_tot, u_gs_tot, u_qs_tot, 0.0, 0.0, 0.0, 0.0

        def _calc_balcony_unit_loads(bc_key: str, bc_h: int) -> Dict[str, float]:
            bc_cfg = info.get_bay_load_config(story, bc_key)
            bc_fin = resolve_finishing_layers_for_preset(bc_cfg.finishing_preset, custom_presets, finishing_layers)
            bc_usage = bc_cfg.usage_code if bc_cfg.usage_code else "A1_BAN_CONG"
            bc_qk_ov = bc_cfg.qk_override_kN_m2 if bc_cfg.qk_override_kN_m2 >= 0.0 else None
            return calc_slab_loads(
                bc_h,
                bc_usage,
                bc_fin,
                partition_load_kN_m2=bc_cfg.partition_equiv_kN_m2,
                extra_dead_kN_m2=bc_cfg.extra_dead_kN_m2,
                qk_override_kN_m2=bc_qk_ov,
            )

        bc_g_des_line, bc_q_des_line, bc_g_std_line, bc_q_std_line = 0.0, 0.0, 0.0, 0.0
        if dir_u == "X":
            tot_w_x = max(info.grid.total_width_m, 1e-6)
            if ax_idx == 0 and story.front_cantilever_m > 0:
                bc_len = float(story.front_cantilever_m)
                bc_h = int(getattr(story, "front_cantilever_h_mm", info.preliminary.slab_h_mm))
                sl_bc = _calc_balcony_unit_loads("BC-FRONT", bc_h)
                sp_bc = special_by_story_bay.get((s_idx, "BC-FRONT"))
                bc_g_des_line += sl_bc["total_gd"] * bc_len + balcony_rail_std * 1.1 + ((sp_bc["gd"] / tot_w_x) if sp_bc else 0.0)
                bc_q_des_line += sl_bc["qd"] * bc_len + ((sp_bc["qd"] / tot_w_x) if sp_bc else 0.0)
                bc_g_std_line += sl_bc["total_gk"] * bc_len + balcony_rail_std + ((sp_bc["gk"] / tot_w_x) if sp_bc else 0.0)
                bc_q_std_line += sl_bc["qk"] * bc_len + ((sp_bc["qk"] / tot_w_x) if sp_bc else 0.0)
            if ax_idx == n_perp_axes - 1 and story.rear_cantilever_m > 0:
                bc_len = float(story.rear_cantilever_m)
                bc_h = int(getattr(story, "rear_cantilever_h_mm", info.preliminary.slab_h_mm))
                sl_bc = _calc_balcony_unit_loads("BC-REAR", bc_h)
                sp_bc = special_by_story_bay.get((s_idx, "BC-REAR"))
                bc_g_des_line += sl_bc["total_gd"] * bc_len + balcony_rail_std * 1.1 + ((sp_bc["gd"] / tot_w_x) if sp_bc else 0.0)
                bc_q_des_line += sl_bc["qd"] * bc_len + ((sp_bc["qd"] / tot_w_x) if sp_bc else 0.0)
                bc_g_std_line += sl_bc["total_gk"] * bc_len + balcony_rail_std + ((sp_bc["gk"] / tot_w_x) if sp_bc else 0.0)
                bc_q_std_line += sl_bc["qk"] * bc_len + ((sp_bc["qk"] / tot_w_x) if sp_bc else 0.0)

        for b_idx, span_m in enumerate(spans):
            n_left = node_grid[(top_level, b_idx)]
            n_right = node_grid[(top_level, b_idx + 1)]
            grid_eid = f"B{dir_u}-{frame_axis_label}-{b_idx}"

            st_beam = info.find_grid_beam(story, dir_u, frame_axis_label, b_idx)
            if st_beam is not None:
                base_lbl = st_beam.label
                b_type = st_beam.beam_type
                b_active = bool(st_beam.active)
                bm_b = st_beam.b_mm if cfg.use_story_sections else cfg.beam_b_mm
                bm_h = st_beam.h_mm if cfg.use_story_sections else cfg.beam_h_mm
            else:
                prefix = "DC" if dir_u == "X" else "DD"
                base_lbl = f"{prefix}-{frame_axis_label}({axis_labels[b_idx]}-{axis_labels[b_idx + 1]})"
                b_type = "Dầm chính" if dir_u == "X" else "Dầm dọc"
                b_active = True
                bm_b, bm_h = cfg.beam_b_mm, cfg.beam_h_mm

            if not b_active:
                if not use_lt_sync:
                    if bc_g_des_line > 0 or bc_q_des_line > 0:
                        for n_end in (n_left, n_right):
                            fx, fy, mz = nodal_TT[n_end]
                            nodal_TT[n_end] = (fx, fy - 0.5 * bc_g_des_line * span_m, mz)
                            fxq, fyq, mzq = nodal_HT[n_end]
                            nodal_HT[n_end] = (fxq, fyq - 0.5 * bc_q_des_line * span_m, mzq)
                            fxs, fys, mzs = nodal_TT_std[n_end]
                            nodal_TT_std[n_end] = (fxs, fys - 0.5 * bc_g_std_line * span_m, mzs)
                            fxqs, fyqs, mzqs = nodal_HT_std[n_end]
                            nodal_HT_std[n_end] = (fxqs, fyqs - 0.5 * bc_q_std_line * span_m, mzqs)
                continue

            beam_id = make_beam_full_id(base_lbl, s_idx)
            beam_loc_map[beam_id] = (s_idx, b_idx)
            beam_meta[beam_id] = {
                "beam_type": b_type,
                "axis_label": f"Trục {frame_axis_label}",
                "base_label": base_lbl,
                "active": True,
            }

            if dir_u == "X":
                l_res = _calc_bay_load_on_grid_edge(b_idx, ax_idx - 1, grid_eid, span_m, left_perp) if ax_idx > 0 else (0.0,) * 8
                r_res = _calc_bay_load_on_grid_edge(b_idx, ax_idx, grid_eid, span_m, right_perp) if ax_idx < len(perp_spans) else (0.0,) * 8
            else:
                l_res = _calc_bay_load_on_grid_edge(ax_idx - 1, b_idx, grid_eid, span_m, left_perp) if ax_idx > 0 else (0.0,) * 8
                r_res = _calc_bay_load_on_grid_edge(ax_idx, b_idx, grid_eid, span_m, right_perp) if ax_idx < len(perp_spans) else (0.0,) * 8

            dp_pts_raw = dp_pts_by_beam.get((s_idx, grid_eid), [])
            beam_pt_tt: List[Tuple[float, float]] = []
            beam_pt_ht: List[Tuple[float, float]] = []
            beam_pt_tt_std: List[Tuple[float, float]] = []
            beam_pt_ht_std: List[Tuple[float, float]] = []
            dp_end_dd_l = dp_end_dd_r = dp_end_ld_l = dp_end_ld_r = 0.0
            dp_end_ds_l = dp_end_ds_r = dp_end_ls_l = dp_end_ls_r = 0.0
            dp_g_des_line = dp_q_des_line = dp_g_std_line = dp_q_std_line = 0.0
            for item_dp in dp_pts_raw:
                a_dp = float(item_dp["a_m"])
                dd_p, ld_p = float(item_dp["dead_des"]), float(item_dp["live_des"])
                ds_p, ls_p = float(item_dp["dead_std"]), float(item_dp["live_std"])
                if 0.02 < a_dp < (span_m - 0.02):
                    if dd_p > 1e-9:
                        beam_pt_tt.append((a_dp, dd_p))
                    if ld_p > 1e-9:
                        beam_pt_ht.append((a_dp, ld_p))
                    if ds_p > 1e-9:
                        beam_pt_tt_std.append((a_dp, ds_p))
                    if ls_p > 1e-9:
                        beam_pt_ht_std.append((a_dp, ls_p))
                    w_l = (span_m - a_dp) / max(span_m, 1e-6)
                    w_r = a_dp / max(span_m, 1e-6)
                    dp_end_dd_l += dd_p * w_l
                    dp_end_dd_r += dd_p * w_r
                    dp_end_ld_l += ld_p * w_l
                    dp_end_ld_r += ld_p * w_r
                    dp_end_ds_l += ds_p * w_l
                    dp_end_ds_r += ds_p * w_r
                    dp_end_ls_l += ls_p * w_l
                    dp_end_ls_r += ls_p * w_r
                else:
                    dp_g_des_line += dd_p / max(span_m, 1e-6)
                    dp_q_des_line += ld_p / max(span_m, 1e-6)
                    dp_g_std_line += ds_p / max(span_m, 1e-6)
                    dp_q_std_line += ls_p / max(span_m, 1e-6)

            h_wall_this = max(0.0, story.height_m - bm_h / 1000.0)
            wall_desc = f"Mặc định {cfg.wall_thickness_mm}mm"
            if wall_by_eid:
                w_seg = wall_by_eid.get(grid_eid)
                if w_seg and w_seg.thickness_mm > 0 and (not story.is_roof or is_frame_edge or bool(story.walls)):
                    h_w = get_wall_height_on_story_beam_m(info, s_idx, bm_h, is_frame_edge, w_seg.custom_height_m)
                    op_r = 0.0 if (story.is_roof and is_frame_edge and w_seg.custom_height_m <= 0.0) else w_seg.opening_ratio
                    wl = calc_wall_line_load(
                        h_w, w_seg.thickness_mm, brick_type=w_seg.brick_type, opening_ratio=op_r
                    )
                    wall_des_beam = wl["gd_kN_m"]
                    wall_std_beam = wl["gk_kN_m"]
                    wall_desc = f"Tường {w_seg.thickness_mm}mm, H={h_w:.2f}m, cửa {int(op_r * 100)}%"
                else:
                    wall_des_beam, wall_std_beam = 0.0, 0.0
                    wall_desc = "Không tường"
            else:
                wall_des_beam = fallback_wall_beam["gd_kN_m"]
                wall_std_beam = fallback_wall_beam["gk_kN_m"]

            beam_sw_std = (bm_b / 1000.0) * (bm_h / 1000.0) * 25.0
            beam_sw_des = beam_sw_std * 1.1

            members.append(
                FrameMember(
                    id=beam_id,
                    node_i=n_left,
                    node_j=n_right,
                    member_type="beam",
                    story_name=story.name,
                    b_mm=bm_b,
                    h_mm=bm_h,
                    E_MPa=conc.Eb,
                )
            )

            g_slab_beam_des = round(l_res[0] + r_res[0] + bc_g_des_line + dp_g_des_line, 4)
            q_slab_beam_des = round(l_res[1] + r_res[1] + bc_q_des_line + dp_q_des_line, 4)
            g_slab_beam_std = round(l_res[2] + r_res[2] + bc_g_std_line + dp_g_std_line, 4)
            q_slab_beam_std = round(l_res[3] + r_res[3] + bc_q_std_line + dp_q_std_line, 4)

            g_tot_beam_des = round(beam_sw_des + wall_des_beam + g_slab_beam_des, 4)
            g_tot_beam_std = round(beam_sw_std + wall_std_beam + g_slab_beam_std, 4)

            udl_TT[beam_id] = g_tot_beam_des
            udl_HT[beam_id] = q_slab_beam_des
            udl_TT_std[beam_id] = g_tot_beam_std
            udl_HT_std[beam_id] = q_slab_beam_std
            udl_HT_odd[beam_id] = q_slab_beam_des if (b_idx % 2 == 0) else 0.0
            udl_HT_even[beam_id] = q_slab_beam_des if (b_idx % 2 == 1) else 0.0

            pt_TT[beam_id] = beam_pt_tt
            pt_HT[beam_id] = beam_pt_ht
            pt_TT_std[beam_id] = beam_pt_tt_std
            pt_HT_std[beam_id] = beam_pt_ht_std
            pt_HT_odd[beam_id] = beam_pt_ht if (b_idx % 2 == 0) else []
            pt_HT_even[beam_id] = beam_pt_ht if (b_idx % 2 == 1) else []

            for end_c_idx in (b_idx, b_idx + 1):
                frame_beam_half_dead_des[end_c_idx] += 0.5 * g_tot_beam_des * span_m
                frame_beam_half_live_des[end_c_idx] += 0.5 * q_slab_beam_des * span_m
                frame_beam_half_dead_std[end_c_idx] += 0.5 * g_tot_beam_std * span_m
                frame_beam_half_live_std[end_c_idx] += 0.5 * q_slab_beam_std * span_m
            frame_beam_half_dead_des[b_idx] += dp_end_dd_l
            frame_beam_half_dead_des[b_idx + 1] += dp_end_dd_r
            frame_beam_half_live_des[b_idx] += dp_end_ld_l
            frame_beam_half_live_des[b_idx + 1] += dp_end_ld_r
            frame_beam_half_dead_std[b_idx] += dp_end_ds_l
            frame_beam_half_dead_std[b_idx + 1] += dp_end_ds_r
            frame_beam_half_live_std[b_idx] += dp_end_ls_l
            frame_beam_half_live_std[b_idx + 1] += dp_end_ls_r

            beam_load_details.append(
                {
                    "beam_id": beam_id,
                    "beam_type": b_type,
                    "story_name": story.name,
                    "span_m": span_m,
                    "section": f"{bm_b}×{bm_h}",
                    "g_self_kN_m": round(beam_sw_des, 3),
                    "g_wall_kN_m": round(wall_des_beam, 3),
                    "wall_desc": wall_desc,
                    "g_slab_kN_m": round(g_slab_beam_des, 3),
                    "g_total_TT_kN_m": round(g_tot_beam_des, 3),
                    "q_total_HT_kN_m": round(q_slab_beam_des, 3),
                    "q_ULS1_kN_m": round((g_tot_beam_des + q_slab_beam_des) * gamma_n, 3),
                }
            )

            if not use_lt_sync:
                for n_end in (n_left, n_right):
                    fx, fy, mz = nodal_TT[n_end]
                    nodal_TT[n_end] = (fx, fy - (l_res[4] + r_res[4]), mz)
                    fxq, fyq, mzq = nodal_HT[n_end]
                    nodal_HT[n_end] = (fxq, fyq - (l_res[5] + r_res[5]), mzq)
                    fxs, fys, mzs = nodal_TT_std[n_end]
                    nodal_TT_std[n_end] = (fxs, fys - (l_res[6] + r_res[6]), mzs)
                    fxqs, fyqs, mzqs = nodal_HT_std[n_end]
                    nodal_HT_std[n_end] = (fxqs, fyqs - (l_res[7] + r_res[7]), mzqs)

        # ---------------------------------------------------------------------
        # 3. ĐỒNG BỘ TẢI NÚT ĐẦU CỘT TỪ BÁO CÁO TRUYỀN TẢI 4 CẤP (TAB 2)
        #    + MÔ-MEN CÔNG-XÔN BAN CÔNG (+ LAN CAN) TẠI NÚT BIÊN KHUNG DỌC Y
        # ---------------------------------------------------------------------
        if use_lt_sync and lt_col_map:
            raw_rem_d_des: List[float] = []
            raw_rem_l_des: List[float] = []
            raw_rem_d_std: List[float] = []
            raw_rem_l_std: List[float] = []
            for c_idx in range(n_frame_cols):
                xl, yl = _col_xy_labels(c_idx)
                ax = make_column_axis_id(xl, yl)
                c_lt = lt_col_map.get((s_idx, ax))
                if c_lt is not None:
                    psi_eff = (
                        t1_psi_by_axis.get(ax, 1.0)
                        if (info.use_live_load_reduction and not story.is_roof)
                        else 1.0
                    )
                    tgt_d_des = (c_lt.from_beams_dead_des_kN + c_lt.col_self_des_kN) / max(gamma_n, 1e-6)
                    tgt_l_des = (c_lt.from_beams_live_des_kN * psi_eff) / max(gamma_n, 1e-6)
                    tgt_d_std = c_lt.from_beams_dead_std_kN + c_lt.col_self_std_kN
                    tgt_l_std = c_lt.from_beams_live_std_kN * psi_eff
                else:
                    tgt_d_des = tgt_l_des = tgt_d_std = tgt_l_std = 0.0
                raw_rem_d_des.append(tgt_d_des - frame_beam_half_dead_des[c_idx])
                raw_rem_l_des.append(tgt_l_des - frame_beam_half_live_des[c_idx])
                raw_rem_d_std.append(tgt_d_std - frame_beam_half_dead_std[c_idx])
                raw_rem_l_std.append(tgt_l_std - frame_beam_half_live_std[c_idx])

            bal_d_des = _rebalance_non_negative_nodal(raw_rem_d_des)
            bal_l_des = _rebalance_non_negative_nodal(raw_rem_l_des)
            bal_d_std = _rebalance_non_negative_nodal(raw_rem_d_std)
            bal_l_std = _rebalance_non_negative_nodal(raw_rem_l_std)

            for c_idx in range(n_frame_cols):
                n_top = node_grid[(top_level, c_idx)]
                fx, fy, mz = nodal_TT[n_top]
                nodal_TT[n_top] = (fx, fy - bal_d_des[c_idx], mz)
                fxq, fyq, mzq = nodal_HT[n_top]
                nodal_HT[n_top] = (fxq, fyq - bal_l_des[c_idx], mzq)
                fxs, fys, mzs = nodal_TT_std[n_top]
                nodal_TT_std[n_top] = (fxs, fys - bal_d_std[c_idx], mzs)
                fxqs, fyqs, mzqs = nodal_HT_std[n_top]
                nodal_HT_std[n_top] = (fxqs, fyqs - bal_l_std[c_idx], mzqs)

        if dir_u == "Y" and trib_width_m > 0:
            y_cantilevers: List[Tuple[str, int, float, int, float]] = []
            if story.front_cantilever_m > 0:
                y_cantilevers.append(
                    ("BC-FRONT", 0, float(story.front_cantilever_m), int(getattr(story, "front_cantilever_h_mm", info.preliminary.slab_h_mm)), +1.0)
                )
            if story.rear_cantilever_m > 0:
                y_cantilevers.append(
                    ("BC-REAR", n_frame_cols - 1, float(story.rear_cantilever_m), int(getattr(story, "rear_cantilever_h_mm", info.preliminary.slab_h_mm)), -1.0)
                )

            tot_w_x = max(info.grid.total_width_m, 1e-6)
            for bc_key, c_end_idx, bc_len, bc_h, m_sign in y_cantilevers:
                sl_bc = _calc_balcony_unit_loads(bc_key, bc_h)
                sp_bc = special_by_story_bay.get((s_idx, bc_key))
                w_share = trib_width_m / tot_w_x
                area_bc = trib_width_m * bc_len

                p_rail_std = balcony_rail_std * trib_width_m
                p_rail_des = p_rail_std * 1.1
                p_sp_gd = (sp_bc["gd"] * w_share) if sp_bc else 0.0
                p_sp_qd = (sp_bc["qd"] * w_share) if sp_bc else 0.0
                p_sp_gk = (sp_bc["gk"] * w_share) if sp_bc else 0.0
                p_sp_qk = (sp_bc["qk"] * w_share) if sp_bc else 0.0

                p_gd = sl_bc["total_gd"] * area_bc + p_rail_des + p_sp_gd
                p_qd = sl_bc["qd"] * area_bc + p_sp_qd
                p_gs = sl_bc["total_gk"] * area_bc + p_rail_std + p_sp_gk
                p_qs = sl_bc["qk"] * area_bc + p_sp_qk

                cantilever_loads.append(
                    {
                        "side": "left" if c_end_idx == 0 else "right",
                        "story_index": s_idx,
                        "story_name": story.name,
                        "y_m": y_coords[top_level],
                        "len_m": bc_len,
                        "q_tt_des": round(p_gd / max(bc_len, 1e-6), 3),
                        "q_ht_des": round(p_qd / max(bc_len, 1e-6), 3),
                        "q_tt_std": round(p_gs / max(bc_len, 1e-6), 3),
                        "q_ht_std": round(p_qs / max(bc_len, 1e-6), 3),
                    }
                )
                m_gd = m_sign * ((sl_bc["total_gd"] * area_bc + p_sp_gd) * (bc_len / 2.0) + p_rail_des * bc_len)
                m_qd = m_sign * (p_qd * (bc_len / 2.0))
                m_gs = m_sign * ((sl_bc["total_gk"] * area_bc + p_sp_gk) * (bc_len / 2.0) + p_rail_std * bc_len)
                m_qs = m_sign * (p_qs * (bc_len / 2.0))

                n_top = node_grid[(top_level, c_end_idx)]
                add_v_gd = 0.0 if use_lt_sync else p_gd
                add_v_qd = 0.0 if use_lt_sync else p_qd
                add_v_gs = 0.0 if use_lt_sync else p_gs
                add_v_qs = 0.0 if use_lt_sync else p_qs

                fx, fy, mz = nodal_TT[n_top]
                nodal_TT[n_top] = (fx, fy - add_v_gd, mz + m_gd)
                fxq, fyq, mzq = nodal_HT[n_top]
                nodal_HT[n_top] = (fxq, fyq - add_v_qd, mzq + m_qd)
                fxs, fys, mzs = nodal_TT_std[n_top]
                nodal_TT_std[n_top] = (fxs, fys - add_v_gs, mzs + m_gs)
                fxqs, fyqs, mzqs = nodal_HT_std[n_top]
                nodal_HT_std[n_top] = (fxqs, fyqs - add_v_qs, mzqs + m_qs)

    # Tải trọng gió (đồng bộ Gf & chiều cao tường chắn mái từ ProjectInfo)
    wind_rows = (
        calc_wind_loads_by_story(
            info,
            direction=wind_dir,
            gust_factor_Gf=float(info.wind_gf),
            parapet_height_m=parapet_h,
        )
        if cfg.include_wind
        else []
    )
    for s_idx, w_row in enumerate(wind_rows):
        top_level = s_idx + 1
        # Dùng tải gió tính toán gốc (chưa nhân γ_n) để bảng tổ hợp chỉ nhân γ_n đúng 1 lần
        f_wind_frame = (w_row.force_k_kN * WIND_GAMMA_F) * wind_share_ratio
        n_left_edge = node_grid[(top_level, 0)]
        n_right_edge = node_grid[(top_level, len(x_coords) - 1)]
        fx, fy, mz = nodal_WIND_L[n_left_edge]
        nodal_WIND_L[n_left_edge] = (fx + f_wind_frame, fy, mz)
        fxr, fyr, mzr = nodal_WIND_R[n_right_edge]
        nodal_WIND_R[n_right_edge] = (fxr - f_wind_frame, fyr, mzr)

    # Giải toàn bộ tổ hợp TTGH1: ULS-1 -> các tổ hợp chất hoạt tải bất lợi (ULS-1a..1g*) -> ULS-2..7 (chỉ khi include_wind=True)
    base_combos = [
        c
        for c in get_standard_combinations(
            gamma_n,
            include_live_patterns=False,
            include_wind=bool(cfg.include_wind),
        )
        if c.limit_state == "TTGH1"
    ]
    combo_solutions: Dict[str, FrameSolution] = {}
    combo_applied_loads: Dict[str, Dict[str, Any]] = {}

    def _solve_base_combo(combo_obj: Any) -> None:
        f_tt = combo_obj.factors.get("TT", 0.0)
        f_ht = combo_obj.factors.get("HT", 0.0)
        f_wl = combo_obj.factors.get("GIO_TRAI", 0.0)
        f_wr = combo_obj.factors.get("GIO_PHAI", 0.0)

        # Điều 5.1 TCVN 2737:2023: tĩnh tải có lợi (ULS-6/7 chống nhổ/lật) dùng 0.9 * g_k (tiêu chuẩn)
        use_fav_dead = combo_obj.code in ("ULS-6", "ULS-7")
        src_u_tt = udl_TT_std if use_fav_dead else udl_TT
        src_n_tt = nodal_TT_std if use_fav_dead else nodal_TT
        src_p_tt = pt_TT_std if use_fav_dead else pt_TT

        comb_udls = {m.id: round(f_tt * src_u_tt[m.id] + f_ht * udl_HT[m.id], 4) for m in members}
        comb_nodal: Dict[int, Tuple[float, float, float]] = {}
        for n in nodes:
            fx = (
                f_tt * src_n_tt[n.id][0]
                + f_ht * nodal_HT[n.id][0]
                + f_wl * nodal_WIND_L[n.id][0]
                + f_wr * nodal_WIND_R[n.id][0]
            )
            fy = (
                f_tt * src_n_tt[n.id][1]
                + f_ht * nodal_HT[n.id][1]
                + f_wl * nodal_WIND_L[n.id][1]
                + f_wr * nodal_WIND_R[n.id][1]
            )
            mz = f_tt * src_n_tt[n.id][2] + f_ht * nodal_HT[n.id][2]
            comb_nodal[n.id] = (fx, fy, mz)

        comb_pts = {
            m.id: _merge_member_point_loads(src_p_tt.get(m.id, []), f_tt, pt_HT.get(m.id, []), f_ht)
            for m in members
            if src_p_tt.get(m.id) or pt_HT.get(m.id)
        }
        combo_applied_loads[combo_obj.code] = {
            "udls": comb_udls,
            "nodal": comb_nodal,
            "point_loads": comb_pts,
            "factors": dict(combo_obj.factors),
        }
        combo_solutions[combo_obj.code] = solve_frame_2d(
            nodes=nodes,
            members=members,
            nodal_loads=comb_nodal,
            member_udls=comb_udls,
            combo_code=combo_obj.code,
            member_point_loads=comb_pts,
        )

    # 1) Giải ULS-1 (toàn phần) trước
    for c_obj in base_combos:
        if c_obj.code == "ULS-1":
            _solve_base_combo(c_obj)

    # 2) Giải các tổ hợp chất hoạt tải bất lợi phù hợp với số nhịp & số tầng của khung
    n_spans_f = len(spans)
    n_stories_f = len(info.stories)
    pattern_defs: List[Tuple[str, Any, bool, str, str]] = []
    pattern_live_cases: Dict[str, Dict[str, Any]] = {}
    pattern_uls_cases: Dict[str, Dict[str, Any]] = {}

    if n_spans_f >= 2:
        pattern_defs.append(("ULS-1a", lambda s, b: (b % 2) == 0, False, "HT_NHIP_LE", "Hoạt tải cách nhịp — Nhịp lẻ (1, 3, 5...)"))
        pattern_defs.append(("ULS-1b", lambda s, b: (b % 2) == 1, False, "HT_NHIP_CHAN", "Hoạt tải cách nhịp — Nhịp chẵn (2, 4, 6...)"))
        if n_stories_f >= 2:
            pattern_defs.append(("ULS-1c", lambda s, b: ((s + b) % 2) == 0, False, "HT_BAN_CO_1", "Hoạt tải bàn cờ (1) — Cách nhịp & tầng"))
            pattern_defs.append(("ULS-1d", lambda s, b: ((s + b) % 2) == 1, False, "HT_BAN_CO_2", "Hoạt tải bàn cờ (2) — Đảo pha"))

    if n_stories_f >= 2:
        pattern_defs.append(("ULS-1e", lambda s, b: (s % 2) == 0, True, "HT_TANG_LE", "Hoạt tải cách tầng — Tầng lẻ (T1, T3, T5...)"))
        pattern_defs.append(("ULS-1f", lambda s, b: (s % 2) == 1, True, "HT_TANG_CHAN", "Hoạt tải cách tầng — Tầng chẵn (T2, T4, T6...)"))

    if n_spans_f >= 3:
        for k_sup in range(1, n_spans_f):
            pattern_defs.append(
                (
                    f"ULS-1g{k_sup}",
                    lambda s, b, kk=k_sup: (((kk - 1 - b) % 2) == 0) if b < kk else (((b - kk) % 2) == 0),
                    False,
                    f"HT_KE_GOI_{k_sup}",
                    f"Hoạt tải 2 nhịp kề gối giữa {k_sup} (tối đa M⁻ gối)",
                )
            )

    for pat_code, pred_fn, is_pure_story, fac_tag, pat_desc in pattern_defs:
        p_udls: Dict[str, float] = {}
        p_ht_only_udls: Dict[str, float] = {}
        for m in members:
            if m.id in beam_loc_map:
                si, bi = beam_loc_map[m.id]
                ht_u = udl_HT[m.id] if pred_fn(si, bi) else 0.0
            else:
                ht_u = 0.0
            p_ht_only_udls[m.id] = round(ht_u, 4)
            p_udls[m.id] = round(gamma_n * (udl_TT[m.id] + ht_u), 4)

        p_pts: Dict[str, List[Tuple[float, float]]] = {}
        for m in members:
            if pt_TT.get(m.id) or pt_HT.get(m.id):
                si, bi = beam_loc_map.get(m.id, (0, 0))
                f_ht_p = gamma_n if pred_fn(si, bi) else 0.0
                p_pts[m.id] = _merge_member_point_loads(pt_TT.get(m.id, []), gamma_n, pt_HT.get(m.id, []), f_ht_p)

        p_nodal: Dict[int, Tuple[float, float, float]] = {}
        p_ht_only_nodal: Dict[int, Tuple[float, float, float]] = {}
        for n in nodes:
            if n.id in node_story_col:
                si, ci = node_story_col[n.id]
                if is_pure_story:
                    v_fac = 1.0 if pred_fn(si, 0) else 0.0
                    mz_fac = v_fac
                else:
                    l_adj = (spans[ci - 1] if ci > 0 else 0.0) + (spans[ci] if ci < n_spans_f else 0.0)
                    l_ld = (spans[ci - 1] if (ci > 0 and pred_fn(si, ci - 1)) else 0.0) + (
                        spans[ci] if (ci < n_spans_f and pred_fn(si, ci)) else 0.0
                    )
                    v_fac = l_ld / max(l_adj, 1e-6)
                    if ci == 0:
                        mz_fac = 1.0 if pred_fn(si, -1) else 0.0
                    elif ci == n_spans_f:
                        mz_fac = 1.0 if pred_fn(si, n_spans_f) else 0.0
                    else:
                        mz_fac = v_fac
            else:
                v_fac = 0.0
                mz_fac = 0.0

            p_ht_only_nodal[n.id] = (
                v_fac * nodal_HT[n.id][0],
                v_fac * nodal_HT[n.id][1],
                mz_fac * nodal_HT[n.id][2],
            )
            p_nodal[n.id] = (
                gamma_n * (nodal_TT[n.id][0] + v_fac * nodal_HT[n.id][0]),
                gamma_n * (nodal_TT[n.id][1] + v_fac * nodal_HT[n.id][1]),
                gamma_n * (nodal_TT[n.id][2] + mz_fac * nodal_HT[n.id][2]),
            )

        p_ht_cants: List[Dict[str, Any]] = []
        p_uls_cants: List[Dict[str, Any]] = []
        for c_it in cantilever_loads:
            si_c = int(c_it["story_index"])
            if is_pure_story:
                c_on = bool(pred_fn(si_c, 0))
            else:
                c_on = bool(pred_fn(si_c, -1 if c_it["side"] == "left" else n_spans_f))
            q_ht_c = c_it["q_ht_des"] if c_on else 0.0
            p_ht_cants.append({**c_it, "q_kN_m": round(q_ht_c, 3)})
            p_uls_cants.append({**c_it, "q_kN_m": round(gamma_n * (c_it["q_tt_des"] + q_ht_c), 3)})

        pattern_live_cases[fac_tag] = {
            "label": f"{pat_desc} ({fac_tag})",
            "udls": p_ht_only_udls,
            "nodal": p_ht_only_nodal,
            "cantilevers": p_ht_cants,
            "is_wind": False,
        }
        pattern_uls_cases[pat_code] = {
            "label": f"Tổ hợp {pat_code} — TT + {pat_desc}",
            "udls": p_udls,
            "nodal": p_nodal,
            "cantilevers": p_uls_cants,
            "is_wind": False,
        }

        combo_applied_loads[pat_code] = {
            "udls": p_udls,
            "nodal": p_nodal,
            "point_loads": p_pts,
            "factors": {"TT": gamma_n, fac_tag: gamma_n},
        }
        combo_solutions[pat_code] = solve_frame_2d(
            nodes=nodes,
            members=members,
            nodal_loads=p_nodal,
            member_udls=p_udls,
            combo_code=pat_code,
            member_point_loads=p_pts,
        )

    # 3) Giải ULS-2..7 (tổ hợp có tải trọng gió)
    for c_obj in base_combos:
        if c_obj.code != "ULS-1":
            _solve_base_combo(c_obj)

    # Giải tổ hợp trọng lực tiêu chuẩn SLS-1
    sls_udls = {m.id: round(udl_TT_std[m.id] + udl_HT_std[m.id], 4) for m in members}
    sls_nodal = {
        n.id: (
            nodal_TT_std[n.id][0] + nodal_HT_std[n.id][0],
            nodal_TT_std[n.id][1] + nodal_HT_std[n.id][1],
            nodal_TT_std[n.id][2] + nodal_HT_std[n.id][2],
        )
        for n in nodes
    }
    sls_pts = {
        m.id: _merge_member_point_loads(pt_TT_std.get(m.id, []), 1.0, pt_HT_std.get(m.id, []), 1.0)
        for m in members
        if pt_TT_std.get(m.id) or pt_HT_std.get(m.id)
    }
    sol_sls_grav = solve_frame_2d(nodes, members, sls_nodal, sls_udls, "SLS-1", member_point_loads=sls_pts)

    # Kiểm tra chuyển vị đỉnh do gió tiêu chuẩn (SLS) có chiết giảm độ cứng sau nứt (0.5*Ib dầm, 0.7*Ic cột)
    wind_sls_nodal_l: Dict[int, Tuple[float, float, float]] = {n.id: (0.0, 0.0, 0.0) for n in nodes}
    wind_sls_nodal_r: Dict[int, Tuple[float, float, float]] = {n.id: (0.0, 0.0, 0.0) for n in nodes}
    for s_idx, w_row in enumerate(wind_rows):
        fw_k = w_row.force_k_kN * wind_share_ratio
        n_left_edge = node_grid[(s_idx + 1, 0)]
        n_right_edge = node_grid[(s_idx + 1, len(x_coords) - 1)]
        wind_sls_nodal_l[n_left_edge] = (fw_k, 0.0, 0.0)
        wind_sls_nodal_r[n_right_edge] = (-fw_k, 0.0, 0.0)

    cracked_members = [
        FrameMember(
            id=m.id,
            node_i=m.node_i,
            node_j=m.node_j,
            member_type=m.member_type,
            story_name=m.story_name,
            b_mm=m.b_mm,
            h_mm=m.h_mm,
            E_MPa=m.E_MPa * (0.5 if m.member_type == "beam" else 0.7),
            udl_kN_m=m.udl_kN_m,
        )
        for m in members
    ]
    sol_drift = solve_frame_2d(nodes, cracked_members, wind_sls_nodal_l, {m.id: 0.0 for m in members}, "SLS-WIND")
    drift_limit_mm = round((info.total_height_m * 1000.0) / 500.0, 2)

    def _avg_level_ux_mm(lvl_idx: int) -> float:
        vals = [sol_drift.displacements[node_grid[(lvl_idx, ci)]][0] * 1000.0 for ci in range(len(x_coords))]
        return sum(vals) / max(len(vals), 1)

    story_drift_checks: List[StoryDriftCheck] = []
    for s_idx, st_cfg in enumerate(info.stories):
        ux_bot = _avg_level_ux_mm(s_idx)
        ux_top = _avg_level_ux_mm(s_idx + 1)
        dux = abs(ux_top - ux_bot)
        h_mm = st_cfg.height_m * 1000.0
        lim_i = round(h_mm / 300.0, 2)
        ratio_inv = round(h_mm / dux, 0) if dux > 1e-4 else 99999.0
        story_drift_checks.append(
            StoryDriftCheck(
                story_name=st_cfg.name,
                elevation_m=round(y_coords[s_idx + 1], 2),
                story_height_m=round(st_cfg.height_m, 2),
                ux_top_mm=round(abs(ux_top), 3),
                delta_ux_mm=round(dux, 3),
                limit_mm=lim_i,
                drift_ratio_inv=ratio_inv,
                ok=(dux <= lim_i + 1e-4),
            )
        )

    # Giải thêm tổ hợp gió tiêu chuẩn SLS-3 (±Gió tc + TT_tc) phục vụ kiểm tra áp lực mép móng đơn (chỉ khi kể đến tải gió)
    if cfg.include_wind:
        sls3_l_nodal = {n.id: (nodal_TT_std[n.id][0] + wind_sls_nodal_l[n.id][0], nodal_TT_std[n.id][1], nodal_TT_std[n.id][2]) for n in nodes}
        sls3_r_nodal = {n.id: (nodal_TT_std[n.id][0] + wind_sls_nodal_r[n.id][0], nodal_TT_std[n.id][1], nodal_TT_std[n.id][2]) for n in nodes}
        sol_sls3_l = solve_frame_2d(nodes, members, sls3_l_nodal, udl_TT_std, "SLS-3L", member_point_loads=pt_TT_std)
        sol_sls3_r = solve_frame_2d(nodes, members, sls3_r_nodal, udl_TT_std, "SLS-3R", member_point_loads=pt_TT_std)
    else:
        sol_sls3_l = None
        sol_sls3_r = None

    ref_sol = combo_solutions.get("ULS-1") or next(iter(combo_solutions.values()))

    # Bao nội lực Dầm tầng & Hệ Đà kiềng (tách riêng để không bóc trùng BOQ/BBS)
    beam_envelopes: List[BeamEnvelope] = []
    tie_beam_envelopes: List[BeamEnvelope] = []
    for m in [x for x in members if x.member_type == "beam"]:
        m_left_neg, m_right_neg, m_mid_pos, v_max = 0.0, 0.0, 0.0, 0.0
        m_left_pos, m_right_pos = 0.0, 0.0
        gov = "ULS-1"
        for code, sol in combo_solutions.items():
            mf = sol.member_forces[m.id]
            l_neg = max(0.0, -mf.M_i_kNm)
            r_neg = max(0.0, -mf.M_j_kNm)
            l_pos = max(0.0, mf.M_i_kNm)
            r_pos = max(0.0, mf.M_j_kNm)
            # Tách thuần mô-men dương vùng giữa nhịp (0.15L..0.85L), không để mô-men dương đầu gối do gió đảo dấu đội giá trị nhịp
            if mf.x_pts and mf.M_pts and len(mf.x_pts) == len(mf.M_pts) and mf.length_m > 1e-6:
                x_lo, x_hi = 0.15 * mf.length_m, 0.85 * mf.length_m
                interior_m = [mv for xv, mv in zip(mf.x_pts, mf.M_pts) if x_lo - 1e-6 <= xv <= x_hi + 1e-6]
                mid_p = max(0.0, max(interior_m)) if interior_m else max(0.0, mf.M_max_pos_kNm)
            else:
                mid_p = max(0.0, mf.M_max_pos_kNm)
            if max(l_neg, r_neg, mid_p, l_pos, r_pos) > max(m_left_neg, m_right_neg, m_mid_pos, m_left_pos, m_right_pos):
                gov = code
            m_left_neg = max(m_left_neg, l_neg)
            m_right_neg = max(m_right_neg, r_neg)
            m_mid_pos = max(m_mid_pos, mid_p)
            m_left_pos = max(m_left_pos, l_pos)
            m_right_pos = max(m_right_pos, r_pos)
            v_max = max(v_max, mf.V_max_abs_kN)
        meta = beam_meta[m.id]
        target_b_list = tie_beam_envelopes if m.story_name == "Cổ móng" else beam_envelopes
        target_b_list.append(
            BeamEnvelope(
                member_id=m.id,
                story_name=m.story_name,
                span_m=ref_sol.member_forces[m.id].length_m,
                b_mm=m.b_mm,
                h_mm=m.h_mm,
                M_left_neg_kNm=round(m_left_neg, 2),
                M_right_neg_kNm=round(m_right_neg, 2),
                M_mid_pos_kNm=round(m_mid_pos, 2),
                V_max_kN=round(v_max, 2),
                governing_combo=gov,
                beam_type=meta["beam_type"],
                axis_label=meta["axis_label"],
                base_label=meta["base_label"],
                active=meta["active"],
                M_left_pos_kNm=round(m_left_pos, 2),
                M_right_pos_kNm=round(m_right_pos, 2),
            )
        )

    # Bao nội lực Cột tầng & Cổ móng (tách riêng để giữ nguyên số cột thân và tránh trùng BOQ)
    story_idx_by_name = {st_cfg.name: i for i, st_cfg in enumerate(info.stories)}
    column_envelopes: List[ColumnEnvelope] = []
    neck_column_envelopes: List[ColumnEnvelope] = []
    for m in [x for x in members if x.member_type == "column"]:
        n_max, m_corr_nmax, m_max, n_corr_mmax, v_max = -1e9, 0.0, -1.0, 0.0, 0.0
        n_min, m_corr_nmin = 1e9, 0.0
        gov = "ULS-1"
        for code, sol in combo_solutions.items():
            mf = sol.member_forces[m.id]
            m_abs = max(abs(mf.M_i_kNm), abs(mf.M_j_kNm))
            n_lo = min(mf.N_i_kN, mf.N_j_kN)
            if mf.N_max_comp_kN > n_max:
                n_max = mf.N_max_comp_kN
                m_corr_nmax = m_abs
            if n_lo < n_min:
                n_min = n_lo
                m_corr_nmin = m_abs
            if m_abs > m_max:
                m_max = m_abs
                n_corr_mmax = mf.N_max_comp_kN
                gov = code
            v_max = max(v_max, mf.V_max_abs_kN)

        cb_canon, ch_canon = col_canon_sec.get(m.id, (m.b_mm, m.h_mm))
        ax_lbl = col_meta[m.id]
        is_neck_col = m.story_name == "Cổ móng"
        s_i = 0 if is_neck_col else story_idx_by_name.get(m.story_name, 0)
        c_lt = lt_col_map.get((s_i, ax_lbl))
        nk_add_des = (
            float(lt_report.neck_dead_des_by_axis.get(ax_lbl, 0.0))
            if (is_neck_col and lt_report is not None)
            else 0.0
        )
        n_lt_val = round((c_lt.cum_des_kN if c_lt is not None else 0.0) + nk_add_des, 2)

        target_c_list = neck_column_envelopes if is_neck_col else column_envelopes
        target_c_list.append(
            ColumnEnvelope(
                member_id=m.id,
                axis_label=ax_lbl,
                story_name=m.story_name,
                height_m=ref_sol.member_forces[m.id].length_m,
                b_mm=cb_canon,
                h_mm=ch_canon,
                N_max_kN=round(n_max, 2),
                M_corr_Nmax_kNm=round(m_corr_nmax, 2),
                M_max_kNm=round(m_max, 2),
                N_corr_Mmax_kN=round(n_corr_mmax, 2),
                V_max_kN=round(v_max, 2),
                governing_combo=gov,
                Mx_max_kNm=round(m_max, 2) if dir_u == "X" else 0.0,
                My_max_kNm=round(m_max, 2) if dir_u == "Y" else 0.0,
                N_corr_Mx_kN=round(n_corr_mmax, 2) if dir_u == "X" else 0.0,
                N_corr_My_kN=round(n_corr_mmax, 2) if dir_u == "Y" else 0.0,
                Vx_max_kN=round(v_max, 2) if dir_u == "X" else 0.0,
                Vy_max_kN=round(v_max, 2) if dir_u == "Y" else 0.0,
                N_lt_kN=n_lt_val,
                N_min_kN=round(n_min, 2) if n_min < 1e8 else 0.0,
                M_corr_Nmin_kNm=round(m_corr_nmin, 2),
            )
        )

    # Phản lực bao chân cột
    support_envelopes: List[SupportReactionEnvelope] = []
    for c_idx in range(len(x_coords)):
        base_nid = node_grid[(base_level, c_idx)]
        xl, yl = _col_xy_labels(c_idx)
        ax_lbl = make_column_axis_id(xl, yl)
        n_max, n_min_s, m_max, h_max = 0.0, 1e9, 0.0, 0.0
        gov = "ULS-1"
        for code, sol in combo_solutions.items():
            rx, ry, mz = sol.reactions[base_nid]
            if ry > n_max:
                n_max = ry
                gov = code
            if ry < n_min_s:
                n_min_s = ry
            m_max = max(m_max, abs(mz))
            h_max = max(h_max, abs(rx))

        rx_s, ry_s, mz_s1 = sol_sls_grav.reactions[base_nid]
        if sol_sls3_l is not None and sol_sls3_r is not None:
            mz_s3l = sol_sls3_l.reactions[base_nid][2]
            mz_s3r = sol_sls3_r.reactions[base_nid][2]
            mz_s = max(abs(mz_s1), abs(mz_s3l), abs(mz_s3r))
        else:
            mz_s = abs(mz_s1)
        c_lt_t1 = lt_col_map.get((0, ax_lbl))

        support_envelopes.append(
            SupportReactionEnvelope(
                node_id=base_nid,
                axis_label=ax_lbl,
                N_max_kN=round(n_max, 2),
                M_max_kNm=round(m_max, 2),
                H_max_kN=round(h_max, 2),
                governing_combo=gov,
                N_std_kN=round(max(0.0, ry_s), 2),
                Mx_max_kNm=round(m_max, 2) if dir_u == "X" else 0.0,
                My_max_kNm=round(m_max, 2) if dir_u == "Y" else 0.0,
                Hx_max_kN=round(h_max, 2) if dir_u == "X" else 0.0,
                Hy_max_kN=round(h_max, 2) if dir_u == "Y" else 0.0,
                Mx_std_kNm=round(abs(mz_s), 2) if dir_u == "X" else 0.0,
                My_std_kNm=round(abs(mz_s), 2) if dir_u == "Y" else 0.0,
                N_lt_std_kN=round(
                    (c_lt_t1.cum_std_kN if c_lt_t1 is not None else 0.0)
                    + (float(lt_report.neck_dead_std_by_axis.get(ax_lbl, 0.0)) if lt_report is not None else 0.0)
                    + (float(_sub_nodal_for_env["slab1_live_std"].get(ax_lbl, 0.0)) if _sub_nodal_for_env is not None else 0.0),
                    2,
                ),
                N_lt_des_kN=round(
                    (c_lt_t1.cum_des_kN if c_lt_t1 is not None else 0.0)
                    + (float(lt_report.neck_dead_des_by_axis.get(ax_lbl, 0.0)) if lt_report is not None else 0.0)
                    + (float(_sub_nodal_for_env["slab1_live_des"].get(ax_lbl, 0.0)) * gamma_n if _sub_nodal_for_env is not None else 0.0),
                    2,
                ),
                N_min_kN=round(n_min_s, 2) if n_min_s < 1e8 else 0.0,
            )
        )

    # Đóng gói các trường hợp tải cơ bản để vẽ Sơ đồ tải trọng trên khung (Tab 3)
    uls1_app = combo_applied_loads.get("ULS-1", {"udls": {}, "nodal": {}, "factors": {}})
    uls1_ftt = float(uls1_app.get("factors", {}).get("TT", gamma_n))
    uls1_fht = float(uls1_app.get("factors", {}).get("HT", gamma_n))

    def _pack_cantilevers(mode_key: str) -> List[Dict[str, Any]]:
        out_c: List[Dict[str, Any]] = []
        for c_it in cantilever_loads:
            if mode_key == "TT":
                q_val = c_it["q_tt_des"]
            elif mode_key == "HT":
                q_val = c_it["q_ht_des"]
            elif mode_key == "TT_STD":
                q_val = c_it["q_tt_std"]
            elif mode_key == "HT_STD":
                q_val = c_it["q_ht_std"]
            elif mode_key == "ULS-1":
                q_val = round(uls1_ftt * c_it["q_tt_des"] + uls1_fht * c_it["q_ht_des"], 3)
            elif mode_key == "SLS-1":
                q_val = round(c_it["q_tt_std"] + c_it["q_ht_std"], 3)
            else:
                q_val = 0.0
            out_c.append({**c_it, "q_kN_m": q_val})
        return out_c

    basic_load_cases: Dict[str, Dict[str, Any]] = {
        "TT": {
            "label": "Tĩnh tải tính toán (TT)",
            "udls": dict(udl_TT),
            "nodal": dict(nodal_TT),
            "cantilevers": _pack_cantilevers("TT"),
            "is_wind": False,
        },
        "HT": {
            "label": "Hoạt tải tính toán (HT)",
            "udls": dict(udl_HT),
            "nodal": dict(nodal_HT),
            "cantilevers": _pack_cantilevers("HT"),
            "is_wind": False,
        },
        **pattern_live_cases,
        **(
            {
                "GIO_TRAI": {
                    "label": "Gió Trái → Phải (GIO_TRAI)",
                    "udls": {},
                    "nodal": dict(nodal_WIND_L),
                    "cantilevers": [],
                    "is_wind": True,
                },
                "GIO_PHAI": {
                    "label": "Gió Phải → Trái (GIO_PHAI)",
                    "udls": {},
                    "nodal": dict(nodal_WIND_R),
                    "cantilevers": [],
                    "is_wind": True,
                },
            }
            if cfg.include_wind
            else {}
        ),
        "ULS-1": {
            "label": f"Tổ hợp ULS-1 (TT + HT, γn={gamma_n})",
            "udls": dict(uls1_app.get("udls", {})),
            "nodal": dict(uls1_app.get("nodal", {})),
            "cantilevers": _pack_cantilevers("ULS-1"),
            "is_wind": False,
        },
        **pattern_uls_cases,
        "TT_STD": {
            "label": "Tĩnh tải tiêu chuẩn (TT_tc)",
            "udls": dict(udl_TT_std),
            "nodal": dict(nodal_TT_std),
            "cantilevers": _pack_cantilevers("TT_STD"),
            "is_wind": False,
        },
        "HT_STD": {
            "label": "Hoạt tải tiêu chuẩn (HT_tc)",
            "udls": dict(udl_HT_std),
            "nodal": dict(nodal_HT_std),
            "cantilevers": _pack_cantilevers("HT_STD"),
            "is_wind": False,
        },
        "SLS-1": {
            "label": "Tổ hợp tiêu chuẩn SLS-1 (TT_tc + HT_tc)",
            "udls": dict(sls_udls),
            "nodal": dict(sls_nodal),
            "cantilevers": _pack_cantilevers("SLS-1"),
            "is_wind": False,
        },
    }

    return FrameAnalysisBundle(
        config=cfg,
        nodes=nodes,
        members=members,
        combo_solutions=combo_solutions,
        beam_envelopes=beam_envelopes,
        column_envelopes=column_envelopes,
        support_envelopes=support_envelopes,
        max_wind_drift_mm=sol_drift.max_drift_mm,
        drift_limit_mm=drift_limit_mm,
        beam_load_details=beam_load_details,
        combo_applied_loads=combo_applied_loads,
        frame_title=frame_title,
        sls_gravity_solution=sol_sls_grav,
        basic_load_cases=basic_load_cases,
        neck_column_envelopes=neck_column_envelopes,
        tie_beam_envelopes=tie_beam_envelopes,
        foundation_neck_height_m=neck_h_m,
        story_drift_checks=story_drift_checks,
    )