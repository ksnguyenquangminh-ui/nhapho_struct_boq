"""Tab 2 của Quản Lý & Nghiệm Thu: Danh mục Vật tư & Nhân công (Lịch sử giá theo ngày), Nhật ký thi công, Chấm công, Vật tư & Thầu phụ."""

from __future__ import annotations

from datetime import date as _date
from typing import Any, List

import pandas as pd
import streamlit as st

from core.site_management import (
    LABOR_TEAM_PRESETS,
    MATERIAL_GROUP_OPTIONS,
    SUBCONTRACT_GROUP_OPTIONS,
    UNIT_OPTIONS,
    WEATHER_OPTIONS,
    WORK_PHASE_OPTIONS,
    generate_default_material_catalog,
    generate_default_worker_roster,
    is_renovation_site_profile,
    normalize_rebar_spec_code,
    recalculate_entries_by_price_history,
    resolve_price_on_date,
    summarize_site_management,
    upsert_price_history,
)
from models.project_model import ProjectInfo
from models.site_management_model import (
    DailyDiaryEntry,
    DailyLaborEntry,
    DailyMaterialEntry,
    MaterialCatalogItem,
    PriceHistoryPoint,
    SiteManagementData,
    SubcontractExpenseEntry,
    WorkerProfile,
)
from ui.ui_helpers import render_zone_header

_LABOR_ROLES = ["Thợ chính", "Thợ phụ", "Tổ trưởng", "Kỹ sư / Chỉ huy", "Lao động phổ thông"]
_DEFAULT_ROLE_WAGES = {
    "Thợ chính": 550_000.0,
    "Thợ phụ": 420_000.0,
    "Tổ trưởng": 650_000.0,
    "Kỹ sư / Chỉ huy": 800_000.0,
    "Lao động phổ thông": 400_000.0,
}


def _fmt_vnd(v: float) -> str:
    return f"{float(v or 0.0):,.0f} đ"


def _clear_export_cache() -> None:
    st.session_state.pop("_p7_export_cache_sig", None)
    st.session_state.pop("_p7_export_cache_bundle", None)


def _default_material_preset(mt_grp: str, pf: dict) -> tuple[str, str, str, float]:
    c_gr = str(pf.get("concrete_grade", "B25") or "B25")
    r_gr = str(pf.get("rebar_grade", "CB400-V") or "CB400-V")
    presets = {
        "Bê tông thương phẩm": (f"Bê tông tươi {c_gr}", c_gr, "m³", 1_450_000.0),
        "Thép xây dựng": (f"Thép cây {r_gr}", "Ø16", "kg", 16_500.0),
        "Xi măng": ("Xi măng PCB40 (50kg/bao)", "PCB40", "bao", 92_000.0),
        "Cát - Đá": ("Cát bê tông / Đá 1×2", "1×2", "m³", 480_000.0),
        "Gạch xây": ("Gạch ống 4 lỗ 8×8×18", "8×8×18", "viên", 1_450.0),
        "Cọc BTCT": ("Cọc BTCT ép 250×250", "250×250", "md", 260_000.0),
        "Ván khuôn - Phụ liệu": ("Ván phủ phim / phụ liệu", "18mm", "m²", 120_000.0),
        "Vật tư M&E": ("Ống cấp thoát nước / dây điện", "M&E", "bộ", 500_000.0),
        "Vật tư hoàn thiện": ("Gạch lát / Sơn / Chống thấm", "HT", "m²", 220_000.0),
    }
    return presets.get(mt_grp, (mt_grp, "", "cái", 100_000.0))


def _render_master_catalogs_section(sm: SiteManagementData, pf: dict, ver: int) -> None:
    """Bộ lưu Danh mục Vật tư (giá theo ngày) & Danh sách tên Nhân công (lương theo ngày)."""
    with st.expander(
        f"🗂️ Bộ Danh mục Vật tư ({len(sm.material_catalog)} loại) & Danh sách Nhân công ({len(sm.worker_roster)} người) — Lưu Lịch sử Giá/Lương theo Ngày",
        expanded=False,
    ):
        st.info(
            "📅 **Nguyên tắc bảo toàn đơn giá theo ngày hiệu lực:** Khi vật tư tăng/giảm giá hoặc tăng lương thợ từ ngày **D**, "
            "hãy thêm **mốc giá mới kèm ngày hiệu lực D**. Mọi phiếu nhập vật tư & chấm công **trước ngày D** vẫn giữ nguyên giá cũ; "
            "từ **ngày D trở đi** tự động áp giá mới (không bao giờ nhân đồng loạt 1 đơn giá)."
        )

        cat_tab, wrk_tab = st.columns(2, gap="large")

        # --- A. DANH MỤC VẬT TƯ CÔNG TRÌNH ---
        with cat_tab:
            st.markdown("##### 📦 1. Danh mục Vật tư Công trình & Lịch sử Đơn giá")
            if not sm.material_catalog:
                if st.button(
                    ("🔄 Tạo bộ 15 vật tư Cải tạo chuẩn" if is_renovation_site_profile(pf) else "🔄 Tạo bộ 15 vật tư nhà phố chuẩn"),
                    key=f"p7_cat_init_{ver}",
                    help="Khởi tạo nhanh 15 loại vật tư Phần Thô & Hoàn thiện thông dụng kèm giá khởi điểm.",
                ):
                    sm.material_catalog = generate_default_material_catalog(pf, sm.contract.start_date)
                    _clear_export_cache()
                    st.rerun()
            else:
                today_s = _date.today().strftime("%Y-%m-%d")
                st.dataframe(
                    pd.DataFrame(
                        [
                            {
                                "Mã": it.item_id,
                                "Phần": it.work_phase,
                                "Nhóm": it.material_group,
                                "Tên vật tư": it.material_name,
                                "ĐVT": it.unit,
                                "Giá hiện hành (VNĐ)": int(resolve_price_on_date(it.price_history, today_s, 0.0)),
                                "Số mốc giá": len(it.price_history),
                            }
                            for it in sm.material_catalog
                        ]
                    ),
                    width="stretch",
                    hide_index=True,
                )

                cat_lbls = [f"{it.item_id} — {it.material_name} ({it.unit})" for it in sm.material_catalog]
                cs1, cs2 = st.columns([2.2, 0.9], gap="small")
                with cs1:
                    sel_cat = st.selectbox(
                        "Chọn vật tư để xem / thêm mốc đổi giá theo ngày:",
                        cat_lbls,
                        key=f"p7_cat_sel_{ver}",
                        help="Chọn vật tư để cập nhật đơn giá mới áp dụng từ một ngày hiệu lực cụ thể.",
                    )
                c_idx = cat_lbls.index(sel_cat)
                cur_cat = sm.material_catalog[c_idx]
                with cs2:
                    st.markdown("<div style='height:1.7rem'></div>", unsafe_allow_html=True)
                    if st.button(
                        "🗑️ Xóa VT",
                        width="stretch",
                        key=f"p7_cat_del_{c_idx}_{ver}",
                        help="Xóa vật tư đang chọn khỏi danh mục công trình (không xóa các phiếu đã nhập trong quá khứ).",
                    ):
                        sm.material_catalog.pop(c_idx)
                        _clear_export_cache()
                        st.rerun()

                if cur_cat.price_history:
                    st.caption(
                        "Lịch sử giá: "
                        + " → ".join(f"**{p.effective_date}**: {p.unit_price_vnd:,.0f} đ" for p in sorted(cur_cat.price_history, key=lambda x: x.effective_date))
                    )
                ph1, ph2, ph3 = st.columns([0.95, 1.05, 1.0], gap="small")
                with ph1:
                    new_m_dt = st.date_input(
                        "Ngày áp dụng giá mới:",
                        value=_date.today(),
                        key=f"p7_cat_pdt_{c_idx}_{ver}",
                        help="Từ ngày này trở đi, vật tư này áp đơn giá mới; các ngày trước đó vẫn giữ giá cũ.",
                    )
                with ph2:
                    latest_p = resolve_price_on_date(cur_cat.price_history, new_m_dt.strftime("%Y-%m-%d"), 0.0)
                    new_m_pr = float(
                        st.number_input(
                            "Đơn giá mới (VNĐ):",
                            min_value=0.0,
                            max_value=500_000_000.0,
                            value=float(latest_p),
                            step=1_000.0,
                            key=f"p7_cat_ppr_{c_idx}_{ver}",
                            help="Đơn giá thực tế mới bắt đầu có hiệu lực từ ngày đã chọn.",
                        )
                    )
                with ph3:
                    new_m_nt = st.text_input(
                        "Ghi chú đợt giá:",
                        value="Điều chỉnh theo báo giá mới",
                        key=f"p7_cat_pnt_{c_idx}_{ver}",
                        help="Ghi chú lý do tăng/giảm giá hoặc tên đại lý mới.",
                    )
                if st.button(
                    f"💾 Lưu mốc giá vật tư {cur_cat.item_id}",
                    type="primary",
                    width="stretch",
                    key=f"p7_cat_psave_{c_idx}_{ver}",
                    help="Thêm/cập nhật mốc giá hiệu lực mới cho vật tư mà không ghi đè các mốc ngày trước đó.",
                ):
                    cur_cat.price_history = upsert_price_history(
                        cur_cat.price_history, new_m_dt.strftime("%Y-%m-%d"), new_m_pr, new_m_nt
                    )
                    _clear_export_cache()
                    st.success(f"Đã lưu giá {_fmt_vnd(new_m_pr)} áp dụng từ {new_m_dt.strftime('%Y-%m-%d')} cho {cur_cat.material_name}.")
                    st.rerun()

            # Form thêm vật tư mới vào danh mục
            with st.container(border=True):
                st.caption("➕ Thêm vật tư mới vào Bộ danh mục công trình:")
                am1, am2, am3 = st.columns([1.2, 1.0, 0.8])
                with am1:
                    am_name = st.text_input("Tên vật tư mới:", value="", key=f"p7_cat_aname_{ver}", help="Tên vật tư cụ thể đưa vào công trình.")
                with am2:
                    am_grp = st.selectbox("Nhóm:", MATERIAL_GROUP_OPTIONS, key=f"p7_cat_agrp_{ver}", help="Nhóm vật tư để đối chiếu BOQ & Phân tích.")
                with am3:
                    am_ph = st.selectbox("Giai đoạn:", WORK_PHASE_OPTIONS, key=f"p7_cat_aph_{ver}", help="Phân loại Phần Thô hoặc Phần Hoàn Thiện.")
                am4, am5, am6, am7 = st.columns([0.8, 0.8, 1.0, 1.0])
                with am4:
                    am_spec = st.text_input("Mã/Quy cách:", value="", key=f"p7_cat_aspec_{ver}", help="Ví dụ: Ø14, B30, PCB40, 60×60.")
                with am5:
                    am_unit = st.selectbox("ĐVT:", UNIT_OPTIONS, key=f"p7_cat_aunit_{ver}", help="Đơn vị tính chuẩn của vật tư.")
                with am6:
                    am_pr = float(st.number_input("Giá ban đầu (VNĐ):", min_value=0.0, max_value=500_000_000.0, value=100_000.0, step=1_000.0, key=f"p7_cat_apr_{ver}", help="Đơn giá thực tế ban đầu của vật tư."))
                with am7:
                    am_dt = st.date_input("Hiệu lực từ:", value=_date.today(), key=f"p7_cat_adt_{ver}", help="Ngày bắt đầu áp dụng đơn giá khởi điểm này.")
                if st.button("➕ Thêm vật tư vào Danh mục", width="stretch", key=f"p7_cat_addbtn_{ver}", help="Lưu vật tư mới vào danh mục công trình."):
                    if am_name.strip():
                        sm.material_catalog.append(
                            MaterialCatalogItem(
                                item_id=f"VT-{len(sm.material_catalog) + 1:02d}",
                                material_group=am_grp,
                                work_phase=am_ph,
                                material_name=am_name.strip(),
                                spec_code=normalize_rebar_spec_code(am_spec, am_name) if "thép" in am_grp.lower() else am_spec.strip(),
                                unit=am_unit,
                                price_history=[PriceHistoryPoint(effective_date=am_dt.strftime("%Y-%m-%d"), unit_price_vnd=am_pr, note="Giá khởi điểm")],
                            )
                        )
                        _clear_export_cache()
                        st.success(f"Đã thêm vật tư «{am_name.strip()}».")
                        st.rerun()

        # --- B. DANH SÁCH TÊN NHÂN CÔNG THI CÔNG ---
        with wrk_tab:
            st.markdown("##### 👷 2. Danh sách Tên Nhân công & Lịch sử Lương theo Ngày")
            if not sm.worker_roster:
                if st.button(
                    "🔄 Nạp 6 nhân công mẫu ban đầu",
                    key=f"p7_wrk_init_{ver}",
                    help="Khởi tạo nhanh danh sách 6 nhân công tiêu biểu (thợ xây, sắt, cốp pha, phụ hồ, M&E, hoàn thiện).",
                ):
                    sm.worker_roster = generate_default_worker_roster(sm.contract.start_date)
                    _clear_export_cache()
                    st.rerun()
            else:
                today_s = _date.today().strftime("%Y-%m-%d")
                st.dataframe(
                    pd.DataFrame(
                        [
                            {
                                "Mã": w.worker_id,
                                "Họ và tên": w.full_name,
                                "Tổ đội": w.team_name,
                                "Vai trò": w.worker_role,
                                "Phần": w.work_phase,
                                "Lương/ngày hiện hành": int(resolve_price_on_date(w.wage_history, today_s, 0.0)),
                                "Số mốc lương": len(w.wage_history),
                            }
                            for w in sm.worker_roster
                        ]
                    ),
                    width="stretch",
                    hide_index=True,
                )

                wrk_lbls = [f"{w.worker_id} — {w.full_name} ({w.worker_role})" for w in sm.worker_roster]
                ws1, ws2 = st.columns([2.2, 0.9], gap="small")
                with ws1:
                    sel_wrk = st.selectbox(
                        "Chọn nhân công để xem / thêm mốc đổi lương theo ngày:",
                        wrk_lbls,
                        key=f"p7_wrk_sel_{ver}",
                        help="Chọn tên nhân công để cập nhật mức lương ngày mới áp dụng từ ngày hiệu lực cụ thể.",
                    )
                w_idx = wrk_lbls.index(sel_wrk)
                cur_wrk = sm.worker_roster[w_idx]
                with ws2:
                    st.markdown("<div style='height:1.7rem'></div>", unsafe_allow_html=True)
                    if st.button(
                        "🗑️ Xóa NC",
                        width="stretch",
                        key=f"p7_wrk_del_{w_idx}_{ver}",
                        help="Xóa nhân công khỏi danh sách hiện hành (vẫn bảo toàn lịch sử bảng công các ngày trước).",
                    ):
                        sm.worker_roster.pop(w_idx)
                        _clear_export_cache()
                        st.rerun()

                if cur_wrk.wage_history:
                    st.caption(
                        "Lịch sử lương: "
                        + " → ".join(f"**{p.effective_date}**: {p.unit_price_vnd:,.0f} đ/công" for p in sorted(cur_wrk.wage_history, key=lambda x: x.effective_date))
                    )
                wh1, wh2, wh3 = st.columns([0.95, 1.05, 1.0], gap="small")
                with wh1:
                    new_w_dt = st.date_input(
                        "Ngày áp dụng lương mới:",
                        value=_date.today(),
                        key=f"p7_wrk_wdt_{w_idx}_{ver}",
                        help="Từ ngày này trở đi, nhân công này tính theo mức lương mới; các ngày trước giữ nguyên lương cũ.",
                    )
                with wh2:
                    latest_w = resolve_price_on_date(cur_wrk.wage_history, new_w_dt.strftime("%Y-%m-%d"), 500_000.0)
                    new_w_pr = float(
                        st.number_input(
                            "Lương ngày mới (VNĐ):",
                            min_value=0.0,
                            max_value=5_000_000.0,
                            value=float(latest_w),
                            step=20_000.0,
                            key=f"p7_wrk_wpr_{w_idx}_{ver}",
                            help="Mức lương công nhật mới (VNĐ/ngày công chuẩn).",
                        )
                    )
                with wh3:
                    new_w_nt = st.text_input(
                        "Ghi chú đổi lương:",
                        value="Điều chỉnh bậc lương",
                        key=f"p7_wrk_wnt_{w_idx}_{ver}",
                        help="Ghi chú lý do tăng/điều chỉnh lương.",
                    )
                if st.button(
                    f"💾 Lưu mốc lương cho {cur_wrk.full_name}",
                    type="primary",
                    width="stretch",
                    key=f"p7_wrk_wsave_{w_idx}_{ver}",
                    help="Thêm/cập nhật mốc lương mới theo ngày hiệu lực cho nhân công đang chọn.",
                ):
                    cur_wrk.wage_history = upsert_price_history(
                        cur_wrk.wage_history, new_w_dt.strftime("%Y-%m-%d"), new_w_pr, new_w_nt
                    )
                    _clear_export_cache()
                    st.success(f"Đã lưu lương {_fmt_vnd(new_w_pr)}/công từ {new_w_dt.strftime('%Y-%m-%d')} cho {cur_wrk.full_name}.")
                    st.rerun()

            # Form thêm tên nhân công mới
            with st.container(border=True):
                st.caption("➕ Thêm tên nhân công mới vào công trình:")
                aw1, aw2, aw3 = st.columns([1.2, 1.0, 0.8])
                with aw1:
                    aw_name = st.text_input("Họ tên nhân công:", value="", key=f"p7_wrk_aname_{ver}", help="Họ tên đầy đủ của thợ/nhân công thi công tại công trường.")
                with aw2:
                    aw_team = st.selectbox("Tổ đội:", LABOR_TEAM_PRESETS, key=f"p7_wrk_ateam_{ver}", help="Tổ đội chuyên môn của nhân công.")
                with aw3:
                    aw_ph = st.selectbox("Giai đoạn:", WORK_PHASE_OPTIONS, key=f"p7_wrk_aph_{ver}", help="Phân bổ chi phí công nhật vào Phần Thô hoặc Hoàn Thiện.")
                aw4, aw5, aw6, aw7 = st.columns([0.9, 0.9, 1.0, 1.0])
                with aw4:
                    aw_role = st.selectbox("Vai trò:", _LABOR_ROLES, key=f"p7_wrk_arole_{ver}", help="Bậc thợ / vai trò trong tổ đội.")
                with aw5:
                    aw_phn = st.text_input("SĐT (tùy chọn):", value="", key=f"p7_wrk_aphn_{ver}", help="Số điện thoại liên hệ của nhân công.")
                with aw6:
                    aw_wg = float(st.number_input("Lương ban đầu (VNĐ):", min_value=0.0, max_value=5_000_000.0, value=_DEFAULT_ROLE_WAGES.get(aw_role, 500_000.0), step=20_000.0, key=f"p7_wrk_awg_{ver}", help="Đơn giá ngày công khởi điểm."))
                with aw7:
                    aw_dt = st.date_input("Hiệu lực từ:", value=_date.today(), key=f"p7_wrk_adt_{ver}", help="Ngày bắt đầu áp dụng mức lương khởi điểm.")
                if st.button("➕ Thêm nhân công vào Danh sách", width="stretch", key=f"p7_wrk_addbtn_{ver}", help="Lưu tên nhân công mới vào danh sách công trình."):
                    if aw_name.strip():
                        sm.worker_roster.append(
                            WorkerProfile(
                                worker_id=f"NC-{len(sm.worker_roster) + 1:02d}",
                                full_name=aw_name.strip(),
                                team_name=aw_team,
                                worker_role=aw_role,
                                work_phase=aw_ph,
                                phone=aw_phn.strip(),
                                wage_history=[PriceHistoryPoint(effective_date=aw_dt.strftime("%Y-%m-%d"), unit_price_vnd=aw_wg, note="Lương khởi điểm")],
                            )
                        )
                        _clear_export_cache()
                        st.success(f"Đã thêm nhân công «{aw_name.strip()}».")
                        st.rerun()

        if st.button(
            "🔁 Tính lại đơn giá các dòng Nhật ký đã gắn mã Danh mục theo ĐÚNG ngày hiệu lực (Không nhân đồng loạt)",
            width="stretch",
            key=f"p7_recalc_hist_prices_{ver}",
            help="Duyệt từng trang Nhật ký theo ngày D và tra đúng mốc giá hiệu lực <= D của từng vật tư/nhân công (dùng khi bổ sung mốc giá hồi tố).",
        ):
            res_rec = recalculate_entries_by_price_history(sm)
            _clear_export_cache()
            st.success(
                f"Đã cập nhật đúng theo mốc ngày cho {res_rec['labor_updated']} dòng công và {res_rec['material_updated']} phiếu vật tư."
            )
            st.rerun()


def render_site_diary_tab(info: ProjectInfo, boq_report: Any, ver: int) -> None:
    """Tab 2: Danh mục Vật tư/Nhân công (giá theo ngày), Nhật ký thi công, Chấm công, Vật tư & Chi phí Thầu phụ."""
    sm: SiteManagementData = info.site_management
    summ = summarize_site_management(info, boq_report=boq_report)
    pf = summ["profile"]

    render_zone_header(
        "📓 Danh mục Vật tư – Nhân công (Giá theo ngày), Sổ Nhật ký, Chấm công & Thầu phụ",
        "input",
        "Quản lý bộ vật tư & danh sách nhân công có lịch sử giá/lương theo ngày, ghi nhật ký Phụ lục IIa NĐ 06/2021, chấm công, nhập vật tư và chi phí thầu phụ.",
    )

    # 0. Bộ danh mục vật tư & danh sách nhân công kèm lịch sử giá theo ngày
    _render_master_catalogs_section(sm, pf, ver)

    zone_opts: List[str] = ["Phần Móng & Ngầm"]
    if pf.get("has_basement"):
        zone_opts.append("Tầng hầm / Bán hầm")
    zone_opts.extend(pf.get("story_names") or ["Tầng 1", "Tầng 2", "Tầng Mái"])
    zone_opts.extend(["Cầu thang / Thang máy", "Hoàn thiện & M&E", "Toàn công trình"])

    # --- 1. TẠO HOẶC CHỌN NGÀY NHẬT KÝ ---
    c_sel, c_new = st.columns([1.45, 1.0], gap="medium")
    with c_new:
        with st.container(border=True):
            st.markdown("##### ➕ Mở trang Nhật ký ngày mới")
            new_d = st.date_input(
                "Chọn ngày ghi nhật ký:",
                value=_date.today(),
                key=f"p7_new_diary_date_{ver}",
                help="Chọn ngày thi công cần lập trang Nhật ký theo Phụ lục IIa Nghị định 06/2021/NĐ-CP.",
            )
            new_zone = st.selectbox(
                "Khu vực / Tầng thi công chính:",
                zone_opts,
                key=f"p7_new_diary_zone_{ver}",
                help="Chọn tầng hoặc khu vực đang thi công chính trong ngày.",
            )
            if st.button(
                "📝 Tạo / Mở trang Nhật ký ngày này",
                type="primary",
                width="stretch",
                key=f"p7_btn_add_diary_{ver}",
                help="Tạo mới trang nhật ký cho ngày đã chọn (nếu đã tồn tại sẽ tự chọn mở trang đó).",
            ):
                d_str = new_d.strftime("%Y-%m-%d")
                existing_idx = next((i for i, e in enumerate(sm.diary_entries) if e.date == d_str), None)
                if existing_idx is None:
                    sm.diary_entries.append(
                        DailyDiaryEntry(
                            entry_id=f"NK-{len(sm.diary_entries) + 1:03d}",
                            date=d_str,
                            story_zone=new_zone,
                            progress_pct=summ["latest_progress_pct"],
                        )
                    )
                    sm.diary_entries.sort(key=lambda x: x.date)
                    _clear_export_cache()
                st.session_state[f"p7_selected_diary_date_{ver}"] = d_str
                st.rerun()

    with c_sel:
        if not sm.diary_entries:
            st.info("📌 Chưa có trang nhật ký nào. Hãy chọn ngày ở khung bên phải và nhấn **«Tạo / Mở trang Nhật ký ngày này»** để bắt đầu ghi nhật ký, chấm nhân công & nhập vật tư.")
            cur_entry = None
        else:
            dates_sorted = sorted([e.date for e in sm.diary_entries], reverse=True)
            default_d = st.session_state.get(f"p7_selected_diary_date_{ver}")
            if default_d not in dates_sorted:
                default_d = dates_sorted[0]
            sel_col, del_day_col = st.columns([2.2, 0.9], gap="small")
            with sel_col:
                sel_date = st.selectbox(
                    f"📅 Chọn trang Nhật ký đang biên tập ({len(dates_sorted)} ngày đã ghi):",
                    dates_sorted,
                    index=dates_sorted.index(default_d),
                    key=f"p7_sel_diary_box_{ver}",
                    help="Chọn ngày để xem/cập nhật nhật ký thi công, bảng chấm công và phiếu nhập vật tư (tự tra giá đúng ngày này).",
                )
                st.session_state[f"p7_selected_diary_date_{ver}"] = sel_date
            cur_entry = next(e for e in sm.diary_entries if e.date == sel_date)
            with del_day_col:
                st.markdown("<div style='height:1.7rem'></div>", unsafe_allow_html=True)
                if st.button(
                    "🗑️ Xóa ngày này",
                    width="stretch",
                    key=f"p7_btn_del_day_{cur_entry.date}_{ver}",
                    help="Xóa trang nhật ký ngày đang chọn.",
                ):
                    sm.diary_entries = [e for e in sm.diary_entries if e.date != sel_date]
                    st.session_state.pop(f"p7_selected_diary_date_{ver}", None)
                    _clear_export_cache()
                    st.rerun()

            day_man_days = sum(lb.man_days for lb in cur_entry.labor_entries)
            day_labor_vnd = sum(lb.total_cost_vnd for lb in cur_entry.labor_entries)
            day_mat_vnd = sum(mt.total_cost_vnd for mt in cur_entry.material_entries if "từ chối" not in mt.qc_status.lower())
            k1, k2, k3 = st.columns(3)
            k1.metric("🤖 Công trong ngày", f"{day_man_days:.1f} công", f"{len(cur_entry.labor_entries)} dòng")
            k2.metric("🤖 Chi nhân công ngày", _fmt_vnd(day_labor_vnd), f"Lũy kế: {_fmt_vnd(summ['total_labor_cost_vnd'])}")
            k3.metric("🤖 Vật tư nhập ngày", _fmt_vnd(day_mat_vnd), f"Lũy kế: {_fmt_vnd(summ['total_material_cost_vnd'])}")

    if cur_entry is not None:
        # --- 2. THÔNG TIN NHẬT KÝ HIỆN TRƯỜNG NGÀY ĐANG CHỌN ---
        with st.expander(f"📋 Nội dung Nhật ký Thi công ngày {cur_entry.date} (Phụ lục IIa NĐ 06/2021/NĐ-CP)", expanded=True):
            r1c1, r1c2, r1c3, r1c4 = st.columns(4)
            with r1c1:
                w_am_idx = WEATHER_OPTIONS.index(cur_entry.weather_am) if cur_entry.weather_am in WEATHER_OPTIONS else 0
                ed_wam = st.selectbox("Thời tiết buổi sáng:", WEATHER_OPTIONS, index=w_am_idx, key=f"p7_wam_{cur_entry.date}_{ver}", help="Điều kiện thời tiết buổi sáng theo Phụ lục IIa NĐ 06/2021.")
            with r1c2:
                w_pm_idx = WEATHER_OPTIONS.index(cur_entry.weather_pm) if cur_entry.weather_pm in WEATHER_OPTIONS else 0
                ed_wpm = st.selectbox("Thời tiết buổi chiều:", WEATHER_OPTIONS, index=w_pm_idx, key=f"p7_wpm_{cur_entry.date}_{ver}", help="Điều kiện thời tiết buổi chiều để làm căn cứ gia hạn tiến độ nếu có mưa lớn.")
            with r1c3:
                ed_rain = float(st.number_input("Giờ ngừng do mưa/sự cố (giờ):", min_value=0.0, max_value=24.0, value=float(cur_entry.rain_stop_hours), step=0.5, key=f"p7_rain_{cur_entry.date}_{ver}", help="Số giờ tạm ngừng thi công ngoài trời do thời tiết bất lợi."))
            with r1c4:
                ed_prog = float(st.number_input("Tiến độ lũy kế (%):", min_value=0.0, max_value=100.0, value=float(cur_entry.progress_pct), step=1.0, key=f"p7_prog_{cur_entry.date}_{ver}", help="Tỷ lệ % khối lượng hoàn thành lũy kế của toàn công trình."))

            r2c1, r2c2 = st.columns([1.0, 2.0])
            with r2c1:
                z_idx = zone_opts.index(cur_entry.story_zone) if cur_entry.story_zone in zone_opts else 0
                ed_zone = st.selectbox("Hạng mục / Tầng thi công:", zone_opts, index=z_idx, key=f"p7_zone_{cur_entry.date}_{ver}", help="Vị trí thi công chính được ghi nhận trong trang nhật ký.")
                ed_temp = st.text_input("Nhiệt độ môi trường (°C):", value=cur_entry.temp_c, key=f"p7_temp_{cur_entry.date}_{ver}", help="Khoảng nhiệt độ ngày (quan trọng khi đổ & bảo dưỡng bê tông).")
            with r2c2:
                ed_work = st.text_area("Diễn biến & Công việc thi công chính trong ngày:", value=cur_entry.work_summary, height=105, key=f"p7_work_{cur_entry.date}_{ver}", help="Mô tả cụ thể đầu việc thi công trong ngày, vị trí trục/tầng.")

            r3c1, r3c2 = st.columns(2)
            with r3c1:
                ed_eqp = st.text_input("Máy móc, thiết bị thi công huy động:", value=cur_entry.equipment_used, key=f"p7_eqp_{cur_entry.date}_{ver}", help="Liệt kê thiết bị hiện trường (máy trộn, đầm dùi, tời, bơm BT...).")
                ed_hse = st.text_input("An toàn lao động & Vệ sinh môi trường (HSE):", value=cur_entry.safety_hse_note, key=f"p7_hse_{cur_entry.date}_{ver}", help="Trang bị bảo hộ, giàn giáo, lưới bao che, điện thi công.")
                ed_qc = st.text_input("Tình hình chất lượng / Xử lý kỹ thuật:", value=cur_entry.quality_issue_note, key=f"p7_qc_{cur_entry.date}_{ver}", help="Kiểm tra cốt thép, cốp pha, độ sụt bê tông, biện pháp khắc phục.")
            with r3c2:
                ed_sup = st.text_area("Ý kiến chỉ đạo của Tư vấn giám sát (TVGS):", value=cur_entry.supervisor_comment, height=78, key=f"p7_sup_{cur_entry.date}_{ver}", help="Ý kiến kiểm tra, yêu cầu chỉnh sửa hoặc xác nhận của TVGS.")
                ed_cli = st.text_area("Ý kiến / Xác nhận của Chủ đầu tư:", value=cur_entry.client_comment, height=78, key=f"p7_cli_cmt_{cur_entry.date}_{ver}", help="Yêu cầu thay đổi hoặc xác nhận hiện trường của Chủ đầu tư.")

            if st.button(
                f"💾 Lưu nội dung Nhật ký ngày {cur_entry.date}",
                type="primary",
                width="stretch",
                key=f"p7_btn_save_diary_{cur_entry.date}_{ver}",
                help="Lưu toàn bộ diễn biến, thời tiết, ATLĐ, ý kiến TVGS & Chủ đầu tư của ngày đang chọn vào hồ sơ xuất Word/Excel.",
            ):
                cur_entry.weather_am = ed_wam
                cur_entry.weather_pm = ed_wpm
                cur_entry.rain_stop_hours = ed_rain
                cur_entry.progress_pct = ed_prog
                cur_entry.story_zone = ed_zone
                cur_entry.temp_c = ed_temp
                cur_entry.work_summary = ed_work
                cur_entry.equipment_used = ed_eqp
                cur_entry.safety_hse_note = ed_hse
                cur_entry.quality_issue_note = ed_qc
                cur_entry.supervisor_comment = ed_sup
                cur_entry.client_comment = ed_cli
                _clear_export_cache()
                st.success(f"✅ Đã lưu nội dung Nhật ký ngày {cur_entry.date}.")
                st.rerun()

        # --- 3. BẢNG CHẤM NHÂN CÔNG TRONG NGÀY (HỖ TRỢ TÊN NHÂN CÔNG + TỰ TRA LƯƠNG THEO NGÀY) ---
        with st.expander(f"👷 Chấm nhân công ngày {cur_entry.date} ({len(cur_entry.labor_entries)} dòng — {day_man_days:.1f} công)", expanded=True):
            lb_mode = st.radio(
                "Phương thức chấm công:",
                ["Chấm theo Tên nhân công (từ Danh sách — tự lấy đúng lương ngày này)", "Chấm gộp theo Tổ đội"],
                horizontal=True,
                index=0 if sm.worker_roster else 1,
                key=f"p7_lb_mode_{cur_entry.date}_{ver}",
                help="Chọn chấm từng tên nhân công để hệ thống tự động tra đúng mức lương hiệu lực tại ngày nhật ký.",
            )
            if lb_mode.startswith("Chấm theo Tên") and sm.worker_roster:
                w_opts = [f"{w.worker_id} — {w.full_name} ({w.worker_role})" for w in sm.worker_roster]
                lc1, lc2, lc3, lc4 = st.columns([1.6, 0.85, 0.95, 0.85])
                with lc1:
                    sel_w_lbl = st.selectbox("Chọn nhân công:", w_opts, key=f"p7_lb_wsel_{cur_entry.date}_{ver}", help="Danh sách nhân công đã lưu ở Bộ danh mục phía trên.")
                w_obj = sm.worker_roster[w_opts.index(sel_w_lbl)]
                eff_wage = resolve_price_on_date(w_obj.wage_history, cur_entry.date, _DEFAULT_ROLE_WAGES.get(w_obj.worker_role, 500_000.0))
                with lc2:
                    lb_fac = float(st.number_input("Hệ số công:", min_value=0.25, max_value=2.0, value=1.0, step=0.25, key=f"p7_lb_wfac_{cur_entry.date}_{ver}", help="0.5 nửa ngày; 1.0 đủ ngày; 1.5 tăng ca."))
                with lc3:
                    lb_wage = float(
                        st.number_input(
                            f"Lương ngày {cur_entry.date} (VNĐ):",
                            min_value=0.0,
                            max_value=5_000_000.0,
                            value=float(eff_wage),
                            step=20_000.0,
                            key=f"p7_lb_wwg_{cur_entry.date}_{w_obj.worker_id}_{int(eff_wage)}_{ver}",
                            help="Tự động tra theo mốc lương hiệu lực gần nhất <= ngày nhật ký và đóng băng vào dòng chấm công này.",
                        )
                    )
                with lc4:
                    lb_phase = st.selectbox("Giai đoạn:", WORK_PHASE_OPTIONS, index=WORK_PHASE_OPTIONS.index(w_obj.work_phase) if w_obj.work_phase in WORK_PHASE_OPTIONS else 0, key=f"p7_lb_wph_{cur_entry.date}_{w_obj.worker_id}_{ver}", help="Phân bổ chi phí công nhật vào Phần Thô hay Hoàn Thiện.")
                lb_note = st.text_input("Vị trí / Ghi chú công việc:", value=cur_entry.story_zone, key=f"p7_lb_wnote_{cur_entry.date}_{ver}", help="Vị trí trục/tầng hoặc đầu việc nhân công thực hiện trong ngày.")
                if st.button("➕ Ghi chấm công nhân công này", type="primary", width="stretch", key=f"p7_btn_add_wlb_{cur_entry.date}_{ver}", help="Lưu dòng chấm công với đơn giá đã đóng băng cho đúng ngày này."):
                    cur_entry.labor_entries.append(
                        DailyLaborEntry(
                            team_name=w_obj.team_name,
                            worker_role=w_obj.worker_role,
                            headcount=1,
                            day_factor=lb_fac,
                            unit_wage_vnd=lb_wage,
                            work_zone=cur_entry.story_zone,
                            note=lb_note,
                            worker_id=w_obj.worker_id,
                            worker_name=w_obj.full_name,
                            work_phase=lb_phase,
                        )
                    )
                    _clear_export_cache()
                    st.rerun()
            else:
                lc1, lc2, lc3, lc4, lc5, lc6 = st.columns([1.3, 0.95, 0.65, 0.75, 0.95, 0.85])
                with lc1:
                    lb_team = st.selectbox("Tổ đội thi công:", LABOR_TEAM_PRESETS, key=f"p7_lb_team_{cur_entry.date}_{ver}", help="Chọn tổ đội nhân công làm việc trong ngày.")
                with lc2:
                    lb_role = st.selectbox("Bậc thợ / Vai trò:", _LABOR_ROLES, key=f"p7_lb_role_{cur_entry.date}_{ver}", help="Phân loại bậc thợ phục vụ chấm công.")
                role_idx = _LABOR_ROLES.index(lb_role)
                with lc3:
                    lb_cnt = int(st.number_input("Số người:", min_value=1, max_value=200, value=4, step=1, key=f"p7_lb_cnt_{cur_entry.date}_{ver}", help="Số lượng nhân công thực tế của tổ đội trong ngày."))
                with lc4:
                    lb_fac = float(st.number_input("Hệ số công:", min_value=0.25, max_value=2.0, value=1.0, step=0.25, key=f"p7_lb_fac_{cur_entry.date}_{ver}", help="0.5 nửa ngày; 1.0 đủ ngày; 1.5 tăng ca."))
                with lc5:
                    lb_wage = float(st.number_input("Đơn giá công (VNĐ):", min_value=0.0, max_value=5_000_000.0, value=_DEFAULT_ROLE_WAGES.get(lb_role, 500_000.0), step=20_000.0, key=f"p7_lb_wage_{cur_entry.date}_{role_idx}_{ver}", help="Đơn giá ngày công đóng băng cho đúng ngày này."))
                with lc6:
                    def_lph = "Phần Hoàn Thiện" if any(k in lb_team.lower() for k in ("m&e", "sơn", "ốp lát")) else "Phần Thô"
                    lb_phase = st.selectbox("Giai đoạn:", WORK_PHASE_OPTIONS, index=WORK_PHASE_OPTIONS.index(def_lph), key=f"p7_lb_ph_{cur_entry.date}_{ver}", help="Gắn chi phí nhân công vào Phần Thô hoặc Phần Hoàn Thiện.")
                lb_note = st.text_input("Vị trí làm việc / Ghi chú chấm công:", value=cur_entry.story_zone, key=f"p7_lb_note_{cur_entry.date}_{ver}", help="Ghi chú công việc tổ đội thực hiện.")
                if st.button("➕ Ghi dòng chấm công tổ đội", type="primary", width="stretch", key=f"p7_btn_add_lb_{cur_entry.date}_{ver}", help="Lưu dòng chấm công tổ đội vào trang nhật ký ngày đang chọn."):
                    cur_entry.labor_entries.append(
                        DailyLaborEntry(
                            team_name=lb_team,
                            worker_role=lb_role,
                            headcount=lb_cnt,
                            day_factor=lb_fac,
                            unit_wage_vnd=lb_wage,
                            work_zone=cur_entry.story_zone,
                            note=lb_note,
                            work_phase=lb_phase,
                        )
                    )
                    _clear_export_cache()
                    st.rerun()

            if cur_entry.labor_entries:
                st.dataframe(
                    pd.DataFrame(
                        [
                            {
                                "TT": idx + 1,
                                "Nhân công / Tổ đội": f"{x.worker_name} ({x.team_name})" if x.worker_name else x.team_name,
                                "Bậc thợ": x.worker_role,
                                "Phần": x.work_phase,
                                "SL": x.headcount,
                                "Hệ số": x.day_factor,
                                "Tổng công": x.man_days,
                                "Đơn giá ngày (VNĐ)": int(x.unit_wage_vnd),
                                "Thành tiền (VNĐ)": int(x.total_cost_vnd),
                                "Ghi chú": x.note,
                            }
                            for idx, x in enumerate(cur_entry.labor_entries)
                        ]
                    ),
                    width="stretch",
                    hide_index=True,
                )
                dl1, dl2 = st.columns([2.2, 0.9], gap="small")
                lb_labels = [
                    f"#{i + 1} — {x.worker_name or x.team_name} ({x.man_days:.1f} công × {x.unit_wage_vnd:,.0f} đ)"
                    for i, x in enumerate(cur_entry.labor_entries)
                ]
                with dl1:
                    sel_lb_del = st.selectbox("Chọn dòng chấm công cần xóa:", lb_labels, index=len(lb_labels) - 1, key=f"p7_sel_del_lb_{cur_entry.date}_{ver}", help="Chọn dòng chấm công muốn xóa.")
                with dl2:
                    st.markdown("<div style='height:1.7rem'></div>", unsafe_allow_html=True)
                    if st.button("🗑️ Xóa dòng đã chọn", width="stretch", key=f"p7_btn_del_lb_{cur_entry.date}_{ver}", help="Xóa đúng dòng chấm công đang chọn."):
                        cur_entry.labor_entries.pop(lb_labels.index(sel_lb_del))
                        _clear_export_cache()
                        st.rerun()

        # --- 4. BẢNG VẬT TƯ NHẬP TRONG NGÀY (TỰ TRA ĐƠN GIÁ THEO NGÀY TỪ DANH MỤC) ---
        with st.expander(f"🚚 Vật tư nhập công trường ngày {cur_entry.date} ({len(cur_entry.material_entries)} phiếu — {_fmt_vnd(day_mat_vnd)})", expanded=True):
            mt_mode = st.radio(
                "Chọn nguồn vật tư:",
                ["Chọn từ Danh mục Vật tư công trình (tự lấy đúng giá ngày này)", "Nhập vật tư tự do"],
                horizontal=True,
                index=0 if sm.material_catalog else 1,
                key=f"p7_mt_mode_{cur_entry.date}_{ver}",
                help="Chọn từ Danh mục để tự động lấy đơn giá đang có hiệu lực tại ngày nhật ký này.",
            )
            cat_id_sel = ""
            if mt_mode.startswith("Chọn từ Danh mục") and sm.material_catalog:
                c_opts = [f"{c.item_id} — {c.material_name} ({c.unit})" for c in sm.material_catalog]
                sel_c_lbl = st.selectbox("Chọn vật tư trong Danh mục:", c_opts, key=f"p7_mt_csel_{cur_entry.date}_{ver}", help="Tự động điền nhóm, quy cách, đơn vị và đơn giá đúng ngày nhật ký.")
                c_obj = sm.material_catalog[c_opts.index(sel_c_lbl)]
                cat_id_sel = c_obj.item_id
                mt_grp = c_obj.material_group
                mt_name = c_obj.material_name
                mt_spec = c_obj.spec_code
                mt_unit = c_obj.unit
                def_price = resolve_price_on_date(c_obj.price_history, cur_entry.date, 0.0)
                def_phase = c_obj.work_phase
                key_tag = f"cat_{c_obj.item_id}_{int(def_price)}"
            else:
                mc1, mc2, mc3, mc4 = st.columns([1.2, 1.4, 0.8, 0.8])
                with mc1:
                    mt_grp = st.selectbox("Nhóm vật tư:", MATERIAL_GROUP_OPTIONS, key=f"p7_mt_grp_{cur_entry.date}_{ver}", help="Chọn nhóm vật tư nhập.")
                grp_idx = MATERIAL_GROUP_OPTIONS.index(mt_grp)
                def_name, def_spec, def_unit, def_price = _default_material_preset(mt_grp, pf)
                def_phase = "Phần Hoàn Thiện" if any(k in mt_grp.lower() for k in ("hoàn thiện", "m&e")) else "Phần Thô"
                with mc2:
                    mt_name = st.text_input("Tên vật tư / Quy cách:", value=def_name, key=f"p7_mt_name_{cur_entry.date}_{grp_idx}_{ver}", help="Tên chi tiết, mác vật tư nhập về công trường.")
                with mc3:
                    mt_spec = st.text_input("Mã / Đường kính:", value=def_spec, key=f"p7_mt_spec_{cur_entry.date}_{grp_idx}_{ver}", help="Với cốt thép ghi Ø16, D16 hoặc 16 — tự chuẩn hóa Ø16.")
                with mc4:
                    mt_unit = st.selectbox("Đơn vị tính:", UNIT_OPTIONS, index=UNIT_OPTIONS.index(def_unit) if def_unit in UNIT_OPTIONS else 0, key=f"p7_mt_unit_{cur_entry.date}_{grp_idx}_{ver}", help="Đơn vị đo lường theo phiếu giao hàng.")
                key_tag = f"free_{grp_idx}"

            mc5, mc6, mc7, mc8, mc9p = st.columns([0.85, 1.05, 0.85, 1.0, 0.9])
            with mc5:
                mt_qty = float(st.number_input("Số lượng nhập:", min_value=0.0, max_value=1_000_000.0, value=10.0, step=1.0, key=f"p7_mt_qty_{cur_entry.date}_{key_tag}_{ver}", help="Khối lượng vật tư thực nhận tại công trường."))
            with mc6:
                mt_price = float(st.number_input(f"Đơn giá ngày {cur_entry.date} (VNĐ):", min_value=0.0, max_value=500_000_000.0, value=float(def_price), step=1_000.0, key=f"p7_mt_price_{cur_entry.date}_{key_tag}_{ver}", help="Đơn giá thực tế đóng băng tại đúng ngày nhập này."))
            with mc7:
                mt_phase = st.selectbox("Giai đoạn:", WORK_PHASE_OPTIONS, index=WORK_PHASE_OPTIONS.index(def_phase) if def_phase in WORK_PHASE_OPTIONS else 0, key=f"p7_mt_ph_{cur_entry.date}_{key_tag}_{ver}", help="Gắn chi phí vật tư vào Phần Thô hoặc Phần Hoàn Thiện để đối chiếu Báo giá.")
            with mc8:
                mt_sup = st.text_input("Nhà cung cấp / Trạm trộn:", value="", key=f"p7_mt_sup_{cur_entry.date}_{ver}", help="Tên đại lý vật tư hoặc trạm trộn bê tông.")
            with mc9p:
                mt_pay_st = st.selectbox("Thanh toán NCC:", ["Đã thanh toán", "Công nợ chưa trả"], key=f"p7_mt_payst_{cur_entry.date}_{ver}", help="Đánh dấu công nợ nếu mua ghi sổ đại lý chưa thanh toán tiền.")

            mc9, mc10, mc11, mc12 = st.columns([0.75, 0.95, 0.9, 1.5])
            with mc9:
                mt_cocq = st.checkbox("Đủ CO/CQ", value=True, key=f"p7_mt_cocq_{cur_entry.date}_{ver}", help="Đánh dấu nếu lô hàng có đủ chứng chỉ xuất xứ & chất lượng.")
            with mc10:
                mt_qc = st.selectbox("Kiểm tra QC:", ["Đạt", "Chờ thí nghiệm", "Từ chối trả về"], key=f"p7_mt_qc_{cur_entry.date}_{ver}", help="Lô 'Từ chối trả về' không cộng vào chi phí & lũy kế BOQ.")
            with mc11:
                mt_doc_no = st.text_input("Số phiếu / HĐ:", value="", key=f"p7_mt_docno_{cur_entry.date}_{ver}", help="Số phiếu giao hàng / hóa đơn.")
            with mc12:
                mt_note = st.text_input("Ghi chú lô vật tư:", value="", key=f"p7_mt_note_{cur_entry.date}_{ver}", help="Ví dụ: Độ sụt 12cm, đổ dầm sàn Tầng 2.")

            if st.button("➕ Ghi phiếu nhập vật tư", type="primary", width="stretch", key=f"p7_btn_add_mt_{cur_entry.date}_{ver}", help="Lưu phiếu nhập vật tư vào sổ nhật ký ngày đang chọn với đơn giá đã đóng băng."):
                norm_spec = normalize_rebar_spec_code(mt_spec, mt_name) if "thép" in mt_grp.lower() else mt_spec.strip()
                cur_entry.material_entries.append(
                    DailyMaterialEntry(
                        material_group=mt_grp,
                        material_name=mt_name or mt_grp,
                        spec_code=norm_spec,
                        unit=mt_unit,
                        quantity=mt_qty,
                        unit_price_vnd=mt_price,
                        supplier=mt_sup,
                        delivery_note_no=mt_doc_no,
                        has_co_cq=mt_cocq,
                        qc_status=mt_qc,
                        note=mt_note,
                        catalog_item_id=cat_id_sel,
                        work_phase=mt_phase,
                        payment_status=mt_pay_st,
                    )
                )
                _clear_export_cache()
                st.rerun()

            if cur_entry.material_entries:
                st.dataframe(
                    pd.DataFrame(
                        [
                            {
                                "TT": idx + 1,
                                "Phần": x.work_phase,
                                "Nhóm vật tư": x.material_group,
                                "Tên vật tư": x.material_name,
                                "ĐVT": x.unit,
                                "SL": x.quantity,
                                "Đơn giá (VNĐ)": int(x.unit_price_vnd),
                                "Thành tiền (VNĐ)": int(x.total_cost_vnd),
                                "TT NCC": x.payment_status,
                                "QC": x.qc_status,
                            }
                            for idx, x in enumerate(cur_entry.material_entries)
                        ]
                    ),
                    width="stretch",
                    hide_index=True,
                )
                dm1, dm2 = st.columns([2.2, 0.9], gap="small")
                mt_labels = [f"#{i + 1} — {x.material_name} ({x.quantity:g} {x.unit}, {_fmt_vnd(x.total_cost_vnd)})" for i, x in enumerate(cur_entry.material_entries)]
                with dm1:
                    sel_mt_del = st.selectbox("Chọn phiếu vật tư cần xóa:", mt_labels, index=len(mt_labels) - 1, key=f"p7_sel_del_mt_{cur_entry.date}_{ver}", help="Chọn phiếu vật tư cần xóa.")
                with dm2:
                    st.markdown("<div style='height:1.7rem'></div>", unsafe_allow_html=True)
                    if st.button("🗑️ Xóa phiếu đã chọn", width="stretch", key=f"p7_btn_del_mt_{cur_entry.date}_{ver}", help="Xóa đúng phiếu vật tư đang chọn."):
                        cur_entry.material_entries.pop(mt_labels.index(sel_mt_del))
                        _clear_export_cache()
                        st.rerun()

    # --- 5. CHI PHÍ THẦU PHỤ / KHOÁN GỌN & CHI PHÍ CHUNG CÔNG TRƯỜNG ---
    with st.expander(
        f"🧾 Chi phí Thầu phụ / Khoán gọn & Chi phí chung công trường ({len(sm.subcontract_expenses)} khoản — Tổng: {_fmt_vnd(summ['total_subcontract_cost_vnd'])})",
        expanded=False,
    ):
        st.caption("Ghi nhận các khoản ngoài vật tư lẻ & công nhật (ca bơm bê tông, ép cọc trọn gói, thuê giàn giáo/cốp pha, khoán cửa/đá/thạch cao/M&E, điện nước công trường) để tính Lãi/Lỗ thực tế chính xác.")
        sc1, sc2, sc3, sc4 = st.columns([0.9, 0.9, 1.3, 1.1])
        with sc1:
            sub_dt = st.date_input("Ngày chi / phát sinh:", value=_date.today(), key=f"p7_sub_dt_{ver}", help="Ngày thanh toán hoặc nghiệm thu khối lượng thầu phụ.")
        with sc2:
            sub_ph = st.selectbox("Giai đoạn:", WORK_PHASE_OPTIONS, key=f"p7_sub_ph_{ver}", help="Phân bổ chi phí vào Phần Thô hoặc Phần Hoàn Thiện.")
        with sc3:
            sub_grp = st.selectbox("Loại chi phí:", SUBCONTRACT_GROUP_OPTIONS, key=f"p7_sub_grp_{ver}", help="Phân nhóm chi phí thầu phụ / máy thi công / chi phí chung.")
        with sc4:
            sub_vend = st.text_input("Đơn vị thầu phụ / NCC:", value="", key=f"p7_sub_vend_{ver}", help="Tên đội khoán, đơn vị bơm BT hoặc nhà cung cấp dịch vụ.")

        sc5, sc6, sc7 = st.columns([1.6, 1.0, 0.9])
        with sc5:
            sub_desc = st.text_input("Nội dung chi phí:", value="", key=f"p7_sub_desc_{ver}", help="Ví dụ: Ca bơm cần đổ sàn Tầng 2, Khoán lắp đặt cửa nhôm Xingfa...")
        with sc6:
            sub_amt = float(st.number_input("Số tiền (VNĐ):", min_value=0.0, max_value=50_000_000_000.0, value=0.0, step=500_000.0, key=f"p7_sub_amt_{ver}", help="Tổng giá trị khoản chi thầu phụ / chi phí chung."))
        with sc7:
            sub_pst = st.selectbox("Trạng thái chi:", ["Đã thanh toán", "Công nợ chưa trả"], key=f"p7_sub_pst_{ver}", help="Đánh dấu nếu chưa chi tiền để theo dõi công nợ công trình.")

        if st.button("➕ Ghi khoản chi Thầu phụ / Chi phí chung", type="primary", width="stretch", key=f"p7_sub_add_{ver}", help="Lưu khoản chi vào sổ chi phí thực tế công trình."):
            if sub_desc.strip() and sub_amt > 0:
                sm.subcontract_expenses.append(
                    SubcontractExpenseEntry(
                        entry_id=f"TP-{len(sm.subcontract_expenses) + 1:02d}",
                        date=sub_dt.strftime("%Y-%m-%d"),
                        work_phase=sub_ph,
                        expense_group=sub_grp,
                        description=sub_desc.strip(),
                        vendor_name=sub_vend.strip(),
                        amount_vnd=sub_amt,
                        payment_status=sub_pst,
                    )
                )
                _clear_export_cache()
                st.success(f"Đã ghi khoản chi «{sub_desc.strip()}» ({_fmt_vnd(sub_amt)}).")
                st.rerun()

        if sm.subcontract_expenses:
            st.dataframe(
                pd.DataFrame(
                    [
                        {
                            "Mã": s.entry_id,
                            "Ngày": s.date,
                            "Phần": s.work_phase,
                            "Loại chi phí": s.expense_group,
                            "Nội dung": s.description,
                            "Đơn vị": s.vendor_name,
                            "Số tiền (VNĐ)": int(s.amount_vnd),
                            "Thanh toán": s.payment_status,
                        }
                        for s in sm.subcontract_expenses
                    ]
                ),
                width="stretch",
                hide_index=True,
            )
            sd1, sd2 = st.columns([2.2, 0.9], gap="small")
            s_lbls = [f"{s.entry_id} — {s.description} ({_fmt_vnd(s.amount_vnd)})" for s in sm.subcontract_expenses]
            with sd1:
                sel_sdel = st.selectbox("Chọn khoản chi cần xóa:", s_lbls, index=len(s_lbls) - 1, key=f"p7_sub_sel_del_{ver}", help="Chọn khoản chi thầu phụ/chi phí chung muốn xóa.")
            with sd2:
                st.markdown("<div style='height:1.7rem'></div>", unsafe_allow_html=True)
                if st.button("🗑️ Xóa khoản chi", width="stretch", key=f"p7_sub_del_{ver}", help="Xóa khoản chi đang chọn."):
                    sm.subcontract_expenses.pop(s_lbls.index(sel_sdel))
                    _clear_export_cache()
                    st.rerun()

    # --- 6. TỔNG HỢP LŨY KẾ NHÂN CÔNG & ĐỐI CHIẾU VẬT TƯ VS BOQ BƯỚC 5 ---
    with st.expander("📊 Tổng hợp Lũy kế Nhân công theo Tổ đội & Đối chiếu Vật tư thực nhập vs BOQ", expanded=bool(summ["boq_compare_rows"])):
        t1, t2 = st.columns([1.0, 1.35], gap="medium")
        with t1:
            st.markdown("##### 👷 Lũy kế Nhân công theo tổ đội")
            if summ["labor_by_team"]:
                st.dataframe(pd.DataFrame(summ["labor_by_team"]), width="stretch", hide_index=True)
            else:
                st.caption("Chưa có dữ liệu chấm công lũy kế.")
        with t2:
            st.markdown("##### 📦 Đối chiếu Vật tư thực nhập lũy kế vs Dự toán / BOQ")
            if summ["boq_compare_rows"]:
                st.dataframe(pd.DataFrame(summ["boq_compare_rows"]), width="stretch", hide_index=True)
            else:
                st.caption("Nhập dữ liệu bê tông / thép / cọc hoặc chạy Bước 5 BOQ để bật đối chiếu kiểm soát hao hụt tự động.")
