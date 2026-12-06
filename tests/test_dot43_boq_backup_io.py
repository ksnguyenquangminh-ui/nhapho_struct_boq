"""Kiểm thử hồi quy Đợt 43 — Sao lưu dự án đuôi riêng .boq, tự đặt tên file & tương thích ngược .json."""

from __future__ import annotations

import json
from pathlib import Path

from models.geometry_model import BuildingGeometry
from models.project_model import ProjectInfo
from models.result_model import ProjectResults
import utils.project_io as project_io

REPO_ROOT = Path(__file__).resolve().parent.parent


def test_dot43_suggested_filename_uses_boq_and_sanitizes_custom_name():
    info = ProjectInfo(project_name="Nhà phố 5x15 Quận Tân Phú")
    assert project_io.get_suggested_project_filename(info).endswith(".boq")
    assert project_io.get_suggested_project_filename(info, custom_name="NhaPho_AnhMinh_v2").endswith("NhaPho_AnhMinh_v2.boq")
    # Tự bóc đuôi thừa nếu người dùng gõ kèm .boq hoặc .json và lọc ký tự cấm Windows
    assert project_io.get_suggested_project_filename(info, custom_name="HoSo:2026/01?.boq") == "HoSo202601.boq"
    assert project_io.get_suggested_project_filename(info, custom_name="DuAnCu.json") == "DuAnCu.boq"
    # Chuỗi rỗng tự quay về tên công trình
    assert project_io.get_suggested_project_filename(info, custom_name="   ").endswith(".boq")


def test_dot43_save_load_boq_and_list_both_boq_and_legacy_json(tmp_path, monkeypatch):
    monkeypatch.setattr(project_io, "PROJECTS_DIR", tmp_path)
    info = ProjectInfo(project_name="Nhà phố Test BOQ")
    info.ensure_story_layouts()
    geom = BuildingGeometry()
    res = ProjectResults()

    saved_path = project_io.save_project(info, geom, res, filename="Ho_So_Chot_V1")
    assert saved_path.name == "Ho_So_Chot_V1.boq"
    assert saved_path.exists()

    raw_dict = json.loads(saved_path.read_text(encoding="utf-8"))
    assert raw_dict.get("format") == "nhapho_struct_boq"

    loaded_info, _, _, meta = project_io.load_project_file_with_meta(saved_path)
    assert loaded_info.project_name == "Nhà phố Test BOQ"
    assert meta["target_schema_version"] == project_io.CURRENT_SCHEMA_VERSION

    # Tạo thêm 1 file .json cũ để xác nhận list_saved_projects nhận cả .boq lẫn .json
    legacy_path = tmp_path / "du_an_cu.json"
    legacy_path.write_bytes(project_io.serialize_project_bytes(info, geom, res))
    listed_names = {p.name for p in project_io.list_saved_projects()}
    assert "Ho_So_Chot_V1.boq" in listed_names
    assert "du_an_cu.json" in listed_names


def test_dot43_sidebar_has_custom_filename_input_and_boq_extension():
    src = (REPO_ROOT / "ui/components/sidebar.py").read_text(encoding="utf-8")
    assert "sb_save_fname_" in src
    assert 'type=["boq", "json"]' in src
    assert "Lưu (.boq)" in src
