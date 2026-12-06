"""Kiểm thử Đợt 45A — Bóc tách Báo giá Chi tiết theo từng Tầng & Cấu kiện (Móng/Cột/Dầm-Sàn/Thang), Bật/Tắt hạng mục & Cập nhật giá hàng loạt."""

from __future__ import annotations

from core.boq import BOQSettings
from core.boq.boq_aggregator import aggregate_project_boq
from core.quote_norms_engine import (
    CONSTRUCTION_NORM_CATALOG,
    apply_bulk_unit_price_update,
    compute_detailed_quote_breakdown,
    generate_floor_detailed_new_build_items,
    generate_floor_detailed_renovation_items,
)
from core.site_management import resolve_effective_site_profile
from models.geometry_model import BuildingGeometry
from models.project_model import ProjectInfo
from models.result_model import ProjectResults
from utils.project_io import load_project_from_bytes, serialize_project_bytes


def test_dot45a_linked_boq_splits_by_floor_and_element_with_100pct_conservation():
    """Chế độ linked tách riêng BT/Thép/VK Móng, Cột, Dầm–Sàn chung theo từng tầng và bảo toàn 100% khối lượng Bước 5."""
    assert len(CONSTRUCTION_NORM_CATALOG) >= 48

    info = ProjectInfo()
    info.ensure_story_layouts()
    res = ProjectResults()
    boq = aggregate_project_boq(info, res, BOQSettings())

    info.site_management.mode = "linked"
    pf = resolve_effective_site_profile(info, boq_report=boq)
    items = generate_floor_detailed_new_build_items(info, boq, pf, default_multiplier=1.0, high_floor_labor_pct=5.0)

    # Có đủ tách riêng Móng, Cột, Dầm – Sàn cho cả Bê tông, Cốt thép, Ván khuôn
    names = [q.item_name for q in items]
    zones = {q.floor_zone for q in items}
    assert "Móng & Ngầm" in zones
    assert "Tầng 1" in zones and "Tầng 2" in zones
    assert any("BT Móng" in n for n in names)
    assert any("BT Cột" in n for n in names)
    assert any("BT Dầm – Sàn" in n for n in names)
    assert any("Thép Móng" in n for n in names)
    assert any("Thép Cột" in n for n in names)
    assert any("Thép Dầm – Sàn" in n for n in names)
    assert any("VK Cột" in n for n in names)
    assert any("VK Dầm – Sàn" in n for n in names)

    # Bảo toàn 100% khối lượng so với Bước 5
    tot_c_boq = sum(x.gross_qty for x in boq.concrete_items)
    tot_r_boq = sum(x.gross_qty for x in boq.rebar_items)
    tot_f_boq = sum(x.gross_qty for x in boq.formwork_items)

    tot_c_q = sum(q.base_qty for q in items if q.boq_link_key == "concrete")
    tot_r_q = sum(q.base_qty for q in items if q.boq_link_key == "rebar")
    tot_f_q = sum(q.base_qty for q in items if q.boq_link_key == "formwork")

    assert abs(tot_c_q - tot_c_boq) < 0.25, f"Lệch tổng BT: {tot_c_q} vs {tot_c_boq}"
    assert abs(tot_r_q - tot_r_boq) < 2.0, f"Lệch tổng Thép: {tot_r_q} vs {tot_r_boq}"
    assert abs(tot_f_q - tot_f_boq) < 0.5, f"Lệch tổng VK: {tot_f_q} vs {tot_f_boq}"

    # Phụ cấp lên tầng cao 5%/tầng từ Tầng 3: nhân công BT Cột Tầng 3 > Tầng 1
    c_t1 = next(q for q in items if q.norm_code == "AF.11212" and q.floor_zone == "Tầng 1")
    c_t3 = next((q for q in items if q.norm_code == "AF.11212" and q.floor_zone == "Tầng 3"), None)
    if c_t3 is not None:
        assert c_t3.labor_unit_price_vnd > c_t1.labor_unit_price_vnd


def test_dot45a_included_toggle_bulk_price_update_renovation_and_boq_roundtrip():
    """Kiểm tra tích Bật/Tắt hạng mục, cập nhật giá hàng loạt mọi tầng, mẫu Cải tạo theo tầng & lưu/mở file .boq."""
    info = ProjectInfo()
    info.ensure_story_layouts()
    sm = info.site_management
    sm.mode = "standalone"
    pf = resolve_effective_site_profile(info)
    sm.quote_items = generate_floor_detailed_renovation_items(pf, default_multiplier=1.0)

    zones = {q.floor_zone for q in sm.quote_items}
    assert "Chung / Chuẩn bị" in zones
    assert "Tầng 1" in zones and "Tầng 2" in zones
    assert "Mái / Sân thượng" in zones

    # Tắt 1 hạng mục -> tổng tiền giảm đúng bằng thành tiền dòng đó & excluded_count == 1
    bd_before = compute_detailed_quote_breakdown(sm)
    target = sm.quote_items[0]
    expected_drop = target.total_vnd
    assert expected_drop > 0
    target.included = False
    bd_after = compute_detailed_quote_breakdown(sm)
    assert bd_after["excluded_count"] == 1
    assert bd_after["direct_subtotal_vnd"] == bd_before["direct_subtotal_vnd"] - expected_drop
    assert len(bd_after["floor_totals"]) >= 3

    # Cập nhật hàng loạt đơn giá lát gạch nền AK.51222 trên toàn bộ các tầng kèm phụ cấp tầng cao 5%
    n_upd = apply_bulk_unit_price_update(
        sm,
        match_norm_code="AK.51222",
        material_price_vnd=400_000.0,
        labor_price_vnd=160_000.0,
        machine_price_vnd=15_000.0,
        high_floor_labor_pct=5.0,
        num_stories=4,
    )
    assert n_upd >= 3
    tile_t1 = next(q for q in sm.quote_items if q.norm_code == "AK.51222" and q.floor_zone == "Tầng 1")
    tile_t3 = next(q for q in sm.quote_items if q.norm_code == "AK.51222" and q.floor_zone == "Tầng 3")
    assert tile_t1.material_unit_price_vnd == 400_000.0
    assert tile_t1.labor_unit_price_vnd == 160_000.0
    assert tile_t3.labor_unit_price_vnd == 168_000.0  # +5% tầng 3

    # Lưu/nạp .boq giữ nguyên floor_zone, included, quote_high_floor_pct, quote_show_split_in_export
    sm.quote_high_floor_pct = 5.0
    sm.quote_show_split_in_export = False
    raw = serialize_project_bytes(info, BuildingGeometry(), ProjectResults())
    loaded, _, _ = load_project_from_bytes(raw)
    assert loaded.site_management.quote_high_floor_pct == 5.0
    assert loaded.site_management.quote_show_split_in_export is False
    assert loaded.site_management.quote_items[0].included is False
    assert loaded.site_management.quote_items[0].floor_zone == "Chung / Chuẩn bị"
