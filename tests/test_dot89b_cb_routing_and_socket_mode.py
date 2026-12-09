"""Kiểm thử Đợt 89B: Tách hệ thống đi dây theo từng CB tủ điện & lựa chọn Ổ cắm Lên trần / Xuống sàn."""

from __future__ import annotations

import ast
from pathlib import Path

from core.mep import build_mep_input_from_project, run_full_mep_design
from core.mep.mep_cad_placements import build_story_cad_placements, calc_3d_wire_lengths_from_placements
from core.mep.mep_circuit_routing import build_story_cb_routing
from core.mep.mep_wire_takeoff import compute_building_3d_wire_takeoff
from models.project_model import ProjectInfo
from ui.components.mep_3d_scene_payload import _build_mep_webgl_scene_payload

ROOT = Path(__file__).resolve().parents[1]


def test_dot89b_cb_routing_separates_lighting_sockets_and_per_room_ac() -> None:
    """Mỗi CB (Chiếu sáng, Ổ cắm, Máy lạnh từng phòng, Bếp/Nóng lạnh) phải tẻ nhánh ống độc lập từ Tủ DB."""
    info = ProjectInfo()
    info.ensure_story_layouts()
    mep_in = build_mep_input_from_project(info)
    full_res = run_full_mep_design(mep_in)

    # Tầng 2 có nhiều phòng ngủ gắn điều hòa riêng
    pl_t2 = build_story_cad_placements(mep_in, full_res, 1)
    rt_ceil = build_story_cb_routing(mep_in, full_res.electrical, 1, pl_t2, socket_routing_mode="ceiling")
    rt_floor = build_story_cb_routing(mep_in, full_res.electrical, 1, pl_t2, socket_routing_mode="floor")

    breakers_c = rt_ceil["breakers"]
    breakers_f = rt_floor["breakers"]

    # 1. Tách riêng hệ chiếu sáng và hệ ổ cắm
    light_cbs_f = [b for b in breakers_f if b["sys_group"] == "lighting"]
    sock_cbs_f = [b for b in breakers_f if b["sys_group"] == "socket"]
    ac_cbs_f = [b for b in breakers_f if b["sys_group"] == "ac"]

    assert len(light_cbs_f) >= 1
    assert len(sock_cbs_f) >= 1
    assert len(ac_cbs_f) >= 2  # Tầng 2 có nhiều phòng ngủ -> nhiều CB máy lạnh riêng

    # 2. Chiếu sáng & Máy lạnh LUÔN đi lên trần ngay cả khi chọn ổ cắm xuống sàn
    assert all(b["route_plane"] == "ceiling" for b in light_cbs_f)
    assert all(b["route_plane"] == "ceiling" for b in ac_cbs_f)
    # 3. Ổ cắm chuyển đúng sang đi xuống sàn khi chọn 'floor'
    assert all(b["route_plane"] == "floor" for b in sock_cbs_f)
    assert all(b["route_plane"] == "ceiling" for b in breakers_c if b["sys_group"] == "socket")

    # 4. Mỗi CB máy lạnh chỉ cấp đúng 1 máy lạnh phòng tương ứng (không chập chung 1 CB)
    for ac_b in ac_cbs_f:
        assert ac_b["device_count"] == 1
        assert all(did.startswith("AC-") for did in ac_b["device_ids"])


def test_dot89b_floor_socket_routing_reduces_vertical_conduit_and_updates_3d_pipes() -> None:
    """Chọn ổ cắm đi xuống sàn phải giảm chiều dài ống đứng (so với đi lên trần) và đồng bộ 3D WebGL."""
    info = ProjectInfo()
    mep_in = build_mep_input_from_project(info)

    mep_in.socket_routing_mode = "ceiling"
    res_ceil = run_full_mep_design(mep_in)
    pl_c = build_story_cad_placements(mep_in, res_ceil, 1)
    st_c = calc_3d_wire_lengths_from_placements(mep_in, 1, pl_c, socket_routing_mode="ceiling")
    wt_c = compute_building_3d_wire_takeoff(res_ceil)

    mep_in.socket_routing_mode = "floor"
    res_floor = run_full_mep_design(mep_in)
    pl_f = build_story_cad_placements(mep_in, res_floor, 1)
    st_f = calc_3d_wire_lengths_from_placements(mep_in, 1, pl_f, socket_routing_mode="floor")
    wt_f = compute_building_3d_wire_takeoff(res_floor)

    assert st_f["total_conduit_m"] < st_c["total_conduit_m"]
    assert wt_f["total_wire_m"] < wt_c["total_wire_m"]

    payload = _build_mep_webgl_scene_payload(res_floor)
    elec_pipes = [p for p in payload["pipes"] if p.get("layer") == "elec" and p.get("sys_group")]
    assert any(p["sys_group"] == "lighting" and p["route_plane"] == "ceiling" for p in elec_pipes)
    assert any(p["sys_group"] == "socket" and p["route_plane"] == "floor" for p in elec_pipes)
    assert any(p["sys_group"] == "ac" for p in elec_pipes)


def test_dot89b_step1_radio_has_help() -> None:
    p = ROOT / "ui/pages/p_mep_step1_setup.py"
    src = p.read_text(encoding="utf-8")
    assert "mep_sock_route_mode_" in src
    tree = ast.parse(src, filename=str(p))
    widgets = {"button", "selectbox", "radio", "number_input", "checkbox", "text_input", "popover"}
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            if isinstance(node.func.value, ast.Name) and node.func.value.id == "st" and node.func.attr in widgets:
                kw = {k.arg for k in node.keywords}
                assert "help" in kw, f"Thiếu help= tại {p.name}:L{node.lineno} (st.{node.func.attr})"
