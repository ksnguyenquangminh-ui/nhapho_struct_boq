"""Giao diện hiển thị kết quả phân tích nội lực khung phẳng 2D (Bước 3)."""

from core.design.section_upsizer import (
    apply_section_upsize_plan,
    apply_urban_wind_preset,
    suggest_drift_upsize_plan,
)
import pandas as pd
import streamlit as st
from core.analysis.building_analysis import FullBuildingAnalysis
from core.analysis.verification import (
    pick_wind_audit_combo,
    verify_beam_statics,
    verify_global_equilibrium_all_combos,
    verify_joint_equilibrium,
    verify_story_axial_equilibrium,
    verify_story_shear_equilibrium,
)
from models.project_model import ProjectInfo
from ui.ui_helpers import render_action_button_marker, render_lazy_tab_bar, render_zone_header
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
)

from ui.components.p3_preview_and_helpers import (
    _fragment,
    _PLOTLY_CFG,
    _format_combo_option,
    _get_cached_benchmarks,
    _build_stiffness_summary_df,
)


@_fragment
def _render_p3_results_fragment(info: ProjectInfo, full_res: FullBuildingAnalysis, ver: int) -> None:
    """Fragment kết quả phân tích & kiểm chứng FEM 6 lớp: chuyển tab & lọc dữ liệu mượt tức thì."""
    frame_keys = list(full_res.frame_bundles.keys())
    sel_frame_key = st.selectbox(
        "✍️ Chọn khung phẳng cần xem Biểu đồ Nội lực, Kiểm chứng 6 lớp & Thuyết minh chi tiết:",
        frame_keys,
        key=f"p3_active_frame_key_{ver}", help="Chọn khung phẳng X hoặc Y bất kỳ đã giải để xem biểu đồ M-Q-N, kiểm chứng FEM 6 lớp và thuyết minh thay số chi tiết."
    )
    bundle = full_res.frame_bundles[sel_frame_key]
    st.session_state.frame_bundle = bundle

    bench_checks = _get_cached_benchmarks()
    bench_all_ok = all(c.ok for c in bench_checks)

    cache_id = id(full_res)
    if st.session_state.get("_p3_eq_cache_id") != cache_id:
        st.session_state["_p3_eq_cache_id"] = cache_id
        all_eq = all(
            all(c.ok for c in verify_global_equilibrium_all_combos(fb))
            for fb in full_res.frame_bundles.values()
        )
        all_jt = all(
            all(j.ok for j in verify_joint_equilibrium(fb, "ULS-1"))
            for fb in full_res.frame_bundles.values()
            if "ULS-1" in fb.combo_solutions
        )
        all_sh = all(
            all(s.ok for s in verify_story_shear_equilibrium(fb))
            for fb in full_res.frame_bundles.values()
            if fb.combo_solutions
        )
        st.session_state["_p3_all_eq_ok"] = all_eq
        st.session_state["_p3_all_jt_ok"] = all_jt
        st.session_state["_p3_all_sh_ok"] = all_sh

    all_eq_ok = bool(st.session_state["_p3_all_eq_ok"])
    all_jt_ok = bool(st.session_state["_p3_all_jt_ok"])
    all_sh_ok = bool(st.session_state["_p3_all_sh_ok"])
    sync_lt_ok = full_res.lt_vs_fem_diff_pct <= 1.0
    all_6_ok = bench_all_ok and all_eq_ok and all_jt_ok and all_sh_ok and sync_lt_ok

    cnt = full_res.summary_counts
    _has_wind = any(bool(getattr(fb.config, "include_wind", True)) for fb in full_res.frame_bundles.values())
    drift_ok = max(full_res.max_drift_x_mm, full_res.max_drift_y_mm) <= full_res.drift_limit_mm

    render_zone_header("Tổng hợp Kết quả Phân tích & Kiểm chứng FEM 6 lớp Toàn nhà", "auto")
    k1, k2, k3, k4 = st.columns(4)
    k1.metric(
        "🤖 Kiểm chứng FEM 6 lớp",
        "6/6 LỚP ĐẠT" if all_6_ok else "CẦN KIỂM TRA",
        f"Benchmark + {len(frame_keys)} khung X & Y (ΣF=0, ΣM=0)",
    )
    k2.metric(
        "🤖 Đối chiếu Tab 2 ↔ FEM",
        f"Δ = {full_res.lt_vs_fem_diff_pct:.2f}%",
        f"Tab 2: {full_res.total_lt_base_N_des_kN:,.1f} kN | {cnt['n_main_beams']}DC·{cnt['n_long_beams']}DD·{cnt['n_sec_beams']}DP",
    )
    if _has_wind:
        k3.metric(
            "🤖 Chuyển vị đỉnh gió X / Y",
            f"{full_res.max_drift_x_mm:.1f} / {full_res.max_drift_y_mm:.1f} mm",
            f"GH H/500 = {full_res.drift_limit_mm:.1f} mm ({'ĐẠT' if drift_ok else 'VƯỢT'})",
        )
    else:
        k3.metric(
            "🤖 Tải trọng Gió trong tổ hợp",
            "Đã tắt Gió",
            "Đã loại bỏ ULS-2..7 & SLS-WIND",
        )
    max_n_base = max((r.N_max_kN for r in full_res.all_support_envelopes), default=0.0)
    k4.metric("🤖 Lực nén chân cột max", f"{max_n_base:.1f} kN", f"~{max_n_base / 10:.1f} tấn ({cnt['n_columns']} đoạn cột)")

    # Bảng & Biểu đồ Kiểm tra Chuyển vị ngang đỉnh (H/500) & Độ lệch tầng (h_i/300) — TCVN 2737:2023
    _dx_list = getattr(full_res, "story_drift_x", []) or []
    _dy_list = getattr(full_res, "story_drift_y", []) or []
    _drift_all_ok = bool(getattr(full_res, "drift_x_ok", True)) and bool(getattr(full_res, "drift_y_ok", True))
    if not _has_wind:
        st.info(
            "ℹ️ **Đã tắt tải trọng Gió:** Toàn bộ tổ hợp có gió (`ULS-2..7`, `SLS-3`, `SLS-WIND`) "
            "đã được tự động loại bỏ khỏi phân tích FEM và các bảng tổng hợp nội lực."
        )
    elif _dx_list or _dy_list:
        _exp_title = (
            f"📐 Kiểm tra Chuyển vị ngang đỉnh (H/500 = {full_res.drift_limit_mm:.1f} mm) & Độ lệch tầng (hᵢ/300) — "
            + ("✅ ĐẠT CẢ 2 PHƯƠNG X–Y" if _drift_all_ok else "⚠️ CẢNH BÁO VƯỢT GIỚI HẠN")
        )
        with st.expander(_exp_title, expanded=(not _drift_all_ok)):
            st.caption(
                "📌 Giải trên sơ đồ khung giảm độ cứng do nứt bê tông (**0.5·EᵦI** cho dầm, **0.7·EᵦI** cho cột) "
                "dưới tải trọng gió tiêu chuẩn **SLS-WIND** (TCVN 2737:2023 Phụ lục G & TCVN 5574:2018)."
            )
            if _drift_all_ok:
                render_action_button_marker(True)
                st.button(
                    "✅ Chuyển vị ngang X–Y đã ĐẠT H/500 (Đã khóa đề xuất tăng tiết diện)",
                    disabled=True,
                    width="stretch",
                    key=f"p3_btn_drift_ok_locked_{ver}", help='Thực hiện thao tác: Chuyển vị ngang X–Y đã ĐẠT H/500 (Đã khóa đề xuất tăng tiết diện).',
                )
            else:
                _dr_plan = suggest_drift_upsize_plan(info, full_res)
                with st.container(border=True):
                    st.error(
                        f"❌ **CẢNH BÁO CHUYỂN VỊ NGANG VƯỢT GIỚI HẠN H/500:** {_dr_plan.summary}"
                    )
                    _btn_cols = st.columns([1.3, 1.0]) if (not getattr(full_res, "drift_x_ok", True) and getattr(info, "wind_side_exposure", "") == "Độc lập (không che chắn)") else st.columns([1.0])
                    with _btn_cols[0]:
                        if _dr_plan.has_changes:
                            render_action_button_marker(False)
                            if st.button(
                                "🔴 Đồng ý tăng tiết diện đề xuất & Quay về Bước 1 (Thông số đầu vào)",
                                type="primary",
                                width="stretch",
                                key=f"p3_btn_auto_upsize_drift_{ver}", help='Thực hiện thao tác: Đồng ý tăng tiết diện đề xuất & Quay về Bước 1 (Thông số đầu vào).',
                            ):
                                from ui.components.step4_failure_advisor import sync_upsize_plan_and_return_to_step1

                                apply_section_upsize_plan(info, _dr_plan)
                                sync_upsize_plan_and_return_to_step1(
                                    info,
                                    st.session_state,
                                    _dr_plan,
                                    source_label="Bước 3 — Kiểm tra chuyển vị ngang (H/500)",
                                )
                                try:
                                    st.rerun(scope="app")
                                except TypeError:
                                    st.rerun()
                    if len(_btn_cols) > 1:
                        with _btn_cols[1]:
                            render_action_button_marker(False)
                            if st.button(
                                "🏘️ Đổi Gió hông (Liền kề 2 bên) & Quay về Bước 2",
                                width="stretch",
                                key=f"p3_btn_terraced_wind_{ver}", help='Thực hiện thao tác: Đổi Gió hông (Liền kề 2 bên) & Quay về Bước 2.',
                            ):
                                from core.workflow_state import ORDERED_NODES, get_workflow_state
                                from ui.components.sidebar import STEPS, request_scroll_to_top
                                from ui.components.step4_failure_advisor import invalidate_all_design_runs_for_recalc

                                _w_msg = apply_urban_wind_preset(info, "terraced_2")
                                invalidate_all_design_runs_for_recalc(st.session_state, clear_p1_widgets=False)
                                _wf3 = get_workflow_state()
                                _wf3["active_step"] = "step2"
                                _wf3["active_p2_subtab"] = "wind"
                                for _nid in ("step2_wind", "step2") + tuple(ORDERED_NODES[ORDERED_NODES.index("step3"):]):
                                    _wf3["committed_hashes"].pop(_nid, None)
                                    _wf3["dirty_flags"][_nid] = False
                                st.session_state["nav_step"] = STEPS[1]
                                st.session_state["_workflow_flash_msg"] = (
                                    f"🔄 {_w_msg} Vui lòng xác nhận lại **Tab 3. Tải Gió → Tab 4. Sơ đồ Truyền tải** rồi chạy lại **Bước 3 (Nội lực)**."
                                )
                                request_scroll_to_top()
                                try:
                                    st.rerun(scope="app")
                                except TypeError:
                                    st.rerun()
                    if _dr_plan.has_changes:
                        with st.expander(f"📋 Xem chi tiết {len(_dr_plan.changes)} cấu kiện dự kiến tăng tiết diện", expanded=False):
                            st.dataframe(
                                pd.DataFrame(
                                    [
                                        {
                                            "🤖 Loại": c.element_kind,
                                            "🤖 Tầng": c.story_name,
                                            "🤖 Ký hiệu": c.display_id,
                                            "🤖 Cũ (mm)": f"{c.old_b_mm}×{c.old_h_mm}",
                                            "🤖 Đề xuất (mm)": f"{c.new_b_mm}×{c.new_h_mm}",
                                            "🤖 Lý do": c.reason,
                                        }
                                        for c in _dr_plan.changes
                                    ]
                                ),
                                width="stretch",
                                hide_index=True,
                            )
            dc1, dc2 = st.columns(2)
            for _col, _dir_lbl, _d_list, _f_top, _ok_dir in (
                (dc1, "Phương X (Gió hông / Khung ngang)", _dx_list, full_res.max_drift_x_mm, getattr(full_res, "drift_x_ok", True)),
                (dc2, "Phương Y (Gió mặt tiền / Khung dọc)", _dy_list, full_res.max_drift_y_mm, getattr(full_res, "drift_y_ok", True)),
            ):
                with _col:
                    _top_inv = int(round((info.total_height_m * 1000.0) / _f_top)) if _f_top > 1e-4 else 99999
                    _st_txt = "✅ ĐẠT" if _ok_dir else "❌ KHÔNG ĐẠT"
                    st.markdown(
                        f"**{_dir_lbl}** — Đỉnh: **`{_f_top:.2f} mm`** "
                        f"(`H/{_top_inv}` ≤ `H/500 = {full_res.drift_limit_mm:.1f} mm`) → **{_st_txt}**"
                    )
                    if _d_list:
                        df_dr = pd.DataFrame(
                            [
                                {
                                    "🤖 Tầng": d.story_name,
                                    "🤖 Cao độ (m)": d.elevation_m,
                                    "🤖 uₓ đỉnh (mm)": d.ux_top_mm,
                                    "🤖 Δuᵢ tầng (mm)": d.delta_ux_mm,
                                    "🤖 Tỷ số hᵢ/Δuᵢ": f"h/{int(d.drift_ratio_inv)}" if d.drift_ratio_inv < 90000 else "≈ 0",
                                    "🤖 [hᵢ/300] (mm)": d.limit_mm,
                                    "🤖 Kết luận": "✅ Đạt" if d.ok else "❌ Vượt",
                                }
                                for d in _d_list
                            ]
                        )
                        st.dataframe(df_dr, width="stretch", hide_index=True)

            if _dx_list and _dy_list:
                import plotly.graph_objects as _go_dr
                _x_max_dr = max(
                    full_res.drift_limit_mm * 1.25,
                    max((d.ux_top_mm for d in _dx_list), default=0.0) * 1.12,
                    max((d.ux_top_mm for d in _dy_list), default=0.0) * 1.12,
                )
                fig_dr = _go_dr.Figure()
                fig_dr.add_vrect(
                    x0=0.0,
                    x1=full_res.drift_limit_mm,
                    fillcolor="rgba(34, 197, 94, 0.08)",
                    line_width=0,
                    annotation_text="Vùng ĐẠT (u ≤ H/500)",
                    annotation_position="bottom left",
                    annotation_font=dict(size=10, color="#22C55E"),
                )
                fig_dr.add_vrect(
                    x0=full_res.drift_limit_mm,
                    x1=_x_max_dr,
                    fillcolor="rgba(239, 68, 68, 0.08)",
                    line_width=0,
                    annotation_text="Vùng VƯỢT GIỚI HẠN",
                    annotation_position="bottom right",
                    annotation_font=dict(size=10, color="#EF4444"),
                )
                fig_dr.add_trace(
                    _go_dr.Scatter(
                        x=[0.0] + [d.ux_top_mm for d in _dx_list],
                        y=[0.0] + [d.elevation_m for d in _dx_list],
                        mode="lines+markers+text",
                        name="Phương X — Gió thổi hông nhà (Khung ngang)",
                        line=dict(color="#38BDF8", width=2.8),
                        marker=dict(size=8),
                        text=[""] + [f"{d.ux_top_mm:.1f}" for d in _dx_list],
                        textposition="top right",
                        textfont=dict(size=10, color="#38BDF8"),
                    )
                )
                fig_dr.add_trace(
                    _go_dr.Scatter(
                        x=[0.0] + [d.ux_top_mm for d in _dy_list],
                        y=[0.0] + [d.elevation_m for d in _dy_list],
                        mode="lines+markers+text",
                        name="Phương Y — Gió thổi mặt tiền (Khung dọc)",
                        line=dict(color="#F59E0B", width=2.8),
                        marker=dict(size=8),
                        text=[""] + [f"{d.ux_top_mm:.1f}" for d in _dy_list],
                        textposition="middle left",
                        textfont=dict(size=10, color="#F59E0B"),
                    )
                )
                fig_dr.add_vline(
                    x=full_res.drift_limit_mm,
                    line_dash="dash",
                    line_color="#EF4444",
                    line_width=2.0,
                    annotation_text=f"Giới hạn [u] = H/500 = {full_res.drift_limit_mm:.1f} mm",
                    annotation_position="top left",
                )
                from ui.ui_theme_css import is_light_theme

                _dr_dark = bool(st.session_state.get("plan_dark_bg", not is_light_theme()))
                _dr_bg = "#0f172a" if _dr_dark else "#ffffff"
                _dr_fg = "#e2e8f0" if _dr_dark else "#0f172a"
                _dr_grid = "rgba(148,163,184,0.18)" if _dr_dark else "rgba(15,23,42,0.12)"
                fig_dr.update_layout(
                    title=dict(
                        text="Biểu đồ Kiểm tra Độ võng / Chuyển vị ngang đỉnh nhà theo chiều cao (Tổ hợp Gió tiêu chuẩn SLS-WIND)",
                        font=dict(color=_dr_fg, size=13),
                    ),
                    paper_bgcolor=_dr_bg,
                    plot_bgcolor=_dr_bg,
                    font=dict(color=_dr_fg),
                    xaxis=dict(
                        title="Chuyển vị ngang tích lũy uₓ (mm) — Càng nhỏ càng cứng",
                        range=[0.0, _x_max_dr],
                        gridcolor=_dr_grid,
                        tickfont=dict(color=_dr_fg),
                        title_font=dict(color=_dr_fg),
                    ),
                    yaxis=dict(
                        title="Cao độ tầng z (m)",
                        gridcolor=_dr_grid,
                        tickfont=dict(color=_dr_fg),
                        title_font=dict(color=_dr_fg),
                    ),
                    height=340,
                    margin=dict(l=50, r=25, t=48, b=40),
                    legend=dict(orientation="h", yanchor="bottom", y=1.01, x=0, font=dict(color=_dr_fg)),
                )
                st.plotly_chart(fig_dr, width="stretch", key=f"p3_drift_curve_{ver}_{int(_dr_dark)}", config=_PLOTLY_CFG)

                with st.expander("📖 Thuyết minh cơ sở tiêu chuẩn & cách đọc biểu đồ Chuyển vị ngang (SLS-WIND)", expanded=False):
                    st.markdown(
                        f"""
**1. Ý nghĩa biểu đồ:** Biểu đồ mô tả độ nghiêng ngang tích lũy $u_x(z)$ của khung nhà dưới tác dụng của **tải trọng Gió tiêu chuẩn (TTGH Sử dụng — `SLS-WIND`)** từ chân công trình ($z = 0$) lên đỉnh mái ($H = {info.total_height_m:.2f}\\text{{ m}}$). Đường màu xanh là **Phương X (gió thổi vào mặt hông)**, đường màu cam là **Phương Y (gió thổi vào mặt tiền)**; đường đứt nét đỏ là ngưỡng cho phép $[u] = H/500 = {full_res.drift_limit_mm:.1f}\\text{{ mm}}$.

**2. Căn cứ tiêu chuẩn áp dụng:**
- **TCVN 2737:2023 (Mục 10 & Phụ lục E / Bảng E.1):** Xác định tải trọng gió tiêu chuẩn $W_k = W_{{3s,10}} \\cdot k(z_e) \\cdot c \\cdot G_f$ và giới hạn chuyển vị ngang đỉnh công trình khung BTCT không gây nứt tường xây ngăn chia:
  - Chuyển vị ngang đỉnh toàn nhà: $u_{{\\max}} \\le [u] = \\frac{{H}}{{500}} = \\frac{{{info.total_height_m * 1000:.0f}}}{{500}} = {full_res.drift_limit_mm:.1f}\\text{{ mm}}$.
  - Độ lệch tầng tương đối (inter-story drift): $\\Delta u_i = u_i - u_{{i-1}} \\le \\frac{{h_i}}{{300}}$.
- **TCVN 5574:2018:** Độ cứng uốn $E_b I$ của cột/dầm khung trong phân tích chuyển vị ngang đàn hồi tuyến tính.

**3. Lưu ý thực tế cho nhà phố:** Nếu Phương X (gió hông) vượt ngưỡng do bề rộng nhà nhỏ (1 nhịp khung), hãy kiểm tra **mức độ che chắn hông nhà** ở Bước 2 (nhà phố xây chen 2 bên được giảm tải gió hông) hoặc tăng chiều cao tiết diện cột theo phương X / bấm nút *Tự động tăng tiết diện* ở trên.
                        """
                    )

    tab_labels = [
        "📈 Biểu đồ Khung & Bao M-Q-N",
        "📊 Bao Toàn bộ Dầm (DC + DD + DP)",
        "📊 Bao Toàn bộ Cột (2 phương)",
        "⬇️ Phản lực Móng toàn mặt bằng",
        "🔍 Kiểm chứng FEM 6 lớp (Audit)",
        "📝 Thuyết minh Phân tích Chi tiết",
    ]
    active_tab = render_lazy_tab_bar(tab_labels, key=f"nhapho_p3_nav_{ver}")

    # --- TAB 1: BIỂU ĐỒ KHUNG & BAO M-Q-N ---
    if active_tab == tab_labels[0]:
        from utils.perf_cache import cached_plotly_figure

        st.caption(f"Đang hiển thị biểu đồ của: **{sel_frame_key}**")
        diag_chart_box = st.container()
        d1, d2 = st.columns([1.3, 1.5])
        with d1:
            combo_opts = [f"BAO NỘI LỰC ({len(bundle.combo_solutions)} Tổ hợp ULS)"] + list(bundle.combo_solutions.keys())
            diag_state_key = f"p3_diag_combo_{ver}"
            if st.session_state.get(diag_state_key) not in combo_opts:
                st.session_state[diag_state_key] = combo_opts[0]
            sel_combo = st.selectbox(
                "✍️ Chọn chế độ hiển thị:",
                combo_opts,
                format_func=_format_combo_option,
                key=diag_state_key, help="Chọn xem Biểu đồ Bao nội lực toàn bộ tổ hợp TTGH1 hoặc soi riêng từng tổ hợp đơn lẻ (ULS-1..7, SLS-1..3)."
            )
        with d2:
            sel_type = st.radio(
                "✍️ Loại biểu đồ:",
                ["M", "V", "N"],
                horizontal=True,
                format_func=lambda x: {"M": "Mô men uốn (M)", "V": "Lực cắt (Q)", "N": "Lực dọc (N)"}[x],
                key=f"p3_diag_type_{ver}", help="Chọn thành phần nội lực hiển thị trên khung: Mô-men uốn (M), Lực cắt (Q), Lực dọc (N) hoặc Biến dạng khung."
            )
        _b_fp = {
            "fkey": sel_frame_key,
            "nn": len(bundle.nodes),
            "nm": len(bundle.members),
            "nc": len(bundle.combo_solutions),
            "chk": round(
                sum(abs(float(getattr(b, "M_mid_pos_kNm", 0.0) or 0.0)) + abs(float(getattr(b, "M_left_neg_kNm", 0.0) or 0.0)) + abs(float(getattr(b, "M_right_neg_kNm", 0.0) or 0.0)) for b in bundle.beam_envelopes),
                3,
            ),
        }
        if sel_combo.startswith("BAO"):
            fig = cached_plotly_figure(
                "p3_frame_env",
                {**_b_fp, "t": sel_type},
                lambda: plot_frame_envelope_diagram(bundle, sel_type),
            )
        else:
            fig = cached_plotly_figure(
                "p3_frame_combo",
                {**_b_fp, "c": sel_combo, "t": sel_type},
                lambda: plot_frame_diagram(bundle.nodes, bundle.members, bundle.combo_solutions[sel_combo], sel_type),
            )
        with diag_chart_box:
            st.plotly_chart(fig, width="stretch", key=f"p3_frame_diag_{ver}", config=_PLOTLY_CFG)

        st.subheader(f"Biểu đồ Đường bao Mô men & Lực cắt Dầm — {sel_frame_key}")
        story_names = list(dict.fromkeys(b.story_name for b in bundle.beam_envelopes))
        if story_names:
            benv_box = st.container()
            sel_story = st.selectbox("✍️ Chọn tầng hiển thị biểu đồ bao dầm:", story_names, key=f"p3_benv_story_{ver}", help="Chọn tầng cụ thể để phóng to biểu đồ bao mô-men và lực cắt dọc theo tuyến dầm liên tục.")
            fig_benv = cached_plotly_figure(
                "p3_beam_env",
                {**_b_fp, "st": sel_story},
                lambda: plot_beam_envelope_chart(bundle, sel_story),
            )
            with benv_box:
                st.plotly_chart(
                    fig_benv,
                    width="stretch",
                    key=f"p3_benv_chart_{ver}",
                    config=_PLOTLY_CFG,
                )


    # --- TAB 2: BAO TOÀN BỘ DẦM ---
    elif active_tab == tab_labels[1]:
        st.subheader("Bảng Nội lực Bao TOÀN BỘ Dầm công trình (Đồng bộ 100% ký hiệu từ Tab 1)")
        f1, f2 = st.columns(2)
        with f1:
            filter_btype = st.multiselect(
                "✍️ Lọc theo loại dầm:",
                ["Dầm chính", "Dầm dọc", "Dầm phụ"],
                default=["Dầm chính", "Dầm dọc", "Dầm phụ"],
                key=f"p3_bm_flt_tp_{ver}", help="Lọc bảng hiển thị theo loại dầm (Dầm chính, Dầm dọc, Dầm phụ, Đà kiềng)."
            )
        with f2:
            all_st_names = [s.name for s in info.stories]
            filter_story = st.multiselect(
                "✍️ Lọc theo tầng:",
                all_st_names,
                default=all_st_names,
                key=f"p3_bm_flt_st_{ver}", help="Lọc bảng hiển thị theo một hoặc nhiều tầng cụ thể."
            )

        from core.geometry.topology_validator import validate_story_topology as _val_p3_st_topo

        _role_lbl_2d = {"normal": "Thường", "bridging": "Vượt nhịp", "cantilever": "Công-xôn", "floating": "Lơ lửng ⚠️"}
        _bm_role_map_2d = {}
        for _si_r, _st_r in enumerate(info.stories):
            _sr_r = _val_p3_st_topo(info, _si_r)
            for _bid_r, _bi_r in _sr_r.beam_roles.items():
                _bm_role_map_2d[(_st_r.name, _bi_r.label)] = _role_lbl_2d.get(_bi_r.role, "Thường")
                _bm_role_map_2d[(_st_r.name, _bid_r)] = _role_lbl_2d.get(_bi_r.role, "Thường")

        filtered_beams = [
            b
            for b in full_res.all_beam_envelopes
            if b.beam_type in filter_btype and b.story_name in filter_story
        ]
        df_b = pd.DataFrame(
            [
                {
                    "🤖 Ký hiệu (Tab 1)": b.member_id,
                    "🤖 Loại dầm": b.beam_type,
                    "🤖 Sơ đồ": _bm_role_map_2d.get((b.story_name, getattr(b, "base_label", "")), _bm_role_map_2d.get((b.story_name, b.member_id.split("-T")[0]), "Thường")),
                    "🤖 Vị trí / Trục": b.axis_label,
                    "🤖 Tầng": b.story_name,
                    "🤖 Nhịp (m)": b.span_m,
                    "🤖 Tiết diện": f"{b.b_mm}×{b.h_mm}",
                    "🤖 M⁻ trái (kNm)": b.M_left_neg_kNm,
                    "🤖 M⁺ nhịp (kNm)": b.M_mid_pos_kNm,
                    "🤖 M⁻ phải (kNm)": b.M_right_neg_kNm,
                    "🤖 M⁺ gối T/P": f"{getattr(b, 'M_left_pos_kNm', 0.0):.1f} / {getattr(b, 'M_right_pos_kNm', 0.0):.1f}",
                    "🤖 V_max (kN)": b.V_max_kN,
                    "🤖 Tổ hợp nguy hiểm": b.governing_combo,
                }
                for b in filtered_beams
            ]
        )
        st.dataframe(df_b, width="stretch", hide_index=True)

        tie_envs = getattr(full_res, "all_tie_beam_envelopes", []) or []
        if tie_envs:
            st.subheader("🧱 Bảng Nội lực Bao Hệ Đà kiềng tại cốt ±0.00 (DK-...)")
            df_dk = pd.DataFrame(
                [
                    {
                        "🤖 Ký hiệu đà kiềng": b.member_id,
                        "🤖 Trục": b.axis_label,
                        "🤖 Nhịp L (m)": b.span_m,
                        "🤖 Tiết diện (b×h)": f"{b.b_mm}×{b.h_mm}",
                        "🤖 M_trái (-) kNm": b.M_left_neg_kNm,
                        "🤖 M_nhịp (+) kNm": b.M_mid_pos_kNm,
                        "🤖 M_phải (-) kNm": b.M_right_neg_kNm,
                        "🤖 V_max (kN)": b.V_max_kN,
                        "🤖 Tổ hợp chi phối": b.governing_combo,
                    }
                    for b in tie_envs
                ]
            )
            st.dataframe(df_dk, width="stretch", hide_index=True)

    # --- TAB 3: BAO TOÀN BỘ CỘT ---
    elif active_tab == tab_labels[2]:
        st.subheader(f"Biểu đồ Bao Cột của {sel_frame_key}")
        st.plotly_chart(
            plot_column_envelope_chart(bundle),
            width="stretch",
            key=f"p3_col_env_chart_{ver}",
            config=_PLOTLY_CFG,
        )

        st.subheader("Bảng Nội lực Bao TOÀN BỘ Cột công trình (Đồng bộ tiết diện từng tầng & 2 phương X–Y)")
        all_st_names = [s.name for s in info.stories]
        sel_col_stories = st.multiselect(
            "✍️ Lọc cột theo tầng:",
            all_st_names,
            default=all_st_names,
            key=f"p3_col_flt_st_{ver}", help="Lọc danh sách cột hiển thị theo từng tầng công trình."
        )
        df_c = pd.DataFrame(
            [
                {
                    "🤖 Ký hiệu cột": c.member_id,
                    "🤖 Trục": c.axis_label,
                    "🤖 Tầng": c.story_name,
                    "🤖 Cao H (m)": c.height_m,
                    "🤖 Tiết diện (b×h)": f"{c.b_mm}×{c.h_mm}",
                    "🤖 N_max (kN)": c.N_max_kN,
                    "🤖 Mx_max (kNm)": c.Mx_max_kNm,
                    "🤖 My_max (kNm)": c.My_max_kNm,
                    "🤖 M_max (kNm)": c.M_max_kNm,
                    "🤖 V_max (kN)": c.V_max_kN,
                    "🤖 Tổ hợp chi phối": c.governing_combo,
                }
                for c in full_res.all_column_envelopes
                if c.story_name in sel_col_stories
            ]
        )
        st.dataframe(df_c, width="stretch", hide_index=True)

        _sub_role_p3 = info.get_sub_column_role_labels() if hasattr(info, "get_sub_column_role_labels") else {"col_label": "Cổ móng", "code_prefix": "CM", "height_sym": "H_cổ", "plinth_label": "Đà kiềng"}
        neck_envs = getattr(full_res, "all_neck_column_envelopes", []) or []
        if neck_envs:
            st.subheader(f"🧱 Bảng Nội lực Bao {_sub_role_p3['col_label']} ({_sub_role_p3['code_prefix']}-... — Móng → Tầng 1)")
            df_nk = pd.DataFrame(
                [
                    {
                        f"🤖 Ký hiệu {_sub_role_p3['col_label'].lower()}": c.member_id,
                        "🤖 Trục": c.axis_label,
                        f"🤖 Cao {_sub_role_p3['height_sym']} (m)": c.height_m,
                        "🤖 Tiết diện (b×h)": f"{c.b_mm}×{c.h_mm}",
                        "🤖 N_max (kN)": c.N_max_kN,
                        "🤖 Mx_max (kNm)": c.Mx_max_kNm,
                        "🤖 My_max (kNm)": c.My_max_kNm,
                        "🤖 Vx_max (kN)": c.Vx_max_kN,
                        "🤖 Vy_max (kN)": c.Vy_max_kN,
                        "🤖 Tổ hợp chi phối": c.governing_combo,
                    }
                    for c in neck_envs
                ]
            )
            st.dataframe(df_nk, width="stretch", hide_index=True)

    # --- TAB 4: PHẢN LỰC MÓNG ---
    elif active_tab == tab_labels[3]:
        st.subheader("Phản lực Bao tại Chân cột toàn mặt bằng (TTGH1 ULS & TTGH2 SLS — 2 phương X–Y)")
        _nk_h = float(getattr(full_res, "foundation_neck_height_m", 0.0) or 0.0)
        if _nk_h > 1e-4:
            st.caption(
                f"📌 Phản lực lấy tại ngàm mặt đài/đế móng (cao độ **-{_nk_h:.2f} m**), "
                f"đã tính đủ đốt cột **{(info.get_sub_column_role_labels()['col_label'] if hasattr(info, 'get_sub_column_role_labels') else 'Cổ móng')}**, hệ **{(info.get_sub_column_role_labels()['plinth_label'] if hasattr(info, 'get_sub_column_role_labels') else 'Đà kiềng')}** tại cốt ±0.00 và bảo toàn cân bằng tải 4 cấp."
            )
        df_r = pd.DataFrame(
            [
                {
                    "🤖 Trục chân cột": r.axis_label,
                    "🤖 N_tc SLS (kN)": r.N_std_kN,
                    "🤖 N_max ULS (kN)": r.N_max_kN,
                    "🤖 Mx_max (kNm)": r.Mx_max_kNm,
                    "🤖 My_max (kNm)": r.My_max_kNm,
                    "🤖 Hx_max (kN)": r.Hx_max_kN,
                    "🤖 Hy_max (kN)": r.Hy_max_kN,
                    "🤖 Tổ hợp chi phối": r.governing_combo,
                }
                for r in full_res.all_support_envelopes
            ]
        )
        st.dataframe(df_r, width="stretch", hide_index=True)

    # --- TAB 5: KIỂM CHỨNG FEM 6 LỚP (AUDIT) ---
    elif active_tab == tab_labels[4]:
        audit_combo = st.selectbox(
            "✍️ Chọn tổ hợp kiểm chứng sâu (Lớp 3, Lớp 4, Lớp 5a):",
            list(bundle.combo_solutions.keys()),
            format_func=_format_combo_option,
            key=f"p3_audit_combo_{ver}", help="Chọn tổ hợp tải trọng dùng kiểm tra cân bằng nút (Lớp 3), tĩnh học từng nhịp dầm (Lớp 4) và tổng lực dọc cột theo tầng (Lớp 5a)."
        )
        wind_combo = pick_wind_audit_combo(bundle)

        eq_checks = verify_global_equilibrium_all_combos(bundle)
        joint_checks = verify_joint_equilibrium(bundle, audit_combo)
        b_checks = verify_beam_statics(bundle, audit_combo)
        st_checks = verify_story_axial_equilibrium(bundle, audit_combo)
        sh_checks = verify_story_shear_equilibrium(bundle, wind_combo)

        a1, a2, a3, a4, a5, a6 = st.columns(6)
        a1.metric(
            "🤖 Lớp 1: Benchmark",
            f"{sum(1 for c in bench_checks if c.ok)}/{len(bench_checks)} ĐẠT",
            f"Max err {max(c.rel_err_pct for c in bench_checks):.3f}%",
        )
        a2.metric(
            "🤖 Lớp 2: Tổng thể",
            f"{sum(1 for c in eq_checks if c.ok)}/{len(eq_checks)} ĐẠT",
            "ΣFx=0, ΣFy=0, ΣMo=0",
        )
        a3.metric(
            "🤖 Lớp 3: Nút khung",
            f"{sum(1 for j in joint_checks if j.ok)}/{len(joint_checks)} ĐẠT",
            f"Max |ΔM|={max((abs(j.err_Mz_kNm) for j in joint_checks), default=0.0):.4f}",
        )
        a4.metric(
            "🤖 Lớp 4: Tĩnh học dầm",
            f"{sum(1 for b in b_checks if b.ok)}/{len(b_checks)} KHỚP",
            "M₀=wL²/8, ΔV=wL",
        )
        a5.metric(
            "🤖 Lớp 5: Mặt cắt tầng",
            "ĐẠT" if (all(s.ok for s in st_checks) and all(s.ok for s in sh_checks)) else "LỆCH",
            f"ΣN & ΣV gió ({wind_combo})",
        )
        a6.metric(
            "🤖 Lớp 6: Tab 2 ↔ FEM",
            "KHỚP" if sync_lt_ok else "LỆCH",
            f"Δ = {full_res.lt_vs_fem_diff_pct:.2f}% (≤ 1%)",
        )

        st.divider()
        st.subheader("Lớp 1. Bộ 5 Bài toán Chuẩn Giải tích (Chứng minh nhân giải `solve_frame_2d` khớp nghiệm đóng)")
        st.caption(
            "Chạy trực tiếp nhân giải FEM 2D trên 5 bài toán Sức bền vật liệu & Cơ học kết cấu kinh điển "
            "(Dầm 2 đầu ngàm, Công-xôn, Dầm liên tục 2 nhịp Clapeyron, Khung cổng Kleinlogel tải đứng & tải ngang)."
        )
        df_bench = pd.DataFrame(
            [
                {
                    "🤖 Mã": c.code,
                    "🤖 Bài toán chuẩn": c.case_name,
                    "🤖 Đại lượng đối chiếu": c.metric_name,
                    "🤖 Công thức giải tích": c.formula_ref,
                    "🤖 Lý thuyết": c.theory_val,
                    "🤖 FEM 2D": c.fem_val,
                    "🤖 ĐVT": c.unit,
                    "🤖 Sai số (%)": c.rel_err_pct,
                    "🤖 KL": "✅ ĐẠT" if c.ok else "❌ LỆCH",
                }
                for c in bench_checks
            ]
        )
        st.dataframe(df_bench, width="stretch", hide_index=True)

        st.subheader(f"Lớp 2. Cân bằng Tĩnh học Tổng thể — {sel_frame_key} ({len(eq_checks)} Tổ hợp TTGH1)")
        df_eq = pd.DataFrame(
            [
                {
                    "🤖 Tổ hợp": c.combo_code,
                    "🤖 ΣFx tải (kN)": c.applied_Fx_kN,
                    "🤖 ΣRx gối (kN)": c.reaction_Rx_kN,
                    "🤖 Sai số ΔFx": c.err_Fx_kN,
                    "🤖 ΣFy xuống (kN)": c.applied_Fy_down_kN,
                    "🤖 ΣRy lên (kN)": c.reaction_Ry_up_kN,
                    "🤖 Sai số ΔFy": c.err_Fy_kN,
                    "🤖 Sai số ΔMo (kNm)": c.err_MO_kNm,
                    "🤖 Kết luận": "✅ ĐẠT" if c.ok else "❌ LỖI",
                }
                for c in eq_checks
            ]
        )
        st.dataframe(df_eq, width="stretch", hide_index=True)

        st.subheader(f"Lớp 3. Cân bằng Lực & Mô men tại toàn bộ Nút khung tự do ({sel_frame_key} — {audit_combo})")
        df_jt = pd.DataFrame(
            [
                {
                    "🤖 Nút khung": j.node_label,
                    "🤖 Tọa độ (x, y)": f"({j.x_m:.2f}, {j.y_m:.2f})",
                    "🤖 Fx tải / ΣFx thanh": f"{j.ext_Fx_kN:.2f} / {j.sum_Fx_mem_kN:.2f}",
                    "🤖 ΔFx": j.err_Fx_kN,
                    "🤖 Fy tải / ΣFy thanh": f"{j.ext_Fy_kN:.2f} / {j.sum_Fy_mem_kN:.2f}",
                    "🤖 ΔFy": j.err_Fy_kN,
                    "🤖 Mz tải / ΣMz thanh": f"{j.ext_Mz_kNm:.2f} / {j.sum_Mz_mem_kNm:.2f}",
                    "🤖 ΔMz": j.err_Mz_kNm,
                    "🤖 KL": "✅ ĐẠT" if j.ok else "❌ LỖI",
                }
                for j in joint_checks
            ]
        )
        st.dataframe(df_jt, width="stretch", hide_index=True)

        st.subheader(f"Lớp 4. Kiểm chứng Giải tích từng nhịp Dầm ({sel_frame_key} — {audit_combo}) & Phân rã Tải trọng")
        df_bc = pd.DataFrame(
            [
                {
                    "🤖 Dầm": b.beam_id,
                    "🤖 Tầng": b.story_name,
                    "🤖 L (m)": b.L_m,
                    "🤖 w (kN/m)": b.w_kN_m,
                    "🤖 M_trái / M_giữa / M_phải": f"{b.M_i_kNm} / {b.M_mid_kNm} / {b.M_j_kNm}",
                    "🤖 M₀ FEM": b.M0_fem_kNm,
                    "🤖 wL²/8": b.M0_theory_kNm,
                    "🤖 ΔM": b.err_M_kNm,
                    "🤖 ΔV / wL": f"{b.dV_fem_kN} / {b.dV_theory_kN}",
                    "🤖 KL": "✅ KHỚP" if b.ok else "❌ LỆCH",
                }
                for b in b_checks
            ]
        )
        st.dataframe(df_bc, width="stretch", hide_index=True)

        combined_loads = list(bundle.beam_load_details) + list(full_res.secondary_beam_loads)
        if combined_loads:
            with st.expander("📋 Truy xuất chi tiết Phân rã Tải trọng từng nhịp Dầm (+ Dầm phụ DP)", expanded=False):
                df_ld = pd.DataFrame(
                    [
                        {
                            "🤖 Ký hiệu dầm": d["beam_id"],
                            "🤖 Loại": d.get("beam_type", "Dầm chính"),
                            "🤖 Tầng": d["story_name"],
                            "🤖 Tiết diện": d.get("section", ""),
                            "🤖 L (m)": d["span_m"],
                            "🤖 Bản thân (kN/m)": d["g_self_kN_m"],
                            "🤖 Tường (kN/m)": d["g_wall_kN_m"],
                            "🤖 Mô tả tường": d["wall_desc"],
                            "🤖 TT sàn+Thang+BC+DP (kN/m)": d["g_slab_kN_m"],
                            "🤖 HT sàn (kN/m)": d["q_total_HT_kN_m"],
                            "🤖 Tổng ULS-1 (kN/m)": d["q_ULS1_kN_m"],
                        }
                        for d in combined_loads
                    ]
                )
                st.dataframe(df_ld, width="stretch", hide_index=True)

        c5a, c5b = st.columns(2)
        with c5a:
            st.subheader(f"Lớp 5a. Cân bằng Lực dọc Cột theo Tầng ({audit_combo})")
            df_sc = pd.DataFrame(
                [
                    {
                        "🤖 Tầng": s.story_name,
                        "🤖 Cao độ (m)": f"+{s.elevation_top_m:.2f}",
                        "🤖 ΣP từ tầng lên mái (kN)": s.sum_load_above_kN,
                        "🤖 ΣN cột (kN)": s.sum_col_N_kN,
                        "🤖 ΔN (kN)": s.err_N_kN,
                        "🤖 KL": "✅ KHỚP" if s.ok else "❌ LỆCH",
                    }
                    for s in st_checks
                ]
            )
            st.dataframe(df_sc, width="stretch", hide_index=True)

        with c5b:
            st.subheader(f"Lớp 5b. Cân bằng Lực cắt Gió theo Tầng ({wind_combo})")
            df_sh = pd.DataFrame(
                [
                    {
                        "🤖 Tầng": s.story_name,
                        "🤖 Cao độ (m)": f"+{s.elevation_top_m:.2f}",
                        "🤖 ΣF gió trên tầng (kN)": s.sum_wind_above_kN,
                        "🤖 ΣV cột (kN)": s.sum_col_V_kN,
                        "🤖 ΔV (kN)": s.err_V_kN,
                        "🤖 KL": "✅ KHỚP" if s.ok else "❌ LỆCH",
                    }
                    for s in sh_checks
                ]
            )
            st.dataframe(df_sh, width="stretch", hide_index=True)

        st.subheader("Lớp 6. Đối chiếu chéo Toàn công trình (Tab 2 Truyền tải 4 cấp ↔ Tab 3 FEM Khung X & Khung Y)")
        df_cross = pd.DataFrame(
            [
                {
                    "🤖 Nguồn kiểm soát": "Tab 2 — Tổng tải đứng toàn nhà (4 cấp, ULS)",
                    "🤖 Tổng phản lực đứng (kN)": full_res.total_lt_base_N_des_kN,
                    "🤖 Chênh lệch so với Tab 2 (kN)": 0.0,
                    "🤖 Sai số (%)": 0.0,
                    "🤖 Kết luận": "📌 MỐC CHUẨN",
                },
                {
                    "🤖 Nguồn kiểm soát": f"Tab 3 — Tổng phản lực FEM {cnt['n_frames_x']} khung ngang X (ULS-1)",
                    "🤖 Tổng phản lực đứng (kN)": full_res.total_fem_base_N_uls1_x_kN,
                    "🤖 Chênh lệch so với Tab 2 (kN)": round(full_res.total_fem_base_N_uls1_x_kN - full_res.total_lt_base_N_des_kN, 2),
                    "🤖 Sai số (%)": round(
                        abs(full_res.total_fem_base_N_uls1_x_kN - full_res.total_lt_base_N_des_kN)
                        / max(full_res.total_lt_base_N_des_kN, 1e-6)
                        * 100.0,
                        3,
                    ),
                    "🤖 Kết luận": "✅ KHỚP" if sync_lt_ok else "❌ LỆCH",
                },
                {
                    "🤖 Nguồn kiểm soát": f"Tab 3 — Tổng phản lực FEM {cnt['n_frames_y']} khung dọc Y (ULS-1)",
                    "🤖 Tổng phản lực đứng (kN)": full_res.total_fem_base_N_uls1_y_kN,
                    "🤖 Chênh lệch so với Tab 2 (kN)": round(full_res.total_fem_base_N_uls1_y_kN - full_res.total_lt_base_N_des_kN, 2),
                    "🤖 Sai số (%)": round(
                        abs(full_res.total_fem_base_N_uls1_y_kN - full_res.total_lt_base_N_des_kN)
                        / max(full_res.total_lt_base_N_des_kN, 1e-6)
                        * 100.0,
                        3,
                    ),
                    "🤖 Kết luận": "✅ KHỚP" if sync_lt_ok else "❌ LỆCH",
                },
            ]
        )
        st.dataframe(df_cross, width="stretch", hide_index=True)

    # --- TAB 6: THUYẾT MINH PHÂN TÍCH CHI TIẾT (CHUẨN THẨM TRA) ---
    else:
        st.subheader(f"Thuyết minh Phân tích Nội lực chuẩn Thẩm tra — {sel_frame_key}")
        st.caption(
            "Cho phép đơn vị thẩm tra chọn bất kỳ Tổ hợp, Dầm hoặc Cột nào để xem phép thay số tính tay chi tiết từ chuyển vị nút "
            "(ux, uy, θz) ra đúng nội lực (N, V, M), kèm bảng đầy đủ nút – phần tử và tải file Word (.docx) gửi thẩm tra."
        )

        combo_list = list(bundle.combo_solutions.keys())
        beam_ids = [m.id for m in bundle.members if m.member_type == "beam"]
        col_ids = [m.id for m in bundle.members if m.member_type == "column"]
        wind_c_def = pick_wind_audit_combo(bundle)

        m_c1, m_c2, m_c3, m_c4 = st.columns([1.0, 1.1, 1.1, 1.1], gap="small")
        with m_c1:
            memo_combo = st.selectbox(
                "✍️ Tổ hợp kiểm tra chính (Dầm & Nút):",
                combo_list,
                index=combo_list.index("ULS-1") if "ULS-1" in combo_list else 0,
                key=f"p3_memo_combo_{ver}", help="Chọn tổ hợp tải trọng (khuyến nghị ULS-1) để xuất phép thay số tính tay chi tiết cho dầm và cân bằng nút trong thuyết minh thẩm tra."
            )
        with m_c2:
            sel_beam_hc = (
                st.selectbox("✍️ Chọn Dầm thay số tính tay:", beam_ids, key=f"p3_memo_bm_{ver}", help="Chọn nhịp dầm cụ thể để trình bày chi tiết phép tính tay từ chuyển vị nút (ux, uy, θz) ra đúng mô-men M và lực cắt V.")
                if beam_ids
                else None
            )
        with m_c3:
            sel_col_hc = (
                st.selectbox("✍️ Chọn Cột thay số tính tay:", col_ids, key=f"p3_memo_col_{ver}", help="Chọn đoạn cột cụ thể để kiểm chứng tính tay lực dọc N, mô-men M và lực cắt V từ chuyển vị 2 đầu cột.")
                if col_ids
                else None
            )
        with m_c4:
            col_combo_hc = st.selectbox(
                "✍️ Tổ hợp kiểm tra Cột (nên chọn có gió):",
                combo_list,
                index=combo_list.index(wind_c_def) if wind_c_def in combo_list else 0,
                key=f"p3_memo_col_c_{ver}", help="Chọn tổ hợp kiểm chứng tính tay cho cột (nên chọn tổ hợp có gió như ULS-4/ULS-2 để thấy rõ mô-men uốn & lực cắt)."
            )

        audit_docx_bytes = export_analysis_audit_word_bytes(
            info=info,
            bundle=bundle,
            full_building=full_res,
            combo_code=memo_combo,
            beam_id=sel_beam_hc,
            col_id=sel_col_hc,
            col_combo_code=col_combo_hc,
        )
        st.download_button(
            label=f"⬇️ Tải riêng Hồ sơ Thuyết minh & Kiểm chứng Nội lực chuẩn Thẩm tra — {sel_frame_key} (.docx)",
            data=audit_docx_bytes,
            file_name=f"ThuyetMinh_NoiLuc_ThamTra_{memo_combo}.docx",
            mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            width="stretch",
            type="primary",
            key=f"p3_dl_audit_docx_{ver}", help='Tải xuống tệp hồ sơ kỹ thuật / bảng tính từ bước hiện tại.',
        )

        with st.expander("📐 Bảng 1 — Tóm tắt Đặc trưng Độ cứng tiết diện đưa vào ma trận [K]", expanded=True):
            st.dataframe(_build_stiffness_summary_df(bundle), width="stretch", hide_index=True)

        with st.expander(f"📋 Bảng 2 — Minh bạch toàn bộ Nút, Tải nút, Chuyển vị giải ra (ux, uy, θz) & Phản lực gối ({memo_combo})", expanded=False):
            st.dataframe(pd.DataFrame(build_nodes_audit_rows(bundle, memo_combo)), width="stretch", hide_index=True)

        with st.expander(f"📋 Bảng 3 — Minh bạch toàn bộ Phần tử Dầm–Cột, Độ cứng A/I/EA/EI, Tải w, Lực ngàm & Nội lực ({memo_combo})", expanded=False):
            st.dataframe(pd.DataFrame(build_members_audit_rows(bundle, memo_combo)), width="stretch", hide_index=True)

        j_hc = build_joint_hand_check(bundle, memo_combo)
        if j_hc.get("rows"):
            with st.expander(f"⚖️ Bảng 4 — Chi tiết tổng hợp lực & mô men tại Nút khung `{j_hc['node_label']}` ({memo_combo})", expanded=False):
                st.dataframe(pd.DataFrame(j_hc["rows"]), width="stretch", hide_index=True)

        st.divider()
        st.markdown(
            build_frame_calc_memo(
                info,
                bundle,
                full_building=full_res,
                combo_code=memo_combo,
                beam_id=sel_beam_hc,
                col_id=sel_col_hc,
                col_combo_code=col_combo_hc,
            )
        )

