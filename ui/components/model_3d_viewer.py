"""Trình xem Mô hình Kết cấu 3D toàn công trình (Facade tương thích ngược — Three.js WebGL & Plotly)."""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

import plotly.graph_objects as go
import streamlit as st

from core.design.status_map_3d import enrich_3d_catalog_with_design_results
from models.project_model import ProjectInfo
from ui.components.model_3d_html import build_interactive_3d_html
from ui.components.model_3d_primitives import (
    _BOX_EDGES,
    _BOX_TRIS,
    _append_box,
    _append_hex8,
    _append_ramp,
    _build_scene_core,
    _make_mesh_trace,
    _make_ramp_verts,
    _register_element,
    find_clicked_3d_element,
)

__all__ = [
    "_BOX_TRIS",
    "_BOX_EDGES",
    "_append_hex8",
    "_append_box",
    "_make_ramp_verts",
    "_append_ramp",
    "_make_mesh_trace",
    "_register_element",
    "find_clicked_3d_element",
    "_build_scene_core",
    "build_building_3d_model_with_catalog",
    "plot_building_3d_model",
    "build_interactive_3d_html",
    "render_building_3d_expander",
    "render_building_3d_inline",
    "enrich_3d_catalog_with_design_results",
]


def build_building_3d_model_with_catalog(
    info: ProjectInfo,
    show_slabs: bool = True,
    show_beams: bool = True,
    show_columns: bool = True,
    show_foundations: bool = True,
    show_stairs: bool = True,
    show_level_markers: bool = True,
    show_wireframe: bool = False,
    show_pickers: bool = False,
    dark_bg: bool = True,
    height: int = 530,
    selected_uid: Optional[str] = None,
    only_drawn: bool = False,
) -> Tuple[go.Figure, List[Dict[str, Any]]]:
    """Dựng mô hình kết cấu 3D kèm danh mục cấu kiện."""
    fig, catalog, _ = _build_scene_core(
        info=info,
        show_slabs=show_slabs,
        show_beams=show_beams,
        show_columns=show_columns,
        show_foundations=show_foundations,
        show_stairs=show_stairs,
        show_level_markers=show_level_markers,
        show_wireframe=show_wireframe,
        show_pickers=show_pickers,
        dark_bg=dark_bg,
        height=height,
        selected_uid=selected_uid,
        only_drawn=only_drawn,
    )
    return fig, catalog


def plot_building_3d_model(
    info: ProjectInfo,
    show_slabs: bool = True,
    show_beams: bool = True,
    show_columns: bool = True,
    show_foundations: bool = True,
    show_stairs: bool = True,
    show_level_markers: bool = True,
    dark_bg: bool = True,
    height: int = 580,
) -> go.Figure:
    """Hàm dựng mô hình 3D tương thích ngược (trả về đối tượng Figure)."""
    fig, _, _ = _build_scene_core(
        info=info,
        show_slabs=show_slabs,
        show_beams=show_beams,
        show_columns=show_columns,
        show_foundations=show_foundations,
        show_stairs=show_stairs,
        show_level_markers=show_level_markers,
        dark_bg=dark_bg,
        height=height,
    )
    return fig


def render_building_3d_expander(
    info: ProjectInfo,
    key_prefix: str = "p1",
    results: Any = None,
    default_color_mode: str = "type",
    expanded: bool = False,
) -> None:
    """Hộp thu gọn hiển thị Mô hình Kết cấu 3D Three.js WebGL siêu mượt + Bản đồ Kiểm tra Đạt / Không đạt."""
    res_obj = results if results is not None else st.session_state.get("results")
    title_txt = (
        "🚦 Bản đồ 3D Kiểm tra Đạt / Sát ngưỡng / Không đạt (Three.js — Click cấu kiện xem thép Bước 4)"
        if default_color_mode == "status"
        else "🧊 Xem Mô hình Kết cấu 3D Toàn công trình (BIM-lite — xoay 360° & Click soi cấu kiện)"
    )
    tgl_txt = (
        "👁️ Hiển thị Bản đồ màu 3D Đạt / Sát ngưỡng / Không đạt toàn công trình"
        if default_color_mode == "status"
        else f"👁️ Dựng mô hình khối 3D ({(info.get_sub_column_role_labels()['col_label'] if hasattr(info, 'get_sub_column_role_labels') else 'Cổ móng')}, Cột, Dầm, Sàn Tầng 1 → Tầng Mái, Cầu thang & Móng)"
    )
    with st.expander(title_txt, expanded=expanded):
        if st.toggle(tgl_txt, value=(default_color_mode == "status" and expanded), key=f"tgl_3d_{key_prefix}", help="Bật để tô màu cấu kiện 3D theo trạng thái kiểm tra Bước 4 (Xanh = ĐẠT, Đỏ = KHÔNG ĐẠT) thay vì màu phân loại cấu kiện."):
            from utils.perf_cache import cached_building_3d_html

            dark_bg = bool(st.session_state.get("plan_dark_bg", True))
            html_3d = cached_building_3d_html(
                info,
                results=res_obj,
                dark_bg=dark_bg,
                chart_height=520,
                default_color_mode=default_color_mode,
                show_status_mode=True,
                controls_bottom=False,
            )
            st.iframe(html_3d, height=890, width="stretch")


def render_building_3d_inline(
    info: ProjectInfo,
    key_prefix: str = "p1_ov",
    results: Any = None,
    default_color_mode: str = "type",
    show_status_mode: bool = False,
    controls_bottom: bool = True,
    chart_height: int = 520,
    iframe_height: int = 670,
    show_xray: bool = False,
    floating_info: bool = True,
    only_drawn: bool = False,
) -> None:
    """Nhúng trực tiếp Mô hình 3D sơ bộ (HUD nổi ngay trên khung bản vẽ, ẩn panel dưới & ẩn X-ray ở Bước 1)."""
    from utils.perf_cache import cached_building_3d_html

    res_obj = results if results is not None else st.session_state.get("results")
    dark_bg = bool(st.session_state.get("plan_dark_bg", True))
    html_3d = cached_building_3d_html(
        info,
        results=res_obj,
        dark_bg=dark_bg,
        chart_height=chart_height,
        default_color_mode=default_color_mode,
        show_status_mode=show_status_mode,
        controls_bottom=controls_bottom,
        show_xray=show_xray,
        floating_info=floating_info,
        only_drawn=only_drawn,
    )
    st.iframe(html_3d, height=iframe_height, width="stretch")
