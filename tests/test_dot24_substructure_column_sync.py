"""Kiểm thử Đợt 24: Móng, Giằng móng & Đà kiềng tự động căn theo cột hoạt động & bỏ tự căn ranh."""

from core.boq import BOQSettings, get_effective_foundations, get_story_columns_detailed
from models.project_model import GridSystem, ProjectInfo
from models.result_model import ProjectResults
from models.substructure_model import get_or_sync_substructure_config
from ui.components.foundation_plan_2d import (
    auto_align_foundations_from_columns,
    ensure_foundation_layout,
    flip_all_orientations,
)


def test_foundations_created_only_at_active_columns_and_auto_aligned():
    info = ProjectInfo(grid=GridSystem(x_spans_m=[4.0, 4.0], y_spans_m=[4.0, 4.0]))
    info.ensure_story_layouts()
    # Bỏ cột giữa 2-B và cột biên 2-C -> còn 7/9 cột
    info.column_layout["2-B"]["active"] = False
    info.column_layout["2-C"]["active"] = False

    layout = ensure_foundation_layout(info)
    axes = {it["axis"] for it in layout["items"]}
    assert len(layout["items"]) == 7
    assert "2-B" not in axes and "2-C" not in axes
    assert "1-A" in axes and "3-C" in axes

    # Cột góc 1-A tự căn biên 2 phương -> mép móng phẳng (0, 0)
    f_1a = next(it for it in layout["items"] if it["axis"] == "1-A")
    assert f_1a["ecc_x_m"] > 0.0 and f_1a["ecc_y_m"] > 0.0
    assert abs((f_1a["x_col"] + f_1a["ecc_x_m"]) - 0.5 * f_1a["b_m"]) < 0.05

    # Đảo hướng toàn bộ vẫn giữ tự căn theo cột (không nhảy về tâm trục)
    flip_all_orientations(info, layout)
    f_1a_after = next(it for it in layout["items"] if it["axis"] == "1-A")
    assert f_1a_after["ecc_x_m"] > 0.0 and f_1a_after["ecc_y_m"] > 0.0

    # Đặt đồng tâm rồi căn lại theo cột
    f_1a_after["concentric"] = True
    auto_align_foundations_from_columns(info, layout, force_non_concentric=False)
    assert f_1a_after["ecc_x_m"] == 0.0 and f_1a_after["ecc_y_m"] == 0.0
    auto_align_foundations_from_columns(info, layout, force_non_concentric=True)
    assert f_1a_after["ecc_x_m"] > 0.0 and f_1a_after["ecc_y_m"] > 0.0


def test_substructure_beams_skip_inactive_columns_and_align_to_edge():
    info = ProjectInfo(grid=GridSystem(x_spans_m=[4.0, 4.0], y_spans_m=[4.0, 4.0]))
    info.ensure_story_layouts()
    # Bỏ cột 1-B ở giữa trục biên trái 1 -> giằng móng dọc trục 1 phải nối thẳng A1-C1 (dài 8.0m) và căn biên trái (+b/2)
    info.column_layout["1-B"]["active"] = False

    cfg = get_or_sync_substructure_config(info)
    y_axis1_ties = [t for t in cfg.tie_pairs if t.axis_dir == "Y" and t.axis_line == "1"]
    assert len(y_axis1_ties) == 1
    assert y_axis1_ties[0].pair_id == "A1-C1"
    assert abs(y_axis1_ties[0].length_m - 8.0) < 1e-4
    assert y_axis1_ties[0].dx_off_m > 0.0  # Ép biên trái vào trong (+b/2)

    # BOQ cũng chỉ tính đúng 8 cột và 8 móng
    res = ProjectResults()
    boq_cols = get_story_columns_detailed(info, info.stories[0], 0, res, BOQSettings())
    boq_fnds = get_effective_foundations(info, res)
    assert len(boq_cols) == 8
    assert len(boq_fnds) == 8
    assert all(c["axis_id"] != "1-B" for c in boq_cols)
