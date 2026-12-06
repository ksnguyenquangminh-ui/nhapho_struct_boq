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

    # 6. Đối chiếu Tiến độ Nghiệm thu & Vật tư BOQ
    with st.expander("⏱️ Đối chiếu Tiến độ các Mốc Nghiệm thu (Kế hoạch vs Thực tế) & Đối chiếu BOQ", expanded=bool(ana["schedule_rows"])):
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
