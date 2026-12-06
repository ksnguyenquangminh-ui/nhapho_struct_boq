"""Tab 1 của Quản Lý & Nghiệm Thu: Báo giá Công trình chuẩn G8 + Hợp đồng Thi công Gốc."""

from __future__ import annotations

import hashlib
import json
import re
from typing import Any

import streamlit as st

from core.site_management import (
    CONTRACT_TYPE_OPTIONS,
    summarize_site_management,
)
from models.project_model import ProjectInfo
from models.site_management_model import SiteManagementData
from ui.ui_helpers import render_zone_header


def _fmt_vnd(v: float) -> str:
    return f"{float(v or 0.0):,.0f} đ"


def _clear_export_cache() -> None:
    st.session_state.pop("_p7_export_cache_sig", None)
    st.session_state.pop("_p7_export_cache_bundle", None)


def render_quote_and_contract_tab(info: ProjectInfo, boq_report: Any, ver: int) -> None:
    """Tab 1: Báo giá chuẩn (Phần Thô + Phần Hoàn Thiện) & Hợp đồng Thi công Gốc (NĐ 37/2015, TT 02/2023)."""
    sm: SiteManagementData = info.site_management
    ct = sm.contract
    summ = summarize_site_management(info, boq_report=boq_report)
    pf = summ["profile"]
    from ui.components.p7_quote_pro_panel import render_professional_quote_panel

    render_professional_quote_panel(info, boq_report=boq_report, pf=pf, ver=ver)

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

        from core.quote_norms_engine import compute_detailed_quote_breakdown

        _q_bd_now = compute_detailed_quote_breakdown(
            sm,
            total_floor_area_m2=float(pf.get("total_floor_area_m2", 0.0) or 0.0),
        )
        _q_grand_now = float(_q_bd_now.get("grand_total_vnd", 0.0) or 0.0)
        _has_active_quote = any(getattr(q, "included", True) for q in (sm.quote_items or []))
        if (_has_active_quote or _q_grand_now > 0.0) and abs(float(ct.original_value_vnd or 0.0) - _q_grand_now) >= 1000.0:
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
