"""Tab 2 Bước 3: Phân tích Khung không gian 3D (6 DOF/nút + Sàn cứng Rigid Diaphragm)."""

from __future__ import annotations

from typing import Callable, Optional

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from core.analysis.building_analysis import FullBuildingAnalysis
from models.project_model import ProjectInfo
from ui.ui_helpers import (
    render_action_button_marker,
    render_lazy_tab_bar,
    render_zone_header,
)

_PLOTLY_CFG = {
    "scrollZoom": True,
    "doubleClick": "reset",
    "displayModeBar": "hover",
    "displaylogo": False,
}


def render_space_frame_3d_tab(
    info: ProjectInfo,
    ver: int,
    include_wind: bool,
    use_wall_layout: bool,
    res3d: Optional[FullBuildingAnalysis],
    is_3d_synced: bool,
    on_solve_3d: Callable[[bool], None],
) -> None:
    """Hiển thị toàn bộ giao diện cấu hình, chạy giải & bảng bao nội lực Khung không gian 3D."""
    render_zone_header(
        "🧊 Mô hình Phần tử Hữu hạn Khung không gian 3D (6 bậc tự do/nút • TCVN 5574 & 2737)",
        "auto",
        "Liên kết đồng thời toàn bộ hệ cột, cổ móng, đà kiềng, dầm chính X & dầm dọc Y trong 1 ma trận độ cứng không gian 12×12 (có xoắn St. Venant GJ/L).",
    )

    c_opt, c_info = st.columns([1.25, 1.75])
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
    with c_info:
        st.caption(
            "🤖 Khi bật **Sàn cứng (Rigid Diaphragm)**, tải trọng gió phân phối theo độ cứng thực từng trục khung và tự kể đến "
            "**xoắn tổng thể mặt bằng** khi bố trí cầu thang/cột không đối xứng. Khi tắt, các thanh dầm–cột làm việc không gian 3D thuần túy không ràng buộc sàn cứng."
        )

    btn_3d_done = bool(is_3d_synced and res3d is not None)
    render_action_button_marker(btn_3d_done)
    if st.button(
        (
            "✅ Đã giải đồng bộ Khung không gian 3D (Đã khóa — tự mở khi mô hình hoặc Sàn cứng thay đổi)"
            if btn_3d_done
            else "🚀 Chạy phân tích Khung không gian 3D (6 DOF/nút + Tổ hợp ULS/SLS + Xoắn không gian)"
        ),
        type="primary",
        disabled=btn_3d_done,
        use_container_width=True,
        key=f"btn_p3_solve_3d_{ver}",
    ):
        on_solve_3d(bool(rigid_diaphragm))
        return

    if res3d is None:
        st.info(
            "Nhấn nút **🚀 Chạy phân tích Khung không gian 3D** ở trên để dựng mô hình 3D toàn nhà (6 DOF/nút), "
            "giải đồng thời uốn 2 phương (Mx, My), mô-men xoắn dầm (T) và kiểm tra chuyển vị/xoắn tầng."
        )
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
        k4.metric(
            "🤖 Tải Gió 3D",
            "Đã tắt Gió",
            "Chỉ tổ hợp tải đứng ULS/SLS",
        )
    k5.metric(
        "🤖 Xoắn không gian 3D",
        f"T_max = {max_t_bm:.2f} kNm",
        f"Xoắn tầng Δmax/Δavg: X={t_rx:.2f} · Y={t_ry:.2f}",
    )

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
                f"Tỷ số xoắn tầng max: **X = {t_rx:.2f}**, **Y = {t_ry:.2f}** (≤ 1.20 là đều đặn theo TCVN 9386/ASCE 7)."
            )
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
                            use_container_width=True,
                            hide_index=True,
                        )

            if dx_list and dy_list:
                x_max = max(
                    res3d.drift_limit_mm * 1.25,
                    max((d.ux_top_mm for d in dx_list), default=0.0) * 1.15,
                    max((d.ux_top_mm for d in dy_list), default=0.0) * 1.15,
                )
                fig3d = go.Figure()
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
                fig3d.update_layout(
                    title="Đường cong Chuyển vị ngang 3D theo chiều cao (SLS-WIND 3D)",
                    xaxis_title="Chuyển vị ngang 3D (mm)",
                    yaxis_title="Cao độ tầng z (m)",
                    xaxis=dict(range=[0.0, x_max]),
                    height=320,
                    margin=dict(l=50, r=25, t=45, b=40),
                    legend=dict(orientation="h", yanchor="bottom", y=1.01, x=0),
                )
                st.plotly_chart(fig3d, use_container_width=True, key=f"p3_3d_drift_fig_{ver}", config=_PLOTLY_CFG)

    sub_tabs = [
        "📊 Bao Dầm 3D (+ Xoắn T)",
        "📊 Bao Cột 3D (N, Mx, My)",
        "⬇️ Phản lực Móng 3D",
        "🧱 Đà kiềng & Cổ móng 3D",
    ]
    active_sub = render_lazy_tab_bar(sub_tabs, key=f"nhapho_p3_3d_sub_{ver}")
    t_map = res3d.beam_torsion_kNm or {}
    all_st_names = [s.name for s in info.stories]

    if active_sub == sub_tabs[0]:
        f1, f2 = st.columns(2)
        with f1:
            flt_bt = st.multiselect(
                "✍️ Lọc loại dầm (3D):",
                ["Dầm chính", "Dầm dọc", "Dầm phụ"],
                default=["Dầm chính", "Dầm dọc", "Dầm phụ"],
                key=f"p3_3d_bm_tp_{ver}",
            )
        with f2:
            flt_st = st.multiselect(
                "✍️ Lọc tầng (3D):",
                all_st_names,
                default=all_st_names,
                key=f"p3_3d_bm_st_{ver}",
            )
        rows_b = [
            {
                "🤖 Ký hiệu": b.member_id,
                "🤖 Loại": b.beam_type,
                "🤖 Vị trí / Trục": b.axis_label,
                "🤖 Tầng": b.story_name,
                "🤖 Nhịp (m)": b.span_m,
                "🤖 Tiết diện": f"{b.b_mm}×{b.h_mm}",
                "🤖 M⁻ trái (kNm)": b.M_left_neg_kNm,
                "🤖 M⁺ nhịp (kNm)": b.M_mid_pos_kNm,
                "🤖 M⁻ phải (kNm)": b.M_right_neg_kNm,
                "🤖 V_max (kN)": b.V_max_kN,
                "🤖 T_xoắn (kNm)": round(float(t_map.get(b.member_id, 0.0)), 2),
                "🤖 Tổ hợp chi phối": b.governing_combo,
            }
            for b in res3d.all_beam_envelopes
            if b.beam_type in flt_bt and b.story_name in flt_st
        ]
        st.dataframe(pd.DataFrame(rows_b), use_container_width=True, hide_index=True)

    elif active_sub == sub_tabs[1]:
        flt_cst = st.multiselect(
            "✍️ Lọc cột 3D theo tầng:",
            all_st_names,
            default=all_st_names,
            key=f"p3_3d_col_st_{ver}",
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
        st.dataframe(pd.DataFrame(rows_c), use_container_width=True, hide_index=True)

    elif active_sub == sub_tabs[2]:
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
        st.dataframe(pd.DataFrame(rows_r), use_container_width=True, hide_index=True)

    else:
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
                use_container_width=True,
                hide_index=True,
            )
        else:
            st.info("Công trình hiện không có đà kiềng kích hoạt trong mô hình 3D.")

        if neck_envs:
            st.subheader("🧱 Bao Nội lực Đốt Cổ móng 3D (CM-...)")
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
                use_container_width=True,
                hide_index=True,
            )
