"""Tab 5 của Quản Lý & Nghiệm Thu: Bảng Phân tích & So sánh Thi công Thực tế vs Báo giá Công trình + Biểu đồ tổng hợp."""

from __future__ import annotations

from typing import Any

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from core.site_analytics import build_site_comparison_analytics
from models.project_model import ProjectInfo
from ui.ui_helpers import render_zone_header


def _fmt_vnd(v: float) -> str:
    return f"{float(v or 0.0):,.0f} đ"


def _fmt_tr(v: float) -> str:
    return f"{float(v or 0.0) / 1e6:,.1f} tr"


def _apply_dark_chart_style(fig: go.Figure, title: str, y_title: str = "") -> go.Figure:
    from ui.ui_theme_css import is_light_theme

    is_light = is_light_theme()
    plot_bg = "rgba(241,245,249,0.78)" if is_light else "rgba(15,23,42,0.35)"
    font_col = "#0F172A" if is_light else "#E2E8F0"
    grid_col = "rgba(15,23,42,0.12)" if is_light else "rgba(148,163,184,0.20)"
    fig.update_layout(
        title=dict(text=title, font=dict(size=14, color=font_col)),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor=plot_bg,
        font=dict(color=font_col, size=12),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1.0),
        margin=dict(l=45, r=20, t=55, b=40),
        yaxis_title=y_title,
        hovermode="x unified",
    )
    fig.update_xaxes(showgrid=False, tickfont=dict(color=font_col), title_font=dict(color=font_col))
    fig.update_yaxes(gridcolor=grid_col, tickfont=dict(color=font_col), title_font=dict(color=font_col))
    return fig


def render_analytics_comparison_tab(info: ProjectInfo, boq_report: Any, ver: int) -> None:
    """Hiển thị toàn bộ bảng phân tích so sánh Báo giá vs Thực tế, chẩn đoán vấn đề và 4 biểu đồ Plotly."""
    ana = build_site_comparison_analytics(info, boq_report=boq_report)
    kpi = ana["kpi"]
    summ = ana["summary"]

    render_zone_header(
        "📊 Phân Tích & So Sánh: Thi Công Thực Tế vs Báo Giá Công Trình",
        "auto",
        "Tổng hợp lãi/lỗ gộp Phần Thô – Phần Hoàn Thiện, tách nguyên nhân vượt dự toán do Trượt giá hay Hao hụt khối lượng, dòng tiền và tiến độ.",
    )

    # 1. KPI Tổng quan
    m1, m2, m3, m4 = st.columns(4)
    m1.metric(
        "📋 Doanh thu mốc (BG/HĐ + PS)",
        _fmt_tr(kpi["benchmark_revenue_vnd"]),
        f"Báo giá gốc: {_fmt_tr(kpi['quote_grand_total_vnd'])}",
    )
    m2.metric(
        "🏗️ Tổng Thực chi (VT+NC+TP)",
        _fmt_tr(kpi["total_actual_spend_vnd"]),
        f"Thô {_fmt_tr(kpi['actual_rough_vnd'])} | HT {_fmt_tr(kpi['actual_finish_vnd'])}",
    )
    m3.metric(
        "💹 Lãi / Lỗ gộp dự kiến",
        _fmt_tr(kpi["gross_profit_vnd"]),
        f"Biên LN gộp: {kpi['gross_margin_pct']:.1f}%",
        delta_color="normal" if kpi["gross_profit_vnd"] >= 0 else "inverse",
    )
    m4.metric(
        "💳 Dòng tiền ròng (Thu − Chi)",
        _fmt_tr(kpi["net_cashflow_vnd"]),
        f"Công nợ NCC/TP: {_fmt_tr(kpi['unpaid_vendor_vnd'])}",
        delta_color="normal" if kpi["net_cashflow_vnd"] >= 0 else "inverse",
    )

    # 2. Chẩn đoán vấn đề nổi bật
    with st.container(border=True):
        st.markdown("##### 🎯 Chẩn đoán nhanh vấn đề giữa Báo giá & Thi công Thực tế")
        for msg in ana["diagnostic_alerts"]:
            if msg.startswith("🚨"):
                st.error(msg)
            elif msg.startswith(("⚠️", "💸", "⏱️")):
                st.warning(msg)
            elif msg.startswith("✅"):
                st.success(msg)
            else:
                st.info(msg)

    # 3. Bảng so sánh Phần Thô / Phần Hoàn Thiện / Tổng hợp
    st.markdown("##### 1️⃣ Bảng So sánh Tổng hợp theo Giai đoạn (Phần Thô vs Phần Hoàn Thiện)")
    st.dataframe(pd.DataFrame(ana["phase_comparison_rows"]), width="stretch", hide_index=True)

    # 4. Bảng so sánh Chi tiết Hạng mục & Phân rã Trượt giá vs Hao hụt Khối lượng
    st.markdown("##### 2️⃣ Bảng Phân tích Chênh lệch Hạng mục (Tách riêng Trượt giá vs Khối lượng / Hao hụt)")
    if ana["item_variance_rows"]:
        st.dataframe(pd.DataFrame(ana["item_variance_rows"]), width="stretch", hide_index=True)
    else:
        st.info("Chưa có dữ liệu báo giá hoặc chi phí thực tế để phân tích theo từng hạng mục.")

    # 5. Bốn Biểu đồ Tổng hợp (2 hàng × 2 cột)
    st.markdown("##### 3️⃣ Hệ thống Biểu đồ Trực quan hóa Chi phí, Dòng tiền & Biến động Giá")
    g_r1c1, g_r1c2 = st.columns(2, gap="medium")

    with g_r1c1:
        ph_df = pd.DataFrame(ana["phase_comparison_rows"])
        fig1 = go.Figure()
        fig1.add_trace(
            go.Bar(
                name="Báo giá + Phát sinh",
                x=ph_df["Giai đoạn"],
                y=ph_df["Doanh thu điều chỉnh (VNĐ)"] / 1e6,
                marker_color="#38BDF8",
                text=[f"{v/1e6:,.1f}" for v in ph_df["Doanh thu điều chỉnh (VNĐ)"]],
                textposition="auto",
            )
        )
        fig1.add_trace(
            go.Bar(
                name="Thực chi (VT + NC + TP)",
                x=ph_df["Giai đoạn"],
                y=ph_df["Tổng Thực chi (VNĐ)"] / 1e6,
                marker_color="#F59E0B",
                text=[f"{v/1e6:,.1f}" for v in ph_df["Tổng Thực chi (VNĐ)"]],
                textposition="auto",
            )
        )
        fig1.add_trace(
            go.Bar(
                name="Lãi / Lỗ gộp",
                x=ph_df["Giai đoạn"],
                y=ph_df["Lãi / Lỗ gộp (VNĐ)"] / 1e6,
                marker_color=["#22C55E" if v >= 0 else "#EF4444" for v in ph_df["Lãi / Lỗ gộp (VNĐ)"]],
                text=[f"{v/1e6:+,.1f}" for v in ph_df["Lãi / Lỗ gộp (VNĐ)"]],
                textposition="auto",
            )
        )
        fig1.update_layout(barmode="group")
        st.plotly_chart(
            _apply_dark_chart_style(fig1, "Báo giá vs Thực chi theo Giai đoạn (Triệu VNĐ)", "Triệu VNĐ"),
            width="stretch",
            key=f"p7_ana_fig1_{ver}",
        )

    with g_r1c2:
        if ana["item_variance_rows"]:
            it_df = pd.DataFrame(ana["item_variance_rows"])
            fig2 = go.Figure()
            fig2.add_trace(
                go.Bar(
                    name="Báo giá",
                    x=it_df["Hạng mục"],
                    y=it_df["Báo giá (VNĐ)"] / 1e6,
                    marker_color="#60A5FA",
                )
            )
            fig2.add_trace(
                go.Bar(
                    name="Thực chi",
                    x=it_df["Hạng mục"],
                    y=it_df["Thực chi (VNĐ)"] / 1e6,
                    marker_color="#FB7185",
                )
            )
            fig2.update_layout(barmode="group")
            st.plotly_chart(
                _apply_dark_chart_style(fig2, "So sánh Báo giá vs Thực chi theo Hạng mục (Triệu VNĐ)", "Triệu VNĐ"),
                width="stretch",
                key=f"p7_ana_fig2_{ver}",
            )
        else:
            st.info("Nhập Báo giá & Nhật ký chi phí để hiển thị biểu đồ so sánh theo hạng mục.")

    g_r2c1, g_r2c2 = st.columns(2, gap="medium")

    with g_r2c1:
        if ana["cashflow_timeline"]:
            cf_df = pd.DataFrame(ana["cashflow_timeline"])
            fig3 = go.Figure()
            fig3.add_trace(
                go.Scatter(
                    name="Thu CĐT lũy kế",
                    x=cf_df["Ngày"],
                    y=cf_df["Thu CĐT lũy kế (VNĐ)"] / 1e6,
                    mode="lines+markers",
                    line=dict(color="#22C55E", width=3),
                )
            )
            fig3.add_trace(
                go.Scatter(
                    name="Tổng Chi lũy kế",
                    x=cf_df["Ngày"],
                    y=cf_df["Tổng Chi lũy kế (VNĐ)"] / 1e6,
                    mode="lines+markers",
                    line=dict(color="#F97316", width=3),
                )
            )
            fig3.add_trace(
                go.Bar(
                    name="Dòng tiền ròng",
                    x=cf_df["Ngày"],
                    y=cf_df["Dòng tiền ròng (VNĐ)"] / 1e6,
                    marker_color=["rgba(34,197,94,0.35)" if v >= 0 else "rgba(239,68,68,0.40)" for v in cf_df["Dòng tiền ròng (VNĐ)"]],
                )
            )
            st.plotly_chart(
                _apply_dark_chart_style(fig3, "Đường cong Dòng tiền Lũy kế theo Thời gian (Triệu VNĐ)", "Triệu VNĐ"),
                width="stretch",
                key=f"p7_ana_fig3_{ver}",
            )
        else:
            st.info("Ghi Nhật ký (vật tư/nhân công) hoặc cập nhật Thanh toán để vẽ biểu đồ dòng tiền theo thời gian.")

    with g_r2c2:
        if ana["price_history_rows"]:
            ph_h_df = pd.DataFrame(ana["price_history_rows"])
            grp_choice = st.radio(
                "Xem biểu đồ biến động đơn giá theo mốc ngày:",
                ["Vật tư", "Nhân công"],
                horizontal=True,
                key=f"p7_ana_pgrp_{ver}",
                help="Chọn xem lịch sử tăng/giảm đơn giá vật tư hoặc mức lương nhân công theo từng mốc ngày hiệu lực.",
            )
            sub_df = ph_h_df[ph_h_df["Nhóm"] == grp_choice]
            # Ưu tiên các đối tượng có >= 2 mốc giá; nếu chưa có thì hiển thị tối đa 6 đối tượng đầu
            counts = sub_df["Tên đối tượng"].value_counts()
            multi_names = list(counts[counts >= 2].index)[:6]
            pick_names = multi_names if multi_names else list(counts.index)[:6]
            fig4 = go.Figure()
            for nm in pick_names:
                d_s = sub_df[sub_df["Tên đối tượng"] == nm].sort_values("Ngày hiệu lực")
                fig4.add_trace(
                    go.Scatter(
                        name=nm,
                        x=d_s["Ngày hiệu lực"],
                        y=d_s["Đơn giá (VNĐ)"],
                        mode="lines+markers",
                        line=dict(shape="hv", width=2.5),
                    )
                )
            st.plotly_chart(
                _apply_dark_chart_style(fig4, f"Biến động Đơn giá {grp_choice} theo Ngày hiệu lực (VNĐ)", "VNĐ"),
                width="stretch",
                key=f"p7_ana_fig4_{ver}",
            )
        else:
            st.info("Thêm mốc giá trong Danh mục Vật tư / Nhân công tại Tab 2 để theo dõi biến động giá theo thời gian.")

    # 6. Biểu đồ Tiến độ Thi công (Gantt & Đường cong S-Curve)
    gantt_rows = ana.get("gantt_rows") or []
    scurve_rows = ana.get("scurve_rows") or []
    st.markdown("##### ⏱️ Biểu đồ Tiến độ Thi công: Gantt & Đường cong S-Curve (Kế hoạch vs Thực tế)")
    if gantt_rows or scurve_rows:
        p_k1, p_k2, p_k3, p_k4 = st.columns(4)
        p_k1.metric(
            "📌 Mốc hoàn thành",
            f"{kpi.get('completed_milestones', 0)}/{kpi.get('total_milestones', 0)}",
            f"Trễ hạn: {kpi.get('delayed_milestones', 0)} mốc",
            delta_color="inverse" if kpi.get("delayed_milestones", 0) > 0 else "normal",
        )
        p_k2.metric(
            "🎯 Tiến độ Kế hoạch",
            f"{kpi.get('planned_progress_pct', 0.0):.1f}%",
            "Tính đến mốc đối chiếu gần nhất",
        )
        p_k3.metric(
            "🏗️ Tiến độ Thực tế",
            f"{kpi.get('actual_progress_pct', 0.0):.1f}%",
            f"Lệch tiến độ: {kpi.get('schedule_variance_pct', 0.0):+.1f}%",
            delta_color="normal" if kpi.get("schedule_variance_pct", 0.0) >= 0 else "inverse",
        )
        all_stages = ["Tất cả giai đoạn"] + sorted({str(r.get("Giai đoạn", "Chung")) for r in gantt_rows})
        with p_k4:
            stage_filter = st.selectbox(
                "Lọc giai đoạn trên Gantt",
                all_stages,
                key=f"p7_ana_gantt_stage_{ver}",
                help="Chọn giai đoạn thi công để thu hẹp biểu đồ Gantt Kế hoạch vs Thực tế.",
            )

        g_c1, g_c2 = st.columns([1.15, 1.0], gap="medium")
        with g_c1:
            filtered_gantt = (
                [r for r in gantt_rows if str(r.get("Giai đoạn", "Chung")) == stage_filter]
                if stage_filter != "Tất cả giai đoạn"
                else list(gantt_rows)
            )
            if filtered_gantt:
                fig_gantt = go.Figure()
                y_labels = [str(r["Nhãn"]) for r in filtered_gantt]
                n_rows = len(filtered_gantt)
                legend_shown = {"plan": False, "ontime": False, "delayed": False}

                for idx, row in enumerate(filtered_gantt):
                    y_pos = n_rows - 1 - idx
                    p0, p1 = row.get("Kế hoạch bắt đầu"), row.get("Kế hoạch kết thúc")
                    if p0 and p1:
                        fig_gantt.add_trace(
                            go.Scatter(
                                x=[p0, p1],
                                y=[y_pos + 0.16, y_pos + 0.16],
                                mode="lines+markers",
                                name="Kế hoạch",
                                legendgroup="plan",
                                showlegend=not legend_shown["plan"],
                                line=dict(color="#38BDF8", width=10),
                                marker=dict(size=7, color="#38BDF8"),
                                hovertemplate=(
                                    f"<b>{row['Hạng mục']}</b><br>"
                                    f"Kế hoạch: {p0} → {p1}<br>"
                                    f"Giai đoạn: {row['Giai đoạn']}<extra>Kế hoạch</extra>"
                                ),
                            )
                        )
                        legend_shown["plan"] = True

                    a0, a1 = row.get("Thực tế bắt đầu"), row.get("Thực tế kết thúc")
                    if a0 and a1:
                        is_delay = str(row.get("Mã trạng thái")) == "delayed"
                        grp_key = "delayed" if is_delay else "ontime"
                        col_act = "#EF4444" if is_delay else "#22C55E"
                        lbl_act = "Thực tế (Trễ hạn)" if is_delay else "Thực tế (Đúng/Sớm)"
                        fig_gantt.add_trace(
                            go.Scatter(
                                x=[a0, a1],
                                y=[y_pos - 0.16, y_pos - 0.16],
                                mode="lines+markers",
                                name=lbl_act,
                                legendgroup=grp_key,
                                showlegend=not legend_shown[grp_key],
                                line=dict(color=col_act, width=10),
                                marker=dict(size=7, color=col_act),
                                hovertemplate=(
                                    f"<b>{row['Hạng mục']}</b><br>"
                                    f"Thực tế: {a0} → {a1}<br>"
                                    f"Đánh giá: {row['Đánh giá']}<extra>{lbl_act}</extra>"
                                ),
                            )
                        )
                        legend_shown[grp_key] = True

                fig_gantt = _apply_dark_chart_style(
                    fig_gantt,
                    "Biểu đồ Gantt Tiến độ Nghiệm thu (Kế hoạch vs Thực tế)",
                    "",
                )
                fig_gantt.update_layout(
                    height=max(320, min(620, 120 + n_rows * 44)),
                    hovermode="closest",
                    margin=dict(l=16, r=20, t=55, b=40),
                )
                fig_gantt.update_yaxes(
                    tickmode="array",
                    tickvals=list(range(n_rows - 1, -1, -1)),
                    ticktext=y_labels,
                    automargin=True,
                )
                fig_gantt.update_xaxes(type="date", showgrid=True)
                st.plotly_chart(fig_gantt, width="stretch", key=f"p7_ana_gantt_{ver}")
            else:
                st.info("Không có mốc nghiệm thu nào thuộc giai đoạn đang chọn.")

        with g_c2:
            if scurve_rows:
                sc_df = pd.DataFrame(scurve_rows)
                fig_sc = go.Figure()
                if sc_df["Kế hoạch tiến độ (%)"].notna().any():
                    fig_sc.add_trace(
                        go.Scatter(
                            name="Kế hoạch tiến độ (%)",
                            x=sc_df["Ngày"],
                            y=sc_df["Kế hoạch tiến độ (%)"],
                            mode="lines+markers",
                            line=dict(color="#38BDF8", width=3, dash="dash"),
                            marker=dict(size=6),
                            connectgaps=True,
                        )
                    )
                if sc_df["Thực tế hoàn thành (%)"].notna().any():
                    fig_sc.add_trace(
                        go.Scatter(
                            name="Thực tế hoàn thành (%)",
                            x=sc_df["Ngày"],
                            y=sc_df["Thực tế hoàn thành (%)"],
                            mode="lines+markers",
                            line=dict(color="#22C55E", width=3),
                            marker=dict(size=7),
                            fill="tozeroy",
                            fillcolor="rgba(34,197,94,0.12)",
                            connectgaps=True,
                        )
                    )
                if sc_df["Thực chi lũy kế (% Ngân sách)"].notna().any():
                    fig_sc.add_trace(
                        go.Scatter(
                            name="Thực chi lũy kế (% Ngân sách)",
                            x=sc_df["Ngày"],
                            y=sc_df["Thực chi lũy kế (% Ngân sách)"],
                            mode="lines+markers",
                            line=dict(color="#F97316", width=2.5),
                            marker=dict(size=6),
                            connectgaps=True,
                        )
                    )
                fig_sc = _apply_dark_chart_style(
                    fig_sc,
                    "Đường cong S-Curve: Tiến độ & Giải ngân Thực chi (%)",
                    "Tỷ lệ lũy kế (%)",
                )
                fig_sc.update_layout(height=max(320, min(620, 120 + len(gantt_rows) * 44)))
                fig_sc.update_yaxes(rangemode="tozero")
                st.plotly_chart(fig_sc, width="stretch", key=f"p7_ana_scurve_{ver}")
            else:
                st.info("Cập nhật Ngày kế hoạch & Ngày nghiệm thu để dựng đường cong S-Curve.")
    else:
        st.info("Nhập Ngày kế hoạch & Ngày nghiệm thu tại Tab «3. Hồ sơ Nghiệm thu» để tự động dựng Biểu đồ Gantt và Đường cong S-Curve.")

    # 7. Bảng chi tiết Tiến độ Nghiệm thu & Đối chiếu Vật tư BOQ
    with st.expander("📋 Bảng chi tiết Tiến độ Mốc Nghiệm thu & Đối chiếu Vật tư BOQ", expanded=False):
        s_c1, s_c2 = st.columns([1.2, 1.0], gap="medium")
        with s_c1:
            st.markdown("##### ⏱️ Tiến độ Nghiệm thu (Kế hoạch vs Thực tế)")
            if ana["schedule_rows"]:
                st.dataframe(pd.DataFrame(ana["schedule_rows"]), width="stretch", hide_index=True)
            else:
                st.caption("Nhập Ngày kế hoạch & Ngày nghiệm thu tại Tab «3. Hồ sơ Nghiệm thu» để tự động đánh giá sớm/trễ tiến độ.")
        with s_c2:
            st.markdown("##### 📦 Đối chiếu Vật tư Chính vs BOQ Bước 5")
            if summ["boq_compare_rows"]:
                st.dataframe(pd.DataFrame(summ["boq_compare_rows"]), width="stretch", hide_index=True)
            else:
                st.caption("Chưa có số liệu BOQ hoặc phiếu nhập Bê tông / Thép / Cọc để đối chiếu.")
