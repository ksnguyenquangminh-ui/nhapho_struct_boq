"""Tab 2 Bước 3: Phân tích Khung không gian 3D (Sơ đồ tính 3D, Truyền tải 3D, Tổ hợp 3D & Biểu đồ M-Q-N-T 3D)."""

from __future__ import annotations

from typing import Callable, List, Optional

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from config.load_standards import IMPORTANCE_FACTORS
from core.analysis.building_analysis import FullBuildingAnalysis
from core.analysis.space_frame_audit_report import (
    build_3d_joint_equilibrium_check,
    build_3d_members_audit_rows,
    build_3d_nodes_audit_rows,
    build_3d_stiffness_summary_rows,
    build_space_frame_calc_memo,
    export_space_frame_audit_word_bytes,
    pick_default_3d_combo,
    pick_default_3d_wind_combo,
    pick_governing_3d_beam_id,
    pick_governing_3d_col_id,
)
from models.project_model import ProjectInfo
from ui.ui_helpers import (
    render_action_button_marker,
    render_lazy_tab_bar,
    render_zone_header,
)
from utils.plotting_3d_frame import (
    build_preview_space_frame_geometry,
    plot_space_frame_diagram_3d,
    plot_space_frame_geometry_3d,
    plot_space_frame_load_3d,
)

_PLOTLY_CFG = {
    "scrollZoom": True,
    "doubleClick": "reset",
    "displayModeBar": "hover",
    "displaylogo": False,
}


from ui.components.p3_seismic_panel import render_seismic_and_modal_panel


def render_space_frame_3d_tab(
    info: ProjectInfo,
    ver: int,
    include_wind: bool,
    use_wall_layout: bool,
    res3d: Optional[FullBuildingAnalysis],
    is_3d_synced: bool,
    on_solve_3d: Callable[[bool], None],
) -> None:
    """Hiển thị đầy đủ Sơ đồ tính 3D, Sơ đồ truyền tải 3D, Bảng tổ hợp 3D, Biểu đồ M-Q-N-T 3D & Bảng bao 3D."""
    render_zone_header(
        "🧊 Mô hình Phần tử Hữu hạn Khung không gian 3D (6 bậc tự do/nút • TCVN 5574 & 2737)",
        "auto",
        "Liên kết đồng thời toàn bộ hệ cột, cổ móng, đà kiềng, dầm chính X & dầm dọc Y trong 1 ma trận độ cứng không gian 12×12 (có xoắn St. Venant GJ/L).",
    )

    c_opt, c_bg, c_info = st.columns([1.25, 0.85, 1.45])
    with c_opt:
        rigid_diaphragm = st.checkbox(
            "✍️ Bật Sàn cứng trong mặt phẳng (Master-Slave Rigid Diaphragm)",
            value=bool(getattr(info, "rigid_diaphragm_3d", True)),
            key=f"p3_3d_rigid_diaphragm_{ver}",
            help=(
                "Mô phỏng bản sàn BTCT toàn khối có độ cứng vô cùng lớn trong mặt phẳng ngang: "
                "liên kết các khung cùng chuyển vị và phân phối tải gió theo độ cứng thực từng trục (tương tự ETABS)."
            ),
        )
        info.rigid_diaphragm_3d = bool(rigid_diaphragm)
    with c_bg:
        dark_bg_3d = st.checkbox(
            "⬛ Nền đen CAD 3D",
            value=bool(st.session_state.get("plan_dark_bg", True)),
            key=f"p3_3d_dark_bg_{ver}", help="Chuyển nền biểu đồ khung không gian 3D giữa nền tối phong cách AutoCAD và nền sáng phục vụ in ấn."
        )
    with c_info:
        st.caption(
            "🤖 Khi bật **Sàn cứng (Rigid Diaphragm)**, tải trọng gió phân phối theo độ cứng thực từng trục khung và tự kể đến "
            "**xoắn tổng thể mặt bằng** khi bố trí cầu thang/cột không đối xứng."
        )

    sf_model = (getattr(res3d, "space_frame_model", None) or {}) if res3d is not None else {}

    # ==========================================================================
    # KHỐI 1: SƠ ĐỒ TÍNH 3D, SƠ ĐỒ TRUYỀN TẢI 3D & BẢNG TỔ HỢP 3D
    # ==========================================================================
    with st.expander("⚙️ Sơ đồ tính Khung không gian 3D, Sơ đồ Truyền tải 3D & Bảng Tổ hợp 3D", expanded=True):
        from utils.perf_cache import cached_plotly_figure, compute_info_sig

        _sf_info_sig = compute_info_sig(info)
        _sf_fp = {
            "info": _sf_info_sig,
            "n_nodes": len(sf_model.get("nodes") or []),
            "n_mems": len(sf_model.get("members") or []),
            "n_sols": len(sf_model.get("combo_solutions") or {}),
            "beam_chk": round(
                sum(abs(float(getattr(b, "M_mid_pos_kNm", 0.0) or 0.0)) + abs(float(getattr(b, "M_left_neg_kNm", 0.0) or 0.0)) + abs(float(getattr(b, "M_right_neg_kNm", 0.0) or 0.0)) for b in (getattr(res3d, "all_beam_envelopes", None) or [])),
                3,
            )
            if res3d is not None
            else 0.0,
            "wind": bool(include_wind),
            "wall": bool(use_wall_layout),
            "eq": bool(getattr(res3d, "include_seismic", False)) if res3d is not None else False,
            "rigid": bool(rigid_diaphragm),
            "dark": bool(dark_bg_3d),
        }
        if sf_model and sf_model.get("basic_load_cases"):
            sf_top_box = st.container()
            blc_3d = sf_model["basic_load_cases"]
            lc_keys = list(blc_3d.keys())
            lc_labels = {k: str(v.get("label", k)) for k, v in blc_3d.items()}
            lc_state_key = f"p3_3d_load_case_{ver}"
            if st.session_state.get(lc_state_key) not in lc_keys:
                st.session_state[lc_state_key] = lc_keys[0]

            sel_lc = st.selectbox(
                "✍️ Chọn trường hợp tải hiển thị trên Sơ đồ Truyền tải 3D:",
                lc_keys,
                index=lc_keys.index(st.session_state[lc_state_key]),
                format_func=lambda k: lc_labels.get(k, k),
                key=lc_state_key, help="Chọn trường hợp tải cơ bản 3D (TT, HT ô sàn toàn phần/cách nhịp/bàn cờ, Gió ±X/±Y) để kiểm tra tải đặt lên mô hình 3D."
            )

            fig_sf_geom = cached_plotly_figure(
                "sf3d_geom",
                _sf_fp,
                lambda: plot_space_frame_geometry_3d(info, sf_model, dark_bg=dark_bg_3d, show_diaphragm=bool(rigid_diaphragm), height=460),
            )
            fig_sf_load = cached_plotly_figure(
                "sf3d_load",
                {**_sf_fp, "lc": sel_lc},
                lambda: plot_space_frame_load_3d(info, sf_model, load_case=sel_lc, dark_bg=dark_bg_3d, height=460),
            )
            with sf_top_box:
                col_g3, col_l3 = st.columns(2, gap="small")
                with col_g3:
                    st.plotly_chart(
                        fig_sf_geom,
                        width="stretch",
                        key=f"p3_3d_geom_chart_{ver}",
                        config=_PLOTLY_CFG,
                    )
                with col_l3:
                    st.plotly_chart(
                        fig_sf_load,
                        width="stretch",
                        key=f"p3_3d_load_chart_{ver}",
                        config=_PLOTLY_CFG,
                    )
                _m3_list = sf_model.get("members") or []
                _n3_list = sf_model.get("nodes") or []
                _n_sec3 = sum(1 for _mm in _m3_list if str(_mm.id).upper().startswith(("DP", "DCX", "DM")))
                _n_rel3 = sum(1 for _mm in _m3_list if _mm.member_type == "beam" and str(getattr(_mm, "end_release", "fixed_fixed") or "fixed_fixed").lower() in ("pin_pin", "semi_fixed"))
                _n_off3 = sum(1 for _mm in _m3_list if any(abs(float(_v)) > 1e-4 for _v in (*(getattr(_mm, "ecc_i_m", (0, 0, 0)) or (0, 0, 0)), *(getattr(_mm, "ecc_j_m", (0, 0, 0)) or (0, 0, 0)))))
                _n_sub3 = sum(1 for _mm in _m3_list if str(getattr(_mm, "parent_member_id", "") or ""))
                if _n_sec3 or _n_rel3 or _n_off3 or _n_sub3:
                    st.caption(
                        f"🔬 **Chi tiết ma trận 3D 6-DOF:** **{_n_sec3}** thanh DP/DCX/DM trực tiếp • "
                        f"**{_n_sub3}** đoạn dầm chia Sub-mesh • **{_n_rel3}** thanh giải phóng khớp (End Release) • "
                        f"**{_n_off3}** phần tử gắn Rigid Offset (tổng {len(_n3_list)} nút / {len(_m3_list)} thanh)."
                    )
        else:
            fig_sf_pv = cached_plotly_figure(
                "sf3d_geom_preview",
                {"info": _sf_info_sig, "rigid": bool(rigid_diaphragm), "dark": bool(dark_bg_3d)},
                lambda: plot_space_frame_geometry_3d(
                    info,
                    build_preview_space_frame_geometry(info, rigid_diaphragm=bool(rigid_diaphragm)),
                    dark_bg=dark_bg_3d,
                    show_diaphragm=bool(rigid_diaphragm),
                    height=440,
                ),
            )
            st.plotly_chart(
                fig_sf_pv,
                width="stretch",
                key=f"p3_3d_geom_preview_{ver}",
                config=_PLOTLY_CFG,
            )
            st.caption("ℹ️ Nhấn nút **🚀 Chạy phân tích Khung không gian 3D** bên dưới để hiển thị đầy đủ **Sơ đồ Truyền tải 3D**, **Bảng Tổ hợp 3D** và **Biểu đồ Nội lực M-Q-N-T 3D**.")

        # Bảng Tổ hợp Tải trọng 3D & Kiểm soát cân bằng tổng thể
        gamma_n = IMPORTANCE_FACTORS.get(info.importance_class, 1.0)
        render_zone_header(
            "🔗 Bảng Tổ hợp Tải trọng & Kiểm soát Tổ hợp Nội lực Khung không gian 3D (TCVN 2737:2023)",
            "auto",
            f"Hệ số tầm quan trọng γn = {gamma_n} • Gió Gf = {info.wind_gf:.2f} • Tách đủ tổ hợp Gió 4 hướng (±X, ±Y) + Hoạt tải cách tầng + SLS nứt",
        )
        combo_rows = sf_model.get("combo_table") or []
        if combo_rows:
            st.dataframe(
                pd.DataFrame(
                    [
                        {
                            "🤖 Mã tổ hợp 3D": r["code"],
                            "🤖 TTGH": r["limit_state"],
                            "🤖 Mô tả tổ hợp": r["description"],
                            "🤖 Hệ số thành phần": r["factors"],
                            "🤖 ΣRz đáy (kN)": r["total_Rz_kN"],
                            "🤖 ΣRx / ΣRy (kN)": f"{r['total_Rx_kN']:.1f} / {r['total_Ry_kN']:.1f}",
                            "🤖 Đỉnh Δx / Δy (mm)": f"{r['max_drift_x_mm']:.1f} / {r['max_drift_y_mm']:.1f}",
                            "🤖 Sai số ΣF (kN)": r["eq_err_kN"],
                        }
                        for r in combo_rows
                    ]
                ),
                width="stretch",
                hide_index=True,
            )
        else:
            st.caption("Bảng tổ hợp 3D chi tiết (gồm tổng phản lực đáy ΣRz, ΣRx, ΣRy, chuyển vị đỉnh & sai số cân bằng ΣF = 0) sẽ tự cập nhật ngay sau khi bấm chạy giải 3D.")

        btn_3d_done = bool(is_3d_synced and res3d is not None and bool(sf_model))
        render_action_button_marker(btn_3d_done)
        if st.button(
            (
                "✅ Đã giải đồng bộ Khung không gian 3D (Đã khóa — tự mở khi mô hình hoặc Sàn cứng thay đổi)"
                if btn_3d_done
                else "🚀 Chạy phân tích Khung không gian 3D (6 DOF/nút + Tổ hợp ULS/SLS + Biểu đồ M-Q-N-T 3D)"
            ),
            type="primary",
            disabled=btn_3d_done,
            width="stretch",
            key=f"btn_p3_solve_3d_{ver}", help='Thực hiện thao tác điều khiển trên giao diện thiết kế.',
        ):
            on_solve_3d(bool(rigid_diaphragm))
            return

    if res3d is None:
        return

    if not is_3d_synced:
        st.warning(
            "⚠️ Thông số Bước 1–2, tùy chọn Gió/Tường hoặc chế độ **Sàn cứng (Rigid Diaphragm)** vừa thay đổi sau lần giải 3D gần nhất. "
            "Hãy nhấn lại nút **🚀 Chạy phân tích Khung không gian 3D** để cập nhật."
        )

    sp = res3d.space_frame_summary or {}
    n_nodes = int(sp.get("n_nodes", 0))
    n_members = int(sp.get("n_members", 0))
    n_dofs = int(sp.get("n_dofs", 0))
    n_combos = int(sp.get("n_combos", 0))
    max_eq_err = float(sp.get("max_equilibrium_err_kN", 0.0))
    tot_rz_3d = float(sp.get("total_base_Rz_uls1_kN", res3d.total_fem_base_N_uls1_x_kN))
    t_rx = float(sp.get("torsion_ratio_x", 1.0))
    t_ry = float(sp.get("torsion_ratio_y", 1.0))
    max_t_bm = float(sp.get("max_beam_torsion_kNm", 0.0))
    diaph_on = bool(sp.get("rigid_diaphragm", True))

    drift_ok_3d = bool(getattr(res3d, "drift_x_ok", True)) and bool(getattr(res3d, "drift_y_ok", True))
    eq_ok_3d = max_eq_err <= 0.5
    sync_ok_3d = res3d.lt_vs_fem_diff_pct <= 1.0

    # --- 5 THẺ KPI KHUNG KHÔNG GIAN 3D ---
    k1, k2, k3, k4, k5 = st.columns(5)
    k1.metric(
        "🤖 Quy mô FEM 3D",
        f"{n_nodes} nút · {n_members} thanh",
        f"{n_dofs:,} DOF · {n_combos} tổ hợp ULS",
    )
    k2.metric(
        "🤖 Cân bằng ΣF = 0",
        "ĐẠT" if eq_ok_3d else "KIỂM TRA",
        f"Max |ΔF| = {max_eq_err:.4f} kN | Diaphragm: {'BẬT' if diaph_on else 'TẮT'}",
    )
    k3.metric(
        "🤖 Tab 2 ↔ FEM 3D",
        f"Δ = {res3d.lt_vs_fem_diff_pct:.2f}%",
        f"Tab 2: {res3d.total_lt_base_N_des_kN:,.1f} | 3D: {tot_rz_3d:,.1f} kN" + (" ✅" if sync_ok_3d else " ⚠️"),
    )
    if include_wind:
        k4.metric(
            "🤖 Chuyển vị đỉnh 3D X / Y",
            f"{res3d.max_drift_x_mm:.1f} / {res3d.max_drift_y_mm:.1f} mm",
            f"GH H/500 = {res3d.drift_limit_mm:.1f} mm ({'ĐẠT' if drift_ok_3d else 'VƯỢT'})",
        )
    else:
        k4.metric("🤖 Tải Gió 3D", "Đã tắt Gió", "Chỉ tổ hợp tải đứng ULS/SLS")
    k5.metric(
        "🤖 Xoắn không gian 3D",
        f"T_max = {max_t_bm:.2f} kNm",
        f"Xoắn tầng Δmax/Δavg: X={t_rx:.2f} · Y={t_ry:.2f}",
    )

    # --- EXPANDER CHUYỂN VỊ NGANG & XOẮN TẦNG 3D ---
    dx_list = getattr(res3d, "story_drift_x", []) or []
    dy_list = getattr(res3d, "story_drift_y", []) or []
    if include_wind and (dx_list or dy_list):
        exp_lbl = (
            f"📐 Kiểm tra Chuyển vị ngang 3D (H/500 = {res3d.drift_limit_mm:.1f} mm) & Tỷ số xoắn tầng — "
            + ("✅ ĐẠT CẢ 2 PHƯƠNG X–Y" if drift_ok_3d else "⚠️ VƯỢT GIỚI HẠN")
        )
        with st.expander(exp_lbl, expanded=(not drift_ok_3d)):
            st.caption(
                f"📌 Mô hình 3D giảm độ cứng sau nứt (**0.5·EᵦI** dầm, **0.7·EᵦI** cột), "
                f"Sàn cứng Diaphragm: **{'BẬT' if diaph_on else 'TẮT'}** | "
                f"Lực cắt đáy gió: **Vx = {float(sp.get('base_shear_wx_kN', 0.0)):.1f} kN**, "
                f"**Vy = {float(sp.get('base_shear_wy_kN', 0.0)):.1f} kN** | "
                f"Tỷ số xoắn tầng max: **X = {t_rx:.2f}**, **Y = {t_ry:.2f}** (≤ 1.20 là đều đặn)."
            )
            if not drift_ok_3d:
                from core.design.section_upsizer import apply_section_upsize_plan, apply_urban_wind_preset, suggest_drift_upsize_plan

                _dr_plan_3d = suggest_drift_upsize_plan(info, res3d)
                with st.container(border=True):
                    st.error(f"❌ **CẢNH BÁO CHUYỂN VỊ 3D VƯỢT H/500:** {_dr_plan_3d.summary}")
                    _b3_cols = (
                        st.columns([1.3, 1.0])
                        if (not getattr(res3d, "drift_x_ok", True) and getattr(info, "wind_side_exposure", "") == "Độc lập (không che chắn)")
                        else st.columns([1.0])
                    )
                    with _b3_cols[0]:
                        if _dr_plan_3d.has_changes:
                            render_action_button_marker(False)
                            if st.button(
                                "🔴 Đồng ý tăng tiết diện đề xuất (3D) & Quay về Bước 1",
                                type="primary",
                                width="stretch",
                                key=f"p3_3d_btn_auto_upsize_drift_{ver}", help='Thực hiện thao tác: Đồng ý tăng tiết diện đề xuất (3D) & Quay về Bước 1.',
                            ):
                                from ui.components.step4_failure_advisor import sync_upsize_plan_and_return_to_step1

                                apply_section_upsize_plan(info, _dr_plan_3d)
                                sync_upsize_plan_and_return_to_step1(
                                    info,
                                    st.session_state,
                                    _dr_plan_3d,
                                    source_label="Bước 3 (3D) — Kiểm tra chuyển vị ngang (H/500)",
                                )
                                try:
                                    st.rerun(scope="app")
                                except TypeError:
                                    st.rerun()
                    if len(_b3_cols) > 1:
                        with _b3_cols[1]:
                            render_action_button_marker(False)
                            if st.button(
                                "🏘️ Đổi Gió hông (Liền kề 2 bên) & Quay về Bước 2",
                                width="stretch",
                                key=f"p3_3d_btn_terraced_wind_{ver}", help='Thực hiện thao tác: Đổi Gió hông (Liền kề 2 bên) & Quay về Bước 2.',
                            ):
                                from core.workflow_state import ORDERED_NODES, get_workflow_state
                                from ui.components.sidebar import STEPS, request_scroll_to_top
                                from ui.components.step4_failure_advisor import invalidate_all_design_runs_for_recalc

                                _w_msg3 = apply_urban_wind_preset(info, "terraced_2")
                                invalidate_all_design_runs_for_recalc(st.session_state, clear_p1_widgets=False)
                                _wf3d = get_workflow_state()
                                _wf3d["active_step"] = "step2"
                                _wf3d["active_p2_subtab"] = "wind"
                                for _nid in ("step2_wind", "step2") + tuple(ORDERED_NODES[ORDERED_NODES.index("step3"):]):
                                    _wf3d["committed_hashes"].pop(_nid, None)
                                    _wf3d["dirty_flags"][_nid] = False
                                st.session_state["nav_step"] = STEPS[1]
                                st.session_state["_workflow_flash_msg"] = f"🔄 {_w_msg3}"
                                request_scroll_to_top()
                                try:
                                    st.rerun(scope="app")
                                except TypeError:
                                    st.rerun()
            dc1, dc2 = st.columns(2)
            for col_w, dir_lbl, d_list, f_top, ok_dir in (
                (dc1, "Phương X — 3D (Gió hông)", dx_list, res3d.max_drift_x_mm, getattr(res3d, "drift_x_ok", True)),
                (dc2, "Phương Y — 3D (Gió mặt tiền)", dy_list, res3d.max_drift_y_mm, getattr(res3d, "drift_y_ok", True)),
            ):
                with col_w:
                    top_inv = int(round((info.total_height_m * 1000.0) / f_top)) if f_top > 1e-4 else 99999
                    st.markdown(
                        f"**{dir_lbl}** — Đỉnh: **`{f_top:.2f} mm`** (`H/{top_inv}` ≤ `H/500 = {res3d.drift_limit_mm:.1f} mm`) → "
                        f"**{'✅ ĐẠT' if ok_dir else '❌ KHÔNG ĐẠT'}**"
                    )
                    if d_list:
                        st.dataframe(
                            pd.DataFrame(
                                [
                                    {
                                        "🤖 Tầng": d.story_name,
                                        "🤖 Cao độ (m)": d.elevation_m,
                                        "🤖 u đỉnh 3D (mm)": d.ux_top_mm,
                                        "🤖 Δuᵢ tầng (mm)": d.delta_ux_mm,
                                        "🤖 hᵢ/Δuᵢ": f"h/{int(d.drift_ratio_inv)}" if d.drift_ratio_inv < 90000 else "≈ 0",
                                        "🤖 [hᵢ/300] (mm)": d.limit_mm,
                                        "🤖 KL": "✅ Đạt" if d.ok else "❌ Vượt",
                                    }
                                    for d in d_list
                                ]
                            ),
                            width="stretch",
                            hide_index=True,
                        )

            if dx_list and dy_list:
                x_max = max(
                    res3d.drift_limit_mm * 1.25,
                    max((d.ux_top_mm for d in dx_list), default=0.0) * 1.15,
                    max((d.ux_top_mm for d in dy_list), default=0.0) * 1.15,
                )
                fig3d = go.Figure()
                fig3d.add_vrect(x0=0.0, x1=res3d.drift_limit_mm, fillcolor="rgba(34, 197, 94, 0.08)", line_width=0)
                fig3d.add_vrect(x0=res3d.drift_limit_mm, x1=x_max, fillcolor="rgba(239, 68, 68, 0.08)", line_width=0)
                fig3d.add_trace(
                    go.Scatter(
                        x=[0.0] + [d.ux_top_mm for d in dx_list],
                        y=[0.0] + [d.elevation_m for d in dx_list],
                        mode="lines+markers+text",
                        name="3D Phương X (Gió hông)",
                        line=dict(color="#0EA5E9", width=2.8),
                        marker=dict(size=8),
                        text=[""] + [f"{d.ux_top_mm:.1f}" for d in dx_list],
                        textposition="top right",
                    )
                )
                fig3d.add_trace(
                    go.Scatter(
                        x=[0.0] + [d.ux_top_mm for d in dy_list],
                        y=[0.0] + [d.elevation_m for d in dy_list],
                        mode="lines+markers+text",
                        name="3D Phương Y (Gió mặt tiền)",
                        line=dict(color="#F97316", width=2.8),
                        marker=dict(size=8),
                        text=[""] + [f"{d.ux_top_mm:.1f}" for d in dy_list],
                        textposition="middle left",
                    )
                )
                fig3d.add_vline(
                    x=res3d.drift_limit_mm,
                    line_dash="dash",
                    line_color="#EF4444",
                    line_width=2.0,
                    annotation_text=f"H/500 = {res3d.drift_limit_mm:.1f} mm",
                    annotation_position="top left",
                )
                from ui.ui_theme_css import is_light_theme

                _dr3_dark = bool(st.session_state.get("plan_dark_bg", not is_light_theme()))
                _dr3_bg = "#0f172a" if _dr3_dark else "#ffffff"
                _dr3_fg = "#e2e8f0" if _dr3_dark else "#0f172a"
                _dr3_grid = "rgba(148,163,184,0.18)" if _dr3_dark else "rgba(15,23,42,0.12)"
                fig3d.update_layout(
                    title=dict(text="Đường cong Chuyển vị ngang 3D theo chiều cao (SLS-WIND 3D)", font=dict(color=_dr3_fg, size=13)),
                    paper_bgcolor=_dr3_bg,
                    plot_bgcolor=_dr3_bg,
                    font=dict(color=_dr3_fg),
                    xaxis=dict(
                        title="Chuyển vị ngang 3D (mm)",
                        range=[0.0, x_max],
                        gridcolor=_dr3_grid,
                        tickfont=dict(color=_dr3_fg),
                        title_font=dict(color=_dr3_fg),
                    ),
                    yaxis=dict(
                        title="Cao độ tầng z (m)",
                        gridcolor=_dr3_grid,
                        tickfont=dict(color=_dr3_fg),
                        title_font=dict(color=_dr3_fg),
                    ),
                    height=320,
                    margin=dict(l=50, r=25, t=45, b=40),
                    legend=dict(orientation="h", yanchor="bottom", y=1.01, x=0, font=dict(color=_dr3_fg)),
                )
                st.plotly_chart(fig3d, width="stretch", key=f"p3_3d_drift_fig_{ver}_{int(_dr3_dark)}", config=_PLOTLY_CFG)

    # ==========================================================================
    # KHỐI 2: 5 SUB-TAB KẾT QUẢ 3D (BIỂU ĐỒ M-Q-N-T 3D + CÁC BẢNG BAO)
    # ==========================================================================
    sub_tabs = [
        "📈 Biểu đồ Nội lực 3D (M-Q-N-T)",
        "📊 Bao Dầm 3D (+ Xoắn T)",
        "📊 Bao Cột 3D (N, Mx, My)",
        "⬇️ Phản lực Móng 3D",
        f"🧱 {(info.get_sub_column_role_labels()['plinth_label'] if hasattr(info, 'get_sub_column_role_labels') else 'Đà kiềng')} & {(info.get_sub_column_role_labels()['col_label'] if hasattr(info, 'get_sub_column_role_labels') else 'Cổ móng')} 3D",
        "📑 Thuyết minh Tính toán 3D (Thẩm tra)",
    ]
    render_seismic_and_modal_panel(info, res3d, ver, mode="3D")
    from ui.components.p3_advanced_panel import render_advanced_mechanics_results_panel
    render_advanced_mechanics_results_panel(info, res3d, ver, mode="3D")
    active_sub = render_lazy_tab_bar(sub_tabs, key=f"nhapho_p3_3d_sub_{ver}")
    t_map = res3d.beam_torsion_kNm or {}
    all_st_names = [s.name for s in info.stories]

    if active_sub == sub_tabs[0]:
        if not sf_model or not sf_model.get("combo_solutions"):
            st.info("Hãy nhấn nút **🚀 Chạy phân tích Khung không gian 3D** ở trên để dựng biểu đồ nội lực 3D (M, Q, N, T).")
        else:
            sols_3d = sf_model["combo_solutions"]
            uls_codes = sf_model.get("uls_combo_codes") or list(sols_3d.keys())
            combo_opts = [f"BAO ({len(uls_codes)} Tổ hợp ULS)"] + list(sols_3d.keys())
            scope_opts: List[str] = ["Toàn nhà 3D", "Chỉ Dầm phụ • Console • Môi (DP/DCX/DM)"]
            scope_opts.extend([f"Khung X — Trục {yl}" for yl in info.grid.y_labels])
            scope_opts.extend([f"Khung Y — Trục {xl}" for xl in info.grid.x_labels])
            scope_opts.extend([f"Tầng: {s.name}" for s in info.stories])

            sf_diag_box = st.container()
            d1, d2, d3 = st.columns([1.25, 1.35, 1.15])
            with d1:
                c_key = f"p3_3d_diag_combo_{ver}"
                if st.session_state.get(c_key) not in combo_opts:
                    st.session_state[c_key] = combo_opts[0]
                sel_combo = st.selectbox("✍️ Chế độ tổ hợp 3D:", combo_opts, key=c_key, help="Chọn hiển thị Biểu đồ Bao toàn bộ tổ hợp ULS 3D hoặc soi riêng 1 tổ hợp 3D cụ thể (ULS-1..7Y, SLS-1, SLS-WX/WY).")
            with d2:
                sel_dtype = st.radio(
                    "✍️ Loại biểu đồ 3D:",
                    ["M", "V", "N", "T", "D"],
                    horizontal=True,
                    format_func=lambda x: {"M": "Mô-men (M)", "V": "Lực cắt (Q)", "N": "Lực dọc (N)", "T": "Xoắn (T)", "D": "Biến dạng (D)"}[x],
                    key=f"p3_3d_diag_type_{ver}", help="Chọn thành phần hiển thị trên khung không gian 3D: Mô-men uốn (M), Lực cắt (Q), Lực dọc (N), Xoắn (T) hoặc Biến dạng phóng đại (D)."
                )
            with d3:
                sc_key = f"p3_3d_diag_scope_{ver}"
                if st.session_state.get(sc_key) not in scope_opts:
                    st.session_state[sc_key] = scope_opts[0]
                sel_scope = st.selectbox("✍️ Lọc phạm vi hiển thị:", scope_opts, key=sc_key, help="Lọc hiển thị biểu đồ 3D cho toàn nhà, riêng 1 trục khung X/Y hoặc riêng 1 tầng để tránh chồng chéo đường nét.")

            _combo_arg = "BAO" if sel_combo.startswith("BAO") else sel_combo
            fig_diag_3d, top_rows = cached_plotly_figure(
                "sf3d_diag",
                {**_sf_fp, "combo": _combo_arg, "dtype": sel_dtype, "scope": sel_scope},
                lambda: plot_space_frame_diagram_3d(
                    info=info,
                    sf_model=sf_model,
                    combo_code=_combo_arg,
                    diagram_type=sel_dtype,
                    scope_filter=sel_scope,
                    dark_bg=dark_bg_3d,
                    height=540,
                ),
            )
            with sf_diag_box:
                st.plotly_chart(fig_diag_3d, width="stretch", key=f"p3_3d_diag_chart_{ver}", config=_PLOTLY_CFG)

            if top_rows:
                _tbl_3d_lbl = "Chuyển vị nút 3D |u| (mm)" if sel_dtype == "D" else f"Nội lực {sel_dtype}"
                with st.expander(f"📋 Bảng trị số {_tbl_3d_lbl} theo tổ hợp đang chọn ({len(top_rows)} mục — sắp xếp giảm dần)", expanded=False):
                    st.dataframe(pd.DataFrame(top_rows), width="stretch", hide_index=True)

    elif active_sub == sub_tabs[1]:
        f1, f2 = st.columns(2)
        with f1:
            flt_bt = st.multiselect(
                "✍️ Lọc loại dầm (3D):",
                ["Dầm chính", "Dầm dọc", "Dầm phụ"],
                default=["Dầm chính", "Dầm dọc", "Dầm phụ"],
                key=f"p3_3d_bm_tp_{ver}", help="Lọc bảng hiển thị theo loại dầm (Dầm chính, Dầm dọc, Dầm phụ)."
            )
        with f2:
            flt_st = st.multiselect(
                "✍️ Lọc tầng (3D):",
                all_st_names,
                default=all_st_names,
                key=f"p3_3d_bm_st_{ver}", help="Lọc dữ liệu hiển thị theo các tầng đã chọn."
            )
        from core.geometry.topology_validator import validate_story_topology as _val_3d_st_topo

        _role_lbl_3d = {"normal": "Thường", "bridging": "Vượt nhịp", "cantilever": "Công-xôn", "floating": "Lơ lửng ⚠️"}
        _bm_role_map_3d = {}
        for _si_3, _st_3 in enumerate(info.stories):
            _sr_3 = _val_3d_st_topo(info, _si_3)
            for _bid_3, _bi_3 in _sr_3.beam_roles.items():
                _bm_role_map_3d[(_st_3.name, _bi_3.label)] = _role_lbl_3d.get(_bi_3.role, "Thường")
                _bm_role_map_3d[(_st_3.name, _bid_3)] = _role_lbl_3d.get(_bi_3.role, "Thường")

        rows_b = [
            {
                "🤖 Ký hiệu": b.member_id,
                "🤖 Loại": b.beam_type,
                "🤖 Sơ đồ": _bm_role_map_3d.get((b.story_name, getattr(b, "base_label", "")), _bm_role_map_3d.get((b.story_name, b.member_id.split("-T")[0]), "Thường")),
                "🤖 Vị trí / Trục": b.axis_label,
                "🤖 Tầng": b.story_name,
                "🤖 Nhịp (m)": b.span_m,
                "🤖 Tiết diện": f"{b.b_mm}×{b.h_mm}",
                "🤖 M⁻ trái (kNm)": b.M_left_neg_kNm,
                "🤖 M⁺ nhịp (kNm)": b.M_mid_pos_kNm,
                "🤖 M⁻ phải (kNm)": b.M_right_neg_kNm,
                "🤖 M⁺ gối T/P": f"{getattr(b, 'M_left_pos_kNm', 0.0):.1f} / {getattr(b, 'M_right_pos_kNm', 0.0):.1f}",
                "🤖 V_max (kN)": b.V_max_kN,
                "🤖 T_xoắn (kNm)": round(float(t_map.get(b.member_id, 0.0)), 2),
                "🤖 Tổ hợp chi phối": b.governing_combo,
            }
            for b in res3d.all_beam_envelopes
            if b.beam_type in flt_bt and b.story_name in flt_st
        ]
        st.dataframe(pd.DataFrame(rows_b), width="stretch", hide_index=True)

    elif active_sub == sub_tabs[2]:
        flt_cst = st.multiselect(
            "✍️ Lọc cột 3D theo tầng:",
            all_st_names,
            default=all_st_names,
            key=f"p3_3d_col_st_{ver}", help="Lọc danh sách cột hiển thị theo từng tầng công trình."
        )
        rows_c = [
            {
                "🤖 Ký hiệu cột": c.member_id,
                "🤖 Trục": c.axis_label,
                "🤖 Tầng": c.story_name,
                "🤖 Cao H (m)": c.height_m,
                "🤖 Tiết diện": f"{c.b_mm}×{c.h_mm}",
                "🤖 N_max (kN)": c.N_max_kN,
                "🤖 N_min (kN)": c.N_min_kN,
                "🤖 Mx_max (kNm)": c.Mx_max_kNm,
                "🤖 My_max (kNm)": c.My_max_kNm,
                "🤖 Vx_max (kN)": c.Vx_max_kN,
                "🤖 Vy_max (kN)": c.Vy_max_kN,
                "🤖 Tổ hợp chi phối": c.governing_combo,
            }
            for c in res3d.all_column_envelopes
            if c.story_name in flt_cst
        ]
        st.dataframe(pd.DataFrame(rows_c), width="stretch", hide_index=True)

    elif active_sub == sub_tabs[3]:
        rows_r = [
            {
                "🤖 Trục móng": r.axis_label,
                "🤖 N_tc SLS (kN)": r.N_std_kN,
                "🤖 N_max ULS (kN)": r.N_max_kN,
                "🤖 N_min ULS (kN)": r.N_min_kN,
                "🤖 Mx_max (kNm)": r.Mx_max_kNm,
                "🤖 My_max (kNm)": r.My_max_kNm,
                "🤖 Hx_max (kN)": r.Hx_max_kN,
                "🤖 Hy_max (kN)": r.Hy_max_kN,
                "🤖 Tổ hợp chi phối": r.governing_combo,
            }
            for r in res3d.all_support_envelopes
        ]
        st.dataframe(pd.DataFrame(rows_r), width="stretch", hide_index=True)

    elif active_sub == sub_tabs[4]:
        tie_envs = getattr(res3d, "all_tie_beam_envelopes", []) or []
        neck_envs = getattr(res3d, "all_neck_column_envelopes", []) or []
        if tie_envs:
            st.subheader("🧱 Bao Nội lực Hệ Đà kiềng 3D (DK-...)")
            st.dataframe(
                pd.DataFrame(
                    [
                        {
                            "🤖 Ký hiệu": b.member_id,
                            "🤖 Trục": b.axis_label,
                            "🤖 Nhịp (m)": b.span_m,
                            "🤖 Tiết diện": f"{b.b_mm}×{b.h_mm}",
                            "🤖 M⁻ trái (kNm)": b.M_left_neg_kNm,
                            "🤖 M⁺ nhịp (kNm)": b.M_mid_pos_kNm,
                            "🤖 M⁻ phải (kNm)": b.M_right_neg_kNm,
                            "🤖 V_max (kN)": b.V_max_kN,
                            "🤖 T_xoắn (kNm)": round(float(t_map.get(b.member_id, 0.0)), 2),
                            "🤖 Tổ hợp": b.governing_combo,
                        }
                        for b in tie_envs
                    ]
                ),
                width="stretch",
                hide_index=True,
            )
        else:
            st.info("Công trình hiện không có đà kiềng kích hoạt trong mô hình 3D.")

        _sub_role_3d_tab = info.get_sub_column_role_labels() if hasattr(info, "get_sub_column_role_labels") else {"col_label": "Cổ móng", "code_prefix": "CM"}
        if neck_envs:
            st.subheader(f"🧱 Bao Nội lực Đốt {_sub_role_3d_tab['col_label']} 3D ({_sub_role_3d_tab['code_prefix']}-...)")
            st.dataframe(
                pd.DataFrame(
                    [
                        {
                            "🤖 Ký hiệu": c.member_id,
                            "🤖 Trục": c.axis_label,
                            "🤖 Cao H_cổ (m)": c.height_m,
                            "🤖 Tiết diện": f"{c.b_mm}×{c.h_mm}",
                            "🤖 N_max (kN)": c.N_max_kN,
                            "🤖 Mx_max (kNm)": c.Mx_max_kNm,
                            "🤖 My_max (kNm)": c.My_max_kNm,
                            "🤖 Vx_max (kN)": c.Vx_max_kN,
                            "🤖 Vy_max (kN)": c.Vy_max_kN,
                            "🤖 Tổ hợp": c.governing_combo,
                        }
                        for c in neck_envs
                    ]
                ),
                width="stretch",
                hide_index=True,
            )

    else:
        st.subheader("📑 Thuyết minh Chi tiết Tính toán Nội lực Khung không gian 3D (Chuẩn Thẩm tra)")
        st.caption(
            "Minh bạch toàn bộ ma trận độ cứng 12×12 (A, Iy, Iz, J xoắn St. Venant), chuyển vị 6 DOF từng nút (ux, uy, uz, rx, ry, rz), "
            "phép thay số tính tay từ chuyển vị ra đúng nội lực (N, Mx, My, Vx, Vy, T) và kiểm chứng cân bằng nút / Sàn cứng Diaphragm."
        )
        if not sf_model or not sf_model.get("combo_solutions"):
            st.info("Hãy nhấn nút **🚀 Chạy phân tích Khung không gian 3D** ở trên để dựng thuyết minh tính toán chi tiết 3D.")
        else:
            sols_m3d = sf_model["combo_solutions"]
            combo_list_3d = list(sols_m3d.keys())
            mems_3d = list(sf_model.get("solve_members") or sf_model.get("members") or [])
            beam_ids_3d = [m.id for m in mems_3d if m.member_type == "beam"]
            col_ids_3d = [m.id for m in mems_3d if m.member_type in ("column", "wall")]

            def_c_main = pick_default_3d_combo(sf_model, "ULS-1")
            def_c_wind = pick_default_3d_wind_combo(sf_model, def_c_main)
            def_b_id = pick_governing_3d_beam_id(sf_model, def_c_main)
            def_c_id = pick_governing_3d_col_id(sf_model, def_c_wind)

            mc1, mc2, mc3, mc4 = st.columns([1.0, 1.15, 1.15, 1.1], gap="small")
            with mc1:
                sel_c_main_3d = st.selectbox(
                    "✍️ Tổ hợp kiểm tra chính (Dầm & Nút 3D):",
                    combo_list_3d,
                    index=combo_list_3d.index(def_c_main) if def_c_main in combo_list_3d else 0,
                    key=f"p3_3d_memo_combo_{ver}",
                    help="Chọn tổ hợp tải trọng 3D (ưu tiên ULS-1) để kiểm chứng thay số dầm, danh mục nút/phần tử và cân bằng nút 6 DOF.",
                )
            with mc2:
                sel_bm_3d = (
                    st.selectbox(
                        "✍️ Chọn Dầm 3D thay số tính tay:",
                        beam_ids_3d,
                        index=beam_ids_3d.index(def_b_id) if def_b_id in beam_ids_3d else 0,
                        key=f"p3_3d_memo_bm_{ver}",
                        help="Chọn bất kỳ dầm chính/dầm dọc/đà kiềng nào trong mô hình 3D để kiểm tra phép nhân ma trận 12×12 ra M, V, T.",
                    )
                    if beam_ids_3d
                    else None
                )
            with mc3:
                sel_col_3d = (
                    st.selectbox(
                        "✍️ Chọn Cột 3D thay số tính tay:",
                        col_ids_3d,
                        index=col_ids_3d.index(def_c_id) if def_c_id in col_ids_3d else 0,
                        key=f"p3_3d_memo_col_{ver}",
                        help="Chọn bất kỳ đoạn cột hoặc cổ móng/cột hầm nào để kiểm tra nén lệch tâm xiên 2 phương (N, Mx, My, Vx, Vy, T).",
                    )
                    if col_ids_3d
                    else None
                )
            with mc4:
                sel_c_col_3d = st.selectbox(
                    "✍️ Tổ hợp kiểm tra Cột 3D (nên chọn có gió):",
                    combo_list_3d,
                    index=combo_list_3d.index(def_c_wind) if def_c_wind in combo_list_3d else 0,
                    key=f"p3_3d_memo_col_c_{ver}",
                    help="Nên chọn tổ hợp có gió (ULS-4X / ULS-2X / ULS-4Y) để thấy rõ mô-men uốn 2 phương và lực cắt thân cột 3D.",
                )

            docx_3d_bytes = export_space_frame_audit_word_bytes(
                info=info,
                res3d=res3d,
                combo_code=sel_c_main_3d,
                beam_id=sel_bm_3d,
                col_id=sel_col_3d,
                col_combo_code=sel_c_col_3d,
            )
            st.download_button(
                label=f"⬇️ Tải riêng Hồ sơ Thuyết minh & Kiểm chứng Nội lực Khung không gian 3D (.docx — {sel_c_main_3d})",
                data=docx_3d_bytes,
                file_name=f"ThuyetMinh_Khung3D_ThamTra_{sel_c_main_3d}.docx",
                mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                width="stretch",
                type="primary",
                key=f"p3_3d_dl_audit_docx_{ver}", help='Tải xuống tệp hồ sơ kỹ thuật / bảng tính từ bước hiện tại.',
            )

            with st.expander("📐 Bảng 1 — Tóm tắt Đặc trưng Độ cứng 3D (A, Iy, Iz, J xoắn, EA, EIy, EIz, GJ)", expanded=True):
                st.dataframe(pd.DataFrame(build_3d_stiffness_summary_rows(sf_model)), width="stretch", hide_index=True)

            with st.expander(f"📋 Bảng 2 — Minh bạch toàn bộ Nút 3D, Chuyển vị 6 DOF & Phản lực gối ({sel_c_main_3d})", expanded=False):
                st.dataframe(pd.DataFrame(build_3d_nodes_audit_rows(sf_model, sel_c_main_3d)), width="stretch", hide_index=True)

            with st.expander(f"📋 Bảng 3 — Minh bạch toàn bộ Phần tử 3D, Độ cứng & Nội lực N-V-M-T ({sel_c_main_3d})", expanded=False):
                st.dataframe(pd.DataFrame(build_3d_members_audit_rows(sf_model, sel_c_main_3d)), width="stretch", hide_index=True)

            j3_hc = build_3d_joint_equilibrium_check(sf_model, sel_c_main_3d)
            if j3_hc.get("rows"):
                with st.expander(f"⚖️ Bảng 4 — Kiểm chứng cân bằng 6 DOF tại Nút khung 3D `{j3_hc['node_label']}` ({sel_c_main_3d})", expanded=False):
                    st.dataframe(pd.DataFrame(j3_hc["rows"]), width="stretch", hide_index=True)

            st.divider()
            st.markdown(
                build_space_frame_calc_memo(
                    info=info,
                    res3d=res3d,
                    combo_code=sel_c_main_3d,
                    beam_id=sel_bm_3d,
                    col_id=sel_col_3d,
                    col_combo_code=sel_c_col_3d,
                )
            )
