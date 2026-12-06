"""Giao diện Phần A — Bảng Báo Giá Thi Công Chi Tiết theo Tầng–Cấu kiện (Nhập trực tiếp như Excel, tách VT/NC/Máy, Định mức & m²)."""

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
    apply_bulk_unit_price_update,
    build_quote_item_from_norm,
    compute_detailed_quote_breakdown,
    compute_m2_quote_summary,
    generate_default_m2_area_items,
    generate_floor_detailed_new_build_items,
    generate_floor_detailed_renovation_items,
)
from models.project_model import ProjectInfo
from models.site_management_model import QuoteAreaItem, QuoteLineItem, SiteManagementData
from ui.ui_helpers import render_zone_header

UNIT_OPTIONS: List[str] = ["m²", "m³", "kg", "md", "lỗ", "tầng", "phòng", "bộ", "cái", "trọn gói", "chuyến", "tấn"]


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
                    help="Tự động cộng thêm % đơn giá Nhân công cho các tầng từ Tầng 3 trở lên (VD: 5% -> T3 +5%, T4 +10%, Mái +15%).",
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
                else:
                    n_upd = 0
                    for q in groups[sel_key]:
                        q.material_unit_price_vnd = bk_mat
                        q.labor_unit_price_vnd = bk_lab
                        q.machine_unit_price_vnd = bk_mac
                        q.sync_unit_price_from_components(force=True)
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
    """Hiển thị 1 giai đoạn bằng bảng nhập trực tiếp st.data_editor 9 cột gọn (không cần kéo ngang)."""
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
                sync_lbl = "🔄 Đồng bộ lại Phần Thô theo Tầng từ BOQ Bước 5" if is_linked else "🔄 Tạo lại Phần Thô tách Tầng–Cấu kiện"
                if st.button(
                    sync_lbl,
                    type="primary",
                    width="stretch",
                    key=f"p7_q_sync_rough_{ver}",
                    help="Khởi tạo lại toàn bộ hạng mục Phần Thô tách riêng Móng/Cột/Dầm–Sàn/Thang theo từng tầng từ BOQ Bước 5.",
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
                    _clear_export_cache()
                    _bump_editor_revs()
                    st.success(f"Đã cập nhật {len(new_r)} hạng mục Phần Thô tách theo từng tầng & cấu kiện.")
                    st.rerun()

        if phase_items:
            st.caption(
                f"📊 Cơ cấu **{phase}**: Vật tư **{_fmt_vnd(sum_mat)}** • Nhân công **{_fmt_vnd(sum_lab)}** • "
                f"Máy **{_fmt_vnd(sum_mac)}** • **Tổng: {_fmt_vnd(sum_tot)}** "
                f"*(Click trực tiếp vào ô KL / Đơn giá để sửa như Excel, xong bấm «Lưu bảng»)*"
            )

            # Thanh lọc nhanh theo Tầng & Nhóm + công tắc mở cột chi tiết Định mức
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
                    "🔍 Hiện cột Mã ĐM, Hệ số & Định mức",
                    value=False,
                    key=f"p7_q_show_det_{tag}_{ver}",
                    help="Mặc định ẩn để 9 cột chính (KL & Đơn giá) gọn trong 1 màn hình không cần kéo ngang. Bật khi cần sửa mã định mức hoặc hệ số nhân.",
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
                    row: Dict[str, Any] = {
                        "✓": bool(getattr(q, "included", True)),
                        "Tầng": str(getattr(q, "floor_zone", "Toàn nhà") or "Toàn nhà"),
                        "Hạng mục": str(q.item_name or ""),
                        "ĐVT": str(q.unit or "m²"),
                        "KL": round(float(q.base_qty or 0.0), 2),
                        "ĐG Vật tư": int(round(float(q.material_unit_price_vnd or 0.0))),
                        "ĐG Nhân công": int(round(float(q.labor_unit_price_vnd or 0.0))),
                        "ĐG Máy": int(round(float(q.machine_unit_price_vnd or 0.0))),
                        "Thành tiền": int(round(float(q.total_vnd or 0.0))),
                    }
                    if show_detail:
                        row["Mã"] = str(q.line_id or "")
                        row["Mã ĐM"] = str(q.norm_code or "")
                        row["Nhóm"] = str(q.category or "")
                        row["Hệ số"] = round(float(q.multiplier or 1.0), 2)
                        row["Định mức / Quy cách"] = str(q.norm_summary or q.spec_note or "")
                    rows_data.append(row)

                col_cfg: Dict[str, Any] = {
                    "✓": st.column_config.CheckboxColumn("✓", width="small", help="Bỏ tích để tạm loại hạng mục khỏi tổng tiền mà không xóa dòng."),
                    "Tầng": st.column_config.TextColumn("Tầng", width="small", help="Tầng hoặc khu vực thi công (có thể sửa thành tên phòng)."),
                    "Hạng mục": st.column_config.TextColumn("Hạng mục", width="medium", help="Tên hạng mục công tác (ngắn gọn, rõ cấu kiện)."),
                    "ĐVT": st.column_config.SelectboxColumn("ĐVT", options=eff_units, width="small", help="Đơn vị tính."),
                    "KL": st.column_config.NumberColumn("KL", min_value=0.0, format="%.2f", width="small", help="Khối lượng gốc đo bóc."),
                    "ĐG Vật tư": st.column_config.NumberColumn("ĐG Vật tư", min_value=0, step=5000, format="%d", width="small", help="Đơn giá Vật tư (VNĐ/ĐVT)."),
                    "ĐG Nhân công": st.column_config.NumberColumn("ĐG Nhân công", min_value=0, step=5000, format="%d", width="small", help="Đơn giá Nhân công (VNĐ/ĐVT)."),
                    "ĐG Máy": st.column_config.NumberColumn("ĐG Máy", min_value=0, step=5000, format="%d", width="small", help="Đơn giá Máy thi công/Phụ trợ (VNĐ/ĐVT)."),
                    "Thành tiền": st.column_config.NumberColumn("Thành tiền", disabled=True, format="%d", width="small", help="Tự động tính sau khi bấm Lưu bảng (= KL × Hệ số × Tổng ĐG)."),
                }
                if show_detail:
                    col_cfg.update(
                        {
                            "Mã": st.column_config.TextColumn("Mã", disabled=True, width="small"),
                            "Mã ĐM": st.column_config.TextColumn("Mã ĐM", width="small", help="Mã định mức TT 12/2021 hoặc cải tạo."),
                            "Nhóm": st.column_config.TextColumn("Nhóm", width="small", help="Nhóm hạng mục."),
                            "Hệ số": st.column_config.NumberColumn("Hệ số", min_value=0.0, max_value=10.0, step=0.05, format="%.2f", width="small"),
                            "Định mức / Quy cách": st.column_config.TextColumn("Định mức / Quy cách", width="medium"),
                        }
                    )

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
                        help="Lưu mọi chỉnh sửa về tích chọn, Tầng, Khối lượng và Đơn giá VT/NC/Máy vừa nhập trực tiếp trên bảng.",
                    ):
                        for row_i, (orig_idx, _) in enumerate(filtered):
                            if row_i >= len(edited_df):
                                break
                            r = edited_df.iloc[row_i]
                            q = sm.quote_items[orig_idx]
                            q.included = bool(r["✓"])
                            q.floor_zone = str(r["Tầng"] or "Toàn nhà").strip() or "Toàn nhà"
                            q.item_name = str(r["Hạng mục"] or q.item_name).strip() or q.item_name
                            q.unit = str(r["ĐVT"] or q.unit).strip() or q.unit
                            q.base_qty = max(0.0, float(r["KL"] or 0.0))
                            q.material_unit_price_vnd = max(0.0, float(r["ĐG Vật tư"] or 0.0))
                            q.labor_unit_price_vnd = max(0.0, float(r["ĐG Nhân công"] or 0.0))
                            q.machine_unit_price_vnd = max(0.0, float(r["ĐG Máy"] or 0.0))
                            if show_detail:
                                q.norm_code = str(r["Mã ĐM"] or "").strip()
                                q.category = str(r["Nhóm"] or q.category).strip() or q.category
                                q.multiplier = max(0.0, float(r["Hệ số"] if pd.notna(r["Hệ số"]) else 1.0))
                                q.norm_summary = str(r["Định mức / Quy cách"] or "").strip()
                            q.sync_unit_price_from_components(force=True)
                        _clear_export_cache()
                        _bump_editor_revs()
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

        # Form thêm mới hạng mục (chọn từ Thư viện 48 Định mức hoặc Tự nhập, có chọn Tầng/Khu vực)
        with st.expander(f"➕ Thêm hạng mục vào {phase} (Chọn nhanh từ Thư viện {len(CONSTRUCTION_NORM_CATALOG)} Định mức hoặc Tự nhập)", expanded=False):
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
                    "📚 Chọn từ Thư viện Định mức (tự điền sẵn VT / NC / Máy):",
                    norm_choices,
                    key=f"p7_qpn_lib_{tag}_{ver}",
                    help="Chọn công tác có sẵn để tự điền đơn giá tách Vật tư, Nhân công, Máy và định mức thi công.",
                )
            with a_c2:
                add_zone = st.selectbox(
                    "🏢 Thuộc Tầng / Khu vực:",
                    default_zones,
                    key=f"p7_qpn_zone_{tag}_{ver}",
                    help="Gắn tầng hoặc khu vực cho hạng mục sắp thêm (sau khi thêm vẫn có thể sửa tự do trên bảng).",
                )

            chosen_code = chosen_norm_lbl.split("|", 1)[0].strip() if chosen_norm_lbl != norm_choices[0] else ""
            preset = NORM_BY_CODE.get(chosen_code)

            if preset is not None:
                st.caption(
                    f"📌 **Định mức `{preset['norm_code']}`:** {preset['norm_summary']} | "
                    f"VT: **{_fmt_vnd(preset['material_unit_price_vnd'])}** • NC: **{_fmt_vnd(preset['labor_unit_price_vnd'])}** • "
                    f"Máy: **{_fmt_vnd(preset['machine_unit_price_vnd'])}** / {preset['unit']}"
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
                            floor_zone=add_zone,
                        )
                        sm.quote_items.append(new_item)
                        _clear_export_cache()
                        _bump_editor_revs()
                        st.success(f"Đã thêm `{new_item.line_id}` ({chosen_code}) vào {add_zone}.")
                        st.rerun()
            else:
                n1, n2, n3 = st.columns([1.4, 1.0, 0.9])
                with n1:
                    n_name = st.text_input("Tên hạng mục mới:", value="", key=f"p7_qpn_name_{tag}_{ver}", help="Nhập tên công tác bổ sung.")
                with n2:
                    n_spec = st.text_input("Quy cách / Định mức:", value="", key=f"p7_qpn_spec_{tag}_{ver}", help="Quy cách vật tư hoặc định mức áp dụng.")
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
                if st.button(f"➕ Thêm hạng mục tự nhập vào {add_zone}", type="primary", key=f"p7_qpn_add_{tag}_{ver}", help="Lưu hạng mục tự nhập vào bảng báo giá."):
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
                                source="Tự nhập",
                                boq_link_key="finish" if phase == "Phần Hoàn Thiện" else "other",
                            )
                        )
                        _clear_export_cache()
                        _bump_editor_revs()
                        st.success(f"Đã thêm «{n_name.strip()}» vào {add_zone}.")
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
            "Thành tiền (đ)": st.column_config.NumberColumn("Thành tiền (đ)", disabled=True, format="%d", width="small"),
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
            f"({diff_v / 1e6:+,.1f} triệu đ). Nếu ký trọn gói theo m², nhà thầu nên rà soát lại đơn giá/m² hoặc phạm vi vật tư hoàn thiện."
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


def _render_resource_norms_tab(sm: SiteManagementData, bd: Dict[str, Any], ver: int) -> None:
    """Tab A3: Tổng hợp Định mức Vật tư, Ngày công & Tổng hợp chi phí theo từng Tầng (Nội bộ nhà thầu)."""
    res_rows = analyze_quote_resource_norms(sm)
    active_all = [q for q in (sm.quote_items or []) if getattr(q, "included", True)]
    n_norm = sum(1 for q in active_all if q.norm_code and q.norm_code in NORM_BY_CODE)
    tot_days = sum(float(r["Tổng hao phí"]) for r in res_rows if r["Nhóm hao phí"] == "Nhân công")
    n_mats = sum(1 for r in res_rows if r["Nhóm hao phí"] == "Vật tư")

    c1, c2, c3 = st.columns(3)
    c1.metric("📋 Hạng mục gắn định mức", f"{n_norm} / {len(active_all)} mục", "Tự động phân tích hao phí")
    c2.metric("🧱 Chủng loại vật tư tổng hợp", f"{n_mats} loại", "Dự trù đặt hàng & kiểm soát giá vốn")
    c3.metric("👷 Tổng ngày công dự kiến", f"{tot_days:,.1f} công", f"≈ {tot_days / 26.0:.1f} tháng-người")

    floor_totals = bd.get("floor_totals") or {}
    if floor_totals:
        st.markdown("##### 🏢 Tổng hợp chi phí trực tiếp theo từng Tầng / Khu vực")
        ft_rows = []
        tot_direct = max(1.0, float(bd.get("direct_subtotal_vnd", 1.0) or 1.0))
        for fz, val in floor_totals.items():
            fz_items = [q for q in active_all if (getattr(q, "floor_zone", "Toàn nhà") or "Toàn nhà") == fz]
            ft_rows.append(
                {
                    "Tầng / Khu vực": fz,
                    "Số hạng mục": len(fz_items),
                    "Vật tư (đ)": int(sum(q.material_total_vnd for q in fz_items)),
                    "Nhân công (đ)": int(sum(q.labor_total_vnd for q in fz_items)),
                    "Máy (đ)": int(sum(q.machine_total_vnd for q in fz_items)),
                    "Tổng cộng (đ)": int(val),
                    "Tỷ trọng (%)": round(val * 100.0 / tot_direct, 1),
                }
            )
        st.dataframe(pd.DataFrame(ft_rows), width="stretch", hide_index=True)

    st.markdown("##### 🧱 Tổng hợp nhu cầu Vật tư, Ngày công & Ca máy toàn công trình")
    if res_rows:
        st.dataframe(pd.DataFrame(res_rows), width="stretch", hide_index=True)
    else:
        st.info("Chưa có hạng mục nào gắn mã định mức chuẩn.")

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
    """Hiển thị toàn bộ Phần A — Bảng Báo Giá Thi Công Chi Tiết theo Tầng–Cấu kiện (Xây mới & Cải tạo)."""
    sm: SiteManagementData = info.site_management
    ct = sm.contract

    render_zone_header(
        "📋 Phần A — Bảng Báo Giá Thi Công Chi Tiết theo Tầng & Cấu Kiện (Xây mới & Cải tạo)",
        "input",
        "Tách riêng Móng • Cột • Dầm–Sàn chung • Cầu thang & từng tầng • Nhập trực tiếp KL & Đơn giá VT/NC/Máy ngay trên bảng như Excel.",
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
                help="Chọn Xây mới nhà phố hoặc Sửa chữa – Cải tạo để nạp đúng bộ đầu việc tách tầng và định mức.",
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
                help="Chọn phương thức chính để lấy Tổng Báo Giá đồng bộ sang Hợp đồng (vẫn hiển thị song song cả 2 để đối chiếu).",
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
                help="Hệ số điều chỉnh cho nhà hẻm nhỏ trung chuyển vật tư hoặc sửa chữa cuốn chiếu / ngoài giờ.",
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
                "🏗️ Khởi tạo Báo giá Xây mới chi tiết theo Tầng–Cấu kiện",
                width="stretch",
                type="primary" if sm.quote_project_type == QUOTE_PROJECT_TYPES[0] else "secondary",
                key=f"p7_q_init_newbuild_{ver}",
                help="Sinh bảng báo giá tách riêng BT/Thép/VK Móng, Cột, Dầm–Sàn chung, Cầu thang, Xây tô, M&E và Hoàn thiện cho từng tầng (khớp 100% BOQ Bước 5 nếu chạy 6 bước).",
            ):
                sm.quote_project_type = QUOTE_PROJECT_TYPES[0]
                sm.quote_items = generate_floor_detailed_new_build_items(
                    info,
                    boq_report,
                    pf,
                    default_multiplier=sm.quote_rough_factor,
                    high_floor_labor_pct=float(sm.quote_high_floor_pct or 0.0),
                )
                sm.quote_area_items = generate_default_m2_area_items(info, pf)
                sm.quote_boq_sync_signature = str((getattr(boq_report, "kpi", None) or {}).get("final_sync_signature", "") or "")
                _clear_export_cache()
                _bump_editor_revs()
                st.success(f"Đã khởi tạo {len(sm.quote_items)} hạng mục Báo giá Xây mới chi tiết theo từng tầng & cấu kiện.")
                st.rerun()
        with act3:
            st.markdown("<div style='height:1.7rem'></div>", unsafe_allow_html=True)
            if st.button(
                "🛠️ Khởi tạo Sửa chữa – Cải tạo tách theo Tầng",
                width="stretch",
                type="primary" if sm.quote_project_type == QUOTE_PROJECT_TYPES[1] else "secondary",
                key=f"p7_q_init_reno_{ver}",
                help="Sinh bộ Báo giá Sửa chữa – Cải tạo tách theo từng tầng (Tầng 1..N, Mái, Chung/Chuẩn bị) gồm Phá dỡ, Xà bần, Khoan cấy thép, Sàn giả, Chống thấm, M&E & Hoàn thiện.",
            ):
                sm.quote_project_type = QUOTE_PROJECT_TYPES[1]
                sm.quote_pricing_method = QUOTE_PRICING_METHODS[0]
                sm.quote_items = generate_floor_detailed_renovation_items(
                    pf,
                    default_multiplier=sm.quote_rough_factor,
                    high_floor_labor_pct=float(sm.quote_high_floor_pct or 0.0),
                )
                if sm.quote_condition_factor < 1.05:
                    sm.quote_condition_label = "Cải tạo cuốn chiếu / nhà đang ở / thi công ngoài giờ"
                    sm.quote_condition_factor = 1.12
                _clear_export_cache()
                _bump_editor_revs()
                st.success(f"Đã khởi tạo {len(sm.quote_items)} hạng mục Sửa chữa – Cải tạo tách theo từng tầng.")
                st.rerun()

    # 2. KPI Tổng quan tách Vật tư / Nhân công / Máy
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
            "Bấm nút **🔄 Đồng bộ lại Phần Thô theo Tầng từ BOQ Bước 5** trong Tab A1 để cập nhật khớp 100%."
        )

    # 3. 3 Tab chuyên sâu của Bảng Báo giá
    t_boq, t_m2, t_norm = st.tabs(
        [
            "📋 A1. Báo giá Chi tiết theo Tầng (Nhập trực tiếp VT / NC / Máy)",
            "📐 A2. Báo giá theo m² xây dựng & Đối chiếu BOQ",
            "🧱 A3. Tổng hợp Định mức Vật tư & Ngày công (Nội bộ)",
        ]
    )

    with t_boq:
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

        for idx_p, ph in enumerate(ordered_phases):
            _render_phase_table_and_editor(sm, info, boq_report, pf, ph, tag=f"ph{idx_p}", ver=ver)

    with t_m2:
        _render_m2_pricing_tab(sm, info, pf, bd, ver)

    with t_norm:
        _render_resource_norms_tab(sm, bd, ver)

    # 4. Thanh Chốt Chi phí chung, Dự phòng, Chiết khấu, VAT, Tùy chọn kiểu xuất Word & Đồng bộ Hợp đồng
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
                    help="Chi phí quản lý công trường, chỉ huy trưởng, điện nước tạm (thường 3%–8% trên dự toán chi tiết).",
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
            sm.quote_discount_vnd = float(
                st.number_input(
                    "Chiết khấu / Giảm giá (VNĐ):",
                    min_value=0.0,
                    max_value=50_000_000_000.0,
                    value=float(sm.quote_discount_vnd or 0.0),
                    step=5_000_000.0,
                    key=f"p7_q_disc_{ver}",
                    help="Khoản giảm trừ thương mại cho Chủ đầu tư trước VAT.",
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
                    help="Thuế suất GTGT áp lên tổng báo giá.",
                )
            )

        sm.quote_show_split_in_export = bool(
            st.checkbox(
                "📄 Xuất Word tách riêng cột ĐG Vật tư / ĐG Nhân công / ĐG Máy (bỏ chọn nếu muốn gộp 1 cột Đơn giá gửi Khách hàng)",
                value=bool(getattr(sm, "quote_show_split_in_export", True)),
                key=f"p7_q_exp_split_{ver}",
                help="Tích chọn để hiển thị minh bạch cơ cấu Vật tư – Nhân công – Máy trong file Word; bỏ tích để chỉ in 1 cột Đơn giá gọn gàng gửi Chủ đầu tư.",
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
