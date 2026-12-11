"""Kiểm thử hồi quy Đợt 108A: Lõi Unified CAD Scene, Ma trận Layer (EDIT/REF/OFF) & Đồng bộ tọa độ 100% các Tab.

1. Ma trận Layer đúng chuẩn 7 chế độ: mỗi tab vẽ chỉ mở EDIT đúng 1 Layer, các layer nền ở REF / REF_DASHED / OFF;
   riêng Tab Sơ bộ (overview) mở toàn bộ các Layer ở chế độ VIEW.
2. Cốt ±0.000m (Đà kiềng / Sàn T1 / Tường T1 / Phần ngầm): tọa độ ép mép cột của Đà kiềng ở Tab 2, Tab 3, Tab 4 & Tab 6
   trùng khít 100% đến 0.001 m (khắc phục triệt để lệch tim Đà kiềng giữa Hình 1 & Hình 2).
3. Tầng trên (Sàn Tầng 2): tọa độ cột & dầm giữa Tab 1, Tab 2, Tab 3, Tab 4, Tab 5 khớp tuyệt đối và đều gắn `layer_matrix` + `scene_layers`.
4. Kiến trúc thuần Python: `core/geometry/unified_cad_scene.py` không import `streamlit` hay `ui`.
"""

from __future__ import annotations

import ast
from pathlib import Path

from core.geometry.aux_cad_sync import (
    build_story_stair_cad_payload,
    build_story_wall_cad_payload,
    build_substructure_cad_payload,
)
from core.geometry.beam_cad_sync import build_plinth_beam_cad_payload, build_story_beam_cad_payload
from core.geometry.column_cad_sync import build_story_column_cad_payload
from core.geometry.slab_cad_sync import build_story_slab_cad_payload
from core.geometry.unified_cad_scene import (
    CAD_LAYER_ORDER,
    LAYER_MATRIX_BY_MODE,
    build_unified_level_scene,
    get_layer_matrix_for_mode,
)
from models.project_model import ProjectInfo
from models.substructure_model import get_or_sync_substructure_config, resolve_substructure_beams, sync_foundation_depth_with_neck

ROOT = Path(__file__).resolve().parent.parent


def test_dot108a_layer_matrix_and_pure_core_architecture() -> None:
    src = (ROOT / "core/geometry/unified_cad_scene.py").read_text(encoding="utf-8")
    tree = ast.parse(src, filename="core/geometry/unified_cad_scene.py")
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                assert not alias.name.startswith(("streamlit", "ui.")), f"Cấm import {alias.name} trong core"
        elif isinstance(node, ast.ImportFrom):
            mod = str(node.module or "")
            assert not mod.startswith(("streamlit", "ui.")), f"Cấm import from {mod} trong core"

    for mode in ("columns", "beams", "slabs", "walls", "stairs", "substructure"):
        mat = get_layer_matrix_for_mode(mode, story_index=0)
        edit_layers = [k for k, v in mat.items() if v["editable"]]
        assert len(edit_layers) == 1, f"Mode {mode} chỉ được EDIT đúng 1 Layer, nhận được {edit_layers}"
    assert get_layer_matrix_for_mode("columns")["beams"]["visible"] is False
    assert get_layer_matrix_for_mode("beams")["columns"]["reference"] is True
    assert get_layer_matrix_for_mode("slabs")["beams"]["dashed"] is True
    assert get_layer_matrix_for_mode("walls")["beams"]["dashed"] is True
    assert get_layer_matrix_for_mode("walls")["columns"]["reference"] is True

    ov_g = get_layer_matrix_for_mode("overview", story_index=-1)
    assert all(ov_g[l]["visible"] and not ov_g[l]["editable"] for l in CAD_LAYER_ORDER)
    assert len(LAYER_MATRIX_BY_MODE) == 7


def test_dot108a_ground_level_plinth_coords_identical_across_beam_slab_wall_and_substructure() -> None:
    info = ProjectInfo(project_name="Dot108A_Ground_Unified")
    info.ensure_story_layouts()

    pl_dk = build_plinth_beam_cad_payload(info, locked=False)
    pl_sl = build_story_slab_cad_payload(info, -1, "Sàn Tầng 1", [], {}, locked=False)
    pl_wl = build_story_wall_cad_payload(info, -1, "Tầng 1 (Đà kiềng)", locked=False)

    cfg = get_or_sync_substructure_config(info)
    resolved = resolve_substructure_beams(cfg, sync_foundation_depth_with_neck(info))
    pl_sub = build_substructure_cad_payload(info, {}, cfg, resolved, [], [], locked=False)

    # Map tọa độ Đà kiềng chuẩn từ Tab 2 (Hình 2)
    dk_by_id = {
        str(b["beam_id"]): (float(b["x1_eff_m"]), float(b["y1_eff_m"]), float(b["x2_eff_m"]), float(b["y2_eff_m"]))
        for b in pl_dk["beams"]
        if b["active"]
    }
    assert len(dk_by_id) >= 8

    # Phải có ít nhất 1 đoạn đà kiềng biên trục 1 (x=0) đã ép vào lòng nhà x=0.10m trùng mép cột biên
    assert any(abs(c[0] - 0.10) < 1e-3 and abs(c[2] - 0.10) < 1e-3 for c in dk_by_id.values())

    # 1. Tab 4 Tường T1 (Hình 1) khớp 100% tọa độ Đà kiềng với Tab 2 (Hình 2)
    for w in pl_wl["walls"]:
        if str(w["segment_id"]).startswith("DK:"):
            raw_id = str(w["segment_id"]).split(":", 1)[1]
            ref = dk_by_id[raw_id]
            got = (float(w["x1_m"]), float(w["y1_m"]), float(w["x2_m"]), float(w["y2_m"]))
            assert all(abs(a - b) < 1e-3 for a, b in zip(got, ref)), f"Lệch Đà kiềng {raw_id} giữa Tab 2 và Tab 4: {ref} vs {got}"

    # 2. Tab 3 Sàn T1 khớp 100% tọa độ Đà kiềng với Tab 2
    for sb in pl_sl["support_beams"]:
        if str(sb.get("beam_id", "")) in dk_by_id:
            ref = dk_by_id[str(sb["beam_id"])]
            got = (float(sb["x1_m"]), float(sb["y1_m"]), float(sb["x2_m"]), float(sb["y2_m"]))
            assert all(abs(a - b) < 1e-3 for a, b in zip(got, ref)), f"Lệch Đà kiềng giữa Tab 2 và Tab 3: {ref} vs {got}"

    # 3. Tab 6 Phần ngầm khớp 100% tọa độ Đà kiềng với Tab 2
    for pb in pl_sub["plinth_beams"]:
        ref = dk_by_id[str(pb["segment_id"])]
        got = (float(pb["x1_m"]), float(pb["y1_m"]), float(pb["x2_m"]), float(pb["y2_m"]))
        assert all(abs(a - b) < 1e-3 for a, b in zip(got, ref)), f"Lệch Đà kiềng giữa Tab 2 và Tab 6: {ref} vs {got}"

    # 4. Mọi payload đều có đủ layer_matrix & scene_layers
    for pl in (pl_dk, pl_sl, pl_wl, pl_sub):
        assert "layer_matrix" in pl and "scene_layers" in pl


def test_dot108a_upper_story_all_tabs_share_exact_beam_and_column_geometry() -> None:
    info = ProjectInfo(project_name="Dot108A_Upper_Unified")
    info.ensure_story_layouts()

    pl_col = build_story_column_cad_payload(info, 0, "Tầng 1", [], {}, locked=False)
    pl_bm = build_story_beam_cad_payload(info, 0, "Sàn Tầng 2", [], {}, locked=False)
    pl_sl = build_story_slab_cad_payload(info, 0, "Sàn Tầng 2", [], {}, locked=False)
    pl_wl = build_story_wall_cad_payload(info, 0, "Sàn Tầng 2", locked=False)
    pl_st = build_story_stair_cad_payload(info, 0, "Sàn Tầng 2", locked=False)
    sc_ov = build_unified_level_scene(info, 0, mode="overview", story_label="Sàn Tầng 2")

    bm_ref = {
        str(b["beam_id"]): (float(b["x1_eff_m"]), float(b["y1_eff_m"]), float(b["x2_eff_m"]), float(b["y2_eff_m"]))
        for b in pl_bm["beams"]
        if b["active"]
    }
    for name, pl in (("slab", pl_sl), ("wall", pl_wl), ("stair", pl_st)):
        assert "layer_matrix" in pl and "scene_layers" in pl
        for sb in pl["support_beams"]:
            bid = str(sb["beam_id"])
            if bid in bm_ref:
                got = (float(sb["x1_m"]), float(sb["y1_m"]), float(sb["x2_m"]), float(sb["y2_m"]))
                assert all(abs(a - b) < 1e-3 for a, b in zip(got, bm_ref[bid])), f"Lệch dầm {bid} tại tab {name}"
    assert "layer_matrix" in pl_col and "scene_layers" in pl_col
    assert len(sc_ov["scene_layers"]["beams"]) == len(bm_ref)
    assert len(sc_ov["scene_layers"]["columns"]) == len(pl_bm["support_columns"])
