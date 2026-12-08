"""Lõi quản lý & đồng bộ 1 Hồ sơ Dự án Chung (SSOT) cho 2 nhánh: Thiết kế Nhà Phố & Thiết kế Nhà Thép."""

from __future__ import annotations

from typing import List

from models.project_model import ProjectInfo

WORKSPACE_BRANCH_HOME = "home"
WORKSPACE_BRANCH_TOWNHOUSE = "design_townhouse"
WORKSPACE_BRANCH_DESIGN = WORKSPACE_BRANCH_TOWNHOUSE  # Alias tương thích ngược
WORKSPACE_BRANCH_STEEL = "design_steel"
WORKSPACE_BRANCH_MEP = "design_mep"

PROJECT_TYPE_OPTIONS: List[str] = [
    "Xây mới nhà phố",
    "Sửa chữa – Cải tạo",
    "Nhà khung thép tiền chế",
]

STEEL_WORKFLOW_MODULES: List[str] = [
    "1. Thông số & Hình học khung thép",
    "2. Tải trọng Gió, Cầu trục & Tĩnh/Hoạt tải",
    "3. Phân tích Khung thép & Ổn định",
    "4. Kiểm tra Tiết diện (TCVN 5575:2024)",
    "5. Liên kết Chân cột, Đỉnh kèo & Nách khung",
    "6. Thống kê Thép hình & Xuất Hồ sơ",
]

STEEL_MULTI_WORKFLOW_MODULES: List[str] = [
    "1. Hình học, Thép hình & Sàn Deck",
    "2. Tải trọng Tầng & Gió (TCVN 2737:2023)",
    "3. Phân tích Khung 2 phương & Lệch tầng",
    "4. Thiết kế Sàn Deck, Dầm & Cột Thép",
    "5. Liên kết Nút khung, Chân cột & BOQ",
    "6. Xuất Hồ sơ Kỹ thuật Nhà phố Thép",
]

MEP_WORKFLOW_MODULES: List[str] = [
    "1. Mặt bằng Công năng & Hộp kỹ thuật MEP",
    "2. Tính toán Điện: Chiếu sáng, Ổ cắm, Tủ & Tiếp địa",
    "3. Tính toán Cấp nước Lạnh, Nóng NLMT & Bơm",
    "4. Tính toán Thoát nước Đen/Xám/Mưa & Bể tự hoại",
    "5. Sơ đồ Nguyên lý, Mặt bằng 2D & Mô hình 3D MEP",
    "6. Bóc tách BOQ MEP & Xuất Hồ sơ CAD/Word/PDF/Excel",
]


def hydrate_shared_profile_from_legacy(info: ProjectInfo) -> None:
    """Chuẩn hóa an toàn các trường Hồ sơ Dự án Chung khi nạp tệp .boq / .json phiên bản cũ."""
    ptype = str(getattr(info, "project_type", "Xây mới nhà phố") or "Xây mới nhà phố")
    if ptype not in PROJECT_TYPE_OPTIONS:
        info.project_type = PROJECT_TYPE_OPTIONS[0]


def get_effective_display_area_m2(info: ProjectInfo, branch: str = WORKSPACE_BRANCH_TOWNHOUSE) -> float:
    """Trả về tổng diện tích sàn hiển thị trên thanh ngữ cảnh phù hợp với nhánh đang làm việc."""
    prelim = float(getattr(info, "prelim_area_m2", 0.0) or 0.0)
    model_area = float(getattr(info, "total_floor_area_m2", 0.0) or 0.0)
    if branch == WORKSPACE_BRANCH_STEEL and prelim > 0.0:
        return round(prelim, 1)
    return round(model_area if model_area > 0.0 else prelim, 1)
