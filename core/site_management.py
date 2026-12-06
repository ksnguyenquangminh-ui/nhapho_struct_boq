"""
core/site_management.py
Lõi nghiệp vụ phân hệ Quản Lý & Nghiệm Thu Công trình Nhà dân dụng theo chuẩn hiện hành:
- NĐ 06/2021/NĐ-CP (sửa đổi bởi NĐ 35/2023/NĐ-CP) & TT 10/2021/TT-BXD: Quản lý chất lượng, Nhật ký (Phụ lục IIa), Nghiệm thu & Bảo hành (Điều 28).
- NĐ 37/2015/NĐ-CP (sửa đổi bởi NĐ 50/2021/NĐ-CP) & TT 02/2023/TT-BXD: Quản lý Hợp đồng xây dựng, Phụ lục phát sinh & Thanh toán.
- TT 34/2026/TT-BXD: Phân cấp công trình xây dựng.
- TCVN 4453:1995, TCVN 3118:2022, TCVN 9394:2012, TCVN 4447:2012, TCVN 9377-2:2012.
"""

from __future__ import annotations

import re
from collections import defaultdict
from typing import Any, Dict, List

from models.project_model import ProjectInfo, resolve_effective_building_grade
from models.site_management_model import (
    AcceptanceRecord,
    ConcreteTestSample,
    MaterialCatalogItem,
    PaymentMilestone,
    PriceHistoryPoint,
    QuoteLineItem,
    SiteManagementData,
    WorkerProfile,
)

# Cường độ chịu nén trung bình yêu cầu R28 (MPa) cho mẫu lập phương 150x150x150 (TCVN 5574:2018 Bảng 6 / TCVN 3118:2022)
CONCRETE_CUBE_R28_MPA: Dict[str, float] = {
    "B15": 19.3,
    "B20": 25.7,
    "B22.5": 28.9,
    "B25": 32.1,
    "B30": 38.5,
    "B35": 44.9,
    "B40": 51.3,
}

WEATHER_OPTIONS: List[str] = [
    "Nắng ráo",
    "Mát / Có mây",
    "Mưa nhẹ (vẫn thi công)",
    "Mưa lớn (tạm dừng ngoài trời)",
    "Nắng gắt",
]

LABOR_TEAM_PRESETS: List[str] = [
    "Tổ thợ xây / nề",
    "Tổ cốt thép (sắt)",
    "Tổ cốp pha / giàn giáo",
    "Tổ đổ bê tông",
    "Tổ điện nước (M&E)",
    "Tổ sơn nước / chống thấm",
    "Tổ ốp lát / hoàn thiện",
    "Phụ hồ / vệ sinh công trường",
    "Chỉ huy / kỹ thuật hiện trường",
]

MATERIAL_GROUP_OPTIONS: List[str] = [
    "Bê tông thương phẩm",
    "Thép xây dựng",
    "Xi măng",
    "Cát - Đá",
    "Gạch xây",
    "Cọc BTCT",
    "Ván khuôn - Phụ liệu",
    "Vật tư M&E",
    "Vật tư hoàn thiện",
]

UNIT_OPTIONS: List[str] = ["m³", "kg", "tấn", "bao", "viên", "m²", "md", "cây", "bộ", "cái"]

CONTRACT_TYPE_OPTIONS: List[str] = [
    "Thi công phần thô & Nhân công hoàn thiện",
    "Trọn gói (Chìa khóa trao tay)",
    "Hợp đồng nhân công",
    "Đơn giá cố định",
]

SITE_STANDARDS_OVERVIEW_MD: str = r"""
#### Cơ sở Pháp lý & Tiêu chuẩn hiện hành áp dụng cho phân hệ Quản Lý & Nghiệm Thu
- **Nghị định 06/2021/NĐ-CP** *(sửa đổi, bổ sung bởi **Nghị định 35/2023/NĐ-CP**)* & **Thông tư 10/2021/TT-BXD**: Quy định chi tiết về quản lý chất lượng, Sổ Nhật ký thi công xây dựng *(Phụ lục IIa)*, tổ chức nghiệm thu vật liệu/công việc/giai đoạn/hoàn thành công trình nhà ở riêng lẻ *(Điều 21, 22, 23)* và thời hạn bảo hành tối thiểu *(Điều 28: $\ge 12$ tháng với công trình Cấp III/IV; $\ge 24$ tháng với công trình Cấp II trở lên)*.
- **Thông tư 34/2026/TT-BXD**: Quy định phân cấp công trình xây dựng phục vụ xác định yêu cầu quản lý chất lượng & thời hạn bảo hành.
- **Nghị định 37/2015/NĐ-CP** *(sửa đổi, bổ sung bởi **Nghị định 50/2021/NĐ-CP**)* & **Thông tư 02/2023/TT-BXD**: Hướng dẫn hợp đồng xây dựng, tạm ứng, phụ lục phát sinh khối lượng, thanh toán theo mốc nghiệm thu và giữ lại bảo hành.
- **Hệ tiêu chuẩn nghiệm thu kỹ thuật thi công:** **TCVN 4453:1995** *(Kết cấu BT & BTCT toàn khối)*, **TCVN 3118:2022** *(Xác định cường độ nén bê tông)*, **TCVN 9394:2012** *(Đóng và ép cọc)*, **TCVN 4447:2012** *(Công tác đất)*, **TCVN 9377-2:2012** *(Công tác hoàn thiện xây dựng)* và **TCVN 9360:2012** *(Quan trắc lún công trình)*.
"""




WORK_PHASE_OPTIONS: List[str] = ["Phần Thô", "Phần Hoàn Thiện"]

SUBCONTRACT_GROUP_OPTIONS: List[str] = [
    "Khoán thầu phụ (Ép cọc / Cửa / Đá / Lan can / M&E)",
    "Máy móc, Ca bơm BT & Vận chuyển",
    "Thuê giàn giáo / Cốp pha / Cây chống",
    "Chi phí chung công trường (Điện nước, bảo vệ, lán trại)",
]


def resolve_price_on_date(history: List[PriceHistoryPoint], target_date: str, default_price: float = 0.0) -> float:
    """
    Tra đơn giá vật tư hoặc lương nhân công có hiệu lực tại đúng ngày `target_date` (YYYY-MM-DD).
    - Chọn mốc có `effective_date <= target_date` mới nhất (trước ngày đổi giá giữ nguyên giá cũ, từ ngày đổi giá dùng giá mới).
    - Nếu `target_date` sớm hơn tất cả mốc hiện có, lấy mốc sớm nhất để tránh trả về 0 vô lý.
    """
    if not history:
        return round(max(0.0, float(default_price or 0.0)), 0)
    ordered = sorted(history, key=lambda p: str(p.effective_date or "")[:10])
    t_str = str(target_date or "").strip()[:10]
    if not t_str:
        return round(max(0.0, float(ordered[-1].unit_price_vnd or 0.0)), 0)
    chosen = ordered[0]
    for pt in ordered:
        if str(pt.effective_date or "")[:10] <= t_str:
            chosen = pt
        else:
            break
    return round(max(0.0, float(chosen.unit_price_vnd or 0.0)), 0)


def upsert_price_history(
    history: List[PriceHistoryPoint],
    effective_date: str,
    unit_price_vnd: float,
    note: str = "",
) -> List[PriceHistoryPoint]:
    """Thêm mới hoặc cập nhật mốc đơn giá tại đúng `effective_date`, tuyệt đối không ghi đè các mốc ngày khác."""
    d_str = str(effective_date or "").strip()[:10]
    price_val = round(max(0.0, float(unit_price_vnd or 0.0)), 0)
    out = [PriceHistoryPoint(effective_date=p.effective_date[:10], unit_price_vnd=p.unit_price_vnd, note=p.note) for p in (history or [])]
    found = False
    for p in out:
        if p.effective_date == d_str:
            p.unit_price_vnd = price_val
            if note:
                p.note = note
            found = True
            break
    if not found:
        out.append(PriceHistoryPoint(effective_date=d_str, unit_price_vnd=price_val, note=note))
    out.sort(key=lambda p: p.effective_date)
    return out


def recalculate_entries_by_price_history(sm: SiteManagementData) -> Dict[str, int]:
    """
    Cập nhật lại đơn giá các dòng chấm công/nhập vật tư đã gắn mã danh mục theo ĐÚNG ngày của từng trang nhật ký.
    Mỗi ngày tra đúng mốc `effective_date <= entry.date` (tuyệt đối không nhân đồng loạt 1 đơn giá).
    """
    cat_map = {c.item_id: c for c in (sm.material_catalog or [])}
    wrk_map = {w.worker_id: w for w in (sm.worker_roster or [])}
    n_mat = 0
    n_lab = 0
    for entry in sm.diary_entries:
        d_str = entry.date
        for lb in entry.labor_entries:
            if lb.worker_id and lb.worker_id in wrk_map:
                lb.unit_wage_vnd = resolve_price_on_date(wrk_map[lb.worker_id].wage_history, d_str, lb.unit_wage_vnd)
                n_lab += 1
        for mt in entry.material_entries:
            if mt.catalog_item_id and mt.catalog_item_id in cat_map:
                mt.unit_price_vnd = resolve_price_on_date(cat_map[mt.catalog_item_id].price_history, d_str, mt.unit_price_vnd)
                n_mat += 1
    return {"labor_updated": n_lab, "material_updated": n_mat}


def is_renovation_site_profile(profile: Dict[str, Any]) -> bool:
    """Kiểm tra hồ sơ công trình có đang ở chế độ Sửa chữa – Cải tạo hay không."""
    pt = str((profile or {}).get("project_type", "") or "").strip().lower()
    return ("sửa chữa" in pt) or ("cải tạo" in pt) or ("sua chua" in pt) or ("cai tao" in pt)


def generate_default_material_catalog(profile: Dict[str, Any], base_date: str = "") -> List[MaterialCatalogItem]:
    """Tạo bộ Danh mục vật tư thi công chuẩn (tự phân nhánh Xây mới nhà phố vs Sửa chữa – Cải tạo)."""
    d0 = str(base_date or "").strip()[:10] or "2026-01-01"
    c_gr = str(profile.get("concrete_grade", "B25") or "B25")
    r_gr = str(profile.get("rebar_grade", "CB400-V") or "CB400-V")
    if is_renovation_site_profile(profile):
        presets = [
            ("VT-01", "Xi măng", "Phần Thô", "Xi măng xây tô & đổ bù PCB40 (50kg)", "PCB40", "bao", 92_000.0),
            ("VT-02", "Cát - Đá", "Phần Thô", "Cát xây tô / Cát vàng trộn bê tông đóng bao", "Cát", "m³", 520_000.0),
            ("VT-03", "Cát - Đá", "Phần Thô", "Đá 1×2 xanh đóng bao (trộn BT thủ công)", "1×2", "m³", 560_000.0),
            ("VT-04", "Gạch xây", "Phần Thô", "Gạch ống 4 lỗ 8×8×18 / Gạch đinh xây ngăn", "8×8×18", "viên", 1_500.0),
            ("VT-05", "Thép xây dựng", "Phần Thô", f"Thép gia cố & cấy dầm/sàn Ø10–Ø16 ({r_gr})", "Ø12", "kg", 16_800.0),
            ("VT-06", "Vật tư cải tạo & gia cố", "Phần Thô", "Keo cấy thép Ramset / Hilti & phụ gia kết nối Sika Latex", "Keo cấy", "tuýp", 420_000.0),
            ("VT-07", "Ván khuôn - Phụ liệu", "Phần Thô", "Ván phủ phim, cây chống & lưới mắt cáo chống nứt tường", "Cốp pha", "m²", 125_000.0),
            ("VT-08", "Phá dỡ & Xà bần", "Phần Thô", "Bao tải dứa, bạt che bụi & vật tư bao che hiện trạng", "Che chắn", "gói", 350_000.0),
            ("VT-09", "Vật tư M&E", "Phần Hoàn Thiện", "Dây điện Cadivi, ống gen luồn dây & CB cải tạo", "Điện", "bộ", 520_000.0),
            ("VT-10", "Vật tư M&E", "Phần Hoàn Thiện", "Ống cấp nước PPR nóng/lạnh & ống thoát uPVC Bình Minh", "Nước", "bộ", 480_000.0),
            ("VT-11", "Vật tư hoàn thiện", "Phần Hoàn Thiện", "Vật liệu chống thấm 2 thành phần & cổ ống SikaGrout", "CT", "m²", 185_000.0),
            ("VT-12", "Vật tư hoàn thiện", "Phần Hoàn Thiện", "Gạch lát nền Porcelain 60×60 & gạch ốp tường WC", "60×60", "m²", 270_000.0),
            ("VT-13", "Vật tư hoàn thiện", "Phần Hoàn Thiện", "Keo dán gạch, keo chà ron chống thấm & nẹp góc", "Keo gạch", "bao", 195_000.0),
            ("VT-14", "Vật tư hoàn thiện", "Phần Hoàn Thiện", "Khung xương Vĩnh Tường & tấm thạch cao chống ẩm", "Trần TC", "m²", 165_000.0),
            ("VT-15", "Vật tư hoàn thiện", "Phần Hoàn Thiện", "Bột trét, sơn lót kháng kiềm & sơn nước nội/ngoại thất", "Sơn", "m²", 98_000.0),
        ]
        return [
            MaterialCatalogItem(
                item_id=iid,
                material_group=grp,
                work_phase=ph,
                material_name=name,
                spec_code=spec,
                unit=unit,
                price_history=[PriceHistoryPoint(effective_date=d0, unit_price_vnd=price, note="Giá khởi điểm cải tạo")],
            )
            for iid, grp, ph, name, spec, unit, price in presets
        ]
    presets = [
        ("VT-01", "Bê tông thương phẩm", "Phần Thô", f"Bê tông tươi {c_gr} (đá 1×2)", c_gr, "m³", 1_450_000.0),
        ("VT-02", "Thép xây dựng", "Phần Thô", f"Thép cây Ø16 {r_gr}", "Ø16", "kg", 16_500.0),
        ("VT-03", "Thép xây dựng", "Phần Thô", f"Thép cây Ø18 {r_gr}", "Ø18", "kg", 16_500.0),
        ("VT-04", "Thép xây dựng", "Phần Thô", f"Thép cây Ø10 {r_gr}", "Ø10", "kg", 16_800.0),
        ("VT-05", "Thép xây dựng", "Phần Thô", "Thép cuộn Ø6/Ø8 CB240-T", "Ø8", "kg", 16_800.0),
        ("VT-06", "Cọc BTCT", "Phần Thô", "Cọc BTCT ép 250×250", "250×250", "md", 260_000.0),
        ("VT-07", "Xi măng", "Phần Thô", "Xi măng xây tô PCB40 (50kg)", "PCB40", "bao", 92_000.0),
        ("VT-08", "Cát - Đá", "Phần Thô", "Cát xây tô / Cát bê tông", "Cát", "m³", 480_000.0),
        ("VT-09", "Cát - Đá", "Phần Thô", "Đá 1×2 xanh", "1×2", "m³", 520_000.0),
        ("VT-10", "Gạch xây", "Phần Thô", "Gạch ống 4 lỗ 8×8×18", "8×8×18", "viên", 1_450.0),
        ("VT-11", "Ván khuôn - Phụ liệu", "Phần Thô", "Ván phủ phim 18mm & phụ liệu cốp pha", "18mm", "m²", 125_000.0),
        ("VT-12", "Vật tư M&E", "Phần Hoàn Thiện", "Dây điện Cadivi & ống nước Bình Minh", "M&E", "bộ", 500_000.0),
        ("VT-13", "Vật tư hoàn thiện", "Phần Hoàn Thiện", "Gạch lát nền Porcelain 60×60 / 80×80", "60×60", "m²", 260_000.0),
        ("VT-14", "Vật tư hoàn thiện", "Phần Hoàn Thiện", "Sơn nước nội/ngoại thất & bột trét", "Sơn", "m²", 95_000.0),
        ("VT-15", "Vật tư hoàn thiện", "Phần Hoàn Thiện", "Vật liệu chống thấm 2 thành phần", "CT", "m²", 180_000.0),
    ]
    return [
        MaterialCatalogItem(
            item_id=iid,
            material_group=grp,
            work_phase=ph,
            material_name=name,
            spec_code=spec,
            unit=unit,
            price_history=[PriceHistoryPoint(effective_date=d0, unit_price_vnd=price, note="Giá khởi điểm")],
        )
        for iid, grp, ph, name, spec, unit, price in presets
    ]


def generate_default_worker_roster(base_date: str = "") -> List[WorkerProfile]:
    """Tạo danh sách nhân công mẫu ban đầu để kỹ sư chỉnh sửa, thêm/bớt tên công nhân thực tế."""
    d0 = str(base_date or "").strip()[:10] or "2026-01-01"
    presets = [
        ("NC-01", "Nguyễn Văn Hùng", "Tổ thợ xây / nề", "Tổ trưởng", "Phần Thô", 650_000.0),
        ("NC-02", "Trần Minh Tuấn", "Tổ cốt thép (sắt)", "Thợ chính", "Phần Thô", 560_000.0),
        ("NC-03", "Lê Văn Sơn", "Tổ cốp pha / giàn giáo", "Thợ chính", "Phần Thô", 560_000.0),
        ("NC-04", "Phạm Quốc Bảo", "Phụ hồ / vệ sinh công trường", "Thợ phụ", "Phần Thô", 420_000.0),
        ("NC-05", "Võ Thành Danh", "Tổ điện nước (M&E)", "Thợ chính", "Phần Hoàn Thiện", 600_000.0),
        ("NC-06", "Đặng Hữu Phước", "Tổ ốp lát / hoàn thiện", "Thợ chính", "Phần Hoàn Thiện", 580_000.0),
    ]
    return [
        WorkerProfile(
            worker_id=wid,
            full_name=name,
            team_name=team,
            worker_role=role,
            work_phase=ph,
            wage_history=[PriceHistoryPoint(effective_date=d0, unit_price_vnd=wage, note="Mức lương khởi điểm")],
        )
        for wid, name, team, role, ph, wage in presets
    ]


def generate_rough_quote_items(
    info: ProjectInfo,
    boq_report: Any,
    profile: Dict[str, Any],
    default_multiplier: float = 1.0,
) -> List[QuoteLineItem]:
    """Tạo bộ hạng mục Báo giá Phần Thô chuẩn nhà thầu (tách Vật tư/Nhân công/Máy + Định mức TT 12/2021)."""
    from core.quote_norms_engine import generate_detailed_new_build_rough_items

    return generate_detailed_new_build_rough_items(info, boq_report, profile, default_multiplier=default_multiplier)


def generate_default_finishing_quote_items(profile: Dict[str, Any]) -> List[QuoteLineItem]:
    """Tạo bộ hạng mục Báo giá Phần Hoàn Thiện đầy đủ (tách Vật tư/Nhân công/Máy + Định mức)."""
    from core.quote_norms_engine import generate_detailed_new_build_finishing_items

    return generate_detailed_new_build_finishing_items(profile)


def compute_quote_totals(sm: SiteManagementData, total_floor_area_m2: float = 0.0) -> Dict[str, Any]:
    """Tính tổng Báo giá đầy đủ (Vật tư / Nhân công / Máy, Điều kiện TC, Chi phí chung, Dự phòng, VAT & Đối chiếu m²)."""
    from core.quote_norms_engine import compute_detailed_quote_breakdown

    return compute_detailed_quote_breakdown(sm, total_floor_area_m2=total_floor_area_m2)


def normalize_rebar_spec_code(spec_code: str, material_name: str = "") -> str:
    """Chuẩn hóa ký hiệu đường kính thép ('16', 'd16', 'phi 16', 'Ø 16' -> 'Ø16') để khớp 100% BOQ Bước 5."""
    for raw in (spec_code, material_name):
        s = str(raw or "").strip()
        if not s:
            continue
        m = re.search(r"(?:Ø|ø|phi|fi|d|D)\s*(\d{1,2})\b", s, flags=re.IGNORECASE)
        if m:
            return f"Ø{int(m.group(1))}"
        if raw == spec_code and re.fullmatch(r"\d{1,2}", s):
            return f"Ø{int(s)}"
    return str(spec_code or "").strip()


def get_min_warranty_months_by_grade(building_grade: str) -> int:
    """Thời hạn bảo hành tối thiểu theo Điều 28 Nghị định 06/2021/NĐ-CP (12 tháng Cấp III/IV; 24 tháng Cấp II trở lên)."""
    g = str(building_grade or "").strip().lower()
    if any(k in g for k in ("đặc biệt", "cấp i", "cấp ii", "cap 1", "cap 2")) and "cấp iii" not in g and "cấp iv" not in g:
        return 24
    return 12


def resolve_effective_site_profile(
    info: ProjectInfo,
    boq_report: Any = None,
) -> Dict[str, Any]:
    """
    Hợp nhất hồ sơ công trình hiệu lực cho phân hệ Quản Lý & Nghiệm Thu tùy theo chế độ:
    - mode == 'standalone': lấy 100% từ bảng thông tin nhập riêng `info.site_management.standalone_info`.
    - mode == 'linked' (hoặc mặc định sau 6 bước): đồng bộ trực tiếp từ Bước 1–6 & BOQ Bước 5.
    """
    sm: SiteManagementData = getattr(info, "site_management", SiteManagementData())
    if sm.mode == "standalone":
        st_i = sm.standalone_info
        story_names = [f"Tầng {k + 1}" for k in range(max(1, int(st_i.num_stories)))]
        story_names.append("Tầng Mái")
        min_warr = get_min_warranty_months_by_grade(st_i.building_grade)
        return {
            "mode": "standalone",
            "mode_label": "Quản lý trực tiếp công trình mới (Nhập riêng)",
            "project_name": st_i.project_name,
            "location": st_i.location,
            "address": st_i.address or st_i.location,
            "client_name": st_i.client_name,
            "client_phone": st_i.client_phone,
            "contractor_name": st_i.contractor_name,
            "site_manager_name": st_i.site_manager_name,
            "supervisor_name": st_i.supervisor_name,
            "design_consultant_name": st_i.design_consultant_name,
            "permit_number": st_i.permit_number,
            "project_type": getattr(info, "project_type", sm.quote_project_type) or sm.quote_project_type or "Xây mới nhà phố",
            "num_stories": int(st_i.num_stories),
            "story_names": story_names,
            "total_floor_area_m2": float(st_i.total_floor_area_m2),
            "building_grade": st_i.building_grade,
            "min_warranty_months": min_warr,
            "foundation_type": st_i.foundation_type,
            "concrete_grade": st_i.concrete_grade,
            "rebar_grade": st_i.rebar_grade,
            "has_basement": bool(st_i.has_basement),
            "has_elevator": bool(st_i.has_elevator),
            "has_transfer_beam": bool(st_i.has_transfer_beam),
            "boq_concrete_m3": float(st_i.est_concrete_m3),
            "boq_rebar_kg": float(st_i.est_rebar_kg),
            "boq_pile_md": 0.0,
            "boq_rebar_by_diam": {},
            "boq_estimated_cost_vnd": 0.0,
        }

    eff_grade = resolve_effective_building_grade(info)
    min_warr = get_min_warranty_months_by_grade(eff_grade)
    story_names = [s.name for s in (info.stories or [])] or [f"Tầng {k + 1}" for k in range(max(1, info.num_stories))]
    if not any("mái" in s.lower() for s in story_names):
        story_names.append("Tầng Mái")
    kpi = getattr(boq_report, "kpi", {}) if boq_report is not None else {}
    rebar_by_d = (getattr(boq_report, "rebar_by_diameter_gross", None) or getattr(boq_report, "rebar_by_diameter_kg", {})) if boq_report is not None else {}
    boq_pile_md = 0.0
    if boq_report is not None:
        for _ew in (getattr(boq_report, "earthwork_items", None) or []):
            if str(getattr(_ew, "unit", "") or "").strip().lower() == "md":
                boq_pile_md += float(getattr(_ew, "gross_qty", getattr(_ew, "net_qty", 0.0)) or 0.0)
    est_cost = float(kpi.get("estimated_rough_cost_vnd", 0.0) or 0.0)
    if est_cost <= 0.0 and float(info.total_floor_area_m2 or 0.0) > 0.0:
        est_cost = round(float(info.total_floor_area_m2) * 3_800_000.0, -5)
    st_sup = sm.standalone_info
    return {
        "mode": "linked",
        "mode_label": "Quản lý công trình đồng bộ sau 6 bước thiết kế",
        "project_name": info.project_name,
        "location": info.location,
        "address": getattr(info, "address", "") or st_sup.address or info.location,
        "client_name": info.client_name,
        "client_phone": getattr(info, "client_phone", "") or st_sup.client_phone,
        "contractor_name": getattr(info, "contractor_name", "") or st_sup.contractor_name or "CÔNG TY TNHH THIẾT KẾ VÀ THI CÔNG XÂY DỰNG NGUYỄN GIA",
        "site_manager_name": info.engineer_name or st_sup.site_manager_name or "KS. Nguyễn Quang Minh",
        "supervisor_name": getattr(info, "supervisor_name", "") or st_sup.supervisor_name,
        "design_consultant_name": getattr(info, "design_unit", "") or st_sup.design_consultant_name or "CÔNG TY TNHH THIẾT KẾ VÀ THI CÔNG XÂY DỰNG NGUYỄN GIA",
        "permit_number": getattr(info, "permit_number", "") or st_sup.permit_number,
        "project_type": getattr(info, "project_type", sm.quote_project_type) or "Xây mới nhà phố",
        "num_stories": int(info.num_stories),
        "story_names": story_names,
        "total_floor_area_m2": float(info.total_floor_area_m2),
        "building_grade": eff_grade,
        "min_warranty_months": min_warr,
        "foundation_type": str(info.soil.foundation_type),
        "concrete_grade": str(info.materials.concrete_grade),
        "rebar_grade": str(info.materials.main_rebar_grade),
        "has_basement": bool(getattr(getattr(info, "basement", None), "enabled", False)),
        "has_elevator": bool(getattr(getattr(info, "elevator", None), "enabled", False)),
        "has_transfer_beam": bool(getattr(info, "planted_columns", None)),
        "boq_concrete_m3": float(kpi.get("total_concrete_gross_m3", 0.0) or 0.0),
        "boq_rebar_kg": float(kpi.get("total_rebar_gross_kg", 0.0) or 0.0),
        "boq_pile_md": round(boq_pile_md, 1),
        "boq_rebar_by_diam": dict(rebar_by_d or {}),
        "boq_estimated_cost_vnd": est_cost,
    }


def generate_default_acceptance_records(profile: Dict[str, Any]) -> List[AcceptanceRecord]:
    """Tự động sinh trọn bộ Danh mục Biên bản Nghiệm thu công trình nhà dân dụng chuẩn hiện hành."""
    recs: List[AcceptanceRecord] = []
    seq = 1

    def _add(cat: str, stage: str, title: str, loc: str, std: str, criteria: str, att: str = "") -> None:
        nonlocal seq
        prefix = {
            "Vật liệu đầu vào": "NT-VL",
            "Nghiệm thu công việc xây dựng": "NT-CV",
            "Nghiệm thu giai đoạn": "NT-GD",
            "Nghiệm thu hoàn thành": "NT-HT",
        }.get(cat, "NT")
        recs.append(
            AcceptanceRecord(
                record_no=f"{prefix}-{seq:02d}",
                category=cat,
                stage=stage,
                title=title,
                location_zone=loc,
                standard_ref=std,
                check_criteria=criteria,
                attachments_note=att or "Bản vẽ thiết kế, Nhật ký thi công, CO/CQ & phiếu thí nghiệm (nếu có).",
            )
        )
        seq += 1

    if is_renovation_site_profile(profile):
        _add(
            "Vật liệu đầu vào",
            "Chuẩn bị & Vật liệu",
            f"Nghiệm thu vật tư xây tô, thép gia cố ({profile['rebar_grade']}) & keo cấy thép/phụ gia kết nối",
            "Kho bãi công trường",
            "NĐ 06/2021/NĐ-CP Điều 21; TCVN 1651-2:2018; TCVN 1450:2009",
            "Đúng chủng loại, xuất xứ, hạn sử dụng hóa chất cấy thép/chống thấm, có CO/CQ & xác nhận Chủ đầu tư.",
        )
        _add(
            "Vật liệu đầu vào",
            "Chuẩn bị & Vật liệu",
            "Nghiệm thu vật tư M&E (dây điện, ống cấp thoát nước) & vật liệu hoàn thiện (gạch, sơn, trần thạch cao)",
            "Kho bãi công trường",
            "NĐ 06/2021/NĐ-CP; TCVN 9377-2:2012; QCVN 12:2014",
            "Đúng mã vật tư, mẫu mã, quy cách đã chốt tại Phụ lục Hợp đồng cải tạo.",
        )
        _add(
            "Nghiệm thu công việc xây dựng",
            "Phá dỡ & Hiện trạng",
            "Biên bản khảo sát hiện trạng kết cấu, che chắn bảo vệ khu vực giữ lại & biện pháp an toàn phá dỡ",
            "Toàn khu vực cải tạo",
            "NĐ 06/2021/NĐ-CP; QCVN 18:2021/BXD",
            "Ghi nhận nứt/thấm hiện hữu (kèm ảnh chụp), ngắt điện nước khu vực tháo dỡ, che chắn chống bụi & chống đỡ an toàn.",
        )
        _add(
            "Nghiệm thu công việc xây dựng",
            "Phá dỡ & Hiện trạng",
            "Nghiệm thu hoàn thành công tác đục phá, tháo dỡ & thu gom vận chuyển xà bần sạch sẽ",
            "Toàn khu vực cải tạo",
            "NĐ 06/2021/NĐ-CP; TCVN 4055:2012",
            "Phá dỡ đúng ranh thiết kế, không xâm hại kết cấu chịu lực giữ lại (cột/dầm chính), mặt bằng sạch sẵn sàng thi công.",
        )
        _add(
            "Nghiệm thu công việc xây dựng",
            "Gia cố & Kết cấu cải tạo",
            f"Nghiệm thu khoan cấy thép, lắp đặt cốt thép gia cố & đổ bù bê tông ({profile['concrete_grade']})",
            "Khu vực cải tạo kết cấu",
            "TCVN 4453:1995; TCVN 5574:2018",
            "Vệ sinh lỗ khoan đúng quy trình, đúng chiều sâu neo keo cấy thép, xử lý hồ dầu/Sika Latex mạch ngừng bê tông cũ–mới.",
        )
        _add(
            "Nghiệm thu công việc xây dựng",
            "Hoàn thiện & M&E",
            "Nghiệm thu xây tường ngăn mới, lanh tô, đóng lưới chống nứt tiếp giáp tường cũ–mới & tô trát phẳng",
            "Toàn khu vực cải tạo",
            "TCVN 4085:2011; TCVN 9377-2:2012",
            "Cấy râu thép liên kết vào tường/cột cũ, đóng lưới mắt cáo đầy đủ vị trí tiếp giáp & đường cắt ống M&E, bề mặt thẳng phẳng.",
        )
        _add(
            "Nghiệm thu công việc xây dựng",
            "Hoàn thiện & M&E",
            "Nghiệm thu cải tạo hệ thống Điện – Cấp thoát nước âm tường/sàn & thử áp lực đường ống",
            "WC, Bếp & các tầng cải tạo",
            "TCVN 4519:1988; TCVN 9206:2012; QCVN 12:2014",
            "Thử áp ống cấp nước ≥ 6 bar trong 2h không tụt áp, kiểm tra độ dốc ống thoát nước, đo thông mạch & tiếp địa an toàn.",
        )
        _add(
            "Nghiệm thu công việc xây dựng",
            "Hoàn thiện & M&E",
            "Nghiệm thu xử lý chống thấm sàn WC, ban công, sân thượng cải tạo & ngâm thử nước 24–48 giờ",
            "WC, Ban công, Mái",
            "TCVN 9377-2:2012; NĐ 06/2021/NĐ-CP",
            "Bóc sạch lớp vữa cũ yếu, bo chân tường, quét chống thấm đủ lớp định mức, ngâm nước ≥ 24h không thấm trần dưới.",
        )
        _add(
            "Nghiệm thu công việc xây dựng",
            "Hoàn thiện & M&E",
            "Nghiệm thu công tác ốp lát gạch, đóng trần thạch cao, sơn nước & lắp đặt thiết bị hoàn thiện",
            "Toàn khu vực cải tạo",
            "TCVN 9377-1,2,3:2012",
            "Mặt lát phẳng, không bộp rỗng, mạch ron đều, trần thạch cao phẳng mối nối, sơn đều màu & thiết bị vận hành ổn định.",
        )
        _add(
            "Nghiệm thu hoàn thành",
            "Bàn giao & Bảo hành",
            "Nghiệm thu hoàn thành công trình Sửa chữa – Cải tạo bàn giao đưa vào sử dụng",
            "Toàn công trình",
            "NĐ 06/2021/NĐ-CP Điều 23 & 28; TT 34/2026/TT-BXD",
            f"Hoàn tất đầy đủ các hạng mục theo Phụ lục Báo giá & Phát sinh đã duyệt, vệ sinh công nghiệp và kích hoạt bảo hành {profile['min_warranty_months']} tháng.",
            att="Nhật ký thi công cải tạo, Biên bản nghiệm thu các công tác khuất (M&E, chống thấm), ảnh hoàn công & Phiếu bảo hành.",
        )
        return recs

    _add(
        "Vật liệu đầu vào",
        "Chuẩn bị & Vật liệu",
        f"Nghiệm thu cốt thép xây dựng ({profile['rebar_grade']}) nhập công trường",
        "Kho bãi công trường",
        "NĐ 06/2021/NĐ-CP Điều 21; TCVN 1651-2:2018",
        "Đúng chủng loại, đường kính, mác thép, không rỉ bong vảy, có CO/CQ & kết quả thí nghiệm kéo uốn LAS-XD.",
    )
    _add(
        "Vật liệu đầu vào",
        "Chuẩn bị & Vật liệu",
        f"Nghiệm thu bê tông thương phẩm ({profile['concrete_grade']}) / vật liệu trộn bê tông (xi măng, cát, đá)",
        "Toàn công trình",
        "NĐ 06/2021/NĐ-CP; TCVN 4453:1995; TCVN 9340:2012",
        "Đúng cấp độ bền thiết kế, cấp phối được duyệt, độ sụt đạt yêu cầu, lấy tổ mẫu nén R7/R28 đúng tần suất.",
    )
    _add(
        "Vật liệu đầu vào",
        "Chuẩn bị & Vật liệu",
        "Nghiệm thu gạch xây, vật liệu chống thấm và vật tư M&E đầu vào",
        "Kho bãi công trường",
        "NĐ 06/2021/NĐ-CP; TCVN 1450:2009; TCVN 9377-2:2012",
        "Đúng quy cách, cường độ, xuất xứ, hóa đơn & chứng chỉ chất lượng theo phụ lục hợp đồng.",
    )

    _add(
        "Nghiệm thu công việc xây dựng",
        "Phần Móng & Ngầm",
        "Nghiệm thu định vị tim trục, mốc cao độ ±0.000 và ranh giới xây dựng",
        "Toàn mặt bằng",
        "NĐ 06/2021/NĐ-CP; TCVN 9398:2012",
        "Sai số định vị tim trục & ranh đất khớp GPXD và bản vẽ mặt bằng móng.",
    )
    if "cọc" in str(profile.get("foundation_type", "")).lower():
        _add(
            "Nghiệm thu công việc xây dựng",
            "Phần Móng & Ngầm",
            "Nghiệm thu vật liệu cọc BTCT, ép thử cọc & ép cọc đại trà",
            "Mặt bằng cọc",
            "TCVN 9394:2012; TCVN 10304:2025",
            "Đủ lực ép thiết kế P_min..P_max, chiều sâu hạ cọc, độ thẳng đứng và sai lệch vị trí tim cọc trong giới hạn.",
        )
    _add(
        "Nghiệm thu công việc xây dựng",
        "Phần Móng & Ngầm",
        f"Nghiệm thu hố đào móng, cao độ đáy móng & lớp bê tông lót ({profile['foundation_type']})",
        "Phần Móng",
        "TCVN 4447:2012; TCVN 9362:2012",
        "Đúng kích thước hố móng, cao độ đáy, nền đất tự nhiên sạch bùn nước, lớp lót B10 dày 100mm phẳng.",
    )
    _add(
        "Nghiệm thu công việc xây dựng",
        "Phần Móng & Ngầm",
        f"Nghiệm thu cốt thép, ván khuôn & đổ bê tông {profile['foundation_type']}, cổ móng và giằng móng/đà kiềng",
        "Phần Móng",
        "TCVN 4453:1995; TCVN 5574:2018",
        "Đúng đường kính, khoảng cách, chiều dài nối/neo thép, kê con kê lớp bảo vệ 50mm, độ kín khít cốp pha.",
    )
    if profile.get("has_basement"):
        _add(
            "Nghiệm thu công việc xây dựng",
            "Phần Móng & Ngầm",
            "Nghiệm thu cốt thép, ván khuôn, băng cản nước PVC Waterstop & đổ BT chống thấm Vách/Đáy Tầng hầm",
            "Tầng hầm / Bán hầm",
            "TCVN 4453:1995; TCVN 5574:2018",
            "Lắp đúng băng cản nước tại mạch ngừng chân vách, cố định chống phình cốp pha, đầm kỹ BT chống thấm W8.",
        )
    if profile.get("has_elevator"):
        _add(
            "Nghiệm thu công việc xây dựng",
            "Phần Móng & Ngầm",
            "Nghiệm thu cốt thép, chống thấm & đổ bê tông Hố pit thang máy",
            "Hố pit thang máy",
            "TCVN 4453:1995; TCVN 6396",
            "Đúng kích thước lọt lòng & chiều sâu hố pit, kiểm tra chống thấm vách/đáy hố pit.",
        )
    _add(
        "Nghiệm thu giai đoạn",
        "Phần Móng & Ngầm",
        "Nghiệm thu hoàn thành giai đoạn thi công Phần Móng & Công trình ngầm",
        "Cốt móng → ±0.000",
        "NĐ 06/2021/NĐ-CP Điều 22; TT 10/2021/TT-BXD",
        "Đủ biên bản công việc phần ngầm, kết quả nén mẫu bê tông móng đạt mác thiết kế, đủ điều kiện thi công phần thân.",
    )

    n_st = max(1, int(profile.get("num_stories", 4)))
    for s_idx in range(n_st):
        st_lbl = f"Tầng {s_idx + 1}"
        _add(
            "Nghiệm thu công việc xây dựng",
            "Phần Thân BTCT",
            f"Nghiệm thu cốt thép, ván khuôn & đổ bê tông Cột – Cầu thang {st_lbl}",
            st_lbl,
            "TCVN 4453:1995; TCVN 5574:2018",
            "Kiểm tra độ thẳng đứng cốp pha cột (lệch ≤ 5mm), nối chồng thép đúng vùng, vệ sinh chân cột trước khi đổ.",
        )
        extra_tb = " (có Dầm chuyển & Cột cấy)" if (profile.get("has_transfer_beam") and s_idx == 0) else ""
        _add(
            "Nghiệm thu công việc xây dựng",
            "Phần Thân BTCT",
            f"Nghiệm thu ván khuôn, cốt thép & đổ bê tông Dầm – Sàn {st_lbl}{extra_tb}",
            st_lbl,
            "TCVN 4453:1995; TCVN 5574:2018",
            "Kiểm tra hệ cây chống giàn giáo, cao độ đáy dầm/sàn, thép mũ gối, con kê, ống chờ M&E xuyên sàn.",
        )
    _add(
        "Nghiệm thu giai đoạn",
        "Phần Thân BTCT",
        "Nghiệm thu hoàn thành giai đoạn Phần Khung kết cấu thô (Cất nóc)",
        f"Tầng 1 → Tầng Mái ({n_st} tầng)",
        "NĐ 06/2021/NĐ-CP Điều 22; TCVN 4453:1995",
        "Toàn bộ khung BTCT, cầu thang, sàn mái đạt kích thước hình học & cường độ nén mẫu R28 ≥ yêu cầu thiết kế.",
    )

    _add(
        "Nghiệm thu công việc xây dựng",
        "Hoàn thiện & M&E",
        "Nghiệm thu công tác xây tường bao, tường ngăn, lanh tô & tô trát tường",
        "Toàn công trình",
        "TCVN 4085:2011; TCVN 9377-2:2012",
        "Kiểm tra mạch vữa no, độ thẳng đứng/phẳng mặt tường, đóng lưới chống nứt vị trí tiếp giáp cột-tường & đường ống.",
    )
    _add(
        "Nghiệm thu công việc xây dựng",
        "Hoàn thiện & M&E",
        "Nghiệm thu hệ thống Điện – Cấp thoát nước âm tường/sàn & Thử áp lực đường ống",
        "Toàn công trình",
        "TCVN 4519:1988; TCVN 9206:2012; QCVN 12:2014",
        "Thử áp đường ống cấp nước (≥ 6 bar trong 2h không tụt áp), thử thông thoát nước, đo thông mạch & cách điện dây dẫn.",
    )
    _add(
        "Nghiệm thu công việc xây dựng",
        "Hoàn thiện & M&E",
        "Nghiệm thu chống thấm sàn WC, ban công, sân thượng & ngâm thử nước 24–48 giờ",
        "WC, Ban công, Mái",
        "TCVN 9377-2:2012; NĐ 06/2021/NĐ-CP",
        "Ngâm thử nước liên tục ≥ 24h không thấm dột trần dưới, cổ ống thoát sàn xử lý thanh trương nở & vữa không co ngót.",
    )
    _add(
        "Nghiệm thu công việc xây dựng",
        "Hoàn thiện & M&E",
        "Nghiệm thu công tác ốp lát gạch, đóng trần thạch cao, sơn nước & lắp đặt cửa/thiết bị",
        "Toàn công trình",
        "TCVN 9377-1,2,3:2012",
        "Độ phẳng bề mặt, mạch ron đều, không bộp rỗng, màu sơn đồng nhất, thiết bị điện nước vận hành ổn định.",
    )
    _add(
        "Nghiệm thu hoàn thành",
        "Bàn giao & Bảo hành",
        "Nghiệm thu hoàn thành hạng mục công trình, công trình xây dựng đưa vào sử dụng",
        "Toàn công trình",
        "NĐ 06/2021/NĐ-CP Điều 23 & 28; NĐ 35/2023/NĐ-CP; TT 34/2026/TT-BXD",
        f"Công trình thi công đúng thiết kế & GPXD, đủ hồ sơ hoàn công, kích hoạt thời hạn bảo hành tối thiểu {profile['min_warranty_months']} tháng.",
        att="Trọn bộ Nhật ký thi công, Biên bản nghiệm thu, Kết quả thí nghiệm LAS-XD, Bản vẽ hoàn công & Phiếu bảo hành.",
    )
    return recs


def generate_default_payment_milestones(
    profile: Dict[str, Any],
    contract_value_vnd: float,
    advance_pct: float = 15.0,
    retention_pct: float = 5.0,
) -> List[PaymentMilestone]:
    """Tạo lịch thanh toán tiêu chuẩn theo mốc nghiệm thu cho nhà phố dân dụng (TT 02/2023/TT-BXD)."""
    val = max(0.0, float(contract_value_vnd or 0.0))
    adv = max(0.0, min(30.0, float(advance_pct or 15.0)))
    ret = max(0.0, min(10.0, float(retention_pct or 5.0)))
    rem = max(0.0, 100.0 - adv - ret)
    p_m = round(rem * 0.22, 1)
    p_tho = round(rem * 0.38, 1)
    p_ht = round(rem * 0.25, 1)
    p_bg = round(max(0.0, rem - p_m - p_tho - p_ht), 1)
    if is_renovation_site_profile(profile):
        p_pd = round(rem * 0.25, 1)
        p_xt = round(rem * 0.30, 1)
        p_ct = round(rem * 0.25, 1)
        p_bg_r = round(max(0.0, rem - p_pd - p_xt - p_ct), 1)
        rows = [
            ("Đợt 1", "Tạm ứng ký hợp đồng Sửa chữa – Cải tạo", "Hợp đồng & Biên bản bàn giao mặt bằng", adv),
            ("Đợt 2", "Hoàn thành Phá dỡ, dọn xà bần & Gia cố kết cấu", "Nghiệm thu Phá dỡ & Gia cố cải tạo", p_pd),
            ("Đợt 3", "Hoàn thành Xây tô cải tạo, cán nền & đi âm M&E", "Nghiệm thu Xây tô & Thử áp M&E", p_xt),
            ("Đợt 4", "Hoàn thành Chống thấm (ngâm thử nước), Ốp lát & Trần thạch cao", "Nghiệm thu Chống thấm & Ốp lát", p_ct),
            ("Đợt 5", "Nghiệm thu hoàn thành & Bàn giao công trình cải tạo", "Biên bản Nghiệm thu hoàn thành đưa vào sử dụng", p_bg_r),
            ("Đợt 6", f"Quyết toán tiền giữ lại bảo hành ({profile['min_warranty_months']} tháng)", "Biên bản hết hạn bảo hành cải tạo", ret),
        ]
    else:
        rows = [
            ("Đợt 1", "Tạm ứng ký hợp đồng thi công", "Hợp đồng thi công đã ký", adv),
            ("Đợt 2", "Hoàn thành Phần Móng & Công trình ngầm", "Nghiệm thu giai đoạn Phần Móng", p_m),
            ("Đợt 3", f"Hoàn thành đổ bê tông khung thô ({profile['num_stories']} tầng + Mái)", "Nghiệm thu giai đoạn Phần Thân BTCT", p_tho),
            ("Đợt 4", "Hoàn thành xây tô, chống thấm & đi âm M&E", "Nghiệm thu xây tô, chống thấm & M&E", p_ht),
            ("Đợt 5", "Nghiệm thu hoàn thành & Bàn giao công trình", "Biên bản Nghiệm thu hoàn thành đưa vào sử dụng", p_bg),
            ("Đợt 6", f"Quyết toán tiền giữ lại bảo hành ({profile['min_warranty_months']} tháng)", "Biên bản hết hạn bảo hành (Điều 28 NĐ 06/2021)", ret),
        ]
    return [
        PaymentMilestone(
            stage_no=s_no,
            milestone_name=m_name,
            linked_acceptance=acc_ref,
            pct_contract=pct,
            amount_due_vnd=round(val * pct / 100.0, 0),
        )
        for s_no, m_name, acc_ref, pct in rows
        if pct > 0.0
    ]


def evaluate_concrete_sample_status(sample: ConcreteTestSample) -> str:
    """Đánh giá nhanh cường độ mẫu nén bê tông R7/R28 theo TCVN 5574:2018 & TCVN 3118:2022."""
    r28_req = CONCRETE_CUBE_R28_MPA.get(str(sample.concrete_grade or "B25").upper(), 32.1)
    if sample.r28_mpa > 0.0:
        return "Đạt" if sample.r28_mpa >= r28_req - 1e-6 else "Không đạt"
    if sample.r7_mpa > 0.0:
        return "Đạt R7 (chờ R28)" if sample.r7_mpa >= 0.70 * r28_req else "Cảnh báo R7 thấp"
    return "Chờ kết quả"


def summarize_site_management(
    info: ProjectInfo,
    boq_report: Any = None,
) -> Dict[str, Any]:
    """Tổng hợp toàn bộ KPI công trường: Nhật ký, Nhân công, Vật tư vs BOQ, Nghiệm thu & Hợp đồng/Dòng tiền."""
    sm: SiteManagementData = getattr(info, "site_management", SiteManagementData())
    profile = resolve_effective_site_profile(info, boq_report=boq_report)

    total_diary_days = len(sm.diary_entries)
    total_man_days = 0.0
    total_labor_cost_vnd = 0.0
    labor_by_team: Dict[str, Dict[str, float]] = defaultdict(lambda: {"man_days": 0.0, "cost_vnd": 0.0})

    total_material_cost_vnd = 0.0
    material_by_group: Dict[str, Dict[str, Any]] = {}
    actual_concrete_m3 = 0.0
    actual_rebar_kg = 0.0
    actual_pile_md = 0.0
    actual_rebar_by_diam: Dict[str, float] = defaultdict(float)

    for entry in sm.diary_entries:
        for lb in entry.labor_entries:
            md = lb.man_days
            cost = lb.total_cost_vnd
            total_man_days += md
            total_labor_cost_vnd += cost
            labor_by_team[lb.team_name]["man_days"] += md
            labor_by_team[lb.team_name]["cost_vnd"] += cost

        for mt in entry.material_entries:
            if "từ chối" in str(mt.qc_status).lower():
                continue
            qty = max(0.0, float(mt.quantity))
            cost = mt.total_cost_vnd
            total_material_cost_vnd += cost
            gk = f"{mt.material_group} ({mt.unit})"
            if gk not in material_by_group:
                material_by_group[gk] = {"group": mt.material_group, "unit": mt.unit, "qty": 0.0, "cost_vnd": 0.0}
            material_by_group[gk]["qty"] += qty
            material_by_group[gk]["cost_vnd"] += cost

            grp_low = str(mt.material_group).lower()
            unit_low = str(mt.unit).lower()
            if "bê tông" in grp_low and "m" in unit_low:
                actual_concrete_m3 += qty
            elif "cọc" in grp_low and "md" in unit_low:
                actual_pile_md += qty
            elif "thép" in grp_low:
                kg_val = qty * 1000.0 if ("tấn" in unit_low or "tan" in unit_low) else qty
                actual_rebar_kg += kg_val
                sp = normalize_rebar_spec_code(mt.spec_code, mt.material_name)
                if sp.startswith("Ø"):
                    actual_rebar_by_diam[sp] += kg_val

    boq_conc = float(profile.get("boq_concrete_m3", 0.0) or 0.0)
    boq_reb = float(profile.get("boq_rebar_kg", 0.0) or 0.0)
    boq_pile = float(profile.get("boq_pile_md", 0.0) or 0.0)
    boq_compare_rows: List[Dict[str, Any]] = []
    if boq_pile > 0.0 or actual_pile_md > 0.0:
        pct_p = round((actual_pile_md / boq_pile * 100.0), 1) if boq_pile > 0.0 else 0.0
        boq_compare_rows.append(
            {
                "Hạng mục vật tư": "Cọc BTCT đúc sẵn (tổng chiều dài ép)",
                "Đơn vị": "md",
                "Dự toán / BOQ": round(boq_pile, 1),
                "Thực nhập lũy kế": round(actual_pile_md, 1),
                "Còn lại / Chênh lệch": round(boq_pile - actual_pile_md, 1),
                "Tỷ lệ thực nhập (%)": pct_p,
                "Cảnh báo": "⚠️ Vượt BOQ > 5%" if (boq_pile > 0 and pct_p > 105.0) else ("✅ Trong dự toán" if boq_pile > 0 else "— Chưa nhập BOQ"),
            }
        )
    if boq_conc > 0.0 or actual_concrete_m3 > 0.0:
        pct_c = round((actual_concrete_m3 / boq_conc * 100.0), 1) if boq_conc > 0.0 else 0.0
        boq_compare_rows.append(
            {
                "Hạng mục vật tư": f"Bê tông thương phẩm ({profile['concrete_grade']})",
                "Đơn vị": "m³",
                "Dự toán / BOQ": round(boq_conc, 2),
                "Thực nhập lũy kế": round(actual_concrete_m3, 2),
                "Còn lại / Chênh lệch": round(boq_conc - actual_concrete_m3, 2),
                "Tỷ lệ thực nhập (%)": pct_c,
                "Cảnh báo": "⚠️ Vượt BOQ > 5%" if (boq_conc > 0 and pct_c > 105.0) else ("✅ Trong dự toán" if boq_conc > 0 else "— Chưa nhập BOQ"),
            }
        )
    if boq_reb > 0.0 or actual_rebar_kg > 0.0:
        pct_r = round((actual_rebar_kg / boq_reb * 100.0), 1) if boq_reb > 0.0 else 0.0
        boq_compare_rows.append(
            {
                "Hạng mục vật tư": f"Tổng cốt thép xây dựng ({profile['rebar_grade']})",
                "Đơn vị": "kg",
                "Dự toán / BOQ": round(boq_reb, 1),
                "Thực nhập lũy kế": round(actual_rebar_kg, 1),
                "Còn lại / Chênh lệch": round(boq_reb - actual_rebar_kg, 1),
                "Tỷ lệ thực nhập (%)": pct_r,
                "Cảnh báo": "⚠️ Vượt BOQ > 5%" if (boq_reb > 0 and pct_r > 105.0) else ("✅ Trong dự toán" if boq_reb > 0 else "— Chưa nhập BOQ"),
            }
        )
    for d_key, boq_kg in sorted((profile.get("boq_rebar_by_diam") or {}).items()):
        act_kg = float(actual_rebar_by_diam.get(d_key, 0.0))
        if boq_kg > 0.0 or act_kg > 0.0:
            pct_d = round(act_kg / boq_kg * 100.0, 1) if boq_kg > 0.0 else 0.0
            boq_compare_rows.append(
                {
                    "Hạng mục vật tư": f"  └─ Cốt thép {d_key}",
                    "Đơn vị": "kg",
                    "Dự toán / BOQ": round(float(boq_kg), 1),
                    "Thực nhập lũy kế": round(act_kg, 1),
                    "Còn lại / Chênh lệch": round(float(boq_kg) - act_kg, 1),
                    "Tỷ lệ thực nhập (%)": pct_d,
                    "Cảnh báo": "⚠️ Vượt BOQ > 5%" if (boq_kg > 0 and pct_d > 105.0) else "✅ Bình thường",
                }
            )

    n_acc_tot = len(sm.acceptance_records)
    n_acc_pass = sum(1 for a in sm.acceptance_records if a.status == "Đạt")
    n_acc_fail = sum(1 for a in sm.acceptance_records if "không đạt" in str(a.status).lower())
    acc_pct = round(n_acc_pass / max(n_acc_tot, 1) * 100.0, 1) if n_acc_tot > 0 else 0.0

    orig_val = float(sm.contract.original_value_vnd or 0.0)
    approved_add_vnd = sum(a.signed_amount_vnd for a in sm.addenda if a.status == "Đã duyệt")
    revised_contract_vnd = max(0.0, orig_val + approved_add_vnd)
    total_paid_in_vnd = sum(float(m.amount_paid_vnd or 0.0) for m in sm.payment_milestones)
    total_due_vnd = sum(float(m.amount_due_vnd or 0.0) for m in sm.payment_milestones)
    receivable_vnd = max(0.0, revised_contract_vnd - total_paid_in_vnd)
    total_subcontract_cost_vnd = sum(max(0.0, float(s.amount_vnd or 0.0)) for s in (sm.subcontract_expenses or []))
    unpaid_mat_vnd = sum(
        mt.total_cost_vnd
        for e in sm.diary_entries
        for mt in e.material_entries
        if "từ chối" not in str(mt.qc_status).lower() and "công nợ" in str(mt.payment_status).lower()
    )
    unpaid_sub_vnd = sum(
        max(0.0, float(s.amount_vnd or 0.0))
        for s in (sm.subcontract_expenses or [])
        if "công nợ" in str(s.payment_status).lower()
    )
    unpaid_vendor_vnd = round(unpaid_mat_vnd + unpaid_sub_vnd, 0)

    actual_rough_spend_vnd = 0.0
    actual_finish_spend_vnd = 0.0
    for e in sm.diary_entries:
        for lb in e.labor_entries:
            if getattr(lb, "work_phase", "Phần Thô") == "Phần Hoàn Thiện":
                actual_finish_spend_vnd += lb.total_cost_vnd
            else:
                actual_rough_spend_vnd += lb.total_cost_vnd
        for mt in e.material_entries:
            if "từ chối" in str(mt.qc_status).lower():
                continue
            if getattr(mt, "work_phase", "Phần Thô") == "Phần Hoàn Thiện":
                actual_finish_spend_vnd += mt.total_cost_vnd
            else:
                actual_rough_spend_vnd += mt.total_cost_vnd
    for sub in (sm.subcontract_expenses or []):
        amt = max(0.0, float(sub.amount_vnd or 0.0))
        if sub.work_phase == "Phần Hoàn Thiện":
            actual_finish_spend_vnd += amt
        else:
            actual_rough_spend_vnd += amt

    quote_totals = compute_quote_totals(sm, total_floor_area_m2=float(profile.get("total_floor_area_m2", 0.0) or 0.0))

    total_site_spend_vnd = total_labor_cost_vnd + total_material_cost_vnd + total_subcontract_cost_vnd
    total_cash_paid_out_vnd = max(0.0, total_site_spend_vnd - unpaid_vendor_vnd)
    net_cashflow_vnd = total_paid_in_vnd - total_site_spend_vnd
    cash_balance_real_vnd = total_paid_in_vnd - total_cash_paid_out_vnd
    est_margin_pct = round((revised_contract_vnd - total_site_spend_vnd) / max(revised_contract_vnd, 1.0) * 100.0, 1) if revised_contract_vnd > 0 else 0.0
    latest_progress = max((float(e.progress_pct or 0.0) for e in sm.diary_entries), default=0.0)

    return {
        "profile": profile,
        "total_diary_days": total_diary_days,
        "latest_progress_pct": latest_progress,
        "total_man_days": round(total_man_days, 2),
        "total_labor_cost_vnd": round(total_labor_cost_vnd, 0),
        "labor_by_team": [
            {"Tổ đội": k, "Tổng công (công)": round(v["man_days"], 2), "Thành tiền (VNĐ)": round(v["cost_vnd"], 0)}
            for k, v in sorted(labor_by_team.items())
        ],
        "total_material_cost_vnd": round(total_material_cost_vnd, 0),
        "total_subcontract_cost_vnd": round(total_subcontract_cost_vnd, 0),
        "unpaid_vendor_vnd": unpaid_vendor_vnd,
        "actual_rough_spend_vnd": round(actual_rough_spend_vnd, 0),
        "actual_finish_spend_vnd": round(actual_finish_spend_vnd, 0),
        "quote_totals": quote_totals,
        "material_by_group": list(material_by_group.values()),
        "actual_concrete_m3": round(actual_concrete_m3, 2),
        "actual_rebar_kg": round(actual_rebar_kg, 1),
        "actual_pile_md": round(actual_pile_md, 1),
        "boq_compare_rows": boq_compare_rows,
        "acceptance_total": n_acc_tot,
        "acceptance_passed": n_acc_pass,
        "acceptance_failed": n_acc_fail,
        "acceptance_pct": acc_pct,
        "original_contract_vnd": round(orig_val, 0),
        "approved_addenda_vnd": round(approved_add_vnd, 0),
        "revised_contract_vnd": round(revised_contract_vnd, 0),
        "total_due_vnd": round(total_due_vnd, 0),
        "total_paid_in_vnd": round(total_paid_in_vnd, 0),
        "receivable_vnd": round(receivable_vnd, 0),
        "total_site_spend_vnd": round(total_site_spend_vnd, 0),
        "total_cash_paid_out_vnd": round(total_cash_paid_out_vnd, 0),
        "net_cashflow_vnd": round(net_cashflow_vnd, 0),
        "cash_balance_real_vnd": round(cash_balance_real_vnd, 0),
        "est_margin_pct": est_margin_pct,
        "warranty_ok": int(sm.contract.warranty_months) >= int(profile["min_warranty_months"]),
    }
