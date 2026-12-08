"""Tab 3 Bước 3: Đối chiếu trực quan Khung phẳng (2D) vs Khung không gian (3D), phân tích sai khác & khuyến nghị."""

from __future__ import annotations

from typing import Callable, Optional

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from core.analysis.building_analysis import FullBuildingAnalysis
from core.analysis.compare_2d_3d import compare_2d_vs_3d_analysis
from models.project_model import ProjectInfo
from ui.ui_helpers import render_lazy_tab_bar, render_zone_header

_PLOTLY_CFG = {
    "scrollZoom": True,
    "doubleClick": "reset",
    "displayModeBar": "hover",
    "displaylogo": False,
}


def _build_kpi_pct_bar(comp) -> Optional[go.Figure]:
    chart_labels = [
        "Δx đỉnh",
        "Δy đỉnh",
        "M_dầm max",
        "V_dầm max",
        "N_cột max",
        "M_cột max",
        "N_móng max",
        "M_móng max",
    ]
    kpi_subset = comp.kpi_rows[1:9] if len(comp.kpi_rows) >= 9 else comp.kpi_rows
    if len(kpi_subset) != len(chart_labels):
        return None
    pct_vals = [float(r["Sai khác (%)"]) for r in kpi_subset]
    v2d_vals = [float(r["Khung phẳng 2D"]) for r in kpi_subset]
    v3d_vals = [float(r["Khung không gian 3D"]) for r in kpi_subset]
    bar_colors = ["#0EA5E9" if v <= 0 else "#F97316" for v in pct_vals]

    fig = go.Figure(
        go.Bar(
            x=chart_labels,
            y=pct_vals,
            marker_color=bar_colors,
            text=[f"{v:+.1f}%" for v in pct_vals],
            textposition="outside",
            customdata=list(zip(v2d_vals, v3d_vals)),
            hovertemplate="<b>%{x}</b><br>2D: %{customdata[0]:.2f}<br>3D: %{customdata[1]:.2f}<br>Sai khác: %{y:+.2f}%<extra></extra>",
        )
    )
    fig.add_hline(y=0.0, line_color="#64748B", line_width=1.2)
    y_pad = max(12.0, max((abs(v) for v in pct_vals), default=10.0) * 1.25)
    fig.update_layout(
        title="Sai khác định lượng (%) của Khung không gian 3D so với Khung phẳng 2D — (3D − 2D) / 2D",
        yaxis_title="Sai khác (%)",
        yaxis=dict(range=[-y_pad, y_pad]),
        height=330,
        margin=dict(l=45, r=20, t=48, b=35),
    )
    return fig


def _build_drift_compare_chart(res2d: FullBuildingAnalysis, res3d: FullBuildingAnalysis) -> Optional[go.Figure]:
    dx2 = getattr(res2d, "story_drift_x", None) or []
    dx3 = getattr(res3d, "story_drift_x", None) or []
    dy2 = getattr(res2d, "story_drift_y", None) or []
    dy3 = getattr(res3d, "story_drift_y", None) or []
    if not (dx2 and dx3):
        return None

    fig = go.Figure()
    fig.add_trace(
        go.Scatter(
            x=[0.0] + [d.ux_top_mm for d in dx2],
            y=[0.0] + [d.elevation_m for d in dx2],
            mode="lines+markers",
            name="2D Phương X",
            line=dict(color="#38BDF8", width=2.2, dash="dash"),
            marker=dict(size=6),
        )
    )
    fig.add_trace(
        go.Scatter(
            x=[0.0] + [d.ux_top_mm for d in dx3],
            y=[0.0] + [d.elevation_m for d in dx3],
            mode="lines+markers+text",
            name="3D Phương X",
            line=dict(color="#0284C7", width=3.0),
            marker=dict(size=8),
            text=[""] + [f"{d.ux_top_mm:.1f}" for d in dx3],
            textposition="top right",
        )
    )
    if dy2 and dy3:
        fig.add_trace(
            go.Scatter(
                x=[0.0] + [d.ux_top_mm for d in dy2],
                y=[0.0] + [d.elevation_m for d in dy2],
                mode="lines+markers",
                name="2D Phương Y",
                line=dict(color="#FDBA74", width=2.2, dash="dash"),
                marker=dict(size=6),
            )
        )
        fig.add_trace(
            go.Scatter(
                x=[0.0] + [d.ux_top_mm for d in dy3],
                y=[0.0] + [d.elevation_m for d in dy3],
                mode="lines+markers",
                name="3D Phương Y",
                line=dict(color="#EA580C", width=3.0),
                marker=dict(size=8),
            )
        )
    lim = float(getattr(res3d, "drift_limit_mm", 0.0) or 0.0)
    if lim > 0:
        fig.add_vline(
            x=lim,
            line_dash="dot",
            line_color="#EF4444",
            line_width=2.0,
            annotation_text=f"[H/500] = {lim:.1f} mm",
            annotation_position="top left",
        )
    fig.update_layout(
        title="Đối chiếu Đường cong Chuyển vị ngang tích lũy theo chiều cao: 2D (nét đứt) vs 3D (nét liền)",
        xaxis_title="Chuyển vị ngang đỉnh tầng u (mm)",
        yaxis_title="Cao độ tầng z (m)",
        height=340,
        margin=dict(l=48, r=20, t=48, b=38),
        legend=dict(orientation="h", yanchor="bottom", y=1.01, x=0),
    )
    return fig


def _build_top_diff_chart(comp, group: str) -> Optional[go.Figure]:
    if group == "Dầm":
        rows = sorted(comp.beam_rows, key=lambda r: abs(float(r.get("ΔM_gối (%)", 0.0))), reverse=True)[:8]
        if not rows:
            return None
        labels = [f"{r['Mã dầm']} ({r['Tầng']})" for r in rows]
        v2 = [float(r["M_gối 2D (kNm)"]) for r in rows]
        v3 = [float(r["M_gối 3D (kNm)"]) for r in rows]
        title = "Top 8 Dầm có độ chênh Mô-men gối lớn nhất (2D vs 3D)"
        ylab = "M_gối (kNm)"
    elif group == "Cột":
        rows = sorted(comp.column_rows, key=lambda r: abs(float(r.get("ΔM_max (%)", 0.0))), reverse=True)[:8]
        if not rows:
            return None
        labels = [f"{r['Mã cột']} ({r['Tầng']})" for r in rows]
        v2 = [max(float(r["Mx 2D (kNm)"]), float(r["My 2D (kNm)"])) for r in rows]
        v3 = [max(float(r["Mx 3D (kNm)"]), float(r["My 3D (kNm)"])) for r in rows]
        title = "Top 8 Cột có độ chênh Mô-men lớn nhất (2D vs 3D)"
        ylab = "M_max cột (kNm)"
    else:
        rows = sorted(comp.support_rows, key=lambda r: abs(float(r.get("ΔN_móng (%)", 0.0))), reverse=True)[:8]
        if not rows:
            return None
        labels = [str(r["Trục móng"]) for r in rows]
        v2 = [float(r["N_max 2D (kN)"]) for r in rows]
        v3 = [float(r["N_max 3D (kN)"]) for r in rows]
        title = "Top 8 Chân móng có độ chênh Phản lực nén lớn nhất (2D vs 3D)"
        ylab = "N_max móng (kN)"

    fig = go.Figure()
    fig.add_trace(go.Bar(name="Khung phẳng 2D", x=labels, y=v2, marker_color="#64748B", text=[f"{x:.1f}" for x in v2], textposition="outside"))
    fig.add_trace(go.Bar(name="Khung không gian 3D", x=labels, y=v3, marker_color="#0EA5E9", text=[f"{x:.1f}" for x in v3], textposition="outside"))
    fig.update_layout(
        barmode="group",
        title=title,
        yaxis_title=ylab,
        height=330,
        margin=dict(l=48, r=20, t=48, b=45),
        legend=dict(orientation="h", yanchor="bottom", y=1.01, x=0),
    )
    return fig


def render_compare_2d_3d_tab(
    info: ProjectInfo,
    ver: int,
    res2d: Optional[FullBuildingAnalysis],
    res3d: Optional[FullBuildingAnalysis],
    is_2d_synced: bool,
    is_3d_synced: bool,
    on_solve_both: Callable[[], None],
    on_select_mode: Callable[[str], None],
) -> None:
    """Hiển thị bảng & biểu đồ so sánh định lượng 2D vs 3D, giải thích nguyên nhân cơ học & khuyến nghị chọn phương án."""
    render_zone_header(
        "⚖️ Đối chiếu Khung phẳng (2D) vs Khung không gian (3D) & Khuyến nghị Phương án Thiết kế",
        "auto",
        "Định lượng sai khác nội lực & chuyển vị, trực quan hóa các điểm chênh lệch lớn nhất, giải thích cơ chế vật lý và gợi ý nguồn nội lực cho Bước 4–6.",
    )

    if res2d is None or res3d is None or (not is_2d_synced) or (not is_3d_synced):
        missing_parts = []
        if res2d is None or not is_2d_synced:
            missing_parts.append("Khung phẳng 2D")
        if res3d is None or not is_3d_synced:
            missing_parts.append("Khung không gian 3D")
        st.info(
            f"Cần có đủ kết quả đồng bộ của cả 2 mô hình để đối chiếu chính xác (hiện cần giải/cập nhật: **{', '.join(missing_parts)}**)."
        )
        if st.button(
            "⚡ Giải song song đồng bộ cả 2D & 3D để so sánh ngay",
            type="primary",
            width="stretch",
            key=f"btn_p3_solve_both_cmp_{ver}", help='Áp dụng và đồng bộ kết quả: Giải song song đồng bộ cả 2D & 3D để so sánh ngay.',
        ):
            on_solve_both()
            return
        if res2d is None or res3d is None:
            return

    comp = compare_2d_vs_3d_analysis(info, res2d, res3d)
    cur_mode = str(getattr(info, "analysis_mode", "2D") or "2D").upper()
    sp = getattr(res3d, "space_frame_summary", None) or {}
    t_rx = float(sp.get("torsion_ratio_x", 1.0) or 1.0)
    t_ry = float(sp.get("torsion_ratio_y", 1.0) or 1.0)
    max_t = float(sp.get("max_beam_torsion_kNm", 0.0) or 0.0)

    k1, k2, k3, k4 = st.columns(4)
    kpi_map = {r["Chỉ tiêu"]: r for r in comp.kpi_rows}
    r_rz = comp.kpi_rows[0] if comp.kpi_rows else {}
    r_dx = kpi_map.get("Chuyển vị đỉnh phương X — Δx (mm)", {})
    r_mb = kpi_map.get("Mô-men lớn nhất Dầm — M_max (kNm)", {})
    k1.metric(
        "🤖 Bảo toàn tải đáy ULS-1",
        f"{r_rz.get('Sai khác (%)', 0.0):+.2f}%",
        f"2D: {r_rz.get('Khung phẳng 2D', 0):,.0f} | 3D: {r_rz.get('Khung không gian 3D', 0):,.0f} kN",
    )
    k2.metric(
        "🤖 Chuyển vị đỉnh Δx (3D vs 2D)",
        f"{r_dx.get('Khung không gian 3D', 0):.1f} mm",
        f"2D: {r_dx.get('Khung phẳng 2D', 0):.1f} mm ({r_dx.get('Sai khác (%)', 0):+.1f}%)",
    )
    k3.metric(
        "🤖 Mô-men Dầm max (3D vs 2D)",
        f"{r_mb.get('Khung không gian 3D', 0):.1f} kNm",
        f"2D: {r_mb.get('Khung phẳng 2D', 0):.1f} kNm ({r_mb.get('Sai khác (%)', 0):+.1f}%)",
    )
    k4.metric(
        "🤖 Hiệu ứng không gian 3D",
        f"Xoắn tầng {max(t_rx, t_ry):.2f}",
        f"T_dầm max = {max_t:.2f} kNm" + (" • Xoắn rõ rệt" if max(t_rx, t_ry) > 1.20 else " • Đều đặn"),
    )

    st.subheader("📈 Biểu đồ Đối chiếu Trực quan 2D vs 3D")
    chart_top_box = st.container()
    cc1, cc2 = st.columns([1.3, 1.0])
    with cc1:
        chart_mode = st.radio(
            "✍️ Chọn biểu đồ đối chiếu:",
            ["% Sai khác KPI tổng quan", "Đường cong Chuyển vị 2D vs 3D", "Top 8 Cấu kiện lệch lớn nhất"],
            horizontal=True,
            key=f"p3_cmp_chart_mode_{ver}",
            help="Chuyển nhanh giữa biểu đồ % chênh lệch tổng quan, đường cong chuyển vị tầng 2D vs 3D và Top 8 cấu kiện chênh lệch cao nhất.",
        )
    with cc2:
        top_grp = "Dầm"
        if chart_mode == "Top 8 Cấu kiện lệch lớn nhất":
            top_grp = st.radio(
                "✍️ Nhóm cấu kiện soi Top 8:",
                ["Dầm", "Cột", "Móng"],
                horizontal=True,
                key=f"p3_cmp_top_grp_{ver}",
                help="Chọn nhóm cấu kiện (Dầm / Cột / Móng) để đối chiếu trực tiếp 8 vị trí chênh lệch lớn nhất giữa 2D và 3D.",
            )

    with chart_top_box:
        if chart_mode == "% Sai khác KPI tổng quan":
            fig_show = _build_kpi_pct_bar(comp)
        elif chart_mode == "Đường cong Chuyển vị 2D vs 3D":
            fig_show = _build_drift_compare_chart(res2d, res3d)
        else:
            fig_show = _build_top_diff_chart(comp, top_grp)
        if fig_show is not None:
            st.plotly_chart(fig_show, width="stretch", key=f"p3_cmp_main_chart_{ver}", config=_PLOTLY_CFG)
        else:
            st.info("Chưa đủ dữ liệu để dựng biểu đồ cho chế độ đang chọn.")

    with st.container(border=True):
        if comp.recommended_mode == "3D":
            st.success(f"🧭 **{comp.recommendation_title}**")
        else:
            st.info(f"🧭 **{comp.recommendation_title}**")

        for reason in comp.recommendation_reasons:
            st.markdown(f"- {reason}")

        st.markdown("**📌 Bảng tiêu chí chọn nhanh Phương án Nội lực cho Thiết kế Thực tế:**")
        st.dataframe(
            pd.DataFrame(
                [
                    {
                        "Tiêu chí kỹ thuật": "Đặc trưng mô hình",
                        "Khung phẳng (2D)": "Tách riêng khung X và khung Y độc lập (3 DOF/nút), dễ kiểm tra tay từng trục.",
                        "Khung không gian (3D)": "1 ma trận 12×12 toàn nhà (6 DOF/nút) + Sàn cứng Rigid Diaphragm + Xoắn St. Venant GJ/L (tương tự ETABS).",
                    },
                    {
                        "Tiêu chí kỹ thuật": "Phân phối gió & Xoắn mặt bằng",
                        "Khung phẳng (2D)": "Chia gió theo diện truyền hình học từng trục, không bắt được xoắn mặt bằng khi lệch cứng.",
                        "Khung không gian (3D)": "Tự phân phối gió theo độ cứng thực từng trục & tính đúng hiệu ứng xoắn khi có cầu thang/lõi vách lệch tâm.",
                    },
                    {
                        "Tiêu chí kỹ thuật": "Tương tác Cột – Dầm – Tầng hầm",
                        "Khung phẳng (2D)": "Bao độc lập Mx, My của 2 khung; bỏ qua độ cứng xoắn dầm vuông góc.",
                        "Khung không gian (3D)": "Giải đồng thời (N, Mx, My, T) trong cùng tổ hợp; kể đồng thời lò xo vách hầm 2 phương & lõi vách thang máy.",
                    },
                    {
                        "Tiêu chí kỹ thuật": "Trường hợp ưu tiên áp dụng",
                        "Khung phẳng (2D)": " • ".join(comp.when_to_use_2d[:2]) if comp.when_to_use_2d else "Nhà phố 1–3 tầng đối xứng, kiểm tra sơ bộ nhanh.",
                        "Khung không gian (3D)": " • ".join(comp.when_to_use_3d[:2]) if comp.when_to_use_3d else "Nhà ≥ 4 tầng, có bán hầm/tầng hầm, thang máy vách BTCT, cột cấy hoặc mặt bằng lệch cứng.",
                    },
                ]
            ),
            width="stretch",
            hide_index=True,
        )

        act_c1, act_c2 = st.columns(2)
        with act_c1:
            if st.button(
                "✅ Chọn nguồn nội lực Khung phẳng (2D)" + (" — Đang dùng" if cur_mode == "2D" else ""),
                type="secondary" if cur_mode != "2D" else "primary",
                disabled=(cur_mode == "2D"),
                width="stretch",
                key=f"btn_p3_pick_2d_{ver}", help='Thực hiện thao tác điều khiển trên giao diện thiết kế.',
            ):
                on_select_mode("2D")
                return
        with act_c2:
            if st.button(
                "🧊 Chọn nguồn nội lực Khung không gian (3D)" + (" — Đang dùng" if cur_mode == "3D" else " (Khuyến nghị)" if comp.recommended_mode == "3D" else ""),
                type="primary" if (cur_mode == "3D" or comp.recommended_mode == "3D") else "secondary",
                disabled=(cur_mode == "3D"),
                width="stretch",
                key=f"btn_p3_pick_3d_{ver}", help='Thực hiện thao tác điều khiển trên giao diện thiết kế.',
            ):
                on_select_mode("3D")
                return

    st.subheader("📊 Bảng KPI Tổng quan — Sai lệch định lượng 3D so với 2D")
    st.dataframe(pd.DataFrame(comp.kpi_rows), width="stretch", hide_index=True)

    st.subheader("🔎 Giải thích Kỹ thuật nguyên nhân Sai khác giữa 2D và 3D")
    for note in comp.notes:
        body = (
            f"**{note.category}** — {note.headline}\n\n"
            f"- **Đối chiếu nhanh:** `{note.delta_summary}`\n"
            f"- **Nguyên nhân cơ học:** {note.engineering_reason}"
        )
        if note.severity == "warning":
            st.warning(body)
        elif note.severity == "highlight":
            st.success(body)
        else:
            st.info(body)

    st.subheader("📋 Bảng Đối chiếu Chi tiết từng Cấu kiện (2D vs 3D)")
    cmp_sub_tabs = [
        f"Dầm DC + DD ({len(comp.beam_rows)})",
        f"Cột 2 phương ({len(comp.column_rows)})",
        f"Phản lực Móng ({len(comp.support_rows)})",
    ]
    sel_cmp = render_lazy_tab_bar(cmp_sub_tabs, key=f"nhapho_p3_cmp_sub_{ver}")
    all_st_names = [s.name for s in info.stories]

    if sel_cmp == cmp_sub_tabs[0]:
        f1, f2, f3 = st.columns([1.2, 1.0, 0.8])
        with f1:
            flt_t = st.multiselect(
                "✍️ Lọc tầng (Dầm):",
                all_st_names,
                default=all_st_names,
                key=f"p3_cmp_bm_st_{ver}",
                help="Chọn các tầng cần đối chiếu mô-men gối, mô-men nhịp, lực cắt và mô-men xoắn T_3D của dầm.",
            )
        with f2:
            flt_l = st.multiselect(
                "✍️ Lọc loại dầm:",
                ["Dầm chính", "Dầm dọc"],
                default=["Dầm chính", "Dầm dọc"],
                key=f"p3_cmp_bm_tp_{ver}",
                help="Phân tách Dầm chính (phương X) và Dầm dọc (phương Y) để dễ soi sai khác theo từng phương khung.",
            )
        with f3:
            only_big_b = st.checkbox(
                "✍️ Chỉ hiện dầm lệch ≥ 10%",
                value=False,
                key=f"p3_cmp_bm_big_{ver}",
                help="Lọc nhanh các nhịp dầm có sai lệch |ΔM_gối| hoặc |ΔM_nhịp| ≥ 10% giữa 3D và 2D để ưu tiên kiểm tra.",
            )
        rows = [
            r
            for r in comp.beam_rows
            if r["Tầng"] in flt_t
            and r["Loại"] in flt_l
            and (not only_big_b or abs(float(r.get("ΔM_gối (%)", 0.0))) >= 10.0 or abs(float(r.get("ΔM_nhịp (%)", 0.0))) >= 10.0)
        ]
        st.dataframe(pd.DataFrame(rows), width="stretch", hide_index=True)

    elif sel_cmp == cmp_sub_tabs[1]:
        c1, c2 = st.columns([1.4, 0.8])
        with c1:
            flt_ct = st.multiselect(
                "✍️ Lọc tầng (Cột):",
                all_st_names,
                default=all_st_names,
                key=f"p3_cmp_col_st_{ver}",
                help="Chọn các tầng cần đối chiếu lực dọc N và mô-men uốn 2 phương Mx, My giữa khung 2D và 3D.",
            )
        with c2:
            only_big_c = st.checkbox(
                "✍️ Chỉ hiện cột lệch ≥ 10%",
                value=False,
                key=f"p3_cmp_col_big_{ver}",
                help="Lọc nhanh các đoạn cột có sai lệch |ΔN| hoặc |ΔM_max| ≥ 10% giữa 3D và 2D.",
            )
        rows = [
            r
            for r in comp.column_rows
            if r["Tầng"] in flt_ct
            and (not only_big_c or abs(float(r.get("ΔN (%)", 0.0))) >= 10.0 or abs(float(r.get("ΔM_max (%)", 0.0))) >= 10.0)
        ]
        st.dataframe(pd.DataFrame(rows), width="stretch", hide_index=True)

    else:
        st.dataframe(pd.DataFrame(comp.support_rows), width="stretch", hide_index=True)
