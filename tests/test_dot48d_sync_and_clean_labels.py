"""Kiểm thử Đợt 48D: Đồng bộ nền bản vẽ 2 chiều Sáng ↔ Tối (không kẹt cache) & bỏ khung tên cấu kiện."""

from __future__ import annotations

import streamlit as st

from models.project_model import ProjectInfo
from models.substructure_model import get_or_sync_substructure_config, resolve_substructure_beams
from ui.ui_theme_css import sync_drawing_bg_with_theme
from utils.layered_plan_2d import plot_layered_story_plan
from utils.layered_plan_substructure import plot_substructure_cad_tcvn
from utils.perf_cache import cached_layered_plan_figure, cached_plotly_figure, clear_figure_caches


def test_dot48d_two_way_light_dark_cache_sync_never_returns_stale_bg() -> None:
    """Chuyển Tối -> Sáng -> Tối phải trả về đúng màu nền bản vẽ mới ở cả 2 chiều, không bị kẹt @st.cache_data."""
    prev_bg = st.session_state.get("plan_dark_bg")
    prev_mode = st.session_state.get("_theme_synced_drawing_mode")
    clear_figure_caches()
    try:
        info = ProjectInfo()
        info.ensure_story_layouts()
        resolved = resolve_substructure_beams(get_or_sync_substructure_config(info), neck_column_height_m=1.0)
        payload = {"test": "dot48d_sub"}

        def _build():
            return plot_substructure_cad_tcvn(
                x_spans=info.grid.x_spans_m,
                y_spans=info.grid.y_spans_m,
                resolved=resolved,
                foundations=[],
                x_labels=info.grid.x_labels,
                y_labels=info.grid.y_labels,
            )

        # 1. Chuyển sang Sáng -> nền trắng
        sync_drawing_bg_with_theme("light", force=True)
        assert st.session_state["plan_dark_bg"] is False
        fig_light = cached_plotly_figure("dot48d_sub_test", payload, _build)
        assert str(fig_light.layout.paper_bgcolor).upper() == "#FFFFFF"

        # 2. Chuyển ngược về Tối -> nền tối CAD ngay lập tức (không bị trả về #FFFFFF trong cache)
        st.session_state["_p1_layered_fig_cache"] = {"dummy": fig_light}
        sync_drawing_bg_with_theme("nguyengia_dark", force=True)
        assert st.session_state["plan_dark_bg"] is True
        assert "_p1_layered_fig_cache" not in st.session_state

        fig_dark = cached_plotly_figure("dot48d_sub_test", payload, _build)
        assert str(fig_dark.layout.paper_bgcolor).upper() != "#FFFFFF"

        # 3. Kiểm tra tương tự với cached_layered_plan_figure
        sync_drawing_bg_with_theme("warm_paper", force=True)
        f_l2 = cached_layered_plan_figure(
            "sig_48d",
            lambda: plot_layered_story_plan("slab_only", [4.5], [4.0, 4.5], slabs=[{"name": "S1", "x0_m": 0, "y0_m": 0, "x1_m": 4.5, "y1_m": 4.0, "thickness_mm": 120}]),
        )
        assert str(f_l2.layout.paper_bgcolor).upper() == "#FFFFFF"

        sync_drawing_bg_with_theme("dark", force=True)
        f_d2 = cached_layered_plan_figure(
            "sig_48d",
            lambda: plot_layered_story_plan("slab_only", [4.5], [4.0, 4.5], slabs=[{"name": "S1", "x0_m": 0, "y0_m": 0, "x1_m": 4.5, "y1_m": 4.0, "thickness_mm": 120}]),
        )
        assert str(f_d2.layout.paper_bgcolor).upper() != "#FFFFFF"
    finally:
        clear_figure_caches()
        if prev_bg is None:
            st.session_state.pop("plan_dark_bg", None)
        else:
            st.session_state["plan_dark_bg"] = prev_bg
        if prev_mode is None:
            st.session_state.pop("_theme_synced_drawing_mode", None)
        else:
            st.session_state["_theme_synced_drawing_mode"] = prev_mode


def test_dot48d_element_labels_have_no_box_frame_and_offset_clear() -> None:
    """Tên cấu kiện (móng, giằng móng, đà kiềng, ô sàn) không bị đóng khung bgcolor/bordercolor."""
    info = ProjectInfo()
    info.ensure_story_layouts()
    resolved = resolve_substructure_beams(get_or_sync_substructure_config(info), neck_column_height_m=1.0)
    fnds = [
        {"name": "ĐC1", "x_m": 0.0, "y_m": 0.0, "bx_m": 0.75, "by_m": 1.5, "type": "pile", "n_piles": 2, "active": True},
    ]
    fig_sub = plot_substructure_cad_tcvn(
        x_spans=info.grid.x_spans_m,
        y_spans=info.grid.y_spans_m,
        resolved=resolved,
        foundations=fnds,
        x_labels=info.grid.x_labels,
        y_labels=info.grid.y_labels,
    )
    elem_anns = [
        a for a in (fig_sub.layout.annotations or [])
        if any(k in str(a.text or "") for k in ("ĐC1", "GMX", "GMY", "ĐK")) and getattr(a, "xref", None) != "paper"
    ]
    assert len(elem_anns) >= 2
    for ann in elem_anns:
        assert not getattr(ann, "bgcolor", None), f"Nhãn '{ann.text}' vẫn còn bgcolor={ann.bgcolor}"
        assert not getattr(ann, "bordercolor", None), f"Nhãn '{ann.text}' vẫn còn bordercolor={ann.bordercolor}"

    fig_slab = plot_layered_story_plan(
        "slab_only",
        [4.5],
        [4.0],
        slabs=[{"name": "S1", "x0_m": 0.0, "y0_m": 0.0, "x1_m": 4.5, "y1_m": 4.0, "thickness_mm": 120}],
    )
    slab_anns = [a for a in (fig_slab.layout.annotations or []) if "S1" in str(a.text or "")]
    assert len(slab_anns) == 1
    assert not getattr(slab_anns[0], "bgcolor", None)
    assert not getattr(slab_anns[0], "bordercolor", None)


def test_dot48d_light_mode_beam_labels_no_box_and_hover_dots_stay_transparent() -> None:
    """Chế độ Sáng tuyệt đối không tự đóng khung nhãn Dầm/Cột và không làm lộ chấm hover rgba(0,0,0,0)."""
    prev_bg = st.session_state.get("plan_dark_bg")
    try:
        st.session_state["plan_dark_bg"] = False
        fig_beam = plot_layered_story_plan(
            "beam_only",
            [4.5],
            [4.0],
            beams=[
                {
                    "name": "DD-1(C-D)",
                    "beam_type": "Dầm dọc",
                    "b_mm": 200,
                    "h_mm": 400,
                    "x1_m": 0.0,
                    "y1_m": 0.0,
                    "x2_m": 0.0,
                    "y2_m": 4.0,
                },
                {
                    "name": "DC-C(1-2)",
                    "beam_type": "Dầm chính",
                    "b_mm": 200,
                    "h_mm": 450,
                    "x1_m": 0.0,
                    "y1_m": 0.0,
                    "x2_m": 4.5,
                    "y2_m": 0.0,
                },
            ],
        )
        bm_anns = [a for a in (fig_beam.layout.annotations or []) if "DD-1" in str(a.text or "") or "DC-C" in str(a.text or "")]
        assert len(bm_anns) == 2
        for ann in bm_anns:
            assert not getattr(ann, "bgcolor", None), f"Nhãn '{ann.text}' bị gắn nền: {ann.bgcolor}"
            assert not getattr(ann, "bordercolor", None), f"Nhãn '{ann.text}' bị đóng khung: {ann.bordercolor}"
            assert not int(getattr(ann, "borderwidth", 0) or 0), f"Nhãn '{ann.text}' còn viền: {ann.borderwidth}"

        # Các trace marker hover vô hình phải giữ nguyên rgba(0,0,0,0), không đổi thành chấm trắng
        for tr in fig_beam.data or []:
            mk = getattr(tr, "marker", None)
            if mk is not None and getattr(tr, "mode", "") == "markers" and getattr(tr, "hoverinfo", "") == "text":
                assert str(getattr(mk, "color", "")).replace(" ", "") == "rgba(0,0,0,0)"
    finally:
        if prev_bg is None:
            st.session_state.pop("plan_dark_bg", None)
        else:
            st.session_state["plan_dark_bg"] = prev_bg
