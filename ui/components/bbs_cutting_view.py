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


def _boq_rebar_items_to_df(items: list) -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "🤖 Tầng / Giai đoạn": x.story_name,
                "🤖 Hạng mục chi tiết": x.element_name,
                "🤖 ĐVT": x.unit,
                "🤖 KL Tịnh": x.net_qty,
                "🤖 Hao hụt (%)": x.waste_pct,
                "🤖 KL Tổng": x.gross_qty,
                "🤖 Diễn giải đo bóc": x.formula_note,
            }
            for x in (items or [])
        ]
    )


def render_unified_rebar_tab(
    info: ProjectInfo,
    results: ProjectResults,
    report: object,
    ver: int,
) -> None:
    """Tab hợp nhất: Tổng hợp đặt hàng theo Ø & Cấu kiện + Số hiệu gia công (BBS SVG) + Tối ưu cắt cây 11.7m."""
    from utils.perf_cache import cached_bbs_items, cached_rebar_cutting

    dk_b, dk_h, dk_d = _get_tie_beam_cfg()
    final_bundle = st.session_state.get("boq_final_bundle")
    eff_res_bbs = (
        final_bundle["effective_results"]
        if isinstance(final_bundle, dict) and final_bundle.get("effective_results") is not None
        else results
    )
    items = cached_bbs_items(info, eff_res_bbs, dk_b, dk_h, dk_d)
    kpi = getattr(report, "kpi", {}) or {}
    rebar_items = getattr(report, "rebar_items", []) or []
    rebar_diam_tbl = getattr(report, "rebar_diameter_table", []) or []

    render_zone_header(
        "Quản lý Cốt thép Thi công: Tổng hợp đặt hàng, Số hiệu (BBS) & Tối ưu cắt cây 11.7m",
        "mixed",
        "Đồng bộ 100% từ thép thiết kế Bước 4 (ưu tiên thép tự chọn) → đặt hàng cây 11.7m / cuộn → gia công uốn & sơ đồ cắt",
    )

    if not items:
        st.info(
            "Chưa có dữ liệu thanh thép chi tiết (BBS). Hiển thị bảng tổng hợp sơ bộ từ BOQ — "
            "chạy thiết kế ở Bước 4 để sinh đầy đủ Số hiệu thanh (SVG) & Sơ đồ cắt 11.7m."
        )
        if rebar_diam_tbl:
            st.subheader("1. Tổng hợp Cốt thép theo từng đường kính (Ø6 – Ø25)")
            st.dataframe(pd.DataFrame(rebar_diam_tbl), width="stretch", hide_index=True)
        if rebar_items:
            st.subheader("2. Chi tiết Cốt thép theo từng Cấu kiện & Tầng")
            st.dataframe(_boq_rebar_items_to_df(rebar_items), width="stretch", hide_index=True)
        return

    # --- THANH THAM SỐ CẮT THI CÔNG & NÚT XUẤT EXCEL (1 HÀNG GỌN) ---
    p1, p2, p3, p4, p5 = st.columns([1.0, 0.95, 0.95, 1.05, 1.25], gap="small")
    with p1:
        stock_len = st.number_input(
            "✍️ Cây chuẩn (m)",
            6.0,
            12.0,
            float(STANDARD_BAR_LENGTH_M),
            0.1,
            key=f"uni_cut_len_{ver}", help="Chiều dài thương mại tiêu chuẩn của thép cây tại Việt Nam (mặc định 11.7 m cho thép Hòa Phát, Việt Nhật, Pomina...)."
        )
    with p2:
        kerf_mm = st.number_input("✍️ Mạch cắt (mm)", 0, 15, 5, 1, key=f"uni_cut_kerf_{ver}", help="Chiều rộng hao hụt cho mỗi nhát cắt lưỡi cưa/máy cắt sắt (mm), thường lấy 2–4 mm.")
    with p3:
        lap_mult = st.selectbox("✍️ Nối chồng (×d)", [35, 40, 45, 50], index=1, key=f"uni_cut_lap_{ver}", help="Chiều dài nối chồng thép cây theo TCVN 5574:2018 §10.3.3 (vùng nén ~30d, vùng kéo ~40d–45d).")
    with p4:
        reus_min = st.number_input("✍️ Đề-xê tái dùng (m)", 0.5, 3.0, 1.0, 0.1, key=f"uni_cut_reus_{ver}", help="Ngưỡng chiều dài đoạn thép thừa tối thiểu (m) có thể tận dụng lại làm thép râu/thép cấu tạo thay vì tính vào phế liệu.")

    is_pa2_default = (
        isinstance(final_bundle, dict)
        and final_bundle.get("grouping_mode") == "pa2_by_story"
        and abs(float(stock_len) - STANDARD_BAR_LENGTH_M) < 1e-6
        and int(kerf_mm) == 5
        and int(lap_mult) == 40
        and abs(float(reus_min) - 1.0) < 1e-6
    )
    cut_res = (
        final_bundle["cutting_result"]
        if is_pa2_default and isinstance(final_bundle.get("cutting_result"), dict)
        else cached_rebar_cutting(
            items,
            stock_len_m=float(stock_len),
            kerf_m=float(kerf_mm) / 1000.0,
            lap_multiplier=float(lap_mult),
            reusable_min_m=float(reus_min),
        )
    )
    tots = cut_res["totals"]
    all_rows = build_bbs_table_rows(items)
    df_all = pd.DataFrame(all_rows)
    tot_bars_all = int(df_all["Tổng số thanh"].sum()) if (not df_all.empty and "Tổng số thanh" in df_all.columns) else 0
    tot_len_all = float(df_all["Tổng dài (m)"].sum()) if (not df_all.empty and "Tổng dài (m)" in df_all.columns) else 0.0

    with p5:
        st.markdown("<div style='height: 28px;'></div>", unsafe_allow_html=True)
        xlsx_bytes = export_bbs_cutting_excel_bytes(info, items, cut_res)
        st.download_button(
            "⬇️ Xuất Excel BBS & Cắt thép",
            data=xlsx_bytes,
            file_name="Thong_Ke_BBS_Cat_Thep_11.7m.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            width="stretch",
            type="primary",
            key=f"uni_dl_xlsx_{ver}", help='Tải xuống tệp hồ sơ / bảng tính: Xuất Excel BBS & Cắt thép.',
        )

    # --- THANH KPI TỔNG HỢP (5 CHỈ SỐ KHÔNG TRÙNG LẶP) ---
    area_m2 = max(float(getattr(info, "total_floor_area_m2", 0.0) or 0.0), 1e-6)
    kg_per_m2 = tots["purchase_kg"] / area_m2
    m1, m2, m3, m4, m5 = st.columns(5)
    m1.metric("🤖 KL thiết kế (BBS)", f"{tots['design_kg']:,.1f} kg", f"{tots['design_kg'] / 1000.0:.2f} tấn (tịnh)")
    m2.metric("🤖 KL đặt hàng thực tế", f"{tots['purchase_kg']:,.1f} kg", f"{tots['purchase_kg'] / 1000.0:.2f} tấn • {kg_per_m2:.1f} kg/m²")
    m3.metric("🤖 Quy mô gia công", f"{len(all_rows)} SH", f"{tot_bars_all:,} thanh • {tot_len_all:,.0f} md")
    m4.metric("🤖 Đề-xê tái sử dụng", f"{tots['reusable_kg']:,.1f} kg", f"Đoạn dư ≥ {reus_min:.1f}m")
    m5.metric("🤖 Hao hụt / Phế liệu", f"{tots['overall_waste_pct']:.2f}%", f"Vụn mất: {tots['scrap_kg']:,.1f} kg ({tots['net_scrap_pct']:.2f}%)")

    # ==========================================================================
    # PHẦN 1: TỔNG HỢP ĐẶT HÀNG THEO ĐƯỜNG KÍNH & PHÂN BỔ THEO CẤU KIỆN
    # ==========================================================================
    st.subheader(f"1. Tổng hợp đặt hàng theo Đường kính (Cây {stock_len:.1f}m & Thép cuộn Ø6–Ø8)")
    st.dataframe(pd.DataFrame(cut_res["summary_rows"]), width="stretch", hide_index=True)

    c_ex1, c_ex2 = st.columns([1.45, 1.0], gap="small")
    with c_ex1:
        with st.expander(f"📋 Chi tiết khối lượng Cốt thép BOQ theo từng Cấu kiện & Tầng ({len(rebar_items)} hạng mục)", expanded=False):
            st.dataframe(_boq_rebar_items_to_df(rebar_items), width="stretch", hide_index=True)
            if kpi:
                st.caption(
                    f"**Tổng BOQ:** KL tịnh = **{kpi.get('total_rebar_net_kg', 0.0):,.1f} kg** | "
                    f"KL tổng = **{kpi.get('total_rebar_gross_kg', 0.0):,.1f} kg** "
                    f"({kpi.get('rebar_kg_per_m2', 0.0):.1f} kg/m² sàn • {kpi.get('rebar_kg_per_m3_conc', 0.0):.0f} kg/m³ BT)."
                )
    with c_ex2:
        lap_notes = cut_res.get("lap_notes") or []
        with st.expander(f"🔗 Ghi chú tách nối chồng thanh dài > {stock_len:.1f}m ({len(lap_notes)} mục)", expanded=False):
            if lap_notes:
                for note in lap_notes:
                    st.markdown(f"- {note}")
            else:
                st.caption(f"Không có thanh thép nào vượt chiều dài cây chuẩn {stock_len:.1f}m.")

    # ==========================================================================
    # PHẦN 2: BẢNG SỐ HIỆU GIA CÔNG THÉP (BBS — KÈM HÌNH DÁNG UỐN SVG)
    # ==========================================================================
    st.divider()
    st.subheader("2. Bảng Số hiệu gia công Cốt thép (BBS — Hình dáng uốn & Kích thước cắt)")

    groups = list(dict.fromkeys(r["Nhóm CK"] for r in all_rows))
    diams = sorted(
        list({r["Đường kính"] for r in all_rows}),
        key=lambda x: int(x.replace("Ø", "")),
    )
    sources = list(dict.fromkeys(r["Nguồn chọn"] for r in all_rows))
    story_col = next((c for c in ("Tầng", "Tầng / Vị trí", "Tầng / Giai đoạn") if c in df_all.columns), None)

    if story_col:
        f1, f2, f3, f4 = st.columns([1.25, 1.0, 1.0, 1.15], gap="small")
    else:
        f1, f2, f4 = st.columns([1.4, 1.1, 1.2], gap="small")
        f3 = None

    with f1:
        sel_groups = st.multiselect("✍️ Nhóm cấu kiện:", groups, default=groups, key=f"uni_bbs_grp_{ver}", help="Lọc bảng thống kê cốt thép (BBS) theo nhóm cấu kiện (Móng, Đà kiềng, Cột, Dầm, Sàn, Cầu thang, Tầng hầm).")
    with f2:
        sel_diams = st.multiselect("✍️ Đường kính:", diams, default=diams, key=f"uni_bbs_diam_{ver}", help="Lọc bảng thống kê thép theo đường kính danh nghĩa (Ø6 đến Ø25).")
    if f3 is not None and story_col is not None:
        stories_opt = list(dict.fromkeys(df_all[story_col].astype(str).tolist()))
        with f3:
            sel_stories = st.multiselect("✍️ Tầng:", stories_opt, default=stories_opt, key=f"uni_bbs_st_{ver}", help="Lọc dữ liệu theo tầng công trình.")
    else:
        sel_stories = None
    with f4:
        q_search = st.text_input(
            "🔎 Tìm nhanh mã CK / số hiệu:",
            value="",
            placeholder="VD: DC-B, C1-B, SH1...",
            key=f"uni_bbs_q_{ver}", help="Nhập từ khóa mã cấu kiện hoặc số hiệu thanh (ví dụ DC1, C1, M1, SH-05) để lọc nhanh trong bảng BBS."
        ).strip().lower()

    if len(sources) > 1:
        sel_srcs = st.multiselect("✍️ Nguồn chọn thép:", sources, default=sources, key=f"uni_bbs_src_{ver}", help="Lọc giữa các cấu kiện dùng thép hệ thống tự tính và cấu kiện kỹ sư tự chọn/ghi đè.")
    else:
        sel_srcs = sources

    mask = (
        df_all["Nhóm CK"].isin(sel_groups)
        & df_all["Đường kính"].isin(sel_diams)
        & df_all["Nguồn chọn"].isin(sel_srcs)
    )
    if story_col is not None and sel_stories is not None:
        mask = mask & df_all[story_col].astype(str).isin(sel_stories)
    if q_search:
        searchable_cols = [c for c in df_all.columns if c != "Hình dáng & KT (mm)"]
        row_text = df_all[searchable_cols].astype(str).agg(" ".join, axis=1).str.lower()
        mask = mask & row_text.str.contains(q_search, regex=False)

    df_show = df_all[mask]
    flt_bars = int(df_show["Tổng số thanh"].sum()) if (not df_show.empty and "Tổng số thanh" in df_show.columns) else 0
    flt_len = float(df_show["Tổng dài (m)"].sum()) if (not df_show.empty and "Tổng dài (m)" in df_show.columns) else 0.0
    flt_kg = float(df_show["Tổng KL (kg)"].sum()) if (not df_show.empty and "Tổng KL (kg)" in df_show.columns) else 0.0
    st.caption(
        f"📌 Đang hiển thị **{len(df_show)}/{len(all_rows)} số hiệu (SH)** • "
        f"**{flt_bars:,} thanh** • Tổng dài **{flt_len:,.1f} m** • Khối lượng tịnh **{flt_kg:,.1f} kg** ({flt_kg / 1000.0:.2f} tấn)."
    )

    st.dataframe(
        df_show,
        width="stretch",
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

    # ==========================================================================
    # PHẦN 3: SƠ ĐỒ & BẢNG TỔ HỢP CẮT THÉP TRÊN CÂY 11.7m (GIAO TỔ ĐỘI)
    # ==========================================================================
    st.divider()
    st.subheader(f"3. Sơ đồ & Bảng Detail tổ hợp cắt cây {stock_len:.1f}m (Giao tổ đội gia công)")

    patterns = cut_res.get("cutting_patterns") or []
    if not patterns:
        st.info(f"Chưa có thanh thép cây (≥ Ø10) để lập sơ đồ cắt {stock_len:.1f}m.")
        return

    avail_d = sorted(
        list({p["Đường kính"] for p in patterns}),
        key=lambda x: int(x.replace("Ø", "")),
    )
    cp1, cp2 = st.columns([1.4, 1.0], gap="small")
    with cp1:
        sel_d = st.selectbox("✍️ Chọn đường kính xem sơ đồ cắt trực quan:", avail_d, key=f"uni_cut_sel_d_{ver}", help="Chọn 1 đường kính thép thanh (Ø12–Ø25) để xem sơ đồ tối ưu cắt từng cây 11.7m.")
    with cp2:
        st.markdown("<div style='height: 28px;'></div>", unsafe_allow_html=True)
        show_all_pat = st.checkbox("✍️ Hiện bảng cắt cho tất cả đường kính", value=False, key=f"uni_cut_all_pat_{ver}", help="Bật để liệt kê bảng tổ hợp phương án cắt 11.7m của đồng loạt mọi đường kính trong công trình.")

    dark_bg = bool(st.session_state.get("plan_dark_bg", False))
    fig = plot_cutting_patterns_chart(
        patterns,
        diameter_label=sel_d,
        stock_len_m=float(stock_len),
        reusable_min_m=float(reus_min),
        dark_bg=dark_bg,
    )
    st.plotly_chart(fig, width="stretch", key=f"uni_cut_chart_{sel_d}_{ver}", config=_PLOTLY_CFG)

    pat_rows = [
        {k: v for k, v in p.items() if not k.startswith("_")}
        for p in patterns
        if show_all_pat or p["Đường kính"] == sel_d
    ]
    st.dataframe(pd.DataFrame(pat_rows), width="stretch", hide_index=True)

    from exporters.dxf_shop_drawings import build_rebar_cutting_diagram_dxf_bytes
    from exporters.report_figures import render_rebar_cutting_diagram_png

    dl_c1, dl_c2 = st.columns(2, gap="small")
    with dl_c1:
        cut_dxf_bytes = build_rebar_cutting_diagram_dxf_bytes(info, items, cut_res=cut_res, sheet_code="KC-CAT", paper_size="A3")
        st.download_button(
            "📐 Tải Bản vẽ Sơ đồ Cắt thép 11.7m AutoCAD (.dxf)",
            data=cut_dxf_bytes,
            file_name="KC-CAT_SoDoCatThep_11m7.dxf",
            mime="application/dxf",
            width="stretch",
            key=f"uni_dl_cut_dxf_{ver}",
            help="Xuất tờ bản vẽ AutoCAD (.dxf) khung A3 thể hiện từng cây thép 11.7m và đoạn cắt cho đội sắt công trường.",
        )
    with dl_c2:
        cut_png_bytes = render_rebar_cutting_diagram_png(info, cut_res)
        if cut_png_bytes:
            st.download_button(
                "🖨️ Tải Sơ đồ Cắt thép 11.7m nền trắng in A4 (.png)",
                data=cut_png_bytes,
                file_name="SoDoCatThep_11m7_InAn.png",
                mime="image/png",
                width="stretch",
                key=f"uni_dl_cut_png_{ver}",
                help="Tải hình ảnh sơ đồ cắt thép cây 11.7m nền trắng sắc nét để in giấy A4 giao thẳng tổ sắt ngoài bãi.",
            )
