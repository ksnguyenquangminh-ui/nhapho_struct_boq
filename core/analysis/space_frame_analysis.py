"""Phân tích Khung không gian 3D toàn công trình (6 DOF/nút + Sàn cứng Diaphragm) đồng bộ 100% Bước 1–2."""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Tuple

from config.load_standards import IMPORTANCE_FACTORS, WIND_GAMMA_F
from config.materials import get_concrete
from core.analysis.beam_analysis import (
    BeamEnvelope,
    ColumnEnvelope,
    StoryDriftCheck,
    SupportReactionEnvelope,
    _merge_member_point_loads,
    _rebalance_non_negative_nodal,
)
from core.analysis.building_analysis import FullBuildingAnalysis, analyze_full_building
from core.analysis.load_transfer import (
    BuildingLoadTransferReport,
    build_full_load_transfer_report,
    ensure_layouts_preserving_walls,
)
from core.analysis.space_frame_slab_loads import (
    assemble_3d_live_pattern,
    build_3d_slab_live_panels,
)
from core.analysis.space_frame_solver_3d import (
    FrameMember3D,
    FrameNode3D,
    FrameSolution3D,
    solve_space_frame_3d,
)
from core.loads.dead_live_load import SlabLayer
from core.loads.seismic_load import (
    calc_seismic_loads_by_story,
    calc_seismic_story_masses,
    evaluate_seismic_drift_and_pdelta,
    solve_building_modal_3d,
)
from core.loads.wind_load import calc_semi_basement_wind_load, calc_wind_loads_by_story
from models.project_model import (
    ProjectInfo,
    get_effective_tie_beam_dims,
    make_column_axis_id,
    make_column_full_id,
)


def _scale_pts(pts: List[Tuple[float, float]], factor: float) -> List[Tuple[float, float]]:
    if abs(factor) <= 1e-12 or not pts:
        return []
    return [(float(a), float(p) * factor) for a, p in pts]


def _extract_beam_loads_from_2d(
    res2d: FullBuildingAnalysis,
) -> Tuple[
    Dict[str, float],
    Dict[str, float],
    Dict[str, float],
    Dict[str, float],
    Dict[str, List[Tuple[float, float]]],
    Dict[str, List[Tuple[float, float]]],
    Dict[str, List[Tuple[float, float]]],
    Dict[str, List[Tuple[float, float]]],
    Dict[str, Dict[str, Any]],
]:
    """
    Trích xuất tải UDL và tải tập trung trên từng thanh dầm chính (DC), dầm dọc (DD), đà kiềng (DK)
    từ bộ khung 2D đã đồng bộ Bước 1–2 để bảo toàn nhất quán 100% nguồn tải giữa 2D và 3D.
    """
    udl_tt: Dict[str, float] = {}
    udl_ht: Dict[str, float] = {}
    udl_tt_std: Dict[str, float] = {}
    udl_ht_std: Dict[str, float] = {}
    pt_tt: Dict[str, List[Tuple[float, float]]] = {}
    pt_ht: Dict[str, List[Tuple[float, float]]] = {}
    pt_tt_std: Dict[str, List[Tuple[float, float]]] = {}
    pt_ht_std: Dict[str, List[Tuple[float, float]]] = {}
    beam_meta_map: Dict[str, Dict[str, Any]] = {}

    for b_key, bundle in (res2d.frame_bundles or {}).items():
        blc = bundle.basic_load_cases or {}
        d_tt = (blc.get("TT") or {}).get("udls") or {}
        d_ht = (blc.get("HT") or {}).get("udls") or {}
        d_tts = (blc.get("TT_STD") or {}).get("udls") or {}
        d_hts = (blc.get("HT_STD") or {}).get("udls") or {}

        p_tt = (blc.get("TT") or {}).get("points") or {}
        p_ht = (blc.get("HT") or {}).get("points") or {}
        p_tts = (blc.get("TT_STD") or {}).get("points") or {}
        p_hts = (blc.get("HT_STD") or {}).get("points") or {}

        for bm_env in list(bundle.beam_envelopes or []) + list(bundle.tie_beam_envelopes or []):
            mid = bm_env.member_id
            beam_meta_map[mid] = {
                "story_name": bm_env.story_name,
                "span_m": bm_env.span_m,
                "b_mm": bm_env.b_mm,
                "h_mm": bm_env.h_mm,
                "beam_type": bm_env.beam_type,
                "axis_label": bm_env.axis_label,
                "base_label": bm_env.base_label,
                "active": bm_env.active,
                "dir": bundle.config.direction.upper(),
            }
            if mid in d_tt:
                udl_tt[mid] = float(d_tt[mid])
            if mid in d_ht:
                udl_ht[mid] = float(d_ht[mid])
            if mid in d_tts:
                udl_tt_std[mid] = float(d_tts[mid])
            if mid in d_hts:
                udl_ht_std[mid] = float(d_hts[mid])
            if mid in p_tt:
                pt_tt[mid] = list(p_tt[mid])
            if mid in p_ht:
                pt_ht[mid] = list(p_ht[mid])
            if mid in p_tts:
                pt_tt_std[mid] = list(p_tts[mid])
            if mid in p_hts:
                pt_ht_std[mid] = list(p_hts[mid])

    return udl_tt, udl_ht, udl_tt_std, udl_ht_std, pt_tt, pt_ht, pt_tt_std, pt_ht_std, beam_meta_map


def analyze_full_building_3d(
    info: ProjectInfo,
    finishing_layers: List[SlabLayer] | None = None,
    include_wind: bool = True,
    use_wall_layout: bool = True,
    rigid_diaphragm: bool = True,
    res2d_ref: Optional[FullBuildingAnalysis] = None,
    include_seismic: bool = False,
) -> FullBuildingAnalysis:
    """
    Phân tích toàn bộ hệ kết cấu bằng mô hình FEM Khung không gian 3D (6 bậc tự do/nút):
    - Toàn bộ hệ cột, cổ móng, đà kiềng, dầm chính X, dầm dọc Y liên kết đồng thời trong 1 ma trận độ cứng 3D.
    - Bảo toàn 100% tổng tải đứng công trình theo Báo cáo Truyền tải 4 cấp (Tab 2) — không đếm trùng tải nút giữa phương X & Y.
    - Xét đồng thời uốn 2 phương (Mx, My), lực cắt 2 phương (Vx, Vy), mô-men xoắn thanh dầm (T) và xoắn tổng thể mặt bằng (Rigid Diaphragm).
    - Trả về đúng kiểu FullBuildingAnalysis để truyền thẳng sang Bước 4 (Thiết kế Cốt thép), Bước 5 (BOQ), Bước 6 (Xuất Hồ sơ).
    """
    ensure_layouts_preserving_walls(info)
    conc = get_concrete(info.materials.concrete_grade)
    E_MPa = float(conc.Eb)
    gamma_n = float(IMPORTANCE_FACTORS.get(info.importance_class, 1.0))

    # Tái sử dụng kết quả 2D làm tham chiếu hình học/tải dầm/dầm phụ DP để tránh tính lại dư thừa
    if res2d_ref is None:
        res2d_ref = analyze_full_building(
            info=info,
            finishing_layers=finishing_layers,
            include_wind=include_wind,
            use_wall_layout=use_wall_layout,
            include_seismic=include_seismic,
        )

    lt_report: BuildingLoadTransferReport | None = (
        build_full_load_transfer_report(info, finishing_layers=finishing_layers)
        if use_wall_layout
        else None
    )

    xs = list(info.grid.x_coords_m)
    ys = list(info.grid.y_coords_m)
    x_labels = list(info.grid.x_labels)
    y_labels = list(info.grid.y_labels)
    nx = len(xs)
    ny = len(ys)
    n_stories = len(info.stories)

    _bm_sf = getattr(info, "basement", None)
    _has_bm_sf = bool(_bm_sf is not None and getattr(_bm_sf, "enabled", False))
    _bm_story_sf = ("Bán hầm" if str(getattr(_bm_sf, "mode", "ban_ham") or "ban_ham") == "ban_ham" else "Tầng hầm") if _has_bm_sf else "Cổ móng"
    if _has_bm_sf:
        neck_h = max(1.80, round(float(getattr(_bm_sf, "clear_height_m", 2.40) or 2.40), 3))
    else:
        neck_h = max(0.0, round(float(getattr(info.soil, "foundation_neck_height_m", 0.0) or 0.0), 3))
    has_neck = neck_h > 1e-4

    # Cao độ từng tầng nút: level -1 (đáy cổ móng, nếu có), level 0 (cốt ±0.00), level 1..n_stories (mái)
    level_z: Dict[int, float] = {}
    if has_neck:
        level_z[-1] = -neck_h
    level_z[0] = 0.0
    z_acc = 0.0
    for s_idx, st_cfg in enumerate(info.stories):
        z_acc += float(st_cfg.height_m)
        level_z[s_idx + 1] = round(z_acc, 4)

    base_level = -1 if has_neck else 0
    all_levels = sorted(level_z.keys())

    # 1. Tạo lưới nút 3D
    nodes: List[FrameNode3D] = []
    node_grid: Dict[Tuple[int, int, int], int] = {}  # (level, ix, iy) -> node_id
    nid_counter = 1
    for lvl in all_levels:
        is_base = (lvl == base_level)
        restraints = (True, True, True, True, True, True) if is_base else (False, False, False, False, False, False)
        for iy in range(ny):
            for ix in range(nx):
                ax_lbl = make_column_axis_id(x_labels[ix], y_labels[iy])
                nodes.append(
                    FrameNode3D(
                        id=nid_counter,
                        x_m=float(xs[ix]),
                        y_m=float(ys[iy]),
                        z_m=float(level_z[lvl]),
                        label=f"L{lvl}-{ax_lbl}",
                        level_idx=lvl,
                        restraints=restraints,
                    )
                )
                node_grid[(lvl, ix, iy)] = nid_counter
                nid_counter += 1

    # 2. Trích tải dầm từ bộ 2D (đã đồng bộ 100% ô sàn, tường xây, cầu thang, tải đặc biệt)
    (
        udl_tt,
        udl_ht,
        udl_tt_std,
        udl_ht_std,
        pt_tt,
        pt_ht,
        pt_tt_std,
        pt_ht_std,
        beam_meta_map,
    ) = _extract_beam_loads_from_2d(res2d_ref)

    # 3. Lắp dựng toàn bộ phần tử 3D: Cổ móng, Đà kiềng, Cột tầng, Dầm chính X, Dầm dọc Y
    members: List[FrameMember3D] = []
    member_story_idx: Dict[str, int] = {}
    member_span_idx: Dict[str, int] = {}
    beam_end_nodes: Dict[str, Tuple[int, int]] = {}
    neck_ids: List[str] = []
    tie_ids: List[str] = []
    col_ids: List[str] = []
    beam_ids: List[str] = []

    # 3a. Đợt Cột tầng hầm (CH-...) HOẶC Cổ móng (CM-...) (level -1 -> 0)
    if has_neck and info.stories:
        st0 = info.stories[0]
        for iy in range(ny):
            for ix in range(nx):
                ax = make_column_axis_id(x_labels[ix], y_labels[iy])
                cb, ch = info.get_basement_column_section_mm(ax) if _has_bm_sf else info.get_column_section_mm(st0, ax)
                nk_id = f"CH-{ax}" if _has_bm_sf else f"CM-{ax}"
                members.append(
                    FrameMember3D(
                        id=nk_id,
                        node_i=node_grid[(-1, ix, iy)],
                        node_j=node_grid[(0, ix, iy)],
                        member_type="column",
                        story_name=_bm_story_sf,
                        b_mm=int(cb),
                        h_mm=int(ch),
                        E_MPa=E_MPa,
                        axis_dir="Z",
                    )
                )
                neck_ids.append(nk_id)

    # 3b. Đà kiềng tại cốt ±0.00 (khi có cổ móng và được bật trong 2D)
    if has_neck:
        dk_b, dk_h = get_effective_tie_beam_dims(info)
        # Lấy đúng danh sách đà kiềng có trong res2d_ref để khớp 1-1 mã thanh
        dk_id_set = {tb.member_id for tb in (res2d_ref.all_tie_beam_envelopes or [])}
        # Map theo khung X và Y từ frame_bundles 2D
        added_dk = set()
        for b_key, bundle in (res2d_ref.frame_bundles or {}).items():
            d_u = bundle.config.direction.upper()
            ax_i = int(bundle.config.axis_index)
            for m2d in bundle.members:
                if m2d.member_type == "beam" and m2d.id in dk_id_set and m2d.id not in added_dk:
                    # Suy ra nhịp i -> j theo tọa độ x của node 2D
                    n2d_map = {nn.id: nn for nn in bundle.nodes}
                    ni2 = n2d_map[m2d.node_i]
                    nj2 = n2d_map[m2d.node_j]
                    if d_u == "X":
                        ix1 = min(range(nx), key=lambda k: abs(xs[k] - ni2.x_m))
                        ix2 = min(range(nx), key=lambda k: abs(xs[k] - nj2.x_m))
                        ni3 = node_grid[(0, ix1, ax_i)]
                        nj3 = node_grid[(0, ix2, ax_i)]
                    else:
                        iy1 = min(range(ny), key=lambda k: abs(ys[k] - ni2.x_m))
                        iy2 = min(range(ny), key=lambda k: abs(ys[k] - nj2.x_m))
                        ni3 = node_grid[(0, ax_i, iy1)]
                        nj3 = node_grid[(0, ax_i, iy2)]
                    members.append(
                        FrameMember3D(
                            id=m2d.id,
                            node_i=ni3,
                            node_j=nj3,
                            member_type="beam",
                            story_name=m2d.story_name,
                            b_mm=int(m2d.b_mm),
                            h_mm=int(m2d.h_mm),
                            E_MPa=E_MPa,
                            axis_dir=d_u,
                        )
                    )
                    tie_ids.append(m2d.id)
                    beam_end_nodes[m2d.id] = (ni3, nj3)
                    added_dk.add(m2d.id)

    # 3c. Cột từng tầng (level s -> s+1)
    for s_idx, story in enumerate(info.stories):
        for iy in range(ny):
            for ix in range(nx):
                ax = make_column_axis_id(x_labels[ix], y_labels[iy])
                cb, ch = info.get_column_section_mm(story, ax)
                cid = make_column_full_id(x_labels[ix], y_labels[iy], s_idx)
                members.append(
                    FrameMember3D(
                        id=cid,
                        node_i=node_grid[(s_idx, ix, iy)],
                        node_j=node_grid[(s_idx + 1, ix, iy)],
                        member_type="column",
                        story_name=story.name,
                        b_mm=int(cb),
                        h_mm=int(ch),
                        E_MPa=E_MPa,
                        axis_dir="Z",
                    )
                )
                col_ids.append(cid)
                member_story_idx[cid] = s_idx

    # 3d. Dầm chính (X) & Dầm dọc (Y) trên từng tầng (lấy khớp 1-1 danh sách dầm khung active từ res2d_ref)
    added_beams = set()
    for b_key, bundle in (res2d_ref.frame_bundles or {}).items():
        d_u = bundle.config.direction.upper()
        ax_i = int(bundle.config.axis_index)
        n2d_map = {nn.id: nn for nn in bundle.nodes}
        active_bm_ids = {bm.member_id for bm in (bundle.beam_envelopes or []) if bm.active}
        for m2d in bundle.members:
            if m2d.member_type != "beam" or m2d.id not in active_bm_ids or m2d.id in added_beams:
                continue
            ni2 = n2d_map[m2d.node_i]
            nj2 = n2d_map[m2d.node_j]
            # Tìm level nút theo cao độ y_m của khung 2D
            lvl = min(
                (lv for lv in all_levels if lv >= 1),
                key=lambda lv: abs(level_z[lv] - ni2.y_m),
            )
            if d_u == "X":
                ix1 = min(range(nx), key=lambda k: abs(xs[k] - ni2.x_m))
                ix2 = min(range(nx), key=lambda k: abs(xs[k] - nj2.x_m))
                ni3 = node_grid[(lvl, ix1, ax_i)]
                nj3 = node_grid[(lvl, ix2, ax_i)]
                sp_idx = min(ix1, ix2)
            else:
                iy1 = min(range(ny), key=lambda k: abs(ys[k] - ni2.x_m))
                iy2 = min(range(ny), key=lambda k: abs(ys[k] - nj2.x_m))
                ni3 = node_grid[(lvl, ax_i, iy1)]
                nj3 = node_grid[(lvl, ax_i, iy2)]
                sp_idx = min(iy1, iy2)

            members.append(
                FrameMember3D(
                    id=m2d.id,
                    node_i=ni3,
                    node_j=nj3,
                    member_type="beam",
                    story_name=m2d.story_name,
                    b_mm=int(m2d.b_mm),
                    h_mm=int(m2d.h_mm),
                    E_MPa=E_MPa,
                    axis_dir=d_u,
                )
            )
            beam_ids.append(m2d.id)
            beam_end_nodes[m2d.id] = (ni3, nj3)
            member_story_idx[m2d.id] = lvl - 1
            member_span_idx[m2d.id] = sp_idx
            added_beams.add(m2d.id)

    # 4. Xây dựng mô hình hoạt tải 3D theo từng Ô SÀN (bảo toàn 100% lực thực, không sinh lực nút nhổ âm)
    #    và cân bằng tĩnh tải nút đứng bảo toàn 100% Báo cáo Truyền tải 4 cấp (Tab 2)
    node_by_id = {n.id: n for n in nodes}
    all_beam_ids_3d = list(tie_ids) + list(beam_ids)

    slab_live_panels_3d = build_3d_slab_live_panels(
        info=info,
        members=members,
        nodes=nodes,
        node_grid=node_grid,
        level_z=level_z,
        finishing_layers=finishing_layers,
        lt_report=lt_report,
        gamma_n=gamma_n,
        udl_ht_2d=udl_ht,
        udl_ht_std_2d=udl_ht_std,
        tie_ids=tie_ids,
        has_neck=has_neck,
    )

    # Hoạt tải toàn phần từ tập ô sàn 3D (thay thế hoàn toàn udl_ht/pt_ht quy đổi dư 2D)
    udl_ht, pt_ht, nodal_ht, active_panels_ht_full = assemble_3d_live_pattern(
        slab_live_panels_3d, nodes, all_beam_ids_3d, panel_pred=None, std_mode=False, scale=1.0
    )
    udl_ht_std, pt_ht_std, nodal_ht_std, active_panels_ht_std = assemble_3d_live_pattern(
        slab_live_panels_3d, nodes, all_beam_ids_3d, panel_pred=None, std_mode=True, scale=1.0
    )

    nodal_tt: Dict[int, Tuple[float, float, float, float, float, float]] = {n.id: (0.0, 0.0, 0.0, 0.0, 0.0, 0.0) for n in nodes}
    nodal_tt_std: Dict[int, Tuple[float, float, float, float, float, float]] = {n.id: (0.0, 0.0, 0.0, 0.0, 0.0, 0.0) for n in nodes}

    beam_half_tt: Dict[int, float] = {n.id: 0.0 for n in nodes}
    beam_half_ht: Dict[int, float] = {n.id: 0.0 for n in nodes}
    beam_half_tts: Dict[int, float] = {n.id: 0.0 for n in nodes}
    beam_half_hts: Dict[int, float] = {n.id: 0.0 for n in nodes}

    for m in members:
        if m.member_type != "beam":
            continue
        ni = node_by_id[m.node_i]
        nj = node_by_id[m.node_j]
        L = math.sqrt((nj.x_m - ni.x_m) ** 2 + (nj.y_m - ni.y_m) ** 2 + (nj.z_m - ni.z_m) ** 2)

        def _add_member_end_reactions(w_val: float, pts_list: List[Tuple[float, float]], acc: Dict[int, float]) -> None:
            acc[m.node_i] += 0.5 * w_val * L
            acc[m.node_j] += 0.5 * w_val * L
            for a_m, p_val in pts_list:
                a_c = max(0.0, min(L, float(a_m)))
                b_c = L - a_c
                acc[m.node_i] += p_val * (b_c / max(L, 1e-9))
                acc[m.node_j] += p_val * (a_c / max(L, 1e-9))

        _add_member_end_reactions(udl_tt.get(m.id, 0.0), pt_tt.get(m.id, []), beam_half_tt)
        _add_member_end_reactions(udl_ht.get(m.id, 0.0), pt_ht.get(m.id, []), beam_half_ht)
        _add_member_end_reactions(udl_tt_std.get(m.id, 0.0), pt_tt_std.get(m.id, []), beam_half_tts)
        _add_member_end_reactions(udl_ht_std.get(m.id, 0.0), pt_ht_std.get(m.id, []), beam_half_hts)

    # Bảo toàn theo từng tầng với lt_report (tĩnh tải nút bù phần tự trọng cột + phần ngầm; hoạt tải đã bảo toàn từ ô sàn)
    lt_col_map: Dict[Tuple[int, str], Any] = {}
    t1_psi_by_axis: Dict[str, float] = {}
    if lt_report is not None:
        lt_col_map = {(c.story_index, c.axis_id): c for c in lt_report.column_story_items}
        t1_psi_by_axis = {
            c.axis_id: float(c.psi_n)
            for c in lt_report.column_story_items
            if c.story_index == 0
        }
        sup_lt_by_ax = {r.axis_label: r for r in (res2d_ref.all_support_envelopes or [])}

        dk_carry_to_s0_d: Dict[str, float] = {}
        dk_carry_to_s0_ds: Dict[str, float] = {}

        if has_neck:
            sub_node_ids = [node_grid[(0, ix, iy)] for iy in range(ny) for ix in range(nx)]
            raw_dk_d, raw_dk_ds = [], []
            for iy in range(ny):
                for ix in range(nx):
                    ax = make_column_axis_id(x_labels[ix], y_labels[iy])
                    nid0 = node_grid[(0, ix, iy)]
                    r_ref = sup_lt_by_ax.get(ax)

                    sum_st_d = sum(
                        (lt_col_map[(si, ax)].from_beams_dead_des_kN + lt_col_map[(si, ax)].col_self_des_kN) / max(gamma_n, 1e-6)
                        for si in range(n_stories)
                        if (si, ax) in lt_col_map
                    )
                    sum_st_l = sum(
                        (
                            lt_col_map[(si, ax)].from_beams_live_des_kN
                            * (t1_psi_by_axis.get(ax, 1.0) if (info.use_live_load_reduction and not info.stories[si].is_roof) else 1.0)
                        )
                        / max(gamma_n, 1e-6)
                        for si in range(n_stories)
                        if (si, ax) in lt_col_map
                    )
                    sum_st_ds = sum(
                        lt_col_map[(si, ax)].from_beams_dead_std_kN + lt_col_map[(si, ax)].col_self_std_kN
                        for si in range(n_stories)
                        if (si, ax) in lt_col_map
                    )
                    sum_st_ls = sum(
                        lt_col_map[(si, ax)].from_beams_live_std_kN
                        * (t1_psi_by_axis.get(ax, 1.0) if (info.use_live_load_reduction and not info.stories[si].is_roof) else 1.0)
                        for si in range(n_stories)
                        if (si, ax) in lt_col_map
                    )

                    tot_des_tgt = (r_ref.N_lt_des_kN / max(gamma_n, 1e-6)) if (r_ref is not None and r_ref.N_lt_des_kN > 0.0) else (sum_st_d + sum_st_l)
                    tot_std_tgt = r_ref.N_lt_std_kN if (r_ref is not None and r_ref.N_lt_std_kN > 0.0) else (sum_st_ds + sum_st_ls)

                    extra_des = max(0.0, tot_des_tgt - (sum_st_d + sum_st_l))
                    extra_std = max(0.0, tot_std_tgt - (sum_st_ds + sum_st_ls))

                    # Hoạt tải Sàn Tầng 1 đã đặt trên Đà kiềng (beam_half_ht[nid0]) là một phần của extra_des => tách sạch vào HT, phần còn lại là TT!
                    ht0_d = beam_half_ht[nid0] + (-nodal_ht[nid0][2])
                    ht0_s = beam_half_hts[nid0] + (-nodal_ht_std[nid0][2])
                    rem0_d = extra_des - beam_half_tt[nid0] - ht0_d
                    rem0_ds = extra_std - beam_half_tts[nid0] - ht0_s

                    if rem0_d < 0.0:
                        dk_carry_to_s0_d[ax] = -rem0_d
                        rem0_d = 0.0
                    if rem0_ds < 0.0:
                        dk_carry_to_s0_ds[ax] = -rem0_ds
                        rem0_ds = 0.0

                    raw_dk_d.append(rem0_d)
                    raw_dk_ds.append(rem0_ds)

            for k_i, nid0 in enumerate(sub_node_ids):
                nodal_tt[nid0] = (0.0, 0.0, -raw_dk_d[k_i], 0.0, 0.0, 0.0)
                nodal_tt_std[nid0] = (0.0, 0.0, -raw_dk_ds[k_i], 0.0, 0.0, 0.0)

        for s_idx, story in enumerate(info.stories):
            top_lvl = s_idx + 1
            lvl_nids = [node_grid[(top_lvl, ix, iy)] for iy in range(ny) for ix in range(nx)]
            raw_d, raw_ds = [], []
            for iy in range(ny):
                for ix in range(nx):
                    ax = make_column_axis_id(x_labels[ix], y_labels[iy])
                    nid = node_grid[(top_lvl, ix, iy)]
                    c_lt = lt_col_map.get((s_idx, ax))
                    if c_lt is not None:
                        tgt_d = (c_lt.from_beams_dead_des_kN + c_lt.col_self_des_kN) / max(gamma_n, 1e-6)
                        tgt_ds = c_lt.from_beams_dead_std_kN + c_lt.col_self_std_kN
                    else:
                        tgt_d = tgt_ds = 0.0

                    c_dk_d = dk_carry_to_s0_d.get(ax, 0.0) if s_idx == 0 else 0.0
                    c_dk_ds = dk_carry_to_s0_ds.get(ax, 0.0) if s_idx == 0 else 0.0

                    raw_d.append(tgt_d - beam_half_tt[nid] - c_dk_d)
                    raw_ds.append(tgt_ds - beam_half_tts[nid] - c_dk_ds)

            for k_i, nid in enumerate(lvl_nids):
                nodal_tt[nid] = (0.0, 0.0, -raw_d[k_i], 0.0, 0.0, 0.0)
                nodal_tt_std[nid] = (0.0, 0.0, -raw_ds[k_i], 0.0, 0.0, 0.0)

    # Mô-men công-xôn ban công phần TĨNH TẢI tại nút biên khung Y (phần hoạt tải đã tính trực tiếp theo từng ô ban công 3D)
    for b_key, bundle in (res2d_ref.frame_bundles or {}).items():
        if bundle.config.direction.upper() != "Y":
            continue
        ix = int(bundle.config.axis_index)
        blc = bundle.basic_load_cases or {}
        n_tt_2d = (blc.get("TT") or {}).get("nodal") or {}
        n_tts_2d = (blc.get("TT_STD") or {}).get("nodal") or {}
        for nn in bundle.nodes:
            if nn.y_m <= 1e-4:
                continue
            lvl = min((lv for lv in all_levels if lv >= 1), key=lambda lv: abs(level_z[lv] - nn.y_m))
            iy = min(range(ny), key=lambda k: abs(ys[k] - nn.x_m))
            nid3 = node_grid[(lvl, ix, iy)]
            for src_2d, dst_3d in ((n_tt_2d, nodal_tt), (n_tts_2d, nodal_tt_std)):
                if nn.id in src_2d:
                    mz2 = float(src_2d[nn.id][2])
                    if abs(mz2) > 1e-9:
                        fx, fy, fz, mx, my, mz = dst_3d[nid3]
                        dst_3d[nid3] = (fx, fy, fz, mx + mz2, my, mz)

    # 5. Tải trọng Gió 3D phương X và phương Y (TCVN 2737:2023)
    parapet_h = float(getattr(info, "parapet_height_m", 1.0) or 0.0)
    wind_x_rows = (
        calc_wind_loads_by_story(info, direction="X", gust_factor_Gf=float(info.wind_gf), parapet_height_m=parapet_h)
        if include_wind
        else []
    )
    wind_y_rows = (
        calc_wind_loads_by_story(info, direction="Y", gust_factor_Gf=float(info.wind_gf), parapet_height_m=parapet_h)
        if include_wind
        else []
    )

    # Phân bổ lực gió tổng tầng theo tỷ lệ bề rộng đón gió từng trục (tổng share = 1.0 chính xác)
    def _axis_shares(coords: List[float]) -> List[float]:
        n_c = len(coords)
        if n_c <= 1:
            return [1.0]
        tot = max(coords[-1] - coords[0], 1e-6)
        shares = []
        for idx in range(n_c):
            left = 0.5 * (coords[idx] - coords[idx - 1]) if idx > 0 else 0.0
            right = 0.5 * (coords[idx + 1] - coords[idx]) if idx < n_c - 1 else 0.0
            shares.append((left + right) / tot)
        return shares

    y_shares = _axis_shares(ys)
    x_shares = _axis_shares(xs)

    nodal_wx_pos = {n.id: (0.0, 0.0, 0.0, 0.0, 0.0, 0.0) for n in nodes}
    nodal_wx_neg = {n.id: (0.0, 0.0, 0.0, 0.0, 0.0, 0.0) for n in nodes}
    nodal_wy_pos = {n.id: (0.0, 0.0, 0.0, 0.0, 0.0, 0.0) for n in nodes}
    nodal_wy_neg = {n.id: (0.0, 0.0, 0.0, 0.0, 0.0, 0.0) for n in nodes}
    nodal_wx_sls = {n.id: (0.0, 0.0, 0.0, 0.0, 0.0, 0.0) for n in nodes}
    nodal_wy_sls = {n.id: (0.0, 0.0, 0.0, 0.0, 0.0, 0.0) for n in nodes}

    for s_idx, w_row in enumerate(wind_x_rows):
        lvl = s_idx + 1
        fw_k = float(w_row.force_k_kN)
        fw_d = fw_k * WIND_GAMMA_F
        for iy, sh in enumerate(y_shares):
            n_l = node_grid[(lvl, 0, iy)]
            n_r = node_grid[(lvl, nx - 1, iy)]
            nodal_wx_pos[n_l] = (fw_d * sh, 0.0, 0.0, 0.0, 0.0, 0.0)
            nodal_wx_neg[n_r] = (-fw_d * sh, 0.0, 0.0, 0.0, 0.0, 0.0)
            nodal_wx_sls[n_l] = (fw_k * sh, 0.0, 0.0, 0.0, 0.0, 0.0)

    for s_idx, w_row in enumerate(wind_y_rows):
        lvl = s_idx + 1
        fw_k = float(w_row.force_k_kN)
        fw_d = fw_k * WIND_GAMMA_F
        for ix, sh in enumerate(x_shares):
            n_f = node_grid[(lvl, ix, 0)]
            n_b = node_grid[(lvl, ix, ny - 1)]
            nodal_wy_pos[n_f] = (0.0, fw_d * sh, 0.0, 0.0, 0.0, 0.0)
            nodal_wy_neg[n_b] = (0.0, -fw_d * sh, 0.0, 0.0, 0.0, 0.0)
            nodal_wy_sls[n_f] = (0.0, fw_k * sh, 0.0, 0.0, 0.0, 0.0)

    # 5b. Gió phần nổi Bán hầm tại cốt nắp hầm ±0.00 (level 0)
    if include_wind and has_neck:
        w_bm_x = calc_semi_basement_wind_load(info, direction="X", gust_factor_Gf=float(info.wind_gf), parapet_height_m=parapet_h)
        if w_bm_x is not None:
            fw_k0 = float(w_bm_x.force_k_kN)
            fw_d0 = fw_k0 * WIND_GAMMA_F
            for iy, sh in enumerate(y_shares):
                n_l0 = node_grid[(0, 0, iy)]
                n_r0 = node_grid[(0, nx - 1, iy)]
                nodal_wx_pos[n_l0] = (fw_d0 * sh, 0.0, 0.0, 0.0, 0.0, 0.0)
                nodal_wx_neg[n_r0] = (-fw_d0 * sh, 0.0, 0.0, 0.0, 0.0, 0.0)
                nodal_wx_sls[n_l0] = (fw_k0 * sh, 0.0, 0.0, 0.0, 0.0, 0.0)
        w_bm_y = calc_semi_basement_wind_load(info, direction="Y", gust_factor_Gf=float(info.wind_gf), parapet_height_m=parapet_h)
        if w_bm_y is not None:
            fw_k0 = float(w_bm_y.force_k_kN)
            fw_d0 = fw_k0 * WIND_GAMMA_F
            for ix, sh in enumerate(x_shares):
                n_f0 = node_grid[(0, ix, 0)]
                n_b0 = node_grid[(0, ix, ny - 1)]
                nodal_wy_pos[n_f0] = (0.0, fw_d0 * sh, 0.0, 0.0, 0.0, 0.0)
                nodal_wy_neg[n_b0] = (0.0, -fw_d0 * sh, 0.0, 0.0, 0.0, 0.0)
                nodal_wy_sls[n_f0] = (0.0, fw_k0 * sh, 0.0, 0.0, 0.0, 0.0)

    # 5c. Độ cứng vách chắn đất Tầng hầm / Bán hầm (lò xo ngang tại level 0) & áp lực đất đỉnh vách cân bằng 2 biên
    nodal_springs_3d: Dict[int, Tuple[float, float, float, float, float, float]] = {}
    bm_kx_tot = 0.0
    bm_ky_tot = 0.0
    bm_r_top_kN_m = 0.0
    if _has_bm_sf and has_neck:
        _tw_3d = max(0.20, float(getattr(_bm_sf, "wall_thick_mm", 250) or 250) / 1000.0)
        _ch_3d = max(1.80, float(getattr(_bm_sf, "clear_height_m", 2.40) or 2.40))
        _mode_3d = str(getattr(_bm_sf, "mode", "ban_ham") or "ban_ham")
        _raw_bur_3d = max(0.80, float(getattr(_bm_sf, "buried_depth_m", 1.60) or 1.60))
        _bur_3d = max(_raw_bur_3d, _ch_3d) if _mode_3d == "ham_chim" else min(_raw_bur_3d, _ch_3d)
        _bur_ratio_3d = min(1.0, _bur_3d / _ch_3d)
        _g_3d = (E_MPa * 1000.0) / 2.4
        _wx_len = max(2.0, float(xs[-1] - xs[0]))
        _wy_len = max(2.0, float(ys[-1] - ys[0]))
        # 2 vách biên song song X (dài W) + 2 vách biên song song Y (dài L), hệ số 0.65 kể nứt & cửa ram dốc
        bm_kx_tot = 0.65 * (_g_3d * _tw_3d * (2.0 * _wx_len)) / (1.2 * _ch_3d) * (0.55 + 0.45 * _bur_ratio_3d)
        bm_ky_tot = 0.65 * (_g_3d * _tw_3d * (2.0 * _wy_len)) / (1.2 * _ch_3d) * (0.55 + 0.45 * _bur_ratio_3d)
        _n0_cnt = max(nx * ny, 1)
        _kx_n0 = bm_kx_tot / _n0_cnt
        _ky_n0 = bm_ky_tot / _n0_cnt
        for iy in range(ny):
            for ix in range(nx):
                nodal_springs_3d[node_grid[(0, ix, iy)]] = (_kx_n0, _ky_n0, 0.0, 0.0, 0.0, 0.0)
        # Phản lực ngang đỉnh vách chắn đất (kN/m, gồm cả đất + phụ tải + áp lực nước ngầm đồng bộ basement_design)
        try:
            from core.design.basement_design import _solve_propped_cantilever_wall_piecewise

            _phi_3d = max(10.0, min(42.0, float(getattr(_bm_sf, "soil_phi_deg", 24.0) or 24.0)))
            _ka_3d = math.tan(math.radians(45.0 - 0.5 * _phi_3d)) ** 2
            _k0_3d = max(_ka_3d, 1.0 - math.sin(math.radians(_phi_3d)))
            _ke_3d = max(_ka_3d, 0.85 * _k0_3d)
            _gam_3d = max(15.0, float(getattr(info.soil, "soil_gamma_avg_kN_m3", 18.5) or 18.5))
            _gam_w_3d = 9.81
            _gam_sub_3d = max(8.0, _gam_3d - _gam_w_3d)
            _q_sur_3d = max(0.0, float(getattr(_bm_sf, "surcharge_q_kPa", 10.0) or 10.0))
            _tb_3d = max(0.25, float(getattr(_bm_sf, "bottom_slab_mm", 300) or 300) / 1000.0)
            _bm_zw_3d = float(getattr(_bm_sf, "water_table_depth_m", -1.0))
            _zw_3d = max(0.0, float(getattr(info.soil, "groundwater_depth_m", 3.0) or 3.0)) if _bm_zw_3d < 0.0 else max(0.0, _bm_zw_3d)
            _h_dry_3d = min(_bur_3d, _zw_3d)
            _h_wall_span_3d = _ch_3d + 0.5 * _tb_3d

            _, _, _, _r_top_des_3d = _solve_propped_cantilever_wall_piecewise(
                _h_wall_span_3d,
                _bur_3d,
                _h_dry_3d,
                p_rect_kPa=1.30 * _ke_3d * _q_sur_3d,
                slope_dry_kPa_m=1.15 * _ke_3d * _gam_3d,
                slope_wet_kPa_m=1.15 * _ke_3d * _gam_sub_3d + 1.10 * _gam_w_3d,
            )
            _, _, _, _r_top_std_3d = _solve_propped_cantilever_wall_piecewise(
                _h_wall_span_3d,
                _bur_3d,
                _h_dry_3d,
                p_rect_kPa=_ke_3d * _q_sur_3d,
                slope_dry_kPa_m=_ke_3d * _gam_3d,
                slope_wet_kPa_m=_ke_3d * _gam_sub_3d + _gam_w_3d,
            )
            bm_r_top_kN_m = round(max(0.0, float(_r_top_des_3d)), 2)
            _bm_r_top_std = round(max(0.0, float(_r_top_std_3d)), 2)
            if bm_r_top_kN_m > 0.1 and nx >= 2 and ny >= 2:
                for _dst_map, _r_val in ((nodal_tt, bm_r_top_kN_m), (nodal_tt_std, _bm_r_top_std)):
                    _tot_fx_earth = _r_val * _wy_len
                    _tot_fy_earth = _r_val * _wx_len
                    for iy, sh in enumerate(y_shares):
                        nl0 = node_grid[(0, 0, iy)]
                        nr0 = node_grid[(0, nx - 1, iy)]
                        t_l = _dst_map[nl0]
                        t_r = _dst_map[nr0]
                        _dst_map[nl0] = (t_l[0] + _tot_fx_earth * sh, t_l[1], t_l[2], t_l[3], t_l[4], t_l[5])
                        _dst_map[nr0] = (t_r[0] - _tot_fx_earth * sh, t_r[1], t_r[2], t_r[3], t_r[4], t_r[5])
                    for ix, sh in enumerate(x_shares):
                        nf0 = node_grid[(0, ix, 0)]
                        nb0 = node_grid[(0, ix, ny - 1)]
                        t_f = _dst_map[nf0]
                        t_b = _dst_map[nb0]
                        _dst_map[nf0] = (t_f[0], t_f[1] + _tot_fy_earth * sh, t_f[2], t_f[3], t_f[4], t_f[5])
                        _dst_map[nb0] = (t_b[0], t_b[1] - _tot_fy_earth * sh, t_b[2], t_b[3], t_b[4], t_b[5])
        except Exception:
            bm_r_top_kN_m = 0.0

    # 5d. Lõi vách Thang máy BTCT (vach_btct) đặt tại đúng tâm ô giếng thang (tạo độ cứng ngang + xoắn lệch tâm cứng)
    solve_nodes: List[FrameNode3D] = list(nodes)
    solve_members: List[FrameMember3D] = list(members)
    elev_core_modeled = False
    elev_core_ix_m4 = 0.0
    elev_core_iy_m4 = 0.0
    elev_core_base_nid: Optional[int] = None
    _ev_sf = getattr(info, "elevator", None)
    if (
        _ev_sf is not None
        and bool(getattr(_ev_sf, "enabled", False))
        and str(getattr(_ev_sf, "shaft_type", "khung_btct")) == "vach_btct"
        and n_stories >= 1
    ):
        _ev_ix, _ev_iy = info.get_elevator_bay() if hasattr(info, "get_elevator_bay") else (0, 0)
        if 0 <= _ev_ix < nx - 1 and 0 <= _ev_iy < ny - 1:
            _cx_ev = 0.5 * (xs[_ev_ix] + xs[_ev_ix + 1])
            _cy_ev = 0.5 * (ys[_ev_iy] + ys[_ev_iy + 1])
            _ev_w = max(1.1, float(getattr(_ev_sf, "shaft_w_m", 1.6) or 1.6))
            _ev_l = max(1.1, float(getattr(_ev_sf, "shaft_l_m", 1.6) or 1.6))
            _ev_tw = max(0.14, float(getattr(_ev_sf, "wall_thick_mm", 180) or 180) / 1000.0)
            # Mô-men quán tính hộp vách lõi (giảm 20% mặt mở cửa, hệ số hữu hiệu 0.70)
            elev_core_ix_m4 = round(
                0.70 * 0.80 * (2.0 * (_ev_tw * (_ev_w ** 3) / 12.0) + 2.0 * (_ev_l * _ev_tw * ((0.5 * _ev_w) ** 2))),
                5,
            )
            elev_core_iy_m4 = round(
                0.70 * 0.80 * (2.0 * (_ev_tw * (_ev_l ** 3) / 12.0) + 2.0 * (_ev_w * _ev_tw * ((0.5 * _ev_l) ** 2))),
                5,
            )
            _j_core = round(0.50 * (elev_core_ix_m4 + elev_core_iy_m4), 5)
            _ev_s0 = max(0, min(int(getattr(_ev_sf, "start_story_index", 0) or 0), n_stories - 1))
            _ev_s1 = max(_ev_s0, min(int(getattr(_ev_sf, "end_story_index", n_stories - 1)), n_stories - 1))
            _lv_lo = base_level if (_ev_s0 == 0) else _ev_s0
            _ev_lvls = [lv for lv in all_levels if _lv_lo <= lv <= (_ev_s1 + 1)]
            if len(_ev_lvls) >= 2:
                _ev_node_by_lvl: Dict[int, int] = {}
                _next_nid = max(n.id for n in solve_nodes) + 1
                for _elv in _ev_lvls:
                    _is_ev_base = (_elv == _lv_lo)
                    _ev_rest = (True, True, True, True, True, True) if _is_ev_base else (False, False, False, False, False, False)
                    solve_nodes.append(
                        FrameNode3D(
                            id=_next_nid,
                            x_m=float(_cx_ev),
                            y_m=float(_cy_ev),
                            z_m=float(level_z[_elv]),
                            label=f"EV-CORE-L{_elv}",
                            level_idx=_elv,
                            restraints=_ev_rest,
                        )
                    )
                    _ev_node_by_lvl[_elv] = _next_nid
                    if _is_ev_base:
                        elev_core_base_nid = _next_nid
                    # Khởi tạo ngoại lực nút = 0 cho nút lõi ảo
                    for _nmap in (nodal_tt, nodal_tt_std, nodal_ht, nodal_ht_std, nodal_wx_pos, nodal_wx_neg, nodal_wy_pos, nodal_wy_neg, nodal_wx_sls, nodal_wy_sls):
                        _nmap[_next_nid] = (0.0, 0.0, 0.0, 0.0, 0.0, 0.0)
                    _next_nid += 1

                for _k in range(len(_ev_lvls) - 1):
                    _l_i, _l_j = _ev_lvls[_k], _ev_lvls[_k + 1]
                    solve_members.append(
                        FrameMember3D(
                            id=f"WALL-EV-L{_l_i}",
                            node_i=_ev_node_by_lvl[_l_i],
                            node_j=_ev_node_by_lvl[_l_j],
                            member_type="wall",
                            story_name="Lõi thang máy",
                            b_mm=int(round(_ev_tw * 1000)),
                            h_mm=int(round(max(_ev_w, _ev_l) * 1000)),
                            E_MPa=E_MPa,
                            axis_dir="Z",
                            # A_axial rất nhỏ (1e-5 m²) để không hút tải đứng cột khung, chỉ chịu lực ngang + xoắn lệch tâm
                            custom_props=(1e-5, elev_core_ix_m4, elev_core_iy_m4, _j_core),
                        )
                    )
                elev_core_modeled = True

    # Khi bật Tầng hầm: sàn nắp hầm (level 0) cũng là Sàn cứng Diaphragm truyền lực cắt vào 4 vách chắn biên
    _min_diaph_lvl = 0 if (_has_bm_sf and has_neck) else 1
    diaph_lvls = [lv for lv in all_levels if lv >= _min_diaph_lvl] if rigid_diaphragm else []

    # Dựng sẵn mô hình độ cứng sau nứt (0.5*Ib dầm, 0.7*Ic cột/vách) phục vụ cả Modal 3D lẫn SLS Gió & Động đất
    members_cracked = [
        FrameMember3D(
            id=m.id,
            node_i=m.node_i,
            node_j=m.node_j,
            member_type=m.member_type,
            story_name=m.story_name,
            b_mm=m.b_mm,
            h_mm=m.h_mm,
            E_MPa=m.E_MPa,
            nu=m.nu,
            axis_dir=m.axis_dir,
            iy_scale=0.5 if m.member_type == "beam" else 0.7,
            iz_scale=0.5 if m.member_type == "beam" else 0.7,
            j_scale=0.5 if m.member_type == "beam" else 0.7,
            custom_props=m.custom_props,
            use_timoshenko=bool(getattr(m, "use_timoshenko", False)),
            rigid_i_m=float(getattr(m, "rigid_i_m", 0.0) or 0.0),
            rigid_j_m=float(getattr(m, "rigid_j_m", 0.0) or 0.0),
        )
        for m in solve_members
    ]
    _springs_cracked_3d = (
        {nid: tuple(0.7 * float(v) for v in sp) for nid, sp in nodal_springs_3d.items()}  # type: ignore[misc]
        if nodal_springs_3d
        else None
    )

    # 5d-bis. Áp dụng Biến dạng cắt Timoshenko & Vùng nút cứng (Rigid End-Zones) nếu người dùng bật công tắc
    _en_tim_3d = bool(getattr(info, "enable_timoshenko_rigid_zones", False))
    _rz_3d = max(0.0, min(1.0, float(getattr(info, "rigid_zone_factor", 0.50) or 0.50)))
    if _en_tim_3d:
        _col_x_n: Dict[int, float] = {}
        _col_y_n: Dict[int, float] = {}
        _bm_h_n: Dict[int, float] = {}
        for _m3 in solve_members:
            if _m3.custom_props is not None:
                continue
            if _m3.member_type == "column":
                # Quy ước section_properties 3D: cạnh h_mm dọc phương X, cạnh b_mm dọc phương Y
                _hx_m = float(_m3.h_mm) / 1000.0
                _hy_m = float(_m3.b_mm) / 1000.0
                _col_x_n[_m3.node_i] = max(_col_x_n.get(_m3.node_i, 0.0), _hx_m)
                _col_x_n[_m3.node_j] = max(_col_x_n.get(_m3.node_j, 0.0), _hx_m)
                _col_y_n[_m3.node_i] = max(_col_y_n.get(_m3.node_i, 0.0), _hy_m)
                _col_y_n[_m3.node_j] = max(_col_y_n.get(_m3.node_j, 0.0), _hy_m)
            elif _m3.member_type == "beam":
                _hb_m = float(_m3.h_mm) / 1000.0
                _bm_h_n[_m3.node_i] = max(_bm_h_n.get(_m3.node_i, 0.0), _hb_m)
                _bm_h_n[_m3.node_j] = max(_bm_h_n.get(_m3.node_j, 0.0), _hb_m)
        for _m3 in solve_members:
            if _m3.custom_props is not None:
                continue
            _m3.use_timoshenko = True
            if _m3.member_type == "beam":
                _cmap = _col_x_n if str(_m3.axis_dir).upper() == "X" else _col_y_n
                _m3.rigid_i_m = round(0.5 * _cmap.get(_m3.node_i, 0.0) * _rz_3d, 4)
                _m3.rigid_j_m = round(0.5 * _cmap.get(_m3.node_j, 0.0) * _rz_3d, 4)
            elif _m3.member_type == "column":
                _m3.rigid_i_m = round(0.5 * _bm_h_n.get(_m3.node_i, 0.0) * _rz_3d, 4)
                _m3.rigid_j_m = round(0.5 * _bm_h_n.get(_m3.node_j, 0.0) * _rz_3d, 4)
        # Đồng bộ sang members_cracked để Modal 3D & chuyển vị SLS gió/động đất dùng cùng giả định
        for _mc3, _ms3 in zip(members_cracked, solve_members):
            _mc3.use_timoshenko = _ms3.use_timoshenko
            _mc3.rigid_i_m = _ms3.rigid_i_m
            _mc3.rigid_j_m = _ms3.rigid_j_m

    # 5e. Phân tích Dao động riêng 3D (Modal Eigenvalue) & Tải trọng Động đất TCVN 9386:2012 (khi include_seismic=True)
    modal_3d: Dict[str, Any] = {}
    eq_res_3d_x = None
    eq_res_3d_y = None
    nodal_eqx_pos = {n.id: (0.0, 0.0, 0.0, 0.0, 0.0, 0.0) for n in solve_nodes}
    nodal_eqx_neg = {n.id: (0.0, 0.0, 0.0, 0.0, 0.0, 0.0) for n in solve_nodes}
    nodal_eqy_pos = {n.id: (0.0, 0.0, 0.0, 0.0, 0.0, 0.0) for n in solve_nodes}
    nodal_eqy_neg = {n.id: (0.0, 0.0, 0.0, 0.0, 0.0, 0.0) for n in solve_nodes}
    if include_seismic and n_stories >= 1:
        _mass_rows_3d, _ = calc_seismic_story_masses(info, finishing_layers=finishing_layers, lt_report=lt_report)
        try:
            modal_3d = solve_building_modal_3d(
                solve_nodes=solve_nodes,
                members_cracked=members_cracked,
                node_grid=node_grid,
                info=info,
                mass_rows=_mass_rows_3d,
                diaph_lvls=diaph_lvls,
                nodal_springs=_springs_cracked_3d,
            )
        except Exception:
            modal_3d = {"ok": False, "modes": [], "cm_cr_rows": []}

        eq_res_3d_x = calc_seismic_loads_by_story(
            info, direction="X", finishing_layers=finishing_layers, lt_report=lt_report,
            T1_override_s=(modal_3d.get("T1_X_s") if modal_3d.get("ok") else None),
            mode_shape_override=(modal_3d.get("phi1_X") if modal_3d.get("ok") else None),
        )
        eq_res_3d_y = calc_seismic_loads_by_story(
            info, direction="Y", finishing_layers=finishing_layers, lt_report=lt_report,
            T1_override_s=(modal_3d.get("T1_Y_s") if modal_3d.get("ok") else None),
            mode_shape_override=(modal_3d.get("phi1_Y") if modal_3d.get("ok") else None),
        )

        def _add_eq_tuple(dst: Dict[int, Tuple[float, float, float, float, float, float]], nid: int, dfx: float, dfy: float) -> None:
            cur = dst[nid]
            dst[nid] = (cur[0] + dfx, cur[1] + dfy, cur[2], cur[3], cur[4], cur[5])

        _span_y_tot = max(1.0, float(ys[-1] - ys[0]))
        _span_x_tot = max(1.0, float(xs[-1] - xs[0]))
        _eq_x_rows_all = ([eq_res_3d_x.semi_basement_row] if (eq_res_3d_x.semi_basement_row is not None and has_neck) else []) + list(eq_res_3d_x.story_rows)
        for _er in _eq_x_rows_all:
            _lv = int(_er.level_idx)
            _fe = float(_er.force_kN)
            _mz_acc = float(_er.accidental_torsion_kNm)
            for iy, sh in enumerate(y_shares):
                _add_eq_tuple(nodal_eqx_pos, node_grid[(_lv, 0, iy)], +_fe * sh, 0.0)
                _add_eq_tuple(nodal_eqx_neg, node_grid[(_lv, nx - 1, iy)], -_fe * sh, 0.0)
            # Ngẫu lực xoắn ngẫu nhiên e_ai = ±0.05*L_y đặt cân bằng 2 biên Y (ΣΔFx = 0, ΣMz = Mz_acc)
            if _mz_acc > 1e-4 and ny >= 2:
                _fc_x = _mz_acc / _span_y_tot
                _add_eq_tuple(nodal_eqx_pos, node_grid[(_lv, 0, ny - 1)], +_fc_x, 0.0)
                _add_eq_tuple(nodal_eqx_pos, node_grid[(_lv, 0, 0)], -_fc_x, 0.0)
                _add_eq_tuple(nodal_eqx_neg, node_grid[(_lv, nx - 1, ny - 1)], -_fc_x, 0.0)
                _add_eq_tuple(nodal_eqx_neg, node_grid[(_lv, nx - 1, 0)], +_fc_x, 0.0)

        _eq_y_rows_all = ([eq_res_3d_y.semi_basement_row] if (eq_res_3d_y.semi_basement_row is not None and has_neck) else []) + list(eq_res_3d_y.story_rows)
        for _er in _eq_y_rows_all:
            _lv = int(_er.level_idx)
            _fe = float(_er.force_kN)
            _mz_acc = float(_er.accidental_torsion_kNm)
            for ix, sh in enumerate(x_shares):
                _add_eq_tuple(nodal_eqy_pos, node_grid[(_lv, ix, 0)], 0.0, +_fe * sh)
                _add_eq_tuple(nodal_eqy_neg, node_grid[(_lv, ix, ny - 1)], 0.0, -_fe * sh)
            if _mz_acc > 1e-4 and nx >= 2:
                _fc_y = _mz_acc / _span_x_tot
                _add_eq_tuple(nodal_eqy_pos, node_grid[(_lv, nx - 1, 0)], 0.0, +_fc_y)
                _add_eq_tuple(nodal_eqy_pos, node_grid[(_lv, 0, 0)], 0.0, -_fc_y)
                _add_eq_tuple(nodal_eqy_neg, node_grid[(_lv, nx - 1, ny - 1)], 0.0, -_fc_y)
                _add_eq_tuple(nodal_eqy_neg, node_grid[(_lv, 0, ny - 1)], 0.0, +_fc_y)

    # 6. Giải toàn bộ tổ hợp ULS & SLS trên mô hình 3D (chất hoạt tải chính xác theo Ô SÀN)
    def _combine_nodal(
        f_tt: float,
        f_ht: float,
        f_wx: float = 0.0,
        f_wy: float = 0.0,
        std_mode: bool = False,
        custom_nodal_ht: Optional[Dict[int, Tuple[float, float, float, float, float, float]]] = None,
        f_eqx: float = 0.0,
        f_eqy: float = 0.0,
    ) -> Dict[int, Tuple[float, float, float, float, float, float]]:
        src_tt = nodal_tt_std if std_mode else nodal_tt
        src_ht = custom_nodal_ht if custom_nodal_ht is not None else (nodal_ht_std if std_mode else nodal_ht)
        out_n: Dict[int, Tuple[float, float, float, float, float, float]] = {}
        _z6 = (0.0, 0.0, 0.0, 0.0, 0.0, 0.0)
        for n in solve_nodes:
            nid = n.id
            t = src_tt.get(nid, _z6)
            h = src_ht.get(nid, _z6)
            wx = nodal_wx_pos[nid] if f_wx > 0 else (nodal_wx_neg[nid] if f_wx < 0 else _z6)
            wy = nodal_wy_pos[nid] if f_wy > 0 else (nodal_wy_neg[nid] if f_wy < 0 else _z6)
            ex = nodal_eqx_pos[nid] if f_eqx > 0 else (nodal_eqx_neg[nid] if f_eqx < 0 else _z6)
            ey = nodal_eqy_pos[nid] if f_eqy > 0 else (nodal_eqy_neg[nid] if f_eqy < 0 else _z6)
            ax_w, ay_w = abs(f_wx), abs(f_wy)
            ax_e, ay_e = abs(f_eqx), abs(f_eqy)
            out_n[nid] = tuple(
                f_tt * t[d] + f_ht * h[d] + ax_w * wx[d] + ay_w * wy[d] + ax_e * ex[d] + ay_e * ey[d]
                for d in range(6)
            )  # type: ignore[assignment]
        return out_n

    def _combine_member_loads(
        f_tt: float,
        f_ht: float,
        std_mode: bool = False,
        custom_u_ht: Optional[Dict[str, float]] = None,
        custom_p_ht: Optional[Dict[str, List[Tuple[float, float]]]] = None,
    ):
        s_u_tt = udl_tt_std if std_mode else udl_tt
        s_u_ht = custom_u_ht if custom_u_ht is not None else (udl_ht_std if std_mode else udl_ht)
        s_p_tt = pt_tt_std if std_mode else pt_tt
        s_p_ht = custom_p_ht if custom_p_ht is not None else (pt_ht_std if std_mode else pt_ht)
        out_u: Dict[str, float] = {}
        out_p: Dict[str, List[Tuple[float, float]]] = {}
        for m in members:
            if m.member_type != "beam":
                continue
            out_u[m.id] = f_tt * s_u_tt.get(m.id, 0.0) + f_ht * s_u_ht.get(m.id, 0.0)
            if s_p_tt.get(m.id) or s_p_ht.get(m.id):
                out_p[m.id] = _merge_member_point_loads(s_p_tt.get(m.id, []), f_tt, s_p_ht.get(m.id, []), f_ht)
        return out_u, out_p

    # Các hàm lọc hoạt tải chất theo TỪNG Ô SÀN (s_idx, ix, iy) chuẩn không gian 3D
    nx_spans_g = max(1, len(info.grid.x_spans_m))
    ny_spans_g = max(1, len(info.grid.y_spans_m))
    _pred_bay_odd = lambda p: ((p.ix + p.iy) % 2) == 0
    _pred_bay_even = lambda p: ((p.ix + p.iy) % 2) == 1
    _pred_checker_1 = lambda p: ((p.story_index + p.ix + p.iy) % 2) == 0
    _pred_checker_2 = lambda p: ((p.story_index + p.ix + p.iy) % 2) == 1
    _pred_story_odd = lambda p: (p.story_index % 2) == 0
    _pred_story_even = lambda p: (p.story_index % 2) == 1
    _pred_adj_sup = (
        (lambda p: p.iy in (0, 1))
        if ny_spans_g >= 2
        else (lambda p: p.ix in (0, 1))
    )

    # Dựng trước đúng 7 trường hợp hoạt tải mẫu theo Ô SÀN để dùng CHUNG 1-1 cho cả Sơ đồ 3D & Bộ giải FEM 3D
    live_pattern_cases: Dict[str, Dict[str, Any]] = {}
    for lp_key, lp_lbl, lp_pred in (
        ("HT_CACH_NHIP_LE", "Hoạt tải Ô sàn cách nhịp — Ô lẻ (1, 3, 5...)", _pred_bay_odd),
        ("HT_CACH_NHIP_CHAN", "Hoạt tải Ô sàn cách nhịp — Ô chẵn (2, 4, 6...)", _pred_bay_even),
        ("HT_BAN_CO_1", "Hoạt tải Ô sàn bàn cờ 3D (1) — Đảo pha X-Y-Z", _pred_checker_1),
        ("HT_BAN_CO_2", "Hoạt tải Ô sàn bàn cờ 3D (2) — Đảo pha đối xứng", _pred_checker_2),
        ("HT_CACH_TANG_LE", "Hoạt tải cách tầng — Tầng lẻ (T1, T3, T5...)", _pred_story_odd),
        ("HT_CACH_TANG_CHAN", "Hoạt tải cách tầng — Tầng chẵn (T2, T4, T6...)", _pred_story_even),
        ("HT_KE_GOI", "Hoạt tải 2 ô sàn kề dầm/gối giữa (tối đa M⁻ gối)", _pred_adj_sup),
    ):
        u_p, p_p, n_p, panels_p = assemble_3d_live_pattern(
            slab_live_panels_3d, nodes, all_beam_ids_3d, panel_pred=lp_pred, std_mode=False, scale=1.0
        )
        live_pattern_cases[lp_key] = {
            "label": lp_lbl,
            "udls": u_p,
            "points": p_p,
            "nodal": n_p,
            "active_panels": panels_p,
        }

    combo_defs: List[Tuple[str, float, float, float, float, Optional[str]]] = [
        ("ULS-1", gamma_n, gamma_n, 0.0, 0.0, None),
        ("ULS-1a", gamma_n, gamma_n, 0.0, 0.0, "HT_CACH_NHIP_LE"),
        ("ULS-1b", gamma_n, gamma_n, 0.0, 0.0, "HT_CACH_NHIP_CHAN"),
        ("ULS-1c", gamma_n, gamma_n, 0.0, 0.0, "HT_BAN_CO_1"),
        ("ULS-1d", gamma_n, gamma_n, 0.0, 0.0, "HT_BAN_CO_2"),
        ("ULS-1e", gamma_n, gamma_n, 0.0, 0.0, "HT_CACH_TANG_LE"),
        ("ULS-1f", gamma_n, gamma_n, 0.0, 0.0, "HT_CACH_TANG_CHAN"),
        ("ULS-1g", gamma_n, gamma_n, 0.0, 0.0, "HT_KE_GOI"),
    ]
    if include_wind:
        # Chuẩn hóa tổ hợp tải trọng theo Điều 7.1 & Điều 5.1 TCVN 2737:2023 (đồng nhất 100% với Khung 2D):
        # - ULS-2/3: Hoạt tải chủ đạo (psi_1 = 1.0) + Gió kết hợp (psi_2 = 0.9)
        # - ULS-4/5: Gió chủ đạo (psi_1 = 1.0) + Hoạt tải kết hợp (psi_2 = 0.9)
        # - ULS-6/7: Tĩnh tải có lợi 0.9 * TT_tc (tiêu chuẩn, không nhân gamma_f/gamma_n) + 1.0 * gamma_n * Gió
        combo_defs.extend([
            ("ULS-2X", gamma_n, 1.0 * gamma_n, +0.9 * gamma_n, 0.0, None),
            ("ULS-3X", gamma_n, 1.0 * gamma_n, -0.9 * gamma_n, 0.0, None),
            ("ULS-2Y", gamma_n, 1.0 * gamma_n, 0.0, +0.9 * gamma_n, None),
            ("ULS-3Y", gamma_n, 1.0 * gamma_n, 0.0, -0.9 * gamma_n, None),
            ("ULS-4X", gamma_n, 0.9 * gamma_n, +1.0 * gamma_n, 0.0, None),
            ("ULS-5X", gamma_n, 0.9 * gamma_n, -1.0 * gamma_n, 0.0, None),
            ("ULS-4Y", gamma_n, 0.9 * gamma_n, 0.0, +1.0 * gamma_n, None),
            ("ULS-5Y", gamma_n, 0.9 * gamma_n, 0.0, -1.0 * gamma_n, None),
            ("ULS-6X", 0.9, 0.0, +1.0 * gamma_n, 0.0, None),
            ("ULS-7X", 0.9, 0.0, -1.0 * gamma_n, 0.0, None),
            ("ULS-6Y", 0.9, 0.0, 0.0, +1.0 * gamma_n, None),
            ("ULS-7Y", 0.9, 0.0, 0.0, -1.0 * gamma_n, None),
        ])

    _COMBO_3D_DESC: Dict[str, str] = {
        "ULS-1": "TT + Hoạt tải toàn phần ô sàn (cơ bản)",
        "ULS-1a": "TT + Hoạt tải ô sàn cách nhịp (Ô lẻ 1, 3, 5...)",
        "ULS-1b": "TT + Hoạt tải ô sàn cách nhịp (Ô chẵn 2, 4, 6...)",
        "ULS-1c": "TT + Hoạt tải ô sàn bàn cờ 3D (1) — Đảo pha X-Y-Z",
        "ULS-1d": "TT + Hoạt tải ô sàn bàn cờ 3D (2) — Đảo pha đối xứng",
        "ULS-1e": "TT + Hoạt tải cách tầng (Tầng lẻ T1, T3, T5...)",
        "ULS-1f": "TT + Hoạt tải cách tầng (Tầng chẵn T2, T4, T6...)",
        "ULS-1g": "TT + Hoạt tải 2 ô sàn kề dầm/gối giữa (tối đa M⁻ gối)",
        "ULS-2X": "TT + HT (chủ đạo) + 0.9 Gió (+X) — hông trái sang phải",
        "ULS-3X": "TT + HT (chủ đạo) + 0.9 Gió (-X) — hông phải sang trái",
        "ULS-2Y": "TT + HT (chủ đạo) + 0.9 Gió (+Y) — mặt tiền ra sau",
        "ULS-3Y": "TT + HT (chủ đạo) + 0.9 Gió (-Y) — mặt sau ra trước",
        "ULS-4X": "TT + 0.9 HT + Gió (+X) chủ đạo — hông trái sang phải",
        "ULS-5X": "TT + 0.9 HT + Gió (-X) chủ đạo — hông phải sang trái",
        "ULS-4Y": "TT + 0.9 HT + Gió (+Y) chủ đạo — mặt tiền ra sau",
        "ULS-5Y": "TT + 0.9 HT + Gió (-Y) chủ đạo — mặt sau ra trước",
        "ULS-6X": "0.9 TT_tc + Gió (+X) — kiểm tra nhổ / lật phương X (Đ.5.1 TCVN 2737:2023)",
        "ULS-7X": "0.9 TT_tc + Gió (-X) — kiểm tra nhổ / lật phương X (Đ.5.1 TCVN 2737:2023)",
        "ULS-6Y": "0.9 TT_tc + Gió (+Y) — kiểm tra nhổ / lật phương Y (Đ.5.1 TCVN 2737:2023)",
        "ULS-7Y": "0.9 TT_tc + Gió (-Y) — kiểm tra nhổ / lật phương Y (Đ.5.1 TCVN 2737:2023)",
    }

    combo_solutions: Dict[str, FrameSolution3D] = {}
    combo_member_loads: Dict[str, Tuple[Dict[str, float], Dict[str, List[Tuple[float, float]]]]] = {}
    combo_nodal_loads: Dict[str, Dict[int, Tuple[float, float, float, float, float, float]]] = {}
    combo_table_rows: List[Dict[str, Any]] = []
    for code, f_tt, f_ht, f_wx, f_wy, lp_key in combo_defs:
        # Điều 5.1 TCVN 2737:2023: ULS-6/7 lấy tĩnh tải có lợi = 0.9 * TT_tc (tiêu chuẩn)
        use_fav_dead = code in ("ULS-6X", "ULS-7X", "ULS-6Y", "ULS-7Y")
        if lp_key is not None:
            lp_case = live_pattern_cases[lp_key]
            c_u, c_p = _combine_member_loads(f_tt, f_ht, std_mode=False, custom_u_ht=lp_case["udls"], custom_p_ht=lp_case["points"])
            c_n = _combine_nodal(f_tt, f_ht, f_wx, f_wy, std_mode=False, custom_nodal_ht=lp_case["nodal"])
        else:
            c_u, c_p = _combine_member_loads(f_tt, f_ht, std_mode=use_fav_dead)
            c_n = _combine_nodal(f_tt, f_ht, f_wx, f_wy, std_mode=use_fav_dead)
        sol_c = solve_space_frame_3d(
            nodes=solve_nodes,
            members=solve_members,
            nodal_loads=c_n,
            member_udls=c_u,
            combo_code=code,
            member_point_loads=c_p,
            diaphragm_levels=diaph_lvls,
            nodal_springs=nodal_springs_3d or None,
        )
        combo_solutions[code] = sol_c
        combo_member_loads[code] = (c_u, c_p)
        combo_nodal_loads[code] = c_n
        factors_parts = [f"TT_tc: {f_tt:.2f}" if use_fav_dead else f"TT: {f_tt:.2f}"]
        if abs(f_ht) > 1e-6:
            factors_parts.append(f"{lp_key or 'HT'}: {f_ht:.2f}")
        if abs(f_wx) > 1e-6:
            factors_parts.append(f"Gió X: {f_wx:+.2f}")
        if abs(f_wy) > 1e-6:
            factors_parts.append(f"Gió Y: {f_wy:+.2f}")
        combo_table_rows.append(
            {
                "code": code,
                "limit_state": "TTGH1 (ULS)",
                "description": _COMBO_3D_DESC.get(code, code),
                "factors": ", ".join(factors_parts),
                "total_Rz_kN": round(sol_c.total_base_Rz_kN, 2),
                "total_Rx_kN": round(sol_c.total_base_Rx_kN, 2),
                "total_Ry_kN": round(sol_c.total_base_Ry_kN, 2),
                "max_drift_x_mm": round(sol_c.max_drift_x_mm, 2),
                "max_drift_y_mm": round(sol_c.max_drift_y_mm, 2),
                "eq_err_kN": round(sol_c.equilibrium_err_kN, 4),
            }
        )

    # Hàm dựng bảng lệch tầng 3D (trả thêm chuyển vị lệch tầng trung bình tâm sàn phục vụ P-Delta §4.4.2.2)
    def _build_story_drifts(sol_w: Optional[FrameSolution3D], dir_idx: int) -> Tuple[float, List[StoryDriftCheck], float, List[float]]:
        if sol_w is None:
            return 0.0, [], 1.0, []
        checks: List[StoryDriftCheck] = []
        avg_drifts: List[float] = []
        vals_lvl0 = [abs(sol_w.displacements[node_grid[(0, ix, iy)]][dir_idx]) * 1000.0 for iy in range(ny) for ix in range(nx)]
        prev_u = float(max(vals_lvl0)) if vals_lvl0 else 0.0
        prev_u_avg = float(sum(vals_lvl0) / max(len(vals_lvl0), 1)) if vals_lvl0 else 0.0
        max_top = 0.0
        max_torsion_ratio = 1.0
        for s_idx, st_cfg in enumerate(info.stories):
            lvl = s_idx + 1
            vals = [abs(sol_w.displacements[node_grid[(lvl, ix, iy)]][dir_idx]) * 1000.0 for iy in range(ny) for ix in range(nx)]
            u_avg = float(sum(vals) / max(len(vals), 1))
            u_max = float(max(vals)) if vals else 0.0
            if u_avg > 1e-4:
                max_torsion_ratio = max(max_torsion_ratio, u_max / u_avg)
            du = max(0.0, u_max - prev_u)
            du_avg = max(0.0, u_avg - prev_u_avg)
            avg_drifts.append(round(du_avg, 3))
            lim_st = round((float(st_cfg.height_m) * 1000.0) / 300.0, 2)
            ratio_inv = round((float(st_cfg.height_m) * 1000.0) / max(du, 1e-6), 0) if du > 1e-4 else 99999.0
            checks.append(
                StoryDriftCheck(
                    story_name=st_cfg.name,
                    elevation_m=round(level_z[lvl], 2),
                    story_height_m=float(st_cfg.height_m),
                    ux_top_mm=round(u_max, 2),
                    delta_ux_mm=round(du, 2),
                    limit_mm=lim_st,
                    drift_ratio_inv=ratio_inv,
                    ok=(du <= lim_st + 1e-4),
                )
            )
            prev_u = u_max
            prev_u_avg = u_avg
            max_top = max(max_top, u_max)
        return round(max_top, 2), checks, round(max_torsion_ratio, 3), avg_drifts

    # Kiểm tra trước chuyển vị lệch tầng động đất & P-Delta để nhân khuếch đại 1/(1-θ) vào EQ-1X..4Y (§4.4.2.2)
    eq_sum_3d: Dict[str, Any] = {}
    amp_pd_x, amp_pd_y = 1.0, 1.0
    if include_seismic and eq_res_3d_x is not None and eq_res_3d_y is not None:
        sol_sls_eqx = solve_space_frame_3d(solve_nodes, members_cracked, nodal_eqx_pos, {}, "SLS-EQX", {}, diaph_lvls, nodal_springs=_springs_cracked_3d)
        sol_sls_eqy = solve_space_frame_3d(solve_nodes, members_cracked, nodal_eqy_pos, {}, "SLS-EQY", {}, diaph_lvls, nodal_springs=_springs_cracked_3d)
        _, _dr_eqx, _, _avg_dr_eqx = _build_story_drifts(sol_sls_eqx, 0)
        _, _dr_eqy, _, _avg_dr_eqy = _build_story_drifts(sol_sls_eqy, 1)
        _eq_cfg3 = getattr(info, "seismic", None)
        _nu3 = float(getattr(_eq_cfg3, "drift_nu", 0.50) if _eq_cfg3 else 0.50)
        _lim3 = float(getattr(_eq_cfg3, "drift_limit_ratio", 0.005) if _eq_cfg3 else 0.005)
        chk_eq_x = evaluate_seismic_drift_and_pdelta(
            [s.name for s in info.stories],
            [float(s.height_m) for s in info.stories],
            [d.delta_ux_mm for d in _dr_eqx],
            [r.weight_kN for r in eq_res_3d_x.story_rows],
            [r.story_shear_kN for r in eq_res_3d_x.story_rows],
            q_factor=float(eq_res_3d_x.q_factor),
            nu_factor=_nu3,
            drift_limit_ratio=_lim3,
            pdelta_drifts_mm=_avg_dr_eqx,
        )
        chk_eq_y = evaluate_seismic_drift_and_pdelta(
            [s.name for s in info.stories],
            [float(s.height_m) for s in info.stories],
            [d.delta_ux_mm for d in _dr_eqy],
            [r.weight_kN for r in eq_res_3d_y.story_rows],
            [r.story_shear_kN for r in eq_res_3d_y.story_rows],
            q_factor=float(eq_res_3d_y.q_factor),
            nu_factor=_nu3,
            drift_limit_ratio=_lim3,
            pdelta_drifts_mm=_avg_dr_eqy,
        )
        amp_pd_x = float(chk_eq_x.get("pdelta_amp_factor", 1.0) or 1.0)
        amp_pd_y = float(chk_eq_y.get("pdelta_amp_factor", 1.0) or 1.0)
        eq_sum_3d = {
            "enabled": True,
            "mode": "3D",
            "Fb_X_kN": eq_res_3d_x.base_shear_Fb_kN,
            "Fb_Y_kN": eq_res_3d_y.base_shear_Fb_kN,
            "T1_X_s": eq_res_3d_x.T1_used_s,
            "T1_Y_s": eq_res_3d_y.T1_used_s,
            "T1_source_X": eq_res_3d_x.T1_source,
            "T1_source_Y": eq_res_3d_y.T1_source,
            "Sd_X_g": eq_res_3d_x.Sd_T1_g,
            "Sd_Y_g": eq_res_3d_y.Sd_T1_g,
            "q_factor": eq_res_3d_x.q_factor,
            "pdelta_amp_X": amp_pd_x,
            "pdelta_amp_Y": amp_pd_y,
            "check_X": chk_eq_x,
            "check_Y": chk_eq_y,
            "max_dr_nu_ratio": max(float(chk_eq_x["max_dr_nu_ratio"]), float(chk_eq_y["max_dr_nu_ratio"])),
            "limit_ratio": _lim3,
            "drift_ok": bool(chk_eq_x["drift_ok"]) and bool(chk_eq_y["drift_ok"]),
            "max_theta": max(float(chk_eq_x["max_theta"]), float(chk_eq_y["max_theta"])),
            "pdelta_ok": bool(chk_eq_x["pdelta_ok"]) and bool(chk_eq_y["pdelta_ok"]),
        }

        # Tổ hợp đặc biệt Động đất 3D 2 phương vuông góc (§3.2.4, §4.3.3.5 & khuếch đại P-Δ §4.4.2.2)
        _psi2_3d = float(getattr(getattr(info, "seismic", None), "psi_2", 0.30) or 0.30)
        eq_u_s, eq_p_s = _combine_member_loads(1.0, _psi2_3d, std_mode=True)
        eq_combo_defs = [
            ("EQ-1X", +1.0, +0.3, f"1.0·TT_tc + {_psi2_3d:.2f}·HT_tc + 1.0·ĐĐ(+X) + 0.3·ĐĐ(+Y)"),
            ("EQ-2X", +1.0, -0.3, f"1.0·TT_tc + {_psi2_3d:.2f}·HT_tc + 1.0·ĐĐ(+X) − 0.3·ĐĐ(−Y)"),
            ("EQ-3X", -1.0, +0.3, f"1.0·TT_tc + {_psi2_3d:.2f}·HT_tc − 1.0·ĐĐ(−X) + 0.3·ĐĐ(+Y)"),
            ("EQ-4X", -1.0, -0.3, f"1.0·TT_tc + {_psi2_3d:.2f}·HT_tc − 1.0·ĐĐ(−X) − 0.3·ĐĐ(−Y)"),
            ("EQ-1Y", +0.3, +1.0, f"1.0·TT_tc + {_psi2_3d:.2f}·HT_tc + 0.3·ĐĐ(+X) + 1.0·ĐĐ(+Y)"),
            ("EQ-2Y", -0.3, +1.0, f"1.0·TT_tc + {_psi2_3d:.2f}·HT_tc − 0.3·ĐĐ(−X) + 1.0·ĐĐ(+Y)"),
            ("EQ-3Y", +0.3, -1.0, f"1.0·TT_tc + {_psi2_3d:.2f}·HT_tc + 0.3·ĐĐ(+X) − 1.0·ĐĐ(−Y)"),
            ("EQ-4Y", -0.3, -1.0, f"1.0·TT_tc + {_psi2_3d:.2f}·HT_tc − 0.3·ĐĐ(−X) − 1.0·ĐĐ(−Y)"),
        ]
        for eq_code, f_ex, f_ey, eq_desc in eq_combo_defs:
            f_ex_eff = f_ex * amp_pd_x
            f_ey_eff = f_ey * amp_pd_y
            eq_n_s = _combine_nodal(1.0, _psi2_3d, 0.0, 0.0, std_mode=True, f_eqx=f_ex_eff, f_eqy=f_ey_eff)
            sol_eq = solve_space_frame_3d(
                nodes=solve_nodes,
                members=solve_members,
                nodal_loads=eq_n_s,
                member_udls=eq_u_s,
                combo_code=eq_code,
                member_point_loads=eq_p_s,
                diaphragm_levels=diaph_lvls,
                nodal_springs=nodal_springs_3d or None,
            )
            combo_solutions[eq_code] = sol_eq
            combo_member_loads[eq_code] = (eq_u_s, eq_p_s)
            combo_nodal_loads[eq_code] = eq_n_s
            combo_table_rows.append(
                {
                    "code": eq_code,
                    "limit_state": "ĐẶC BIỆT (TCVN 9386)",
                    "description": eq_desc + (f" [P-Δ ×{amp_pd_x:.2f}/{amp_pd_y:.2f}]" if (amp_pd_x > 1.001 or amp_pd_y > 1.001) else ""),
                    "factors": f"TT_tc: 1.00, HT_tc: {_psi2_3d:.2f}, ĐĐ_X: {f_ex_eff:+.2f}, ĐĐ_Y: {f_ey_eff:+.2f}",
                    "total_Rz_kN": round(sol_eq.total_base_Rz_kN, 2),
                    "total_Rx_kN": round(sol_eq.total_base_Rx_kN, 2),
                    "total_Ry_kN": round(sol_eq.total_base_Ry_kN, 2),
                    "max_drift_x_mm": round(sol_eq.max_drift_x_mm, 2),
                    "max_drift_y_mm": round(sol_eq.max_drift_y_mm, 2),
                    "eq_err_kN": round(sol_eq.equilibrium_err_kN, 4),
                }
            )

    # Tổ hợp SLS tải đứng (cho phản lực tiêu chuẩn N_std)
    sls1_u, sls1_p = _combine_member_loads(1.0, 1.0, std_mode=True)
    sls1_n = _combine_nodal(1.0, 1.0, 0.0, 0.0, std_mode=True)
    sol_sls1 = solve_space_frame_3d(
        solve_nodes, solve_members, sls1_n, sls1_u, "SLS-1", sls1_p, diaph_lvls, nodal_springs=nodal_springs_3d or None
    )

    sol_sls_wx = (
        solve_space_frame_3d(solve_nodes, members_cracked, nodal_wx_sls, {}, "SLS-WX", {}, diaph_lvls, nodal_springs=_springs_cracked_3d)
        if include_wind
        else None
    )
    sol_sls_wy = (
        solve_space_frame_3d(solve_nodes, members_cracked, nodal_wy_sls, {}, "SLS-WY", {}, diaph_lvls, nodal_springs=_springs_cracked_3d)
        if include_wind
        else None
    )

    # SLS-3 (TT_std + Gió tiêu chuẩn) để trích Mx_std, My_std cho móng đơn
    sls3_sols: List[FrameSolution3D] = []
    if include_wind:
        tt_u_s, tt_p_s = _combine_member_loads(1.0, 0.0, std_mode=True)
        for code_s, w_src, sgn in (("SLS-3XP", nodal_wx_sls, +1.0), ("SLS-3XN", nodal_wx_sls, -1.0), ("SLS-3YP", nodal_wy_sls, +1.0), ("SLS-3YN", nodal_wy_sls, -1.0)):
            n_s3 = {
                n.id: tuple(nodal_tt_std.get(n.id, (0.0,) * 6)[d] + sgn * w_src.get(n.id, (0.0,) * 6)[d] for d in range(6))  # type: ignore[misc]
                for n in solve_nodes
            }
            sls3_sols.append(solve_space_frame_3d(solve_nodes, solve_members, n_s3, tt_u_s, code_s, tt_p_s, diaph_lvls, nodal_springs=nodal_springs_3d or None))

    # 7. Kiểm tra chuyển vị đỉnh & tỷ số xoắn mặt bằng (torsional irregularity delta_max / delta_avg)
    _above_g_3d = float(info.get_basement_above_ground_m()) if hasattr(info, "get_basement_above_ground_m") else 0.0
    drift_limit_mm = round(((info.total_height_m + _above_g_3d) * 1000.0) / 500.0, 2)

    max_drift_x_3d, story_drift_x_3d, torsion_ratio_x, _ = _build_story_drifts(sol_sls_wx, 0)
    max_drift_y_3d, story_drift_y_3d, torsion_ratio_y, _ = _build_story_drifts(sol_sls_wy, 1)

    # 7b. Phân tích Phổ phản ứng đa Mode RSA (CQC / SRSS) & Ổn định Chống lật/Chống trượt tổng thể (khi bật công tắc)
    rsa_3d: Dict[str, Any] = {}
    _en_rsa_3d = bool(include_seismic and getattr(info, "enable_seismic_rsa_cqc", False))
    if _en_rsa_3d and modal_3d.get("ok") and eq_res_3d_x is not None and eq_res_3d_y is not None:
        from core.analysis.advanced_fem_mechanics import solve_seismic_rsa_3d

        rsa_3d = solve_seismic_rsa_3d(
            info=info,
            solve_nodes=solve_nodes,
            solve_members=solve_members,
            node_grid=node_grid,
            diaph_lvls=diaph_lvls,
            nodal_springs=nodal_springs_3d or None,
            modal_3d=modal_3d,
            mass_rows=_mass_rows_3d,
            eq_res_x=eq_res_3d_x,
            eq_res_y=eq_res_3d_y,
            x_shares=x_shares,
            y_shares=y_shares,
            rule=str(getattr(info, "rsa_combination_rule", "CQC") or "CQC"),
            zeta=float(getattr(info, "rsa_damping_ratio", 0.05) or 0.05),
        )

    stability_3d: Dict[str, Any] = {}
    if bool(getattr(info, "enable_global_stability_check", False)):
        from core.analysis.advanced_fem_mechanics import evaluate_global_stability

        stability_3d = evaluate_global_stability(
            info=info,
            finishing_layers=finishing_layers,
            lt_report=lt_report,
            include_wind=bool(include_wind),
            include_seismic=bool(include_seismic),
            eq_res_x=eq_res_3d_x,
            eq_res_y=eq_res_3d_y,
        )

    # Giải thêm tổ hợp trọng lực động đất thuần G_k + psi_2*Q_k (khi bật RSA để cộng ±E_RSA vào bao nội lực)
    sol_eq_grav_3d = None
    if rsa_3d.get("ok"):
        _psi2_r = float(getattr(getattr(info, "seismic", None), "psi_2", 0.30) or 0.30)
        _u_eg, _p_eg = _combine_member_loads(1.0, _psi2_r, std_mode=True)
        _n_eg = _combine_nodal(1.0, _psi2_r, 0.0, 0.0, std_mode=True)
        sol_eq_grav_3d = solve_space_frame_3d(
            solve_nodes, solve_members, _n_eg, _u_eg, "EQ-GRAV", _p_eg, diaph_lvls, nodal_springs=nodal_springs_3d or None
        )

    # 8. Tổng hợp Envelopes Dầm, Đà kiềng, Cột, Cổ móng & Phản lực Móng (tương thích 100% FullBuildingAnalysis)
    beam_torsion_map: Dict[str, float] = {}

    def _build_beam_env(mid: str) -> BeamEnvelope:
        meta = beam_meta_map.get(mid, {})
        m_left_neg = 0.0
        m_right_neg = 0.0
        m_left_pos = 0.0
        m_right_pos = 0.0
        m_mid_pos = 0.0
        v_max = 0.0
        t_max = 0.0
        gov_combo = "ULS-1"
        gov_m_abs = -1.0
        span_m = float(meta.get("span_m", 0.0))

        for code, sol in combo_solutions.items():
            mf = sol.member_forces[mid]
            span_m = mf.length_m
            if mf.M_left_kNm < 0.0:
                m_left_neg = max(m_left_neg, abs(mf.M_left_kNm))
            else:
                m_left_pos = max(m_left_pos, mf.M_left_kNm)
            if mf.M_right_kNm < 0.0:
                m_right_neg = max(m_right_neg, abs(mf.M_right_kNm))
            else:
                m_right_pos = max(m_right_pos, mf.M_right_kNm)
            m_mid_pos = max(m_mid_pos, mf.M_mid_max_kNm)
            v_max = max(v_max, mf.V_max_abs_kN)
            t_max = max(t_max, abs(mf.T_kNm))
            if mf.M_max_abs_kNm > gov_m_abs:
                gov_m_abs = mf.M_max_abs_kNm
                gov_combo = code

        # Hợp nhất đáp ứng Phổ phản ứng đa mode RSA (G_k + psi_2*Q_k ± E_RSA) khi người dùng bật RSA-CQC/SRSS
        if sol_eq_grav_3d is not None and mid in (rsa_3d.get("beam_rsa_forces") or {}):
            _gf = sol_eq_grav_3d.member_forces[mid]
            _rf = rsa_3d["beam_rsa_forces"][mid]
            for _sgn in (1.0, -1.0):
                _ml_c = _gf.M_left_kNm + _sgn * _rf["M_left_eq"]
                _mr_c = _gf.M_right_kNm + _sgn * _rf["M_right_eq"]
                if _ml_c < 0.0:
                    m_left_neg = max(m_left_neg, abs(_ml_c))
                else:
                    m_left_pos = max(m_left_pos, _ml_c)
                if _mr_c < 0.0:
                    m_right_neg = max(m_right_neg, abs(_mr_c))
                else:
                    m_right_pos = max(m_right_pos, _mr_c)
            v_max = max(v_max, _gf.V_max_abs_kN + _rf["V_eq"])
            t_max = max(t_max, abs(_gf.T_kNm) + _rf["T_eq"])
            if max(m_left_neg, m_right_neg, m_left_pos, m_right_pos) > gov_m_abs + 1e-3:
                gov_combo = f"RSA-{rsa_3d.get('rule', 'CQC')}"

        beam_torsion_map[mid] = round(t_max, 3)
        return BeamEnvelope(
            member_id=mid,
            story_name=str(meta.get("story_name", "")),
            span_m=round(span_m, 3),
            b_mm=int(meta.get("b_mm", 200)),
            h_mm=int(meta.get("h_mm", 400)),
            M_left_neg_kNm=round(m_left_neg, 2),
            M_right_neg_kNm=round(m_right_neg, 2),
            M_mid_pos_kNm=round(m_mid_pos, 2),
            V_max_kN=round(v_max, 2),
            governing_combo=f"{gov_combo} (3D)",
            beam_type=str(meta.get("beam_type", "Dầm chính")),
            axis_label=str(meta.get("axis_label", "")),
            base_label=str(meta.get("base_label", "")),
            active=True,
            M_left_pos_kNm=round(m_left_pos, 2),
            M_right_pos_kNm=round(m_right_pos, 2),
            T_max_kNm=round(t_max, 3),
        )

    all_beams_3d: List[BeamEnvelope] = [_build_beam_env(mid) for mid in beam_ids]
    # Giữ nguyên Dầm phụ (DP) từ giải đồng bộ 2D (vì DP là dầm phụ nội ô không thay đổi sơ đồ gối đỡ)
    for dp_env in res2d_ref.all_beam_envelopes:
        if dp_env.beam_type == "Dầm phụ":
            all_beams_3d.append(dp_env)

    story_rank = {s.name: idx for idx, s in enumerate(info.stories)}
    type_rank = {"Dầm chính": 0, "Dầm dọc": 1, "Dầm phụ": 2}
    all_beams_3d.sort(key=lambda b: (story_rank.get(b.story_name, 99), type_rank.get(b.beam_type, 9), b.member_id))

    all_tie_beams_3d: List[BeamEnvelope] = sorted((_build_beam_env(mid) for mid in tie_ids), key=lambda b: b.member_id)

    # Cột & Cổ móng 3D
    col_ref_map = {c.member_id: c for c in (res2d_ref.all_column_envelopes or [])}
    neck_ref_map = {c.member_id: c for c in (res2d_ref.all_neck_column_envelopes or [])}

    def _build_col_env(cid: str, ref_map: Dict[str, ColumnEnvelope]) -> ColumnEnvelope:
        m_obj = next(m for m in members if m.id == cid)
        ref_c = ref_map.get(cid)
        ax_lbl = ref_c.axis_label if ref_c is not None else node_by_id[m_obj.node_i].label.split("-", 1)[-1]
        n_lt = ref_c.N_lt_kN if ref_c is not None else 0.0

        n_max = -1e12
        m_corr_nmax = 0.0
        n_min = 1e12
        m_corr_nmin = 0.0
        mx_max = -1.0
        n_corr_mx = 0.0
        my_max = -1.0
        n_corr_my = 0.0
        m_max_any = -1.0
        n_corr_mmax = 0.0
        vx_max = 0.0
        vy_max = 0.0
        gov_combo = "ULS-1"

        for code, sol in combo_solutions.items():
            mf = sol.member_forces[cid]
            n_val = mf.N_max_comp_kN
            mx_v = mf.Mx_col_max_kNm
            my_v = mf.My_col_max_kNm
            m_any = max(mx_v, my_v)
            if n_val > n_max:
                n_max = n_val
                m_corr_nmax = m_any
            if n_val < n_min:
                n_min = n_val
                m_corr_nmin = m_any
            if mx_v > mx_max:
                mx_max = mx_v
                n_corr_mx = n_val
            if my_v > my_max:
                my_max = my_v
                n_corr_my = n_val
            if m_any > m_max_any:
                m_max_any = m_any
                n_corr_mmax = n_val
                gov_combo = code
            vx_max = max(vx_max, mf.Vx_col_max_kN)
            vy_max = max(vy_max, mf.Vy_col_max_kN)

        # Hợp nhất đáp ứng Phổ phản ứng đa mode RSA (G_k + psi_2*Q_k ± E_RSA) cho cột khi bật RSA-CQC/SRSS
        if sol_eq_grav_3d is not None and cid in (rsa_3d.get("col_rsa_forces") or {}):
            _cg = sol_eq_grav_3d.member_forces[cid]
            _cr = rsa_3d["col_rsa_forces"][cid]
            _n_hi = _cg.N_max_comp_kN + _cr["N_eq"]
            _n_lo = _cg.N_max_comp_kN - _cr["N_eq"]
            _mx_r = _cg.Mx_col_max_kNm + _cr["Mx_eq"]
            _my_r = _cg.My_col_max_kNm + _cr["My_eq"]
            _m_any_r = max(_mx_r, _my_r)
            if _n_hi > n_max:
                n_max = _n_hi
                m_corr_nmax = _m_any_r
            if _n_lo < n_min:
                n_min = _n_lo
                m_corr_nmin = _m_any_r
            if _mx_r > mx_max:
                mx_max = _mx_r
                n_corr_mx = _n_hi
            if _my_r > my_max:
                my_max = _my_r
                n_corr_my = _n_hi
            if _m_any_r > m_max_any:
                m_max_any = _m_any_r
                n_corr_mmax = _n_hi
                gov_combo = f"RSA-{rsa_3d.get('rule', 'CQC')}"
            vx_max = max(vx_max, _cg.Vx_col_max_kN + _cr["Vx_eq"])
            vy_max = max(vy_max, _cg.Vy_col_max_kN + _cr["Vy_eq"])

        return ColumnEnvelope(
            member_id=cid,
            axis_label=ax_lbl,
            story_name=m_obj.story_name,
            height_m=round(combo_solutions["ULS-1"].member_forces[cid].length_m, 3),
            b_mm=int(m_obj.b_mm),
            h_mm=int(m_obj.h_mm),
            N_max_kN=round(max(0.0, n_max), 2),
            M_corr_Nmax_kNm=round(m_corr_nmax, 2),
            M_max_kNm=round(max(0.0, m_max_any), 2),
            N_corr_Mmax_kN=round(n_corr_mmax, 2),
            V_max_kN=round(max(vx_max, vy_max), 2),
            governing_combo=f"{gov_combo} (3D)",
            Mx_max_kNm=round(max(0.0, mx_max), 2),
            My_max_kNm=round(max(0.0, my_max), 2),
            N_corr_Mx_kN=round(n_corr_mx, 2),
            N_corr_My_kN=round(n_corr_my, 2),
            Vx_max_kN=round(vx_max, 2),
            Vy_max_kN=round(vy_max, 2),
            N_lt_kN=round(n_lt, 2),
            N_min_kN=round(n_min, 2),
            M_corr_Nmin_kNm=round(m_corr_nmin, 2),
        )

    all_cols_3d = [_build_col_env(cid, col_ref_map) for cid in col_ids]
    all_cols_3d.sort(key=lambda c: (story_rank.get(c.story_name, 99), c.axis_label))
    all_necks_3d = sorted((_build_col_env(cid, neck_ref_map) for cid in neck_ids), key=lambda c: c.axis_label)

    # Phản lực đáy móng 3D
    sup_ref_map = {r.axis_label: r for r in (res2d_ref.all_support_envelopes or [])}
    all_sups_3d: List[SupportReactionEnvelope] = []
    for iy in range(ny):
        for ix in range(nx):
            ax = make_column_axis_id(x_labels[ix], y_labels[iy])
            nid_b = node_grid[(base_level, ix, iy)]
            ref_r = sup_ref_map.get(ax)

            n_max = -1e12
            n_min = 1e12
            mx_max = 0.0
            my_max = 0.0
            hx_max = 0.0
            hy_max = 0.0
            gov_c = "ULS-1"

            for code, sol in combo_solutions.items():
                rx, ry, rz, rm_x, rm_y, _ = sol.reactions[nid_b]
                # Phản lực đứng Rz > 0 hướng lên chống tải nén -> N_nén = Rz
                if rz > n_max:
                    n_max = rz
                    gov_c = code
                if rz < n_min:
                    n_min = rz
                # Mô-men uốn trong mặt phẳng X là quanh trục Y (rm_y); trong mặt phẳng Y là quanh trục X (rm_x)
                mx_max = max(mx_max, abs(rm_y))
                my_max = max(my_max, abs(rm_x))
                hx_max = max(hx_max, abs(rx))
                hy_max = max(hy_max, abs(ry))

            n_std = float(sol_sls1.reactions[nid_b][2])
            mx_std = max((abs(s.reactions[nid_b][4]) for s in [sol_sls1] + sls3_sols), default=0.0)
            my_std = max((abs(s.reactions[nid_b][3]) for s in [sol_sls1] + sls3_sols), default=0.0)

            all_sups_3d.append(
                SupportReactionEnvelope(
                    node_id=nid_b,
                    axis_label=ax,
                    N_max_kN=round(n_max, 2),
                    M_max_kNm=round(max(mx_max, my_max), 2),
                    H_max_kN=round(max(hx_max, hy_max), 2),
                    governing_combo=f"{gov_c} (3D)",
                    N_std_kN=round(n_std, 2),
                    Mx_max_kNm=round(mx_max, 2),
                    My_max_kNm=round(my_max, 2),
                    Hx_max_kN=round(hx_max, 2),
                    Hy_max_kN=round(hy_max, 2),
                    Mx_std_kNm=round(mx_std, 2),
                    My_std_kNm=round(my_std, 2),
                    N_lt_std_kN=ref_r.N_lt_std_kN if ref_r is not None else round(n_std, 2),
                    N_lt_des_kN=ref_r.N_lt_des_kN if ref_r is not None else round(n_max, 2),
                    N_min_kN=round(n_min, 2),
                )
            )
    all_sups_3d.sort(key=lambda r: r.axis_label)

    # Đối chiếu bảo toàn tổng phản lực đáy 3D vs Truyền tải Tab 2
    tot_lt_des = round(lt_report.total_at_t1_cols_des_kN, 2) if lt_report is not None else res2d_ref.total_lt_base_N_des_kN
    tot_3d_uls1 = round(combo_solutions["ULS-1"].total_base_Rz_kN, 2)
    diff_pct = (
        round(abs(tot_3d_uls1 - tot_lt_des) / max(tot_lt_des, 1e-6) * 100.0, 3)
        if tot_lt_des > 0.0
        else 0.0
    )

    max_eq_err = round(max((s.equilibrium_err_kN for s in combo_solutions.values()), default=0.0), 4)
    max_beam_T = round(max(beam_torsion_map.values(), default=0.0), 3)

    counts = dict(res2d_ref.summary_counts)
    counts["n_nodes_3d"] = len(nodes)
    counts["n_members_3d"] = len(members)
    counts["n_dofs_3d"] = 6 * len(nodes)
    counts["n_combos_3d"] = len(combo_solutions)

    space_summary = {
        "rigid_diaphragm": bool(rigid_diaphragm),
        "n_nodes": len(nodes),
        "n_members": len(members),
        "n_dofs": 6 * len(nodes),
        "n_combos": len(combo_solutions),
        "max_equilibrium_err_kN": max_eq_err,
        "total_base_Rz_uls1_kN": tot_3d_uls1,
        "torsion_ratio_x": torsion_ratio_x,
        "torsion_ratio_y": torsion_ratio_y,
        "max_beam_torsion_kNm": max_beam_T,
        "base_shear_wx_kN": round(abs(combo_solutions["ULS-4X"].total_base_Rx_kN), 2) if "ULS-4X" in combo_solutions else 0.0,
        "base_shear_wy_kN": round(abs(combo_solutions["ULS-4Y"].total_base_Ry_kN), 2) if "ULS-4Y" in combo_solutions else 0.0,
        "combo_codes": list(combo_solutions.keys()),
        "basement_wall_springs_kx_kN_m": round(bm_kx_tot, 1),
        "basement_wall_springs_ky_kN_m": round(bm_ky_tot, 1),
        "basement_R_top_earth_kN_m": round(bm_r_top_kN_m, 2),
        "elevator_core_modeled": bool(elev_core_modeled),
        "elevator_core_Ix_m4": elev_core_ix_m4,
        "elevator_core_Iy_m4": elev_core_iy_m4,
        "include_seismic": bool(include_seismic),
        "modal_T1_s": float(modal_3d.get("T1_s", 0.0)) if modal_3d else 0.0,
        "seismic_Fb_X_kN": float(eq_sum_3d.get("Fb_X_kN", 0.0)) if eq_sum_3d else 0.0,
        "seismic_Fb_Y_kN": float(eq_sum_3d.get("Fb_Y_kN", 0.0)) if eq_sum_3d else 0.0,
        "timoshenko_rigid_zones": bool(_en_tim_3d),
        "rigid_zone_factor": _rz_3d if _en_tim_3d else 0.0,
        "rsa_enabled": bool(rsa_3d.get("ok")),
        "stability_enabled": bool(stability_3d.get("enabled")),
    }

    # Bổ sung các tổ hợp SLS vào bảng tổ hợp 3D & tập nghiệm trực quan
    all_visual_solutions: Dict[str, FrameSolution3D] = dict(combo_solutions)
    all_visual_solutions["SLS-1"] = sol_sls1
    combo_member_loads["SLS-1"] = (sls1_u, sls1_p)
    combo_nodal_loads["SLS-1"] = sls1_n
    combo_table_rows.append(
        {
            "code": "SLS-1",
            "limit_state": "TTGH2 (SLS)",
            "description": "TT_tc + HT_tc (phản lực tiêu chuẩn nền móng)",
            "factors": "TT_tc: 1.00, HT_tc: 1.00",
            "total_Rz_kN": round(sol_sls1.total_base_Rz_kN, 2),
            "total_Rx_kN": round(sol_sls1.total_base_Rx_kN, 2),
            "total_Ry_kN": round(sol_sls1.total_base_Ry_kN, 2),
            "max_drift_x_mm": round(sol_sls1.max_drift_x_mm, 2),
            "max_drift_y_mm": round(sol_sls1.max_drift_y_mm, 2),
            "eq_err_kN": round(sol_sls1.equilibrium_err_kN, 4),
        }
    )
    if sol_sls_wx is not None:
        all_visual_solutions["SLS-WX"] = sol_sls_wx
        combo_member_loads["SLS-WX"] = ({}, {})
        combo_nodal_loads["SLS-WX"] = nodal_wx_sls
        combo_table_rows.append(
            {
                "code": "SLS-WX",
                "limit_state": "TTGH2 (SLS)",
                "description": "Gió tiêu chuẩn (+X) — độ cứng nứt 0.5·Ib / 0.7·Ic (kiểm tra H/500)",
                "factors": "Gió_tc (+X): 1.00",
                "total_Rz_kN": round(sol_sls_wx.total_base_Rz_kN, 2),
                "total_Rx_kN": round(sol_sls_wx.total_base_Rx_kN, 2),
                "total_Ry_kN": round(sol_sls_wx.total_base_Ry_kN, 2),
                "max_drift_x_mm": round(sol_sls_wx.max_drift_x_mm, 2),
                "max_drift_y_mm": round(sol_sls_wx.max_drift_y_mm, 2),
                "eq_err_kN": round(sol_sls_wx.equilibrium_err_kN, 4),
            }
        )
    if sol_sls_wy is not None:
        all_visual_solutions["SLS-WY"] = sol_sls_wy
        combo_member_loads["SLS-WY"] = ({}, {})
        combo_nodal_loads["SLS-WY"] = nodal_wy_sls
        combo_table_rows.append(
            {
                "code": "SLS-WY",
                "limit_state": "TTGH2 (SLS)",
                "description": "Gió tiêu chuẩn (+Y) — độ cứng nứt 0.5·Ib / 0.7·Ic (kiểm tra H/500)",
                "factors": "Gió_tc (+Y): 1.00",
                "total_Rz_kN": round(sol_sls_wy.total_base_Rz_kN, 2),
                "total_Rx_kN": round(sol_sls_wy.total_base_Rx_kN, 2),
                "total_Ry_kN": round(sol_sls_wy.total_base_Ry_kN, 2),
                "max_drift_x_mm": round(sol_sls_wy.max_drift_x_mm, 2),
                "max_drift_y_mm": round(sol_sls_wy.max_drift_y_mm, 2),
                "eq_err_kN": round(sol_sls_wy.equilibrium_err_kN, 4),
            }
        )

    # Bộ trường hợp tải cơ bản 3D cho Sơ đồ Truyền tải 3D (đồng bộ 100% 1-1 với bộ giải FEM 3D)
    uls1_u, uls1_p = combo_member_loads["ULS-1"]
    uls1_n = _combine_nodal(gamma_n, gamma_n, 0.0, 0.0, std_mode=False)

    basic_load_cases_3d: Dict[str, Dict[str, Any]] = {
        "TT": {"label": "Tĩnh tải tính toán (TT)", "udls": dict(udl_tt), "points": dict(pt_tt), "nodal": dict(nodal_tt), "active_panels": []},
        "HT": {"label": "Hoạt tải Ô sàn toàn phần (HT)", "udls": dict(udl_ht), "points": dict(pt_ht), "nodal": dict(nodal_ht), "active_panels": list(active_panels_ht_full)},
        **live_pattern_cases,
        "ULS-1": {"label": "Tổ hợp ULS-1 (TT + HT ô sàn toàn phần)", "udls": dict(uls1_u), "points": dict(uls1_p), "nodal": dict(uls1_n), "active_panels": list(active_panels_ht_full)},
        "TT_STD": {"label": "Tĩnh tải tiêu chuẩn (TT_tc)", "udls": dict(udl_tt_std), "points": dict(pt_tt_std), "nodal": dict(nodal_tt_std), "active_panels": []},
        "HT_STD": {"label": "Hoạt tải Ô sàn tiêu chuẩn (HT_tc)", "udls": dict(udl_ht_std), "points": dict(pt_ht_std), "nodal": dict(nodal_ht_std), "active_panels": list(active_panels_ht_std)},
        "SLS-1": {"label": "Tổ hợp SLS-1 (TT_tc + HT_tc)", "udls": dict(sls1_u), "points": dict(sls1_p), "nodal": dict(sls1_n), "active_panels": list(active_panels_ht_std)},
    }
    if include_wind:
        basic_load_cases_3d["GIO_X+"] = {"label": "Gió tính toán phương +X (Hông trái → phải)", "udls": {}, "points": {}, "nodal": dict(nodal_wx_pos), "active_panels": []}
        basic_load_cases_3d["GIO_X-"] = {"label": "Gió tính toán phương -X (Hông phải → trái)", "udls": {}, "points": {}, "nodal": dict(nodal_wx_neg), "active_panels": []}
        basic_load_cases_3d["GIO_Y+"] = {"label": "Gió tính toán phương +Y (Mặt tiền → sau)", "udls": {}, "points": {}, "nodal": dict(nodal_wy_pos), "active_panels": []}
        basic_load_cases_3d["GIO_Y-"] = {"label": "Gió tính toán phương -Y (Mặt sau → trước)", "udls": {}, "points": {}, "nodal": dict(nodal_wy_neg), "active_panels": []}
    if include_seismic:
        basic_load_cases_3d["DONG_DAT_X+"] = {"label": "Động đất TCVN 9386 (+X + xoắn e_a)", "udls": {}, "points": {}, "nodal": dict(nodal_eqx_pos), "active_panels": []}
        basic_load_cases_3d["DONG_DAT_X-"] = {"label": "Động đất TCVN 9386 (−X + xoắn e_a)", "udls": {}, "points": {}, "nodal": dict(nodal_eqx_neg), "active_panels": []}
        basic_load_cases_3d["DONG_DAT_Y+"] = {"label": "Động đất TCVN 9386 (+Y + xoắn e_a)", "udls": {}, "points": {}, "nodal": dict(nodal_eqy_pos), "active_panels": []}
        basic_load_cases_3d["DONG_DAT_Y-"] = {"label": "Động đất TCVN 9386 (−Y + xoắn e_a)", "udls": {}, "points": {}, "nodal": dict(nodal_eqy_neg), "active_panels": []}

    space_model_bundle: Dict[str, Any] = {
        "nodes": nodes,
        "members": members,
        "solve_nodes": solve_nodes,
        "solve_members": solve_members,
        "diaphragm_levels": diaph_lvls,
        "level_z": level_z,
        "rigid_diaphragm": bool(rigid_diaphragm),
        "include_wind": bool(include_wind),
        "include_seismic": bool(include_seismic),
        "modal_analysis": modal_3d,
        "seismic_summary": eq_sum_3d,
        "gamma_n": gamma_n,
        "nodal_springs": dict(nodal_springs_3d),
        "basic_load_cases": basic_load_cases_3d,
        "combo_table": combo_table_rows,
        "combo_solutions": all_visual_solutions,
        "uls_combo_codes": list(combo_solutions.keys()),
        "combo_member_loads": combo_member_loads,
        "combo_nodal_loads": combo_nodal_loads,
    }

    return FullBuildingAnalysis(
        frame_bundles=res2d_ref.frame_bundles,
        all_beam_envelopes=all_beams_3d,
        all_column_envelopes=all_cols_3d,
        all_support_envelopes=all_sups_3d,
        secondary_beam_loads=res2d_ref.secondary_beam_loads,
        max_drift_x_mm=max_drift_x_3d,
        max_drift_y_mm=max_drift_y_3d,
        drift_limit_mm=drift_limit_mm,
        summary_counts=counts,
        total_lt_base_N_des_kN=tot_lt_des,
        total_fem_base_N_uls1_x_kN=tot_3d_uls1,
        total_fem_base_N_uls1_y_kN=tot_3d_uls1,
        lt_vs_fem_diff_pct=diff_pct,
        all_neck_column_envelopes=all_necks_3d,
        all_tie_beam_envelopes=all_tie_beams_3d,
        foundation_neck_height_m=neck_h,
        story_drift_x=story_drift_x_3d,
        story_drift_y=story_drift_y_3d,
        drift_x_ok=(max_drift_x_3d <= drift_limit_mm + 1e-4) and all(d.ok for d in story_drift_x_3d),
        drift_y_ok=(max_drift_y_3d <= drift_limit_mm + 1e-4) and all(d.ok for d in story_drift_y_3d),
        analysis_mode="3D",
        space_frame_summary=space_summary,
        beam_torsion_kNm=beam_torsion_map,
        space_frame_model=space_model_bundle,
        include_seismic=bool(include_seismic),
        seismic_summary=eq_sum_3d,
        modal_analysis=modal_3d,
        advanced_options={
            "enable_timoshenko_rigid_zones": bool(_en_tim_3d),
            "rigid_zone_factor": _rz_3d,
            "enable_seismic_rsa_cqc": bool(getattr(info, "enable_seismic_rsa_cqc", False)),
            "rsa_combination_rule": str(getattr(info, "rsa_combination_rule", "CQC") or "CQC"),
            "rsa_damping_ratio": float(getattr(info, "rsa_damping_ratio", 0.05) or 0.05),
            "enable_global_stability_check": bool(getattr(info, "enable_global_stability_check", False)),
        },
        rsa_analysis=rsa_3d,
        stability_summary=stability_3d,
    )
