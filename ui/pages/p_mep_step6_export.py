"""Giao diện Bước 6 MEP: Cổng QA/QC 14 tiêu chí, Dự toán BOQ MEP & Xuất Hồ sơ Word/PDF/Excel/DXF/ZIP."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from core.mep import summarize_mep_kpi
from core.mep.mep_plumbing_models import MEPFullDesignResult
from models.project_model import ProjectInfo
from ui.ui_helpers import render_zone_header


def _render_step6_boq_qa(info: ProjectInfo, full_res: MEPFullDesignResult, ver: int) -> None:
    boq = full_res.boq
    _ = summarize_mep_kpi(full_res)
    render_zone_header(
        "Bước 6 — Cổng QA/QC 14 Tiêu chí, Bóc tách Khối lượng (MEP BOQ) & Xuất Hồ sơ",
        "auto",
        "Tổng hợp chi tiết vật tư Điện, Tiếp địa, Cấp nước, Thoát nước & Bể tự hoại và xuất trọn bộ Word/PDF/Excel/AutoCAD DXF.",
    )
    m1, m2, m3, m4 = st.columns(4, gap="small")
    m1.metric("Cổng QA/QC MEP", f"{full_res.pass_count}/{full_res.total_count} PASS")
    m2.metric("Tổng dự toán MEP", f"{boq.total_mep_vnd:,.0f} đ")
    m3.metric("Suất đầu tư MEP", f"{boq.cost_per_m2_vnd:,.0f} đ/m²")
    m4.metric("Tổng dây điện / Ống nước", f"{boq.summary_metrics.get('total_wire_m', 0):.0f}m / {boq.summary_metrics.get('total_ppr_m', 0) + boq.summary_metrics.get('total_upvc_m', 0):.0f}m")

    with st.expander(f"🛡️ Bảng kiểm tra QA/QC MEP ({full_res.pass_count}/{full_res.total_count} PASS)", expanded=not full_res.can_release):
        qa_df = pd.DataFrame(full_res.qa_checks)
        st.dataframe(qa_df, width="stretch", hide_index=True)

    c_sub1, c_sub2, c_sub3, c_sub4 = st.columns(4, gap="small")
    c_sub1.metric("1. Hệ thống Điện", f"{boq.subtotal_electrical_vnd:,.0f} đ")
    c_sub2.metric("2. Tiếp địa & SPD", f"{boq.subtotal_grounding_vnd:,.0f} đ")
    c_sub3.metric("3. Cấp nước & Bồn/Bơm", f"{boq.subtotal_water_supply_vnd:,.0f} đ")
    c_sub4.metric("4. Thoát nước & Bể phốt", f"{boq.subtotal_drainage_vnd:,.0f} đ")

    boq_df = pd.DataFrame(
        [
            {
                "STT": it.stt,
                "Nhóm": it.group,
                "Hạng mục vật tư / công việc": it.item,
                "Quy cách kỹ thuật": it.spec,
                "ĐVT": it.unit,
                "Khối lượng": it.quantity,
                "Đơn giá (VNĐ)": it.unit_price_vnd,
                "Thành tiền (VNĐ)": it.total_vnd,
            }
            for it in boq.items
        ]
    )
    st.dataframe(boq_df, width="stretch", hide_index=True)
    st.markdown("---")
    render_zone_header(
        "Xuất trọn bộ Hồ sơ Kỹ thuật MEP (Word 12pt • PDF 12pt • Excel BOQ • AutoCAD DXF • ZIP)",
        "auto",
        "Đệm bộ tệp theo chữ ký cấu hình hiện hành — sẵn sàng tải lẻ hoặc tải trọn bộ 1 chạm (.zip).",
    )
    exp_sig = f"{repr(full_res.mep_input.to_dict())}|{getattr(info, 'project_name', '')}|{getattr(info, 'client_name', '')}"
    cache_key = f"_mep_export_cache_{ver}"
    cached_exp = st.session_state.get(cache_key)
    if not isinstance(cached_exp, dict) or cached_exp.get("sig") != exp_sig:
        from exporters.mep_word_pdf_exporter import export_mep_full_zip_bytes

        _, bundle = export_mep_full_zip_bytes(full_res, info=info)
        bundle["sig"] = exp_sig
        st.session_state[cache_key] = bundle
        cached_exp = bundle

    slug = cached_exp["slug"]
    stamp = cached_exp["stamp"]
    d1, d2, d3, d4 = st.columns(4, gap="small")
    with d1:
        st.download_button(
            "📘 Thuyết minh Word (.docx)",
            data=cached_exp["word_bytes"],
            file_name=f"ThuyetMinh_MEP_{slug}_{stamp}.docx",
            mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            width="stretch",
            key=f"mep_dl_word_{ver}",
            help="Tải Thuyết minh Thiết kế MEP định dạng Word (.docx) đồng nhất 100% cỡ chữ 12.0pt.",
        )
    with d2:
        st.download_button(
            "📕 Thuyết minh PDF (.pdf)",
            data=cached_exp["pdf_bytes"],
            file_name=f"ThuyetMinh_MEP_{slug}_{stamp}.pdf",
            mime="application/pdf",
            width="stretch",
            key=f"mep_dl_pdf_{ver}",
            help="Tải Thuyết minh Thiết kế MEP định dạng PDF khổ A4 đồng nhất cỡ chữ 12.0pt.",
        )
    with d3:
        st.download_button(
            "📗 Bảng tính & BOQ Excel (.xlsx)",
            data=cached_exp["excel_bytes"],
            file_name=f"BOQ_MEP_{slug}_{stamp}.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            width="stretch",
            key=f"mep_dl_excel_{ver}",
            help="Tải bảng tính Điện, Cấp thoát nước và Dự toán BOQ MEP có công thức Excel (.xlsx).",
        )
    with d4:
        st.download_button(
            "📐 Bản vẽ AutoCAD (.dxf)",
            data=cached_exp["dxf_bytes"],
            file_name=f"BanVe_MEP_{slug}_{stamp}.dxf",
            mime="application/dxf",
            width="stretch",
            key=f"mep_dl_dxf_{ver}",
            help="Tải bộ 5 bản vẽ MEP AutoCAD (.dxf) phân lớp Layer & Block chuẩn Điện–Nước Việt Nam.",
        )
    st.download_button(
        "📦 TẢI TRỌN BỘ HỒ SƠ MEP (Word 12pt + PDF 12pt + Excel BOQ + AutoCAD DXF .zip)",
        data=cached_exp["zip_bytes"],
        file_name=f"HoSo_MEP_{slug}_{stamp}.zip",
        mime="application/zip",
        type="primary",
        width="stretch",
        key=f"mep_dl_zip_{ver}",
        help="Tải toàn bộ 4 tệp hồ sơ thiết kế MEP nén gọn trong 1 gói .zip duy nhất.",
    )
