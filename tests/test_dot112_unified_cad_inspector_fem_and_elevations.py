"""Kiểm thử hồi quy Đợt 112:
1. Lõi thuần Python `cad_inspector_meta.py` cung cấp đầy đủ cao độ & ngữ cảnh mô hình FEM cho mọi loại cấu kiện.
2. Toàn bộ cấu kiện (Cột, Dầm, Đà kiềng, Sàn, Lỗ mở, Tường, Vách ngăn, Cầu thang, Thang máy, Móng, Giằng móng)
   đều hiển thị bảng thông số chi tiết: Mô hình nội lực 2D / 3D + Ràng buộc cao độ.
3. Loại bỏ hoàn toàn cụm `(Revit/BIM)` khỏi bảng ràng buộc cao độ.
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
from core.geometry.cad_inspector_meta import build_cad_inspector_meta
from core.geometry.slab_cad_sync import build_story_slab_cad_payload
from models.project_model import ProjectInfo
from models.substructure_model import get_or_sync_substructure_config, resolve_substructure_beams, sync_foundation_depth_with_neck

ROOT = Path(__file__).resolve().parent.parent


def test_dot112_pure_core_cad_inspector_meta_for_all_element_payloads() -> None:
    src = (ROOT / "core/geometry/cad_inspector_meta.py").read_text(encoding="utf-8")
    tree = ast.parse(src, filename="core/geometry/cad_inspector_meta.py")
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                assert not alias.name.startswith(("streamlit", "ui.")), f"Cấm import {alias.name} trong core"
        elif isinstance(node, ast.ImportFrom):
            mod = str(node.module or "")
            assert not mod.startswith(("streamlit", "ui.")), f"Cấm import from {mod} trong core"

    info = ProjectInfo()
    info.ensure_story_layouts()
    info.elevator.enabled = True
    h0 = float(info.stories[0].height_m)

    pl_bm = build_story_beam_cad_payload(info, 0, "Sàn Tầng 2", [], {}, locked=False)
    assert abs(pl_bm["cad_inspector_meta"]["z_top_m"] - h0) < 1e-3
    assert pl_bm["cad_inspector_meta"]["level_label"]

    pl_dk = build_plinth_beam_cad_payload(info, locked=False)
    assert abs(pl_dk["cad_inspector_meta"]["z_top_m"] - 0.0) < 1e-3

    pl_sl = build_story_slab_cad_payload(info, 0, "Sàn Tầng 2", [], {}, locked=False)
    assert abs(pl_sl["cad_inspector_meta"]["z_top_m"] - h0) < 1e-3
    pl_sl_g = build_story_slab_cad_payload(info, -1, "Sàn Tầng 1", [], {}, locked=False)
    assert abs(pl_sl_g["cad_inspector_meta"]["z_top_m"] - 0.0) < 1e-3

    pl_wl = build_story_wall_cad_payload(info, -1, "Tầng 1 (Đà kiềng)", locked=False)
    assert abs(pl_wl["cad_inspector_meta"]["z_bot_m"] - 0.0) < 1e-3
    assert abs(pl_wl["cad_inspector_meta"]["z_top_m"] - h0) < 1e-3

    pl_st = build_story_stair_cad_payload(info, 0, "Tầng 1", locked=False)
    assert abs(pl_st["cad_inspector_meta"]["z_landing_m"] - 0.5 * h0) < 1e-2
    assert pl_st["cad_inspector_meta"]["z_pit_m"] < 0.0

    neck_h = sync_foundation_depth_with_neck(info)
    cfg = get_or_sync_substructure_config(info)
    resolved = resolve_substructure_beams(cfg, neck_h)
    pl_sub = build_substructure_cad_payload(info, {}, cfg, resolved, [], [], locked=False)
    assert abs(pl_sub["cad_inspector_meta"]["z_tie_m"] - (-neck_h)) < 1e-3
    assert abs(pl_sub["cad_inspector_meta"]["z_plinth_m"] - 0.0) < 1e-3

    # Kiểm tra nhánh có tầng hầm
    info.basement.enabled = True
    info.basement.clear_height_m = 2.4
    m_sub_bm = build_cad_inspector_meta(info, -2, "substructure", resolved=resolved)
    assert abs(m_sub_bm["z_fnd_top_m"] - (-2.4)) < 1e-3


def test_dot112_frontend_all_inspectors_unified_and_no_revit_bim_label() -> None:
    html = (ROOT / "ui/components/struct_cad_editor/frontend/index.html").read_text(encoding="utf-8")
    lsl = (ROOT / "ui/components/struct_cad_editor/frontend/layer_slabs.js").read_text(encoding="utf-8")
    laux = (ROOT / "ui/components/struct_cad_editor/frontend/layer_aux_cad.js").read_text(encoding="utf-8")

    # 1. Đã bỏ hoàn toàn chữ Revit/BIM khỏi ràng buộc cao độ
    assert "Revit/BIM" not in html
    assert "Revit/BIM" not in lsl
    assert "Revit/BIM" not in laux

    # 2. Cột & Dầm đều có bảng Mô hình nội lực 2D / 3D + Ràng buộc cao độ
    for tok in ("Ràng buộc cao độ cột", "Ràng buộc cao độ dầm", "state.cadMeta = pl.cad_inspector_meta"):
        assert tok in html, f"Thiếu '{tok}' trong index.html"
    assert html.count("Mô hình nội lực 2D / 3D:") >= 2

    # 3. Sàn & Lỗ mở đều có bảng Mô hình nội lực 2D / 3D + Ràng buộc cao độ
    for tok in ("Ràng buộc cao độ sàn", "Ràng buộc cao độ lỗ mở", "Mô hình nội lực 2D / 3D:"):
        assert tok in lsl, f"Thiếu '{tok}' trong layer_slabs.js"
    assert lsl.count("Mô hình nội lực 2D / 3D:") >= 2

    # 4. Tường, Vách ngăn, Cầu thang, Thang máy, Móng, Giằng móng đều có đủ 2 khối
    for tok in (
        "Ràng buộc cao độ tường",
        "Ràng buộc cao độ tường ngăn",
        "Ràng buộc cao độ cầu thang",
        "Ràng buộc cao độ giếng thang máy",
        "Ràng buộc cao độ móng",
        "Ràng buộc cao độ giằng móng",
    ):
        assert tok in laux, f"Thiếu '{tok}' trong layer_aux_cad.js"
    assert laux.count("Mô hình nội lực 2D / 3D:") >= 6
