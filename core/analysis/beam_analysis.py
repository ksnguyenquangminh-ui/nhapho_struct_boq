"""Phân tích nội lực khung phẳng 2D theo phương X/Y chuẩn TCVN (Facade tương thích ngược)."""

from __future__ import annotations

from config.load_standards import IMPORTANCE_FACTORS
from config.materials import get_concrete
from core.analysis.frame_solver import FrameMember, FrameNode
from core.analysis.load_transfer import BuildingLoadTransferReport, build_full_load_transfer_report, ensure_layouts_preserving_walls
from core.loads.dead_live_load import SlabLayer
from models.project_model import ProjectInfo, make_column_axis_id
from typing import Any, Dict, List, Tuple
from core.analysis.frame_assembly_helper import _assemble_frame_members_and_loads
from core.analysis.frame_envelopes_helper import _solve_frame_and_build_bundle
from core.analysis.frame_loads_helper import (BeamEnvelope, ColumnEnvelope, FrameAnalysisBundle, FrameBuildConfig, StoryDriftCheck, SupportReactionEnvelope, _merge_member_point_loads, _rebalance_non_negative_nodal, _rect_overlap_area, _split_slab_load_to_beam_and_col)

__all__ = [
    "FrameBuildConfig",
    "BeamEnvelope",
    "ColumnEnvelope",
    "StoryDriftCheck",
    "SupportReactionEnvelope",
    "FrameAnalysisBundle",
    "_rect_overlap_area",
    "_split_slab_load_to_beam_and_col",
    "_rebalance_non_negative_nodal",
    "_merge_member_point_loads",
    "analyze_townhouse_frame",
]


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

    _bm_ba = getattr(info, "basement", None)
    if _bm_ba is not None and bool(getattr(_bm_ba, "enabled", False)):
        neck_h_m = max(1.80, round(float(getattr(_bm_ba, "clear_height_m", 2.40) or 2.40), 3))
    else:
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

    use_ecc_fem = bool(getattr(info, "use_eccentric_fem_coords", False))
    if use_ecc_fem and info.stories:
        from core.geometry.layout_resolver import resolve_column_placement

        eff_x_coords = []
        t1_s_ec = info.stories[0]
        for c_idx, x_val in enumerate(x_coords):
            xl, yl = _col_xy_labels(c_idx)
            ax_c = make_column_axis_id(xl, yl)
            cb_c, ch_c = info.get_column_section_mm(t1_s_ec, ax_c)
            pl_c = resolve_column_placement(info, ax_c, cb_c, ch_c, use_eccentric=True)
            eff_x_coords.append(float(pl_c["x_center_m"] if dir_u == "X" else pl_c["y_center_m"]))
        x_coords = eff_x_coords
        spans = [round(max(0.2, x_coords[i + 1] - x_coords[i]), 4) for i in range(len(x_coords) - 1)]

    def _is_cidx_active(c_idx: int) -> bool:
        if not hasattr(info, "is_column_active"):
            return True
        xl_a, yl_a = _col_xy_labels(c_idx)
        return bool(info.is_column_active(make_column_axis_id(xl_a, yl_a)))

    if has_neck:
        for c_idx, x_val in enumerate(x_coords):
            xl, yl = _col_xy_labels(c_idx)
            col_act = _is_cidx_active(c_idx)
            nodes.append(
                FrameNode(
                    id=nid,
                    x_m=x_val,
                    y_m=round(-neck_h_m, 3),
                    label=f"{make_column_axis_id(xl, yl)}-M",
                    restraints=(True, True, True) if col_act else (False, False, False),
                )
            )
            node_grid[(-1, c_idx)] = nid
            nid += 1

    for s_idx, y_val in enumerate(y_coords):
        for c_idx, x_val in enumerate(x_coords):
            col_act = _is_cidx_active(c_idx)
            is_base = (s_idx == 0) and (not has_neck) and col_act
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

    _sub_nodal_for_env = _assemble_frame_members_and_loads(
        info=info,
        cfg=cfg,
        finishing_layers=finishing_layers,
        dir_u=dir_u,
        perp_dir=perp_dir,
        ax_idx=ax_idx,
        frame_axis_label=frame_axis_label,
        spans=spans,
        perp_spans=perp_spans,
        x_coords=x_coords,
        y_coords=y_coords,
        axis_labels=axis_labels,
        n_perp_axes=n_perp_axes,
        left_perp=left_perp,
        right_perp=right_perp,
        trib_width_m=trib_width_m,
        has_neck=has_neck,
        neck_h_m=neck_h_m,
        gamma_n=gamma_n,
        use_lt_sync=use_lt_sync,
        conc=conc,
        custom_presets=custom_presets,
        balcony_rail_std=balcony_rail_std,
        parapet_h=parapet_h,
        default_beam_sw_std=default_beam_sw_std,
        default_beam_sw_des=default_beam_sw_des,
        _col_xy_labels=_col_xy_labels,
        node_grid=node_grid,
        members=members,
        beam_meta=beam_meta,
        col_meta=col_meta,
        beam_loc_map=beam_loc_map,
        col_canon_sec=col_canon_sec,
        lt_col_map=lt_col_map,
        t1_psi_by_axis=t1_psi_by_axis,
        dp_pts_by_beam=dp_pts_by_beam,
        special_by_story_bay=special_by_story_bay,
        udl_TT=udl_TT,
        udl_HT=udl_HT,
        udl_TT_std=udl_TT_std,
        udl_HT_std=udl_HT_std,
        udl_HT_odd=udl_HT_odd,
        udl_HT_even=udl_HT_even,
        pt_TT=pt_TT,
        pt_HT=pt_HT,
        pt_TT_std=pt_TT_std,
        pt_HT_std=pt_HT_std,
        pt_HT_odd=pt_HT_odd,
        pt_HT_even=pt_HT_even,
        beam_load_details=beam_load_details,
        nodal_TT=nodal_TT,
        nodal_HT=nodal_HT,
        nodal_TT_std=nodal_TT_std,
        nodal_HT_std=nodal_HT_std,
        cantilever_loads=cantilever_loads,
    )

    return _solve_frame_and_build_bundle(
        info=info,
        cfg=cfg,
        lt_report=lt_report,
        dir_u=dir_u,
        wind_dir=wind_dir,
        frame_title=frame_title,
        spans=spans,
        x_coords=x_coords,
        y_coords=y_coords,
        base_level=base_level,
        neck_h_m=neck_h_m,
        gamma_n=gamma_n,
        parapet_h=parapet_h,
        wind_share_ratio=wind_share_ratio,
        _col_xy_labels=_col_xy_labels,
        nodes=nodes,
        members=members,
        node_grid=node_grid,
        node_story_col=node_story_col,
        beam_meta=beam_meta,
        col_meta=col_meta,
        beam_loc_map=beam_loc_map,
        col_canon_sec=col_canon_sec,
        lt_col_map=lt_col_map,
        udl_TT=udl_TT,
        udl_HT=udl_HT,
        udl_TT_std=udl_TT_std,
        udl_HT_std=udl_HT_std,
        pt_TT=pt_TT,
        pt_HT=pt_HT,
        pt_TT_std=pt_TT_std,
        pt_HT_std=pt_HT_std,
        beam_load_details=beam_load_details,
        nodal_TT=nodal_TT,
        nodal_HT=nodal_HT,
        nodal_TT_std=nodal_TT_std,
        nodal_HT_std=nodal_HT_std,
        nodal_WIND_L=nodal_WIND_L,
        nodal_WIND_R=nodal_WIND_R,
        cantilever_loads=cantilever_loads,
        _sub_nodal_for_env=_sub_nodal_for_env,
    )
