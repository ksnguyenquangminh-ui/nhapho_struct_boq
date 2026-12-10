"""Trang Hồ sơ Dự án Chung (nguồn dữ liệu gốc duy nhất) & Chọn phân hệ làm việc."""

from __future__ import annotations

import streamlit as st

from core.project_profile import (
    MEP_DOMAIN_INDUSTRIAL,
    MEP_DOMAIN_TOWNHOUSE,
    PROJECT_DOMAIN_INDUSTRIAL,
    PROJECT_DOMAIN_TOWNHOUSE,
    PROJECT_TYPE_OPTIONS,
    WORKSPACE_BRANCH_MEP,
    WORKSPACE_BRANCH_STEEL,
    WORKSPACE_BRANCH_TOWNHOUSE,
    calc_max_building_density_qcvn01,
    calc_prelim_total_floor_area_m2,
    hydrate_shared_profile_from_legacy,
)
from models.project_model import (
    BUILDING_GRADE_OPTIONS,
    ProjectInfo,
    classify_building_grade_tt34,
    resolve_effective_building_grade,
)
from ui.components.p0_quick_compare_panel import render_quick_btct_vs_steel_expander
from ui.components.sidebar import STEPS, request_scroll_to_top
from ui.ui_helpers import render_zone_header


def _resize_stories_quick(info: ProjectInfo, target_n: int) -> None:
    """Đồng bộ số tầng sơ bộ vào info.stories mà không mất cấu hình các tầng hiện có."""
    from ui.pages.p1_project_setup import _resize_stories_count

    target_n = max(1, min(7, int(target_n)))
    if len(info.stories) != target_n:
        _resize_stories_count(info, target_n)
        info.ensure_story_layouts(force_reset=False)


def _render_density_qcvn01_guide(land_area_m2: float, max_dens_pct: float) -> None:
    """Hiển thị hướng dẫn tính Mật độ xây dựng thuần tối đa theo Bảng 2.8 — QCVN 01:2021/BXD."""
    st.markdown(
        f"""
#### 📖 Hướng dẫn tính Mật độ xây dựng theo QCVN 01:2021/BXD (Bảng 2.8)

**1. Công thức xác định Mật độ xây dựng thuần ($MĐXD$):**
$$MĐXD\\,(\\%) = \\frac{{S_{{\\text{{chiếm đất của công trình}}}}}}{{S_{{\\text{{lô đất}}}}}} \\times 100\\%$$
*(Không tính phần diện tích chiếm đất của tiểu cảnh, bể bơi ngoài trời, sân thể thao ngoài trời, bậc thềm không mái che).*

**2. Mật độ xây dựng thuần tối đa đối với lô đất xây dựng nhà ở riêng lẻ (Bảng 2.8 — QCVN 01:2021/BXD):**

| Diện tích lô đất ($m^2$) | $\\le 90$ | $100$ | $200$ | $300$ | $500$ | $\\ge 1.000$ |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **Mật độ XD tối đa (%)** | **100%** | **90%** | **70%** | **60%** | **50%** | **40%** |

- **Nội suy tuyến tính giữa hai mốc:** Với lô đất có diện tích nằm giữa hai giá trị bảng trên ($S_1 < S < S_2$):
$$MĐXD_{{\\max}} = M_1 - \\frac{{S - S_1}}{{S_2 - S_1}} \\times (M_1 - M_2)$$
- **Kết quả tra cứu cho lô đất hiện tại ({land_area_m2:,.2f} m²):** Mật độ xây dựng thuần tối đa cho phép là **`{max_dens_pct:.1f}%`** *(lưu ý kiểm tra thêm quy chế quản lý kiến trúc, chỉ giới xây dựng & khoảng lùi địa phương nếu có quy định chặt hơn)*.
- **Tổng diện tích sàn sơ bộ tự tính:** $S_{{\\text{{sàn}}}} = S_{{\\text{{đất}}}} \\times MĐXD \\times (N_{{\\text{{tầng nổi}}}} + N_{{\\text{{tầng hầm}}}})$.
"""
    )


def render() -> None:
    info: ProjectInfo = st.session_state.project_info
    ver: int = int(st.session_state.get("project_version", 0))
    hydrate_shared_profile_from_legacy(info)

    st.title("🏠 Hồ sơ Dự án Chung")
    st.caption(
        "Nhập thông tin hành chính, các bên tham gia và quy mô khu đất **1 lần duy nhất** tại đây. "
        "Cả hai phân hệ **Thiết kế Nhà Phố** và **Thiết kế Nhà Công Nghiệp** phía sau đều tự động dùng chung nguồn dữ liệu này."
    )

    # ==========================================================================
    # KHU VỰC 1: HỒ SƠ DỰ ÁN (GỘP THÔNG TIN HÀNH CHÍNH + QUY MÔ KHU ĐẤT & SÀN)
    # ==========================================================================
    render_zone_header(
        "1. Hồ sơ dự án",
        "mixed",
        "Nguồn dữ liệu gốc duy nhất cho khung tên bản vẽ AutoCAD (.dxf), thuyết minh Word (.docx), báo cáo PDF, BOQ/BBS và quy mô sàn sơ bộ.",
    )

    with st.container(border=True):
        # --- Phần A: Thông tin hành chính & Các bên tham gia ---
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

        st.divider()

        # --- Phần B: Quy mô khu đất, Mật độ xây dựng & Tổng diện tích sàn sơ bộ tự tính ---
        default_land = round(float(info.grid.total_width_m) * float(info.grid.total_length_m), 2)
        cur_land = float(getattr(info, "land_area_m2", 0.0) or 0.0)
        if cur_land <= 0.0:
            cur_land = default_land if default_land > 0.0 else 75.0
            info.land_area_m2 = cur_land

        dens_rev_key = f"home_dens_rev_{ver}"
        dens_rev = int(st.session_state.get(dens_rev_key, 0))
        cur_dens = float(getattr(info, "building_density_pct", 0.0) or 0.0)
        if cur_dens <= 0.0:
            cur_dens = calc_max_building_density_qcvn01(cur_land)
            info.building_density_pct = cur_dens

        cur_n_stories = max(1, min(7, len(info.stories) or 4))

        q1, q2, q3, q4 = st.columns([1.05, 1.0, 1.15, 1.1], gap="medium")
        with q1:
            info.land_area_m2 = float(
                st.number_input(
                    "Diện tích khu đất (m²)",
                    min_value=15.0,
                    max_value=50000.0,
                    value=round(cur_land, 2),
                    step=5.0,
                    format="%.2f",
                    key=f"home_land_area_{ver}",
                    help="Tổng diện tích lô đất xây dựng (m²) theo sổ đỏ / hiện trạng để tra mật độ xây dựng QCVN 01:2021/BXD và tính diện tích sàn sơ bộ.",
                )
            )
            max_dens_qcvn = calc_max_building_density_qcvn01(info.land_area_m2)

        with q2:
            info.building_density_pct = float(
                st.number_input(
                    "Mật độ xây dựng (%)",
                    min_value=10.0,
                    max_value=100.0,
                    value=round(min(100.0, max(10.0, cur_dens)), 1),
                    step=1.0,
                    format="%.1f",
                    key=f"home_building_density_{ver}_{dens_rev}",
                    help=f"Tỷ lệ diện tích chiếm đất công trình / diện tích lô đất (%). Theo Bảng 2.8 QCVN 01:2021/BXD, lô đất {info.land_area_m2:,.2f} m² có mật độ tối đa {max_dens_qcvn:.1f}%.",
                )
            )

        with q3:
            st.markdown("<div style='height: 28px;'></div>", unsafe_allow_html=True)
            _pop_fn = getattr(st, "popover", None)
            if _pop_fn is not None:
                with _pop_fn("📖 Hướng dẫn MĐXD (QCVN 01)", width="stretch"):
                    _render_density_qcvn01_guide(info.land_area_m2, max_dens_qcvn)
                    if st.button(
                        f"⚡ Áp mật độ tối đa QCVN ({max_dens_qcvn:.1f}%)",
                        key=f"btn_apply_qcvn_dens_{ver}",
                        width="stretch",
                        help="Tự động điền đúng mức mật độ xây dựng thuần tối đa theo Bảng 2.8 QCVN 01:2021/BXD cho diện tích khu đất hiện tại.",
                    ):
                        info.building_density_pct = float(max_dens_qcvn)
                        st.session_state[dens_rev_key] = dens_rev + 1
                        st.rerun()
            else:
                if st.button(
                    f"⚡ Áp MĐXD QCVN ({max_dens_qcvn:.1f}%)",
                    key=f"btn_apply_qcvn_dens_{ver}",
                    width="stretch",
                    help="Áp dụng mức mật độ xây dựng thuần tối đa theo Bảng 2.8 QCVN 01:2021/BXD.",
                ):
                    info.building_density_pct = float(max_dens_qcvn)
                    st.session_state[dens_rev_key] = dens_rev + 1
                    st.rerun()

        with q4:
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

        s1, s2, s3, s4 = st.columns([1.05, 1.0, 1.15, 1.1], gap="medium")
        with s3:
            st.markdown("<div style='height: 28px;'></div>", unsafe_allow_html=True)
            info.basement.enabled = st.checkbox(
                "Có Tầng hầm / Bán hầm",
                value=bool(getattr(info.basement, "enabled", False)),
                key=f"home_has_basement_{ver}",
                help="Bật nếu công trình có tầng hầm hoặc bán hầm (tự cộng thêm 1 sàn hầm vào tổng diện tích sàn sơ bộ và mở cấu hình vách hầm, ram dốc ở Bước 1).",
            )
        with s4:
            st.markdown("<div style='height: 28px;'></div>", unsafe_allow_html=True)
            info.elevator.enabled = st.checkbox(
                "Có Thang máy",
                value=bool(getattr(info.elevator, "enabled", False)),
                key=f"home_has_elevator_{ver}",
                help="Bật nếu công trình có hố thang máy gia đình để mở cấu hình giếng thang và dầm treo phòng máy ở Bước 1.",
            )

        area_calc = calc_prelim_total_floor_area_m2(
            land_area_m2=info.land_area_m2,
            building_density_pct=info.building_density_pct,
            num_stories=cur_n_stories,
            has_basement=bool(info.basement.enabled),
        )
        info.prelim_area_m2 = float(area_calc["total_floor_area_m2"])
        auto_grade, _, _ = classify_building_grade_tt34(info)

        with s1:
            st.text_input(
                "🤖 Tổng diện tích sàn sơ bộ (m²)",
                value=f"{area_calc['total_floor_area_m2']:,.2f}",
                disabled=True,
                key=f"home_prelim_area_auto_{ver}_{area_calc['total_floor_area_m2']:.2f}",
                help=(
                    f"Tự động tính: Diện tích XD trệt {area_calc['footprint_area_m2']:,.2f} m² "
                    f"({info.land_area_m2:,.2f} × {info.building_density_pct:.1f}%) × "
                    f"{cur_n_stories} tầng nổi"
                    + (f" + {area_calc['basement_area_m2']:,.2f} m² hầm" if info.basement.enabled else "")
                    + "."
                ),
            )
        with s2:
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

        gpxd_col, dens_note_col = st.columns([1.2, 2.2], gap="medium")
        with gpxd_col:
            info.permit_number = st.text_input(
                "Số Giấy phép xây dựng (GPXD — tùy chọn)",
                value=str(getattr(info, "permit_number", "") or ""),
                placeholder="VD: 123/GPXD-UBND",
                key=f"home_proj_permit_{ver}",
                help="Số GPXD làm căn cứ định vị tim trục và nghiệm thu hoàn thành công trình (NĐ 06/2021).",
            )
        with dens_note_col:
            st.markdown("<div style='height: 28px;'></div>", unsafe_allow_html=True)
            if info.building_density_pct > max_dens_qcvn + 0.05:
                st.warning(
                    f"⚠️ Mật độ xây dựng đang nhập (**{info.building_density_pct:.1f}%**) vượt trần tối đa Bảng 2.8 QCVN 01:2021/BXD "
                    f"cho lô đất {info.land_area_m2:,.2f} m² (**{max_dens_qcvn:.1f}%**)."
                )
            else:
                st.caption(
                    f"✅ Diện tích xây dựng trệt: **{area_calc['footprint_area_m2']:,.2f} m²** "
                    f"(MĐXD **{info.building_density_pct:.1f}%** ≤ trần QCVN 01:2021/BXD **{max_dens_qcvn:.1f}%**) • "
                    f"Tổng sàn sơ bộ: **{area_calc['total_floor_area_m2']:,.2f} m²**."
                )

    # ==========================================================================
    # KHU VỰC 2: CHỌN 1 TRONG 2 PHÂN HỆ CÔNG TRÌNH (MỖI PHÂN HỆ ĐỦ KẾT CẤU + MEP)
    # ==========================================================================
    render_zone_header(
        "2. Chọn Phân hệ Công trình (Mỗi phân hệ tích hợp trọn gói Kết cấu + MEP đồng bộ)",
        "auto",
        "Tách biệt rõ Nhà Phố và Nhà Công Nghiệp; chuyển qua lại giữa Kết cấu và MEP trên cùng 1 nguồn dữ liệu mô hình (SSOT).",
    )

    eff_grade = resolve_effective_building_grade(info)
    col_dom_th, col_dom_ind = st.columns(2, gap="large")

    with col_dom_th:
        with st.container(border=True):
            st.subheader("🏠 Phân hệ 1 — Thiết kế Nhà Phố (Kết cấu + MEP)")
            st.caption(
                f"Dự án: **{info.project_name}** • {info.num_stories} tầng ({eff_grade}) • ~{info.prelim_area_m2:,.1f} m² • {info.project_type}"
            )
            st.markdown(
                "- **Kết cấu Nhà Phố BTCT (TCVN 5574:2018 & 2737:2023):** Mô hình Lưới trục → Cột → Dầm & Đà kiềng → Sàn & Công năng phòng → Tường → Cầu thang → Phần ngầm → Sơ bộ toàn nhà, giải FEM 2D/3D, thiết kế thép, BOQ & AutoCAD `.dxf`.\n"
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
