"""Kiểm thử Đợt 44A — Nền tảng Báo giá chuẩn nhà thầu: Tách Vật tư/Nhân công/Máy, Định mức TT 12/2021, Báo giá m² & Sửa chữa Cải tạo."""

from __future__ import annotations

from core.quote_norms_engine import (
    CONSTRUCTION_NORM_CATALOG,
    QUOTE_PRICING_METHODS,
    analyze_quote_resource_norms,
    build_quote_item_from_norm,
    compute_detailed_quote_breakdown,
    compute_m2_quote_summary,
    generate_default_m2_area_items,
    generate_renovation_quote_items,
)
from core.site_management import (
    compute_quote_totals,
    generate_default_finishing_quote_items,
    generate_rough_quote_items,
    resolve_effective_site_profile,
)
from models.geometry_model import BuildingGeometry
from models.project_model import ProjectInfo
from models.result_model import ProjectResults
from models.site_management_model import QuoteLineItem
from utils.project_io import load_project_from_bytes, serialize_project_bytes


def test_dot44a_quote_line_item_split_and_legacy_backward_compat():
    """QuoteLineItem hỗ trợ đồng thời đơn giá tách (VT/NC/Máy) lẫn file cũ chỉ có unit_price_vnd gộp."""
    q_split = QuoteLineItem(
        line_id="THO-01",
        base_qty=10.0,
        multiplier=1.05,
        material_unit_price_vnd=135_000.0,
        labor_unit_price_vnd=95_000.0,
        machine_unit_price_vnd=10_000.0,
        norm_code="AE.22223",
    )
    assert q_split.unit_price_vnd == 240_000.0
    assert q_split.material_total_vnd == 1_417_500.0
    assert q_split.labor_total_vnd == 997_500.0
    assert q_split.machine_total_vnd == 105_000.0
    assert q_split.total_vnd == 2_520_000.0

    # File cũ không có trường material/labor/machine vẫn tính chuẩn
    q_legacy = QuoteLineItem.from_dict(
        {"line_id": "OLD-01", "phase": "Phần Thô", "item_name": "Bê tông cũ", "base_qty": 5.0, "unit_price_vnd": 1_500_000.0}
    )
    assert q_legacy.has_split_prices is False
    assert q_legacy.total_vnd == 7_500_000.0


def test_dot44a_new_build_detailed_and_resource_norm_rollup():
    """Mẫu Xây mới tạo đủ bộ hạng mục tách VT/NC/Máy có mã định mức và tổng hợp được nhu cầu vật tư/ngày công."""
    info = ProjectInfo()
    info.ensure_story_layouts()
    info.site_management.mode = "standalone"
    pf = resolve_effective_site_profile(info)
    sm = info.site_management
    sm.quote_items = generate_rough_quote_items(info, None, pf) + generate_default_finishing_quote_items(pf)
    assert len(sm.quote_items) >= 22
    assert all(q.has_split_prices and q.norm_code for q in sm.quote_items)

    qt = compute_quote_totals(sm, total_floor_area_m2=pf["total_floor_area_m2"])
    assert qt["material_total_vnd"] > 0
    assert qt["labor_total_vnd"] > 0
    assert qt["machine_total_vnd"] > 0
    assert qt["direct_subtotal_vnd"] == qt["material_total_vnd"] + qt["labor_total_vnd"] + qt["machine_total_vnd"]

    res_rows = analyze_quote_resource_norms(sm)
    res_names = " ".join(r["Tên vật tư / Nhân công / Máy"] for r in res_rows)
    assert "Xi măng" in res_names and "Gạch ống" in res_names
    assert any(r["Nhóm hao phí"] == "Nhân công" for r in res_rows)


def test_dot44a_renovation_template_m2_pricing_and_boq_roundtrip():
    """Bộ báo giá Sửa chữa – Cải tạo, Báo giá theo m² quy đổi và lưu/mở file .boq bảo toàn 100% dữ liệu mới."""
    assert len(CONSTRUCTION_NORM_CATALOG) >= 35
    info = ProjectInfo()
    info.ensure_story_layouts()
    sm = info.site_management
    sm.mode = "linked"
    sm.quote_project_type = "Sửa chữa – Cải tạo"
    sm.quote_condition_factor = 1.12
    sm.quote_overhead_pct = 5.0
    sm.quote_contingency_pct = 5.0
    pf = resolve_effective_site_profile(info)

    sm.quote_items = generate_renovation_quote_items(pf)
    phases = {q.phase for q in sm.quote_items}
    assert "Phá dỡ & Chuẩn bị" in phases
    assert "Gia cố & Cải tạo" in phases
    assert "Phần Hoàn Thiện" in phases

    # Báo giá theo m² tự lấy lưới trục Bước 1
    sm.quote_area_items = generate_default_m2_area_items(info, pf)
    assert len(sm.quote_area_items) >= 6
    m2_s = compute_m2_quote_summary(sm)
    assert m2_s["total_converted_area_m2"] > 100.0
    assert m2_s["grand_total_vnd"] > 0

    # Chuyển phương thức sang Theo m² -> grand_total_vnd phải bám theo m²
    sm.quote_pricing_method = QUOTE_PRICING_METHODS[1]
    bd = compute_detailed_quote_breakdown(sm, total_floor_area_m2=pf["total_floor_area_m2"])
    assert bd["grand_total_vnd"] == m2_s["grand_total_vnd"]
    assert bd["boq_grand_total_vnd"] > bd["direct_subtotal_vnd"]  # có cộng điều kiện TC + chi phí chung + dự phòng

    # Lưu/nạp qua .boq giữ nguyên 100% các trường mới
    raw = serialize_project_bytes(info, BuildingGeometry(), ProjectResults())
    loaded, _, _ = load_project_from_bytes(raw)
    lsm = loaded.site_management
    assert lsm.quote_project_type == "Sửa chữa – Cải tạo"
    assert lsm.quote_condition_factor == 1.12
    assert lsm.quote_overhead_pct == 5.0
    assert lsm.quote_contingency_pct == 5.0
    assert len(lsm.quote_area_items) == len(sm.quote_area_items)
    assert lsm.quote_items[0].norm_code == sm.quote_items[0].norm_code
    assert lsm.quote_items[0].labor_unit_price_vnd == sm.quote_items[0].labor_unit_price_vnd
    assert build_quote_item_from_norm("SC.07", 20.0).labor_unit_price_vnd > 0
