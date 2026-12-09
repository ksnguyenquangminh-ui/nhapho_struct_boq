"""Trang Hồ sơ Dự án Chung (nguồn dữ liệu gốc duy nhất) & Chọn 1 trong 2 nhánh làm việc."""

from __future__ import annotations

import streamlit as st

from core.project_profile import (
    PROJECT_TYPE_OPTIONS,
    MEP_DOMAIN_INDUSTRIAL,
    MEP_DOMAIN_TOWNHOUSE,
    PROJECT_DOMAIN_INDUSTRIAL,
    PROJECT_DOMAIN_TOWNHOUSE,
    WORKSPACE_BRANCH_MEP,
    WORKSPACE_BRANCH_STEEL,
    WORKSPACE_BRANCH_TOWNHOUSE,
    hydrate_shared_profile_from_legacy,
)
from models.project_model import (
    BUILDING_GRADE_OPTIONS,
    ProjectInfo,
    classify_building_grade_tt34,
    resolve_effective_building_grade,
)
from ui.components.sidebar import STEPS, request_scroll_to_top
from ui.ui_helpers import render_zone_header
from ui.components.p0_quick_compare_panel import render_quick_btct_vs_steel_expander


def _resize_stories_quick(info: ProjectInfo, target_n: int) -> None:
    """Đồng bộ số tầng sơ bộ vào info.stories mà không mất cấu hình các tầng hiện có."""
    from ui.pages.p1_project_setup import _resize_stories_count

    target_n = max(1, min(7, int(target_n)))
    if len(info.stories) != target_n:
        _resize_stories_count(info, target_n)
        info.ensure_story_layouts(force_reset=False)


def render() -> None:
    info: ProjectInfo = st.session_state.project_info
    ver: int = int(st.session_state.get("project_version", 0))
    hydrate_shared_profile_from_legacy(info)

    st.title("🏠 Hồ sơ Dự án Chung")
    st.caption(
        "Nhập thông tin hành chính, các bên tham gia và quy mô sơ bộ **1 lần duy nhất** tại đây. "
        "Cả hai nhánh **Thiết kế Nhà Phố** và **Thiết kế Nhà Thép** phía sau đều tự động dùng chung nguồn dữ liệu này."
    )

    # ==========================================================================
    # KHU VỰC 1: THÔNG TIN HÀNH CHÍNH & CÁC BÊN THAM GIA
    # ==========================================================================
    render_zone_header(
        "1. Thông tin Hành chính & Các bên tham gia (Nguồn dữ liệu gốc duy nhất)",
        "input",
        "Tự động điền đồng bộ vào khung tên bản vẽ AutoCAD (.dxf), thuyết minh tính toán Word (.docx), báo cáo PDF và bảng khối lượng BOQ/BBS Excel.",
    )

    with st.container(border=True):
        r1c1, r1c2, r1c3 = st.columns([1.5, 1.0, 1.0], gap="medium")
        with r1c1:
            info.project_name = st.text_input(
                "Tên công trình *",
                value=str(info.project_name or ""),
                key=f"home_proj_name_{ver}",
                help="Tên chính thức của công trình ghi trên toàn bộ hồ sơ thiết kế, báo giá và nghiệm thu.",
            )
        with r1c2:
            cur_ptype = str(getattr(info, "project_type", "Xây mới nhà phố") or "Xây mới nhà phố")
            if cur_ptype not in PROJECT_TYPE_OPTIONS:
                cur_ptype = PROJECT_TYPE_OPTIONS[0]
            info.project_type = st.selectbox(
                "Loại hình công trình *",
                PROJECT_TYPE_OPTIONS,
                index=PROJECT_TYPE_OPTIONS.index(cur_ptype),
                key=f"home_proj_type_{ver}",
                help="Chọn Xây mới nhà phố hoặc Sửa chữa – Cải tạo (tự động đồng bộ mẫu báo giá, định mức và hồ sơ thi công).",
            )
        with r1c3:
            info.location = st.text_input(
                "Tỉnh / Thành phố *",
                value=str(info.location or "TP. Hồ Chí Minh"),
                key=f"home_proj_loc_{ver}",
                help="Địa bàn xây dựng phục vụ phân vùng gió TCVN 2737:2023 và phần đầu mẫu biên bản / hợp đồng.",
            )

        r2c1, r2c2, r2c3 = st.columns([1.5, 1.0, 1.0], gap="medium")
        with r2c1:
            info.address = st.text_input(
                "Địa điểm xây dựng chi tiết (Số nhà, đường, phường/xã)",
                value=str(getattr(info, "address", "") or ""),
                placeholder="VD: 128 Đường số 5, P. Phú Thọ Hòa, TP. Hồ Chí Minh",
                key=f"home_proj_addr_{ver}",
                help="Địa chỉ đầy đủ in trên Hợp đồng, Sổ Nhật ký và Bộ Biên bản Nghiệm thu.",
            )
        with r2c2:
            info.client_name = st.text_input(
                "Chủ đầu tư (Ông/Bà hoặc Công ty)",
                value=str(info.client_name or ""),
                placeholder="VD: Ông Nguyễn Văn A",
                key=f"home_proj_client_{ver}",
                help="Họ tên hoặc đơn vị Chủ đầu tư in trên bìa hồ sơ và khung ký duyệt.",
            )
        with r2c3:
            info.client_phone = st.text_input(
                "SĐT Chủ đầu tư (tùy chọn)",
                value=str(getattr(info, "client_phone", "") or ""),
                placeholder="VD: 09xx xxx xxx",
                key=f"home_proj_cphone_{ver}",
                help="Số điện thoại liên hệ Chủ đầu tư phục vụ công trường & hợp đồng.",
            )

        r3c1, r3c2, r3c3, r3c4 = st.columns([1.15, 0.95, 1.15, 0.95], gap="medium")
        with r3c1:
            info.design_unit = st.text_input(
                "Đơn vị thiết kế",
                value=str(getattr(info, "design_unit", "") or "CÔNG TY TNHH THIẾT KẾ VÀ THI CÔNG XÂY DỰNG NGUYỄN GIA"),
                key=f"home_proj_design_unit_{ver}",
                help="Tên đơn vị tư vấn thiết kế ghi trên khung tên bản vẽ và thuyết minh.",
            )
        with r3c2:
            info.engineer_name = st.text_input(
                "Kỹ sư chủ trì / Chỉ huy trưởng",
                value=str(info.engineer_name or ""),
                placeholder="VD: KS. Nguyễn Quang Minh",
                key=f"home_proj_eng_{ver}",
                help="Kỹ sư chủ trì thiết kế hoặc Chỉ huy trưởng ký nhật ký & biên bản nghiệm thu.",
            )
        with r3c3:
            info.contractor_name = st.text_input(
                "Đơn vị thi công",
                value=str(getattr(info, "contractor_name", "") or "CÔNG TY TNHH THIẾT KẾ VÀ THI CÔNG XÂY DỰNG NGUYỄN GIA"),
                key=f"home_proj_contractor_{ver}",
                help="Tên nhà thầu thi công in trên Báo giá, Hợp đồng, Nhật ký & Biên bản Nghiệm thu.",
            )
        with r3c4:
            info.supervisor_name = st.text_input(
                "Đơn vị giám sát (TVGS)",
                value=str(getattr(info, "supervisor_name", "") or ""),
                placeholder="Để trống nếu CĐT tự GS",
                key=f"home_proj_supervisor_{ver}",
                help="Tên đơn vị hoặc kỹ sư Tư vấn giám sát (để trống nếu Chủ đầu tư tự giám sát).",
            )

        gpxd_col, _ = st.columns([1.5, 2.0])
        with gpxd_col:
            info.permit_number = st.text_input(
                "Số Giấy phép xây dựng (GPXD — tùy chọn)",
                value=str(getattr(info, "permit_number", "") or ""),
                placeholder="VD: 123/GPXD-UBND",
                key=f"home_proj_permit_{ver}",
                help="Số GPXD làm căn cứ định vị tim trục và nghiệm thu hoàn thành công trình (NĐ 06/2021).",
            )

    # ==========================================================================
    # KHU VỰC 2: QUY MÔ SƠ BỘ & THÔNG SỐ NỀN CHUNG
    # ==========================================================================
    render_zone_header(
        "2. Quy mô sơ bộ & Thông số kết cấu nền",
        "mixed",
        "Định hình nhanh số tầng, diện tích sàn, cấp công trình (TT 34/2026), loại móng & vật liệu dùng chung cho cả hai nhánh.",
    )

    with st.container(border=True):
        auto_grade, _, _ = classify_building_grade_tt34(info)
        cur_n_stories = max(1, min(7, len(info.stories) or 4))
        s1, s2, s3, s4 = st.columns(4, gap="medium")
        with s1:
            new_n = int(
                st.number_input(
                    "Số tầng nổi (1–7)",
                    min_value=1,
                    max_value=7,
                    value=cur_n_stories,
                    step=1,
                    key=f"home_num_stories_{ver}_{cur_n_stories}",
                    help="Số tầng nổi của công trình (1–7 tầng).",
                )
            )
            if new_n != cur_n_stories:
                _resize_stories_quick(info, new_n)
                st.rerun()

        with s2:
            cur_area_val = float(getattr(info, "prelim_area_m2", 0.0) or 0.0)
            if cur_area_val <= 0.0:
                cur_area_val = float(info.total_floor_area_m2 or 250.0)
            info.prelim_area_m2 = float(
                st.number_input(
                    "Tổng diện tích sàn sơ bộ (m²)",
                    min_value=20.0,
                    max_value=5000.0,
                    value=round(cur_area_val, 1),
                    step=10.0,
                    key=f"home_prelim_area_{ver}",
                    help="Diện tích sàn xây dựng sơ bộ của công trình (ở nhánh Thiết kế Nhà Phố, hệ thống tự tính chính xác theo lưới trục Bước 1).",
                )
            )

        with s3:
            cur_grade = str(getattr(info, "building_grade", "Tự động theo quy mô") or "Tự động theo quy mô")
            if cur_grade not in BUILDING_GRADE_OPTIONS:
                cur_grade = "Tự động theo quy mô"
            info.building_grade = st.selectbox(
                "Cấp công trình (TT 34/2026)",
                BUILDING_GRADE_OPTIONS,
                index=BUILDING_GRADE_OPTIONS.index(cur_grade),
                format_func=lambda opt: f"Tự động ({auto_grade})" if opt == "Tự động theo quy mô" else opt,
                key=f"home_bldg_grade_{ver}",
                help="Phân cấp công trình theo TT 34/2026/TT-BXD (tự xác định hệ số γn và thời hạn bảo hành tối thiểu 12/24 tháng).",
            )

        with s4:
            fnd_opts = ["Móng đơn", "Móng băng", "Móng cọc ép"]
            cur_fnd = str(getattr(info.soil, "foundation_type", "Móng cọc ép") or "Móng cọc ép")
            info.soil.foundation_type = st.selectbox(
                "Loại móng dự kiến",
                fnd_opts,
                index=fnd_opts.index(cur_fnd) if cur_fnd in fnd_opts else 2,
                key=f"home_fnd_type_{ver}",
                help="Loại móng chính của công trình (có thể điều chỉnh chi tiết thêm ở Bước 1 Phần ngầm).",
            )

        m1, m2, m3, m4 = st.columns(4, gap="medium")
        conc_opts = ["B20", "B22.5", "B25", "B30", "B35"]
        reb_opts = ["CB300-V", "CB400-V", "CB500-V"]
        with m1:
            cur_conc = str(getattr(info.materials, "concrete_grade", "B25") or "B25")
            info.materials.concrete_grade = st.selectbox(
                "Cấp bê tông thiết kế",
                conc_opts,
                index=conc_opts.index(cur_conc) if cur_conc in conc_opts else 2,
                key=f"home_conc_grade_{ver}",
                help="Cấp độ bền chịu nén của bê tông kết cấu theo TCVN 5574:2018 (nhà phố thường dùng B20–B25).",
            )
        with m2:
            cur_reb = str(getattr(info.materials, "main_rebar_grade", "CB400-V") or "CB400-V")
            info.materials.main_rebar_grade = st.selectbox(
                "Mác thép chủ",
                reb_opts,
                index=reb_opts.index(cur_reb) if cur_reb in reb_opts else 1,
                key=f"home_reb_grade_{ver}",
                help="Nhóm thép cốt chịu lực chính theo TCVN 1651-2:2018 (phổ biến CB400-V).",
            )
        with m3:
            st.markdown("<div style='height: 28px;'></div>", unsafe_allow_html=True)
            info.basement.enabled = st.checkbox(
                "Có Tầng hầm / Bán hầm",
                value=bool(getattr(info.basement, "enabled", False)),
                key=f"home_has_basement_{ver}",
                help="Bật nếu công trình có tầng hầm hoặc bán hầm để mở cấu hình vách hầm, ram dốc và áp lực đất – nước.",
            )
        with m4:
            st.markdown("<div style='height: 28px;'></div>", unsafe_allow_html=True)
            info.elevator.enabled = st.checkbox(
                "Có Thang máy",
                value=bool(getattr(info.elevator, "enabled", False)),
                key=f"home_has_elevator_{ver}",
                help="Bật nếu công trình có hố thang máy gia đình để mở cấu hình giếng thang và dầm treo phòng máy.",
            )

    # ==========================================================================
    # KHU VỰC 3: CHỌN 1 TRONG 2 PHÂN HỆ CÔNG TRÌNH (MỖI PHÂN HỆ ĐỦ KẾT CẤU + MEP)
    # ==========================================================================
    render_zone_header(
        "3. Chọn Phân hệ Công trình (Mỗi phân hệ tích hợp trọn gói Kết cấu + MEP đồng bộ)",
        "auto",
        "Tách biệt rõ Nhà Phố và Nhà Công Nghiệp; chuyển qua lại giữa Kết cấu và MEP trên cùng 1 nguồn dữ liệu mô hình (SSOT).",
    )

    eff_grade = resolve_effective_building_grade(info)
    col_dom_th, col_dom_ind = st.columns(2, gap="large")

    with col_dom_th:
        with st.container(border=True):
            st.subheader("🏠 Phân hệ 1 — Thiết kế Nhà Phố (Kết cấu + MEP)")
            st.caption(
                f"Dự án: **{info.project_name}** • {info.num_stories} tầng ({eff_grade}) • {info.project_type}"
            )
            st.markdown(
                "- **Kết cấu Nhà Phố BTCT (TCVN 5574:2018 & 2737:2023):** Mô hình Lưới trục → Cột → Dầm → Sàn & Công năng phòng → Tường → Cầu thang → Phần ngầm → Sơ bộ toàn nhà, giải FEM 2D/3D, thiết kế thép, BOQ & AutoCAD `.dxf`.\n"
                "- **Kết cấu Nhà Phố Khung thép + Sàn Deck (TCVN 5575:2024):** Khung thép nhiều tầng, sàn Deck liên hợp, nút khung & dự toán.\n"
                "- **MEP Nhà Phố đồng bộ (QCVN 12 / TCVN 9206 / 4513 / 4474):** Nạp trực tiếp mô hình tầng, công năng phòng & tường từ Sơ bộ toàn nhà để thiết kế Điện – Cấp thoát nước, đấu nối tủ điện, 2D/3D & DXF."
            )
            th_b1, th_b2 = st.columns(2, gap="small")
            with th_b1:
                if st.button(
                    "📐 Kết cấu Nhà Phố BTCT",
                    type="primary",
                    width="stretch",
                    key=f"home_enter_design_btn_{ver}",
                    help="Mở quy trình Thiết kế Kết cấu Nhà Phố BTCT khép kín 6 bước (Thông số → Tải trọng → Nội lực → Cốt thép → BOQ → Xuất hồ sơ).",
                ):
                    st.session_state["project_domain"] = PROJECT_DOMAIN_TOWNHOUSE
                    st.session_state["workspace_branch"] = WORKSPACE_BRANCH_TOWNHOUSE
                    st.session_state["nav_step"] = STEPS[0]
                    request_scroll_to_top()
                    st.rerun()
            with th_b2:
                if st.button(
                    "⚡💧 MEP Nhà Phố (Điện & Nước)",
                    type="primary",
                    width="stretch",
                    key=f"home_enter_mep_btn_{ver}",
                    help="Mở phân hệ Thiết kế MEP Nhà Phố đồng bộ trực tiếp mô hình tầng, tường và công năng phòng từ Sơ bộ toàn nhà.",
                ):
                    st.session_state["project_domain"] = PROJECT_DOMAIN_TOWNHOUSE
                    st.session_state["mep_domain"] = MEP_DOMAIN_TOWNHOUSE
                    st.session_state["workspace_branch"] = WORKSPACE_BRANCH_MEP
                    request_scroll_to_top()
                    st.rerun()
            if st.button(
                "🏢 Kết cấu Nhà Phố Khung thép + Sàn Deck",
                width="stretch",
                key=f"home_enter_townhouse_steel_btn_{ver}",
                help="Mở quy trình Thiết kế Kết cấu Nhà Phố Khung thép nhiều tầng kết hợp Sàn Deck liên hợp (TCVN 5575:2024).",
            ):
                st.session_state["project_domain"] = PROJECT_DOMAIN_TOWNHOUSE
                st.session_state[f"steel_submode_{ver}"] = "townhouse_steel"
                st.session_state["workspace_branch"] = WORKSPACE_BRANCH_STEEL
                request_scroll_to_top()
                st.rerun()

    with col_dom_ind:
        with st.container(border=True):
            st.subheader("🏭 Phân hệ 2 — Thiết kế Nhà Công Nghiệp (Kết cấu + MEP)")
            st.caption(
                f"Dự án: **{info.project_name}** • ~{info.prelim_area_m2:,.1f} m² • Nhà xưởng thép tiền chế"
            )
            st.markdown(
                "- **Kết cấu Nhà Xưởng Khung Zamil (TCVN 5575:2024 & 2737:2023):** Khung thép vát nhịp lớn, tải gió nhà xưởng & cầu trục, phân tích ổn định, kiểm tra tiết diện tổ hợp, liên kết chân cột/nách khung/đỉnh kèo, thống kê thép hình & `.dxf`.\n"
                "- **MEP Nhà Công Nghiệp (Điện động lực & Thoát nước mái lớn):** Chiếu sáng xưởng, tủ phân phối 3 pha 380V, hệ thống tiếp địa, cấp–thoát nước & thoát nước mưa mái dốc lớn đồng bộ theo kích thước xưởng.\n"
                "- **Kế thừa 100% Hồ sơ Dự án Chung:** Dùng chung thông tin chủ đầu tư, địa điểm & phân vùng gió TCVN 2737:2023."
            )
            ind_b1, ind_b2 = st.columns(2, gap="small")
            with ind_b1:
                if st.button(
                    "🏭 Kết cấu Nhà Xưởng Zamil",
                    type="primary",
                    width="stretch",
                    key=f"home_enter_steel_btn_{ver}",
                    help="Mở quy trình Thiết kế Kết cấu Nhà Xưởng Khung Zamil (TCVN 5575:2024) 6 bước.",
                ):
                    st.session_state["project_domain"] = PROJECT_DOMAIN_INDUSTRIAL
                    st.session_state[f"steel_submode_{ver}"] = "select"
                    st.session_state["workspace_branch"] = WORKSPACE_BRANCH_STEEL
                    request_scroll_to_top()
                    st.rerun()
            with ind_b2:
                if st.button(
                    "⚡💧 MEP Nhà Công Nghiệp",
                    width="stretch",
                    key=f"home_enter_ind_mep_btn_{ver}",
                    help="Mở phân hệ Thiết kế MEP dành cho Nhà Xưởng / Nhà Công Nghiệp (Điện 3 pha, Chiếu sáng, Cấp thoát nước).",
                ):
                    st.session_state["project_domain"] = PROJECT_DOMAIN_INDUSTRIAL
                    st.session_state["mep_domain"] = MEP_DOMAIN_INDUSTRIAL
                    st.session_state["workspace_branch"] = WORKSPACE_BRANCH_MEP
                    request_scroll_to_top()
                    st.rerun()

    render_quick_btct_vs_steel_expander(info, ver)
