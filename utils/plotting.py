"""Vẽ bản vẽ mặt bằng lưới trục/tường xây, biểu đồ nội lực khung và mặt cắt thép với độ tương phản cao."""

from typing import Collection, Dict, List, Tuple

import numpy as np
import plotly.graph_objects as go
from plotly.subplots import make_subplots

from config.boq_norms import MIN_CONCRETE_COVER_MM
from core.analysis.frame_solver import FrameMember, FrameNode, FrameSolution
from models.project_model import ProjectInfo, get_story_slab_level_name


def apply_high_contrast_theme(
    fig: go.Figure,
    title: str,
    height: int = 460,
    dark_bg: bool = False,
    uirevision: str | None = None,
) -> go.Figure:
    """Áp dụng bảng màu tương phản cao đồng bộ cho cả nền Trắng (giấy kỹ thuật) và nền Đen (CAD)."""
    if dark_bg:
        paper_bg = "#0B1120"
        plot_bg = "#0F172A"
        fg_main = "#F8FAFC"
        fg_tick = "#CBD5E1"
        grid_c = "#1E293B"
        zero_c = "#334155"
        leg_bg = "rgba(15, 23, 42, 0.94)"
        leg_border = "#334155"
    else:
        paper_bg = "#FFFFFF"
        plot_bg = "#F8FAFC"
        fg_main = "#0F172A"
        fg_tick = "#1E293B"
        grid_c = "#E2E8F0"
        zero_c = "#CBD5E1"
        leg_bg = "rgba(255, 255, 255, 0.95)"
        leg_border = "#CBD5E1"

    layout_kwargs = dict(
        title=dict(text=f"<b>{title}</b>", font=dict(size=15, color=fg_main), x=0.02),
        paper_bgcolor=paper_bg,
        plot_bgcolor=plot_bg,
        font=dict(family="Arial, sans-serif", size=12, color=fg_main),
        height=height,
        margin=dict(l=24, r=24, t=52, b=36),
        dragmode="pan",
        transition=dict(duration=0),
        legend=dict(
            bgcolor=leg_bg,
            bordercolor=leg_border,
            borderwidth=1,
            font=dict(color=fg_main, size=11),
            orientation="h",
            yanchor="bottom",
            y=-0.16,
            xanchor="center",
            x=0.5,
        ),
    )
    if uirevision:
        layout_kwargs["uirevision"] = uirevision

    fig.update_layout(**layout_kwargs)
    fig.update_xaxes(
        gridcolor=grid_c,
        zerolinecolor=zero_c,
        tickfont=dict(color=fg_tick, size=11),
        title_font=dict(color=fg_main, size=12),
    )
    fig.update_yaxes(
        gridcolor=grid_c,
        zerolinecolor=zero_c,
        tickfont=dict(color=fg_tick, size=11),
        title_font=dict(color=fg_main, size=12),
    )
    return fig


def plot_grid_and_walls_plan(
    info: ProjectInfo,
    highlight_dir: str | None = None,
    highlight_axis: str | None = None,
    height: int = 460,
) -> go.Figure:
    """
    Vẽ mặt bằng hệ lưới trục, cột và sơ đồ vị trí tường xây (200mm / 100mm / không tường).
    - highlight_dir & highlight_axis: tô nổi trục khung đang chọn ở Bước 3 (nếu có).
    """
    x_coords = [0.0]
    for s in info.grid.x_spans_m:
        x_coords.append(round(x_coords[-1] + s, 3))

    y_coords = [0.0]
    for s in info.grid.y_spans_m:
        y_coords.append(round(y_coords[-1] + s, 3))

    max_x, max_y = x_coords[-1], y_coords[-1]
    pad = max(max_x, max_y) * 0.14

    fig = go.Figure()

    # 1. Đường trục X (đứng: 1, 2, 3...)
    for x, label in zip(x_coords, info.grid.x_labels):
        is_hl = (highlight_dir == "Y") and (highlight_axis == label)
        fig.add_trace(
            go.Scatter(
                x=[x, x],
                y=[-pad * 0.55, max_y + pad * 0.55],
                mode="lines",
                line=dict(
                    color="#7C3AED" if is_hl else "#64748B",
                    width=3.5 if is_hl else 1.2,
                    dash="solid" if is_hl else "dashdot",
                ),
                showlegend=False,
                hoverinfo="skip",
            )
        )
        fig.add_annotation(
            x=x,
            y=max_y + pad * 0.80,
            text=f"<b>{label}</b>",
            showarrow=False,
            bordercolor="#5B21B6" if is_hl else "#1E40AF",
            borderwidth=2,
            borderpad=4,
            bgcolor="#7C3AED" if is_hl else "#1D4ED8",
            font=dict(size=12, color="#FFFFFF"),
        )

    # 2. Đường trục Y (ngang: A, B, C...)
    for y, label in zip(y_coords, info.grid.y_labels):
        is_hl = (highlight_dir == "X") and (highlight_axis == label)
        fig.add_trace(
            go.Scatter(
                x=[-pad * 0.55, max_x + pad * 0.55],
                y=[y, y],
                mode="lines",
                line=dict(
                    color="#7C3AED" if is_hl else "#64748B",
                    width=3.5 if is_hl else 1.2,
                    dash="solid" if is_hl else "dashdot",
                ),
                showlegend=False,
                hoverinfo="skip",
            )
        )
        fig.add_annotation(
            x=-pad * 0.80,
            y=y,
            text=f"<b>{label}</b>",
            showarrow=False,
            bordercolor="#5B21B6" if is_hl else "#1E40AF",
            borderwidth=2,
            borderpad=4,
            bgcolor="#7C3AED" if is_hl else "#1D4ED8",
            font=dict(size=12, color="#FFFFFF"),
        )

    # 3. Vẽ các đoạn tường xây theo info.walls (nếu đã khai báo)
    legend_shown = set()
    x_label_to_idx = {lbl: idx for idx, lbl in enumerate(info.grid.x_labels)}
    y_label_to_idx = {lbl: idx for idx, lbl in enumerate(info.grid.y_labels)}

    for w in info.walls:
        if w.direction == "X":
            iy = y_label_to_idx.get(w.axis_label)
            if iy is None or w.span_index >= len(info.grid.x_spans_m):
                continue
            xs = [x_coords[w.span_index], x_coords[w.span_index + 1]]
            ys = [y_coords[iy], y_coords[iy]]
        else:
            ix = x_label_to_idx.get(w.axis_label)
            if ix is None or w.span_index >= len(info.grid.y_spans_m):
                continue
            xs = [x_coords[ix], x_coords[ix]]
            ys = [y_coords[w.span_index], y_coords[w.span_index + 1]]

        if w.thickness_mm >= 200:
            style_key = "Tường 200mm"
            line_cfg = dict(color="#DC2626", width=6)
        elif w.thickness_mm >= 100:
            style_key = "Tường 100mm"
            line_cfg = dict(color="#0284C7", width=4)
        else:
            style_key = "Không tường (dầm trống)"
            line_cfg = dict(color="#94A3B8", width=1.8, dash="dot")

        show_leg = style_key not in legend_shown
        legend_shown.add(style_key)

        fig.add_trace(
            go.Scatter(
                x=xs,
                y=ys,
                mode="lines",
                line=line_cfg,
                name=style_key,
                showlegend=show_leg,
                hovertext=f"{w.span_name}: Tường {w.thickness_mm}mm (Cửa {int(w.opening_ratio * 100)}%)",
                hoverinfo="text",
            )
        )

    # 4. Vị trí giao trục cột
    col_x, col_y, col_txt = [], [], []
    for x, xl in zip(x_coords, info.grid.x_labels):
        for y, yl in zip(y_coords, info.grid.y_labels):
            col_x.append(x)
            col_y.append(y)
            col_txt.append(f"Cột {xl}-{yl} ({x:.2f}m, {y:.2f}m)")

    fig.add_trace(
        go.Scatter(
            x=col_x,
            y=col_y,
            mode="markers",
            marker=dict(symbol="square", size=11, color="#0F172A", line=dict(color="#FFFFFF", width=1.5)),
            name="Vị trí cột",
            hovertext=col_txt,
            hoverinfo="text",
        )
    )

    # 5. Ghi kích thước nhịp X & Y trên nền hộp trắng chữ đen rõ nét
    for i, span in enumerate(info.grid.x_spans_m):
        mid_x = (x_coords[i] + x_coords[i + 1]) / 2.0
        fig.add_annotation(
            x=mid_x,
            y=-pad * 0.80,
            text=f"<b>{span:.2f} m</b>",
            showarrow=False,
            bgcolor="#FFFFFF",
            bordercolor="#94A3B8",
            borderwidth=1,
            borderpad=3,
            font=dict(size=11, color="#0F172A"),
        )
    for i, span in enumerate(info.grid.y_spans_m):
        mid_y = (y_coords[i] + y_coords[i + 1]) / 2.0
        fig.add_annotation(
            x=max_x + pad * 0.85,
            y=mid_y,
            text=f"<b>{span:.2f} m</b>",
            showarrow=False,
            bgcolor="#FFFFFF",
            bordercolor="#94A3B8",
            borderwidth=1,
            borderpad=3,
            font=dict(size=11, color="#0F172A"),
        )

    title_str = f"Mặt bằng Lưới trục & Tường xây ({max_x:.2f}m × {max_y:.2f}m = {info.grid.footprint_area_m2} m²)"
    apply_high_contrast_theme(fig, title_str, height=height)
    fig.update_xaxes(range=[-pad * 1.4, max_x + pad * 1.6], visible=False, scaleanchor="y", scaleratio=1)
    fig.update_yaxes(range=[-pad * 1.3, max_y + pad * 1.3], visible=False)
    return fig


def plot_frame_diagram(
    nodes: List[FrameNode],
    members: List[FrameMember],
    solution: FrameSolution,
    diagram_type: str = "M",
) -> go.Figure:
    """Vẽ biểu đồ nội lực khung phẳng 2D (M, Q, N) với độ tương phản cao."""
    node_map = {n.id: n for n in nodes}
    fig = go.Figure()

    max_x = max(n.x_m for n in nodes)
    min_y = min((n.y_m for n in nodes), default=0.0)
    max_y = max(n.y_m for n in nodes)
    ref_dim = max(max_x, max_y - min_y, 1.0)

    all_vals = []
    for m in members:
        mf = solution.member_forces[m.id]
        pts = mf.M_pts if diagram_type == "M" else (mf.V_pts if diagram_type == "V" else mf.N_pts)
        all_vals.extend(abs(v) for v in pts)
    max_val = max(all_vals) if all_vals and max(all_vals) > 1e-6 else 1.0
    scale = (0.14 * ref_dim) / max_val

    color_map = {
        "M": ("rgba(220, 38, 38, 0.22)", "#B91C1C", "Mô men uốn M (kN·m)"),
        "V": ("rgba(37, 99, 235, 0.22)", "#1D4ED8", "Lực cắt Q (kN)"),
        "N": ("rgba(22, 163, 74, 0.22)", "#15803D", "Lực dọc N (kN)"),
    }
    fill_rgba, line_hex, title_text = color_map[diagram_type]

    for m in members:
        ni, nj = node_map[m.node_i], node_map[m.node_j]
        fig.add_trace(
            go.Scatter(
                x=[ni.x_m, nj.x_m],
                y=[ni.y_m, nj.y_m],
                mode="lines",
                line=dict(color="#0F172A", width=3),
                showlegend=False,
                hovertext=f"{m.id} ({m.b_mm}×{m.h_mm})",
                hoverinfo="text",
            )
        )

        mf = solution.member_forces[m.id]
        dx = nj.x_m - ni.x_m
        dy = nj.y_m - ni.y_m
        L = float(np.hypot(dx, dy))
        c, s = dx / L, dy / L
        sign_dir = -1.0 if diagram_type == "M" else 1.0
        nx_dir, ny_dir = -s * sign_dir, c * sign_dir

        vals = mf.M_pts if diagram_type == "M" else (mf.V_pts if diagram_type == "V" else mf.N_pts)
        xs = mf.x_pts

        base_x = [ni.x_m + c * x for x in xs]
        base_y = [ni.y_m + s * x for x in xs]
        diag_x = [bx + nx_dir * v * scale for bx, v in zip(base_x, vals)]
        diag_y = [by + ny_dir * v * scale for by, v in zip(base_y, vals)]

        poly_x = base_x + diag_x[::-1] + [base_x[0]]
        poly_y = base_y + diag_y[::-1] + [base_y[0]]

        fig.add_trace(
            go.Scatter(
                x=poly_x,
                y=poly_y,
                fill="toself",
                fillcolor=fill_rgba,
                line=dict(color=line_hex, width=1.8),
                mode="lines",
                showlegend=False,
                hoverinfo="skip",
            )
        )

        idx_ext = int(np.argmax([abs(v) for v in vals]))
        if abs(vals[idx_ext]) > 0.5:
            fig.add_annotation(
                x=diag_x[idx_ext],
                y=diag_y[idx_ext],
                text=f"<b>{vals[idx_ext]:.1f}</b>",
                showarrow=False,
                font=dict(size=10, color=line_hex),
                bgcolor="rgba(255,255,255,0.92)",
                bordercolor=line_hex,
                borderwidth=0.8,
            )

    base_nodes = [n for n in nodes if any(n.restraints)]
    fig.add_trace(
        go.Scatter(
            x=[n.x_m for n in base_nodes],
            y=[n.y_m for n in base_nodes],
            mode="markers",
            marker=dict(symbol="triangle-up", size=14, color="#0F172A"),
            name="Ngàm chân cột",
        )
    )

    pad = ref_dim * 0.20
    apply_high_contrast_theme(fig, f"Biểu đồ {title_text} — Tổ hợp {solution.combo_code}", height=540)
    fig.update_xaxes(range=[-pad, max_x + pad], title="Phương ngang (m)", scaleanchor="y", scaleratio=1)
    if min_y < -1e-3:
        fig.add_hline(y=0.0, line_dash="dot", line_color="#94a3b8", line_width=1.1, annotation_text="Cốt ±0.00 (Đà kiềng)", annotation_position="top right")
    fig.update_yaxes(range=[min_y - pad * 0.65, max_y + pad * 0.7], title="Cao độ (m)")
    return fig


def _compute_beam_zone_coords(
    b_mm: int,
    h_mm: int,
    main_n: int,
    main_d: int,
    add_n: int,
    add_d: int,
    is_top: bool,
    cover: int,
    d_stir: int = 8,
):
    """Tính tọa độ (x, y) chính xác cho thép chủ & tăng cường theo Mục 10.3.8 TCVN 5574:2018."""
    avail_w = b_mm - 2 * (cover + d_stir)
    main_pts, add_pts = [], []

    if main_n <= 0 or main_d <= 0:
        return main_pts, add_pts, True

    def row_xs(n_bars: int, d_mm: int) -> List[float]:
        margin = cover + d_stir + d_mm / 2.0
        if n_bars == 1:
            return [b_mm / 2.0]
        return list(np.linspace(margin, b_mm - margin, n_bars))

    y1 = (h_mm - (cover + d_stir + main_d / 2.0)) if is_top else (cover + d_stir + main_d / 2.0)

    if add_n <= 0 or add_d <= 0:
        main_pts = [(x, y1) for x in row_xs(main_n, main_d)]
        return main_pts, add_pts, True

    # Kiểm tra đặt chung Hàng 1 (main ngoài góc, add nằm giữa hàng 1)
    d_max = max(main_d, add_d)
    min_clear_x = max(30.0, float(d_max)) if is_top else max(25.0, float(d_max))
    n_tot = main_n + add_n
    sum_d = main_n * main_d + add_n * add_d
    clear_x = (avail_w - sum_d) / max(n_tot - 1, 1)

    if clear_x >= min_clear_x and main_n == 2:
        # Đặt chung Hàng 1: [main_trái, add_1, ..., add_k, main_phải]
        diams_order = [main_d] + [add_d] * add_n + [main_d]
        cur_x = cover + d_stir
        xs_all = []
        for idx, d_cur in enumerate(diams_order):
            cx = cur_x + d_cur / 2.0
            xs_all.append(cx)
            cur_x += d_cur + clear_x

        y_add1 = (h_mm - (cover + d_stir + add_d / 2.0)) if is_top else (cover + d_stir + add_d / 2.0)
        main_pts = [(xs_all[0], y1), (xs_all[-1], y1)]
        add_pts = [(x, y_add1) for x in xs_all[1:-1]]
        return main_pts, add_pts, True

    # Tách Hàng 2: Hàng 1 chia đều; Hàng 2 thẳng hàng đứng với các thanh ngoài cùng của Hàng 1
    xs_main = row_xs(main_n, main_d)
    main_pts = [(x, y1) for x in xs_main]

    min_clear_y = max(30.0, float(d_max)) if is_top else max(25.0, float(d_max))
    dy = main_d / 2.0 + add_d / 2.0 + min_clear_y
    y2 = (y1 - dy) if is_top else (y1 + dy)

    if add_n == 2:
        xs_add = [xs_main[0], xs_main[-1]]  # Thẳng hàng đứng sát 2 nhánh đai, hở giữa cho đầm dùi
    elif add_n == len(xs_main):
        xs_add = list(xs_main)
    else:
        xs_add = row_xs(add_n, add_d)

    add_pts = [(x, y2) for x in xs_add]
    return main_pts, add_pts, False


def _add_sec_cad_dim_h(fig: go.Figure, x0: float, x1: float, y_dim: float, y_ref: float, label: str, tick: float = 9.0) -> None:
    """Vẽ đường kích thước ngang chuẩn CAD (2 đường gióng + gạch chéo 45°) trên mặt cắt mm."""
    ext = tick * 1.2 if y_dim >= y_ref else -tick * 1.2
    for sx0, sy0, sx1, sy1 in (
        (x0, y_ref, x0, y_dim + ext),
        (x1, y_ref, x1, y_dim + ext),
        (x0 - tick, y_dim, x1 + tick, y_dim),
        (x0 - tick * 0.7, y_dim - tick * 0.7, x0 + tick * 0.7, y_dim + tick * 0.7),
        (x1 - tick * 0.7, y_dim - tick * 0.7, x1 + tick * 0.7, y_dim + tick * 0.7),
    ):
        fig.add_shape(type="line", x0=sx0, y0=sy0, x1=sx1, y1=sy1, line=dict(color="#475569", width=1.1))
    fig.add_annotation(
        x=0.5 * (x0 + x1),
        y=y_dim + (16.0 if y_dim >= y_ref else -16.0),
        text=f"<b>{label}</b>",
        showarrow=False,
        font=dict(size=10.5, color="#0F172A"),
    )


def _add_sec_cad_dim_v(fig: go.Figure, y0: float, y1: float, x_dim: float, x_ref: float, label: str, tick: float = 9.0) -> None:
    """Vẽ đường kích thước đứng chuẩn CAD (2 đường gióng + gạch chéo 45°) trên mặt cắt mm."""
    ext = tick * 1.2 if x_dim >= x_ref else -tick * 1.2
    for sx0, sy0, sx1, sy1 in (
        (x_ref, y0, x_dim + ext, y0),
        (x_ref, y1, x_dim + ext, y1),
        (x_dim, y0 - tick, x_dim, y1 + tick),
        (x_dim - tick * 0.7, y0 - tick * 0.7, x_dim + tick * 0.7, y0 + tick * 0.7),
        (x_dim - tick * 0.7, y1 - tick * 0.7, x_dim + tick * 0.7, y1 + tick * 0.7),
    ):
        fig.add_shape(type="line", x0=sx0, y0=sy0, x1=sx1, y1=sy1, line=dict(color="#475569", width=1.1))
    fig.add_annotation(
        x=x_dim + (18.0 if x_dim >= x_ref else -18.0),
        y=0.5 * (y0 + y1),
        text=f"<b>{label}</b>",
        textangle=-90,
        showarrow=False,
        font=dict(size=10.5, color="#0F172A"),
    )


def plot_beam_section(
    beam_id: str,
    b_mm: int,
    h_mm: int,
    top_main_n: int,
    top_main_d: int,
    top_add_n: int,
    top_add_d: int,
    bot_main_n: int,
    bot_main_d: int,
    bot_add_n: int,
    bot_add_d: int,
    stirrup_label: str = "Ø8a150/200",
    section_title: str = "Mặt cắt Gối",
) -> go.Figure:
    """Vẽ mặt cắt ngang bố trí cốt thép dầm BTCT chuẩn bản vẽ thi công CAD — TCVN 5574:2018 (đúng tỷ lệ mm)."""
    cover = MIN_CONCRETE_COVER_MM["beam"]
    d_stir = 8
    fig = go.Figure()

    # 1. Tiết diện bê tông + nét cắt bản sàn hai bên (quy chuẩn bản vẽ dầm sàn)
    fig.add_shape(
        type="rect",
        x0=0,
        y0=0,
        x1=b_mm,
        y1=h_mm,
        fillcolor="rgba(203, 213, 225, 0.50)",
        line=dict(color="#0F172A", width=2.4),
    )
    # 2. Cốt đai kín + móc 135° chuẩn kháng chấn TCVN 5574:2018
    s_off = cover + d_stir / 2.0
    fig.add_shape(
        type="rect",
        x0=s_off,
        y0=s_off,
        x1=b_mm - s_off,
        y1=h_mm - s_off,
        line=dict(color="#1D4ED8", width=2.0),
    )
    hk = min(38.0, max(22.0, 0.12 * min(b_mm, h_mm)))
    fig.add_shape(
        type="line",
        x0=b_mm - s_off,
        y0=h_mm - s_off,
        x1=b_mm - s_off - hk * 0.85,
        y1=h_mm - s_off - hk * 0.85,
        line=dict(color="#1D4ED8", width=1.8),
    )
    fig.add_shape(
        type="line",
        x0=b_mm - s_off - 4.0,
        y0=h_mm - s_off - 4.0,
        x1=b_mm - s_off - hk * 0.45,
        y1=h_mm - s_off - hk * 1.05,
        line=dict(color="#1D4ED8", width=1.5),
    )

    # Đảm bảo thép cấu tạo góc trên/dưới tối thiểu 2 thanh nếu truyền 0
    t_mn, t_md = (top_main_n, top_main_d) if top_main_n > 0 else (2, 14)
    b_mn, b_md = (bot_main_n, bot_main_d) if bot_main_n > 0 else (2, 14)

    top_m_pts, top_a_pts, top_l1 = _compute_beam_zone_coords(
        b_mm, h_mm, t_mn, t_md, top_add_n, top_add_d, True, cover, d_stir
    )
    bot_m_pts, bot_a_pts, bot_l1 = _compute_beam_zone_coords(
        b_mm, h_mm, b_mn, b_md, bot_add_n, bot_add_d, False, cover, d_stir
    )

    def _plot_pts(pts, d_mm: int, color: str, label: str) -> None:
        if not pts:
            return
        fig.add_trace(
            go.Scatter(
                x=[p[0] for p in pts],
                y=[p[1] for p in pts],
                mode="markers",
                marker=dict(size=max(10, d_mm * 0.72), color=color, line=dict(color="#0F172A", width=1.2)),
                name=label,
            )
        )

    top_lbl = f"① Trên chủ: {t_mn}Ø{t_md}" if top_main_n > 0 else f"① Trên CT: {t_mn}Ø{t_md}"
    _plot_pts(top_m_pts, t_md, "#DC2626", top_lbl)
    if top_a_pts:
        tag = "H1" if top_l1 else "H2"
        _plot_pts(top_a_pts, top_add_d, "#EA580C", f"③ Trên TC ({tag}): {top_add_n}Ø{top_add_d}")

    bot_lbl = f"② Dưới chủ: {b_mn}Ø{b_md}" if bot_main_n > 0 else f"② Dưới CT: {b_mn}Ø{b_md}"
    _plot_pts(bot_m_pts, b_md, "#16A34A", bot_lbl)
    if bot_a_pts:
        tag = "H1" if bot_l1 else "H2"
        _plot_pts(bot_a_pts, bot_add_d, "#0284C7", f"④ Dưới TC ({tag}): {bot_add_n}Ø{bot_add_d}")

    # Thép giá hông chống co ngót khi h >= 700mm (TCVN 5574:2018 §10.3.3)
    if h_mm >= 700:
        xm_side = cover + d_stir + 6.0
        side_pts = [(xm_side, h_mm * 0.5), (b_mm - xm_side, h_mm * 0.5)]
        _plot_pts(side_pts, 12, "#7C3AED", "⑥ Thép giá hông: 2Ø12")

    # Đường kích thước CAD gạch chéo 45° (mm) + gọi thanh thép chuẩn thi công
    _add_sec_cad_dim_h(fig, 0.0, float(b_mm), -34.0, -4.0, f"{b_mm}")
    _add_sec_cad_dim_v(fig, 0.0, float(h_mm), -36.0, -4.0, f"{h_mm}")

    top_txt = f"① {t_mn}Ø{t_md}" + (f" + ③ {top_add_n}Ø{top_add_d}" if top_a_pts else "")
    bot_txt = f"② {b_mn}Ø{b_md}" + (f" + ④ {bot_add_n}Ø{bot_add_d}" if bot_a_pts else "")
    fig.add_annotation(
        x=b_mm + 16.0,
        y=h_mm - 26.0,
        text=f"<b>{top_txt}</b>",
        xanchor="left",
        showarrow=True,
        ax=18,
        ay=0,
        arrowcolor="#DC2626",
        font=dict(size=10.2, color="#DC2626"),
    )
    fig.add_annotation(
        x=b_mm + 16.0,
        y=h_mm * 0.5,
        text=f"<b>⑤ Đai {stirrup_label}</b><br>a₀ = {cover}mm • Móc 135°",
        xanchor="left",
        showarrow=True,
        ax=16,
        ay=0,
        arrowcolor="#1D4ED8",
        font=dict(size=9.8, color="#1D4ED8"),
    )
    fig.add_annotation(
        x=b_mm + 16.0,
        y=28.0,
        text=f"<b>{bot_txt}</b>",
        xanchor="left",
        showarrow=True,
        ax=18,
        ay=0,
        arrowcolor="#15803D",
        font=dict(size=10.2, color="#15803D"),
    )

    pad_l = 88
    pad_r = max(165, int(b_mm * 0.85))
    pad_y = 78
    apply_high_contrast_theme(fig, f"{beam_id} — {section_title} ({b_mm}×{h_mm} mm)", height=400)
    fig.update_xaxes(range=[-pad_l, b_mm + pad_r], visible=False, scaleanchor="y", scaleratio=1)
    fig.update_yaxes(range=[-pad_y, h_mm + pad_y * 0.72], visible=False)
    return fig


def plot_column_section(
    col_id: str,
    b_mm: int,
    h_mm: int,
    rebar_count: int,
    rebar_diam_mm: int,
    stirrup_label: str = "Ø8a100/200",
) -> go.Figure:
    """Vẽ mặt cắt ngang bố trí cốt thép đối xứng của cột BTCT chuẩn bản vẽ CAD — TCVN 5574:2018."""
    cover = MIN_CONCRETE_COVER_MM["column"]
    d_stir = 8
    fig = go.Figure()

    fig.add_shape(
        type="rect",
        x0=0,
        y0=0,
        x1=h_mm,
        y1=b_mm,
        fillcolor="rgba(203, 213, 225, 0.50)",
        line=dict(color="#0F172A", width=2.4),
    )

    s_off = cover + d_stir / 2.0
    fig.add_shape(
        type="rect",
        x0=s_off,
        y0=s_off,
        x1=h_mm - s_off,
        y1=b_mm - s_off,
        line=dict(color="#1D4ED8", width=2.0),
    )
    # Móc đai 135° ở góc phải trên
    hk = min(36.0, max(20.0, 0.12 * min(b_mm, h_mm)))
    fig.add_shape(
        type="line",
        x0=h_mm - s_off,
        y0=b_mm - s_off,
        x1=h_mm - s_off - hk * 0.85,
        y1=b_mm - s_off - hk * 0.85,
        line=dict(color="#1D4ED8", width=1.8),
    )

    m_off = cover + d_stir + max(rebar_diam_mm, 14) / 2.0
    coords: List[Tuple[float, float]] = [
        (m_off, m_off),
        (h_mm - m_off, m_off),
        (m_off, b_mm - m_off),
        (h_mm - m_off, b_mm - m_off),
    ]
    rem = max(0, int(rebar_count) - 4)
    n_h_mid, n_b_mid = 0, 0
    while rem >= 2:
        if n_h_mid <= n_b_mid + (1 if h_mm >= 1.2 * b_mm else 0):
            n_h_mid += 1
        else:
            n_b_mid += 1
        rem -= 2
    if n_h_mid > 0:
        for i in range(1, n_h_mid + 1):
            xv = m_off + i * (h_mm - 2.0 * m_off) / (n_h_mid + 1)
            coords.extend([(xv, m_off), (xv, b_mm - m_off)])
            # Đai nhánh phụ (crosstie / đai C) giữ thanh trung gian theo TCVN 5574:2018 §10.3.4
            fig.add_shape(
                type="line",
                x0=xv,
                y0=m_off,
                x1=xv,
                y1=b_mm - m_off,
                line=dict(color="#0284C7", width=1.6, dash="dash"),
            )
    if n_b_mid > 0:
        for i in range(1, n_b_mid + 1):
            yv = m_off + i * (b_mm - 2.0 * m_off) / (n_b_mid + 1)
            coords.extend([(m_off, yv), (h_mm - m_off, yv)])
            fig.add_shape(
                type="line",
                x0=m_off,
                y0=yv,
                x1=h_mm - m_off,
                y1=yv,
                line=dict(color="#0284C7", width=1.6, dash="dash"),
            )

    fig.add_trace(
        go.Scatter(
            x=[c[0] for c in coords],
            y=[c[1] for c in coords],
            mode="markers",
            marker=dict(size=max(11, rebar_diam_mm * 0.72), color="#DC2626", line=dict(color="#0F172A", width=1.2)),
            name=f"① Thép dọc: {rebar_count}Ø{rebar_diam_mm}",
        )
    )
    if n_h_mid > 0 or n_b_mid > 0:
        fig.add_trace(
            go.Scatter(
                x=[None],
                y=[None],
                mode="lines",
                line=dict(color="#0284C7", width=1.8, dash="dash"),
                name="③ Đai C / Nhánh phụ (§10.3.4)",
            )
        )

    _add_sec_cad_dim_h(fig, 0.0, float(h_mm), -34.0, -4.0, f"h = {h_mm}")
    _add_sec_cad_dim_v(fig, 0.0, float(b_mm), -36.0, -4.0, f"b = {b_mm}")

    fig.add_annotation(
        x=h_mm + 18.0,
        y=b_mm - 24.0,
        text=f"<b>① {rebar_count}Ø{rebar_diam_mm}</b>",
        xanchor="left",
        showarrow=True,
        ax=18,
        ay=0,
        arrowcolor="#DC2626",
        font=dict(size=10.5, color="#DC2626"),
    )
    fig.add_annotation(
        x=h_mm + 18.0,
        y=b_mm * 0.42,
        text=f"<b>② Đai {stirrup_label}</b><br>a₀ = {cover}mm • Móc 135°",
        xanchor="left",
        showarrow=True,
        ax=18,
        ay=0,
        arrowcolor="#1D4ED8",
        font=dict(size=9.8, color="#1D4ED8"),
    )

    pad_l = 88
    pad_r = max(175, int(h_mm * 0.65))
    pad_y = 76
    apply_high_contrast_theme(fig, f"Mặt cắt Cột {col_id} ({b_mm}×{h_mm} mm) — {rebar_count}Ø{rebar_diam_mm}", height=380)
    fig.update_xaxes(range=[-pad_l, h_mm + pad_r], visible=False, scaleanchor="y", scaleratio=1)
    fig.update_yaxes(range=[-pad_y, b_mm + pad_y * 0.65], visible=False)
    return fig
# --- BỔ SUNG ĐỢT 2A VÀO CUỐI FILE utils/plotting.py ---

def plot_frame_geometry_preview(
    info: ProjectInfo,
    direction: str,
    axis_index: int,
    beam_b_mm: int,
    beam_h_mm: int,
    col_b_mm: int,
    col_h_mm: int,
    height: int = 440,
) -> go.Figure:
    """Vẽ sơ đồ đứng khung phẳng 2D đồng bộ 100% hình học tính FEM (Cổ móng, Giằng móng, Đà kiềng, Cột giật cấp, Dầm thực tế & Ban công)."""
    from models.project_model import make_column_axis_id
    from ui.components.p2_ground_loads import _nearest_grid_axis_id, resolve_substructure_for_project

    dir_u = direction.upper()
    if dir_u == "X":
        spans = info.grid.x_spans_m
        col_labels = info.grid.x_labels
        perp_labels = info.grid.y_labels
    else:
        spans = info.grid.y_spans_m
        col_labels = info.grid.y_labels
        perp_labels = info.grid.x_labels

    ax_lbl = perp_labels[max(0, min(axis_index, len(perp_labels) - 1))]

    def _axis_id_at(c_idx: int) -> str:
        if dir_u == "X":
            return make_column_axis_id(col_labels[c_idx], ax_lbl)
        return make_column_axis_id(ax_lbl, col_labels[c_idx])

    x_coords = [0.0]
    for s in spans:
        x_coords.append(round(x_coords[-1] + float(s), 3))
    y_coords = [0.0]
    for st in info.stories:
        y_coords.append(round(y_coords[-1] + float(st.height_m), 3))

    resolved_sub = resolve_substructure_for_project(info)
    neck_h_m = max(0.0, float(resolved_sub.neck_column_height_m))
    has_neck = neck_h_m > 1e-4
    y_base = round(-neck_h_m, 3) if has_neck else 0.0

    # Tra cứu từng đoạn Đà kiềng & Giằng móng nằm trên khung trục đang xét
    plinth_by_edge = {}
    for pb in resolved_sub.active_plinth_beams:
        e1 = _nearest_grid_axis_id(info, pb.x1_m, pb.y1_m)
        e2 = _nearest_grid_axis_id(info, pb.x2_m, pb.y2_m)
        plinth_by_edge[tuple(sorted((e1, e2)))] = pb

    tie_by_edge = {}
    for tb in resolved_sub.active_tie_beams:
        e1 = _nearest_grid_axis_id(info, tb.x1_m, tb.y1_m)
        e2 = _nearest_grid_axis_id(info, tb.x2_m, tb.y2_m)
        tie_by_edge[tuple(sorted((e1, e2)))] = tb

    max_x, max_y = x_coords[-1], y_coords[-1]
    front_c_max = max((float(st.front_cantilever_m) for st in info.stories), default=0.0) if dir_u == "Y" else 0.0
    rear_c_max = max((float(st.rear_cantilever_m) for st in info.stories), default=0.0) if dir_u == "Y" else 0.0

    # Lề 2 bên đủ rộng để nhãn cao độ bên trái & nhãn chiều cao tầng bên phải không chạm cột
    side_base = max(max_x * 0.36, 1.85)
    pad_x_l = side_base + front_c_max
    pad_x_r = side_base + rear_c_max
    lbl_gap_x = max(max_x * 0.04, 0.16)
    span_h = max(max_y - y_base, 3.0)
    pad_y_top = span_h * 0.16
    pad_y_bot = span_h * 0.24

    fig = go.Figure()

    # Đường mốc cốt nền ±0.00 khi có cổ móng
    if has_neck:
        fig.add_shape(
            type="line",
            x0=-lbl_gap_x * 0.8,
            y0=0.0,
            x1=max_x + lbl_gap_x * 0.8,
            y1=0.0,
            line=dict(color="#94A3B8", width=1.1, dash="dot"),
        )
        fig.add_annotation(
            x=-lbl_gap_x,
            y=0.0,
            xanchor="right",
            yshift=6,
            text="<b>±0.00m</b>",
            showarrow=False,
            bgcolor="#FFF7ED",
            bordercolor="#F97316",
            borderwidth=1,
            borderpad=2,
            font=dict(size=8.8, color="#9A3412"),
        )
        fig.add_annotation(
            x=-lbl_gap_x,
            y=y_base,
            xanchor="right",
            yshift=-7,
            text=f"<b>{y_base:+.2f}m</b>",
            showarrow=False,
            bgcolor="#FFF1F2",
            bordercolor="#E11D48",
            borderwidth=1,
            borderpad=2,
            font=dict(size=8.8, color="#9F1239"),
        )
        fig.add_annotation(
            x=max_x + lbl_gap_x,
            y=0.5 * y_base,
            xanchor="left",
            text=f"<b>H_cổ={neck_h_m:.2f}m</b>",
            showarrow=False,
            bgcolor="#FFF1F2",
            bordercolor="#FB7185",
            borderwidth=1,
            borderpad=2,
            font=dict(size=8.8, color="#9F1239"),
        )

    # 1. CỘT CỔ MÓNG (-H_cổ -> ±0.00) & CỘT THÂN TỪNG TẦNG (theo đúng tiết diện giật cấp)
    col_secs_seen = set()
    first_neck_drawn = False
    first_col_drawn = False
    for c_idx, x in enumerate(x_coords):
        ax_id = _axis_id_at(c_idx)
        if has_neck and info.stories:
            cb0, ch0 = info.get_column_section_mm(info.stories[0], ax_id)
            fig.add_trace(
                go.Scatter(
                    x=[x, x],
                    y=[y_base, 0.0],
                    mode="lines",
                    line=dict(color="#E11D48", width=6),
                    name="Cổ móng" if not first_neck_drawn else None,
                    showlegend=(not first_neck_drawn),
                    hovertext=f"Cổ móng CM-{ax_id} ({y_base:+.2f} → ±0.00m) — {cb0}×{ch0} mm",
                    hoverinfo="text",
                )
            )
            first_neck_drawn = True

        for s_idx, story in enumerate(info.stories):
            yb, yt = y_coords[s_idx], y_coords[s_idx + 1]
            cb, ch = info.get_column_section_mm(story, ax_id)
            col_secs_seen.add(f"{cb}×{ch}")
            fig.add_trace(
                go.Scatter(
                    x=[x, x],
                    y=[yb, yt],
                    mode="lines",
                    line=dict(color="#1E3A8A", width=5),
                    name="Cột" if not first_col_drawn else None,
                    showlegend=(not first_col_drawn),
                    hovertext=f"{story.name} — Cột {ax_id}: {cb}×{ch} mm",
                    hoverinfo="text",
                )
            )
            first_col_drawn = True

        fig.add_annotation(
            x=x,
            y=max_y,
            yshift=18,
            text=f"<b>{col_labels[c_idx]}</b>",
            showarrow=False,
            bgcolor="#1D4ED8",
            bordercolor="#1E40AF",
            borderwidth=1.5,
            borderpad=3.5,
            font=dict(size=10.5, color="#FFFFFF"),
        )

    # 2. HỆ ĐÀ KIỀNG (Cốt ±0.00) & GIẰNG MÓNG (Cốt -H_cổ hoặc ±0.00 nếu H_cổ = 0)
    dk_secs_seen = set()
    gm_secs_seen = set()
    first_dk_drawn = False
    first_gm_drawn = False
    has_gm_below = False
    for i in range(len(spans)):
        ax_l = _axis_id_at(i)
        ax_r = _axis_id_at(i + 1)
        ek = tuple(sorted((ax_l, ax_r)))
        x0, x1 = x_coords[i], x_coords[i + 1]
        xm = 0.5 * (x0 + x1)

        pb = plinth_by_edge.get(ek)
        if pb is not None:
            dk_secs_seen.add(f"{int(pb.b_mm)}×{int(pb.h_mm)}")
            fig.add_trace(
                go.Scatter(
                    x=[x0, x1],
                    y=[0.0, 0.0],
                    mode="lines",
                    line=dict(color="#EA580C", width=4.6),
                    name="ĐK (±0.00)" if not first_dk_drawn else None,
                    showlegend=(not first_dk_drawn),
                    hovertext=f"Đà kiềng {pb.name} ({pb.node_start}–{pb.node_end}) • Cốt ±0.00m • {int(pb.b_mm)}×{int(pb.h_mm)} mm",
                    hoverinfo="text",
                )
            )
            fig.add_annotation(
                x=xm,
                y=0.0,
                yshift=11,
                text=f"<b>ĐK {int(pb.b_mm)}×{int(pb.h_mm)}</b>",
                showarrow=False,
                bgcolor="#FFF7ED",
                bordercolor="#EA580C",
                borderwidth=1,
                borderpad=1.5,
                font=dict(size=8.5, color="#9A3412"),
            )
            first_dk_drawn = True

        tb = tie_by_edge.get(ek)
        if tb is not None:
            y_gm = y_base if has_neck else 0.0
            if has_neck:
                has_gm_below = True
            gm_secs_seen.add(f"{int(tb.b_mm)}×{int(tb.h_mm)}")
            fig.add_trace(
                go.Scatter(
                    x=[x0, x1],
                    y=[y_gm, y_gm],
                    mode="lines",
                    line=dict(color="#059669", width=4.2, dash="dash" if has_neck else "solid"),
                    name=f"GM ({y_gm:+.2f}m)" if not first_gm_drawn else None,
                    showlegend=(not first_gm_drawn),
                    hovertext=f"Giằng móng {tb.name} ({tb.node_start}–{tb.node_end}) • Cốt {y_gm:+.2f}m • {int(tb.b_mm)}×{int(tb.h_mm)} mm",
                    hoverinfo="text",
                )
            )
            fig.add_annotation(
                x=xm,
                y=y_gm,
                yshift=-12 if has_neck else 11,
                text=f"<b>GM {int(tb.b_mm)}×{int(tb.h_mm)}</b>",
                showarrow=False,
                bgcolor="#ECFDF5",
                bordercolor="#059669",
                borderwidth=1,
                borderpad=1.5,
                font=dict(size=8.5, color="#065F46"),
            )
            first_gm_drawn = True

    # 3. DẦM THÂN TỪNG NHỊP (lấy tiết diện thực từng tầng, phân biệt dầm bật / dầm tắt) & BAN CÔNG
    beam_secs_seen = set()
    first_bm_drawn = False
    first_off_drawn = False
    first_bc_drawn = False
    for s_idx, story in enumerate(info.stories):
        y_top = y_coords[s_idx + 1]
        y_bot = y_coords[s_idx]
        bm_map = {bm.beam_id: bm for bm in (story.beams or [])}

        for i in range(len(spans)):
            bid = f"B{dir_u}-{ax_lbl}-{i}"
            bm_obj = bm_map.get(bid)
            is_act = True if bm_obj is None else bool(bm_obj.active)
            bb = int(bm_obj.b_mm) if bm_obj is not None else int(beam_b_mm)
            bh = int(bm_obj.h_mm) if bm_obj is not None else int(beam_h_mm)
            if is_act:
                beam_secs_seen.add(f"{bb}×{bh}")
                fig.add_trace(
                    go.Scatter(
                        x=[x_coords[i], x_coords[i + 1]],
                        y=[y_top, y_top],
                        mode="lines",
                        line=dict(color="#DC2626", width=4),
                        name="Dầm" if not first_bm_drawn else None,
                        showlegend=(not first_bm_drawn),
                        hovertext=f"{story.name} (+{y_top:.2f}m) — Dầm {bid}: {bb}×{bh} mm",
                        hoverinfo="text",
                    )
                )
                first_bm_drawn = True
            else:
                fig.add_trace(
                    go.Scatter(
                        x=[x_coords[i], x_coords[i + 1]],
                        y=[y_top, y_top],
                        mode="lines",
                        line=dict(color="#94A3B8", width=1.6, dash="dot"),
                        name="Dầm tắt" if not first_off_drawn else None,
                        showlegend=(not first_off_drawn),
                        hovertext=f"{story.name} (+{y_top:.2f}m) — Dầm {bid} (ĐÃ TẮT ở Bước 1)",
                        hoverinfo="text",
                    )
                )
                first_off_drawn = True

        # Ban công công xôn trên khung dọc phương Y
        if dir_u == "Y":
            if float(story.front_cantilever_m) > 1e-3:
                fc = float(story.front_cantilever_m)
                fig.add_trace(
                    go.Scatter(
                        x=[-fc, 0.0],
                        y=[y_top, y_top],
                        mode="lines",
                        line=dict(color="#D97706", width=3.5),
                        name="Ban công" if not first_bc_drawn else None,
                        showlegend=(not first_bc_drawn),
                        hovertext=f"{story.name} — Ban công trước vươn {fc:.2f}m",
                        hoverinfo="text",
                    )
                )
                first_bc_drawn = True
            if float(story.rear_cantilever_m) > 1e-3:
                rc = float(story.rear_cantilever_m)
                fig.add_trace(
                    go.Scatter(
                        x=[max_x, max_x + rc],
                        y=[y_top, y_top],
                        mode="lines",
                        line=dict(color="#D97706", width=3.5),
                        name="Ban công" if not first_bc_drawn else None,
                        showlegend=(not first_bc_drawn),
                        hovertext=f"{story.name} — Ban công sau vươn {rc:.2f}m",
                        hoverinfo="text",
                    )
                )
                first_bc_drawn = True

        fig.add_annotation(
            x=-lbl_gap_x - (front_c_max if (dir_u == "Y" and float(story.front_cantilever_m) > 1e-3) else 0.0),
            y=y_top,
            xanchor="right",
            text=f"<b>+{y_top:.2f}m</b>",
            showarrow=False,
            bgcolor="#FFFFFF",
            bordercolor="#94A3B8",
            borderwidth=1,
            borderpad=2,
            font=dict(size=9.2, color="#0F172A"),
        )
        fig.add_annotation(
            x=max_x + lbl_gap_x + (rear_c_max if (dir_u == "Y" and float(story.rear_cantilever_m) > 1e-3) else 0.0),
            y=(y_bot + y_top) / 2.0,
            xanchor="left",
            text=f"<b>H={story.height_m:.1f}m</b>",
            showarrow=False,
            bgcolor="#F1F5F9",
            bordercolor="#94A3B8",
            borderwidth=1,
            borderpad=2,
            font=dict(size=9.2, color="#0F172A"),
        )

    # 4. KÍCH THƯỚC NHỊP & NGÀM CHÂN CỘT ĐÚNG CAO ĐỘ ĐÁY MÓNG
    dim_yshift = -32 if has_gm_below else -18
    for i, sp in enumerate(spans):
        mid_x = (x_coords[i] + x_coords[i + 1]) / 2.0
        fig.add_annotation(
            x=mid_x,
            y=y_base,
            yshift=dim_yshift,
            text=f"<b>L={sp:.2f}m</b>",
            showarrow=False,
            bgcolor="#FFFFFF",
            bordercolor="#94A3B8",
            borderwidth=1,
            borderpad=2,
            font=dict(size=9.2, color="#0F172A"),
        )

    fig.add_trace(
        go.Scatter(
            x=x_coords,
            y=[y_base] * len(x_coords),
            mode="markers",
            marker=dict(symbol="triangle-up", size=12, color="#0F172A"),
            name=f"Ngàm ({y_base:+.2f}m)" if has_neck else "Ngàm (±0.00)",
        )
    )

    # Hộp tóm tắt tiết diện canh giữa theo khung giấy (tách 2 dòng để không bị cắt mép phải)
    bm_lbl = ", ".join(sorted(beam_secs_seen)) or f"{beam_b_mm}×{beam_h_mm}"
    col_lbl = ", ".join(sorted(col_secs_seen)) or f"{col_b_mm}×{col_h_mm}"
    sub_parts = []
    if dk_secs_seen:
        sub_parts.append(f"ĐK: {', '.join(sorted(dk_secs_seen))}")
    if gm_secs_seen:
        sub_parts.append(f"GM: {', '.join(sorted(gm_secs_seen))}")
    if sub_parts:
        summary_txt = f"<b>Dầm: {bm_lbl} | Cột: {col_lbl}</b><br><b>{' | '.join(sub_parts)} (mm)</b>"
    else:
        summary_txt = f"<b>Dầm: {bm_lbl} | Cột: {col_lbl} (mm)</b>"

    fig.add_annotation(
        xref="paper",
        yref="paper",
        x=0.5,
        y=1.01,
        xanchor="center",
        yanchor="bottom",
        text=summary_txt,
        showarrow=False,
        bgcolor="#EFF6FF",
        bordercolor="#3B82F6",
        borderwidth=1,
        borderpad=3,
        font=dict(size=9.5, color="#1E3A8A"),
    )

    title_str = f"Khung Trục {ax_lbl} — Phương {dir_u} ({len(spans)} nhịp × {info.num_stories} tầng)"
    apply_high_contrast_theme(fig, title_str, height=max(int(height), 450))
    fig.update_layout(
        title=dict(text=f"<b>{title_str}</b>", font=dict(size=12.5), x=0.5, xanchor="center", y=0.98),
        legend=dict(
            orientation="h",
            yanchor="top",
            y=-0.02,
            xanchor="center",
            x=0.5,
            font=dict(size=9.2),
            bgcolor="rgba(255,255,255,0.94)",
            bordercolor="#CBD5E1",
            borderwidth=1,
            itemsizing="constant",
            tracegroupgap=4,
        ),
        margin=dict(l=8, r=8, t=76, b=78),
    )
    fig.update_xaxes(range=[-pad_x_l, max_x + pad_x_r], visible=False)
    fig.update_yaxes(range=[y_base - pad_y_bot, max_y + pad_y_top], visible=False)
    return fig


def plot_frame_envelope_diagram(bundle, diagram_type: str = "M") -> go.Figure:
    """Vẽ biểu đồ BAO nội lực (Max dương + Min âm) toàn khung từ tất cả 7 tổ hợp TTGH1."""
    node_map = {n.id: n for n in bundle.nodes}
    sols = list(bundle.combo_solutions.values())
    fig = go.Figure()

    max_x = max(n.x_m for n in bundle.nodes)
    min_y = min((n.y_m for n in bundle.nodes), default=0.0)
    max_y = max(n.y_m for n in bundle.nodes)
    ref_dim = max(max_x, max_y - min_y, 1.0)

    env_cache = {}
    all_abs = []
    for m in bundle.members:
        xs = sols[0].member_forces[m.id].x_pts
        n_pts = len(xs)
        max_pts = [-1e12] * n_pts
        min_pts = [1e12] * n_pts
        for sol in sols:
            mf = sol.member_forces[m.id]
            pts = mf.M_pts if diagram_type == "M" else (mf.V_pts if diagram_type == "V" else mf.N_pts)
            for k in range(n_pts):
                max_pts[k] = max(max_pts[k], pts[k])
                min_pts[k] = min(min_pts[k], pts[k])
        env_cache[m.id] = (xs, max_pts, min_pts)
        all_abs.extend(abs(v) for v in max_pts)
        all_abs.extend(abs(v) for v in min_pts)

    max_val = max(all_abs) if all_abs and max(all_abs) > 1e-6 else 1.0
    scale = (0.14 * ref_dim) / max_val

    title_map = {
        "M": f"BAO Mô men uốn M (kN·m) — {len(bundle.combo_solutions)} Tổ hợp ULS",
        "V": f"BAO Lực cắt Q (kN) — {len(bundle.combo_solutions)} Tổ hợp ULS",
        "N": f"BAO Lực dọc N (kN) — {len(bundle.combo_solutions)} Tổ hợp ULS",
    }

    for idx_m, m in enumerate(bundle.members):
        ni, nj = node_map[m.node_i], node_map[m.node_j]
        fig.add_trace(
            go.Scatter(
                x=[ni.x_m, nj.x_m],
                y=[ni.y_m, nj.y_m],
                mode="lines",
                line=dict(color="#0F172A", width=3),
                showlegend=False,
                hovertext=f"{m.id} ({m.b_mm}×{m.h_mm})",
                hoverinfo="text",
            )
        )

        xs, max_pts, min_pts = env_cache[m.id]
        dx, dy = nj.x_m - ni.x_m, nj.y_m - ni.y_m
        L = float(np.hypot(dx, dy))
        c, s = dx / L, dy / L
        sign_dir = -1.0 if diagram_type == "M" else 1.0
        nx_dir, ny_dir = -s * sign_dir, c * sign_dir

        base_x = [ni.x_m + c * x for x in xs]
        base_y = [ni.y_m + s * x for x in xs]
        hi_x = [bx + nx_dir * v * scale for bx, v in zip(base_x, max_pts)]
        hi_y = [by + ny_dir * v * scale for by, v in zip(base_y, max_pts)]
        lo_x = [bx + nx_dir * v * scale for bx, v in zip(base_x, min_pts)]
        lo_y = [by + ny_dir * v * scale for by, v in zip(base_y, min_pts)]

        fig.add_trace(
            go.Scatter(
                x=hi_x + lo_x[::-1] + [hi_x[0]],
                y=hi_y + lo_y[::-1] + [hi_y[0]],
                fill="toself",
                fillcolor="rgba(220, 38, 38, 0.20)" if diagram_type == "M" else "rgba(37, 99, 235, 0.20)",
                line=dict(width=0),
                mode="lines",
                showlegend=False,
                hoverinfo="skip",
            )
        )
        fig.add_trace(
            go.Scatter(
                x=hi_x,
                y=hi_y,
                mode="lines",
                line=dict(color="#DC2626", width=1.8),
                name="Đường bao Max (+)" if idx_m == 0 else None,
                showlegend=(idx_m == 0),
                hoverinfo="skip",
            )
        )
        fig.add_trace(
            go.Scatter(
                x=lo_x,
                y=lo_y,
                mode="lines",
                line=dict(color="#1D4ED8", width=1.8),
                name="Đường bao Min (-)" if idx_m == 0 else None,
                showlegend=(idx_m == 0),
                hoverinfo="skip",
            )
        )

        i_max = int(np.argmax(max_pts))
        i_min = int(np.argmin(min_pts))
        if abs(max_pts[i_max]) > 1.0:
            fig.add_annotation(
                x=hi_x[i_max],
                y=hi_y[i_max],
                text=f"<b>{max_pts[i_max]:.1f}</b>",
                showarrow=False,
                font=dict(size=9.5, color="#B91C1C"),
                bgcolor="rgba(255,255,255,0.92)",
            )
        if abs(min_pts[i_min]) > 1.0 and abs(min_pts[i_min] - max_pts[i_max]) > 1.5:
            fig.add_annotation(
                x=lo_x[i_min],
                y=lo_y[i_min],
                text=f"<b>{min_pts[i_min]:.1f}</b>",
                showarrow=False,
                font=dict(size=9.5, color="#1D4ED8"),
                bgcolor="rgba(255,255,255,0.92)",
            )

    base_nodes = [n for n in bundle.nodes if any(n.restraints)]
    fig.add_trace(
        go.Scatter(
            x=[n.x_m for n in base_nodes],
            y=[n.y_m for n in base_nodes],
            mode="markers",
            marker=dict(symbol="triangle-up", size=14, color="#0F172A"),
            name="Ngàm chân cột",
        )
    )

    pad = ref_dim * 0.20
    apply_high_contrast_theme(fig, f"Biểu đồ {title_map[diagram_type]}", height=550)
    fig.update_xaxes(range=[-pad, max_x + pad], title="Phương ngang (m)", scaleanchor="y", scaleratio=1)
    if min_y < -1e-3:
        fig.add_hline(y=0.0, line_dash="dot", line_color="#94a3b8", line_width=1.1, annotation_text="Cốt ±0.00 (Đà kiềng)", annotation_position="top right")
    fig.update_yaxes(range=[min_y - pad * 0.65, max_y + pad * 0.7], title="Cao độ (m)")
    return fig


def plot_beam_envelope_chart(bundle, story_name: str) -> go.Figure:
    """Vẽ biểu đồ Bao Mô men (M_max, M_min) và Bao Lực cắt (Q_max, Q_min) dọc tuyến dầm 1 tầng."""
    node_map = {n.id: n for n in bundle.nodes}
    sols = list(bundle.combo_solutions.values())
    story_beams = [
        m for m in bundle.members if m.member_type == "beam" and m.story_name == story_name
    ]
    story_beams.sort(key=lambda m: node_map[m.node_i].x_m)

    fig = make_subplots(
        rows=2,
        cols=1,
        shared_xaxes=True,
        vertical_spacing=0.12,
        subplot_titles=(
            f"Biểu đồ Bao Mô men Dầm — {story_name} (kN·m | trục Y đảo: âm trên gối, dương dưới nhịp)",
            f"Biểu đồ Bao Lực cắt Dầm — {story_name} (kN)",
        ),
    )

    x_all, m_hi_all, m_lo_all, v_hi_all, v_lo_all = [], [], [], [], []
    support_xs = set()

    for m in story_beams:
        x0 = node_map[m.node_i].x_m
        x1 = node_map[m.node_j].x_m
        support_xs.add(x0)
        support_xs.add(x1)
        xs = sols[0].member_forces[m.id].x_pts
        n_pts = len(xs)
        m_hi, m_lo = [-1e12] * n_pts, [1e12] * n_pts
        v_hi, v_lo = [-1e12] * n_pts, [1e12] * n_pts
        for sol in sols:
            mf = sol.member_forces[m.id]
            for k in range(n_pts):
                m_hi[k] = max(m_hi[k], mf.M_pts[k])
                m_lo[k] = min(m_lo[k], mf.M_pts[k])
                v_hi[k] = max(v_hi[k], mf.V_pts[k])
                v_lo[k] = min(v_lo[k], mf.V_pts[k])

        x_all.extend(round(x0 + x, 4) for x in xs)
        m_hi_all.extend(m_hi)
        m_lo_all.extend(m_lo)
        v_hi_all.extend(v_hi)
        v_lo_all.extend(v_lo)

    fig.add_trace(
        go.Scatter(x=x_all, y=m_hi_all, mode="lines", line=dict(color="#DC2626", width=2.2), name="Bao M⁺ (căng dưới)"),
        row=1,
        col=1,
    )
    fig.add_trace(
        go.Scatter(
            x=x_all,
            y=m_lo_all,
            mode="lines",
            fill="tonexty",
            fillcolor="rgba(220, 38, 38, 0.16)",
            line=dict(color="#1D4ED8", width=2.2),
            name="Bao M⁻ (căng trên gối)",
        ),
        row=1,
        col=1,
    )
    fig.add_trace(
        go.Scatter(x=x_all, y=v_hi_all, mode="lines", line=dict(color="#0284C7", width=2.2), name="Bao Q⁺ (kN)"),
        row=2,
        col=1,
    )
    fig.add_trace(
        go.Scatter(
            x=x_all,
            y=v_lo_all,
            mode="lines",
            fill="tonexty",
            fillcolor="rgba(2, 132, 199, 0.16)",
            line=dict(color="#0F766E", width=2.2),
            name="Bao Q⁻ (kN)",
        ),
        row=2,
        col=1,
    )

    for sx in sorted(support_xs):
        fig.add_vline(x=sx, line_dash="dash", line_color="#64748B", line_width=1.2)

    apply_high_contrast_theme(fig, f"Đường bao Nội lực Dầm liên tục — {story_name}", height=540)
    fig.update_yaxes(autorange="reversed", title_text="M (kN·m)", row=1, col=1)
    fig.update_yaxes(title_text="Q (kN)", row=2, col=1)
    fig.update_xaxes(title_text="Chiều dài dọc dầm x (m)", row=2, col=1)
    for ann in fig.layout.annotations:
        ann.font.color = "#0F172A"
        ann.font.size = 12
    return fig


def plot_column_envelope_chart(bundle) -> go.Figure:
    """Vẽ biểu đồ Bao nội lực Cột (N_max, M_max, V_max) theo từng tầng & trục cột."""
    envs = bundle.column_envelopes
    labels = [f"{c.member_id} ({c.story_name})" for c in envs]

    fig = make_subplots(
        rows=1,
        cols=3,
        shared_yaxes=True,
        horizontal_spacing=0.06,
        subplot_titles=("Bao Lực nén N_max (kN)", "Bao Mô men M_max (kN·m)", "Bao Lực cắt V_max (kN)"),
    )

    fig.add_trace(
        go.Bar(
            y=labels,
            x=[c.N_max_kN for c in envs],
            orientation="h",
            marker_color="#15803D",
            text=[f"{c.N_max_kN:.0f}" for c in envs],
            textposition="outside",
        ),
        row=1,
        col=1,
    )
    fig.add_trace(
        go.Bar(
            y=labels,
            x=[c.M_max_kNm for c in envs],
            orientation="h",
            marker_color="#DC2626",
            text=[f"{c.M_max_kNm:.1f}" for c in envs],
            textposition="outside",
        ),
        row=1,
        col=2,
    )
    fig.add_trace(
        go.Bar(
            y=labels,
            x=[c.V_max_kN for c in envs],
            orientation="h",
            marker_color="#1D4ED8",
            text=[f"{c.V_max_kN:.1f}" for c in envs],
            textposition="outside",
        ),
        row=1,
        col=3,
    )

    chart_h = max(380, 32 * len(envs) + 140)
    apply_high_contrast_theme(fig, "Biểu đồ Bao Nội lực Cột toàn khung (7 Tổ hợp TTGH1)", height=chart_h)
    fig.update_layout(showlegend=False)
    for ann in fig.layout.annotations:
        ann.font.color = "#0F172A"
        ann.font.size = 12
    return fig
# --- BỔ SUNG HÀM VẼ MẶT BẰNG & TƯỜNG XÂY CHO TỪNG TẦNG VÀO CUỐI utils/plotting.py ---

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
# --- BỔ SUNG HÀM VẼ LƯỚI TRỤC CHUNG & MẶT BẰNG DẦM-SÀN TỪNG TẦNG (TỐI ƯU GỘP TRACE) ---

def _lines_to_svg_path(xs: List[float | None], ys: List[float | None]) -> str:
    """Chuyển danh sách đoạn thẳng (có dấu ngắt None) thành chuỗi SVG path trên tọa độ dữ liệu Plotly."""
    cmds: List[str] = []
    pen_down = False
    for x, y in zip(xs, ys):
        if x is None or y is None:
            pen_down = False
            continue
        if not pen_down:
            cmds.append(f"M {x:.4f} {y:.4f}")
            pen_down = True
        else:
            cmds.append(f"L {x:.4f} {y:.4f}")
    return " ".join(cmds)


def plot_master_grid_plan(
    info: ProjectInfo,
    height: int = 460,
    dark_bg: bool = False,
) -> go.Figure:
    """Vẽ hệ lưới trục chuẩn & định vị cột dùng chung phong cách AutoCAD (giữ đúng 2 trace siêu nhẹ)."""
    from models.project_model import make_column_axis_id

    x_coords = info.grid.x_coords_m
    y_coords = info.grid.y_coords_m
    max_x, max_y = x_coords[-1], y_coords[-1]
    span_ref = max(max_x, max_y, 3.0)
    pad = span_ref * 0.17

    if dark_bg:
        axis_line_c = "rgba(239, 68, 68, 0.58)"
        bubble_c = "#F87171"
        dim_c = "#94A3B8"
        bay_lbl_c = "#94A3B8"
        col_fill = "#22D3EE"
        col_line = "#ECFEFF"
        outline_c = "#475569"
    else:
        axis_line_c = "rgba(220, 38, 38, 0.50)"
        bubble_c = "#B91C1C"
        dim_c = "#334155"
        bay_lbl_c = "#64748B"
        col_fill = "#0F172A"
        col_line = "#0F172A"
        outline_c = "#94A3B8"

    fig = go.Figure()

    # Đường bao ô lưới mảnh
    fig.add_shape(
        type="rect",
        x0=0.0, y0=0.0, x1=max_x, y1=max_y,
        line=dict(color=outline_c, width=1.1),
        fillcolor="rgba(0,0,0,0)",
        layer="below",
    )

    # Trace 1/2: Đường trục X & Y nét chấm gạch AutoCAD; vòng tròn trục vẽ bằng SVG shape
    gx: List[float | None] = []
    gy: List[float | None] = []
    bx: List[float | None] = []
    by: List[float | None] = []
    r_bub = min(0.36, max(0.22, span_ref * 0.036))
    y_bub_top = max_y + pad * 0.92
    x_bub_left = -pad * 0.92

    for x, label in zip(x_coords, info.grid.x_labels):
        gx.extend([x, x, None])
        gy.extend([-pad * 0.48, y_bub_top - r_bub, None])
        _append_cad_axis_bubble(bx, by, fig, x, y_bub_top, r_bub, label, bubble_c)
    for y, label in zip(y_coords, info.grid.y_labels):
        gx.extend([x_bub_left + r_bub, max_x + pad * 0.48, None])
        gy.extend([y, y, None])
        _append_cad_axis_bubble(bx, by, fig, x_bub_left, y, r_bub, label, bubble_c)

    fig.add_trace(
        go.Scatter(
            x=gx, y=gy, mode="lines",
            line=dict(color=axis_line_c, width=1.15, dash="dashdot"),
            showlegend=False, hoverinfo="skip",
        )
    )
    bub_path = _lines_to_svg_path(bx, by)
    if bub_path:
        fig.add_shape(type="path", path=bub_path, line=dict(color=bubble_c, width=1.25))

    # Nhãn kích thước từng ô lưới (mm)
    for ix, lx in enumerate(info.grid.x_spans_m):
        for iy, ly in enumerate(info.grid.y_spans_m):
            fig.add_annotation(
                x=(x_coords[ix] + x_coords[ix + 1]) / 2.0,
                y=(y_coords[iy] + y_coords[iy + 1]) / 2.0,
                text=f"Ô ({ix},{iy})<br>{int(round(lx * 1000))}×{int(round(ly * 1000))}",
                showarrow=False,
                font=dict(family="Consolas, Arial, sans-serif", size=9.5, color=bay_lbl_c),
            )

    # Cột đúng tỷ lệ tiết diện vẽ bằng rect shape + Trace 2/2 marker tương tác
    story0 = info.stories[0] if info.stories else None
    col_mx, col_my, col_txt = [], [], []
    for x, xl in zip(x_coords, info.grid.x_labels):
        for y, yl in zip(y_coords, info.grid.y_labels):
            ax = make_column_axis_id(xl, yl)
            cb_mm, ch_mm = info.get_column_section_mm(story0, ax) if story0 else (info.preliminary.col_b_mm, info.preliminary.col_h_mm)
            hx = max(0.11, (ch_mm / 1000.0) / 2.0)
            hy = max(0.11, (cb_mm / 1000.0) / 2.0)
            fig.add_shape(
                type="rect",
                x0=x - hx, y0=y - hy, x1=x + hx, y1=y + hy,
                fillcolor=col_fill,
                line=dict(color=col_line, width=1.1),
            )
            col_mx.append(x)
            col_my.append(y)
            col_txt.append(f"Cột {ax} ({cb_mm}×{ch_mm} mm) | ({x:.2f}m, {y:.2f}m)")

    fig.add_trace(
        go.Scatter(
            x=col_mx, y=col_my, mode="markers",
            marker=dict(symbol="square", size=11, color=col_fill, line=dict(color=col_line, width=1.2)),
            name=f"Vị trí cột chung ({len(col_mx)} trục)",
            hovertext=col_txt, hoverinfo="text",
        )
    )

    # Chuỗi kích thước AutoCAD (mm) 2 lớp vẽ bằng 1 SVG path duy nhất (không tăng số trace)
    dim_x: List[float | None] = []
    dim_y: List[float | None] = []
    tick = pad * 0.085
    y_dim1 = -pad * 0.56
    y_dim2 = -pad * 0.98
    for i in range(len(info.grid.x_spans_m)):
        _append_cad_dim_h(dim_x, dim_y, fig, x_coords[i], x_coords[i + 1], y_dim1, -0.10, tick, dim_c, font_size=9.5)
    if len(info.grid.x_spans_m) > 1:
        _append_cad_dim_h(dim_x, dim_y, fig, 0.0, max_x, y_dim2, y_dim1, tick, dim_c, font_size=9.5)

    x_dim1 = max_x + pad * 0.56
    x_dim2 = max_x + pad * 0.98
    for j in range(len(info.grid.y_spans_m)):
        _append_cad_dim_v(dim_x, dim_y, fig, y_coords[j], y_coords[j + 1], x_dim1, max_x + 0.10, tick, dim_c, font_size=9.5)
    if len(info.grid.y_spans_m) > 1:
        _append_cad_dim_v(dim_x, dim_y, fig, 0.0, max_y, x_dim2, x_dim1, tick, dim_c, font_size=9.5)

    dim_path = _lines_to_svg_path(dim_x, dim_y)
    if dim_path:
        fig.add_shape(type="path", path=dim_path, line=dict(color=dim_c, width=0.95))

    title_str = f"Hệ Lưới trục Chuẩn CAD ({int(round(max_x * 1000))} × {int(round(max_y * 1000))} mm = {info.grid.footprint_area_m2} m²)"
    apply_high_contrast_theme(
        fig,
        title_str,
        height=height,
        dark_bg=dark_bg,
        uirevision=f"master-grid-{int(dark_bg)}",
    )
    fig.update_xaxes(range=[-pad * 1.38, max_x + pad * 1.45], visible=False, scaleanchor="y", scaleratio=1)
    fig.update_yaxes(range=[-pad * 1.38, max_y + pad * 1.38], visible=False)
    return fig




def _calc_beam_label_outside(
    x1: float,
    y1: float,
    x2: float,
    y2: float,
    half_w: float,
    max_x: float,
    max_y: float,
    fc: float = 0.0,
    rc: float = 0.0,
    pixel_shift: int = 10,
) -> Tuple[float, float, int, int, int]:
    """
    Tính tọa độ (x, y), dịch chuyển pixel (xshift, yshift) và góc xoay (textangle)
    để nhãn tên dầm luôn nằm hoàn toàn PHÍA NGOÀI mép dầm, không bao giờ đè lên thân dầm.
    """
    mid_x = 0.5 * (x1 + x2)
    mid_y = 0.5 * (y1 + y2)
    dx = x2 - x1
    dy = y2 - y1
    is_vert = abs(dy) > abs(dx)

    if not is_vert:
        # Dầm ngang (phương X)
        if abs(mid_y - max_y) <= 0.08:
            place_above = rc <= 1e-6
        elif abs(mid_y) <= 0.08:
            place_above = fc > 1e-6
        else:
            place_above = True

        if place_above:
            return mid_x, mid_y + half_w, 0, int(pixel_shift), 0
        return mid_x, mid_y - half_w, 0, -int(pixel_shift), 0

    # Dầm dọc (phương Y)
    if abs(mid_x - max_x) <= 0.08:
        return mid_x + half_w, mid_y, int(pixel_shift), 0, -90
    if abs(mid_x) <= 0.08:
        return mid_x - half_w, mid_y, -int(pixel_shift), 0, -90
    return mid_x - half_w, mid_y, -int(pixel_shift), 0, -90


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
    y_min_all = -fc
    y_max_all = max_y + rc
    span_ref = max(max_x, y_max_all - y_min_all, 3.0)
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
    x_bub_left = -pad * 0.88

    for x, label in zip(x_coords, info.grid.x_labels):
        is_hl = (highlight_dir == "Y") and (highlight_axis == label)
        (ax_hl_x if is_hl else ax_norm_x).extend([x, x, None])
        (ax_hl_y if is_hl else ax_norm_y).extend([y_min_all - pad * 0.42, y_bub_top - r_bub, None])
        _append_cad_axis_bubble(bub_x, bub_y, fig, x, y_bub_top, r_bub, label, axis_hl_c if is_hl else bubble_c)
    for y, label in zip(y_coords, info.grid.y_labels):
        is_hl = (highlight_dir == "X") and (highlight_axis == label)
        (ax_hl_x if is_hl else ax_norm_x).extend([x_bub_left + r_bub, max_x + pad * 0.42, None])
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
        fig.add_trace(
            go.Scatter(
                x=bx_list, y=by_list, mode="lines", fill="toself",
                fillcolor=fill_rgba, line=dict(color=line_hex, width=1.45),
                name=btype, hovertext=bt_list, hoverinfo="text",
            )
        )

    # 5. Lớp TƯỜNG XÂY (nếu bật show_walls)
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
        htxt = f"{w.span_name}: Tường {w.thickness_mm}mm (Cửa {int(w.opening_ratio * 100)}%)"
        if w.thickness_mm >= 200:
            w200_x.extend(xs_w + [None])
            w200_y.extend(ys_w + [None])
            w200_t.extend([htxt, htxt, ""])
        else:
            w100_x.extend(xs_w + [None])
            w100_y.extend(ys_w + [None])
            w100_t.extend([htxt, htxt, ""])

    if w200_x:
        fig.add_trace(
            go.Scatter(
                x=w200_x, y=w200_y, mode="lines",
                line=dict(color=wall_200_c, width=3.2, dash="longdash"),
                name="Tường 200mm", hovertext=w200_t, hoverinfo="text",
            )
        )
    if w100_x:
        fig.add_trace(
            go.Scatter(
                x=w100_x, y=w100_y, mode="lines",
                line=dict(color=wall_100_c, width=2.2, dash="longdash"),
                name="Tường 100mm", hovertext=w100_t, hoverinfo="text",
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

# --- BỔ SUNG SƠ ĐỒ SANKEY & MẶT BẰNG TRUYỀN TẢI TRỌNG 2D VÀO CUỐI utils/plotting.py ---

def plot_load_transfer_sankey(
    report,
    load_state: str = "design",
    dark_bg: bool = False,
    height: int = 470,
) -> go.Figure:
    """
    Vẽ sơ đồ dòng truyền tải trọng Sankey toàn công trình:
    Nguồn tải (Tĩnh tải, Hoạt tải) -> Sàn & Ban công -> Hệ Dầm -> Hệ Cột -> Nền móng.
    """
    is_des = load_state == "design"
    flows = report.sankey_flows_des_kN if is_des else report.sankey_flows_std_kN
    state_lbl = "TÍNH TOÁN (TTGH1 - ULS)" if is_des else "TIÊU CHUẨN (TTGH2 - SLS)"

    # Danh sách nút theo thứ tự cột từ trái sang phải
    ordered_nodes: List[str] = []
    for src, dst in flows.keys():
        if src not in ordered_nodes:
            ordered_nodes.append(src)
        if dst not in ordered_nodes:
            ordered_nodes.append(dst)

    node_idx = {name: i for i, name in enumerate(ordered_nodes)}

    # Tính tổng trị số kN đi qua từng nút để gắn trực tiếp lên nhãn
    in_sum = {n: 0.0 for n in ordered_nodes}
    out_sum = {n: 0.0 for n in ordered_nodes}
    for (src, dst), val in flows.items():
        if val > 0:
            out_sum[src] += val
            in_sum[dst] += val

    node_colors_map = {
        "BT bản thân sàn": "#3B82F6",
        "Lớp hoàn thiện sàn": "#6366F1",
        "Hoạt tải sàn & BC": "#F59E0B",
        "Tường xây trên dầm": "#EF4444",
        "Tường ngăn trên sàn": "#F97316",
        "Tải trọng đặc biệt": "#14B8A6",
        "BT bản thân dầm": "#EC4899",
        "BT bản thân cột": "#8B5CF6",
        "Sàn chính & Sân thượng": "#0284C7",
        "Cầu thang bộ": "#A855F7",
        "Ban công": "#D97706",
        "Dầm chính": "#DC2626",
        "Dầm dọc": "#2563EB",
        "Dầm phụ": "#CA8A04",
        "Cột góc": "#059669",
        "Cột biên": "#10B981",
        "Cột giữa": "#047857",
        "Giảm hoạt tải ψ_n (TCVN 2737)": "#64748B",
    }

    labels: List[str] = []
    colors: List[str] = []
    for n in ordered_nodes:
        val_n = max(in_sum[n], out_sum[n])
        labels.append(f"{n}<br>({val_n:,.1f} kN)")
        colors.append(node_colors_map.get(n, "#0F766E"))

    sources, targets, values, link_colors = [], [], [], []
    for (src, dst), val in flows.items():
        if val <= 0.05:
            continue
        sources.append(node_idx[src])
        targets.append(node_idx[dst])
        values.append(round(val, 2))
        link_colors.append("rgba(148, 163, 184, 0.34)" if dark_bg else "rgba(100, 116, 139, 0.28)")

    fig = go.Figure(
        data=[
            go.Sankey(
                arrangement="snap",
                node=dict(
                    pad=16,
                    thickness=20,
                    line=dict(color="#1E293B" if dark_bg else "#FFFFFF", width=1.0),
                    label=labels,
                    color=colors,
                    hovertemplate="<b>%{label}</b><br>Tổng tải: %{value:,.1f} kN<extra></extra>",
                ),
                link=dict(
                    source=sources,
                    target=targets,
                    value=values,
                    color=link_colors,
                    hovertemplate="%{source.label} → %{target.label}<br><b>%{value:,.1f} kN</b><extra></extra>",
                ),
            )
        ]
    )

    tot_kN = report.total_source_des_kN if is_des else report.total_source_std_kN
    title_str = f"Sơ đồ Dòng Truyền Tải trọng toàn công trình — {state_lbl} (Tổng = {tot_kN:,.1f} kN)"
    apply_high_contrast_theme(
        fig,
        title_str,
        height=height,
        dark_bg=dark_bg,
        uirevision=f"sankey-{load_state}-{int(dark_bg)}",
    )
    fig.update_layout(margin=dict(l=16, r=16, t=54, b=20))
    return fig


def _append_cad_dim_h(
    dx_list: List[float | None],
    dy_list: List[float | None],
    fig: go.Figure,
    x0: float,
    x1: float,
    y_dim: float,
    y_ref: float,
    tick: float,
    txt_color: str,
    font_size: float = 10.0,
) -> None:
    """Thêm 1 đoạn đường kích thước AutoCAD nằm ngang (đơn vị mm) với gạch chéo 45°."""
    if abs(x1 - x0) <= 1e-4:
        return
    ext_over = tick * 0.95 if y_dim >= y_ref else -tick * 0.95
    s = tick * 0.52
    dx_list.extend(
        [
            x0, x0, None,
            x1, x1, None,
            x0 - tick * 0.55, x1 + tick * 0.55, None,
            x0 - s, x0 + s, None,
            x1 - s, x1 + s, None,
        ]
    )
    dy_list.extend(
        [
            y_ref, y_dim + ext_over, None,
            y_ref, y_dim + ext_over, None,
            y_dim, y_dim, None,
            y_dim - s, y_dim + s, None,
            y_dim - s, y_dim + s, None,
        ]
    )
    lbl_y = y_dim + (tick * 1.15 if y_dim >= y_ref else -tick * 1.15)
    fig.add_annotation(
        x=0.5 * (x0 + x1),
        y=lbl_y,
        text=f"{int(round(abs(x1 - x0) * 1000))}",
        showarrow=False,
        font=dict(family="Consolas, Arial, sans-serif", size=font_size, color=txt_color),
    )



def _append_cad_dim_v(
    dx_list: List[float | None],
    dy_list: List[float | None],
    fig: go.Figure,
    y0: float,
    y1: float,
    x_dim: float,
    x_ref: float,
    tick: float,
    txt_color: str,
    font_size: float = 10.0,
) -> None:
    """Thêm 1 đoạn đường kích thước AutoCAD thẳng đứng (đơn vị mm) với gạch chéo 45°."""
    if abs(y1 - y0) <= 1e-4:
        return
    ext_over = tick * 0.95 if x_dim >= x_ref else -tick * 0.95
    s = tick * 0.52
    dx_list.extend(
        [
            x_ref, x_dim + ext_over, None,
            x_ref, x_dim + ext_over, None,
            x_dim, x_dim, None,
            x_dim - s, x_dim + s, None,
            x_dim - s, x_dim + s, None,
        ]
    )
    dy_list.extend(
        [
            y0, y0, None,
            y1, y1, None,
            y0 - tick * 0.55, y1 + tick * 0.55, None,
            y0 - s, y0 + s, None,
            y1 - s, y1 + s, None,
        ]
    )
    lbl_x = x_dim + (tick * 1.25 if x_dim >= x_ref else -tick * 1.25)
    fig.add_annotation(
        x=lbl_x,
        y=0.5 * (y0 + y1),
        text=f"{int(round(abs(y1 - y0) * 1000))}",
        textangle=-90,
        showarrow=False,
        font=dict(family="Consolas, Arial, sans-serif", size=font_size, color=txt_color),
    )



def _append_cad_axis_bubble(
    bx_list: List[float | None],
    by_list: List[float | None],
    fig: go.Figure,
    cx: float,
    cy: float,
    radius: float,
    label: str,
    txt_color: str,
) -> None:
    """Vẽ ký hiệu trục CAD hình tròn kèm gạch tâm dấu cộng (+) vào danh sách tọa độ gộp."""
    angles = np.linspace(0.0, 2.0 * np.pi, 25)
    bx_list.extend([cx + radius * float(np.cos(a)) for a in angles] + [None])
    by_list.extend([cy + radius * float(np.sin(a)) for a in angles] + [None])
    ext = radius * 1.38
    bx_list.extend([cx - ext, cx + ext, None, cx, cx, None])
    by_list.extend([cy, cy, None, cy - ext, cy + ext, None])
    fig.add_annotation(
        x=cx,
        y=cy,
        text=f"<b>{label}</b>",
        showarrow=False,
        font=dict(family="Times New Roman, Georgia, serif", size=10.5, color=txt_color),
    )


def plot_load_transfer_plan(
    info: ProjectInfo,
    report,
    story_index: int = 0,
    view_mode: str = "slab_to_beam",
    load_state: str = "design",
    dark_bg: bool = False,
    height: int = 560,
    show_load_values: bool = False,
) -> go.Figure:
    """
    Vẽ mặt bằng truyền tải trọng 2D của 1 tầng (gộp <= 9 trace siêu nhẹ, hỗ trợ nền Trắng CAD / Đen CAD):
    - view_mode="slab_to_beam": Thể hiện đúng chuẩn TCVN 5574:2018 cho cả 5 sơ đồ:
      1 phương (r>2 hoặc 2 cạnh đối), 2 phương 45° (r<=2), 3 cạnh, 2 cạnh kề và Công xôn 1 cạnh,
      kèm mũi tên chỉ hướng truyền tải, nhãn 1P/2P/Công xôn + tỷ số r, ô Trống chữ X nét đứt, dim mm & trục tròn.
    - view_mode="tributary_to_col": Vẽ vùng diện tích truyền tải quanh từng nút cột kèm ΔN tầng & N cộng dồn.
    """
    if not info.stories:
        return plot_master_grid_plan(info, height=height, dark_bg=dark_bg)

    from core.analysis.load_transfer import (
        build_bay_subpanels,
        classify_and_split_panel,
        ensure_layouts_preserving_walls,
    )
    from models.project_model import make_column_axis_id, make_slab_panel_id

    ensure_layouts_preserving_walls(info)
    st_idx = max(0, min(story_index, len(info.stories) - 1))
    story = info.stories[st_idx]
    is_des = load_state == "design"
    x_coords = info.grid.x_coords_m
    y_coords = info.grid.y_coords_m
    max_x, max_y = x_coords[-1], y_coords[-1]
    fc = max(0.0, float(story.front_cantilever_m))
    rc = max(0.0, float(story.rear_cantilever_m))
    y_min_all = -fc
    y_max_all = max_y + rc
    span_ref = max(max_x, y_max_all - y_min_all, 3.0)
    pad = span_ref * 0.17

    fig = go.Figure()

    if view_mode == "slab_to_beam":
        ink_c = "#E2E8F0" if dark_bg else "#0F172A"
        beam_line_c = "#FACC15" if dark_bg else "#1E3A8A"
        beam_txt_c = "#FEF08A" if dark_bg else "#1E3A8A"
        hatch_c = "rgba(148, 163, 184, 0.30)" if dark_bg else "rgba(100, 116, 139, 0.34)"
        arrow_c = "#38BDF8" if dark_bg else "#0284C7"
        dim_c = "#94A3B8" if dark_bg else "#334155"
        void_c = "#94A3B8" if dark_bg else "#475569"
        axis_c = "rgba(148, 163, 184, 0.28)" if dark_bg else "#CBD5E1"
        beam_fill = "rgba(250, 204, 21, 0.12)" if dark_bg else "rgba(30, 58, 138, 0.08)"
        col_fill = "#74C0FC" if dark_bg else "#0F172A"
        col_line_c = "#E7F5FF" if dark_bg else "#0F172A"
        lbl_bg = "rgba(11, 17, 32, 0.88)" if dark_bg else "rgba(255, 255, 255, 0.92)"

        active_beams = [b for b in story.beams if b.active]
        active_edge_ids = {b.beam_id for b in active_beams}
        beam_hw_map = {
            b.beam_id: min(0.15, max(0.085, (b.b_mm / 1000.0) / 2.0))
            for b in active_beams
        }
        beam_by_id = {b.beam_id: b for b in report.beam_items if b.story_index == st_idx}

        # 1. Đường trục mảnh (nét chấm gạch bên dưới dầm)
        gx, gy = [], []
        for x in x_coords:
            gx.extend([x, x, None])
            gy.extend([y_min_all - pad * 0.18, y_max_all + pad * 0.18, None])
        for y in y_coords:
            gx.extend([-pad * 0.18, max_x + pad * 0.18, None])
            gy.extend([y, y, None])
        fig.add_trace(
            go.Scatter(
                x=gx,
                y=gy,
                mode="lines",
                line=dict(color=axis_c, width=0.85, dash="dashdot"),
                showlegend=False,
                hoverinfo="skip",
            )
        )

        # 2. Gạch sọc phân tải, đường phân giác 45° / sống giữa, mũi tên hướng truyền & ô Trống
        hatch_x: List[float | None] = []
        hatch_y: List[float | None] = []
        diag_x: List[float | None] = []
        diag_y: List[float | None] = []
        arr_x: List[float | None] = []
        arr_y: List[float | None] = []
        void_x: List[float | None] = []
        void_y: List[float | None] = []
        dim_x: List[float | None] = []
        dim_y: List[float | None] = []

        hatch_step = max(0.24, min(0.36, span_ref / 34.0))
        tick_sz = pad * 0.082
        ah = max(0.11, min(0.18, span_ref * 0.015))

        def _add_rect_border(lx_arr, ly_arr, ax0, ay0, ax1, ay1) -> None:
            lx_arr.extend([ax0, ax1, ax1, ax0, ax0, None])
            ly_arr.extend([ay0, ay0, ay1, ay1, ay0, None])

        def _add_dir_arrow(x_s: float, y_s: float, x_e: float, y_e: float) -> None:
            """Vẽ 1 mũi tên chỉ hướng truyền tải từ (x_s, y_s) hướng về dầm tại (x_e, y_e)."""
            dx_a, dy_a = x_e - x_s, y_e - y_s
            l_a = float(np.hypot(dx_a, dy_a))
            if l_a <= 0.16:
                return
            ux, uy = dx_a / l_a, dy_a / l_a
            px, py = -uy, ux
            head_l = min(ah, l_a * 0.42)
            head_w = head_l * 0.55
            arr_x.extend([x_s, x_e, None, x_e - ux * head_l + px * head_w, x_e, x_e - ux * head_l - px * head_w, None])
            arr_y.extend([y_s, y_e, None, y_e - uy * head_l + py * head_w, y_e, y_e - uy * head_l - py * head_w, None])

        def _draw_subpanel_transfer(
            sx0: float,
            sy0: float,
            sx1: float,
            sy1: float,
            bot_id: str,
            top_id: str,
            left_id: str,
            right_id: str,
        ) -> Tuple[str, float]:
            """Vẽ phân vùng & mũi tên hướng truyền tải chuẩn TCVN; trả về (nhãn chế độ ngắn, tỷ số r)."""
            bot_ok = bot_id in active_edge_ids
            top_ok = top_id in active_edge_ids
            left_ok = left_id in active_edge_ids
            right_ok = right_id in active_edge_ids

            lx_s = max(0.01, sx1 - sx0)
            ly_s = max(0.01, sy1 - sy0)
            r_val = round(max(lx_s, ly_s) / max(min(lx_s, ly_s), 1e-6), 2)
            sp_mode, a_bot, a_top, a_left, a_right = classify_and_split_panel(
                lx_s, ly_s, bot_ok=bot_ok, top_ok=top_ok, left_ok=left_ok, right_ok=right_ok
            )

            ix0 = sx0 + (beam_hw_map.get(left_id, 0.0) if left_ok else 0.0)
            ix1 = sx1 - (beam_hw_map.get(right_id, 0.0) if right_ok else 0.0)
            iy0 = sy0 + (beam_hw_map.get(bot_id, 0.0) if bot_ok else 0.0)
            iy1 = sy1 - (beam_hw_map.get(top_id, 0.0) if top_ok else 0.0)
            w_in = ix1 - ix0
            h_in = iy1 - iy0
            if w_in <= 0.08 or h_in <= 0.08:
                return "2P", r_val

            cx, cy = 0.5 * (ix0 + ix1), 0.5 * (iy0 + iy1)

            # 1) CÔNG XÔN 1 CẠNH (100% tải truyền 1 chiều thẳng về dầm đỡ duy nhất)
            if sp_mode == "Công xôn (1 cạnh)":
                if a_bot > 0 or a_top > 0:
                    x_cur = ix0 + hatch_step
                    while x_cur < ix1 - 0.04:
                        hatch_x.extend([x_cur, x_cur, None])
                        hatch_y.extend([iy0, iy1, None])
                        x_cur += hatch_step
                    for f_pos in (0.28, 0.72):
                        ax_p = ix0 + f_pos * w_in
                        if a_bot > 0:
                            _add_dir_arrow(ax_p, iy1 - 0.14 * h_in, ax_p, iy0 + 0.06)
                        else:
                            _add_dir_arrow(ax_p, iy0 + 0.14 * h_in, ax_p, iy1 - 0.06)
                else:
                    y_cur = iy0 + hatch_step
                    while y_cur < iy1 - 0.04:
                        hatch_x.extend([ix0, ix1, None])
                        hatch_y.extend([y_cur, y_cur, None])
                        y_cur += hatch_step
                    for f_pos in (0.28, 0.72):
                        ay_p = iy0 + f_pos * h_in
                        if a_left > 0:
                            _add_dir_arrow(ix1 - 0.14 * w_in, ay_p, ix0 + 0.06, ay_p)
                        else:
                            _add_dir_arrow(ix0 + 0.14 * w_in, ay_p, ix1 - 0.06, ay_p)
                return "Công xôn", r_val

            # 2) SÀN 1 PHƯƠNG (r > 2 hoặc chỉ có 2 dầm đối diện đỡ)
            if sp_mode == "1 phương":
                if a_bot > 0 and a_top > 0:
                    # Truyền theo phương Y về 2 dầm phương X (trên & dưới)
                    diag_x.extend([ix0, ix1, None])
                    diag_y.extend([cy, cy, None])
                    x_cur = ix0 + hatch_step
                    while x_cur < ix1 - 0.04:
                        hatch_x.extend([x_cur, x_cur, None])
                        hatch_y.extend([iy0, iy1, None])
                        x_cur += hatch_step
                    for f_pos in (0.25, 0.75):
                        ax_p = ix0 + f_pos * w_in
                        _add_dir_arrow(ax_p, cy - 0.06, ax_p, iy0 + 0.06)
                        _add_dir_arrow(ax_p, cy + 0.06, ax_p, iy1 - 0.06)
                else:
                    # Truyền theo phương X về 2 dầm phương Y (trái & phải)
                    diag_x.extend([cx, cx, None])
                    diag_y.extend([iy0, iy1, None])
                    y_cur = iy0 + hatch_step
                    while y_cur < iy1 - 0.04:
                        hatch_x.extend([ix0, ix1, None])
                        hatch_y.extend([y_cur, y_cur, None])
                        y_cur += hatch_step
                    for f_pos in (0.25, 0.75):
                        ay_p = iy0 + f_pos * h_in
                        _add_dir_arrow(cx - 0.06, ay_p, ix0 + 0.06, ay_p)
                        _add_dir_arrow(cx + 0.06, ay_p, ix1 - 0.06, ay_p)
                return "1P", r_val

            # 3) SÀN 2 PHƯƠNG — 3 CẠNH ĐỠ (1 cạnh tự do)
            if sp_mode == "2 phương (3 cạnh)":
                if (not top_ok) or (not bot_ok):
                    is_top_free = not top_ok
                    y_supp = iy0 if is_top_free else iy1
                    y_free = iy1 if is_top_free else iy0
                    sgn = 1.0 if is_top_free else -1.0
                    h_tri = min(0.5 * w_in, h_in)
                    y_meet = y_supp + sgn * h_tri
                    if h_in >= 0.5 * w_in:
                        diag_x.extend([ix0, cx, None, ix1, cx, None, cx, cx, None])
                        diag_y.extend([y_supp, y_meet, None, y_supp, y_meet, None, y_meet, y_free, None])
                    else:
                        diag_x.extend([ix0, ix0 + h_in, None, ix1, ix1 - h_in, None])
                        diag_y.extend([y_supp, y_free, None, y_supp, y_free, None])
                    # Sọc đứng cho cạnh đỡ ngang
                    x_cur = ix0 + hatch_step
                    while x_cur < ix1 - 0.04:
                        lim = min(x_cur - ix0, ix1 - x_cur, h_in)
                        if lim > 0.04:
                            hatch_x.extend([x_cur, x_cur, None])
                            hatch_y.extend([y_supp, y_supp + sgn * lim, None])
                        x_cur += hatch_step
                    # Sọc ngang cho 2 cạnh đỡ đứng
                    y_cur = iy0 + hatch_step
                    while y_cur < iy1 - 0.04:
                        dy_s = abs(y_cur - y_supp)
                        lim = min(dy_s, 0.5 * w_in)
                        if lim > 0.04:
                            hatch_x.extend([ix0, ix0 + lim, None, ix1 - lim, ix1, None])
                            hatch_y.extend([y_cur, y_cur, None, y_cur, y_cur, None])
                        y_cur += hatch_step
                    _add_dir_arrow(cx, y_supp + sgn * min(0.32 * h_in, 0.30 * w_in), cx, y_supp + sgn * 0.06)
                    _add_dir_arrow(ix0 + 0.30 * w_in, cy, ix0 + 0.06, cy)
                    _add_dir_arrow(ix1 - 0.30 * w_in, cy, ix1 - 0.06, cy)
                else:
                    is_right_free = not right_ok
                    x_supp = ix0 if is_right_free else ix1
                    x_free = ix1 if is_right_free else ix0
                    sgn = 1.0 if is_right_free else -1.0
                    w_tri = min(0.5 * h_in, w_in)
                    x_meet = x_supp + sgn * w_tri
                    if w_in >= 0.5 * h_in:
                        diag_x.extend([x_supp, x_meet, None, x_supp, x_meet, None, x_meet, x_free, None])
                        diag_y.extend([iy0, cy, None, iy1, cy, None, cy, cy, None])
                    else:
                        diag_x.extend([x_supp, x_free, None, x_supp, x_free, None])
                        diag_y.extend([iy0, iy0 + w_in, None, iy1, iy1 - w_in, None])
                    y_cur = iy0 + hatch_step
                    while y_cur < iy1 - 0.04:
                        lim = min(y_cur - iy0, iy1 - y_cur, w_in)
                        if lim > 0.04:
                            hatch_x.extend([x_supp, x_supp + sgn * lim, None])
                            hatch_y.extend([y_cur, y_cur, None])
                        y_cur += hatch_step
                    x_cur = ix0 + hatch_step
                    while x_cur < ix1 - 0.04:
                        dx_s = abs(x_cur - x_supp)
                        lim = min(dx_s, 0.5 * h_in)
                        if lim > 0.04:
                            hatch_x.extend([x_cur, x_cur, None, x_cur, x_cur, None])
                            hatch_y.extend([iy0, iy0 + lim, None, iy1 - lim, iy1, None])
                        x_cur += hatch_step
                    _add_dir_arrow(x_supp + sgn * min(0.32 * w_in, 0.30 * h_in), cy, x_supp + sgn * 0.06, cy)
                    _add_dir_arrow(cx, iy0 + 0.30 * h_in, cx, iy0 + 0.06)
                    _add_dir_arrow(cx, iy1 - 0.30 * h_in, cx, iy1 - 0.06)
                return "2P-3c", r_val

            # 4) SÀN 2 PHƯƠNG — 2 CẠNH KỀ ĐỠ
            if sp_mode == "2 phương (2 cạnh kề)":
                x_c = ix0 if left_ok else ix1
                y_c = iy0 if bot_ok else iy1
                sx_d = 1.0 if left_ok else -1.0
                sy_d = 1.0 if bot_ok else -1.0
                d_min = min(w_in, h_in)
                diag_x.extend([x_c, x_c + sx_d * d_min, None])
                diag_y.extend([y_c, y_c + sy_d * d_min, None])
                _add_dir_arrow(cx, y_c + sy_d * 0.28 * h_in, cx, y_c + sy_d * 0.06)
                _add_dir_arrow(x_c + sx_d * 0.28 * w_in, cy, x_c + sx_d * 0.06, cy)
                return "2P-2c", r_val

            # 5) SÀN 2 PHƯƠNG ĐỦ 4 CẠNH (r <= 2.0): phân vùng 45° + gạch sọc + 4 mũi tên hướng về 4 dầm
            if w_in >= h_in:
                half = 0.5 * h_in
                xa = ix0 + half
                xb = ix1 - half
                diag_x.extend([ix0, xa, None, ix0, xa, None, ix1, xb, None, ix1, xb, None])
                diag_y.extend([iy0, cy, None, iy1, cy, None, iy0, cy, None, iy1, cy, None])
                if xb > xa + 1e-4:
                    diag_x.extend([xa, xb, None])
                    diag_y.extend([cy, cy, None])

                x_cur = ix0 + hatch_step
                while x_cur < ix1 - 0.04:
                    lim = min(x_cur - ix0, ix1 - x_cur, half)
                    if lim > 0.04:
                        hatch_x.extend([x_cur, x_cur, None, x_cur, x_cur, None])
                        hatch_y.extend([iy0, iy0 + lim, None, iy1 - lim, iy1, None])
                    x_cur += hatch_step

                y_cur = iy0 + hatch_step
                while y_cur < iy1 - 0.04:
                    d_e = min(y_cur - iy0, iy1 - y_cur)
                    if d_e > 0.04:
                        hatch_x.extend([ix0, ix0 + d_e, None, ix1 - d_e, ix1, None])
                        hatch_y.extend([y_cur, y_cur, None, y_cur, y_cur, None])
                    y_cur += hatch_step

                _add_dir_arrow(cx, iy0 + 0.34 * h_in, cx, iy0 + 0.14 * h_in)
                _add_dir_arrow(cx, iy1 - 0.34 * h_in, cx, iy1 - 0.10 * h_in)
                _add_dir_arrow(ix0 + 0.32 * half * 2.0, cy, ix0 + 0.08 * w_in, cy)
                _add_dir_arrow(ix1 - 0.32 * half * 2.0, cy, ix1 - 0.08 * w_in, cy)
            else:
                half = 0.5 * w_in
                ya = iy0 + half
                yb = iy1 - half
                diag_x.extend([ix0, cx, None, ix1, cx, None, ix0, cx, None, ix1, cx, None])
                diag_y.extend([iy0, ya, None, iy0, ya, None, iy1, yb, None, iy1, yb, None])
                if yb > ya + 1e-4:
                    diag_x.extend([cx, cx, None])
                    diag_y.extend([ya, yb, None])

                y_cur = iy0 + hatch_step
                while y_cur < iy1 - 0.04:
                    lim = min(y_cur - iy0, iy1 - y_cur, half)
                    if lim > 0.04:
                        hatch_x.extend([ix0, ix0 + lim, None, ix1 - lim, ix1, None])
                        hatch_y.extend([y_cur, y_cur, None, y_cur, y_cur, None])
                    y_cur += hatch_step

                x_cur = ix0 + hatch_step
                while x_cur < ix1 - 0.04:
                    d_e = min(x_cur - ix0, ix1 - x_cur)
                    if d_e > 0.04:
                        hatch_x.extend([x_cur, x_cur, None, x_cur, x_cur, None])
                        hatch_y.extend([iy0, iy0 + d_e, None, iy1 - d_e, iy1, None])
                    x_cur += hatch_step

                _add_dir_arrow(ix0 + 0.34 * w_in, cy, ix0 + 0.10 * w_in, cy)
                _add_dir_arrow(ix1 - 0.34 * w_in, cy, ix1 - 0.10 * w_in, cy)
                _add_dir_arrow(cx, iy0 + 0.34 * half * 2.0, cx, iy0 + 0.14 * h_in)
                _add_dir_arrow(cx, iy1 - 0.34 * half * 2.0, cx, iy1 - 0.10 * h_in)

            return "2P", r_val

        slab_by_bay = {
            s.bay_key: s
            for s in report.slab_items
            if s.story_index == st_idx and s.sub_type != "Cầu thang" and not s.bay_key.startswith("BC-")
        }
        stair_by_bay = {
            s.bay_key: s
            for s in report.slab_items
            if s.story_index == st_idx and s.sub_type == "Cầu thang"
        }
        stair_cad_x: List[float | None] = []
        stair_cad_y: List[float | None] = []

        main_cnt = 0
        roof_cnt = 0
        for ix, lx in enumerate(info.grid.x_spans_m):
            for iy, ly in enumerate(info.grid.y_spans_m):
                x0, x1 = x_coords[ix], x_coords[ix + 1]
                y0, y1 = y_coords[iy], y_coords[iy + 1]
                bay_key = f"{ix}-{iy}"
                mode = info.get_bay_mode(story, ix, iy)
                sw_rect = info.get_stairwell_rect_in_bay(st_idx, ix, iy)
                b_bot = f"BX-{info.grid.y_labels[iy]}-{ix}"
                b_top = f"BX-{info.grid.y_labels[iy + 1]}-{ix}"
                b_left = f"BY-{info.grid.x_labels[ix]}-{iy}"
                b_right = f"BY-{info.grid.x_labels[ix + 1]}-{iy}"

                if mode == "Trống" and sw_rect is None:
                    vx0 = x0 + beam_hw_map.get(b_left, 0.0)
                    vx1 = x1 - beam_hw_map.get(b_right, 0.0)
                    vy0 = y0 + beam_hw_map.get(b_bot, 0.0)
                    vy1 = y1 - beam_hw_map.get(b_top, 0.0)
                    if vx1 > vx0 + 0.05 and vy1 > vy0 + 0.05:
                        void_x.extend([vx0, vx1, None, vx0, vx1, None])
                        void_y.extend([vy0, vy1, None, vy1, vy0, None])
                    continue

                full_stair = False
                if sw_rect is not None:
                    sx0, sy0, sx1, sy1 = sw_rect
                    sw_a = max(0.0, (sx1 - sx0) * (sy1 - sy0))
                    full_stair = (mode == "Cầu thang") or (sw_a >= 0.95 * lx * ly)
                    _append_stairwell_tread_lines(stair_cad_x, stair_cad_y, sx0, sy0, sx1, sy1, info.stairwell.span_direction, getattr(info.stairwell, "stair_type_code", "2_ve_chu_U"))
                    cx_st, cy_st = 0.5 * (sx0 + sx1), 0.5 * (sy0 + sy1)
                    sw_dir = str(info.stairwell.span_direction or "Y").upper()
                    sw_tc = str(getattr(info.stairwell, "stair_type_code", "2_ve_chu_U") or "2_ve_chu_U")
                    sw_tag = _stair_short_tag(sw_tc)
                    if sw_tc in ("2_ve_chu_L", "3_ve_chu_U"):
                        _add_dir_arrow(cx_st, cy_st - 0.06, cx_st, sy0 + 0.12)
                        _add_dir_arrow(cx_st, cy_st + 0.06, cx_st, sy1 - 0.12)
                        _add_dir_arrow(cx_st - 0.06, cy_st, sx0 + 0.12, cy_st)
                        _add_dir_arrow(cx_st + 0.06, cy_st, sx1 - 0.12, cy_st)
                        st_mode_txt = f"{sw_tag} (2P biên)"
                    elif sw_dir == "Y":
                        _add_dir_arrow(cx_st, cy_st - 0.06, cx_st, sy0 + 0.12)
                        _add_dir_arrow(cx_st, cy_st + 0.06, cx_st, sy1 - 0.12)
                        st_mode_txt = f"{sw_tag} (1P dọc Y)"
                    else:
                        _add_dir_arrow(cx_st - 0.06, cy_st, sx0 + 0.12, cy_st)
                        _add_dir_arrow(cx_st + 0.06, cy_st, sx1 - 0.12, cy_st)
                        st_mode_txt = f"{sw_tag} (1P dọc X)"
                    st_it = stair_by_bay.get(bay_key)
                    st_q = ((st_it.gd_kN_m2 + st_it.qd_kN_m2) if is_des else (st_it.gk_kN_m2 + st_it.qk_kN_m2)) if st_it else 0.0
                    st_lbl = f"<b>THANG</b><br>{st_mode_txt}<br>{st_q:.1f} kN/m²" if (show_load_values and st_q > 0) else f"<b>THANG</b><br>{st_mode_txt}"
                    fig.add_annotation(
                        x=cx_st, y=cy_st, text=st_lbl, showarrow=False,
                        bgcolor=lbl_bg, bordercolor="#A855F7", borderwidth=1.0, borderpad=2.5,
                        font=dict(family="Consolas, Segoe UI, sans-serif", size=8.8, color="#E9D5FF" if dark_bg else "#6B21A8"),
                    )

                if full_stair or mode == "Trống":
                    continue

                if mode == "Sân thượng":
                    roof_cnt += 1
                    base_tag = make_slab_panel_id(mode, roof_cnt)
                else:
                    main_cnt += 1
                    base_tag = make_slab_panel_id(mode, main_cnt)

                s_item = slab_by_bay.get(bay_key)
                subpanels = build_bay_subpanels(info, story, ix, iy)
                q_m2 = (
                    ((s_item.gd_kN_m2 + s_item.qd_kN_m2) if is_des else (s_item.gk_kN_m2 + s_item.qk_kN_m2))
                    if s_item is not None
                    else 0.0
                )

                for sp_i, sp in enumerate(subpanels):
                    mode_tag, r_sp = _draw_subpanel_transfer(
                        sp["x0"], sp["y0"], sp["x1"], sp["y1"],
                        sp["bot_id"], sp["top_id"], sp["left_id"], sp["right_id"],
                    )
                    sp_lbl = base_tag if len(subpanels) == 1 else f"{base_tag}.{sp_i + 1}"
                    mode_line = f"{mode_tag} (r={r_sp:.2f})" if mode_tag in ("1P", "2P") else mode_tag
                    txt_slab = (
                        f"<b>{sp_lbl}</b><br>{mode_line}<br>{q_m2:.1f} kN/m²"
                        if (show_load_values and q_m2 > 0)
                        else f"<b>{sp_lbl}</b><br>{mode_line}"
                    )
                    lx_p, ly_p = _label_center_avoiding_stairwell(sp["x0"], sp["y0"], sp["x1"], sp["y1"], sw_rect)
                    fig.add_annotation(
                        x=lx_p, y=ly_p, text=txt_slab, showarrow=False,
                        bgcolor=lbl_bg,
                        bordercolor=arrow_c if mode_tag == "1P" else ("rgba(148,163,184,0.35)" if dark_bg else "#CBD5E1"),
                        borderwidth=1.0 if mode_tag == "1P" else 0.7,
                        borderpad=3,
                        font=dict(family="Consolas, Segoe UI, sans-serif", size=9.6, color=ink_c),
                    )

                if len(subpanels) > 1:
                    uniq_xs = sorted({round(sp["x0"], 4) for sp in subpanels} | {round(sp["x1"], 4) for sp in subpanels})
                    uniq_ys = sorted({round(sp["y0"], 4) for sp in subpanels} | {round(sp["y1"], 4) for sp in subpanels})
                    if len(uniq_xs) > 2:
                        y_sub_dim = y0 - pad * 0.24 if iy == 0 else y1 - 0.22
                        for k_i in range(len(uniq_xs) - 1):
                            _append_cad_dim_h(dim_x, dim_y, fig, uniq_xs[k_i], uniq_xs[k_i + 1], y_sub_dim, y0 if iy == 0 else y1, tick_sz * 0.75, dim_c, font_size=9.0)
                    if len(uniq_ys) > 2:
                        x_sub_dim = x1 - 0.28
                        for k_j in range(len(uniq_ys) - 1):
                            _append_cad_dim_v(dim_x, dim_y, fig, uniq_ys[k_j], uniq_ys[k_j + 1], x_sub_dim, x1 - 0.12, tick_sz * 0.75, dim_c, font_size=9.0)

        if stair_cad_x:
            fig.add_trace(
                go.Scatter(
                    x=stair_cad_x, y=stair_cad_y, mode="lines",
                    line=dict(color="#C084FC" if dark_bg else "#7E22CE", width=1.25),
                    name="Ô Cầu thang bộ", hoverinfo="skip",
                )
            )

        # 3. Ban công mặt tiền & mặt hậu — Công xôn 100% truyền về 1 dầm biên (không kẻ đường chia giữa)
        bc_defs = []
        if fc > 0:
            bc_defs.append(("BC-Truoc", -fc, 0.0, 0, True))
        if rc > 0:
            bc_defs.append(("BC-Sau", max_y, max_y + rc, len(info.grid.y_labels) - 1, False))

        for bc_tag, y_s, y_e, y_lbl_i, is_front in bc_defs:
            y_lbl_e = info.grid.y_labels[y_lbl_i]
            edge_hw = max((beam_hw_map.get(f"BX-{y_lbl_e}-{ix}", 0.0) for ix in range(len(info.grid.x_spans_m))), default=0.09)
            in_y0 = y_s + 0.05 if is_front else y_s + edge_hw
            in_y1 = y_e - edge_hw if is_front else y_e - 0.05
            _add_rect_border(diag_x, diag_y, 0.0, y_s, max_x, y_e)
            if in_y1 > in_y0 + 0.05:
                x_cur = 0.08 + hatch_step
                while x_cur < max_x - 0.06:
                    hatch_x.extend([x_cur, x_cur, None])
                    hatch_y.extend([in_y0, in_y1, None])
                    x_cur += hatch_step
                for f_pos in (0.22, 0.78):
                    ax_bc = f_pos * max_x
                    if is_front:
                        _add_dir_arrow(ax_bc, in_y0 + 0.06, ax_bc, in_y1 - 0.03)
                    else:
                        _add_dir_arrow(ax_bc, in_y1 - 0.06, ax_bc, in_y0 + 0.03)
            fig.add_annotation(
                x=0.5 * max_x,
                y=0.5 * (y_s + y_e),
                text=f"<b>{bc_tag}</b> (Công xôn)",
                showarrow=False,
                bgcolor=lbl_bg,
                borderpad=2,
                font=dict(family="Times New Roman, Georgia, serif", size=9.6, color=ink_c),
            )

        if hatch_x:
            fig.add_trace(
                go.Scatter(
                    x=hatch_x,
                    y=hatch_y,
                    mode="lines",
                    line=dict(color=hatch_c, width=0.9),
                    name="Hướng gạch truyền tải (Sàn → Dầm)",
                    hoverinfo="skip",
                )
            )
        if diag_x:
            fig.add_trace(
                go.Scatter(
                    x=diag_x,
                    y=diag_y,
                    mode="lines",
                    line=dict(color=ink_c, width=1.3),
                    name="Đường phân vùng 45° / 1 phương",
                    hoverinfo="skip",
                )
            )
        if arr_x:
            fig.add_trace(
                go.Scatter(
                    x=arr_x,
                    y=arr_y,
                    mode="lines",
                    line=dict(color=arrow_c, width=1.75),
                    name="Mũi tên hướng truyền tải (1P / 2P / CX)",
                    hoverinfo="skip",
                )
            )
        if void_x:
            fig.add_trace(
                go.Scatter(
                    x=void_x,
                    y=void_y,
                    mode="lines",
                    line=dict(color=void_c, width=1.15, dash="dash"),
                    name="Ô trống / Thông tầng",
                    hoverinfo="skip",
                )
            )

        # 4. Hệ Dầm 2 nét (gộp toàn bộ DC + DD + DP đang bật vào 1 trace) & đặt nhãn không chồng chữ
        bm_px: List[float | None] = []
        bm_py: List[float | None] = []
        bm_ht: List[str] = []

        for bm in active_beams:
            dx, dy = bm.x2_m - bm.x1_m, bm.y2_m - bm.y1_m
            L = float(np.hypot(dx, dy))
            if L <= 1e-4:
                continue
            hw = beam_hw_map[bm.beam_id]
            nx_u, ny_u = -dy / L, dx / L
            px = [
                bm.x1_m + nx_u * hw,
                bm.x2_m + nx_u * hw,
                bm.x2_m - nx_u * hw,
                bm.x1_m - nx_u * hw,
                bm.x1_m + nx_u * hw,
            ]
            py = [
                bm.y1_m + ny_u * hw,
                bm.y2_m + ny_u * hw,
                bm.y2_m - ny_u * hw,
                bm.y1_m - ny_u * hw,
                bm.y1_m + ny_u * hw,
            ]
            b_it = beam_by_id.get(bm.beam_id)
            if b_it is not None:
                w_val = b_it.total_line_des_kN_m if is_des else b_it.total_line_std_kN_m
                p_tot = b_it.total_des_kN if is_des else b_it.total_std_kN
                htxt = f"<b>{b_it.full_id}</b> ({b_it.b_mm}×{b_it.h_mm})<br>q = {w_val:.2f} kN/m | Tổng = {p_tot:.1f} kN"
            else:
                w_val = 0.0
                htxt = f"<b>{bm.label}</b> ({bm.b_mm}×{bm.h_mm})"

            bm_px.extend(px + [None])
            bm_py.extend(py + [None])
            bm_ht.extend([htxt] * 5 + [""])

            lx_pos, ly_pos, xs_px, ys_px, txt_angle = _calc_beam_label_outside(
                bm.x1_m, bm.y1_m, bm.x2_m, bm.y2_m, hw, max_x, max_y, fc=fc, rc=rc, pixel_shift=12
            )
            bm_txt = f"{bm.label} ({w_val:.1f})" if (show_load_values and w_val > 0) else bm.label
            fig.add_annotation(
                x=lx_pos,
                y=ly_pos,
                xshift=xs_px,
                yshift=ys_px,
                text=bm_txt,
                textangle=txt_angle,
                showarrow=False,
                bgcolor="rgba(0,0,0,0)" if abs(bm.x2_m - bm.x1_m) < abs(bm.y2_m - bm.y1_m) else lbl_bg,
                borderpad=1.0,
                font=dict(family="Consolas, Segoe UI, sans-serif", size=9.0, color=beam_txt_c),
            )

        if bm_px:
            fig.add_trace(
                go.Scatter(
                    x=bm_px,
                    y=bm_py,
                    mode="lines",
                    fill="toself",
                    fillcolor=beam_fill,
                    line=dict(color=beam_line_c, width=1.85),
                    name="Hệ Dầm (DC / DD / DP)",
                    hovertext=bm_ht,
                    hoverinfo="text",
                    hoveron="fills+points",
                )
            )

        # 5. Cột tô đặc đúng tiết diện từng trục (1 trace đa giác + 1 trace hover)
        col_px: List[float | None] = []
        col_py: List[float | None] = []
        col_mx: List[float] = []
        col_my: List[float] = []
        col_ht: List[str] = []
        col_by_ax_all = {c.axis_id: c for c in report.column_story_items if c.story_index == st_idx}

        for x, xl in zip(x_coords, info.grid.x_labels):
            for y, yl in zip(y_coords, info.grid.y_labels):
                ax = make_column_axis_id(xl, yl)
                cb_mm, ch_mm = info.get_column_section_mm(story, ax)
                hx = max(0.125, (ch_mm / 1000.0) / 2.0)
                hy = max(0.125, (cb_mm / 1000.0) / 2.0)
                _add_rect_border(col_px, col_py, x - hx, y - hy, x + hx, y + hy)
                col_mx.append(x)
                col_my.append(y)
                c_it = col_by_ax_all.get(ax)
                if c_it:
                    col_ht.append(
                        f"<b>{c_it.col_full_id}</b> ({cb_mm}×{ch_mm} mm, {c_it.position_type})<br>"
                        f"N_tc = {c_it.cum_std_kN:.1f} kN | N_tt = {c_it.cum_des_kN:.1f} kN"
                    )
                else:
                    col_ht.append(f"<b>Cột {ax}</b> ({cb_mm}×{ch_mm} mm)")

        if col_px:
            fig.add_trace(
                go.Scatter(
                    x=col_px,
                    y=col_py,
                    mode="lines",
                    fill="toself",
                    fillcolor=col_fill,
                    line=dict(color=col_line_c, width=1.2),
                    name="Cột BTCT",
                    hoverinfo="skip",
                )
            )
            fig.add_trace(
                go.Scatter(
                    x=col_mx,
                    y=col_my,
                    mode="markers",
                    marker=dict(size=10, color="rgba(0,0,0,0)"),
                    showlegend=False,
                    hovertext=col_ht,
                    hoverinfo="text",
                )
            )

        # 6. Chuỗi đường kích thước CAD (mm) & Ký hiệu trục tròn có gạch tâm (đẩy thoáng khỏi nhãn dầm biên)
        y_dim_top = y_max_all + pad * 0.62
        for i in range(len(info.grid.x_spans_m)):
            _append_cad_dim_h(dim_x, dim_y, fig, x_coords[i], x_coords[i + 1], y_dim_top, y_max_all + 0.14, tick_sz, dim_c)

        x_dim_left = -pad * 0.68
        if fc > 0:
            _append_cad_dim_v(dim_x, dim_y, fig, -fc, 0.0, x_dim_left, -0.10, tick_sz, dim_c)
        for j in range(len(info.grid.y_spans_m)):
            _append_cad_dim_v(dim_x, dim_y, fig, y_coords[j], y_coords[j + 1], x_dim_left, -0.10, tick_sz, dim_c)
        if rc > 0:
            _append_cad_dim_v(dim_x, dim_y, fig, max_y, max_y + rc, x_dim_left, -0.10, tick_sz, dim_c)

        x_dim_right = max_x + pad * 0.66
        for j in range(len(info.grid.y_spans_m)):
            _append_cad_dim_v(dim_x, dim_y, fig, y_coords[j], y_coords[j + 1], x_dim_right, max_x + 0.10, tick_sz, dim_c)

        r_bub = min(0.36, max(0.22, span_ref * 0.034))
        y_bub_bot = y_min_all - pad * 0.84
        for x, xl in zip(x_coords, info.grid.x_labels):
            _append_cad_axis_bubble(dim_x, dim_y, fig, x, y_bub_bot, r_bub, xl, dim_c)

        x_bub_right = max_x + pad * 1.16
        for y, yl in zip(y_coords, info.grid.y_labels):
            _append_cad_axis_bubble(dim_x, dim_y, fig, x_bub_right, y, r_bub, yl, dim_c)

        if dim_x:
            fig.add_trace(
                go.Scatter(
                    x=dim_x,
                    y=dim_y,
                    mode="lines",
                    line=dict(color=dim_c, width=0.95),
                    showlegend=False,
                    hoverinfo="skip",
                )
            )

        from models.project_model import get_story_slab_level_name
        slab_lvl = get_story_slab_level_name(info.stories, st_idx)
        st_tag_lbl = "TTGH1 - ULS" if is_des else "TTGH2 - SLS"
        title_str = f"Mặt bằng Truyền tải 2D — {slab_lvl} ({st_tag_lbl})"
        apply_high_contrast_theme(
            fig,
            title_str,
            height=height,
            dark_bg=dark_bg,
            uirevision=f"lt-plan-cad-s{st_idx}-{max_x:.2f}x{max_y:.2f}-{load_state}-{int(dark_bg)}-{int(show_load_values)}",
        )
        fig.update_layout(
            title=dict(text=title_str, x=0.015, xanchor="left", y=0.97, font=dict(size=13.5)),
            margin=dict(l=12, r=12, t=54, b=16),
            hovermode="closest",
            hoverdistance=32,
        )
        if not dark_bg:
            fig.update_layout(plot_bgcolor="#FFFFFF")
        fig.update_xaxes(range=[-pad * 1.15, max_x + pad * 1.56], visible=False, scaleanchor="y", scaleratio=1)
        fig.update_yaxes(range=[y_min_all - pad * 1.24, y_max_all + pad * 1.06], visible=False)
        return fig

    # =========================================================================
    # CHẾ ĐỘ 2: DIỆN TÍCH TRUYỀN TẢI & LỰC DỌC CỘNG DỒN VỀ TỪNG CỘT
    # =========================================================================
    axis_c = "#475569" if dark_bg else "#94A3B8"
    axis_bg = "#2563EB" if dark_bg else "#1D4ED8"
    col_fill = "#F8FAFC" if dark_bg else "#0F172A"
    col_line = "#0F172A" if dark_bg else "#FFFFFF"
    dim_bg = "#1E293B" if dark_bg else "#FFFFFF"
    dim_txt = "#F8FAFC" if dark_bg else "#0F172A"
    dim_border = "#64748B" if dark_bg else "#94A3B8"

    gx, gy = [], []
    for x, label in zip(x_coords, info.grid.x_labels):
        gx.extend([x, x, None])
        gy.extend([y_min_all - pad * 0.4, y_max_all + pad * 0.4, None])
        fig.add_annotation(
            x=x,
            y=y_max_all + pad * 0.68,
            text=f"<b>{label}</b>",
            showarrow=False,
            bgcolor=axis_bg,
            bordercolor="#60A5FA" if dark_bg else "#1E40AF",
            borderwidth=1.8,
            borderpad=3,
            font=dict(size=11, color="#FFFFFF"),
        )
    for y, label in zip(y_coords, info.grid.y_labels):
        gx.extend([-pad * 0.4, max_x + pad * 0.4, None])
        gy.extend([y, y, None])
        fig.add_annotation(
            x=-pad * 0.72,
            y=y,
            text=f"<b>{label}</b>",
            showarrow=False,
            bgcolor=axis_bg,
            bordercolor="#60A5FA" if dark_bg else "#1E40AF",
            borderwidth=1.8,
            borderpad=3,
            font=dict(size=11, color="#FFFFFF"),
        )
    fig.add_trace(
        go.Scatter(
            x=gx,
            y=gy,
            mode="lines",
            line=dict(color=axis_c, width=1.1, dash="dashdot"),
            showlegend=False,
            hoverinfo="skip",
        )
    )

    col_by_ax = {c.axis_id: c for c in report.column_story_items if c.story_index == st_idx}
    pos_colors = (
        {
            "Cột góc": ("rgba(245, 158, 11, 0.25)", "#FBBF24"),
            "Cột biên": ("rgba(16, 185, 129, 0.25)", "#34D399"),
            "Cột giữa": ("rgba(239, 68, 68, 0.28)", "#F87171"),
        }
        if dark_bg
        else {
            "Cột góc": ("rgba(254, 243, 199, 0.78)", "#D97706"),
            "Cột biên": ("rgba(209, 250, 229, 0.78)", "#059669"),
            "Cột giữa": ("rgba(254, 226, 226, 0.80)", "#DC2626"),
        }
    )
    nx, ny = len(x_coords), len(y_coords)
    for ix, xl in enumerate(info.grid.x_labels):
        x_l = x_coords[ix] - (info.grid.x_spans_m[ix - 1] / 2.0 if ix > 0 else 0.0)
        x_r = x_coords[ix] + (info.grid.x_spans_m[ix] / 2.0 if ix < nx - 1 else 0.0)
        for iy, yl in enumerate(info.grid.y_labels):
            y_b = y_coords[iy] - (info.grid.y_spans_m[iy - 1] / 2.0 if iy > 0 else fc)
            y_t = y_coords[iy] + (info.grid.y_spans_m[iy] / 2.0 if iy < ny - 1 else rc)
            ax = f"{xl}-{yl}"
            c_it = col_by_ax.get(ax)
            if c_it is None:
                continue
            fill_c, brd_c = pos_colors.get(c_it.position_type, pos_colors["Cột biên"])
            fig.add_shape(
                type="rect",
                x0=x_l, y0=y_b, x1=x_r, y1=y_t,
                fillcolor=fill_c,
                line=dict(color=brd_c, width=1.6, dash="dot"),
                layer="below",
            )
            n_cum = c_it.cum_des_kN if is_des else c_it.cum_std_kN
            n_del = c_it.delta_des_kN if is_des else c_it.delta_std_kN
            fig.add_annotation(
                x=(x_l + x_r) / 2.0,
                y=(y_b + y_t) / 2.0,
                text=f"<b>{ax}</b><br>A={c_it.trib_area_story_m2:.1f}m²<br>ΔN={n_del:.0f} | N={n_cum:.0f}kN",
                showarrow=False,
                bgcolor="rgba(15, 23, 42, 0.86)" if dark_bg else "rgba(255, 255, 255, 0.90)",
                bordercolor=brd_c,
                borderwidth=1.0,
                font=dict(size=8.8, color="#F8FAFC" if dark_bg else "#0F172A"),
            )

    col_x, col_y, col_txt = [], [], []
    for x, xl in zip(x_coords, info.grid.x_labels):
        for y, yl in zip(y_coords, info.grid.y_labels):
            ax = f"{xl}-{yl}"
            c_it = col_by_ax.get(ax)
            col_x.append(x)
            col_y.append(y)
            if c_it:
                col_txt.append(
                    f"{c_it.col_full_id} ({c_it.position_type})<br>"
                    f"N_tc = {c_it.cum_std_kN:.1f} kN | N_tt = {c_it.cum_des_kN:.1f} kN"
                )
            else:
                col_txt.append(f"Cột {ax}")
    fig.add_trace(
        go.Scatter(
            x=col_x,
            y=col_y,
            mode="markers",
            marker=dict(symbol="square", size=11, color=col_fill, line=dict(color=col_line, width=1.5)),
            name="Cột",
            hovertext=col_txt,
            hoverinfo="text",
        )
    )

    for i, span in enumerate(info.grid.x_spans_m):
        fig.add_annotation(
            x=(x_coords[i] + x_coords[i + 1]) / 2.0,
            y=y_min_all - pad * 0.68,
            text=f"<b>{span:.2f} m</b>",
            showarrow=False,
            bgcolor=dim_bg,
            bordercolor=dim_border,
            borderwidth=1,
            borderpad=2.5,
            font=dict(size=10.5, color=dim_txt),
        )
    for i, span in enumerate(info.grid.y_spans_m):
        fig.add_annotation(
            x=max_x + pad * 0.78,
            y=(y_coords[i] + y_coords[i + 1]) / 2.0,
            text=f"<b>{span:.2f} m</b>",
            showarrow=False,
            bgcolor=dim_bg,
            bordercolor=dim_border,
            borderwidth=1,
            borderpad=2.5,
            font=dict(size=10.5, color=dim_txt),
        )

    from models.project_model import get_story_slab_level_name
    slab_lvl = get_story_slab_level_name(info.stories, st_idx)
    st_tag_lbl = "TTGH1 - ULS" if is_des else "TTGH2 - SLS"
    title_str = f"Diện truyền tải & Lực dọc về Cột — {slab_lvl} ({st_tag_lbl})"
    apply_high_contrast_theme(
        fig,
        title_str,
        height=height,
        dark_bg=dark_bg,
        uirevision=f"lt-plan-s{st_idx}-{max_x:.2f}x{max_y:.2f}-{view_mode}-{load_state}-{int(dark_bg)}",
    )
    fig.update_layout(
        title=dict(text=title_str, x=0.015, xanchor="left", y=0.97, font=dict(size=13.5)),
        margin=dict(l=12, r=12, t=54, b=16),
        hovermode="closest",
        hoverdistance=32,
    )
    fig.update_xaxes(range=[-pad * 1.35, max_x + pad * 1.55], visible=False, scaleanchor="y", scaleratio=1)
    fig.update_yaxes(range=[y_min_all - pad * 1.25, y_max_all + pad * 1.25], visible=False)
    return fig


def plot_load_transfer_elevation(
    info: ProjectInfo,
    report,
    direction: str = "X",
    axis_index: int = 0,
    load_state: str = "design",
    dark_bg: bool = False,
    height: int = 600,
) -> go.Figure:
    """
    Vẽ Sơ đồ Truyền tải trọng trên Mặt đứng Khung 2D (Phương X hoặc Phương Y):
    - Thể hiện rõ luồng tải từ Mái → các Tầng → Dầm (q kN/m) → Cột (cộng dồn N tăng dần xuống chân)
      → Cổ móng / Đà kiềng / Giằng móng → Móng (N_móng & mũi tên phản lực nền/cọc).
    - Hỗ trợ đầy đủ ULS (TTGH1) / SLS (TTGH2), nền Đen CAD / Nền Trắng và hover thông số chi tiết.
    """
    from models.project_model import get_story_slab_level_name, make_column_axis_id

    if not info.stories:
        return go.Figure()

    is_des = load_state == "design"
    cut_dir = "Y" if str(direction).upper() == "Y" else "X"
    if cut_dir == "X":
        axis_idx = max(0, min(int(axis_index), len(info.grid.y_labels) - 1))
        axis_label = info.grid.y_labels[axis_idx]
        s_coords = list(info.grid.x_coords_m)
        s_labels = list(info.grid.x_labels)
        col_axes = [make_column_axis_id(xl, axis_label) for xl in s_labels]
        beam_prefix = f"BX-{axis_label}-"
    else:
        axis_idx = max(0, min(int(axis_index), len(info.grid.x_labels) - 1))
        axis_label = info.grid.x_labels[axis_idx]
        s_coords = list(info.grid.y_coords_m)
        s_labels = list(info.grid.y_labels)
        col_axes = [make_column_axis_id(axis_label, yl) for yl in s_labels]
        beam_prefix = f"BY-{axis_label}-"

    s_min, s_max = min(s_coords), max(s_coords)
    span_total = max(s_max - s_min, 3.5)
    n_st = len(info.stories)

    neck_h = max(0.0, float(getattr(info.soil, "foundation_neck_height_m", 0.0) or 0.0))
    z_levels = [0.0]
    for st_obj in info.stories:
        z_levels.append(round(z_levels[-1] + float(st_obj.height_m), 3))
    z_top_max = z_levels[-1]
    z_fnd_top = -neck_h
    is_pile = "cọc" in str(getattr(info.soil, "foundation_type", "")).lower()
    fnd_hm = 0.65 if is_pile else 0.48
    z_fnd_bot = z_fnd_top - fnd_hm
    z_lowest = z_fnd_bot - (1.05 if is_pile else 0.72)

    max_fc = max((float(getattr(s, "front_cantilever_m", 0.0) or 0.0) for s in info.stories), default=0.0) if cut_dir == "Y" else 0.0
    max_rc = max((float(getattr(s, "rear_cantilever_m", 0.0) or 0.0) for s in info.stories), default=0.0) if cut_dir == "Y" else 0.0

    # Bảng màu CAD tương phản cao
    if dark_bg:
        grid_c = "rgba(148, 163, 184, 0.28)"
        dim_c = "#94A3B8"
        beam_c = "#FACC15"
        beam_fill = "rgba(250, 204, 21, 0.18)"
        col_c = "#74C0FC"
        col_fill = "rgba(77, 171, 247, 0.16)"
        udl_c = "#38BDF8"
        flow_c = "#34D399"
        fnd_c = "#F8FAFC"
        fnd_fill = "rgba(248, 249, 250, 0.12)"
        react_c = "#FB7185"
        dk_c = "#FFA94D"
        gm_c = "#2DD4BF"
        lbl_bg = "rgba(11, 17, 32, 0.90)"
        txt_main = "#F1F5F9"
    else:
        grid_c = "#CBD5E1"
        dim_c = "#475569"
        beam_c = "#B45309"
        beam_fill = "rgba(217, 119, 6, 0.14)"
        col_c = "#1D4ED8"
        col_fill = "rgba(37, 99, 235, 0.10)"
        udl_c = "#0284C7"
        flow_c = "#059669"
        fnd_c = "#0F172A"
        fnd_fill = "rgba(15, 23, 42, 0.08)"
        react_c = "#DC2626"
        dk_c = "#D97706"
        gm_c = "#0D9488"
        lbl_bg = "rgba(255, 255, 255, 0.92)"
        txt_main = "#0F172A"

    fig = go.Figure()

    # Bản đồ tra cứu nhanh số liệu truyền tải
    beam_map: Dict[Tuple[int, int], Any] = {}
    for b_it in report.beam_items:
        if b_it.beam_id.startswith(beam_prefix):
            try:
                sp_i = int(b_it.beam_id.rsplit("-", 1)[-1])
                beam_map[(int(b_it.story_index), sp_i)] = b_it
            except ValueError:
                pass

    col_map: Dict[Tuple[int, str], Any] = {
        (int(c.story_index), str(c.axis_id)): c for c in report.column_story_items
    }
    fnd_by_ax: Dict[str, Any] = {}
    for f_it in report.foundation_items:
        parts = [x.strip() for x in str(getattr(f_it, "axes_included", "")).replace(";", ",").split(",") if x.strip()]
        for p_ax in parts:
            fnd_by_ax[p_ax] = f_it

    # 1. Đường trục đứng + Bong bóng trục + Dim nhịp phía trên
    z_dim = z_top_max + 1.05
    z_bub = z_dim + 0.65
    gx: List[Optional[float]] = []
    gy: List[Optional[float]] = []
    for sv in s_coords:
        gx.extend([sv, sv, None])
        gy.extend([z_lowest + 0.15, z_bub - 0.25, None])
    fig.add_trace(
        go.Scatter(
            x=gx, y=gy, mode="lines",
            line=dict(color=grid_c, width=0.95, dash="dashdot"),
            showlegend=False, hoverinfo="skip",
        )
    )
    fig.add_trace(
        go.Scatter(
            x=s_coords,
            y=[z_bub] * len(s_coords),
            mode="markers+text",
            text=s_labels,
            textposition="middle center",
            textfont=dict(color="#E7F5FF" if dark_bg else "#0F172A", size=11, family="Consolas, monospace"),
            marker=dict(
                size=24,
                color="#141B24" if dark_bg else "#FFFFFF",
                line=dict(color="#74C0FC" if dark_bg else "#1D4ED8", width=1.5),
            ),
            showlegend=False, hoverinfo="skip",
        )
    )
    # Dim nhịp ngang phía trên
    tick = max(0.08, min(0.14, span_total * 0.014))
    dx_l: List[Optional[float]] = [s_min, s_max, None]
    dy_l: List[Optional[float]] = [z_dim, z_dim, None]
    for sv in s_coords:
        dx_l.extend([sv - tick, sv + tick, None])
        dy_l.extend([z_dim - tick, z_dim + tick, None])
    fig.add_trace(
        go.Scatter(
            x=dx_l, y=dy_l, mode="lines",
            line=dict(color=dim_c, width=1.0),
            showlegend=False, hoverinfo="skip",
        )
    )
    for i in range(len(s_coords) - 1):
        sp_mm = int(round((s_coords[i + 1] - s_coords[i]) * 1000))
        fig.add_annotation(
            x=0.5 * (s_coords[i] + s_coords[i + 1]),
            y=z_dim,
            yanchor="bottom",
            yshift=4,
            text=f"{sp_mm}",
            showarrow=False,
            font=dict(size=9.5, color=dim_c, family="Consolas, monospace"),
        )

    # Đường cao trình nền ±0.000
    x_l_ext = s_min - max_fc - max(1.15, span_total * 0.14)
    x_r_ext = s_max + max_rc + max(1.55, span_total * 0.18)
    fig.add_trace(
        go.Scatter(
            x=[x_l_ext, x_r_ext], y=[0.0, 0.0], mode="lines",
            line=dict(color="rgba(255,169,77,0.55)" if dark_bg else "rgba(217,119,6,0.55)", width=1.2, dash="longdash"),
            showlegend=False, hoverinfo="skip",
        )
    )

    # 2. Vẽ thân Cột + Cổ cột + Dầm tầng + Đà kiềng/Giằng móng (gộp batch)
    col_px: List[Optional[float]] = []
    col_py: List[Optional[float]] = []
    beam_px: List[Optional[float]] = []
    beam_py: List[Optional[float]] = []
    udl_x: List[Optional[float]] = []
    udl_y: List[Optional[float]] = []
    fnd_px: List[Optional[float]] = []
    fnd_py: List[Optional[float]] = []
    react_x: List[Optional[float]] = []
    react_y: List[Optional[float]] = []
    hover_x: List[float] = []
    hover_y: List[float] = []
    hover_t: List[str] = []

    all_w_vals = [
        (b.total_line_des_kN_m if is_des else b.total_line_std_kN_m)
        for b in beam_map.values()
    ]
    max_w = max(all_w_vals + [1.0])

    all_n_vals = [
        (c.cum_des_kN if is_des else c.cum_std_kN)
        for (_, ax), c in col_map.items()
        if ax in col_axes
    ]
    max_n = max(all_n_vals + [1.0])

    col_vis_hw = max(0.11, min(0.18, span_total * 0.017))
    ah_w = max(0.06, min(0.11, span_total * 0.011))
    ah_h = 0.14

    # 2a. Khung Dầm từng tầng + Khối mũi tên tải phân bố (Sàn + Tường + BT dầm → Dầm)
    for st_idx, st_obj in enumerate(info.stories):
        z_fl = z_levels[st_idx + 1]
        slab_lvl = get_story_slab_level_name(info.stories, st_idx)
        for sp_i in range(len(s_coords) - 1):
            b_it = beam_map.get((st_idx, sp_i))
            x0b, x1b = s_coords[sp_i], s_coords[sp_i + 1]
            bh_m = (float(b_it.h_mm) / 1000.0) if b_it else 0.35
            bh_vis = max(0.24, min(0.55, bh_m))
            beam_px.extend([x0b, x1b, x1b, x0b, x0b, None])
            beam_py.extend([z_fl - bh_vis, z_fl - bh_vis, z_fl, z_fl, z_fl - bh_vis, None])

            if b_it is not None:
                w_val = float(b_it.total_line_des_kN_m if is_des else b_it.total_line_std_kN_m)
                p_tot = float(b_it.total_des_kN if is_des else b_it.total_std_kN)
                if w_val > 0.05:
                    blk_h = min(0.78, max(0.28, (w_val / max_w) * 0.72))
                    xa = x0b + col_vis_hw + 0.08
                    xb = x1b - col_vis_hw - 0.08
                    if xb > xa + 0.25:
                        y_top_u = z_fl + blk_h
                        udl_x.extend([xa, xb, None, xa, xb, None])
                        udl_y.extend([y_top_u, y_top_u, None, z_fl + 0.02, z_fl + 0.02, None])
                        n_arr = max(4, min(7, int(round((xb - xa) / 0.75)) + 1))
                        for xf in np.linspace(xa, xb, n_arr):
                            xf = float(xf)
                            udl_x.extend([xf, xf, None, xf - ah_w * 0.7, xf, xf + ah_w * 0.7, None])
                            udl_y.extend([y_top_u, z_fl + 0.03, None, z_fl + 0.03 + min(ah_h * 0.7, blk_h * 0.4), z_fl + 0.03, z_fl + 0.03 + min(ah_h * 0.7, blk_h * 0.4), None])
                        fig.add_annotation(
                            x=0.5 * (xa + xb),
                            y=y_top_u,
                            yanchor="bottom",
                            yshift=2,
                            text=f"<b>{w_val:.1f} kN/m</b>",
                            showarrow=False,
                            bgcolor=lbl_bg,
                            borderpad=1.5,
                            font=dict(size=8.8, color=udl_c, family="Consolas, monospace"),
                        )
                g_s = b_it.g_slab_des_kN_m if is_des else b_it.g_slab_std_kN_m
                q_s = b_it.q_slab_des_kN_m if is_des else b_it.q_slab_std_kN_m
                g_w = b_it.g_wall_des_kN_m if is_des else b_it.g_wall_std_kN_m
                g_b = b_it.g_self_des_kN_m if is_des else b_it.g_self_std_kN_m
                hover_x.append(0.5 * (x0b + x1b))
                hover_y.append(z_fl - 0.5 * bh_vis)
                hover_t.append(
                    f"<b>➖ {b_it.full_id}</b> ({b_it.b_mm}×{b_it.h_mm} mm | {slab_lvl})<br>"
                    f"Tổng tải phân bố: <b>q = {w_val:.2f} kN/m</b> (P = {p_tot:.1f} kN)<br>"
                    f"• Từ sàn: g={g_s:.2f}, q={q_s:.2f} kN/m<br>"
                    f"• Tường xây: {g_w:.2f} | BT dầm: {g_b:.2f} kN/m"
                )

        # Ban công công xôn trên mặt đứng phương Y
        if cut_dir == "Y":
            fc_s = float(getattr(st_obj, "front_cantilever_m", 0.0) or 0.0)
            rc_s = float(getattr(st_obj, "rear_cantilever_m", 0.0) or 0.0)
            if fc_s > 0.05:
                beam_px.extend([s_min - fc_s, s_min, s_min, s_min - fc_s, s_min - fc_s, None])
                beam_py.extend([z_fl - 0.16, z_fl - 0.16, z_fl, z_fl, z_fl - 0.16, None])
                for xf in np.linspace(s_min - fc_s + 0.1, s_min - 0.15, 3):
                    xf = float(xf)
                    udl_x.extend([xf, xf, None, xf - ah_w * 0.6, xf, xf + ah_w * 0.6, None])
                    udl_y.extend([z_fl + 0.35, z_fl + 0.03, None, z_fl + 0.13, z_fl + 0.03, z_fl + 0.13, None])
            if rc_s > 0.05:
                beam_px.extend([s_max, s_max + rc_s, s_max + rc_s, s_max, s_max, None])
                beam_py.extend([z_fl - 0.16, z_fl - 0.16, z_fl, z_fl, z_fl - 0.16, None])
                for xf in np.linspace(s_max + 0.15, s_max + rc_s - 0.1, 3):
                    xf = float(xf)
                    udl_x.extend([xf, xf, None, xf - ah_w * 0.6, xf, xf + ah_w * 0.6, None])
                    udl_y.extend([z_fl + 0.35, z_fl + 0.03, None, z_fl + 0.13, z_fl + 0.03, z_fl + 0.13, None])

    # 2b. Đà kiềng (±0.000) & Giằng móng (-H_cổ)
    if neck_h > 0.05:
        fig.add_trace(
            go.Scatter(
                x=[s_min, s_max, None, s_min, s_max],
                y=[-0.16, -0.16, None, z_fnd_top - 0.16, z_fnd_top - 0.16],
                mode="lines",
                line=dict(color=dk_c, width=3.0, dash="dash"),
                name="Đà kiềng (±0.000) & Giằng móng",
                hoverinfo="skip",
            )
        )

    # 2c. Thân Cột & Mũi tên dòng lực dọc cộng dồn từ Mái xuống Chân cột
    flow_traces_by_bucket: Dict[int, Tuple[List[Optional[float]], List[Optional[float]]]] = {
        1: ([], []), 2: ([], []), 3: ([], [])
    }
    for col_i, (sv, ax_id) in enumerate(zip(s_coords, col_axes)):
        # Cổ cột
        if neck_h > 0.05:
            col_px.extend([sv - col_vis_hw, sv + col_vis_hw, sv + col_vis_hw, sv - col_vis_hw, sv - col_vis_hw, None])
            col_py.extend([z_fnd_top, z_fnd_top, 0.0, 0.0, z_fnd_top, None])

        for st_idx in range(n_st):
            z0 = z_levels[st_idx]
            z1 = z_levels[st_idx + 1]
            col_px.extend([sv - col_vis_hw, sv + col_vis_hw, sv + col_vis_hw, sv - col_vis_hw, sv - col_vis_hw, None])
            col_py.extend([z0, z0, z1, z1, z0, None])

            c_it = col_map.get((st_idx, ax_id))
            if c_it is not None:
                n_cum = float(c_it.cum_des_kN if is_des else c_it.cum_std_kN)
                n_del = float(c_it.delta_des_kN if is_des else c_it.delta_std_kN)
                ratio = n_cum / max_n
                bucket = 3 if ratio >= 0.67 else (2 if ratio >= 0.34 else 1)
                fx_b, fy_b = flow_traces_by_bucket[bucket]
                y_arr_top = z1 - 0.42
                y_arr_bot = z0 + 0.22
                if y_arr_top > y_arr_bot + 0.35:
                    fx_b.extend([sv, sv, None, sv - ah_w, sv, sv + ah_w, None])
                    fy_b.extend([y_arr_top, y_arr_bot, None, y_arr_bot + ah_h, y_arr_bot, y_arr_bot + ah_h, None])

                # Nhãn lực dọc cộng dồn gọn bên cạnh thân cột
                side_sgn = -1 if (col_i == 0 and len(s_coords) > 1) else 1
                fig.add_annotation(
                    x=sv + side_sgn * (col_vis_hw + 0.06),
                    y=0.5 * (z0 + z1),
                    xanchor="right" if side_sgn < 0 else "left",
                    yanchor="middle",
                    text=f"<b>{n_cum:,.0f}</b> kN",
                    showarrow=False,
                    bgcolor=lbl_bg,
                    bordercolor=flow_c,
                    borderwidth=0.7,
                    borderpad=1.8,
                    font=dict(size=8.6, color=flow_c, family="Consolas, monospace"),
                )
                hover_x.append(sv)
                hover_y.append(0.5 * (z0 + z1))
                hover_t.append(
                    f"<b>🏛️ {c_it.col_full_id}</b> ({c_it.b_mm}×{c_it.h_mm} mm • {c_it.position_type})<br>"
                    f"Lực dọc cộng dồn: <b>N = {n_cum:,.1f} kN</b><br>"
                    f"Nhận thêm tầng này: <b>ΔN = {n_del:,.1f} kN</b> (ψ_n = {c_it.psi_n})<br>"
                    f"• Từ dầm TT: {(c_it.from_beams_dead_des_kN if is_des else c_it.from_beams_dead_std_kN):.1f} kN | "
                    f"HT: {(c_it.from_beams_live_des_kN if is_des else c_it.from_beams_live_std_kN):.1f} kN<br>"
                    f"• BT bản thân cột: {(c_it.col_self_des_kN if is_des else c_it.col_self_std_kN):.1f} kN"
                )

        # 2d. Móng / Đài cọc & Mũi tên phản lực nền/cọc
        fw_vis = min(1.35, max(0.85, (min(np.diff(s_coords)) if len(s_coords) > 1 else 4.0) * 0.34))
        if is_pile:
            fnd_px.extend([sv - fw_vis / 2.0, sv + fw_vis / 2.0, sv + fw_vis / 2.0, sv - fw_vis / 2.0, sv - fw_vis / 2.0, None])
            fnd_py.extend([z_fnd_bot, z_fnd_bot, z_fnd_top, z_fnd_top, z_fnd_bot, None])
            for p_off in (-fw_vis * 0.28, fw_vis * 0.28):
                pw = 0.14
                fnd_px.extend([sv + p_off - pw / 2.0, sv + p_off + pw / 2.0, sv + p_off + pw / 2.0, sv + p_off - pw / 2.0, sv + p_off - pw / 2.0, None])
                fnd_py.extend([z_fnd_bot - 0.55, z_fnd_bot - 0.55, z_fnd_bot, z_fnd_bot, z_fnd_bot - 0.55, None])
                react_x.extend([sv + p_off, sv + p_off, None, sv + p_off - ah_w * 0.7, sv + p_off, sv + p_off + ah_w * 0.7, None])
                react_y.extend([z_fnd_bot - 0.90, z_fnd_bot - 0.57, None, z_fnd_bot - 0.67, z_fnd_bot - 0.57, z_fnd_bot - 0.67, None])
        else:
            h_step = fnd_hm * 0.45
            fnd_px.extend([
                sv - fw_vis / 2.0, sv + fw_vis / 2.0, sv + fw_vis / 2.0,
                sv + col_vis_hw + 0.05, sv - col_vis_hw - 0.05,
                sv - fw_vis / 2.0, sv - fw_vis / 2.0, None,
            ])
            fnd_py.extend([
                z_fnd_bot, z_fnd_bot, z_fnd_bot + h_step,
                z_fnd_top, z_fnd_top,
                z_fnd_bot + h_step, z_fnd_bot, None,
            ])
            for rx_off in (-fw_vis * 0.30, 0.0, fw_vis * 0.30):
                rxp = sv + rx_off
                react_x.extend([rxp, rxp, None, rxp - ah_w * 0.65, rxp, rxp + ah_w * 0.65, None])
                react_y.extend([z_fnd_bot - 0.42, z_fnd_bot - 0.04, None, z_fnd_bot - 0.14, z_fnd_bot - 0.04, z_fnd_bot - 0.14, None])

        f_it = fnd_by_ax.get(ax_id)
        c_t1 = col_map.get((0, ax_id))
        if f_it is not None:
            n_fnd = float(f_it.N_design_total_kN if is_des else f_it.N_std_total_kN)
            f_tag = f_it.foundation_id
            f_hover = (
                f"<b>⚓ Móng {f_tag}</b> (Trục {ax_id} • {f_it.foundation_type})<br>"
                f"Tổng tải xuống móng: <b>N = {n_fnd:,.1f} kN</b> ({f_it.share_pct:.1f}% toàn nhà)<br>"
                f"• Tĩnh tải tc: {f_it.N_dead_std_kN:,.1f} kN | Hoạt tải tc: {f_it.N_live_std_kN:,.1f} kN"
            )
        elif c_t1 is not None:
            n_fnd = float(c_t1.cum_des_kN if is_des else c_t1.cum_std_kN)
            f_tag = f"M-{ax_id}"
            f_hover = f"<b>⚓ Móng {f_tag}</b> (Trục {ax_id})<br>N chân cột T1 = <b>{n_fnd:,.1f} kN</b>"
        else:
            n_fnd = 0.0
            f_tag = f"M-{ax_id}"
            f_hover = f"Móng {f_tag}"

        hover_x.append(sv)
        hover_y.append(0.5 * (z_fnd_top + z_fnd_bot))
        hover_t.append(f_hover)
        fig.add_annotation(
            x=sv,
            y=z_lowest + 0.02,
            yanchor="top",
            text=f"<b>{f_tag}</b><br>{n_fnd:,.0f} kN",
            showarrow=False,
            bgcolor=lbl_bg,
            bordercolor=react_c,
            borderwidth=0.9,
            borderpad=2.5,
            font=dict(size=8.6, color=react_c, family="Consolas, monospace"),
        )

    # Thêm các trace hình học gộp
    if col_px:
        fig.add_trace(go.Scatter(x=col_px, y=col_py, mode="lines", fill="toself", fillcolor=col_fill, line=dict(color=col_c, width=1.4), name="Hệ Cột & Cổ móng", hoverinfo="skip"))
    if beam_px:
        fig.add_trace(go.Scatter(x=beam_px, y=beam_py, mode="lines", fill="toself", fillcolor=beam_fill, line=dict(color=beam_c, width=1.5), name="Hệ Dầm sàn", hoverinfo="skip"))
    if udl_x:
        fig.add_trace(go.Scatter(x=udl_x, y=udl_y, mode="lines", line=dict(color=udl_c, width=1.3), name="Tải truyền xuống Dầm (kN/m)", hoverinfo="skip"))
    flow_widths = {1: 2.0, 2: 3.3, 3: 4.8}
    flow_leg_done = False
    for bkt in (1, 2, 3):
        fx_b, fy_b = flow_traces_by_bucket[bkt]
        if fx_b:
            fig.add_trace(
                go.Scatter(
                    x=fx_b, y=fy_b, mode="lines",
                    line=dict(color=flow_c, width=flow_widths[bkt]),
                    name="Dòng lực dọc cộng dồn trong Cột (kN)",
                    showlegend=not flow_leg_done,
                    legendgroup="col_flow",
                    hoverinfo="skip",
                )
            )
            flow_leg_done = True
    if fnd_px:
        fig.add_trace(go.Scatter(x=fnd_px, y=fnd_py, mode="lines", fill="toself", fillcolor=fnd_fill, line=dict(color=fnd_c, width=1.8), name="Móng / Đài cọc", hoverinfo="skip"))
    if react_x:
        fig.add_trace(go.Scatter(x=react_x, y=react_y, mode="lines", line=dict(color=react_c, width=1.5), name="Phản lực Nền đất / Cọc", hoverinfo="skip"))
    if hover_x:
        fig.add_trace(
            go.Scatter(
                x=hover_x, y=hover_y, mode="markers",
                marker=dict(size=18, color="rgba(0,0,0,0)"),
                text=hover_t,
                hovertemplate="%{text}<extra></extra>",
                hoverinfo="text",
                showlegend=False,
            )
        )

    # 3. Mốc cao độ tầng bên phải
    x_el_lbl = s_max + max_rc + max(0.55, span_total * 0.065)
    elev_marks = [(0.0, "±0.000 (Tầng 1)")]
    if neck_h > 0.05:
        elev_marks.append((z_fnd_top, f"{z_fnd_top:+.2f} (Đỉnh móng)"))
    for idx_s, st_obj in enumerate(info.stories):
        elev_marks.append((z_levels[idx_s + 1], f"+{z_levels[idx_s + 1]:.2f} ({get_story_slab_level_name(info.stories, idx_s)})"))
    for zv, ztxt in elev_marks:
        fig.add_annotation(
            x=x_el_lbl,
            y=zv,
            xanchor="left",
            yanchor="middle",
            text=f"▸ {ztxt}",
            showarrow=False,
            font=dict(size=8.8, color=dim_c, family="Consolas, monospace"),
        )

    st_tag_lbl = "TTGH1 - ULS" if is_des else "TTGH2 - SLS"
    dir_txt = f"Khung ngang X — Trục {axis_label}" if cut_dir == "X" else f"Khung dọc Y — Trục {axis_label}"
    title_str = f"Mặt đứng Truyền tải 2D — {dir_txt} ({st_tag_lbl})"
    apply_high_contrast_theme(
        fig,
        title_str,
        height=height,
        dark_bg=dark_bg,
        uirevision=f"lt-elev-{cut_dir}-{axis_label}-{load_state}-{int(dark_bg)}",
    )
    fig.update_layout(
        title=dict(text=title_str, x=0.015, xanchor="left", y=0.97, font=dict(size=13.5)),
        margin=dict(l=12, r=12, t=54, b=16),
        hovermode="closest",
        hoverdistance=32,
        legend=dict(orientation="h", yanchor="top", y=-0.04, xanchor="center", x=0.5, font=dict(size=10.5)),
    )
    fig.update_xaxes(range=[x_l_ext - 0.2, x_r_ext + max(1.1, span_total * 0.14)], visible=False, scaleanchor="y", scaleratio=1)
    fig.update_yaxes(range=[z_lowest - 0.85, z_bub + 0.55], visible=False)
    return fig


def plot_load_transfer_theory_diagrams(dark_bg: bool = True) -> Tuple[go.Figure, go.Figure]:
    """
    Sinh 2 sơ đồ kỹ thuật minh họa trực quan cho phần Thuyết minh Quy trình Truyền tải trọng:
    1) fig_slab_rules: Quy tắc phân vùng Sàn 1 phương, Sàn 2 phương (45° tam giác–hình thang) & Công xôn.
    2) fig_4level_flow: Sơ đồ khối dòng truyền tải 4 cấp (Sàn → Dầm → Cột → Móng) & Diện truyền về Cột.
    """
    bg = "#0B1120" if dark_bg else "#FFFFFF"
    ink = "#E2E8F0" if dark_bg else "#0F172A"
    muted = "#94A3B8" if dark_bg else "#475569"
    beam_c = "#FACC15" if dark_bg else "#1E3A8A"
    arr_c = "#38BDF8" if dark_bg else "#0284C7"
    tri_fill = "rgba(56, 189, 248, 0.16)" if dark_bg else "rgba(2, 132, 199, 0.12)"
    trap_fill = "rgba(52, 211, 153, 0.16)" if dark_bg else "rgba(5, 150, 105, 0.12)"
    cant_fill = "rgba(251, 146, 60, 0.18)" if dark_bg else "rgba(234, 88, 12, 0.14)"

    def _add_arrow(fig_t: go.Figure, x0: float, y0: float, x1: float, y1: float, col: str = arr_c) -> None:
        fig_t.add_annotation(
            x=x1, y=y1, ax=x0, ay=y0,
            xref="x", yref="y", axref="x", ayref="y",
            showarrow=True, arrowhead=3, arrowsize=1.0, arrowwidth=1.8, arrowcolor=col,
        )

    # =========================================================================
    # HÌNH 1: QUY TẮC CHIA Ô SÀN (1 PHƯƠNG | 2 PHƯƠNG 45° | CÔNG XÔN)
    # =========================================================================
    fig1 = go.Figure()

    # Panel A: Bản 1 phương (x: 0.4..4.8, y: 1.4..3.4 -> r = 4.4/2.0 = 2.2 > 2)
    fig1.add_shape(type="rect", x0=0.4, y0=1.4, x1=4.8, y1=3.4, fillcolor=tri_fill, line=dict(color=beam_c, width=2.6))
    fig1.add_shape(type="line", x0=0.4, y0=2.4, x1=4.8, y1=2.4, line=dict(color=ink, width=1.4, dash="dash"))
    for xa in (1.5, 2.6, 3.7):
        _add_arrow(fig1, xa, 2.35, xa, 1.52)
        _add_arrow(fig1, xa, 2.45, xa, 3.28)
    fig1.add_annotation(x=2.6, y=3.95, text="<b>1. SÀN 1 PHƯƠNG (l₂ / l₁ &gt; 2.0)</b>", showarrow=False, font=dict(size=11.5, color=beam_c))
    fig1.add_annotation(x=2.6, y=0.72, text="Truyền 50%–50% về 2 dầm cạnh dài<br><b>q = p · l₁ / 2</b> (phân bố đều)", showarrow=False, font=dict(size=10, color=ink))
    fig1.add_annotation(x=0.12, y=2.4, text="l₁", showarrow=False, font=dict(size=10, color=muted))
    fig1.add_annotation(x=2.6, y=1.18, text="l₂ &gt; 2·l₁", showarrow=False, font=dict(size=9.5, color=muted))

    # Panel B: Bản 2 phương 45° (x: 6.2..10.6, y: 1.1..3.7 -> l2=4.4, l1=2.6, r=1.69 <= 2)
    # 2 tam giác (trái, phải) & 2 hình thang (dưới, trên)
    fig1.add_trace(go.Scatter(x=[6.2, 7.5, 6.2, 6.2], y=[1.1, 2.4, 3.7, 1.1], mode="lines", fill="toself", fillcolor=tri_fill, line=dict(color=ink, width=1.3), hoverinfo="skip", showlegend=False))
    fig1.add_trace(go.Scatter(x=[10.6, 9.3, 10.6, 10.6], y=[1.1, 2.4, 3.7, 1.1], mode="lines", fill="toself", fillcolor=tri_fill, line=dict(color=ink, width=1.3), hoverinfo="skip", showlegend=False))
    fig1.add_trace(go.Scatter(x=[6.2, 10.6, 9.3, 7.5, 6.2], y=[1.1, 1.1, 2.4, 2.4, 1.1], mode="lines", fill="toself", fillcolor=trap_fill, line=dict(color=ink, width=1.3), hoverinfo="skip", showlegend=False))
    fig1.add_trace(go.Scatter(x=[6.2, 10.6, 9.3, 7.5, 6.2], y=[3.7, 3.7, 2.4, 2.4, 3.7], mode="lines", fill="toself", fillcolor=trap_fill, line=dict(color=ink, width=1.3), hoverinfo="skip", showlegend=False))
    fig1.add_shape(type="rect", x0=6.2, y0=1.1, x1=10.6, y1=3.7, fillcolor="rgba(0,0,0,0)", line=dict(color=beam_c, width=2.6))
    _add_arrow(fig1, 8.4, 2.25, 8.4, 1.22, "#34D399" if dark_bg else "#059669")
    _add_arrow(fig1, 8.4, 2.55, 8.4, 3.58, "#34D399" if dark_bg else "#059669")
    _add_arrow(fig1, 7.25, 2.4, 6.32, 2.4, arr_c)
    _add_arrow(fig1, 9.55, 2.4, 10.48, 2.4, arr_c)
    fig1.add_annotation(x=6.78, y=1.34, text="45°", showarrow=False, font=dict(size=9.2, color=ink))
    fig1.add_annotation(x=8.4, y=3.95, text="<b>2. SÀN 2 PHƯƠNG 45° (l₂ / l₁ ≤ 2.0)</b>", showarrow=False, font=dict(size=11.5, color=beam_c))
    fig1.add_annotation(x=8.4, y=0.66, text="Cạnh ngắn: <b>Tam giác</b> (A = l₁²/4)<br>Cạnh dài: <b>Hình thang</b> (A = l₁(2l₂−l₁)/4)", showarrow=False, font=dict(size=10, color=ink))

    # Panel C: Ban công công xôn (x: 12.0..15.8, y: 1.4..3.4, dầm đỡ tại y=1.4)
    fig1.add_shape(type="rect", x0=12.0, y0=1.4, x1=15.8, y1=3.4, fillcolor=cant_fill, line=dict(color="#FB923C", width=1.6, dash="dash"))
    fig1.add_shape(type="line", x0=12.0, y0=1.4, x1=15.8, y1=1.4, line=dict(color=beam_c, width=4.0))
    for xa in (12.8, 13.9, 15.0):
        _add_arrow(fig1, xa, 3.22, xa, 1.52, "#FB923C")
    fig1.add_annotation(x=13.9, y=3.95, text="<b>3. BAN CÔNG CÔNG XÔN (1 CẠNH ĐỠ)</b>", showarrow=False, font=dict(size=11.5, color="#FB923C"))
    fig1.add_annotation(x=13.9, y=0.72, text="100% tải dồn về dầm biên đỡ<br><b>q = p · L_bc</b> | M_xoắn = p · L_bc² / 2", showarrow=False, font=dict(size=10, color=ink))
    fig1.add_annotation(x=11.7, y=2.4, text="L_bc", showarrow=False, font=dict(size=9.5, color=muted))

    fig1.update_layout(
        paper_bgcolor=bg, plot_bgcolor=bg, height=285,
        margin=dict(l=8, r=8, t=34, b=8),
        title=dict(text="Sơ đồ 1 — Nguyên lý phân vùng truyền tải Sàn → Dầm (TCVN 5574:2018)", x=0.015, font=dict(size=12.5, color=ink)),
        xaxis=dict(range=[-0.2, 16.3], visible=False),
        yaxis=dict(range=[0.1, 4.4], visible=False, scaleanchor="x", scaleratio=1),
    )

    # =========================================================================
    # HÌNH 2: CHUỖI TRUYỀN TẢI 4 CẤP & DIỆN TRUYỀN VỀ CỘT
    # =========================================================================
    fig2 = go.Figure()

    # Bên trái: Chuỗi 4 cấp từ trên xuống
    boxes = [
        (0.4, 4.55, 8.6, 5.35, "rgba(59,130,246,0.18)", "#3B82F6", "<b>CẤP 0 — NGUỒN TẢI:</b> BT sàn + Hoàn thiện + Hoạt tải + Tường + Tải ĐB"),
        (0.4, 3.45, 8.6, 4.20, "rgba(14,165,233,0.18)", "#0EA5E9", "<b>CẤP 1 — Ô SÀN / CẦU THANG / BC:</b> Phân vùng 1P / 2P 45° / Công xôn"),
        (0.4, 2.35, 8.6, 3.10, "rgba(250,204,21,0.18)", "#EAB308", "<b>CẤP 2 — HỆ DẦM (DC, DD, DP):</b> Nhận tải sàn + Tường xây + BT bản thân"),
        (0.4, 1.25, 8.6, 2.00, "rgba(16,185,129,0.18)", "#10B981", "<b>CẤP 3 — HỆ CỘT TỪNG TẦNG:</b> Cộng dồn từ Mái → T1 (áp hệ số giảm ψ_n)"),
        (0.4, 0.15, 8.6, 0.90, "rgba(244,63,94,0.18)", "#F43F5E", "<b>CẤP 4 — NỀN MÓNG:</b> Chân cột T1 + Cổ móng + ĐK/GM + Sàn T1 → Móng"),
    ]
    for x0, y0, x1, y1, fcol, lcol, txt in boxes:
        fig2.add_shape(type="rect", x0=x0, y0=y0, x1=x1, y1=y1, fillcolor=fcol, line=dict(color=lcol, width=1.6))
        fig2.add_annotation(x=0.5 * (x0 + x1), y=0.5 * (y0 + y1), text=txt, showarrow=False, font=dict(size=9.5, color=ink))
    for y_top_a in (4.55, 3.45, 2.35, 1.25):
        _add_arrow(fig2, 4.5, y_top_a - 0.02, 4.5, y_top_a - 0.33, ink)
    fig2.add_annotation(x=4.5, y=5.72, text="<b>A. CHUỖI TRUYỀN TẢI ĐỨNG 4 CẤP (BẢO TOÀN 100%)</b>", showarrow=False, font=dict(size=11, color=beam_c))

    # Bên phải: Diện truyền tải về Cột (Góc / Biên / Giữa) trên lưới 2x2
    ox, oy = 10.2, 0.75
    gx_t = [ox, ox + 2.6, ox + 5.2]
    gy_t = [oy, oy + 2.1, oy + 4.2]
    # Vùng cột góc (vàng), cột biên (xanh), cột giữa (đỏ)
    trib_rects = [
        (ox, oy, ox + 1.3, oy + 1.05, "rgba(245,158,11,0.22)", "#F59E0B", "Góc"),
        (ox + 1.3, oy, ox + 3.9, oy + 1.05, "rgba(16,185,129,0.22)", "#10B981", "Biên"),
        (ox + 3.9, oy, ox + 5.2, oy + 1.05, "rgba(245,158,11,0.22)", "#F59E0B", "Góc"),
        (ox, oy + 1.05, ox + 1.3, oy + 3.15, "rgba(16,185,129,0.22)", "#10B981", "Biên"),
        (ox + 1.3, oy + 1.05, ox + 3.9, oy + 3.15, "rgba(239,68,68,0.26)", "#EF4444", "Cột Giữa"),
        (ox + 3.9, oy + 1.05, ox + 5.2, oy + 3.15, "rgba(16,185,129,0.22)", "#10B981", "Biên"),
        (ox, oy + 3.15, ox + 1.3, oy + 4.2, "rgba(245,158,11,0.22)", "#F59E0B", "Góc"),
        (ox + 1.3, oy + 3.15, ox + 3.9, oy + 4.2, "rgba(16,185,129,0.22)", "#10B981", "Biên"),
        (ox + 3.9, oy + 3.15, ox + 5.2, oy + 4.2, "rgba(245,158,11,0.22)", "#F59E0B", "Góc"),
    ]
    for rx0, ry0, rx1, ry1, fc_r, lc_r, rlbl in trib_rects:
        fig2.add_shape(type="rect", x0=rx0, y0=ry0, x1=rx1, y1=ry1, fillcolor=fc_r, line=dict(color=lc_r, width=1.1, dash="dot"))
        fig2.add_annotation(x=0.5 * (rx0 + rx1), y=0.5 * (ry0 + ry1), text=f"<b>{rlbl}</b>", showarrow=False, font=dict(size=9.0, color=ink))
    # Lưới dầm & nút cột
    for xv in gx_t:
        fig2.add_shape(type="line", x0=xv, y0=oy, x1=xv, y1=oy + 4.2, line=dict(color=ink, width=1.2))
    for yv in gy_t:
        fig2.add_shape(type="line", x0=ox, y0=yv, x1=ox + 5.2, y1=yv, line=dict(color=ink, width=1.2))
    cx_pts = [x for x in gx_t for _ in gy_t]
    cy_pts = [y for _ in gx_t for y in gy_t]
    fig2.add_trace(go.Scatter(x=cx_pts, y=cy_pts, mode="markers", marker=dict(symbol="square", size=9, color=beam_c, line=dict(color=ink, width=1)), showlegend=False, hoverinfo="skip"))
    fig2.add_annotation(x=ox + 2.6, y=5.72, text="<b>B. DIỆN TRUYỀN TẢI VỀ CỘT</b>", showarrow=False, font=dict(size=11, color=beam_c))
    fig2.add_annotation(x=ox + 2.6, y=0.30, text="A_truyền = (L_x1+L_x2)/2 × (L_y1+L_y2)/2", showarrow=False, font=dict(size=9.5, color=muted))

    fig2.update_layout(
        paper_bgcolor=bg, plot_bgcolor=bg, height=320,
        margin=dict(l=8, r=8, t=34, b=8),
        title=dict(text="Sơ đồ 2 — Quy trình truyền tải 4 cấp & Phân vùng diện truyền về Cột", x=0.015, font=dict(size=12.5, color=ink)),
        xaxis=dict(range=[0.0, 16.0], visible=False),
        yaxis=dict(range=[0.0, 6.1], visible=False),
    )

    return fig1, fig2

# --- BỔ SUNG SƠ ĐỒ TẢI TRỌNG TÁC DỤNG LÊN KHUNG PHẲNG 2D (CHUẨN ETABS / SAP2000) ---

def plot_frame_load_diagram(
    bundle,
    load_case: str = "TT",
    height: int = 440,
    dark_bg: bool = False,
) -> go.Figure:
    """
    Vẽ sơ đồ tải trọng tác dụng lên khung phẳng 2D theo từng trường hợp tải (TT, HT, GIO_TRAI, GIO_PHAI, ULS-1...):
    - Nét khung cột/dầm kèm ký hiệu đế móng chữ nhật tại chân cột.
    - Khối mũi tên tải phân bố đều (kN/m) trên từng nhịp dầm & dầm ban công công xôn.
    - Mũi tên đứng lực tập trung tại nút cột (kN) ghi số dọc trục gọn nét như bản vẽ SAP2000/ETABS.
    - Mũi tên ngang tải trọng gió (kN) tại cao trình từng tầng cho Gió Trái / Gió Phải.
    """
    node_map = {n.id: n for n in bundle.nodes}
    cases = getattr(bundle, "basic_load_cases", {}) or {}
    case_data = cases.get(load_case)
    if case_data is None and load_case in getattr(bundle, "combo_applied_loads", {}):
        app_c = bundle.combo_applied_loads[load_case]
        case_data = {
            "label": f"Tổ hợp {load_case}",
            "udls": app_c.get("udls", {}),
            "nodal": app_c.get("nodal", {}),
            "cantilevers": [],
            "is_wind": any(abs(fx) > 1e-4 for fx, _, _ in app_c.get("nodal", {}).values()),
        }
    if case_data is None:
        case_data = {"label": load_case, "udls": {}, "nodal": {}, "cantilevers": [], "is_wind": False}

    udls = case_data.get("udls", {})
    nodal = case_data.get("nodal", {})
    cantilevers = case_data.get("cantilevers", [])
    case_label = case_data.get("label", load_case)

    max_x = max((n.x_m for n in bundle.nodes), default=4.5)
    min_y = min((n.y_m for n in bundle.nodes), default=0.0)
    max_y = max((n.y_m for n in bundle.nodes), default=10.0)
    y_levels = sorted({round(n.y_m, 3) for n in bundle.nodes})
    story_hs = [y_levels[i + 1] - y_levels[i] for i in range(len(y_levels) - 1) if y_levels[i + 1] > y_levels[i]]
    min_h = min(story_hs) if story_hs else 3.2

    cant_l = max((float(c["len_m"]) for c in cantilevers if c.get("side") == "left"), default=0.0)
    cant_r = max((float(c["len_m"]) for c in cantilevers if c.get("side") == "right"), default=0.0)

    has_wind_l = any(fx > 1e-3 for fx, _, _ in nodal.values())
    has_wind_r = any(fx < -1e-3 for fx, _, _ in nodal.values())
    wind_pad_l = max(1.15, 0.28 * max_x) if has_wind_l else 0.0
    wind_pad_r = max(1.15, 0.28 * max_x) if has_wind_r else 0.0

    pad_x_l = max(0.75, 0.16 * max_x) + cant_l + wind_pad_l
    pad_x_r = max(0.75, 0.16 * max_x) + cant_r + wind_pad_r
    pad_y_b = max(0.90, 0.08 * max_y)
    pad_y_t = max(2.10, 0.68 * min_h)

    x_view = max_x + pad_x_l + pad_x_r
    y_view = (max_y - min_y) + pad_y_b + pad_y_t
    ah_w_v = 0.014 * x_view   # Nửa bề rộng đầu mũi tên đứng (đơn vị X)
    ah_h_v = 0.020 * y_view   # Chiều cao đầu mũi tên đứng (đơn vị Y)
    ah_h_h = 0.022 * x_view   # Chiều dài đầu mũi tên ngang gió (đơn vị X)
    ah_w_h = 0.014 * y_view   # Nửa bề rộng đầu mũi tên ngang gió (đơn vị Y)

    # Bảng màu nét vẽ sắc nét chuẩn bản vẽ kết cấu
    if dark_bg:
        frame_c = "#475569"
        foot_c = "#94A3B8"
        udl_palette = {"TT": "#CBD5E1", "TT_STD": "#CBD5E1", "HT": "#38BDF8", "HT_STD": "#38BDF8", "ULS-1": "#FBBF24", "SLS-1": "#A7F3D0"}
        udl_c = udl_palette.get(load_case, "#CBD5E1")
        nodal_c = "#F8FAFC"
        wind_c = "#F87171"
        lbl_bg = "rgba(15, 23, 42, 0.88)"
    else:
        frame_c = "#94A3B8"
        foot_c = "#475569"
        udl_palette = {"TT": "#334155", "TT_STD": "#475569", "HT": "#0369A1", "HT_STD": "#0284C7", "ULS-1": "#9A3412", "SLS-1": "#065F46"}
        udl_c = udl_palette.get(load_case, "#334155")
        nodal_c = "#0F172A"
        wind_c = "#DC2626"
        lbl_bg = "rgba(255, 255, 255, 0.88)"

    fig = go.Figure()

    # 1. Nét sơ đồ khung phẳng (Cột + Dầm + Stub ban công) gộp 1 trace
    fx_l: List[float | None] = []
    fy_l: List[float | None] = []
    for m in bundle.members:
        ni, nj = node_map[m.node_i], node_map[m.node_j]
        fx_l.extend([ni.x_m, nj.x_m, None])
        fy_l.extend([ni.y_m, nj.y_m, None])
    for c_it in cantilevers:
        y_c = float(c_it["y_m"])
        l_c = float(c_it["len_m"])
        if c_it.get("side") == "left":
            fx_l.extend([-l_c, 0.0, None])
        else:
            fx_l.extend([max_x, max_x + l_c, None])
        fy_l.extend([y_c, y_c, None])

    fig.add_trace(
        go.Scatter(
            x=fx_l,
            y=fy_l,
            mode="lines",
            line=dict(color=frame_c, width=1.6),
            name="Sơ đồ khung",
            hoverinfo="skip",
        )
    )

    # 2. Ký hiệu đế móng chữ nhật tại các nút chân cột (y = 0) gộp 1 trace
    foot_x: List[float | None] = []
    foot_y: List[float | None] = []
    fw = 0.068 * x_view
    fh = 0.030 * y_view
    for n in bundle.nodes:
        if any(n.restraints):
            x0f, x1f = n.x_m - 0.5 * fw, n.x_m + 0.5 * fw
            y0f, y1f = n.y_m - fh, n.y_m
            foot_x.extend([x0f, x1f, x1f, x0f, x0f, None, n.x_m, n.x_m, None])
            foot_y.extend([y0f, y0f, y1f, y1f, y0f, None, y0f, y1f, None])
    if foot_x:
        fig.add_trace(
            go.Scatter(
                x=foot_x,
                y=foot_y,
                mode="lines",
                line=dict(color=foot_c, width=1.2),
                showlegend=False,
                hoverinfo="skip",
            )
        )

    # 3. Tải phân bố đều (UDL) trên dầm & ban công công xôn
    beam_udl_vals = [abs(float(udls.get(m.id, 0.0))) for m in bundle.members if m.member_type == "beam"]
    cant_udl_vals = [abs(float(c.get("q_kN_m", 0.0))) for c in cantilevers]
    max_udl = max(beam_udl_vals + cant_udl_vals + [0.0])

    ux_l: List[float | None] = []
    uy_l: List[float | None] = []
    u_hover_x: List[float] = []
    u_hover_y: List[float] = []
    u_hover_t: List[str] = []

    def _add_udl_block(x0: float, x1: float, y_base: float, w_val: float, n_arrows: int, title_hover: str, compact_lbl: bool = False) -> None:
        if w_val <= 1e-4 or max_udl <= 1e-6:
            return
        h_blk = min(0.32 * min_h, max(0.11 * min_h, (w_val / max_udl) * 0.30 * min_h))
        y_top = y_base + h_blk
        # Đường biên trên & đáy tải phân bố
        ux_l.extend([x0, x1, None, x0, x1, None])
        uy_l.extend([y_top, y_top, None, y_base, y_base, None])
        # Các mũi tên hướng xuống dọc nhịp
        xs_arr = np.linspace(x0, x1, max(3, n_arrows))
        loc_ah_h = min(ah_h_v * 0.78, h_blk * 0.38)
        loc_ah_w = ah_w_v * (0.65 if compact_lbl else 0.85)
        for xa in xs_arr:
            xf = float(xa)
            ux_l.extend([xf, xf, None, xf - loc_ah_w, xf, xf + loc_ah_w, None])
            uy_l.extend([y_top, y_base, None, y_base + loc_ah_h, y_base, y_base + loc_ah_h, None])

        u_hover_x.append(0.5 * (x0 + x1))
        u_hover_y.append(y_base + 0.5 * h_blk)
        u_hover_t.append(f"<b>{title_hover}</b><br>w = {w_val:.2f} kN/m")

        fig.add_annotation(
            x=0.5 * (x0 + x1),
            y=y_top + 0.022 * y_view,
            text=f"<b>{w_val:.2f}</b>",
            showarrow=False,
            bgcolor=lbl_bg,
            borderpad=1.5,
            font=dict(size=9.2 if not compact_lbl else 8.4, color=udl_c),
        )

    for m in bundle.members:
        if m.member_type != "beam":
            continue
        w_val = float(udls.get(m.id, 0.0))
        if w_val <= 1e-4:
            continue
        ni, nj = node_map[m.node_i], node_map[m.node_j]
        xa, xb = min(ni.x_m, nj.x_m), max(ni.x_m, nj.x_m)
        span_l = xb - xa
        inset = min(0.06 * span_l, 0.22)
        n_arr = max(5, min(9, int(round(span_l / 0.65)) + 1))
        _add_udl_block(xa + inset, xb - inset, ni.y_m, w_val, n_arr, f"Dầm {m.id} ({m.story_name})")

    for c_it in cantilevers:
        q_c = float(c_it.get("q_kN_m", 0.0))
        if q_c <= 1e-4:
            continue
        l_c = float(c_it["len_m"])
        y_c = float(c_it["y_m"])
        if c_it.get("side") == "left":
            _add_udl_block(-l_c, -0.06, y_c, q_c, 4, f"Ban công trước ({c_it['story_name']})", compact_lbl=True)
        else:
            _add_udl_block(max_x + 0.06, max_x + l_c, y_c, q_c, 4, f"Ban công sau ({c_it['story_name']})", compact_lbl=True)

    if ux_l:
        fig.add_trace(
            go.Scatter(
                x=ux_l,
                y=uy_l,
                mode="lines",
                line=dict(color=udl_c, width=1.15),
                name="Tải phân bố trên dầm (kN/m)",
                hoverinfo="skip",
            )
        )
        fig.add_trace(
            go.Scatter(
                x=u_hover_x,
                y=u_hover_y,
                mode="markers",
                marker=dict(size=10, color="rgba(0,0,0,0)"),
                showlegend=False,
                hovertext=u_hover_t,
                hoverinfo="text",
            )
        )

    # 4. Lực đứng tập trung tại nút cột (Fy < 0 -> mũi tên dọc hướng xuống đúng kiểu SAP2000/ETABS)
    fy_mags = [abs(fy) for nid, (_, fy, _) in nodal.items() if not any(node_map[nid].restraints) and abs(fy) > 1e-3]
    max_fy = max(fy_mags) if fy_mags else 0.0
    nx_l: List[float | None] = []
    ny_l: List[float | None] = []
    n_hover_x: List[float] = []
    n_hover_y: List[float] = []
    n_hover_t: List[str] = []

    for nid, (fx, fy, mz) in nodal.items():
        n = node_map[nid]
        if any(n.restraints) or abs(fy) <= 1e-3 or max_fy <= 1e-6:
            continue
        p_down = -fy  # dương khi hướng xuống
        arr_len = min(0.56 * min_h, max(0.24 * min_h, (abs(p_down) / max_fy) * 0.54 * min_h))
        y_tip = n.y_m
        y_tail = n.y_m + arr_len if p_down >= 0 else n.y_m - arr_len
        ah_dir = 1.0 if p_down >= 0 else -1.0

        nx_l.extend([n.x_m, n.x_m, None, n.x_m - ah_w_v, n.x_m, n.x_m + ah_w_v, None])
        ny_l.extend([y_tail, y_tip, None, y_tip + ah_dir * ah_h_v, y_tip, y_tip + ah_dir * ah_h_v, None])

        n_hover_x.append(n.x_m)
        n_hover_y.append(0.5 * (y_tail + y_tip))
        mz_note = f" | Mz = {mz:+.2f} kN·m" if abs(mz) > 0.05 else ""
        n_hover_t.append(f"<b>Nút {n.label}</b><br>P = {abs(p_down):.2f} kN{mz_note}")

        # Đặt trị số dọc sát bên trái thân mũi tên (giống 117.79, 89.95 trong hình mẫu)
        lbl_x_off = -0.028 * x_view if n.x_m <= max_x - 1e-3 else -0.028 * x_view
        fig.add_annotation(
            x=n.x_m + lbl_x_off,
            y=y_tip + ah_dir * 0.48 * arr_len,
            text=f"<b>{abs(p_down):.2f}</b>",
            textangle=-90,
            showarrow=False,
            bgcolor=lbl_bg,
            borderpad=1,
            font=dict(size=9.2, color=nodal_c),
        )

    if nx_l:
        fig.add_trace(
            go.Scatter(
                x=nx_l,
                y=ny_l,
                mode="lines",
                line=dict(color=nodal_c, width=1.6),
                name="Lực tập trung nút cột (kN)",
                hoverinfo="skip",
            )
        )
        fig.add_trace(
            go.Scatter(
                x=n_hover_x,
                y=n_hover_y,
                mode="markers",
                marker=dict(size=10, color="rgba(0,0,0,0)"),
                showlegend=False,
                hovertext=n_hover_t,
                hoverinfo="text",
            )
        )

    # 5. Tải trọng gió ngang (Fx != 0 -> mũi tên ngang đặt vào các nút biên tầng)
    fx_mags = [abs(fx) for nid, (fx, _, _) in nodal.items() if not any(node_map[nid].restraints) and abs(fx) > 1e-3]
    max_fx = max(fx_mags) if fx_mags else 0.0
    wx_l: List[float | None] = []
    wy_l: List[float | None] = []
    w_hover_x: List[float] = []
    w_hover_y: List[float] = []
    w_hover_t: List[str] = []

    for nid, (fx, _, _) in nodal.items():
        n = node_map[nid]
        if any(n.restraints) or abs(fx) <= 1e-3 or max_fx <= 1e-6:
            continue
        max_w_len = max(0.85, 0.22 * max_x)
        w_len = max(0.35 * max_w_len, (abs(fx) / max_fx) * max_w_len)
        x_tip = n.x_m
        if fx > 0:
            x_tail = x_tip - w_len
            wx_l.extend([x_tail, x_tip, None, x_tip - ah_h_h, x_tip, x_tip - ah_h_h, None])
            wy_l.extend([n.y_m, n.y_m, None, n.y_m + ah_w_h, n.y_m, n.y_m - ah_w_h, None])
            lbl_x = 0.5 * (x_tail + x_tip)
        else:
            x_tail = x_tip + w_len
            wx_l.extend([x_tail, x_tip, None, x_tip + ah_h_h, x_tip, x_tip + ah_h_h, None])
            wy_l.extend([n.y_m, n.y_m, None, n.y_m + ah_w_h, n.y_m, n.y_m - ah_w_h, None])
            lbl_x = 0.5 * (x_tail + x_tip)

        w_hover_x.append(lbl_x)
        w_hover_y.append(n.y_m)
        w_hover_t.append(f"<b>Nút {n.label} (+{n.y_m:.2f}m)</b><br>Lực gió Fx = {fx:+.2f} kN")

        fig.add_annotation(
            x=lbl_x,
            y=n.y_m + 0.025 * y_view,
            text=f"<b>{abs(fx):.1f} kN</b>",
            showarrow=False,
            bgcolor=lbl_bg,
            borderpad=1.5,
            font=dict(size=9.2, color=wind_c),
        )

    if wx_l:
        fig.add_trace(
            go.Scatter(
                x=wx_l,
                y=wy_l,
                mode="lines",
                line=dict(color=wind_c, width=2.2),
                name="Tải trọng Gió ngang (kN)",
                hoverinfo="skip",
            )
        )
        fig.add_trace(
            go.Scatter(
                x=w_hover_x,
                y=w_hover_y,
                mode="markers",
                marker=dict(size=10, color="rgba(0,0,0,0)"),
                showlegend=False,
                hovertext=w_hover_t,
                hoverinfo="text",
            )
        )

    if not ux_l and not nx_l and not wx_l:
        fig.add_annotation(
            x=0.5 * max_x,
            y=0.5 * max_y,
            text="<b>Không có tải trọng trong trường hợp đang chọn</b><br>(Kiểm tra tùy chọn bật Gió hoặc hoạt tải)",
            showarrow=False,
            bgcolor=lbl_bg,
            bordercolor=frame_c,
            borderwidth=1,
            borderpad=6,
            font=dict(size=11, color=nodal_c),
        )

    frame_ttl = getattr(bundle, "frame_title", "") or "Khung phẳng 2D"
    title_str = f"Sơ đồ Tải trọng — {case_label} ({frame_ttl})"
    apply_high_contrast_theme(
        fig,
        title_str,
        height=height,
        dark_bg=dark_bg,
        uirevision=f"frame-load-{frame_ttl}-{load_case}-{int(dark_bg)}",
    )
    if not dark_bg:
        fig.update_layout(plot_bgcolor="#FFFFFF")
    fig.update_xaxes(range=[-pad_x_l, max_x + pad_x_r], visible=False)
    if min_y < -1e-3:
        fig.add_hline(y=0.0, line_dash="dot", line_color="#94a3b8", line_width=1.1, annotation_text="Cốt ±0.00 (Đà kiềng)", annotation_position="top right")
    fig.update_yaxes(range=[min_y - pad_y_b, max_y + pad_y_t], visible=False)
    return fig
# =============================================================================
# HÀM TRỢ GIÚP VẼ Ô CẦU THANG, TƯỜNG TRÊN DẦM PHỤ (DP) & TƯỜNG NGĂN TRÊN SÀN
# (Đặt ngay phía trên hàm plot_story_plan trong utils/plotting.py)
# =============================================================================

def _resolve_wall_coords(
    w,
    story,
    info: ProjectInfo,
    x_coords: List[float],
    y_coords: List[float],
    x_idx_map: dict,
    y_idx_map: dict,
):
    """Trả về ([x1, x2], [y1, y2]) cho đoạn tường trên dầm lưới (X/Y) hoặc trên dầm phụ (DP)."""
    w_dir = str(w.direction).upper()
    if w_dir == "DP" or (getattr(w, "beam_id", "") and not str(w.beam_id).startswith(("BX-", "BY-"))):
        for bm in story.beams:
            if not bm.active:
                continue
            if (w.beam_id and bm.beam_id == w.beam_id) or (bm.is_secondary and bm.label == w.axis_label):
                return [bm.x1_m, bm.x2_m], [bm.y1_m, bm.y2_m]
        return None
    if w_dir == "X":
        iy = y_idx_map.get(w.axis_label)
        if iy is None or w.span_index >= len(info.grid.x_spans_m):
            return None
        return [x_coords[w.span_index], x_coords[w.span_index + 1]], [y_coords[iy], y_coords[iy]]
    ix = x_idx_map.get(w.axis_label)
    if ix is None or w.span_index >= len(info.grid.y_spans_m):
        return None
    return [x_coords[ix], x_coords[ix]], [y_coords[w.span_index], y_coords[w.span_index + 1]]


_STAIR_TYPE_SHORT_TAGS = {
    "2_ve_chu_U": "2 VẾ (U)",
    "1_ve_thang": "1 VẾ (I)",
    "2_ve_chu_L": "2 VẾ (L)",
    "3_ve_chu_U": "3 VẾ (U)",
    "ban_gap_khuc": "ZICZAC",
}


def _stair_short_tag(stair_type_code: str = "2_ve_chu_U") -> str:
    return _STAIR_TYPE_SHORT_TAGS.get(str(stair_type_code or "2_ve_chu_U"), "2 VẾ (U)")


def _append_stairwell_tread_lines(
    tx_list: List[float | None],
    ty_list: List[float | None],
    sx0: float,
    sy0: float,
    sx1: float,
    sy1: float,
    span_direction: str = "Y",
    stair_type_code: str = "2_ve_chu_U",
) -> None:
    """Vẽ khung & sơ đồ hình học bậc thang trên Mặt bằng CAD tương ứng đủ 5 dạng cầu thang."""
    lx = sx1 - sx0
    ly = sy1 - sy0
    if lx <= 0.1 or ly <= 0.1:
        return

    # Khung bao ô cầu thang
    tx_list.extend([sx0, sx1, sx1, sx0, sx0, None])
    ty_list.extend([sy0, sy0, sy1, sy1, sy0, None])

    sd = str(span_direction or "Y").upper()
    st_code = str(stair_type_code or "2_ve_chu_U")

    def _add_arrow(x_a: float, y_a: float, x_b: float, y_b: float) -> None:
        dx, dy = x_b - x_a, y_b - y_a
        L_arr = float(np.hypot(dx, dy))
        if L_arr <= 0.18:
            return
        ux, uy = dx / L_arr, dy / L_arr
        px, py = -uy, ux
        hl = min(0.22, L_arr * 0.28)
        hw = hl * 0.55
        tx_list.extend([x_a, x_b, None, x_b - ux * hl + px * hw, x_b, x_b - ux * hl - px * hw, None])
        ty_list.extend([y_a, y_b, None, y_b - uy * hl + py * hw, y_b, y_b - uy * hl - py * hw, None])

    # 1. THANG 1 VẾ THẲNG (CHỮ I)
    if st_code == "1_ve_thang":
        if sd == "Y":
            for y_t in np.linspace(sy0 + 0.08 * ly, sy1 - 0.08 * ly, 10):
                tx_list.extend([sx0 + 0.04 * lx, sx1 - 0.04 * lx, None])
                ty_list.extend([float(y_t), float(y_t), None])
            _add_arrow(0.5 * (sx0 + sx1), sy0 + 0.14 * ly, 0.5 * (sx0 + sx1), sy1 - 0.14 * ly)
        else:
            for x_t in np.linspace(sx0 + 0.08 * lx, sx1 - 0.08 * lx, 10):
                tx_list.extend([float(x_t), float(x_t), None])
                ty_list.extend([sy0 + 0.04 * ly, sy1 - 0.04 * ly, None])
            _add_arrow(sx0 + 0.14 * lx, 0.5 * (sy0 + sy1), sx1 - 0.14 * lx, 0.5 * (sy0 + sy1))
        return

    # 2. THANG 2 VẾ CHỮ L (VUÔNG GÓC 90° + CHIẾU NGHỈ GÓC)
    if st_code == "2_ve_chu_L":
        if sd == "Y":
            xm = sx0 + 0.44 * lx
            y_land = sy1 - 0.42 * ly
            # Biên trong chữ L & đường chia chiếu nghỉ góc trên-trái
            tx_list.extend([xm, xm, sx1, None, sx0, xm, None, xm, xm, None])
            ty_list.extend([sy0, y_land, y_land, None, y_land, y_land, None, y_land, sy1, None])
            # Bậc vế 1 (đi lên bên trái)
            for y_t in np.linspace(sy0 + 0.08 * ly, y_land - 0.06 * ly, 6):
                tx_list.extend([sx0 + 0.03 * lx, xm - 0.02 * lx, None])
                ty_list.extend([float(y_t), float(y_t), None])
            # Bậc vế 2 (rẽ phải ở phía trên)
            for x_t in np.linspace(xm + 0.06 * lx, sx1 - 0.08 * lx, 6):
                tx_list.extend([float(x_t), float(x_t), None])
                ty_list.extend([y_land + 0.02 * ly, sy1 - 0.03 * ly, None])
            _add_arrow(0.5 * (sx0 + xm), sy0 + 0.10 * ly, 0.5 * (sx0 + xm), y_land - 0.06 * ly)
            _add_arrow(xm + 0.06 * lx, 0.5 * (y_land + sy1), sx1 - 0.10 * lx, 0.5 * (y_land + sy1))
        else:
            x_land = sx1 - 0.42 * lx
            ym = sy0 + 0.44 * ly
            tx_list.extend([sx0, x_land, x_land, None, x_land, x_land, None, x_land, sx1, None])
            ty_list.extend([ym, ym, sy1, None, sy0, ym, None, ym, ym, None])
            for x_t in np.linspace(sx0 + 0.08 * lx, x_land - 0.06 * lx, 6):
                tx_list.extend([float(x_t), float(x_t), None])
                ty_list.extend([sy0 + 0.03 * ly, ym - 0.02 * ly, None])
            for y_t in np.linspace(ym + 0.06 * ly, sy1 - 0.08 * ly, 6):
                tx_list.extend([x_land + 0.02 * lx, sx1 - 0.03 * lx, None])
                ty_list.extend([float(y_t), float(y_t), None])
            _add_arrow(sx0 + 0.10 * lx, 0.5 * (sy0 + ym), x_land - 0.06 * lx, 0.5 * (sy0 + ym))
            _add_arrow(0.5 * (x_land + sx1), ym + 0.06 * ly, 0.5 * (x_land + sx1), sy1 - 0.10 * ly)
        return

    # 3. THANG 3 VẾ CHỮ U (2 CHIẾU NGHỈ — ÔM THANG MÁY / GIẾNG TRỜI)
    if st_code == "3_ve_chu_U":
        bw = 0.28 * lx
        bh = 0.28 * ly
        if sd == "Y":
            vx0, vx1 = sx0 + bw, sx1 - bw
            vy0, vy1 = sy0, sy1 - bh
            # Lõi giếng trời / thang máy + gạch chéo X
            tx_list.extend([vx0, vx1, vx1, vx0, vx0, None, vx0, vx1, None, vx0, vx1, None])
            ty_list.extend([vy0, vy0, vy1, vy1, vy0, None, vy0, vy1, None, vy1, vy0, None])
            # Đường chia 2 chiếu nghỉ góc trên
            tx_list.extend([sx0, vx0, None, vx0, vx0, None, vx1, sx1, None, vx1, vx1, None])
            ty_list.extend([vy1, vy1, None, vy1, sy1, None, vy1, vy1, None, vy1, sy1, None])
            # Bậc vế 1 (trái) & vế 3 (phải)
            for y_t in np.linspace(sy0 + 0.07 * ly, vy1 - 0.06 * ly, 6):
                tx_list.extend([sx0 + 0.02 * lx, vx0 - 0.02 * lx, None, vx1 + 0.02 * lx, sx1 - 0.02 * lx, None])
                ty_list.extend([float(y_t), float(y_t), None, float(y_t), float(y_t), None])
            # Bậc vế 2 (giữa phía trên)
            for x_t in np.linspace(vx0 + 0.06 * lx, vx1 - 0.06 * lx, 4):
                tx_list.extend([float(x_t), float(x_t), None])
                ty_list.extend([vy1 + 0.02 * ly, sy1 - 0.02 * ly, None])
            _add_arrow(0.5 * (sx0 + vx0), sy0 + 0.10 * ly, 0.5 * (sx0 + vx0), vy1 - 0.06 * ly)
            _add_arrow(vx0 + 0.05 * lx, 0.5 * (vy1 + sy1), vx1 - 0.05 * lx, 0.5 * (vy1 + sy1))
            _add_arrow(0.5 * (vx1 + sx1), vy1 - 0.06 * ly, 0.5 * (vx1 + sx1), sy0 + 0.10 * ly)
        else:
            vx0, vx1 = sx0, sx1 - bw
            vy0, vy1 = sy0 + bh, sy1 - bh
            tx_list.extend([vx0, vx1, vx1, vx0, vx0, None, vx0, vx1, None, vx0, vx1, None])
            ty_list.extend([vy0, vy0, vy1, vy1, vy0, None, vy0, vy1, None, vy1, vy0, None])
            tx_list.extend([vx1, vx1, None, vx1, sx1, None, vx1, vx1, None, vx1, sx1, None])
            ty_list.extend([sy0, vy0, None, vy0, vy0, None, vy1, sy1, None, vy1, vy1, None])
            for x_t in np.linspace(sx0 + 0.07 * lx, vx1 - 0.06 * lx, 6):
                tx_list.extend([float(x_t), float(x_t), None, float(x_t), float(x_t), None])
                ty_list.extend([sy0 + 0.02 * ly, vy0 - 0.02 * ly, None, vy1 + 0.02 * ly, sy1 - 0.02 * ly, None])
            for y_t in np.linspace(vy0 + 0.06 * ly, vy1 - 0.06 * ly, 4):
                tx_list.extend([vx1 + 0.02 * lx, sx1 - 0.02 * lx, None])
                ty_list.extend([float(y_t), float(y_t), None])
            _add_arrow(sx0 + 0.10 * lx, 0.5 * (sy0 + vy0), vx1 - 0.06 * lx, 0.5 * (sy0 + vy0))
            _add_arrow(0.5 * (vx1 + sx1), vy0 + 0.05 * ly, 0.5 * (vx1 + sx1), vy1 - 0.05 * ly)
            _add_arrow(vx1 - 0.06 * lx, 0.5 * (vy1 + sy1), sx0 + 0.10 * lx, 0.5 * (vy1 + sy1))
        return

    # 4 & 5. THANG 2 VẾ CHỮ U & THANG BẢN GẤP KHÚC (ZICZAC — nét bậc đôi)
    is_zig = st_code == "ban_gap_khuc"
    n_treads = 7
    if sd == "Y":
        xm = 0.5 * (sx0 + sx1)
        g = min(0.08, 0.03 * lx)
        y_land = sy1 - 0.25 * ly
        tx_list.extend([sx0, sx1, None, xm - g, xm - g, None, xm + g, xm + g, None])
        ty_list.extend([y_land, y_land, None, sy0, y_land, None, sy0, y_land, None])
        for y_t in np.linspace(sy0 + 0.08 * ly, y_land - 0.06 * ly, n_treads):
            yf = float(y_t)
            tx_list.extend([sx0 + 0.03 * lx, xm - g, None, xm + g, sx1 - 0.03 * lx, None])
            ty_list.extend([yf, yf, None, yf, yf, None])
            if is_zig:
                yf2 = yf + 0.022 * ly
                tx_list.extend([sx0 + 0.03 * lx, xm - g, None, xm + g, sx1 - 0.03 * lx, None])
                ty_list.extend([yf2, yf2, None, yf2, yf2, None])
        _add_arrow(0.5 * (sx0 + xm - g), sy0 + 0.10 * ly, 0.5 * (sx0 + xm - g), y_land - 0.06 * ly)
        _add_arrow(0.5 * (xm + g + sx1), y_land - 0.06 * ly, 0.5 * (xm + g + sx1), sy0 + 0.10 * ly)
    else:
        ym = 0.5 * (sy0 + sy1)
        g = min(0.08, 0.03 * ly)
        x_land = sx1 - 0.25 * lx
        tx_list.extend([x_land, x_land, None, sx0, x_land, None, sx0, x_land, None])
        ty_list.extend([sy0, sy1, None, ym - g, ym - g, None, ym + g, ym + g, None])
        for x_t in np.linspace(sx0 + 0.08 * lx, x_land - 0.06 * lx, n_treads):
            xf = float(x_t)
            tx_list.extend([xf, xf, None, xf, xf, None])
            ty_list.extend([sy0 + 0.03 * ly, ym - g, None, ym + g, sy1 - 0.03 * ly, None])
            if is_zig:
                xf2 = xf + 0.022 * lx
                tx_list.extend([xf2, xf2, None, xf2, xf2, None])
                ty_list.extend([sy0 + 0.03 * ly, ym - g, None, ym + g, sy1 - 0.03 * ly, None])
        _add_arrow(sx0 + 0.10 * lx, 0.5 * (sy0 + ym - g), x_land - 0.06 * lx, 0.5 * (sy0 + ym - g))
        _add_arrow(x_land - 0.06 * lx, 0.5 * (ym + g + sy1), sx0 + 0.10 * lx, 0.5 * (ym + g + sy1))



def _append_partition_wall_lines(
    px_list: List[float | None],
    py_list: List[float | None],
    pt_list: List[str],
    info: ProjectInfo,
    story,
    x_coords: List[float],
    y_coords: List[float],
) -> None:
    """Gộp các đoạn tường ngăn xây trực tiếp trên bản sàn (story.slab_partition_walls) vào 1 trace."""
    for pw in getattr(story, "slab_partition_walls", None) or []:
        if pw.length_m <= 0 or pw.thickness_mm <= 0 or "-" not in str(pw.bay_key):
            continue
        parts = str(pw.bay_key).split("-")
        if len(parts) != 2 or not (parts[0].isdigit() and parts[1].isdigit()):
            continue
        ix, iy = int(parts[0]), int(parts[1])
        if ix < 0 or ix >= len(info.grid.x_spans_m) or iy < 0 or iy >= len(info.grid.y_spans_m):
            continue
        bx0, bx1 = x_coords[ix], x_coords[ix + 1]
        by0, by1 = y_coords[iy], y_coords[iy + 1]
        off_r = min(0.85, max(0.15, float(getattr(pw, "offset_ratio", 0.5))))
        if str(getattr(pw, "orientation", "X")).upper() == "X":
            yp = by0 + off_r * (by1 - by0)
            dl = min(float(pw.length_m), max(0.35, (bx1 - bx0) - 0.24))
            xm = 0.5 * (bx0 + bx1)
            xs_p, ys_p = [xm - 0.5 * dl, xm + 0.5 * dl], [yp, yp]
        else:
            xp = bx0 + off_r * (bx1 - bx0)
            dl = min(float(pw.length_m), max(0.35, (by1 - by0) - 0.24))
            ym = 0.5 * (by0 + by1)
            xs_p, ys_p = [xp, xp], [ym - 0.5 * dl, ym + 0.5 * dl]
        ht = f"{pw.name} (trên sàn ô {pw.bay_key}): dày {pw.thickness_mm}mm, L={pw.length_m:.2f}m, H={pw.height_m:.2f}m"
        px_list.extend(xs_p + [None])
        py_list.extend(ys_p + [None])
        pt_list.extend([ht, ht, ""])


def _label_center_avoiding_stairwell(
    x0: float, y0: float, x1: float, y1: float,
    sw_rect: tuple[float, float, float, float] | None,
) -> tuple[float, float]:
    """Đặt tâm nhãn ô sàn lệch sang phần diện tích còn lại khi ô chứa cầu thang 1 phần."""
    cx, cy = 0.5 * (x0 + x1), 0.5 * (y0 + y1)
    if sw_rect is None:
        return cx, cy
    sx0, sy0, sx1, sy1 = sw_rect
    # Ưu tiên khoảng trống lớn hơn theo X hoặc Y
    rem_r = x1 - sx1
    rem_l = sx0 - x0
    rem_t = y1 - sy1
    rem_b = sy0 - y0
    best = max(rem_r, rem_l, rem_t, rem_b)
    if best <= 0.25:
        return cx, cy
    if best == rem_r:
        return 0.5 * (sx1 + x1), cy
    if best == rem_l:
        return 0.5 * (x0 + sx0), cy
    if best == rem_t:
        return cx, 0.5 * (sy1 + y1)
    return cx, 0.5 * (y0 + sy0)

def plot_master_grid_elevation(
    info: ProjectInfo,
    direction: str = "Y",
    height: int = 460,
    dark_bg: bool = False,
) -> go.Figure:
    """Vẽ thuần Hệ lưới trục & Cao độ mặt đứng chuẩn CAD (không vẽ khối kết cấu) cho phương X hoặc Y."""
    dir_code = "X" if str(direction).upper() == "X" else "Y"
    if dir_code == "X":
        h_coords = list(info.grid.x_coords_m)
        h_labels = list(info.grid.x_labels)
        h_spans = list(info.grid.x_spans_m)
        dir_title = "Phương X (Mặt tiền)"
    else:
        h_coords = list(info.grid.y_coords_m)
        h_labels = list(info.grid.y_labels)
        h_spans = list(info.grid.y_spans_m)
        dir_title = "Phương Y (Chiều sâu)"

    max_h = max(h_coords[-1], 1.0) if h_coords else 4.5
    neck_h_m = max(0.0, round(float(getattr(info.soil, "foundation_neck_height_m", 1.0) or 0.0), 3))

    z_levels: List[float] = [0.0]
    for st_cfg in info.stories:
        z_levels.append(round(z_levels[-1] + float(st_cfg.height_m), 3))
    max_z = z_levels[-1]
    min_z = -neck_h_m if neck_h_m > 1e-4 else 0.0
    total_z = max(max_z - min_z, 1.0)

    span_ref = max(max_h, total_z, 3.0)
    pad = span_ref * 0.16

    if dark_bg:
        axis_line_c = "rgba(239, 68, 68, 0.58)"
        bubble_c = "#F87171"
        lvl_line_c = "rgba(56, 189, 248, 0.65)"
        datum_line_c = "#FACC15"
        neck_line_c = "rgba(251, 113, 133, 0.72)"
        dim_c = "#94A3B8"
        band_lbl_c = "rgba(148, 163, 184, 0.85)"
        cos_txt_c = "#E2E8F0"
    else:
        axis_line_c = "rgba(220, 38, 38, 0.52)"
        bubble_c = "#B91C1C"
        lvl_line_c = "rgba(2, 132, 199, 0.62)"
        datum_line_c = "#B45309"
        neck_line_c = "rgba(225, 29, 72, 0.68)"
        dim_c = "#334155"
        band_lbl_c = "#64748B"
        cos_txt_c = "#0F172A"

    fig = go.Figure()

    # 1. Đường trục đứng nét chấm gạch AutoCAD & vòng tròn ký hiệu trục phía trên
    gx: List[float | None] = []
    gy: List[float | None] = []
    bx: List[float | None] = []
    by: List[float | None] = []
    r_bub = min(0.38, max(0.22, span_ref * 0.034))
    z_bub_top = max_z + pad * 0.90
    z_axis_bot = min_z - pad * 0.42

    for x_val, lbl in zip(h_coords, h_labels):
        gx.extend([x_val, x_val, None])
        gy.extend([z_axis_bot, z_bub_top - r_bub, None])
        _append_cad_axis_bubble(bx, by, fig, x_val, z_bub_top, r_bub, lbl, bubble_c)

    fig.add_trace(
        go.Scatter(
            x=gx,
            y=gy,
            mode="lines",
            line=dict(color=axis_line_c, width=1.15, dash="dashdot"),
            showlegend=False,
            hoverinfo="skip",
        )
    )
    bub_path = _lines_to_svg_path(bx, by)
    if bub_path:
        fig.add_shape(type="path", path=bub_path, line=dict(color=bubble_c, width=1.25))

    # 2. Danh sách các mức cao độ ngang (Cổ móng, ±0.00 và đỉnh Tầng 1..N)
    first_st_name = info.stories[0].name if info.stories else "Tầng 1"
    level_specs: List[Tuple[float, str, str, str, float, str]] = []
    # Tuple: (z_m, cos_txt, short_name, line_color, line_width, hover_text)
    if neck_h_m > 1e-4:
        level_specs.append(
            (
                -neck_h_m,
                f"-{neck_h_m:.2f}",
                "Đáy Cổ móng",
                neck_line_c,
                1.25,
                f"Đáy Cổ móng / Mặt móng | Cao độ: -{neck_h_m:.2f} m | H_cổ = {neck_h_m:.2f} m",
            )
        )
    level_specs.append(
        (
            0.0,
            "±0.00",
            f"Nền {first_st_name} (ĐK)",
            datum_line_c,
            1.65,
            f"Cốt nền ±0.00 m | Đỉnh Cổ móng & Đà kiềng | Sàn nền {first_st_name}",
        )
    )
    for s_idx, st_cfg in enumerate(info.stories):
        zv = z_levels[s_idx + 1]
        if s_idx == len(info.stories) - 1:
            lv_nm = "Tầng Mái"
        else:
            lv_nm = info.stories[s_idx + 1].name
        level_specs.append(
            (
                zv,
                f"+{zv:.2f}",
                lv_nm,
                lvl_line_c,
                1.2,
                f"{st_cfg.name} | Chiều cao H = {st_cfg.height_m:.2f} m | Cao độ đỉnh: +{zv:.2f} m",
            )
        )

    x_lvl_left = -pad * 0.72
    x_lvl_right = max_h + pad * 0.42
    tri_h = min(0.30, max(0.15, span_ref * 0.022))
    tri_w = tri_h * 0.75
    x_tri = x_lvl_left + tri_w * 0.4

    tri_x: List[float | None] = []
    tri_y: List[float | None] = []
    hov_x: List[float] = []
    hov_y: List[float] = []
    hov_t: List[str] = []

    for zv, cos_txt, lv_nm, l_col, l_w, h_txt in level_specs:
        dash_style = "solid" if abs(zv) < 1e-4 else "dash"
        fig.add_shape(
            type="line",
            x0=x_lvl_left,
            y0=zv,
            x1=x_lvl_right,
            y1=zv,
            line=dict(color=l_col, width=l_w, dash=dash_style),
        )
        # Ký hiệu tam giác cos cao độ chuẩn bản vẽ xây dựng
        tri_x.extend([x_tri, x_tri - tri_w, x_tri + tri_w, x_tri, None])
        tri_y.extend([zv, zv + tri_h, zv + tri_h, zv, None])

        txt_col = datum_line_c if abs(zv) < 1e-4 else (neck_line_c if zv < -1e-4 else cos_txt_c)
        fig.add_annotation(
            x=x_lvl_left - tri_w * 0.45,
            y=zv,
            text=f"<b>{cos_txt}</b>  {lv_nm}",
            showarrow=False,
            xanchor="right",
            yanchor="middle",
            font=dict(family="Consolas, Arial, sans-serif", size=9.3, color=txt_col),
        )
        hov_x.append(0.5 * max_h)
        hov_y.append(zv)
        hov_t.append(h_txt)

    tri_path = _lines_to_svg_path(tri_x, tri_y)
    if tri_path:
        fig.add_shape(type="path", path=tri_path, line=dict(color=datum_line_c, width=1.15))

    # Nhãn tên từng tầng nằm nhẹ ở tâm khoảng tầng để dễ đối chiếu trực quan
    if neck_h_m > 1e-4:
        fig.add_annotation(
            x=0.5 * max_h,
            y=-0.5 * neck_h_m,
            text=f"Cổ móng (H = {int(round(neck_h_m * 1000))})",
            showarrow=False,
            font=dict(family="Consolas, Arial, sans-serif", size=9.0, color=neck_line_c),
        )
    for s_idx, st_cfg in enumerate(info.stories):
        z_mid = 0.5 * (z_levels[s_idx] + z_levels[s_idx + 1])
        fig.add_annotation(
            x=0.5 * max_h,
            y=z_mid,
            text=f"{st_cfg.name} (H = {int(round(float(st_cfg.height_m) * 1000))})",
            showarrow=False,
            font=dict(family="Consolas, Arial, sans-serif", size=9.2, color=band_lbl_c),
        )

    fig.add_trace(
        go.Scatter(
            x=hov_x,
            y=hov_y,
            mode="markers",
            marker=dict(size=7, color="rgba(0,0,0,0)"),
            showlegend=False,
            hovertext=hov_t,
            hoverinfo="text",
        )
    )

    # 3. Chuỗi kích thước AutoCAD (mm): nhịp ngang phía dưới & chiều cao tầng 2 lớp phía bên phải
    dim_x: List[float | None] = []
    dim_y: List[float | None] = []
    tick = pad * 0.085

    y_dim1 = min_z - pad * 0.54
    y_dim2 = min_z - pad * 0.96
    for i in range(len(h_spans)):
        _append_cad_dim_h(dim_x, dim_y, fig, h_coords[i], h_coords[i + 1], y_dim1, min_z - 0.08, tick, dim_c, font_size=9.5)
    if len(h_spans) > 1:
        _append_cad_dim_h(dim_x, dim_y, fig, 0.0, max_h, y_dim2, y_dim1, tick, dim_c, font_size=9.5)

    x_dim1 = max_h + pad * 0.56
    x_dim2 = max_h + pad * 0.98
    all_z_dim = ([-neck_h_m] if neck_h_m > 1e-4 else []) + z_levels
    for j in range(len(all_z_dim) - 1):
        _append_cad_dim_v(dim_x, dim_y, fig, all_z_dim[j], all_z_dim[j + 1], x_dim1, max_h + 0.08, tick, dim_c, font_size=9.2)
    if len(z_levels) > 2:
        _append_cad_dim_v(dim_x, dim_y, fig, 0.0, max_z, x_dim2, x_dim1, tick, dim_c, font_size=9.5)

    dim_path = _lines_to_svg_path(dim_x, dim_y)
    if dim_path:
        fig.add_shape(type="path", path=dim_path, line=dict(color=dim_c, width=0.95))

    neck_lbl = f" • Cổ móng {int(round(neck_h_m * 1000))} mm" if neck_h_m > 1e-4 else ""
    title_str = (
        f"Lưới Cao độ Mặt đứng — {dir_title} "
        f"({info.num_stories} tầng, H = {int(round(max_z * 1000))} mm{neck_lbl})"
    )
    apply_high_contrast_theme(
        fig,
        title_str,
        height=height,
        dark_bg=dark_bg,
        uirevision=f"master-grid-elev-{dir_code}-{int(dark_bg)}",
    )
    left_pad = max(pad * 2.55, span_ref * 0.44)
    right_pad = max(pad * 1.48, span_ref * 0.25)
    fig.update_xaxes(range=[-left_pad, max_h + right_pad], visible=False, scaleanchor="y", scaleratio=1)
    fig.update_yaxes(range=[min_z - pad * 1.32, max_z + pad * 1.38], visible=False)
    return fig


def plot_ground_tie_beam_plan(
    info: ProjectInfo,
    height: int = 560,
    dark_bg: bool = True,
    show_beam_labels: bool = True,
    show_col_labels: bool = False,
) -> go.Figure:
    """Vẽ Mặt bằng Kết cấu Tầng 1 — Hệ Đà kiềng / Giằng móng (Cốt ±0.00) chuẩn CAD."""
    from models.project_model import get_effective_tie_beam_dims, make_column_axis_id

    x_coords = info.grid.x_coords_m
    y_coords = info.grid.y_coords_m
    x_labels = info.grid.x_labels
    y_labels = info.grid.y_labels
    max_x, max_y = x_coords[-1], y_coords[-1]
    pad = max(1.3, 0.20 * max(max_x, max_y))

    dk_b, dk_h = get_effective_tie_beam_dims(info)
    dk_w_m = max(0.16, dk_b / 1000.0)
    dk_enabled = bool(getattr(info.soil, "tie_beam_enabled", True))
    neck_h = float(getattr(info.soil, "foundation_neck_height_m", 1.0) or 0.0)
    t1_story = info.stories[0] if info.stories else None

    if dark_bg:
        grid_c = "rgba(148,163,184,0.45)"
        dk_x_c = "#F59E0B"
        dk_y_c = "#10B981"
        col_c = "#38BDF8"
        slab_fill = "rgba(30, 58, 138, 0.22)"
        txt_c = "#F8FAFC"
        lbl_bg = "rgba(15,23,42,0.88)"
        dim_c = "#94A3B8"
        bub_c = "#EF4444"
    else:
        grid_c = "rgba(100,116,139,0.55)"
        dk_x_c = "#B45309"
        dk_y_c = "#047857"
        col_c = "#0284C7"
        slab_fill = "rgba(219, 234, 254, 0.45)"
        txt_c = "#0F172A"
        lbl_bg = "rgba(255,255,255,0.92)"
        dim_c = "#475569"
        bub_c = "#DC2626"

    fig = go.Figure()

    # Nền bê tông Tầng 1 (±0.00)
    fig.add_shape(
        type="rect",
        x0=0.0, y0=0.0, x1=max_x, y1=max_y,
        fillcolor=slab_fill,
        line=dict(color=grid_c, width=1, dash="dot"),
        layer="below",
    )

    # Lưới trục & ký hiệu đầu trục
    for xc, xl in zip(x_coords, x_labels):
        fig.add_shape(type="line", x0=xc, y0=-pad * 0.45, x1=xc, y1=max_y + pad * 0.65, line=dict(color=grid_c, width=1, dash="dashdot"))
        fig.add_annotation(
            x=xc, y=max_y + pad * 0.82, text=f"<b>{xl}</b>", showarrow=False,
            font=dict(size=11, color=bub_c), bgcolor=lbl_bg, bordercolor=bub_c, borderwidth=1.5, borderpad=3,
        )
    for yc, yl in zip(y_coords, y_labels):
        fig.add_shape(type="line", x0=-pad * 0.65, y0=yc, x1=max_x + pad * 0.45, y1=yc, line=dict(color=grid_c, width=1, dash="dashdot"))
        fig.add_annotation(
            x=-pad * 0.82, y=yc, text=f"<b>{yl}</b>", showarrow=False,
            font=dict(size=11, color=bub_c), bgcolor=lbl_bg, bordercolor=bub_c, borderwidth=1.5, borderpad=3,
        )

    # Hệ Đà kiềng / Giằng móng phương X (DK-X) & phương Y (DK-Y)
    n_dk_x, n_dk_y = 0, 0
    if dk_enabled:
        half_w = dk_w_m / 2.0
        for iy, yc in enumerate(y_coords):
            yl = y_labels[iy]
            for ix in range(len(info.grid.x_spans_m)):
                x0, x1 = x_coords[ix], x_coords[ix + 1]
                n_dk_x += 1
                fig.add_shape(
                    type="rect",
                    x0=x0, y0=yc - half_w, x1=x1, y1=yc + half_w,
                    fillcolor="rgba(245,158,11,0.22)",
                    line=dict(color=dk_x_c, width=2.0),
                )
                if show_beam_labels:
                    fig.add_annotation(
                        x=0.5 * (x0 + x1), y=yc + half_w + 0.22,
                        text=f"DK-{yl}({x_labels[ix]}-{x_labels[ix+1]}) ({dk_b}×{dk_h})",
                        showarrow=False, font=dict(size=9.5, color=dk_x_c),
                        bgcolor=lbl_bg, borderpad=1.5,
                    )

        is_strip = info.soil.foundation_type == "Móng băng"
        for ix, xc in enumerate(x_coords):
            xl = x_labels[ix]
            for iy in range(len(info.grid.y_spans_m)):
                y0, y1 = y_coords[iy], y_coords[iy + 1]
                n_dk_y += 1
                fig.add_shape(
                    type="rect",
                    x0=xc - half_w, y0=y0, x1=xc + half_w, y1=y1,
                    fillcolor="rgba(16,185,129,0.20)",
                    line=dict(color=dk_y_c, width=1.8, dash="dash" if is_strip else "solid"),
                )
                if show_beam_labels:
                    off_x = -(half_w + 0.24) if ix == 0 else (half_w + 0.24)
                    fig.add_annotation(
                        x=xc + off_x, y=0.5 * (y0 + y1),
                        text=f"DK-{xl}({y_labels[iy]}-{y_labels[iy+1]}) ({dk_b}×{dk_h})",
                        showarrow=False, textangle=-90,
                        font=dict(size=9.0, color=dk_y_c),
                        bgcolor=lbl_bg, borderpad=1.5,
                    )

    # Nhãn nền Tầng 1 giữa các ô
    for ix, lx in enumerate(info.grid.x_spans_m):
        for iy, ly in enumerate(info.grid.y_spans_m):
            fig.add_annotation(
                x=0.5 * (x_coords[ix] + x_coords[ix + 1]),
                y=0.5 * (y_coords[iy] + y_coords[iy + 1]),
                text="<b>Nền Tầng 1</b><br>Cốt ±0.00",
                showarrow=False,
                font=dict(size=9.5, color=dim_c),
            )

    # Cột / Cổ móng tại các giao trục
    for xc, xl in zip(x_coords, x_labels):
        for yc, yl in zip(y_coords, y_labels):
            ax = make_column_axis_id(xl, yl)
            cb, ch = info.get_column_section_mm(t1_story, ax) if t1_story is not None else (200, 300)
            hx = max(0.11, (ch / 1000.0) / 2.0)
            hy = max(0.11, (cb / 1000.0) / 2.0)
            fig.add_shape(
                type="rect",
                x0=xc - hx, y0=yc - hy, x1=xc + hx, y1=yc + hy,
                fillcolor=col_c, line=dict(color=txt_c, width=1.2),
            )
            if show_col_labels:
                fig.add_annotation(
                    x=xc, y=yc - hy - 0.22,
                    text=f"C-{ax} ({cb}×{ch})",
                    showarrow=False, font=dict(size=8.8, color=col_c),
                    bgcolor=lbl_bg, borderpad=1.2,
                )

    # Kích thước nhịp (mm)
    dim_y_pos = -pad * 0.60
    for ix, lx in enumerate(info.grid.x_spans_m):
        fig.add_annotation(
            x=0.5 * (x_coords[ix] + x_coords[ix + 1]), y=dim_y_pos,
            text=f"{int(round(lx * 1000))}", showarrow=False,
            font=dict(size=10, color=dim_c),
        )
    dim_x_pos = max_x + pad * 0.58
    for iy, ly in enumerate(info.grid.y_spans_m):
        fig.add_annotation(
            x=dim_x_pos, y=0.5 * (y_coords[iy] + y_coords[iy + 1]),
            text=f"{int(round(ly * 1000))}", showarrow=False, textangle=-90,
            font=dict(size=10, color=dim_c),
        )

    fig.add_trace(go.Scatter(x=[None], y=[None], mode="lines", line=dict(color=dk_x_c, width=3), name=f"Giằng móng / ĐK phương X ({dk_b}×{dk_h})"))
    fig.add_trace(go.Scatter(x=[None], y=[None], mode="lines", line=dict(color=dk_y_c, width=3), name=f"Giằng móng / ĐK phương Y ({dk_b}×{dk_h})"))
    fig.add_trace(go.Scatter(x=[None], y=[None], mode="markers", marker=dict(symbol="square", size=10, color=col_c), name=f"Cổ cột Tầng 1 (H_cổ={neck_h:.2f}m)"))

    title_str = f"MB Kết cấu CAD — Tầng 1: Hệ Đà kiềng / Giằng móng (Cốt ±0.00 | {dk_b}×{dk_h} mm • {n_dk_x + n_dk_y} đoạn DK)"
    apply_high_contrast_theme(fig, title_str, height=height, dark_bg=dark_bg, uirevision=f"ground-dk-{int(dark_bg)}")
    fig.update_xaxes(range=[-pad * 1.30, max_x + pad * 1.35], visible=False, scaleanchor="y", scaleratio=1)
    fig.update_yaxes(range=[-pad * 1.15, max_y + pad * 1.25], visible=False)
    return fig
