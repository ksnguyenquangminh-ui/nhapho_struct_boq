"""Lõi quản lý & đồng bộ 1 Hồ sơ Dự án Chung (SSOT) cho 2 Phân hệ Công trình:
1. Phân hệ Nhà Phố: Kết cấu Nhà Phố BTCT, Kết cấu Nhà Phố Khung thép + Sàn Deck & MEP Nhà Phố.
2. Phân hệ Nhà Công Nghiệp: Kết cấu Nhà Xưởng Khung Zamil & MEP Nhà Công Nghiệp.
"""

from __future__ import annotations

from typing import List

from models.project_model import ProjectInfo

# 2 Phân hệ công trình cấp cao (Đợt 80)
PROJECT_DOMAIN_TOWNHOUSE = "townhouse"
PROJECT_DOMAIN_INDUSTRIAL = "industrial"

MEP_DOMAIN_TOWNHOUSE = "townhouse"
MEP_DOMAIN_INDUSTRIAL = "industrial"

# Giữ nguyên 4 hằng workspace_branch để bảo toàn 100% tương thích ngược các bài test & session cũ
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


def resolve_project_domain(
    branch: str,
    steel_submode: str = "zamil",
    mep_domain: str = MEP_DOMAIN_TOWNHOUSE,
) -> str:
    """Xác định phân hệ công trình hiện hành ('townhouse' hoặc 'industrial')."""
    if branch == WORKSPACE_BRANCH_TOWNHOUSE:
        return PROJECT_DOMAIN_TOWNHOUSE
    if branch == WORKSPACE_BRANCH_STEEL:
        return PROJECT_DOMAIN_TOWNHOUSE if steel_submode == "townhouse_steel" else PROJECT_DOMAIN_INDUSTRIAL
    if branch == WORKSPACE_BRANCH_MEP:
        return PROJECT_DOMAIN_INDUSTRIAL if mep_domain == MEP_DOMAIN_INDUSTRIAL else PROJECT_DOMAIN_TOWNHOUSE
    return PROJECT_DOMAIN_TOWNHOUSE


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


# Bảng 2.8 — QCVN 01:2021/BXD: Mật độ xây dựng thuần tối đa của lô đất xây dựng nhà ở riêng lẻ
QCVN01_DENSITY_TABLE = (
    (90.0, 100.0),
    (100.0, 90.0),
    (200.0, 70.0),
    (300.0, 60.0),
    (500.0, 50.0),
    (1000.0, 40.0),
)


def calc_max_building_density_qcvn01(land_area_m2: float) -> float:
    """Tính mật độ xây dựng thuần tối đa (%) cho nhà ở riêng lẻ theo Bảng 2.8 — QCVN 01:2021/BXD (có nội suy tuyến tính)."""
    area = max(0.0, float(land_area_m2 or 0.0))
    if area <= 90.0:
        return 100.0
    if area >= 1000.0:
        return 40.0
    for idx in range(len(QCVN01_DENSITY_TABLE) - 1):
        a0, d0 = QCVN01_DENSITY_TABLE[idx]
        a1, d1 = QCVN01_DENSITY_TABLE[idx + 1]
        if a0 <= area <= a1:
            val = d0 + (area - a0) * (d1 - d0) / (a1 - a0)
            return round(val, 1)
    return 40.0


def calc_prelim_total_floor_area_m2(
    land_area_m2: float,
    building_density_pct: float,
    num_stories: int,
    has_basement: bool = False,
) -> Dict[str, float]:
    """Tự động tính diện tích xây dựng tầng trệt & tổng diện tích sàn sơ bộ từ Diện tích khu đất, Mật độ xây dựng và Số tầng."""
    land = max(0.0, float(land_area_m2 or 0.0))
    dens = max(10.0, min(100.0, float(building_density_pct or 100.0)))
    n_st = max(1, int(num_stories or 1))
    footprint = round(land * (dens / 100.0), 2)
    above = round(footprint * n_st, 2)
    bm_area = footprint if bool(has_basement) else 0.0
    total = round(above + bm_area, 2)
    return {
        "land_area_m2": round(land, 2),
        "building_density_pct": round(dens, 1),
        "footprint_area_m2": footprint,
        "above_ground_area_m2": above,
        "basement_area_m2": bm_area,
        "total_floor_area_m2": total,
    }
