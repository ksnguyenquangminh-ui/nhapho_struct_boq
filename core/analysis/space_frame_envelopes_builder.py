"""Tổng hợp Envelopes Dầm, Đà kiềng, Cột, Cổ móng & Phản lực Móng từ kết quả FEM 3D."""

from __future__ import annotations

from typing import (
    Any,
    Dict,
    List,
)
from core.analysis.beam_analysis import (
    BeamEnvelope,
    ColumnEnvelope,
    SupportReactionEnvelope,
)
from core.analysis.building_analysis import FullBuildingAnalysis
from core.analysis.space_frame_solver_3d import FrameSolution3D
from models.project_model import make_column_axis_id


def _build_space_frame_3d_envelopes(env_ctx: Dict[str, Any]) -> FullBuildingAnalysis:
    _combine_nodal = env_ctx["_combine_nodal"]
    _en_tim_3d = env_ctx["_en_tim_3d"]
    _rz_3d = env_ctx["_rz_3d"]
    _used_nids_3d = env_ctx["_used_nids_3d"]
    active_panels_ht_full = env_ctx["active_panels_ht_full"]
    active_panels_ht_std = env_ctx["active_panels_ht_std"]
    base_level = env_ctx["base_level"]
    beam_ids = env_ctx["beam_ids"]
    beam_meta_map = env_ctx["beam_meta_map"]
    bm_kx_tot = env_ctx["bm_kx_tot"]
    bm_ky_tot = env_ctx["bm_ky_tot"]
    bm_r_top_kN_m = env_ctx["bm_r_top_kN_m"]
    col_active_3d = env_ctx["col_active_3d"]
    col_ids = env_ctx["col_ids"]
    combo_member_loads = env_ctx["combo_member_loads"]
    combo_nodal_loads = env_ctx["combo_nodal_loads"]
    combo_solutions = env_ctx["combo_solutions"]
    combo_table_rows = env_ctx["combo_table_rows"]
    diaph_lvls = env_ctx["diaph_lvls"]
    drift_limit_mm = env_ctx["drift_limit_mm"]
    elev_core_ix_m4 = env_ctx["elev_core_ix_m4"]
    elev_core_iy_m4 = env_ctx["elev_core_iy_m4"]
    elev_core_modeled = env_ctx["elev_core_modeled"]
    eq_sum_3d = env_ctx["eq_sum_3d"]
    gamma_n = env_ctx["gamma_n"]
    include_seismic = env_ctx["include_seismic"]
    include_wind = env_ctx["include_wind"]
    info = env_ctx["info"]
    level_z = env_ctx["level_z"]
    live_pattern_cases = env_ctx["live_pattern_cases"]
    lt_report = env_ctx["lt_report"]
    max_drift_x_3d = env_ctx["max_drift_x_3d"]
    max_drift_y_3d = env_ctx["max_drift_y_3d"]
    members = env_ctx["members"]
    modal_3d = env_ctx["modal_3d"]
    neck_h = env_ctx["neck_h"]
    neck_ids = env_ctx["neck_ids"]
    nodal_eqx_neg = env_ctx["nodal_eqx_neg"]
    nodal_eqx_pos = env_ctx["nodal_eqx_pos"]
    nodal_eqy_neg = env_ctx["nodal_eqy_neg"]
    nodal_eqy_pos = env_ctx["nodal_eqy_pos"]
    nodal_ht = env_ctx["nodal_ht"]
    nodal_ht_std = env_ctx["nodal_ht_std"]
    nodal_springs_3d = env_ctx["nodal_springs_3d"]
    nodal_tt = env_ctx["nodal_tt"]
    nodal_tt_std = env_ctx["nodal_tt_std"]
    nodal_wx_neg = env_ctx["nodal_wx_neg"]
    nodal_wx_pos = env_ctx["nodal_wx_pos"]
    nodal_wx_sls = env_ctx["nodal_wx_sls"]
    nodal_wy_neg = env_ctx["nodal_wy_neg"]
    nodal_wy_pos = env_ctx["nodal_wy_pos"]
    nodal_wy_sls = env_ctx["nodal_wy_sls"]
    node_by_id = env_ctx["node_by_id"]
    node_grid = env_ctx["node_grid"]
    nodes = env_ctx["nodes"]
    nx = env_ctx["nx"]
    ny = env_ctx["ny"]
    pt_ht = env_ctx["pt_ht"]
    pt_ht_std = env_ctx["pt_ht_std"]
    pt_tt = env_ctx["pt_tt"]
    pt_tt_std = env_ctx["pt_tt_std"]
    res2d_ref = env_ctx["res2d_ref"]
    rigid_diaphragm = env_ctx["rigid_diaphragm"]
    rsa_3d = env_ctx["rsa_3d"]
    short_col_dcn_ids = env_ctx["short_col_dcn_ids"]
    short_col_split_map = env_ctx["short_col_split_map"]
    sls1_n = env_ctx["sls1_n"]
    sls1_p = env_ctx["sls1_p"]
    sls1_u = env_ctx["sls1_u"]
    sls3_sols = env_ctx["sls3_sols"]
    sol_eq_grav_3d = env_ctx["sol_eq_grav_3d"]
    sol_sls1 = env_ctx["sol_sls1"]
    sol_sls_wx = env_ctx["sol_sls_wx"]
    sol_sls_wy = env_ctx["sol_sls_wy"]
    solve_members = env_ctx["solve_members"]
    solve_nodes = env_ctx["solve_nodes"]
    ssi_res_3d = env_ctx["ssi_res_3d"]
    stability_3d = env_ctx["stability_3d"]
    step_ecc_items_3d = env_ctx["step_ecc_items_3d"]
    story_drift_x_3d = env_ctx["story_drift_x_3d"]
    story_drift_y_3d = env_ctx["story_drift_y_3d"]
    tie_ids = env_ctx["tie_ids"]
    torsion_ratio_x = env_ctx["torsion_ratio_x"]
    torsion_ratio_y = env_ctx["torsion_ratio_y"]
    udl_ht = env_ctx["udl_ht"]
    udl_ht_std = env_ctx["udl_ht_std"]
    udl_tt = env_ctx["udl_tt"]
    udl_tt_std = env_ctx["udl_tt_std"]
    x_labels = env_ctx["x_labels"]
    y_labels = env_ctx["y_labels"]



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
    # Đợt 103B: Lấy trực tiếp nội lực bao 3D (6 DOF, gồm mô-men uốn, cắt & xoắn T) cho các Dầm phụ/Console/Môi đã lắp vào ma trận 3D
    _sec_3d_mids = [
        mid for mid, meta in beam_meta_map.items()
        if meta.get("is_sec_3d") and mid not in beam_ids and all(mid in sol.member_forces for sol in combo_solutions.values())
    ]
    _covered_2d_dp_ids = set()
    for _smid in _sec_3d_mids:
        all_beams_3d.append(_build_beam_env(_smid))
        _orig2d = str(beam_meta_map[_smid].get("orig_2d_id") or _smid)
        _covered_2d_dp_ids.add(_orig2d)
        _covered_2d_dp_ids.add(_smid)
    # Dự phòng: chỉ mượn bao 2D cho dầm phụ nào chưa liên thông vào lưới 3D
    for dp_env in res2d_ref.all_beam_envelopes:
        if dp_env.beam_type == "Dầm phụ" and dp_env.member_id not in _covered_2d_dp_ids:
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
        "n_nodes": len(solve_nodes),
        "n_members": len(solve_members),
        "n_dofs": 6 * len(solve_nodes),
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
