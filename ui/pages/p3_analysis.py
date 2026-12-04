"""Trang 3: Tổ hợp & Phân tích Nội lực FEM 2D, Khung không gian 3D & So sánh 2D vs 3D (Bảng Tổ hợp Tải trọng)."""

from core.design.section_upsizer import (
    apply_section_upsize_plan,
    apply_urban_wind_preset,
    suggest_drift_upsize_plan,
)
import hashlib
import json
from dataclasses import asdict
from typing import Any, List
import pandas as pd
import streamlit as st
from config.load_standards import IMPORTANCE_FACTORS
from core.analysis.beam_analysis import FrameBuildConfig, analyze_townhouse_frame
from core.analysis.building_analysis import FullBuildingAnalysis, analyze_full_building
from core.analysis.space_frame_analysis import analyze_full_building_3d
from ui.components.p3_seismic_panel import render_seismic_and_modal_panel
from ui.components.p3_space_frame_tab import render_space_frame_3d_tab
from ui.components.p3_compare_2d_3d_tab import render_compare_2d_3d_tab
from core.analysis.verification import (
    pick_wind_audit_combo,
    run_solver_benchmarks,
    verify_beam_statics,
    verify_global_equilibrium_all_combos,
    verify_joint_equilibrium,
    verify_story_axial_equilibrium,
    verify_story_shear_equilibrium,
)
from core.loads.dead_live_load import get_default_finishing_layers
from core.loads.load_combinations import get_standard_combinations
from models.project_model import ProjectInfo, make_column_axis_id
from core.workflow_state import commit_node, evaluate_node_status, navigate_to_node
from ui.components.p2_ground_loads import resolve_substructure_for_project
from ui.workflow_ui import inject_workflow_css, render_confirm_and_nav_bar
from ui.ui_helpers import (
    render_action_button_marker,
    render_input_auto_legend,
    render_lazy_tab_bar,
    render_zone_header,
)
from ui.components.model_3d_viewer import render_building_3d_expander
from utils.calc_notes import build_frame_calc_memo
from core.analysis.fem_audit_report import (
    build_joint_hand_check,
    build_members_audit_rows,
    build_nodes_audit_rows,
)
from exporters.word_report_exporter import export_analysis_audit_word_bytes
from utils.plotting import (
    plot_beam_envelope_chart,
    plot_column_envelope_chart,
    plot_frame_diagram,
    plot_frame_envelope_diagram,
    plot_frame_geometry_preview,
    plot_frame_load_diagram,
    plot_story_plan,
)

from ui.components.p3_preview_and_helpers import (  # noqa: F401
    _fragment,
    _PLOTLY_CFG,
    _LOAD_CASE_OPTIONS,
    _COMBO_DESC_MAP,
    _format_combo_option,
    _compute_structural_model_sig,
    _compute_base_structural_sig,
    _summarize_column_sections_by_story,
    _get_cached_benchmarks,
    _get_preview_frame_bundle,
    _build_stiffness_summary_df,
    _render_p3_preview_fragment,
)
from ui.components.p3_results_2d_view import (  # noqa: F401
    _render_p3_results_fragment,
)


def render() -> None:
    info: ProjectInfo = st.session_state.project_info
    ver: int = st.session_state.get("project_version", 0)
    info.ensure_story_layouts()
    layers = st.session_state.get("slab_layers", get_default_finishing_layers())
    col_summary = _summarize_column_sections_by_story(info)

    active_mode = str(getattr(info, "analysis_mode", "2D") or "2D").upper()
    if active_mode not in ("2D", "3D"):
        active_mode = "2D"
        info.analysis_mode = "2D"

    cur_sig = _compute_structural_model_sig(info, layers)
    base_sig = _compute_base_structural_sig(info, layers)

    inject_workflow_css()
    st.header("3. Tổ hợp & Phân tích Nội lực Toàn công trình (Khung phẳng 2D • Khung không gian 3D • So sánh)")
    render_input_auto_legend()
    sw_tag = (
        f" | Cầu thang: Ô ({info.stairwell.bay_ix},{info.stairwell.bay_iy}) phương {info.stairwell.span_direction}"
        if info.stairwell.enabled
        else ""
    )
    psi_tag = " | Giảm HT ψ_n: Bật" if info.use_live_load_reduction else ""
    _sub_p3 = resolve_substructure_for_project(info)
    _sr_p3_hdr = info.get_sub_column_role_labels() if hasattr(info, "get_sub_column_role_labels") else {"height_sym": "H_cổ", "is_basement": False, "height_m": _sub_p3.neck_column_height_m}
    _sub_h_p3 = _sr_p3_hdr["height_m"] if _sr_p3_hdr.get("is_basement") else _sub_p3.neck_column_height_m
    _sub_tag = f" | Phần ngầm: {_sr_p3_hdr['height_sym']}={_sub_h_p3:.2f}m ({len(_sub_p3.active_tie_beams)} GM + {len(_sub_p3.active_plinth_beams)} ĐK)"
    st.caption(
        f"Công trình: **{info.project_name}** | Bê tông **{info.materials.concrete_grade}** | "
        f"{info.num_stories} tầng (H = {info.total_height_m} m) | "
        f"Gió Gf = **{info.wind_gf:.2f}**, chắn mái **{info.parapet_height_m:.1f}m** | "
        f"Cột theo tầng: **{col_summary}**{sw_tag}{psi_tag}{_sub_tag}"
    )

    with st.container(border=True):
        opt1, opt2, opt3 = st.columns([1.15, 1.10, 1.15])
        with opt1:
            use_wall_layout = st.checkbox(
                "✍️ Đồng bộ tải tường, ô sàn & thang từ Bước 2",
                value=True,
                key=f"p3_use_wall_{ver}",
                help="Bật để đưa đầy đủ tải tường xây, ô sàn, ban công và cầu thang từ Bước 2 vào bộ giải FEM 2D & 3D (khuyến nghị luôn bật).",
            )
        with opt2:
            include_wind = st.checkbox(
                "✍️ Kể đến tải trọng Gió (TCVN 2737:2023)",
                value=True,
                key=f"p3_inc_wind_{ver}",
                help="Bật để giải đầy đủ các tổ hợp gió TCVN 2737:2023 (ULS-2..7 và kiểm tra chuyển vị SLS H/500, h_i/300).",
            )
        with opt3:
            _eq_default_on = bool(getattr(getattr(info, "seismic", None), "enabled", False))
            include_seismic = st.checkbox(
                "✍️ Kể đến tải trọng Động đất (TCVN 9386:2012)",
                value=_eq_default_on,
                key=f"p3_inc_seismic_{ver}",
                help="Bật để chạy đồng bộ tổ hợp đặc biệt Động đất TCVN 9386:2012 cho cả Khung 2D (EQ-1/2) và Khung 3D (Modal Eigenvalue + 8 tổ hợp ±1.0Ex ±0.3Ey + xoắn ngẫu nhiên + kiểm tra d_r·ν & P-Δ).",
            )
            if getattr(info, "seismic", None) is not None:
                info.seismic.enabled = bool(include_seismic)
        st.caption(
            "🤖 Tiết diện dầm/cột/sàn & cầu thang lấy từ **Bước 1**; "
            "Preset hoàn thiện, tường, tải đặc biệt, Gió (TCVN 2737) & Động đất (TCVN 9386) đồng bộ 100% từ **Bước 2**."
        )
        with st.expander(
            "📖 Hướng dẫn khi nào cần bật Động đất (TCVN 9386:2012) • Ảnh hưởng nội lực/thép & Yêu cầu cấu tạo đặc biệt DCM",
            expanded=False,
        ):
            from core.analysis.advanced_and_seismic_guides import SEISMIC_ACTIVATION_GUIDE_MD

            st.markdown(SEISMIC_ACTIVATION_GUIDE_MD)

    from ui.components.p3_advanced_panel import render_advanced_mechanics_results_panel, render_advanced_mechanics_toggles
    _adv_tuple = render_advanced_mechanics_toggles(info, ver, include_seismic=bool(include_seismic))
    # Cập nhật lại chữ ký hình học/cấu hình sau khi người dùng thay đổi công tắc nâng cao
    cur_sig = _compute_structural_model_sig(info, layers)
    base_sig = _compute_base_structural_sig(info, layers)
    _cur_opts = (bool(include_wind), bool(use_wall_layout), bool(include_seismic), _adv_tuple)

    def _invalidate_step4_to_6_caches(_inv_list: list | None = None) -> None:
        for _stale_k in ("p4_beam_sync_sig", "p4_col_sync_sig", "p4_fnd_sync_sig"):
            if st.session_state.get(_stale_k) is not None:
                st.session_state[_stale_k] = "__STALE_AFTER_FEM__"
        st.session_state.pop("boq_sync_sig", None)
        st.session_state.pop("_p6_dl_done", None)

    _existing_active: FullBuildingAnalysis | None = st.session_state.get("building_analysis")
    if _existing_active is not None:
        _ex_mode = str(getattr(_existing_active, "analysis_mode", "2D") or "2D").upper()
        if _ex_mode == "2D" and st.session_state.get("building_analysis_2d") is None:
            st.session_state["building_analysis_2d"] = _existing_active
            if st.session_state.get("_p3_solved_sig") == cur_sig:
                st.session_state["_p3_solved_2d_sig"] = base_sig
                st.session_state["_p3_solved_2d_opts"] = st.session_state.get("_p3_solved_opts", _cur_opts)
        elif _ex_mode == "3D" and st.session_state.get("building_analysis_3d") is None:
            st.session_state["building_analysis_3d"] = _existing_active
            if st.session_state.get("_p3_solved_sig") == cur_sig:
                st.session_state["_p3_solved_3d_sig"] = (
                    base_sig,
                    bool((_existing_active.space_frame_summary or {}).get("rigid_diaphragm", True)),
                )
                st.session_state["_p3_solved_3d_opts"] = st.session_state.get("_p3_solved_opts", _cur_opts)

    def _set_active_analysis_source(mode: str, target_res: FullBuildingAnalysis) -> None:
        mode_u = "3D" if str(mode).upper() == "3D" else "2D"
        info.analysis_mode = mode_u
        new_sig = _compute_structural_model_sig(info, layers)
        st.session_state["building_analysis"] = target_res
        st.session_state["_p3_solved_sig"] = new_sig
        st.session_state["_p3_solved_opts"] = _cur_opts
        st.session_state["_p3_active_mode"] = mode_u
        st.session_state.pop("_p3_eq_cache_id", None)
        if target_res.frame_bundles:
            pv_dir = st.session_state.get(f"p3_preview_dir_{ver}", "X")
            pv_ax = st.session_state.get(f"p3_preview_axis_{ver}", "")
            default_key = f"Khung {'ngang X' if pv_dir == 'X' else 'dọc Y'} — Trục {pv_ax}"
            if default_key not in target_res.frame_bundles:
                default_key = next(iter(target_res.frame_bundles))
            st.session_state["frame_bundle"] = target_res.frame_bundles[default_key]

    def _run_solve_2d(activate_if_selected: bool = True) -> FullBuildingAnalysis:
        res2d_new = analyze_full_building(
            info=info,
            finishing_layers=layers,
            include_wind=bool(include_wind),
            use_wall_layout=bool(use_wall_layout),
            include_seismic=bool(include_seismic),
        )
        st.session_state["building_analysis_2d"] = res2d_new
        st.session_state["_p3_solved_2d_sig"] = base_sig
        st.session_state["_p3_solved_2d_opts"] = _cur_opts
        if activate_if_selected and str(getattr(info, "analysis_mode", "2D")).upper() == "2D":
            _set_active_analysis_source("2D", res2d_new)
            _invalidate_step4_to_6_caches()
        return res2d_new

    def _run_solve_3d(rigid_diaphragm: bool, activate_if_selected: bool = True) -> FullBuildingAnalysis:
        info.rigid_diaphragm_3d = bool(rigid_diaphragm)
        res2d_ref = st.session_state.get("building_analysis_2d")
        if (
            res2d_ref is None
            or st.session_state.get("_p3_solved_2d_sig") != base_sig
            or st.session_state.get("_p3_solved_2d_opts") != _cur_opts
        ):
            res2d_ref = _run_solve_2d(activate_if_selected=False)
        res3d_new = analyze_full_building_3d(
            info=info,
            finishing_layers=layers,
            include_wind=bool(include_wind),
            use_wall_layout=bool(use_wall_layout),
            rigid_diaphragm=bool(rigid_diaphragm),
            res2d_ref=res2d_ref,
            include_seismic=bool(include_seismic),
        )
        st.session_state["building_analysis_3d"] = res3d_new
        st.session_state["_p3_solved_3d_sig"] = (base_sig, bool(rigid_diaphragm))
        st.session_state["_p3_solved_3d_opts"] = _cur_opts
        if activate_if_selected and str(getattr(info, "analysis_mode", "2D")).upper() == "3D":
            _set_active_analysis_source("3D", res3d_new)
            _invalidate_step4_to_6_caches()
        return res3d_new

    if (
        st.session_state.get("building_analysis") is not None
        and st.session_state.get("_p3_solved_sig") == cur_sig
        and st.session_state.get("_p3_solved_opts") != _cur_opts
    ):
        _run_solve_2d(activate_if_selected=(active_mode == "2D"))
        if active_mode == "3D" or st.session_state.get("building_analysis_3d") is not None:
            _run_solve_3d(bool(getattr(info, "rigid_diaphragm_3d", True)), activate_if_selected=(active_mode == "3D"))
        st.session_state["_p3_flash_msg"] = (
            "🔄 Đã tự động cập nhật tổ hợp & giải lại nội lực toàn công trình "
            + ("(CÓ kể đến tải trọng Gió)." if include_wind else "(ĐÃ LOẠI BỎ tải trọng Gió khỏi toàn bộ tổ hợp & bảng tổng hợp nội lực).")
        )

    _p3_msg = st.session_state.pop("_p3_flash_msg", None)
    if _p3_msg:
        st.success(_p3_msg)

    res2d_cur: FullBuildingAnalysis | None = st.session_state.get("building_analysis_2d")
    res3d_cur: FullBuildingAnalysis | None = st.session_state.get("building_analysis_3d")
    is_2d_synced = (
        res2d_cur is not None
        and st.session_state.get("_p3_solved_2d_sig") == base_sig
        and st.session_state.get("_p3_solved_2d_opts") == _cur_opts
    )
    is_3d_synced = (
        res3d_cur is not None
        and st.session_state.get("_p3_solved_3d_sig") == (base_sig, bool(getattr(info, "rigid_diaphragm_3d", True)))
        and st.session_state.get("_p3_solved_3d_opts") == _cur_opts
    )

    main_tabs = [
        "📐 1. Khung phẳng (2D)",
        "🧊 2. Khung không gian (3D)",
        "⚖️ 3. So sánh 2D vs 3D & Khuyến nghị",
    ]
    active_main_tab = render_lazy_tab_bar(main_tabs, key=f"p3_main_mode_tab_{ver}")

    if active_main_tab == main_tabs[0]:
        with st.expander("⚙️ Sơ đồ Mặt bằng – Khung phẳng – Tải trọng & Bảng Tổ hợp (2D)", expanded=True):
            _render_p3_preview_fragment(info, ver, layers, include_wind, use_wall_layout, cur_sig, include_seismic=include_seismic)

            render_action_button_marker(is_2d_synced)
            if st.button(
                (
                    "✅ Đã giải đồng bộ Nội lực Khung phẳng 2D (Đã khóa — tự mở khi dữ liệu thay đổi)"
                    if is_2d_synced
                    else "🚀 Chạy giải Khung phẳng 2D Toàn công trình (Tất cả Khung X + Khung Y + Dầm phụ + Kiểm chứng 6 lớp)"
                ),
                type="primary",
                disabled=is_2d_synced,
                width="stretch",
                key=f"btn_p3_solve_all_{ver}",
            ):
                _r2 = _run_solve_2d(activate_if_selected=(active_mode == "2D"))
                cnt = _r2.summary_counts
                st.session_state["_p3_flash_msg"] = (
                    f"Đã giải xong Khung phẳng 2D toàn nhà: **{cnt['n_frames_x']} khung ngang X**, **{cnt['n_frames_y']} khung dọc Y** "
                    f"({cnt['n_main_beams']} dầm chính, {cnt['n_long_beams']} dầm dọc, {cnt['n_sec_beams']} dầm phụ, "
                    f"{cnt['n_columns']} đoạn cột hợp nhất 2 phương) — Sai lệch Tab 2 ↔ FEM: **{_r2.lt_vs_fem_diff_pct:.2f}%**!"
                )
                st.rerun()

        if res2d_cur is None:
            st.info(
                "Nhấn nút **🚀 Chạy giải Khung phẳng 2D Toàn công trình** ở trên (hoặc nút Xác nhận bên dưới) "
                "để tính đồng bộ tất cả Dầm chính, Dầm dọc, Dầm phụ, Đà kiềng, Cột và chạy kiểm chứng FEM 6 lớp."
            )
        else:
            if not is_2d_synced:
                st.warning(
                    "⚠️ Mô hình hình học, tiết diện/cầu thang ở **Bước 1** hoặc tải trọng sàn/tường/gió ở **Bước 2** vừa thay đổi sau lần giải 2D trước. "
                    "Hãy nhấn lại nút **🚀 Chạy giải Khung phẳng 2D Toàn công trình** để cập nhật nội lực mới."
                )
            render_seismic_and_modal_panel(info, res2d_cur, ver, mode="2D")
            from ui.components.p3_advanced_panel import render_advanced_mechanics_results_panel
            render_advanced_mechanics_results_panel(info, res2d_cur, ver, mode="2D")
            _render_p3_results_fragment(info, res2d_cur, ver)

    elif active_main_tab == main_tabs[1]:
        def _cb_solve_3d(rigid_diaph: bool) -> None:
            with st.spinner("Đang dựng và giải mô hình FEM Khung không gian 3D (6 DOF/nút)..."):
                _r3 = _run_solve_3d(rigid_diaph, activate_if_selected=(active_mode == "3D"))
            sp = _r3.space_frame_summary or {}
            st.session_state["_p3_flash_msg"] = (
                f"✅ Đã giải xong **Khung không gian 3D** ({sp.get('n_nodes', 0)} nút · {sp.get('n_members', 0)} thanh · "
                f"{sp.get('n_dofs', 0):,} DOF, Diaphragm={'BẬT' if rigid_diaph else 'TẮT'}) — "
                f"Sai số cân bằng ΣF={sp.get('max_equilibrium_err_kN', 0.0):.4f} kN, đối chiếu Tab 2 ↔ FEM 3D: **{_r3.lt_vs_fem_diff_pct:.2f}%**!"
            )
            st.rerun()

        render_space_frame_3d_tab(
            info=info,
            ver=ver,
            include_wind=bool(include_wind),
            use_wall_layout=bool(use_wall_layout),
            res3d=res3d_cur,
            is_3d_synced=is_3d_synced,
            on_solve_3d=_cb_solve_3d,
        )

    else:
        def _cb_solve_both() -> None:
            with st.spinner("Đang giải song song đồng bộ cả Khung phẳng 2D & Khung không gian 3D..."):
                _run_solve_2d(activate_if_selected=(active_mode == "2D"))
                _run_solve_3d(bool(getattr(info, "rigid_diaphragm_3d", True)), activate_if_selected=(active_mode == "3D"))
            st.session_state["_p3_flash_msg"] = (
                "✅ Đã giải đồng bộ cả **Khung phẳng (2D)** và **Khung không gian (3D)** — sẵn sàng đối chiếu & chọn nguồn nội lực!"
            )
            st.rerun()

        def _cb_select_mode(new_mode: str) -> None:
            mode_u = "3D" if str(new_mode).upper() == "3D" else "2D"
            info.analysis_mode = mode_u
            st.session_state[f"p3_export_source_mode_{ver}"] = mode_u
            target = st.session_state.get("building_analysis_3d") if mode_u == "3D" else st.session_state.get("building_analysis_2d")
            if target is not None:
                _set_active_analysis_source(mode_u, target)
            _invalidate_step4_to_6_caches()
            st.session_state["_p3_flash_msg"] = (
                f"🎯 Đã chuyển nguồn nội lực sang **Khung {'không gian (3D)' if mode_u == '3D' else 'phẳng (2D)'}** cho Bước 4–5–6!"
            )
            st.rerun()

        render_compare_2d_3d_tab(
            info=info,
            ver=ver,
            res2d=res2d_cur,
            res3d=res3d_cur,
            is_2d_synced=is_2d_synced,
            is_3d_synced=is_3d_synced,
            on_solve_both=_cb_solve_both,
            on_select_mode=_cb_select_mode,
        )

    st.markdown("---")
    with st.container(border=True):
        st.markdown("#### 🎯 Chọn Nguồn Nội lực chuyển sang Bước 4 (Cốt thép), Bước 5 (BOQ) & Bước 6 (Hồ sơ)")
        src_key = f"p3_export_source_mode_{ver}"
        if st.session_state.get(src_key) not in ("2D", "3D"):
            st.session_state[src_key] = active_mode

        chosen_mode = st.radio(
            "✍️ Nguồn nội lực đầu ra của Bước 3:",
            ["2D", "3D"],
            horizontal=True,
            format_func=lambda m: (
                "📐 Dùng nội lực Khung phẳng (2D) — Mặc định, minh bạch kiểm tra tay từng trục khung"
                if m == "2D"
                else "🧊 Dùng nội lực Khung không gian (3D) — 6 DOF/nút + Sàn cứng Diaphragm + Xoắn không gian"
            ),
            key=src_key, help="Chọn nguồn nội lực chính thức (Khung phẳng 2D hoặc Khung không gian 3D) truyền sang thiết kế cốt thép Bước 4, BOQ Bước 5 và Xuất hồ sơ Bước 6."
        )

        if chosen_mode != active_mode:
            info.analysis_mode = chosen_mode
            active_mode = chosen_mode
            if chosen_mode == "2D" and is_2d_synced and res2d_cur is not None:
                _set_active_analysis_source("2D", res2d_cur)
                _invalidate_step4_to_6_caches()
            elif chosen_mode == "3D" and is_3d_synced and res3d_cur is not None:
                _set_active_analysis_source("3D", res3d_cur)
                _invalidate_step4_to_6_caches()
            else:
                _invalidate_step4_to_6_caches()

        cur_sig = _compute_structural_model_sig(info, layers)

        _active_res = st.session_state.get("building_analysis")
        if active_mode == "2D" and is_2d_synced and res2d_cur is not None:
            if _active_res is not res2d_cur or st.session_state.get("_p3_solved_sig") != cur_sig:
                _set_active_analysis_source("2D", res2d_cur)
                _active_res = res2d_cur
        elif active_mode == "3D" and is_3d_synced and res3d_cur is not None:
            if _active_res is not res3d_cur or st.session_state.get("_p3_solved_sig") != cur_sig:
                _set_active_analysis_source("3D", res3d_cur)
                _active_res = res3d_cur

        _target_ready = (active_mode == "2D" and is_2d_synced) or (active_mode == "3D" and is_3d_synced)
        if _target_ready and _active_res is not None:
            _mode_badge = (
                "KHUNG KHÔNG GIAN 3D"
                + f" (Rigid Diaphragm: {'BẬT' if getattr(info, 'rigid_diaphragm_3d', True) else 'TẮT'})"
                if active_mode == "3D"
                else "KHUNG PHẲNG 2D"
            )
            st.success(
                f"📌 Nguồn nội lực đang sẵn sàng chuyển sang Bước 4–5–6: **{_mode_badge}** — "
                f"{len(_active_res.all_beam_envelopes)} dầm · {len(_active_res.all_column_envelopes)} cột · "
                f"{len(_active_res.all_support_envelopes)} móng | "
                f"Δx = {_active_res.max_drift_x_mm:.1f} mm, Δy = {_active_res.max_drift_y_mm:.1f} mm."
            )
        else:
            st.info(
                f"ℹ️ Bạn đang chọn nguồn **Khung {'không gian (3D)' if active_mode == '3D' else 'phẳng (2D)'}** "
                f"nhưng mô hình này chưa được giải đồng bộ. Nhấn nút xác nhận bên dưới để hệ thống tự giải và chuyển sang Bước 4."
            )

    _p3_wf_payload = {
        "model_sig": cur_sig,
        "include_wind": bool(include_wind),
        "use_wall_layout": bool(use_wall_layout),
        "analysis_mode": active_mode,
        "rigid_diaphragm_3d": bool(getattr(info, "rigid_diaphragm_3d", True)) if active_mode == "3D" else False,
    }
    _cur_ba = st.session_state.get("building_analysis")
    _p3_ready_to_confirm = (
        _cur_ba is not None
        and str(getattr(_cur_ba, "analysis_mode", "2D") or "2D").upper() == active_mode
        and st.session_state.get("_p3_solved_sig") == cur_sig
        and st.session_state.get("_p3_solved_opts") == _cur_opts
    )

    _mode_short = "3D" if active_mode == "3D" else "2D"
    if _p3_ready_to_confirm:
        render_confirm_and_nav_bar(
            node_id="step3",
            current_payload=_p3_wf_payload,
            confirm_label=f"Xác nhận Nội lực ({_mode_short}) & Đồng bộ sang Cốt thép",
            next_label="Tiếp tục: 4. Cốt thép",
            prev_label="◀ Quay lại: 2. Tải trọng",
            dirty_warning_text=(
                "⚠️ <b>Nội lực, nguồn 2D/3D hoặc thông số đầu vào vừa thay đổi!</b> "
                f"Vui lòng nhấn lại nút <b>«Xác nhận Nội lực ({_mode_short}) & Đồng bộ sang Cốt thép»</b> "
                "để đồng bộ trước khi sang Bước 4."
            ),
            on_confirm=None,
            on_invalidate_downstream=_invalidate_step4_to_6_caches,
        )
    else:
        from ui.workflow_ui import apply_workflow_navigation

        _st3_status = evaluate_node_status("step3", _p3_wf_payload)
        st.markdown("---")
        if _st3_status == "dirty" or st.session_state.get("building_analysis") is not None:
            st.markdown(
                '<div class="ng-dirty-banner">'
                "⚠️ <b>Mô hình, tải trọng hoặc nguồn nội lực (2D/3D) vừa thay đổi sau lần giải FEM trước!</b> "
                f"Vui lòng nhấn nút <b>«Chạy giải FEM ({_mode_short}) & Xác nhận sang Cốt thép»</b> bên dưới để cập nhật nội lực mới."
                "</div>",
                unsafe_allow_html=True,
            )
        _c3_prev, _c3_conf, _c3_next = st.columns([1.0, 1.35, 1.0], gap="small")
        with _c3_prev:
            st.button(
                "◀ Quay lại: 2. Tải trọng",
                key="nav_prev_step3_unsolved",
                width="stretch",
                on_click=apply_workflow_navigation,
                args=("step2",),
            )
        with _c3_conf:
            st.markdown('<span class="ng-btn-red" style="display:none"></span>', unsafe_allow_html=True)
            if st.button(
                f"● Chạy giải FEM ({_mode_short}) & Xác nhận sang Cốt thép",
                key="confirm_solve_btn_step3",
                width="stretch",
            ):
                if active_mode == "3D":
                    _solved_res = _run_solve_3d(bool(getattr(info, "rigid_diaphragm_3d", True)), activate_if_selected=True)
                else:
                    _solved_res = _run_solve_2d(activate_if_selected=True)
                _set_active_analysis_source(active_mode, _solved_res)
                _invalidate_step4_to_6_caches()
                _p3_wf_payload["model_sig"] = _compute_structural_model_sig(info, layers)
                commit_node("step3", _p3_wf_payload, invalidate_downstream=True)
                st.session_state["_p3_flash_msg"] = (
                    f"✅ Đã giải xong FEM **{_mode_short}** toàn công trình và xác nhận đồng bộ — Bước **4. Cốt thép** đã mở khóa!"
                )
                try:
                    st.rerun(scope="app")
                except TypeError:
                    st.rerun()
        with _c3_next:
            st.markdown('<span class="ng-btn-red-locked" style="display:none"></span>', unsafe_allow_html=True)
            st.button(
                "🔒 Tiếp tục: 4. Cốt thép",
                key="nav_next_step3_locked",
                disabled=True,
                width="stretch",
            )

