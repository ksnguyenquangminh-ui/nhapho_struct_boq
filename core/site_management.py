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
    PaymentMilestone,
    SiteManagementData,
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
    rebar_by_d = getattr(boq_report, "rebar_by_diameter_gross", {}) if boq_report is not None else {}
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
        "address": st_sup.address or info.location,
        "client_name": info.client_name,
        "client_phone": st_sup.client_phone,
        "contractor_name": st_sup.contractor_name or "CÔNG TY TNHH THIẾT KẾ VÀ THI CÔNG XÂY DỰNG NGUYỄN GIA",
        "site_manager_name": info.engineer_name or st_sup.site_manager_name or "KS. Nguyễn Quang Minh",
        "supervisor_name": st_sup.supervisor_name,
        "design_consultant_name": st_sup.design_consultant_name or "CÔNG TY TNHH THIẾT KẾ VÀ THI CÔNG XÂY DỰNG NGUYỄN GIA",
        "permit_number": st_sup.permit_number,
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
    total_site_spend_vnd = total_labor_cost_vnd + total_material_cost_vnd
    net_cashflow_vnd = total_paid_in_vnd - total_site_spend_vnd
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
        "net_cashflow_vnd": round(net_cashflow_vnd, 0),
        "est_margin_pct": est_margin_pct,
        "warranty_ok": int(sm.contract.warranty_months) >= int(profile["min_warranty_months"]),
    }
