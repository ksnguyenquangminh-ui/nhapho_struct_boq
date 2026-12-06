"""Thanh Gõ Nhanh, Hộp thoại Tra Định mức Công ty (@st.dialog), Bộ Mẫu Checklist, Quản lý HM/THM & Soi Định mức tại chỗ (Đợt 49B)."""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional, Sequence, Tuple

import pandas as pd
import streamlit as st

from core.quote_company_library import (
    COMPANY_QUOTE_TEMPLATE_PACKS,
    build_items_from_template_selection,
    compute_norm_preview_unit_price,
    eval_qty_formula,
    get_concrete_swap_target,
    get_norm_categories,
    get_template_packs_for_project_type,
    search_company_norms,
    toggle_concrete_norm_mode,
)
from core.quote_g8_engine import (
    G8_RESOURCE_BY_CODE,
    get_effective_g8_base_prices,
    get_effective_norm_resources,
    recalculate_quote_from_g8_master,
)
from core.quote_norms_engine import (
    CONSTRUCTION_NORM_CATALOG,
    NORM_BY_CODE,
    QUOTE_PRICING_METHODS,
    QUOTE_PROJECT_TYPES,
    build_quote_item_from_norm,
    generate_default_m2_area_items,
    generate_floor_detailed_new_build_items,
    generate_floor_detailed_renovation_items,
)
from models.project_model import ProjectInfo
from models.site_management_model import QuoteLineItem, SiteManagementData

logger = logging.getLogger(__name__)

_VND_FMT = "localized"
_DEFAULT_HM_SUGGESTIONS: List[str] = [
    "HM 1 — Chuẩn bị & Phá dỡ",
    "HM 2 — Móng & Phần ngầm",
    "Tầng 1",
    "Tầng 2",
    "Tầng 3",
    "Tầng 4",
    "Tầng Mái",
    "Cầu thang",
    "Hoàn thiện & M&E",
    "Chung / Phụ trợ",
]


def _fmt_vnd(v: float) -> str:
    return f"{float(v or 0.0):,.0f} đ"


def _clear_export_cache() -> None:
    for k in list(st.session_state.keys()):
        if k.startswith("_p7_exp_") or k.startswith("_sb_proj_bytes"):
            st.session_state.pop(k, None)


def _bump_editor_revs() -> None:
    st.session_state["_p7_q_ed_rev"] = int(st.session_state.get("_p7_q_ed_rev", 0)) + 1


def resolve_work_type_for_project(project_type: str) -> str:
    """Ánh xạ Loại hình công trình sang bộ lọc work_type của Thư viện Định mức Công ty."""
    return "renovation" if str(project_type or "").strip() == QUOTE_PROJECT_TYPES[1] else "new"


def get_available_hm_zones(sm: SiteManagementData, custom_zones: Optional[Sequence[str]] = None) -> List[str]:
    """Gom danh sách Hạng mục (HM / THM / Tầng) hiện có kèm các HM tùy biến người dùng đã tạo."""
    existing = [
        str(getattr(q, "floor_zone", "") or "").strip()
        for q in (getattr(sm, "quote_items", None) or [])
        if str(getattr(q, "floor_zone", "") or "").strip()
    ]
    extra = [str(z).strip() for z in (custom_zones or []) if str(z).strip()]
    return list(dict.fromkeys(extra + existing + _DEFAULT_HM_SUGGESTIONS))


def rename_or_add_floor_zone_group(sm: SiteManagementData, old_zone: str, new_zone: str) -> int:
    """Đổi tên hàng loạt một Hạng mục (HM / THM / Tầng) trong toàn bộ bảng báo giá."""
    src = str(old_zone or "").strip()
    dst = str(new_zone or "").strip()
    if not src or not dst or src == dst:
        return 0
    changed = 0
    for q in getattr(sm, "quote_items", None) or []:
        if (str(getattr(q, "floor_zone", "") or "").strip() or "Toàn nhà") == src:
            q.floor_zone = dst
            changed += 1
    return changed


def append_norms_with_quantities(
    sm: SiteManagementData,
    selections: Sequence[Dict[str, Any]],
    *,
    num_stories: int = 4,
    default_zone: str = "Tầng 1",
) -> Tuple[List[QuoteLineItem], List[str]]:
    """Chèn 1 hoặc nhiều công tác từ Thư viện Định mức Công ty kèm tính sống Diễn giải KL và chiết tính G8."""
    created: List[QuoteLineItem] = []
    warnings: List[str] = []
    next_idx = len(sm.quote_items or [])

    for entry in selections:
        code = str(entry.get("norm_code", "") or "").strip()
        if not code or code not in NORM_BY_CODE:
            continue
        raw_formula = str(entry.get("qty_formula", "") or "").strip()
        base_qty = max(0.0, float(entry.get("qty", 0.0) or 0.0))
        if raw_formula:
            val, err = eval_qty_formula(raw_formula)
            if val is not None:
                base_qty = max(0.0, float(val))
            elif err:
                warnings.append(f"{code}: {err}")
                raw_formula = ""

        next_idx += 1
        zone = str(entry.get("floor_zone", "") or default_zone).strip() or default_zone
        phase_ov = str(entry.get("phase", "") or "").strip() or None
        mult = max(0.0, float(entry.get("multiplier", 1.0) or 1.0))

        q = build_quote_item_from_norm(
            norm_code=code,
            base_qty=base_qty,
            multiplier=mult,
            line_id=f"BG-{next_idx:02d}",
            source="Thư viện Công ty",
            phase_override=phase_ov,
            floor_zone=zone,
        )
        q.qty_formula = raw_formula
        created.append(q)

    if created:
        sm.quote_items.extend(created)
        recalculate_quote_from_g8_master(sm, num_stories=max(1, int(num_stories or 4)), include_manual=False)
    return created, warnings


def apply_formula_and_row_edits(
    q: QuoteLineItem,
    *,
    included: bool,
    floor_zone: str,
    item_name: str,
    unit: str,
    qty_formula: str,
    base_qty: float,
    show_detail: bool = False,
    merged_unit_price_vnd: Optional[float] = None,
    mat_price_vnd: Optional[float] = None,
    lab_price_vnd: Optional[float] = None,
    mac_price_vnd: Optional[float] = None,
    price_mode_lbl: Optional[str] = None,
    norm_code: Optional[str] = None,
    category: Optional[str] = None,
    multiplier: Optional[float] = None,
    norm_summary: Optional[str] = None,
) -> Optional[str]:
    """Áp dụng chỉnh sửa 1 dòng bảng báo giá (cả chế độ Gọn 9 cột lẫn Chi tiết G8), tự tính sống Diễn giải KL."""
    err_msg: Optional[str] = None
    q.included = bool(included)
    q.floor_zone = str(floor_zone or "Toàn nhà").strip() or "Toàn nhà"
    q.item_name = str(item_name or q.item_name).strip() or q.item_name
    q.unit = str(unit or q.unit).strip() or q.unit

    clean_formula = str(qty_formula or "").strip()
    if clean_formula:
        val, err = eval_qty_formula(clean_formula)
        if val is not None:
            q.qty_formula = clean_formula
            q.base_qty = max(0.0, float(val))
        else:
            err_msg = f"{q.line_id} ({q.item_name[:28]}): {err}"
            q.base_qty = max(0.0, float(base_qty or 0.0))
    else:
        q.qty_formula = ""
        q.base_qty = max(0.0, float(base_qty or 0.0))

    if norm_code is not None:
        q.norm_code = str(norm_code or "").strip()

    if show_detail:
        old_m = int(round(float(q.material_unit_price_vnd or 0.0)))
        old_l = int(round(float(q.labor_unit_price_vnd or 0.0)))
        old_c = int(round(float(q.machine_unit_price_vnd or 0.0)))
        new_m = max(0.0, float(mat_price_vnd if mat_price_vnd is not None else old_m))
        new_l = max(0.0, float(lab_price_vnd if lab_price_vnd is not None else old_l))
        new_c = max(0.0, float(mac_price_vnd if mac_price_vnd is not None else old_c))
        q.material_unit_price_vnd = new_m
        q.labor_unit_price_vnd = new_l
        q.machine_unit_price_vnd = new_c
        if price_mode_lbl is not None:
            q.price_mode = "manual" if str(price_mode_lbl) == "Khoán tay" else "auto_g8"
        if (int(round(new_m)) != old_m) or (int(round(new_l)) != old_l) or (int(round(new_c)) != old_c):
            if price_mode_lbl is None:
                q.price_mode = "manual"
        if category is not None:
            q.category = str(category or q.category).strip() or q.category
        if multiplier is not None:
            q.multiplier = max(0.0, float(multiplier))
        if norm_summary is not None:
            q.norm_summary = str(norm_summary or "").strip()
    elif merged_unit_price_vnd is not None:
        old_tot = int(round(float(q.effective_unit_price_vnd or 0.0)))
        new_tot = max(0.0, float(merged_unit_price_vnd or 0.0))
        if int(round(new_tot)) != old_tot:
            cur_sum = float(q.material_unit_price_vnd or 0.0) + float(q.labor_unit_price_vnd or 0.0) + float(q.machine_unit_price_vnd or 0.0)
            if cur_sum > 0.0:
                ratio = new_tot / cur_sum
                new_m = round(float(q.material_unit_price_vnd or 0.0) * ratio, 0)
                new_l = round(float(q.labor_unit_price_vnd or 0.0) * ratio, 0)
                new_c = max(0.0, round(new_tot - new_m - new_l, 0))
                q.material_unit_price_vnd = new_m
                q.labor_unit_price_vnd = new_l
                q.machine_unit_price_vnd = new_c
            else:
                q.material_unit_price_vnd = round(new_tot, 0)
                q.labor_unit_price_vnd = 0.0
                q.machine_unit_price_vnd = 0.0
            q.price_mode = "manual"

    q.sync_unit_price_from_components(force=True)
    return err_msg


def save_inline_norm_override(
    sm: SiteManagementData,
    norm_code: str,
    edited_resources: Sequence[Dict[str, Any]],
    *,
    num_stories: int = 4,
) -> int:
    """Lưu định mức hao phí tùy chỉnh tại chỗ cho 1 mã công tác và chiết tính lại toàn bảng G8."""
    code = str(norm_code or "").strip()
    if not code or code not in NORM_BY_CODE:
        return 0
    clean_rows: List[Dict[str, Any]] = []
    for r in edited_resources:
        rc = str(r.get("res_code", "") or "").strip()
        if not rc:
            continue
        meta = G8_RESOURCE_BY_CODE.get(rc, {})
        nqty = max(0.0, float(r.get("norm_qty", 0.0) or 0.0))
        clean_rows.append(
            {
                "res_code": rc,
                "res_type": str(r.get("res_type") or meta.get("res_type", "Vật tư")),
                "name": str(r.get("name") or meta.get("name", rc)),
                "unit": str(r.get("unit") or meta.get("unit", "")),
                "norm_qty": round(nqty, 4),
            }
        )
    if not clean_rows:
        return 0
    if not isinstance(getattr(sm, "quote_g8_custom_norms", None), dict):
        sm.quote_g8_custom_norms = {}
    sm.quote_g8_custom_norms[code] = clean_rows
    return recalculate_quote_from_g8_master(sm, num_stories=max(1, int(num_stories or 4)), include_manual=False)


def reset_inline_norm_override(
    sm: SiteManagementData,
    norm_code: str,
    *,
    num_stories: int = 4,
) -> int:
    """Khôi phục hao phí định mức gốc Công ty cho 1 mã công tác và tính lại giá G8."""
    code = str(norm_code or "").strip()
    custom_map = getattr(sm, "quote_g8_custom_norms", None)
    if isinstance(custom_map, dict) and code in custom_map:
        custom_map.pop(code, None)
    return recalculate_quote_from_g8_master(sm, num_stories=max(1, int(num_stories or 4)), include_manual=False)


def bulk_swap_concrete_mode(sm: SiteManagementData, target_mode: str, *, num_stories: int = 4) -> int:
    """Đổi 1 chạm toàn bộ công tác Bê tông trong báo giá sang Trộn thủ công ('manual') hoặc Thương phẩm ('commercial')."""
    changed = 0
    for q in getattr(sm, "quote_items", None) or []:
        tgt_code, tgt_kind = get_concrete_swap_target(q.norm_code)
        if tgt_code and tgt_kind == target_mode:
            ok, _ = toggle_concrete_norm_mode(q, sm)
            if ok:
                changed += 1
    if changed:
        recalculate_quote_from_g8_master(sm, num_stories=max(1, int(num_stories or 4)), include_manual=False)
    return changed


# ==============================================================================
# HỘP THOẠI @st.dialog: TRA THƯ VIỆN ĐỊNH MỨC CÔNG TY (CHỌN NHIỀU DÒNG)
# ==============================================================================
@st.dialog("📚 Tra Thư viện Định mức Công ty — Chọn nhiều & Nhập khối lượng", width="large")
def open_company_norm_library_dialog(
    sm: SiteManagementData,
    pf: Dict[str, Any],
    ver: int,
    default_zone: str = "Tầng 1",
) -> None:
    """Hộp thoại tìm kiếm không dấu đa từ khóa, lọc nhóm/loại bê tông và tích chọn chèn nhiều công tác."""
    n_st = int(pf.get("num_stories", 4) or 4)
    def_wt = resolve_work_type_for_project(sm.quote_project_type)
    custom_hm = list(st.session_state.get("_p7_custom_hm_zones", []))
    hm_opts = get_available_hm_zones(sm, custom_zones=custom_hm)
    def_hm_idx = hm_opts.index(default_zone) if default_zone in hm_opts else 0

    c1, c2, c3, c4 = st.columns([1.6, 1.0, 1.0, 1.0], gap="small")
    with c1:
        q_kw = st.text_input(
            "🔍 Gõ từ khóa không dấu / viết tắt:",
            value="",
            placeholder="VD: bt tc, bt tp, xay tuong, op lat, duc gach...",
            key=f"p7_dlg_lib_kw_{ver}",
            help="Hỗ trợ gõ không dấu, nhiều từ khóa rời và viết tắt thi công (bt, tc, tp, vk, ct, wc, me, xb...).",
        )
    with c2:
        scope_opts = ["Đúng chế độ dự án", "Toàn bộ thư viện"]
        scope_sel = st.selectbox(
            "Phạm vi chế độ:",
            scope_opts,
            index=0,
            key=f"p7_dlg_lib_scope_{ver}",
            help="Lọc ưu tiên công tác theo chế độ Xây mới nhà phố / Sửa chữa – Cải tạo hoặc mở toàn bộ.",
        )
        eff_wt = def_wt if scope_sel == scope_opts[0] else "all"
    with c3:
        cat_opts = ["Tất cả"] + get_norm_categories(eff_wt)
        cat_sel = st.selectbox(
            "Nhóm công tác:",
            cat_opts,
            index=0,
            key=f"p7_dlg_lib_cat_{ver}",
            help="Lọc nhanh theo nhóm Bê tông, Xây tô, Ốp lát, Chống thấm, Phá dỡ, M&E...",
        )
    with c4:
        conc_map = {
            "Tất cả": "all",
            "BT Thương phẩm": "commercial",
            "BT Trộn thủ công": "manual",
        }
        conc_lbl = st.selectbox(
            "Lọc Bê tông:",
            list(conc_map.keys()),
            index=0,
            key=f"p7_dlg_lib_conc_{ver}",
            help="Lọc nhanh giữa Bê tông Thương phẩm đổ bơm và Bê tông Trộn thủ công tại chỗ.",
        )

    z1, z2 = st.columns([1.3, 1.7], gap="small")
    with z1:
        target_hm = st.selectbox(
            "🏢 Gắn vào Hạng mục (HM / Tầng):",
            hm_opts,
            index=def_hm_idx,
            key=f"p7_dlg_lib_hm_{ver}",
            help="Các công tác tích chọn sẽ được chèn vào Hạng mục / Tầng này.",
        )
    with z2:
        st.caption(
            f"📌 Chế độ hiện hành: **{sm.quote_project_type}** • Thư viện có **{len(CONSTRUCTION_NORM_CATALOG)}** định mức Công ty. "
            "Tích cột **Chọn**, gõ trực tiếp **KL** hoặc **Diễn giải KL** rồi bấm Chèn."
        )

    matches = search_company_norms(
        q_kw,
        work_type=eff_wt,
        category=cat_sel,
        concrete_mode=conc_map[conc_lbl],
        limit=60,
    )
    if not matches:
        st.info("Không tìm thấy định mức phù hợp. Thử bỏ bớt từ khóa hoặc đổi sang «Toàn bộ thư viện».")
        return

    rows: List[Dict[str, Any]] = []
    for item in matches:
        code = str(item["norm_code"])
        _, _, _, tot_up = compute_norm_preview_unit_price(code, sm)
        rows.append(
            {
                "Chọn": False,
                "Mã ĐM": code,
                "Tên công tác": str(item["item_name"]),
                "ĐVT": str(item["unit"]),
                "KL": 1.0,
                "Diễn giải KL": "",
                "ĐG G8 (đ)": int(round(tot_up)),
                "Giai đoạn": str(item.get("phase", "Phần Thô")),
            }
        )

    ed_df = st.data_editor(
        pd.DataFrame(rows),
        column_config={
            "Chọn": st.column_config.CheckboxColumn("Chọn", width="small", help="Tích chọn các công tác muốn thêm vào báo giá."),
            "Mã ĐM": st.column_config.TextColumn("Mã ĐM", disabled=True, width="small"),
            "Tên công tác": st.column_config.TextColumn("Tên công tác", disabled=True, width="large"),
            "ĐVT": st.column_config.TextColumn("ĐVT", disabled=True, width="small"),
            "KL": st.column_config.NumberColumn("KL", min_value=0.0, format="%.2f", width="small", help="Khối lượng dự toán."),
            "Diễn giải KL": st.column_config.TextColumn("Diễn giải KL", width="medium", help="Tùy chọn nhập công thức (VD: 2*(4.5+12)*3.4)."),
            "ĐG G8 (đ)": st.column_config.NumberColumn("ĐG G8 (đ)", disabled=True, format=_VND_FMT, width="small"),
            "Giai đoạn": st.column_config.TextColumn("Giai đoạn", disabled=True, width="small"),
        },
        hide_index=True,
        width="stretch",
        height=380,
        key=f"p7_dlg_lib_tbl_{eff_wt}_{cat_sel}_{conc_lbl}_{ver}",
    )

    b1, b2 = st.columns([1.4, 1.0], gap="small")
    with b1:
        if st.button(
            f"➕ Chèn các công tác đã chọn vào «{target_hm}»",
            type="primary",
            width="stretch",
            key=f"p7_dlg_lib_insert_{ver}",
            help="Thêm toàn bộ các dòng đã tích chọn kèm chiết tính đơn giá sống G8.",
        ):
            picks: List[Dict[str, Any]] = []
            for i in range(len(ed_df)):
                r = ed_df.iloc[i]
                if bool(r["Chọn"]):
                    picks.append(
                        {
                            "norm_code": str(r["Mã ĐM"]),
                            "qty": float(r["KL"] or 0.0),
                            "qty_formula": str(r["Diễn giải KL"] or "").strip(),
                            "floor_zone": target_hm,
                            "phase": str(r["Giai đoạn"]),
                        }
                    )
            if not picks:
                st.warning("Hãy tích ít nhất 1 công tác ở cột «Chọn» trước khi chèn.")
            else:
                created, warns = append_norms_with_quantities(sm, picks, num_stories=n_st, default_zone=target_hm)
                _clear_export_cache()
                _bump_editor_revs()
                if warns:
                    st.warning("Một số công thức Diễn giải KL không hợp lệ: " + "; ".join(warns))
                st.success(f"Đã chèn {len(created)} công tác vào «{target_hm}».")
                st.rerun()
    with b2:
        if st.button("Đóng hộp thoại", width="stretch", key=f"p7_dlg_lib_close_{ver}", help="Đóng hộp thoại tra định mức."):
            st.rerun()


# ==============================================================================
# HỘP THOẠI @st.dialog: MỞ BỘ BÁO GIÁ MẪU DẠNG CHECKLIST (2 CHẾ ĐỘ)
# ==============================================================================
@st.dialog("📋 Mở Bộ Báo giá Mẫu dạng Checklist — Tick chọn công tác chuẩn", width="large")
def open_template_checklist_dialog(
    sm: SiteManagementData,
    pf: Dict[str, Any],
    ver: int,
) -> None:
    """Cho phép chọn 1 trong 6 Bộ Báo giá Mẫu (ưu tiên đúng chế độ Xây mới / Cải tạo) và tick chọn từng công tác."""
    ordered_packs = get_template_packs_for_project_type(sm.quote_project_type)
    pack_keys = [k for k, _ in ordered_packs]
    pack_labels = [f"[{v['project_type']}] {v.get('label', v.get('title', ''))} ({len(v['items'])} công tác)" for _, v in ordered_packs]

    sel_lbl = st.selectbox(
        "📦 Chọn Bộ Báo giá Mẫu (ưu tiên đúng chế độ Hồ sơ Dự án Chung):",
        pack_labels,
        index=0,
        key=f"p7_dlg_tpl_pack_{ver}",
        help="Các bộ mẫu khớp chế độ hiện tại (Xây mới nhà phố / Sửa chữa – Cải tạo) được xếp đầu tiên.",
    )
    pack_key = pack_keys[pack_labels.index(sel_lbl)]
    pack = COMPANY_QUOTE_TEMPLATE_PACKS[pack_key]
    st.caption(f"ℹ️ {pack.get('description', '')}")

    custom_hm = list(st.session_state.get("_p7_custom_hm_zones", []))
    hm_choices = ["— Giữ nguyên phân nhóm Hạng mục (HM) của Bộ Mẫu —"] + get_available_hm_zones(sm, custom_zones=custom_hm)
    ov_hm = st.selectbox(
        "🏢 Phân nhóm Hạng mục (HM / Tầng) khi chèn:",
        hm_choices,
        index=0,
        key=f"p7_dlg_tpl_hm_{ver}",
        help="Giữ nguyên phân nhóm chuẩn của bộ mẫu hoặc gom tất cả vào 1 Hạng mục / Tầng chỉ định.",
    )

    chk_rows: List[Dict[str, Any]] = []
    for zone_name, norm_code in pack["items"]:
        spec = NORM_BY_CODE.get(norm_code)
        if not spec:
            continue
        _, _, _, tot_up = compute_norm_preview_unit_price(norm_code, sm)
        chk_rows.append(
            {
                "✓ Chọn": True,
                "Hạng mục (HM)": zone_name,
                "Mã ĐM": norm_code,
                "Tên công tác": str(spec["item_name"]),
                "ĐVT": str(spec["unit"]),
                "ĐG G8 dự kiến (đ)": int(round(tot_up)),
            }
        )

    ed_chk = st.data_editor(
        pd.DataFrame(chk_rows),
        column_config={
            "✓ Chọn": st.column_config.CheckboxColumn("✓ Chọn", width="small", help="Bỏ tích các công tác không phát sinh ở công trình này."),
            "Hạng mục (HM)": st.column_config.TextColumn("Hạng mục (HM)", disabled=True, width="medium"),
            "Mã ĐM": st.column_config.TextColumn("Mã ĐM", disabled=True, width="small"),
            "Tên công tác": st.column_config.TextColumn("Tên công tác", disabled=True, width="large"),
            "ĐVT": st.column_config.TextColumn("ĐVT", disabled=True, width="small"),
            "ĐG G8 dự kiến (đ)": st.column_config.NumberColumn("ĐG G8 dự kiến (đ)", disabled=True, format=_VND_FMT, width="small"),
        },
        hide_index=True,
        width="stretch",
        height=370,
        key=f"p7_dlg_tpl_tbl_{pack_key}_{ver}",
    )

    c_ok, c_close = st.columns([1.4, 0.9], gap="small")
    with c_ok:
        if st.button(
            "✅ Chèn các công tác đã tick vào Bảng Báo giá",
            type="primary",
            width="stretch",
            key=f"p7_dlg_tpl_apply_{ver}",
            help="Chèn toàn bộ các công tác đang tích chọn và tự chiết tính đơn giá theo Bảng Giá Gốc G8.",
        ):
            picked_codes = [str(ed_chk.iloc[i]["Mã ĐM"]) for i in range(len(ed_chk)) if bool(ed_chk.iloc[i]["✓ Chọn"])]
            if not picked_codes:
                st.warning("Bạn chưa tích chọn công tác nào.")
            else:
                def_zone = "" if ov_hm == hm_choices[0] else ov_hm
                created = build_items_from_template_selection(
                    pack_key,
                    picked_codes,
                    sm,
                    default_floor_zone=def_zone,
                )
                _clear_export_cache()
                _bump_editor_revs()
                st.success(f"Đã chèn {len(created)} công tác từ «{pack.get('label', pack.get('title', pack_key))}».")
                st.rerun()
    with c_close:
        if st.button("Đóng", width="stretch", key=f"p7_dlg_tpl_close_{ver}", help="Đóng hộp thoại Bộ Báo giá Mẫu."):
            st.rerun()


# ==============================================================================
# THANH GÕ NHANH + MÀN HÌNH TRỐNG + QUẢN LÝ HM/THM
# ==============================================================================
def render_quick_entry_and_hm_bar(
    sm: SiteManagementData,
    info: ProjectInfo,
    boq_report: Any,
    pf: Dict[str, Any],
    ver: int,
) -> None:
    """Hiển thị Trạng thái khởi đầu trống (nếu chưa có công tác), Thanh Gõ Nhanh, nút mở 2 @st.dialog & Quản lý HM/THM."""
    n_st = int(pf.get("num_stories", 4) or 4)
    def_wt = resolve_work_type_for_project(sm.quote_project_type)
    custom_hm = list(st.session_state.get("_p7_custom_hm_zones", []))
    hm_opts = get_available_hm_zones(sm, custom_zones=custom_hm)

    # 1. Màn hình khởi đầu trống sạch khi chưa có công tác nào (mặc định của Nhánh Quản lý Đơn lẻ)
    if not sm.quote_items:
        with st.container(border=True):
            st.markdown(
                f"#### 🧾 Bảng Báo giá đang trống — Chế độ: **{sm.quote_project_type}**\n"
                "Nhánh **Quản lý Công trình Đơn lẻ** khởi đầu trống hoàn toàn để anh chọn đúng công tác thực tế của công trình. "
                "Chọn 1 trong 3 cách bắt đầu nhanh bên dưới hoặc gõ thẳng vào **Thanh Gõ Nhanh**:"
            )
            e1, e2, e3 = st.columns(3, gap="small")
            with e1:
                if st.button(
                    "📋 Mở Bộ Báo giá Mẫu (Checklist)",
                    type="primary",
                    width="stretch",
                    key=f"p7_empty_open_tpl_{ver}",
                    help="Mở danh sách 6 bộ báo giá mẫu chuẩn công ty dạng checklist để tick chọn các công tác cần thiết.",
                ):
                    open_template_checklist_dialog(sm, pf, ver)
            with e2:
                if st.button(
                    "📚 Tra Định mức Công ty (Chọn nhiều)",
                    width="stretch",
                    key=f"p7_empty_open_lib_{ver}",
                    help="Mở hộp thoại tra cứu không dấu toàn bộ thư viện định mức (gồm cả BT Thương phẩm & BT Trộn thủ công).",
                ):
                    open_company_norm_library_dialog(sm, pf, ver, default_zone=hm_opts[0])
            with e3:
                is_reno = sm.quote_project_type == QUOTE_PROJECT_TYPES[1]
                btn_lbl = "🛠️ Tạo nhanh Sửa chữa theo Tầng" if is_reno else "🏗️ Tạo nhanh Xây mới theo Tầng"
                if st.button(
                    btn_lbl,
                    width="stretch",
                    key=f"p7_empty_quick_init_{ver}",
                    help="Tự động tạo bộ công tác đầy đủ tách từng tầng đúng theo chế độ hiện hành và tính giá G8.",
                ):
                    if is_reno:
                        sm.quote_pricing_method = QUOTE_PRICING_METHODS[0]
                        sm.quote_items = generate_floor_detailed_renovation_items(
                            pf,
                            default_multiplier=sm.quote_rough_factor,
                            high_floor_labor_pct=float(sm.quote_high_floor_pct or 0.0),
                        )
                    else:
                        sm.quote_items = generate_floor_detailed_new_build_items(
                            info,
                            boq_report,
                            pf,
                            default_multiplier=sm.quote_rough_factor,
                            high_floor_labor_pct=float(sm.quote_high_floor_pct or 0.0),
                        )
                        sm.quote_area_items = generate_default_m2_area_items(info, pf)
                    recalculate_quote_from_g8_master(sm, num_stories=n_st)
                    _clear_export_cache()
                    _bump_editor_revs()
                    st.rerun()

    # 2. Thanh Gõ Nhanh & 2 nút mở hộp thoại @st.dialog
    with st.container(border=True):
        st.markdown("##### ⚡ Thanh Gõ Nhanh Công tác & Tra Thư viện Định mức Công ty")
        q1, q2, q3, q4 = st.columns([1.45, 1.55, 1.0, 0.95], gap="small")
        with q1:
            quick_kw = st.text_input(
                "Gõ nhanh (không dấu / viết tắt):",
                value="",
                placeholder="VD: bt tc, bt tp, xay 100, op lat, chong tham...",
                key=f"p7_quick_kw_{ver}",
                help="Gõ từ khóa không dấu hoặc viết tắt (bt, tc, tp, vk, ct, wc, me, xb...) để lọc tức thì công tác chuẩn Công ty.",
            )
        matches = search_company_norms(quick_kw, work_type=def_wt if not quick_kw.strip() else "all", limit=25)
        match_labels = [
            f"{m['norm_code']} | {m['item_name']} ({m['unit']})"
            for m in matches
        ] or ["— Không có kết quả khớp —"]
        with q2:
            picked_lbl = st.selectbox(
                "Chọn nhanh công tác khớp:",
                match_labels,
                index=0,
                key=f"p7_quick_pick_{ver}",
                help="Chọn nhanh công tác từ danh sách gợi ý để chèn 1 chạm vào bảng báo giá.",
            )
        with q3:
            quick_hm = st.selectbox(
                "Hạng mục (HM / Tầng):",
                hm_opts,
                index=0,
                key=f"p7_quick_hm_{ver}",
                help="Gắn công tác vừa chọn vào Hạng mục (HM / THM) hoặc Tầng tương ứng.",
            )
        with q4:
            quick_expr = st.text_input(
                "KL hoặc Diễn giải KL:",
                value="10",
                placeholder="VD: 2*(4.5+12)*3.4",
                key=f"p7_quick_expr_{ver}",
                help="Nhập trực tiếp số khối lượng (VD: 25.5) hoặc biểu thức diễn giải (VD: 2*(4.5+12)*3.4 - 3*1.2*2.2).",
            )

        picked_code = picked_lbl.split("|", 1)[0].strip() if "|" in picked_lbl else ""
        preview_qty, preview_err = eval_qty_formula(quick_expr) if quick_expr.strip() else (0.0, "")
        if picked_code and picked_code in NORM_BY_CODE:
            m_up, l_up, c_up, t_up = compute_norm_preview_unit_price(picked_code, sm)
            qty_txt = f"KL = **{preview_qty:,.2f}**" if preview_qty is not None else f"⚠️ {preview_err}"
            st.caption(
                f"📌 `{picked_code}` • ĐG sống G8: **{_fmt_vnd(t_up)}** "
                f"(VL {_fmt_vnd(m_up)} | NC {_fmt_vnd(l_up)} | Máy {_fmt_vnd(c_up)}) • {qty_txt}"
            )

        b1, b2, b3, b4 = st.columns([1.05, 1.15, 1.15, 1.05], gap="small")
        with b1:
            if st.button(
                "➕ Chèn ngay công tác",
                type="primary",
                width="stretch",
                disabled=not (picked_code in NORM_BY_CODE),
                key=f"p7_quick_add_btn_{ver}",
                help="Chèn ngay công tác đang chọn kèm tính sống biểu thức Diễn giải KL và chiết tính G8.",
            ):
                raw_ex = quick_expr.strip()
                is_formula = any(ch in raw_ex for ch in ("+", "-", "*", "/", "(", ")", "×", "÷"))
                sel_item = {
                    "norm_code": picked_code,
                    "qty": float(preview_qty or 0.0) if preview_qty is not None else 0.0,
                    "qty_formula": raw_ex if is_formula else "",
                    "floor_zone": quick_hm,
                }
                created, warns = append_norms_with_quantities(sm, [sel_item], num_stories=n_st, default_zone=quick_hm)
                _clear_export_cache()
                _bump_editor_revs()
                if warns:
                    st.warning("; ".join(warns))
                if created:
                    st.success(f"Đã chèn `{created[0].line_id}` ({picked_code}) vào «{quick_hm}».")
                    st.rerun()
        with b2:
            if st.button(
                "📚 Tra Định mức (Chọn nhiều)",
                width="stretch",
                key=f"p7_bar_open_lib_{ver}",
                help="Mở hộp thoại Tra Định mức Công ty để tích chọn nhiều công tác và nhập khối lượng cùng lúc.",
            ):
                open_company_norm_library_dialog(sm, pf, ver, default_zone=quick_hm)
        with b3:
            if st.button(
                "📋 Bộ Báo giá Mẫu (Checklist)",
                width="stretch",
                key=f"p7_bar_open_tpl_{ver}",
                help="Mở 6 Bộ Báo giá Mẫu dạng Checklist (Xây mới nhà phố / Sửa chữa – Cải tạo) để tick chọn trước khi chèn.",
            ):
                open_template_checklist_dialog(sm, pf, ver)
        with b4:
            # Đổi nhanh 1 chạm toàn bộ Bê tông trong bảng
            has_comm = any(get_concrete_swap_target(q.norm_code)[1] == "manual" for q in (sm.quote_items or []))
            has_man = any(get_concrete_swap_target(q.norm_code)[1] == "commercial" for q in (sm.quote_items or []))
            swap_lbl = "🔄 Đổi BT → Trộn thủ công" if has_comm else ("🔄 Đổi BT → Thương phẩm" if has_man else "🔄 Đổi nhanh BT TP ↔ TC")
            if st.button(
                swap_lbl,
                width="stretch",
                disabled=not (has_comm or has_man),
                key=f"p7_bar_bulk_swap_bt_{ver}",
                help="Chuyển đổi 1 chạm toàn bộ các dòng Bê tông trong bảng giữa Bê tông Thương phẩm và Bê tông Trộn thủ công.",
            ):
                target_m = "manual" if has_comm else "commercial"
                n_sw = bulk_swap_concrete_mode(sm, target_m, num_stories=n_st)
                _clear_export_cache()
                _bump_editor_revs()
                lbl_m = "Bê tông Trộn thủ công" if target_m == "manual" else "Bê tông Thương phẩm"
                st.success(f"Đã chuyển {n_sw} công tác Bê tông sang {lbl_m} & chiết tính lại G8.")
                st.rerun()

    # 3. Quản lý Hạng mục (HM / THM) tùy biến
    with st.expander("🗂️ Quản lý Hạng mục (HM / THM) tùy biến — Thêm nhóm mới hoặc đổi tên hàng loạt", expanded=False):
        h1, h2, h3 = st.columns([1.2, 1.2, 0.85], gap="small")
        with h1:
            new_hm_name = st.text_input(
                "Tên Hạng mục (HM / THM) mới:",
                value="",
                placeholder="VD: HM 1 — Cải tạo Bếp & WC Tầng 1",
                key=f"p7_hm_new_name_{ver}",
                help="Tạo tên Hạng mục (HM / THM) hoặc tên phòng tùy biến để gắn cho các công tác mới.",
            )
        with h2:
            st.markdown("<div style='height:1.7rem'></div>", unsafe_allow_html=True)
            if st.button(
                "➕ Lưu Hạng mục mới vào danh sách chọn",
                width="stretch",
                key=f"p7_hm_add_btn_{ver}",
                help="Thêm Hạng mục tùy biến vào đầu danh sách chọn trên Thanh Gõ Nhanh và các hộp thoại.",
            ):
                clean_hm = new_hm_name.strip()
                if clean_hm:
                    cur_list = list(st.session_state.get("_p7_custom_hm_zones", []))
                    if clean_hm not in cur_list:
                        cur_list.insert(0, clean_hm)
                        st.session_state["_p7_custom_hm_zones"] = cur_list
                    st.success(f"Đã thêm Hạng mục «{clean_hm}».")
                    st.rerun()
        with h3:
            st.caption(f"Đang có **{len(set(str(q.floor_zone or 'Toàn nhà') for q in (sm.quote_items or [])))}** nhóm HM trong báo giá.")

        if sm.quote_items:
            cur_zones = list(dict.fromkeys(str(getattr(q, "floor_zone", "Toàn nhà") or "Toàn nhà") for q in sm.quote_items))
            r1, r2, r3 = st.columns([1.2, 1.2, 0.85], gap="small")
            with r1:
                old_z = st.selectbox(
                    "Chọn HM / Tầng cần đổi tên:",
                    cur_zones,
                    index=0,
                    key=f"p7_hm_ren_old_{ver}",
                    help="Chọn Hạng mục hiện có trong bảng báo giá để đổi tên hàng loạt.",
                )
            with r2:
                ren_to = st.text_input(
                    "Đổi thành tên mới:",
                    value=old_z,
                    key=f"p7_hm_ren_new_{ver}",
                    help="Tên Hạng mục (HM / THM) mới sẽ thay thế đồng loạt trên mọi dòng thuộc nhóm đã chọn.",
                )
            with r3:
                st.markdown("<div style='height:1.7rem'></div>", unsafe_allow_html=True)
                if st.button(
                    "✏️ Đổi tên hàng loạt",
                    width="stretch",
                    key=f"p7_hm_ren_btn_{ver}",
                    help="Cập nhật tên Hạng mục cho toàn bộ dòng thuộc nhóm vừa chọn.",
                ):
                    n_ch = rename_or_add_floor_zone_group(sm, old_z, ren_to)
                    if n_ch > 0:
                        _clear_export_cache()
                        _bump_editor_revs()
                        st.success(f"Đã đổi tên {n_ch} dòng từ «{old_z}» → «{ren_to.strip()}».")
                        st.rerun()


# ==============================================================================
# NGĂN SOI / TÙY BIẾN ĐỊNH MỨC TẠI CHỖ & ĐỔI 1 CHẠM BÊ TÔNG TP <-> TC
# ==============================================================================
def render_inline_norm_inspector_and_concrete_swap(
    sm: SiteManagementData,
    pf: Dict[str, Any],
    ver: int,
) -> None:
    """Ngăn soi & chỉnh sửa hao phí định mức trực tiếp ngay trên bảng Báo giá + đổi 1 chạm BT Thương phẩm <-> Thủ công."""
    if not sm.quote_items:
        return
    n_st = int(pf.get("num_stories", 4) or 4)

    with st.expander("🔬 Soi / Tùy biến Định mức tại chỗ & Đổi 1 chạm Bê tông Thương phẩm ↔ Thủ công", expanded=False):
        item_labels = [
            f"{i + 1}. [{q.line_id}] ({q.floor_zone}) {q.norm_code or 'Tự nhập'} — {q.item_name[:58]}"
            for i, q in enumerate(sm.quote_items)
        ]
        sel_idx = st.selectbox(
            "Chọn dòng công tác cần soi chiết tính / tùy biến định mức:",
            range(len(item_labels)),
            format_func=lambda i: item_labels[i],
            key=f"p7_insp_item_{ver}",
            help="Chọn bất kỳ công tác nào trong bảng báo giá để xem hao phí vật tư – nhân công – máy, sửa định mức tại chỗ hoặc đổi nhanh Bê tông.",
        )
        q = sm.quote_items[sel_idx]

        # Nút đổi 1 chạm Bê tông Thương phẩm <-> Trộn thủ công cho đúng dòng đang chọn
        tgt_code, tgt_mode = get_concrete_swap_target(q.norm_code)
        top_l, top_r = st.columns([1.8, 1.1], gap="small")
        with top_l:
            st.caption(
                f"📌 Mã ĐM: **`{q.norm_code or '—'}`** • Giai đoạn: **{q.phase}** • HM: **{q.floor_zone}** • "
                f"ĐG hiện tại: **{_fmt_vnd(q.effective_unit_price_vnd)}/{q.unit}** "
                f"(VL {_fmt_vnd(q.material_unit_price_vnd)} | NC {_fmt_vnd(q.labor_unit_price_vnd)} | Máy {_fmt_vnd(q.machine_unit_price_vnd)})"
            )
        with top_r:
            if tgt_code:
                swap_txt = "🔄 Đổi dòng này → BT Trộn thủ công" if tgt_mode == "manual" else "🔄 Đổi dòng này → BT Thương phẩm"
                if st.button(
                    swap_txt,
                    type="primary",
                    width="stretch",
                    key=f"p7_insp_swap_bt_{sel_idx}_{ver}",
                    help="Đổi 1 chạm giữa Bê tông Thương phẩm và Bê tông Trộn thủ công theo cấp phối Xi măng – Cát – Đá – Máy trộn 250L.",
                ):
                    ok, msg = toggle_concrete_norm_mode(q, sm)
                    if ok:
                        _clear_export_cache()
                        _bump_editor_revs()
                        st.success(msg)
                        st.rerun()

        if not q.norm_code or q.norm_code not in NORM_BY_CODE:
            st.info("Công tác tự nhập (khoán tay) chưa gắn mã định mức G8. Bạn có thể sửa trực tiếp đơn giá trên bảng.")
            return

        base_prices = get_effective_g8_base_prices(sm)
        res_rows = get_effective_norm_resources(q.norm_code, sm=sm)
        df_rows: List[Dict[str, Any]] = []
        for r in res_rows:
            rc = str(r["res_code"])
            nqty = float(r.get("norm_qty", 0.0) or 0.0)
            up = float(base_prices.get(rc, G8_RESOURCE_BY_CODE.get(rc, {}).get("default_price_vnd", 0.0)) or 0.0)
            df_rows.append(
                {
                    "Mã VT/NC": rc,
                    "Loại": str(r["res_type"]),
                    "Tên tài nguyên": str(r["name"]),
                    "ĐVT": str(r["unit"]),
                    "Hao phí ĐM": round(nqty, 4),
                    "Giá gốc (đ)": int(round(up)),
                    "Thành tiền ĐG (đ)": int(round(nqty * up)),
                }
            )

        ed_res = st.data_editor(
            pd.DataFrame(df_rows),
            column_config={
                "Mã VT/NC": st.column_config.TextColumn("Mã VT/NC", disabled=True, width="small"),
                "Loại": st.column_config.TextColumn("Loại", disabled=True, width="small"),
                "Tên tài nguyên": st.column_config.TextColumn("Tên tài nguyên", disabled=True, width="medium"),
                "ĐVT": st.column_config.TextColumn("ĐVT", disabled=True, width="small"),
                "Hao phí ĐM": st.column_config.NumberColumn("Hao phí ĐM", min_value=0.0, step=0.01, format="%.4f", width="small", help="Chỉnh trực tiếp định mức hao phí cho 1 đơn vị công tác."),
                "Giá gốc (đ)": st.column_config.NumberColumn("Giá gốc (đ)", disabled=True, format=_VND_FMT, width="small"),
                "Thành tiền ĐG (đ)": st.column_config.NumberColumn("Thành tiền ĐG (đ)", disabled=True, format=_VND_FMT, width="small"),
            },
            hide_index=True,
            width="stretch",
            height=min(320, max(140, 42 + 35 * len(df_rows))),
            key=f"p7_insp_res_ed_{q.norm_code}_{sel_idx}_{int(st.session_state.get('_p7_q_ed_rev', 0))}_{ver}",
        )

        s1, s2 = st.columns([1.2, 1.0], gap="small")
        with s1:
            if st.button(
                f"💾 Lưu tùy biến Định mức `{q.norm_code}` & Tính lại G8",
                type="primary",
                width="stretch",
                key=f"p7_insp_save_norm_{sel_idx}_{ver}",
                help="Lưu hệ số hao phí vừa chỉnh vào dự án và chiết tính lại tức thì toàn bộ dòng dùng chung mã định mức này.",
            ):
                payload = [
                    {
                        "res_code": str(ed_res.iloc[i]["Mã VT/NC"]),
                        "res_type": str(ed_res.iloc[i]["Loại"]),
                        "name": str(ed_res.iloc[i]["Tên tài nguyên"]),
                        "unit": str(ed_res.iloc[i]["ĐVT"]),
                        "norm_qty": float(ed_res.iloc[i]["Hao phí ĐM"] or 0.0),
                    }
                    for i in range(len(ed_res))
                ]
                q.price_mode = "auto_g8"
                n_u = save_inline_norm_override(sm, q.norm_code, payload, num_stories=n_st)
                _clear_export_cache()
                _bump_editor_revs()
                st.success(f"Đã lưu tùy biến định mức `{q.norm_code}` và cập nhật {n_u} công tác G8.")
                st.rerun()
        with s2:
            is_custom = q.norm_code in (getattr(sm, "quote_g8_custom_norms", None) or {})
            if st.button(
                f"↩️ Khôi phục Định mức chuẩn `{q.norm_code}`",
                width="stretch",
                disabled=not is_custom,
                key=f"p7_insp_reset_norm_{sel_idx}_{ver}",
                help="Xóa tùy biến cục bộ và trả hao phí định mức về bộ chuẩn Công ty.",
            ):
                reset_inline_norm_override(sm, q.norm_code, num_stories=n_st)
                _clear_export_cache()
                _bump_editor_revs()
                st.success(f"Đã khôi phục định mức chuẩn Công ty cho `{q.norm_code}`.")
                st.rerun()
