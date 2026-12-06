"""Mô hình dữ liệu cho phân hệ Quản Lý & Nghiệm Thu Công trình (Báo giá, Danh mục có lịch sử giá theo ngày, Nhật ký, Chấm công, Vật tư, Thầu phụ, Nghiệm thu, Hợp đồng)."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime
from typing import Any, Dict, List


def _today_str() -> str:
    return datetime.now().strftime("%Y-%m-%d")


@dataclass
class PriceHistoryPoint:
    """Một mốc hiệu lực đơn giá vật tư hoặc đơn giá lương nhân công theo ngày (YYYY-MM-DD)."""

    effective_date: str = field(default_factory=_today_str)
    unit_price_vnd: float = 0.0
    note: str = ""

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> "PriceHistoryPoint":
        return cls(
            effective_date=str(d.get("effective_date", _today_str()) or _today_str())[:10],
            unit_price_vnd=max(0.0, float(d.get("unit_price_vnd", 0.0) or 0.0)),
            note=str(d.get("note", "") or ""),
        )


@dataclass
class MaterialCatalogItem:
    """Danh mục vật tư đưa vào công trình kèm lịch sử đơn giá thực tế theo ngày hiệu lực."""

    item_id: str = "VT-01"
    material_group: str = "Thép xây dựng"
    work_phase: str = "Phần Thô"  # Phần Thô | Phần Hoàn Thiện
    material_name: str = "Thép cây Ø16 CB400-V"
    spec_code: str = "Ø16"
    unit: str = "kg"
    supplier_default: str = ""
    active: bool = True
    price_history: List[PriceHistoryPoint] = field(default_factory=list)

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> "MaterialCatalogItem":
        hist = [PriceHistoryPoint.from_dict(x) for x in (d.get("price_history") or []) if isinstance(x, dict)]
        hist.sort(key=lambda p: p.effective_date)
        return cls(
            item_id=str(d.get("item_id", "VT-01") or "VT-01"),
            material_group=str(d.get("material_group", "Thép xây dựng") or "Thép xây dựng"),
            work_phase=str(d.get("work_phase", "Phần Thô") or "Phần Thô"),
            material_name=str(d.get("material_name", "") or ""),
            spec_code=str(d.get("spec_code", "") or ""),
            unit=str(d.get("unit", "kg") or "kg"),
            supplier_default=str(d.get("supplier_default", "") or ""),
            active=bool(d.get("active", True)),
            price_history=hist,
        )


@dataclass
class WorkerProfile:
    """Hồ sơ nhân công thi công công trình kèm lịch sử mức lương ngày theo ngày hiệu lực."""

    worker_id: str = "NC-01"
    full_name: str = "Nguyễn Văn An"
    team_name: str = "Tổ thợ xây / nề"
    worker_role: str = "Thợ chính"
    work_phase: str = "Phần Thô"  # Phần Thô | Phần Hoàn Thiện
    phone: str = ""
    active: bool = True
    wage_history: List[PriceHistoryPoint] = field(default_factory=list)

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> "WorkerProfile":
        hist = [PriceHistoryPoint.from_dict(x) for x in (d.get("wage_history") or []) if isinstance(x, dict)]
        hist.sort(key=lambda p: p.effective_date)
        return cls(
            worker_id=str(d.get("worker_id", "NC-01") or "NC-01"),
            full_name=str(d.get("full_name", "") or ""),
            team_name=str(d.get("team_name", "Tổ thợ xây / nề") or "Tổ thợ xây / nề"),
            worker_role=str(d.get("worker_role", "Thợ chính") or "Thợ chính"),
            work_phase=str(d.get("work_phase", "Phần Thô") or "Phần Thô"),
            phone=str(d.get("phone", "") or ""),
            active=bool(d.get("active", True)),
            wage_history=hist,
        )


@dataclass
class QuoteLineItem:
    """Một dòng hạng mục trong Bảng Báo giá Công trình (tách Vật tư / Nhân công / Máy & gắn Định mức thi công)."""

    line_id: str = "BG-01"
    phase: str = "Phần Thô"  # Phần Thô | Phần Hoàn Thiện | Phá dỡ & Chuẩn bị | Gia cố & Cải tạo
    category: str = "Kết cấu BTCT"
    item_name: str = ""
    spec_note: str = ""
    unit: str = "m³"
    qty_formula: str = ""  # Diễn giải công thức khối lượng (VD: 2*(4.5+12)*3.4 - 3*1.2*2.2)
    base_qty: float = 0.0
    multiplier: float = 1.0
    unit_price_vnd: float = 0.0
    material_unit_price_vnd: float = 0.0
    labor_unit_price_vnd: float = 0.0
    machine_unit_price_vnd: float = 0.0
    norm_code: str = ""
    norm_summary: str = ""
    floor_zone: str = "Toàn nhà"  # Móng & Phần ngầm | Tầng 1 | Tầng 2 | ... | Tầng Mái | Chung / Toàn nhà
    included: bool = True  # Tích chọn tính vào tổng báo giá (bỏ tích để thử loại hạng mục không mất dòng)
    price_mode: str = "auto_g8"  # auto_g8 (tự chiết tính từ Bảng Giá Gốc × 1 Định mức dùng chung) | manual (nhập tay)
    source: str = "Tự nhập"  # BOQ Bước 5 | Định mức chuẩn | Tự nhập
    boq_link_key: str = ""  # concrete | rebar | pile | formwork | earthwork | brick | finish | labor | me | other

    def __post_init__(self) -> None:
        if float(self.unit_price_vnd or 0.0) <= 0.0:
            self.sync_unit_price_from_components()

    def sync_unit_price_from_components(self, force: bool = False) -> None:
        """Đồng bộ unit_price_vnd = Vật tư + Nhân công + Máy."""
        comp_sum = (
            max(0.0, float(self.material_unit_price_vnd or 0.0))
            + max(0.0, float(self.labor_unit_price_vnd or 0.0))
            + max(0.0, float(self.machine_unit_price_vnd or 0.0))
        )
        if force or comp_sum > 0.0:
            self.unit_price_vnd = round(comp_sum, 0)

    @property
    def has_split_prices(self) -> bool:
        return (
            max(0.0, float(self.material_unit_price_vnd or 0.0))
            + max(0.0, float(self.labor_unit_price_vnd or 0.0))
            + max(0.0, float(self.machine_unit_price_vnd or 0.0))
        ) > 0.0

    @property
    def effective_unit_price_vnd(self) -> float:
        if float(self.unit_price_vnd or 0.0) > 0.0:
            return round(max(0.0, float(self.unit_price_vnd or 0.0)), 0)
        comp_sum = (
            max(0.0, float(self.material_unit_price_vnd or 0.0))
            + max(0.0, float(self.labor_unit_price_vnd or 0.0))
            + max(0.0, float(self.machine_unit_price_vnd or 0.0))
        )
        return round(comp_sum, 0)

    @property
    def effective_qty(self) -> float:
        return round(max(0.0, float(self.base_qty or 0.0)) * max(0.0, float(self.multiplier or 0.0)), 3)

    @property
    def material_total_vnd(self) -> float:
        if not self.included:
            return 0.0
        return round(self.effective_qty * max(0.0, float(self.material_unit_price_vnd or 0.0)), 0)

    @property
    def labor_total_vnd(self) -> float:
        if not self.included:
            return 0.0
        return round(self.effective_qty * max(0.0, float(self.labor_unit_price_vnd or 0.0)), 0)

    @property
    def machine_total_vnd(self) -> float:
        if not self.included:
            return 0.0
        return round(self.effective_qty * max(0.0, float(self.machine_unit_price_vnd or 0.0)), 0)

    @property
    def total_vnd(self) -> float:
        if not self.included:
            return 0.0
        return round(self.effective_qty * self.effective_unit_price_vnd, 0)

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> "QuoteLineItem":
        return cls(
            line_id=str(d.get("line_id", "BG-01") or "BG-01"),
            phase=str(d.get("phase", "Phần Thô") or "Phần Thô"),
            category=str(d.get("category", "Kết cấu BTCT") or "Kết cấu BTCT"),
            item_name=str(d.get("item_name", "") or ""),
            spec_note=str(d.get("spec_note", "") or ""),
            unit=str(d.get("unit", "m³") or "m³"),
            qty_formula=str(d.get("qty_formula", "") or ""),
            base_qty=max(0.0, float(d.get("base_qty", 0.0) or 0.0)),
            multiplier=max(0.0, float(d.get("multiplier", 1.0) if d.get("multiplier") is not None else 1.0)),
            unit_price_vnd=max(0.0, float(d.get("unit_price_vnd", 0.0) or 0.0)),
            material_unit_price_vnd=max(0.0, float(d.get("material_unit_price_vnd", 0.0) or 0.0)),
            labor_unit_price_vnd=max(0.0, float(d.get("labor_unit_price_vnd", 0.0) or 0.0)),
            machine_unit_price_vnd=max(0.0, float(d.get("machine_unit_price_vnd", 0.0) or 0.0)),
            norm_code=str(d.get("norm_code", "") or ""),
            norm_summary=str(d.get("norm_summary", "") or ""),
            floor_zone=str(d.get("floor_zone", "Toàn nhà") or "Toàn nhà"),
            included=bool(d.get("included", True) if d.get("included") is not None else True),
            price_mode=str(d.get("price_mode", "auto_g8") or "auto_g8"),
            source=str(d.get("source", "Tự nhập") or "Tự nhập"),
            boq_link_key=str(d.get("boq_link_key", "") or ""),
        )


@dataclass
class QuoteAreaItem:
    """Một dòng hạng mục quy đổi diện tích xây dựng cho Bảng Báo giá theo m²."""

    area_id: str = "DT-01"
    part_name: str = "Tầng 1 (Trệt)"
    length_m: float = 0.0
    width_m: float = 0.0
    raw_area_m2: float = 0.0
    coeff_pct: float = 100.0
    note: str = ""

    @property
    def base_area_m2(self) -> float:
        raw = max(0.0, float(self.raw_area_m2 or 0.0))
        if raw > 0.0:
            return round(raw, 2)
        return round(max(0.0, float(self.length_m or 0.0)) * max(0.0, float(self.width_m or 0.0)), 2)

    @property
    def converted_area_m2(self) -> float:
        return round(self.base_area_m2 * max(0.0, float(self.coeff_pct or 0.0)) / 100.0, 2)

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> "QuoteAreaItem":
        return cls(
            area_id=str(d.get("area_id", "DT-01") or "DT-01"),
            part_name=str(d.get("part_name", "") or ""),
            length_m=max(0.0, float(d.get("length_m", 0.0) or 0.0)),
            width_m=max(0.0, float(d.get("width_m", 0.0) or 0.0)),
            raw_area_m2=max(0.0, float(d.get("raw_area_m2", 0.0) or 0.0)),
            coeff_pct=max(0.0, min(300.0, float(d.get("coeff_pct", 100.0) if d.get("coeff_pct") is not None else 100.0))),
            note=str(d.get("note", "") or ""),
        )


@dataclass
class SubcontractExpenseEntry:
    """Chi phí Thầu phụ / Khoán gọn & Chi phí chung công trường (bơm BT, ép cọc, thuê giáo, M&E khoán, cửa, đá...)."""

    entry_id: str = "TP-01"
    date: str = field(default_factory=_today_str)
    work_phase: str = "Phần Thô"  # Phần Thô | Phần Hoàn Thiện
    expense_group: str = "Khoán thầu phụ"  # Khoán thầu phụ | Máy móc & Bơm BT | Thuê giàn giáo/cốp pha | Chi phí chung CT
    description: str = ""
    vendor_name: str = ""
    amount_vnd: float = 0.0
    payment_status: str = "Đã thanh toán"  # Đã thanh toán | Công nợ chưa trả
    note: str = ""

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> "SubcontractExpenseEntry":
        return cls(
            entry_id=str(d.get("entry_id", "TP-01") or "TP-01"),
            date=str(d.get("date", _today_str()) or _today_str())[:10],
            work_phase=str(d.get("work_phase", "Phần Thô") or "Phần Thô"),
            expense_group=str(d.get("expense_group", "Khoán thầu phụ") or "Khoán thầu phụ"),
            description=str(d.get("description", "") or ""),
            vendor_name=str(d.get("vendor_name", "") or ""),
            amount_vnd=max(0.0, float(d.get("amount_vnd", 0.0) or 0.0)),
            payment_status=str(d.get("payment_status", "Đã thanh toán") or "Đã thanh toán"),
            note=str(d.get("note", "") or ""),
        )


@dataclass
class SiteStandaloneProjectInfo:
    """Bảng thông tin công trình nhập riêng khi người dùng chọn «Quản lý trực tiếp công trình mới»."""

    project_name: str = "Công trình nhà ở riêng lẻ mới"
    location: str = "TP. Hồ Chí Minh"
    address: str = ""
    client_name: str = ""
    client_phone: str = ""
    contractor_name: str = "CÔNG TY TNHH THIẾT KẾ VÀ THI CÔNG XÂY DỰNG NGUYỄN GIA"
    site_manager_name: str = "KS. Nguyễn Quang Minh"
    supervisor_name: str = ""
    design_consultant_name: str = "CÔNG TY TNHH THIẾT KẾ VÀ THI CÔNG XÂY DỰNG NGUYỄN GIA"
    permit_number: str = ""
    num_stories: int = 4
    total_floor_area_m2: float = 280.0
    building_grade: str = "Cấp III"
    foundation_type: str = "Móng cọc ép"
    concrete_grade: str = "B25"
    rebar_grade: str = "CB400-V"
    has_basement: bool = False
    has_elevator: bool = False
    has_transfer_beam: bool = False
    start_date: str = field(default_factory=_today_str)
    planned_end_date: str = ""
    est_concrete_m3: float = 0.0
    est_rebar_kg: float = 0.0
    est_brick_pcs: float = 0.0

    @classmethod
    def from_dict(cls, data: Dict[str, Any] | None) -> "SiteStandaloneProjectInfo":
        if not isinstance(data, dict):
            return cls()
        return cls(
            project_name=str(data.get("project_name", "Công trình nhà ở riêng lẻ mới") or "Công trình nhà ở riêng lẻ mới"),
            location=str(data.get("location", "TP. Hồ Chí Minh") or "TP. Hồ Chí Minh"),
            address=str(data.get("address", "") or ""),
            client_name=str(data.get("client_name", "") or ""),
            client_phone=str(data.get("client_phone", "") or ""),
            contractor_name=str(
                data.get("contractor_name", "CÔNG TY TNHH THIẾT KẾ VÀ THI CÔNG XÂY DỰNG NGUYỄN GIA")
                or "CÔNG TY TNHH THIẾT KẾ VÀ THI CÔNG XÂY DỰNG NGUYỄN GIA"
            ),
            site_manager_name=str(data.get("site_manager_name", "KS. Nguyễn Quang Minh") or "KS. Nguyễn Quang Minh"),
            supervisor_name=str(data.get("supervisor_name", "") or ""),
            design_consultant_name=str(
                data.get("design_consultant_name", "CÔNG TY TNHH THIẾT KẾ VÀ THI CÔNG XÂY DỰNG NGUYỄN GIA") or ""
            ),
            permit_number=str(data.get("permit_number", "") or ""),
            num_stories=max(1, min(7, int(data.get("num_stories", 4) or 4))),
            total_floor_area_m2=max(10.0, float(data.get("total_floor_area_m2", 280.0) or 280.0)),
            building_grade=str(data.get("building_grade", "Cấp III") or "Cấp III"),
            foundation_type=str(data.get("foundation_type", "Móng cọc ép") or "Móng cọc ép"),
            concrete_grade=str(data.get("concrete_grade", "B25") or "B25"),
            rebar_grade=str(data.get("rebar_grade", "CB400-V") or "CB400-V"),
            has_basement=bool(data.get("has_basement", False)),
            has_elevator=bool(data.get("has_elevator", False)),
            has_transfer_beam=bool(data.get("has_transfer_beam", False)),
            start_date=str(data.get("start_date", _today_str()) or _today_str()),
            planned_end_date=str(data.get("planned_end_date", "") or ""),
            est_concrete_m3=max(0.0, float(data.get("est_concrete_m3", 0.0) or 0.0)),
            est_rebar_kg=max(0.0, float(data.get("est_rebar_kg", 0.0) or 0.0)),
            est_brick_pcs=max(0.0, float(data.get("est_brick_pcs", 0.0) or 0.0)),
        )


@dataclass
class DailyLaborEntry:
    """Dòng chấm công nhân công trong ngày (đóng băng đơn giá theo đúng ngày chấm công)."""

    team_name: str = "Tổ thợ xây / nề"
    worker_role: str = "Thợ chính"
    headcount: int = 4
    day_factor: float = 1.0  # 0.5 nửa ngày, 1.0 đủ ngày, 1.5 tăng ca
    unit_wage_vnd: float = 550000.0
    work_zone: str = ""
    note: str = ""
    worker_id: str = ""
    worker_name: str = ""
    work_phase: str = "Phần Thô"  # Phần Thô | Phần Hoàn Thiện

    @property
    def man_days(self) -> float:
        return round(max(0, int(self.headcount)) * max(0.0, float(self.day_factor)), 2)

    @property
    def total_cost_vnd(self) -> float:
        return round(self.man_days * max(0.0, float(self.unit_wage_vnd)), 0)

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> "DailyLaborEntry":
        return cls(
            team_name=str(d.get("team_name", "Tổ thợ xây / nề") or "Tổ thợ xây / nề"),
            worker_role=str(d.get("worker_role", "Thợ chính") or "Thợ chính"),
            headcount=max(0, int(d.get("headcount", 0) or 0)),
            day_factor=max(0.0, float(d.get("day_factor", 1.0) or 0.0)),
            unit_wage_vnd=max(0.0, float(d.get("unit_wage_vnd", 550000.0) or 0.0)),
            work_zone=str(d.get("work_zone", "") or ""),
            note=str(d.get("note", "") or ""),
            worker_id=str(d.get("worker_id", "") or ""),
            worker_name=str(d.get("worker_name", "") or ""),
            work_phase=str(d.get("work_phase", "Phần Thô") or "Phần Thô"),
        )


@dataclass
class DailyMaterialEntry:
    """Dòng vật tư nhập kho / đổ tại công trường trong ngày (đóng băng đơn giá theo ngày nhập)."""

    material_group: str = "Thép xây dựng"
    material_name: str = "Thép cây Ø16 CB400-V"
    spec_code: str = "Ø16"
    unit: str = "kg"
    quantity: float = 0.0
    unit_price_vnd: float = 0.0
    supplier: str = ""
    delivery_note_no: str = ""
    has_co_cq: bool = True
    qc_status: str = "Đạt"  # Đạt | Chờ thí nghiệm | Từ chối trả về
    note: str = ""
    catalog_item_id: str = ""
    work_phase: str = "Phần Thô"  # Phần Thô | Phần Hoàn Thiện
    payment_status: str = "Đã thanh toán"  # Đã thanh toán | Công nợ chưa trả

    @property
    def total_cost_vnd(self) -> float:
        return round(max(0.0, float(self.quantity)) * max(0.0, float(self.unit_price_vnd)), 0)

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> "DailyMaterialEntry":
        grp = str(d.get("material_group", "Thép xây dựng") or "Thép xây dựng")
        def_phase = "Phần Hoàn Thiện" if any(k in grp.lower() for k in ("hoàn thiện", "m&e")) else "Phần Thô"
        return cls(
            material_group=grp,
            material_name=str(d.get("material_name", "") or ""),
            spec_code=str(d.get("spec_code", "") or ""),
            unit=str(d.get("unit", "kg") or "kg"),
            quantity=max(0.0, float(d.get("quantity", 0.0) or 0.0)),
            unit_price_vnd=max(0.0, float(d.get("unit_price_vnd", 0.0) or 0.0)),
            supplier=str(d.get("supplier", "") or ""),
            delivery_note_no=str(d.get("delivery_note_no", "") or ""),
            has_co_cq=bool(d.get("has_co_cq", True)),
            qc_status=str(d.get("qc_status", "Đạt") or "Đạt"),
            note=str(d.get("note", "") or ""),
            catalog_item_id=str(d.get("catalog_item_id", "") or ""),
            work_phase=str(d.get("work_phase", def_phase) or def_phase),
            payment_status=str(d.get("payment_status", "Đã thanh toán") or "Đã thanh toán"),
        )


@dataclass
class DailyDiaryEntry:
    """Một trang Nhật ký thi công theo ngày chuẩn Phụ lục IIa NĐ 06/2021/NĐ-CP."""

    entry_id: str = ""
    date: str = field(default_factory=_today_str)
    weather_am: str = "Nắng ráo"
    weather_pm: str = "Nắng ráo"
    temp_c: str = "29-34°C"
    rain_stop_hours: float = 0.0
    story_zone: str = "Phần Móng"
    work_summary: str = ""
    equipment_used: str = "Máy cắt/uốn sắt, máy trộn/đầm dùi, giàn giáo"
    safety_hse_note: str = "Đầy đủ mũ, giày, dây đai an toàn, lưới bao che và vệ sinh cuối ca."
    quality_issue_note: str = "Thi công đúng bản vẽ thiết kế & quy phạm TCVN."
    supervisor_comment: str = ""
    client_comment: str = ""
    progress_pct: float = 0.0
    labor_entries: List[DailyLaborEntry] = field(default_factory=list)
    material_entries: List[DailyMaterialEntry] = field(default_factory=list)

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> "DailyDiaryEntry":
        return cls(
            entry_id=str(d.get("entry_id", "") or ""),
            date=str(d.get("date", _today_str()) or _today_str()),
            weather_am=str(d.get("weather_am", "Nắng ráo") or "Nắng ráo"),
            weather_pm=str(d.get("weather_pm", "Nắng ráo") or "Nắng ráo"),
            temp_c=str(d.get("temp_c", "29-34°C") or "29-34°C"),
            rain_stop_hours=max(0.0, float(d.get("rain_stop_hours", 0.0) or 0.0)),
            story_zone=str(d.get("story_zone", "Phần Móng") or "Phần Móng"),
            work_summary=str(d.get("work_summary", "") or ""),
            equipment_used=str(d.get("equipment_used", "") or ""),
            safety_hse_note=str(d.get("safety_hse_note", "") or ""),
            quality_issue_note=str(d.get("quality_issue_note", "") or ""),
            supervisor_comment=str(d.get("supervisor_comment", "") or ""),
            client_comment=str(d.get("client_comment", "") or ""),
            progress_pct=max(0.0, min(100.0, float(d.get("progress_pct", 0.0) or 0.0))),
            labor_entries=[DailyLaborEntry.from_dict(x) for x in (d.get("labor_entries") or []) if isinstance(x, dict)],
            material_entries=[DailyMaterialEntry.from_dict(x) for x in (d.get("material_entries") or []) if isinstance(x, dict)],
        )


@dataclass
class ConcreteTestSample:
    """Sổ theo dõi tổ mẫu thí nghiệm nén bê tông (R7/R28) & kéo thép (TCVN 4453:1995 & TCVN 3118:2022)."""

    sample_code: str = "M-01"
    cast_date: str = field(default_factory=_today_str)
    element_name: str = "Móng & Giằng móng"
    concrete_grade: str = "B25"
    volume_m3: float = 12.0
    slump_cm: str = "12 ± 2"
    r7_mpa: float = 0.0
    r28_mpa: float = 0.0
    lab_name: str = "Phòng LAS-XD"
    report_no: str = ""
    result_status: str = "Chờ kết quả"  # Chờ kết quả | Đạt | Không đạt

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> "ConcreteTestSample":
        return cls(
            sample_code=str(d.get("sample_code", "M-01") or "M-01"),
            cast_date=str(d.get("cast_date", _today_str()) or _today_str()),
            element_name=str(d.get("element_name", "") or ""),
            concrete_grade=str(d.get("concrete_grade", "B25") or "B25"),
            volume_m3=max(0.0, float(d.get("volume_m3", 0.0) or 0.0)),
            slump_cm=str(d.get("slump_cm", "12 ± 2") or ""),
            r7_mpa=max(0.0, float(d.get("r7_mpa", 0.0) or 0.0)),
            r28_mpa=max(0.0, float(d.get("r28_mpa", 0.0) or 0.0)),
            lab_name=str(d.get("lab_name", "Phòng LAS-XD") or ""),
            report_no=str(d.get("report_no", "") or ""),
            result_status=str(d.get("result_status", "Chờ kết quả") or "Chờ kết quả"),
        )


@dataclass
class AcceptanceRecord:
    """Một Biên bản Nghiệm thu trong bộ Hồ sơ nghiệm thu nhà dân dụng (NĐ 06/2021/NĐ-CP & TT 10/2021/TT-BXD)."""

    record_no: str = "NT-01"
    category: str = "Nghiệm thu công việc xây dựng"
    stage: str = "Phần Móng & Ngầm"
    title: str = ""
    location_zone: str = ""
    standard_ref: str = "NĐ 06/2021/NĐ-CP; TCVN 4453:1995"
    inspect_date: str = ""
    planned_date: str = ""  # Ngày kế hoạch để đối chiếu tiến độ sớm/trễ
    status: str = "Chưa thực hiện"  # Chưa thực hiện | Đạt | Không đạt - khắc phục
    check_criteria: str = ""
    conclusion: str = "Đồng ý nghiệm thu, cho phép chuyển bước thi công tiếp theo."
    attachments_note: str = "Bản vẽ thi công, nhật ký thi công, kết quả thí nghiệm (nếu có)."

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> "AcceptanceRecord":
        return cls(
            record_no=str(d.get("record_no", "NT-01") or "NT-01"),
            category=str(d.get("category", "Nghiệm thu công việc xây dựng") or "Nghiệm thu công việc xây dựng"),
            stage=str(d.get("stage", "Phần Móng & Ngầm") or "Phần Móng & Ngầm"),
            title=str(d.get("title", "") or ""),
            location_zone=str(d.get("location_zone", "") or ""),
            standard_ref=str(d.get("standard_ref", "NĐ 06/2021/NĐ-CP; TCVN 4453:1995") or ""),
            inspect_date=str(d.get("inspect_date", "") or ""),
            planned_date=str(d.get("planned_date", "") or ""),
            status=str(d.get("status", "Chưa thực hiện") or "Chưa thực hiện"),
            check_criteria=str(d.get("check_criteria", "") or ""),
            conclusion=str(d.get("conclusion", "") or ""),
            attachments_note=str(d.get("attachments_note", "") or ""),
        )


@dataclass
class ContractInfo:
    """Thông tin Hợp đồng thi công xây dựng chuẩn NĐ 37/2015/NĐ-CP (sửa đổi NĐ 50/2021) & TT 02/2023/TT-BXD."""

    contract_no: str = "HĐTC-01/2026/NG"
    sign_date: str = field(default_factory=_today_str)
    contract_type: str = "Thi công phần thô & Nhân công hoàn thiện"
    original_value_vnd: float = 1200000000.0
    vat_included: bool = True
    start_date: str = field(default_factory=_today_str)
    duration_days: int = 150
    advance_pct: float = 15.0
    retention_pct: float = 5.0
    warranty_months: int = 12
    warranty_structure_months: int = 60
    party_a_name: str = ""
    party_a_rep: str = ""
    party_a_id: str = ""
    party_a_address: str = ""
    party_a_phone: str = ""
    party_b_name: str = "CÔNG TY TNHH THIẾT KẾ VÀ THI CÔNG XÂY DỰNG NGUYỄN GIA"
    party_b_rep: str = "Giám đốc — KS. Nguyễn Quang Minh"
    party_b_tax_id: str = ""
    party_b_address: str = ""
    party_b_phone: str = ""
    bank_account_note: str = ""
    special_terms: str = "Hai bên tuân thủ NĐ 37/2015/NĐ-CP, NĐ 50/2021/NĐ-CP, TT 02/2023/TT-BXD và NĐ 06/2021/NĐ-CP."

    @classmethod
    def from_dict(cls, d: Dict[str, Any] | None) -> "ContractInfo":
        if not isinstance(d, dict):
            return cls()
        return cls(
            contract_no=str(d.get("contract_no", "HĐTC-01/2026/NG") or "HĐTC-01/2026/NG"),
            sign_date=str(d.get("sign_date", _today_str()) or _today_str()),
            contract_type=str(d.get("contract_type", "Thi công phần thô & Nhân công hoàn thiện") or ""),
            original_value_vnd=max(0.0, float(d.get("original_value_vnd", 1200000000.0) or 0.0)),
            vat_included=bool(d.get("vat_included", True)),
            start_date=str(d.get("start_date", _today_str()) or _today_str()),
            duration_days=max(1, int(d.get("duration_days", 150) or 150)),
            advance_pct=max(0.0, min(50.0, float(d.get("advance_pct", 15.0) or 0.0))),
            retention_pct=max(0.0, min(10.0, float(d.get("retention_pct", 5.0) or 0.0))),
            warranty_months=max(12, int(d.get("warranty_months", 12) or 12)),
            warranty_structure_months=max(12, int(d.get("warranty_structure_months", 60) or 60)),
            party_a_name=str(d.get("party_a_name", "") or ""),
            party_a_rep=str(d.get("party_a_rep", "") or ""),
            party_a_id=str(d.get("party_a_id", "") or ""),
            party_a_address=str(d.get("party_a_address", "") or ""),
            party_a_phone=str(d.get("party_a_phone", "") or ""),
            party_b_address=str(d.get("party_b_address", "") or ""),
            party_b_phone=str(d.get("party_b_phone", "") or ""),
            party_b_name=str(
                d.get("party_b_name", "CÔNG TY TNHH THIẾT KẾ VÀ THI CÔNG XÂY DỰNG NGUYỄN GIA")
                or "CÔNG TY TNHH THIẾT KẾ VÀ THI CÔNG XÂY DỰNG NGUYỄN GIA"
            ),
            party_b_rep=str(d.get("party_b_rep", "Giám đốc — KS. Nguyễn Quang Minh") or ""),
            party_b_tax_id=str(d.get("party_b_tax_id", "") or ""),
            bank_account_note=str(d.get("bank_account_note", "") or ""),
            special_terms=str(d.get("special_terms", "") or ""),
        )


@dataclass
class ContractAddendum:
    """Phụ lục phát sinh tăng / giảm hợp đồng."""

    addendum_no: str = "PL-01"
    date: str = field(default_factory=_today_str)
    description: str = ""
    change_type: str = "Phát sinh tăng"  # Phát sinh tăng | Phát sinh giảm
    work_phase: str = "Phần Thô"  # Phần Thô | Phần Hoàn Thiện | Chung
    amount_vnd: float = 0.0
    reason: str = "Thay đổi theo yêu cầu Chủ đầu tư"
    status: str = "Đã duyệt"  # Đang trình | Đã duyệt | Từ chối

    @property
    def signed_amount_vnd(self) -> float:
        val = abs(float(self.amount_vnd or 0.0))
        return -val if "giảm" in str(self.change_type).lower() else val

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> "ContractAddendum":
        return cls(
            addendum_no=str(d.get("addendum_no", "PL-01") or "PL-01"),
            date=str(d.get("date", _today_str()) or _today_str()),
            description=str(d.get("description", "") or ""),
            change_type=str(d.get("change_type", "Phát sinh tăng") or "Phát sinh tăng"),
            work_phase=str(d.get("work_phase", "Phần Thô") or "Phần Thô"),
            amount_vnd=max(0.0, float(d.get("amount_vnd", 0.0) or 0.0)),
            reason=str(d.get("reason", "") or ""),
            status=str(d.get("status", "Đã duyệt") or "Đã duyệt"),
        )


@dataclass
class PaymentMilestone:
    """Đợt thanh toán theo tiến độ gắn với mốc nghiệm thu."""

    stage_no: str = "Đợt 1"
    milestone_name: str = "Tạm ứng ngay khi ký hợp đồng"
    linked_acceptance: str = "Hợp đồng đã ký"
    pct_contract: float = 15.0
    amount_due_vnd: float = 0.0
    amount_paid_vnd: float = 0.0
    paid_date: str = ""
    status: str = "Chưa thanh toán"  # Chưa thanh toán | Đã đề nghị | Đã thanh toán
    note: str = ""

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> "PaymentMilestone":
        return cls(
            stage_no=str(d.get("stage_no", "Đợt 1") or "Đợt 1"),
            milestone_name=str(d.get("milestone_name", "") or ""),
            linked_acceptance=str(d.get("linked_acceptance", "") or ""),
            pct_contract=max(0.0, min(100.0, float(d.get("pct_contract", 0.0) or 0.0))),
            amount_due_vnd=max(0.0, float(d.get("amount_due_vnd", 0.0) or 0.0)),
            amount_paid_vnd=max(0.0, float(d.get("amount_paid_vnd", 0.0) or 0.0)),
            paid_date=str(d.get("paid_date", "") or ""),
            status=str(d.get("status", "Chưa thanh toán") or "Chưa thanh toán"),
            note=str(d.get("note", "") or ""),
        )


@dataclass
class ContractorBrandingConfig:
    """Cấu hình Thương hiệu Nhà thầu & Logo chèn vào hồ sơ Word gửi Chủ đầu tư (Báo giá, Hợp đồng, Nghiệm thu)."""

    show_branding_on_word: bool = True
    company_name: str = ""
    tagline: str = ""
    address: str = ""
    phone: str = ""
    email: str = ""
    tax_code: str = ""
    bank_account: str = ""
    footer_text: str = ""
    default_quote_terms: str = ""
    warranty_terms: str = ""
    logo_filename: str = ""
    logo_b64: str = ""

    def has_custom_content(self) -> bool:
        return any(
            str(getattr(self, f, "") or "").strip()
            for f in (
                "company_name",
                "tagline",
                "address",
                "phone",
                "email",
                "tax_code",
                "bank_account",
                "footer_text",
                "default_quote_terms",
                "warranty_terms",
                "logo_b64",
            )
        )

    @classmethod
    def from_dict(cls, data: Dict[str, Any] | None) -> "ContractorBrandingConfig":
        if not isinstance(data, dict):
            return cls()
        return cls(
            show_branding_on_word=bool(
                data.get("show_branding_on_word", True) if data.get("show_branding_on_word") is not None else True
            ),
            company_name=str(data.get("company_name", "") or ""),
            tagline=str(data.get("tagline", "") or ""),
            address=str(data.get("address", "") or ""),
            phone=str(data.get("phone", "") or ""),
            email=str(data.get("email", "") or ""),
            tax_code=str(data.get("tax_code", "") or ""),
            bank_account=str(data.get("bank_account", "") or ""),
            footer_text=str(data.get("footer_text", "") or ""),
            default_quote_terms=str(data.get("default_quote_terms", "") or ""),
            warranty_terms=str(data.get("warranty_terms", "") or ""),
            logo_filename=str(data.get("logo_filename", "") or ""),
            logo_b64=str(data.get("logo_b64", "") or ""),
        )


@dataclass
class SiteManagementData:
    """Toàn bộ dữ liệu phân hệ Quản Lý & Nghiệm Thu (lưu đồng bộ trong file .json dự án)."""

    mode: str = ""  # "" (chưa chọn) | "standalone" (quản lý trực tiếp công trình mới) | "linked" (sau 6 bước)
    standalone_info: SiteStandaloneProjectInfo = field(default_factory=SiteStandaloneProjectInfo)
    quote_items: List[QuoteLineItem] = field(default_factory=list)
    quote_project_type: str = "Xây mới nhà phố"  # Xây mới nhà phố | Sửa chữa – Cải tạo
    quote_pricing_method: str = "Chi tiết hạng mục (BOQ & Định mức)"  # Chi tiết hạng mục (BOQ & Định mức) | Trọn gói theo m² xây dựng
    quote_package_tier: str = "Trọn gói — Mức Khá"
    quote_m2_unit_price_vnd: float = 6_500_000.0
    quote_area_items: List[QuoteAreaItem] = field(default_factory=list)
    quote_condition_factor: float = 1.0
    quote_condition_label: str = "Mặt tiền đường lớn (> 5m), thi công bình thường"
    quote_overhead_pct: float = 0.0
    quote_contingency_pct: float = 0.0
    quote_profit_pct: float = 0.0  # Lợi nhuận nhà thầu (%) — Chế độ Nhà thầu dân dụng
    quote_high_floor_pct: float = 0.0  # Phụ cấp % nhân công/tầng từ Tầng 3 trở lên
    quote_g8_base_prices: Dict[str, float] = field(default_factory=dict)  # Giá gốc VT/NC/Máy riêng của dự án
    quote_g8_custom_norms: Dict[str, List[Dict[str, Any]]] = field(default_factory=dict)  # Tùy chỉnh định mức hao phí dùng chung
    quote_show_split_in_export: bool = True  # True: Xuất Word tách VT/NC/Máy; False: Gộp 1 cột Đơn giá gửi CĐT
    quote_rough_factor: float = 1.0
    quote_vat_pct: float = 0.0
    quote_discount_vnd: float = 0.0
    quote_boq_sync_signature: str = ""
    material_catalog: List[MaterialCatalogItem] = field(default_factory=list)
    worker_roster: List[WorkerProfile] = field(default_factory=list)
    subcontract_expenses: List[SubcontractExpenseEntry] = field(default_factory=list)
    diary_entries: List[DailyDiaryEntry] = field(default_factory=list)
    concrete_samples: List[ConcreteTestSample] = field(default_factory=list)
    acceptance_records: List[AcceptanceRecord] = field(default_factory=list)
    contract: ContractInfo = field(default_factory=ContractInfo)
    addenda: List[ContractAddendum] = field(default_factory=list)
    payment_milestones: List[PaymentMilestone] = field(default_factory=list)
    branding: ContractorBrandingConfig = field(default_factory=ContractorBrandingConfig)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any] | None) -> "SiteManagementData":
        if not isinstance(data, dict):
            return cls()
        raw_mode = str(data.get("mode", "") or "").strip().lower()
        mode_val = raw_mode if raw_mode in ("", "standalone", "linked") else ""
        return cls(
            mode=mode_val,
            standalone_info=SiteStandaloneProjectInfo.from_dict(data.get("standalone_info")),
            quote_items=[QuoteLineItem.from_dict(x) for x in (data.get("quote_items") or []) if isinstance(x, dict)],
            quote_project_type=str(data.get("quote_project_type", "Xây mới nhà phố") or "Xây mới nhà phố"),
            quote_pricing_method=str(data.get("quote_pricing_method", "Chi tiết hạng mục (BOQ & Định mức)") or "Chi tiết hạng mục (BOQ & Định mức)"),
            quote_package_tier=str(data.get("quote_package_tier", "Trọn gói — Mức Khá") or "Trọn gói — Mức Khá"),
            quote_m2_unit_price_vnd=max(0.0, float(data.get("quote_m2_unit_price_vnd", 6_500_000.0) if data.get("quote_m2_unit_price_vnd") is not None else 6_500_000.0)),
            quote_area_items=[QuoteAreaItem.from_dict(x) for x in (data.get("quote_area_items") or []) if isinstance(x, dict)],
            quote_condition_factor=max(0.5, min(2.5, float(data.get("quote_condition_factor", 1.0) if data.get("condition_factor") is None and data.get("quote_condition_factor") is not None else 1.0))),
            quote_condition_label=str(data.get("quote_condition_label", "Mặt tiền đường lớn (> 5m), thi công bình thường") or "Mặt tiền đường lớn (> 5m), thi công bình thường"),
            quote_overhead_pct=max(0.0, min(30.0, float(data.get("quote_overhead_pct", 0.0) or 0.0))),
            quote_contingency_pct=max(0.0, min(30.0, float(data.get("quote_contingency_pct", 0.0) or 0.0))),
            quote_profit_pct=max(0.0, min(40.0, float(data.get("quote_profit_pct", 0.0) or 0.0))),
            quote_high_floor_pct=max(0.0, min(25.0, float(data.get("quote_high_floor_pct", 0.0) or 0.0))),
            quote_g8_base_prices={str(k): max(0.0, float(v or 0.0)) for k, v in (data.get("quote_g8_base_prices") or {}).items()} if isinstance(data.get("quote_g8_base_prices"), dict) else {},
            quote_g8_custom_norms=dict(data.get("quote_g8_custom_norms") or {}) if isinstance(data.get("quote_g8_custom_norms"), dict) else {},
            quote_show_split_in_export=bool(data.get("quote_show_split_in_export", True) if data.get("quote_show_split_in_export") is not None else True),
            quote_rough_factor=max(0.0, float(data.get("quote_rough_factor", 1.0) if data.get("quote_rough_factor") is not None else 1.0)),
            quote_vat_pct=max(0.0, min(20.0, float(data.get("quote_vat_pct", 0.0) or 0.0))),
            quote_discount_vnd=max(0.0, float(data.get("quote_discount_vnd", 0.0) or 0.0)),
            quote_boq_sync_signature=str(data.get("quote_boq_sync_signature", "") or ""),
            material_catalog=[MaterialCatalogItem.from_dict(x) for x in (data.get("material_catalog") or []) if isinstance(x, dict)],
            worker_roster=[WorkerProfile.from_dict(x) for x in (data.get("worker_roster") or []) if isinstance(x, dict)],
            subcontract_expenses=[SubcontractExpenseEntry.from_dict(x) for x in (data.get("subcontract_expenses") or []) if isinstance(x, dict)],
            diary_entries=[DailyDiaryEntry.from_dict(x) for x in (data.get("diary_entries") or []) if isinstance(x, dict)],
            concrete_samples=[ConcreteTestSample.from_dict(x) for x in (data.get("concrete_samples") or []) if isinstance(x, dict)],
            acceptance_records=[AcceptanceRecord.from_dict(x) for x in (data.get("acceptance_records") or []) if isinstance(x, dict)],
            contract=ContractInfo.from_dict(data.get("contract")),
            addenda=[ContractAddendum.from_dict(x) for x in (data.get("addenda") or []) if isinstance(x, dict)],
            payment_milestones=[PaymentMilestone.from_dict(x) for x in (data.get("payment_milestones") or []) if isinstance(x, dict)],
            branding=ContractorBrandingConfig.from_dict(data.get("branding")),
        )
