"""Trang phân hệ Thiết kế Nhà Thép (Khung chờ chuẩn bị triển khai các bước thiết kế kết cấu thép)."""

from __future__ import annotations

import streamlit as st

from core.project_profile import (
    STEEL_WORKFLOW_MODULES,
    WORKSPACE_BRANCH_HOME,
    WORKSPACE_BRANCH_TOWNHOUSE,
)
from models.project_model import ProjectInfo, resolve_effective_building_grade
from ui.components.sidebar import STEPS, request_scroll_to_top
from ui.ui_helpers import render_zone_header


def render() -> None:
    info: ProjectInfo = st.session_state.project_info
    ver: int = int(st.session_state.get("project_version", 0))
    eff_grade = resolve_effective_building_grade(info)
    active_mod = str(st.session_state.get(f"steel_active_mod_{ver}", STEEL_WORKFLOW_MODULES[0]))
    if active_mod not in STEEL_WORKFLOW_MODULES:
        active_mod = STEEL_WORKFLOW_MODULES[0]

    st.title("🏗️ Thiết kế Nhà Thép")
    st.caption(
        "Phân hệ Thiết kế Kết cấu Nhà Thép (Khung thép tiền chế, nhà phố khung thép, nhà xưởng nhịp lớn theo TCVN 5575:2024 & TCVN 2737:2023)."
    )

    render_zone_header(
        "Thông tin Hồ sơ Dự án đang liên kết",
        "auto",
        "Tự động kế thừa 100% thông tin hành chính và quy mô sơ bộ từ Hồ sơ Dự án Chung.",
    )

    with st.container(border=True):
        c1, c2, c3, c4 = st.columns(4, gap="medium")
        c1.metric("Công trình", str(info.project_name or "Chưa đặt tên"))
        c2.metric("Địa bàn / Vùng gió", f"{info.location} (Vùng {info.wind_zone})")
        c3.metric("Quy mô sơ bộ", f"{info.num_stories} tầng • {eff_grade}")
        area_disp = float(getattr(info, "prelim_area_m2", 0.0) or info.total_floor_area_m2 or 0.0)
        c4.metric("Diện tích sàn sơ bộ", f"{area_disp:,.1f} m²")

    st.info(
        f"🚧 **Phân hệ «Thiết kế Nhà Thép» đang sẵn sàng cấu trúc điều hướng (mục đang chọn: {active_mod}).** "
        "Các mô-đun tính toán kết cấu thép chi tiết sẽ được triển khai lần lượt ở các đợt tiếp theo."
    )

    render_zone_header(
        "Lộ trình 6 mô-đun Thiết kế Nhà Thép dự kiến triển khai",
        "mixed",
        "Đồng bộ kiến trúc 6 bước khép kín, xuất thuyết minh Word 12pt, bảng thống kê thép hình/bu-lông Excel và bản vẽ AutoCAD .dxf.",
    )
    with st.container(border=True):
        for mod_title in STEEL_WORKFLOW_MODULES:
            badge = "🔹" if mod_title == active_mod else "•"
            st.markdown(f"{badge} **{mod_title}**")

    b1, b2 = st.columns(2, gap="medium")
    with b1:
        if st.button(
            "📐 Chuyển sang Thiết kế Nhà Phố (6 Bước)",
            type="primary",
            width="stretch",
            key=f"steel_goto_townhouse_{ver}",
            help="Chuyển sang nhánh Thiết kế Nhà Phố BTCT khép kín 6 bước.",
        ):
            st.session_state["workspace_branch"] = WORKSPACE_BRANCH_TOWNHOUSE
            st.session_state["nav_step"] = STEPS[0]
            request_scroll_to_top()
            st.rerun()
    with b2:
        if st.button(
            "🏠 Quay về Hồ sơ Dự án Chung",
            width="stretch",
            key=f"steel_goto_home_{ver}",
            help="Quay về trang Hồ sơ Dự án Chung để chỉnh sửa thông tin công trình.",
        ):
            st.session_state["workspace_branch"] = WORKSPACE_BRANCH_HOME
            request_scroll_to_top()
            st.rerun()
