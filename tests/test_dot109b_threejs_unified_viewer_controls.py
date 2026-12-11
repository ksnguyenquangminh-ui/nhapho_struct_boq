"""Kiểm thử hồi quy Đợt 109B: Trình xem 3D Three.js hợp nhất (Tường 3D, Cô lập tầng, Mặt cắt X/Y/Z, Physical <-> Analytical)."""

from __future__ import annotations

import re
from pathlib import Path

from core.geometry.unified_cad_scene import resolve_unified_ground_support_beams
from models.project_model import GridSystem, ProjectInfo
from ui.components.model_3d_html import build_interactive_3d_html
from ui.components.model_3d_scene import _build_scene_core

ROOT = Path(__file__).resolve().parent.parent


def test_dot109b_threejs_html_has_walls_story_isolation_section_plane_and_analytical_modes() -> None:
    info = ProjectInfo(grid=GridSystem(x_spans_m=[4.5], y_spans_m=[4.0, 4.0]))
    info.soil.tie_beam_placement = "Cả hai (Giằng móng đỉnh đài + Đà kiềng ±0.00)"
    info.ensure_story_layouts()
    g_segs = resolve_unified_ground_support_beams(info, include_same_elev_ties=False)
    info.soil.foundation_layout["substructure_v2_walls"] = {
        g_segs[0]["seg_key"]: {"thickness_mm": 200, "brick_type": "tuong_gach_ong_xay_vua", "align_mode": "left", "custom_height_m": 0.0}
    }

    fig, catalog, payload = _build_scene_core(info, dark_bg=True)
    html_dark = build_interactive_3d_html(
        fig, catalog, dark_bg=True, scene_payload=payload,
        show_status_mode=False, controls_bottom=True, show_xray=False, floating_info=True,
    )
    html_light = build_interactive_3d_html(fig, catalog, dark_bg=False, scene_payload=payload)

    for html in (html_dark, html_light):
        for tok in (
            'data-layer="wall"',
            'id="ext3dBar"',
            'id="btnViewPhysical"',
            'id="btnViewHybrid"',
            'id="btnViewAnalytical"',
            'id="selStoryIso"',
            'id="chkStoryBelow"',
            'id="selSectionAxis"',
            'id="rngSectionCut"',
            'id="btnSectionFlip"',
            "localClippingEnabled = true",
            "THREE.Plane(",
            "buildUnifiedWalls3d",
            "buildAnalytical3d",
            "applyStoryFilter",
            "applyViewMode3d",
            "__isClipped3d",
            "WALL-T1-",
        ):
            assert tok in html, f"Thiếu '{tok}' trong HTML 3D Three.js"
        # Không còn placeholder chưa thay
        for ph in ("__EXT_CSS__", "__EXT_BAR_HTML__", "__EXT_JS__", "__BG__", "__CARD_BG__", "__ACCENT__"):
            assert ph not in html, f"Placeholder chưa được thay thế: {ph}"

    # Tương thích ngược khi gọi build_interactive_3d_html không truyền scene_payload
    html_fallback = build_interactive_3d_html(fig, catalog, dark_bg=True, scene_payload=None)
    assert "THREE.Raycaster" in html_fallback
    assert "applyViewMode3d" in html_fallback


def test_dot109b_template_line_budget_and_script_tags_present() -> None:
    tpl_lines = len((ROOT / "ui/components/model_3d_webgl_tpl.py").read_text(encoding="utf-8").splitlines())
    assert tpl_lines <= 1010, f"model_3d_webgl_tpl.py vượt ngân sách dòng: {tpl_lines}"

    info = ProjectInfo()
    info.ensure_story_layouts()
    fig, catalog, payload = _build_scene_core(info, dark_bg=True)
    html = build_interactive_3d_html(fig, catalog, dark_bg=True, scene_payload=payload)
    scripts = [s for s in re.findall(r"<script(?:\s[^>]*)?>(.*?)</script>", html, flags=re.S | re.I) if s.strip()]
    assert len(scripts) == 1
    assert "startThree();" in scripts[0]
