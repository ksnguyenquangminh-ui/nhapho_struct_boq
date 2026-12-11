"""Kiểm thử hồi quy Đợt 102B:
1. Đồng bộ CAD Tương tác 2 chiều cho 3 phân hệ: Tường (+ phạm vi ETABS + vẽ tường ngăn), Cầu thang/Thang máy, Phần ngầm (Móng + Giằng móng).
2. Frontend `layer_aux_cad.js`, `cad_osnap_tools.js`, `index.html` & wrapper `struct_cad_editor` nạp đủ 3 chế độ mới.
3. Kiểm tra AST `help=` trên các panel UI vừa cập nhật & giữ ngân sách dòng `p1_input_workspace.py` <= 805 dòng.
"""

from __future__ import annotations

import ast
from pathlib import Path

from core.geometry.aux_cad_sync import (
    apply_story_stair_cad_commit,
    apply_story_wall_cad_commit,
    apply_substructure_cad_commit,
    build_story_stair_cad_payload,
    build_story_wall_cad_payload,
    build_substructure_cad_payload,
)
from models.project_model import ProjectInfo
from models.substructure_model import get_or_sync_substructure_config, resolve_substructure_beams
from ui.components.foundation_plan_2d import ensure_foundation_layout
from ui.components.p1_substructure_helpers import _build_cad_foundations_from_layout

ROOT = Path(__file__).resolve().parent.parent


def test_dot102b_wall_stair_and_substructure_cad_sync_roundtrip() -> None:
    info = ProjectInfo()
    info.ensure_story_layouts()

    # 1. Tab 4. Tường: đổi tường + vẽ thêm tường ngăn trên sàn + áp phạm vi Tầng điển hình (không ghi đè Mái)
    w_pl = build_story_wall_cad_payload(info, 0, "Sàn Tầng 2", locked=False)
    assert len(w_pl["walls"]) >= 10
    walls_ed = list(w_pl["walls"])
    walls_ed[0]["thickness_mm"] = 220
    walls_ed[0]["opening_ratio"] = 0.25
    pws_ed = [
        {
            "wall_id": "SPW-CAD-1",
            "name": "Vách WC CAD",
            "x1_m": 0.5, "y1_m": 2.1, "x2_m": 3.5, "y2_m": 2.1,
            "thickness_mm": 100, "height_m": 3.0, "opening_ratio": 0.1,
        }
    ]
    w_res = apply_story_wall_cad_commit(info, 0, walls_ed, pws_ed, edit_scope="typical")
    assert w_res["partition_walls"] == 1
    assert 1 in w_res["synced_stories"]
    roof_idx = len(info.stories) - 1
    assert roof_idx not in w_res["synced_stories"]
    assert len(info.stories[1].slab_partition_walls) == 1
    assert info.stories[1].slab_partition_walls[0].name == "Vách WC CAD"
    assert len(info.stories[roof_idx].slab_partition_walls) == 0

    # 2. Tab 5. Cầu thang & Thang máy: bật + dời sang ô (0, 2) + bật thang máy
    st_pl = build_story_stair_cad_payload(info, 0, "Sàn Tầng 2", locked=False)
    sw_ed = dict(st_pl["stair"], enabled=True, bay_ix=0, bay_iy=2, num_steps=23, waist_mm=140, stair_type_code="3_ve_chu_U")
    ev_ed = dict(st_pl["elevator"], enabled=True, shaft_w_m=1.6, shaft_l_m=1.6)
    st_res = apply_story_stair_cad_commit(info, sw_ed, ev_ed)
    assert st_res["stair_enabled"] is True and st_res["stair_bay"] == "0-2" and st_res["elevator_enabled"] is True
    assert info.stairwell.num_steps == 23 and info.stairwell.waist_mm == 140

    # 3. Tab 6. Phần ngầm: chỉnh lệch tâm + kích thước móng + b×h giằng móng qua CAD
    layout = ensure_foundation_layout(info)
    cfg = get_or_sync_substructure_config(info)
    resolved = resolve_substructure_beams(cfg, neck_column_height_m=1.0)
    fnds, strips, _ = _build_cad_foundations_from_layout(info, layout)
    sub_pl = build_substructure_cad_payload(info, layout, cfg, resolved, fnds, strips, locked=False)
    assert len(sub_pl["foundations"]) >= 4 and len(sub_pl["tie_beams"]) >= 4
    fnds_ed = list(sub_pl["foundations"])
    fnds_ed[0]["hm_m"] = 0.85
    fnds_ed[0]["ecc_x_m"] = 0.25
    ties_ed = list(sub_pl["tie_beams"])
    ties_ed[0]["b_mm"] = 250
    ties_ed[0]["h_mm"] = 450
    s_res = apply_substructure_cad_commit(info, layout, cfg, fnds_ed, ties_ed)
    assert s_res["foundations_updated"] >= 1 and s_res["ties_updated"] >= 1
    assert cfg.tie_pairs[0].b_mm == 250 and cfg.tie_pairs[0].h_mm == 450


def test_dot102b_frontend_wiring_line_budget_and_widget_help() -> None:
    aux_js = (ROOT / "ui/components/struct_cad_editor/frontend/layer_aux_cad.js").read_text(encoding="utf-8")
    index_html = (ROOT / "ui/components/struct_cad_editor/frontend/index.html").read_text(encoding="utf-8")
    for tok in ("renderWallsSVG", "renderStairsSVG", "renderSubstructureSVG", "runAuxCheckModelJS", "renderAuxAnalyticalSVG", "AUD-FND-OVERLAP"):
        assert tok in aux_js, f"Thiếu '{tok}' trong layer_aux_cad.js"
    for tok in ("layer_aux_cad.js", "StructAuxCadLayer", '"walls"', '"stairs"', '"substructure"'):
        assert tok in index_html, f"Thiếu '{tok}' trong index.html"

    ws_lines = len((ROOT / "ui/components/p1_input_workspace.py").read_text(encoding="utf-8").splitlines())
    assert ws_lines <= 805, f"p1_input_workspace.py vượt trần dòng: {ws_lines}"

    widgets = {"button", "selectbox", "number_input", "checkbox", "text_input", "radio", "slider"}
    for rel in ("ui/components/p1_wall_editor.py", "ui/components/p1_stair_draw_panel.py", "ui/components/p1_substructure_tab.py"):
        fp = ROOT / rel
        tree = ast.parse(fp.read_text(encoding="utf-8"), filename=str(fp))
        missing = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in widgets:
                if "help" not in {kw.arg for kw in node.keywords if kw.arg}:
                    missing.append((node.lineno, node.func.attr))
        assert not missing, f"Widget thiếu help= trong {rel}: {missing}"
