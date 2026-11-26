"""Giao diện Tab Khái toán Chi phí phần thô & So sánh Phương án kết cấu tại Bước 5."""

from typing import Any, Dict, List

import pandas as pd
import plotly.express as px
import streamlit as st

from core.boq.bbs_cost_sync import (
    build_scenario_snapshot,
    calc_structural_cost_estimate,
    export_cost_estimate_excel_bytes,
    get_default_unit_prices,
)
from core.boq.boq_aggregator import BOQReport
from models.project_model import ProjectInfo
from ui.ui_helpers import render_zone_header

_PLOTLY_CFG = {"scrollZoom": True, "doubleClick": "reset", "displayModeBar": "hover", "displaylogo": False}


def render_cost_and_compare_tab(info: ProjectInfo, report: BOQReport, ver: int) -> None:
    """Hiển thị Bảng khái toán chi phí phần thô tùy chỉnh đơn giá + Công cụ lưu & so sánh nhiều phương án."""
    price_key = f"boq_unit_prices_{ver}"
    if price_key not in st.session_state:
        st.session_state[price_key] = get_default_unit_prices(info)

    render_zone_header(
        "Khái toán Chi phí Kết cấu Phần thô (Vật tư + Nhân công) & Báo giá Chủ đầu tư",
        "mixed",
        "Đơn giá mặc định tham chiếu thị trường miền Nam — nhấp trực tiếp cột ✍️ Đơn giá (VNĐ) để điều chỉnh theo thực tế công trình",
    )

    prices: List[Dict[str, Any]] = st.session_state[price_key]
    cost_now = calc_structural_cost_estimate(info, report, prices)

    k1, k2, k3, k4 = st.columns(4)
    k1.metric(
        "🤖 Tổng chi phí kết cấu",
        f"{cost_now['total_million_vnd']:,.1f} triệu",
        f"{cost_now['total_vnd']:,} VNĐ",
    )
    k2.metric(
        "🤖 Suất đầu tư KC / m² sàn",
        f"{cost_now['cost_per_m2_million']:.2f} triệu/m²",
        f"{cost_now['cost_per_m2_vnd']:,} VNĐ/m²",
    )
    rebar_amt = sum(r["Thành tiền (VNĐ)"] for r in cost_now["rows"] if r["key"] in ("rebar_small", "rebar_large"))
    conc_amt = sum(r["Thành tiền (VNĐ)"] for r in cost_now["rows"] if r["key"] == "concrete")
    k3.metric(
        "🤖 Tỷ trọng Cốt thép",
        f"{round(100.0 * rebar_amt / max(cost_now['total_vnd'], 1), 1):.1f}%",
        f"{rebar_amt / 1e6:,.1f} triệu VNĐ",
    )
    k4.metric(
        "🤖 Tỷ trọng Bê tông KC",
        f"{round(100.0 * conc_amt / max(cost_now['total_vnd'], 1), 1):.1f}%",
        f"{conc_amt / 1e6:,.1f} triệu VNĐ",
    )

    df_cost_in = pd.DataFrame(
        [
            {
                "🤖 Hạng mục công việc": r["Hạng mục công việc"],
                "🤖 ĐVT": r["ĐVT"],
                "🤖 Khối lượng": r["Khối lượng"],
                "✍️ Đơn giá (VNĐ)": int(r["Đơn giá (VNĐ)"]),
                "🤖 Thành tiền (VNĐ)": int(r["Thành tiền (VNĐ)"]),
                "🤖 Tỷ trọng (%)": r["Tỷ trọng (%)"],
                "🤖 Ghi chú": r["Ghi chú"],
            }
            for r in cost_now["rows"]
        ]
    )

    ed_rev_k = f"cost_ed_rev_{ver}"
    ed_rev = st.session_state.get(ed_rev_k, 0)
    edited_cost = st.data_editor(
        df_cost_in,
        use_container_width=True,
        hide_index=True,
        disabled=["🤖 Hạng mục công việc", "🤖 ĐVT", "🤖 Khối lượng", "🤖 Thành tiền (VNĐ)", "🤖 Tỷ trọng (%)", "🤖 Ghi chú"],
        column_config={
            "✍️ Đơn giá (VNĐ)": st.column_config.NumberColumn(min_value=0, max_value=50_000_000, step=5_000, format="%d"),
            "🤖 Thành tiền (VNĐ)": st.column_config.NumberColumn(format="%d"),
            "🤖 Khối lượng": st.column_config.NumberColumn(format="%.2f"),
        },
        key=f"p5_cost_editor_{ver}_{ed_rev}",
    )

    price_changed = False
    for idx_r, (_, r_ed) in enumerate(edited_cost.iterrows()):
        if idx_r < len(prices) and pd.notna(r_ed["✍️ Đơn giá (VNĐ)"]):
            new_p = int(round(float(r_ed["✍️ Đơn giá (VNĐ)"])))
            if new_p != int(prices[idx_r]["unit_price_vnd"]):
                prices[idx_r]["unit_price_vnd"] = new_p
                price_changed = True
    if price_changed:
        st.rerun()

    # Tải Excel & Biểu đồ cơ cấu chi phí
    saved_scenarios: List[Dict[str, Any]] = st.session_state.setdefault("boq_saved_scenarios", [])
    act1, act2 = st.columns([1.2, 1.0], gap="small")
    with act1:
        xlsx_cost = export_cost_estimate_excel_bytes(info, cost_now, saved_scenarios)
        st.download_button(
            "⬇️ Tải Excel Khái toán Chi phí & So sánh Phương án (.xlsx)",
            data=xlsx_cost,
            file_name="KhaiToan_ChiPhi_KetCau.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            use_container_width=True,
            type="primary",
            key=f"p5_dl_cost_{ver}",
        )
    with act2:
        if st.button("🔄 Khôi phục đơn giá mặc định", use_container_width=True, key=f"p5_rst_price_{ver}"):
            st.session_state[price_key] = get_default_unit_prices(info)
            st.session_state[ed_rev_k] = ed_rev + 1
            st.rerun()

    # Biểu đồ cơ cấu chi phí (lọc hạng mục > 0)
    nonzero_rows = [r for r in cost_now["rows"] if r["Thành tiền (VNĐ)"] > 0]
    if nonzero_rows:
        df_pie = pd.DataFrame(
            [
                {
                    "Hạng mục": r["Hạng mục công việc"].split(" (")[0],
                    "Triệu VNĐ": round(r["Thành tiền (VNĐ)"] / 1e6, 2),
                }
                for r in nonzero_rows
            ]
        )
        fig_pie = px.pie(
            df_pie,
            names="Hạng mục",
            values="Triệu VNĐ",
            hole=0.42,
            title=f"Cơ cấu Chi phí Kết cấu phần thô (Tổng {cost_now['total_million_vnd']:,.1f} triệu VNĐ)",
        )
        fig_pie.update_traces(textinfo="percent+label", textposition="outside")
        fig_pie.update_layout(height=360, margin=dict(l=16, r=16, t=44, b=16), showlegend=False)
        st.plotly_chart(fig_pie, use_container_width=True, key=f"p5_cost_pie_{ver}", config=_PLOTLY_CFG)

    # ==========================================================================
    # SO SÁNH PHƯƠNG ÁN KẾT CẤU (PA1 vs PA2 vs PA3)
    # ==========================================================================
    st.divider()
    render_zone_header(
        "Lưu & So sánh Phương án Kết cấu (Ví dụ: Móng băng vs Móng cọc • B25 vs B30)",
        "mixed",
        "Lưu phương án hiện tại → quay lại Bước 1/4 đổi giải pháp móng hoặc mác BT → chạy lại BOQ → lưu thêm phương án để đối chiếu",
    )

    def_pa_name = f"PA{len(saved_scenarios) + 1}: {info.soil.foundation_type} • {info.materials.concrete_grade}"
    sc1, sc2, sc3 = st.columns([1.8, 1.1, 0.8], gap="small")
    with sc1:
        pa_name = st.text_input("✍️ Tên phương án cần lưu:", value=def_pa_name, key=f"p5_pa_name_{ver}_{len(saved_scenarios)}")
    with sc2:
        st.markdown("<div style='height: 28px;'></div>", unsafe_allow_html=True)
        if st.button("📌 Lưu phương án này", type="primary", use_container_width=True, key=f"p5_save_pa_{ver}"):
            snap = build_scenario_snapshot(pa_name, info, report, cost_now)
            saved_scenarios.append(snap)
            st.success(f"Đã lưu phương án `{snap['Phương án']}` ({snap['Tổng chi phí (triệu VNĐ)']:,.1f} triệu VNĐ)!")
            st.rerun()
    with sc3:
        st.markdown("<div style='height: 28px;'></div>", unsafe_allow_html=True)
        if saved_scenarios and st.button("🗑️ Xóa danh sách", use_container_width=True, key=f"p5_clr_pa_{ver}"):
            saved_scenarios.clear()
            st.rerun()

    if saved_scenarios:
        base_vnd = saved_scenarios[0]["_total_vnd"]
        cmp_rows = []
        for sc in saved_scenarios:
            row_c = {k: v for k, v in sc.items() if not k.startswith("_")}
            diff_m = round((sc["_total_vnd"] - base_vnd) / 1e6, 2)
            row_c["Chênh lệch so PA1 (triệu)"] = f"{diff_m:+.2f}" if sc is not saved_scenarios[0] else "Mốc (0.00)"
            cmp_rows.append(row_c)
        df_cmp = pd.DataFrame(cmp_rows)
        st.dataframe(df_cmp, use_container_width=True, hide_index=True)

        if len(saved_scenarios) >= 2:
            fig_cmp = px.bar(
                df_cmp,
                x="Phương án",
                y="Tổng chi phí (triệu VNĐ)",
                text="Tổng chi phí (triệu VNĐ)",
                color="Giải pháp móng",
                title="So sánh Tổng chi phí Kết cấu giữa các Phương án (triệu VNĐ)",
            )
            fig_cmp.update_traces(texttemplate="%{text:,.1f} tr", textposition="outside")
            fig_cmp.update_layout(height=340, margin=dict(l=12, r=12, t=44, b=20))
            st.plotly_chart(fig_cmp, use_container_width=True, key=f"p5_cmp_bar_{ver}", config=_PLOTLY_CFG)
