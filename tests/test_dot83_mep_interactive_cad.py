"""Kiểm thử Đợt 83: Bộ biên tập CAD 2D tương tác (Mặt bằng & Mặt cắt tường), Wall Snap & đo dây 3D."""

from __future__ import annotations

import pathlib

from core.mep import build_mep_input_from_project, run_full_mep_design
from core.mep.mep_cad_placements import (
    SYMBOL_DEFAULTS,
    apply_story_cad_placements,
    build_story_cad_placements,
    calc_3d_wire_lengths_from_placements,
)
from models.project_model import ProjectInfo


def test_cad_editor_frontend_assets_and_tcvn_symbols() -> None:
    html_path = pathlib.Path("ui/components/mep_cad_editor/frontend/index.html")
    assert html_path.exists()
    html = html_path.read_text(encoding="utf-8")
    assert "streamlit:componentReady" in html
    assert "streamlit:setComponentValue" in html
    assert "Mặt cắt Tường 2D" in html
    for sym in ("light_led", "sw_1way", "sw_2way", "sw_3way", "socket_double", "socket_wet", "db_panel"):
        assert sym in html
        assert sym in SYMBOL_DEFAULTS


def test_cad_placements_roundtrip_and_3d_wire_measurement() -> None:
    info = ProjectInfo()
    mep_in = build_mep_input_from_project(info)
    full_res = run_full_mep_design(mep_in)

    pl_init = build_story_cad_placements(mep_in, full_res, story_index=0)
    assert len(pl_init) >= 5
    assert any(p["symbol"] == "db_panel" for p in pl_init)

    # Thêm 1 ổ cắm đôi & di chuyển 1 thiết bị ở cao độ Z=1.35m rồi lưu ngược lại
    pl_init.append(
        {
            "id": "SOC-CUSTOM-1",
            "symbol": "socket_double",
            "label": "Ổ cắm mới",
            "room_id": "",
            "x_m": 0.10,
            "y_m": 2.50,
            "z_m": 1.35,
            "wall_side": "west",
            "rotation_deg": 270,
        }
    )
    n_saved = apply_story_cad_placements(mep_in, story_index=0, placements=pl_init)
    assert n_saved == len(pl_init)

    # Đọc lại phải giữ đúng ổ cắm tùy chỉnh và cao độ Z=1.35m
    pl_after = build_story_cad_placements(mep_in, full_res, story_index=0)
    custom = next((p for p in pl_after if p["id"] == "SOC-CUSTOM-1"), None)
    assert custom is not None
    assert custom["z_m"] == 1.35
    assert custom["room_id"] != ""

    stats = calc_3d_wire_lengths_from_placements(mep_in, story_index=0, placements=pl_after)
    assert stats["device_count"] >= 4
    assert stats["total_conduit_m"] > 10.0
    assert stats["total_wire_m"] > stats["total_conduit_m"]
