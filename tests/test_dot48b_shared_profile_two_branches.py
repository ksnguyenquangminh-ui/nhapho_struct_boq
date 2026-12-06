"""Kiểm thử Đợt 48B: 1 Hồ sơ Dự án Chung (SSOT) -> 2 Nhánh làm việc + Thanh ngữ cảnh + Sidebar động."""

from __future__ import annotations

from pathlib import Path

from streamlit.testing.v1 import AppTest

from core.project_profile import (
    SITE_STANDALONE_TABS,
    WORKSPACE_BRANCH_DESIGN,
    WORKSPACE_BRANCH_HOME,
    WORKSPACE_BRANCH_SITE,
    hydrate_shared_profile_from_legacy,
    sync_shared_profile_to_site_management,
)
from core.site_management import resolve_effective_site_profile
from models.project_model import ProjectInfo
from ui.components.workflow_status import _compute_sigs_light

APP_FILE = Path(__file__).resolve().parents[1] / "app.py"


def test_dot48b_shared_profile_serialization_and_legacy_hydration() -> None:
    """Các trường Hồ sơ Dự án Chung lưu/nạp chuẩn và tương thích ngược với tệp .boq standalone cũ."""
    info = ProjectInfo(
        project_name="Nhà phố 5 tầng Nguyễn Gia",
        location="TP. Hồ Chí Minh",
        address="128 Đường số 5, Phú Thọ Hòa",
        project_type="Sửa chữa – Cải tạo",
        client_name="Ông Trần Văn B",
        client_phone="0909123456",
        design_unit="CTy TNHH Nguyễn Gia",
        engineer_name="KS. Nguyễn Quang Minh",
        contractor_name="CTy Thi Công Nguyễn Gia",
        supervisor_name="TVGS ABC",
        permit_number="99/GPXD-2026",
        prelim_area_m2=365.0,
    )
    sync_shared_profile_to_site_management(info, sync_scale=True)
    raw = info.to_dict()
    reloaded = ProjectInfo.from_dict(raw)

    assert reloaded.project_name == "Nhà phố 5 tầng Nguyễn Gia"
    assert reloaded.address == "128 Đường số 5, Phú Thọ Hòa"
    assert reloaded.project_type == "Sửa chữa – Cải tạo"
    assert reloaded.supervisor_name == "TVGS ABC"
    assert reloaded.permit_number == "99/GPXD-2026"
    assert reloaded.prelim_area_m2 == 365.0
    assert reloaded.site_management.quote_project_type == "Sửa chữa – Cải tạo"

    # Kiểm tra cả 2 mode đều nhận đủ thông tin từ 1 Hồ sơ Dự án Chung
    reloaded.site_management.mode = "standalone"
    pf_st = resolve_effective_site_profile(reloaded)
    assert pf_st["project_name"] == "Nhà phố 5 tầng Nguyễn Gia"
    assert pf_st["supervisor_name"] == "TVGS ABC"
    assert pf_st["total_floor_area_m2"] == 365.0

    reloaded.site_management.mode = "linked"
    pf_lk = resolve_effective_site_profile(reloaded)
    assert pf_lk["project_name"] == "Nhà phố 5 tầng Nguyễn Gia"
    assert pf_lk["supervisor_name"] == "TVGS ABC"
    assert pf_lk["project_type"] == "Sửa chữa – Cải tạo"

    # Nâng cấp file standalone cũ
    legacy = ProjectInfo()
    legacy.site_management.mode = "standalone"
    legacy.site_management.standalone_info.project_name = "Biệt thự cũ 3 tầng"
    legacy.site_management.standalone_info.supervisor_name = "TVGS Cũ"
    legacy.site_management.standalone_info.total_floor_area_m2 = 420.0
    hydrate_shared_profile_from_legacy(legacy)
    assert legacy.project_name == "Biệt thự cũ 3 tầng"
    assert legacy.supervisor_name == "TVGS Cũ"
    assert legacy.prelim_area_m2 == 420.0


def test_dot48b_admin_fields_do_not_invalidate_fem_struct_sig() -> None:
    """Sửa thông tin hành chính ở Hồ sơ Dự án Chung không làm báo cũ oan chữ ký kết cấu struct_sig."""
    info = ProjectInfo()
    _, sig1 = _compute_sigs_light(info, [])

    info.project_name = "Tên mới Đợt 48"
    info.address = "Địa chỉ mới"
    info.supervisor_name = "Đơn vị giám sát mới"
    info.contractor_name = "Nhà thầu mới"
    info.permit_number = "888/GPXD"
    info.prelim_area_m2 = 400.0
    _, sig2 = _compute_sigs_light(info, [])

    assert sig1 == sig2


def test_dot48b_e2e_shared_profile_to_two_branches_and_dynamic_sidebar() -> None:
    """E2E: Nhập 1 lần tại Hồ sơ Dự án Chung -> sang QL Đơn lẻ (sidebar 6 mục) -> sang Thiết kế 7 Bước (sidebar 7 bước)."""
    at = AppTest.from_file(str(APP_FILE), default_timeout=90.0).run(timeout=90.0)
    assert not at.exception, f"Boot home exception: {at.exception}"
    assert at.session_state["workspace_branch"] == WORKSPACE_BRANCH_HOME

    # 1. Sửa Tên công trình ngay tại Hồ sơ Dự án Chung
    name_inp = next(t for t in at.text_input if t.key == "home_proj_name_0")
    name_inp.set_value("Nhà phố 48B Thống Nhất").run(timeout=90.0)
    assert not at.exception

    # 2. Vào Nhánh Quản lý Công trình Đơn lẻ
    next(b for b in at.button if b.key == "home_enter_site_btn_0").click().run(timeout=90.0)
    assert not at.exception
    assert at.session_state["workspace_branch"] == WORKSPACE_BRANCH_SITE
    assert at.session_state["project_info"].site_management.mode == "standalone"
    assert at.session_state["project_info"].site_management.standalone_info.project_name == "Nhà phố 48B Thống Nhất"
    # Sidebar động hiển thị đủ 6 mục Quản lý Đơn lẻ, ẩn 7 bước Thiết kế
    for idx in range(len(SITE_STANDALONE_TABS)):
        assert any(b.key == f"sb_site_tab_{idx}" for b in at.button)
    assert not any(b.key == "sb_nav_step_0" for b in at.button)
    assert any(b.key == "ctx_btn_home" for b in at.button)

    # 3. Chuyển nhánh nhanh trên Thanh ngữ cảnh -> sang Nhánh Thiết kế Khép kín (7 Bước)
    next(b for b in at.button if b.key == "ctx_btn_switch_branch").click().run(timeout=90.0)
    assert not at.exception
    assert at.session_state["workspace_branch"] == WORKSPACE_BRANCH_DESIGN
    assert at.session_state["project_info"].site_management.mode == "linked"
    # Sidebar động hiển thị đủ 7 bước Thiết kế, Bước 1 không lặp lại ô t1_proj_name_0
    for idx in range(7):
        assert any(b.key == f"sb_nav_step_{idx}" for b in at.button)
    assert not any(t.key == "t1_proj_name_0" for t in at.text_input)

    # 4. Mở Bước 7 trong Nhánh Thiết kế Khép kín -> tự động chế độ linked, không có cổng 2 nút cũ
    next(b for b in at.button if b.key == "top_nav_step_6").click().run(timeout=90.0)
    assert not at.exception
    assert at.session_state["project_info"].site_management.mode == "linked"
    assert not any(b.key == "p7_gate_btn_standalone_0" for b in at.button)
