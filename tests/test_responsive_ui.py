"""Kiểm thử giao diện thích ứng tự động theo kích thước màn hình (Laptop / Tablet / Điện thoại)."""

from pathlib import Path

from ui.ui_helpers import build_responsive_css, build_theme_css


def test_responsive_css_breakpoints_and_no_has_selector():
    rcss = build_responsive_css()
    assert "@media (max-width: 1024px)" in rcss
    assert "@media (max-width: 768px)" in rcss
    assert "@media (max-width: 420px)" in rcss
    assert ".st-key-nhapho_topnav" in rcss
    assert ".st-key-nhapho_botnav" in rcss
    assert "grid-template-columns:repeat(3,minmax(0,1fr))" in rcss
    assert "grid-template-columns:repeat(2,minmax(0,1fr))" in rcss
    assert "touch-action:pan-y" in rcss
    assert "font-size:16px" in rcss
    assert ":has(" not in rcss

    full_css = build_theme_css(theme_key="dark")
    assert "NHAPHO RESPONSIVE AUTO-ADAPTIVE LAYOUT" in full_css
    assert ":has(" not in full_css
    assert full_css.strip().endswith("</style>")


def test_sidebar_contains_responsive_container_keys():
    sb_src = Path("ui/components/sidebar.py").read_text(encoding="utf-8-sig")
    assert "nhapho_topnav" in sb_src
    assert "nhapho_botnav" in sb_src
