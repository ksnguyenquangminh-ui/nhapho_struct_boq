"""Kiểm thử hồi quy Đợt 37C — Chuẩn hóa Tầng hầm SSOT & Hình học nằm gọn trong lưới trục."""

from __future__ import annotations

from pathlib import Path

import pytest

from core.design.basement_design import design_basement_system
from models.project_model import ProjectInfo
from ui.components.model_3d_scene import _build_scene_core
from ui.components.p2_pro_widgets import calc_basement_earth_water_summary
from utils.layered_plan_substructure import plot_substructure_elevation_2d
from utils.plotting_plans_grid import plot_master_grid_elevation, plot_master_grid_plan

REPO_ROOT = Path(__file__).resolve().parent.parent


def _make_basement_project() -> ProjectInfo:
    info = ProjectInfo()
    info.ensure_story_layouts()
    info.basement.enabled = True
    info.basement.mode = "ban_ham"
    info.basement.clear_height_m = 2.40
    info.basement.buried_depth_m = 1.60
    info.basement.wall_thick_mm = 250
    info.basement.bottom_slab_mm = 300
    info.basement.has_ramp = True
    info.basement.ramp_length_m = 6.0
    info.basement.ramp_width_m = 2.8
    info.basement.ramp_slab_mm = 180
    info.basement.water_table_depth_m = -1.0
    info.soil.groundwater_depth_m = 1.2
    info.ensure_story_layouts()
    return info


def test_dot37c_basement_plan_and_elevation_stay_within_grid_bounds():
    """Vách & bản đáy tầng hầm trên Mặt bằng và Mặt đứng Bước 1 không được nhảy ra ngoài lưới trục."""
    info = _make_basement_project()
    max_x = float(info.grid.total_width_m)
    max_y = float(info.grid.total_length_m)

    fig_plan = plot_master_grid_plan(info, dark_bg=True)
    rect_shapes_plan = [s for s in fig_plan.layout.shapes if s.type == "rect"]
    assert rect_shapes_plan
    for s in rect_shapes_plan:
        assert float(s.x0) >= -1e-6, f"Shape trên mặt bằng bị lòi trái ra ngoài trục: x0={s.x0}"
        assert float(s.x1) <= max_x + 1e-6, f"Shape trên mặt bằng bị lòi phải ra ngoài trục: x1={s.x1} > {max_x}"
        assert float(s.y0) >= -1e-6, f"Shape trên mặt bằng bị lòi trước ra ngoài trục: y0={s.y0}"
        assert float(s.y1) <= max_y + 1e-6, f"Shape trên mặt bằng bị lòi sau ra ngoài trục: y1={s.y1} > {max_y}"

    for direction, max_h in (("X", max_x), ("Y", max_y)):
        fig_el = plot_master_grid_elevation(info, direction=direction, dark_bg=True)
        rect_el = [s for s in fig_el.layout.shapes if s.type == "rect"]
        assert rect_el
        for s in rect_el:
            assert float(s.x0) >= -1e-6, f"Mặt đứng phương {direction} bị lòi trái: x0={s.x0}"
            assert float(s.x1) <= max_h + 1e-6, f"Mặt đứng phương {direction} bị lòi phải: x1={s.x1} > {max_h}"


def test_dot37c_basement_3d_scene_stays_within_grid_bounds():
    """Bản đáy và 4 vách tầng hầm trong 3D Scene phải nằm trọn trong [0..max_x] × [0..max_y]."""
    info = _make_basement_project()
    max_x = float(info.grid.total_width_m)
    max_y = float(info.grid.total_length_m)

    payload = _build_scene_core(info)
    cat = None
    for item in (payload if isinstance(payload, tuple) else (payload,)):
        if isinstance(item, dict) and "BSM-SLAB" in item:
            cat = item
            break
        if isinstance(item, list) and any(isinstance(x, dict) and x.get("uid") == "BSM-SLAB" for x in item):
            cat = {x["uid"]: x for x in item if isinstance(x, dict) and "uid" in x}
            break
    assert cat is not None, "Không tìm thấy catalog chứa BSM-SLAB trong kết quả _build_scene_core"
    for uid in ("BSM-SLAB", "BSM-WALL-L", "BSM-WALL-R", "BSM-WALL-F", "BSM-WALL-B"):
        assert uid in cat
        x0, y0, _z0, x1, y1, _z1 = cat[uid]["bbox"]
        assert x0 >= -1e-6 and x1 <= max_x + 1e-6, f"{uid} vuot bien X: [{x0}, {x1}] vs [0, {max_x}]"
        assert y0 >= -1e-6 and y1 <= max_y + 1e-6, f"{uid} vuot bien Y: [{y0}, {y1}] vs [0, {max_y}]"


def test_dot37c_substructure_tab_has_no_duplicate_basement_geometry_widgets():
    """Mục 5. Phần ngầm không được lặp lại 7 widget khai báo hình học chính của Tab 1.1."""
    src = "\n".join((REPO_ROOT / _fp).read_text(encoding="utf-8") for _fp in ("ui/components/p1_substructure_tab.py", "ui/components/p1_substructure_helpers.py", "ui/components/p1_substructure_fnd_panel.py", "ui/components/p1_substructure_beams_panel.py"))
    for dup_key in (
        "sub_bm_en_",
        "sub_bm_mode_",
        "sub_bm_ch_",
        "sub_bm_bd_",
        "sub_bm_tw_",
        "sub_bm_tb_",
        "sub_bm_ramp_",
    ):
        assert dup_key not in src, f"Còn widget tầng hầm trùng lặp trong p1_substructure_tab.py: {dup_key}"
    # Hình học ram dốc nằm ở Tab 5; áp lực đất–nước & MNN tầng hầm đã tách riêng sang Bước 2 (p2_basement_tab.py)
    assert "sub_bm_rt_" in src
    for moved_key in ("sub_bm_zw_auto_", "sub_bm_q_", "sub_bm_phi_", "sub_bm_up_"):
        assert moved_key not in src, f"Widget tải trọng hầm {moved_key} phải chuyển sang Bước 2"
    p2_bm_src = (REPO_ROOT / "ui/components/p2_basement_tab.py").read_text(encoding="utf-8")
    for moved_key in ("sub_bm_zw_auto_", "sub_bm_q_", "sub_bm_phi_", "sub_bm_up_"):
        assert moved_key in p2_bm_src, f"Thiếu widget tải trọng hầm {moved_key} ở Bước 2"


def test_dot37c_basement_step2_summary_syncs_with_step4_design_engine():
    """Tóm tắt áp lực đất/nước Bước 2 phải khớp cột nước đẩy nổi & Ke với lõi thiết kế Bước 4."""
    info = _make_basement_project()
    b4 = design_basement_system(info)
    b2 = calc_basement_earth_water_summary(info, total_dead_std_kN=3500.0)
    assert b2 is not None
    assert b2["Ke"] == pytest.approx(b4.Ke_used, abs=0.002)
    assert b2["hw_m"] == pytest.approx(b4.water_head_uplift_m, abs=0.01)
    assert b2["uplift_kN"] == pytest.approx(b4.uplift_force_kN, rel=0.01)
    assert b4.bottom_concrete_m3 == pytest.approx(
        info.grid.total_width_m * info.grid.total_length_m * (info.basement.bottom_slab_mm / 1000.0),
        abs=0.05,
    )
