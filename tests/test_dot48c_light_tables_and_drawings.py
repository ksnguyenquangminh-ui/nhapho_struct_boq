"""Kiểm thử Đợt 48C: Đồng bộ bảng tính (st.dataframe/st.data_editor/st.table) & nền bản vẽ 2D/3D sang chế độ Sáng."""

from __future__ import annotations

import plotly.graph_objects as go
import streamlit as st

from models.project_model import ProjectInfo
from ui.components.p2_basement_tab import plot_basement_lateral_pressure_diagram
from ui.components.p2_pro_widgets import calc_basement_earth_water_summary
from ui.ui_theme_css import (
    THEME_PRESETS,
    build_theme_css,
    sync_drawing_bg_with_theme,
)
from utils.layered_plan_primitives import _apply_cad_layout, apply_cad_light_theme


def test_dot48c_light_mode_tables_and_data_editors_css() -> None:
    """Chế độ Sáng phải đồng bộ CSS cho st.table, st.dataframe, st.data_editor canvas & #portal; chế độ Tối không đảo canvas."""
    for key, preset in THEME_PRESETS.items():
        css = build_theme_css(theme_key=key, st_base_dark=True)
        assert "[data-testid='stTable'] table{" in css
        assert "[data-testid='stDataFrame'],[data-testid='stDataEditor']{" in css
        assert ".dvn-scroller{background:transparent !important;}" in css or "background:transparent !important;" in css
        assert ".dvn-scroller,[data-testid='stDataEditor'] .dvn-scroller,[data-testid='stDataFrameResizable']{background-color:" not in css
        if preset["mode"] == "light":
            assert "filter:invert(1) hue-rotate(180deg)" in css
            assert "#portal .gdg-overlay" in css
        else:
            assert "filter:invert(1) hue-rotate(180deg)" not in css


def test_dot48c_sync_drawing_bg_switches_plan_dark_bg_and_clears_local_keys() -> None:
    """Chuyển sang theme Sáng tự đặt plan_dark_bg=False và làm mới các nút nền bản vẽ cục bộ; về Tối tự đặt True."""
    prev_bg = st.session_state.get("plan_dark_bg")
    prev_mode = st.session_state.get("_theme_synced_drawing_mode")
    try:
        st.session_state["plan_bg_t3_0"] = "⬛ Nền Đen (AutoCAD)"
        st.session_state["p1_ov_2d_plan_dark_0"] = True

        want_dark_light = sync_drawing_bg_with_theme("light", force=True)
        assert want_dark_light is False
        assert st.session_state["plan_dark_bg"] is False
        assert "plan_bg_t3_0" not in st.session_state
        assert "p1_ov_2d_plan_dark_0" not in st.session_state

        want_dark_dark = sync_drawing_bg_with_theme("nguyengia_dark", force=True)
        assert want_dark_dark is True
        assert st.session_state["plan_dark_bg"] is True
    finally:
        if prev_bg is None:
            st.session_state.pop("plan_dark_bg", None)
        else:
            st.session_state["plan_dark_bg"] = prev_bg
        if prev_mode is None:
            st.session_state.pop("_theme_synced_drawing_mode", None)
        else:
            st.session_state["_theme_synced_drawing_mode"] = prev_mode


def test_dot48c_layered_cad_and_basement_charts_switch_to_white_in_light_mode() -> None:
    """Bản vẽ CAD tách lớp Bước 1 và biểu đồ áp lực vách hầm Bước 2 tự chuyển sang nền trắng chữ đậm ở chế độ Sáng."""
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=[0, 4], y=[0, 4], mode="lines", line=dict(color="#FFD43B", width=2)))
    fig.add_annotation(x=2, y=2, text="D1 200x400", font=dict(color="#E9ECEF"), bgcolor="rgba(11,15,20,0.85)")
    fig.add_annotation(
        x=0.99, y=0.99, xref="paper", yref="paper",
        text="Ghi chú cao độ", font=dict(color="#E9ECEF"), bgcolor="rgba(11,15,20,0.85)",
    )

    fig_light = _apply_cad_layout(fig, "Mặt bằng Dầm", (0, 5, 0, 5), dark_bg=False)
    assert fig_light.layout.paper_bgcolor == "#FFFFFF"
    assert fig_light.layout.plot_bgcolor == "#FFFFFF"
    assert fig_light.data[0].line.color == "#B45309"
    assert fig_light.layout.annotations[0].font.color == "#0F172A"
    assert fig_light.layout.annotations[0].bgcolor is None
    assert "248,250,252" in str(fig_light.layout.annotations[1].bgcolor) or "255,255,255" in str(fig_light.layout.annotations[1].bgcolor)

    info = ProjectInfo()
    info.basement.enabled = True
    prev_bg = st.session_state.get("plan_dark_bg")
    try:
        st.session_state["plan_dark_bg"] = False
        bm_fig = plot_basement_lateral_pressure_diagram(info, calc_basement_earth_water_summary(info, 2500.0))
        assert bm_fig.layout.paper_bgcolor == "#ffffff"
        assert bm_fig.layout.font.color == "#0F172A"
    finally:
        if prev_bg is None:
            st.session_state.pop("plan_dark_bg", None)
        else:
            st.session_state["plan_dark_bg"] = prev_bg


def test_dot48c_cad_light_theme_wcag_contrast_no_washed_out_labels() -> None:
    """Mọi nhãn sáng bất kỳ (trục, đài cọc, giằng móng pastel) & hộp nền tối đều phải tương phản rõ trên nền trắng."""
    from utils.layered_plan_primitives import _parse_css_color, _rel_luminance

    fig = go.Figure()
    # Nhãn vòng tròn trục & đài cọc màu xám trắng + giằng móng xanh ngọc pastel + hộp cao độ nền tối
    fig.add_annotation(x=0, y=0, text="A", font=dict(color="#EDF2FF"))
    fig.add_annotation(x=2, y=2, text="ĐC9 (2C•0.75×1.50)", font=dict(color="#F1F3F5"))
    fig.add_annotation(x=2, y=3, text="GMX1 (300×450)", font=dict(color="#96F2D7"))
    fig.add_annotation(
        x=0.99,
        y=0.99,
        xref="paper",
        yref="paper",
        text="Đà kiềng (Tầng 1): ±0.000 m | Giằng móng: -1.000 m",
        font=dict(color="#F8FAFC"),
        bgcolor="rgba(20, 27, 36, 0.92)",
    )
    apply_cad_light_theme(fig)

    for ann in fig.layout.annotations:
        rgba = _parse_css_color(str(ann.font.color))
        assert rgba is not None
        assert _rel_luminance(*rgba[:3]) < 0.36, f"Nhãn '{ann.text}' vẫn quá sáng trên nền trắng: {ann.font.color}"

    box_bg = _parse_css_color(str(fig.layout.annotations[3].bgcolor))
    assert box_bg is not None
    assert _rel_luminance(*box_bg[:3]) > 0.85, f"Hộp ghi chú vẫn giữ nền tối: {fig.layout.annotations[3].bgcolor}"
