"""Giao diện Phần A — Bảng Báo Giá Thi Công Chuẩn G8 (1 Bộ Định mức Dùng chung • Chế độ Nhà thầu dân dụng • Tách Tầng–Cấu kiện)."""

from __future__ import annotations

from typing import Any, Dict, List

import pandas as pd
import streamlit as st

from dataclasses import asdict

from core.quote_g8_engine import (
    G8_RESOURCE_CATALOG,
    build_g8_material_analysis,
    build_g8_material_summary,
    compute_contractor_thkp,
    get_effective_g8_base_prices,
    get_effective_norm_resources,
    load_default_contractor_branding,
    load_g8_master_defaults,
    parse_g8_price_pack_bytes,
    recalculate_quote_from_g8_master,
    reset_default_contractor_branding,
    reset_g8_master_defaults,
    save_default_contractor_branding,
    save_g8_master_defaults,
    serialize_g8_price_pack_bytes,
)
from exporters.word_branding import encode_logo_image_to_b64, resolve_effective_branding
from core.quote_norms_engine import (
    CONSTRUCTION_NORM_CATALOG,
    NORM_BY_CODE,
    QUOTE_PACKAGE_PRESETS,
    QUOTE_PRICING_METHODS,
    QUOTE_PROJECT_TYPES,
    SITE_CONDITION_PRESETS,
    apply_bulk_unit_price_update,
    build_quote_item_from_norm,
    compute_detailed_quote_breakdown,
    compute_m2_quote_summary,
    generate_default_m2_area_items,
    generate_floor_detailed_new_build_items,
    generate_floor_detailed_renovation_items,
)
from models.project_model import ProjectInfo
from models.site_management_model import ContractorBrandingConfig, QuoteAreaItem, QuoteLineItem, SiteManagementData
from ui.components.p7_quote_library_dialogs import (
    apply_formula_and_row_edits,
    render_inline_norm_inspector_and_concrete_swap,
    render_quick_entry_and_hm_bar,
)
from ui.ui_helpers import render_zone_header

UNIT_OPTIONS: List[str] = ["m²", "m³", "kg", "md", "lỗ", "tầng", "phòng", "bộ", "cái", "trọn gói", "chuyến", "tấn"]
_VND_FMT = "localized"


def _fmt_vnd(v: float) -> str:
    return f"{float(v or 0.0):,.0f} đ"


def _clear_export_cache() -> None:
    for k in list(st.session_state.keys()):
        if k.startswith("_p7_exp_") or k.startswith("_sb_proj_bytes"):
            st.session_state.pop(k, None)


def _bump_editor_revs() -> None:
    st.session_state["_p7_q_ed_rev"] = int(st.session_state.get("_p7_q_ed_rev", 0)) + 1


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


def _render_bulk_price_updater(sm: SiteManagementData, pf: Dict[str, Any], ver: int) -> None:
    """Thanh cập nhật nhanh đơn giá VT/NC/Máy hàng loạt cho tất cả các tầng (kèm phụ cấp tầng cao)."""
    groups: Dict[str, List[QuoteLineItem]] = {}
    for q in sm.quote_items or []:
        key = q.norm_code.strip() if q.norm_code else f"NAME::{q.item_name.strip()}"
        groups.setdefault(key, []).append(q)

    multi_groups = [(k, lst) for k, lst in groups.items() if lst]
    if not multi_groups:
        return

    with st.expander("⚡ Cập nhật nhanh Đơn giá hàng loạt cho tất cả các tầng (kèm phụ cấp lên tầng cao)", expanded=False):
        lbl_map: Dict[str, str] = {}
        opt_lbls: List[str] = []
        for k, lst in multi_groups:
            q0 = lst[0]
            tag_code = q0.norm_code or "Tự nhập"
            lbl = f"{tag_code} — {q0.item_name} ({len(lst)} dòng • ĐVT: {q0.unit})"
            opt_lbls.append(lbl)
            lbl_map[lbl] = k

        b1, b2 = st.columns([2.2, 1.0], gap="small")
        with b1:
            sel_grp_lbl = st.selectbox(
                "Chọn loại công tác cần đổi giá đồng loạt mọi tầng:",
                opt_lbls,
                key=f"p7_q_bulk_grp_{ver}",
                help="Chọn 1 đầu việc (VD: BT Dầm – Sàn, Thép Cột, Lát gạch nền...) để nhập đơn giá 1 lần và áp cho tất cả các tầng.",
            )
        sel_key = lbl_map[sel_grp_lbl]
        sample_q = groups[sel_key][0]
        with b2:
            hf_pct = float(
                st.number_input(
                    "Phụ cấp NC tầng cao (%/tầng từ T3):",
                    min_value=0.0,
                    max_value=25.0,
                    value=float(sm.quote_high_floor_pct or 0.0),
                    step=1.0,
                    key=f"p7_q_bulk_hfpct_{ver}",
                    help="Tự động cộng thêm % đơn giá Nhân công cho các tầng từ Tầng 3 trở lên.",
                )
            )
            sm.quote_high_floor_pct = hf_pct

        p1, p2, p3, p4 = st.columns([1.0, 1.0, 0.9, 1.2], gap="small")
        with p1:
            bk_mat = float(
                st.number_input(
                    "ĐG Vật tư chuẩn (VNĐ):",
                    min_value=0.0,
                    max_value=1_000_000_000.0,
                    value=float(sample_q.material_unit_price_vnd),
                    step=5_000.0,
                    key=f"p7_q_bulk_mat_{sel_key}_{ver}",
                    help="Đơn giá vật tư áp dụng đồng loạt cho các dòng thuộc công tác này.",
                )
            )
        with p2:
            bk_lab = float(
                st.number_input(
                    "ĐG Nhân công chuẩn T1–T2 (VNĐ):",
                    min_value=0.0,
                    max_value=1_000_000_000.0,
                    value=float(sample_q.labor_unit_price_vnd),
                    step=5_000.0,
                    key=f"p7_q_bulk_lab_{sel_key}_{ver}",
                    help="Đơn giá nhân công gốc ở tầng thấp (từ Tầng 3 sẽ tự nhân thêm phụ cấp tầng cao nếu có).",
                )
            )
        with p3:
            bk_mac = float(
                st.number_input(
                    "ĐG Máy chuẩn (VNĐ):",
                    min_value=0.0,
                    max_value=1_000_000_000.0,
                    value=float(sample_q.machine_unit_price_vnd),
                    step=5_000.0,
                    key=f"p7_q_bulk_mac_{sel_key}_{ver}",
                    help="Đơn giá máy thi công/phụ trợ áp dụng đồng loạt.",
                )
            )
        with p4:
            st.markdown("<div style='height:1.7rem'></div>", unsafe_allow_html=True)
            if st.button(
                f"⚡ Áp cho {len(groups[sel_key])} dòng ngay",
                type="primary",
                width="stretch",
                key=f"p7_q_bulk_apply_{ver}",
                help="Cập nhật ngay đơn giá Vật tư, Nhân công, Máy vừa nhập cho toàn bộ các tầng có công tác này.",
            ):
                if sample_q.norm_code:
                    n_upd = apply_bulk_unit_price_update(
                        sm,
                        match_norm_code=sample_q.norm_code,
                        material_price_vnd=bk_mat,
                        labor_price_vnd=bk_lab,
                        machine_price_vnd=bk_mac,
                        high_floor_labor_pct=hf_pct,
                        num_stories=int(pf.get("num_stories", 4) or 4),
                    )
                    for q in groups[sel_key]:
                        q.price_mode = "manual"
                else:
                    n_upd = 0
                    for q in groups[sel_key]:
                        q.material_unit_price_vnd = bk_mat
                        q.labor_unit_price_vnd = bk_lab
                        q.machine_unit_price_vnd = bk_mac
                        q.sync_unit_price_from_components(force=True)
                        q.price_mode = "manual"
                        n_upd += 1
                _clear_export_cache()
                _bump_editor_revs()
                st.success(f"Đã cập nhật đồng loạt {n_upd} dòng (VT {_fmt_vnd(bk_mat)} | NC {_fmt_vnd(bk_lab)} | Máy {_fmt_vnd(bk_mac)}).")
                st.rerun()


def _render_phase_table_and_editor(
    sm: SiteManagementData,
    info: ProjectInfo,
    boq_report: Any,
    pf: Dict[str, Any],
    phase: str,
    tag: str,
    ver: int,
) -> None:
    """Hiển thị 1 giai đoạn bằng bảng nhập trực tiếp st.data_editor 9 cột gọn có dấu phẩy hàng nghìn."""
    is_rough = phase == "Phần Thô"
    is_linked = pf.get("mode") == "linked" and boq_report is not None
    phase_items = [(idx, q) for idx, q in enumerate(sm.quote_items) if q.phase == phase]
    active_items = [(idx, q) for idx, q in phase_items if getattr(q, "included", True)]

    sum_mat = sum(q.material_total_vnd for _, q in active_items)
    sum_lab = sum(q.labor_total_vnd for _, q in active_items)
    sum_mac = sum(q.machine_total_vnd for _, q in active_items)
    sum_tot = sum(q.total_vnd for _, q in active_items)
    n_excl = len(phase_items) - len(active_items)
    excl_txt = f" • {n_excl} mục tạm ẩn" if n_excl > 0 else ""

    hdr = f"{_phase_icon(phase)} {phase.upper()} — {len(active_items)}/{len(phase_items)} mục{excl_txt} | Tổng: {_fmt_vnd(sum_tot)}"
    with st.expander(hdr, expanded=True):
        if is_rough:
            rc1, rc2, rc3 = st.columns([0.95, 1.15, 1.35], gap="small")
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
                    "⚡ Áp hệ số cho toàn Phần Thô",
                    width="stretch",
                    key=f"p7_q_apply_rfac_{ver}",
                    help="Cập nhật hệ số nhân cho tất cả các dòng Phần Thô theo giá trị vừa nhập.",
                ):
                    for q in sm.quote_items:
                        if q.phase == "Phần Thô":
                            q.multiplier = rfac
                    _clear_export_cache()
                    _bump_editor_revs()
                    st.success(f"Đã áp hệ số ×{rfac:.2f} cho toàn bộ Phần Thô.")
                    st.rerun()
            with rc3:
                st.markdown("<div style='height:1.7rem'></div>", unsafe_allow_html=True)
                sync_lbl = "🔄 Đồng bộ Phần Thô theo Tầng từ BOQ Bước 5" if is_linked else "🔄 Tạo lại Phần Thô tách Tầng–Cấu kiện"
                if st.button(
                    sync_lbl,
                    type="primary",
                    width="stretch",
                    key=f"p7_q_sync_rough_{ver}",
                    help="Khởi tạo lại toàn bộ hạng mục Phần Thô tách riêng Móng/Cột/Dầm–Sàn/Thang theo từng tầng và chiết tính ngay theo Bảng Giá gốc G8.",
                ):
                    others = [q for q in sm.quote_items if q.phase != "Phần Thô"]
                    all_new = generate_floor_detailed_new_build_items(
                        info,
                        boq_report,
                        pf,
                        default_multiplier=sm.quote_rough_factor,
                        high_floor_labor_pct=float(sm.quote_high_floor_pct or 0.0),
                    )
                    new_r = [q for q in all_new if q.phase == "Phần Thô"]
                    sm.quote_boq_sync_signature = str((getattr(boq_report, "kpi", None) or {}).get("final_sync_signature", "") or "")
                    sm.quote_items = new_r + others
                    recalculate_quote_from_g8_master(sm, num_stories=int(pf.get("num_stories", 4) or 4))
                    _clear_export_cache()
                    _bump_editor_revs()
                    st.success(f"Đã cập nhật {len(new_r)} hạng mục Phần Thô tách theo từng tầng & tính giá theo Bộ G8.")
                    st.rerun()

        if phase_items:
            st.caption(
                f"📊 Cơ cấu **{phase}**: Vật tư **{_fmt_vnd(sum_mat)}** • Nhân công **{_fmt_vnd(sum_lab)}** • "
                f"Máy **{_fmt_vnd(sum_mac)}** • **Tổng: {_fmt_vnd(sum_tot)}** "
                f"*(Click trực tiếp vào ô KL / Đơn giá để sửa; sửa tay đơn giá sẽ tự đánh dấu Khoán tay để giữ nguyên khi cập nhật Giá gốc)*"
            )

            zone_opts = ["Tất cả"] + list(dict.fromkeys(str(getattr(q, "floor_zone", "Toàn nhà") or "Toàn nhà") for _, q in phase_items))
            cat_opts = ["Tất cả"] + list(dict.fromkeys(str(q.category or "Khác") for _, q in phase_items))
            fl1, fl2, fl3 = st.columns([1.15, 1.15, 1.2], gap="small")
            with fl1:
                sel_zone = st.selectbox(
                    "🏢 Lọc theo Tầng / Khu vực:",
                    zone_opts,
                    key=f"p7_q_fl_z_{tag}_{ver}",
                    help="Lọc nhanh để xem & nhập giá gọn từng tầng (Móng & Ngầm, Tầng 1, Tầng 2, Tầng Mái...).",
                )
            with fl2:
                sel_cat = st.selectbox(
                    "📂 Lọc theo Nhóm công tác:",
                    cat_opts,
                    key=f"p7_q_fl_c_{tag}_{ver}",
                    help="Lọc riêng Bê tông, Cốt thép, Ván khuôn, Xây tô, Ốp lát, M&E...",
                )
            with fl3:
                st.markdown("<div style='height:1.75rem'></div>", unsafe_allow_html=True)
                show_detail = st.checkbox(
                    "🔍 Chế độ Chi tiết G8 — Tách VL/NC/Máy (Hiện cột Mã ĐM, Hệ số & Định mức)",
                    value=False,
                    key=f"p7_q_show_det_{tag}_{ver}",
                    help="Tắt = Bảng Gọn 9 cột (có Diễn giải KL & Đơn giá gộp); Bật = Chi tiết G8 tách ĐG Vật tư – Nhân công – Máy, Hệ số & Kiểu giá.",
                )

            filtered = [
                (orig_i, q)
                for orig_i, q in phase_items
                if (sel_zone == "Tất cả" or (getattr(q, "floor_zone", "Toàn nhà") or "Toàn nhà") == sel_zone)
                and (sel_cat == "Tất cả" or (q.category or "Khác") == sel_cat)
            ]

            if not filtered:
                st.info("Không có dòng nào khớp bộ lọc Tầng/Nhóm hiện tại.")
            else:
                ed_rev = int(st.session_state.get("_p7_q_ed_rev", 0))
                eff_units = list(dict.fromkeys(UNIT_OPTIONS + [q.unit for _, q in filtered if q.unit]))

                rows_data: List[Dict[str, Any]] = []
                for _, q in filtered:
                    if not show_detail:
                        # Chế độ Gọn 9 cột chuẩn (có Diễn giải KL tính sống & Đơn giá gộp gọn màn hình)
                        row: Dict[str, Any] = {
                            "✓": bool(getattr(q, "included", True)),
                            "Tầng / HM": str(getattr(q, "floor_zone", "Toàn nhà") or "Toàn nhà"),
                            "Mã ĐM": str(q.norm_code or ""),
                            "Hạng mục": str(q.item_name or ""),
                            "ĐVT": str(q.unit or "m²"),
                            "Diễn giải KL": str(getattr(q, "qty_formula", "") or ""),
                            "KL": round(float(q.base_qty or 0.0), 2),
                            "Đơn giá": int(round(float(q.effective_unit_price_vnd or 0.0))),
                            "Thành tiền": int(round(float(q.total_vnd or 0.0))),
                        }
                    else:
                        # Chế độ Chi tiết G8 tách Vật liệu – Nhân công – Máy & Hệ số điều chỉnh
                        row = {
                            "✓": bool(getattr(q, "included", True)),
                            "Tầng / HM": str(getattr(q, "floor_zone", "Toàn nhà") or "Toàn nhà"),
                            "Mã ĐM": str(q.norm_code or ""),
                            "Hạng mục": str(q.item_name or ""),
                            "ĐVT": str(q.unit or "m²"),
                            "Diễn giải KL": str(getattr(q, "qty_formula", "") or ""),
                            "KL": round(float(q.base_qty or 0.0), 2),
                            "Hệ số": round(float(q.multiplier or 1.0), 2),
                            "ĐG Vật tư": int(round(float(q.material_unit_price_vnd or 0.0))),
                            "ĐG Nhân công": int(round(float(q.labor_unit_price_vnd or 0.0))),
                            "ĐG Máy": int(round(float(q.machine_unit_price_vnd or 0.0))),
                            "Thành tiền": int(round(float(q.total_vnd or 0.0))),
                            "Kiểu giá": "Khoán tay" if getattr(q, "price_mode", "auto_g8") == "manual" else "G8 tự động",
                            "Nhóm": str(q.category or ""),
                            "Định mức / Quy cách": str(q.norm_summary or q.spec_note or ""),
                        }
                    rows_data.append(row)

                if not show_detail:
                    col_cfg: Dict[str, Any] = {
                        "✓": st.column_config.CheckboxColumn("✓", width="small", help="Bỏ tích để tạm loại hạng mục khỏi tổng tiền mà không xóa dòng."),
                        "Tầng / HM": st.column_config.TextColumn("Tầng / HM", width="small", help="Hạng mục (HM / THM) hoặc tầng thi công."),
                        "Mã ĐM": st.column_config.TextColumn("Mã ĐM", width="small", help="Mã định mức Công ty / G8."),
                        "Hạng mục": st.column_config.TextColumn("Hạng mục", width="medium", help="Tên hạng mục công tác (ngắn gọn, rõ cấu kiện)."),
                        "ĐVT": st.column_config.SelectboxColumn("ĐVT", options=eff_units, width="small", help="Đơn vị tính."),
                        "Diễn giải KL": st.column_config.TextColumn("Diễn giải KL", width="medium", help="Nhập biểu thức (VD: 2*(4.5+12)*3.4 - 3*1.2*2.2) để tự tính KL khi bấm Lưu."),
                        "KL": st.column_config.NumberColumn("KL", min_value=0.0, format="%.2f", width="small", help="Khối lượng gốc đo bóc (tự nhảy nếu có Diễn giải KL)."),
                        "Đơn giá": st.column_config.NumberColumn("Đơn giá", min_value=0, step=5000, format=_VND_FMT, width="small", help="Đơn giá trọn gói (VNĐ/ĐVT). Sửa tay sẽ tự đổi tỷ lệ VL/NC/Máy và đánh dấu Khoán tay."),
                        "Thành tiền": st.column_config.NumberColumn("Thành tiền", disabled=True, format=_VND_FMT, width="small", help="Tự động tính sau khi bấm Lưu bảng (= KL × Hệ số × Đơn giá)."),
                    }
                else:
                    col_cfg = {
                        "✓": st.column_config.CheckboxColumn("✓", width="small", help="Bỏ tích để tạm loại hạng mục khỏi tổng tiền mà không xóa dòng."),
                        "Tầng / HM": st.column_config.TextColumn("Tầng / HM", width="small", help="Hạng mục (HM / THM) hoặc tầng thi công."),
                        "Mã ĐM": st.column_config.TextColumn("Mã ĐM", width="small", help="Mã định mức dùng chung."),
                        "Hạng mục": st.column_config.TextColumn("Hạng mục", width="medium", help="Tên hạng mục công tác."),
                        "ĐVT": st.column_config.SelectboxColumn("ĐVT", options=eff_units, width="small", help="Đơn vị tính."),
                        "Diễn giải KL": st.column_config.TextColumn("Diễn giải KL", width="medium", help="Nhập biểu thức toán học để tự tính KL khi bấm Lưu."),
                        "KL": st.column_config.NumberColumn("KL", min_value=0.0, format="%.2f", width="small", help="Khối lượng gốc đo bóc."),
                        "Hệ số": st.column_config.NumberColumn("Hệ số", min_value=0.0, max_value=10.0, step=0.05, format="%.2f", width="small", help="Hệ số điều chỉnh khối lượng."),
                        "ĐG Vật tư": st.column_config.NumberColumn("ĐG Vật tư", min_value=0, step=5000, format=_VND_FMT, width="small", help="Đơn giá Vật tư (VNĐ/ĐVT)."),
                        "ĐG Nhân công": st.column_config.NumberColumn("ĐG Nhân công", min_value=0, step=5000, format=_VND_FMT, width="small", help="Đơn giá Nhân công (VNĐ/ĐVT)."),
                        "ĐG Máy": st.column_config.NumberColumn("ĐG Máy", min_value=0, step=5000, format=_VND_FMT, width="small", help="Đơn giá Máy thi công/Phụ trợ (VNĐ/ĐVT)."),
                        "Thành tiền": st.column_config.NumberColumn("Thành tiền", disabled=True, format=_VND_FMT, width="small", help="Tự động tính sau khi bấm Lưu bảng (= KL × Hệ số × Tổng ĐG)."),
                        "Kiểu giá": st.column_config.SelectboxColumn("Kiểu giá", options=["G8 tự động", "Khoán tay"], width="small", help="G8 tự động: tự nhảy theo Bảng Giá gốc; Khoán tay: giữ nguyên giá tự nhập."),
                        "Nhóm": st.column_config.TextColumn("Nhóm", width="small", help="Nhóm hạng mục."),
                        "Định mức / Quy cách": st.column_config.TextColumn("Định mức / Quy cách", width="medium"),
                    }

                tbl_h = min(520, max(160, 40 + 35 * len(filtered)))
                edited_df = st.data_editor(
                    pd.DataFrame(rows_data),
                    column_config=col_cfg,
                    hide_index=True,
                    width="stretch",
                    height=tbl_h,
                    key=f"p7_q_ed_{tag}_{sel_zone}_{sel_cat}_{int(show_detail)}_{ed_rev}_{ver}",
                )

                act_l, act_m, act_r = st.columns([1.3, 1.0, 1.1], gap="small")
                with act_l:
                    if st.button(
                        f"💾 Lưu toàn bộ thay đổi bảng {phase}",
                        type="primary",
                        width="stretch",
                        key=f"p7_q_save_tbl_{tag}_{ver}",
                        help="Lưu mọi chỉnh sửa về tích chọn, Tầng/HM, Diễn giải KL (tính sống), Khối lượng và Đơn giá.",
                    ):
                        formula_warns: List[str] = []
                        for row_i, (orig_idx, _) in enumerate(filtered):
                            if row_i >= len(edited_df):
                                break
                            r = edited_df.iloc[row_i]
                            q = sm.quote_items[orig_idx]
                            err_f = apply_formula_and_row_edits(
                                q,
                                included=bool(r["✓"]),
                                floor_zone=str(r["Tầng / HM"] or "Toàn nhà"),
                                item_name=str(r["Hạng mục"] or q.item_name),
                                unit=str(r["ĐVT"] or q.unit),
                                qty_formula=str(r["Diễn giải KL"] or ""),
                                base_qty=float(r["KL"] or 0.0),
                                show_detail=show_detail,
                                merged_unit_price_vnd=None if show_detail else float(r["Đơn giá"] or 0.0),
                                mat_price_vnd=float(r["ĐG Vật tư"] or 0.0) if show_detail else None,
                                lab_price_vnd=float(r["ĐG Nhân công"] or 0.0) if show_detail else None,
                                mac_price_vnd=float(r["ĐG Máy"] or 0.0) if show_detail else None,
                                price_mode_lbl=str(r["Kiểu giá"]) if show_detail else None,
                                norm_code=str(r["Mã ĐM"] or ""),
                                category=str(r["Nhóm"] or q.category) if show_detail else None,
                                multiplier=float(r["Hệ số"] if pd.notna(r["Hệ số"]) else 1.0) if show_detail else None,
                                norm_summary=str(r["Định mức / Quy cách"] or "") if show_detail else None,
                            )
                            if err_f:
                                formula_warns.append(err_f)
                        _clear_export_cache()
                        _bump_editor_revs()
                        if formula_warns:
                            st.warning("Lưu ý công thức Diễn giải KL: " + " | ".join(formula_warns))
                        st.success(f"Đã lưu thay đổi cho {len(filtered)} dòng của {phase}.")
                        st.rerun()
                with act_m:
                    if st.button(
                        "☑️ Chọn lại tất cả mục",
                        width="stretch",
                        key=f"p7_q_check_all_{tag}_{ver}",
                        help="Tích chọn lại (✓) toàn bộ các dòng đang hiển thị trong giai đoạn này.",
                    ):
                        for orig_idx, _ in filtered:
                            sm.quote_items[orig_idx].included = True
                        _clear_export_cache()
                        _bump_editor_revs()
                        st.rerun()
                with act_r:
                    if st.button(
                        "🗑️ Xóa các dòng đang bỏ tích",
                        width="stretch",
                        disabled=(n_excl == 0),
                        key=f"p7_q_del_uncheck_{tag}_{ver}",
                        help="Xóa hẳn khỏi bảng các dòng đã bỏ dấu tích (✓) trong giai đoạn này.",
                    ):
                        sm.quote_items = [q for q in sm.quote_items if not (q.phase == phase and not getattr(q, "included", True))]
                        _clear_export_cache()
                        _bump_editor_revs()
                        st.success(f"Đã xóa {n_excl} dòng bỏ chọn khỏi {phase}.")
                        st.rerun()

        # Thêm mới hạng mục từ Thư viện 48 Định mức dùng chung hoặc tự nhập
        with st.expander(f"➕ Thêm hạng mục vào {phase} (Chọn nhanh từ Thư viện {len(CONSTRUCTION_NORM_CATALOG)} Định mức dùng chung)", expanded=False):
            default_zones = list(
                dict.fromkeys(
                    [str(getattr(q, "floor_zone", "") or "") for _, q in phase_items if getattr(q, "floor_zone", "")]
                    + ["Móng & Ngầm", "Tầng 1", "Tầng 2", "Tầng 3", "Tầng 4", "Tầng Mái", "Cầu thang", "Chung / Phụ trợ"]
                )
            )
            norm_choices = ["— Tự nhập công tác mới hoàn toàn —"] + [
                f"{n['norm_code']} | [{n['category']}] {n['item_name']} ({n['unit']})"
                for n in CONSTRUCTION_NORM_CATALOG
            ]
            a_c1, a_c2 = st.columns([2.1, 1.0], gap="small")
            with a_c1:
                chosen_norm_lbl = st.selectbox(
                    "📚 Chọn từ Bộ Định mức dùng chung (tự chiết tính VT / NC / Máy):",
                    norm_choices,
                    key=f"p7_qpn_lib_{tag}_{ver}",
                    help="Chọn công tác có sẵn để tự chiết tính đơn giá từ Bảng Giá gốc G8.",
                )
            with a_c2:
                add_zone = st.selectbox(
                    "🏢 Thuộc Tầng / Khu vực:",
                    default_zones,
                    key=f"p7_qpn_zone_{tag}_{ver}",
                    help="Gắn tầng hoặc khu vực cho hạng mục sắp thêm.",
                )

            chosen_code = chosen_norm_lbl.split("|", 1)[0].strip() if chosen_norm_lbl != norm_choices[0] else ""
            preset = NORM_BY_CODE.get(chosen_code)

            if preset is not None:
                st.caption(
                    f"📌 **Định mức `{preset['norm_code']}`:** {preset['norm_summary']}"
                )
                q_col1, q_col2, q_col3 = st.columns([1.0, 0.9, 1.2])
                with q_col1:
                    lib_qty = float(
                        st.number_input(
                            f"Khối lượng ({preset['unit']}):",
                            min_value=0.0,
                            max_value=10_000_000.0,
                            value=20.0,
                            step=1.0,
                            key=f"p7_qpn_libqty_{tag}_{ver}",
                            help="Nhập khối lượng dự toán cho công tác vừa chọn.",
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
                            help="Hệ số nhân áp dụng cho khối lượng.",
                        )
                    )
                with q_col3:
                    st.markdown("<div style='height:1.7rem'></div>", unsafe_allow_html=True)
                    if st.button(
                        f"➕ Thêm {chosen_code} vào {add_zone}",
                        type="primary",
                        width="stretch",
                        key=f"p7_qpn_libadd_{tag}_{ver}",
                        help="Thêm công tác và tự chiết tính đơn giá theo Bảng Giá gốc G8.",
                    ):
                        pref = _phase_prefix(phase)
                        new_item = build_quote_item_from_norm(
                            chosen_code,
                            base_qty=lib_qty,
                            multiplier=lib_mult,
                            line_id=f"{pref}-{len(phase_items) + 1:02d}",
                            source="Định mức G8",
                            phase_override=phase,
                            floor_zone=add_zone,
                        )
                        sm.quote_items.append(new_item)
                        recalculate_quote_from_g8_master(sm, num_stories=int(pf.get("num_stories", 4) or 4))
                        _clear_export_cache()
                        _bump_editor_revs()
                        st.success(f"Đã thêm `{new_item.line_id}` ({chosen_code}) vào {add_zone}.")
                        st.rerun()
            else:
                n1, n2, n3 = st.columns([1.4, 1.0, 0.9])
                with n1:
                    n_name = st.text_input("Tên hạng mục mới:", value="", key=f"p7_qpn_name_{tag}_{ver}", help="Nhập tên công tác bổ sung.")
                with n2:
                    n_spec = st.text_input("Quy cách / Định mức:", value="", key=f"p7_qpn_spec_{tag}_{ver}", help="Quy cách vật tư hoặc ghi chú kỹ thuật.")
                with n3:
                    n_cat = st.text_input("Nhóm công tác:", value=phase, key=f"p7_qpn_cat_{tag}_{ver}", help="Nhóm phân loại.")
                n4, n5, n6, n7, n8 = st.columns([0.7, 0.85, 1.0, 1.0, 0.9])
                with n4:
                    n_unit = st.selectbox("ĐVT:", UNIT_OPTIONS, index=0, key=f"p7_qpn_unit_{tag}_{ver}", help="Đơn vị tính.")
                with n5:
                    n_qty = float(st.number_input("Khối lượng:", min_value=0.0, max_value=10_000_000.0, value=10.0, step=1.0, key=f"p7_qpn_qty_{tag}_{ver}", help="Khối lượng dự toán."))
                with n6:
                    n_matp = float(st.number_input("ĐG Vật tư (đ):", min_value=0.0, max_value=1_000_000_000.0, value=150_000.0, step=10_000.0, key=f"p7_qpn_matp_{tag}_{ver}", help="Đơn giá vật tư."))
                with n7:
                    n_labp = float(st.number_input("ĐG Nhân công (đ):", min_value=0.0, max_value=1_000_000_000.0, value=100_000.0, step=10_000.0, key=f"p7_qpn_labp_{tag}_{ver}", help="Đơn giá nhân công."))
                with n8:
                    n_macp = float(st.number_input("ĐG Máy (đ):", min_value=0.0, max_value=1_000_000_000.0, value=0.0, step=10_000.0, key=f"p7_qpn_macp_{tag}_{ver}", help="Đơn giá máy/phụ trợ."))
                if st.button(f"➕ Thêm hạng mục tự nhập vào {add_zone}", type="primary", key=f"p7_qpn_add_{tag}_{ver}", help="Lưu hạng mục khoán tay mới vào bảng báo giá."):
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
                                floor_zone=add_zone,
                                included=True,
                                price_mode="manual",
                                source="Tự nhập",
                                boq_link_key="finish" if phase == "Phần Hoàn Thiện" else "other",
                            )
                        )
                        _clear_export_cache()
                        _bump_editor_revs()
                        st.success(f"Đã thêm «{n_name.strip()}» vào {add_zone}.")
                        st.rerun()


def _render_g8_base_prices_and_norms_tab(sm: SiteManagementData, pf: Dict[str, Any], ver: int) -> None:
    """Tab A1b: Bảng Giá gốc Vật tư – Nhân công – Máy kiểu G8 & Tùy chỉnh 1 Bộ Định mức dùng chung (kèm Lưu mặc định công ty)."""
    _, _, saved_ts = load_g8_master_defaults()
    eff_prices = get_effective_g8_base_prices(sm)
    n_st = int(pf.get("num_stories", 4) or 4)

    if saved_ts:
        st.success(f"📌 Đang áp dụng **Bộ Giá & Định mức Mặc định công ty** đã lưu lúc `{saved_ts}` (kèm tùy chỉnh riêng của dự án này nếu có).")
    else:
        st.info("📌 Đang dùng **Bộ Giá gốc chuẩn thị trường**. Anh chỉnh giá thực tế tại khu vực rồi bấm **💾 Lưu làm Bộ Giá Mặc định** để mọi dự án sau tự áp dụng.")

    grp_flt = st.radio(
        "Lọc bảng Giá gốc G8:",
        ["Tất cả", "Vật tư", "Nhân công", "Máy thi công"],
        horizontal=True,
        key=f"p7_g8_bp_flt_{ver}",
        help="Lọc nhanh danh mục Vật tư (xi măng, cát, đá, thép, gạch...), Lương Nhân công hoặc Ca Máy thi công.",
    )
    shown_res = [r for r in G8_RESOURCE_CATALOG if grp_flt == "Tất cả" or r["res_type"] == grp_flt]
    ed_rev = int(st.session_state.get("_p7_q_ed_rev", 0))

    bp_df = pd.DataFrame(
        [
            {
                "Mã TN": r["res_code"],
                "Nhóm": r["res_type"],
                "Tên Vật tư / Nhân công / Máy": r["name"],
                "ĐVT": r["unit"],
                "Giá gốc (VNĐ)": int(round(eff_prices.get(r["res_code"], r["default_price_vnd"]))),
            }
            for r in shown_res
        ]
    )
    edited_bp = st.data_editor(
        bp_df,
        column_config={
            "Mã TN": st.column_config.TextColumn("Mã TN", disabled=True, width="small"),
            "Nhóm": st.column_config.TextColumn("Nhóm", disabled=True, width="small"),
            "Tên Vật tư / Nhân công / Máy": st.column_config.TextColumn("Tên Vật tư / Nhân công / Máy", disabled=True, width="large"),
            "ĐVT": st.column_config.TextColumn("ĐVT", disabled=True, width="small"),
            "Giá gốc (VNĐ)": st.column_config.NumberColumn("Giá gốc (VNĐ)", min_value=0, step=1000, format=_VND_FMT, width="medium", help="Nhập giá gốc thị trường thực tế (VNĐ / ĐVT) để toàn bộ bảng Công trình tự chiết tính lại."),
        },
        hide_index=True,
        width="stretch",
        height=390,
        key=f"p7_g8_bp_ed_{grp_flt}_{ed_rev}_{ver}",
    )

    b1, b2, b3 = st.columns([1.35, 1.35, 0.95], gap="small")
    with b1:
        if st.button(
            "🔄 Áp Giá gốc & Tính lại toàn bộ bảng Công trình",
            type="primary",
            width="stretch",
            key=f"p7_g8_bp_apply_{ver}",
            help="Lưu giá gốc vừa chỉnh vào dự án hiện tại và tự động tính lại toàn bộ đơn giá VL/NC/M của tất cả các tầng (không đè các dòng Khoán tay).",
        ):
            for idx_r, r in enumerate(shown_res):
                if idx_r < len(edited_bp):
                    sm.quote_g8_base_prices[r["res_code"]] = max(0.0, float(edited_bp.iloc[idx_r]["Giá gốc (VNĐ)"] or 0.0))
            n_upd = recalculate_quote_from_g8_master(sm, num_stories=n_st)
            _clear_export_cache()
            _bump_editor_revs()
            st.success(f"Đã cập nhật Giá gốc & tự chiết tính lại {n_upd} công tác trong bảng Công trình.")
            st.rerun()
    with b2:
        if st.button(
            "💾 Lưu làm Bộ Giá & Định mức Mặc định",
            width="stretch",
            key=f"p7_g8_bp_save_def_{ver}",
            help="Lưu toàn bộ Bảng Giá gốc và tùy chỉnh Định mức hiện tại làm chuẩn mặc định cho tất cả các dự án tạo mới về sau.",
        ):
            merged_p = dict(eff_prices)
            for idx_r, r in enumerate(shown_res):
                if idx_r < len(edited_bp):
                    val = max(0.0, float(edited_bp.iloc[idx_r]["Giá gốc (VNĐ)"] or 0.0))
                    sm.quote_g8_base_prices[r["res_code"]] = val
                    merged_p[r["res_code"]] = val
            save_g8_master_defaults(merged_p, custom_norms=sm.quote_g8_custom_norms)
            recalculate_quote_from_g8_master(sm, num_stories=n_st)
            _clear_export_cache()
            _bump_editor_revs()
            st.success("Đã lưu làm Bộ Giá & Định mức Mặc định công ty (`data/default_quote_g8_master.json`).")
            st.rerun()
    with b3:
        if st.button(
            "↩️ Khôi phục gốc",
            width="stretch",
            key=f"p7_g8_bp_reset_{ver}",
            help="Xóa bộ giá mặc định tùy chỉnh và đưa dự án về Bảng Giá gốc chuẩn ban đầu.",
        ):
            reset_g8_master_defaults()
            sm.quote_g8_base_prices = {}
            sm.quote_g8_custom_norms = {}
            recalculate_quote_from_g8_master(sm, num_stories=n_st)
            _clear_export_cache()
            _bump_editor_revs()
            st.success("Đã khôi phục Bộ Giá & Định mức gốc ban đầu.")
            st.rerun()

    # Xuất / Nhập tệp .g8price để dùng bền vững trên Streamlit Cloud hoặc chuyển giữa các máy
    with st.container(border=True):
        st.markdown("##### 📦 Chia sẻ & Sao lưu Bộ Giá Công ty (`.g8price` — Dùng bền vững trên Cloud & chuyển máy)")
        pk_c1, pk_c2 = st.columns([1.05, 1.35], gap="small")
        with pk_c1:
            eff_br = resolve_effective_branding(sm)
            pack_bytes = serialize_g8_price_pack_bytes(
                eff_prices,
                custom_norms=sm.quote_g8_custom_norms,
                branding_dict=asdict(eff_br) if eff_br.has_custom_content() else None,
            )
            st.download_button(
                "⬇️ Xuất file Bộ giá & Định mức (.g8price)",
                data=pack_bytes,
                file_name="BoGia_DinhMuc_CongTy.g8price",
                mime="application/octet-stream",
                width="stretch",
                key=f"p7_g8_pack_dl_{ver}",
                help="Tải về file .g8price chứa trọn bộ Giá gốc VT–NC–Máy, Định mức tùy chỉnh và Thương hiệu công ty để giữ bản sao trên máy hoặc nạp lại trên Cloud.",
            )
        with pk_c2:
            up_pack = st.file_uploader(
                "⬆️ Nạp file Bộ giá (.g8price) đã lưu:",
                type=["g8price", "json"],
                key=f"p7_g8_pack_up_{ver}",
                help="Chọn tệp .g8price để khôi phục ngay toàn bộ Giá gốc, Định mức công ty và Thương hiệu nhà thầu (kể cả khi Streamlit Cloud khởi động lại).",
            )
            if up_pack is not None:
                if st.button(
                    "✅ Áp dụng tệp .g8price này & Tính lại công trình",
                    type="primary",
                    width="stretch",
                    key=f"p7_g8_pack_apply_{ver}",
                    help="Nạp giá gốc, định mức và thương hiệu từ tệp .g8price vào dự án hiện tại, lưu làm mặc định và tính lại bảng báo giá.",
                ):
                    try:
                        parsed = parse_g8_price_pack_bytes(up_pack.getvalue())
                        sm.quote_g8_base_prices = dict(parsed["base_prices"])
                        sm.quote_g8_custom_norms = dict(parsed["custom_norms"])
                        save_g8_master_defaults(sm.quote_g8_base_prices, custom_norms=sm.quote_g8_custom_norms)
                        if parsed.get("branding"):
                            sm.branding = ContractorBrandingConfig.from_dict(parsed["branding"])
                            save_default_contractor_branding(asdict(sm.branding))
                        n_u = recalculate_quote_from_g8_master(sm, num_stories=n_st)
                        _clear_export_cache()
                        _bump_editor_revs()
                        st.success(f"Đã nạp tệp `{up_pack.name}` ({len(parsed['base_prices'])} đơn giá gốc) và tính lại {n_u} công tác.")
                        st.rerun()
                    except Exception as exc:
                        st.error(f"Lỗi đọc tệp .g8price: {exc}")

    # Khung tùy chỉnh hao phí của 1 Bộ Định mức dùng chung
    with st.expander(f"✍️ Tùy chỉnh Hao phí của Bộ Định mức Dùng chung ({len(CONSTRUCTION_NORM_CATALOG)} mã công tác)", expanded=False):
        norm_opts = [f"{n['norm_code']} — [{n['category']}] {n['item_name']} ({n['unit']})" for n in CONSTRUCTION_NORM_CATALOG]
        sel_nlbl = st.selectbox(
            "Chọn mã công tác muốn điều chỉnh hao phí định mức:",
            norm_opts,
            key=f"p7_g8_norm_sel_{ver}",
            help="Chỉnh hao phí vật tư, ngày công hoặc ca máy trên 1 ĐVT công tác theo kinh nghiệm thi công thực tế của nhà thầu.",
        )
        sel_ncode = sel_nlbl.split("—", 1)[0].strip()
        cur_res = get_effective_norm_resources(sel_ncode, sm=sm)
        if cur_res:
            ndf = pd.DataFrame(
                [
                    {
                        "Mã TN": r["res_code"],
                        "Nhóm": r["res_type"],
                        "Tên tài nguyên": r["name"],
                        "ĐVT": r["unit"],
                        "Hao phí / 1 ĐVT": float(r["norm_qty"]),
                    }
                    for r in cur_res
                ]
            )
            ed_ndf = st.data_editor(
                ndf,
                column_config={
                    "Mã TN": st.column_config.TextColumn("Mã TN", disabled=True, width="small"),
                    "Nhóm": st.column_config.TextColumn("Nhóm", disabled=True, width="small"),
                    "Tên tài nguyên": st.column_config.TextColumn("Tên tài nguyên", disabled=True, width="large"),
                    "ĐVT": st.column_config.TextColumn("ĐVT", disabled=True, width="small"),
                    "Hao phí / 1 ĐVT": st.column_config.NumberColumn("Hao phí / 1 ĐVT", min_value=0.0, step=0.01, format="%.4f", width="small", help="Định mức tiêu hao tài nguyên cho 1 đơn vị khối lượng công tác."),
                },
                hide_index=True,
                width="stretch",
                key=f"p7_g8_norm_ed_{sel_ncode}_{ed_rev}_{ver}",
            )
            if st.button(
                f"💾 Lưu định mức {sel_ncode} & Tính lại công trình",
                type="primary",
                key=f"p7_g8_norm_save_{sel_ncode}_{ver}",
                help="Lưu lại hao phí định mức mới cho mã công tác đang chọn và cập nhật lại toàn bộ đơn giá liên quan.",
            ):
                new_list = []
                for idx_i, r in enumerate(cur_res):
                    if idx_i < len(ed_ndf):
                        new_list.append(
                            {
                                "res_code": r["res_code"],
                                "res_type": r["res_type"],
                                "name": r["name"],
                                "unit": r["unit"],
                                "norm_qty": max(0.0, float(ed_ndf.iloc[idx_i]["Hao phí / 1 ĐVT"] or 0.0)),
                            }
                        )
                sm.quote_g8_custom_norms[sel_ncode] = new_list
                recalculate_quote_from_g8_master(sm, num_stories=n_st)
                _clear_export_cache()
                _bump_editor_revs()
                st.success(f"Đã cập nhật định mức `{sel_ncode}` và tính lại toàn bộ đơn giá liên quan.")
                st.rerun()


def _render_resource_norms_tab(sm: SiteManagementData, pf: Dict[str, Any], bd: Dict[str, Any], ver: int) -> None:
    """Tab A3: Tổng hợp Vật tư (THVT chuẩn G8), Phân tích Chiết tính & Tổng hợp theo Tầng."""
    n_st = int(pf.get("num_stories", 4) or 4)
    thvt = build_g8_material_summary(sm, num_stories=n_st)
    ana_rows = build_g8_material_analysis(sm, num_stories=n_st)
    active_all = [q for q in (sm.quote_items or []) if getattr(q, "included", True)]

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("🧱 Tổng THVT (VL + NC + M)", _fmt_vnd(thvt["thvt_total_vnd"]), f"{len(thvt['rows'])} loại tài nguyên")
    c2.metric("📋 Tiên lượng tự động G8", _fmt_vnd(thvt["auto_work_total_vnd"]), "Khớp chéo với THVT")
    c3.metric("✍️ Hạng mục Khoán tay", _fmt_vnd(thvt["manual_work_total_vnd"]), "Đơn giá nhập riêng")
    diff_v = float(thvt["reconcile_diff_vnd"])
    c4.metric("⚖️ Kiểm toán chéo G8", _fmt_vnd(diff_v), "✅ Khớp" if abs(diff_v) <= max(50_000.0, thvt["thvt_total_vnd"] * 0.002) else "Cần bấm Tính lại G8")

    if abs(diff_v) > max(50_000.0, thvt["thvt_total_vnd"] * 0.002):
        st.warning("⚠️ Bảng Công trình đang dùng đơn giá cũ trước khi đồng bộ Bảng Giá gốc G8. Bấm nút **🔄 Tính lại theo Giá gốc G8** ở Tab A1 hoặc A1b để khớp toán học 100%.")

    st.markdown("##### 🧱 1. Bảng Tổng hợp Vật tư – Nhân công – Máy (THVT chuẩn G8)")
    if thvt["rows"]:
        st.dataframe(pd.DataFrame(thvt["rows"]), width="stretch", hide_index=True)
    else:
        st.info("Chưa có hạng mục nào tính theo Bộ Định mức G8.")

    floor_totals = bd.get("floor_totals") or {}
    if floor_totals:
        st.markdown("##### 🏢 2. Tổng hợp chi phí trực tiếp theo từng Tầng / Khu vực")
        ft_rows = []
        tot_direct = max(1.0, float(bd.get("direct_subtotal_vnd", 1.0) or 1.0))
        for fz, val in floor_totals.items():
            fz_items = [q for q in active_all if (getattr(q, "floor_zone", "Toàn nhà") or "Toàn nhà") == fz]
            ft_rows.append(
                {
                    "Tầng / Khu vực": fz,
                    "Số mục": len(fz_items),
                    "Vật tư (đ)": int(sum(q.material_total_vnd for q in fz_items)),
                    "Nhân công (đ)": int(sum(q.labor_total_vnd for q in fz_items)),
                    "Máy (đ)": int(sum(q.machine_total_vnd for q in fz_items)),
                    "Tổng cộng (đ)": int(val),
                    "Tỷ trọng (%)": round(val * 100.0 / tot_direct, 1),
                }
            )
        st.dataframe(pd.DataFrame(ft_rows), width="stretch", hide_index=True)

    with st.expander(f"🔎 3. Bảng Phân tích Vật tư — Chiết tính từng công tác ({len(ana_rows)} dòng)", expanded=False):
        if ana_rows:
            z_opts = ["Tất cả"] + list(dict.fromkeys(str(r["Tầng"]) for r in ana_rows))
            sel_az = st.selectbox("Lọc chiết tính theo Tầng:", z_opts, key=f"p7_g8_ana_z_{ver}", help="Chọn tầng để xem chi tiết hao phí gạch, xi măng, cát, thép, công thợ cho từng công tác.")
            shown_ana = [r for r in ana_rows if sel_az == "Tất cả" or r["Tầng"] == sel_az]
            st.dataframe(pd.DataFrame(shown_ana), width="stretch", hide_index=True)
        else:
            st.caption("Chưa có dữ liệu chiết tính.")


def _render_contractor_branding_box(sm: SiteManagementData, pf: Dict[str, Any], ver: int) -> None:
    """Khung cấu hình Logo & Thương hiệu Nhà thầu chèn trực tiếp vào hồ sơ Word gửi Khách hàng."""
    eff_b = resolve_effective_branding(sm)
    _, def_ts = load_default_contractor_branding()
    badge = " • Đã cấu hình" if eff_b.has_custom_content() else ""
    with st.expander(f"🏢 Thương hiệu Nhà thầu, Logo & Điều khoản trên Hồ sơ Word{badge}", expanded=False):
        if def_ts:
            st.caption(f"📌 Đã có cấu hình thương hiệu mặc định công ty lưu lúc `{def_ts}` (cũng tự đính kèm khi xuất file `.g8price`).")
        b_on = bool(
            st.checkbox(
                "Chèn Logo, Letterhead & Chân trang Thương hiệu lên các hồ sơ Word (Báo giá, Hợp đồng, Nghiệm thu, Nhật ký)",
                value=bool(eff_b.show_branding_on_word),
                key=f"p7_br_on_{ver}",
                help="Bật để chèn tự động Logo, tên công ty, tài khoản và điều khoản bảo hành vào các file Word xuất ra gửi Chủ đầu tư.",
            )
        )
        r1c1, r1c2 = st.columns([1.35, 1.05], gap="small")
        with r1c1:
            ed_comp = st.text_input(
                "Tên Công ty / Nhà thầu (Letterhead):",
                value=eff_b.company_name or str(pf.get("contractor_name", "") or ""),
                key=f"p7_br_comp_{ver}",
                help="Hiển thị in đậm ở đầu trang và Header của hồ sơ Word.",
            )
        with r1c2:
            ed_tag = st.text_input(
                "Khẩu hiệu / Lĩnh vực (Tagline):",
                value=eff_b.tagline,
                placeholder="VD: Thiết kế Kiến trúc – Kết cấu & Thi công Nhà phố Trọn gói",
                key=f"p7_br_tag_{ver}",
                help="Dòng mô tả ngắn nằm ngay dưới tên công ty ở đầu trang báo giá.",
            )

        r2c1, r2c2, r2c3 = st.columns([1.25, 0.9, 0.85], gap="small")
        with r2c1:
            ed_addr = st.text_input(
                "Địa chỉ văn phòng:",
                value=eff_b.address,
                key=f"p7_br_addr_{ver}",
                help="Địa chỉ trụ sở / chi nhánh hiển thị ở đầu trang Word.",
            )
        with r2c2:
            ed_phone = st.text_input(
                "Hotline / Zalo:",
                value=eff_b.phone,
                key=f"p7_br_phone_{ver}",
                help="Số điện thoại liên hệ của Nhà thầu.",
            )
        with r2c3:
            ed_mst = st.text_input(
                "Mã số thuế (MST):",
                value=eff_b.tax_code,
                key=f"p7_br_mst_{ver}",
                help="Mã số thuế doanh nghiệp (nếu có).",
            )

        r3c1, r3c2 = st.columns([1.0, 1.4], gap="small")
        with r3c1:
            ed_email = st.text_input(
                "Email / Website:",
                value=eff_b.email,
                key=f"p7_br_email_{ver}",
                help="Email hoặc website chính thức của công ty.",
            )
        with r3c2:
            ed_bank = st.text_input(
                "Thông tin tài khoản ngân hàng (in cuối Báo giá):",
                value=eff_b.bank_account,
                placeholder="VD: STK 0123456789 — Vietcombank CN TP.HCM — CTY TNHH XD...",
                key=f"p7_br_bank_{ver}",
                help="Thông tin chuyển khoản đặt cọc / thanh toán theo đợt in trên Báo giá & Chân trang.",
            )

        ed_footer = st.text_input(
            "Dòng chân trang (Footer mỗi trang Word):",
            value=eff_b.footer_text,
            placeholder="VD: Cam kết đúng tiến độ – đúng vật tư – không phát sinh vô lý",
            key=f"p7_br_ftr_{ver}",
            help="Hiển thị căn giữa ở chân mỗi trang hồ sơ Word.",
        )
        t1, t2 = st.columns(2, gap="small")
        with t1:
            ed_terms = st.text_area(
                "Điều khoản phạm vi & hiệu lực báo giá mặc định:",
                value=eff_b.default_quote_terms,
                height=82,
                placeholder="VD: Báo giá có hiệu lực 15 ngày. Đơn giá chưa gồm ép cọc/xin phép xây dựng trừ khi nêu rõ trong bảng.",
                key=f"p7_br_terms_{ver}",
                help="Tự động in thành mục Điều khoản ở cuối file Word Báo giá gửi Chủ đầu tư.",
            )
        with t2:
            ed_warr = st.text_area(
                "Cam kết bảo hành công trình:",
                value=eff_b.warranty_terms,
                height=82,
                placeholder="VD: Bảo hành kết cấu 05 năm; chống thấm 02 năm; phần hoàn thiện & M&E 12 tháng kể từ ngày bàn giao.",
                key=f"p7_br_warr_{ver}",
                help="Chính sách bảo hành in rõ trên file Word Báo giá.",
            )

        lg_c1, lg_c2 = st.columns([1.4, 1.0], gap="small")
        with lg_c1:
            up_logo = st.file_uploader(
                "🖼️ Tải lên Logo Công ty (PNG / JPG — tự nén gọn <480px):",
                type=["png", "jpg", "jpeg", "webp"],
                key=f"p7_br_logo_up_{ver}",
                help="Logo công ty chèn vào góc trái đầu trang hồ sơ Word (khuyên dùng nền trong suốt PNG).",
            )
        with lg_c2:
            if eff_b.logo_b64:
                st.caption(f"✅ Đang có logo: `{eff_b.logo_filename or 'logo.png'}`")
                if st.button("🗑️ Xóa logo hiện tại", key=f"p7_br_logo_clr_{ver}", help="Gỡ ảnh logo khỏi cấu hình thương hiệu dự án."):
                    sm.branding.logo_b64 = ""
                    sm.branding.logo_filename = ""
                    _clear_export_cache()
                    st.rerun()
            else:
                st.caption("Chưa tải logo (hồ sơ Word vẫn in gọn Letterhead bằng chữ nếu điền Tên công ty).")

        def _collect_branding() -> ContractorBrandingConfig:
            logo_b64 = eff_b.logo_b64
            logo_fname = eff_b.logo_filename
            if up_logo is not None:
                logo_b64 = encode_logo_image_to_b64(up_logo.getvalue())
                logo_fname = up_logo.name
            return ContractorBrandingConfig(
                show_branding_on_word=b_on,
                company_name=ed_comp.strip(),
                tagline=ed_tag.strip(),
                address=ed_addr.strip(),
                phone=ed_phone.strip(),
                email=ed_email.strip(),
                tax_code=ed_mst.strip(),
                bank_account=ed_bank.strip(),
                footer_text=ed_footer.strip(),
                default_quote_terms=ed_terms.strip(),
                warranty_terms=ed_warr.strip(),
                logo_filename=logo_fname,
                logo_b64=logo_b64,
            )

        ba1, ba2, ba3 = st.columns([1.2, 1.3, 0.9], gap="small")
        with ba1:
            if st.button("💾 Lưu Thương hiệu cho dự án này", type="primary", width="stretch", key=f"p7_br_save_proj_{ver}", help="Lưu cấu hình Logo & Thương hiệu vào tệp dự án .boq hiện tại."):
                try:
                    sm.branding = _collect_branding()
                    _clear_export_cache()
                    st.success("Đã lưu Thương hiệu & Logo cho dự án hiện tại.")
                    st.rerun()
                except Exception as exc:
                    st.error(f"Lỗi xử lý ảnh logo: {exc}")
        with ba2:
            if st.button("🏢 Lưu làm Thương hiệu Mặc định công ty", width="stretch", key=f"p7_br_save_def_{ver}", help="Lưu làm chuẩn mặc định cho mọi dự án tạo mới (tự đính kèm vào file .g8price)."):
                try:
                    sm.branding = _collect_branding()
                    save_default_contractor_branding(asdict(sm.branding))
                    _clear_export_cache()
                    st.success("Đã lưu làm Thương hiệu Mặc định công ty.")
                    st.rerun()
                except Exception as exc:
                    st.error(f"Lỗi xử lý ảnh logo: {exc}")
        with ba3:
            if st.button("↩️ Xóa mặc định", width="stretch", key=f"p7_br_reset_{ver}", help="Xóa thương hiệu mặc định tùy chỉnh của công ty."):
                reset_default_contractor_branding()
                sm.branding = ContractorBrandingConfig()
                _clear_export_cache()
                st.success("Đã xóa cấu hình thương hiệu tùy chỉnh.")
                st.rerun()


def _render_contractor_thkp_tab(sm: SiteManagementData, pf: Dict[str, Any], ver: int) -> None:
    """Tab A4: Bảng Tổng hợp Kinh phí (THKP — Chế độ Nhà thầu dân dụng) & Chốt Giá trị Hợp đồng."""
    ct = sm.contract
    st.markdown("##### 🧾 Hệ số Tổng hợp Kinh phí — Chế độ Nhà thầu dân dụng")
    f1, f2, f3, f4, f5 = st.columns(5, gap="small")
    with f1:
        sm.quote_overhead_pct = float(
            st.number_input(
                "Chi phí chung / QL (%):",
                min_value=0.0,
                max_value=30.0,
                value=float(sm.quote_overhead_pct or 0.0),
                step=0.5,
                key=f"p7_q_ov_{ver}",
                help="Chi phí quản lý công trường, chỉ huy trưởng, bảo hiểm, điện nước tạm (thường 3%–8%).",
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
                help="Dự phòng trượt giá / phát sinh kỹ thuật (cải tạo khuyến nghị 5%–10%).",
            )
        )
    with f3:
        sm.quote_profit_pct = float(
            st.number_input(
                "Lợi nhuận nhà thầu (%):",
                min_value=0.0,
                max_value=40.0,
                value=float(getattr(sm, "quote_profit_pct", 0.0) or 0.0),
                step=0.5,
                key=f"p7_q_prof_{ver}",
                help="Biên lợi nhuận nhà thầu tính trên giá thành thi công (thường 6%–15% tùy quy mô).",
            )
        )
    with f4:
        sm.quote_discount_vnd = float(
            st.number_input(
                "Chiết khấu (VNĐ):",
                min_value=0.0,
                max_value=50_000_000_000.0,
                value=float(sm.quote_discount_vnd or 0.0),
                step=5_000_000.0,
                key=f"p7_q_disc_{ver}",
                help="Khoản giảm trừ thương mại ưu đãi Chủ đầu tư trước VAT.",
            )
        )
    with f5:
        sm.quote_vat_pct = float(
            st.number_input(
                "Thuế VAT (%):",
                min_value=0.0,
                max_value=20.0,
                value=float(sm.quote_vat_pct or 0.0),
                step=1.0,
                key=f"p7_q_vat_{ver}",
                help="Thuế suất GTGT áp lên tổng báo giá.",
            )
        )

    thkp = compute_contractor_thkp(sm, total_floor_area_m2=float(pf.get("total_floor_area_m2", 0.0) or 0.0))
    bd_now = thkp["breakdown"]
    st.dataframe(pd.DataFrame(thkp["rows"]), width="stretch", hide_index=True)

    sm.quote_show_split_in_export = bool(
        st.checkbox(
            "📄 Xuất Word tách riêng cột ĐG Vật tư / ĐG Nhân công / ĐG Máy (bỏ chọn để gộp 1 cột Đơn giá gọn gửi Khách hàng)",
            value=bool(getattr(sm, "quote_show_split_in_export", True)),
            key=f"p7_q_exp_split_{ver}",
            help="Tích chọn để in minh bạch cơ cấu Vật tư – Nhân công – Máy; bỏ tích để in gọn 1 cột Đơn giá gửi Chủ đầu tư.",
        )
    )

    _render_contractor_branding_box(sm, pf, ver)

    sum_c1, sum_c2 = st.columns([1.45, 1.15], gap="medium")
    with sum_c1:
        st.caption(
            f"📌 **Hệ số quy đổi Đơn giá dự thầu:** `×{bd_now['bid_markup_factor']:.3f}` so với chi phí trực tiếp | "
            f"**Giá chốt hiệu lực ({'Theo m²' if sm.quote_pricing_method == QUOTE_PRICING_METHODS[1] else 'BOQ G8'}):** "
            f"**{_fmt_vnd(bd_now['grand_total_vnd'])}**"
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
                    help="Đơn giá nhận thầu trên 1 m² diện tích xây dựng quy đổi.",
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
                _bump_editor_revs()
                st.success("Đã đồng bộ lại bảng quy đổi diện tích từ hồ sơ công trình.")
                st.rerun()

        pkg_info = QUOTE_PACKAGE_PRESETS.get(sm.quote_package_tier, {})
        if pkg_info:
            st.info(
                f"📌 **Phạm vi gói `{sm.quote_package_tier}`:** {pkg_info['scope_note']}\n\n"
                f"🧱 **Vật tư tham chiếu:** {pkg_info['specs']}"
            )

    m2_s = compute_m2_quote_summary(sm)
    ed_rev = int(st.session_state.get("_p7_q_ed_rev", 0))
    m2_ed_df = st.data_editor(
        pd.DataFrame(
            [
                {
                    "Mã": a.area_id,
                    "Hạng mục diện tích": a.part_name,
                    "DT thực (m²)": round(a.base_area_m2, 2),
                    "Hệ số (%)": round(a.coeff_pct, 1),
                    "DT quy đổi (m²)": round(a.converted_area_m2, 2),
                    "Thành tiền (đ)": int(round(a.converted_area_m2 * m2_s["unit_price_vnd"], 0)),
                    "Ghi chú": a.note,
                }
                for a in sm.quote_area_items
            ]
        ),
        column_config={
            "Mã": st.column_config.TextColumn("Mã", disabled=True, width="small"),
            "Hạng mục diện tích": st.column_config.TextColumn("Hạng mục diện tích", width="medium"),
            "DT thực (m²)": st.column_config.NumberColumn("DT thực (m²)", min_value=0.0, format="%.2f", width="small"),
            "Hệ số (%)": st.column_config.NumberColumn("Hệ số (%)", min_value=0.0, max_value=300.0, step=5.0, format="%.0f", width="small"),
            "DT quy đổi (m²)": st.column_config.NumberColumn("DT quy đổi (m²)", disabled=True, format="%.2f", width="small"),
            "Thành tiền (đ)": st.column_config.NumberColumn("Thành tiền (đ)", disabled=True, format=_VND_FMT, width="small"),
            "Ghi chú": st.column_config.TextColumn("Ghi chú", width="medium"),
        },
        hide_index=True,
        width="stretch",
        key=f"p7_m2_ed_{ed_rev}_{ver}",
    )

    if st.button("💾 Lưu chỉnh sửa bảng quy đổi m²", type="primary", key=f"p7_m2_save_tbl_{ver}", help="Lưu trực tiếp các thay đổi diện tích và hệ số % vừa sửa trên bảng."):
        for i, a in enumerate(sm.quote_area_items):
            if i >= len(m2_ed_df):
                break
            r = m2_ed_df.iloc[i]
            a.part_name = str(r["Hạng mục diện tích"] or a.part_name).strip() or a.part_name
            a.raw_area_m2 = max(0.0, float(r["DT thực (m²)"] or 0.0))
            a.coeff_pct = max(0.0, min(300.0, float(r["Hệ số (%)"] or 0.0)))
            a.note = str(r["Ghi chú"] or "").strip()
        _clear_export_cache()
        _bump_editor_revs()
        st.success("Đã lưu bảng quy đổi diện tích theo m².")
        st.rerun()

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
            f"({diff_v / 1e6:+,.1f} triệu đ)."
        )
    elif diff_p < -8.0:
        st.success(
            f"✅ **Biên an toàn tốt:** Báo giá theo m² đang cao hơn Dự toán chi tiết BOQ **{abs(diff_p):.1f}%** "
            f"({abs(diff_v) / 1e6:,.1f} triệu đ dự phòng)."
        )

    with st.expander("➕ Thêm hạng mục quy đổi diện tích mới (Sân trước, Giàn lam, Mái ngói...)", expanded=False):
        na1, na2, na3, na4 = st.columns([1.4, 0.85, 0.8, 1.3])
        with na1:
            na_name = st.text_input("Tên hạng mục mới:", value="Sân trước & hàng rào", key=f"p7_m2n_n_{ver}", help="Ví dụ: Sân trước (50%), Sân thượng có giàn lam (65%), Mái ngói (70%)...")
        with na2:
            na_raw = float(st.number_input("DT thực (m²):", min_value=0.0, max_value=100_000.0, value=15.0, step=1.0, key=f"p7_m2n_r_{ver}", help="Diện tích đo đạc thực tế (m²)."))
        with na3:
            na_coeff = float(st.number_input("Hệ số (%):", min_value=0.0, max_value=300.0, value=50.0, step=5.0, key=f"p7_m2n_c_{ver}", help="Hệ số quy đổi diện tích tính tiền (%)."))
        with na4:
            na_note = st.text_input("Ghi chú:", value="Tính 50% diện tích sân có đổ nền & lát gạch", key=f"p7_m2n_nt_{ver}", help="Ghi chú gửi Chủ đầu tư.")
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
                _bump_editor_revs()
                st.rerun()


def render_professional_quote_panel(
    info: ProjectInfo,
    boq_report: Any,
    pf: Dict[str, Any],
    ver: int,
) -> None:
    """Hiển thị Phần A — Hệ thống Dự toán & Báo giá kiểu G8 (1 Bộ Định mức dùng chung, Chế độ Nhà thầu dân dụng)."""
    sm: SiteManagementData = info.site_management
    n_st = int(pf.get("num_stories", 4) or 4)

    render_zone_header(
        "📋 Phần A — Dự Toán & Báo Giá Thi Công Chuẩn G8 (1 Bộ Định mức Dùng chung • Nhà thầu dân dụng)",
        "input",
        "Liên kết động 5 bảng chuẩn G8: Giá gốc VT/NC/Máy → Tiên lượng tách Tầng & Cấu kiện → Chiết tính & THVT → THKP Nhà thầu → Đối chiếu m².",
    )

    with st.container(border=True):
        cfg1, cfg2, cfg3 = st.columns([1.05, 1.25, 1.3], gap="small")
        with cfg1:
            pt_idx = QUOTE_PROJECT_TYPES.index(sm.quote_project_type) if sm.quote_project_type in QUOTE_PROJECT_TYPES else 0
            new_pt = st.selectbox(
                "🏗️ Loại hình công trình:",
                QUOTE_PROJECT_TYPES,
                index=pt_idx,
                key=f"p7_q_ptype_{ver}",
                help="Chọn Xây mới nhà phố hoặc Sửa chữa – Cải tạo.",
            )
            if new_pt != sm.quote_project_type:
                sm.quote_project_type = new_pt
                info.project_type = new_pt
                _clear_export_cache()
        with cfg2:
            pm_idx = QUOTE_PRICING_METHODS.index(sm.quote_pricing_method) if sm.quote_pricing_method in QUOTE_PRICING_METHODS else 0
            new_pm = st.selectbox(
                "🧮 Phương thức chốt giá gửi CĐT:",
                QUOTE_PRICING_METHODS,
                index=pm_idx,
                key=f"p7_q_pmethod_{ver}",
                help="Chọn phương thức chính để lấy Tổng Báo Giá đồng bộ sang Hợp đồng.",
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
                help="Hệ số điều chỉnh cho nhà hẻm nhỏ hoặc sửa chữa cuốn chiếu / ngoài giờ.",
            )
            if new_clbl != sm.quote_condition_label:
                sm.quote_condition_label = new_clbl
                sm.quote_condition_factor = float(SITE_CONDITION_PRESETS[new_clbl])
                _clear_export_cache()

        act1, act2, act3, act4 = st.columns([0.75, 1.25, 1.2, 0.95], gap="small")
        with act1:
            new_cfac = float(
                st.number_input(
                    "HS ĐK thi công:",
                    min_value=0.5,
                    max_value=2.5,
                    value=float(sm.quote_condition_factor or 1.0),
                    step=0.02,
                    key=f"p7_q_cfac_{ver}",
                    help="1.00 = đường lớn bình thường; 1.06–1.12 = hẻm nhỏ; 1.15–1.25 = cải tạo ngoài giờ.",
                )
            )
            if abs(new_cfac - float(sm.quote_condition_factor or 1.0)) > 1e-4:
                sm.quote_condition_factor = new_cfac
                _clear_export_cache()
        with act2:
            st.markdown("<div style='height:1.7rem'></div>", unsafe_allow_html=True)
            if st.button(
                "🏗️ Khởi tạo Xây mới theo Tầng (G8)",
                width="stretch",
                type="primary" if sm.quote_project_type == QUOTE_PROJECT_TYPES[0] else "secondary",
                key=f"p7_q_init_newbuild_{ver}",
                help="Sinh bảng báo giá Xây mới tách riêng Móng/Cột/Dầm–Sàn/Thang cho từng tầng và chiết tính ngay theo Bảng Giá gốc G8.",
            ):
                sm.quote_project_type = QUOTE_PROJECT_TYPES[0]
                info.project_type = QUOTE_PROJECT_TYPES[0]
                sm.quote_items = generate_floor_detailed_new_build_items(
                    info,
                    boq_report,
                    pf,
                    default_multiplier=sm.quote_rough_factor,
                    high_floor_labor_pct=float(sm.quote_high_floor_pct or 0.0),
                )
                recalculate_quote_from_g8_master(sm, num_stories=n_st)
                sm.quote_area_items = generate_default_m2_area_items(info, pf)
                sm.quote_boq_sync_signature = str((getattr(boq_report, "kpi", None) or {}).get("final_sync_signature", "") or "")
                _clear_export_cache()
                _bump_editor_revs()
                st.success(f"Đã khởi tạo {len(sm.quote_items)} hạng mục Xây mới tách từng tầng chuẩn G8.")
                st.rerun()
        with act3:
            st.markdown("<div style='height:1.7rem'></div>", unsafe_allow_html=True)
            if st.button(
                "🛠️ Khởi tạo Sửa chữa – Cải tạo (G8)",
                width="stretch",
                type="primary" if sm.quote_project_type == QUOTE_PROJECT_TYPES[1] else "secondary",
                key=f"p7_q_init_reno_{ver}",
                help="Sinh bộ Báo giá Sửa chữa – Cải tạo tách theo từng tầng và chiết tính ngay theo Bảng Giá gốc G8.",
            ):
                sm.quote_project_type = QUOTE_PROJECT_TYPES[1]
                info.project_type = QUOTE_PROJECT_TYPES[1]
                sm.quote_pricing_method = QUOTE_PRICING_METHODS[0]
                sm.quote_items = generate_floor_detailed_renovation_items(
                    pf,
                    default_multiplier=sm.quote_rough_factor,
                    high_floor_labor_pct=float(sm.quote_high_floor_pct or 0.0),
                )
                recalculate_quote_from_g8_master(sm, num_stories=n_st)
                if sm.quote_condition_factor < 1.05:
                    sm.quote_condition_label = "Cải tạo cuốn chiếu / nhà đang ở / thi công ngoài giờ"
                    sm.quote_condition_factor = 1.12
                _clear_export_cache()
                _bump_editor_revs()
                st.success(f"Đã khởi tạo {len(sm.quote_items)} hạng mục Sửa chữa – Cải tạo tách tầng chuẩn G8.")
                st.rerun()
        with act4:
            st.markdown("<div style='height:1.7rem'></div>", unsafe_allow_html=True)
            if st.button(
                "🔄 Tính lại Giá G8",
                width="stretch",
                key=f"p7_q_recalc_g8_top_{ver}",
                help="Tính lại toàn bộ đơn giá các công tác theo Bảng Giá gốc & Định mức dùng chung hiện hành.",
            ):
                n_u = recalculate_quote_from_g8_master(sm, num_stories=n_st)
                _clear_export_cache()
                _bump_editor_revs()
                st.success(f"Đã chiết tính lại {n_u} công tác theo Bảng Giá gốc G8.")
                st.rerun()

    # Nhắc 1 bấm nâng cấp nếu hồ sơ cũ đang ở dạng gộp 'Toàn nhà'
    if sm.quote_items and all((getattr(q, "floor_zone", "Toàn nhà") or "Toàn nhà") == "Toàn nhà" for q in sm.quote_items):
        st.info(
            "💡 **Hồ sơ báo giá này đang ở dạng gộp `Toàn nhà` cũ.** "
            "Bấm nút **🏗️ Khởi tạo Xây mới theo Tầng (G8)** (hoặc **🛠️ Khởi tạo Sửa chữa – Cải tạo (G8)**) phía trên để tự động tách chi tiết Móng, Cột, Dầm–Sàn theo từng tầng."
        )

    # KPI Tổng quan
    bd = compute_detailed_quote_breakdown(sm, total_floor_area_m2=float(pf.get("total_floor_area_m2", 0.0) or 0.0))
    dir_sub = max(1.0, float(bd["direct_subtotal_vnd"] or 1.0))
    mat_pct = bd["material_total_vnd"] * 100.0 / dir_sub
    lab_mac_vnd = bd["labor_total_vnd"] + bd["machine_total_vnd"]
    lab_mac_pct = lab_mac_vnd * 100.0 / dir_sub

    k1, k2, k3, k4 = st.columns(4)
    k1.metric(
        "💰 Tổng Báo Giá hiệu lực",
        _fmt_vnd(bd["grand_total_vnd"]),
        f"{'Theo m²' if sm.quote_pricing_method == QUOTE_PRICING_METHODS[1] else 'Dự toán G8'} • VAT {_fmt_vnd(bd['vat_vnd'])}",
    )
    k2.metric("🧱 Tổng Vật tư (VL)", _fmt_vnd(bd["material_total_vnd"]), f"{mat_pct:.1f}% trực tiếp")
    k3.metric("👷 Tổng Nhân công & Máy", _fmt_vnd(lab_mac_vnd), f"NC {_fmt_vnd(bd['labor_total_vnd'])} ({lab_mac_pct:.1f}%)")
    k4.metric("📐 Đơn giá BQ / m²", _fmt_vnd(bd["unit_price_per_m2_vnd"]), f"Sàn: {pf['total_floor_area_m2']:.1f} m²")

    # 5 Tab liên hoàn chuẩn G8
    t_work, t_base, t_thvt, t_thkp, t_m2 = st.tabs(
        [
            "📋 A1. Tiên lượng Công trình (Tách Tầng)",
            "💰 A1b. Giá gốc VT–NC–Máy & Định mức",
            "🧱 A3. Tổng hợp Định mức Vật tư & Ngày công (THVT)",
            "🧾 A4. Tổng hợp Kinh phí (THKP)",
            "📐 A2. Báo giá theo m² xây dựng & Đối chiếu BOQ",
        ]
    )

    with t_work:
        render_quick_entry_and_hm_bar(sm, info, boq_report, pf, ver)
        if sm.quote_items or sm.mode == "linked":
            _render_bulk_price_updater(sm, pf, ver)
            if sm.quote_project_type == QUOTE_PROJECT_TYPES[1]:
                ordered_phases = ["Phá dỡ & Chuẩn bị", "Gia cố & Cải tạo", "Phần Hoàn Thiện"]
                if any(q.phase == "Phần Thô" for q in sm.quote_items):
                    ordered_phases.insert(1, "Phần Thô")
            else:
                ordered_phases = ["Phần Thô", "Phần Hoàn Thiện"]
                for extra_ph in ("Phá dỡ & Chuẩn bị", "Gia cố & Cải tạo"):
                    if any(q.phase == extra_ph for q in sm.quote_items):
                        ordered_phases.append(extra_ph)
            if sm.mode == "standalone":
                present = [ph for ph in ordered_phases if any(q.phase == ph for q in sm.quote_items)]
                for q in sm.quote_items:
                    if q.phase and q.phase not in present:
                        present.append(q.phase)
                ordered_phases = present or ordered_phases[:1]
            for idx_p, ph in enumerate(ordered_phases):
                _render_phase_table_and_editor(sm, info, boq_report, pf, ph, tag=f"ph{idx_p}", ver=ver)
            render_inline_norm_inspector_and_concrete_swap(sm, pf, ver)

    with t_base:
        _render_g8_base_prices_and_norms_tab(sm, pf, ver)

    with t_thvt:
        _render_resource_norms_tab(sm, pf, bd, ver)

    with t_thkp:
        _render_contractor_thkp_tab(sm, pf, ver)

    with t_m2:
        _render_m2_pricing_tab(sm, info, pf, bd, ver)
