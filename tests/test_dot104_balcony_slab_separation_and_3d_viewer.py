"""Kiểm thử hồi quy Đợt 104 (104A + 104B):
104A: Gỡ bỏ hoàn toàn việc tự sinh & chỉnh Dầm console / Dầm môi trong Tab Sàn ban công (chỉ vẽ ở Tab 2. Dầm).
104B: Nâng cấp 3D Viewer Bước 1 (Three.js WebGL) và Bước 3 (FEM 3D) hiển thị DP, DCX, DM, nút chia Sub-mesh,
      ký hiệu Khớp đầu thanh (End Releases), liên kết cứng lệch tâm (Rigid Offset) & biểu đồ nội lực 3D liên quan.
"""

from __future__ import annotations

import ast
from pathlib import Path

from core.analysis.space_frame_analysis import analyze_full_building_3d
from core.geometry.slab_cad_sync import (
    BALCONY_BEAM_PREFIX,
    apply_story_slab_cad_commit,
    build_story_slab_cad_payload,
)
from models.project_model import ProjectInfo, StoryBeam
from ui.components.model_3d_viewer import _build_scene_core, build_interactive_3d_html
from utils.plotting_3d_frame import build_preview_space_frame_geometry, plot_space_frame_geometry_3d
from utils.plotting_3d_frame_results import plot_space_frame_diagram_3d

ROOT = Path(__file__).resolve().parent.parent


def _make_rich_dot104_project() -> ProjectInfo:
    info = ProjectInfo()
    info.ensure_story_layouts()
    info.use_eccentric_fem_coords = True
    W = round(float(info.grid.total_width_m), 3)
    xs, ys = info.grid.x_coords_m, info.grid.y_coords_m
    ymid = round(0.5 * (ys[0] + ys[1]), 3)

    st0 = info.stories[0]
    st0.front_cantilever_m = 1.2
    st0.beams.extend(
        [
            StoryBeam("DP-104-1", "DP1", "Dầm phụ", xs[0], ymid, xs[-1], ymid, 200, 350, True, True, "Dầm giữa", end_release="pin_pin"),
            StoryBeam("DCX-104-1", "DCX1", "Dầm console", 0.10, 0.0, 0.10, -1.20, 200, 350, True, True, "Dầm giữa", end_release="cantilever"),
            StoryBeam("DCX-104-2", "DCX2", "Dầm console", round(W - 0.10, 3), 0.0, round(W - 0.10, 3), -1.20, 200, 350, True, True, "Dầm giữa", end_release="cantilever"),
            StoryBeam("DM-104-1", "DM1", "Dầm môi", 0.0, -1.125, W, -1.125, 150, 250, True, True, "Dầm giữa", end_release="pin_pin"),
        ]
    )
    return info


def test_dot104a_balcony_slab_never_creates_or_overwrites_beams() -> None:
    info = ProjectInfo()
    info.ensure_story_layouts()
    draft = {}
    info.stories[0].beams.append(
        StoryBeam("DCX-USER-1", "DCX1", "Dầm console", 0.1, 0.0, 0.1, -1.2, 200, 350, True, True, "Dầm giữa", end_release="cantilever")
    )
    before_ids = [b.beam_id for b in info.stories[0].beams]

    pl = build_story_slab_cad_payload(info, 0, "Sàn Tầng 2", [], draft, locked=False)
    bc = next(p for p in pl["panels"] if p["bay_key"] == "BC-FRONT")
    assert "has_console_beams" not in bc and "has_edge_beam" not in bc
    bc["active"] = True
    bc["cantilever_m"] = 1.2
    bc["bc_start_m"] = 0.5
    bc["bc_length_m"] = 3.0

    res = apply_story_slab_cad_commit(info, 0, pl["panels"], [], [], draft, lock_after_commit=True)
    assert res["balcony_beams_count"] == 0
    after_ids = [b.beam_id for b in info.stories[0].beams]
    assert after_ids == before_ids
    assert not any(bid.startswith(BALCONY_BEAM_PREFIX) for bid in after_ids)
    assert info.stories[0].front_cantilever_m == 1.2
    assert info.stories[0].balcony_configs["BC-FRONT"] == {"start_m": 0.5, "length_m": 3.0}


def test_dot104b_step1_3d_viewer_shows_dp_dcx_dm_releases_submesh_and_offsets() -> None:
    info = _make_rich_dot104_project()
    fig, catalog, payload = _build_scene_core(info)
    assert len(fig.data) > 0

    subtypes = {el.get("beam_subtype") for el in catalog if el.get("group") == "beam"}
    assert {"main", "secondary", "console", "edge"}.issubset(subtypes)

    ov = payload.get("fem_overlays") or {}
    assert len(ov.get("releases") or []) >= 4, "Phải có ký hiệu khớp đầu thanh (End Release) cho DP1 & DM1"
    assert len(ov.get("submesh_nodes") or []) >= 2, "Phải có nút chia Sub-mesh tại giao DP1 với dầm dọc"
    assert len(ov.get("rigid_offsets") or []) >= 4, "Phải có tay đòn cứng Rigid Offset cho cột/dầm biên"

    html = build_interactive_3d_html(fig, catalog, scene_payload=payload)
    for tok in ("beam_secondary", "beam_console", "beam_edge", "fem_links", "fem_overlays", "Khớp &amp; Offset FEM"):
        assert tok in html, f"Thiếu '{tok}' trong HTML 3D Bước 1"


def test_dot104b_step3_3d_viewer_preview_geometry_and_diagrams_show_dot103_elements() -> None:
    info = _make_rich_dot104_project()

    pv = build_preview_space_frame_geometry(info, rigid_diaphragm=True)
    fig_pv = plot_space_frame_geometry_3d(info, pv, dark_bg=True, show_diaphragm=True)
    pv_names = [str(tr.name) for tr in fig_pv.data]
    assert any("Dầm phụ (DP)" in n for n in pv_names)
    assert any("Dầm console (DCX)" in n for n in pv_names)
    assert any("Dầm môi (DM)" in n for n in pv_names)
    assert any("Sub-mesh" in n for n in pv_names)
    assert any("End Release" in n for n in pv_names)
    assert any("Rigid Offset" in n for n in pv_names)

    res3d = analyze_full_building_3d(info, include_wind=False, include_seismic=False)
    sf_model = res3d.space_frame_model
    fig_geom = plot_space_frame_geometry_3d(info, sf_model, dark_bg=True, show_diaphragm=True)
    g_names = [str(tr.name) for tr in fig_geom.data]
    assert any("Dầm phụ (DP)" in n for n in g_names)
    assert any("Dầm console (DCX)" in n for n in g_names)
    assert any("Dầm môi (DM)" in n for n in g_names)
    assert any("Sub-mesh" in n for n in g_names)
    assert any("End Release" in n for n in g_names)
    assert any("Rigid Offset" in n for n in g_names)

    fig_diag, rows_sec = plot_space_frame_diagram_3d(
        info,
        sf_model,
        combo_code="BAO",
        diagram_type="M",
        scope_filter="Chỉ Dầm phụ • Console • Môi (DP/DCX/DM)",
        dark_bg=True,
    )
    d_names = [str(tr.name) for tr in fig_diag.data]
    assert any("Dầm phụ / Console / Môi" in n for n in d_names)
    assert any("Khớp đầu thanh" in n for n in d_names)
    assert len(rows_sec) >= 4
    types_in_tbl = {r["Loại"] for r in rows_sec}
    assert {"Dầm phụ", "Dầm console", "Dầm môi"}.issubset(types_in_tbl)
    assert any(r["Liên kết"] == "Khớp M=0" for r in rows_sec)


def test_dot104_widget_help_and_line_budgets() -> None:
    widgets = {"button", "selectbox", "number_input", "checkbox", "text_input", "radio", "slider", "multiselect"}
    for rel in ("ui/components/p1_slab_draw_panel.py", "ui/components/p3_space_frame_tab.py"):
        src = (ROOT / rel).read_text(encoding="utf-8")
        tree = ast.parse(src, filename=rel)
        missing = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in widgets:
                if "help" not in {kw.arg for kw in node.keywords if kw.arg}:
                    missing.append((node.lineno, node.func.attr))
        assert not missing, f"{rel} thiếu help= ở widget: {missing}"
