"""Giải tổ hợp FEM 2D (ULS, chất hoạt tải xen kẽ, SLS gió), kiểm tra chuyển vị đỉnh & tổng hợp bao nội lực."""

from __future__ import annotations

from config.load_standards import WIND_GAMMA_F
from core.analysis.frame_solver import FrameMember, FrameNode, FrameSolution, solve_frame_2d
from core.analysis.load_transfer import BuildingLoadTransferReport
from core.loads.load_combinations import get_standard_combinations
from core.loads.seismic_load import calc_seismic_loads_by_story, evaluate_seismic_drift_and_pdelta
from core.loads.wind_load import calc_semi_basement_wind_load, calc_wind_loads_by_story
from models.project_model import ProjectInfo, make_column_axis_id
from typing import Any, Callable, Dict, List, Tuple
from core.analysis.frame_loads_helper import (BeamEnvelope, ColumnEnvelope, FrameAnalysisBundle, FrameBuildConfig, StoryDriftCheck, SupportReactionEnvelope, _merge_member_point_loads, _rebalance_non_negative_nodal)


def _solve_frame_and_build_bundle(
    info: ProjectInfo,
    cfg: FrameBuildConfig,
    lt_report: BuildingLoadTransferReport | None,
    dir_u: str,
    wind_dir: str,
    frame_title: str,
    spans: List[float],
    x_coords: List[float],
    y_coords: List[float],
    base_level: int,
    neck_h_m: float,
    gamma_n: float,
    parapet_h: float,
    wind_share_ratio: float,
    _col_xy_labels: Callable[[int], Tuple[str, str]],
    nodes: List[FrameNode],
    members: List[FrameMember],
    node_grid: Dict[Tuple[int, int], int],
    node_story_col: Dict[int, Tuple[int, int]],
    beam_meta: Dict[str, Dict[str, Any]],
    col_meta: Dict[str, Dict[str, Any]],
    beam_loc_map: Dict[Tuple[int, int], str],
    col_canon_sec: Dict[Tuple[int, str], Tuple[int, int]],
    lt_col_map: Dict[Tuple[int, str], Any],
    udl_TT: Dict[str, float],
    udl_HT: Dict[str, float],
    udl_TT_std: Dict[str, float],
    udl_HT_std: Dict[str, float],
    pt_TT: Dict[str, List[Tuple[float, float]]],
    pt_HT: Dict[str, List[Tuple[float, float]]],
    pt_TT_std: Dict[str, List[Tuple[float, float]]],
    pt_HT_std: Dict[str, List[Tuple[float, float]]],
    beam_load_details: List[Dict[str, Any]],
    nodal_TT: Dict[int, Tuple[float, float, float]],
    nodal_HT: Dict[int, Tuple[float, float, float]],
    nodal_TT_std: Dict[int, Tuple[float, float, float]],
    nodal_HT_std: Dict[int, Tuple[float, float, float]],
    nodal_WIND_L: Dict[int, Tuple[float, float, float]],
    nodal_WIND_R: Dict[int, Tuple[float, float, float]],
    cantilever_loads: List[Dict[str, Any]],
    _sub_nodal_for_env: Any,
) -> FrameAnalysisBundle:
    """Tính tải gió, giải các tổ hợp ULS/chất tải xen kẽ/SLS, kiểm tra chuyển vị đỉnh & tổng hợp bao nội lực."""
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
    _used_2d_nids = {m.node_i for m in members} | {m.node_j for m in members}

    def _level_edge_active_nodes(lvl_i: int) -> Tuple[int, int] | None:
        act_cols = [ci for ci in range(len(x_coords)) if (lvl_i, ci) in node_grid and node_grid[(lvl_i, ci)] in _used_2d_nids]
        if not act_cols:
            return None
        return node_grid[(lvl_i, act_cols[0])], node_grid[(lvl_i, act_cols[-1])]

    for s_idx, w_row in enumerate(wind_rows):
        top_level = s_idx + 1
        # Dùng tải gió tính toán gốc (chưa nhân γ_n) để bảng tổ hợp chỉ nhân γ_n đúng 1 lần
        f_wind_frame = (w_row.force_k_kN * WIND_GAMMA_F) * wind_share_ratio
        edge_pair = _level_edge_active_nodes(top_level)
        if edge_pair is None:
            continue
        n_left_edge, n_right_edge = edge_pair
        fx, fy, mz = nodal_WIND_L[n_left_edge]
        nodal_WIND_L[n_left_edge] = (fx + f_wind_frame, fy, mz)
        fxr, fyr, mzr = nodal_WIND_R[n_right_edge]
        nodal_WIND_R[n_right_edge] = (fxr - f_wind_frame, fyr, mzr)

    # Gió phần nổi Bán hầm tác dụng tại cốt nắp hầm ±0.00 (level 0)
    w_semi_bm = (
        calc_semi_basement_wind_load(
            info,
            direction=wind_dir,
            gust_factor_Gf=float(info.wind_gf),
            parapet_height_m=parapet_h,
        )
        if (cfg.include_wind and base_level < 0)
        else None
    )
    if w_semi_bm is not None and (0, 0) in node_grid and (0, len(x_coords) - 1) in node_grid:
        fw_bm_frame = (w_semi_bm.force_k_kN * WIND_GAMMA_F) * wind_share_ratio
        n_l0 = node_grid[(0, 0)]
        n_r0 = node_grid[(0, len(x_coords) - 1)]
        fx0, fy0, mz0 = nodal_WIND_L[n_l0]
        nodal_WIND_L[n_l0] = (fx0 + fw_bm_frame, fy0, mz0)
        fxr0, fyr0, mzr0 = nodal_WIND_R[n_r0]
        nodal_WIND_R[n_r0] = (fxr0 - fw_bm_frame, fyr0, mzr0)

    # Tải trọng ngang Động đất 2D theo TCVN 9386:2012 (chỉ nạp khi cfg.include_seismic=True)
    nodal_EQ_POS: Dict[int, Tuple[float, float, float]] = {n.id: (0.0, 0.0, 0.0) for n in nodes}
    nodal_EQ_NEG: Dict[int, Tuple[float, float, float]] = {n.id: (0.0, 0.0, 0.0) for n in nodes}
    eq_res_2d = (
        calc_seismic_loads_by_story(
            info,
            direction=dir_u,
            lt_report=lt_report,
        )
        if bool(getattr(cfg, "include_seismic", False))
        else None
    )
    if eq_res_2d is not None:
        for s_idx_e, eq_r in enumerate(eq_res_2d.story_rows):
            lvl_e = s_idx_e + 1
            f_eq_frame = float(eq_r.force_kN) * wind_share_ratio
            edge_pair_e = _level_edge_active_nodes(lvl_e)
            if edge_pair_e is None:
                continue
            n_l_e, n_r_e = edge_pair_e
            fx_p, fy_p, mz_p = nodal_EQ_POS[n_l_e]
            nodal_EQ_POS[n_l_e] = (fx_p + f_eq_frame, fy_p, mz_p)
            fx_n, fy_n, mz_n = nodal_EQ_NEG[n_r_e]
            nodal_EQ_NEG[n_r_e] = (fx_n - f_eq_frame, fy_n, mz_n)
        if eq_res_2d.semi_basement_row is not None and base_level < 0 and (0, 0) in node_grid and (0, len(x_coords) - 1) in node_grid:
            f_eq_bm = float(eq_res_2d.semi_basement_row.force_kN) * wind_share_ratio
            n_l0e = node_grid[(0, 0)]
            n_r0e = node_grid[(0, len(x_coords) - 1)]
            nodal_EQ_POS[n_l0e] = (nodal_EQ_POS[n_l0e][0] + f_eq_bm, nodal_EQ_POS[n_l0e][1], nodal_EQ_POS[n_l0e][2])
            nodal_EQ_NEG[n_r0e] = (nodal_EQ_NEG[n_r0e][0] - f_eq_bm, nodal_EQ_NEG[n_r0e][1], nodal_EQ_NEG[n_r0e][2])

    # Gối đàn hồi ngang đại diện độ cứng cắt trong mặt phẳng của vách chắn đất tầng hầm tại cốt ±0.00
    nodal_springs_2d: Dict[int, Tuple[float, float, float]] = {}
    _bm_2d = getattr(info, "basement", None)
    _has_bm_2d = bool(_bm_2d is not None and getattr(_bm_2d, "enabled", False) and base_level < 0)
    if _has_bm_2d:
        _tw_m = max(0.20, float(getattr(_bm_2d, "wall_thick_mm", 250) or 250) / 1000.0)
        _ch_m = max(1.80, float(getattr(_bm_2d, "clear_height_m", 2.40) or 2.40))
        _mode_bm = str(getattr(_bm_2d, "mode", "ban_ham") or "ban_ham")
        _raw_bur = max(0.80, float(getattr(_bm_2d, "buried_depth_m", 1.60) or 1.60))
        _bur_ratio = 1.0 if _mode_bm == "ham_chim" else min(1.0, _raw_bur / _ch_m)
        _e_kN_m2 = float(members[0].E_MPa if members else 30000.0) * 1000.0
        _g_kN_m2 = _e_kN_m2 / 2.4
        _wall_len_dir = float(x_coords[-1] - x_coords[0]) if len(x_coords) >= 2 else 4.5
        # 2 vách chắn biên song song mặt phẳng khung chia theo tỷ lệ đón gió của khung (hệ số 0.65 kể nứt/cửa ram)
        _k_wall_tot = 0.65 * (_g_kN_m2 * _tw_m * (2.0 * _wall_len_dir)) / (1.2 * _ch_m) * (0.55 + 0.45 * _bur_ratio)
        _k_wall_frame = _k_wall_tot * max(wind_share_ratio, 0.15)
        _k_per_n0 = _k_wall_frame / max(len(x_coords), 1)
        _used_nids_pre = {m.node_i for m in members} | {m.node_j for m in members}
        _act_n0 = [node_grid[(0, ci0)] for ci0 in range(len(x_coords)) if node_grid[(0, ci0)] in _used_nids_pre]
        _k_per_n0 = _k_wall_frame / max(len(_act_n0), 1)
        for nid0 in _act_n0:
            nodal_springs_2d[nid0] = (_k_per_n0, 0.0, 0.0)

    # Bổ sung độ cứng ngang lõi vách thang máy BTCT (vach_btct) trong khung 2D (thanh vách ảo chia theo tỷ lệ khung)
    _ev_2d = getattr(info, "elevator", None)
    _has_ev_wall_2d = bool(
        _ev_2d is not None
        and getattr(_ev_2d, "enabled", False)
        and str(getattr(_ev_2d, "shaft_type", "khung_btct")) == "vach_btct"
        and len(info.stories) >= 1
    )
    _used_nids_2d = {m.node_i for m in members} | {m.node_j for m in members}
    _solve_nodes = [n for n in nodes if n.id in _used_nids_2d]
    _solve_members = list(members)
    # Bảo vệ chống ma trận suy biến nếu toàn bộ cột trên trục khung này bị bỏ tích nhưng vẫn có dầm
    if _solve_nodes and not any(any(n.restraints) for n in _solve_nodes):
        _min_y_s = min(n.y_m for n in _solve_nodes)
        _low_ns = sorted([n for n in _solve_nodes if abs(n.y_m - _min_y_s) < 1e-3], key=lambda n: n.x_m)
        if _low_ns:
            _low_ns[0].restraints = (True, True, False)
            if len(_low_ns) >= 2:
                _low_ns[-1].restraints = (False, True, False)
    _solve_nid_set = {n.id for n in _solve_nodes}
    if _has_ev_wall_2d:
        _ev_w = max(1.1, float(getattr(_ev_2d, "shaft_w_m", 1.6) or 1.6))
        _ev_l = max(1.1, float(getattr(_ev_2d, "shaft_l_m", 1.6) or 1.6))
        _ev_tw = max(0.14, float(getattr(_ev_2d, "wall_thick_mm", 180) or 180) / 1000.0)
        _ev_s0 = max(0, min(int(getattr(_ev_2d, "start_story_index", 0) or 0), len(info.stories) - 1))
        _ev_s1 = max(_ev_s0, min(int(getattr(_ev_2d, "end_story_index", len(info.stories) - 1)), len(info.stories) - 1))
        # Quán tính hộp lõi vách (trừ 20% mặt mở cửa, chiết giảm hữu hiệu 0.65 cho tương tác sàn–lõi 2D)
        _dim_par = _ev_w if dir_u == "X" else _ev_l
        _dim_perp = _ev_l if dir_u == "X" else _ev_w
        _i_core_full = 0.65 * 0.80 * (
            2.0 * (_ev_tw * (_dim_par ** 3) / 12.0)
            + 2.0 * (_dim_perp * _ev_tw * ((0.5 * _dim_par) ** 2))
        )
        _i_core_frame = _i_core_full * max(wind_share_ratio, 0.15)
        _e_ev_mpa = float(members[0].E_MPa if members else 30000.0)
        _c_ev_idx = 0
        if len(x_coords) >= 2:
            _ev_bay_ix, _ev_bay_iy = info.get_elevator_bay() if hasattr(info, "get_elevator_bay") else (0, 0)
            _c_ev_idx = min(len(x_coords) - 1, _ev_bay_ix if dir_u == "X" else _ev_bay_iy)
        _lv_start_ev = base_level if (_ev_s0 == 0) else _ev_s0
        for _lv_ev in range(_lv_start_ev, _ev_s1 + 1):
            _lv_next = _lv_ev + 1
            if (_lv_ev, _c_ev_idx) in node_grid and (_lv_next, _c_ev_idx) in node_grid:
                _solve_members.append(
                    FrameMember(
                        id=f"WALL-EV-{dir_u}-L{_lv_ev}",
                        node_i=node_grid[(_lv_ev, _c_ev_idx)],
                        node_j=node_grid[(_lv_next, _c_ev_idx)],
                        member_type="wall",
                        story_name="Lõi thang máy",
                        b_mm=int(round(_ev_tw * 1000)),
                        h_mm=int(round(_dim_par * 1000)),
                        E_MPa=_e_ev_mpa,
                        custom_area_m2=1e-5,  # Không hút tải đứng của cột khung, chỉ tham gia độ cứng uốn/cắt ngang
                        custom_inertia_m4=_i_core_frame,
                    )
                )

    # Giải toàn bộ tổ hợp TTGH1: ULS-1 -> các tổ hợp chất hoạt tải bất lợi (ULS-1a..1g*) -> ULS-2..7 (chỉ khi include_wind=True)
    _psi2_eq = float(getattr(getattr(info, "seismic", None), "psi_2", 0.30) or 0.30)
    base_combos = [
        c
        for c in get_standard_combinations(
            gamma_n,
            include_live_patterns=False,
            include_wind=bool(cfg.include_wind),
            include_seismic=bool(getattr(cfg, "include_seismic", False)),
            psi_2=_psi2_eq,
        )
        if c.limit_state == "TTGH1"
    ]
    # Áp dụng Biến dạng cắt Timoshenko & Vùng nút cứng (Rigid End-Zones) nếu người dùng bật công tắc (TCVN 5574 & 9386 §4.3.1)
    _en_tim_2d = bool(getattr(info, "enable_timoshenko_rigid_zones", False))
    if _en_tim_2d:
        _rz_2d = max(0.0, min(1.0, float(getattr(info, "rigid_zone_factor", 0.50) or 0.50)))
        _col_h_at_n: Dict[int, float] = {}
        _bm_h_at_n: Dict[int, float] = {}
        for _mm in _solve_members:
            if _mm.member_type == "column" and _mm.custom_area_m2 is None:
                _hm = float(_mm.h_mm) / 1000.0
                _col_h_at_n[_mm.node_i] = max(_col_h_at_n.get(_mm.node_i, 0.0), _hm)
                _col_h_at_n[_mm.node_j] = max(_col_h_at_n.get(_mm.node_j, 0.0), _hm)
            elif _mm.member_type == "beam":
                _hm = float(_mm.h_mm) / 1000.0
                _bm_h_at_n[_mm.node_i] = max(_bm_h_at_n.get(_mm.node_i, 0.0), _hm)
                _bm_h_at_n[_mm.node_j] = max(_bm_h_at_n.get(_mm.node_j, 0.0), _hm)
        for _mm in _solve_members:
            if _mm.custom_area_m2 is not None:
                continue
            _mm.use_timoshenko = True
            if _mm.member_type == "beam":
                _mm.rigid_i_m = round(0.5 * _col_h_at_n.get(_mm.node_i, 0.0) * _rz_2d, 4)
                _mm.rigid_j_m = round(0.5 * _col_h_at_n.get(_mm.node_j, 0.0) * _rz_2d, 4)
            elif _mm.member_type == "column":
                _mm.rigid_i_m = round(0.5 * _bm_h_at_n.get(_mm.node_i, 0.0) * _rz_2d, 4)
                _mm.rigid_j_m = round(0.5 * _bm_h_at_n.get(_mm.node_j, 0.0) * _rz_2d, 4)

    # Chuẩn bị độ cứng sau nứt & kiểm tra trước P-Delta động đất để nhân khuếch đại 1/(1-θ) vào EQ-1/EQ-2 (TCVN 9386 §4.4.2.2)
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
            custom_area_m2=m.custom_area_m2,
            custom_inertia_m4=m.custom_inertia_m4,
            use_timoshenko=bool(getattr(m, "use_timoshenko", False)),
            rigid_i_m=float(getattr(m, "rigid_i_m", 0.0) or 0.0),
            rigid_j_m=float(getattr(m, "rigid_j_m", 0.0) or 0.0),
        )
        for m in _solve_members
    ]
    _springs_cracked_2d = (
        {nid: (0.7 * sp[0], 0.7 * sp[1], 0.7 * sp[2]) for nid, sp in nodal_springs_2d.items()}
        if nodal_springs_2d
        else None
    )
    seismic_summary_2d: Dict[str, Any] = {}
    eq_pdelta_amp_2d = 1.0
    if eq_res_2d is not None:
        sol_eq_drift = solve_frame_2d(
            _solve_nodes,
            cracked_members,
            nodal_EQ_POS,
            {m.id: 0.0 for m in _solve_members},
            "SLS-EQ",
            nodal_springs=_springs_cracked_2d,
        )
        def _avg_eq_ux_mm(lvl_idx: int) -> float:
            vals = [
                sol_eq_drift.displacements[node_grid[(lvl_idx, ci)]][0] * 1000.0
                for ci in range(len(x_coords))
                if node_grid[(lvl_idx, ci)] in sol_eq_drift.displacements
            ]
            return sum(vals) / max(len(vals), 1)
        eq_el_drifts = [abs(_avg_eq_ux_mm(si + 1) - _avg_eq_ux_mm(si)) for si in range(len(info.stories))]
        _eq_cfg = getattr(info, "seismic", None)
        eq_check_2d = evaluate_seismic_drift_and_pdelta(
            story_names=[s.name for s in info.stories],
            story_heights_m=[float(s.height_m) for s in info.stories],
            elastic_drifts_mm=eq_el_drifts,
            story_weights_kN=[r.weight_kN * wind_share_ratio for r in eq_res_2d.story_rows],
            story_shears_kN=[r.story_shear_kN * wind_share_ratio for r in eq_res_2d.story_rows],
            q_factor=float(eq_res_2d.q_factor),
            nu_factor=float(getattr(_eq_cfg, "drift_nu", 0.50) if _eq_cfg else 0.50),
            drift_limit_ratio=float(getattr(_eq_cfg, "drift_limit_ratio", 0.005) if _eq_cfg else 0.005),
        )
        eq_pdelta_amp_2d = float(eq_check_2d.get("pdelta_amp_factor", 1.0) or 1.0)
        seismic_summary_2d = {
            "direction": dir_u,
            "base_shear_Fb_kN": eq_res_2d.base_shear_Fb_kN,
            "base_shear_frame_kN": round(eq_res_2d.base_shear_Fb_kN * wind_share_ratio, 2),
            "T1_s": eq_res_2d.T1_used_s,
            "Sd_T1_g": eq_res_2d.Sd_T1_g,
            "q_factor": eq_res_2d.q_factor,
            "max_eq_top_el_mm": sol_eq_drift.max_drift_mm,
            **eq_check_2d,
        }

    combo_solutions: Dict[str, FrameSolution] = {}
    combo_applied_loads: Dict[str, Dict[str, Any]] = {}

    def _solve_base_combo(combo_obj: Any) -> None:
        is_eq_combo = combo_obj.code in ("EQ-1", "EQ-2")
        f_tt = combo_obj.factors.get("TT_TC", 0.0) if is_eq_combo else combo_obj.factors.get("TT", 0.0)
        f_ht = combo_obj.factors.get("HT_TC", 0.0) if is_eq_combo else combo_obj.factors.get("HT", 0.0)
        f_wl = combo_obj.factors.get("GIO_TRAI", 0.0)
        f_wr = combo_obj.factors.get("GIO_PHAI", 0.0)
        f_eqp = combo_obj.factors.get("EQ_POS", 0.0) * (eq_pdelta_amp_2d if is_eq_combo else 1.0)
        f_eqn = combo_obj.factors.get("EQ_NEG", 0.0) * (eq_pdelta_amp_2d if is_eq_combo else 1.0)

        # Điều 5.1 TCVN 2737:2023 (ULS-6/7) & §3.2.4 TCVN 9386:2012 (EQ-1/2) dùng tải trọng tiêu chuẩn
        use_std_dead = is_eq_combo or (combo_obj.code in ("ULS-6", "ULS-7"))
        src_u_tt = udl_TT_std if use_std_dead else udl_TT
        src_n_tt = nodal_TT_std if use_std_dead else nodal_TT
        src_p_tt = pt_TT_std if use_std_dead else pt_TT
        src_u_ht = udl_HT_std if is_eq_combo else udl_HT
        src_n_ht = nodal_HT_std if is_eq_combo else nodal_HT
        src_p_ht = pt_HT_std if is_eq_combo else pt_HT

        comb_udls = {m.id: round(f_tt * src_u_tt[m.id] + f_ht * src_u_ht[m.id], 4) for m in members}
        comb_nodal: Dict[int, Tuple[float, float, float]] = {}
        for n in _solve_nodes:
            fx = (
                f_tt * src_n_tt[n.id][0]
                + f_ht * src_n_ht[n.id][0]
                + f_wl * nodal_WIND_L[n.id][0]
                + f_wr * nodal_WIND_R[n.id][0]
                + f_eqp * nodal_EQ_POS[n.id][0]
                + f_eqn * nodal_EQ_NEG[n.id][0]
            )
            fy = (
                f_tt * src_n_tt[n.id][1]
                + f_ht * src_n_ht[n.id][1]
                + f_wl * nodal_WIND_L[n.id][1]
                + f_wr * nodal_WIND_R[n.id][1]
            )
            mz = f_tt * src_n_tt[n.id][2] + f_ht * src_n_ht[n.id][2]
            comb_nodal[n.id] = (fx, fy, mz)

        comb_pts = {
            m.id: _merge_member_point_loads(src_p_tt.get(m.id, []), f_tt, src_p_ht.get(m.id, []), f_ht)
            for m in members
            if src_p_tt.get(m.id) or src_p_ht.get(m.id)
        }
        combo_applied_loads[combo_obj.code] = {
            "udls": comb_udls,
            "nodal": comb_nodal,
            "point_loads": comb_pts,
            "factors": dict(combo_obj.factors),
        }
        combo_solutions[combo_obj.code] = solve_frame_2d(
            nodes=_solve_nodes,
            members=_solve_members,
            nodal_loads=comb_nodal,
            member_udls=comb_udls,
            combo_code=combo_obj.code,
            member_point_loads=comb_pts,
            nodal_springs=nodal_springs_2d or None,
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
        for n in _solve_nodes:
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
            nodes=_solve_nodes,
            members=_solve_members,
            nodal_loads=p_nodal,
            member_udls=p_udls,
            combo_code=pat_code,
            member_point_loads=p_pts,
            nodal_springs=nodal_springs_2d or None,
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
        for n in _solve_nodes
    }
    sls_pts = {
        m.id: _merge_member_point_loads(pt_TT_std.get(m.id, []), 1.0, pt_HT_std.get(m.id, []), 1.0)
        for m in members
        if pt_TT_std.get(m.id) or pt_HT_std.get(m.id)
    }
    sol_sls_grav = solve_frame_2d(_solve_nodes, _solve_members, sls_nodal, sls_udls, "SLS-1", member_point_loads=sls_pts, nodal_springs=nodal_springs_2d or None)

    # Kiểm tra chuyển vị đỉnh do gió tiêu chuẩn (SLS) có chiết giảm độ cứng sau nứt (0.5*Ib dầm, 0.7*Ic cột)
    wind_sls_nodal_l: Dict[int, Tuple[float, float, float]] = {n.id: (0.0, 0.0, 0.0) for n in _solve_nodes}
    wind_sls_nodal_r: Dict[int, Tuple[float, float, float]] = {n.id: (0.0, 0.0, 0.0) for n in _solve_nodes}
    for s_idx, w_row in enumerate(wind_rows):
        fw_k = w_row.force_k_kN * wind_share_ratio
        n_left_edge = node_grid[(s_idx + 1, 0)]
        edge_pair_sls = _level_edge_active_nodes(s_idx + 1)
        if edge_pair_sls is None:
            continue
        n_left_edge, n_right_edge = edge_pair_sls
        wind_sls_nodal_l[n_left_edge] = (fw_k, 0.0, 0.0)
        wind_sls_nodal_r[n_right_edge] = (-fw_k, 0.0, 0.0)
    if w_semi_bm is not None and (0, 0) in node_grid and (0, len(x_coords) - 1) in node_grid:
        fw_k_bm = w_semi_bm.force_k_kN * wind_share_ratio
        wind_sls_nodal_l[node_grid[(0, 0)]] = (fw_k_bm, 0.0, 0.0)
        wind_sls_nodal_r[node_grid[(0, len(x_coords) - 1)]] = (-fw_k_bm, 0.0, 0.0)

    sol_drift = solve_frame_2d(
        _solve_nodes,
        cracked_members,
        wind_sls_nodal_l,
        {m.id: 0.0 for m in _solve_members},
        "SLS-WIND",
        nodal_springs=_springs_cracked_2d,
    )
    _above_g_2d = float(info.get_basement_above_ground_m()) if hasattr(info, "get_basement_above_ground_m") else 0.0
    drift_limit_mm = round(((info.total_height_m + _above_g_2d) * 1000.0) / 500.0, 2)

    def _avg_level_ux_mm(lvl_idx: int) -> float:
        vals = [
            sol_drift.displacements[node_grid[(lvl_idx, ci)]][0] * 1000.0
            for ci in range(len(x_coords))
            if (lvl_idx, ci) in node_grid
            and node_grid[(lvl_idx, ci)] in _used_2d_nids
            and node_grid[(lvl_idx, ci)] in sol_drift.displacements
        ]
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

    # seismic_summary_2d đã được tính trước khi giải EQ-1/EQ-2 để đồng bộ khuếch đại P-Delta

    # Giải thêm tổ hợp gió tiêu chuẩn SLS-3 (±Gió tc + TT_tc) phục vụ kiểm tra áp lực mép móng đơn (chỉ khi kể đến tải gió)
    if cfg.include_wind:
        sls3_l_nodal = {n.id: (nodal_TT_std[n.id][0] + wind_sls_nodal_l[n.id][0], nodal_TT_std[n.id][1], nodal_TT_std[n.id][2]) for n in _solve_nodes}
        sls3_r_nodal = {n.id: (nodal_TT_std[n.id][0] + wind_sls_nodal_r[n.id][0], nodal_TT_std[n.id][1], nodal_TT_std[n.id][2]) for n in _solve_nodes}
        sol_sls3_l = solve_frame_2d(_solve_nodes, _solve_members, sls3_l_nodal, udl_TT_std, "SLS-3L", member_point_loads=pt_TT_std, nodal_springs=nodal_springs_2d or None)
        sol_sls3_r = solve_frame_2d(_solve_nodes, _solve_members, sls3_r_nodal, udl_TT_std, "SLS-3R", member_point_loads=pt_TT_std, nodal_springs=nodal_springs_2d or None)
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
        is_neck_col = m.story_name in ("Cổ móng", "Tầng hầm", "Bán hầm")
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
        if base_nid not in ref_sol.reactions or (hasattr(info, "is_column_active") and not info.is_column_active(ax_lbl)):
            continue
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
        **(
            {
                "DONG_DAT_POS": {
                    "label": f"Động đất TCVN 9386 (+{dir_u})",
                    "udls": {},
                    "nodal": dict(nodal_EQ_POS),
                    "cantilevers": [],
                    "is_wind": True,
                },
                "DONG_DAT_NEG": {
                    "label": f"Động đất TCVN 9386 (−{dir_u})",
                    "udls": {},
                    "nodal": dict(nodal_EQ_NEG),
                    "cantilevers": [],
                    "is_wind": True,
                },
            }
            if eq_res_2d is not None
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
        nodes=_solve_nodes,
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
        seismic_summary=seismic_summary_2d,
    )
