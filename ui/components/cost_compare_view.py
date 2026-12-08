"""Giao diện Tab Khái toán Chi phí phần thô, Bảng Đơn giá Vật liệu tự động lưu & So sánh Phương án tại Bước 5."""

import os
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
from core.boq.unit_price_store import (
    DEFAULT_UNIT_PRICE_STORE_PATH,
    PRICE_GROUP_ORDER,
    get_ordered_price_catalog_rows,
    load_saved_unit_price_book,
    reset_saved_unit_price_book,
    save_unit_price_book,
)
from models.project_model import ProjectInfo
from ui.ui_helpers import render_zone_header

_PLOTLY_CFG = {"scrollZoom": True, "doubleClick": "reset", "displayModeBar": "hover", "displaylogo": False}


def render_cost_and_compare_tab(info: ProjectInfo, report: BOQReport, ver: int) -> None:
    """Hiển thị Bảng Đơn giá Vật liệu chi tiết (tự động lưu mặc định) + Bảng Khái toán + So sánh Phương án."""
    book_state_k = "boq_master_unit_price_book"
    ts_state_k = "boq_master_unit_price_ts"
    if book_state_k not in st.session_state:
        book_loaded, ts_loaded = load_saved_unit_price_book()
        st.session_state[book_state_k] = book_loaded
        st.session_state[ts_state_k] = ts_loaded

    price_book: Dict[str, Dict[str, Any]] = st.session_state[book_state_k]
    saved_ts = st.session_state.get(ts_state_k)

    # ==========================================================================
    # PHẦN 1: BẢNG ĐƠN GIÁ VẬT LIỆU CHI TIẾT (TỰ ĐỘNG LƯU MẶC ĐỊNH)
    # ==========================================================================
    render_zone_header(
        "📒 Bảng Đơn giá Vật liệu & Nhân công Chi tiết (Tự động lưu làm mặc định)",
        "mixed",
        "Đầy đủ đơn giá từng mác Bê tông (B7.5–B40), cỡ Cọc ép, từng đường kính Cốt thép (Ø6–Ø25), Ván khuôn & Đào đắp — nhập xong tự động lưu vào máy!",
    )

    _flash_up = st.session_state.pop("_p5_price_saved_flash", None)
    if _flash_up:
        st.success(_flash_up)

    rel_store = os.path.relpath(DEFAULT_UNIT_PRICE_STORE_PATH).replace("\\", "/")
    status_txt = (
        f"💾 Đơn giá mặc định đang nạp từ `{rel_store}` (lưu gần nhất: **{saved_ts}**)."
        if saved_ts
        else f"💾 Đang dùng bộ đơn giá gốc tham chiếu — ngay khi anh sửa bất kỳ ô đơn giá nào, phần mềm sẽ tự động lưu vào `{rel_store}`."
    )

    with st.expander("🛠️ Mở / Thu gọn Bảng Đơn giá Vật liệu chuẩn (28 mục — gồm chi tiết thép Ø6 → Ø25)", expanded=True):
        st.caption(status_txt)
        f_col1, f_col2 = st.columns([2.2, 1.0], gap="small")
        with f_col1:
            grp_opts = ["Tất cả vật liệu"] + list(PRICE_GROUP_ORDER)
            sel_grp = st.radio(
                "✍️ Lọc nhanh nhóm vật liệu:",
                grp_opts,
                horizontal=True,
                key=f"p5_price_grp_filter_{ver}", help="Lọc bảng đơn giá vật tư – nhân công theo từng nhóm (Bê tông, Cốt thép, Ván khuôn, Cọc ép, Đào đắp)."
            )
        with f_col2:
            st.markdown("<div style='height: 22px;'></div>", unsafe_allow_html=True)
            if st.button(
                "🔄 Khôi phục toàn bộ đơn giá gốc",
                width="stretch",
                key=f"p5_rst_master_price_{ver}", help='Thực hiện thao tác: Khôi phục toàn bộ đơn giá gốc (kiểm tra lại thông số sau khi thay đổi).',
            ):
                new_book, new_ts = reset_saved_unit_price_book()
                st.session_state[book_state_k] = new_book
                st.session_state[ts_state_k] = new_ts
                st.session_state[f"p5_master_ed_rev_{ver}"] = st.session_state.get(f"p5_master_ed_rev_{ver}", 0) + 1
                st.session_state[f"cost_ed_rev_{ver}"] = st.session_state.get(f"cost_ed_rev_{ver}", 0) + 1
                st.session_state["_p5_price_saved_flash"] = (
                    f"🔄 Đã khôi phục bộ đơn giá gốc tham chiếu và lưu mặc định lúc {new_ts}."
                )
                st.rerun()

        catalog_rows = get_ordered_price_catalog_rows(price_book)
        if sel_grp != "Tất cả vật liệu":
            visible_catalog = [r for r in catalog_rows if r["group"] == sel_grp]
        else:
            visible_catalog = catalog_rows

        df_master_in = pd.DataFrame(
            [
                {
                    "🤖 Nhóm vật liệu": r["group"],
                    "🤖 Loại vật liệu / Công tác": r["item"],
                    "🤖 ĐVT": r["unit"],
                    "✍️ Đơn giá mặc định (VNĐ)": int(r["unit_price_vnd"]),
                    "✍️ Ghi chú": r["note"],
                }
                for r in visible_catalog
            ]
        )

        m_rev_k = f"p5_master_ed_rev_{ver}"
        m_rev = st.session_state.get(m_rev_k, 0)
        edited_master = st.data_editor(
            df_master_in,
            width="stretch",
            hide_index=True,
            disabled=["🤖 Nhóm vật liệu", "🤖 Loại vật liệu / Công tác", "🤖 ĐVT"],
            column_config={
                "✍️ Đơn giá mặc định (VNĐ)": st.column_config.NumberColumn(
                    min_value=0, max_value=50_000_000, step=500, format="%d"
                ),
            },
            key=f"p5_master_price_editor_{ver}_{sel_grp}_{m_rev}",
        )

        master_changed = False
        changed_names: List[str] = []
        for idx_r, (_, r_ed) in enumerate(edited_master.iterrows()):
            if idx_r >= len(visible_catalog):
                continue
            k_item = visible_catalog[idx_r]["key"]
            if pd.notna(r_ed["✍️ Đơn giá mặc định (VNĐ)"]):
                new_p = max(0, int(round(float(r_ed["✍️ Đơn giá mặc định (VNĐ)"]))))
                if new_p != int(price_book[k_item]["unit_price_vnd"]):
                    price_book[k_item]["unit_price_vnd"] = new_p
                    master_changed = True
                    changed_names.append(f"{visible_catalog[idx_r]['item'].split(' (')[0]} = {new_p:,} đ")
            new_note = "" if pd.isna(r_ed["✍️ Ghi chú"]) else str(r_ed["✍️ Ghi chú"])
            if new_note != str(price_book[k_item].get("note", "")):
                price_book[k_item]["note"] = new_note
                master_changed = True

        if master_changed:
            new_ts = save_unit_price_book(price_book)
            st.session_state[ts_state_k] = new_ts
            st.session_state[f"cost_ed_rev_{ver}"] = st.session_state.get(f"cost_ed_rev_{ver}", 0) + 1
            brief = "; ".join(changed_names[:3]) + ("..." if len(changed_names) > 3 else "")
            st.session_state["_p5_price_saved_flash"] = (
                f"💾 Đã tự động lưu đơn giá mặc định ({new_ts})" + (f": {brief}" if brief else ".")
            )
            st.rerun()

    # ==========================================================================
    # PHẦN 2: KHÁI TOÁN CHI PHÍ KẾT CẤU PHẦN THÔ CHI TIẾT
    # ==========================================================================
    st.divider()
    render_zone_header(
        "💰 Khái toán Chi phí Kết cấu Phần thô Chi tiết (Theo đúng Mác BT, Cỡ cọc & Đường kính thép công trình)",
        "mixed",
        "Tự động lấy đơn giá từ bảng vật liệu mặc định ở trên — anh vẫn có thể chỉnh trực tiếp cột ✍️ Đơn giá (VNĐ) tại đây và hệ thống sẽ tự động lưu mặc định ngay.",
    )

    prices: List[Dict[str, Any]] = get_default_unit_prices(info, report=report, price_book=price_book)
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
    rebar_amt = sum(r["Thành tiền (VNĐ)"] for r in cost_now["rows"] if r["key"].startswith("rebar"))
    conc_amt = sum(
        r["Thành tiền (VNĐ)"]
        for r in cost_now["rows"]
        if r["key"].startswith("concrete") or r["key"].startswith("lean_concrete")
    )
    k3.metric(
        "🤖 Tỷ trọng Cốt thép",
        f"{round(100.0 * rebar_amt / max(cost_now['total_vnd'], 1), 1):.1f}%",
        f"{rebar_amt / 1e6:,.1f} triệu VNĐ",
    )
    k4.metric(
        "🤖 Tỷ trọng Bê tông",
        f"{round(100.0 * conc_amt / max(cost_now['total_vnd'], 1), 1):.1f}%",
        f"{conc_amt / 1e6:,.1f} triệu VNĐ",
    )

    show_zero = st.checkbox(
        "Hiển thị cả các hạng mục có khối lượng = 0 (ví dụ Cọc ép khi chọn Móng đơn/băng)",
        value=False,
        key=f"p5_show_zero_cost_{ver}", help="Bật để hiện cả những công tác không phát sinh khối lượng ở phương án hiện tại (giúp đối chiếu danh mục định mức đầy đủ)."
    )
    visible_cost_rows = [
        (idx, r) for idx, r in enumerate(cost_now["rows"]) if show_zero or float(r["Khối lượng"] or 0.0) > 1e-6
    ]
    if not visible_cost_rows:
        visible_cost_rows = list(enumerate(cost_now["rows"]))

    df_cost_in = pd.DataFrame(
        [
            {
                "🤖 Nhóm": r["Nhóm vật liệu"],
                "🤖 Hạng mục công việc": r["Hạng mục công việc"],
                "🤖 ĐVT": r["ĐVT"],
                "🤖 Khối lượng": r["Khối lượng"],
                "✍️ Đơn giá (VNĐ)": int(r["Đơn giá (VNĐ)"]),
                "🤖 Thành tiền (VNĐ)": int(r["Thành tiền (VNĐ)"]),
                "🤖 Tỷ trọng (%)": r["Tỷ trọng (%)"],
                "🤖 Ghi chú": r["Ghi chú"],
            }
            for _, r in visible_cost_rows
        ]
    )

    ed_rev_k = f"cost_ed_rev_{ver}"
    ed_rev = st.session_state.get(ed_rev_k, 0)
    edited_cost = st.data_editor(
        df_cost_in,
        width="stretch",
        hide_index=True,
        disabled=["🤖 Nhóm", "🤖 Hạng mục công việc", "🤖 ĐVT", "🤖 Khối lượng", "🤖 Thành tiền (VNĐ)", "🤖 Tỷ trọng (%)", "🤖 Ghi chú"],
        column_config={
            "✍️ Đơn giá (VNĐ)": st.column_config.NumberColumn(min_value=0, max_value=50_000_000, step=500, format="%d"),
            "🤖 Thành tiền (VNĐ)": st.column_config.NumberColumn(format="%d"),
            "🤖 Khối lượng": st.column_config.NumberColumn(format="%.2f"),
        },
        key=f"p5_cost_editor_{ver}_{show_zero}_{ed_rev}",
    )

    price_changed = False
    cost_changed_names: List[str] = []
    for idx_v, (_, r_ed) in enumerate(edited_cost.iterrows()):
        if idx_v >= len(visible_cost_rows):
            continue
        orig_idx, orig_row = visible_cost_rows[idx_v]
        if pd.notna(r_ed["✍️ Đơn giá (VNĐ)"]):
            new_p = max(0, int(round(float(r_ed["✍️ Đơn giá (VNĐ)"]))))
            if new_p != int(orig_row["Đơn giá (VNĐ)"]):
                k_item = orig_row["key"]
                if k_item in price_book:
                    price_book[k_item]["unit_price_vnd"] = new_p
                prices[orig_idx]["unit_price_vnd"] = new_p
                price_changed = True
                cost_changed_names.append(f"{orig_row['Hạng mục công việc'].split(' (')[0]} = {new_p:,} đ")
    if price_changed:
        new_ts = save_unit_price_book(price_book)
        st.session_state[ts_state_k] = new_ts
        st.session_state[f"p5_master_ed_rev_{ver}"] = st.session_state.get(f"p5_master_ed_rev_{ver}", 0) + 1
        brief = "; ".join(cost_changed_names[:3]) + ("..." if len(cost_changed_names) > 3 else "")
        st.session_state["_p5_price_saved_flash"] = (
            f"💾 Đã tự động cập nhật & lưu đơn giá mặc định ({new_ts}): {brief}"
        )
        st.rerun()

    # Tải Excel (gồm cả Sheet Bảng đơn giá vật liệu mặc định)
    saved_scenarios: List[Dict[str, Any]] = st.session_state.setdefault("boq_saved_scenarios", [])
    xlsx_cost = export_cost_estimate_excel_bytes(info, cost_now, saved_scenarios, price_book=price_book)
    st.download_button(
        "⬇️ Tải Excel Khái toán Chi phí, Bảng Đơn giá Vật liệu & So sánh Phương án (.xlsx)",
        data=xlsx_cost,
        file_name="KhaiToan_ChiPhi_KetCau.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        width="stretch",
        type="primary",
        key=f"p5_dl_cost_{ver}", help='Tải xuống tệp hồ sơ / bảng tính: Tải Excel Khái toán Chi phí, Bảng Đơn giá Vật liệu & So sánh Phương án (.xlsx).',
    )

    # Biểu đồ cơ cấu chi phí (theo Nhóm vật liệu + chi tiết theo từng Đường kính cốt thép)
    grp_totals = {g: v for g, v in cost_now.get("group_totals", {}).items() if v > 0}
    rebar_rows_nz = [r for r in cost_now["rows"] if r["key"].startswith("rebar_d") and r["Thành tiền (VNĐ)"] > 0]
    if grp_totals:
        ch1, ch2 = st.columns([1.05, 1.0], gap="small") if rebar_rows_nz else (st.container(), None)
        with ch1:
            df_pie = pd.DataFrame(
                [{"Nhóm": g, "Triệu VNĐ": round(v / 1e6, 2)} for g, v in grp_totals.items()]
            )
            fig_pie = px.pie(
                df_pie,
                names="Nhóm",
                values="Triệu VNĐ",
                hole=0.42,
                title=f"Cơ cấu Chi phí theo Nhóm vật liệu (Tổng {cost_now['total_million_vnd']:,.1f} triệu)",
            )
            fig_pie.update_traces(textinfo="percent+label", textposition="outside")
            fig_pie.update_layout(height=360, margin=dict(l=16, r=16, t=44, b=16), showlegend=False)
            st.plotly_chart(fig_pie, width="stretch", key=f"p5_cost_pie_{ver}", config=_PLOTLY_CFG)
        if ch2 is not None and rebar_rows_nz:
            with ch2:
                df_rb = pd.DataFrame(
                    [
                        {
                            "Đường kính": "Ø" + r["key"].replace("rebar_d", ""),
                            "Triệu VNĐ": round(r["Thành tiền (VNĐ)"] / 1e6, 2),
                            "Khối lượng (kg)": r["Khối lượng"],
                            "Đơn giá (đ/kg)": r["Đơn giá (VNĐ)"],
                        }
                        for r in rebar_rows_nz
                    ]
                )
                fig_rb = px.bar(
                    df_rb,
                    x="Đường kính",
                    y="Triệu VNĐ",
                    text="Triệu VNĐ",
                    hover_data=["Khối lượng (kg)", "Đơn giá (đ/kg)"],
                    title="Chi phí Cốt thép chi tiết theo từng Đường kính (triệu VNĐ)",
                )
                fig_rb.update_traces(texttemplate="%{text:,.1f} tr", textposition="outside")
                fig_rb.update_layout(height=360, margin=dict(l=12, r=12, t=44, b=20))
                st.plotly_chart(fig_rb, width="stretch", key=f"p5_cost_rebar_bar_{ver}", config=_PLOTLY_CFG)

    # ==========================================================================
    # PHẦN 3: LƯU & SO SÁNH PHƯƠNG ÁN KẾT CẤU (PA1 vs PA2 vs PA3)
    # ==========================================================================
    st.divider()
    render_zone_header(
        "Lưu & So sánh Phương án Kết cấu (Ví dụ: Móng băng vs Móng cọc • B25 vs B30)",
        "mixed",
        "Lưu phương án hiện tại → quay lại Bước 1/4 đổi giải pháp móng hoặc mác BT (hệ thống tự áp đúng đơn giá mác BT/cỡ cọc đã lưu) → chạy lại BOQ → lưu thêm phương án để đối chiếu",
    )

    def_pa_name = f"PA{len(saved_scenarios) + 1}: {info.soil.foundation_type} • {info.materials.concrete_grade}"
    sc1, sc2, sc3 = st.columns([1.8, 1.1, 0.8], gap="small")
    with sc1:
        pa_name = st.text_input("✍️ Tên phương án cần lưu:", value=def_pa_name, key=f"p5_pa_name_{ver}_{len(saved_scenarios)}", help="Đặt tên ngắn gọn cho phương án kết cấu hiện tại (ví dụ: PA1 - Móng băng B25) để lưu và so sánh chi phí với phương án khác.")
    with sc2:
        st.markdown("<div style='height: 28px;'></div>", unsafe_allow_html=True)
        if st.button("📌 Lưu phương án này", type="primary", width="stretch", key=f"p5_save_pa_{ver}", help='Áp dụng và đồng bộ kết quả: Lưu phương án này.'):
            snap = build_scenario_snapshot(pa_name, info, report, cost_now)
            saved_scenarios.append(snap)
            st.success(f"Đã lưu phương án `{snap['Phương án']}` ({snap['Tổng chi phí (triệu VNĐ)']:,.1f} triệu VNĐ)!")
            st.rerun()
    with sc3:
        st.markdown("<div style='height: 28px;'></div>", unsafe_allow_html=True)
        if saved_scenarios and st.button("🗑️ Xóa danh sách", width="stretch", key=f"p5_clr_pa_{ver}", help='Thực hiện thao tác: Xóa danh sách (kiểm tra lại thông số sau khi thay đổi).'):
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
        st.dataframe(df_cmp, width="stretch", hide_index=True)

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
            st.plotly_chart(fig_cmp, width="stretch", key=f"p5_cmp_bar_{ver}", config=_PLOTLY_CFG)
