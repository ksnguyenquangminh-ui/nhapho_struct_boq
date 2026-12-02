"""Kiểm thử tích hợp Giai đoạn 2 & 3: Cao độ Tầng hầm–Móng–Giằng móng–Hố pit, Cột hầm Bước 1→4 & Trừ lỗ mở giếng Thang máy."""

from __future__ import annotations

import math

from core.analysis.building_analysis import analyze_full_building
from core.analysis.load_transfer import build_full_load_transfer_report
from core.analysis.space_frame_analysis import analyze_full_building_3d
from core.design.preliminary_sizing import (
    apply_detailed_preliminary_to_project,
    calc_preliminary_sizing,
)
from core.loads.dead_live_load import get_default_finishing_layers
from models.project_model import ProjectInfo
from models.substructure_model import resolve_substructure_beams, get_or_sync_substructure_config, sync_foundation_depth_with_neck
from ui.components.model_3d_viewer import build_building_3d_model_with_catalog
from ui.components.p4_design_helpers import design_neck_columns_and_tie_beams


def test_stage2_basement_elevations_columns_fem_2d_3d_and_step4() -> None:
    """Khi bật Tầng hầm + Thang máy: cao độ Móng/Giằng móng/Hố pit đúng thực tế, có Cột hầm Bước 1→4 & bảo toàn FEM 2D/3D."""
    info = ProjectInfo()
    info.ensure_story_layouts()
    info.basement.enabled = True
    info.basement.mode = "ban_ham"
    info.basement.clear_height_m = 2.50
    info.basement.buried_depth_m = 1.80
    info.basement.bottom_slab_mm = 300
    info.elevator.enabled = True
    info.elevator.inside_stair_u3 = False
    info.elevator.bay_ix = 0
    info.elevator.bay_iy = 0
    info.elevator.pit_depth_m = 1.40
    info.elevator.pit_slab_mm = 250

    layers = get_default_finishing_layers()

    # 1. Cao độ Phần ngầm: đỉnh Móng & Giằng móng phải hạ xuống cốt -(2.50 + 0.30) = -2.80 m
    df_eff = sync_foundation_depth_with_neck(info)
    assert math.isclose(df_eff, 2.80, abs_tol=1e-3)
    sub_cfg = get_or_sync_substructure_config(info)
    res_sub = resolve_substructure_beams(sub_cfg, neck_column_height_m=df_eff)
    assert math.isclose(res_sub.z_tie_m, -2.80, abs_tol=1e-3)
    assert math.isclose(res_sub.z_plinth_m, 0.0, abs_tol=1e-3)

    # 2. Bước 1 Sơ bộ & Áp tiết diện riêng cho Cột tầng hầm (story_index=-1, mã CH-...)
    prelim = calc_preliminary_sizing(info, finishing_layers=layers)
    bm_cols = [el for el in prelim.detailed_elements if el.category == "Cột" and el.story_index == -1]
    assert len(bm_cols) == len(info.grid.x_labels) * len(info.grid.y_labels)
    assert all(el.element_id.startswith("CH-") for el in bm_cols)
    first_bm_uid = bm_cols[0].uid
    apply_detailed_preliminary_to_project(info, {first_bm_uid: (300, 400)}, prelim)
    first_ax = first_bm_uid.split(":")[-1]
    assert info.get_basement_column_section_mm(first_ax) == (300, 400)

    # 3. Mô hình 3D: Móng & Giằng móng nằm dưới đáy hầm (-2.80m), Cột hầm CH-* từ -2.50 -> 0.00, Hố pit âm dưới sàn hầm (-2.50 -> -4.15m)
    _, catalog = build_building_3d_model_with_catalog(info, show_foundations=True, show_columns=True, show_beams=True)
    cat_by_uid = {el["uid"]: el for el in catalog}
    assert f"CH-{first_ax}" in cat_by_uid
    assert not any(uid.startswith("NECK-") for uid in cat_by_uid)
    ch_bb = cat_by_uid[f"CH-{first_ax}"]["bbox"]
    assert math.isclose(ch_bb[2], -2.50, abs_tol=1e-3) and math.isclose(ch_bb[5], 0.0, abs_tol=1e-3)

    fnd_els = [el for el in catalog if el["uid"].startswith("FND-")]
    assert len(fnd_els) > 0
    assert all(math.isclose(el["bbox"][5], -2.80, abs_tol=1e-3) for el in fnd_els)

    pit_bb = cat_by_uid["ELEV-PIT"]["bbox"]
    assert math.isclose(pit_bb[5], -2.50, abs_tol=1e-3)
    assert math.isclose(pit_bb[2], -2.50 - 1.40 - 0.25, abs_tol=1e-3)

    # 4. FEM 2D & 3D: dựng đúng cột hầm CH-* cao 2.50 m, bảo toàn tải đứng & thiết kế thép Bước 4
    res2d = analyze_full_building(info, finishing_layers=layers, include_wind=True, use_wall_layout=True)
    res3d = analyze_full_building_3d(info, finishing_layers=layers, include_wind=True, use_wall_layout=True, rigid_diaphragm=True, res2d_ref=res2d)

    assert len(res2d.all_neck_column_envelopes) == len(bm_cols)
    assert len(res3d.all_neck_column_envelopes) == len(bm_cols)
    assert all(c.member_id.startswith("CH-") and math.isclose(c.height_m, 2.50, abs_tol=1e-2) for c in res2d.all_neck_column_envelopes)
    assert all(c.member_id.startswith("CH-") and math.isclose(c.height_m, 2.50, abs_tol=1e-2) for c in res3d.all_neck_column_envelopes)
    assert res3d.lt_vs_fem_diff_pct < 0.35

    bm_col_res, _ = design_neck_columns_and_tie_beams(info, res3d, [], psi_val=0.8)
    assert len(bm_col_res) == len(bm_cols)
    assert all(r["col_id"].startswith("CH-") and math.isclose(float(r["height_m"]), 2.50, abs_tol=1e-2) for r in bm_col_res)


def test_stage3_standalone_elevator_void_deduction_in_slab_and_loads() -> None:
    """Khi thang máy đặt ở ô lưới riêng: tự động trừ diện tích lỗ mở sàn giếng thang trong Truyền tải, Sàn Bước 4 & FEM 3D."""
    layers = get_default_finishing_layers()

    info_off = ProjectInfo()
    info_off.stairwell.enabled = False
    info_off.elevator.enabled = False
    info_off.ensure_story_layouts()
    lt_off = build_full_load_transfer_report(info_off, finishing_layers=layers)
    s0_off = next(s for s in lt_off.slab_items if s.story_index == 0 and s.bay_key == "0-0")

    info_on = ProjectInfo()
    info_on.stairwell.enabled = False
    info_on.elevator.enabled = True
    info_on.elevator.inside_stair_u3 = False
    info_on.elevator.bay_ix = 0
    info_on.elevator.bay_iy = 0
    info_on.elevator.shaft_w_m = 1.60
    info_on.elevator.shaft_l_m = 1.60
    info_on.ensure_story_layouts()
    lt_on = build_full_load_transfer_report(info_on, finishing_layers=layers)
    s0_on = next(s for s in lt_on.slab_items if s.story_index == 0 and s.bay_key == "0-0")

    expected_void = 1.60 * 1.60
    assert math.isclose(s0_off.area_m2 - s0_on.area_m2, expected_void, abs_tol=0.05)

    geom_on = info_on.analyze_bay_stairwell_geometry(0, 0, 0)
    assert math.isclose(geom_on["elevator_opening_area_m2"], expected_void, abs_tol=0.05)
    assert math.isclose(geom_on["net_area_m2"], s0_off.area_m2 - expected_void, abs_tol=0.05)

    res3d_on = analyze_full_building_3d(info_on, finishing_layers=layers, include_wind=False, use_wall_layout=True)
    assert res3d_on.lt_vs_fem_diff_pct < 0.35
