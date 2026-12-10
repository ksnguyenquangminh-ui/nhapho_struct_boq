"""Kiểm thử hồi quy Đợt 99:
1. Vẽ trực tiếp Dầm console (1.2m) & Dầm môi ngoài biên lưới ở Tab 2. Dầm (khi chưa bật ban công ở Tab Sàn)
   không bị rút vào trong sau commit + ensure_story_layouts().
2. Các loại kết cấu dầm mở rộng (Dầm console, Dầm môi, Dầm chuyển đỡ cột) có quy tắc sơ bộ & cảnh báo TCVN chuẩn.
3. Bộ Check Model FEM (hở gối, trùng thanh, console thiếu đối trọng, cột giật ngược, rẽ nhánh FEM 3D) & Tự hàn nút Auto-Weld.
4. Frontend CAD có Sơ đồ FEM (Analytical View), Check Model, Auto-Weld và dropdown loại kết cấu dầm; p1_beam_draw_panel đủ help=.
"""

from __future__ import annotations

import ast
from pathlib import Path

from core.geometry.beam_cad_sync import (
    apply_story_beam_cad_commit,
    build_story_beam_cad_payload,
    evaluate_beam_size_warning,
    recommend_beam_section_mm,
)
from core.geometry.cad_model_checker import auto_weld_story_beams, check_story_cad_model
from models.project_model import BEAM_TYPES, ProjectInfo, StoryBeam

ROOT = Path(__file__).resolve().parent.parent


def test_dot99_manual_console_beam_in_tab2_not_clipped_without_balcony() -> None:
    info = ProjectInfo()
    info.ensure_story_layouts()
    st0 = info.stories[0]
    st0.rear_cantilever_m = 0.0
    W = round(float(info.grid.total_width_m), 3)
    L = round(float(info.grid.total_length_m), 3)

    draft = {}
    pl = build_story_beam_cad_payload(info, 0, "Sàn Tầng 2", [], draft, locked=False)
    beams = list(pl["beams"])
    beams.extend(
        [
            {
                "beam_id": "DCX-0-1",
                "label": "DCX1",
                "beam_type": "Dầm console",
                "position_role": "Dầm giữa",
                "is_secondary": True,
                "active": True,
                "x1_m": 0.1,
                "y1_m": L,
                "x2_m": 0.1,
                "y2_m": round(L + 1.2, 3),
                "b_mm": 200,
                "h_mm": 350,
            },
            {
                "beam_id": "DM-0-2",
                "label": "DM1",
                "beam_type": "Dầm môi",
                "position_role": "Dầm giữa",
                "is_secondary": True,
                "active": True,
                "x1_m": 0.0,
                "y1_m": round(L + 1.125, 3),
                "x2_m": W,
                "y2_m": round(L + 1.125, 3),
                "b_mm": 150,
                "h_mm": 250,
            },
        ]
    )

    apply_story_beam_cad_commit(info, 0, beams, [], draft, lock_after_commit=True)
    info.ensure_story_layouts()

    pl_after = build_story_beam_cad_payload(info, 0, "Sàn Tầng 2", [], draft, locked=True)
    by_id = {b["beam_id"]: b for b in pl_after["beams"]}
    assert "DCX-0-1" in by_id and "DM-0-2" in by_id
    assert by_id["DCX-0-1"]["beam_type"] == "Dầm console"
    assert abs(by_id["DCX-0-1"]["length_m"] - 1.2) < 1e-2
    assert abs(by_id["DCX-0-1"]["y2_m"] - (L + 1.2)) < 1e-2
    assert by_id["DM-0-2"]["beam_type"] == "Dầm môi"
    assert abs(by_id["DM-0-2"]["y1_m"] - (L + 1.125)) < 1e-2


def test_dot99_expanded_beam_types_sizing_check_model_and_auto_weld() -> None:
    for bt in ("Dầm console", "Dầm môi", "Dầm chuyển (đỡ cột)"):
        assert bt in BEAM_TYPES

    info = ProjectInfo()
    info.ensure_story_layouts()
    rb_tr, rh_tr = recommend_beam_section_mm(info, 4.5, is_secondary=True, beam_type="Dầm chuyển (đỡ cột)")
    assert rb_tr >= 250 and rh_tr >= 550
    w_tr = evaluate_beam_size_warning(200, 350, rb_tr, rh_tr, length_m=4.5, is_secondary=True, beam_type="Dầm chuyển (đỡ cột)")
    assert w_tr["is_smaller"] is True

    st0 = info.stories[0]
    W = float(info.grid.total_width_m)
    L = float(info.grid.total_length_m)
    # Dầm phụ hở 200mm so với tim hiệu dụng dầm biên (x_eff = 0.10 & W - 0.10) + 1 dầm trùng + 1 console giữa dầm biên
    st0.beams.extend(
        [
            StoryBeam("DP-GAP", "DP-G", "Dầm phụ", 0.30, 2.0, round(W - 0.30, 3), 2.0, 200, 300, True, True, "Dầm giữa"),
            StoryBeam("DP-DUP", "DP-D", "Dầm phụ", 0.30, 2.0, round(W - 0.30, 3), 2.0, 200, 300, True, True, "Dầm giữa"),
            StoryBeam("DCX-MID", "DCX-M", "Dầm console", round(0.5 * W, 2), L, round(0.5 * W, 2), L + 1.2, 200, 300, True, True, "Dầm giữa"),
        ]
    )
    st1 = info.stories[1]
    first_ax = next(iter(st1.column_sections.keys()))
    st0.column_sections[first_ax] = [200, 300]
    st1.column_sections[first_ax] = [300, 400]

    chk0 = check_story_cad_model(info, 0)
    codes0 = {it["code"] for it in chk0["issues"]}
    assert "CHK-GAP" in codes0
    assert "CHK-DUP" in codes0
    assert "CHK-CONS" in codes0
    assert chk0["fem_mode_advice"] == "3D_RECOMMENDED"

    chk1 = check_story_cad_model(info, 1)
    assert any(it["code"] == "CHK-COL-STEP" for it in chk1["issues"])

    w_res = auto_weld_story_beams(info, 0, tol_m=0.28)
    assert w_res["welded_endpoints"] >= 2
    assert w_res["removed_duplicates"] >= 1
    chk0_after = check_story_cad_model(info, 0)
    codes_after = {it["code"] for it in chk0_after["issues"]}
    assert "CHK-GAP" not in codes_after
    assert "CHK-DUP" not in codes_after


def test_dot99_frontend_analytical_check_model_and_widget_help() -> None:
    osnap_js = (ROOT / "ui/components/struct_cad_editor/frontend/cad_osnap_tools.js").read_text(encoding="utf-8")
    index_html = (ROOT / "ui/components/struct_cad_editor/frontend/index.html").read_text(encoding="utf-8")
    panel_py = ROOT / "ui/components/p1_beam_draw_panel.py"
    panel_src = panel_py.read_text(encoding="utf-8")

    for tok in ("runCadCheckModelJS", "autoWeldBeamsJS", "renderAnalyticalOverlaySVG", "cad-analytical-overlay"):
        assert tok in osnap_js, f"Thiếu '{tok}' trong cad_osnap_tools.js"
    for tok in ("btnAnalytical", "btnCheckModel", "selAddBeamType", "Dầm console", "Dầm chuyển (đỡ cột)", "renderCheckModelInspector", "btnAutoWeldCad"):
        assert tok in index_html, f"Thiếu '{tok}' trong index.html"

    tree = ast.parse(panel_src, filename=str(panel_py))
    widgets = {"button", "selectbox", "number_input", "checkbox", "text_input", "radio", "slider"}
    missing = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in widgets:
            if "help" not in {kw.arg for kw in node.keywords if kw.arg}:
                missing.append((node.lineno, node.func.attr))
    assert not missing, f"Widget thiếu help= trong p1_beam_draw_panel.py: {missing}"
