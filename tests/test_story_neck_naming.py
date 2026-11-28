"""Kiểm thử chuẩn đặt tên Tầng 1..N (Cách A), cột Ghi chú phạm vi và đồng bộ chiều cao Cổ móng."""

from core.boq import get_effective_neck_height_m
from models.geometry_model import BuildingGeometry
from models.project_model import (
    ProjectInfo,
    classify_building_grade_tt34,
    get_story_scope_note,
)
from models.result_model import ProjectResults
from ui.pages.p1_project_setup import _resize_stories_count
from utils.project_io import load_project_from_bytes, serialize_project_bytes


def test_default_4_story_names_and_scope_notes():
    info = ProjectInfo()
    assert [s.name for s in info.stories] == ["Tầng 1", "Tầng 2", "Tầng 3", "Tầng 4"]
    notes = [get_story_scope_note(info.stories, i) for i in range(len(info.stories))]
    assert notes == [
        "Tầng 1 → Tầng 2",
        "Tầng 2 → Tầng 3",
        "Tầng 3 → Tầng 4",
        "Tầng 4 → Tầng Mái",
    ]
    assert info.soil.foundation_neck_height_m == 1.0


def test_resize_stories_keeps_clean_tang_1_to_n_naming():
    info = ProjectInfo()
    _resize_stories_count(info, 3)
    assert [s.name for s in info.stories] == ["Tầng 1", "Tầng 2", "Tầng 3"]
    assert info.stories[-1].is_roof is True
    assert get_story_scope_note(info.stories, 2) == "Tầng 3 → Tầng Mái"

    _resize_stories_count(info, 5)
    assert [s.name for s in info.stories] == ["Tầng 1", "Tầng 2", "Tầng 3", "Tầng 4", "Tầng 5"]
    assert [s.is_roof for s in info.stories] == [False, False, False, False, True]


def test_neck_height_persists_syncs_boq_and_not_added_to_above_ground_H():
    info = ProjectInfo()
    h_before = info.total_height_m
    grade_before, _, _ = classify_building_grade_tt34(info)

    info.soil.foundation_neck_height_m = 1.35
    assert info.total_height_m == h_before
    assert classify_building_grade_tt34(info)[0] == grade_before
    assert get_effective_neck_height_m(info, avg_H_found=0.5) == 1.35

    raw = serialize_project_bytes(info, BuildingGeometry(), ProjectResults())
    loaded, _, _ = load_project_from_bytes(raw)
    assert loaded.soil.foundation_neck_height_m == 1.35
