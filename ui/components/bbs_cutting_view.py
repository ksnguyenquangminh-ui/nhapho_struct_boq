"""Thành phần giao diện Bảng thống kê số hiệu thép (có ảnh SVG thanh thép) & Detail cắt thép thi công 11.7m."""

from typing import List

import pandas as pd
import streamlit as st

from core.design.rebar_user_check import is_user_overridden
from core.rebar_bbs_cutting import (
    STANDARD_BAR_LENGTH_M,
    build_bbs_table_rows,
    optimize_rebar_cutting,
    summarize_bbs_by_diameter,
)
from core.rebar_bbs_generator import (
    export_bbs_cutting_excel_bytes,
    generate_project_bbs_items,
    plot_cutting_patterns_chart,
)
from models.project_model import ProjectInfo
from models.result_model import ProjectResults
from ui.ui_helpers import render_zone_header

_PLOTLY_CFG = {"scrollZoom": True, "doubleClick": "reset", "displayModeBar": "hover", "displaylogo": False}


def _get_tie_beam_cfg() -> tuple[int, int, int]:
    cfg = st.session_state.get("boq_settings")
    if cfg is not None:
        return (
            int(getattr(cfg, "tie_beam_b_mm", 200)),
            int(getattr(cfg, "tie_beam_h_mm", 350)),
            int(getattr(cfg, "tie_beam_rebar_diam_mm", 16)),
        )
    return 200, 350, 16


def render_override_status_banner(results: ProjectResults) -> None:
    """Hiển thị tóm tắt số cấu kiện đang dùng thép người dùng tự chọn & cảnh báo nếu còn cấu kiện KHÔNG ĐẠT."""
    all_recs = (
        list(results.slab_results)
        + list(results.beam_results)
        + list(results.column_results)
        + list(results.foundation_results)
        + list(results.stair_results)
    )
    if not all_recs:
        return
    custom_recs = [r for r in all_recs if is_user_overridden(r)]
    failed_custom = [r for r in custom_recs if str(r.get("overall_status", "")).upper() != "ĐẠT"]

    if failed_custom:
        st.error(
            f"⚠️ Có **{len(failed_custom)}/{len(custom_recs)} cấu kiện tự chọn cốt thép** ở Bước 4 đang ở trạng thái **KHÔNG ĐẠT** theo TCVN 5574:2018. "
            "Bảng BOQ, BBS và Detail cắt thép vẫn đang thống kê đúng theo thép bạn chọn — hãy quay lại Bước 4 điều chỉnh đạt chuẩn trước khi xuất hồ sơ!"
        )
    elif custom_recs:
        st.success(
            f"✍️ Đang thống kê BOQ, Bảng số hiệu (BBS) & Detail cắt thép theo **{len(custom_recs)} cấu kiện người dùng tự chọn** "
            f"(đều đã kiểm tra ĐẠT) kết hợp **{len(all_recs) - len(custom_recs)} cấu kiện mặc định hệ thống**."
        )


def render_bbs_detail_tab(info: ProjectInfo, results: ProjectResults, ver: int) -> None:
    """Tab: Bảng thống kê chi tiết cốt thép theo từng số hiệu (SH1, SH2...) kèm hình ảnh thanh thép SVG."""
    dk_b, dk_h, dk_d = _get_tie_beam_cfg()
    items = generate_project_bbs_items(info, results, dk_b, dk_h, dk_d)

    render_zone_header(
        "Bảng thống kê chi tiết Cốt thép theo từng Số hiệu (SH1, SH2...) — Kèm hình dáng uốn SVG",
        "auto",
        "Tự động ưu tiên cốt thép người dùng tự chọn ở Bước 4 (chưa chọn lấy mặc định hệ thống)",
    )

    if not items:
        st.info("Chưa có dữ liệu thanh thép chi tiết. Vui lòng chạy thiết kế ở Bước 4 trước.")
        return

    all_rows = build_bbs_table_rows(items)
    df_all = pd.DataFrame(all_rows)

    # Bộ lọc nhanh
    f1, f2, f3, f4 = st.columns([1.3, 1.0, 1.1, 1.0], gap="small")
    groups = list(dict.fromkeys(r["Nhóm CK"] for r in all_rows))
    diams = sorted(
        list({r["Đường kính"] for r in all_rows}),
        key=lambda x: int(x.replace("Ø", "")),
    )
    sources = list(dict.fromkeys(r["Nguồn chọn"] for r in all_rows))

    with f1:
        sel_groups = st.multiselect("✍️ Lọc nhóm cấu kiện:", groups, default=groups, key=f"bbs_f_grp_{ver}")
    with f2:
        sel_diams = st.multiselect("✍️ Lọc đường kính:", diams, default=diams, key=f"bbs_f_diam_{ver}")
    with f3:
        sel_srcs = st.multiselect("✍️ Lọc nguồn thép:", sources, default=sources, key=f"bbs_f_src_{ver}")
    with f4:
        st.markdown("<div style='height: 28px;'></div>", unsafe_allow_html=True)
        xlsx_bytes = export_bbs_cutting_excel_bytes(info, items)
        st.download_button(
            "⬇️ Xuất Excel BBS",
            data=xlsx_bytes,
            file_name="Bang_Thong_Ke_BBS_CatThep.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            use_container_width=True,
            type="primary",
            key=f"bbs_dl_xlsx_{ver}",
        )

    filtered_items = [
        it
        for it in items
        if it.component_group in sel_groups
        and f"Ø{it.diameter_mm}" in sel_diams
        and it.source_tag in sel_srcs
    ]
    df_show = df_all[
        df_all["Nhóm CK"].isin(sel_groups)
        & df_all["Đường kính"].isin(sel_diams)
        & df_all["Nguồn chọn"].isin(sel_srcs)
    ]

    tot_marks = len(df_show)
    tot_bars = int(df_show["Tổng số thanh"].sum()) if not df_show.empty else 0
    tot_len = float(df_show["Tổng dài (m)"].sum()) if not df_show.empty else 0.0
    tot_kg = float(df_show["Tổng KL (kg)"].sum()) if not df_show.empty else 0.0

    k1, k2, k3, k4 = st.columns(4)
    k1.metric("🤖 Số lượng số hiệu", f"{tot_marks} SH", f"Tổng dự án: {len(all_rows)} SH")
    k2.metric("🤖 Tổng số thanh cắt", f"{tot_bars:,} thanh", "Theo bộ lọc hiện tại")
    k3.metric("🤖 Tổng chiều dài khai triển", f"{tot_len:,.1f} m", "Đã cộng móc neo 135° / uốn")
    k4.metric("🤖 Tổng khối lượng thiết kế", f"{tot_kg:,.1f} kg", f"{tot_kg / 1000.0:.2f} tấn")

    st.dataframe(
        df_show,
        use_container_width=True,
        hide_index=True,
        row_height=64,
        column_config={
            "Hình dáng & KT (mm)": st.column_config.ImageColumn(
                "Hình dáng & KT (mm)",
                width="medium",
                help="Hình dáng uốn thanh thép & kích thước từng đoạn (mm)",
            ),
            "L 1 thanh (m)": st.column_config.NumberColumn(format="%.3f"),
            "Tổng dài (m)": st.column_config.NumberColumn(format="%.2f"),
            "TL riêng (kg/m)": st.column_config.NumberColumn(format="%.3f"),
            "Tổng KL (kg)": st.column_config.NumberColumn(format="%.2f"),
        },
    )

    with st.expander("📊 Tổng hợp nhanh khối lượng thiết kế theo từng đường kính (Ø6 – Ø25)", expanded=False):
        st.dataframe(pd.DataFrame(summarize_bbs_by_diameter(filtered_items)), use_container_width=True, hide_index=True)


def render_cutting_stock_tab(info: ProjectInfo, results: ProjectResults, ver: int) -> None:
    """Tab: Tối ưu cắt thép thi công (Cutting Stock) trên cây chuẩn 11.7m + Sơ đồ cắt trực quan."""
    dk_b, dk_h, dk_d = _get_tie_beam_cfg()
    items = generate_project_bbs_items(info, results, dk_b, dk_h, dk_d)

    render_zone_header(
        "Tối ưu Cắt thép ra Detail thi công (Cây thương mại chuẩn 11.7m & Thép cuộn Ø6–Ø8)",
        "mixed",
        "Thuật toán Best-Fit Decreasing gom tổ hợp cắt tối ưu, tách đề-xê tái sử dụng & phế liệu vụn theo đúng số hiệu SH",
    )

    if not items:
        st.info("Chưa có dữ liệu thanh thép chi tiết. Vui lòng chạy thiết kế ở Bước 4 trước.")
        return

    c1, c2, c3, c4 = st.columns(4, gap="small")
    with c1:
        stock_len = st.number_input("✍️ Chiều dài cây chuẩn (m)", 6.0, 12.0, float(STANDARD_BAR_LENGTH_M), 0.1, key=f"cut_len_{ver}")
    with c2:
        kerf_mm = st.number_input("✍️ Mạch cắt lưỡi cưa (mm)", 0, 15, 5, 1, key=f"cut_kerf_{ver}")
    with c3:
        lap_mult = st.selectbox("✍️ Hệ số nối chồng (×d)", [35, 40, 45, 50], index=1, key=f"cut_lap_{ver}")
    with c4:
        reus_min = st.number_input("✍️ Ngưỡng đề-xê tái dùng (m)", 0.5, 3.0, 1.0, 0.1, key=f"cut_reus_{ver}")

    cut_res = optimize_rebar_cutting(
        items,
        stock_len_m=float(stock_len),
        kerf_m=float(kerf_mm) / 1000.0,
        lap_multiplier=float(lap_mult),
        reusable_min_m=float(reus_min),
    )
    tots = cut_res["totals"]

    m1, m2, m3, m4, m5 = st.columns(5)
    m1.metric("🤖 KL thiết kế (BBS)", f"{tots['design_kg']:,.1f} kg", f"{tots['design_kg'] / 1000.0:.2f} tấn")
    m2.metric("🤖 KL cần đặt mua", f"{tots['purchase_kg']:,.1f} kg", f"{tots['purchase_kg'] / 1000.0:.2f} tấn")
    m3.metric("🤖 Đề-xê tái sử dụng", f"{tots['reusable_kg']:,.1f} kg", f"Đoạn dư ≥ {reus_min:.1f}m")
    m4.metric("🤖 Phế liệu vụn", f"{tots['scrap_kg']:,.1f} kg", f"Thực mất {tots['net_scrap_pct']:.2f}%")
    m5.metric("🤖 Hao hụt tổng", f"{tots['overall_waste_pct']:.2f}%", f"+{tots['waste_kg']:,.1f} kg")

    st.subheader("1. Bảng tổng hợp đặt hàng số cây 11.7m & Hao hụt thực tế theo đường kính")
    st.dataframe(pd.DataFrame(cut_res["summary_rows"]), use_container_width=True, hide_index=True)

    if cut_res["lap_notes"]:
        with st.expander(f"🔗 Lưu ý tách nối chồng cho {len(cut_res['lap_notes'])} thanh dài hơn {stock_len:.1f}m", expanded=False):
            for note in cut_res["lap_notes"]:
                st.markdown(f"- {note}")

    patterns = cut_res["cutting_patterns"]
    if not patterns:
        st.info("Chưa có thanh thép cây (≥ Ø10) để lập sơ đồ cắt 11.7m.")
        return

    st.divider()
    st.subheader("2. Sơ đồ & Bảng Detail tổ hợp cắt trên từng cây 11.7m (Giao tổ đội gia công)")

    avail_d = sorted(
        list({p["Đường kính"] for p in patterns}),
        key=lambda x: int(x.replace("Ø", "")),
    )
    p1, p2 = st.columns([1.4, 1.0], gap="small")
    with p1:
        sel_d = st.selectbox("✍️ Chọn đường kính xem sơ đồ cắt trực quan:", avail_d, key=f"cut_sel_d_{ver}")
    with p2:
        st.markdown("<div style='height: 28px;'></div>", unsafe_allow_html=True)
        xlsx_cut = export_bbs_cutting_excel_bytes(info, items, cut_res)
        st.download_button(
            "⬇️ Tải Excel Detail Cắt thép & BBS (.xlsx)",
            data=xlsx_cut,
            file_name="Detail_Cat_Thep_11.7m_BBS.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            use_container_width=True,
            type="primary",
            key=f"cut_dl_xlsx_{ver}",
        )

    dark_bg = bool(st.session_state.get("plan_dark_bg", False))
    fig = plot_cutting_patterns_chart(
        patterns,
        diameter_label=sel_d,
        stock_len_m=float(stock_len),
        reusable_min_m=float(reus_min),
        dark_bg=dark_bg,
    )
    st.plotly_chart(fig, use_container_width=True, key=f"cut_chart_{sel_d}_{ver}", config=_PLOTLY_CFG)

    # Bảng chi tiết các tổ hợp cắt cho đường kính đang chọn (ẩn các khóa nội bộ _*)
    pat_rows = [
        {k: v for k, v in p.items() if not k.startswith("_")}
        for p in patterns
        if p["Đường kính"] == sel_d
    ]
    st.dataframe(pd.DataFrame(pat_rows), use_container_width=True, hide_index=True)
