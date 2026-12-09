"""Kiểm thử Đợt 81: Đưa Tường vào Bước 1 (sau Sàn) + Liên thông 2 chiều Công năng Ô sàn B1 <-> B2."""

from __future__ import annotations

from config.load_standards import LIVE_LOAD_PRESETS
from core.room_function_catalog import (
    ROOM_FUNCTION_CATALOG,
    ensure_story_bay_functions,
    get_slab_load_live_value,
    sync_bay_function_to_load_config,
)
from core.workflow_state import ORDERED_NODES, STEP1_INPUT_SUBTABS
from models.project_model import ProjectInfo


def test_step1_has_wall_subtab_right_after_slab() -> None:
    sub_ids = [k for k, _ in STEP1_INPUT_SUBTABS]
    assert sub_ids.index("wall") == sub_ids.index("slab") + 1
    assert ORDERED_NODES.index("step1_wall") == ORDERED_NODES.index("step1_slab") + 1


def test_all_room_functions_map_to_valid_live_load_presets() -> None:
    for spec in ROOM_FUNCTION_CATALOG.values():
        assert spec.usage_code in LIVE_LOAD_PRESETS


def test_two_way_room_function_sync_and_serialization() -> None:
    info = ProjectInfo()
    ensure_story_bay_functions(info)
    st0 = info.stories[0]

    sync_bay_function_to_load_config(st0, "0-0", "Phòng Bếp & Ăn", overwrite_custom=True)
    assert st0.bay_functions["0-0"] == "bep_an"
    assert get_slab_load_live_value(st0.bay_loads["0-0"]) == 2.0

    # Đổi sang Gara -> hoạt tải tự cập nhật 3.5 kN/m2 theo F_GARA_XE_CON
    sync_bay_function_to_load_config(st0, "0-0", "Gara / Tầng hầm", overwrite_custom=True)
    assert st0.bay_functions["0-0"] == "gara_ham"
    assert st0.bay_loads["0-0"].usage_code == "F_GARA_XE_CON"
    assert get_slab_load_live_value(st0.bay_loads["0-0"]) == 3.5

    # Kiểm tra lưu/đọc lại dự án bảo toàn bay_functions
    raw = info.to_dict()
    reloaded = ProjectInfo.from_dict(raw)
    assert reloaded.stories[0].bay_functions.get("0-0") == "gara_ham"
