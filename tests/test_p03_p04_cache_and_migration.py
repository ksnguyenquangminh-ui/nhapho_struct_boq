"""Kiểm thử P0.3 (@st.cache_data theo MD5) và P0.4 (schema_version 1.2 & chuỗi migration JSON)."""

import copy
import json

from exporters import report_figures
from models.geometry_model import BuildingGeometry
from models.project_model import ProjectInfo
from models.result_model import ProjectResults
from utils import perf_cache
from utils.project_io import (
    CURRENT_SCHEMA_VERSION,
    load_project_with_meta,
    migrate_project_payload,
    serialize_project_bytes,
)


def test_p04_migration_pipeline_from_legacy_09_to_current_without_mutating_input():
    info = ProjectInfo(project_name="Nhà phố Legacy 0.9")
    info.ensure_story_layouts(force_reset=True)
    raw_info = info.to_dict()
    # Mô phỏng file v0.9 với khóa đổi tên và không bọc project_info
    raw_legacy = {
        "schema_version": "0.9",
        "project_name": "Nhà phố Legacy 0.9",
        "story_list": raw_info["stories"],
        "grid_system": raw_info["grid"],
        "soil_config": raw_info["soil"],
        "material": raw_info["materials"],
        "foundation_prelim_dims": "invalid_legacy_type",
        "substructure_v2": "broken_string",
    }
    snapshot = copy.deepcopy(raw_legacy)

    migrated = migrate_project_payload(raw_legacy)
    assert raw_legacy == snapshot, "migrate_project_payload không được đột biến dict đầu vào"
    assert migrated["schema_version"] == CURRENT_SCHEMA_VERSION
    assert migrated["source_schema_version"] == "0.9"
    assert migrated["migrated"] is True
    assert migrated["is_future_version"] is False
    assert len(migrated["migration_notes"]) >= 2

    raw_bytes = json.dumps(raw_legacy, ensure_ascii=False).encode("utf-8")
    loaded_info, loaded_geom, loaded_res, meta = load_project_with_meta(raw_bytes)
    assert loaded_info.project_name == "Nhà phố Legacy 0.9"
    assert len(loaded_info.stories) == len(info.stories)
    assert isinstance(loaded_geom, BuildingGeometry)
    assert isinstance(loaded_res, ProjectResults)
    assert meta["migrated"] is True
    assert meta["target_schema_version"] == CURRENT_SCHEMA_VERSION


def test_p04_migration_from_1_1_and_future_version_handling():
    info = ProjectInfo(project_name="Nhà phố v1.1")
    info.ensure_story_layouts(force_reset=True)
    payload_11 = {
        "schema_version": "1.1",
        "project_info": info.to_dict(),
        "geometry": {},
        "results": {},
    }
    _, _, _, meta_11 = load_project_with_meta(json.dumps(payload_11).encode("utf-8"))
    assert meta_11["source_schema_version"] == "1.1"
    assert meta_11["target_schema_version"] == CURRENT_SCHEMA_VERSION
    assert meta_11["migrated"] is True
    assert meta_11["is_future_version"] is False

    # Phiên bản tương lai v9.9 phải nạp an toàn và gắn cờ is_future_version
    payload_future = {
        "schema_version": "9.9",
        "project_info": info.to_dict(),
        "geometry": {},
        "results": {},
    }
    payload_future["project_info"]["brand_new_2030_feature"] = {"enabled": True}
    loaded_f, _, _, meta_f = load_project_with_meta(json.dumps(payload_future).encode("utf-8"))
    assert loaded_f.project_name == "Nhà phố v1.1"
    assert meta_f["is_future_version"] is True
    assert meta_f["migrated"] is False

    # Lưu bản hiện hành không kích hoạt migration khi mở lại
    fresh_bytes = serialize_project_bytes(info, BuildingGeometry(), ProjectResults())
    _, _, _, meta_fresh = load_project_with_meta(fresh_bytes)
    assert meta_fresh["source_schema_version"] == CURRENT_SCHEMA_VERSION
    assert meta_fresh["migrated"] is False
    assert meta_fresh["is_future_version"] is False


def test_p03_cache_data_hits_and_invalidates_on_data_change(monkeypatch):
    perf_cache.clear_all_perf_caches()
    calls = {"n": 0}
    orig_impl = report_figures._render_structural_plan_png_impl

    def _counting_impl(info_arg):
        calls["n"] += 1
        return orig_impl(info_arg)

    monkeypatch.setattr(report_figures, "_render_structural_plan_png_impl", _counting_impl)

    info = ProjectInfo(project_name="Cache Test A")
    info.ensure_story_layouts(force_reset=True)

    png1 = report_figures.render_structural_plan_png(info)
    png2 = report_figures.render_structural_plan_png(info)
    assert png1 == png2 and len(png1) > 1000
    assert calls["n"] == 1, "Gọi lại cùng ProjectInfo phải trúng @st.cache_data"

    # Đổi dữ liệu -> đổi MD5 -> phải render mới
    info.project_name = "Cache Test B"
    png3 = report_figures.render_structural_plan_png(info)
    assert len(png3) > 1000
    assert calls["n"] == 2, "Khi ProjectInfo thay đổi, cache phải tự làm mới theo MD5"


def test_p03_cached_load_transfer_and_3d_html_smoke():
    perf_cache.clear_all_perf_caches()
    info = ProjectInfo(project_name="Cache 3D & LT")
    info.ensure_story_layouts(force_reset=True)
    res = ProjectResults()

    rep1 = perf_cache.cached_load_transfer_report(info)
    rep2 = perf_cache.cached_load_transfer_report(info)
    assert rep1 is not None and rep2 is not None
    assert round(rep1.total_at_foundations_des_kN, 2) == round(rep2.total_at_foundations_des_kN, 2)

    html1 = perf_cache.cached_building_3d_html(info, results=res, dark_bg=True, chart_height=480)
    html2 = perf_cache.cached_building_3d_html(info, results=res, dark_bg=True, chart_height=480)
    assert isinstance(html1, str) and len(html1) > 5000
    assert html1 == html2
