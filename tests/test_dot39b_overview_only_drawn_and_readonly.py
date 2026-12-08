"""Kiểm thử hồi quy Đợt 39B — Tab Sơ bộ toàn nhà chỉ tổng hợp cấu kiện đã vẽ, chỉ đọc, có nút quay về tab & đồng bộ móng sau xác nhận."""

from __future__ import annotations

from pathlib import Path

from core.design.preliminary_sizing import calc_preliminary_sizing
from models.project_model import ProjectInfo
from ui.components.model_3d_scene import _build_scene_core
from ui.components.p1_overview_helpers import (
    build_overview_foundation_rows,
    build_overview_substructure_beam_rows,
    filter_drawn_prelim_elements,
    get_drawn_summary_status,
)
from ui.components.p1_substructure_tab import suggest_substructure_by_stories
from utils.overview_cad_2d import plot_overview_elevation_cad_2d, plot_overview_plan_cad_2d

REPO_ROOT = Path(__file__).resolve().parent.parent


def test_dot39b_overview_empty_when_nothing_drawn_and_3d_only_drawn():
    """Khi chưa vẽ Cột/Dầm/Sàn và chưa đề xuất Móng: Tab Sơ bộ toàn nhà & 3D (only_drawn=True) không tự sinh cấu kiện."""
    info = ProjectInfo()
    info.stairwell.enabled = False
    info.ensure_story_layouts()
    rep = calc_preliminary_sizing(info)

    filtered = filter_drawn_prelim_elements(info, rep.detailed_elements)
    assert filtered["col"] == []
    assert filtered["beam"] == []
    assert filtered["slab"] == []
    assert filtered["fnd"] == []

    assert build_overview_foundation_rows(info) == []
    sub_rows, _ = build_overview_substructure_beam_rows(info)
    assert sub_rows == []

    stat = get_drawn_summary_status(info)
    assert stat["has_any_drawn"] is False
    assert len(stat["missing_labels"]) >= 4

    _, catalog_drawn, _ = _build_scene_core(info, only_drawn=True)
    groups_drawn = {el["group"] for el in catalog_drawn}
    assert not (groups_drawn & {"col", "beam", "slab", "slab1", "balcony", "fnd", "tie", "plinth"})

    _, catalog_full, _ = _build_scene_core(info, only_drawn=False)
    assert len(catalog_full) > 20

    fig_p = plot_overview_plan_cad_2d(info, floor_key="story_0", only_drawn=True)
    fig_g = plot_overview_plan_cad_2d(info, floor_key="ground", only_drawn=True)
    fig_s = plot_overview_plan_cad_2d(info, floor_key="substructure", only_drawn=True)
    fig_e = plot_overview_elevation_cad_2d(info, cut_direction="X", only_drawn=True)
    assert fig_p is not None and fig_g is not None and fig_s is not None and fig_e is not None


def test_dot39b_overview_reflects_only_drawn_stories_and_updated_foundation():
    """Vẽ tầng nào chỉ tổng hợp & dựng 3D đúng tầng đó; thay đổi 1 móng ở Tab 5 tự cập nhật bảng tổng hợp Móng."""
    info = ProjectInfo()
    info.soil.foundation_type = "Móng đơn"
    info.ensure_story_layouts()
    rep = calc_preliminary_sizing(info)

    info.set_column_draw_confirmed(0, True)
    info.beam_draw_confirmed["0"] = True

    filtered = filter_drawn_prelim_elements(info, rep.detailed_elements)
    assert len(filtered["col"]) > 0
    assert all(el.story_index == 0 for el in filtered["col"])
    assert len(filtered["beam"]) > 0
    assert all(el.story_index == 0 for el in filtered["beam"])
    assert filtered["slab"] == []

    _, cat_3d, _ = _build_scene_core(info, only_drawn=True)
    col_uids = [el["uid"] for el in cat_3d if el["group"] == "col"]
    assert any(u.endswith("-S1") for u in col_uids)
    assert not any(u.endswith("-S2") for u in col_uids)

    suggest_substructure_by_stories(info)
    fnd_rows_before = build_overview_foundation_rows(info)
    assert len(fnd_rows_before) > 0

    it0 = info.soil.foundation_layout["items"][0]
    it0["b_m"] = 2.35
    it0["l_m"] = 2.55
    it0["h_m"] = 0.65
    it0["position_override"] = "corner"
    fnd_rows_after = build_overview_foundation_rows(info)
    row0 = next(r for r in fnd_rows_after if r["Ký hiệu"] == it0["code"])
    assert row0["Đế B×L×H (m)"] == "2.35×2.55×0.65"
    assert row0["Vị trí"] == "Móng góc"


def test_dot39b_overview_ui_is_readonly_with_jump_buttons():
    """Tab 6 trong p1_input_workspace.py không dùng _render_prelim_category_tab để sửa và có đủ 5 nút quay về tab."""
    src = (REPO_ROOT / "ui/components/p1_input_workspace.py").read_text(encoding="utf-8")
    ov_part = src.split("# --- SUB 6: SƠ BỘ TOÀN NHÀ")[1].split("# Bản đồ xem trước kích thước")[0]
    assert "_render_prelim_category_tab(" not in ov_part
    for btn_key in ("ov_edit_col_", "ov_edit_beam_", "ov_edit_slab_", "ov_edit_stair_", "ov_edit_sub_"):
        assert btn_key in ov_part, f"Thiếu nút quay về tab {btn_key} ở Tab Sơ bộ toàn nhà"
    panels_src = (REPO_ROOT / "ui/components/p1_workspace_panels.py").read_text(encoding="utf-8")
    assert "only_drawn=True" in (src + "\n" + panels_src)
