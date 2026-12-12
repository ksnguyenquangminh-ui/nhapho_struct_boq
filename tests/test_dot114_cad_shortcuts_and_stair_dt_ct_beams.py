# -*- coding: utf-8 -*-
"""Kiểm thử Đợt 114: Lệnh tắt vẽ nhanh CAD toàn tuyến & cấu kiện Dầm chiếu tới (DT) / Dầm chân thang (CT)."""
from __future__ import annotations

from pathlib import Path

from core.geometry.beam_cad_sync import (
    apply_plinth_beam_cad_commit,
    apply_story_beam_cad_commit,
    build_confirmed_plinth_beam_rows,
    build_confirmed_story_beam_rows,
    build_plinth_beam_cad_payload,
    build_story_beam_cad_payload,
    collect_project_stair_beams,
    normalize_stair_beam_role,
)
from models.project_model import ProjectInfo

ROOT = Path(__file__).resolve().parents[1]
FRONTEND = ROOT / "ui" / "components" / "struct_cad_editor" / "frontend"


def test_dot114_story_and_plinth_dt_ct_roundtrip_and_grid_preserve():
    info = ProjectInfo()
    info.ensure_story_layouts()

    # 1. Story beam: gan DT cho 1 dam luoi + ve them 1 dam phu CT
    pl0 = build_story_beam_cad_payload(info, 0, "Sàn Tầng 2", [], {}, locked=False)
    beams0 = list(pl0["beams"])
    assert len(beams0) > 0
    beams0[0]["stair_beam_role"] = "DT"
    beams0.append(
        {
            "beam_id": "CT-0-1-9999",
            "label": "CT1",
            "beam_type": "Dầm phụ",
            "position_role": "Dầm giữa",
            "stair_beam_role": "CT",
            "end_release": "semi_fixed",
            "is_secondary": True,
            "active": True,
            "x1_m": 0.0,
            "y1_m": 2.0,
            "x2_m": 4.5,
            "y2_m": 2.0,
            "b_mm": 200,
            "h_mm": 350,
        }
    )
    apply_story_beam_cad_commit(info, 0, beams0, [], {}, lock_after_commit=True)

    # Kiem tra payload & bang thong ke tang 1
    pl0_after = build_story_beam_cad_payload(info, 0, "Sàn Tầng 2", [], {}, locked=True)
    roles_story = {b["beam_id"]: b["stair_beam_role"] for b in pl0_after["beams"] if b["active"]}
    assert roles_story[beams0[0]["beam_id"]] == "DT"
    assert roles_story["CT-0-1-9999"] == "CT"
    rows0 = build_confirmed_story_beam_rows(info, 0, "Sàn Tầng 2", [], {})
    assert any("• DT" in r["Loại dầm"] for r in rows0)
    assert any("• CT" in r["Loại dầm"] for r in rows0)

    # 2. Plinth beam (Da kieng cot ±0.000): ve them 1 Dam chan thang CT1 va giu nguyen ten CT1
    pl_dk = build_plinth_beam_cad_payload(info, locked=False)
    dk_beams = list(pl_dk["beams"])
    dk_beams.append(
        {
            "beam_id": "DK-CAD-CT-1-8888",
            "label": "CT1",
            "beam_type": "Đà kiềng",
            "position_role": "Dầm giữa",
            "stair_beam_role": "CT",
            "is_secondary": True,
            "active": True,
            "x1_m": 0.0,
            "y1_m": 3.0,
            "x2_m": 4.5,
            "y2_m": 3.0,
            "b_mm": 200,
            "h_mm": 350,
        }
    )
    apply_plinth_beam_cad_commit(info, dk_beams, lock_after_commit=True)
    pl_dk_after = build_plinth_beam_cad_payload(info, locked=True)
    ct_dk = [b for b in pl_dk_after["beams"] if b["beam_id"] == "DK-CAD-CT-1-8888"]
    assert len(ct_dk) == 1
    assert ct_dk[0]["label"] == "CT1"
    assert ct_dk[0]["stair_beam_role"] == "CT"
    rows_dk = build_confirmed_plinth_beam_rows(info)
    assert any("• CT" in r["Loại"] for r in rows_dk)

    # 3. Unified CAD scene (attached via attach_unified_scene_to_payload) & SSOT collector
    sc0 = pl0_after.get("scene_layers") or pl0_after.get("unified_scene") or {}
    sc0_beams = list(sc0.get("beams") or [])
    assert any(b.get("stair_beam_role") == "DT" for b in sc0_beams)
    sc_dk = pl_dk_after.get("scene_layers") or pl_dk_after.get("unified_scene") or {}
    sc_dk_beams = list(sc_dk.get("beams") or []) + list(sc_dk.get("plinth_beams") or [])
    assert any(b.get("stair_beam_role") == "CT" for b in sc_dk_beams)

    col = collect_project_stair_beams(info)
    assert col["has_dt"] is True
    assert col["has_ct"] is True
    assert len(col["dt_beams"]) >= 1
    assert len(col["ct_beams"]) >= 2
    assert -1 in col["by_story"] and len(col["by_story"][-1]["CT"]) >= 1
    assert 0 in col["by_story"] and len(col["by_story"][0]["DT"]) >= 1

    # 4. Doi nhip luoi phai bao toan stair_beam_role tren dam luoi & dam phu
    info.grid.x_spans_m = [5.0]
    info.ensure_story_layouts(force_reset=False)
    pl0_resized = build_story_beam_cad_payload(info, 0, "Sàn Tầng 2", [], {}, locked=True)
    roles_after_resize = {b["beam_id"]: b["stair_beam_role"] for b in pl0_resized["beams"] if b["active"]}
    assert roles_after_resize.get(beams0[0]["beam_id"]) == "DT"
    assert roles_after_resize.get("CT-0-1-9999") == "CT"
    assert normalize_stair_beam_role("dt") == "DT"
    assert normalize_stair_beam_role("invalid") == ""


def test_dot114_frontend_shortcuts_and_dt_ct_rendering_contracts():
    idx = (FRONTEND / "index.html").read_text(encoding="utf-8")
    lb = (FRONTEND / "layer_beams.js").read_text(encoding="utf-8")
    pro = (FRONTEND / "cad_autocad_pro.js").read_text(encoding="utf-8")

    # Tat ca lenh tat ve nhanh & DT/CT trong index.html
    for token in (
        'id="selAddStairRole"',
        'id="insBmStairRole"',
        'cmd === "CL"',
        'cmd === "BM"',
        'cmd === "DT"',
        'cmd === "CT"',
        'cmd === "WA"',
        'cmd === "SL"',
        'cmd === "OP"',
        'cmd === "GR"',
        'beamDrawRole',
        'cmdNotice',
    ):
        assert token in idx, f"Missing {token} in index.html"

    # Hien thi truc quan DT / CT tren layer_beams.js
    for token in ('stair_beam_role', '🪜 DT Chiếu tới', '🪜 CT Chân thang', 'drawSr === "DT"', 'drawSr === "CT"'):
        assert token in lb, f"Missing {token} in layer_beams.js"

    # Sua hang loat nhieu dam trong cad_autocad_pro.js
    assert 'id="batBmStairRole"' in pro
