"""Kiểm thử hồi quy Đợt 109A: Lõi 3D hợp nhất SSOT (unified_3d_scene.py), Tường 3D (align_mode) & Analytical 3D."""

from __future__ import annotations

import ast
from pathlib import Path

from core.geometry.unified_cad_scene import (
    resolve_unified_ground_support_beams,
    resolve_unified_level_beams,
)
from models.project_model import GridSystem, ProjectInfo, StoryBeam
from ui.components.model_3d_scene import _build_scene_core

ROOT = Path(__file__).resolve().parent.parent


def test_dot109a_pure_core_no_ui_or_streamlit_imports() -> None:
    rel = "core/geometry/unified_3d_scene.py"
    src = (ROOT / rel).read_text(encoding="utf-8")
    tree = ast.parse(src, filename=rel)
    forbidden = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name == "streamlit" or alias.name.startswith(("streamlit.", "ui.")):
                    forbidden.append(alias.name)
        elif isinstance(node, ast.ImportFrom):
            mod = str(node.module or "")
            if mod == "streamlit" or mod.startswith(("streamlit.", "ui.")):
                forbidden.append(mod)
    assert not forbidden, f"Vi phạm Pure Core trong {rel}: {forbidden}"


def test_dot109a_3d_plinth_and_story_beams_match_unified_cad_ssot() -> None:
    info = ProjectInfo(grid=GridSystem(x_spans_m=[4.5], y_spans_m=[4.0, 4.0]))
    info.soil.tie_beam_placement = "Cả hai (Giằng móng đỉnh đài + Đà kiềng ±0.00)"
    info.ensure_story_layouts()

    _, catalog, payload = _build_scene_core(info, dark_bg=True)
    assert payload["unified_3d"]["ssot_source"] == "core.geometry.unified_cad_scene"

    # 1. Đối chiếu mép Đà kiềng 3D với SSOT resolve_unified_ground_support_beams
    g_ssot = {b["beam_id"]: b for b in resolve_unified_ground_support_beams(info, include_same_elev_ties=False)}
    dk_3d = [el for el in catalog if el["uid"].startswith("DK-")]
    assert len(dk_3d) == len(g_ssot) and len(dk_3d) >= 6
    for el in dk_3d:
        seg_id = el["uid"][3:]
        ref = g_ssot[seg_id]
        half_b = ref["b_mm"] / 2000.0
        if abs(ref["x2_m"] - ref["x1_m"]) >= abs(ref["y2_m"] - ref["y1_m"]):
            exp = (min(ref["x1_m"], ref["x2_m"]), 0.5 * (ref["y1_m"] + ref["y2_m"]) - half_b, max(ref["x1_m"], ref["x2_m"]), 0.5 * (ref["y1_m"] + ref["y2_m"]) + half_b)
        else:
            exp = (0.5 * (ref["x1_m"] + ref["x2_m"]) - half_b, min(ref["y1_m"], ref["y2_m"]), 0.5 * (ref["x1_m"] + ref["x2_m"]) + half_b, max(ref["y1_m"], ref["y2_m"]))
        got = (el["bbox"][0], el["bbox"][1], el["bbox"][3], el["bbox"][4])
        assert max(abs(a - b) for a, b in zip(got, exp)) < 1e-3, f"Lệch mép ĐK {seg_id}: got={got} vs ssot={exp}"

    # 2. Đối chiếu mép Dầm thân tầng 1 (Sàn Tầng 2) với SSOT resolve_unified_level_beams
    s0_ssot = {b["beam_id"]: b for b in resolve_unified_level_beams(info, 0)}
    bm_s1 = [el for el in catalog if el["uid"].startswith("BM-S1-")]
    assert len(bm_s1) == len(s0_ssot) and len(bm_s1) >= 6
    for el in bm_s1:
        bid = el["uid"].split("-", 3)[3]
        ref = s0_ssot[bid]
        half_b = ref["b_mm"] / 2000.0
        if abs(ref["x2_m"] - ref["x1_m"]) >= abs(ref["y2_m"] - ref["y1_m"]):
            exp = (min(ref["x1_m"], ref["x2_m"]), 0.5 * (ref["y1_m"] + ref["y2_m"]) - half_b, max(ref["x1_m"], ref["x2_m"]), 0.5 * (ref["y1_m"] + ref["y2_m"]) + half_b)
        else:
            exp = (0.5 * (ref["x1_m"] + ref["x2_m"]) - half_b, min(ref["y1_m"], ref["y2_m"]), 0.5 * (ref["x1_m"] + ref["x2_m"]) + half_b, max(ref["y1_m"], ref["y2_m"]))
        got = (el["bbox"][0], el["bbox"][1], el["bbox"][3], el["bbox"][4])
        assert max(abs(a - b) for a, b in zip(got, exp)) < 1e-3, f"Lệch mép Dầm {bid}: got={got} vs ssot={exp}"


def test_dot109a_3d_walls_ground_and_upper_align_modes_and_heights() -> None:
    info = ProjectInfo(grid=GridSystem(x_spans_m=[4.5], y_spans_m=[4.0, 4.0]))
    info.soil.tie_beam_placement = "Cả hai (Giằng móng đỉnh đài + Đà kiềng ±0.00)"
    info.ensure_story_layouts()

    g_segs = resolve_unified_ground_support_beams(info, include_same_elev_ties=False)
    assert len(g_segs) >= 3
    s_left, s_right, s_center = g_segs[0], g_segs[1], g_segs[2]
    info.soil.foundation_layout["substructure_v2_walls"] = {
        s_left["seg_key"]: {"thickness_mm": 100, "brick_type": "tuong_gach_ong_xay_vua", "align_mode": "left", "custom_height_m": 2.85},
        s_right["seg_key"]: {"thickness_mm": 100, "brick_type": "tuong_gach_ong_xay_vua", "align_mode": "right", "custom_height_m": 0.0},
        s_center["seg_key"]: {"thickness_mm": 200, "brick_type": "tuong_gach_ong_xay_vua", "align_mode": "center", "custom_height_m": 0.0},
    }
    info.soil.foundation_layout["substructure_v2_partition_walls"] = [
        {"wall_id": "PWT1-1", "name": "Vách phòng khách T1", "x1_m": 1.0, "y1_m": 3.0, "x2_m": 3.5, "y2_m": 3.0, "thickness_mm": 100, "height_m": 3.1, "brick_type": "tuong_gach_ong_xay_vua"}
    ]

    _, _, payload = _build_scene_core(info, dark_bg=True)
    walls = payload["unified_3d"]["walls"]
    by_uid = {w["uid"]: w for w in walls}

    uid_l = f"WALL-T1-{s_left['seg_key'].replace(':', '-')}"
    uid_r = f"WALL-T1-{s_right['seg_key'].replace(':', '-')}"
    uid_c = f"WALL-T1-{s_center['seg_key'].replace(':', '-')}"
    assert uid_l in by_uid and uid_r in by_uid and uid_c in by_uid
    assert "PWALL-T1-PWT1-1" in by_uid

    # Kiểm tra độ lệch biên chuẩn ±(b_beam - t_wall)/2
    exp_shift_l = round(0.5 * (s_left["b_mm"] - 100) / 1000.0, 4)
    exp_shift_r = round(-0.5 * (s_right["b_mm"] - 100) / 1000.0, 4)
    assert abs(by_uid[uid_l]["shift_m"] - exp_shift_l) < 1e-4
    assert abs(by_uid[uid_r]["shift_m"] - exp_shift_r) < 1e-4
    assert abs(by_uid[uid_c]["shift_m"]) < 1e-4
    assert abs(by_uid[uid_l]["height_m"] - 2.85) < 1e-3
    assert by_uid[uid_l]["story_index"] == 0
    assert by_uid["PWALL-T1-PWT1-1"]["height_m"] == 3.1


def test_dot109a_catalog_story_index_and_analytical_3d_payload() -> None:
    info = ProjectInfo(grid=GridSystem(x_spans_m=[4.5], y_spans_m=[4.0, 4.0]))
    info.soil.tie_beam_placement = "Cả hai (Giằng móng đỉnh đài + Đà kiềng ±0.00)"
    info.ensure_story_layouts()
    info.stories[0].beams.append(
        StoryBeam("DCX-109A", "DCX1", "Dầm console", 0.10, 0.0, 0.10, -1.20, 200, 350, True, True, "Dầm giữa", end_release="cantilever")
    )

    _, catalog, payload = _build_scene_core(info, dark_bg=True)
    u3d = payload["unified_3d"]
    valid_sidx = {m["story_index"] for m in u3d["stories_meta"]}
    assert all(isinstance(el.get("story_index"), int) for el in catalog)
    assert all(el["story_index"] in valid_sidx for el in catalog)

    ana = u3d["analytical_3d"]
    assert len(ana["nodes"]) >= 12
    kinds = {m["kind"] for m in ana["members"]}
    assert {"col", "neck", "beam_main", "beam_console", "plinth", "tie"}.issubset(kinds)
    assert any(abs(m["ecc_mm"][0]) > 1.0 or abs(m["ecc_mm"][1]) > 1.0 for m in ana["members"] if m["kind"] == "col")
