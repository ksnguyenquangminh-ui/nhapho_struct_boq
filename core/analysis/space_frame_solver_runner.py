"""Giải toàn bộ tổ hợp ULS/SLS/Động đất/RSA trên Khung không gian 3D (facade sang envelopes builder)."""

from __future__ import annotations

from typing import (
    Any,
    Dict,
    List,
    Optional,
    Tuple,
)
from core.analysis.beam_analysis import StoryDriftCheck, _merge_member_point_loads
from core.analysis.building_analysis import FullBuildingAnalysis
from core.analysis.space_frame_slab_loads import assemble_3d_live_pattern
from core.analysis.space_frame_solver_3d import FrameSolution3D, solve_space_frame_3d
from core.loads.seismic_load import evaluate_seismic_drift_and_pdelta
from core.analysis.space_frame_envelopes_builder import _build_space_frame_3d_envelopes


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
    beam_split_ranges = ctx.get("beam_split_ranges") or {}
    sec_bay_map = ctx.get("sec_bay_map") or {}
    balcony_live_adjustments = ctx.get("balcony_live_adjustments") or []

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
        for m in solve_members:
            if m.member_type != "beam":
                continue
            _pid = str(getattr(m, "parent_member_id", "") or "")
            _u_tt = s_u_tt.get(m.id, s_u_tt.get(_pid, 0.0) if _pid else 0.0)
            _u_ht = s_u_ht.get(m.id, s_u_ht.get(_pid, 0.0) if _pid else 0.0)
            out_u[m.id] = f_tt * _u_tt + f_ht * _u_ht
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

    if beam_split_ranges or sec_bay_map or balcony_live_adjustments:
        from core.analysis.space_frame_secondary_3d import map_live_patterns_for_split_and_secondary_3d
        map_live_patterns_for_split_and_secondary_3d(
            live_pattern_cases, beam_split_ranges, sec_bay_map, udl_ht,
            balcony_live_adjustments=balcony_live_adjustments,
        )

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

    env_ctx: Dict[str, Any] = {
        "_combine_nodal": _combine_nodal,
        "_en_tim_3d": _en_tim_3d,
        "_rz_3d": _rz_3d,
        "_used_nids_3d": _used_nids_3d,
        "active_panels_ht_full": active_panels_ht_full,
        "active_panels_ht_std": active_panels_ht_std,
        "base_level": base_level,
        "beam_ids": beam_ids,
        "beam_meta_map": beam_meta_map,
        "bm_kx_tot": bm_kx_tot,
        "bm_ky_tot": bm_ky_tot,
        "bm_r_top_kN_m": bm_r_top_kN_m,
        "col_active_3d": col_active_3d,
        "col_ids": col_ids,
        "combo_member_loads": combo_member_loads,
        "combo_nodal_loads": combo_nodal_loads,
        "combo_solutions": combo_solutions,
        "combo_table_rows": combo_table_rows,
        "diaph_lvls": diaph_lvls,
        "drift_limit_mm": drift_limit_mm,
        "elev_core_ix_m4": elev_core_ix_m4,
        "elev_core_iy_m4": elev_core_iy_m4,
        "elev_core_modeled": elev_core_modeled,
        "eq_sum_3d": eq_sum_3d,
        "gamma_n": gamma_n,
        "include_seismic": include_seismic,
        "include_wind": include_wind,
        "info": info,
        "level_z": level_z,
        "live_pattern_cases": live_pattern_cases,
        "lt_report": lt_report,
        "max_drift_x_3d": max_drift_x_3d,
        "max_drift_y_3d": max_drift_y_3d,
        "members": members,
        "modal_3d": modal_3d,
        "neck_h": neck_h,
        "neck_ids": neck_ids,
        "nodal_eqx_neg": nodal_eqx_neg,
        "nodal_eqx_pos": nodal_eqx_pos,
        "nodal_eqy_neg": nodal_eqy_neg,
        "nodal_eqy_pos": nodal_eqy_pos,
        "nodal_ht": nodal_ht,
        "nodal_ht_std": nodal_ht_std,
        "nodal_springs_3d": nodal_springs_3d,
        "nodal_tt": nodal_tt,
        "nodal_tt_std": nodal_tt_std,
        "nodal_wx_neg": nodal_wx_neg,
        "nodal_wx_pos": nodal_wx_pos,
        "nodal_wx_sls": nodal_wx_sls,
        "nodal_wy_neg": nodal_wy_neg,
        "nodal_wy_pos": nodal_wy_pos,
        "nodal_wy_sls": nodal_wy_sls,
        "node_by_id": node_by_id,
        "node_grid": node_grid,
        "nodes": nodes,
        "nx": nx,
        "ny": ny,
        "pt_ht": pt_ht,
        "pt_ht_std": pt_ht_std,
        "pt_tt": pt_tt,
        "pt_tt_std": pt_tt_std,
        "res2d_ref": res2d_ref,
        "rigid_diaphragm": rigid_diaphragm,
        "rsa_3d": rsa_3d,
        "short_col_dcn_ids": short_col_dcn_ids,
        "short_col_split_map": short_col_split_map,
        "sls1_n": sls1_n,
        "sls1_p": sls1_p,
        "sls1_u": sls1_u,
        "sls3_sols": sls3_sols,
        "sol_eq_grav_3d": sol_eq_grav_3d,
        "sol_sls1": sol_sls1,
        "sol_sls_wx": sol_sls_wx,
        "sol_sls_wy": sol_sls_wy,
        "solve_members": solve_members,
        "solve_nodes": solve_nodes,
        "ssi_res_3d": ssi_res_3d,
        "stability_3d": stability_3d,
        "step_ecc_items_3d": step_ecc_items_3d,
        "story_drift_x_3d": story_drift_x_3d,
        "story_drift_y_3d": story_drift_y_3d,
        "tie_ids": tie_ids,
        "torsion_ratio_x": torsion_ratio_x,
        "torsion_ratio_y": torsion_ratio_y,
        "udl_ht": udl_ht,
        "udl_ht_std": udl_ht_std,
        "udl_tt": udl_tt,
        "udl_tt_std": udl_tt_std,
        "x_labels": x_labels,
        "y_labels": y_labels,
    }
    return _build_space_frame_3d_envelopes(env_ctx)
