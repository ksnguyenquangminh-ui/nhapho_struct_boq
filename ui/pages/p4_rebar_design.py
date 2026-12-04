"""Trang 4: Thiết kế cốt thép Sàn, Dầm, Cột, Cổ móng, Đà kiềng, Móng, Cầu thang và Cấu kiện phụ."""

from ui.components.model_3d_viewer import render_building_3d_expander
from core.design.section_upsizer import (
    apply_section_upsize_plan,
    suggest_failed_beams_upsize_plan,
    suggest_failed_columns_upsize_plan,
)
from models.project_model import get_story_slab_level_name
"""Trang 4: Thiết kế, bố trí cốt thép & thuyết minh đồng bộ toàn công trình (Sàn, Dầm, Cột 2 phương, Móng, Thang)."""

import hashlib
import inspect
import json
import logging
from dataclasses import asdict
from typing import Any, Dict, List, Tuple

import pandas as pd
import streamlit as st

logger = logging.getLogger(__name__)

from config.load_standards import IMPORTANCE_FACTORS, LIVE_LOAD_PRESETS
from core.analysis.load_transfer import build_bay_subpanels, build_full_load_transfer_report, compute_all_column_base_loads
from core.analysis.slab_analysis import EDGE_CONDITION_LABELS
from core.design.aux_elements import design_lintel, design_underground_tank
from core.design.beam_design import design_beam
from core.design.advanced_tcvn_checks import (
    check_beam_end_anchorage_tcvn5574,
    check_beam_sls_tcvn5574,
    check_column_biaxial_tcvn5574,
    plot_column_nm_interaction_2d,
)
from core.design.continuous_beam_design import apply_continuous_beam_design_rules, group_beam_lines
from core.design.column_design import design_column, design_column_biaxial
from core.design.foundation_design import (
    design_isolated_footing,
    design_pile_cap,
    design_strip_footing,
    ensure_pile_cap_cage_fields,
)
from core.design.slab_design import design_slab_panel
from core.design.stair_design import STAIR_TYPE_OPTIONS, calc_stairwell_plan_loads, design_staircase, design_two_flight_staircase
from core.loads.dead_live_load import (
    calc_slab_partition_wall_equiv_load,
    get_default_finishing_layers,
    resolve_finishing_layers_for_preset,
)
from models.geometry_model import BuildingGeometry, SlabPanel
from models.project_model import (
    ProjectInfo,
    make_beam_full_id,
    make_column_axis_id,
    make_column_full_id,
    make_foundation_id,
    make_slab_panel_id,
    make_story_tag,
)
from models.result_model import ProjectResults
from ui.components.metric_cards import render_design_status_cards
from ui.components.rebar_override_panel import (
    reapply_saved_overrides,
    render_beam_override_panel,
    render_column_override_panel,
    render_foundation_override_panel,
    render_slab_override_panel,
    render_stair_override_panel,
)
from ui.ui_helpers import (
    render_action_button_marker,
    render_input_auto_legend,
    render_lazy_tab_bar,
    render_zone_header,
)
from utils.calc_notes import (
    build_aux_calc_memo,
    build_beam_calc_memo,
    build_column_calc_memo,
    build_foundation_calc_memo,
    build_slab_calc_memo,
    build_stair_calc_memo,
)
from utils.plotting import plot_beam_section, plot_column_section
from ui.components.rebar_drawings_2d import (
    plot_beam_longitudinal_2d,
    plot_continuous_beam_longitudinal_2d,
    plot_column_elevation_2d,
    plot_foundation_detail_2d,
    plot_slab_cross_section_x_2d,
    plot_slab_long_section_y_2d,
    plot_slab_rebar_plan_2d,
    plot_stair_plan_schematic_2d,
    plot_stair_section_2d,
)
from utils.validators import (
    calc_anchorage_and_lap,
    validate_beam_detailing,
    validate_column_detailing,
)
from ui.components.foundation_advanced_view import render_foundation_settlement_and_strap_panel
from core.workflow_state import commit_node, evaluate_node_status, navigate_to_node
from ui.workflow_ui import inject_workflow_css, render_confirm_and_nav_bar
from ui.components.step4_failure_advisor import (
    collect_failed_elements,
    compute_step4_results_sig,
    render_step4_failure_advisor_panel,
)

_fragment = getattr(st, "fragment", lambda fn: fn)
_PLOTLY_CFG = {"scrollZoom": True, "doubleClick": "reset", "displayModeBar": "hover", "displaylogo": False}
_SLAB_DESIGN_PARAMS = set(inspect.signature(design_slab_panel).parameters.keys())

# Tái xuất các khối chức năng đã tách để bảo toàn 100% tương thích import cũ
from ui.components.p4_design_helpers import (
    _compute_sync_sig,
    _check_step3_sync_warnings,
    _autogenerate_slabs_with_keys,
    _autogenerate_slabs_from_grid,
    _calc_beam_balcony_torsion_kNm,
    _extract_fnd_biaxial_moments,
    _format_prelim_fnd_label,
    _design_column_two_directions_uniaxial,
    _design_column_two_directions,
    _compute_stairwell_sync_sig,
    _compute_structural_sig_p4,
    design_neck_columns_and_tie_beams,
)
from ui.components.p4_slab_beam_tabs import (
    _render_slab_design_tab,
    _render_beam_design_tab,
)
from ui.components.p4_column_tab import (
    _render_column_psi_guide,
    _render_column_design_tab,
)
from ui.components.p4_found_stair_aux_tab import (
    _render_foundation_subtab,
    _render_stair_subtab,
    _render_aux_subtab,
    _render_found_stair_aux_tab,
)


def _run_all_step4_design(info: ProjectInfo, geom: BuildingGeometry, results: ProjectResults, ver: int) -> Dict[str, Any]:
    """Chạy đồng bộ 1 chạm toàn bộ chuỗi: (FEM Bước 3 nếu cũ) -> Sàn -> Dầm -> Cột -> Móng -> Cầu thang."""
    from core.analysis.building_analysis import analyze_full_building
    from core.analysis.space_frame_analysis import analyze_full_building_3d

    layers = st.session_state.get("slab_layers", get_default_finishing_layers())
    cur_sig = _compute_sync_sig(info, layers)
    struct_sig = _compute_structural_sig_p4(info, layers)
    want_mode = str(getattr(info, "analysis_mode", "2D") or "2D").upper()
    if want_mode not in ("2D", "3D"):
        want_mode = "2D"

    # 1. Đảm bảo nội lực FEM Bước 3 đã mới nhất & đúng nguồn 2D/3D đã chọn
    full_res = st.session_state.get("building_analysis")
    cur_res_mode = str(getattr(full_res, "analysis_mode", "2D") or "2D").upper() if full_res is not None else ""
    fem_recomputed = False
    if (
        full_res is None
        or cur_res_mode != want_mode
        or st.session_state.get("_p3_solved_sig") != struct_sig
        or _check_step3_sync_warnings(info, full_res)
    ):
        inc_wind = bool(st.session_state.get(f"p3_inc_wind_{ver}", True))
        use_wall = bool(st.session_state.get(f"p3_use_wall_{ver}", True))
        inc_seismic = bool(
            st.session_state.get(
                f"p3_inc_seismic_{ver}",
                bool(getattr(getattr(info, "seismic", None), "enabled", False)),
            )
        )
        res2d = analyze_full_building(
            info=info,
            finishing_layers=layers,
            include_wind=inc_wind,
            use_wall_layout=use_wall,
            include_seismic=inc_seismic,
        )
        st.session_state["building_analysis_2d"] = res2d
        if want_mode == "3D":
            rigid_diaph = bool(getattr(info, "rigid_diaphragm_3d", True))
            full_res = analyze_full_building_3d(
                info=info,
                finishing_layers=layers,
                include_wind=inc_wind,
                use_wall_layout=use_wall,
                rigid_diaphragm=rigid_diaph,
                res2d_ref=res2d,
                include_seismic=inc_seismic,
            )
            st.session_state["building_analysis_3d"] = full_res
        else:
            full_res = res2d
        st.session_state.building_analysis = full_res
        st.session_state._p3_solved_sig = struct_sig
        st.session_state._p3_solved_opts = (inc_wind, use_wall, inc_seismic)
        st.session_state._p3_active_mode = want_mode
        st.session_state.pop("_p3_eq_cache_id", None)
        if full_res.frame_bundles:
            st.session_state.frame_bundle = next(iter(full_res.frame_bundles.values()))
        fem_recomputed = True

    # 2. Bản sàn BTCT (đồng bộ ô sàn từ Tab 1 + Preset hoàn thiện & tường ngăn Tab 2)
    expected_slabs, bay_key_map = _autogenerate_slabs_with_keys(info)
    prev_edge_map = {(s.story_name, s.id): s.edge_condition for s in (geom.slabs or [])}
    for sp in expected_slabs:
        if (sp.story_name, sp.id) in prev_edge_map:
            sp.edge_condition = prev_edge_map[(sp.story_name, sp.id)]
    geom.slabs = expected_slabs
    partition_load = 0.0
    bc_railing_load = max(0.0, float(getattr(info, "balcony_railing_kN_m", 0.0) or 0.0))

    story_tag_map = {st_cfg.name: make_story_tag(idx) for idx, st_cfg in enumerate(info.stories)}
    computed_slabs: List[Dict[str, Any]] = []
    for panel in geom.slabs:
        panel_layers = layers
        preset_lbl = "Mặc định"
        extra_part_gk = partition_load
        extra_dead_gk = 0.0
        qk_ov: float | None = None

        mapped = bay_key_map.get((panel.story_name, panel.id))
        if mapped is not None:
            s_idx, b_key, eff_area = mapped
            st_cfg = info.stories[s_idx]
            bay_cfg = info.get_bay_load_config(st_cfg, b_key)
            preset_lbl = bay_cfg.finishing_preset
            panel_layers = resolve_finishing_layers_for_preset(
                bay_cfg.finishing_preset,
                custom_presets=info.finishing_presets,
                fallback_layers=layers,
            )
            pw_res = calc_slab_partition_wall_equiv_load(
                info.get_bay_partition_walls(st_cfg, b_key),
                max(eff_area, 1e-6),
            )
            spec_gk_m2 = sum(
                max(0.0, float(sp.gk_kN))
                for sp in info.special_loads
                if sp.story_index == s_idx and sp.bay_key == b_key
            ) / max(eff_area, 1e-6)
            spec_qk_m2 = sum(
                max(0.0, float(sp.qk_kN))
                for sp in info.special_loads
                if sp.story_index == s_idx and sp.bay_key == b_key
            ) / max(eff_area, 1e-6)
            extra_part_gk += float(bay_cfg.partition_equiv_kN_m2) + float(pw_res["equiv_gk_kN_m2"])
            extra_dead_gk = float(bay_cfg.extra_dead_kN_m2) + float(spec_gk_m2)
            if bay_cfg.qk_override_kN_m2 >= 0.0:
                qk_ov = float(bay_cfg.qk_override_kN_m2) + float(spec_qk_m2)
            elif spec_qk_m2 > 0.0:
                base_qk = LIVE_LOAD_PRESETS.get(panel.usage, LIVE_LOAD_PRESETS["A1_PHONG_O"]).qk_kN_m2
                qk_ov = round(base_qk + float(spec_qk_m2), 3)

        call_kwargs: Dict[str, Any] = {
            "panel": panel,
            "concrete_grade": info.materials.concrete_grade,
            "rebar_grade": info.materials.slab_rebar_grade,
            "finishing_layers": panel_layers,
            "partition_load_kN_m2": round(extra_part_gk + (0.0 if "extra_dead_kN_m2" in _SLAB_DESIGN_PARAMS else extra_dead_gk), 3),
            "cantilever_edge_line_load_kN_m": bc_railing_load if panel.edge_condition == "cong_xon" else 0.0,
        }
        if "extra_dead_kN_m2" in _SLAB_DESIGN_PARAMS:
            call_kwargs["extra_dead_kN_m2"] = round(extra_dead_gk, 3)
        if "qk_override_kN_m2" in _SLAB_DESIGN_PARAMS and qk_ov is not None:
            call_kwargs["qk_override_kN_m2"] = qk_ov
        if "gamma_n" in _SLAB_DESIGN_PARAMS:
            call_kwargs["gamma_n"] = float(IMPORTANCE_FACTORS.get(info.importance_class, 1.0))

        d_sl = design_slab_panel(**call_kwargs).to_dict()
        s_tag = story_tag_map.get(panel.story_name, "")
        d_sl["full_panel_id"] = f"{d_sl['panel_id']}-{s_tag}" if s_tag and not d_sl["panel_id"].endswith(f"-{s_tag}") else d_sl["panel_id"]
        d_sl["finishing_preset"] = preset_lbl
        d_sl["partition_extra_gk_kN_m2"] = round(extra_part_gk + extra_dead_gk, 2)
        if mapped is not None:
            s_idx_m, b_key_m, eff_area_m = mapped
            d_sl["bay_key"] = b_key_m
            d_sl["net_area_m2"] = round(float(eff_area_m), 3)
            if "-" in str(b_key_m) and not str(b_key_m).startswith("BC"):
                try:
                    _ix_m, _iy_m = [int(v) for v in str(b_key_m).split("-", 1)]
                    _sw_g = info.analyze_bay_stairwell_geometry(s_idx_m, _ix_m, _iy_m)
                    d_sl["stair_opening_area_m2"] = round(float(_sw_g["sw_area_m2"]), 3)
                    d_sl["opening_deducted_in_dims"] = bool(_sw_g["opening_deducted_in_dims"])
                    d_sl["unsubtracted_void_m2"] = round(float(_sw_g["unsubtracted_void_m2"]), 3)
                    if _sw_g["sw_rect"] is not None:
                        d_sl["stair_opening_rect_m"] = [round(float(v), 3) for v in _sw_g["sw_rect"]]
                        d_sl["opening_free_edges"] = list(_sw_g["free_edges"])
                    _gt_ops_m = [
                        op for op in (getattr(info.stories[s_idx_m], "slab_openings", None) or [])
                        if isinstance(op, dict) and str(op.get("bay_key", "")) == str(b_key_m)
                    ]
                    if _gt_ops_m:
                        _gt_a_m = round(sum(max(0.0, float(o.get("width_m", 0.0) or 0.0)) * max(0.0, float(o.get("length_m", 0.0) or 0.0)) for o in _gt_ops_m), 3)
                        d_sl["gt_opening_area_m2"] = _gt_a_m
                        d_sl["unsubtracted_void_m2"] = round(float(d_sl.get("unsubtracted_void_m2", 0.0) or 0.0) + _gt_a_m, 3)
                        d_sl["opening_rebar_note"] = f"Lỗ mở giếng trời ({_gt_a_m:.2f} m²): gia cường 2Ø12 mỗi cạnh lỗ (TCVN 5574:2018)"
                except Exception as exc:
                    logger.warning("Không thể phân tích hình học lỗ mở cầu thang cho ô sàn %s (tầng %s): %s", b_key_m, s_idx_m, exc)
        computed_slabs.append(d_sl)

    from core.design.slab_continuity import apply_continuous_slab_support_balancing
    apply_continuous_slab_support_balancing(info, computed_slabs)
    results.slab_results = computed_slabs
    reapply_saved_overrides(info, results, "slab")
    st.session_state.p4_slab_sync_sig = cur_sig

    # 3. Toàn bộ Dầm (DC + DD + DP) + Quy tắc Dầm liên tục
    designed_beams: List[Dict[str, Any]] = []
    for b_env in full_res.all_beam_envelopes:
        _t_bc, _t_bc_ctx = _calc_beam_balcony_torsion_kNm(info, b_env, layers, railing_line_load_kN_m=bc_railing_load)
        _t_3d = abs(float(getattr(b_env, "T_max_kNm", 0.0) or 0.0))
        if _t_3d > _t_bc + 1e-4:
            _t_kNm = round(_t_3d, 3)
            _t_ctx = f"Xoắn khung không gian 3D FEM (T={_t_3d:.2f} kNm)" + (f" | {_t_bc_ctx}" if _t_bc_ctx else "")
        else:
            _t_kNm = _t_bc
            _t_ctx = _t_bc_ctx + (f" | 3D FEM T={_t_3d:.2f} kNm" if (_t_3d > 0.05 and _t_bc_ctx) else "")
        d_bm = design_beam(
            beam_id=b_env.member_id,
            story_name=b_env.story_name,
            span_m=b_env.span_m,
            b_mm=b_env.b_mm,
            h_mm=b_env.h_mm,
            M_left_neg_kNm=b_env.M_left_neg_kNm,
            M_mid_pos_kNm=b_env.M_mid_pos_kNm,
            M_right_neg_kNm=b_env.M_right_neg_kNm,
            V_max_kN=b_env.V_max_kN,
            concrete_grade=info.materials.concrete_grade,
            main_rebar_grade=info.materials.main_rebar_grade,
            stirrup_rebar_grade=info.materials.stirrup_rebar_grade,
            T_max_kNm=_t_kNm,
            torsion_note_context=_t_ctx,
            M_left_pos_kNm=getattr(b_env, "M_left_pos_kNm", 0.0),
            M_right_pos_kNm=getattr(b_env, "M_right_pos_kNm", 0.0),
        ).to_dict()
        d_bm["beam_type"] = getattr(b_env, "beam_type", "Dầm chính")
        d_bm["axis_label"] = getattr(b_env, "axis_label", "")
        designed_beams.append(d_bm)
    apply_continuous_beam_design_rules(info, designed_beams)
    from core.design.tcvn_sls_crack_checks import check_beam_sls_tcvn5574
    from core.geometry.topology_validator import validate_story_topology as _val_bm_topo

    _topo_by_st_name = {st_it.name: _val_bm_topo(info, si_it) for si_it, st_it in enumerate(info.stories)}
    for _dbm in designed_beams:
        _st_t = _topo_by_st_name.get(str(_dbm.get("story_name", "")))
        _raw_bid = str(_dbm.get("beam_id", ""))
        _base_bid = _raw_bid.split("-T")[0] if "-T" in _raw_bid else _raw_bid
        _b_tinfo = _st_t.beam_roles.get(_base_bid) if _st_t is not None else None
        if _b_tinfo is not None:
            _dbm["topology_role"] = _b_tinfo.role
            _dbm["is_cantilever"] = bool(_b_tinfo.is_cantilever)
            _dbm["effective_span_m"] = float(_b_tinfo.effective_span_m)
            if _b_tinfo.is_cantilever and isinstance(_dbm.get("top_left"), dict):
                _old_tn = str(_dbm["top_left"].get("note", "") or "")
                _cs_note = f"Dầm công-xôn (L_cs={_b_tinfo.effective_span_m:.2f}m): thép lớp trên chạy suốt neo ngược ≥ 1.5L_cs"
                if _cs_note not in _old_tn:
                    _dbm["top_left"]["note"] = f"{_old_tn}; {_cs_note}".strip("; ")
        _sp_b = max(float(_dbm.get("span_m", 0.0) or 0.0), float(_dbm.get("effective_span_m", 0.0) or 0.0))
        _check_sls_cond = (_sp_b >= 5.5) or (bool(_dbm.get("is_cantilever", False)) and _sp_b >= 1.5)
        if _check_sls_cond:
            _sls_b = check_beam_sls_tcvn5574(
                _dbm,
                concrete_grade=info.materials.concrete_grade,
                main_rebar_grade=info.materials.main_rebar_grade,
            )
            _dbm["sls_long_span_checked"] = True
            _dbm["sls_f_mm"] = float(_sls_b.get("f_total_mm", 0.0) or 0.0)
            _dbm["sls_f_allow_mm"] = float(_sls_b.get("f_allow_mm", 0.0) or 0.0)
            _dbm["sls_a_crc_mm"] = float(_sls_b.get("a_crc_long_mm", 0.0) or 0.0)
            _dbm["sls_ok"] = bool(_sls_b.get("overall_ok", True))
            if not _dbm["sls_ok"]:
                _dbm["overall_status"] = "KHÔNG ĐẠT (TTGH2 Võng/Nứt)"
                _bm_n_old = str((_dbm.get("bot_mid") or {}).get("note", "") or "")
                _sls_warn = f"Vượt TTGH2 (f={_dbm['sls_f_mm']:.1f}/{_dbm['sls_f_allow_mm']:.1f}mm, a_crc={_dbm['sls_a_crc_mm']:.3f}mm) — tăng chiều cao h dầm"
                if isinstance(_dbm.get("bot_mid"), dict):
                    _dbm["bot_mid"]["note"] = f"{_bm_n_old}; {_sls_warn}".strip("; ")
    results.beam_results = designed_beams
    reapply_saved_overrides(info, results, "beam")
    st.session_state.p4_beam_sync_sig = cur_sig

    # 4. Toàn bộ Cột (2 phương X-Y)
    psi_val = float(st.session_state.get(f"p4_col_psi_{ver}", 0.8))
    _st_idx_p4 = {st_it.name: si_it for si_it, st_it in enumerate(info.stories)}
    results.column_results = [
        _design_column_two_directions(c_env, info, psi_val)
        for c_env in full_res.all_column_envelopes
        if not hasattr(info, "is_column_active") or info.is_column_active(c_env.axis_label, story_index=_st_idx_p4.get(c_env.story_name))
    ]
    reapply_saved_overrides(info, results, "column")
    st.session_state.p4_col_sync_sig = cur_sig

    # 4b. Thiết kế tự động Cổ móng (CM-...) & Hệ Đà kiềng (DK-... tại cốt ±0.00)
    nk_res, dk_res = design_neck_columns_and_tie_beams(info, full_res, results.column_results, psi_val=psi_val)
    results.neck_column_results = nk_res
    results.tie_beam_results = dk_res

    # 5. Toàn bộ Móng (đồng bộ cổ cột T1, chiều dài cọc, γ_tb & phản lực Tab 2 + FEM)
    base_loads = compute_all_column_base_loads(info=info, finishing_layers=layers)
    base_loads_dicts = [
        x.to_dict() for x in base_loads
        if not hasattr(info, "is_column_active") or info.is_column_active(x.axis_id)
    ]
    st.session_state.all_column_base_loads = base_loads_dicts
    use_fem_m_all = bool(st.session_state.get(f"f_use_fem_m_{ver}", True))
    sync_t1_cols_all = bool(st.session_state.get(f"f_sync_t1_cols_{ver}", True))
    def_col_b_all = int(st.session_state.get(f"f_col_b_{ver}", int(info.preliminary.col_b_mm)))
    def_col_h_all = int(st.session_state.get(f"f_col_h_{ver}", int(info.preliminary.col_h_mm)))
    fem_sup_map = ({r.axis_label: r for r in full_res.all_support_envelopes} if use_fem_m_all else {})
    m_ratio = float(st.session_state.get(f"f_m_ratio_{ver}", 0.06))
    pile_len = min(35.0, max(4.0, float(getattr(info.soil, "pile_length_m", 12.0) or 12.0)))
    gamma_tb = 20.0  # Dung trọng trung bình khối bê tông móng + đất đắp (TCVN 9362:2012)
    t1_story = info.stories[0] if info.stories else None
    pre = info.preliminary
    _has_bm_fnd = bool(getattr(getattr(info, "basement", None), "enabled", False))
    _df_fnd_eff = (
        float(info.get_effective_foundation_embedment_m())
        if hasattr(info, "get_effective_foundation_embedment_m")
        else float(info.soil.foundation_depth_m)
    )

    f_results: List[Dict[str, Any]] = []
    if info.soil.foundation_type == "Móng băng":
        for x_lbl in info.grid.x_labels:
            axis_cols = [c for c in base_loads_dicts if c["axis_id"].startswith(f"{x_lbl}-")]
            tot_n_std = sum(
                max(c["N_std_total_kN"], float(getattr(fem_sup_map.get(c["axis_id"]), "N_std_kN", 0.0)))
                if c["axis_id"] in fem_sup_map
                else c["N_std_total_kN"]
                for c in axis_cols
            )
            tot_n_des = sum(
                max(c["N_design_total_kN"], float(fem_sup_map[c["axis_id"]].N_max_kN))
                if c["axis_id"] in fem_sup_map
                else c["N_design_total_kN"]
                for c in axis_cols
            )
            f_id = make_foundation_id("Móng băng", x_lbl)
            avg_span = sum(info.grid.y_spans_m) / max(len(info.grid.y_spans_m), 1)
            d_f = design_strip_footing(
                f_id,
                f"Trục {x_lbl}",
                info.grid.total_length_m,
                avg_span,
                round(tot_n_std, 1),
                round(tot_n_des, 1),
                info.soil.soil_bearing_R0_kPa,
                _df_fnd_eff,
                info.materials.concrete_grade,
                info.materials.main_rebar_grade,
                info.materials.stirrup_rebar_grade,
                gamma_tb_kN_m3=gamma_tb,
            ).to_dict()
            d_f["col_neck_label"] = "Dầm móng băng"
            d_f["load_source"] = "Tab 2 + FEM"
            d_f["prelim_ref"] = _format_prelim_fnd_label(info, f_id)
            f_results.append(d_f)
    elif info.soil.foundation_type == "Móng đơn":
        for col in base_loads_dicts:
            ax_id = col["axis_id"]
            f_id = make_foundation_id("Móng đơn", ax_id)
            if sync_t1_cols_all:
                if _has_bm_fnd and hasattr(info, "get_basement_column_section_mm"):
                    ax_b, ax_h = info.get_basement_column_section_mm(ax_id)
                elif t1_story is not None:
                    ax_b, ax_h = info.get_column_section_mm(t1_story, ax_id)
                else:
                    ax_b, ax_h = (def_col_b_all, def_col_h_all)
            else:
                ax_b, ax_h = (def_col_b_all, def_col_h_all)
            fem_r = fem_sup_map.get(ax_id)
            n_std_use = round(max(col["N_std_total_kN"], float(getattr(fem_r, "N_std_kN", 0.0))), 1) if fem_r else col["N_std_total_kN"]
            n_des_use = round(max(col["N_design_total_kN"], float(fem_r.N_max_kN)), 1) if fem_r else col["N_design_total_kN"]
            m_des_use, mx_des_u, my_des_u, mx_std_u, my_std_u = _extract_fnd_biaxial_moments(fem_r, n_des_use, m_ratio)
            d_f = design_isolated_footing(
                f_id,
                ax_id,
                n_std_use,
                n_des_use,
                m_des_use,
                ax_b,
                ax_h,
                info.soil.soil_bearing_R0_kPa,
                _df_fnd_eff,
                info.materials.concrete_grade,
                info.materials.main_rebar_grade,
                gamma_tb_kN_m3=gamma_tb,
                Mx_design_kNm=mx_des_u,
                My_design_kNm=my_des_u,
                Mx_std_kNm=mx_std_u,
                My_std_kNm=my_std_u,
            ).to_dict()
            d_f["col_neck_label"] = f"{ax_b}×{ax_h}"
            d_f["load_source"] = "Tab 2 + M_FEM" if fem_r is not None else "Tab 2 + M/N"
            d_f["prelim_ref"] = _format_prelim_fnd_label(info, f_id)
            f_results.append(d_f)
    else:
        for col in base_loads_dicts:
            ax_id = col["axis_id"]
            f_id = make_foundation_id("Móng cọc ép", ax_id)
            if sync_t1_cols_all:
                if _has_bm_fnd and hasattr(info, "get_basement_column_section_mm"):
                    ax_b, ax_h = info.get_basement_column_section_mm(ax_id)
                elif t1_story is not None:
                    ax_b, ax_h = info.get_column_section_mm(t1_story, ax_id)
                else:
                    ax_b, ax_h = (def_col_b_all, def_col_h_all)
            else:
                ax_b, ax_h = (def_col_b_all, def_col_h_all)
            fem_r = fem_sup_map.get(ax_id)
            n_std_use = round(max(col["N_std_total_kN"], float(getattr(fem_r, "N_std_kN", 0.0))), 1) if fem_r else col["N_std_total_kN"]
            n_des_use = round(max(col["N_design_total_kN"], float(fem_r.N_max_kN)), 1) if fem_r else col["N_design_total_kN"]
            m_des_use, mx_des_u, my_des_u, _mxs, _mys = _extract_fnd_biaxial_moments(fem_r, n_des_use, m_ratio)
            d_f = design_pile_cap(
                f_id,
                ax_id,
                n_std_use,
                n_des_use,
                m_des_use,
                ax_b,
                ax_h,
                info.soil.pile_section_mm,
                info.soil.pile_capacity_kN,
                _df_fnd_eff,
                info.materials.concrete_grade,
                info.materials.main_rebar_grade,
                pile_len,
                Mx_design_kNm=mx_des_u,
                My_design_kNm=my_des_u,
                gamma_tb_kN_m3=20.0,
                N_min_design_kN=(float(getattr(fem_r, 'N_min_kN', n_des_use)) if fem_r is not None else None),
                H_design_kN=(float(getattr(fem_r, 'H_max_kN', 0.0) or 0.0) if fem_r is not None else 0.0),
                Hx_design_kN=(float(getattr(fem_r, 'Hx_max_kN', 0.0) or 0.0) if fem_r is not None else 0.0),
                Hy_design_kN=(float(getattr(fem_r, 'Hy_max_kN', 0.0) or 0.0) if fem_r is not None else 0.0),
            ).to_dict()
            d_f["col_neck_label"] = f"{ax_b}×{ax_h}"
            d_f["load_source"] = "Tab 2 + M_FEM" if fem_r is not None else "Tab 2 + M/N"
            d_f["prelim_ref"] = _format_prelim_fnd_label(info, f_id)
            f_results.append(d_f)

    results.foundation_results = f_results
    reapply_saved_overrides(info, results, "foundation")
    st.session_state.p4_fnd_sync_sig = cur_sig

    # 6. Cầu thang bộ (nếu bật ở Tab 1)
    sw = info.stairwell
    if sw.enabled and info.stories:
        s0 = max(0, min(int(sw.start_story_index), len(info.stories) - 1))
        s1 = max(s0, min(int(sw.end_story_index), len(info.stories) - 1))
        st_height = float(max(info.stories[i].height_m for i in range(s0, s1 + 1)))
        bay_lx = float(info.grid.x_spans_m[sw.bay_ix])
        bay_ly = float(info.grid.y_spans_m[sw.bay_iy])
        raw_well = (bay_lx if sw.full_bay else float(sw.width_m)) if str(sw.span_direction).upper() == "Y" else (bay_ly if sw.full_bay else float(sw.length_m))
        well_w = round(min(4.8, max(1.8, float(raw_well))), 2)
        story_range_lbl = f"{info.stories[s0].name} → {info.stories[s1].name}"
        sel_stype = str(getattr(sw, "stair_type_code", "2_ve_chu_U") or "2_ve_chu_U")
        if sel_stype not in STAIR_TYPE_OPTIONS:
            sel_stype = "2_ve_chu_U"
        n_steps = int(sw.num_steps)
        dcn_h = int(sw.landing_beam_h_mm)
        res_st = design_staircase(
            stair_id="THANG-1",
            story_name=story_range_lbl,
            story_height_m=st_height,
            total_steps=n_steps,
            step_tread_mm=float(sw.tread_mm),
            flight_width_m=float(sw.flight_width_m),
            landing_width_m=float(sw.landing_width_m),
            stairwell_width_m=well_w,
            waist_thickness_mm=int(sw.waist_mm),
            concrete_grade=info.materials.concrete_grade,
            slab_rebar_grade=info.materials.slab_rebar_grade,
            main_rebar_grade=info.materials.main_rebar_grade,
            stirrup_rebar_grade=info.materials.stirrup_rebar_grade,
            stair_type_code=sel_stype,
            landing_beam_h_mm=dcn_h,
            flight1_steps=int(getattr(sw, "flight1_steps", round(n_steps * 0.55))),
            middle_flight_steps=int(getattr(sw, "middle_flight_steps", 3)),
            gamma_n=float(IMPORTANCE_FACTORS.get(info.importance_class, 1.0)),
        )
        d_st = res_st.to_dict()
        d_st["landing_beam_h_mm"] = dcn_h
        d_st["well_width_m"] = well_w
        d_st["_stair_sync_sig"] = _compute_stairwell_sync_sig(sw)
        d_st["bay_key"] = f"{sw.bay_ix}-{sw.bay_iy}"
        d_st["span_direction"] = sw.span_direction
        d_st["story_range"] = story_range_lbl
        results.stair_results = [d_st]
        reapply_saved_overrides(info, results, "stair")
    else:
        results.stair_results = []

    # 7. Bán hầm / Tầng hầm BTCT (chỉ giữ tính cốt thép Tầng hầm ở Bước 4; bỏ Lanh tô, Bể ngầm, Thép hố thang, Dầm chuyển/Cột cấy)
    bm_aux_list = []
    if getattr(info, "basement", None) is not None and info.basement.enabled:
        from core.design.basement_design import design_basement_system

        bm_res = design_basement_system(
            info,
            full_res=full_res,
            lt_report=st.session_state.get("_lt_cache_report"),
        )
        bm_aux_list.append(bm_res.to_dict())
    results.aux_results = bm_aux_list

    # Đánh dấu BOQ & cache xuất hồ sơ cần cập nhật lại theo kết quả mới
    st.session_state.pop("boq_sync_sig", None)
    st.session_state.pop("_p6_export_cache_sig", None)
    st.session_state.pop("_p6_export_cache_bundle", None)

    return {
        "fem_recomputed": fem_recomputed,
        "n_slabs": len(results.slab_results),
        "n_beams": len(results.beam_results),
        "n_cols": len(results.column_results),
        "n_fnds": len(results.foundation_results),
        "n_stairs": len(results.stair_results),
    }


def render() -> None:
    info: ProjectInfo = st.session_state.project_info
    geom: BuildingGeometry = st.session_state.geometry
    results: ProjectResults = st.session_state.results
    ver: int = st.session_state.get("project_version", 0)
    info.ensure_story_layouts()

    inject_workflow_css()
    st.header("4. Thiết kế, Bố trí Cốt thép & Thuyết minh Toàn công trình")
    render_input_auto_legend()
    _p4_want_mode = str(getattr(info, "analysis_mode", "2D") or "2D").upper()
    _p4_mode_lbl = (
        f"🧊 Khung không gian 3D (Sàn cứng Diaphragm: {'BẬT' if getattr(info, 'rigid_diaphragm_3d', True) else 'TẮT'})"
        if _p4_want_mode == "3D"
        else "📐 Khung phẳng 2D (Từng trục khung X–Y)"
    )
    st.caption(f"Nguồn nội lực Bước 3 đang truyền vào Thiết kế Cốt thép & Móng: **{_p4_mode_lbl}**")

    _p4_layers = st.session_state.get("slab_layers", get_default_finishing_layers())
    _p4_msig = _compute_sync_sig(info, _p4_layers)
    _p4_ssig = _compute_structural_sig_p4(info, _p4_layers)
    _p4_stair_ok = (not info.stairwell.enabled) or (
        bool(results.stair_results)
        and results.stair_results[0].get("_stair_sync_sig") in (None, _compute_stairwell_sync_sig(info.stairwell))
    )
    p4_is_done = (
        bool(results.slab_results)
        and bool(results.beam_results)
        and bool(results.column_results)
        and bool(results.foundation_results)
        and _p4_stair_ok
        and st.session_state.get("_p3_solved_sig") == _p4_ssig
        and str(getattr(st.session_state.get("building_analysis"), "analysis_mode", "2D") or "2D").upper() == _p4_want_mode
        and st.session_state.get("p4_slab_sync_sig") == _p4_msig
        and st.session_state.get("p4_beam_sync_sig") == _p4_msig
        and st.session_state.get("p4_col_sync_sig") == _p4_msig
        and st.session_state.get("p4_fnd_sync_sig") == _p4_msig
    )

    failed_items = collect_failed_elements(info, results)
    res_sig_p4 = compute_step4_results_sig(results)
    fail_show_key = f"_p4_show_fail_panel_{ver}"
    fail_dismiss_key = f"_p4_fail_dismissed_sig_{ver}"
    fail_dismissed = bool(failed_items) and (st.session_state.get(fail_dismiss_key) == res_sig_p4)

    bar_l, bar_r = st.columns([1.40, 1.05], gap="small")
    with bar_l:
        render_action_button_marker(p4_is_done)
        if st.button(
            (
                "✅ Đã chạy đồng bộ toàn bộ Thiết kế Bước 4 (Đã khóa — tự mở khi dữ liệu thay đổi)"
                if p4_is_done
                else "🚀 Chạy đồng bộ toàn bộ Thiết kế Bước 4 (FEM → Sàn → Dầm → Cột → Móng → Thang)"
            ),
            type="primary",
            disabled=p4_is_done,
            width="stretch",
            key=f"p4_run_all_sync_{ver}",
        ):
            with st.spinner("Đang chạy đồng bộ toàn bộ cấu kiện kết cấu công trình..."):
                stat = _run_all_step4_design(info, geom, results, ver)
            st.session_state.pop(fail_dismiss_key, None)
            st.session_state[fail_show_key] = False
            n_fail_now = len(collect_failed_elements(info, results))
            fem_msg = "Đã tự cập nhật lại FEM Bước 3 • " if stat["fem_recomputed"] else ""
            warn_tail = (
                f" ⚠️ Phát hiện **{n_fail_now} cấu kiện KHÔNG ĐẠT** — bấm nút cảnh báo kế bên để xem nguyên nhân & nâng kích thước."
                if n_fail_now > 0
                else " ✅ Toàn bộ cấu kiện đều ĐẠT khả năng chịu tải!"
            )
            st.session_state["_p4_flash_msg"] = (
                f"{fem_msg}Hoàn tất đồng bộ 100%: **{stat['n_slabs']} ô sàn** · **{stat['n_beams']} đoạn dầm** · "
                f"**{stat['n_cols']} đoạn cột** · **{stat['n_fnds']} móng** · **{stat['n_stairs']} cầu thang**!{warn_tail}"
            )
            st.rerun()
        _p4_msg = st.session_state.pop("_p4_flash_msg", None)
        if _p4_msg:
            st.success(_p4_msg)
    with bar_r:
        if failed_items and not fail_dismissed:
            render_action_button_marker(False)
            if st.button(
                f"⚠️ Cảnh báo: {len(failed_items)} cấu kiện KHÔNG ĐẠT — Xem & Nâng kích thước",
                type="primary",
                width="stretch",
                key=f"p4_open_fail_adv_btn_{ver}",
            ):
                st.session_state[fail_show_key] = not st.session_state.get(fail_show_key, False)
                st.rerun()
        elif failed_items and fail_dismissed:
            render_action_button_marker(False)
            if st.button(
                f"🔴 Còn {len(failed_items)} cấu kiện KHÔNG ĐẠT (Đã ẩn) — Mở xem & Tăng tiết diện",
                width="stretch",
                key=f"p4_reopen_fail_adv_btn_{ver}",
            ):
                st.session_state.pop(fail_dismiss_key, None)
                st.session_state[fail_show_key] = True
                st.rerun()
        elif p4_is_done and not failed_items:
            render_action_button_marker(True)
            st.button(
                "✅ 100% Cấu kiện ĐẠT khả năng chịu lực (Đã khóa tăng tiết diện)",
                disabled=True,
                width="stretch",
                key=f"p4_all_ok_locked_btn_{ver}",
            )
        done_cnt = sum(
            [
                1 if results.slab_results else 0,
                1 if results.beam_results else 0,
                1 if results.column_results else 0,
                1 if results.foundation_results else 0,
                1 if (results.stair_results or not info.stairwell.enabled) else 0,
            ]
        )
        st.caption(
            f"📌 Trạng thái Bước 4: **{done_cnt}/5 hạng mục chính** đã có kết quả "
            f"(Sàn: {len(results.slab_results)} · Dầm: {len(results.beam_results)} · "
            f"Cột: {len(results.column_results)} · Móng: {len(results.foundation_results)} · "
            f"Thang: {len(results.stair_results)})."
        )

    render_step4_failure_advisor_panel(info, results, failed_items, res_sig_p4, ver)

    if done_cnt > 0:
        render_building_3d_expander(
            info,
            key_prefix=f"p4_status3d_{ver}",
            results=results,
            default_color_mode="status",
            expanded=False,
        )

    tab_labels = [
        "📐 Bản sàn BTCT",
        "➖ Toàn bộ Dầm (DC + DD + DP)",
        "▮ Toàn bộ Cột (2 phương)",
        "🏗️ Móng, Thang & Cấu kiện phụ",
    ]
    active_tab = render_lazy_tab_bar(tab_labels, key=f"nhapho_p4_nav_{ver}")

    if active_tab == tab_labels[0]:
        _render_slab_design_tab()
    elif active_tab == tab_labels[1]:
        _render_beam_design_tab()
    elif active_tab == tab_labels[2]:
        _render_column_design_tab()
    else:
        _render_found_stair_aux_tab()

    from ui.components.p4_optimization_panel import render_step4_optimization_and_special_checks
    render_step4_optimization_and_special_checks(info, results, ver)

    # Thanh Xác nhận đồng bộ Đỏ <-> Xanh cho Bước 4 -> Mở khóa Bước 5 (5. Bóc Khối Lượng BOQ/BBS)
    _p4_wf_payload = {
        "model_sig": _p4_msig,
        "struct_sig": _p4_ssig,
        "results_sig": res_sig_p4,
        "n_failed": len(failed_items),
    }
    if p4_is_done:
        def _on_p4_invalidated(_inv_list: list) -> None:
            st.session_state.pop("boq_sync_sig", None)
            st.session_state.pop("_p6_dl_done", None)

        render_confirm_and_nav_bar(
            node_id="step4",
            current_payload=_p4_wf_payload,
            confirm_label="Xác nhận Cốt thép & Đồng bộ sang BOQ",
            next_label="Tiếp tục: 5. BOQ",
            prev_label="◀ Quay lại: 3. Nội lực",
            dirty_warning_text=(
                "⚠️ <b>Kết quả thiết kế thép/móng hoặc tiết diện vừa thay đổi!</b> "
                "Vui lòng nhấn lại nút <b>«Xác nhận Cốt thép & Đồng bộ sang BOQ»</b> "
                "để đồng bộ trước khi sang Bước 5."
            ),
            on_confirm=None,
            on_invalidate_downstream=_on_p4_invalidated,
        )
    else:
        from ui.workflow_ui import apply_workflow_navigation

        _st4_status = evaluate_node_status("step4", _p4_wf_payload)
        st.markdown("---")
        if _st4_status == "dirty" or done_cnt > 0:
            st.markdown(
                '<div class="ng-dirty-banner">'
                "⚠️ <b>Thiết kế Bước 4 chưa đủ 5/5 hạng mục hoặc mô hình Bước 1–3 vừa thay đổi!</b> "
                "Nhấn nút <b>«Chạy đồng bộ Cốt thép & Xác nhận sang BOQ»</b> bên dưới để hoàn tất và mở khóa Bước 5."
                "</div>",
                unsafe_allow_html=True,
            )
        _c4_prev, _c4_conf, _c4_next = st.columns([1.0, 1.35, 1.0], gap="small")
        with _c4_prev:
            st.button(
                "◀ Quay lại: 3. Nội lực",
                key="nav_prev_step4_incomplete",
                width="stretch",
                on_click=apply_workflow_navigation,
                args=("step3",),
            )
        with _c4_conf:
            st.markdown('<span class="ng-btn-red" style="display:none"></span>', unsafe_allow_html=True)
            if st.button(
                "● Chạy đồng bộ Cốt thép & Xác nhận sang BOQ",
                key="confirm_run_btn_step4",
                width="stretch",
            ):
                with st.spinner("Đang chạy đồng bộ toàn bộ Thiết kế Bước 4..."):
                    _run_all_step4_design(info, geom, results, ver)
                _new_res_sig = compute_step4_results_sig(results)
                _new_failed = collect_failed_elements(info, results)
                commit_node(
                    "step4",
                    {
                        "model_sig": _compute_sync_sig(info, _p4_layers),
                        "struct_sig": _compute_structural_sig_p4(info, _p4_layers),
                        "results_sig": _new_res_sig,
                        "n_failed": len(_new_failed),
                    },
                    invalidate_downstream=True,
                )
                st.session_state["_p4_flash_msg"] = (
                    "✅ Đã chạy xong và xác nhận đồng bộ Bước 4 — Bước **5. BOQ** đã mở khóa!"
                )
                try:
                    st.rerun(scope="app")
                except TypeError:
                    st.rerun()
        with _c4_next:
            st.markdown('<span class="ng-btn-red-locked" style="display:none"></span>', unsafe_allow_html=True)
            st.button(
                "🔒 Tiếp tục: 5. BOQ",
                key="nav_next_step4_locked",
                disabled=True,
                width="stretch",
            )
