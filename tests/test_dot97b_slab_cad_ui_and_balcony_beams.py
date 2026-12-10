"""Kiểm thử hồi quy Đợt 97B: CAD Sàn (ô con, xóa ô, vẽ sàn 4 điểm, ban công theo chiều dài thực & dầm BC) và UI p1_slab_draw_panel."""

from __future__ import annotations

import ast
from pathlib import Path

from core.geometry.slab_cad_sync import (
    BALCONY_BEAM_PREFIX,
    apply_story_slab_cad_commit,
    build_story_slab_cad_payload,
)
from core.room_function_catalog import SLAB_UI_ROOM_FUNCTION_LABELS, get_room_function_label
from models.project_model import ProjectInfo, StoryBeam
from ui.components.p1_slab_draw_panel import (
    _safe_slab_ui_fn_label,
    copy_story_slab_layout_to_all_upper_stories,
    format_slab_commit_notice,
)

ROOT = Path(__file__).resolve().parent.parent


def test_dot97b_frontend_slabs_assets_have_4pt_delete_and_balcony_beam_controls() -> None:
    layer_js = (ROOT / "ui/components/struct_cad_editor/frontend/layer_slabs.js").read_text(encoding="utf-8")
    index_html = (ROOT / "ui/components/struct_cad_editor/frontend/index.html").read_text(encoding="utf-8")

    for token in (
        "createCustomSlabFromPoints",
        "polygonAreaM2",
        "deleteSelectedSlabPanel",
        "buildBalconyPreviewBeams",
        "<polygon points=",
        "btnDelSlab",
        "🗑️ Xóa ô sàn",
        "insBcStart",
        "insBcSpan",
        "insBcHasConsole",
        "insBcConB",
        "insBcConH",
        "insBcHasEdge",
        "insBcEdgeB",
        "insBcEdgeH",
        "bc-beam-preview",
    ):
        assert token in layer_js, f"Thiếu '{token}' trong layer_slabs.js"

    for token in (
        "btnToolDrawSlab",
        "📐 Vẽ sàn 4 điểm",
        'state.tool === "draw_slab"',
        "slabPolyPts",
        "slabPolyHover",
        "defaultSlabH",
        "deleteSelectedSlabPanel",
    ):
        assert token in index_html, f"Thiếu '{token}' trong index.html"


def test_dot97b_slab_panel_uses_clean_ui_labels_and_widget_help() -> None:
    panel_path = ROOT / "ui/components/p1_slab_draw_panel.py"
    src = panel_path.read_text(encoding="utf-8")

    assert "SLAB_UI_ROOM_FUNCTION_LABELS" in src
    assert "ROOM_FUNCTION_LABELS" not in src.replace("SLAB_UI_ROOM_FUNCTION_LABELS", "")
    assert "Cầu thang + WC (ô ghép)" not in SLAB_UI_ROOM_FUNCTION_LABELS
    assert _safe_slab_ui_fn_label("cau_thang_wc") == get_room_function_label("cau_thang") == "Cầu thang & Sảnh"

    tree = ast.parse(src, filename=str(panel_path))
    widget_names = {"button", "selectbox", "number_input", "checkbox", "text_input", "radio", "slider"}
    missing_help = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in widget_names:
            kw_names = {kw.arg for kw in node.keywords if kw.arg}
            if "help" not in kw_names:
                missing_help.append((node.lineno, node.func.attr))
    assert not missing_help, f"Widget thiếu help= trong p1_slab_draw_panel.py: {missing_help}"


def test_dot97b_copy_all_stories_and_commit_notice_sync_balcony_beams() -> None:
    info = ProjectInfo()
    info.ensure_story_layouts()
    assert len(info.stories) >= 2

    st0 = info.stories[0]
    xs, ys = info.grid.x_coords_m, info.grid.y_coords_m
    my = round(0.5 * (ys[2] + ys[3]), 3)
    st0.beams.append(
        StoryBeam(
            beam_id="DP-97B-H",
            label="DP97",
            beam_type="Dầm phụ",
            x1_m=xs[0],
            y1_m=my,
            x2_m=xs[1],
            y2_m=my,
            b_mm=200,
            h_mm=300,
            is_secondary=True,
            active=True,
        )
    )

    draft = {}
    pl = build_story_slab_cad_payload(info, 0, "Sàn Tầng 2", [], draft, locked=False)
    panels = list(pl["panels"])

    sub_p1 = next(p for p in panels if p["bay_key"] == "0-2_p1")
    sub_p1["active"] = False
    sub_p1["mode"] = "Trống"

    panels.append(
        {
            "id": "CS-1",
            "kind": "custom_slab",
            "panel_tag": "ST1",
            "mode": "Sàn chính",
            "active": True,
            "func_label": "Phòng ngủ",
            "h_mm": 120,
            "points": [[0.0, 0.0], [2.0, 0.0], [2.0, 2.0], [0.0, 2.0]],
        }
    )

    bc = next(p for p in panels if p["bay_key"] == "BC-FRONT")
    bc["active"] = True
    bc["cantilever_m"] = 1.2
    bc["bc_start_m"] = 0.8
    bc["bc_length_m"] = 2.4
    bc["has_console_beams"] = True
    bc["console_b_mm"] = 200
    bc["console_h_mm"] = 350
    bc["has_edge_beam"] = True
    bc["edge_b_mm"] = 150
    bc["edge_h_mm"] = 250

    res = apply_story_slab_cad_commit(info, 0, panels, [], [], draft, lock_after_commit=True)
    assert res["balcony_beams_count"] >= 3
    notice = format_slab_commit_notice("Sàn Tầng 2", res)
    assert "Dầm console / Dầm môi" in notice
    assert str(res["balcony_beams_count"]) in notice

    n_copied, n_bc_total = copy_story_slab_layout_to_all_upper_stories(info, 0, lock_state=True)
    assert n_copied == len(info.stories) - 1
    assert n_bc_total >= res["balcony_beams_count"] * len(info.stories)

    st1 = info.stories[1]
    assert st1.slab_subpanel_overrides.get("0-2_p1", {}).get("active") is False
    assert len(st1.custom_slabs) == 1
    assert st1.balcony_configs["BC-FRONT"]["start_m"] == 0.8
    assert st1.balcony_configs["BC-FRONT"]["length_m"] == 2.4
    st1_bc_beams = [bm for bm in st1.beams if bm.beam_id.startswith(BALCONY_BEAM_PREFIX)]
    assert len(st1_bc_beams) == res["balcony_beams_count"]

    st1.balcony_configs["BC-FRONT"]["start_m"] = 0.2
    assert st0.balcony_configs["BC-FRONT"]["start_m"] == 0.8
