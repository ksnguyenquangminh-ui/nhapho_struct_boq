"""Kiểm thử Đợt 82: Cổng Nạp Mô hình từ Sơ bộ toàn nhà (Smart Sync), Catalog Thiết bị Điện & Zoom/Pan."""

from __future__ import annotations

import copy

from core.mep import (
    build_mep_input_from_project,
    compute_structure_mep_sync_sig,
    run_full_mep_design,
    smart_sync_mep_input_from_project,
)
from core.mep.mep_equipment_catalog import MEP_ELECTRICAL_CATALOG
from core.room_function_catalog import sync_bay_function_to_load_config
from models.project_model import ProjectInfo
from ui.components.mep_diagrams_elec import plot_electrical_sld, plot_lighting_floor_plan


def test_structure_to_mep_readonly_and_smart_sync() -> None:
    info = ProjectInfo()
    info.ensure_story_layouts()
    # Gắn công năng ô ghép Cầu thang + WC cho tầng 2 (stories[0]) và kiểm tra không mutate khi đọc
    sync_bay_function_to_load_config(info.stories[0], "0-1", "cau_thang_wc", overwrite_custom=True)
    snap_before = copy.deepcopy(info.to_dict())

    sig1 = compute_structure_mep_sync_sig(info)
    mep_in = build_mep_input_from_project(info)
    assert info.to_dict() == snap_before, "build_mep_input_from_project không được mutate ProjectInfo!"
    assert mep_in.struct_sync_sig == sig1
    assert len(mep_in.wall_segments) > 0

    # Ô ghép Cầu thang + WC phải được tự tách thành Sảnh thang và WC ở Tầng 2 (story_index=1)
    t2_rooms = [r for r in mep_in.rooms if r.story_index == 1]
    assert any(r.room_type == "stair_hall" for r in t2_rooms)
    assert any(r.room_type == "wc" for r in t2_rooms)

    # Người dùng thêm bộ sạc EV 7kW vào phòng đầu tiên Tầng 1, sau đó đổi công năng ô khác -> Smart Sync phải giữ nguyên EV
    rm_t1_0 = next(r for r in mep_in.rooms if r.story_index == 0 and r.bay_key == "0-0")
    rm_t1_0.electrical_devices["ev_charger_7kw"] = 1

    sync_bay_function_to_load_config(info.stories[0], "0-0", "phong_tho_lam_viec", overwrite_custom=True)
    sig2 = compute_structure_mep_sync_sig(info)
    assert sig2 != sig1

    mep_synced = smart_sync_mep_input_from_project(info, mep_in)
    rm_t1_0_after = next(r for r in mep_synced.rooms if r.story_index == 0 and r.bay_key == "0-0")
    assert rm_t1_0_after.electrical_devices.get("ev_charger_7kw") == 1

    full_res = run_full_mep_design(mep_synced)
    assert full_res.can_release is True
    all_c = [c for p in full_res.electrical.db_panels for c in p.circuits]
    assert any(c.category == "ev_charger" and c.rcd_ma == 30 for c in all_c)


def test_catalog_size_and_pan_zoom_enabled() -> None:
    assert len(MEP_ELECTRICAL_CATALOG) >= 20
    info = ProjectInfo()
    mep_in = build_mep_input_from_project(info)
    res = run_full_mep_design(mep_in)
    assert plot_electrical_sld(res.electrical).layout.dragmode == "pan"
    assert plot_lighting_floor_plan(mep_in, res.electrical, 0).layout.dragmode == "pan"
