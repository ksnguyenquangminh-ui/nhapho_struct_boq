"""Panel So sánh nhanh Phương án BTCT vs Nhà phố Khung thép trên cùng lô đất (Trang Hồ sơ Dự án Chung)."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from core.rc_vs_steel_comparator import QuickCompareInput, compare_btct_vs_steel_townhouse
from models.project_model import ProjectInfo


def render_quick_btct_vs_steel_expander(info: ProjectInfo, ver: int) -> None:
    """Hiển thị khu vực so sánh nhanh BTCT vs Nhà phố Khung thép theo nhu cầu (chạy on-demand)."""
    with st.expander(
        "⚖️ So sánh nhanh Phương án: Nhà phố BTCT vs Nhà phố Khung thép (cùng lô đất)",
        expanded=False,
    ):
        st.caption(
            "Tính song song 2 mô hình FEM & BOQ từ kho đơn giá dùng chung (`unit_price_store.py`) "
            "để đối chiếu tải xuống móng $R_z$, tiến độ phần thô và tổng chi phí trước khi chọn nhánh thiết kế chi tiết."
        )
        default_w = round(sum(getattr(info.grid, "x_spans_m", [5.0]) or [5.0]), 2)
        default_l = round(sum(getattr(info.grid, "y_spans_m", [13.5]) or [13.5]), 2)
        default_st = max(2, min(6, int(getattr(info, "num_stories", 4) or 4)))

        c1, c2, c3, c4 = st.columns(4, gap="small")
        with c1:
            w_m = st.number_input(
                "Mặt tiền X (m)",
                min_value=3.5,
                max_value=12.0,
                value=float(max(3.5, min(12.0, default_w))),
                step=0.5,
                key=f"qcmp_w_{ver}",
                help="Bề rộng mặt tiền lô đất theo phương X để đồng bộ cả phương án BTCT và Khung thép.",
            )
        with c2:
            l_m = st.number_input(
                "Chiều sâu Y (m)",
                min_value=7.0,
                max_value=28.0,
                value=float(max(7.0, min(28.0, default_l))),
                step=0.5,
                key=f"qcmp_l_{ver}",
                help="Tổng chiều sâu nhà theo phương Y (tự chia bước cột hợp lý ~4.5 m).",
            )
        with c3:
            n_st = st.number_input(
                "Số tầng nổi",
                min_value=2,
                max_value=6,
                value=int(default_st),
                step=1,
                key=f"qcmp_st_{ver}",
                help="Số tầng nổi đồng nhất cho cả 2 phương án so sánh (2–6 tầng).",
            )
        with c4:
            fnd_opts = ["Móng cọc ép", "Móng đơn"]
            cur_fnd = str(getattr(info.soil, "foundation_type", "Móng cọc ép") or "Móng cọc ép")
            fnd_idx = 0 if "cọc" in cur_fnd.lower() else 1
            fnd_type = st.selectbox(
                "Giải pháp móng",
                fnd_opts,
                index=fnd_idx,
                key=f"qcmp_fnd_{ver}",
                help="Chọn giải pháp móng chung (Móng đơn hoặc Móng cọc ép) để đối chiếu tải xuống móng và chi phí phần ngầm.",
            )

        b1, b2 = st.columns([1.0, 2.2], gap="small")
        with b1:
            vat_pct = st.number_input(
                "Thuế VAT (%)",
                min_value=0.0,
                max_value=15.0,
                value=8.0,
                step=1.0,
                key=f"qcmp_vat_{ver}",
                help="Thuế suất VAT áp dụng đồng đều cho cả 2 bảng khái toán chi phí phần kết cấu thô.",
            )
        with b2:
            st.markdown("<div style='height: 27px;'></div>", unsafe_allow_html=True)
            run_clicked = st.button(
                "🚀 Chạy so sánh BTCT vs Khung thép",
                type="primary",
                width="stretch",
                key=f"home_run_rc_vs_steel_{ver}",
                help="Giải đồng thời FEM + BOQ cho cả Nhà phố BTCT và Nhà phố Khung thép trên lô đất vừa nhập.",
            )

        res_key = f"_home_rc_vs_steel_result_{ver}"
        if run_clicked:
            with st.spinner("Đang phân tích song song Nhà phố BTCT và Nhà phố Khung thép..."):
                inp = QuickCompareInput(
                    project_name=str(info.project_name or "Nhà phố"),
                    location=str(info.location or "TP. Hồ Chí Minh"),
                    width_x_m=float(w_m),
                    length_y_m=float(l_m),
                    num_stories=int(n_st),
                    wind_zone=str(getattr(info, "wind_zone", "II") or "II"),
                    terrain_category=str(getattr(info, "terrain_category", "C") or "C"),
                    foundation_type=str(fnd_type),
                    soil_R0_kPa=float(getattr(info.soil, "soil_bearing_R0_kPa", 120.0) or 120.0),
                    pile_capacity_kN=float(getattr(info.soil, "pile_capacity_kN", 380.0) or 380.0),
                    vat_pct=float(vat_pct),
                )
                st.session_state[res_key] = compare_btct_vs_steel_townhouse(inp)

        cmp_res = st.session_state.get(res_key)
        if cmp_res:
            dlt = cmp_res["deltas"]
            sum_rc = cmp_res["btct"]
            sum_st = cmp_res["steel_townhouse"]
            m1, m2, m3, m4 = st.columns(4, gap="small")
            m1.metric(
                "Giảm tải xuống móng Rz",
                f"{dlt['rz_reduction_pct']:+.1f}%",
                delta=f"{-dlt['rz_diff_kN']:+.1f} kN (Khung thép)",
                help="Tỷ lệ giảm tổng phản lực đứng ULS xuống móng của phương án Khung thép so với BTCT.",
            )
            m2.metric(
                "Rút ngắn tiến độ phần thô",
                f"-{dlt['days_saved']} ngày",
                delta=f"-{dlt['schedule_saving_pct']:.1f}% thời gian",
                help="Thời gian thi công kết cấu phần thô tiết kiệm được khi chuyển sang Khung thép + Sàn Deck.",
            )
            m3.metric(
                "Tổng chi phí BTCT",
                f"{sum_rc.cost_total_million_vnd:,.1f} tr",
                delta=f"{sum_rc.cost_per_m2_vnd:,} đ/m²",
                help="Khái toán phần kết cấu thô phương án Nhà phố BTCT (từ kho đơn giá dùng chung).",
            )
            m4.metric(
                "Tổng chi phí Khung thép",
                f"{sum_st.cost_total_million_vnd:,.1f} tr",
                delta=f"{dlt['cost_diff_pct']:+.1f}% vs BTCT",
                help="Khái toán phần kết cấu thô phương án Nhà phố Khung thép + Sàn Deck (từ kho đơn giá dùng chung).",
            )

            st.dataframe(
                pd.DataFrame(cmp_res["comparison_rows"]),
                width="stretch",
                hide_index=True,
            )
            for rec in cmp_res["recommendations"]:
                st.markdown(f"- {rec}")
