"""Giải toàn bộ tổ hợp ULS/SLS/Động đất/RSA trên Khung không gian 3D & tổng hợp bao nội lực."""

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

from core.analysis.space_frame_setup import _scale_pts

def _solve_space_frame_3d_and_envelopes(ctx: Dict[str, Any]) -> FullBuildingAnalysis:
    _en_tim_3d = ctx["_en_tim_3d"]
    _mass_rows_3d = ctx["_mass_rows_3d"]
    _rz_3d = ctx["_rz_3d"]
    _springs_cracked_3d = ctx["_springs_cracked_3d"]
    _used_nids_3d = ctx["_used_nids_3d"]
    active_panels_ht_full = ctx["active_panels_ht_full"]
    active_panels_ht_std = ctx["active_panels_ht_std"]
    all_beam_ids_3d = ctx["all_beam_ids_3d"]
    ax = ctx["ax"]
    base_level = ctx["base_level"]
    beam_ids = ctx["beam_ids"]
    beam_meta_map = ctx["beam_meta_map"]
    bm_kx_tot = ctx["bm_kx_tot"]
    bm_ky_tot = ctx["bm_ky_tot"]
    bm_r_top_kN_m = ctx["bm_r_top_kN_m"]
    col_active_3d = ctx["col_active_3d"]
    col_ids = ctx["col_ids"]
    diaph_lvls = ctx["diaph_lvls"]
    elev_core_ix_m4 = ctx["elev_core_ix_m4"]
    elev_core_iy_m4 = ctx["elev_core_iy_m4"]
    elev_core_modeled = ctx["elev_core_modeled"]
    eq_res_3d_x = ctx["eq_res_3d_x"]
    eq_res_3d_y = ctx["eq_res_3d_y"]
    finishing_layers = ctx["finishing_layers"]
    gamma_n = ctx["gamma_n"]
    include_seismic = ctx["include_seismic"]
    include_wind = ctx["include_wind"]
    info = ctx["info"]
    ix = ctx["ix"]
    iy = ctx["iy"]
    level_z = ctx["level_z"]
    lt_report = ctx["lt_report"]
    members = ctx["members"]
    members_cracked = ctx["members_cracked"]
    modal_3d = ctx["modal_3d"]
    neck_h = ctx["neck_h"]
    neck_ids = ctx["neck_ids"]
    nodal_eqx_neg = ctx["nodal_eqx_neg"]
    nodal_eqx_pos = ctx["nodal_eqx_pos"]
    nodal_eqy_neg = ctx["nodal_eqy_neg"]
    nodal_eqy_pos = ctx["nodal_eqy_pos"]
    nodal_ht = ctx["nodal_ht"]
    nodal_ht_std = ctx["nodal_ht_std"]
    nodal_springs_3d = ctx["nodal_springs_3d"]
    nodal_tt = ctx["nodal_tt"]
    nodal_tt_std = ctx["nodal_tt_std"]
    nodal_wx_neg = ctx["nodal_wx_neg"]
    nodal_wx_pos = ctx["nodal_wx_pos"]
    nodal_wx_sls = ctx["nodal_wx_sls"]
    nodal_wy_neg = ctx["nodal_wy_neg"]
    nodal_wy_pos = ctx["nodal_wy_pos"]
    nodal_wy_sls = ctx["nodal_wy_sls"]
    node_by_id = ctx["node_by_id"]
    node_grid = ctx["node_grid"]
    nodes = ctx["nodes"]
    nx = ctx["nx"]
    ny = ctx["ny"]
    pt_ht = ctx["pt_ht"]
    pt_ht_std = ctx["pt_ht_std"]
    pt_tt = ctx["pt_tt"]
    pt_tt_std = ctx["pt_tt_std"]
    res2d_ref = ctx["res2d_ref"]
    rigid_diaphragm = ctx["rigid_diaphragm"]
    slab_live_panels_3d = ctx["slab_live_panels_3d"]
    solve_members = ctx["solve_members"]
    solve_nodes = ctx["solve_nodes"]
    tie_ids = ctx["tie_ids"]
    udl_ht = ctx["udl_ht"]
    udl_ht_std = ctx["udl_ht_std"]
    udl_tt = ctx["udl_tt"]
    udl_tt_std = ctx["udl_tt_std"]
    x_labels = ctx["x_labels"]
    x_shares = ctx["x_shares"]
    y_labels = ctx["y_labels"]
    y_shares = ctx["y_shares"]
    ssi_res_3d = ctx.get("ssi_res_3d") or {}
    ssi_base_nids = ctx.get("ssi_base_nids") or set()
    step_ecc_items_3d = ctx.get("step_ecc_items_3d") or []
    short_col_split_map = ctx.get("short_col_split_map") or {}
    short_col_dcn_ids = ctx.get("short_col_dcn_ids") or []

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

    # Hàm dựng bảng lệch tầng 3D (chỉ tính trên các nút có phần tử nối vào — loại nút cô lập ở Tầng Tum)
    _active_3d_nids = {m.node_i for m in solve_members} | {m.node_j for m in solve_members}

    def _build_story_drifts(sol_w: Optional[FrameSolution3D], dir_idx: int) -> Tuple[float, List[StoryDriftCheck], float, List[float]]:
        if sol_w is None:
            return 0.0, [], 1.0, []
        checks: List[StoryDriftCheck] = []
        avg_drifts: List[float] = []
        vals_lvl0 = [
            abs(sol_w.displacements[node_grid[(0, ix, iy)]][dir_idx]) * 1000.0
            for iy in range(ny)
            for ix in range(nx)
            if node_grid[(0, ix, iy)] in _active_3d_nids and node_grid[(0, ix, iy)] in sol_w.displacements
        ]
        prev_u = float(max(vals_lvl0)) if vals_lvl0 else 0.0
        prev_u_avg = float(sum(vals_lvl0) / max(len(vals_lvl0), 1)) if vals_lvl0 else 0.0
        max_top = 0.0
        max_torsion_ratio = 1.0
        for s_idx, st_cfg in enumerate(info.stories):
            lvl = s_idx + 1
            vals = [
                abs(sol_w.displacements[node_grid[(lvl, ix, iy)]][dir_idx]) * 1000.0
                for iy in range(ny)
                for ix in range(nx)
                if node_grid[(lvl, ix, iy)] in _active_3d_nids and node_grid[(lvl, ix, iy)] in sol_w.displacements
            ]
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

        _split_pair = short_col_split_map.get(cid)
        _seg_ids = list(_split_pair) if _split_pair is not None else [cid]

        for code, sol in combo_solutions.items():
            _mfs = [sol.member_forces[sid] for sid in _seg_ids if sid in sol.member_forces]
            if not _mfs:
                continue
            n_val = max(x.N_max_comp_kN for x in _mfs)
            mx_v = max(x.Mx_col_max_kNm for x in _mfs)
            my_v = max(x.My_col_max_kNm for x in _mfs)
            vx_v = max(x.Vx_col_max_kN for x in _mfs)
            vy_v = max(x.Vy_col_max_kN for x in _mfs)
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
            vx_max = max(vx_max, vx_v)
            vy_max = max(vy_max, vy_v)

        # Hợp nhất đáp ứng Phổ phản ứng đa mode RSA (G_k + psi_2*Q_k ± E_RSA) cho cột khi bật RSA-CQC/SRSS
        _rsa_cols_map = rsa_3d.get("col_rsa_forces") or {}
        if sol_eq_grav_3d is not None and any(sid in _rsa_cols_map for sid in _seg_ids):
            for sid in _seg_ids:
                if sid not in _rsa_cols_map or sid not in sol_eq_grav_3d.member_forces:
                    continue
                _cg = sol_eq_grav_3d.member_forces[sid]
                _cr = _rsa_cols_map[sid]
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

        _col_len_3d = sum(
            combo_solutions["ULS-1"].member_forces[sid].length_m
            for sid in _seg_ids
            if sid in combo_solutions["ULS-1"].member_forces
        )
        return ColumnEnvelope(
            member_id=cid,
            axis_label=ax_lbl,
            story_name=m_obj.story_name,
            height_m=round(_col_len_3d, 3),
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
            if not col_active_3d[(ix, iy)]:
                continue
            ax = make_column_axis_id(x_labels[ix], y_labels[iy])
            nid_b = node_grid[(base_level, ix, iy)]
            if nid_b not in combo_solutions["ULS-1"].reactions:
                continue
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
        "use_eccentric_fem_coords": bool(getattr(info, "use_eccentric_fem_coords", False)),
        "short_col_fem_enabled": bool(short_col_split_map),
        "ssi_enabled": bool(ssi_res_3d.get("enabled")),
    }

    # Tổng hợp kết quả & thuyết minh 3 tính năng Đợt 28B (SSI 6 DOF, Cột ngắn H/2, Giật cấp cột)
    ssi_summary_3d: Dict[str, Any] = {}
    if ssi_res_3d.get("enabled"):
        _settle_rows = []
        _w_vals = []
        for _r_ssi in ssi_res_3d.get("rows", []):
            _ax_r = str(_r_ssi["axis_id"])
            _match_s = next((s for s in all_sups_3d if s.axis_label == _ax_r), None)
            _w_mm = 0.0
            if _match_s is not None and _match_s.node_id in sol_sls1.displacements:
                _w_mm = round(abs(float(sol_sls1.displacements[_match_s.node_id][2])) * 1000.0, 2)
                _w_vals.append(_w_mm)
            _settle_rows.append({
                **_r_ssi,
                "N_std_kN": round(float(_match_s.N_std_kN), 1) if _match_s is not None else 0.0,
                "w_elastic_mm": _w_mm,
            })
        _w_max = round(max(_w_vals), 2) if _w_vals else 0.0
        _w_min = round(min(_w_vals), 2) if _w_vals else 0.0
        _dw = round(_w_max - _w_min, 2)
        ssi_summary_3d = {
            **{k: v for k, v in ssi_res_3d.items() if k != "springs_by_axis"},
            "rows": _settle_rows,
            "max_settlement_mm": _w_max,
            "min_settlement_mm": _w_min,
            "diff_settlement_mm": _dw,
            "memo_md": (
                str(ssi_res_3d.get("memo_md", ""))
                + f"\n- **Kết quả lún đàn hồi SLS-1 từ FEM 3D:** $w_{{\\max}} = \\mathbf{{{_w_max:.2f}\\text{{ mm}}}}$, "
                f"$w_{{\\min}} = {_w_min:.2f}\\text{{ mm}}$, độ lún lệch cực đại $\\Delta w = \\mathbf{{{_dw:.2f}\\text{{ mm}}}}$."
            ),
        }

    short_col_summary_3d: Dict[str, Any] = {}
    if short_col_split_map:
        _sc_col_map = {c.member_id: c for c in all_cols_3d}
        _sc_rows = []
        for _sc_cid in sorted(short_col_split_map.keys()):
            _ce = _sc_col_map.get(_sc_cid)
            if _ce is not None:
                _sc_rows.append({
                    "col_id": _sc_cid,
                    "story_name": _ce.story_name,
                    "axis_label": _ce.axis_label,
                    "H_short_m": round(0.5 * float(_ce.height_m), 2),
                    "V_max_kN": round(float(_ce.V_max_kN), 2),
                    "M_max_kNm": round(float(_ce.M_max_kNm), 2),
                })
        _v_sc_peak = round(max((r["V_max_kN"] for r in _sc_rows), default=0.0), 2)
        short_col_summary_3d = {
            "enabled": True,
            "split_col_ids": sorted(short_col_split_map.keys()),
            "dcn_ids": list(short_col_dcn_ids),
            "rows": _sc_rows,
            "max_V_short_kN": _v_sc_peak,
            "memo_md": (
                "#### 🪜 Thuyết minh Cột ngắn chiếu nghỉ cầu thang trong FEM 3D (TCVN 9386:2012 §5.4.3 & TCVN 5574:2018)\n\n"
                f"- **Mô hình hóa:** Đã chèn nút trung gian tại cao độ $z + H/2$ trên **{len(_sc_rows)} đoạn cột ôm chiếu nghỉ** "
                f"và nối trực tiếp **{len(short_col_dcn_ids)} thanh dầm chiếu nghỉ** (`{', '.join(short_col_dcn_ids[:6])}`) vào ma trận độ cứng 3D.\n"
                f"- **Kết quả lực cắt cực đại cột ngắn:** $V_{{\\text{{short}},\\max}} = \\mathbf{{{_v_sc_peak:.2f}\\text{{ kN}}}}$ (đã nạp thẳng vào bao nội lực thiết kế cốt đai Bước 4 — bắt buộc thắt đai dày $a100$ móc $135^\\circ$ suốt toàn thân cột ngắn)."
            ),
        }

    step_ecc_summary_3d: Dict[str, Any] = {}
    if bool(getattr(info, "use_eccentric_fem_coords", False)):
        _max_dm_step = round(
            max((max(abs(x["dMx_kNm"]), abs(x["dMy_kNm"])) for x in step_ecc_items_3d), default=0.0),
            2,
        )
        step_ecc_summary_3d = {
            "enabled": True,
            "count": len(step_ecc_items_3d),
            "max_dM_kNm": _max_dm_step,
            "items": list(step_ecc_items_3d),
            "memo_md": (
                "#### 🏛️ Thuyết minh Tọa độ tâm cột thực SSOT & Ngẫu lực giật cấp cột (TCVN 5574:2018 §8.1.2.4)\n\n"
                "- **Nhịp tim–tim thực tế:** Toàn bộ nút khung 3D đã đặt theo tâm cột thực ép biên từ Tab 1.\n"
                f"- **Ngẫu lực giật cấp $\\Delta M = N \\cdot \\Delta e$:** Phát hiện **{len(step_ecc_items_3d)} vị trí cột giảm tiết diện ép biên** "
                f"(mô-men lệch tâm giật cấp lớn nhất $\\Delta M_{{\\max}} = \\mathbf{{{_max_dm_step:.2f}\\text{{ kN·m}}}}$, đã nạp trực tiếp vào tải nút tĩnh tải ULS/SLS)."
            ),
        }
    space_summary["ssi_summary"] = ssi_summary_3d
    space_summary["short_col_summary"] = short_col_summary_3d
    space_summary["step_ecc_summary"] = step_ecc_summary_3d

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
        "nodes": [n for n in nodes if n.id in _used_nids_3d],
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
            "use_eccentric_fem_coords": bool(getattr(info, "use_eccentric_fem_coords", False)),
            "enable_short_column_fem_3d": bool(getattr(info, "enable_short_column_fem_3d", False)),
            "enable_ssi_foundation_springs": bool(getattr(info, "enable_ssi_foundation_springs", False)),
            "ssi_summary": ssi_summary_3d,
            "short_col_summary": short_col_summary_3d,
            "step_ecc_summary": step_ecc_summary_3d,
        },
        rsa_analysis=rsa_3d,
        stability_summary=stability_3d,
    )
