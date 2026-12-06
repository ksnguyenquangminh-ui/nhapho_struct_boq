"""Trang Quản Lý & Nghiệm Thu Công trình (Nhật ký, Chấm công, Vật tư, Nghiệm thu & Hợp đồng chuẩn hiện hành)."""

from __future__ import annotations

import hashlib
import inspect
import json
import re
from datetime import datetime
from typing import List

import streamlit as st

from core.site_management import (
    SITE_STANDARDS_OVERVIEW_MD,
    generate_default_acceptance_records,
    generate_default_finishing_quote_items,
    generate_default_material_catalog,
    generate_default_payment_milestones,
    generate_default_worker_roster,
    generate_rough_quote_items,
    get_min_warranty_months_by_grade,
    resolve_effective_site_profile,
    summarize_site_management,
)
from core.workflow_state import is_node_confirmed
from exporters.site_docs_exporter import (
    export_acceptance_dossier_word_bytes,
    export_comparison_analytics_word_bytes,
    export_construction_contract_word_bytes,
    export_contract_payment_word_bytes,
    export_quotation_word_bytes,
    export_site_diary_word_bytes,
    export_site_management_excel_bytes,
    export_site_management_zip_bytes,
)
from models.project_model import ProjectInfo
from models.site_management_model import SiteManagementData
from ui.components.p7_acceptance_contract_tabs import render_acceptance_tab, render_addenda_payments_tab
from ui.components.p7_analytics_tab import render_analytics_comparison_tab
from ui.components.p7_diary_tab import render_site_diary_tab
from ui.components.p7_quote_contract_tab import render_quote_and_contract_tab
from ui.components.sidebar import STEPS, request_scroll_to_top
from ui.ui_helpers import render_input_auto_legend, render_zone_header
from ui.workflow_ui import inject_workflow_css


def _slugify(name: str) -> str:
    s = re.sub(r"[^0-9A-Za-zÀ-ỹ]+", "_", str(name or "CongTrinh")).strip("_")
    return s[:40] or "CongTrinh"


def _render_p7_tab_bar(tab_keys: List[str], state_key: str) -> str:
    """Thanh chuyển 4 tab lười của Quản Lý & Nghiệm Thu (độc lập, tránh mọi lỗi TypeError tham số)."""
    cur = st.session_state.get(state_key, tab_keys[0])
    if cur not in tab_keys:
        cur = tab_keys[0]
        st.session_state[state_key] = cur
    cols = st.columns(len(tab_keys), gap="small")
    for idx, lbl in enumerate(tab_keys):
        is_act = lbl == cur
        with cols[idx]:
            if st.button(
                lbl,
                key=f"{state_key}_btn_{idx}",
                type="primary" if is_act else "secondary",
                width="stretch",
                help=f"Mở mục {lbl}",
            ):
                if cur != lbl:
                    st.session_state[state_key] = lbl
                    st.rerun()
    return cur


def _ensure_linked_boq_report(info: ProjectInfo):
    """Tự động khôi phục đúng 1 nguồn boq_report đã chốt ở Bước 5–6 (theo đúng PA gom nhóm & BBS) khi mở chế độ linked."""
    boq_rep = st.session_state.get("boq_report")
    res = st.session_state.get("results")
    saved_mode = (
        st.session_state.get("boq_grouping_mode")
        or (getattr(getattr(res, "boq_summary", None), "grouping_mode", "original") if res is not None else "original")
        or "original"
    )
    if boq_rep is not None and boq_rep.kpi.get("grouping_mode", saved_mode) == saved_mode:
        return boq_rep
    if res is not None and (getattr(res, "beam_results", None) or getattr(res, "column_results", None)):
        try:
            from core.boq import BOQSettings
            from core.boq.grouping_and_sync import build_synchronized_boq_bundle

            boq_cfg = st.session_state.get("boq_settings") or BOQSettings()
            sync_on = bool(getattr(getattr(res, "boq_summary", None), "sync_bbs_rebar", True))
            bundle = build_synchronized_boq_bundle(
                info, res, boq_cfg, grouping_mode=saved_mode, sync_bbs_rebar=sync_on
            )
            boq_rep = bundle["boq_report"]
            st.session_state["boq_report"] = boq_rep
            st.session_state["boq_final_bundle"] = bundle
            st.session_state["boq_grouping_mode"] = saved_mode
            return boq_rep
        except Exception:
            return boq_rep
    return boq_rep


def _is_6_steps_completed() -> bool:
    """Kiểm tra công trình đã hoàn tất quy trình thiết kế 6 bước (đã xác nhận Bước 6 hoặc đủ kết quả Bước 4–5)."""
    if is_node_confirmed("step6"):
        return True
    res = st.session_state.get("results")
    return bool(
        res is not None
        and getattr(res, "beam_results", None)
        and getattr(res, "column_results", None)
    )


def _ensure_initial_templates(info: ProjectInfo, boq_report) -> None:
    """Tự khởi tạo sẵn Báo giá Thô/HT, Danh mục Vật tư/Nhân công, Nghiệm thu & Lịch thanh toán mẫu trong lần mở đầu."""
    sm: SiteManagementData = info.site_management
    pf = resolve_effective_site_profile(info, boq_report=boq_report)
    base_dt = sm.contract.start_date or sm.standalone_info.start_date
    if not sm.material_catalog:
        sm.material_catalog = generate_default_material_catalog(pf, base_date=base_dt)
    if not sm.worker_roster:
        sm.worker_roster = generate_default_worker_roster(base_date=base_dt)
    # Đợt 49B: Nhánh Quản lý Công trình Đơn lẻ (standalone) khởi đầu trống hoàn toàn để người dùng chọn đúng mẫu/công tác
    if not sm.quote_items and sm.mode == "linked":
        sm.quote_items = (
            generate_rough_quote_items(info, boq_report, pf, default_multiplier=sm.quote_rough_factor)
            + generate_default_finishing_quote_items(pf)
        )
    if not sm.acceptance_records:
        sm.acceptance_records = generate_default_acceptance_records(pf)
    if not sm.payment_milestones:
        ref_val = sm.contract.original_value_vnd or pf.get("boq_estimated_cost_vnd") or 1_200_000_000.0
        sm.contract.original_value_vnd = float(ref_val)
        sm.contract.warranty_months = max(int(sm.contract.warranty_months), int(pf["min_warranty_months"]))
        sm.payment_milestones = generate_default_payment_milestones(
            pf, sm.contract.original_value_vnd, sm.contract.advance_pct, sm.contract.retention_pct
        )


def _render_standalone_project_info_table(info: ProjectInfo, ver: int) -> None:
    """Bảng nhập thông tin công trình riêng khi người dùng chọn «Quản lý trực tiếp công trình mới»."""
    sm: SiteManagementData = info.site_management
    st_i = sm.standalone_info
    is_default = st_i.project_name == "Công trình nhà ở riêng lẻ mới"
    with st.expander(
        f"📋 Bảng Thông tin Công trình (Nhập riêng cho Quản Lý & Nghiệm Thu) — {st_i.project_name}",
        expanded=is_default,
    ):
        st.caption("✍️ Nhập thông tin công trình đang thi công thực tế để tự động điền vào Sổ Nhật ký, Bộ Biên bản Nghiệm thu, Hợp đồng và kiểm soát vật tư.")
        c1, c2, c3 = st.columns([1.4, 1.0, 1.0])
        with c1:
            st_i.project_name = st.text_input(
                "Tên công trình:",
                value=st_i.project_name,
                key=f"p7_st_name_{ver}",
                help="Tên chính thức của công trình ghi trên GPXD, Hợp đồng và Bộ biên bản nghiệm thu.",
            )
            st_i.address = st.text_input(
                "Địa chỉ xây dựng chi tiết:",
                value=st_i.address,
                key=f"p7_st_addr_{ver}",
                help="Số nhà, đường, phường/xã, quận/huyện nơi thi công công trình.",
            )
        with c2:
            st_i.location = st.text_input(
                "Tỉnh / Thành phố:",
                value=st_i.location,
                key=f"p7_st_loc_{ver}",
                help="Tỉnh/Thành phố ghi trên đầu mẫu biên bản và cuối hồ sơ thanh toán.",
            )
            st_i.permit_number = st.text_input(
                "Số Giấy phép xây dựng (GPXD):",
                value=st_i.permit_number,
                key=f"p7_st_gpxd_{ver}",
                help="Số Giấy phép xây dựng làm căn cứ định vị tim trục và nghiệm thu hoàn thành.",
            )
        with c3:
            st_i.client_name = st.text_input(
                "Chủ đầu tư (Ông/Bà):",
                value=st_i.client_name,
                key=f"p7_st_cli_{ver}",
                help="Họ tên Chủ đầu tư ký trên Sổ nhật ký, Biên bản nghiệm thu và Hợp đồng.",
            )
            st_i.supervisor_name = st.text_input(
                "Tư vấn giám sát (TVGS):",
                value=st_i.supervisor_name,
                key=f"p7_st_sup_{ver}",
                help="Tên đơn vị hoặc kỹ sư Tư vấn giám sát (để trống nếu Chủ đầu tư tự giám sát).",
            )

        c4, c5, c6, c7 = st.columns(4)
        with c4:
            st_i.contractor_name = st.text_input(
                "Nhà thầu thi công:",
                value=st_i.contractor_name,
                key=f"p7_st_ctr_{ver}",
                help="Tên doanh nghiệp / đội thi công chịu trách nhiệm chất lượng công trình.",
            )
        with c5:
            st_i.site_manager_name = st.text_input(
                "Chỉ huy trưởng công trường:",
                value=st_i.site_manager_name,
                key=f"p7_st_mgr_{ver}",
                help="Kỹ sư trực tiếp ghi nhật ký thi công và ký biên bản nghiệm thu.",
            )
        with c6:
            st_i.num_stories = int(
                st.number_input(
                    "Số tầng công trình:",
                    min_value=1,
                    max_value=7,
                    value=int(st_i.num_stories),
                    step=1,
                    key=f"p7_st_nst_{ver}",
                    help="Số tầng cao để phần mềm tự sinh đầy đủ biên bản nghiệm thu cột/dầm/sàn từng tầng.",
                )
            )
        with c7:
            st_i.total_floor_area_m2 = float(
                st.number_input(
                    "Tổng diện tích sàn (m²):",
                    min_value=20.0,
                    max_value=5000.0,
                    value=float(st_i.total_floor_area_m2),
                    step=10.0,
                    key=f"p7_st_area_{ver}",
                    help="Tổng diện tích sàn xây dựng theo GPXD / Hợp đồng.",
                )
            )

        g1, g2, g3, g4 = st.columns(4)
        grade_opts = ["Cấp IV", "Cấp III", "Cấp II", "Cấp I"]
        fnd_opts = ["Móng đơn", "Móng băng", "Móng cọc ép"]
        conc_opts = ["B20", "B22.5", "B25", "B30", "B35"]
        reb_opts = ["CB300-V", "CB400-V", "CB500-V"]
        with g1:
            st_i.building_grade = st.selectbox(
                "Cấp công trình (TT 34/2026):",
                grade_opts,
                index=grade_opts.index(st_i.building_grade) if st_i.building_grade in grade_opts else 1,
                key=f"p7_st_grd_{ver}",
                help="Cấp công trình theo TT 34/2026/TT-BXD (quyết định thời hạn bảo hành tối thiểu 12 hoặc 24 tháng theo NĐ 06/2021).",
            )
        with g2:
            st_i.foundation_type = st.selectbox(
                "Loại móng thi công:",
                fnd_opts,
                index=fnd_opts.index(st_i.foundation_type) if st_i.foundation_type in fnd_opts else 2,
                key=f"p7_st_fnd_{ver}",
                help="Tự động đưa biên bản ép cọc TCVN 9394:2012 nếu chọn Móng cọc ép.",
            )
        with g3:
            st_i.concrete_grade = st.selectbox(
                "Cấp bê tông thiết kế:",
                conc_opts,
                index=conc_opts.index(st_i.concrete_grade) if st_i.concrete_grade in conc_opts else 2,
                key=f"p7_st_conc_{ver}",
                help="Dùng để đối chiếu cường độ nén mẫu R7/R28 theo TCVN 3118:2022.",
            )
        with g4:
            st_i.rebar_grade = st.selectbox(
                "Mác thép chủ:",
                reb_opts,
                index=reb_opts.index(st_i.rebar_grade) if st_i.rebar_grade in reb_opts else 1,
                key=f"p7_st_reb_{ver}",
                help="Mác cốt thép chính ghi trên biên bản nghiệm thu vật liệu đầu vào.",
            )

        b1, b2, b3, b4, b5 = st.columns([0.9, 0.9, 1.0, 1.1, 1.1])
        with b1:
            st_i.has_basement = st.checkbox(
                "Có Tầng hầm / Bán hầm",
                value=bool(st_i.has_basement),
                key=f"p7_st_bm_{ver}",
                help="Bật để tự động bổ sung biên bản nghiệm thu vách/đáy tầng hầm & PVC Waterstop.",
            )
        with b2:
            st_i.has_elevator = st.checkbox(
                "Có Thang máy",
                value=bool(st_i.has_elevator),
                key=f"p7_st_ev_{ver}",
                help="Bật để tự động bổ sung biên bản nghiệm thu hố pit & giếng thang máy.",
            )
        with b3:
            st_i.has_transfer_beam = st.checkbox(
                "Có Dầm chuyển / Cột cấy",
                value=bool(st_i.has_transfer_beam),
                key=f"p7_st_tb_{ver}",
                help="Bật để gắn lưu ý kiểm tra cốt treo & dầm chuyển trên biên bản nghiệm thu tầng 1.",
            )
        with b4:
            st_i.est_concrete_m3 = float(
                st.number_input(
                    "Dự toán Bê tông (m³ — tùy chọn):",
                    min_value=0.0,
                    max_value=5000.0,
                    value=float(st_i.est_concrete_m3),
                    step=5.0,
                    key=f"p7_st_ec_{ver}",
                    help="Nhập khối lượng bê tông dự toán (nếu có) để hệ thống cảnh báo khi nhập vượt BOQ > 5%.",
                )
            )
        with b5:
            st_i.est_rebar_kg = float(
                st.number_input(
                    "Dự toán Cốt thép (kg — tùy chọn):",
                    min_value=0.0,
                    max_value=500_000.0,
                    value=float(st_i.est_rebar_kg),
                    step=500.0,
                    key=f"p7_st_er_{ver}",
                    help="Nhập tổng khối lượng cốt thép dự toán (nếu có) để đối chiếu với lượng thép nhập hàng ngày.",
                )
            )

        sm.contract.warranty_months = max(int(sm.contract.warranty_months), get_min_warranty_months_by_grade(st_i.building_grade))


def _render_entry_mode_gate(info: ProjectInfo, ver: int) -> bool:
    """Hiển thị bảng 2 nút lựa chọn khi người dùng mở Quản Lý & Nghiệm Thu lúc chưa hoàn tất 6 bước thiết kế."""
    sm: SiteManagementData = info.site_management
    steps_ready = _is_6_steps_completed()

    if steps_ready:
        if sm.mode == "":
            sm.mode = "linked"
        return True

    if sm.mode == "standalone":
        return True

    _has_saved_site_data = bool(
        sm.diary_entries or sm.acceptance_records or sm.concrete_samples or sm.addenda
    )
    if sm.mode == "linked" and _has_saved_site_data:
        st.info(
            "📂 **Đã mở lại dữ liệu Quản Lý & Nghiệm Thu đã lưu từ file dự án (chế độ đồng bộ 6 bước).** "
            "Nếu muốn cập nhật lại bảng đối chiếu BOQ mới nhất, hãy chạy lại Bước 3–5 rồi quay lại đây."
        )
        return True

    render_zone_header(
        "🧭 Chọn phương thức khởi tạo Quản Lý & Nghiệm Thu Công trình",
        "input",
        "Bạn đang mở phân hệ Quản Lý & Nghiệm Thu khi quy trình thiết kế 6 bước chưa hoàn tất. Hãy chọn 1 trong 2 phương thức bên dưới:",
    )

    col1, col2 = st.columns(2, gap="large")
    with col1:
        with st.container(border=True):
            st.subheader("1️⃣ Quản lý trực tiếp công trình mới")
            st.markdown(
                "- **Vào ngay không gian Quản Lý & Nghiệm Thu** mà không cần chạy lại thiết kế Bước 1–6.\n"
                "- Hiển thị **Bảng Thông tin công trình nhập riêng** (tên, địa chỉ, CĐT, TVGS, GPXD, quy mô tầng, loại móng, hầm/thang máy).\n"
                "- Dùng trọn bộ: **Nhật ký thi công (Chấm nhân công + Vật tư nhập ngày)**, **Hồ sơ Nghiệm thu chuẩn NĐ 06/2021** và **Quản lý Hợp đồng TT 02/2023**."
            )
            if st.button(
                "🏗️ Quản lý trực tiếp công trình mới",
                type="primary",
                width="stretch",
                key=f"p7_gate_btn_standalone_{ver}",
                help="Vào ngay phân hệ Quản Lý & Nghiệm Thu với bảng thông tin công trình nhập riêng.",
            ):
                sm.mode = "standalone"
                st.session_state.pop(f"_p7_require_step1_msg_{ver}", None)
                _ensure_initial_templates(info, boq_report=None)
                st.rerun()

    with col2:
        with st.container(border=True):
            st.subheader("2️⃣ Quản lý công trình sau 6 bước")
            st.markdown(
                "- **Tự động đồng bộ 100%** tên công trình, lưới trục, số tầng, loại móng/hầm/thang máy/dầm chuyển từ Bước 1–4.\n"
                "- **Tự động đối chiếu khối lượng vật tư nhập hàng ngày (Bê tông, Cọc BTCT & Thép Ø6–Ø25) với BOQ/BBS Bước 5** để cảnh báo vượt dự toán.\n"
                "- Yêu cầu hoàn tất tuần tự quy trình thiết kế từ **Bước 1 → Bước 6** trước khi đồng bộ."
            )
            if st.button(
                "🔗 Quản lý công trình sau 6 bước",
                type="secondary",
                width="stretch",
                key=f"p7_gate_btn_linked_{ver}",
                help="Đồng bộ công trình từ quy trình thiết kế 6 bước (yêu cầu hoàn tất từ Bước 1 → Bước 6).",
            ):
                st.session_state[f"_p7_require_step1_msg_{ver}"] = True

    if st.session_state.get(f"_p7_require_step1_msg_{ver}"):
        st.warning(
            "⚠️ **Chưa hoàn tất quy trình thiết kế 6 bước!** "
            "Để sử dụng chế độ **«Quản lý công trình sau 6 bước»** (đồng bộ tự động cấu kiện, BOQ/BBS và dự toán), "
            "vui lòng quay lại xử lý tuần tự từ **Bước 1 — Thông Số** đến **Bước 6 — Xuất Hồ sơ Kỹ thuật**."
        )
        if st.button(
            "◀ Quay lại xử lý từ Bước 1 (1. Thông Số)",
            type="primary",
            key=f"p7_gate_btn_back_step1_{ver}",
            help="Chuyển ngay về Bước 1 (1. Thông Số) để thiết lập công trình theo quy trình 6 bước.",
        ):
            st.session_state.pop(f"_p7_require_step1_msg_{ver}", None)
            st.session_state["nav_step"] = STEPS[0]
            request_scroll_to_top()
            st.rerun()

    with st.expander("📚 Xem cơ sở Pháp lý & Tiêu chuẩn hiện hành áp dụng", expanded=False):
        st.markdown(SITE_STANDARDS_OVERVIEW_MD)
    return False


def render() -> None:
    from core.project_profile import (
        WORKSPACE_BRANCH_DESIGN,
        WORKSPACE_BRANCH_SITE,
        sync_shared_profile_to_site_management,
    )

    info: ProjectInfo = st.session_state.project_info
    ver: int = int(st.session_state.get("project_version", 0))
    boq_report = st.session_state.get("boq_report")
    branch = str(st.session_state.get("workspace_branch", WORKSPACE_BRANCH_DESIGN))

    inject_workflow_css()
    sm: SiteManagementData = info.site_management

    # Khóa đúng chế độ theo nhánh làm việc trên nền 1 Hồ sơ Dự án Chung (không lặp lại form nhập dự án)
    if branch == WORKSPACE_BRANCH_SITE:
        sm.mode = "standalone"
        sync_shared_profile_to_site_management(info, sync_scale=True)
        st.header("🏗️ Quản Lý Công Trình Đơn Lẻ")
    else:
        sm.mode = "linked"
        sync_shared_profile_to_site_management(info, sync_scale=False)
        st.header("7. Quản Lý & Nghiệm Thu Công Trình (Khép kín — Đồng bộ BOQ Bước 5)")

    render_input_auto_legend()

    if sm.mode == "linked":
        boq_report = _ensure_linked_boq_report(info)

    eff_boq = boq_report if sm.mode == "linked" else None
    _ensure_initial_templates(info, boq_report=eff_boq)
    summ = summarize_site_management(info, boq_report=eff_boq)
    pf = summ["profile"]

    if sm.mode == "linked" and eff_boq is None and not _is_6_steps_completed():
        w_c1, w_c2 = st.columns([3.3, 1.2], gap="small")
        with w_c1:
            st.warning(
                "⚠️ **Chưa có dữ liệu BOQ từ Bước 5 để khóa đồng bộ tự động.** "
                "Bạn vẫn có thể xem trước cấu trúc Bước 7, hoặc quay lại hoàn tất Bước 1 → Bước 5 để tự động đổ khối lượng BT/Thép/Cọc vào Báo giá & Kiểm soát vật tư."
            )
        with w_c2:
            if st.button(
                "◀ Về Bước 1–5 hoàn tất BOQ",
                type="primary",
                width="stretch",
                key=f"p7_linked_back_step1_{ver}",
            ):
                st.session_state["nav_step"] = STEPS[0]
                request_scroll_to_top()
                st.rerun()
    elif sm.mode == "linked":
        _sync_tag = ""
        if eff_boq is not None and getattr(eff_boq, "kpi", None):
            _gl = eff_boq.kpi.get("grouping_label", "")
            _fs = eff_boq.kpi.get("final_sync_signature", "")
            if _gl or _fs:
                _sync_tag = f"  •  🔗 **Khóa đồng bộ BOQ Bước 5–6:** {_gl} (`{_fs}`)"
        st.info(
            f"🔗 **Bước 7 Khép kín:** Dùng chung Hồ sơ Dự án **{pf['project_name']}** "
            f"({pf['num_stories']} tầng, {pf['building_grade']}, {pf['foundation_type']}){_sync_tag}"
        )
    else:
        with st.expander("⚙️ Mục tiêu khối lượng đối chiếu tùy chọn (Dự toán Bê tông / Thép — không bắt buộc)", expanded=False):
            st_i = sm.standalone_info
            ec1, ec2, ec3 = st.columns([1.1, 1.1, 1.2])
            with ec1:
                st_i.est_concrete_m3 = float(
                    st.number_input(
                        "Mốc Bê tông dự toán (m³):",
                        min_value=0.0,
                        max_value=5000.0,
                        value=float(st_i.est_concrete_m3),
                        step=5.0,
                        key=f"p7_st_ec_{ver}",
                        help="Nhập khối lượng bê tông dự toán (nếu có) để cảnh báo khi nhập vượt > 5%.",
                    )
                )
            with ec2:
                st_i.est_rebar_kg = float(
                    st.number_input(
                        "Mốc Cốt thép dự toán (kg):",
                        min_value=0.0,
                        max_value=500_000.0,
                        value=float(st_i.est_rebar_kg),
                        step=500.0,
                        key=f"p7_st_er_{ver}",
                        help="Nhập tổng khối lượng cốt thép dự toán (nếu có) để đối chiếu với lượng thép nhập hàng ngày.",
                    )
                )
            with ec3:
                st.markdown("<div style='height: 28px;'></div>", unsafe_allow_html=True)
                st_i.has_transfer_beam = st.checkbox(
                    "Có Dầm chuyển / Cột cấy",
                    value=bool(st_i.has_transfer_beam),
                    key=f"p7_st_tb_{ver}",
                    help="Bật để gắn lưu ý kiểm tra cốt treo & dầm chuyển trên biên bản nghiệm thu tầng 1.",
                )

    m1, m2, m3, m4 = st.columns(4)
    m1.metric("📓 Nhật ký & Tiến độ", f"{summ['total_diary_days']} ngày", f"Tiến độ: {summ['latest_progress_pct']:.0f}%")
    m2.metric("👷 Nhân công lũy kế", f"{summ['total_man_days']:.1f} công", f"{summ['total_labor_cost_vnd']:,.0f} đ")
    m3.metric("✅ Hồ sơ Nghiệm thu", f"{summ['acceptance_passed']}/{summ['acceptance_total']} ĐẠT", f"{summ['acceptance_pct']:.1f}% hoàn tất")
    m4.metric("📜 Giá trị HĐ / Đã thu", f"{summ['revised_contract_vnd'] / 1e6:,.1f} tr", f"Đã thu {summ['total_paid_in_vnd'] / 1e6:,.1f} tr")

    tab_keys = [
        "📋 1. Báo giá & Hợp đồng",
        "📓 2. Vật tư – NC & Nhật ký",
        "✅ 3. Hồ sơ Nghiệm thu",
        "💰 4. Phát sinh & Thanh toán",
        "📊 5. Phân tích & So sánh",
        "📦 6. Xuất Hồ sơ",
    ]
    active_tab = _render_p7_tab_bar(tab_keys, state_key=f"p7_active_tab_{ver}")

    if active_tab == tab_keys[0]:
        render_quote_and_contract_tab(info, eff_boq, ver)
    elif active_tab == tab_keys[1]:
        render_site_diary_tab(info, eff_boq, ver)
    elif active_tab == tab_keys[2]:
        st.session_state.pop("_p7_export_cache_bundle", None)
        st.session_state.pop("_p7_export_cache_sig", None)
        render_acceptance_tab(info, eff_boq, ver)
    elif active_tab == tab_keys[3]:
        render_addenda_payments_tab(info, eff_boq, ver)
    elif active_tab == tab_keys[4]:
        render_analytics_comparison_tab(info, eff_boq, ver)
    else:
        render_zone_header(
            "📦 Xuất Trọn Bộ Hồ sơ Báo giá, Nhật ký, Nghiệm thu, Hợp đồng & Báo cáo Phân tích So sánh",
            "auto",
            "Đầy đủ 6 định dạng Word (.docx — gồm Hợp đồng Thi công chuẩn TCVN) và Excel (.xlsx) 10 sheet đối soát kế toán công trường — kèm gói tải ZIP 7 hồ sơ.",
        )
        slug = _slugify(pf["project_name"])
        stamp = datetime.now().strftime("%Y%m%d")

        _exp_sig = hashlib.md5(
            json.dumps({"sm": sm.to_dict(), "pf": pf}, sort_keys=True, ensure_ascii=False, default=str).encode("utf-8")
        ).hexdigest()
        _cached_exp = st.session_state.get("_p7_export_cache_bundle")
        if st.session_state.get("_p7_export_cache_sig") != _exp_sig or not isinstance(_cached_exp, dict):
            _b_contract = export_construction_contract_word_bytes(info, boq_report=eff_boq)
            _b_quote = export_quotation_word_bytes(info, boq_report=eff_boq)
            _b_diary = export_site_diary_word_bytes(info, boq_report=eff_boq)
            _b_acc = export_acceptance_dossier_word_bytes(info, boq_report=eff_boq)
            _b_ct = export_contract_payment_word_bytes(info, boq_report=eff_boq)
            _b_ana = export_comparison_analytics_word_bytes(info, boq_report=eff_boq)
            _b_xlsx = export_site_management_excel_bytes(info, boq_report=eff_boq)
            _b_zip = export_site_management_zip_bytes(
                info,
                boq_report=eff_boq,
                slug=slug,
                prebuilt={"contract_doc": _b_contract, "quote": _b_quote, "diary": _b_diary, "acc": _b_acc, "ct": _b_ct, "ana": _b_ana, "xlsx": _b_xlsx},
            )
            _cached_exp = {
                "contract_doc": _b_contract,
                "quote": _b_quote,
                "diary": _b_diary,
                "acc": _b_acc,
                "ct": _b_ct,
                "ana": _b_ana,
                "xlsx": _b_xlsx,
                "zip": _b_zip,
            }
            st.session_state["_p7_export_cache_sig"] = _exp_sig
            st.session_state["_p7_export_cache_bundle"] = _cached_exp

        st.download_button(
            "📄 Tải Hợp đồng Thi công Xây dựng Nhà phố chuẩn TCVN (.docx — 14 Điều khoản + Phụ lục 01)",
            data=_cached_exp["contract_doc"],
            file_name=f"HopDongThiCong_NhaPho_ChuanTCVN_{slug}_{stamp}.docx",
            mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            width="stretch",
            type="primary",
            key=f"p7_dl_contract_doc_{ver}",
            help="Tải Hợp đồng Thi công Xây dựng Nhà phố chuẩn NĐ 37/2015, NĐ 50/2021, TT 02/2023 & hệ thống TCVN (5574, 4453, 9361, 9394, 4085, 9377, QCVN 18) sẵn sàng in ký đóng dấu.",
        )
        d1, d2 = st.columns(2, gap="medium")
        with d1:
            st.download_button(
                "📋 Tải Bảng Báo giá Thi công (Phần Thô & Hoàn Thiện .docx)",
                data=_cached_exp["quote"],
                file_name=f"BangBaoGia_Tho_HoanThien_{slug}_{stamp}.docx",
                mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                width="stretch",
                type="primary",
                key=f"p7_dl_quote_{ver}",
                help="Tải file Word Bảng Báo giá chuẩn tách riêng Phần Thô (có hệ số nhân) & Phần Hoàn Thiện gửi Chủ đầu tư.",
            )
            st.download_button(
                "📓 Tải Sổ Nhật ký Thi công + Chấm công, Vật tư & Thầu phụ (.docx)",
                data=_cached_exp["diary"],
                file_name=f"SoNhatKyThiCong_{slug}_{stamp}.docx",
                mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                width="stretch",
                key=f"p7_dl_diary_{ver}",
                help="Tải file Word Sổ Nhật ký Thi công chuẩn Phụ lục IIa NĐ 06/2021 kèm đơn giá theo từng mốc ngày.",
            )
            st.download_button(
                "📜 Tải Hồ sơ Hợp đồng, Phát sinh & Thanh toán (.docx)",
                data=_cached_exp["ct"],
                file_name=f"QuanLyHopDong_ThanhToan_{slug}_{stamp}.docx",
                mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                width="stretch",
                key=f"p7_dl_ct_{ver}",
                help="Tải file Word tổng hợp Hợp đồng, Phụ lục phát sinh tăng/giảm & Tiến độ thanh toán chuẩn TT 02/2023/TT-BXD.",
            )
        with d2:
            st.download_button(
                "✅ Tải Bộ Hồ sơ Biên bản Nghiệm thu Công trình (.docx)",
                data=_cached_exp["acc"],
                file_name=f"HoSoNghiemThu_{slug}_{stamp}.docx",
                mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                width="stretch",
                type="primary",
                key=f"p7_dl_acc_{ver}",
                help="Tải trọn bộ Biên bản Nghiệm thu công trình (đúng 100% nội dung đã bấm Lưu) + Sổ mẫu nén R7/R28 + Phụ lục VIb.",
            )
            st.download_button(
                "📊 Tải Báo cáo Phân tích & So sánh Báo giá vs Thực tế (.docx)",
                data=_cached_exp["ana"],
                file_name=f"BaoCaoPhanTich_SoSanh_{slug}_{stamp}.docx",
                mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                width="stretch",
                key=f"p7_dl_ana_{ver}",
                help="Tải báo cáo Word phân tích Lãi/Lỗ Phần Thô – Hoàn thiện, tách chênh lệch Trượt giá vs Khối lượng & Tiến độ.",
            )
            st.download_button(
                "📗 Tải Sổ Tổng hợp Quản lý Công trình 10 Sheet (.xlsx)",
                data=_cached_exp["xlsx"],
                file_name=f"TongHopQuanLyCongTrinh_{slug}_{stamp}.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                width="stretch",
                key=f"p7_dl_xlsx_{ver}",
                help="Tải file Excel 10 sheet gồm Báo giá, Lịch sử giá theo ngày, Nhật ký, Chấm công, Vật tư vs BOQ, Thầu phụ, Nghiệm thu, Hợp đồng & Phân tích.",
            )

        st.divider()
        st.download_button(
            "📦 TẢI TRỌN BỘ 7 HỒ SƠ QUẢN LÝ & NGHIỆM THU (Hợp đồng TCVN + Báo giá + Nhật ký + Nghiệm thu + QLHĐ + Phân tích + Excel .zip)",
            data=_cached_exp["zip"],
            file_name=f"BoHoSoQuanLyNghiemThu_{slug}_{stamp}.zip",
            mime="application/zip",
            width="stretch",
            type="primary",
            key=f"p7_dl_zip_{ver}",
            help="Tải gọn cả 6 file hồ sơ Quản Lý & Nghiệm Thu trong 1 tệp nén ZIP.",
        )
        with st.expander("📚 Cơ sở Pháp lý & Tiêu chuẩn hiện hành áp dụng", expanded=False):
            st.markdown(SITE_STANDARDS_OVERVIEW_MD)
