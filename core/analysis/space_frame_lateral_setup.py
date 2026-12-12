"""Thiết lập tải trọng Gió 3D, Vách hầm/SSI, Lệch tâm giật cấp cột, Modal 3D & Động đất 3D (tách từ space_frame_setup.py)."""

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


def populate_space_frame_lateral_and_seismic_3d(ctx: Dict[str, Any]) -> Dict[str, Any]:
    """Bổ sung tải gió 3D, lò xo hầm/SSI, lệch tâm giật cấp, dao động riêng Modal 3D & động đất 3D vào ngữ cảnh 3D."""
    E_MPa = ctx.get("E_MPa")
    _bm_sf = ctx.get("_bm_sf")
    _has_bm_sf = ctx.get("_has_bm_sf")
    all_levels = ctx.get("all_levels")
    base_level = ctx.get("base_level")
    col_active_3d = ctx.get("col_active_3d")
    col_xy_3d = ctx.get("col_xy_3d")
    finishing_layers = ctx.get("finishing_layers")
    gamma_n = ctx.get("gamma_n")
    has_neck = ctx.get("has_neck")
    include_seismic = ctx.get("include_seismic")
    include_wind = ctx.get("include_wind")
    info = ctx.get("info")
    ix = ctx.get("ix")
    iy = ctx.get("iy")
    level_z = ctx.get("level_z")
    lt_col_map = ctx.get("lt_col_map")
    lt_report = ctx.get("lt_report")
    lv = ctx.get("lv")
    lvl = ctx.get("lvl")
    m = ctx.get("m")
    members = ctx.get("members")
    n = ctx.get("n")
    n_stories = ctx.get("n_stories")
    nid = ctx.get("nid")
    nodal_ht = ctx.get("nodal_ht")
    nodal_ht_std = ctx.get("nodal_ht_std")
    nodal_tt = ctx.get("nodal_tt")
    nodal_tt_std = ctx.get("nodal_tt_std")
    node_by_id = ctx.get("node_by_id")
    node_grid = ctx.get("node_grid")
    nodes = ctx.get("nodes")
    nx = ctx.get("nx")
    ny = ctx.get("ny")
    rigid_diaphragm = ctx.get("rigid_diaphragm")
    s_idx = ctx.get("s_idx")
    use_ecc_fem_3d = ctx.get("use_ecc_fem_3d")
    x_labels = ctx.get("x_labels")
    xs = ctx.get("xs")
    y_labels = ctx.get("y_labels")
    ys = ctx.get("ys")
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

    _used_nodes_3d_w = {m.node_i for m in members} | {m.node_j for m in members}

    def _add_f6(dst: Dict[int, Tuple[float, float, float, float, float, float]], nid: int, dfx: float, dfy: float) -> None:
        ox, oy, oz, omx, omy, omz = dst[nid]
        dst[nid] = (ox + dfx, oy + dfy, oz, omx, omy, omz)

    for s_idx, w_row in enumerate(wind_x_rows):
        lvl = s_idx + 1
        fw_k = float(w_row.force_k_kN)
        fw_d = fw_k * WIND_GAMMA_F
        act_iy_pairs = []
        for iy, sh in enumerate(y_shares):
            ix_act_list = [ix for ix in range(nx) if node_grid[(lvl, ix, iy)] in _used_nodes_3d_w]
            if ix_act_list:
                act_iy_pairs.append((node_grid[(lvl, ix_act_list[0], iy)], node_grid[(lvl, ix_act_list[-1], iy)], sh))
        sh_tot = sum(p[2] for p in act_iy_pairs)
        if sh_tot > 1e-9:
            for n_l, n_r, sh in act_iy_pairs:
                w_sh = sh / sh_tot
                _add_f6(nodal_wx_pos, n_l, fw_d * w_sh, 0.0)
                _add_f6(nodal_wx_neg, n_r, -fw_d * w_sh, 0.0)
                _add_f6(nodal_wx_sls, n_l, fw_k * w_sh, 0.0)

    for s_idx, w_row in enumerate(wind_y_rows):
        lvl = s_idx + 1
        fw_k = float(w_row.force_k_kN)
        fw_d = fw_k * WIND_GAMMA_F
        act_ix_pairs = []
        for ix, sh in enumerate(x_shares):
            iy_act_list = [iy for iy in range(ny) if node_grid[(lvl, ix, iy)] in _used_nodes_3d_w]
            if iy_act_list:
                act_ix_pairs.append((node_grid[(lvl, ix, iy_act_list[0])], node_grid[(lvl, ix, iy_act_list[-1])], sh))
        sh_tot = sum(p[2] for p in act_ix_pairs)
        if sh_tot > 1e-9:
            for n_f, n_b, sh in act_ix_pairs:
                w_sh = sh / sh_tot
                _add_f6(nodal_wy_pos, n_f, 0.0, fw_d * w_sh)
                _add_f6(nodal_wy_neg, n_b, 0.0, -fw_d * w_sh)
                _add_f6(nodal_wy_sls, n_f, 0.0, fw_k * w_sh)

    # 5b. Gió phần nổi Bán hầm tại cốt nắp hầm ±0.00 (level 0 — chỉ đặt lên nút biên hoạt động)
    if include_wind and has_neck:
        w_bm_x = calc_semi_basement_wind_load(info, direction="X", gust_factor_Gf=float(info.wind_gf), parapet_height_m=parapet_h)
        if w_bm_x is not None:
            fw_k0 = float(w_bm_x.force_k_kN)
            fw_d0 = fw_k0 * WIND_GAMMA_F
            bm_x_pairs = []
            for iy, sh in enumerate(y_shares):
                ix_a0 = [ix for ix in range(nx) if node_grid[(0, ix, iy)] in _used_nodes_3d_w]
                if ix_a0:
                    bm_x_pairs.append((node_grid[(0, ix_a0[0], iy)], node_grid[(0, ix_a0[-1], iy)], sh))
            sh0_x = sum(p[2] for p in bm_x_pairs)
            if sh0_x > 1e-9:
                for n_l0, n_r0, sh in bm_x_pairs:
                    w_sh0 = sh / sh0_x
                    _add_f6(nodal_wx_pos, n_l0, fw_d0 * w_sh0, 0.0)
                    _add_f6(nodal_wx_neg, n_r0, -fw_d0 * w_sh0, 0.0)
                    _add_f6(nodal_wx_sls, n_l0, fw_k0 * w_sh0, 0.0)
        w_bm_y = calc_semi_basement_wind_load(info, direction="Y", gust_factor_Gf=float(info.wind_gf), parapet_height_m=parapet_h)
        if w_bm_y is not None:
            fw_k0 = float(w_bm_y.force_k_kN)
            fw_d0 = fw_k0 * WIND_GAMMA_F
            bm_y_pairs = []
            for ix, sh in enumerate(x_shares):
                iy_a0 = [iy for iy in range(ny) if node_grid[(0, ix, iy)] in _used_nodes_3d_w]
                if iy_a0:
                    bm_y_pairs.append((node_grid[(0, ix, iy_a0[0])], node_grid[(0, ix, iy_a0[-1])], sh))
            sh0_y = sum(p[2] for p in bm_y_pairs)
            if sh0_y > 1e-9:
                for n_f0, n_b0, sh in bm_y_pairs:
                    w_sh0 = sh / sh0_y
                    _add_f6(nodal_wy_pos, n_f0, 0.0, fw_d0 * w_sh0)
                    _add_f6(nodal_wy_neg, n_b0, 0.0, -fw_d0 * w_sh0)
                    _add_f6(nodal_wy_sls, n_f0, 0.0, fw_k0 * w_sh0)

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
        _used_n0_3d = {m.node_i for m in members} | {m.node_j for m in members}
        _act_n0_3d = [node_grid[(0, ix, iy)] for iy in range(ny) for ix in range(nx) if node_grid[(0, ix, iy)] in _used_n0_3d]
        _kx_n0 = bm_kx_tot / max(len(_act_n0_3d), 1)
        _ky_n0 = bm_ky_tot / max(len(_act_n0_3d), 1)
        for _nid0_3d in _act_n0_3d:
            nodal_springs_3d[_nid0_3d] = (_kx_n0, _ky_n0, 0.0, 0.0, 0.0, 0.0)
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
    _used_nids_3d = {m.node_i for m in members} | {m.node_j for m in members}
    solve_nodes: List[FrameNode3D] = [n for n in nodes if n.id in _used_nids_3d]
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

    # 5d-1. Tương tác Đất – Kết cấu SSI (Lò xo nền đàn hồi 6 DOF — TCVN 9362 & TCVN 10304)
    _en_ssi_3d = bool(getattr(info, "enable_ssi_foundation_springs", False))
    ssi_res_3d: Dict[str, Any] = {}
    ssi_base_nids: set = set()
    if _en_ssi_3d:
        from core.analysis.ssi_and_short_col import compute_foundation_ssi_springs_6dof

        ssi_res_3d = compute_foundation_ssi_springs_6dof(info)
        _sp_by_ax = ssi_res_3d.get("springs_by_axis") or {}
        for _iy_s in range(ny):
            for _ix_s in range(nx):
                if not col_active_3d[(_ix_s, _iy_s)]:
                    continue
                _ax_s = make_column_axis_id(x_labels[_ix_s], y_labels[_iy_s])
                _sp6 = _sp_by_ax.get(_ax_s)
                if _sp6 is None:
                    continue
                _nid_b = node_grid[(base_level, _ix_s, _iy_s)]
                if _nid_b in node_by_id:
                    node_by_id[_nid_b].restraints = (False, False, False, False, False, False)
                    _prev_sp = nodal_springs_3d.get(_nid_b, (0.0, 0.0, 0.0, 0.0, 0.0, 0.0))
                    nodal_springs_3d[_nid_b] = tuple(float(_prev_sp[d]) + float(_sp6[d]) for d in range(6))  # type: ignore[assignment]
                    ssi_base_nids.add(_nid_b)

    # 5d-2. Ngẫu lực lệch tâm giật cấp cột (ΔM = N · Δe — TCVN 5574:2018 §8.1.2.4) khi bật Tọa độ tâm cột thực SSOT
    step_ecc_items_3d: List[Dict[str, Any]] = []
    if use_ecc_fem_3d and lt_report is not None:
        from core.analysis.ssi_and_short_col import compute_column_step_eccentricity_moments

        step_ecc_items_3d = compute_column_step_eccentricity_moments(info, lt_col_map)
        _ax_to_ixiy = {
            make_column_axis_id(x_labels[_i], y_labels[_j]): (_i, _j)
            for _i in range(nx)
            for _j in range(ny)
        }
        for _se in step_ecc_items_3d:
            _pair_xy = _ax_to_ixiy.get(str(_se["axis_id"]))
            _lvl_se = int(_se["level_idx"])
            if _pair_xy is None or (_lvl_se, _pair_xy[0], _pair_xy[1]) not in node_grid:
                continue
            _nid_se = node_grid[(_lvl_se, _pair_xy[0], _pair_xy[1])]
            _dmx_des = float(_se["dMx_kNm"]) / max(gamma_n, 1e-6)
            _dmy_des = float(_se["dMy_kNm"]) / max(gamma_n, 1e-6)
            _c_hi_se = lt_col_map.get((_lvl_se, str(_se["axis_id"])))
            _std_r_se = (
                float(_c_hi_se.cum_std_kN) / max(float(_c_hi_se.cum_des_kN), 1e-6)
                if (_c_hi_se is not None and float(getattr(_c_hi_se, "cum_des_kN", 0.0) or 0.0) > 1e-6)
                else 0.85
            )
            _t_d = nodal_tt.get(_nid_se, (0.0, 0.0, 0.0, 0.0, 0.0, 0.0))
            nodal_tt[_nid_se] = (_t_d[0], _t_d[1], _t_d[2], _t_d[3] + _dmx_des, _t_d[4] + _dmy_des, _t_d[5])
            _t_s = nodal_tt_std.get(_nid_se, (0.0, 0.0, 0.0, 0.0, 0.0, 0.0))
            nodal_tt_std[_nid_se] = (
                _t_s[0], _t_s[1], _t_s[2],
                _t_s[3] + _dmx_des * _std_r_se,
                _t_s[4] + _dmy_des * _std_r_se,
                _t_s[5],
            )

    # 5d-3. Cột ngắn chiếu nghỉ cầu thang (chèn nút trung gian H/2 & thanh DCN trong FEM 3D — TCVN 9386 §5.4.3)
    short_col_split_map: Dict[str, Tuple[str, str]] = {}
    short_col_dcn_ids: List[str] = []
    _sw_sc3 = getattr(info, "stairwell", None)
    _en_sc_3d = bool(
        getattr(info, "enable_short_column_fem_3d", False)
        and _sw_sc3 is not None
        and bool(getattr(_sw_sc3, "enabled", False))
        and bool(getattr(_sw_sc3, "has_landing_beam", True))
        and str(getattr(_sw_sc3, "stair_type_code", "2_ve_chu_U") or "2_ve_chu_U") not in ("1_ve_thang", "thang_tron", "thang_xoan_oc")
        and n_stories >= 1
        and nx >= 2
        and ny >= 2
    )
    if _en_sc_3d:
        _bix_sc = max(0, min(int(getattr(_sw_sc3, "bay_ix", 0) or 0), nx - 2))
        _biy_sc = max(0, min(int(getattr(_sw_sc3, "bay_iy", 0) or 0), ny - 2))
        _s0_sc = max(0, min(int(getattr(_sw_sc3, "start_story_index", 0) or 0), n_stories - 1))
        _s1_sc = max(_s0_sc, min(int(getattr(_sw_sc3, "end_story_index", n_stories - 1)), n_stories - 1))
        _sdir_sc = str(getattr(_sw_sc3, "span_direction", "Y") or "Y").upper()
        _dcn_h_sc = max(200, int(getattr(_sw_sc3, "landing_beam_h_mm", 300) or 300))

        _pair_cands = (
            [((_bix_sc, _biy_sc + 1), (_bix_sc + 1, _biy_sc + 1)), ((_bix_sc, _biy_sc), (_bix_sc + 1, _biy_sc))]
            if _sdir_sc == "Y"
            else [((_bix_sc + 1, _biy_sc), (_bix_sc + 1, _biy_sc + 1)), ((_bix_sc, _biy_sc), (_bix_sc, _biy_sc + 1))]
        )
        _chosen_pair = next(
            (p for p in _pair_cands if col_active_3d.get(p[0], False) and col_active_3d.get(p[1], False)),
            None,
        )
        if _chosen_pair is not None:
            _next_sc_nid = max(n.id for n in solve_nodes) + 1
            for _si_sc in range(_s0_sc, _s1_sc + 1):
                _z_mid_sc = round(0.5 * (level_z[_si_sc] + level_z[_si_sc + 1]), 4)
                _mid_nids_story: List[int] = []
                for _c_ix, _c_iy in _chosen_pair:
                    _cid_sc = make_column_full_id(x_labels[_c_ix], y_labels[_c_iy], _si_sc)
                    _orig_idx = next((idx_m for idx_m, mm in enumerate(solve_members) if mm.id == _cid_sc), None)
                    if _orig_idx is None:
                        continue
                    _orig_m = solve_members[_orig_idx]
                    _mx_sc, _my_sc = col_xy_3d[(_c_ix, _c_iy)]
                    _nid_mid = _next_sc_nid
                    _next_sc_nid += 1
                    _mid_node = FrameNode3D(
                        id=_nid_mid,
                        x_m=float(_mx_sc),
                        y_m=float(_my_sc),
                        z_m=_z_mid_sc,
                        label=f"SC-H2-{_cid_sc}",
                        level_idx=-100 - _si_sc,
                        restraints=(False, False, False, False, False, False),
                    )
                    solve_nodes.append(_mid_node)
                    for _nmap in (nodal_tt, nodal_tt_std, nodal_ht, nodal_ht_std, nodal_wx_pos, nodal_wx_neg, nodal_wy_pos, nodal_wy_neg, nodal_wx_sls, nodal_wy_sls):
                        _nmap[_nid_mid] = (0.0, 0.0, 0.0, 0.0, 0.0, 0.0)
                    _lo_id = f"{_cid_sc}__LO"
                    _hi_id = f"{_cid_sc}__HI"
                    _m_lo = FrameMember3D(
                        id=_lo_id, node_i=_orig_m.node_i, node_j=_nid_mid,
                        member_type="column", story_name=_orig_m.story_name,
                        b_mm=_orig_m.b_mm, h_mm=_orig_m.h_mm, E_MPa=_orig_m.E_MPa,
                        nu=_orig_m.nu, axis_dir="Z",
                    )
                    _m_hi = FrameMember3D(
                        id=_hi_id, node_i=_nid_mid, node_j=_orig_m.node_j,
                        member_type="column", story_name=_orig_m.story_name,
                        b_mm=_orig_m.b_mm, h_mm=_orig_m.h_mm, E_MPa=_orig_m.E_MPa,
                        nu=_orig_m.nu, axis_dir="Z",
                    )
                    solve_members[_orig_idx : _orig_idx + 1] = [_m_lo, _m_hi]
                    short_col_split_map[_cid_sc] = (_lo_id, _hi_id)
                    _mid_nids_story.append(_nid_mid)

                if len(_mid_nids_story) == 2:
                    _dcn_id = f"DCN-S{_si_sc + 1}"
                    solve_members.append(
                        FrameMember3D(
                            id=_dcn_id,
                            node_i=_mid_nids_story[0],
                            node_j=_mid_nids_story[1],
                            member_type="beam",
                            story_name=info.stories[_si_sc].name,
                            b_mm=200,
                            h_mm=_dcn_h_sc,
                            E_MPa=E_MPa,
                            axis_dir=("X" if _sdir_sc == "Y" else "Y"),
                        )
                    )
                    short_col_dcn_ids.append(_dcn_id)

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
            end_release=str(getattr(m, "end_release", "fixed_fixed") or "fixed_fixed"),
            ecc_i_m=tuple(getattr(m, "ecc_i_m", (0.0, 0.0, 0.0)) or (0.0, 0.0, 0.0)),
            ecc_j_m=tuple(getattr(m, "ecc_j_m", (0.0, 0.0, 0.0)) or (0.0, 0.0, 0.0)),
            parent_member_id=str(getattr(m, "parent_member_id", "") or ""),
        )
        for m in solve_members
    ]
    _springs_cracked_3d = (
        {
            nid: tuple((1.0 if nid in ssi_base_nids else 0.7) * float(v) for v in sp)
            for nid, sp in nodal_springs_3d.items()
        }  # type: ignore[misc]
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
            if nid not in dst:
                return
            cur = dst[nid]
            dst[nid] = (cur[0] + dfx, cur[1] + dfy, cur[2], cur[3], cur[4], cur[5])

        _eq_x_rows_all = ([eq_res_3d_x.semi_basement_row] if (eq_res_3d_x.semi_basement_row is not None and has_neck) else []) + list(eq_res_3d_x.story_rows)
        for _er in _eq_x_rows_all:
            _lv = int(_er.level_idx)
            _fe = float(_er.force_kN)
            _mz_acc = float(_er.accidental_torsion_kNm)
            _eqx_pairs = []
            for iy, sh in enumerate(y_shares):
                _ix_act = [ix for ix in range(nx) if (_lv, ix, iy) in node_grid and node_grid[(_lv, ix, iy)] in nodal_eqx_pos]
                if _ix_act:
                    _eqx_pairs.append((iy, node_grid[(_lv, _ix_act[0], iy)], node_grid[(_lv, _ix_act[-1], iy)], sh))
            _sh_eqx = sum(p[3] for p in _eqx_pairs)
            if _sh_eqx > 1e-9:
                for _, n_l, n_r, sh in _eqx_pairs:
                    w_sh = sh / _sh_eqx
                    _add_eq_tuple(nodal_eqx_pos, n_l, +_fe * w_sh, 0.0)
                    _add_eq_tuple(nodal_eqx_neg, n_r, -_fe * w_sh, 0.0)
                # Ngẫu lực xoắn ngẫu nhiên e_ai = ±0.05*L_y đặt cân bằng lên 2 hàng biên hoạt động thực tế (ΣΔFx = 0, ΣMz = Mz_acc)
                if _mz_acc > 1e-4 and len(_eqx_pairs) >= 2:
                    iy_lo, nl_lo, nr_lo, _ = _eqx_pairs[0]
                    iy_hi, nl_hi, nr_hi, _ = _eqx_pairs[-1]
                    _span_y_eff = max(0.5, float(ys[iy_hi] - ys[iy_lo]))
                    _fc_x = _mz_acc / _span_y_eff
                    _add_eq_tuple(nodal_eqx_pos, nl_hi, +_fc_x, 0.0)
                    _add_eq_tuple(nodal_eqx_pos, nl_lo, -_fc_x, 0.0)
                    _add_eq_tuple(nodal_eqx_neg, nr_hi, -_fc_x, 0.0)
                    _add_eq_tuple(nodal_eqx_neg, nr_lo, +_fc_x, 0.0)

        _eq_y_rows_all = ([eq_res_3d_y.semi_basement_row] if (eq_res_3d_y.semi_basement_row is not None and has_neck) else []) + list(eq_res_3d_y.story_rows)
        for _er in _eq_y_rows_all:
            _lv = int(_er.level_idx)
            _fe = float(_er.force_kN)
            _mz_acc = float(_er.accidental_torsion_kNm)
            _eqy_pairs = []
            for ix, sh in enumerate(x_shares):
                _iy_act = [iy for iy in range(ny) if (_lv, ix, iy) in node_grid and node_grid[(_lv, ix, iy)] in nodal_eqy_pos]
                if _iy_act:
                    _eqy_pairs.append((ix, node_grid[(_lv, ix, _iy_act[0])], node_grid[(_lv, ix, _iy_act[-1])], sh))
            _sh_eqy = sum(p[3] for p in _eqy_pairs)
            if _sh_eqy > 1e-9:
                for _, n_f, n_b, sh in _eqy_pairs:
                    w_sh = sh / _sh_eqy
                    _add_eq_tuple(nodal_eqy_pos, n_f, 0.0, +_fe * w_sh)
                    _add_eq_tuple(nodal_eqy_neg, n_b, 0.0, -_fe * w_sh)
                if _mz_acc > 1e-4 and len(_eqy_pairs) >= 2:
                    ix_lo, nf_lo, nb_lo, _ = _eqy_pairs[0]
                    ix_hi, nf_hi, nb_hi, _ = _eqy_pairs[-1]
                    _span_x_eff = max(0.5, float(xs[ix_hi] - xs[ix_lo]))
                    _fc_y = _mz_acc / _span_x_eff
                    _add_eq_tuple(nodal_eqy_pos, nf_hi, 0.0, +_fc_y)
                    _add_eq_tuple(nodal_eqy_pos, nf_lo, 0.0, -_fc_y)
                    _add_eq_tuple(nodal_eqy_neg, nb_hi, 0.0, -_fc_y)
                    _add_eq_tuple(nodal_eqy_neg, nb_lo, 0.0, +_fc_y)

    _post = locals()
    for _k in ['_en_tim_3d', '_mass_rows_3d', '_rz_3d', '_springs_cracked_3d', '_used_nids_3d', 'bm_kx_tot', 'bm_ky_tot', 'bm_r_top_kN_m', 'diaph_lvls', 'elev_core_ix_m4', 'elev_core_iy_m4', 'elev_core_modeled', 'eq_res_3d_x', 'eq_res_3d_y', 'ix', 'iy', 'members_cracked', 'modal_3d', 'nodal_eqx_neg', 'nodal_eqx_pos', 'nodal_eqy_neg', 'nodal_eqy_pos', 'nodal_springs_3d', 'nodal_wx_neg', 'nodal_wx_pos', 'nodal_wx_sls', 'nodal_wy_neg', 'nodal_wy_pos', 'nodal_wy_sls', 'short_col_dcn_ids', 'short_col_split_map', 'solve_members', 'solve_nodes', 'ssi_base_nids', 'ssi_res_3d', 'step_ecc_items_3d', 'x_shares', 'y_shares']:
        if _k in _post:
            ctx[_k] = _post[_k]
    return ctx
