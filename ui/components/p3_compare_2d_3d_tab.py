"""Tab 3 Bước 3: Đối chiếu Khung phẳng (2D) vs Khung không gian (3D), giải thích sai khác & khuyến nghị."""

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
    """Hiển thị bảng so sánh định lượng 2D vs 3D, ghi chú nguyên nhân sai khác & khuyến nghị chọn phương án."""
    render_zone_header(
        "⚖️ Đối chiếu Khung phẳng (2D) vs Khung không gian (3D) & Khuyến nghị Phương án Thiết kế",
        "auto",
        "Định lượng sai khác nội lực & chuyển vị, giải thích cơ chế vật lý và gợi ý nguồn nội lực phù hợp chuyển sang Bước 4–5–6.",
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
            use_container_width=True,
            key=f"btn_p3_solve_both_cmp_{ver}",
        ):
            on_solve_both()
            return
        if res2d is None or res3d is None:
            return

    comp = compare_2d_vs_3d_analysis(info, res2d, res3d)
    cur_mode = str(getattr(info, "analysis_mode", "2D") or "2D").upper()

    with st.container(border=True):
        if comp.recommended_mode == "3D":
            st.success(f"🧭 **{comp.recommendation_title}**")
        else:
            st.info(f"🧭 **{comp.recommendation_title}**")

        for reason in comp.recommendation_reasons:
            st.markdown(f"- {reason}")

        wc1, wc2 = st.columns(2)
        with wc1:
            st.markdown("**📐 Khi nên chọn Khung phẳng (2D):**")
            for item in comp.when_to_use_2d:
                st.markdown(f"- {item}")
        with wc2:
            st.markdown("**🧊 Khi nên chọn Khung không gian (3D):**")
            for item in comp.when_to_use_3d:
                st.markdown(f"- {item}")

        if cur_mode != comp.recommended_mode:
            if st.button(
                f"✅ Áp dụng khuyến nghị: Chọn nguồn nội lực Khung {'không gian (3D)' if comp.recommended_mode == '3D' else 'phẳng (2D)'} cho Bước 4–5–6",
                type="primary",
                use_container_width=True,
                key=f"btn_p3_apply_rec_{ver}",
            ):
                on_select_mode(comp.recommended_mode)
                return
        else:
            st.caption(
                f"✅ Bạn đang chọn đúng nguồn nội lực khuyến nghị (**Khung {'không gian 3D' if cur_mode == '3D' else 'phẳng 2D'}**) để truyền sang Bước 4–5–6."
            )

    st.subheader("📊 Bảng KPI Tổng quan — Sai lệch định lượng 3D so với 2D")
    df_kpi = pd.DataFrame(comp.kpi_rows)
    st.dataframe(df_kpi, use_container_width=True, hide_index=True)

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
    if len(kpi_subset) == len(chart_labels):
        pct_vals = [float(r["Sai khác (%)"]) for r in kpi_subset]
        bar_colors = ["#0EA5E9" if v <= 0 else "#F97316" for v in pct_vals]
        fig_cmp = go.Figure(
            go.Bar(
                x=chart_labels,
                y=pct_vals,
                marker_color=bar_colors,
                text=[f"{v:+.1f}%" for v in pct_vals],
                textposition="outside",
            )
        )
        fig_cmp.add_hline(y=0.0, line_color="#64748B", line_width=1.2)
        fig_cmp.update_layout(
            title="Biểu đồ Sai khác (%) của Khung không gian 3D so với Khung phẳng 2D ((3D - 2D) / 2D)",
            yaxis_title="Sai khác (%)",
            height=300,
            margin=dict(l=45, r=20, t=45, b=35),
        )
        st.plotly_chart(fig_cmp, use_container_width=True, key=f"p3_cmp_pct_bar_{ver}", config=_PLOTLY_CFG)

    st.subheader("🔎 Ghi chú Giải thích Kỹ thuật các vị trí Nội lực & Chuyển vị sai khác")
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
        f1, f2 = st.columns(2)
        with f1:
            flt_t = st.multiselect(
                "✍️ Lọc tầng (Dầm):",
                all_st_names,
                default=all_st_names,
                key=f"p3_cmp_bm_st_{ver}",
            )
        with f2:
            flt_l = st.multiselect(
                "✍️ Lọc loại dầm:",
                ["Dầm chính", "Dầm dọc"],
                default=["Dầm chính", "Dầm dọc"],
                key=f"p3_cmp_bm_tp_{ver}",
            )
        rows = [r for r in comp.beam_rows if r["Tầng"] in flt_t and r["Loại"] in flt_l]
        st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)

    elif sel_cmp == cmp_sub_tabs[1]:
        flt_ct = st.multiselect(
            "✍️ Lọc tầng (Cột):",
            all_st_names,
            default=all_st_names,
            key=f"p3_cmp_col_st_{ver}",
        )
        rows = [r for r in comp.column_rows if r["Tầng"] in flt_ct]
        st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)

    else:
        st.dataframe(pd.DataFrame(comp.support_rows), use_container_width=True, hide_index=True)
