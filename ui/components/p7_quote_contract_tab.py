"""Tab 1 của Quản Lý & Nghiệm Thu: Báo giá Công trình (Phần Thô & Phần Hoàn Thiện) + Hợp đồng Thi công Gốc."""

from __future__ import annotations

import re
import hashlib
import json

from typing import Any

import pandas as pd
import streamlit as st

from core.site_management import (
    CONTRACT_TYPE_OPTIONS,
    UNIT_OPTIONS,
    compute_quote_totals,
    generate_default_finishing_quote_items,
    generate_rough_quote_items,
    summarize_site_management,
)
from models.project_model import ProjectInfo
from models.site_management_model import QuoteLineItem, SiteManagementData
from ui.ui_helpers import render_zone_header

_QUOTE_LINK_OPTIONS = [
    ("concrete", "Bê tông kết cấu"),
    ("rebar", "Cốt thép xây dựng"),
    ("pile", "Cọc ép BTCT"),
    ("formwork", "Ván khuôn & Giàn giáo"),
    ("earthwork", "Đào đắp & BT lót"),
    ("brick", "Gạch, Xi măng & Cát đá"),
    ("labor", "Nhân công thi công"),
    ("me", "Vật tư & Thi công M&E"),
    ("finish", "Hoàn thiện chung"),
    ("other", "Khác"),
]
_LINK_KEY_TO_LBL = dict(_QUOTE_LINK_OPTIONS)
_LINK_LBL_TO_KEY = {v: k for k, v in _QUOTE_LINK_OPTIONS}


def _fmt_vnd(v: float) -> str:
    return f"{float(v or 0.0):,.0f} đ"


def _clear_export_cache() -> None:
    st.session_state.pop("_p7_export_cache_sig", None)
    st.session_state.pop("_p7_export_cache_bundle", None)


def _render_quote_section(
    sm: SiteManagementData,
    info: ProjectInfo,
    boq_report: Any,
    pf: dict,
    phase: str,
    ver: int,
) -> None:
    """Hiển thị, chỉnh sửa, thêm/xóa các hạng mục báo giá cho 1 phần (Phần Thô hoặc Phần Hoàn Thiện)."""
    is_rough = phase == "Phần Thô"
    is_linked = pf.get("mode") == "linked" and boq_report is not None
    tag = "tho" if is_rough else "ht"
    phase_items = [(idx, q) for idx, q in enumerate(sm.quote_items) if q.phase == phase]
    phase_sum = sum(q.total_vnd for _, q in phase_items)

    title = (
        f"🏗️ A1. BÁO GIÁ PHẦN THÔ ({len(phase_items)} hạng mục — Tổng: {_fmt_vnd(phase_sum)})"
        if is_rough
        else f"🎨 A2. BÁO GIÁ PHẦN HOÀN THIỆN ({len(phase_items)} hạng mục — Tổng: {_fmt_vnd(phase_sum)})"
    )
    with st.expander(title, expanded=True):
        if is_rough:
            if is_linked:
                st.info(
                    "🔗 **Chế độ Đồng bộ 6 bước:** Khối lượng gốc Phần Thô (Cọc, Đào đất, BT lót, Bê tông, Cốt thép, Ván khuôn) "
                    "được lấy tự động từ **BOQ Bước 5**. Anh có thể áp **Hệ số nhân chung** hoặc chỉnh riêng **Hệ số nhân & Đơn giá** từng hạng mục."
                )
            else:
                st.info(
                    "🏗️ **Chế độ Công trình mới độc lập:** Anh tự nhập trực tiếp khối lượng, hệ số nhân và đơn giá cho các hạng mục Phần Thô "
                    "(hoặc thêm/xóa hạng mục theo thực tế công trình)."
                )
            rc1, rc2, rc3 = st.columns([1.0, 1.1, 1.2], gap="small")
            with rc1:
                rough_fac = float(
                    st.number_input(
                        "Hệ số nhân Phần Thô:",
                        min_value=0.1,
                        max_value=5.0,
                        value=float(sm.quote_rough_factor or 1.0),
                        step=0.05,
                        key=f"p7_q_rfac_{ver}",
                        help="Hệ số nhân áp vào khối lượng Phần Thô (ví dụ 1.05 dự phòng hao hụt / độ phức tạp thi công).",
                    )
                )
                sm.quote_rough_factor = rough_fac
            with rc2:
                st.markdown("<div style='height:1.7rem'></div>", unsafe_allow_html=True)
                if st.button(
                    "⚡ Áp hệ số nhân cho toàn bộ Phần Thô",
                    width="stretch",
                    key=f"p7_q_apply_rfac_{ver}",
                    help="Cập nhật cột Hệ số nhân của tất cả dòng Phần Thô theo giá trị hệ số chung vừa nhập.",
                ):
                    for q in sm.quote_items:
                        if q.phase == "Phần Thô":
                            q.multiplier = rough_fac
                    _clear_export_cache()
                    st.success(f"Đã áp hệ số nhân ×{rough_fac:.2f} cho toàn bộ hạng mục Phần Thô.")
                    st.rerun()
            with rc3:
                st.markdown("<div style='height:1.7rem'></div>", unsafe_allow_html=True)
                btn_lbl = "🔄 Đồng bộ lại KL Phần Thô từ BOQ Bước 5" if is_linked else "🔄 Tạo lại khung mẫu Phần Thô"
                if st.button(
                    btn_lbl,
                    type="primary",
                    width="stretch",
                    key=f"p7_q_sync_rough_{ver}",
                    help="Khởi tạo lại danh sách hạng mục Phần Thô từ BOQ Bước 5 (chế độ 6 bước) hoặc mẫu chuẩn (chế độ độc lập).",
                ):
                    keep_finish = [q for q in sm.quote_items if q.phase != "Phần Thô"]
                    new_rough = generate_rough_quote_items(info, boq_report, pf, default_multiplier=sm.quote_rough_factor)
                    sm.quote_boq_sync_signature = str((getattr(boq_report, "kpi", None) or {}).get("final_sync_signature", "") or "")
                    sm.quote_items = new_rough + keep_finish
                    _clear_export_cache()
                    st.success("Đã cập nhật danh sách báo giá Phần Thô.")
                    st.rerun()
        else:
            if st.button(
                "🔄 Khởi tạo mẫu 7 hạng mục Phần Hoàn Thiện chuẩn nhà phố",
                key=f"p7_q_init_ht_{ver}",
                help="Sinh nhanh bộ hạng mục Hoàn thiện tiêu chuẩn (Chống thấm, Ốp lát, Sơn bả, Thạch cao, Cửa, Đá, M&E) để chỉnh sửa.",
            ):
                keep_rough = [q for q in sm.quote_items if q.phase == "Phần Thô"]
                sm.quote_items = keep_rough + generate_default_finishing_quote_items(pf)
                _clear_export_cache()
                st.success("Đã khởi tạo danh mục mẫu Phần Hoàn Thiện.")
                st.rerun()

        if phase_items:
            st.dataframe(
                pd.DataFrame(
                    [
                        {
                            "Mã": q.line_id,
                            "Nhóm": q.category,
                            "Hạng mục báo giá": q.item_name,
                            "Quy cách / Chủng loại": q.spec_note,
                            "ĐVT": q.unit,
                            "KL gốc": round(q.base_qty, 2),
                            "Hệ số": round(q.multiplier, 2),
                            "KL tính giá": round(q.effective_qty, 2),
                            "Đơn giá (VNĐ)": int(q.unit_price_vnd),
                            "Thành tiền (VNĐ)": int(q.total_vnd),
                            "Nguồn KL": q.source,
                        }
                        for _, q in phase_items
                    ]
                ),
                width="stretch",
                hide_index=True,
            )

            # Chọn dòng để sửa chi tiết + nút Lưu cập nhật rõ ràng
            q_labels = [f"{q.line_id} — {q.item_name} ({_fmt_vnd(q.total_vnd)})" for _, q in phase_items]
            es1, es2 = st.columns([2.4, 0.8], gap="small")
            with es1:
                sel_q_lbl = st.selectbox(
                    f"✍️ Chọn hạng mục {phase} cần chỉnh sửa KL, Hệ số & Đơn giá:",
                    q_labels,
                    key=f"p7_q_sel_{tag}_{ver}",
                    help="Chọn 1 dòng trong bảng báo giá để điều chỉnh khối lượng, hệ số nhân, đơn giá hoặc quy cách vật tư.",
                )
            orig_idx = phase_items[q_labels.index(sel_q_lbl)][0]
            cur_q = sm.quote_items[orig_idx]
            with es2:
                st.markdown("<div style='height:1.7rem'></div>", unsafe_allow_html=True)
                if st.button(
                    "🗑️ Xóa dòng này",
                    width="stretch",
                    key=f"p7_q_del_{tag}_{orig_idx}_{ver}",
                    help="Xóa hạng mục báo giá đang chọn khỏi bảng báo giá.",
                ):
                    sm.quote_items.pop(orig_idx)
                    _clear_export_cache()
                    st.rerun()

            with st.container(border=True):
                e1, e2, e3 = st.columns([1.4, 1.1, 0.8])
                with e1:
                    ed_name = st.text_input(
                        "Tên hạng mục báo giá:",
                        value=cur_q.item_name,
                        key=f"p7_qe_name_{tag}_{orig_idx}_{ver}",
                        help="Tên chi tiết hạng mục hiển thị trên bảng Báo giá gửi Chủ đầu tư.",
                    )
                with e2:
                    ed_spec = st.text_input(
                        "Quy cách / Thương hiệu cam kết:",
                        value=cur_q.spec_note,
                        key=f"p7_qe_spec_{tag}_{orig_idx}_{ver}",
                        help="Ví dụ: Bê tông B25 M300, Thép Hòa Phát CB400-V, Sơn Dulux, Gạch 80×80...",
                    )
                with e3:
                    ed_cat = st.text_input(
                        "Nhóm hạng mục:",
                        value=cur_q.category,
                        key=f"p7_qe_cat_{tag}_{orig_idx}_{ver}",
                        help="Phân nhóm công tác trong bảng báo giá (Móng, Kết cấu BTCT, Xây tô, Ốp lát, M&E...).",
                    )

                e4, e5, e6, e7, e8 = st.columns([0.75, 0.9, 0.75, 1.1, 1.1])
                with e4:
                    u_list = UNIT_OPTIONS if cur_q.unit in UNIT_OPTIONS else [cur_q.unit] + UNIT_OPTIONS
                    ed_unit = st.selectbox(
                        "ĐVT:",
                        u_list,
                        index=u_list.index(cur_q.unit),
                        key=f"p7_qe_unit_{tag}_{orig_idx}_{ver}",
                        help="Đơn vị tính của hạng mục báo giá.",
                    )
                with e5:
                    ed_bqty = float(
                        st.number_input(
                            "Khối lượng gốc:",
                            min_value=0.0,
                            max_value=10_000_000.0,
                            value=float(cur_q.base_qty),
                            step=1.0,
                            key=f"p7_qe_bqty_{tag}_{orig_idx}_{ver}",
                            help="Khối lượng đo bóc gốc (chế độ 6 bước tự lấy từ BOQ Bước 5; vẫn cho phép hiệu chỉnh tay khi cần).",
                        )
                    )
                with e6:
                    ed_mult = float(
                        st.number_input(
                            "Hệ số nhân:",
                            min_value=0.0,
                            max_value=10.0,
                            value=float(cur_q.multiplier),
                            step=0.05,
                            key=f"p7_qe_mult_{tag}_{orig_idx}_{ver}",
                            help="KL tính giá = Khối lượng gốc × Hệ số nhân.",
                        )
                    )
                with e7:
                    ed_price = float(
                        st.number_input(
                            "Đơn giá báo (VNĐ):",
                            min_value=0.0,
                            max_value=1_000_000_000.0,
                            value=float(cur_q.unit_price_vnd),
                            step=10_000.0,
                            key=f"p7_qe_price_{tag}_{orig_idx}_{ver}",
                            help="Đơn giá chào cho Chủ đầu tư (VNĐ / ĐVT).",
                        )
                    )
                with e8:
                    link_lbls = [lbl for _, lbl in _QUOTE_LINK_OPTIONS]
                    cur_lk_lbl = _LINK_KEY_TO_LBL.get(cur_q.boq_link_key, "Khác")
                    ed_lk_lbl = st.selectbox(
                        "Nhóm đối chiếu Thực tế:",
                        link_lbls,
                        index=link_lbls.index(cur_lk_lbl) if cur_lk_lbl in link_lbls else len(link_lbls) - 1,
                        key=f"p7_qe_lk_{tag}_{orig_idx}_{ver}",
                        help="Gắn nhóm đối chiếu để Tab «5. Phân tích & So sánh» tự động tách chênh lệch trượt giá / khối lượng.",
                    )

                sv_c1, sv_c2 = st.columns([1.6, 1.0])
                with sv_c1:
                    preview_tot = round(ed_bqty * ed_mult * ed_price, 0)
                    st.caption(f"🤖 Thành tiền dự kiến sau sửa: **{ed_bqty * ed_mult:,.2f} {ed_unit} × {ed_price:,.0f} đ = {_fmt_vnd(preview_tot)}**")
                with sv_c2:
                    if st.button(
                        f"💾 Lưu cập nhật dòng {cur_q.line_id}",
                        type="primary",
                        width="stretch",
                        key=f"p7_qe_save_{tag}_{orig_idx}_{ver}",
                        help="Ghi nhận thay đổi khối lượng, hệ số nhân & đơn giá vào bảng Báo giá.",
                    ):
                        cur_q.item_name = ed_name.strip() or cur_q.item_name
                        cur_q.spec_note = ed_spec.strip()
                        cur_q.category = ed_cat.strip() or cur_q.category
                        cur_q.unit = ed_unit
                        cur_q.base_qty = ed_bqty
                        cur_q.multiplier = ed_mult
                        cur_q.unit_price_vnd = ed_price
                        cur_q.boq_link_key = _LINK_LBL_TO_KEY.get(ed_lk_lbl, "other")
                        _clear_export_cache()
                        st.success(f"Đã lưu cập nhật hạng mục {cur_q.line_id}.")
                        st.rerun()

        # Thêm dòng hạng mục báo giá mới
        with st.expander(f"➕ Thêm hạng mục mới vào {phase}", expanded=False):
            n1, n2, n3 = st.columns([1.4, 1.0, 0.9])
            with n1:
                n_name = st.text_input(
                    "Tên hạng mục mới:",
                    value="",
                    key=f"p7_qn_name_{tag}_{ver}",
                    help="Nhập tên công tác bổ sung vào bảng báo giá.",
                )
            with n2:
                n_spec = st.text_input(
                    "Quy cách / Chủng loại:",
                    value="",
                    key=f"p7_qn_spec_{tag}_{ver}",
                    help="Vật liệu, thương hiệu hoặc tiêu chuẩn kỹ thuật cam kết.",
                )
            with n3:
                n_cat = st.text_input(
                    "Nhóm công tác:",
                    value="Kết cấu BTCT" if is_rough else "Hoàn thiện",
                    key=f"p7_qn_cat_{tag}_{ver}",
                    help="Nhóm gom loại trong bảng báo giá.",
                )
            n4, n5, n6, n7, n8 = st.columns([0.75, 0.9, 0.75, 1.1, 1.1])
            with n4:
                n_unit = st.selectbox(
                    "ĐVT:",
                    UNIT_OPTIONS,
                    index=UNIT_OPTIONS.index("m²") if "m²" in UNIT_OPTIONS else 0,
                    key=f"p7_qn_unit_{tag}_{ver}",
                    help="Đơn vị tính của hạng mục mới.",
                )
            with n5:
                n_qty = float(
                    st.number_input(
                        "Khối lượng:",
                        min_value=0.0,
                        max_value=10_000_000.0,
                        value=10.0,
                        step=1.0,
                        key=f"p7_qn_qty_{tag}_{ver}",
                        help="Khối lượng dự toán của hạng mục mới.",
                    )
                )
            with n6:
                n_mult = float(
                    st.number_input(
                        "Hệ số:",
                        min_value=0.0,
                        max_value=10.0,
                        value=float(sm.quote_rough_factor if is_rough else 1.0),
                        step=0.05,
                        key=f"p7_qn_mult_{tag}_{ver}",
                        help="Hệ số nhân áp dụng cho khối lượng hạng mục mới.",
                    )
                )
            with n7:
                n_price = float(
                    st.number_input(
                        "Đơn giá (VNĐ):",
                        min_value=0.0,
                        max_value=1_000_000_000.0,
                        value=250_000.0,
                        step=10_000.0,
                        key=f"p7_qn_price_{tag}_{ver}",
                        help="Đơn giá chào Chủ đầu tư (VNĐ/ĐVT).",
                    )
                )
            with n8:
                link_lbls = [lbl for _, lbl in _QUOTE_LINK_OPTIONS]
                def_lk = "Hoàn thiện chung" if not is_rough else "Khác"
                n_lk_lbl = st.selectbox(
                    "Nhóm đối chiếu:",
                    link_lbls,
                    index=link_lbls.index(def_lk),
                    key=f"p7_qn_lk_{tag}_{ver}",
                    help="Chọn nhóm tương ứng để đối chiếu tự động với chi phí thực tế tại Tab 5.",
                )
            if st.button(
                f"➕ Thêm hạng mục vào {phase}",
                type="primary",
                key=f"p7_qn_add_{tag}_{ver}",
                help="Lưu hạng mục mới vào bảng Báo giá công trình.",
            ):
                if n_name.strip():
                    prefix = "THO" if is_rough else "HT"
                    sm.quote_items.append(
                        QuoteLineItem(
                            line_id=f"{prefix}-{len(phase_items) + 1:02d}",
                            phase=phase,
                            category=n_cat.strip() or phase,
                            item_name=n_name.strip(),
                            spec_note=n_spec.strip(),
                            unit=n_unit,
                            base_qty=n_qty,
                            multiplier=n_mult,
                            unit_price_vnd=n_price,
                            source="Tự nhập",
                            boq_link_key=_LINK_LBL_TO_KEY.get(n_lk_lbl, "other"),
                        )
                    )
                    _clear_export_cache()
                    st.success(f"Đã thêm hạng mục «{n_name.strip()}» vào {phase}.")
                    st.rerun()


def render_quote_and_contract_tab(info: ProjectInfo, boq_report: Any, ver: int) -> None:
    """Tab 1: Báo giá chuẩn (Phần Thô + Phần Hoàn Thiện) & Hợp đồng Thi công Gốc (NĐ 37/2015, TT 02/2023)."""
    sm: SiteManagementData = info.site_management
    ct = sm.contract
    summ = summarize_site_management(info, boq_report=boq_report)
    pf = summ["profile"]
    qt = compute_quote_totals(sm, total_floor_area_m2=float(pf.get("total_floor_area_m2", 0.0) or 0.0))

    render_zone_header(
        "📋 Phần A — Bảng Báo Giá Thi Công Công Trình (Phần Thô & Phần Hoàn Thiện)",
        "input",
        "Lập báo giá chi tiết 2 phần Thô & Hoàn thiện gửi Chủ đầu tư; chế độ sau 6 bước tự đồng bộ khối lượng Phần Thô từ BOQ Bước 5 kèm hệ số nhân.",
    )

    q1, q2, q3, q4 = st.columns(4)
    q1.metric("🏗️ Báo giá Phần Thô", _fmt_vnd(qt["rough_total_vnd"]), f"{len([x for x in sm.quote_items if x.phase == 'Phần Thô'])} hạng mục")
    q2.metric("🎨 Báo giá Hoàn Thiện", _fmt_vnd(qt["finish_total_vnd"]), f"{len([x for x in sm.quote_items if x.phase != 'Phần Thô'])} hạng mục")
    q3.metric("💰 Tổng Báo Giá (sau VAT/CK)", _fmt_vnd(qt["grand_total_vnd"]), f"VAT: {_fmt_vnd(qt['vat_vnd'])}")
    q4.metric("📐 Đơn giá BQ / m² sàn", _fmt_vnd(qt["unit_price_per_m2_vnd"]), f"Sàn: {pf['total_floor_area_m2']:.1f} m²")

    _boq_sig_now = str((getattr(boq_report, "kpi", None) or {}).get("final_sync_signature", "") or "")
    if (
        pf.get("mode") == "linked"
        and boq_report is not None
        and _boq_sig_now
        and sm.quote_boq_sync_signature
        and sm.quote_boq_sync_signature != _boq_sig_now
    ):
        st.warning(
            f"⚠️ **Khối lượng BOQ Bước 5 vừa thay đổi** (Mã đồng bộ mới `{_boq_sig_now}` khác với Báo giá đang lưu `{sm.quote_boq_sync_signature}`). "
            "Bấm nút **🔄 Làm mới từ BOQ Bước 5** trong bảng Phần Thô bên dưới để cập nhật Báo giá khớp 100% với Phương án gom nhóm mới nhất."
        )
    _render_quote_section(sm, info, boq_report, pf, "Phần Thô", ver)
    _render_quote_section(sm, info, boq_report, pf, "Phần Hoàn Thiện", ver)

    with st.container(border=True):
        s1, s2, s3 = st.columns([0.9, 1.1, 1.3], gap="medium")
        with s1:
            sm.quote_vat_pct = float(
                st.number_input(
                    "Thuế VAT báo giá (%):",
                    min_value=0.0,
                    max_value=20.0,
                    value=float(sm.quote_vat_pct or 0.0),
                    step=1.0,
                    key=f"p7_q_vat_{ver}",
                    help="Thuế suất VAT áp lên tổng báo giá (để 0% nếu báo giá đã bao gồm thuế hoặc hợp đồng khoán trọn gói không tách thuế).",
                )
            )
        with s2:
            sm.quote_discount_vnd = float(
                st.number_input(
                    "Chiết khấu / Giảm giá (VNĐ):",
                    min_value=0.0,
                    max_value=50_000_000_000.0,
                    value=float(sm.quote_discount_vnd or 0.0),
                    step=5_000_000.0,
                    key=f"p7_q_disc_{ver}",
                    help="Khoản giảm trừ thương mại hoặc ưu đãi cho Chủ đầu tư trước khi cộng VAT.",
                )
            )
        qt_now = compute_quote_totals(sm, total_floor_area_m2=float(pf.get("total_floor_area_m2", 0.0) or 0.0))
        with s3:
            st.markdown("<div style='height:1.7rem'></div>", unsafe_allow_html=True)
            if st.button(
                f"🔗 Đồng bộ Tổng Báo giá ({qt_now['grand_total_vnd'] / 1e6:,.1f} tr) → Giá trị Hợp đồng gốc",
                type="primary",
                width="stretch",
                key=f"p7_q_sync_to_ct_{ver}",
                help="Ghi trực tiếp Tổng Báo giá sau VAT/Chiết khấu sang trường Giá trị Hợp đồng gốc bên dưới và cập nhật lại tiền phải thu theo % các đợt.",
            ):
                ct.original_value_vnd = float(qt_now["grand_total_vnd"])
                ct.vat_included = sm.quote_vat_pct > 0.0
                approved_add = sum(a.signed_amount_vnd for a in sm.addenda if a.status == "Đã duyệt")
                rev_ct = max(0.0, ct.original_value_vnd + approved_add)
                for m in sm.payment_milestones:
                    m.amount_due_vnd = round(rev_ct * float(m.pct_contract) / 100.0, 0)
                _clear_export_cache()
                st.success(f"Đã đồng bộ Giá trị Hợp đồng gốc = {_fmt_vnd(ct.original_value_vnd)} và cập nhật lại lịch thanh toán.")
                st.rerun()

    st.divider()
    render_zone_header(
        "📜 Phần B — Thông Tin Hợp Đồng Thi Công Gốc & Điều Khoản Bảo Hành (NĐ 37/2015 • TT 02/2023 • Điều 28 NĐ 06/2021)",
        "input",
        "Điền đầy đủ thông tin Bên A – Bên B, giá trị hợp đồng, tiến độ và điều khoản bảo hành rồi nhấn «Lưu Thông tin Hợp đồng».",
    )

    with st.container(border=True):
        c1, c2, c3, c4 = st.columns(4)
        with c1:
            ed_ct_no = st.text_input(
                "Số Hợp đồng:",
                value=ct.contract_no,
                key=f"p7_ct_no_{ver}",
                help="Số hiệu hợp đồng thi công xây dựng ký giữa Chủ đầu tư (Bên A) và Nhà thầu (Bên B).",
            )
        with c2:
            ed_sign_dt = st.text_input(
                "Ngày ký (YYYY-MM-DD):",
                value=ct.sign_date,
                key=f"p7_ct_dt_{ver}",
                help="Ngày ký kết hợp đồng xây dựng.",
            )
        with c3:
            ct_idx = CONTRACT_TYPE_OPTIONS.index(ct.contract_type) if ct.contract_type in CONTRACT_TYPE_OPTIONS else 0
            ed_ct_type = st.selectbox(
                "Hình thức Hợp đồng (TT 02/2023):",
                CONTRACT_TYPE_OPTIONS,
                index=ct_idx,
                key=f"p7_ct_type_{ver}",
                help="Hình thức giá hợp đồng thi công theo Nghị định 37/2015 & TT 02/2023/TT-BXD.",
            )
        with c4:
            ed_ct_val = float(
                st.number_input(
                    "Giá trị Hợp đồng gốc (VNĐ):",
                    min_value=0.0,
                    max_value=500_000_000_000.0,
                    value=float(ct.original_value_vnd),
                    step=10_000_000.0,
                    key=f"p7_ct_val_{ver}",
                    help="Tổng giá trị hợp đồng gốc trước phụ lục phát sinh (VNĐ).",
                )
            )

        c5, c6, c7, c8, c9 = st.columns([0.9, 0.8, 0.8, 0.8, 0.9])
        with c5:
            ed_start = st.text_input(
                "Ngày khởi công:",
                value=ct.start_date,
                key=f"p7_ct_start_{ver}",
                help="Ngày khởi công chính thức ghi trên lệnh khởi công / hợp đồng (YYYY-MM-DD).",
            )
        with c6:
            ed_dur = int(
                st.number_input(
                    "Tiến độ (ngày):",
                    min_value=15,
                    max_value=1000,
                    value=int(ct.duration_days),
                    step=5,
                    key=f"p7_ct_dur_{ver}",
                    help="Tổng thời gian thi công cam kết trong hợp đồng (ngày lịch).",
                )
            )
        with c7:
            ed_adv = float(
                st.number_input(
                    "Tạm ứng (%):",
                    min_value=0.0,
                    max_value=50.0,
                    value=float(ct.advance_pct),
                    step=5.0,
                    key=f"p7_ct_adv_{ver}",
                    help="Tỷ lệ tạm ứng khi ký hợp đồng (thông thường 10%–20%, không vượt 50% theo NĐ 37/2015).",
                )
            )
        with c8:
            ed_ret = float(
                st.number_input(
                    "Giữ bảo hành (%):",
                    min_value=0.0,
                    max_value=10.0,
                    value=float(ct.retention_pct),
                    step=1.0,
                    key=f"p7_ct_ret_{ver}",
                    help="Mức tiền giữ lại bảo hành công trình (thông thường 3%–5% theo NĐ 06/2021 Điều 28).",
                )
            )
        with c9:
            ed_war = int(
                st.number_input(
                    f"Bảo hành (≥{pf['min_warranty_months']}th):",
                    min_value=6,
                    max_value=120,
                    value=max(6, min(120, int(ct.warranty_months))),
                    step=6,
                    key=f"p7_ct_war_{ver}",
                    help=f"Điều 28 NĐ 06/2021: tối thiểu {pf['min_warranty_months']} tháng cho công trình {pf['building_grade']}.",
                )
            )

        p1, p2, p3 = st.columns([1.2, 1.0, 0.8])
        with p1:
            ed_pa = st.text_input(
                "Bên A — Chủ đầu tư:",
                value=ct.party_a_name or pf["client_name"],
                key=f"p7_ct_pa_{ver}",
                help="Họ tên hoặc đơn vị Chủ đầu tư ký hợp đồng.",
            )
        with p2:
            ed_parep = st.text_input(
                "Đại diện Bên A:",
                value=ct.party_a_rep or pf["client_name"],
                key=f"p7_ct_parep_{ver}",
                help="Người đại diện ký hợp đồng và hồ sơ thanh toán của Bên A.",
            )
        with p3:
            ed_paid = st.text_input(
                "CCCD / MST Bên A:",
                value=ct.party_a_id,
                key=f"p7_ct_paid_{ver}",
                help="Số căn cước công dân hoặc mã số thuế của Chủ đầu tư.",
            )

        pa_a1, pa_a2 = st.columns([1.6, 1.0])
        with pa_a1:
            ed_pa_addr = st.text_input(
                "Địa chỉ Bên A (Chủ đầu tư):",
                value=getattr(ct, "party_a_address", "") or pf["address"],
                key=f"p7_ct_pa_addr_{ver}",
                help="Địa chỉ thường trú / liên hệ của Chủ đầu tư ghi tại Điều 1 Hợp đồng thi công.",
            )
        with pa_a2:
            ed_pa_phone = st.text_input(
                "SĐT Bên A:",
                value=getattr(ct, "party_a_phone", ""),
                key=f"p7_ct_pa_phone_{ver}",
                help="Số điện thoại liên hệ chính thức của Chủ đầu tư.",
            )

        q1c, q2c, q3c = st.columns([1.2, 1.0, 0.8])
        with q1c:
            ed_pb = st.text_input(
                "Bên B — Nhà thầu thi công:",
                value=ct.party_b_name,
                key=f"p7_ct_pb_{ver}",
                help="Tên pháp nhân nhà thầu thi công xây dựng.",
            )
        with q2c:
            ed_pbrep = st.text_input(
                "Đại diện Bên B:",
                value=ct.party_b_rep,
                key=f"p7_ct_pbrep_{ver}",
                help="Người đại diện pháp luật ký hợp đồng của nhà thầu.",
            )
        with q3c:
            ed_pbtax = st.text_input(
                "Mã số thuế Bên B:",
                value=ct.party_b_tax_id,
                key=f"p7_ct_pbtax_{ver}",
                help="Mã số thuế doanh nghiệp của nhà thầu thi công.",
            )

        pb_a1, pb_a2 = st.columns([1.6, 1.0])
        with pb_a1:
            ed_pb_addr = st.text_input(
                "Địa chỉ trụ sở Bên B (Nhà thầu):",
                value=getattr(ct, "party_b_address", "") or pf["location"],
                key=f"p7_ct_pb_addr_{ver}",
                help="Địa chỉ trụ sở đăng ký kinh doanh của Nhà thầu ghi tại Điều 1 Hợp đồng thi công.",
            )
        with pb_a2:
            ed_pb_phone = st.text_input(
                "SĐT Bên B:",
                value=getattr(ct, "party_b_phone", ""),
                key=f"p7_ct_pb_phone_{ver}",
                help="Số điện thoại liên hệ chính thức của Nhà thầu thi công.",
            )

        t1, t2, t3 = st.columns([1.2, 0.8, 0.8])
        with t1:
            ed_bank = st.text_input(
                "Tài khoản ngân hàng thanh toán:",
                value=ct.bank_account_note,
                key=f"p7_ct_bank_{ver}",
                help="Số tài khoản, ngân hàng và tên chủ tài khoản nhận thanh toán theo hợp đồng.",
            )
        with t2:
            ed_war_st = int(
                st.number_input(
                    "Bảo hành kết cấu (tháng):",
                    min_value=12,
                    max_value=120,
                    value=int(ct.warranty_structure_months),
                    step=12,
                    key=f"p7_ct_war_st_{ver}",
                    help="Thời hạn nhà thầu cam kết bảo hành riêng cho phần kết cấu chịu lực (thường 60 tháng = 5 năm).",
                )
            )
        with t3:
            st.markdown("<div style='height:1.7rem'></div>", unsafe_allow_html=True)
            ed_vat = st.checkbox(
                "Giá HĐ đã gồm VAT",
                value=bool(ct.vat_included),
                key=f"p7_ct_vat_{ver}",
                help="Đánh dấu nếu giá trị hợp đồng đã bao gồm thuế giá trị gia tăng (VAT).",
            )
        ed_terms = st.text_input(
            "Điều khoản bổ sung / Ghi chú pháp lý:",
            value=ct.special_terms,
            key=f"p7_ct_terms_{ver}",
            help="Các thỏa thuận riêng về phạt chậm tiến độ, thay đổi chủng loại vật tư, điều chỉnh giá...",
        )

        _q_sub_now = sum(q.total_vnd for q in (sm.quote_items or []))
        _q_after_disc = max(0.0, _q_sub_now - max(0.0, float(sm.quote_discount_vnd or 0.0)))
        _q_grand_now = round(_q_after_disc * (1.0 + max(0.0, float(sm.quote_vat_pct or 0.0)) / 100.0), 0)
        if sm.quote_items and abs(float(ct.original_value_vnd or 0.0) - _q_grand_now) >= 1000.0:
            _m_col1, _m_col2 = st.columns([2.2, 1.0], gap="small")
            with _m_col1:
                st.warning(
                    f"⚠️ **Lệch tiền giữa Hợp đồng (Điều 4.1) và Phụ lục 01 Báo giá:** "
                    f"HĐ gốc = **{_fmt_vnd(ct.original_value_vnd)} đ** vs Tổng Báo giá = **{_fmt_vnd(_q_grand_now)} đ** "
                    f"(chênh {ct.original_value_vnd - _q_grand_now:+,.0f} đ)."
                )
            with _m_col2:
                st.markdown("<div style='height:0.25rem'></div>", unsafe_allow_html=True)
                if st.button(
                    "🔄 Đồng bộ Giá HĐ = Báo giá",
                    width="stretch",
                    key=f"p7_ct_sync_val_quote_{ver}",
                    help="Cập nhật ngay Giá trị Hợp đồng gốc bằng đúng Tổng cộng Bảng Báo giá để Điều 4.1 khớp 100% với Phụ lục 01.",
                ):
                    ct.original_value_vnd = float(_q_grand_now)
                    st.session_state.pop(f"p7_ct_val_{ver}", None)
                    _clear_export_cache()
                    st.rerun()

        if ed_war < int(pf["min_warranty_months"]):
            st.warning(
                f"⚠️ Thời hạn bảo hành đang nhập ({ed_war} tháng) thấp hơn mức tối thiểu {pf['min_warranty_months']} tháng "
                f"theo Điều 28 NĐ 06/2021/NĐ-CP cho {pf['building_grade']}."
            )

        if st.button(
            "💾 Lưu Thông tin Hợp đồng Gốc",
            type="primary",
            width="stretch",
            key=f"p7_ct_save_btn_{ver}",
            help="Lưu toàn bộ thông tin hợp đồng gốc vào hồ sơ dự án và làm mới dữ liệu xuất Word/Excel.",
        ):
            ct.contract_no = ed_ct_no
            ct.sign_date = ed_sign_dt
            ct.contract_type = ed_ct_type
            ct.original_value_vnd = ed_ct_val
            ct.start_date = ed_start
            ct.duration_days = ed_dur
            ct.advance_pct = ed_adv
            ct.retention_pct = ed_ret
            ct.warranty_months = ed_war
            ct.party_a_name = ed_pa
            ct.party_a_rep = ed_parep
            ct.party_a_id = ed_paid
            ct.party_a_address = ed_pa_addr
            ct.party_a_phone = ed_pa_phone
            ct.party_b_name = ed_pb
            ct.party_b_rep = ed_pbrep
            ct.party_b_tax_id = ed_pbtax
            ct.party_b_address = ed_pb_addr
            ct.party_b_phone = ed_pb_phone
            ct.bank_account_note = ed_bank
            ct.warranty_structure_months = ed_war_st
            ct.vat_included = ed_vat
            ct.special_terms = ed_terms
            _clear_export_cache()
            st.success(f"✅ Đã lưu thông tin Hợp đồng {ct.contract_no} (Giá trị gốc: {_fmt_vnd(ct.original_value_vnd)}).")
            st.rerun()

        from exporters.site_contract_word_exporter import export_construction_contract_word_bytes

        _ct_q_sig = hashlib.md5(
            json.dumps({"sm": sm.to_dict(), "pf": pf}, sort_keys=True, ensure_ascii=False, default=str).encode("utf-8")
        ).hexdigest()
        if (
            st.session_state.get("_p7_ct_word_quick_sig") == _ct_q_sig
            and st.session_state.get("_p7_ct_word_quick_bytes") is not None
        ):
            _ct_word_quick = st.session_state["_p7_ct_word_quick_bytes"]
        else:
            _ct_word_quick = export_construction_contract_word_bytes(info, boq_report=boq_report)
            st.session_state["_p7_ct_word_quick_sig"] = _ct_q_sig
            st.session_state["_p7_ct_word_quick_bytes"] = _ct_word_quick
        st.download_button(
            "📄 Xuất Hợp đồng Thi công Nhà phố chuẩn TCVN (.docx — 14 Điều khoản + Phụ lục Báo giá)",
            data=_ct_word_quick,
            file_name=f"HopDongThiCong_ChuanTCVN_{re.sub(r'[\\/:*?"<>|\s]+', '_', str(ct.contract_no or 'HD').strip()).strip('_') or 'HD'}.docx",
            mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            width="stretch",
            key=f"p7_ct_dl_word_quick_{ver}",
            help="Xuất bản Hợp đồng Thi công Xây dựng Nhà phố hoàn chỉnh (14 điều khoản chuẩn NĐ 37/2015, NĐ 50/2021, TT 02/2023 & hệ TCVN 5574/4453/9361/9377) kèm Phụ lục Báo giá để in ký đóng dấu.",
        )
