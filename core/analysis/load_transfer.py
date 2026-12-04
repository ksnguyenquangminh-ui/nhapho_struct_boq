"""Truyền tải trọng 4 cấp bảo toàn 100% (Sàn -> Dầm -> Cột -> Móng) chuẩn TCVN (Facade tương thích ngược)."""

from __future__ import annotations

from config.load_standards import IMPORTANCE_FACTORS
from config.materials import get_concrete
from core.loads.dead_live_load import SlabLayer
from models.project_model import ProjectInfo, make_column_axis_id
from typing import Any, Dict, List, Set, Tuple
from core.analysis.load_transfer_geometry import (BeamLoadTransferItem, BuildingLoadTransferReport, ColumnBaseLoad, ColumnStoryTransferItem, FoundationTransferItem, SlabLoadTransferItem, _add_flow, _add_src, _distribute_point_to_grid_nodes, _find_supporting_grid_beam, _rect_overlap_area, _split_stairwell_region, build_bay_subpanels, classify_and_split_panel, ensure_layouts_preserving_walls, split_rect_panel_areas)
from core.analysis.load_transfer_rollup import _rollup_columns_and_build_report
from core.analysis.load_transfer_story_pass import _run_story_load_transfer_pass

__all__ = [
    "ColumnBaseLoad",
    "SlabLoadTransferItem",
    "BeamLoadTransferItem",
    "ColumnStoryTransferItem",
    "FoundationTransferItem",
    "BuildingLoadTransferReport",
    "ensure_layouts_preserving_walls",
    "split_rect_panel_areas",
    "classify_and_split_panel",
    "_rect_overlap_area",
    "_split_stairwell_region",
    "build_bay_subpanels",
    "_find_supporting_grid_beam",
    "_add_flow",
    "_add_src",
    "_distribute_point_to_grid_nodes",
    "build_full_load_transfer_report",
    "compute_all_column_base_loads",
]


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
    balcony_railing_kN_m = max(0.0, float(getattr(info, "balcony_railing_kN_m", 0.0) or 0.0))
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

    (
        direct_slab_to_col_std,
        direct_slab_to_col_des,
        raw_beams_tot_std,
        raw_beams_tot_des,
    ) = _run_story_load_transfer_pass(
        info=info,
        finishing_layers=finishing_layers,
        gamma_n=gamma_n,
        grid=grid,
        x_coords=x_coords,
        y_coords=y_coords,
        x_spans=x_spans,
        y_spans=y_spans,
        x_labels=x_labels,
        y_labels=y_labels,
        nx_axes=nx_axes,
        ny_axes=ny_axes,
        axis_pos_type=axis_pos_type,
        balcony_railing_kN_m=balcony_railing_kN_m,
        custom_presets=custom_presets,
        src_std=src_std,
        src_des=src_des,
        flow_std=flow_std,
        flow_des=flow_des,
        slab_items=slab_items,
        beam_items=beam_items,
        special_load_items=special_load_items,
        dp_support_reactions=dp_support_reactions,
        planted_pts_by_story_beam=planted_pts_by_story_beam,
        story_col_delta=story_col_delta,
        direct_slab_to_col_std=direct_slab_to_col_std,
        direct_slab_to_col_des=direct_slab_to_col_des,
        raw_beams_tot_std=raw_beams_tot_std,
        raw_beams_tot_des=raw_beams_tot_des,
    )

    return _rollup_columns_and_build_report(
        info=info,
        finishing_layers=finishing_layers,
        gamma_n=gamma_n,
        use_live_red=use_live_red,
        x_labels=x_labels,
        y_labels=y_labels,
        axis_pos_type=axis_pos_type,
        axis_to_x_label=axis_to_x_label,
        src_std=src_std,
        src_des=src_des,
        flow_std=flow_std,
        flow_des=flow_des,
        slab_items=slab_items,
        beam_items=beam_items,
        special_load_items=special_load_items,
        dp_support_reactions=dp_support_reactions,
        story_col_delta=story_col_delta,
        direct_slab_to_col_std=direct_slab_to_col_std,
        direct_slab_to_col_des=direct_slab_to_col_des,
        raw_beams_tot_std=raw_beams_tot_std,
        raw_beams_tot_des=raw_beams_tot_des,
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
