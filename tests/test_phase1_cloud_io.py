"""Kiểm thử Giai đoạn 1: Đóng gói/nạp JSON di động, chống lỗi schema cũ/mới và nhận diện môi trường Cloud."""

import json
import pytest

from models.geometry_model import BuildingGeometry
from models.project_model import ProjectInfo
from models.result_model import ProjectResults
from utils.project_io import (
    CURRENT_SCHEMA_VERSION,
    get_suggested_project_filename,
    is_cloud_runtime,
    load_project_from_bytes,
    serialize_project_bytes,
)


def test_project_bytes_roundtrip_and_schema_version():
    info = ProjectInfo(project_name="Nhà phố Kiểm thử Cloud 4 tầng")
    info.ensure_story_layouts(force_reset=True)
    geom = BuildingGeometry()
    res = ProjectResults()

    raw_bytes = serialize_project_bytes(info, geom, res)
    parsed = json.loads(raw_bytes.decode("utf-8"))
    assert parsed["schema_version"] == CURRENT_SCHEMA_VERSION

    loaded_info, loaded_geom, loaded_res = load_project_from_bytes(raw_bytes)
    assert loaded_info.project_name == info.project_name
    assert len(loaded_info.stories) == len(info.stories)
    assert isinstance(loaded_geom, BuildingGeometry)
    assert isinstance(loaded_res, ProjectResults)
    assert get_suggested_project_filename(info).endswith(".json")


def test_load_project_ignores_unknown_future_or_deprecated_keys():
    info = ProjectInfo(project_name="Dự án Schema Cũ & Lạ")
    info.ensure_story_layouts(force_reset=True)
    payload = {
        "schema_version": "0.9",
        "project_info": info.to_dict(),
        "geometry": {},
        "results": {},
    }
    # Cấy thêm khóa lạ vào nhiều tầng lồng nhau để kiểm chứng khả năng chịu lỗi schema
    payload["project_info"]["materials"]["future_flag"] = True
    payload["project_info"]["grid"]["obsolete_offset_mm"] = 123
    payload["project_info"]["soil"]["extra_soil_tag"] = "test"
    payload["project_info"]["preliminary"]["legacy_mode"] = 2
    payload["project_info"]["stories"][0]["beams"][0]["unused_beam_prop"] = "x"

    # Thêm UTF-8 BOM mô phỏng file lưu từ Windows Notepad/PowerShell
    bom_bytes = ("﻿" + json.dumps(payload, ensure_ascii=False)).encode("utf-8")
    loaded_info, _, _ = load_project_from_bytes(bom_bytes)
    assert loaded_info.project_name == "Dự án Schema Cũ & Lạ"
    assert len(loaded_info.stories) == len(info.stories)


def test_load_project_invalid_bytes_raises_value_error():
    with pytest.raises(ValueError):
        load_project_from_bytes(b"{not-valid-json")
    with pytest.raises(ValueError):
        load_project_from_bytes(b'{"hello": "world"}')


def test_is_cloud_runtime_env_override(monkeypatch):
    monkeypatch.setenv("NHAPHO_STORAGE_MODE", "cloud")
    assert is_cloud_runtime() is True
    monkeypatch.setenv("NHAPHO_STORAGE_MODE", "local")
    assert is_cloud_runtime() is False
