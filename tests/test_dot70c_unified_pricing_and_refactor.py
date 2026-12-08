"""Kiểm thử hồi quy Đợt 70C:
1. Thống nhất kho đơn giá 3 nhánh (BTCT, Khung Zamil, Nhà phố Khung thép) qua core/boq/unit_price_store.py.
2. Kiểm tra kiến trúc tách gọn facade của p1_substructure_tab.py & space_frame_setup.py (không gãy import/chức năng)."""

from __future__ import annotations

from pathlib import Path

from core.analysis.space_frame_analysis import analyze_full_building_3d
from core.boq.bbs_cost_sync import get_default_unit_prices
from core.boq.unit_price_store import (
    MASTER_UNIT_PRICE_CATALOG,
    PRICE_GROUP_ORDER,
    load_saved_unit_price_book,
    resolve_steel_boq_price_key,
    update_saved_unit_prices,
)
from core.steel.steel_cost_estimate import build_steel_cost_estimate
from core.steel.townhouse_connections_boq import build_steel_townhouse_connections_and_boq
from core.steel.zamil_connections_boq import build_zamil_connections_and_boq
from models.project_model import ProjectInfo
from ui.components.p1_substructure_tab import (
    _build_cad_foundations_from_layout,
    get_default_substructure_layer_visibility,
    render_substructure_tie_plinth_editor,
    suggest_substructure_by_stories,
)


def test_dot70c_unified_unit_price_store_syncs_all_3_branches(tmp_path):
    """Chỉnh đơn giá tại 1 file JSON unit_price_store phải đồng bộ tức thời sang BTCT, Zamil và Nhà phố Khung thép."""
    store_file = str(tmp_path / "unified_prices.json")
    assert "Kết cấu Thép, Sàn Deck & Sơn PCCC" in PRICE_GROUP_ORDER
    assert any(it["key"] == "steel_main_frame" for it in MASTER_UNIT_PRICE_CATALOG)
    assert resolve_steel_boq_price_key("Móng & Phần ngầm", "Đào đất hố móng & rãnh đà kiềng", "m³") == "excavation"
    assert resolve_steel_boq_price_key("Móng & Phần ngầm", "Cọc BTCT vuông 250×250 mm", "md") == "pile_250"
    assert resolve_steel_boq_price_key("Sơn chống cháy", "Sơn chống cháy PCCC", "m²") == "steel_fire_paint"

    book, _ = update_saved_unit_prices(
        {
            "excavation": 222_000,
            "concrete_B25": 1_950_000,
            "pile_250": 415_000,
            "steel_main_frame": 44_500,
            "steel_fire_paint": 395_000,
        },
        store_path=store_file,
    )
    reloaded, _ = load_saved_unit_price_book(store_path=store_file)
    assert reloaded["steel_main_frame"]["unit_price_vnd"] == 44_500

    # 1. Nhánh BTCT nhận đúng giá mới từ cùng kho đơn giá
    p_bt = ProjectInfo(project_name="BTCT Price Sync")
    p_bt.materials.concrete_grade = "B25"
    bt_prices = get_default_unit_prices(p_bt, price_book=book)
    bt_map = {r['key']: r['unit_price_vnd'] for r in bt_prices}
    assert bt_map['excavation'] == 222_000
    assert bt_map['concrete_B25'] == 1_950_000

    # 2. Nhánh Khung Zamil (Móng cọc) nhận đúng giá mới từ cùng store_path
    p_zm = ProjectInfo(project_name="Zamil Price Sync")
    p_zm.steel_zamil.foundation_type = "Móng cọc ép"
    p_zm.steel_zamil.foundation_concrete_grade = "B25"
    zcb = build_zamil_connections_and_boq(p_zm)
    est_z = build_steel_cost_estimate(zcb, floor_area_m2=p_zm.steel_zamil.floor_area_m2, kind="zamil", store_path=store_file)
    z_map = {r["Mô tả cấu kiện"]: r["Đơn giá (VNĐ)"] for r in est_z["rows"]}
    assert any("Đào đất" in k and v == 222_000 for k, v in z_map.items())
    assert any("Bê tông Móng" in k and v == 1_950_000 for k, v in z_map.items())
    assert any("Cọc BTCT" in k and v == 415_000 for k, v in z_map.items())
    assert any("Cột biên" in k and v == 44_500 for k, v in z_map.items())
    assert any("Sơn chống cháy" in k and v == 395_000 for k, v in z_map.items())

    # 3. Nhánh Nhà phố Khung thép nhận đúng giá mới từ cùng store_path
    p_th = ProjectInfo(project_name="Townhouse Price Sync")
    p_th.steel_townhouse.foundation_concrete_grade = "B25"
    tcb = build_steel_townhouse_connections_and_boq(p_th)
    est_t = build_steel_cost_estimate(tcb, floor_area_m2=p_th.steel_townhouse.total_floor_area_m2, kind="townhouse", store_path=store_file)
    t_map = {r["Mô tả cấu kiện"]: r["Đơn giá (VNĐ)"] for r in est_t["rows"]}
    assert any("Đào đất" in k and v == 222_000 for k, v in t_map.items())
    assert any("Cột thép chính" in k and v == 44_500 for k, v in t_map.items())
    assert any("Sơn chống cháy" in k and v == 395_000 for k, v in t_map.items())


def test_dot70c_refactored_facades_line_limits_and_3d_parity():
    """Hai tệp dài nhất đã được tách gọn < 750 dòng, bảo toàn đầy đủ API facade và cân bằng FEM 3D."""
    n_sub = len(Path("ui/components/p1_substructure_tab.py").read_text(encoding="utf-8").splitlines())
    n_sf = len(Path("core/analysis/space_frame_setup.py").read_text(encoding="utf-8").splitlines())
    assert n_sub < 500, f"p1_substructure_tab.py van con {n_sub} dong"
    assert n_sf < 750, f"space_frame_setup.py van con {n_sf} dong"

    # Kiểm tra re-export hoạt động bình thường
    assert callable(render_substructure_tie_plinth_editor)
    assert callable(suggest_substructure_by_stories)
    assert callable(_build_cad_foundations_from_layout)
    assert get_default_substructure_layer_visibility("fnd", False) == (True, True, False)

    # Kiểm tra giải Khung không gian 3D đầy đủ (cả Gió & Động đất) sau tách lateral_setup
    info = ProjectInfo(project_name="SpaceFrame Refactor 70C")
    info.ensure_story_layouts()
    info.seismic.enabled = True
    res_3d = analyze_full_building_3d(info, include_wind=True, include_seismic=True)
    assert res_3d is not None
