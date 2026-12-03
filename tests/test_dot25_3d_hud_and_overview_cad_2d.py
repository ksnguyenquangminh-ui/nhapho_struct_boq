"""Kiểm thử Đợt 25: 3D đúng tọa độ lệch biên, Floating HUD ẩn panel dưới & X-ray ở Bước 1, và 2D AutoCAD tổng hợp."""

from models.project_model import GridSystem, ProjectInfo
from ui.components.model_3d_html import build_interactive_3d_html
from ui.components.model_3d_primitives import _build_scene_core
from utils.overview_cad_2d import plot_overview_elevation_cad_2d, plot_overview_plan_cad_2d


def test_3d_scene_uses_eccentric_coords_and_skips_inactive_columns():
    info = ProjectInfo(grid=GridSystem(x_spans_m=[4.0, 4.0], y_spans_m=[4.0, 4.0]))
    info.ensure_story_layouts()
    info.column_layout["2-B"]["active"] = False

    _, catalog, _ = _build_scene_core(info, dark_bg=True)
    col_uids = {el["uid"] for el in catalog if el["group"] == "col"}
    fnd_uids = {el["uid"] for el in catalog if el["group"] == "fnd"}

    assert "COL-1-A-S1" in col_uids
    assert "COL-2-B-S1" not in col_uids
    assert "FND-2-B" not in fnd_uids

    # Cột góc 1-A ép phẳng biên (x0=0, y0=0)
    c1a = next(el for el in catalog if el["uid"] == "COL-1-A-S1")
    assert c1a["bbox"][0] == 0.0 and c1a["bbox"][1] == 0.0

    # Dầm biên trái dọc Y cũng ép phẳng x0=0
    bm_left = next(
        el for el in catalog
        if el["group"] == "beam" and "BY-1-0" in el["uid"]
    )
    assert bm_left["bbox"][0] == 0.0


def test_3d_html_step1_hides_xray_and_enables_floating_hud():
    info = ProjectInfo()
    info.ensure_story_layouts()
    fig, catalog, payload = _build_scene_core(info, dark_bg=True)

    html_p1 = build_interactive_3d_html(
        fig, catalog, dark_bg=True, scene_payload=payload,
        show_status_mode=False, controls_bottom=True, show_xray=False, floating_info=True,
    )
    assert '<div class="wrap hide-status controls-bottom hide-xray floating-info">' in html_p1
    assert 'id="hudCard"' in html_p1
    assert "const ALLOW_XRAY = false;" in html_p1

    # Bước 4 mặc định vẫn giữ X-ray
    html_p4 = build_interactive_3d_html(fig, catalog, dark_bg=True, scene_payload=payload)
    assert '<div class="wrap ">' in html_p4
    assert "const ALLOW_XRAY = true;" in html_p4


def test_overview_cad_2d_plan_and_elevation_render_cleanly():
    info = ProjectInfo(grid=GridSystem(x_spans_m=[4.5], y_spans_m=[4.0, 4.0]))
    info.ensure_story_layouts()
    info.column_layout["2-B"]["active"] = False

    for fk in ("substructure", "ground", "story_0"):
        fig_p = plot_overview_plan_cad_2d(info, floor_key=fk)
        assert len(fig_p.data) > 0

    fig_ex = plot_overview_elevation_cad_2d(info, cut_direction="X", axis_label="A")
    fig_ey = plot_overview_elevation_cad_2d(info, cut_direction="Y", axis_label="1")
    assert len(fig_ex.data) > 0
    assert len(fig_ey.data) > 0
