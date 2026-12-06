"""Lõi quản lý & đồng bộ 1 Hồ sơ Dự án Chung (SSOT) cho cả 2 nhánh Thiết kế 7 Bước & Quản lý Đơn lẻ."""

from __future__ import annotations

from typing import List

from models.project_model import ProjectInfo, resolve_effective_building_grade

WORKSPACE_BRANCH_HOME = "home"
WORKSPACE_BRANCH_DESIGN = "design_7steps"
WORKSPACE_BRANCH_SITE = "site_standalone"

PROJECT_TYPE_OPTIONS: List[str] = [
    "Xây mới nhà phố",
    "Sửa chữa – Cải tạo",
]

SITE_STANDALONE_TABS: List[str] = [
    "📋 1. Báo giá & Hợp đồng",
    "📓 2. Vật tư – NC & Nhật ký",
    "✅ 3. Hồ sơ Nghiệm thu",
    "💰 4. Phát sinh & Thanh toán",
    "📊 5. Phân tích & So sánh",
    "📦 6. Xuất Hồ sơ",
]

_DEFAULT_STANDALONE_NAME = "Công trình nhà ở riêng lẻ mới"
_DEFAULT_PROJECT_NAME = "Nhà phố dân dụng 4 tầng"


def hydrate_shared_profile_from_legacy(info: ProjectInfo) -> None:
    """
    Nâng cấp mượt dữ liệu khi nạp tệp .boq / .json phiên bản cũ (trước Đợt 48):
    - Nếu file cũ đang ở chế độ standalone và người dùng đã nhập tên công trình riêng trong standalone_info,
      kéo dữ liệu đó lên Hồ sơ Dự án Chung để không bị mất khi chuyển sang kiến trúc 1 Hồ sơ Chung.
    - Ngược lại kéo các trường bổ sung hiện trường (address, permit_number, supervisor_name...) lên ProjectInfo nếu trống.
    """
    sm = getattr(info, "site_management", None)
    if sm is None:
        return
    st_i = sm.standalone_info

    is_legacy_standalone = (
        sm.mode == "standalone"
        and str(st_i.project_name or "").strip() not in ("", _DEFAULT_STANDALONE_NAME)
        and str(info.project_name or "").strip() in ("", _DEFAULT_PROJECT_NAME, "Dự án mới")
    )
    if is_legacy_standalone:
        info.project_name = st_i.project_name
        if st_i.location:
            info.location = st_i.location
        if st_i.client_name and not info.client_name:
            info.client_name = st_i.client_name
        if st_i.site_manager_name and not info.engineer_name:
            info.engineer_name = st_i.site_manager_name
        if float(st_i.total_floor_area_m2 or 0.0) > 0.0 and float(getattr(info, "prelim_area_m2", 0.0) or 0.0) <= 0.0:
            info.prelim_area_m2 = float(st_i.total_floor_area_m2)

    if not getattr(info, "address", "") and getattr(st_i, "address", ""):
        info.address = str(st_i.address)
    if not getattr(info, "client_phone", "") and getattr(st_i, "client_phone", ""):
        info.client_phone = str(st_i.client_phone)
    if not getattr(info, "supervisor_name", "") and getattr(st_i, "supervisor_name", ""):
        info.supervisor_name = str(st_i.supervisor_name)
    if not getattr(info, "permit_number", "") and getattr(st_i, "permit_number", ""):
        info.permit_number = str(st_i.permit_number)
    if getattr(st_i, "contractor_name", "") and (
        not getattr(info, "contractor_name", "")
        or info.contractor_name == "CÔNG TY TNHH THIẾT KẾ VÀ THI CÔNG XÂY DỰNG NGUYỄN GIA"
    ):
        info.contractor_name = str(st_i.contractor_name)
    if getattr(st_i, "design_consultant_name", "") and (
        not getattr(info, "design_unit", "")
        or info.design_unit == "CÔNG TY TNHH THIẾT KẾ VÀ THI CÔNG XÂY DỰNG NGUYỄN GIA"
    ):
        info.design_unit = str(st_i.design_consultant_name)
    if getattr(sm, "quote_project_type", "") in PROJECT_TYPE_OPTIONS and getattr(info, "project_type", "") not in PROJECT_TYPE_OPTIONS:
        info.project_type = str(sm.quote_project_type)


def sync_shared_profile_to_site_management(info: ProjectInfo, *, sync_scale: bool = True) -> None:
    """
    Đẩy 100% thông tin từ Hồ sơ Dự án Chung (`ProjectInfo`) xuống `info.site_management`
    để cả 2 nhánh (Bước 7 khép kín & Quản lý Đơn lẻ) luôn đọc đúng 1 nguồn duy nhất.
    """
    sm = getattr(info, "site_management", None)
    if sm is None:
        return
    st_i = sm.standalone_info

    # 1. Thông tin hành chính & các bên tham gia
    st_i.project_name = str(info.project_name or _DEFAULT_PROJECT_NAME)
    st_i.location = str(info.location or "TP. Hồ Chí Minh")
    st_i.address = str(getattr(info, "address", "") or info.location or "")
    st_i.client_name = str(info.client_name or "")
    st_i.client_phone = str(getattr(info, "client_phone", "") or "")
    st_i.contractor_name = str(
        getattr(info, "contractor_name", "") or "CÔNG TY TNHH THIẾT KẾ VÀ THI CÔNG XÂY DỰNG NGUYỄN GIA"
    )
    st_i.design_consultant_name = str(
        getattr(info, "design_unit", "") or "CÔNG TY TNHH THIẾT KẾ VÀ THI CÔNG XÂY DỰNG NGUYỄN GIA"
    )
    st_i.supervisor_name = str(getattr(info, "supervisor_name", "") or "")
    st_i.permit_number = str(getattr(info, "permit_number", "") or "")
    if str(info.engineer_name or "").strip():
        st_i.site_manager_name = str(info.engineer_name).strip()

    # Loại hình công trình (Xây mới / Sửa chữa – Cải tạo)
    ptype = str(getattr(info, "project_type", "Xây mới nhà phố") or "Xây mới nhà phố")
    if ptype not in PROJECT_TYPE_OPTIONS:
        ptype = "Xây mới nhà phố"
        info.project_type = ptype
    sm.quote_project_type = ptype

    # 2. Quy mô & thông số kỹ thuật nền chung
    if sync_scale:
        st_i.num_stories = max(1, min(7, int(info.num_stories or len(info.stories) or 4)))
        eff_area = float(getattr(info, "prelim_area_m2", 0.0) or 0.0)
        if eff_area <= 0.0:
            eff_area = float(getattr(info, "total_floor_area_m2", 0.0) or 0.0)
        if eff_area > 0.0:
            st_i.total_floor_area_m2 = round(eff_area, 2)
        st_i.building_grade = resolve_effective_building_grade(info)
        st_i.foundation_type = str(getattr(getattr(info, "soil", None), "foundation_type", "Móng cọc ép") or "Móng cọc ép")
        st_i.concrete_grade = str(getattr(getattr(info, "materials", None), "concrete_grade", "B25") or "B25")
        st_i.rebar_grade = str(getattr(getattr(info, "materials", None), "main_rebar_grade", "CB400-V") or "CB400-V")
        st_i.has_basement = bool(getattr(getattr(info, "basement", None), "enabled", False))
        st_i.has_elevator = bool(getattr(getattr(info, "elevator", None), "enabled", False))
        st_i.has_transfer_beam = bool(getattr(info, "planted_columns", None))


def get_effective_display_area_m2(info: ProjectInfo, branch: str = WORKSPACE_BRANCH_DESIGN) -> float:
    """Trả về tổng diện tích sàn hiển thị trên thanh ngữ cảnh phù hợp với nhánh đang làm việc."""
    prelim = float(getattr(info, "prelim_area_m2", 0.0) or 0.0)
    model_area = float(getattr(info, "total_floor_area_m2", 0.0) or 0.0)
    if branch == WORKSPACE_BRANCH_SITE and prelim > 0.0:
        return round(prelim, 1)
    return round(model_area if model_area > 0.0 else prelim, 1)
