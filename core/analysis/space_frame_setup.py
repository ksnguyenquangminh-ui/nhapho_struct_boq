"""Khởi tạo lưới nút 3D, phần tử thanh, tải trọng đứng/gió/động đất, vách hầm & dao động riêng Modal 3D."""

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


def _prepare_space_frame_3d_context(
    info: ProjectInfo,
    finishing_layers: List[SlabLayer] | None = None,
    include_wind: bool = True,
    use_wall_layout: bool = True,
    rigid_diaphragm: bool = True,
    res2d_ref: Optional[FullBuildingAnalysis] = None,
    include_seismic: bool = False,
) -> Dict[str, Any]:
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

    use_ecc_fem_3d = bool(getattr(info, "use_eccentric_fem_coords", False))
    col_active_3d: Dict[Tuple[int, int], bool] = {
        (ix, iy): (
            bool(info.is_column_active(make_column_axis_id(x_labels[ix], y_labels[iy])))
            if hasattr(info, "is_column_active")
            else True
        )
        for ix in range(nx)
        for iy in range(ny)
    }
    from core.analysis.space_frame_secondary_3d import compute_orthogonal_col_xy_3d
    col_xy_3d = compute_orthogonal_col_xy_3d(info, xs, ys, x_labels, y_labels, col_active_3d, use_ecc_fem_3d)

    # 1. Tạo lưới nút 3D (chỉ đặt ngàm đáy tại các giao trục có cột hoạt động)
    nodes: List[FrameNode3D] = []
    node_grid: Dict[Tuple[int, int, int], int] = {}  # (level, ix, iy) -> node_id
    nid_counter = 1
    for lvl in all_levels:
        is_base = (lvl == base_level)
        for iy in range(ny):
            for ix in range(nx):
                ax_lbl = make_column_axis_id(x_labels[ix], y_labels[iy])
                is_col_act = col_active_3d[(ix, iy)]
                restraints = (True, True, True, True, True, True) if (is_base and is_col_act) else (False, False, False, False, False, False)
                nx_m, ny_m = col_xy_3d[(ix, iy)]
                nodes.append(
                    FrameNode3D(
                        id=nid_counter,
                        x_m=nx_m,
                        y_m=ny_m,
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
                if not col_active_3d[(ix, iy)]:
                    continue
                ax = make_column_axis_id(x_labels[ix], y_labels[iy])
                cb, ch = info.get_oriented_basement_column_section_mm(ax) if _has_bm_sf else info.get_oriented_column_section_mm(st0, ax)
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
                        ix1 = min(range(nx), key=lambda k: abs(col_xy_3d[(k, ax_i)][0] - ni2.x_m))
                        ix2 = min(range(nx), key=lambda k: abs(col_xy_3d[(k, ax_i)][0] - nj2.x_m))
                        ni3 = node_grid[(0, ix1, ax_i)]
                        nj3 = node_grid[(0, ix2, ax_i)]
                    else:
                        iy1 = min(range(ny), key=lambda k: abs(col_xy_3d[(ax_i, k)][1] - ni2.x_m))
                        iy2 = min(range(ny), key=lambda k: abs(col_xy_3d[(ax_i, k)][1] - nj2.x_m))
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
                if (hasattr(info, "is_column_active") and not info.is_column_active(ax, story_index=s_idx)) or (not hasattr(info, "is_column_active") and not col_active_3d[(ix, iy)]):
                    continue
                cb, ch = info.get_oriented_column_section_mm(story, ax, story_index=s_idx)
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
                ix1 = min(range(nx), key=lambda k: abs(col_xy_3d[(k, ax_i)][0] - ni2.x_m))
                ix2 = min(range(nx), key=lambda k: abs(col_xy_3d[(k, ax_i)][0] - nj2.x_m))
                ni3 = node_grid[(lvl, ix1, ax_i)]
                nj3 = node_grid[(lvl, ix2, ax_i)]
                sp_idx = min(ix1, ix2)
            else:
                iy1 = min(range(ny), key=lambda k: abs(col_xy_3d[(ax_i, k)][1] - ni2.x_m))
                iy2 = min(range(ny), key=lambda k: abs(col_xy_3d[(ax_i, k)][1] - nj2.x_m))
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

    # Mô-men công-xôn ban công hông (khung X: BC-LEFT / BC-RIGHT) phần TĨNH TẢI -> slot My (index 4)
    for b_key, bundle in (res2d_ref.frame_bundles or {}).items():
        if bundle.config.direction.upper() != "X":
            continue
        iy_b = int(bundle.config.axis_index)
        blc = bundle.basic_load_cases or {}
        n_tt_2d = (blc.get("TT") or {}).get("nodal") or {}
        n_tts_2d = (blc.get("TT_STD") or {}).get("nodal") or {}
        for nn in bundle.nodes:
            if nn.y_m <= 1e-4:
                continue
            lvl = min((lv for lv in all_levels if lv >= 1), key=lambda lv: abs(level_z[lv] - nn.y_m))
            ix_b = min(range(nx), key=lambda k: abs(col_xy_3d[(k, iy_b)][0] - nn.x_m))
            nid3 = node_grid[(lvl, ix_b, iy_b)]
            for src_2d, dst_3d in ((n_tt_2d, nodal_tt), (n_tts_2d, nodal_tt_std)):
                if nn.id in src_2d:
                    mz2 = float(src_2d[nn.id][2])
                    if abs(mz2) > 1e-9:
                        fx, fy, fz, mx, my, mz = dst_3d[nid3]
                        dst_3d[nid3] = (fx, fy, fz, mx, my - mz2, mz)

    # 4b. Rigid Offset chuẩn ETABS (use_eccentric_fem_coords) & lắp trực tiếp Dầm phụ/Console/Môi vào ma trận 3D
    from core.analysis.space_frame_secondary_3d import apply_orthogonal_rigid_offsets_3d, integrate_secondary_beams_into_3d_model
    ecc_3d_applied_count = apply_orthogonal_rigid_offsets_3d(info, members, node_by_id, member_story_idx, _has_bm_sf) if use_ecc_fem_3d else 0
    _sec3d_res = integrate_secondary_beams_into_3d_model(
        info, res2d_ref, nodes, node_by_id, node_grid, members, level_z, E_MPa, gamma_n,
        udl_tt, udl_ht, udl_tt_std, udl_ht_std, pt_tt, pt_ht, pt_tt_std, pt_ht_std,
        nodal_tt, nodal_tt_std, nodal_ht, nodal_ht_std, beam_meta_map,
        finishing_layers=finishing_layers,
    )
    sec_3d_ids, beam_split_map = _sec3d_res["sec_3d_ids"], _sec3d_res["beam_split_map"]
    beam_split_ranges, sec_bay_map = _sec3d_res["beam_split_ranges"], _sec3d_res["sec_bay_map"]
    balcony_live_adjustments = _sec3d_res.get("balcony_live_adjustments") or []

    from core.analysis.space_frame_lateral_setup import populate_space_frame_lateral_and_seismic_3d

    _loc = populate_space_frame_lateral_and_seismic_3d(dict(locals()))
    return {
        "_en_tim_3d": _loc.get("_en_tim_3d"),
        "_mass_rows_3d": _loc.get("_mass_rows_3d"),
        "_rz_3d": _loc.get("_rz_3d"),
        "_springs_cracked_3d": _loc.get("_springs_cracked_3d"),
        "_used_nids_3d": _loc.get("_used_nids_3d"),
        "active_panels_ht_full": _loc.get("active_panels_ht_full"),
        "active_panels_ht_std": _loc.get("active_panels_ht_std"),
        "all_beam_ids_3d": _loc.get("all_beam_ids_3d"),
        "ax": _loc.get("ax"),
        "base_level": _loc.get("base_level"),
        "beam_ids": _loc.get("beam_ids"),
        "beam_meta_map": _loc.get("beam_meta_map"),
        "bm_kx_tot": _loc.get("bm_kx_tot"),
        "bm_ky_tot": _loc.get("bm_ky_tot"),
        "bm_r_top_kN_m": _loc.get("bm_r_top_kN_m"),
        "col_active_3d": _loc.get("col_active_3d"),
        "col_ids": _loc.get("col_ids"),
        "diaph_lvls": _loc.get("diaph_lvls"),
        "elev_core_ix_m4": _loc.get("elev_core_ix_m4"),
        "elev_core_iy_m4": _loc.get("elev_core_iy_m4"),
        "elev_core_modeled": _loc.get("elev_core_modeled"),
        "eq_res_3d_x": _loc.get("eq_res_3d_x"),
        "eq_res_3d_y": _loc.get("eq_res_3d_y"),
        "finishing_layers": _loc.get("finishing_layers"),
        "gamma_n": _loc.get("gamma_n"),
        "include_seismic": _loc.get("include_seismic"),
        "include_wind": _loc.get("include_wind"),
        "info": _loc.get("info"),
        "ix": _loc.get("ix"),
        "iy": _loc.get("iy"),
        "level_z": _loc.get("level_z"),
        "lt_report": _loc.get("lt_report"),
        "members": _loc.get("members"),
        "members_cracked": _loc.get("members_cracked"),
        "modal_3d": _loc.get("modal_3d"),
        "neck_h": _loc.get("neck_h"),
        "neck_ids": _loc.get("neck_ids"),
        "nodal_eqx_neg": _loc.get("nodal_eqx_neg"),
        "nodal_eqx_pos": _loc.get("nodal_eqx_pos"),
        "nodal_eqy_neg": _loc.get("nodal_eqy_neg"),
        "nodal_eqy_pos": _loc.get("nodal_eqy_pos"),
        "nodal_ht": _loc.get("nodal_ht"),
        "nodal_ht_std": _loc.get("nodal_ht_std"),
        "nodal_springs_3d": _loc.get("nodal_springs_3d"),
        "nodal_tt": _loc.get("nodal_tt"),
        "nodal_tt_std": _loc.get("nodal_tt_std"),
        "nodal_wx_neg": _loc.get("nodal_wx_neg"),
        "nodal_wx_pos": _loc.get("nodal_wx_pos"),
        "nodal_wx_sls": _loc.get("nodal_wx_sls"),
        "nodal_wy_neg": _loc.get("nodal_wy_neg"),
        "nodal_wy_pos": _loc.get("nodal_wy_pos"),
        "nodal_wy_sls": _loc.get("nodal_wy_sls"),
        "node_by_id": _loc.get("node_by_id"),
        "node_grid": _loc.get("node_grid"),
        "nodes": _loc.get("nodes"),
        "nx": _loc.get("nx"),
        "ny": _loc.get("ny"),
        "pt_ht": _loc.get("pt_ht"),
        "pt_ht_std": _loc.get("pt_ht_std"),
        "pt_tt": _loc.get("pt_tt"),
        "pt_tt_std": _loc.get("pt_tt_std"),
        "res2d_ref": _loc.get("res2d_ref"),
        "rigid_diaphragm": _loc.get("rigid_diaphragm"),
        "slab_live_panels_3d": _loc.get("slab_live_panels_3d"),
        "solve_members": _loc.get("solve_members"),
        "solve_nodes": _loc.get("solve_nodes"),
        "tie_ids": _loc.get("tie_ids"),
        "udl_ht": _loc.get("udl_ht"),
        "udl_ht_std": _loc.get("udl_ht_std"),
        "udl_tt": _loc.get("udl_tt"),
        "udl_tt_std": _loc.get("udl_tt_std"),
        "x_labels": _loc.get("x_labels"),
        "x_shares": _loc.get("x_shares"),
        "y_labels": _loc.get("y_labels"),
        "y_shares": _loc.get("y_shares"),
        "ssi_res_3d": _loc.get("ssi_res_3d"),
        "ssi_base_nids": _loc.get("ssi_base_nids"),
        "step_ecc_items_3d": _loc.get("step_ecc_items_3d"),
        "short_col_split_map": _loc.get("short_col_split_map"),
        "short_col_dcn_ids": _loc.get("short_col_dcn_ids"),
        "sec_3d_ids": sec_3d_ids,
        "beam_split_map": beam_split_map,
        "beam_split_ranges": beam_split_ranges,
        "sec_bay_map": sec_bay_map,
        "balcony_live_adjustments": balcony_live_adjustments,
        "ecc_3d_applied_count": ecc_3d_applied_count,
    }
