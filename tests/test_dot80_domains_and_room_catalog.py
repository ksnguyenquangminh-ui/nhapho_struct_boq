"""Kiểm thử Đợt 80: Kiến trúc 2 Phân hệ Công trình & SSOT Danh mục Công năng phòng."""

from __future__ import annotations

from core.project_profile import (
    MEP_DOMAIN_INDUSTRIAL,
    MEP_DOMAIN_TOWNHOUSE,
    PROJECT_DOMAIN_INDUSTRIAL,
    PROJECT_DOMAIN_TOWNHOUSE,
    WORKSPACE_BRANCH_MEP,
    WORKSPACE_BRANCH_STEEL,
    WORKSPACE_BRANCH_TOWNHOUSE,
    resolve_project_domain,
)
from core.room_function_catalog import (
    ROOM_FUNCTION_CATALOG,
    ensure_story_bay_functions,
    get_room_function_spec,
    get_slab_load_live_value,
    resolve_room_function_key,
    sync_bay_function_to_load_config,
)
from models.project_model import ProjectInfo


def test_two_domain_routing_resolution() -> None:
    assert resolve_project_domain(WORKSPACE_BRANCH_TOWNHOUSE) == PROJECT_DOMAIN_TOWNHOUSE
    assert resolve_project_domain(WORKSPACE_BRANCH_STEEL, steel_submode="townhouse_steel") == PROJECT_DOMAIN_TOWNHOUSE
    assert resolve_project_domain(WORKSPACE_BRANCH_STEEL, steel_submode="zamil") == PROJECT_DOMAIN_INDUSTRIAL
    assert resolve_project_domain(WORKSPACE_BRANCH_MEP, mep_domain=MEP_DOMAIN_TOWNHOUSE) == PROJECT_DOMAIN_TOWNHOUSE
    assert resolve_project_domain(WORKSPACE_BRANCH_MEP, mep_domain=MEP_DOMAIN_INDUSTRIAL) == PROJECT_DOMAIN_INDUSTRIAL


def test_room_function_catalog_and_two_way_load_sync() -> None:
    info = ProjectInfo()
    ensure_story_bay_functions(info)
    st0 = info.stories[0]
    assert len(st0.bay_functions) == len(info.grid.x_spans_m) * len(info.grid.y_spans_m)

    spec_wc = sync_bay_function_to_load_config(st0, "0-0", "WC / Nhà tắm")
    assert st0.bay_functions["0-0"] == "wc"
    assert spec_wc.is_wet_zone is True
    assert get_slab_load_live_value(st0.bay_loads["0-0"]) == 2.0

    spec_sw = sync_bay_function_to_load_config(st0, "0-1", "cau_thang_wc")
    assert get_slab_load_live_value(st0.bay_loads["0-1"]) == 3.0
    assert spec_sw.mep_room_type == "stair_wc_split"

    assert resolve_room_function_key("Phòng Bếp & Ăn") == "bep_an"
    assert get_room_function_spec("Phòng khách").target_lux == 200
    assert len(ROOM_FUNCTION_CATALOG) >= 12
