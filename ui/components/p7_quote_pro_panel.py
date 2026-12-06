"""Giao diện Phần A — Bảng Báo Giá Thi Công Chuyên Nghiệp (Xây mới & Sửa chữa Cải tạo, tách VT/NC/Máy, Định mức & Báo giá theo m²)."""

from __future__ import annotations

from typing import Any, Dict, List

import pandas as pd
import streamlit as st

from core.quote_norms_engine import (
    CONSTRUCTION_NORM_CATALOG,
    NORM_BY_CODE,
    QUOTE_PACKAGE_PRESETS,
    QUOTE_PRICING_METHODS,
    QUOTE_PROJECT_TYPES,
    SITE_CONDITION_PRESETS,
    analyze_quote_resource_norms,
    build_quote_item_from_norm,
    compute_detailed_quote_breakdown,
    compute_m2_quote_summary,
    generate_default_m2_area_items,
    generate_detailed_new_build_finishing_items,
    generate_detailed_new_build_rough_items,
    generate_renovation_quote_items,
)
from models.project_model import ProjectInfo
from models.site_management_model import QuoteAreaItem, QuoteLineItem, SiteManagementData
from ui.ui_helpers import render_zone_header

UNIT_OPTIONS: List[str] = ["m²", "m³", "kg", "md", "lỗ", "tầng", "phòng", "bộ", "cái", "trọn gói", "chuyến", "tấn"]

_LINK_OPTIONS = [
    ("concrete", "Bê tông kết cấu"),
    ("rebar", "Cốt thép kết cấu"),
    ("pile", "Cọc ép / Móng"),
    ("formwork", "Ván khuôn & Chống"),
    ("earthwork", "Đất / Phá dỡ / Xà bần"),
    ("brick", "Xây tô & Cán nền"),
    ("finish", "Hoàn thiện chung"),
    ("me", "Điện nước (M&E)"),
    ("labor", "Nhân công tổng hợp"),
    ("other", "Khác"),
]
_LINK_KEY_TO_LBL = dict(_LINK_OPTIONS)
_LINK_LBL_TO_KEY = {lbl: k for k, lbl in _LINK_OPTIONS}


def _fmt_vnd(v: float) -> str:
    return f"{float(v or 0.0):,.0f} đ"


def _clear_export_cache() -> None:
    for k in list(st.session_state.keys()):
        if k.startswith("_p7_exp_") or k.startswith("_sb_proj_bytes"):
            st.session_state.pop(k, None)


def _phase_prefix(phase: str) -> str:
    if phase == "Phá dỡ & Chuẩn bị":
        return "PD"
    if phase == "Gia cố & Cải tạo":
        return "CT"
    if phase == "Phần Thô":
        return "THO"
    return "HT"


def _phase_icon(phase: str) -> str:
    if phase == "Phá dỡ & Chuẩn bị":
        return "🔨"
    if phase == "Gia cố & Cải tạo":
        return "🛠️"
    if phase == "Phần Thô":
        return "🏗️"
    return "🎨"


def _render_phase_table_and_editor(
    sm: SiteManagementData,
    info: ProjectInfo,
    boq_report: Any,
    pf: Dict[str, Any],
    phase: str,
    tag: str,
    ver: int,
) -> None:
    """Hiển thị 1 giai đoạn báo giá (tách VT/NC/Máy + Định mức), cho phép sửa chi tiết & thêm công tác từ thư viện định mức."""
    is_rough = phase == "Phần Thô"
    is_linked = pf.get("mode") == "linked" and boq_report is not None
    phase_items = [(idx, q) for idx, q in enumerate(sm.quote_items) if q.phase == phase]

    sum_mat = sum(q.material_total_vnd for _, q in phase_items)
    sum_lab = sum(q.labor_total_vnd for _, q in phase_items)
    sum_mac = sum(q.machine_total_vnd for _, q in phase_items)
    sum_tot = sum(q.total_vnd for _, q in phase_items)

    hdr = f"{_phase_icon(phase)} {phase.upper()} — {len(phase_items)} hạng mục | Tổng: {_fmt_vnd(sum_tot)}"
    with st.expander(hdr, expanded=True):
        if is_rough:
            rc1, rc2, rc3 = st.columns([1.0, 1.15, 1.25], gap="small")
            with rc1:
                rfac = float(
                    st.number_input(
                        "Hệ số nhân KL Phần Thô:",
                        min_value=0.1,
                        max_value=5.0,
                        value=float(sm.quote_rough_factor or 1.0),
                        step=0.05,
                        key=f"p7_q_rfac_{ver}",
                        help="Hệ số nhân áp dụng cho khối lượng Phần Thô (ví dụ 1.05 dự phòng hao hụt thi công).",
                    )
                )
                sm.quote_rough_factor = rfac
            with rc2:
                st.markdown("<div style='height:1.7rem'></div>", unsafe_allow_html=True)
                if st.button(
                    "⚡ Áp hệ số cho toàn bộ Phần Thô",
                    width="stretch",
                    key=f"p7_q_apply_rfac_{ver}",
                    help="Cập nhật cột Hệ số nhân của tất cả dòng Phần Thô theo giá trị hệ số chung vừa chọn.",
                ):
                    for q in sm.quote_items:
                        if q.phase == "Phần Thô":
                            q.multiplier = rfac
                    _clear_export_cache()
                    st.success(f"Đã áp hệ số ×{rfac:.2f} cho toàn bộ Phần Thô.")
                    st.rerun()
            with rc3:
                st.markdown("<div style='height:1.7rem'></div>", unsafe_allow_html=True)
                sync_lbl = "🔄 Đồng bộ KL Phần Thô từ BOQ Bước 5" if is_linked else "🔄 Khởi tạo lại 12 mục Phần Thô chuẩn ĐM"
                if st.button(
                    sync_lbl,
                    type="primary",
                    width="stretch",
                    key=f"p7_q_sync_rough_{ver}",
                    help="Tạo mới danh sách hạng mục Phần Thô tách Vật tư/Nhân công/Máy từ BOQ Bước 5 (nếu có) hoặc định mức chuẩn.",
                ):
                    others = [q for q in sm.quote_items if q.phase != "Phần Thô"]
                    new_r = generate_detailed_new_build_rough_items(info, boq_report, pf, default_multiplier=sm.quote_rough_factor)
                    sm.quote_boq_sync_signature = str((getattr(boq_report, "kpi", None) or {}).get("final_sync_signature", "") or "")
                    sm.quote_items = new_r + others
                    _clear_export_cache()
                    st.success("Đã cập nhật danh sách Phần Thô chuẩn định mức.")
                    st.rerun()

        if phase_items:
            st.caption(
                f"📊 Cơ cấu **{phase}**: Vật tư **{_fmt_vnd(sum_mat)}** • Nhân công **{_fmt_vnd(sum_lab)}** • "
                f"Máy/Phụ trợ **{_fmt_vnd(sum_mac)}** • **Tổng: {_fmt_vnd(sum_tot)}**"
            )
            df_rows = [
                {
                    "Mã": q.line_id,
                    "Mã ĐM": q.norm_code or "—",
                    "Nhóm": q.category,
                    "Hạng mục công tác": q.item_name,
                    "Định mức thi công": q.norm_summary or q.spec_note or "—",
                    "ĐVT": q.unit,
                    "KL tính giá": round(q.effective_qty, 2),
                    "ĐG Vật tư": int(q.material_unit_price_vnd),
                    "ĐG Nhân công": int(q.labor_unit_price_vnd),
                    "ĐG Máy": int(q.machine_unit_price_vnd),
                    "Tổng ĐG": int(q.effective_unit_price_vnd),
                    "TT Vật tư": int(q.material_total_vnd),
                    "TT Nhân công": int(q.labor_total_vnd),
                    "Thành tiền (đ)": int(q.total_vnd),
                }
                for _, q in phase_items
            ]
            st.dataframe(pd.DataFrame(df_rows), width="stretch", hide_index=True)

            q_labels = [f"{q.line_id} ({q.norm_code or 'Tự nhập'}) — {q.item_name} [{_fmt_vnd(q.total_vnd)}]" for _, q in phase_items]
            es1, es2 = st.columns([2.6, 0.8], gap="small")
            with es1:
                sel_lbl = st.selectbox(
                    f"✍️ Chọn hạng mục {phase} để sửa KL, Định mức & Đơn giá tách VT/NC/Máy:",
                    q_labels,
                    key=f"p7_qp_sel_{tag}_{ver}",
                    help="Chọn 1 dòng trong bảng để điều chỉnh khối lượng, hệ số nhân, đơn giá vật tư, nhân công, máy và mô tả định mức.",
                )
            orig_idx = phase_items[q_labels.index(sel_lbl)][0]
            cur_q = sm.quote_items[orig_idx]
            with es2:
                st.markdown("<div style='height:1.7rem'></div>", unsafe_allow_html=True)
                if st.button(
                    "🗑️ Xóa dòng này",
                    width="stretch",
                    key=f"p7_qp_del_{tag}_{orig_idx}_{ver}",
                    help="Xóa hạng mục đang chọn khỏi bảng báo giá.",
                ):
                    sm.quote_items.pop(orig_idx)
                    _clear_export_cache()
                    st.rerun()

            with st.container(border=True):
                e1, e2, e3 = st.columns([1.45, 1.05, 0.8])
                with e1:
                    ed_name = st.text_input(
                        "Tên hạng mục báo giá:",
                        value=cur_q.item_name,
                        key=f"p7_qpe_name_{tag}_{orig_idx}_{ver}",
                        help="Tên công tác hiển thị trên bảng Báo giá gửi Chủ đầu tư.",
                    )
                with e2:
                    ed_spec = st.text_input(
                        "Quy cách / Chủng loại cam kết:",
                        value=cur_q.spec_note,
                        key=f"p7_qpe_spec_{tag}_{orig_idx}_{ver}",
                        help="Ví dụ: Gạch Tuynel 4 lỗ, BT B25, Thép Hòa Phát, Sơn Dulux...",
                    )
                with e3:
                    ed_cat = st.text_input(
                        "Nhóm công tác:",
                        value=cur_q.category,
                        key=f"p7_qpe_cat_{tag}_{orig_idx}_{ver}",
                        help="Phân nhóm hiển thị trên bảng báo giá.",
                    )

                d1, d2, d3, d4, d5 = st.columns([0.65, 0.85, 0.7, 0.9, 1.35])
                with d1:
                    u_list = UNIT_OPTIONS if cur_q.unit in UNIT_OPTIONS else [cur_q.unit] + UNIT_OPTIONS
                    ed_unit = st.selectbox(
                        "ĐVT:",
                        u_list,
                        index=u_list.index(cur_q.unit),
                        key=f"p7_qpe_unit_{tag}_{orig_idx}_{ver}",
                        help="Đơn vị tính của hạng mục.",
                    )
                with d2:
                    ed_bqty = float(
                        st.number_input(
                            "KL gốc:",
                            min_value=0.0,
                            max_value=10_000_000.0,
                            value=float(cur_q.base_qty),
                            step=1.0,
                            key=f"p7_qpe_bqty_{tag}_{orig_idx}_{ver}",
                            help="Khối lượng đo bóc gốc (chế độ 6 bước tự lấy từ BOQ Bước 5).",
                        )
                    )
                with d3:
                    ed_mult = float(
                        st.number_input(
                            "Hệ số:",
                            min_value=0.0,
                            max_value=10.0,
                            value=float(cur_q.multiplier),
                            step=0.05,
                            key=f"p7_qpe_mult_{tag}_{orig_idx}_{ver}",
                            help="Khối lượng tính giá = KL gốc × Hệ số.",
                        )
                    )
                with d4:
                    ed_ncode = st.text_input(
                        "Mã định mức:",
                        value=cur_q.norm_code,
                        key=f"p7_qpe_ncode_{tag}_{orig_idx}_{ver}",
                        help="Mã định mức TT 12/2021 hoặc mã nội bộ cải tạo (VD: AE.22213, SC.07) để tự tổng hợp hao phí vật tư & công thợ.",
                    )
                with d5:
                    ed_nsum = st.text_input(
                        "Mô tả định mức hao phí:",
                        value=cur_q.norm_summary,
                        key=f"p7_qpe_nsum_{tag}_{orig_idx}_{ver}",
                        help="Tóm tắt định mức vật tư & ngày công trên 1 ĐVT công tác.",
                    )

                p1, p2, p3, p4 = st.columns([1.0, 1.0, 0.9, 1.1])
                with p1:
                    ed_mat_p = float(
                        st.number_input(
                            "ĐG Vật tư (VNĐ):",
                            min_value=0.0,
                            max_value=1_000_000_000.0,
                            value=float(cur_q.material_unit_price_vnd),
                            step=5_000.0,
                            key=f"p7_qpe_matp_{tag}_{orig_idx}_{ver}",
                            help="Đơn giá phần vật tư chính & vật tư phụ trên 1 ĐVT (để 0 nếu là hạng mục chỉ có nhân công/máy).",
                        )
                    )
                with p2:
                    ed_lab_p = float(
                        st.number_input(
                            "ĐG Nhân công (VNĐ):",
                            min_value=0.0,
                            max_value=1_000_000_000.0,
                            value=float(cur_q.labor_unit_price_vnd),
                            step=5_000.0,
                            key=f"p7_qpe_labp_{tag}_{orig_idx}_{ver}",
                            help="Đơn giá phần nhân công thi công trực tiếp trên 1 ĐVT.",
                        )
                    )
                with p3:
                    ed_mac_p = float(
                        st.number_input(
                            "ĐG Máy/Phụ trợ (VNĐ):",
                            min_value=0.0,
                            max_value=1_000_000_000.0,
                            value=float(cur_q.machine_unit_price_vnd),
                            step=5_000.0,
                            key=f"p7_qpe_macp_{tag}_{orig_idx}_{ver}",
                            help="Đơn giá ca máy thi công, bơm bê tông, vận chuyển xà bần, giàn giáo...",
                        )
                    )
                with p4:
                    link_lbls = [lbl for _, lbl in _LINK_OPTIONS]
                    cur_lk_lbl = _LINK_KEY_TO_LBL.get(cur_q.boq_link_key, "Khác")
                    ed_lk_lbl = st.selectbox(
                        "Nhóm đối chiếu Tab 5:",
                        link_lbls,
                        index=link_lbls.index(cur_lk_lbl) if cur_lk_lbl in link_lbls else len(link_lbls) - 1,
                        key=f"p7_qpe_lk_{tag}_{orig_idx}_{ver}",
                        help="Liên kết với Tab Phân tích & So sánh thực tế thi công.",
                    )

                comp_unit = ed_mat_p + ed_lab_p + ed_mac_p
                eff_unit = comp_unit if comp_unit > 0 else float(cur_q.unit_price_vnd)
                eff_qty = round(ed_bqty * ed_mult, 3)
                sv1, sv2 = st.columns([1.8, 0.9])
                with sv1:
                    st.caption(
                        f"🤖 Tổng ĐG = **{_fmt_vnd(eff_unit)}** (VT {_fmt_vnd(ed_mat_p)} + NC {_fmt_vnd(ed_lab_p)} + Máy {_fmt_vnd(ed_mac_p)}) "
                        f"× **{eff_qty:,.2f} {ed_unit}** = **{_fmt_vnd(eff_qty * eff_unit)}**"
                    )
                with sv2:
                    if st.button(
                        f"💾 Lưu dòng {cur_q.line_id}",
                        type="primary",
                        width="stretch",
                        key=f"p7_qpe_save_{tag}_{orig_idx}_{ver}",
                        help="Ghi nhận các thay đổi về khối lượng, định mức và đơn giá tách vào bảng Báo giá.",
                    ):
                        cur_q.item_name = ed_name.strip() or cur_q.item_name
                        cur_q.spec_note = ed_spec.strip()
                        cur_q.category = ed_cat.strip() or cur_q.category
                        cur_q.unit = ed_unit
                        cur_q.base_qty = ed_bqty
                        cur_q.multiplier = ed_mult
                        cur_q.norm_code = ed_ncode.strip()
                        cur_q.norm_summary = ed_nsum.strip()
                        cur_q.material_unit_price_vnd = ed_mat_p
                        cur_q.labor_unit_price_vnd = ed_lab_p
                        cur_q.machine_unit_price_vnd = ed_mac_p
                        cur_q.sync_unit_price_from_components(force=True)
                        cur_q.boq_link_key = _LINK_LBL_TO_KEY.get(ed_lk_lbl, "other")
                        _clear_export_cache()
                        st.success(f"Đã cập nhật dòng {cur_q.line_id}.")
                        st.rerun()

        # Form thêm mới từ Thư viện Định mức hoặc tự nhập
        with st.expander(f"➕ Thêm hạng mục vào {phase} (Chọn nhanh từ Thư viện Định mức hoặc Tự nhập)", expanded=False):
            norm_choices = ["— Tự nhập công tác mới hoàn toàn —"] + [
                f"{n['norm_code']} | [{n['category']}] {n['item_name']} ({n['unit']})"
                for n in CONSTRUCTION_NORM_CATALOG
            ]
            chosen_norm_lbl = st.selectbox(
                "📚 Chọn nhanh từ Thư viện 36 Định mức chuẩn (tự điền sẵn VT / NC / Máy):",
                norm_choices,
                key=f"p7_qpn_lib_{tag}_{ver}",
                help="Chọn một công tác có sẵn trong thư viện định mức để tự điền sẵn đơn giá tách Vật tư, Nhân công, Máy và mô tả định mức.",
            )
            chosen_code = ""
            if chosen_norm_lbl != norm_choices[0]:
                chosen_code = chosen_norm_lbl.split("|", 1)[0].strip()
            preset = NORM_BY_CODE.get(chosen_code)

            if preset is not None:
                st.caption(
                    f"📌 **Định mức `{preset['norm_code']}`:** {preset['norm_summary']} | "
                    f"VT: **{_fmt_vnd(preset['material_unit_price_vnd'])}** • NC: **{_fmt_vnd(preset['labor_unit_price_vnd'])}** • "
                    f"Máy: **{_fmt_vnd(preset['machine_unit_price_vnd'])}** / {preset['unit']}"
                )
                q_col1, q_col2, q_col3 = st.columns([1.0, 0.9, 1.1])
                with q_col1:
                    lib_qty = float(
                        st.number_input(
                            f"Khối lượng ({preset['unit']}):",
                            min_value=0.0,
                            max_value=10_000_000.0,
                            value=20.0,
                            step=1.0,
                            key=f"p7_qpn_libqty_{tag}_{ver}",
                            help="Nhập khối lượng dự toán cho công tác vừa chọn từ thư viện định mức.",
                        )
                    )
                with q_col2:
                    lib_mult = float(
                        st.number_input(
                            "Hệ số nhân:",
                            min_value=0.0,
                            max_value=10.0,
                            value=float(sm.quote_rough_factor if is_rough else 1.0),
                            step=0.05,
                            key=f"p7_qpn_libmult_{tag}_{ver}",
                            help="Hệ số nhân áp dụng cho khối lượng công tác mới.",
                        )
                    )
                with q_col3:
                    st.markdown("<div style='height:1.7rem'></div>", unsafe_allow_html=True)
                    if st.button(
                        f"➕ Thêm công tác {chosen_code} vào {phase}",
                        type="primary",
                        width="stretch",
                        key=f"p7_qpn_libadd_{tag}_{ver}",
                        help="Thêm công tác theo định mức đã chọn vào bảng báo giá.",
                    ):
                        pref = _phase_prefix(phase)
                        new_item = build_quote_item_from_norm(
                            chosen_code,
                            base_qty=lib_qty,
                            multiplier=lib_mult,
                            line_id=f"{pref}-{len(phase_items) + 1:02d}",
                            source="Định mức chuẩn",
                            phase_override=phase,
                        )
                        sm.quote_items.append(new_item)
                        _clear_export_cache()
                        st.success(f"Đã thêm `{new_item.line_id}` ({chosen_code}) vào {phase}.")
                        st.rerun()
            else:
                n1, n2, n3 = st.columns([1.4, 1.0, 0.9])
                with n1:
                    n_name = st.text_input(
                        "Tên hạng mục mới:",
                        value="",
                        key=f"p7_qpn_name_{tag}_{ver}",
                        help="Nhập tên công tác bổ sung vào bảng báo giá.",
                    )
                with n2:
                    n_spec = st.text_input(
                        "Quy cách / Định mức:",
                        value="",
                        key=f"p7_qpn_spec_{tag}_{ver}",
                        help="Chủng loại vật tư hoặc định mức thi công áp dụng.",
                    )
                with n3:
                    n_cat = st.text_input(
                        "Nhóm công tác:",
                        value=phase,
                        key=f"p7_qpn_cat_{tag}_{ver}",
                        help="Tên nhóm công tác trong bảng báo giá.",
                    )
                n4, n5, n6, n7, n8 = st.columns([0.7, 0.85, 1.0, 1.0, 0.9])
                with n4:
                    n_unit = st.selectbox(
                        "ĐVT:",
                        UNIT_OPTIONS,
                        index=0,
                        key=f"p7_qpn_unit_{tag}_{ver}",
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
                            key=f"p7_qpn_qty_{tag}_{ver}",
                            help="Khối lượng dự toán của hạng mục mới.",
                        )
                    )
                with n6:
                    n_matp = float(
                        st.number_input(
                            "ĐG Vật tư (đ):",
                            min_value=0.0,
                            max_value=1_000_000_000.0,
                            value=150_000.0,
                            step=10_000.0,
                            key=f"p7_qpn_matp_{tag}_{ver}",
                            help="Đơn giá vật tư cho hạng mục mới.",
                        )
                    )
                with n7:
                    n_labp = float(
                        st.number_input(
                            "ĐG Nhân công (đ):",
                            min_value=0.0,
                            max_value=1_000_000_000.0,
                            value=100_000.0,
                            step=10_000.0,
                            key=f"p7_qpn_labp_{tag}_{ver}",
                            help="Đơn giá nhân công cho hạng mục mới.",
                        )
                    )
                with n8:
                    n_macp = float(
                        st.number_input(
                            "ĐG Máy (đ):",
                            min_value=0.0,
                            max_value=1_000_000_000.0,
                            value=0.0,
                            step=10_000.0,
                            key=f"p7_qpn_macp_{tag}_{ver}",
                            help="Đơn giá máy thi công/phụ trợ (nếu có).",
                        )
                    )
                if st.button(
                    f"➕ Thêm hạng mục tự nhập vào {phase}",
                    type="primary",
                    key=f"p7_qpn_add_{tag}_{ver}",
                    help="Lưu hạng mục tự nhập vào bảng báo giá.",
                ):
                    if n_name.strip():
                        pref = _phase_prefix(phase)
                        sm.quote_items.append(
                            QuoteLineItem(
                                line_id=f"{pref}-{len(phase_items) + 1:02d}",
                                phase=phase,
                                category=n_cat.strip() or phase,
                                item_name=n_name.strip(),
                                spec_note=n_spec.strip(),
                                norm_summary=n_spec.strip(),
                                unit=n_unit,
                                base_qty=n_qty,
                                multiplier=1.0,
                                material_unit_price_vnd=n_matp,
                                labor_unit_price_vnd=n_labp,
                                machine_unit_price_vnd=n_macp,
                                source="Tự nhập",
                                boq_link_key="finish" if phase == "Phần Hoàn Thiện" else "other",
                            )
                        )
                        _clear_export_cache()
                        st.success(f"Đã thêm «{n_name.strip()}» vào {phase}.")
                        st.rerun()


def _render_m2_pricing_tab(
    sm: SiteManagementData,
    info: ProjectInfo,
    pf: Dict[str, Any],
    bd: Dict[str, Any],
    ver: int,
) -> None:
    """Tab A2: Báo giá theo m² xây dựng quy đổi (5 gói thi công + đối chiếu trực tiếp với BOQ chi tiết)."""
    if not sm.quote_area_items:
        sm.quote_area_items = generate_default_m2_area_items(info, pf)

    pkg_keys = list(QUOTE_PACKAGE_PRESETS.keys())
    cur_pkg = sm.quote_package_tier if sm.quote_package_tier in pkg_keys else "Trọn gói — Mức Khá"

    with st.container(border=True):
        m1, m2, m3 = st.columns([1.4, 1.0, 0.9], gap="small")
        with m1:
            sel_pkg = st.selectbox(
                "📦 Chọn Gói thi công theo m²:",
                pkg_keys,
                index=pkg_keys.index(cur_pkg),
                key=f"p7_m2_pkg_{ver}",
                help="Chọn gói báo giá theo m² phổ biến (Nhân công / Phần thô + NC hoàn thiện / Trọn gói Phổ thông – Khá – Cao cấp).",
            )
            if sel_pkg != sm.quote_package_tier:
                sm.quote_package_tier = sel_pkg
                sm.quote_m2_unit_price_vnd = float(QUOTE_PACKAGE_PRESETS[sel_pkg]["unit_price_vnd"])
                _clear_export_cache()
                st.rerun()
        with m2:
            new_up = float(
                st.number_input(
                    "Đơn giá theo m² (VNĐ/m²):",
                    min_value=0.0,
                    max_value=50_000_000.0,
                    value=float(sm.quote_m2_unit_price_vnd or 6_500_000.0),
                    step=50_000.0,
                    key=f"p7_m2_up_{ver}",
                    help="Đơn giá nhận thầu trên 1 m² diện tích xây dựng quy đổi (có thể điều chỉnh theo thị trường từng khu vực).",
                )
            )
            if abs(new_up - float(sm.quote_m2_unit_price_vnd or 0.0)) > 1.0:
                sm.quote_m2_unit_price_vnd = new_up
                _clear_export_cache()
        with m3:
            st.markdown("<div style='height:1.7rem'></div>", unsafe_allow_html=True)
            if st.button(
                "🔄 Tính lại DT từ Bước 1",
                width="stretch",
                key=f"p7_m2_reset_{ver}",
                help="Tự động sinh lại bảng quy đổi diện tích móng, hầm, các tầng, ban công và mái từ thông số lưới trục công trình.",
            ):
                sm.quote_area_items = generate_default_m2_area_items(info, pf)
                _clear_export_cache()
                st.success("Đã đồng bộ lại bảng quy đổi diện tích từ hồ sơ công trình.")
                st.rerun()

        pkg_info = QUOTE_PACKAGE_PRESETS.get(sm.quote_package_tier, {})
        if pkg_info:
            st.info(
                f"📌 **Phạm vi gói `{sm.quote_package_tier}`:** {pkg_info['scope_note']}\n\n"
                f"🧱 **Vật tư tham chiếu:** {pkg_info['specs']}"
            )

    m2_s = compute_m2_quote_summary(sm)
    st.dataframe(
        pd.DataFrame(
            [
                {
                    "Mã": a.area_id,
                    "Hạng mục diện tích": a.part_name,
                    "Dài (m)": round(a.length_m, 2) if a.length_m > 0 else "—",
                    "Rộng (m)": round(a.width_m, 2) if a.width_m > 0 else "—",
                    "DT thực (m²)": round(a.base_area_m2, 2),
                    "Hệ số (%)": f"{a.coeff_pct:.0f}%",
                    "DT quy đổi (m²)": round(a.converted_area_m2, 2),
                    "Thành tiền trước HSĐK (đ)": int(round(a.converted_area_m2 * m2_s["unit_price_vnd"], 0)),
                    "Ghi chú": a.note,
                }
                for a in sm.quote_area_items
            ]
        ),
        width="stretch",
        hide_index=True,
    )

    k1, k2, k3, k4 = st.columns(4)
    k1.metric("📐 Tổng DT thực", f"{m2_s['total_raw_area_m2']:,.1f} m²")
    k2.metric("📏 Tổng DT quy đổi", f"{m2_s['total_converted_area_m2']:,.1f} m²", f"× {_fmt_vnd(m2_s['unit_price_vnd'])}/m²")
    k3.metric("💰 Tổng Báo giá theo m²", _fmt_vnd(m2_s["grand_total_vnd"]), f"HS điều kiện: ×{m2_s['condition_factor']:.2f}")
    diff_v = bd["boq_grand_total_vnd"] - m2_s["grand_total_vnd"]
    diff_p = (diff_v * 100.0 / m2_s["grand_total_vnd"]) if m2_s["grand_total_vnd"] > 0 else 0.0
    k4.metric("⚖️ Chênh lệch BOQ vs m²", f"{diff_v / 1e6:+,.1f} tr", f"{diff_p:+.1f}% so với giá m²")

    if diff_p > 8.0:
        st.warning(
            f"⚠️ **Cảnh báo biên lợi nhuận:** Dự toán chi tiết BOQ đang cao hơn Báo giá theo m² **{diff_p:+.1f}%** "
            f"({diff_v / 1e6:+,.1f} triệu đ). Nếu ký trọn gói theo m², nhà thầu nên rà soát lại đơn giá/m² hoặc phạm vi vật tư hoàn thiện."
        )
    elif diff_p < -8.0:
        st.success(
            f"✅ **Biên an toàn tốt:** Báo giá theo m² đang cao hơn Dự toán chi tiết BOQ **{abs(diff_p):.1f}%** "
            f"({abs(diff_v) / 1e6:,.1f} triệu đ dự phòng)."
        )

    # Sửa / Xóa 1 dòng diện tích
    if sm.quote_area_items:
        a_lbls = [f"{a.area_id} — {a.part_name} ({a.base_area_m2:.1f} m² × {a.coeff_pct:.0f}% = {a.converted_area_m2:.1f} m²)" for a in sm.quote_area_items]
        as1, as2 = st.columns([2.6, 0.8], gap="small")
        with as1:
            sel_a = st.selectbox(
                "✍️ Chọn dòng diện tích để chỉnh sửa hệ số % hoặc diện tích thực:",
                a_lbls,
                key=f"p7_m2_sel_{ver}",
                help="Chọn 1 hạng mục trong bảng quy đổi diện tích (Móng, Hầm, Tầng, Ban công, Mái...) để chỉnh sửa.",
            )
        a_idx = a_lbls.index(sel_a)
        cur_a = sm.quote_area_items[a_idx]
        with as2:
            st.markdown("<div style='height:1.7rem'></div>", unsafe_allow_html=True)
            if st.button(
                "🗑️ Xóa dòng DT",
                width="stretch",
                key=f"p7_m2_del_{a_idx}_{ver}",
                help="Xóa dòng diện tích đang chọn khỏi bảng quy đổi m².",
            ):
                sm.quote_area_items.pop(a_idx)
                _clear_export_cache()
                st.rerun()

        with st.container(border=True):
            ae1, ae2, ae3, ae4 = st.columns([1.4, 0.85, 0.8, 1.3])
            with ae1:
                ed_aname = st.text_input("Hạng mục:", value=cur_a.part_name, key=f"p7_m2e_n_{a_idx}_{ver}", help="Tên bộ phận công trình quy đổi diện tích.")
            with ae2:
                ed_araw = float(st.number_input("DT thực (m²):", min_value=0.0, max_value=100_000.0, value=float(cur_a.base_area_m2), step=1.0, key=f"p7_m2e_r_{a_idx}_{ver}", help="Diện tích sàn thực tế trước khi nhân hệ số quy đổi."))
            with ae3:
                ed_acoeff = float(st.number_input("Hệ số (%):", min_value=0.0, max_value=300.0, value=float(cur_a.coeff_pct), step=5.0, key=f"p7_m2e_c_{a_idx}_{ver}", help="Hệ số quy đổi chuẩn: Móng đơn 35%, Móng băng 50%, Hầm 150–200%, Sàn 100%, Ban công 70%, Mái BTCT 50%, Mái tôn 30%."))
            with ae4:
                ed_anote = st.text_input("Ghi chú:", value=cur_a.note, key=f"p7_m2e_nt_{a_idx}_{ver}", help="Ghi chú căn cứ hệ số quy đổi gửi Chủ đầu tư.")
            if st.button(
                f"💾 Lưu dòng diện tích {cur_a.area_id}",
                type="primary",
                key=f"p7_m2e_sv_{a_idx}_{ver}",
                help="Lưu thay đổi vào bảng quy đổi diện tích theo m².",
            ):
                cur_a.part_name = ed_aname.strip() or cur_a.part_name
                cur_a.raw_area_m2 = ed_araw
                cur_a.coeff_pct = ed_acoeff
                cur_a.note = ed_anote.strip()
                _clear_export_cache()
                st.rerun()

    with st.expander("➕ Thêm hạng mục quy đổi diện tích mới (Sân trước, Giàn lam, Ô thông tầng, Mái ngói...)", expanded=False):
        na1, na2, na3, na4 = st.columns([1.4, 0.85, 0.8, 1.3])
        with na1:
            na_name = st.text_input("Tên hạng mục mới:", value="Sân trước & hàng rào", key=f"p7_m2n_n_{ver}", help="Ví dụ: Sân trước (50%), Sân thượng có giàn lam (65%), Mái ngói kèo thép (70%)...")
        with na2:
            na_raw = float(st.number_input("DT thực (m²):", min_value=0.0, max_value=100_000.0, value=15.0, step=1.0, key=f"p7_m2n_r_{ver}", help="Diện tích đo đạc thực tế (m²)."))
        with na3:
            na_coeff = float(st.number_input("Hệ số (%):", min_value=0.0, max_value=300.0, value=50.0, step=5.0, key=f"p7_m2n_c_{ver}", help="Hệ số quy đổi diện tích tính tiền (%)."))
        with na4:
            na_note = st.text_input("Ghi chú:", value="Tính 50% diện tích sân có đổ nền & lát gạch", key=f"p7_m2n_nt_{ver}", help="Ghi chú minh bạch cho Chủ đầu tư.")
        if st.button("➕ Thêm vào bảng m²", type="primary", key=f"p7_m2n_add_{ver}", help="Thêm hạng mục diện tích mới vào bảng báo giá theo m²."):
            if na_name.strip():
                sm.quote_area_items.append(
                    QuoteAreaItem(
                        area_id=f"DT-{len(sm.quote_area_items) + 1:02d}",
                        part_name=na_name.strip(),
                        raw_area_m2=na_raw,
                        coeff_pct=na_coeff,
                        note=na_note.strip(),
                    )
                )
                _clear_export_cache()
                st.rerun()


def _render_resource_norms_tab(sm: SiteManagementData, ver: int) -> None:
    """Tab A3: Tổng hợp Định mức Vật tư, Ngày công & Ca máy toàn công trình (Nội bộ nhà thầu)."""
    res_rows = analyze_quote_resource_norms(sm)
    n_total = len(sm.quote_items or [])
    n_norm = sum(1 for q in (sm.quote_items or []) if q.norm_code and q.norm_code in NORM_BY_CODE)
    tot_days = sum(float(r["Tổng hao phí"]) for r in res_rows if r["Nhóm hao phí"] == "Nhân công")
    n_mats = sum(1 for r in res_rows if r["Nhóm hao phí"] == "Vật tư")

    c1, c2, c3 = st.columns(3)
    c1.metric("📋 Hạng mục gắn định mức", f"{n_norm} / {n_total} mục", "Tự động phân tích hao phí")
    c2.metric("🧱 Chủng loại vật tư tổng hợp", f"{n_mats} loại", "Dự trù đặt hàng & kiểm soát giá vốn")
    c3.metric("👷 Tổng ngày công dự kiến", f"{tot_days:,.1f} công", f"≈ {tot_days / 26.0:.1f} tháng-người")

    if res_rows:
        st.dataframe(pd.DataFrame(res_rows), width="stretch", hide_index=True)
    else:
        st.info("Chưa có hạng mục nào gắn mã định mức chuẩn. Hãy khởi tạo mẫu chuẩn hoặc thêm công tác từ Thư viện Định mức ở Tab A1.")

    with st.expander(f"📚 Tra cứu Thư viện {len(CONSTRUCTION_NORM_CATALOG)} Định mức thi công chuẩn (Xây mới & Sửa chữa Cải tạo)", expanded=False):
        flt = st.radio(
            "Lọc thư viện định mức:",
            ["Tất cả", "Xây mới & Dùng chung", "Chuyên biệt Sửa chữa – Cải tạo"],
            horizontal=True,
            key=f"p7_norm_flt_{ver}",
            help="Lọc nhanh bộ định mức áp dụng cho nhà phố xây mới hoặc công trình sửa chữa cải tạo.",
        )
        cat_rows = []
        for n in CONSTRUCTION_NORM_CATALOG:
            if flt == "Xây mới & Dùng chung" and n["work_type"] == "renovation":
                continue
            if flt == "Chuyên biệt Sửa chữa – Cải tạo" and n["work_type"] != "renovation":
                continue
            tot_u = n["material_unit_price_vnd"] + n["labor_unit_price_vnd"] + n["machine_unit_price_vnd"]
            cat_rows.append(
                {
                    "Mã ĐM": n["norm_code"],
                    "Giai đoạn": n["phase"],
                    "Nhóm": n["category"],
                    "Tên công tác": n["item_name"],
                    "ĐVT": n["unit"],
                    "Định mức hao phí": n["norm_summary"],
                    "ĐG Vật tư": int(n["material_unit_price_vnd"]),
                    "ĐG Nhân công": int(n["labor_unit_price_vnd"]),
                    "ĐG Máy": int(n["machine_unit_price_vnd"]),
                    "Tổng ĐG (đ)": int(tot_u),
                }
            )
        st.dataframe(pd.DataFrame(cat_rows), width="stretch", hide_index=True)


def render_professional_quote_panel(
    info: ProjectInfo,
    boq_report: Any,
    pf: Dict[str, Any],
    ver: int,
) -> None:
    """Hiển thị toàn bộ Phần A — Bảng Báo Giá Thi Công Chuyên Nghiệp (Xây mới & Cải tạo, Chi tiết & Theo m²)."""
    sm: SiteManagementData = info.site_management
    ct = sm.contract

    render_zone_header(
        "📋 Phần A — Bảng Báo Giá Thi Công Chuyên Nghiệp (Xây mới & Sửa chữa – Cải tạo)",
        "input",
        "Tách bạch Đơn giá Vật tư / Nhân công / Máy • Tích hợp 36 Định mức thi công (TT 12/2021) • Song song Báo giá Chi tiết BOQ & Báo giá theo m² xây dựng.",
    )

    # 1. Thanh Cấu hình loại công trình, phương thức chốt giá & điều kiện thi công
    with st.container(border=True):
        cfg1, cfg2, cfg3 = st.columns([1.05, 1.25, 1.3], gap="small")
        with cfg1:
            pt_idx = QUOTE_PROJECT_TYPES.index(sm.quote_project_type) if sm.quote_project_type in QUOTE_PROJECT_TYPES else 0
            new_pt = st.selectbox(
                "🏗️ Loại hình công trình:",
                QUOTE_PROJECT_TYPES,
                index=pt_idx,
                key=f"p7_q_ptype_{ver}",
                help="Chọn Xây mới nhà phố hoặc Sửa chữa – Cải tạo để nạp đúng bộ đầu việc, định mức và giai đoạn thi công.",
            )
            if new_pt != sm.quote_project_type:
                sm.quote_project_type = new_pt
                _clear_export_cache()
        with cfg2:
            pm_idx = QUOTE_PRICING_METHODS.index(sm.quote_pricing_method) if sm.quote_pricing_method in QUOTE_PRICING_METHODS else 0
            new_pm = st.selectbox(
                "🧮 Phương thức chốt giá gửi CĐT:",
                QUOTE_PRICING_METHODS,
                index=pm_idx,
                key=f"p7_q_pmethod_{ver}",
                help="Chọn phương thức chính để lấy Tổng Báo Giá đồng bộ sang Hợp đồng (vẫn luôn hiển thị song song cả 2 để đối chiếu).",
            )
            if new_pm != sm.quote_pricing_method:
                sm.quote_pricing_method = new_pm
                _clear_export_cache()
        with cfg3:
            cond_keys = list(SITE_CONDITION_PRESETS.keys())
            c_idx = cond_keys.index(sm.quote_condition_label) if sm.quote_condition_label in cond_keys else 0
            new_clbl = st.selectbox(
                "🚚 Điều kiện mặt bằng / thi công:",
                cond_keys,
                index=c_idx,
                key=f"p7_q_clbl_{ver}",
                help="Hệ số điều chỉnh cho nhà hẻm nhỏ trung chuyển vật tư hoặc thi công sửa chữa cuốn chiếu / ngoài giờ.",
            )
            if new_clbl != sm.quote_condition_label:
                sm.quote_condition_label = new_clbl
                sm.quote_condition_factor = float(SITE_CONDITION_PRESETS[new_clbl])
                _clear_export_cache()

        act1, act2, act3 = st.columns([0.85, 1.4, 1.35], gap="small")
        with act1:
            new_cfac = float(
                st.number_input(
                    "Hệ số ĐK thi công:",
                    min_value=0.5,
                    max_value=2.5,
                    value=float(sm.quote_condition_factor or 1.0),
                    step=0.02,
                    key=f"p7_q_cfac_{ver}",
                    help="1.00 = đường lớn bình thường; 1.06–1.12 = hẻm nhỏ; 1.15–1.25 = cải tạo phức tạp / ngoài giờ.",
                )
            )
            if abs(new_cfac - float(sm.quote_condition_factor or 1.0)) > 1e-4:
                sm.quote_condition_factor = new_cfac
                _clear_export_cache()
        with act2:
            st.markdown("<div style='height:1.7rem'></div>", unsafe_allow_html=True)
            if st.button(
                "🏗️ Khởi tạo trọn bộ Báo giá Xây mới (24 mục ĐM)",
                width="stretch",
                type="primary" if sm.quote_project_type == QUOTE_PROJECT_TYPES[0] else "secondary",
                key=f"p7_q_init_newbuild_{ver}",
                help="Tạo trọn bộ Báo giá Xây mới nhà phố (Phần Thô lấy từ BOQ Bước 5 nếu có + 12 hạng mục Hoàn thiện tách Vật tư/Nhân công/Máy + Bảng m²).",
            ):
                sm.quote_project_type = QUOTE_PROJECT_TYPES[0]
                sm.quote_items = generate_detailed_new_build_rough_items(
                    info, boq_report, pf, default_multiplier=sm.quote_rough_factor
                ) + generate_detailed_new_build_finishing_items(pf)
                sm.quote_area_items = generate_default_m2_area_items(info, pf)
                sm.quote_boq_sync_signature = str((getattr(boq_report, "kpi", None) or {}).get("final_sync_signature", "") or "")
                _clear_export_cache()
                st.success(f"Đã khởi tạo trọn bộ {len(sm.quote_items)} hạng mục Báo giá Xây mới chuẩn định mức.")
                st.rerun()
        with act3:
            st.markdown("<div style='height:1.7rem'></div>", unsafe_allow_html=True)
            if st.button(
                "🛠️ Khởi tạo trọn bộ Sửa chữa – Cải tạo (20 mục ĐM)",
                width="stretch",
                type="primary" if sm.quote_project_type == QUOTE_PROJECT_TYPES[1] else "secondary",
                key=f"p7_q_init_reno_{ver}",
                help="Tạo bộ Báo giá chuyên biệt cho công trình Sửa chữa – Cải tạo (Phá dỡ, Xà bần, Khoan cấy thép, Sàn giả, Chống thấm ngược, M&E & Sơn sửa).",
            ):
                sm.quote_project_type = QUOTE_PROJECT_TYPES[1]
                sm.quote_pricing_method = QUOTE_PRICING_METHODS[0]
                sm.quote_items = generate_renovation_quote_items(pf, default_multiplier=sm.quote_rough_factor)
                if sm.quote_condition_factor < 1.05:
                    sm.quote_condition_label = "Cải tạo cuốn chiếu / nhà đang ở / thi công ngoài giờ"
                    sm.quote_condition_factor = 1.12
                _clear_export_cache()
                st.success(f"Đã khởi tạo trọn bộ {len(sm.quote_items)} hạng mục Báo giá Sửa chữa – Cải tạo.")
                st.rerun()

    # 2. KPI Tổng quan tách Vật tư / Nhân công / Máy & Phương thức hiệu lực
    bd = compute_detailed_quote_breakdown(sm, total_floor_area_m2=float(pf.get("total_floor_area_m2", 0.0) or 0.0))
    dir_sub = max(1.0, float(bd["direct_subtotal_vnd"] or 1.0))
    mat_pct = bd["material_total_vnd"] * 100.0 / dir_sub
    lab_mac_vnd = bd["labor_total_vnd"] + bd["machine_total_vnd"]
    lab_mac_pct = lab_mac_vnd * 100.0 / dir_sub

    k1, k2, k3, k4 = st.columns(4)
    k1.metric(
        "💰 Tổng Báo Giá hiệu lực",
        _fmt_vnd(bd["grand_total_vnd"]),
        f"{'Theo m²' if sm.quote_pricing_method == QUOTE_PRICING_METHODS[1] else 'BOQ chi tiết'} • VAT {_fmt_vnd(bd['vat_vnd'])}",
    )
    k2.metric("🧱 Tổng Vật tư (BOQ)", _fmt_vnd(bd["material_total_vnd"]), f"{mat_pct:.1f}% chi phí trực tiếp")
    k3.metric("👷 Tổng Nhân công & Máy", _fmt_vnd(lab_mac_vnd), f"NC {_fmt_vnd(bd['labor_total_vnd'])} ({lab_mac_pct:.1f}%)")
    k4.metric("📐 Đơn giá BQ / m²", _fmt_vnd(bd["unit_price_per_m2_vnd"]), f"Sàn: {pf['total_floor_area_m2']:.1f} m²")

    _boq_sig_now = str((getattr(boq_report, "kpi", None) or {}).get("final_sync_signature", "") or "")
    if (
        pf.get("mode") == "linked"
        and boq_report is not None
        and _boq_sig_now
        and sm.quote_boq_sync_signature
        and sm.quote_boq_sync_signature != _boq_sig_now
    ):
        st.warning(
            f"⚠️ **Khối lượng BOQ Bước 5 vừa thay đổi** (Mã mới `{_boq_sig_now}` ≠ `{sm.quote_boq_sync_signature}`). "
            "Bấm nút **🔄 Đồng bộ KL Phần Thô từ BOQ Bước 5** trong Tab A1 để cập nhật khớp 100%."
        )

    # 3. 3 Tab chuyên sâu của Bảng Báo giá
    t_boq, t_m2, t_norm = st.tabs(
        [
            "📋 A1. Báo giá Chi tiết (Tách VT / NC / Máy & Định mức)",
            "📐 A2. Báo giá theo m² xây dựng & Đối chiếu BOQ",
            "🧱 A3. Tổng hợp Định mức Vật tư & Ngày công (Nội bộ)",
        ]
    )

    with t_boq:
        if sm.quote_project_type == QUOTE_PROJECT_TYPES[1]:
            ordered_phases = ["Phá dỡ & Chuẩn bị", "Gia cố & Cải tạo", "Phần Hoàn Thiện"]
            if any(q.phase == "Phần Thô" for q in sm.quote_items):
                ordered_phases.insert(1, "Phần Thô")
        else:
            ordered_phases = ["Phần Thô", "Phần Hoàn Thiện"]
            for extra_ph in ("Phá dỡ & Chuẩn bị", "Gia cố & Cải tạo"):
                if any(q.phase == extra_ph for q in sm.quote_items):
                    ordered_phases.append(extra_ph)

        for idx_p, ph in enumerate(ordered_phases):
            _render_phase_table_and_editor(sm, info, boq_report, pf, ph, tag=f"ph{idx_p}", ver=ver)

    with t_m2:
        _render_m2_pricing_tab(sm, info, pf, bd, ver)

    with t_norm:
        _render_resource_norms_tab(sm, ver)

    # 4. Thanh Chốt Chi phí chung, Dự phòng, Chiết khấu, VAT & Đồng bộ sang Hợp đồng gốc
    with st.container(border=True):
        st.markdown("##### 🧾 Tổng hợp Chi phí gián tiếp, Chiết khấu, VAT & Chốt Giá trị Hợp đồng")
        f1, f2, f3, f4 = st.columns(4, gap="small")
        with f1:
            sm.quote_overhead_pct = float(
                st.number_input(
                    "Chi phí chung & Quản lý (%):",
                    min_value=0.0,
                    max_value=30.0,
                    value=float(sm.quote_overhead_pct or 0.0),
                    step=0.5,
                    key=f"p7_q_ov_{ver}",
                    help="Chi phí quản lý công trường, chỉ huy trưởng, bảo hiểm, điện nước tạm (thường 3%–8% trên dự toán chi tiết).",
                )
            )
        with f2:
            sm.quote_contingency_pct = float(
                st.number_input(
                    "Dự phòng phát sinh (%):",
                    min_value=0.0,
                    max_value=30.0,
                    value=float(sm.quote_contingency_pct or 0.0),
                    step=0.5,
                    key=f"p7_q_cont_{ver}",
                    help="Dự phòng trượt giá / phát sinh kỹ thuật (công trình cải tạo khuyến nghị 5%–10%).",
                )
            )
        with f3:
            sm.quote_discount_vnd = float(
                st.number_input(
                    "Chiết khấu / Giảm giá (VNĐ):",
                    min_value=0.0,
                    max_value=50_000_000_000.0,
                    value=float(sm.quote_discount_vnd or 0.0),
                    step=5_000_000.0,
                    key=f"p7_q_disc_{ver}",
                    help="Khoản giảm trừ thương mại cho Chủ đầu tư trước khi tính VAT.",
                )
            )
        with f4:
            sm.quote_vat_pct = float(
                st.number_input(
                    "Thuế VAT (%):",
                    min_value=0.0,
                    max_value=20.0,
                    value=float(sm.quote_vat_pct or 0.0),
                    step=1.0,
                    key=f"p7_q_vat_{ver}",
                    help="Thuế suất GTGT áp lên tổng báo giá (0% nếu hợp đồng khoán dân dụng không xuất hóa đơn tách riêng).",
                )
            )

        bd_now = compute_detailed_quote_breakdown(sm, total_floor_area_m2=float(pf.get("total_floor_area_m2", 0.0) or 0.0))
        sum_c1, sum_c2 = st.columns([1.5, 1.1], gap="medium")
        with sum_c1:
            if sm.quote_pricing_method == QUOTE_PRICING_METHODS[1]:
                ms = bd_now["m2_summary"]
                st.caption(
                    f"📐 **Đang chốt theo m² ({ms['package_tier']}):** {ms['total_converted_area_m2']:,.1f} m² × {_fmt_vnd(ms['unit_price_vnd'])} "
                    f"+ HSĐK {_fmt_vnd(ms['condition_extra_vnd'])} − CK {_fmt_vnd(ms['discount_vnd'])} + VAT {_fmt_vnd(ms['vat_vnd'])} "
                    f"= **{_fmt_vnd(ms['grand_total_vnd'])}**"
                )
            else:
                st.caption(
                    f"📋 **Đang chốt theo BOQ Chi tiết:** Trực tiếp {_fmt_vnd(bd_now['direct_subtotal_vnd'])} "
                    f"+ HSĐK {_fmt_vnd(bd_now['condition_extra_vnd'])} + CP chung {_fmt_vnd(bd_now['overhead_vnd'])} "
                    f"+ Dự phòng {_fmt_vnd(bd_now['contingency_vnd'])} − CK {_fmt_vnd(bd_now['discount_vnd'])} "
                    f"+ VAT {_fmt_vnd(bd_now['vat_vnd'])} = **{_fmt_vnd(bd_now['boq_grand_total_vnd'])}**"
                )
        with sum_c2:
            if st.button(
                f"🔗 Đồng bộ Tổng Báo giá ({bd_now['grand_total_vnd'] / 1e6:,.1f} tr) → Giá trị Hợp đồng gốc",
                type="primary",
                width="stretch",
                key=f"p7_q_sync_to_ct_{ver}",
                help="Ghi trực tiếp Tổng Báo giá hiệu lực sang Giá trị Hợp đồng gốc bên dưới và tự tính lại lịch thanh toán các đợt.",
            ):
                ct.original_value_vnd = float(bd_now["grand_total_vnd"])
                ct.vat_included = sm.quote_vat_pct > 0.0
                approved_add = sum(a.signed_amount_vnd for a in sm.addenda if a.status == "Đã duyệt")
                rev_ct = max(0.0, ct.original_value_vnd + approved_add)
                for m in sm.payment_milestones:
                    m.amount_due_vnd = round(rev_ct * float(m.pct_contract) / 100.0, 0)
                _clear_export_cache()
                st.success(f"Đã đồng bộ Giá trị Hợp đồng gốc = {_fmt_vnd(ct.original_value_vnd)} và cập nhật lại lịch thanh toán.")
                st.rerun()
