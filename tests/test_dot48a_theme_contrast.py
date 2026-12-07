"""Kiểm thử Đợt 48A: Phân cấp thị giác 4 tầng & Tương phản Light Mode toàn ứng dụng."""

from __future__ import annotations

import pathlib

from ui.ui_theme_css import (
    THEME_PRESETS,
    build_brand_card_html,
    build_theme_css,
    get_active_theme_palette,
    is_light_theme,
)


def test_dot48a_light_themes_have_layered_surface_depth() -> None:
    """4 bảng màu Sáng phải tách bạch độ sâu giữa nền trang, sidebar, thẻ nổi và khay tab con."""
    light_keys = [k for k, v in THEME_PRESETS.items() if v["mode"] == "light"]
    assert len(light_keys) == 4
    for key in light_keys:
        p = THEME_PRESETS[key]
        assert p["app_bg"] != p["surface_bg"], f"{key}: app_bg trùng surface_bg"
        assert p["sidebar_bg"] != p["app_bg"], f"{key}: sidebar_bg trùng app_bg"
        assert p["surface_elev"] != p["surface_bg"], f"{key}: surface_elev trùng surface_bg"
        assert p.get("border_strong") and p["border_strong"] != p["border"]
        assert is_light_theme(key) is True
        assert get_active_theme_palette(key)["mode"] == "light"


def test_dot48a_css_four_tier_visual_hierarchy_all_themes() -> None:
    """CSS 8 bảng màu có đủ biến --nhapho-*, phân cấp Tiêu đề / Tab cha-con / Độ sâu khối / Số tabular-nums."""
    for key, preset in THEME_PRESETS.items():
        css = build_theme_css(theme_key=key)
        assert preset["app_bg"] in css
        assert "--nhapho-surface-elev:" in css
        assert "--nhapho-info-text:" in css
        assert ".block-container h1{" in css
        assert "div[data-baseweb='tab-list']{" in css
        assert "[data-testid='stSegmentedControl']{" in css
        assert "font-variant-numeric:tabular-nums" in css
        assert "div[data-testid='stExpanderDetails']{" in css
        assert ".nhapho-ctx-bar{" in css


def test_dot48a_no_hardcoded_light_mode_contrast_bugs() -> None:
    """Không còn màu chữ sáng gán cứng gây tàng hình trên nền sáng trong các file UI mục tiêu."""
    root = pathlib.Path(__file__).resolve().parent.parent

    brand_html = build_brand_card_html("data:image/png;base64,AA==")
    assert 'style="color:#14532d' not in brand_html

    prelim_src = (root / "ui/components/p1_prelim_guides.py").read_text(encoding="utf-8")
    assert "color: #F1F3F5" not in prelim_src
    assert "var(--nhapho-text" in prelim_src

    slab_src = (root / "ui/components/p2_slab_wall_tabs.py").read_text(encoding="utf-8")
    assert "color:#38BDF8" not in slab_src
    assert "var(--nhapho-info-text" in slab_src

    wf_src = (root / "ui/workflow_ui.py").read_text(encoding="utf-8")
    assert "is_light_theme()" in wf_src
    assert "#FEF2F2" in wf_src and "#991B1B" in wf_src

    m3d_src = (root / "ui/components/model_3d_html.py").read_text(encoding="utf-8")
    assert "__HUD_TTL__" in m3d_src and "__HINT_BG__" in m3d_src and "__ST_PASS_FG__" in m3d_src

