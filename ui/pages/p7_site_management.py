"""Trang Quản Lý & Nghiệm Thu Công trình (Nhật ký, Chấm công, Vật tư, Nghiệm thu & Hợp đồng chuẩn hiện hành)."""

from __future__ import annotations

import re
from datetime import datetime

import streamlit as st

from core.site_management import (
    SITE_STANDARDS_OVERVIEW_MD,
    generate_default_acceptance_records,
    generate_default_payment_milestones,
    get_min_warranty_months_by_grade,
    resolve_effective_site_profile,
    summarize_site_management,
)
from core.workflow_state import is_node_confirmed
from exporters.site_docs_exporter import (
    export_acceptance_dossier_word_bytes,
    export_contract_payment_word_bytes,
    export_site_diary_word_bytes,
    export_site_management_excel_bytes,
    export_site_management_zip_bytes,
)
from models.project_model import ProjectInfo
from models.site_management_model import SiteManagementData
from ui.components.p7_acceptance_contract_tabs import render_acceptance_tab, render_contract_tab
from ui.components.p7_diary_tab import render_site_diary_tab
from ui.components.sidebar import STEPS, request_scroll_to_top
from ui.ui_helpers import render_input_auto_legend, render_lazy_tab_bar, render_zone_header
from ui.workflow_ui import inject_workflow_css


def _slugify(name: str) -> str:
    s = re.sub(r"[^0-9A-Za-zÀ-ỹ]+", "_", str(name or "CongTrinh")).strip("_")
    return s[:40] or "CongTrinh"


def _is_6_steps_completed() -> bool:
    """Kiểm tra công trình đã hoàn tất quy trình thiết kế 6 bước (đã xác nhận Bước 6 hoặc đủ kết quả Bước 4–5)."""
    if is_node_confirmed("step6"):
        return True
    res = st.session_state.get("results")
    boq = st.session_state.get("boq_report")
    return bool(
        res is not None
        and getattr(res, "beam_results", None)
        and getattr(res, "column_results", None)
        and boq is not None
    )


def _ensure_initial_templates(info: ProjectInfo, boq_report) -> None:
    """Tự khởi tạo sẵn danh mục nghiệm thu & lịch thanh toán mẫu trong lần mở đầu tiên."""
    sm: SiteManagementData = info.site_management
    pf = resolve_effective_site_profile(info, boq_report=boq_report)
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
    """
    Hiển thị bảng 2 nút lựa chọn khi người dùng mở Quản Lý & Nghiệm Thu lúc chưa hoàn tất 6 bước thiết kế.
    Trả về True nếu đã được phép vào giao diện làm việc, False nếu đang dừng ở màn hình chọn chế độ.
    """
    sm: SiteManagementData = info.site_management
    steps_ready = _is_6_steps_completed()

    if steps_ready:
        if sm.mode == "":
            sm.mode = "linked"
        return True

    if sm.mode == "standalone":
        return True

    # Chưa hoàn tất 6 bước và chưa chọn chế độ quản lý trực tiếp -> hiện bảng 2 lựa chọn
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
                "- **Tự động đối chiếu khối lượng vật tư nhập hàng ngày (Bê tông & Thép từng Ø6–Ø25) với BOQ/BBS Bước 5** để cảnh báo vượt dự toán.\n"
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
    info: ProjectInfo = st.session_state.project_info
    ver: int = int(st.session_state.get("project_version", 0))
    boq_report = st.session_state.get("boq_report")

    inject_workflow_css()
    st.header("📋 Quản Lý & Nghiệm Thu Công trình (Nhật ký • Chấm công • Vật tư • Nghiệm thu • Hợp đồng)")
    render_input_auto_legend()

    if not _render_entry_mode_gate(info, ver):
        return

    sm: SiteManagementData = info.site_management
    _ensure_initial_templates(info, boq_report=boq_report if sm.mode == "linked" else None)
    summ = summarize_site_management(info, boq_report=boq_report if sm.mode == "linked" else None)
    pf = summ["profile"]

    # Thanh trạng thái chế độ + Nút chuyển chế độ nhanh
    b_info, b_sw = st.columns([3.0, 1.2], gap="small")
    with b_info:
        st.info(
            f"📌 **Chế độ đang hoạt động:** {pf['mode_label']}  •  **Công trình:** {pf['project_name']} "
            f"({pf['num_stories']} tầng, {pf['building_grade']}, {pf['foundation_type']})"
        )
    with b_sw:
        if sm.mode == "standalone":
            if st.button(
                "🔄 Đổi chế độ (2 lựa chọn)",
                width="stretch",
                key=f"p7_switch_to_gate_{ver}",
                help="Quay lại bảng chọn 2 phương thức (Quản lý trực tiếp công trình mới / Quản lý công trình sau 6 bước).",
            ):
                sm.mode = ""
                st.rerun()
        else:
            if st.button(
                "🏗️ Chuyển sang Công trình mới độc lập",
                width="stretch",
                key=f"p7_switch_to_standalone_{ver}",
                help="Tách sang chế độ nhập thông tin công trình riêng độc lập với Bước 1–6.",
            ):
                sm.mode = "standalone"
                st.rerun()

    # Nếu đang ở chế độ Quản lý trực tiếp công trình mới -> hiện bảng thông tin công trình nhập riêng
    if sm.mode == "standalone":
        _render_standalone_project_info_table(info, ver)

    # 4 thẻ KPI tổng quan hiện trường
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("📓 Nhật ký & Tiến độ", f"{summ['total_diary_days']} ngày", f"Tiến độ: {summ['latest_progress_pct']:.0f}%")
    m2.metric("👷 Nhân công lũy kế", f"{summ['total_man_days']:.1f} công", f"{summ['total_labor_cost_vnd']:,.0f} đ")
    m3.metric("✅ Hồ sơ Nghiệm thu", f"{summ['acceptance_passed']}/{summ['acceptance_total']} ĐẠT", f"{summ['acceptance_pct']:.1f}% hoàn tất")
    m4.metric("📜 Giá trị HĐ / Đã thu", f"{summ['revised_contract_vnd'] / 1e6:,.1f} tr", f"Đã thu {summ['total_paid_in_vnd'] / 1e6:,.1f} tr")

    tab_keys = [
        "📓 1. Nhật ký, Chấm công & Vật tư",
        "✅ 2. Hồ sơ Nghiệm thu & Mẫu TN",
        "📜 3. Hợp đồng, Phát sinh & Thanh toán",
        "📦 4. Xuất Hồ sơ (Word / Excel / ZIP)",
    ]
    active_tab = render_lazy_tab_bar(tab_keys, state_key=f"p7_active_tab_{ver}")

    eff_boq = boq_report if sm.mode == "linked" else None
    if active_tab == tab_keys[0]:
        render_site_diary_tab(info, eff_boq, ver)
    elif active_tab == tab_keys[1]:
        render_acceptance_tab(info, eff_boq, ver)
    elif active_tab == tab_keys[2]:
        render_contract_tab(info, eff_boq, ver)
    else:
        render_zone_header(
            "📦 Xuất Bộ Hồ sơ Quản Lý Công trình, Nhật ký, Nghiệm thu & Hợp đồng chuẩn hiện hành",
            "auto",
            "Đầy đủ định dạng Word (.docx) in ký đóng dấu và Excel (.xlsx) 6 sheet đối soát kế toán công trường — kèm gói tải ZIP 1 chạm.",
        )
        slug = _slugify(pf["project_name"])
        stamp = datetime.now().strftime("%Y%m%d")

        diary_bytes = export_site_diary_word_bytes(info, boq_report=eff_boq)
        acc_bytes = export_acceptance_dossier_word_bytes(info, boq_report=eff_boq)
        ct_bytes = export_contract_payment_word_bytes(info, boq_report=eff_boq)
        xlsx_bytes = export_site_management_excel_bytes(info, boq_report=eff_boq)
        zip_bytes = export_site_management_zip_bytes(info, boq_report=eff_boq, slug=slug)

        d1, d2 = st.columns(2, gap="medium")
        with d1:
            st.download_button(
                "📓 Tải Sổ Nhật ký Thi công + Chấm công & Vật tư (.docx)",
                data=diary_bytes,
                file_name=f"SoNhatKyThiCong_{slug}_{stamp}.docx",
                mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                width="stretch",
                type="primary",
                key=f"p7_dl_diary_{ver}",
            )
            st.download_button(
                "📜 Tải Hồ sơ Hợp đồng, Phát sinh & Thanh toán (.docx)",
                data=ct_bytes,
                file_name=f"QuanLyHopDong_ThanhToan_{slug}_{stamp}.docx",
                mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                width="stretch",
                key=f"p7_dl_ct_{ver}",
            )
        with d2:
            st.download_button(
                "✅ Tải Bộ Hồ sơ Biên bản Nghiệm thu Công trình (.docx)",
                data=acc_bytes,
                file_name=f"HoSoNghiemThu_{slug}_{stamp}.docx",
                mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                width="stretch",
                type="primary",
                key=f"p7_dl_acc_{ver}",
            )
            st.download_button(
                "📊 Tải Bảng Tổng hợp Chấm công, Vật tư vs BOQ & Dòng tiền (.xlsx)",
                data=xlsx_bytes,
                file_name=f"TongHopQuanLyCongTrinh_{slug}_{stamp}.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                width="stretch",
                key=f"p7_dl_xlsx_{ver}",
            )

        st.divider()
        st.download_button(
            "📦 TẢI TRỌN BỘ HỒ SƠ QUẢN LÝ & NGHIỆM THU (Nhật ký + Nghiệm thu + Hợp đồng + Excel .zip)",
            data=zip_bytes,
            file_name=f"BoHoSoQuanLyNghiemThu_{slug}_{stamp}.zip",
            mime="application/zip",
            width="stretch",
            type="primary",
            key=f"p7_dl_zip_{ver}",
        )
        with st.expander("📚 Cơ sở Pháp lý & Tiêu chuẩn hiện hành áp dụng", expanded=False):
            st.markdown(SITE_STANDARDS_OVERVIEW_MD)
