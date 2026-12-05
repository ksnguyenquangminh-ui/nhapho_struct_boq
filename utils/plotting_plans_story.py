"""Vẽ mặt bằng kết cấu dầm–sàn–cột–tường–cầu thang từng tầng."""

from typing import Collection, Dict, List, Tuple
import numpy as np
import plotly.graph_objects as go
from models.project_model import ProjectInfo, get_story_slab_level_name
from utils.plotting_common import (
    _append_cad_axis_bubble,
    _append_cad_dim_h,
    _append_cad_dim_v,
    _append_partition_wall_lines,
    _append_stairwell_tread_lines,
    _calc_beam_label_outside,
    _label_center_avoiding_stairwell,
    _resolve_wall_coords,
    _stair_short_tag,
    apply_high_contrast_theme,
)

from utils.plotting_plans_grid import (
    plot_grid_and_walls_plan,
    plot_master_grid_plan,
)


def plot_story_plan(
    info: ProjectInfo,
    story_index: int = 0,
    highlight_dir: str | None = None,
    highlight_axis: str | None = None,
    height: int = 470,
) -> go.Figure:
    """Vẽ mặt bằng lưới trục, trạng thái ô sàn, ô cầu thang, ban công vươn và tường xây (lưới/DP/sàn) cho 1 tầng."""
    if not info.stories:
        return plot_grid_and_walls_plan(info, highlight_dir, highlight_axis, height)
    from core.analysis.load_transfer import ensure_layouts_preserving_walls
    from models.project_model import make_slab_panel_id

    ensure_layouts_preserving_walls(info)

    st_idx = max(0, min(story_index, len(info.stories) - 1))
    story = info.stories[st_idx]
    story_walls = info.get_story_walls(story)

    x_coords = info.grid.x_coords_m
    y_coords = info.grid.y_coords_m
    max_x, max_y = x_coords[-1], y_coords[-1]
    fc = max(0.0, float(story.front_cantilever_m))
    rc = max(0.0, float(story.rear_cantilever_m))
    y_min_all = -fc
    y_max_all = max_y + rc
    pad = max(max_x, y_max_all - y_min_all) * 0.14

    fig = go.Figure()

    bay_palette = {
        "Sàn chính": ("rgba(219, 234, 254, 0.65)", "#1E3A8A"),
        "Sân thượng": ("rgba(209, 250, 229, 0.72)", "#065F46"),
        "Cầu thang": ("rgba(243, 232, 255, 0.85)", "#6B21A8"),
        "Trống": ("rgba(241, 245, 249, 0.90)", "#64748B"),
    }
    stair_x: List[float | None] = []
    stair_y: List[float | None] = []
    main_cnt = 0
    roof_cnt = 0

    for ix, lx in enumerate(info.grid.x_spans_m):
        for iy, ly in enumerate(info.grid.y_spans_m):
            mode = info.get_bay_mode(story, ix, iy)
            sw_rect = info.get_stairwell_rect_in_bay(st_idx, ix, iy)
            fill_c, txt_c = bay_palette.get(mode, bay_palette["Sàn chính"])
            x0, x1 = x_coords[ix], x_coords[ix + 1]
            y0, y1 = y_coords[iy], y_coords[iy + 1]

            fig.add_shape(
                type="rect",
                x0=x0, y0=y0, x1=x1, y1=y1,
                fillcolor=fill_c,
                line=dict(color="#CBD5E1", width=1),
                layer="below",
            )

            full_stair = False
            if sw_rect is not None:
                sx0, sy0, sx1, sy1 = sw_rect
                sw_area = max(0.0, (sx1 - sx0) * (sy1 - sy0))
                full_stair = (mode == "Cầu thang") or (sw_area >= 0.95 * lx * ly)
                fig.add_shape(
                    type="rect",
                    x0=sx0, y0=sy0, x1=sx1, y1=sy1,
                    fillcolor="rgba(233, 213, 255, 0.78)",
                    line=dict(color="#7E22CE", width=1.6),
                    layer="below",
                )
                _append_stairwell_tread_lines(stair_x, stair_y, sx0, sy0, sx1, sy1, info.stairwell.span_direction, getattr(info.stairwell, "stair_type_code", "2_ve_chu_U"))
                fig.add_annotation(
                    x=0.5 * (sx0 + sx1),
                    y=0.5 * (sy0 + sy1),
                    text=f"<b>THANG {_stair_short_tag(getattr(info.stairwell, 'stair_type_code', '2_ve_chu_U'))} ({info.stairwell.span_direction})</b>",
                    showarrow=False,
                    bgcolor="rgba(255,255,255,0.86)",
                    font=dict(size=9.5, color="#6B21A8"),
                )

            if full_stair:
                continue

            if mode == "Trống":
                fig.add_trace(
                    go.Scatter(
                        x=[x0, x1, None, x0, x1],
                        y=[y0, y1, None, y1, y0],
                        mode="lines",
                        line=dict(color="#94A3B8", width=1.2, dash="dot"),
                        showlegend=False,
                        hoverinfo="skip",
                    )
                )
                bay_lbl = f"Trống<br>({lx:.1f}×{ly:.1f})"
            else:
                if mode == "Sân thượng":
                    roof_cnt += 1
                    tag = make_slab_panel_id(mode, roof_cnt)
                else:
                    main_cnt += 1
                    tag = make_slab_panel_id(mode, main_cnt)
                bay_lbl = f"<b>{tag}</b><br>{mode}"

            lx_p, ly_p = _label_center_avoiding_stairwell(x0, y0, x1, y1, sw_rect)
            fig.add_annotation(
                x=lx_p, y=ly_p, text=bay_lbl, showarrow=False,
                font=dict(size=10, color=txt_c),
            )

    if stair_x:
        fig.add_trace(
            go.Scatter(
                x=stair_x, y=stair_y, mode="lines",
                line=dict(color="#7E22CE", width=1.2),
                name="Ô Cầu thang bộ", hoverinfo="skip",
            )
        )

    if fc > 0:
        fig.add_shape(
            type="rect", x0=0.0, y0=-fc, x1=max_x, y1=0.0,
            fillcolor="rgba(254, 243, 199, 0.85)", line=dict(color="#D97706", width=1.8), layer="below",
        )
        fig.add_annotation(
            x=max_x / 2.0, y=-fc / 2.0, text=f"<b>Ban công trước ({fc:.2f}m)</b>",
            showarrow=False, font=dict(size=10, color="#92400E"),
        )
    if rc > 0:
        fig.add_shape(
            type="rect", x0=0.0, y0=max_y, x1=max_x, y1=max_y + rc,
            fillcolor="rgba(254, 243, 199, 0.85)", line=dict(color="#D97706", width=1.8), layer="below",
        )
        fig.add_annotation(
            x=max_x / 2.0, y=max_y + rc / 2.0, text=f"<b>Ban công sau ({rc:.2f}m)</b>",
            showarrow=False, font=dict(size=10, color="#92400E"),
        )

    for x, label in zip(x_coords, info.grid.x_labels):
        is_hl = (highlight_dir == "Y") and (highlight_axis == label)
        fig.add_trace(
            go.Scatter(
                x=[x, x], y=[y_min_all - pad * 0.45, y_max_all + pad * 0.45],
                mode="lines",
                line=dict(color="#7C3AED" if is_hl else "#64748B", width=3.5 if is_hl else 1.2, dash="solid" if is_hl else "dashdot"),
                showlegend=False, hoverinfo="skip",
            )
        )
        fig.add_annotation(
            x=x, y=y_max_all + pad * 0.72, text=f"<b>{label}</b>", showarrow=False,
            bordercolor="#5B21B6" if is_hl else "#1E40AF", borderwidth=2, borderpad=4,
            bgcolor="#7C3AED" if is_hl else "#1D4ED8", font=dict(size=12, color="#FFFFFF"),
        )

    for y, label in zip(y_coords, info.grid.y_labels):
        is_hl = (highlight_dir == "X") and (highlight_axis == label)
        fig.add_trace(
            go.Scatter(
                x=[-pad * 0.45, max_x + pad * 0.45], y=[y, y],
                mode="lines",
                line=dict(color="#7C3AED" if is_hl else "#64748B", width=3.5 if is_hl else 1.2, dash="solid" if is_hl else "dashdot"),
                showlegend=False, hoverinfo="skip",
            )
        )
        fig.add_annotation(
            x=-pad * 0.75, y=y, text=f"<b>{label}</b>", showarrow=False,
            bordercolor="#5B21B6" if is_hl else "#1E40AF", borderwidth=2, borderpad=4,
            bgcolor="#7C3AED" if is_hl else "#1D4ED8", font=dict(size=12, color="#FFFFFF"),
        )

    legend_shown = set()
    x_idx_map = {lbl: idx for idx, lbl in enumerate(info.grid.x_labels)}
    y_idx_map = {lbl: idx for idx, lbl in enumerate(info.grid.y_labels)}

    for w in story_walls:
        coords = _resolve_wall_coords(w, story, info, x_coords, y_coords, x_idx_map, y_idx_map)
        if coords is None:
            continue
        xs_w, ys_w = coords
        if w.thickness_mm >= 200:
            style_key, line_cfg = "Tường 200mm", dict(color="#DC2626", width=6)
        elif w.thickness_mm >= 100:
            style_key, line_cfg = "Tường 100mm", dict(color="#0284C7", width=4)
        else:
            if str(w.direction).upper() == "DP":
                continue
            style_key, line_cfg = "Không tường", dict(color="#94A3B8", width=1.6, dash="dot")

        show_leg = style_key not in legend_shown
        legend_shown.add(style_key)
        fig.add_trace(
            go.Scatter(
                x=xs_w, y=ys_w, mode="lines", line=line_cfg,
                name=style_key, showlegend=show_leg,
                hovertext=f"[{story.name}] {w.span_name}: Tường {w.thickness_mm}mm (Cửa {int(w.opening_ratio * 100)}%)",
                hoverinfo="text",
            )
        )

    pw_x: List[float | None] = []
    pw_y: List[float | None] = []
    pw_t: List[str] = []
    _append_partition_wall_lines(pw_x, pw_y, pw_t, info, story, x_coords, y_coords)
    if pw_x:
        fig.add_trace(
            go.Scatter(
                x=pw_x, y=pw_y, mode="lines",
                line=dict(color="#EA580C", width=3.2, dash="dash"),
                name="Tường ngăn trên sàn", hovertext=pw_t, hoverinfo="text",
            )
        )

    act_cx, act_cy, act_txt = [], [], []
    for x, xl in zip(x_coords, info.grid.x_labels):
        for y, yl in zip(y_coords, info.grid.y_labels):
            act_cx.append(x)
            act_cy.append(y)
            act_txt.append(f"Cột {xl}-{yl} ({x:.2f}m, {y:.2f}m)")

    fig.add_trace(
        go.Scatter(
            x=act_cx, y=act_cy, mode="markers",
            marker=dict(symbol="square", size=11, color="#0F172A", line=dict(color="#FFFFFF", width=1.5)),
            name="Vị trí cột", hovertext=act_txt, hoverinfo="text",
        )
    )

    for i, span in enumerate(info.grid.x_spans_m):
        fig.add_annotation(
            x=(x_coords[i] + x_coords[i + 1]) / 2.0, y=y_min_all - pad * 0.72,
            text=f"<b>{span:.2f} m</b>", showarrow=False,
            bgcolor="#FFFFFF", bordercolor="#94A3B8", borderwidth=1, borderpad=3,
            font=dict(size=11, color="#0F172A"),
        )
    for i, span in enumerate(info.grid.y_spans_m):
        fig.add_annotation(
            x=max_x + pad * 0.80, y=(y_coords[i] + y_coords[i + 1]) / 2.0,
            text=f"<b>{span:.2f} m</b>", showarrow=False,
            bgcolor="#FFFFFF", bordercolor="#94A3B8", borderwidth=1, borderpad=3,
            font=dict(size=11, color="#0F172A"),
        )

    from models.project_model import get_story_slab_level_name
    st_area = info.get_story_area_m2(story)
    _safe_si = max(0, min(int(story_index), len(info.stories) - 1))
    slab_lvl = get_story_slab_level_name(info.stories, _safe_si)
    title_str = f"Mặt bằng Dầm–Sàn {slab_lvl} • Cột {story.name} (Cao {story.height_m}m | S={st_area} m²)"
    apply_high_contrast_theme(fig, title_str, height=height)
    fig.update_xaxes(range=[-pad * 1.35, max_x + pad * 1.55], visible=False, scaleanchor="y", scaleratio=1)
    fig.update_yaxes(range=[y_min_all - pad * 1.25, y_max_all + pad * 1.25], visible=False)
    return fig


def plot_story_framing_plan(
    info: ProjectInfo,
    story_index: int = 0,
    show_walls: bool = False,
    show_beam_labels: bool = True,
    highlight_dir: str | None = None,
    highlight_axis: str | None = None,
    height: int = 560,
    dark_bg: bool = False,
    highlight_beam_ids: Collection[str] | None = None,
    highlight_bay_keys: Collection[str] | None = None,
    highlight_wall_ids: Collection[str] | None = None,
    highlight_cantilevers: Collection[str] | None = None,
    highlight_col_axes: Collection[str] | None = None,
    highlight_stairwell: bool = False,
    show_col_labels: bool = False,
    preview_beam_dims: Dict[str, Tuple[int, int]] | None = None,
    preview_col_dims: Dict[str, Tuple[int, int]] | None = None,
    preview_bay_h: Dict[str, int] | None = None,
    preview_cant_h: Dict[str, int] | None = None,
) -> go.Figure:
    """
    Vẽ Mặt bằng Kết cấu Dầm – Sàn – Cột – Cầu thang chuẩn AutoCAD:
    - Mặc định nền Đen AutoCAD Model Space (#0A0D12), có chế độ nền Trắng (#FFFFFF).
    - Nét mảnh phân lớp Layer CAD (DC vàng, DD xanh lá, DP cam, Cột cyan, Trục đỏ chấm gạch, Dim mm 45°).
    - Hỗ trợ chế độ ✨ Soi phát sáng đầy đủ: Dầm, Ô sàn, Ban công, Cột, Ô Cầu thang & Tường.
    """
    if not info.stories:
        return plot_master_grid_plan(info, height=height, dark_bg=dark_bg)
    from models.project_model import make_column_axis_id, make_slab_panel_id

    st_idx = max(0, min(story_index, len(info.stories) - 1))
    story = info.stories[st_idx]
    x_coords = info.grid.x_coords_m
    y_coords = info.grid.y_coords_m
    max_x, max_y = x_coords[-1], y_coords[-1]

    fc = max(0.0, float(story.front_cantilever_m))
    rc = max(0.0, float(story.rear_cantilever_m))
    lc = max(0.0, float(getattr(story, "left_cantilever_m", 0.0) or 0.0))
    rrc = max(0.0, float(getattr(story, "right_cantilever_m", 0.0) or 0.0))
    x_min_all = -lc
    x_max_all = max_x + rrc
    y_min_all = -fc
    y_max_all = max_y + rc
    span_ref = max(x_max_all - x_min_all, y_max_all - y_min_all, 3.0)
    pad = span_ref * 0.17

    hl_beams = set(highlight_beam_ids or ())
    hl_bays = set(highlight_bay_keys or ())
    hl_walls = set(highlight_wall_ids or ())
    hl_cants = set(highlight_cantilevers or ())
    hl_cols = set(highlight_col_axes or ())
    pv_beams = preview_beam_dims or {}
    pv_cols = preview_col_dims or {}
    pv_bays = preview_bay_h or {}
    pv_cants = preview_cant_h or {}

    if dark_bg:
        bg_c = "#0A0D12"
        bay_palette = {
            "Sàn chính": ("rgba(30, 58, 138, 0.10)", "#93C5FD"),
            "Sân thượng": ("rgba(6, 95, 70, 0.14)", "#6EE7B7"),
            "Cầu thang": ("rgba(126, 34, 206, 0.16)", "#E9D5FF"),
            "Trống": ("rgba(15, 23, 42, 0.45)", "#64748B"),
        }
        stair_fill, stair_line, stair_txt = "rgba(168, 85, 247, 0.16)", "#C084FC", "#F3E8FF"
        bay_border_c, empty_cross_c = "#1F2937", "#475569"
        cant_fill, cant_line, cant_txt = "rgba(217, 119, 6, 0.12)", "#F59E0B", "#FDE68A"
        axis_line_c, axis_hl_c, bubble_c = "rgba(239, 68, 68, 0.55)", "#38BDF8", "#F87171"
        beam_styles = {
            "Dầm chính": ("rgba(250, 204, 21, 0.10)", "#FACC15", "#FEF08A"),
            "Dầm dọc": ("rgba(34, 197, 94, 0.10)", "#4ADE80", "#86EFAC"),
            "Dầm phụ": ("rgba(251, 146, 60, 0.14)", "#FB923C", "#FDBA74"),
        }
        lbl_bg = "rgba(10, 13, 18, 0.88)"
        wall_200_c, wall_100_c, pw_c = "#FB7185", "#38BDF8", "#F472B6"
        col_fill, col_line, col_txt_c = "#22D3EE", "#ECFEFF", "#67E8F9"
        dim_c = "#94A3B8"
    else:
        bg_c = "#FFFFFF"
        bay_palette = {
            "Sàn chính": ("rgba(219, 234, 254, 0.32)", "#1E3A8A"),
            "Sân thượng": ("rgba(209, 250, 229, 0.36)", "#065F46"),
            "Cầu thang": ("rgba(243, 232, 255, 0.42)", "#6B21A8"),
            "Trống": ("rgba(241, 245, 249, 0.65)", "#64748B"),
        }
        stair_fill, stair_line, stair_txt = "rgba(233, 213, 255, 0.55)", "#7E22CE", "#581C87"
        bay_border_c, empty_cross_c = "#CBD5E1", "#94A3B8"
        cant_fill, cant_line, cant_txt = "rgba(254, 243, 199, 0.55)", "#D97706", "#92400E"
        axis_line_c, axis_hl_c, bubble_c = "rgba(220, 38, 38, 0.46)", "#7C3AED", "#B91C1C"
        beam_styles = {
            "Dầm chính": ("rgba(185, 28, 28, 0.08)", "#B91C1C", "#991B1B"),
            "Dầm dọc": ("rgba(29, 78, 216, 0.08)", "#1D4ED8", "#1E40AF"),
            "Dầm phụ": ("rgba(180, 83, 9, 0.12)", "#B45309", "#92400E"),
        }
        lbl_bg = "rgba(255, 255, 255, 0.90)"
        wall_200_c, wall_100_c, pw_c = "#991B1B", "#0369A1", "#EA580C"
        col_fill, col_line, col_txt_c = "#0F172A", "#0F172A", "#0F172A"
        dim_c = "#334155"

    fig = go.Figure()

    # 1. Ô SÀN, Ô CẦU THANG & Ô TRỐNG
    empty_x, empty_y = [], []
    stair_x, stair_y = [], []
    hl_bay_x, hl_bay_y, hl_bay_txt = [], [], []
    hl_sw_x, hl_sw_y = [], []
    main_cnt, roof_cnt = 0, 0

    for ix, lx in enumerate(info.grid.x_spans_m):
        for iy, ly in enumerate(info.grid.y_spans_m):
            bay_key = f"{ix}-{iy}"
            mode = info.get_bay_mode(story, ix, iy)
            sw_rect = info.get_stairwell_rect_in_bay(st_idx, ix, iy)
            hs = int(pv_bays.get(bay_key, info.get_bay_thickness_mm(story, ix, iy)))
            fill_c, txt_c = bay_palette.get(mode, bay_palette["Sàn chính"])
            x0, x1 = x_coords[ix], x_coords[ix + 1]
            y0, y1 = y_coords[iy], y_coords[iy + 1]
            is_bay_hl = bay_key in hl_bays

            fig.add_shape(
                type="rect", x0=x0, y0=y0, x1=x1, y1=y1,
                fillcolor=fill_c, line=dict(color=bay_border_c, width=0.9), layer="below",
            )

            full_stair = False
            if sw_rect is not None:
                sx0, sy0, sx1, sy1 = sw_rect
                sw_area = max(0.0, (sx1 - sx0) * (sy1 - sy0))
                full_stair = (mode == "Cầu thang") or (sw_area >= 0.95 * lx * ly)
                fig.add_shape(
                    type="rect", x0=sx0, y0=sy0, x1=sx1, y1=sy1,
                    fillcolor=stair_fill,
                    line=dict(color="#E879F9" if highlight_stairwell else stair_line, width=2.8 if highlight_stairwell else 1.5),
                    layer="below",
                )
                _append_stairwell_tread_lines(stair_x, stair_y, sx0, sy0, sx1, sy1, info.stairwell.span_direction, getattr(info.stairwell, "stair_type_code", "2_ve_chu_U"))
                if highlight_stairwell:
                    hl_sw_x.extend([sx0, sx1, sx1, sx0, sx0, None])
                    hl_sw_y.extend([sy0, sy0, sy1, sy1, sy0, None])
                fig.add_annotation(
                    x=0.5 * (sx0 + sx1), y=0.5 * (sy0 + sy1),
                    text=f"<b>{'★ ' if highlight_stairwell else ''}THANG {_stair_short_tag(getattr(info.stairwell, 'stair_type_code', '2_ve_chu_U'))} ({info.stairwell.span_direction})</b><br>hs={info.stairwell.waist_mm}",
                    showarrow=False,
                    bgcolor="#F5D0FE" if highlight_stairwell else lbl_bg,
                    bordercolor="#A21CAF" if highlight_stairwell else stair_line,
                    borderwidth=1.6 if highlight_stairwell else 0.8,
                    borderpad=2,
                    font=dict(family="Consolas, Arial, sans-serif", size=9.2, color="#4A044E" if highlight_stairwell else stair_txt),
                )

            if is_bay_hl:
                hl_bay_x.extend([x0, x1, x1, x0, x0, None])
                hl_bay_y.extend([y0, y0, y1, y1, y0, None])
                hl_bay_txt.extend([f"★ Ô ({bay_key}) • {mode} • h={hs}mm"] * 5 + [""])

            if full_stair:
                continue

            if mode == "Trống":
                empty_x.extend([x0, x1, None, x0, x1, None])
                empty_y.extend([y0, y1, None, y1, y0, None])
                lbl_bay = "Trống /<br>Thông tầng"
            else:
                if mode == "Sân thượng":
                    roof_cnt += 1
                    tag = make_slab_panel_id(mode, roof_cnt)
                else:
                    main_cnt += 1
                    tag = make_slab_panel_id(mode, main_cnt)
                lbl_bay = f"<b>{tag}</b><br>h={hs}mm"

            lx_p, ly_p = _label_center_avoiding_stairwell(x0, y0, x1, y1, sw_rect)
            if is_bay_hl:
                fig.add_annotation(
                    x=lx_p, y=ly_p, text=f"<b>★ {lbl_bay}</b>", showarrow=False,
                    bgcolor="#CFFAFE", bordercolor="#0284C7", borderwidth=2, borderpad=3.5,
                    font=dict(family="Consolas, Arial, sans-serif", size=10, color="#0C4A6E"),
                )
            else:
                fig.add_annotation(
                    x=lx_p, y=ly_p, text=lbl_bay, showarrow=False,
                    font=dict(family="Consolas, Arial, sans-serif", size=9.5, color=txt_c),
                )

    if empty_x:
        fig.add_trace(
            go.Scatter(
                x=empty_x, y=empty_y, mode="lines",
                line=dict(color=empty_cross_c, width=1.1, dash="dash"),
                showlegend=False, hoverinfo="skip",
            )
        )
    if stair_x:
        fig.add_trace(
            go.Scatter(
                x=stair_x, y=stair_y, mode="lines",
                line=dict(color=stair_line, width=1.2),
                name="Ô Cầu thang bộ", hoverinfo="skip",
            )
        )
    if hl_sw_x:
        fig.add_trace(
            go.Scatter(
                x=hl_sw_x, y=hl_sw_y, mode="lines",
                line=dict(color="rgba(232, 121, 249, 0.45)", width=14),
                showlegend=False, hoverinfo="skip",
            )
        )
        fig.add_trace(
            go.Scatter(
                x=hl_sw_x, y=hl_sw_y, mode="lines",
                line=dict(color="#E879F9", width=3.2),
                name="✨ Ô Cầu thang đang soi", hoverinfo="skip",
            )
        )

    # 2. Ban công mặt tiền & mặt hậu
    cantilevers = []
    if fc > 0:
        fc_h = int(pv_cants.get("front", story.front_cantilever_h_mm))
        cantilevers.append(("front", -fc, 0.0, f"BC trước ({fc:.2f}m) • h={fc_h}mm"))
    if rc > 0:
        rc_h = int(pv_cants.get("rear", story.rear_cantilever_h_mm))
        cantilevers.append(("rear", max_y, max_y + rc, f"BC sau ({rc:.2f}m) • h={rc_h}mm"))

    cant_bx, cant_by = [], []
    for c_key, y_start, y_end, tag_bc in cantilevers:
        is_c_hl = c_key in hl_cants
        fig.add_shape(
            type="rect", x0=0.0, y0=y_start, x1=max_x, y1=y_end,
            fillcolor=cant_fill, line=dict(color=cant_line, width=1.6), layer="below",
        )
        for x_col in x_coords:
            cant_bx.extend([x_col, x_col, None])
            cant_by.extend([y_start, y_end, None])
        if is_c_hl:
            hl_bay_x.extend([0.0, max_x, max_x, 0.0, 0.0, None])
            hl_bay_y.extend([y_start, y_start, y_end, y_end, y_start, None])
            hl_bay_txt.extend([f"★ {tag_bc}"] * 5 + [""])
            fig.add_annotation(
                x=max_x / 2.0, y=(y_start + y_end) / 2.0, text=f"<b>★ {tag_bc}</b>",
                showarrow=False, bgcolor="#CFFAFE", bordercolor="#0284C7", borderwidth=2, borderpad=3,
                font=dict(family="Consolas, Arial, sans-serif", size=9.5, color="#0C4A6E"),
            )
        else:
            fig.add_annotation(
                x=max_x / 2.0, y=(y_start + y_end) / 2.0, text=f"<b>{tag_bc}</b>",
                showarrow=False, font=dict(family="Consolas, Arial, sans-serif", size=9.2, color=cant_txt),
            )

    # Ban công 2 hông Trái / Phải & Lỗ mở giếng trời bán phần
    _side_bcs = []
    if lc > 0:
        _lh = int(pv_cants.get("left", getattr(story, "left_cantilever_h_mm", 120) or 120))
        _side_bcs.append(("left", -lc, 0.0, f"BC trái ({lc:.2f}m) • h={_lh}mm"))
    if rrc > 0:
        _rh = int(pv_cants.get("right", getattr(story, "right_cantilever_h_mm", 120) or 120))
        _side_bcs.append(("right", max_x, max_x + rrc, f"BC phải ({rrc:.2f}m) • h={_rh}mm"))
    for _c_key_s, xs0_c, xs1_c, tag_bc_s in _side_bcs:
        fig.add_shape(
            type="rect", x0=xs0_c, y0=0.0, x1=xs1_c, y1=max_y,
            fillcolor=cant_fill, line=dict(color=cant_line, width=1.6), layer="below",
        )
        for y_col in y_coords:
            cant_bx.extend([xs0_c, xs1_c, None])
            cant_by.extend([y_col, y_col, None])
        fig.add_annotation(
            x=0.5 * (xs0_c + xs1_c), y=0.5 * max_y, text=f"<b>{tag_bc_s}</b>",
            textangle=-90, showarrow=False, font=dict(family="Consolas, Arial, sans-serif", size=8.8, color=cant_txt),
        )

    op_x_s, op_y_s = [], []
    for _op in getattr(story, "slab_openings", None) or []:
        _ox0 = float(_op.get("x0_m", 0.0) if isinstance(_op, dict) else getattr(_op, "x0_m", 0.0))
        _oy0 = float(_op.get("y0_m", 0.0) if isinstance(_op, dict) else getattr(_op, "y0_m", 0.0))
        _ox1 = float(_op.get("x1_m", 0.0) if isinstance(_op, dict) else getattr(_op, "x1_m", 0.0))
        _oy1 = float(_op.get("y1_m", 0.0) if isinstance(_op, dict) else getattr(_op, "y1_m", 0.0))
        if _ox1 > _ox0 + 0.05 and _oy1 > _oy0 + 0.05:
            op_x_s.extend([_ox0, _ox1, _ox1, _ox0, _ox0, None, _ox0, _ox1, None, _ox0, _ox1, None])
            op_y_s.extend([_oy0, _oy0, _oy1, _oy1, _oy0, None, _oy0, _oy1, None, _oy1, _oy0, None])
            _olbl = str((_op.get("label", "GIẾNG TRỜI") if isinstance(_op, dict) else getattr(_op, "label", "GIẾNG TRỜI")) or "GIẾNG TRỜI")
            fig.add_annotation(
                x=0.5 * (_ox0 + _ox1), y=0.5 * (_oy0 + _oy1), text=f"<b>{_olbl}</b>",
                showarrow=False, bgcolor=lbl_bg, bordercolor="#F59E0B", borderwidth=1, borderpad=2,
                font=dict(family="Consolas, Arial, sans-serif", size=8.6, color="#FDE047" if dark_bg else "#92400E"),
            )
    if op_x_s:
        fig.add_trace(
            go.Scatter(
                x=op_x_s, y=op_y_s, mode="lines",
                line=dict(color="#F59E0B", width=1.4, dash="dash"),
                name="Lỗ mở giếng trời", hoverinfo="skip",
            )
        )

    if cant_bx:
        fig.add_trace(
            go.Scatter(
                x=cant_bx, y=cant_by, mode="lines", line=dict(color=cant_line, width=3.2),
                showlegend=False, hovertext="Dầm công xôn ban công", hoverinfo="text",
            )
        )

    if hl_bay_x:
        fig.add_trace(
            go.Scatter(
                x=hl_bay_x, y=hl_bay_y, mode="lines",
                line=dict(color="rgba(34, 211, 238, 0.38)" if dark_bg else "rgba(14, 165, 233, 0.35)", width=14),
                showlegend=False, hoverinfo="skip",
            )
        )
        fig.add_trace(
            go.Scatter(
                x=hl_bay_x, y=hl_bay_y, mode="lines", fill="toself",
                fillcolor="rgba(34, 211, 238, 0.30)" if dark_bg else "rgba(56, 189, 248, 0.36)",
                line=dict(color="#67E8F9" if dark_bg else "#0284C7", width=3.5),
                name="✨ Ô sàn đang chọn", hovertext=hl_bay_txt, hoverinfo="text",
            )
        )

    # 3. Đường lưới trục chuẩn AutoCAD + vòng tròn trục có gạch tâm
    ax_norm_x: List[float | None] = []
    ax_norm_y: List[float | None] = []
    ax_hl_x: List[float | None] = []
    ax_hl_y: List[float | None] = []
    bub_x: List[float | None] = []
    bub_y: List[float | None] = []

    r_bub = min(0.35, max(0.21, span_ref * 0.034))
    y_bub_top = y_max_all + pad * 0.88
    x_bub_left = x_min_all - pad * 0.88

    for x, label in zip(x_coords, info.grid.x_labels):
        is_hl = (highlight_dir == "Y") and (highlight_axis == label)
        (ax_hl_x if is_hl else ax_norm_x).extend([x, x, None])
        (ax_hl_y if is_hl else ax_norm_y).extend([y_min_all - pad * 0.42, y_bub_top - r_bub, None])
        _append_cad_axis_bubble(bub_x, bub_y, fig, x, y_bub_top, r_bub, label, axis_hl_c if is_hl else bubble_c)
    for y, label in zip(y_coords, info.grid.y_labels):
        is_hl = (highlight_dir == "X") and (highlight_axis == label)
        (ax_hl_x if is_hl else ax_norm_x).extend([x_bub_left + r_bub, x_max_all + pad * 0.42, None])
        (ax_hl_y if is_hl else ax_norm_y).extend([y, y, None])
        _append_cad_axis_bubble(bub_x, bub_y, fig, x_bub_left, y, r_bub, label, axis_hl_c if is_hl else bubble_c)

    if ax_norm_x:
        fig.add_trace(
            go.Scatter(
                x=ax_norm_x, y=ax_norm_y, mode="lines",
                line=dict(color=axis_line_c, width=0.95, dash="dashdot"),
                showlegend=False, hoverinfo="skip",
            )
        )
    if ax_hl_x:
        fig.add_trace(
            go.Scatter(
                x=ax_hl_x, y=ax_hl_y, mode="lines",
                line=dict(color=axis_hl_c, width=3.0, dash="solid"),
                showlegend=False, hoverinfo="skip",
            )
        )
    if bub_x:
        fig.add_trace(
            go.Scatter(
                x=bub_x, y=bub_y, mode="lines",
                line=dict(color=bubble_c, width=1.2),
                showlegend=False, hoverinfo="skip",
            )
        )

    # 4. Hệ DẦM SÀN nét mảnh 2 cạnh chuẩn AutoCAD
    beam_batches = {"Dầm chính": ([], [], []), "Dầm dọc": ([], [], []), "Dầm phụ": ([], [], [])}
    hl_beam_objs = []

    for b in story.beams:
        is_b_hl = b.beam_id in hl_beams
        if not b.active and not is_b_hl:
            continue
        dx, dy = b.x2_m - b.x1_m, b.y2_m - b.y1_m
        L = float(np.hypot(dx, dy))
        if L <= 1e-4:
            continue
        eff_b, eff_h = pv_beams.get(b.beam_id, (int(b.b_mm), int(b.h_mm)))
        if is_b_hl:
            hl_beam_objs.append((b, dx, dy, L, eff_b, eff_h))
            continue

        half_w = max(0.085, (eff_b / 1000.0) / 2.0)
        nx_u, ny_u = -dy / L, dx / L
        px = [b.x1_m + nx_u * half_w, b.x2_m + nx_u * half_w, b.x2_m - nx_u * half_w, b.x1_m - nx_u * half_w, b.x1_m + nx_u * half_w]
        py = [b.y1_m + ny_u * half_w, b.y2_m + ny_u * half_w, b.y2_m - ny_u * half_w, b.y1_m - ny_u * half_w, b.y1_m + ny_u * half_w]
        btype = b.beam_type if b.beam_type in beam_batches else "Dầm chính"
        bx_list, by_list, bt_list = beam_batches[btype]
        bx_list.extend(px + [None])
        by_list.extend(py + [None])
        htxt = f"{b.label} ({b.beam_type}): {eff_b}×{eff_h} mm | L={L:.2f}m"
        bt_list.extend([htxt] * 5 + [""])

        if show_beam_labels:
            _, _, lbl_hex = beam_styles.get(btype, beam_styles["Dầm chính"])
            lx_o, ly_o, xs_px, ys_px, ang_o = _calc_beam_label_outside(
                b.x1_m, b.y1_m, b.x2_m, b.y2_m, half_w, max_x, max_y, fc=fc, rc=rc, pixel_shift=10
            )
            short_txt = f"{b.label}({eff_b}×{eff_h})"
            fig.add_annotation(
                x=lx_o, y=ly_o, xshift=xs_px, yshift=ys_px, text=short_txt,
                textangle=ang_o, showarrow=False,
                font=dict(family="Consolas, Arial, sans-serif", size=8.4, color=lbl_hex),
                bgcolor=lbl_bg, borderpad=1,
            )

    for btype, (bx_list, by_list, bt_list) in beam_batches.items():
        if not bx_list:
            continue
        fill_rgba, line_hex, _ = beam_styles[btype]
        eff_fill = "rgba(0,0,0,0)" if show_walls else fill_rgba
        eff_lw = 1.05 if show_walls else 1.45
        fig.add_trace(
            go.Scatter(
                x=bx_list, y=by_list, mode="lines", fill="toself",
                fillcolor=eff_fill, line=dict(color=line_hex, width=eff_lw, dash="dot" if show_walls else "solid"),
                name=f"{btype} (khung rỗng)" if show_walls else btype,
                hovertext=bt_list, hoverinfo="text",
            )
        )

    # 5. Lớp TƯỜNG XÂY SOLID ĐẶC theo đúng bề dày thực (phân biệt rõ đoạn CÓ tường vs Dầm không tường)
    x_idx_map = {lbl: idx for idx, lbl in enumerate(info.grid.x_labels)}
    y_idx_map = {lbl: idx for idx, lbl in enumerate(info.grid.y_labels)}
    w200_x, w200_y, w200_t = [], [], []
    w100_x, w100_y, w100_t = [], [], []
    hl_wall_objs = []

    for w in info.get_story_walls(story):
        coords = _resolve_wall_coords(w, story, info, x_coords, y_coords, x_idx_map, y_idx_map)
        if coords is None:
            continue
        xs_w, ys_w = coords
        if w.segment_id in hl_walls:
            hl_wall_objs.append((w, xs_w, ys_w))
        if not show_walls or w.thickness_mm <= 0:
            continue
        dx_w = float(xs_w[1]) - float(xs_w[0])
        dy_w = float(ys_w[1]) - float(ys_w[0])
        L_w = float(np.hypot(dx_w, dy_w))
        if L_w <= 1e-4:
            continue
        half_wt = max(0.085, (float(w.thickness_mm) / 1000.0) * 0.65)
        nx_w, ny_w = -dy_w / L_w, dx_w / L_w
        px_w = [xs_w[0] + nx_w * half_wt, xs_w[1] + nx_w * half_wt, xs_w[1] - nx_w * half_wt, xs_w[0] - nx_w * half_wt, xs_w[0] + nx_w * half_wt]
        py_w = [ys_w[0] + ny_w * half_wt, ys_w[1] + ny_w * half_wt, ys_w[1] - ny_w * half_wt, ys_w[0] - ny_w * half_wt, ys_w[0] + ny_w * half_wt]
        htxt = f"<b>{w.span_name}</b>: Tường SOLID {w.thickness_mm}mm (Cửa {int(w.opening_ratio * 100)}%)"
        if w.thickness_mm >= 200:
            w200_x.extend(px_w + [None])
            w200_y.extend(py_w + [None])
            w200_t.extend([htxt] * 5 + [""])
        else:
            w100_x.extend(px_w + [None])
            w100_y.extend(py_w + [None])
            w100_t.extend([htxt] * 5 + [""])

    if w200_x:
        fig.add_trace(
            go.Scatter(
                x=w200_x, y=w200_y, mode="lines", fill="toself",
                fillcolor="rgba(239, 68, 68, 0.88)" if dark_bg else "rgba(185, 28, 28, 0.88)",
                line=dict(color="#FCA5A5" if dark_bg else "#7F1D1D", width=1.4),
                name="🧱 Tường ≥200mm (Solid)", hovertext=w200_t, hoverinfo="text",
            )
        )
    if w100_x:
        fig.add_trace(
            go.Scatter(
                x=w100_x, y=w100_y, mode="lines", fill="toself",
                fillcolor="rgba(14, 165, 233, 0.86)" if dark_bg else "rgba(2, 132, 199, 0.86)",
                line=dict(color="#BAE6FD" if dark_bg else "#075985", width=1.2),
                name="🧱 Tường 100–150mm (Solid)", hovertext=w100_t, hoverinfo="text",
            )
        )
    if show_walls:
        pw_x, pw_y, pw_t = [], [], []
        _append_partition_wall_lines(pw_x, pw_y, pw_t, info, story, x_coords, y_coords)
        if pw_x:
            fig.add_trace(
                go.Scatter(
                    x=pw_x, y=pw_y, mode="lines",
                    line=dict(color=pw_c, width=2.8, dash="dash"),
                    name="Tường ngăn trên sàn", hovertext=pw_t, hoverinfo="text",
                )
            )

    # 5B. LỚP PHÁT SÁNG DẦM ĐANG SOI
    if hl_beam_objs:
        hb_cx, hb_cy, hb_px, hb_py, hb_pt = [], [], [], [], []
        for b, dx, dy, L, eff_b, eff_h in hl_beam_objs:
            half_w = max(0.11, (eff_b / 1000.0) / 2.0 + 0.025)
            nx_u, ny_u = -dy / L, dx / L
            hb_cx.extend([b.x1_m, b.x2_m, None])
            hb_cy.extend([b.y1_m, b.y2_m, None])
            hb_px.extend([b.x1_m + nx_u * half_w, b.x2_m + nx_u * half_w, b.x2_m - nx_u * half_w, b.x1_m - nx_u * half_w, b.x1_m + nx_u * half_w, None])
            hb_py.extend([b.y1_m + ny_u * half_w, b.y2_m + ny_u * half_w, b.y2_m - ny_u * half_w, b.y1_m - ny_u * half_w, b.y1_m + ny_u * half_w, None])
            htxt = f"★ {b.label} ({b.beam_type}): {eff_b}×{eff_h} mm | L={L:.2f}m"
            hb_pt.extend([htxt] * 5 + [""])
            lx_o, ly_o, xs_px, ys_px, ang_o = _calc_beam_label_outside(
                b.x1_m, b.y1_m, b.x2_m, b.y2_m, half_w, max_x, max_y, fc=fc, rc=rc, pixel_shift=14
            )
            fig.add_annotation(
                x=lx_o, y=ly_o, xshift=xs_px, yshift=ys_px, text=f"<b>★ {b.label} ({eff_b}×{eff_h})</b>",
                textangle=ang_o, showarrow=False,
                bgcolor="#FEF08A", bordercolor="#B45309", borderwidth=1.8, borderpad=2,
                font=dict(family="Consolas, Arial, sans-serif", size=9.5, color="#0F172A"),
            )
        fig.add_trace(go.Scatter(x=hb_cx, y=hb_cy, mode="lines", line=dict(color="rgba(250, 204, 21, 0.36)" if dark_bg else "rgba(250, 204, 21, 0.52)", width=22), showlegend=False, hoverinfo="skip"))
        fig.add_trace(go.Scatter(x=hb_cx, y=hb_cy, mode="lines", line=dict(color="rgba(253, 224, 71, 0.78)" if dark_bg else "rgba(245, 158, 11, 0.75)", width=11), showlegend=False, hoverinfo="skip"))
        fig.add_trace(go.Scatter(x=hb_px, y=hb_py, mode="lines", fill="toself", fillcolor="rgba(254, 240, 138, 0.88)", line=dict(color="#FEF08A" if dark_bg else "#B45309", width=3.0), name="✨ Dầm đang chọn", hovertext=hb_pt, hoverinfo="text"))

    # 5C. LỚP PHÁT SÁNG TƯỜNG ĐANG SOI
    if hl_wall_objs:
        hw_x, hw_y, hw_t = [], [], []
        for w, xs_w, ys_w in hl_wall_objs:
            hw_x.extend(xs_w + [None])
            hw_y.extend(ys_w + [None])
            htxt = f"★ {w.span_name}: Tường {w.thickness_mm}mm (Cửa {int(w.opening_ratio * 100)}%)"
            hw_t.extend([htxt, htxt, ""])
            mid_wx, mid_wy = (xs_w[0] + xs_w[1]) / 2.0, (ys_w[0] + ys_w[1]) / 2.0
            is_w_vert = abs(ys_w[1] - ys_w[0]) > abs(xs_w[1] - xs_w[0])
            w_tag = f"★ Tường {w.thickness_mm}mm" if w.thickness_mm > 0 else "★ Không tường"
            fig.add_annotation(
                x=mid_wx, y=mid_wy, text=f"<b>{w_tag}</b>",
                textangle=-90 if is_w_vert else 0, showarrow=False,
                bgcolor="#FCE7F3", bordercolor="#BE185D", borderwidth=1.8, borderpad=2,
                font=dict(size=9.2, color="#831843"),
            )
        fig.add_trace(go.Scatter(x=hw_x, y=hw_y, mode="lines", line=dict(color="rgba(244, 63, 94, 0.36)" if dark_bg else "rgba(236, 72, 153, 0.36)", width=20), showlegend=False, hoverinfo="skip"))
        fig.add_trace(go.Scatter(x=hw_x, y=hw_y, mode="lines", line=dict(color="rgba(251, 113, 133, 0.78)" if dark_bg else "rgba(219, 39, 119, 0.72)", width=10), showlegend=False, hoverinfo="skip"))
        fig.add_trace(go.Scatter(x=hw_x, y=hw_y, mode="lines", line=dict(color="#FFE4E6" if dark_bg else "#BE185D", width=4.2), name="✨ Tường đang chọn", hovertext=hw_t, hoverinfo="text"))

    # 6. CỘT BTCT ĐÚNG TỶ LỆ TIẾT DIỆN + CHẾ ĐỘ SOI CỘT
    col_px: List[float | None] = []
    col_py: List[float | None] = []
    col_mx, col_my, col_txt = [], [], []
    hl_c_px: List[float | None] = []
    hl_c_py: List[float | None] = []
    hl_c_mx, hl_c_my, hl_c_txt = [], [], []

    for x, xl in zip(x_coords, info.grid.x_labels):
        for y, yl in zip(y_coords, info.grid.y_labels):
            ax = make_column_axis_id(xl, yl)
            cb_mm, ch_mm = pv_cols.get(ax, info.get_column_section_mm(story, ax))
            hx = max(0.11, (ch_mm / 1000.0) / 2.0)
            hy = max(0.11, (cb_mm / 1000.0) / 2.0)
            is_c_hl = ax in hl_cols

            if is_c_hl:
                hx_g, hy_g = hx + 0.06, hy + 0.06
                hl_c_px.extend([x - hx_g, x + hx_g, x + hx_g, x - hx_g, x - hx_g, None])
                hl_c_py.extend([y - hy_g, y - hy_g, y + hy_g, y + hy_g, y - hy_g, None])
                hl_c_mx.append(x)
                hl_c_my.append(y)
                hl_c_txt.append(f"★ Cột {ax}: {cb_mm}×{ch_mm} mm")
                fig.add_annotation(
                    x=x, y=y + hy_g + 0.22,
                    text=f"<b>★ C{ax} ({cb_mm}×{ch_mm})</b>",
                    showarrow=False,
                    bgcolor="#F43F5E", bordercolor="#FFE4E6", borderwidth=1.5, borderpad=2,
                    font=dict(family="Consolas, Arial, sans-serif", size=9.2, color="#FFFFFF"),
                )
            else:
                col_px.extend([x - hx, x + hx, x + hx, x - hx, x - hx, None])
                col_py.extend([y - hy, y - hy, y + hy, y + hy, y - hy, None])
                col_mx.append(x)
                col_my.append(y)
                col_txt.append(f"Cột {ax}: {cb_mm}×{ch_mm} mm")
                if show_col_labels:
                    fig.add_annotation(
                        x=x + hx + 0.06, y=y + hy + 0.08,
                        text=f"C{ax}({cb_mm}×{ch_mm})",
                        xanchor="left", showarrow=False,
                        bgcolor=lbl_bg, borderpad=1,
                        font=dict(family="Consolas, Arial, sans-serif", size=7.8, color=col_txt_c),
                    )

    if col_px:
        fig.add_trace(
            go.Scatter(
                x=col_px, y=col_py, mode="lines", fill="toself",
                fillcolor=col_fill, line=dict(color=col_line, width=1.1),
                name="Cột", hoverinfo="skip",
            )
        )
        fig.add_trace(
            go.Scatter(
                x=col_mx, y=col_my, mode="markers",
                marker=dict(size=10, color="rgba(0,0,0,0)"),
                showlegend=False, hovertext=col_txt, hoverinfo="text",
            )
        )

    if hl_c_px:
        fig.add_trace(
            go.Scatter(
                x=hl_c_mx, y=hl_c_my, mode="markers",
                marker=dict(symbol="square", size=28, color="rgba(244, 63, 94, 0.35)"),
                showlegend=False, hoverinfo="skip",
            )
        )
        fig.add_trace(
            go.Scatter(
                x=hl_c_px, y=hl_c_py, mode="lines", fill="toself",
                fillcolor="#F43F5E", line=dict(color="#FFE4E6", width=2.4),
                name="✨ Cột đang soi", hovertext=hl_c_txt, hoverinfo="text",
            )
        )

    # 7. Chuỗi đường kích thước AutoCAD (mm) 2 lớp phía dưới & bên phải
    dim_x: List[float | None] = []
    dim_y: List[float | None] = []
    tick = pad * 0.082
    y_dim1 = y_min_all - pad * 0.56
    y_dim2 = y_min_all - pad * 0.96
    for i in range(len(info.grid.x_spans_m)):
        _append_cad_dim_h(dim_x, dim_y, fig, x_coords[i], x_coords[i + 1], y_dim1, y_min_all - 0.10, tick, dim_c, font_size=9.5)
    if len(info.grid.x_spans_m) > 1:
        _append_cad_dim_h(dim_x, dim_y, fig, 0.0, max_x, y_dim2, y_dim1, tick, dim_c, font_size=9.5)

    x_dim1 = max_x + pad * 0.56
    x_dim2 = max_x + pad * 0.96
    for j in range(len(info.grid.y_spans_m)):
        _append_cad_dim_v(dim_x, dim_y, fig, y_coords[j], y_coords[j + 1], x_dim1, max_x + 0.10, tick, dim_c, font_size=9.5)
    if len(info.grid.y_spans_m) > 1:
        _append_cad_dim_v(dim_x, dim_y, fig, 0.0, max_y, x_dim2, x_dim1, tick, dim_c, font_size=9.5)

    if dim_x:
        fig.add_trace(
            go.Scatter(
                x=dim_x, y=dim_y, mode="lines",
                line=dict(color=dim_c, width=0.95),
                showlegend=False, hoverinfo="skip",
            )
        )

    from models.project_model import get_story_slab_level_name
    active_beams = sum(1 for b in story.beams if b.active)
    sec_beams = sum(1 for b in story.beams if b.active and b.is_secondary)
    slab_lvl = get_story_slab_level_name(info.stories, st_idx)
    title_str = (
        f"MB Kết cấu CAD — Dầm–Sàn {slab_lvl} • Cột {story.name} "
        f"(S={info.get_story_area_m2(story)} m² | {active_beams} dầm, {sec_beams} DP)"
    )
    apply_high_contrast_theme(fig, title_str, height=height, dark_bg=dark_bg, uirevision=f"framing-s{st_idx}-{int(dark_bg)}")
    fig.update_xaxes(range=[-pad * 1.38, max_x + pad * 1.45], visible=False, scaleanchor="y", scaleratio=1)
    fig.update_yaxes(range=[y_min_all - pad * 1.38, y_max_all + pad * 1.36], visible=False)
    return fig

