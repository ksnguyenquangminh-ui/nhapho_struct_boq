"""Kiểm thử Đợt 89A: Đồng bộ 1-1 Sơ bộ toàn nhà <-> MEP (công năng, ban công, tầng mái, 3D thật) & Catalog thiết bị lưu mặc định."""

from __future__ import annotations

import ast
from pathlib import Path

from core.mep import build_mep_input_from_project, run_full_mep_design
from core.mep.mep_equipment_catalog import (
    MEP_ELECTRICAL_CATALOG,
    add_custom_electrical_device,
    reload_electrical_catalog,
    remove_custom_electrical_device,
)
from core.room_function_catalog import ensure_story_bay_functions, sync_bay_function_to_load_config
from models.project_model import ProjectInfo
from ui.components.mep_3d_scene_payload import _build_mep_webgl_scene_payload
from ui.components.mep_3d_webgl_html import build_mep_3d_webgl_html
from ui.components.p1_ground_slab import get_or_sync_ground_slab

ROOT = Path(__file__).resolve().parents[1]


def test_dot89a_structure_to_mep_exact_room_balcony_roof_and_3d_sync() -> None:
    """Công năng ô sàn, ô trống, ban công 4 phía, tầng mái & hình học 3D MEP phải khớp 100% Sơ bộ toàn nhà."""
    info = ProjectInfo()
    info.ensure_story_layouts()
    ensure_story_bay_functions(info)

    # Sửa công năng Sàn Tầng 1, Sàn Tầng 2 (kèm Ban công trước & 1 ô trống) và Sàn Tầng Mái
    gcfg = get_or_sync_ground_slab(info)
    gcfg["bay_functions"]["0-0"] = "gara_ham"
    info.stories[0].bay_functions["0-0"] = "phong_tho_lam_viec"
    info.stories[0].bay_modes["0-1"] = "Trống"
    info.stories[0].front_cantilever_m = 1.2
    sync_bay_function_to_load_config(info.stories[0], "BC-FRONT", "ban_cong")
    info.stories[-1].is_roof = True
    info.stories[-1].bay_functions["0-3"] = "giat_phoi"

    mep_in = build_mep_input_from_project(info)

    # 1. Tầng 1 khớp ground_floor_slab
    t1_o00 = next(r for r in mep_in.rooms if r.story_index == 0 and r.bay_key == "0-0")
    assert t1_o00.room_type == "basement_garage"

    # 2. Tầng 2 khớp stories[0]: 0-0 là Phòng thờ/Làm việc, 0-1 Trống không tạo phòng, có Ban công trước
    t2_rooms = [r for r in mep_in.rooms if r.story_index == 1]
    assert any(r.bay_key == "0-0" and r.room_type == "study" for r in t2_rooms)
    assert not any(r.bay_key == "0-1" for r in t2_rooms)
    assert any(r.bay_key == "BC-FRONT" and r.room_type == "balcony" for r in t2_rooms)

    # 3. Sàn Tầng Mái (`stories[-1]`) được đồng bộ sang MEP tại story_index == len(stories)
    roof_rooms = [r for r in mep_in.rooms if r.story_index == len(info.stories)]
    assert any(r.bay_key == "0-3" and r.has_washing_machine for r in roof_rooms)

    # 4. Hình học 3D kết cấu thật (cột, dầm, ô sàn trừ ô trống, ban công) đi sang WebGL 3D
    sg = mep_in.struct_geometry
    assert len(sg["columns"]) > 0
    assert len(sg["beams"]) > 0
    assert any(s["kind"] == "balcony" and s["bay_key"] == "BC-FRONT" for s in sg["slabs"])
    assert not any(s["story"] == 1 and s["bay_key"] == "0-1" for s in sg["slabs"])

    full_res = run_full_mep_design(mep_in)
    assert full_res.overall_ok is True
    payload = _build_mep_webgl_scene_payload(full_res)
    assert len(payload["struct_geometry"]["slabs"]) == len(sg["slabs"])
    html = build_mep_3d_webgl_html(full_res)
    assert "DATA.struct_geometry" in html


def test_dot89a_custom_electrical_device_persists_and_spawns_circuit(tmp_path: Path) -> None:
    """Thêm thiết bị tùy chỉnh phải lưu JSON mặc định, tạo lộ CB riêng khi dedicated và xóa sạch được."""
    cfg_file = tmp_path / "mep_custom_devices.json"
    spec = add_custom_electrical_device(
        label="Máy sấy bơm nhiệt 2.4kW",
        group="dedicated",
        power_w=2400.0,
        is_wet_rcbo=True,
        mount_h_m=1.10,
        note="Lộ riêng khu giặt",
        path=cfg_file,
    )
    try:
        assert spec.key in MEP_ELECTRICAL_CATALOG
        reload_electrical_catalog(cfg_file)
        assert spec.key in MEP_ELECTRICAL_CATALOG

        info = ProjectInfo()
        mep_in = build_mep_input_from_project(info)
        mep_in.rooms[0].electrical_devices[spec.key] = 1
        res = run_full_mep_design(mep_in)
        all_c = [c for p in res.electrical.db_panels for c in p.circuits]
        assert any(c.category == "custom_dedicated" and "Máy sấy bơm nhiệt" in c.description for c in all_c)

        assert remove_custom_electrical_device(spec.key, path=cfg_file) is True
        assert spec.key not in MEP_ELECTRICAL_CATALOG
    finally:
        reload_electrical_catalog()


def test_dot89a_step1_ui_widgets_have_help() -> None:
    p = ROOT / "ui/pages/p_mep_step1_setup.py"
    src = p.read_text(encoding="utf-8")
    assert "add_custom_electrical_device" in src
    assert "remove_custom_electrical_device" in src
    tree = ast.parse(src, filename=str(p))
    widgets = {"button", "selectbox", "number_input", "checkbox", "text_input", "popover"}
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            if isinstance(node.func.value, ast.Name) and node.func.value.id == "st" and node.func.attr in widgets:
                kw = {k.arg for k in node.keywords}
                assert "help" in kw, f"Thiếu help= tại {p.name}:L{node.lineno} (st.{node.func.attr})"
