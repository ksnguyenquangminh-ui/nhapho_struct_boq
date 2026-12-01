"""
utils/layered_plan_2d.py
Bản vẽ mặt bằng 2D tách lớp riêng cho từng tab của Bước 1 (Cột, Dầm, Sàn, Cầu thang)
và bản vẽ Phần ngầm phong cách AutoCAD theo TCVN (Móng - Giằng móng - Đà kiềng).
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Sequence, Tuple
import plotly.graph_objects as go

from models.substructure_model import (
    ResolvedSubstructure,
    default_x_labels,
    default_y_labels,
)

# Bảng màu CAD nền tối (tương thích chủ đề Nguyễn Gia Dark)
CAD_BG = "#0B0F14"
CAD_GRID = "rgba(180, 195, 215, 0.35)"
CAD_GRID_FAINT = "rgba(140, 155, 175, 0.22)"
CAD_DIM = "#8FA3BF"
CAD_TEXT = "#E9ECEF"
CAD_AXIS_BUBBLE_BG = "#141B24"
CAD_AXIS_BUBBLE_LINE = "#74C0FC"

CAD_COL_FILL = "rgba(77, 171, 247, 0.85)"
CAD_COL_LINE = "#D0EBFF"
CAD_BEAM_LINE = "#FFD43B"
CAD_BEAM_FILL = "rgba(255, 212, 59, 0.14)"
CAD_SLAB_LINE = "#63E6BE"
CAD_SLAB_FILL = "rgba(56, 217, 169, 0.14)"
CAD_STAIR_LINE = "#FF8787"
CAD_STAIR_FILL = "rgba(255, 107, 107, 0.18)"

# Màu Phần ngầm chuẩn CAD phân biệt rõ 3 đối tượng
CAD_FOOTING_LINE = "#F8F9FA"
CAD_FOOTING_FILL = "rgba(248, 249, 250, 0.08)"
CAD_PILE_LINE = "#74C0FC"
CAD_TIE_LINE = "#38D9A9"         # Giằng móng: nét liền cyan/xanh ngọc
CAD_TIE_FILL = "rgba(56, 217, 169, 0.15)"
CAD_PLINTH_LINE = "#FFA94D"      # Đà kiềng: nét đứt cam phân biệt cao độ
CAD_PLINTH_FILL = "rgba(255, 169, 77, 0.10)"


def _cum_coords(spans: Sequence[float]) -> List[float]:
    coords = [0.0]
    acc = 0.0
    for s in spans:
        acc += float(s)
        coords.append(round(acc, 6))
    return coords


def _fmt_elev(z_m: float) -> str:
    if abs(z_m) <= 1e-6:
        return "±0.000"
    return f"{z_m:+.3f}"


def _add_rect(
    fig: go.Figure,
    x0: float,
    y0: float,
    x1: float,
    y1: float,
    line_color: str,
    fill_color: str = "rgba(0,0,0,0)",
    line_width: float = 1.5,
    dash: str = "solid",
    name: str = "",
    hover: Optional[str] = None,
    layer_tag: str = "",
    showlegend: bool = False,
    legendgroup: str = "",
) -> None:
    trace_kwargs: Dict[str, Any] = dict(
        x=[x0, x1, x1, x0, x0],
        y=[y0, y0, y1, y1, y0],
        mode="lines",
        fill="toself",
        fillcolor=fill_color,
        line=dict(color=line_color, width=line_width, dash=dash),
        name=name,
        showlegend=showlegend,
        legendgroup=legendgroup,
        meta={"layer": layer_tag},
    )
    if hover:
        trace_kwargs["hoverinfo"] = "text"
        trace_kwargs["hoveron"] = "fills+points"
        trace_kwargs["text"] = hover
        trace_kwargs["hovertemplate"] = "%{text}<extra></extra>"
    else:
        trace_kwargs["hoverinfo"] = "skip"
    fig.add_trace(go.Scatter(**trace_kwargs))


def _add_hover_hit_points(
    fig: go.Figure,
    xs: List[float],
    ys: List[float],
    texts: List[str],
    marker_size: int = 16,
) -> None:
    """Them lop diem bat chuot vo hinh de khi re chuot gan cau kien se hien ngay thong so."""
    if not xs:
        return
    fig.add_trace(
        go.Scatter(
            x=xs,
            y=ys,
            mode="markers",
            marker=dict(size=marker_size, color="rgba(0,0,0,0)", line=dict(width=0)),
            text=texts,
            hovertemplate="%{text}<extra></extra>",
            hoverinfo="text",
            showlegend=False,
            meta={"layer": "hover_hit"},
        )
    )


def _add_beam_double_line(
    fig: go.Figure,
    x1: float,
    y1: float,
    x2: float,
    y2: float,
    width_m: float,
    line_color: str,
    fill_color: str,
    line_width: float = 1.6,
    dash: str = "solid",
    name: str = "",
    hover: Optional[str] = None,
    layer_tag: str = "beam",
    showlegend: bool = False,
    legendgroup: str = "",
) -> None:
    """Vẽ thân dầm/giằng/đà kiềng bằng nét đôi đúng bề rộng thiết kế b (m)."""
    dx, dy = x2 - x1, y2 - y1
    length = math.hypot(dx, dy)
    if length <= 1e-6:
        return

    nx, ny = -dy / length, dx / length
    half_w = max(width_m / 2.0, 0.06)

    px = [
        x1 + nx * half_w,
        x2 + nx * half_w,
        x2 - nx * half_w,
        x1 - nx * half_w,
        x1 + nx * half_w,
    ]
    py = [
        y1 + ny * half_w,
        y2 + ny * half_w,
        y2 - ny * half_w,
        y1 - ny * half_w,
        y1 + ny * half_w,
    ]

    trace_kwargs: Dict[str, Any] = dict(
        x=px,
        y=py,
        mode="lines",
        fill="toself",
        fillcolor=fill_color,
        line=dict(color=line_color, width=line_width, dash=dash),
        name=name,
        showlegend=showlegend,
        legendgroup=legendgroup,
        meta={"layer": layer_tag},
    )
    if hover:
        trace_kwargs["hoverinfo"] = "text"
        trace_kwargs["hoveron"] = "fills+points"
        trace_kwargs["text"] = hover
        trace_kwargs["hovertemplate"] = "%{text}<extra></extra>"
    else:
        trace_kwargs["hoverinfo"] = "skip"
    fig.add_trace(go.Scatter(**trace_kwargs))


def _add_cad_grid_and_dims(
    fig: go.Figure,
    x_coords: List[float],
    y_coords: List[float],
    x_labels: List[str],
    y_labels: List[str],
    faint: bool = False,
    show_dims: bool = True,
) -> Tuple[float, float, float, float]:
    """
    Vẽ lưới trục nét gạch chấm chuẩn AutoCAD TCVN 5898:1995, bong bóng trục
    và 2 lớp đường kích thước có đường gióng + gạch chéo 45° (đơn vị mm).
    Trả về khung bao (xmin, xmax, ymin, ymax).
    """
    x_min, x_max = min(x_coords), max(x_coords)
    y_min, y_max = min(y_coords), max(y_coords)
    span_ref = max(x_max - x_min, y_max - y_min, 4.0)

    ext = max(0.85, span_ref * 0.095)
    dim1_off = ext + max(0.55, span_ref * 0.055)
    dim2_off = dim1_off + max(0.58, span_ref * 0.058)
    bubble_off = dim2_off + max(0.62, span_ref * 0.065) if show_dims else ext + 0.60
    tick = max(0.11, span_ref * 0.012)
    ext_over = tick * 1.35

    grid_color = CAD_GRID_FAINT if faint else CAD_GRID

    # 1. Đường trục đứng (phương Y - gắn nhãn 1, 2, 3...)
    gx, gy = [], []
    for xv in x_coords:
        gx.extend([xv, xv, None])
        gy.extend([y_min - bubble_off + 0.25, y_max + ext, None])
    fig.add_trace(
        go.Scatter(
            x=gx,
            y=gy,
            mode="lines",
            line=dict(color=grid_color, width=0.95, dash="dashdot"),
            hoverinfo="skip",
            showlegend=False,
            meta={"layer": "grid"},
        )
    )

    # 2. Đường trục ngang (phương X - gắn nhãn A, B, C...)
    hx, hy = [], []
    for yv in y_coords:
        hx.extend([x_min - bubble_off + 0.25, x_max + ext, None])
        hy.extend([yv, yv, None])
    fig.add_trace(
        go.Scatter(
            x=hx,
            y=hy,
            mode="lines",
            line=dict(color=grid_color, width=0.95, dash="dashdot"),
            hoverinfo="skip",
            showlegend=False,
            meta={"layer": "grid"},
        )
    )

    # 3. Bong bóng đánh số trục (mặt dưới cho trục 1,2,3 và mặt trái cho trục A,B,C)
    fig.add_trace(
        go.Scatter(
            x=x_coords,
            y=[y_min - bubble_off] * len(x_coords),
            mode="markers+text",
            text=x_labels,
            textposition="middle center",
            textfont=dict(color="#E7F5FF", size=11, family="Consolas, monospace"),
            marker=dict(
                size=24,
                color=CAD_AXIS_BUBBLE_BG,
                line=dict(color=CAD_AXIS_BUBBLE_LINE, width=1.4),
            ),
            hoverinfo="skip",
            showlegend=False,
            meta={"layer": "grid_bubble"},
        )
    )
    fig.add_trace(
        go.Scatter(
            x=[x_min - bubble_off] * len(y_coords),
            y=y_coords,
            mode="markers+text",
            text=y_labels,
            textposition="middle center",
            textfont=dict(color="#E7F5FF", size=11, family="Consolas, monospace"),
            marker=dict(
                size=24,
                color=CAD_AXIS_BUBBLE_BG,
                line=dict(color=CAD_AXIS_BUBBLE_LINE, width=1.4),
            ),
            hoverinfo="skip",
            showlegend=False,
            meta={"layer": "grid_bubble"},
        )
    )

    if show_dims:
        dx_lines: List[Optional[float]] = []
        dy_lines: List[Optional[float]] = []
        tx_lines: List[Optional[float]] = []
        ty_lines: List[Optional[float]] = []

        # Lớp dim 1 & 2 theo phương X (nằm dưới)
        y_d1 = y_min - dim1_off
        y_d2 = y_min - dim2_off
        dx_lines.extend([x_min - ext_over, x_max + ext_over, None, x_min - ext_over, x_max + ext_over, None])
        dy_lines.extend([y_d1, y_d1, None, y_d2, y_d2, None])

        # Đường gióng (extension lines) & gạch chéo 45° chuẩn AutoCAD TCVN
        for xv in x_coords:
            dx_lines.extend([xv, xv, None])
            dy_lines.extend([y_min - ext * 0.45, y_d1 - ext_over, None])
            tx_lines.extend([xv - tick, xv + tick, None])
            ty_lines.extend([y_d1 - tick, y_d1 + tick, None])
        for xv in (x_min, x_max):
            dx_lines.extend([xv, xv, None])
            dy_lines.extend([y_d1, y_d2 - ext_over, None])
            tx_lines.extend([xv - tick, xv + tick, None])
            ty_lines.extend([y_d2 - tick, y_d2 + tick, None])

        for i in range(len(x_coords) - 1):
            span_mm = int(round((x_coords[i + 1] - x_coords[i]) * 1000))
            fig.add_annotation(
                x=(x_coords[i] + x_coords[i + 1]) / 2.0,
                y=y_d1,
                yanchor="bottom",
                yshift=5,
                text=f"{span_mm}",
                showarrow=False,
                font=dict(size=10, color=CAD_DIM, family="Consolas, monospace"),
            )
        total_x_mm = int(round((x_max - x_min) * 1000))
        fig.add_annotation(
            x=(x_min + x_max) / 2.0,
            y=y_d2,
            yanchor="bottom",
            yshift=5,
            text=f"{total_x_mm}",
            showarrow=False,
            font=dict(size=10, color="#A5D8FF", family="Consolas, monospace"),
        )

        # Lớp dim 1 & 2 theo phương Y (nằm trái)
        x_d1 = x_min - dim1_off
        x_d2 = x_min - dim2_off
        dx_lines.extend([x_d1, x_d1, None, x_d2, x_d2, None])
        dy_lines.extend([y_min - ext_over, y_max + ext_over, None, y_min - ext_over, y_max + ext_over, None])

        for yv in y_coords:
            dx_lines.extend([x_min - ext * 0.45, x_d1 - ext_over, None])
            dy_lines.extend([yv, yv, None])
            tx_lines.extend([x_d1 - tick, x_d1 + tick, None])
            ty_lines.extend([yv - tick, yv + tick, None])
        for yv in (y_min, y_max):
            dx_lines.extend([x_d1, x_d2 - ext_over, None])
            dy_lines.extend([yv, yv, None])
            tx_lines.extend([x_d2 - tick, x_d2 + tick, None])
            ty_lines.extend([yv - tick, yv + tick, None])

        for i in range(len(y_coords) - 1):
            span_mm = int(round((y_coords[i + 1] - y_coords[i]) * 1000))
            fig.add_annotation(
                x=x_d1,
                y=(y_coords[i] + y_coords[i + 1]) / 2.0,
                xanchor="center",
                yanchor="middle",
                xshift=-10,
                text=f"{span_mm}",
                textangle=-90,
                showarrow=False,
                font=dict(size=10, color=CAD_DIM, family="Consolas, monospace"),
            )
        total_y_mm = int(round((y_max - y_min) * 1000))
        fig.add_annotation(
            x=x_d2,
            y=(y_min + y_max) / 2.0,
            xanchor="center",
            yanchor="middle",
            xshift=-10,
            text=f"{total_y_mm}",
            textangle=-90,
            showarrow=False,
            font=dict(size=10, color="#A5D8FF", family="Consolas, monospace"),
        )

        fig.add_trace(
            go.Scatter(
                x=dx_lines,
                y=dy_lines,
                mode="lines",
                line=dict(color=CAD_DIM, width=0.95),
                hoverinfo="skip",
                showlegend=False,
                meta={"layer": "dim"},
            )
        )
        fig.add_trace(
            go.Scatter(
                x=tx_lines,
                y=ty_lines,
                mode="lines",
                line=dict(color="#CED4DA", width=1.65),
                hoverinfo="skip",
                showlegend=False,
                meta={"layer": "dim_tick"},
            )
        )

    pad_extra = max(0.75, span_ref * 0.085)
    return (
        x_min - bubble_off - pad_extra,
        x_max + ext + pad_extra,
        y_min - bubble_off - pad_extra,
        y_max + ext + pad_extra,
    )


def _apply_cad_layout(
    fig: go.Figure,
    title: str,
    bounds: Tuple[float, float, float, float],
    height: int = 560,
    show_legend: bool = False,
) -> go.Figure:
    x0, x1, y0, y1 = bounds
    fig.update_layout(
        title=dict(
            text=title,
            x=0.02,
            y=0.97,
            font=dict(size=14, color="#E9ECEF", family="Consolas, Segoe UI, sans-serif"),
        ),
        paper_bgcolor=CAD_BG,
        plot_bgcolor=CAD_BG,
        height=height,
        margin=dict(l=16, r=16, t=48, b=16),
        hovermode="closest",
        hoverdistance=36,
        hoverlabel=dict(
            bgcolor="#141B24",
            bordercolor="#74C0FC",
            font=dict(color="#F8F9FA", size=12, family="Consolas, Segoe UI, sans-serif"),
            align="left",
        ),
        showlegend=show_legend,
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=-0.06,
            xanchor="center",
            x=0.5,
            bgcolor="rgba(11,15,20,0.85)",
            font=dict(color="#DEE2E6", size=11),
        ),
        xaxis=dict(
            range=[x0, x1],
            showgrid=False,
            zeroline=False,
            showticklabels=False,
            fixedrange=False,
        ),
        yaxis=dict(
            range=[y0, y1],
            scaleanchor="x",
            scaleratio=1,
            showgrid=False,
            zeroline=False,
            showticklabels=False,
            fixedrange=False,
        ),
    )
    return fig


def _draw_stair_cad_plan(fig: go.Figure, stair: Dict[str, Any]) -> None:
    """
    Vẽ chi tiết mặt bằng CAD cho Ô Cầu thang theo đúng kiểu thang & mọi thông số nhập:
    - 1 vế thẳng | 2 vế chữ U | 2 vế chữ L (90°) | 3 vế chữ U | Bậc quạt / Xoắn.
    - Xoay tức thì theo Phương vế thang (Dọc Y / Ngang X).
    - Hỗ trợ hover chi tiết toàn bộ thông số khi đưa chuột gần ô cầu thang.
    """
    sx0, sy0 = float(stair.get("x0_m", 0.0)), float(stair.get("y0_m", 0.0))
    sx1, sy1 = float(stair.get("x1_m", 2.5)), float(stair.get("y1_m", 2.2))
    raw_code = str(stair.get("stair_type_code", "2_ve_chu_U") or "2_ve_chu_U")
    code = raw_code.lower()
    span_dir = str(stair.get("span_direction", "Y") or "Y").upper()

    hs_mm = int(stair.get("thickness_mm", 130) or 130)
    n_steps = max(4, int(stair.get("num_steps", 21) or 21))
    tread_mm = float(stair.get("tread_mm", 260.0) or 260.0)
    flight_w = float(stair.get("flight_width_m", float(stair.get("flight_width_mm", 1100)) / 1000.0) or 1.1)
    landing_w = float(stair.get("landing_width_m", 1.1) or 1.1)
    dcn_h_mm = int(stair.get("landing_beam_h_mm", 300) or 300)
    f1_steps = max(2, int(stair.get("flight1_steps", max(2, n_steps // 2)) or max(2, n_steps // 2)))
    mid_steps = max(1, int(stair.get("middle_flight_steps", 3) or 3))

    # Hệ tọa độ cục bộ (u: dọc theo phương vế chính [0..L], v: vuông góc [0..W])
    if span_dir == "X":
        L = max(0.6, sx1 - sx0)
        W = max(0.6, sy1 - sy0)
        def to_xy(u: float, v: float) -> Tuple[float, float]:
            return (sx0 + u, sy0 + v)
    else:
        L = max(0.6, sy1 - sy0)
        W = max(0.6, sx1 - sx0)
        def to_xy(u: float, v: float) -> Tuple[float, float]:
            return (sx0 + v, sy0 + u)

    line_col = CAD_STAIR_LINE
    fill_col = CAD_STAIR_FILL
    tread_col = "rgba(255, 135, 135, 0.78)"
    arrow_col = "#FFE066"
    dcn_col = "#74C0FC"

    def add_uv_poly(uv_pts: List[Tuple[float, float]], fcol: str, lcol: str = line_col, lw_px: float = 1.6, dash: str = "solid", tag: str = "stair") -> None:
        xs_p = [to_xy(u, v)[0] for u, v in uv_pts] + [to_xy(uv_pts[0][0], uv_pts[0][1])[0]]
        ys_p = [to_xy(u, v)[1] for u, v in uv_pts] + [to_xy(uv_pts[0][0], uv_pts[0][1])[1]]
        fig.add_trace(
            go.Scatter(
                x=xs_p,
                y=ys_p,
                mode="lines",
                fill="toself",
                fillcolor=fcol,
                line=dict(color=lcol, width=lw_px, dash=dash),
                hoverinfo="skip",
                showlegend=False,
                meta={"layer": tag},
            )
        )

    def add_uv_segments(segs: List[Tuple[Tuple[float, float], Tuple[float, float]]], col: str, lw_px: float = 1.1, dash: str = "solid", tag: str = "stair_treads") -> None:
        if not segs:
            return
        xs_s: List[Optional[float]] = []
        ys_s: List[Optional[float]] = []
        for (u1, v1), (u2, v2) in segs:
            x1, y1 = to_xy(u1, v1)
            x2, y2 = to_xy(u2, v2)
            xs_s.extend([x1, x2, None])
            ys_s.extend([y1, y2, None])
        fig.add_trace(
            go.Scatter(
                x=xs_s,
                y=ys_s,
                mode="lines",
                line=dict(color=col, width=lw_px, dash=dash),
                hoverinfo="skip",
                showlegend=False,
                meta={"layer": tag},
            )
        )

    def add_uv_arrow_path(uv_path: List[Tuple[float, float]]) -> None:
        if len(uv_path) < 2:
            return
        pts = [to_xy(u, v) for u, v in uv_path]
        fig.add_trace(
            go.Scatter(
                x=[p[0] for p in pts],
                y=[p[1] for p in pts],
                mode="lines",
                line=dict(color=arrow_col, width=2.0),
                hoverinfo="skip",
                showlegend=False,
                meta={"layer": "stair_arrow"},
            )
        )
        x1, y1 = pts[-2]
        x2, y2 = pts[-1]
        dx, dy = x2 - x1, y2 - y1
        dl = math.hypot(dx, dy)
        if dl > 1e-6:
            ux, uy = dx / dl, dy / dl
            head = min(0.22, max(0.10, dl * 0.22))
            ang = math.radians(28)
            lx = x2 - head * (ux * math.cos(ang) - uy * math.sin(ang))
            ly = y2 - head * (ux * math.sin(ang) + uy * math.cos(ang))
            rx = x2 - head * (ux * math.cos(-ang) - uy * math.sin(-ang))
            ry = y2 - head * (ux * math.sin(-ang) + uy * math.cos(-ang))
            fig.add_trace(
                go.Scatter(
                    x=[lx, x2, rx],
                    y=[ly, y2, ry],
                    mode="lines",
                    line=dict(color=arrow_col, width=2.2),
                    hoverinfo="skip",
                    showlegend=False,
                    meta={"layer": "stair_arrow"},
                )
            )

    tread_segs: List[Tuple[Tuple[float, float], Tuple[float, float]]] = []
    dcn_segs: List[Tuple[Tuple[float, float], Tuple[float, float]]] = []

    if "xoan" in code or "spiral" in code:
        type_vi = "Thang xoắn"
        cu, cv = L / 2.0, W / 2.0
        r_out = min(L, W) * 0.45
        r_in = max(0.12, r_out * 0.22)
        angs = [2 * math.pi * k / 48.0 for k in range(48)]
        add_uv_poly([(cu + r_out * math.cos(a), cv + r_out * math.sin(a)) for a in angs], fill_col, line_col, 1.8)
        add_uv_poly([(cu + r_in * math.cos(a), cv + r_in * math.sin(a)) for a in angs], CAD_BG, line_col, 1.4)
        for k in range(n_steps):
            a = 2 * math.pi * k / float(n_steps)
            tread_segs.append(((cu + r_in * math.cos(a), cv + r_in * math.sin(a)), (cu + r_out * math.cos(a), cv + r_out * math.sin(a))))
        r_mid = (r_in + r_out) / 2.0
        arc_pts = [(cu + r_mid * math.cos(a), cv + r_mid * math.sin(a)) for a in [math.radians(d) for d in range(20, 310, 15)]]
        add_uv_arrow_path(arc_pts)

    elif "1_ve" in code or ("thang" in code and "2_ve" not in code and "3_ve" not in code):
        type_vi = "Thang 1 vế thẳng"
        fw1 = min(max(flight_w, 0.65), W)
        v0 = (W - fw1) / 2.0
        v1 = v0 + fw1
        lw1 = min(max(landing_w, 0.0), L * 0.30) if ("chieu_nghi" in code or L > n_steps * (tread_mm / 1000.0) + 0.4) else 0.0
        u_run = max(0.4, L - lw1)
        add_uv_poly([(0.0, v0), (u_run, v0), (u_run, v1), (0.0, v1)], fill_col, line_col, 1.8)
        if lw1 > 0.15:
            add_uv_poly([(u_run, v0), (L, v0), (L, v1), (u_run, v1)], "rgba(116, 192, 252, 0.16)", line_col, 1.5)
            dcn_segs.append(((u_run, v0), (u_run, v1)))
        n_lines = max(2, min(n_steps, 32))
        for k in range(1, n_lines):
            uk = u_run * (k / float(n_lines))
            tread_segs.append(((uk, v0), (uk, v1)))
        add_uv_arrow_path([(u_run * 0.08, (v0 + v1) / 2.0), (u_run * 0.92, (v0 + v1) / 2.0)])

    elif "chu_l" in code or "_l" in code or "90" in code:
        type_vi = "Thang 2 vế chữ L (90°)"
        fw1 = min(max(flight_w, 0.65), W * 0.55)
        lw_u = min(max(landing_w, fw1), L * 0.48)
        lw_v = min(max(landing_w, fw1), W * 0.55)
        fw2 = min(fw1, lw_u)
        u_split = max(0.35, L - lw_u)

        add_uv_poly([(0.0, 0.0), (u_split, 0.0), (u_split, fw1), (0.0, fw1)], fill_col, line_col, 1.8)
        add_uv_poly([(u_split, 0.0), (L, 0.0), (L, lw_v), (u_split, lw_v)], "rgba(116, 192, 252, 0.18)", line_col, 1.6)
        if W - lw_v > 0.15:
            add_uv_poly([(L - fw2, lw_v), (L, lw_v), (L, W), (L - fw2, W)], fill_col, line_col, 1.8)

        dcn_segs.append(((u_split, 0.0), (u_split, lw_v)))
        dcn_segs.append(((u_split, lw_v), (L, lw_v)))

        n1 = max(2, min(f1_steps, n_steps - 2))
        n2 = max(2, n_steps - n1)
        for k in range(1, n1):
            uk = u_split * (k / float(n1))
            tread_segs.append(((uk, 0.0), (uk, fw1)))
        if W - lw_v > 0.15:
            for k in range(1, n2):
                vk = lw_v + (W - lw_v) * (k / float(n2))
                tread_segs.append(((L - fw2, vk), (L, vk)))

        add_uv_arrow_path([
            (u_split * 0.10, fw1 * 0.5),
            (u_split + lw_u * 0.5, fw1 * 0.5),
            (L - fw2 * 0.5, lw_v + (W - lw_v) * 0.88),
        ])

    elif "3_ve" in code:
        type_vi = "Thang 3 vế chữ U"
        fw_eff = min(max(flight_w, 0.55), W * 0.36)
        lw_eff = min(max(landing_w, fw_eff), L * 0.42)
        u_split = max(0.35, L - lw_eff)

        add_uv_poly([(0.0, 0.0), (u_split, 0.0), (u_split, fw_eff), (0.0, fw_eff)], fill_col, line_col, 1.7)
        add_uv_poly([(u_split, 0.0), (L, 0.0), (L, fw_eff), (u_split, fw_eff)], "rgba(116, 192, 252, 0.18)", line_col, 1.5)
        add_uv_poly([(u_split, fw_eff), (L, fw_eff), (L, W - fw_eff), (u_split, W - fw_eff)], fill_col, line_col, 1.7)
        add_uv_poly([(u_split, W - fw_eff), (L, W - fw_eff), (L, W), (u_split, W)], "rgba(116, 192, 252, 0.18)", line_col, 1.5)
        add_uv_poly([(0.0, W - fw_eff), (u_split, W - fw_eff), (u_split, W), (0.0, W)], fill_col, line_col, 1.7)

        dcn_segs.append(((u_split, 0.0), (u_split, W)))

        n_mid = max(2, min(mid_steps, max(2, n_steps - 4)))
        n_side1 = max(2, min(f1_steps, (n_steps - n_mid) // 2 + 1))
        n_side3 = max(2, n_steps - n_mid - n_side1)

        for k in range(1, n_side1):
            uk = u_split * (k / float(n_side1))
            tread_segs.append(((uk, 0.0), (uk, fw_eff)))
        for k in range(1, n_mid + 1):
            vk = fw_eff + (W - 2.0 * fw_eff) * (k / float(n_mid + 1))
            tread_segs.append(((u_split, vk), (L, vk)))
        for k in range(1, n_side3):
            uk = u_split * (k / float(n_side3))
            tread_segs.append(((uk, W - fw_eff), (uk, W)))

        add_uv_arrow_path([
            (u_split * 0.10, fw_eff * 0.5),
            (u_split + lw_eff * 0.5, fw_eff * 0.5),
            (u_split + lw_eff * 0.5, W - fw_eff * 0.5),
            (u_split * 0.10, W - fw_eff * 0.5),
        ])

    else:
        is_winder = any(k in code for k in ("quat", "cheo", "winder"))
        type_vi = "Thang 2 vế bậc quạt" if is_winder else "Thang 2 vế chữ U"
        fw_eff = min(max(flight_w, 0.60), W * 0.49)
        lw_eff = min(max(landing_w, 0.70), L * 0.45)
        u_split = max(0.35, L - lw_eff)

        add_uv_poly([(0.0, 0.0), (u_split, 0.0), (u_split, fw_eff), (0.0, fw_eff)], fill_col, line_col, 1.7)
        add_uv_poly([(0.0, W - fw_eff), (u_split, W - fw_eff), (u_split, W), (0.0, W)], fill_col, line_col, 1.7)
        add_uv_poly([(u_split, 0.0), (L, 0.0), (L, W), (u_split, W)], "rgba(116, 192, 252, 0.18)", line_col, 1.6)

        dcn_segs.append(((u_split, 0.0), (u_split, W)))

        n1 = max(2, min(f1_steps, n_steps - 2))
        n2 = max(2, n_steps - n1)
        for k in range(1, n1):
            uk = u_split * (k / float(n1))
            tread_segs.append(((uk, 0.0), (uk, fw_eff)))
        for k in range(1, n2):
            uk = u_split * (k / float(n2))
            tread_segs.append(((uk, W - fw_eff), (uk, W)))

        if is_winder:
            p_hub = (u_split, W / 2.0)
            tread_segs.extend([
                (p_hub, (L, 0.0)),
                (p_hub, (L, W * 0.30)),
                (p_hub, (L, W * 0.50)),
                (p_hub, (L, W * 0.70)),
                (p_hub, (L, W)),
            ])

        add_uv_arrow_path([
            (u_split * 0.10, fw_eff * 0.5),
            (u_split + lw_eff * 0.5, fw_eff * 0.5),
            (u_split + lw_eff * 0.5, W - fw_eff * 0.5),
            (u_split * 0.10, W - fw_eff * 0.5),
        ])

    dir_lbl = "Ngang X" if span_dir == "X" else "Dọc Y"
    sw_dx = abs(sx1 - sx0)
    sw_dy = abs(sy1 - sy0)
    sw_area = sw_dx * sw_dy
    bay_lbl = str(stair.get("bay_label", "") or "")
    floor_rng = str(stair.get("story_range", "") or "")
    hover_lines = [
        f"<b>🪜 {type_vi}</b> ({dir_lbl})",
        f"Kích thước ô thang: <b>{sw_dx:.2f} × {sw_dy:.2f} m</b> (S = {sw_area:.2f} m²)",
        f"Số bậc: <b>{n_steps} bậc</b> | Mặt bậc: <b>{int(round(tread_mm))} mm</b>",
        f"Rộng 1 vế: <b>{int(round(flight_w * 1000))} mm</b> | Chiếu nghỉ: <b>{int(round(landing_w * 1000))} mm</b>",
        f"Bản thang: <b>h = {hs_mm} mm</b> | Dầm chiếu nghỉ DCN: <b>h = {dcn_h_mm} mm</b>",
    ]
    if bay_lbl:
        hover_lines.append(f"Vị trí ô lưới: {bay_lbl}")
    if floor_rng:
        hover_lines.append(f"Phạm vi tầng: {floor_rng}")
    stair_hover = "<br>".join(hover_lines)

    # Khung bao ô lỗ thang tổng (bật hover trên toàn vùng ô thang)
    _add_rect(
        fig,
        sx0,
        sy0,
        sx1,
        sy1,
        line_color=line_col,
        fill_color="rgba(255, 107, 107, 0.05)",
        line_width=1.8,
        dash="solid",
        hover=stair_hover,
        layer_tag="stair",
    )

    add_uv_segments(tread_segs, tread_col, lw_px=1.05, dash="solid", tag="stair_treads")
    add_uv_segments(dcn_segs, dcn_col, lw_px=1.6, dash="dash", tag="stair_dcn")

    # Lớp điểm bắt hover 3×3 bên trong ô cầu thang
    hx_s, hy_s, ht_s = [], [], []
    for fx in (0.2, 0.5, 0.8):
        for fy in (0.2, 0.5, 0.8):
            hx_s.append(sx0 + (sx1 - sx0) * fx)
            hy_s.append(sy0 + (sy1 - sy0) * fy)
            ht_s.append(stair_hover)
    _add_hover_hit_points(fig, hx_s, hy_s, ht_s, marker_size=18)

    lbl_lines = [
        f"<b>{type_vi}</b> ({dir_lbl})",
        f"{n_steps} bậc | b={int(round(tread_mm))} | B_vế={int(round(flight_w * 1000))}",
        f"CN={int(round(landing_w * 1000))} | h_bản={hs_mm} | DCN={dcn_h_mm}",
    ]
    fig.add_annotation(
        x=sx1 + 0.15,
        y=(sy0 + sy1) / 2.0,
        xanchor="left",
        yanchor="middle",
        align="left",
        text="<br>".join(lbl_lines),
        showarrow=True,
        arrowhead=2,
        arrowsize=0.8,
        arrowwidth=1.2,
        arrowcolor=line_col,
        ax=22,
        ay=0,
        font=dict(size=9.5, color="#FFE3E3", family="Consolas, monospace"),
        bgcolor="rgba(11,15,20,0.92)",
        bordercolor=line_col,
        borderwidth=1.2,
        borderpad=4,
    )


def _beam_cad_style(beam_dict: Dict[str, Any]) -> Tuple[str, str, str, float]:
    """Phân màu nét & chữ dầm chuẩn AutoCAD theo loại dầm (DC / DD / DP)."""
    btype = str(beam_dict.get("beam_type", "") or "").lower()
    bname = str(beam_dict.get("name", "") or "").upper()
    is_sec = bool(beam_dict.get("is_secondary", False))
    if is_sec or "phụ" in btype or bname.startswith("DP"):
        return "#FFA94D", "rgba(255, 169, 77, 0.10)", "#FFD8A8", 1.55
    if "dọc" in btype or bname.startswith("DD"):
        return "#69DB7C", "rgba(105, 219, 124, 0.08)", "#B2F2BB", 1.70
    return CAD_BEAM_LINE, "rgba(255, 212, 59, 0.08)", "#FFF3BF", 1.85


def _add_batched_polys(
    fig: go.Figure,
    xs: List[Optional[float]],
    ys: List[Optional[float]],
    line_color: str,
    fill_color: str,
    line_width: float = 1.6,
    dash: str = "solid",
    layer_tag: str = "",
) -> None:
    """Gộp nhiều hình chữ nhật/dầm cùng kiểu vào 1 trace duy nhất để giảm số lượng node SVG Plotly."""
    if not xs:
        return
    fig.add_trace(
        go.Scatter(
            x=xs,
            y=ys,
            mode="lines",
            fill="toself",
            fillcolor=fill_color,
            line=dict(color=line_color, width=line_width, dash=dash),
            hoverinfo="skip",
            showlegend=False,
            meta={"layer": layer_tag},
        )
    )


def plot_layered_story_plan(
    view_mode: str,
    x_spans: Sequence[float],
    y_spans: Sequence[float],
    columns: Optional[List[Dict[str, Any]]] = None,
    beams: Optional[List[Dict[str, Any]]] = None,
    slabs: Optional[List[Dict[str, Any]]] = None,
    stair: Optional[Dict[str, Any]] = None,
    floor_label: str = "Tầng 2",
    x_labels: Optional[Sequence[str]] = None,
    y_labels: Optional[Sequence[str]] = None,
    height: int = 540,
) -> go.Figure:
    """
    Vẽ mặt bằng 2D tách lớp chuẩn AutoCAD / TCVN 5898:1995 cho từng sub-tab của Bước 1
    (đã gộp batch trace để chuyển tab nhanh & mượt):
    - 'column_only': Chỉ lưới trục + tiết diện, tên & kích thước cột.
    - 'beam_only'  : Mặt bằng kết cấu dầm (nét đôi chuẩn CAD, cột định vị không nhãn, nhãn dầm tách khỏi nét).
    - 'slab_only'  : Chỉ ô sàn + tên & bề dày sàn.
    - 'stair_only' : Chỉ thông số cầu thang; dầm & ô sàn vẽ nét mờ định vị, KHÔNG ghi nhãn.
    Đưa chuột vào gần bất kỳ cấu kiện nào sẽ hiển thị đầy đủ thông số kỹ thuật.
    """
    valid_modes = {"column_only", "beam_only", "slab_only", "stair_only"}
    if view_mode not in valid_modes:
        raise ValueError(f"view_mode không hợp lệ: {view_mode}. Chọn trong {valid_modes}")

    x_coords = _cum_coords(x_spans)
    y_coords = _cum_coords(y_spans)
    xl = list(x_labels) if x_labels and len(x_labels) == len(x_coords) else default_x_labels(len(x_coords))
    yl = list(y_labels) if y_labels and len(y_labels) == len(y_coords) else default_y_labels(len(y_coords))

    columns = columns or []
    beams = beams or []
    slabs = slabs or []

    fig = go.Figure()
    bounds = _add_cad_grid_and_dims(
        fig,
        x_coords,
        y_coords,
        xl,
        yl,
        faint=(view_mode != "column_only"),
        show_dims=True,
    )

    # ------------------------------------------------------------------
    # CHẾ ĐỘ 1: TAB CỘT (Chỉ cột + lưới trục) — Gộp toàn bộ cột vào 1 trace
    # ------------------------------------------------------------------
    if view_mode == "column_only":
        col_px: List[Optional[float]] = []
        col_py: List[Optional[float]] = []
        hit_x: List[float] = []
        hit_y: List[float] = []
        hit_t: List[str] = []

        for c in columns:
            cx, cy = float(c["x_m"]), float(c["y_m"])
            b_mm = int(c.get("b_mm", 200))
            h_mm = int(c.get("h_mm", 300))
            bx, hy = b_mm / 1000.0, h_mm / 1000.0
            cname = str(c.get("name", "C1"))
            axis_id = str(c.get("axis", "") or cname.replace("C-", ""))
            st_h = c.get("story_height_m")
            c_grade = str(c.get("concrete_grade", "") or "")
            area_cm2 = (b_mm * h_mm) / 100.0

            h_lines = [
                f"<b>🏛️ Cột {cname}</b> (Trục {axis_id})",
                f"Tiết diện: <b>{b_mm} × {h_mm} mm</b> (A = {area_cm2:.0f} cm²)",
                f"Đợt cột: <b>{floor_label}</b>" + (f" | H = {float(st_h):.2f} m" if st_h is not None else ""),
            ]
            if c_grade:
                h_lines.append(f"Bê tông: {c_grade}")
            c_hover = "<br>".join(h_lines)

            x0c, x1c = cx - bx / 2.0, cx + bx / 2.0
            y0c, y1c = cy - hy / 2.0, cy + hy / 2.0
            col_px.extend([x0c, x1c, x1c, x0c, x0c, None])
            col_py.extend([y0c, y0c, y1c, y1c, y0c, None])
            hit_x.append(cx)
            hit_y.append(cy)
            hit_t.append(c_hover)

            fig.add_annotation(
                x=x1c + 0.06,
                y=y1c + 0.06,
                xshift=4,
                yshift=4,
                text=f"<b>{cname}</b><br>{b_mm}x{h_mm}",
                xanchor="left",
                yanchor="bottom",
                showarrow=False,
                font=dict(size=10, color="#D0EBFF", family="Consolas, monospace"),
                bgcolor="rgba(0,0,0,0)",
            )

        _add_batched_polys(fig, col_px, col_py, CAD_COL_LINE, CAD_COL_FILL, 1.8, layer_tag="column")
        _add_hover_hit_points(fig, hit_x, hit_y, hit_t, marker_size=24)

        return _apply_cad_layout(
            fig,
            f"MẶT BẰNG ĐỊNH VỊ CỘT — {floor_label.upper()}",
            bounds,
            height=height,
        )

    # ------------------------------------------------------------------
    # CHẾ ĐỘ 2: TAB DẦM (Chuẩn AutoCAD TCVN 5898:1995 — Gộp batch theo loại dầm)
    # ------------------------------------------------------------------
    if view_mode == "beam_only":
        beam_groups: Dict[Tuple[str, str, float], Tuple[List[Optional[float]], List[Optional[float]]]] = {}
        hit_x = []
        hit_y = []
        hit_t = []
        span_ref = max(max(x_coords) - min(x_coords), max(y_coords) - min(y_coords), 4.0)
        lbl_gap_m = max(0.08, min(0.22, span_ref * 0.012))

        for b in beams:
            x1, y1 = float(b["x1_m"]), float(b["y1_m"])
            x2, y2 = float(b["x2_m"]), float(b["y2_m"])
            dx, dy = x2 - x1, y2 - y1
            seg_len = math.hypot(dx, dy)
            if seg_len <= 1e-6:
                continue

            b_mm = int(b.get("b_mm", 200))
            h_mm = int(b.get("h_mm", 350))
            bname = str(b.get("name", "D1"))
            btype = str(b.get("beam_type", "") or ("Dầm phụ" if b.get("is_secondary") else "Dầm khung"))
            c_grade = str(b.get("concrete_grade", "") or "")
            length_m = float(b.get("length_m") or seg_len)

            line_col, fill_col, txt_col, lw = _beam_cad_style(b)
            half_w = max((b_mm / 1000.0) / 2.0, 0.06)
            nx, ny = -dy / seg_len, dx / seg_len

            g_key = (line_col, fill_col, lw)
            gx_b, gy_b = beam_groups.setdefault(g_key, ([], []))
            gx_b.extend([
                x1 + nx * half_w, x2 + nx * half_w,
                x2 - nx * half_w, x1 - nx * half_w,
                x1 + nx * half_w, None,
            ])
            gy_b.extend([
                y1 + ny * half_w, y2 + ny * half_w,
                y2 - ny * half_w, y1 - ny * half_w,
                y1 + ny * half_w, None,
            ])

            h_lines = [
                f"<b>➖ Dầm {bname}</b> ({btype})",
                f"Tiết diện: <b>{b_mm} × {h_mm} mm</b> | Nhịp L = <b>{length_m:.2f} m</b>",
                f"Mặt bằng: <b>{floor_label}</b>",
            ]
            if c_grade:
                h_lines.append(f"Bê tông: {c_grade}")
            b_hover = "<br>".join(h_lines)

            n_pts = max(5, int(math.ceil(length_m / 0.55)) + 1)
            for k in range(1, n_pts):
                t = k / float(n_pts)
                hit_x.append(x1 + dx * t)
                hit_y.append(y1 + dy * t)
                hit_t.append(b_hover)

            mx, my = (x1 + x2) / 2.0, (y1 + y2) / 2.0
            is_vert = abs(dx) < abs(dy)
            if is_vert:
                fig.add_annotation(
                    x=mx - half_w - lbl_gap_m,
                    y=my,
                    xanchor="center",
                    yanchor="middle",
                    xshift=-12,
                    text=f"<b>{bname}</b> ({b_mm}x{h_mm})",
                    textangle=-90,
                    showarrow=False,
                    font=dict(size=10, color=txt_col, family="Consolas, monospace"),
                    bgcolor="rgba(0,0,0,0)",
                )
            else:
                fig.add_annotation(
                    x=mx,
                    y=my + half_w + lbl_gap_m,
                    xanchor="center",
                    yanchor="bottom",
                    yshift=6,
                    text=f"<b>{bname}</b> ({b_mm}x{h_mm})",
                    textangle=0,
                    showarrow=False,
                    font=dict(size=10, color=txt_col, family="Consolas, monospace"),
                    bgcolor="rgba(0,0,0,0)",
                )

        for (lcol, fcol, lw), (gx_b, gy_b) in beam_groups.items():
            _add_batched_polys(fig, gx_b, gy_b, lcol, fcol, lw, layer_tag="beam")

        # Gộp toàn bộ cột định vị tại nút giao trục vào 1 trace duy nhất
        ctx_cx: List[Optional[float]] = []
        ctx_cy: List[Optional[float]] = []
        for c in columns:
            cx, cy = float(c["x_m"]), float(c["y_m"])
            cb = int(c.get("b_mm", 200)) / 1000.0
            ch = int(c.get("h_mm", 300)) / 1000.0
            x0c, x1c = cx - cb / 2.0, cx + cb / 2.0
            y0c, y1c = cy - ch / 2.0, cy + ch / 2.0
            ctx_cx.extend([x0c, x1c, x1c, x0c, x0c, None])
            ctx_cy.extend([y0c, y0c, y1c, y1c, y0c, None])
        _add_batched_polys(fig, ctx_cx, ctx_cy, "#74C0FC", "#1B2838", 1.4, layer_tag="context_column")

        _add_hover_hit_points(fig, hit_x, hit_y, hit_t, marker_size=16)

        return _apply_cad_layout(
            fig,
            f"MẶT BẰNG KẾT CẤU DẦM — {floor_label.upper()}",
            bounds,
            height=height,
        )

    # ------------------------------------------------------------------
    # CHẾ ĐỘ 3: TAB SÀN (Gộp batch ô sàn + ban công + nét chéo)
    # ------------------------------------------------------------------
    if view_mode == "slab_only":
        reg_sx: List[Optional[float]] = []
        reg_sy: List[Optional[float]] = []
        bc_sx: List[Optional[float]] = []
        bc_sy: List[Optional[float]] = []
        diag_x: List[Optional[float]] = []
        diag_y: List[Optional[float]] = []
        hit_x = []
        hit_y = []
        hit_t = []

        for s in slabs:
            x0, y0 = float(s["x0_m"]), float(s["y0_m"])
            x1, y1 = float(s["x1_m"]), float(s["y1_m"])
            sname = str(s.get("name", "S1"))
            hs_mm = int(s.get("thickness_mm", 120))
            is_balcony = bool(s.get("is_balcony", False))
            lx_m = float(s.get("lx_m") or abs(x1 - x0))
            ly_m = float(s.get("ly_m") or abs(y1 - y0))
            area_m2 = float(s.get("area_m2") or (lx_m * ly_m))
            axis_rng = str(s.get("axis_range", "") or "")
            s_mode = str(s.get("mode", "") or ("Ban công / Ô văng" if is_balcony else "Sàn chính"))
            sys_note = str(s.get("system", "") or "")

            h_lines = [
                f"<b>🟦 Ô sàn {sname}</b> ({s_mode})",
                f"Chiều dày: <b>h = {hs_mm} mm</b>",
                f"Kích thước: <b>{lx_m:.2f} × {ly_m:.2f} m</b> (S = {area_m2:.2f} m²)",
                f"Mặt bằng: <b>{floor_label}</b>",
            ]
            if axis_rng:
                h_lines.append(f"Vị trí trục: {axis_rng}")
            if sys_note:
                h_lines.append(f"Giải pháp: {sys_note}")
            s_hover = "<br>".join(h_lines)

            if is_balcony:
                bc_sx.extend([x0, x1, x1, x0, x0, None])
                bc_sy.extend([y0, y0, y1, y1, y0, None])
            else:
                reg_sx.extend([x0, x1, x1, x0, x0, None])
                reg_sy.extend([y0, y0, y1, y1, y0, None])

            diag_x.extend([x0, x1, None, x0, x1, None])
            diag_y.extend([y0, y1, None, y1, y0, None])

            for fx in (0.22, 0.5, 0.78):
                for fy in (0.22, 0.5, 0.78):
                    hit_x.append(x0 + (x1 - x0) * fx)
                    hit_y.append(y0 + (y1 - y0) * fy)
                    hit_t.append(s_hover)

            fig.add_annotation(
                x=(x0 + x1) / 2.0,
                y=(y0 + y1) / 2.0,
                text=f"<b>{sname}</b><br>h={hs_mm}",
                showarrow=False,
                font=dict(size=11, color="#C3FAE8", family="Consolas, monospace"),
                bgcolor="rgba(11,15,20,0.72)",
                bordercolor="rgba(99, 230, 190, 0.45)",
                borderwidth=1,
            )

        _add_batched_polys(fig, reg_sx, reg_sy, CAD_SLAB_LINE, CAD_SLAB_FILL, 1.6, dash="solid", layer_tag="slab")
        _add_batched_polys(fig, bc_sx, bc_sy, "#74C0FC", "rgba(116, 192, 252, 0.16)", 1.6, dash="dash", layer_tag="slab")
        if diag_x:
            fig.add_trace(
                go.Scatter(
                    x=diag_x,
                    y=diag_y,
                    mode="lines",
                    line=dict(color="rgba(99, 230, 190, 0.25)", width=0.8, dash="dot"),
                    hoverinfo="skip",
                    showlegend=False,
                    meta={"layer": "slab_diag"},
                )
            )
        _add_hover_hit_points(fig, hit_x, hit_y, hit_t, marker_size=18)

        return _apply_cad_layout(
            fig,
            f"MẶT BẰNG Ô SÀN — {floor_label.upper()}",
            bounds,
            height=height,
        )

    # ------------------------------------------------------------------
    # CHẾ ĐỘ 4: TAB CẦU THANG (Gộp toàn bộ dầm & sàn nền mờ vào 2 trace)
    # ------------------------------------------------------------------
    ctx_sx: List[Optional[float]] = []
    ctx_sy: List[Optional[float]] = []
    for s in slabs:
        x0, y0 = float(s["x0_m"]), float(s["y0_m"])
        x1, y1 = float(s["x1_m"]), float(s["y1_m"])
        ctx_sx.extend([x0, x1, x1, x0, x0, None])
        ctx_sy.extend([y0, y0, y1, y1, y0, None])
    _add_batched_polys(fig, ctx_sx, ctx_sy, "rgba(148, 163, 184, 0.30)", "rgba(148, 163, 184, 0.05)", 1.0, layer_tag="context_slab")

    ctx_bx: List[Optional[float]] = []
    ctx_by: List[Optional[float]] = []
    for b in beams:
        x1, y1 = float(b["x1_m"]), float(b["y1_m"])
        x2, y2 = float(b["x2_m"]), float(b["y2_m"])
        dx, dy = x2 - x1, y2 - y1
        seg_len = math.hypot(dx, dy)
        if seg_len <= 1e-6:
            continue
        nx, ny = -dy / seg_len, dx / seg_len
        hw = max((int(b.get("b_mm", 200)) / 1000.0) / 2.0, 0.06)
        ctx_bx.extend([x1 + nx * hw, x2 + nx * hw, x2 - nx * hw, x1 - nx * hw, x1 + nx * hw, None])
        ctx_by.extend([y1 + ny * hw, y2 + ny * hw, y2 - ny * hw, y1 - ny * hw, y1 + ny * hw, None])
    _add_batched_polys(fig, ctx_bx, ctx_by, "rgba(180, 195, 215, 0.32)", "rgba(180, 195, 215, 0.04)", 1.0, layer_tag="context_beam")

    if stair:
        _draw_stair_cad_plan(fig, stair)

    return _apply_cad_layout(
        fig,
        f"MẶT BẰNG ĐỊNH VỊ CẦU THANG — {floor_label.upper()}",
        bounds,
        height=height,
    )


def plot_substructure_cad_tcvn(
    x_spans: Sequence[float],
    y_spans: Sequence[float],
    resolved: ResolvedSubstructure,
    foundations: Optional[List[Dict[str, Any]]] = None,
    x_labels: Optional[Sequence[str]] = None,
    y_labels: Optional[Sequence[str]] = None,
    title: str = "MẶT BẰNG PHẦN NGẦM (MÓNG — GIẰNG MÓNG — ĐÀ KIỀNG)",
    height: int = 620,
    show_foundations: bool = True,
    show_tie_beams: bool = True,
    show_plinth_beams: bool = True,
    show_boundary: bool = True,
    boundary_offset_m: float = 0.15,
    highlight_uid: Optional[str] = None,
    strips: Optional[List[Dict[str, Any]]] = None,
) -> go.Figure:
    """
    Bản vẽ Phần ngầm duy nhất phong cách AutoCAD theo TCVN:
    - Hệ lưới trục + dim mm + đường Ranh đất (tự kiểm tra móng vượt ranh).
    - Móng đơn / Đài cọc (đúng hướng xoay, lệch tâm, tim cọc thực tế) hoặc Móng băng.
    - Phát sáng (highlight) móng đang chọn chỉnh sửa.
    - Giằng móng (nét liền cyan, cốt -H_cổ) & Đà kiềng (nét đứt cam, cốt ±0.000).
    """
    x_coords = _cum_coords(x_spans)
    y_coords = _cum_coords(y_spans)
    xl = list(x_labels) if x_labels and len(x_labels) == len(x_coords) else default_x_labels(len(x_coords))
    yl = list(y_labels) if y_labels and len(y_labels) == len(y_coords) else default_y_labels(len(y_coords))

    x_min, x_max = min(x_coords), max(x_coords)
    y_min, y_max = min(y_coords), max(y_coords)
    b_off = max(0.0, float(boundary_offset_m or 0.0))
    bx_min, bx_max = x_min - b_off, x_max + b_off
    by_min, by_max = y_min - b_off, y_max + b_off

    fig = go.Figure()
    bounds = _add_cad_grid_and_dims(fig, x_coords, y_coords, xl, yl, faint=False, show_dims=True)

    # 0. ĐƯỜNG RANH ĐẤT CÔNG TRÌNH (BOUNDARY)
    if show_boundary:
        _add_rect(
            fig,
            bx_min,
            by_min,
            bx_max,
            by_max,
            line_color="#FF6B6B",
            fill_color="rgba(255, 107, 107, 0.03)",
            line_width=1.6,
            dash="dashdot",
            name=f"Ranh đất (biên {b_off:.2f} m)",
            hover=f"Đường ranh đất công trình (biên ngoài trục {b_off:.2f} m)",
            layer_tag="boundary",
            showlegend=True,
            legendgroup="boundary",
        )
        fig.add_annotation(
            x=(bx_min + bx_max) / 2.0,
            y=by_max + 0.14,
            text="<b>RANH ĐẤT</b>",
            showarrow=False,
            font=dict(size=9.5, color="#FF8787", family="Consolas, monospace"),
        )

    # 1. VẼ MÓNG / ĐÀI CỌC / MÓNG BĂNG + CỔ CỘT
    oob_codes: List[str] = []
    footing_legend_added = False

    if show_foundations:
        # 1a. Móng băng (nếu có strips)
        for stp in strips or []:
            if not bool(stp.get("active", True)):
                continue
            uid_s = str(stp.get("uid", ""))
            is_hl = bool(highlight_uid and uid_s == highlight_uid)
            w_m = float(stp.get("width_m", 1.2) or 1.2)
            bw_m = float(stp.get("beam_w_m", 0.30) or 0.30)
            ecc = float(stp.get("ecc_m", 0.0) or 0.0)
            ext_s = float(stp.get("ext_start_m", 0.15) or 0.0)
            ext_e = float(stp.get("ext_end_m", 0.15) or 0.0)
            adir = str(stp.get("axis_dir", "Y")).upper()
            coord = float(stp.get("coord_m", 0.0) or 0.0)
            sname = str(stp.get("code", "MB1"))

            if adir == "X":
                rx0, rx1 = x_min - ext_s, x_max + ext_e
                cy = coord + ecc
                ry0, ry1 = cy - w_m / 2.0, cy + w_m / 2.0
                bm_x0, bm_x1, bm_y0, bm_y1 = rx0, rx1, coord - bw_m / 2.0, coord + bw_m / 2.0
            else:
                ry0, ry1 = y_min - ext_s, y_max + ext_e
                cx = coord + ecc
                rx0, rx1 = cx - w_m / 2.0, cx + w_m / 2.0
                bm_x0, bm_x1, bm_y0, bm_y1 = coord - bw_m / 2.0, coord + bw_m / 2.0, ry0, ry1

            is_oob = show_boundary and (
                rx0 < bx_min - 1e-3 or rx1 > bx_max + 1e-3 or ry0 < by_min - 1e-3 or ry1 > by_max + 1e-3
            )
            if is_oob:
                oob_codes.append(sname)

            lcol = "#FFE066" if is_hl else ("#FF6B6B" if is_oob else CAD_FOOTING_LINE)
            fcol = "rgba(255, 224, 102, 0.22)" if is_hl else ("rgba(255, 107, 107, 0.15)" if is_oob else CAD_FOOTING_FILL)

            _add_rect(
                fig,
                rx0,
                ry0,
                rx1,
                ry1,
                line_color=lcol,
                fill_color=fcol,
                line_width=2.8 if is_hl else 2.0,
                name="Móng / Đài cọc",
                hover=f"{sname}: B={w_m:.2f}m | e={ecc:+.2f}m",
                layer_tag="foundation",
                showlegend=not footing_legend_added,
                legendgroup="foundation",
            )
            footing_legend_added = True
            _add_rect(
                fig,
                bm_x0,
                bm_y0,
                bm_x1,
                bm_y1,
                line_color="#A5D8FF",
                fill_color="rgba(77, 171, 247, 0.25)",
                line_width=1.2,
                layer_tag="strip_beam",
            )
            fig.add_annotation(
                x=(rx0 + rx1) / 2.0,
                y=(ry0 + ry1) / 2.0,
                text=f"<b>{sname}</b> (B={int(round(w_m*1000))})",
                showarrow=False,
                font=dict(size=9.5, color=lcol, family="Consolas, monospace"),
                bgcolor="rgba(11,15,20,0.80)",
            )

        # 1b. Móng đơn / Đài cọc
        for f in foundations or []:
            if not bool(f.get("active", True)):
                continue
            cx, cy = float(f["x_m"]), float(f["y_m"])
            bx = float(f.get("bx_m", 1.4))
            by = float(f.get("by_m", 1.4))
            ex = float(f.get("ecc_x_m", 0.0))
            ey = float(f.get("ecc_y_m", 0.0))
            fx, fy = cx + ex, cy + ey

            fname = str(f.get("name", "M1"))
            uid_f = str(f.get("uid", ""))
            ftype = str(f.get("type", "single")).lower()
            col_b = float(f.get("col_b_m", 0.25))
            col_h = float(f.get("col_h_m", 0.30))
            n_piles = int(f.get("n_piles", 0) or 0)

            fx0, fx1 = fx - bx / 2.0, fx + bx / 2.0
            fy0, fy1 = fy - by / 2.0, fy + by / 2.0
            is_hl = bool(highlight_uid and uid_f == highlight_uid)
            is_oob = show_boundary and (
                fx0 < bx_min - 1e-3 or fx1 > bx_max + 1e-3 or fy0 < by_min - 1e-3 or fy1 > by_max + 1e-3
            )
            if is_oob:
                oob_codes.append(fname)

            lcol = "#FFE066" if is_hl else ("#FF6B6B" if is_oob else CAD_FOOTING_LINE)
            fcol = (
                "rgba(255, 224, 102, 0.24)"
                if is_hl
                else ("rgba(255, 107, 107, 0.16)" if is_oob else CAD_FOOTING_FILL)
            )
            lw_f = 3.0 if is_hl else (2.2 if is_oob else 1.9)

            # Biên ngoài đài móng
            _add_rect(
                fig,
                fx0,
                fy0,
                fx1,
                fy1,
                line_color=lcol,
                fill_color=fcol,
                line_width=lw_f,
                name="Móng / Đài cọc",
                hover=(
                    f"{fname}: {int(round(bx*1000))}×{int(round(by*1000))} mm"
                    + (f" ({n_piles} cọc)" if ftype == "pile" and n_piles > 0 else "")
                    + f" | e=({ex:+.2f}, {ey:+.2f}) m"
                ),
                layer_tag="foundation",
                showlegend=not footing_legend_added,
                legendgroup="foundation",
            )
            footing_legend_added = True

            # Cổ cột tại tim trục
            _add_rect(
                fig,
                cx - col_b / 2.0,
                cy - col_h / 2.0,
                cx + col_b / 2.0,
                cy + col_h / 2.0,
                line_color="#A5D8FF",
                fill_color="rgba(77, 171, 247, 0.60)",
                line_width=1.4,
                layer_tag="neck_column",
            )

            if ftype == "pile":
                piles = f.get("pile_offsets_m")
                if not piles:
                    piles = [
                        (-bx * 0.28, -by * 0.28),
                        (bx * 0.28, -by * 0.28),
                        (bx * 0.28, by * 0.28),
                        (-bx * 0.28, by * 0.28),
                    ]
                px_list = [fx + float(ox) for ox, _ in piles]
                py_list = [fy + float(oy) for _, oy in piles]
                fig.add_trace(
                    go.Scatter(
                        x=px_list,
                        y=py_list,
                        mode="markers",
                        marker=dict(
                            symbol="square-x-open",
                            size=10,
                            color="#FFE066" if is_hl else CAD_PILE_LINE,
                            line=dict(color="#FFE066" if is_hl else CAD_PILE_LINE, width=1.5),
                        ),
                        hoverinfo="skip",
                        showlegend=False,
                        meta={"layer": "pile"},
                    )
                )
            else:
                vx = [
                    fx0, cx - col_b / 2.0, None,
                    fx1, cx + col_b / 2.0, None,
                    fx1, cx + col_b / 2.0, None,
                    fx0, cx - col_b / 2.0, None,
                ]
                vy = [
                    fy0, cy - col_h / 2.0, None,
                    fy0, cy - col_h / 2.0, None,
                    fy1, cy + col_h / 2.0, None,
                    fy1, cy + col_h / 2.0, None,
                ]
                fig.add_trace(
                    go.Scatter(
                        x=vx,
                        y=vy,
                        mode="lines",
                        line=dict(color="rgba(248, 249, 250, 0.42)", width=0.9),
                        hoverinfo="skip",
                        showlegend=False,
                        meta={"layer": "footing_chamfer"},
                    )
                )

            dim_lbl = (
                f"{n_piles}C•{bx:.2f}×{by:.2f}"
                if (ftype == "pile" and n_piles > 0)
                else f"{int(round(bx*1000))}×{int(round(by*1000))}"
            )
            fig.add_annotation(
                x=fx1 + 0.08,
                y=fy0 - 0.06,
                text=f"<b>{fname}</b> ({dim_lbl})",
                xanchor="left",
                yanchor="top",
                showarrow=False,
                font=dict(size=9.5, color="#FFE066" if is_hl else ("#FFA8A8" if is_oob else "#F1F3F5"), family="Consolas, monospace"),
                bgcolor="rgba(11,15,20,0.82)",
            )

    # 2. VẼ GIẰNG MÓNG (nét liền cyan tại cao độ z_tie_m)
    tie_legend_added = False
    for t in (resolved.active_tie_beams if show_tie_beams else []):
        _add_beam_double_line(
            fig,
            t.x1_m,
            t.y1_m,
            t.x2_m,
            t.y2_m,
            width_m=t.b_mm / 1000.0,
            line_color=CAD_TIE_LINE,
            fill_color=CAD_TIE_FILL,
            line_width=1.8,
            dash="solid",
            name=f"Giằng móng ({_fmt_elev(resolved.z_tie_m)})",
            hover=f"{t.name} [{t.pair_id}]: {t.b_mm}×{t.h_mm} mm | Cao độ {_fmt_elev(t.z_m)}",
            layer_tag="tie_beam",
            showlegend=not tie_legend_added,
            legendgroup="tie_beam",
        )
        tie_legend_added = True

        mx, my = (t.x1_m + t.x2_m) / 2.0, (t.y1_m + t.y2_m) / 2.0
        is_vert = t.axis_dir == "Y"
        fig.add_annotation(
            x=mx - (0.20 if is_vert else 0.0),
            y=my + (0.0 if is_vert else 0.22),
            text=f"<b>{t.name}</b> ({t.b_mm}×{t.h_mm})",
            textangle=-90 if is_vert else 0,
            showarrow=False,
            font=dict(size=9.5, color="#96F2D7", family="Consolas, monospace"),
            bgcolor="rgba(11,15,20,0.82)",
        )

    # 3. VẼ ĐÀ KIỀNG (nét đứt cam tại cao độ z_plinth_m — đã tự khử trùng khi h_co_cot == 0)
    plinth_legend_added = False
    for p in (resolved.active_plinth_beams if show_plinth_beams else []):
        off = 0.04 if not resolved.same_elevation else 0.0
        ox = off if p.axis_dir == "Y" else 0.0
        oy = -off if p.axis_dir == "X" else 0.0

        _add_beam_double_line(
            fig,
            p.x1_m + ox,
            p.y1_m + oy,
            p.x2_m + ox,
            p.y2_m + oy,
            width_m=p.b_mm / 1000.0,
            line_color=CAD_PLINTH_LINE,
            fill_color=CAD_PLINTH_FILL,
            line_width=1.6,
            dash="dash",
            name=f"Đà kiềng ({_fmt_elev(resolved.z_plinth_m)})",
            hover=f"{p.name} [{p.segment_id}]: {p.b_mm}×{p.h_mm} mm | Cao độ {_fmt_elev(p.z_m)}",
            layer_tag="plinth_beam",
            showlegend=not plinth_legend_added,
            legendgroup="plinth_beam",
        )
        plinth_legend_added = True

        mx, my = (p.x1_m + p.x2_m) / 2.0, (p.y1_m + p.y2_m) / 2.0
        is_vert = p.axis_dir == "Y"
        fig.add_annotation(
            x=mx + (0.22 if is_vert else 0.0),
            y=my - (0.0 if is_vert else 0.24),
            text=f"<b>{p.name}</b> ({p.b_mm}×{p.h_mm})",
            textangle=-90 if is_vert else 0,
            showarrow=False,
            font=dict(size=9.5, color="#FFD8A8", family="Consolas, monospace"),
            bgcolor="rgba(11,15,20,0.82)",
        )

    # 4. KHUNG GHI CHÚ CAO ĐỘ & KIỂM TRA RANH ĐẤT (Góc trên phải)
    note_lines = [
        f"Đà kiềng (Tầng 1): {_fmt_elev(resolved.z_plinth_m)} m | Giằng móng: {_fmt_elev(resolved.z_tie_m)} m",
    ]
    if resolved.same_elevation:
        note_lines.append(
            f"Cổ cột = 0 -> Đã loại {len(resolved.suppressed_plinth_beams)} đà kiềng trùng giằng móng"
        )
    if show_boundary and show_foundations:
        if oob_codes:
            note_lines.append(f"⚠️ Vượt ranh đất ({len(oob_codes)}): {', '.join(oob_codes[:6])}")
        else:
            note_lines.append("✅ Toàn bộ móng nằm gọn trong ranh đất")

    fig.add_annotation(
        xref="paper",
        yref="paper",
        x=0.99,
        y=0.99,
        xanchor="right",
        yanchor="top",
        align="right",
        text="<br>".join(note_lines),
        showarrow=False,
        font=dict(size=9.8, color="#CED4DA", family="Consolas, monospace"),
        bgcolor="rgba(20, 27, 36, 0.90)",
        bordercolor="#FF6B6B" if oob_codes else "#495057",
        borderwidth=1,
        borderpad=5,
    )

    return _apply_cad_layout(fig, title, bounds, height=height, show_legend=True)


def _add_elev_triangle_marker(
    fig: go.Figure,
    x_pos: float,
    z_pos: float,
    label: str,
    color: str = "#DEE2E6",
    align_left: bool = True,
) -> None:
    """Vẽ ký hiệu mốc cao độ tam giác chuẩn TCVN trên Mặt đứng 2D."""
    tri_h = 0.16
    tri_w = 0.14
    flag_len = 0.55 if align_left else -0.55
    fig.add_trace(
        go.Scatter(
            x=[x_pos, x_pos - tri_w, x_pos + tri_w, x_pos],
            y=[z_pos, z_pos + tri_h, z_pos + tri_h, z_pos],
            mode="lines",
            fill="toself",
            fillcolor=color,
            line=dict(color=color, width=1.2),
            hoverinfo="skip",
            showlegend=False,
            meta={"layer": "elev_marker"},
        )
    )
    fig.add_trace(
        go.Scatter(
            x=[x_pos, x_pos + flag_len],
            y=[z_pos + tri_h, z_pos + tri_h],
            mode="lines",
            line=dict(color=color, width=1.1),
            hoverinfo="skip",
            showlegend=False,
            meta={"layer": "elev_marker"},
        )
    )
    fig.add_annotation(
        x=x_pos + (0.06 if align_left else -0.06),
        y=z_pos + tri_h + 0.04,
        xanchor="left" if align_left else "right",
        yanchor="bottom",
        text=f"<b>{label}</b>",
        showarrow=False,
        font=dict(size=9.5, color=color, family="Consolas, monospace"),
    )


def plot_substructure_elevation_2d(
    x_spans: Sequence[float],
    y_spans: Sequence[float],
    resolved: ResolvedSubstructure,
    foundations: Optional[List[Dict[str, Any]]] = None,
    cut_direction: str = "X",
    cut_axis_label: Optional[str] = None,
    x_labels: Optional[Sequence[str]] = None,
    y_labels: Optional[Sequence[str]] = None,
    show_foundations: bool = True,
    show_tie_beams: bool = True,
    show_plinth_beams: bool = True,
    height: int = 580,
) -> go.Figure:
    """
    Vẽ Mặt đứng 2D Phần ngầm chuẩn AutoCAD / TCVN thể hiện rõ cao độ:
    - Cốt Tầng 1 (±0.000) & Đà kiềng (nét đứt/tô cam)
    - Chiều sâu chôn móng Df = Chiều dài cổ cột (H_cổ)
    - Cốt đỉnh móng (-H_cổ) & Giằng móng (nét liền cyan)
    - Đài móng / Móng đơn vát / Cọc ép bên dưới & Cổ cột
    Hỗ trợ ẩn/hiện đồng bộ 3 thành phần (Móng, Giằng móng, Đà kiềng).
    """
    x_coords = _cum_coords(x_spans)
    y_coords = _cum_coords(y_spans)
    xl = list(x_labels) if x_labels and len(x_labels) == len(x_coords) else default_x_labels(len(x_coords))
    yl = list(y_labels) if y_labels and len(y_labels) == len(y_coords) else default_y_labels(len(y_coords))

    cut_dir = "Y" if str(cut_direction).upper() == "Y" else "X"
    if cut_dir == "X":
        axis_label = cut_axis_label if (cut_axis_label in yl) else yl[0]
        axis_idx = yl.index(axis_label)
        fixed_coord = y_coords[axis_idx]
        s_coords = x_coords
        s_labels = xl
    else:
        axis_label = cut_axis_label if (cut_axis_label in xl) else xl[0]
        axis_idx = xl.index(axis_label)
        fixed_coord = x_coords[axis_idx]
        s_coords = y_coords
        s_labels = yl

    s_min, s_max = min(s_coords), max(s_coords)
    span_total = max(s_max - s_min, 3.0)

    z_lvl1 = float(resolved.z_plinth_m)          # ±0.000
    neck_h = float(resolved.neck_column_height_m) # = Df
    z_top_fnd = float(resolved.z_tie_m)          # -H_cổ = -Df
    col_stub_top = z_lvl1 + 0.85

    # Lọc móng nằm trên trục cắt
    fnd_on_cut: List[Dict[str, Any]] = []
    for f in foundations or []:
        coord_chk = float(f["y_m"]) if cut_dir == "X" else float(f["x_m"])
        if abs(coord_chk - fixed_coord) <= 1e-3:
            fnd_on_cut.append(f)

    max_hm = 0.55
    has_pile = False
    for f in fnd_on_cut:
        ft = str(f.get("type", "single")).lower()
        hm_v = float(f.get("hm_m", 0.70 if ft == "pile" else 0.50) or (0.70 if ft == "pile" else 0.50))
        max_hm = max(max_hm, hm_v)
        if ft == "pile":
            has_pile = True

    z_bot_fnd_ref = z_top_fnd - max_hm
    z_lowest = z_bot_fnd_ref - (1.45 if has_pile else 0.35)

    fig = go.Figure()

    # 1. ĐƯỜNG TRỤC ĐỨNG + BONG BÓNG TRỤC + DIM NHỊP PHÍA TRÊN
    z_grid_top = col_stub_top + 0.55
    z_dim_top = z_grid_top + 0.35
    z_bubble = z_dim_top + 0.45
    gx, gy = [], []
    for sv in s_coords:
        gx.extend([sv, sv, None])
        gy.extend([z_lowest - 0.15, z_bubble - 0.20, None])
    fig.add_trace(
        go.Scatter(
            x=gx,
            y=gy,
            mode="lines",
            line=dict(color=CAD_GRID, width=1.0, dash="dashdot"),
            hoverinfo="skip",
            showlegend=False,
            meta={"layer": "grid"},
        )
    )
    fig.add_trace(
        go.Scatter(
            x=s_coords,
            y=[z_bubble] * len(s_coords),
            mode="markers+text",
            text=s_labels,
            textposition="middle center",
            textfont=dict(color="#E7F5FF", size=11, family="Consolas, monospace"),
            marker=dict(size=24, color=CAD_AXIS_BUBBLE_BG, line=dict(color=CAD_AXIS_BUBBLE_LINE, width=1.4)),
            hoverinfo="skip",
            showlegend=False,
            meta={"layer": "grid_bubble"},
        )
    )
    # Dim nhịp trục ngang
    tick = 0.08
    dx_l, dy_l = [s_min, s_max, None], [z_dim_top, z_dim_top, None]
    for sv in s_coords:
        dx_l.extend([sv - tick, sv + tick, None])
        dy_l.extend([z_dim_top - tick, z_dim_top + tick, None])
    fig.add_trace(
        go.Scatter(
            x=dx_l,
            y=dy_l,
            mode="lines",
            line=dict(color=CAD_DIM, width=1.0),
            hoverinfo="skip",
            showlegend=False,
            meta={"layer": "dim"},
        )
    )
    for i in range(len(s_coords) - 1):
        sp_mm = int(round((s_coords[i + 1] - s_coords[i]) * 1000))
        fig.add_annotation(
            x=(s_coords[i] + s_coords[i + 1]) / 2.0,
            y=z_dim_top + 0.12,
            text=f"{sp_mm}",
            showarrow=False,
            font=dict(size=10, color=CAD_DIM, family="Consolas, monospace"),
        )

    # 2. ĐƯỜNG MỨC CAO ĐỘ NỀN TẦNG 1 (±0.000) & CỐT ĐỈNH MÓNG (-Df = -H_cổ)
    left_ext = s_min - max(1.6, span_total * 0.18)
    right_ext = s_max + max(1.8, span_total * 0.20)
    fig.add_trace(
        go.Scatter(
            x=[left_ext, right_ext],
            y=[z_lvl1, z_lvl1],
            mode="lines",
            line=dict(color="rgba(255, 169, 77, 0.55)", width=1.2, dash="longdash"),
            hoverinfo="skip",
            showlegend=False,
            meta={"layer": "level_line"},
        )
    )
    if neck_h > 1e-6:
        fig.add_trace(
            go.Scatter(
                x=[left_ext, right_ext],
                y=[z_top_fnd, z_top_fnd],
                mode="lines",
                line=dict(color="rgba(56, 217, 169, 0.50)", width=1.1, dash="dot"),
                hoverinfo="skip",
                showlegend=False,
                meta={"layer": "level_line"},
            )
        )

    # 3. CHÂN CỘT TẦNG 1 (NỀN ĐỊNH VỊ MỜ PHÍA TRÊN ±0.000)
    for f in fnd_on_cut:
        sc = float(f["x_m"]) if cut_dir == "X" else float(f["y_m"])
        cw = float(f.get("col_b_m", 0.25) if cut_dir == "X" else f.get("col_h_m", 0.30))
        _add_rect(
            fig,
            sc - cw / 2.0,
            z_lvl1,
            sc + cw / 2.0,
            col_stub_top,
            line_color="rgba(165, 216, 255, 0.45)",
            fill_color="rgba(77, 171, 247, 0.12)",
            line_width=1.1,
            dash="dash",
            layer_tag="col_stub",
        )

    # 4. VẼ MÓNG / ĐÀI CỌC + CỔ CỘT (KHI show_foundations=True)
    if show_foundations:
        fnd_leg = False
        for f in fnd_on_cut:
            sc = float(f["x_m"]) if cut_dir == "X" else float(f["y_m"])
            ecc = float(f.get("ecc_x_m", 0.0) if cut_dir == "X" else f.get("ecc_y_m", 0.0))
            fs = sc + ecc
            fw = float(f.get("bx_m", 1.4) if cut_dir == "X" else f.get("by_m", 1.4))
            cw = float(f.get("col_b_m", 0.25) if cut_dir == "X" else f.get("col_h_m", 0.30))
            ft = str(f.get("type", "single")).lower()
            hm = float(f.get("hm_m", 0.70 if ft == "pile" else 0.50) or (0.70 if ft == "pile" else 0.50))
            fname = str(f.get("name", "M1"))

            # Cổ cột từ đỉnh móng (-H_cổ) lên cốt ±0.000
            if neck_h > 1e-6:
                _add_rect(
                    fig,
                    sc - cw / 2.0,
                    z_top_fnd,
                    sc + cw / 2.0,
                    z_lvl1,
                    line_color="#A5D8FF",
                    fill_color="rgba(77, 171, 247, 0.45)",
                    line_width=1.6,
                    hover=f"Cổ cột {fname}: H_cổ = Df = {neck_h:.2f} m",
                    layer_tag="neck_column",
                )

            # Thân Móng / Đài cọc
            z_bot = z_top_fnd - hm
            if ft == "pile":
                _add_rect(
                    fig,
                    fs - fw / 2.0,
                    z_bot,
                    fs + fw / 2.0,
                    z_top_fnd,
                    line_color=CAD_FOOTING_LINE,
                    fill_color="rgba(248, 249, 250, 0.14)",
                    line_width=2.0,
                    name="Móng / Đài cọc",
                    hover=f"{fname}: B={int(round(fw*1000))}×H={int(round(hm*1000))} mm | Df={neck_h:.2f} m",
                    layer_tag="foundation",
                    showlegend=not fnd_leg,
                    legendgroup="foundation",
                )
                fnd_leg = True
                # Vẽ 2 thân cọc ép bên dưới đài
                p_w = 0.25
                for off_p in (-fw * 0.28, fw * 0.28):
                    _add_rect(
                        fig,
                        fs + off_p - p_w / 2.0,
                        z_bot - 1.20,
                        fs + off_p + p_w / 2.0,
                        z_bot,
                        line_color=CAD_PILE_LINE,
                        fill_color="rgba(116, 192, 252, 0.18)",
                        line_width=1.4,
                        layer_tag="pile",
                    )
            else:
                # Móng đơn dạng vát chuẩn TCVN
                h_step = min(0.25, hm * 0.48)
                px = [
                    fs - fw / 2.0,
                    fs + fw / 2.0,
                    fs + fw / 2.0,
                    sc + cw / 2.0 + 0.08,
                    sc - cw / 2.0 - 0.08,
                    fs - fw / 2.0,
                    fs - fw / 2.0,
                ]
                pz = [
                    z_bot,
                    z_bot,
                    z_bot + h_step,
                    z_top_fnd,
                    z_top_fnd,
                    z_bot + h_step,
                    z_bot,
                ]
                fig.add_trace(
                    go.Scatter(
                        x=px,
                        y=pz,
                        mode="lines",
                        fill="toself",
                        fillcolor="rgba(248, 249, 250, 0.12)",
                        line=dict(color=CAD_FOOTING_LINE, width=2.0),
                        name="Móng / Đài cọc",
                        hoverinfo="text",
                        text=f"{fname}: B={int(round(fw*1000))}×H={int(round(hm*1000))} mm | Df={neck_h:.2f} m",
                        showlegend=not fnd_leg,
                        legendgroup="foundation",
                        meta={"layer": "foundation"},
                    )
                )
                fnd_leg = True

            fig.add_annotation(
                x=fs,
                y=z_bot - 0.12,
                yanchor="top",
                text=f"<b>{fname}</b> ({int(round(fw*1000))}×H{int(round(hm*1000))})",
                showarrow=False,
                font=dict(size=9.5, color="#F1F3F5", family="Consolas, monospace"),
                bgcolor="rgba(11,15,20,0.80)",
            )

    # 5. VẼ GIẰNG MÓNG TRÊN MẶT ĐỨNG (Đỉnh tại z_tie = -H_cổ)
    if show_tie_beams:
        tie_leg = False
        for t in resolved.active_tie_beams:
            if t.axis_dir != cut_dir or str(t.axis_line) != str(axis_label):
                continue
            s1 = float(t.x1_m if cut_dir == "X" else t.y1_m)
            s2 = float(t.x2_m if cut_dir == "X" else t.y2_m)
            h_m = float(t.h_mm) / 1000.0
            _add_rect(
                fig,
                min(s1, s2),
                z_top_fnd - h_m,
                max(s1, s2),
                z_top_fnd,
                line_color=CAD_TIE_LINE,
                fill_color="rgba(56, 217, 169, 0.28)",
                line_width=2.0,
                dash="solid",
                name=f"Giằng móng ({_fmt_elev(z_top_fnd)})",
                hover=f"{t.name}: {t.b_mm}×{t.h_mm} mm | Đỉnh {_fmt_elev(z_top_fnd)} m",
                layer_tag="tie_beam",
                showlegend=not tie_leg,
                legendgroup="tie_beam",
            )
            tie_leg = True
            fig.add_annotation(
                x=(s1 + s2) / 2.0,
                y=z_top_fnd - h_m / 2.0,
                text=f"<b>{t.name}</b> ({t.b_mm}×{t.h_mm})",
                showarrow=False,
                font=dict(size=9.5, color="#C3FAE8", family="Consolas, monospace"),
                bgcolor="rgba(11,15,20,0.85)",
            )

    # 6. VẼ ĐÀ KIỀNG TRÊN MẶT ĐỨNG (Đỉnh tại z_plinth = ±0.000)
    if show_plinth_beams:
        dk_leg = False
        for p in resolved.active_plinth_beams:
            if p.axis_dir != cut_dir or str(p.axis_line) != str(axis_label):
                continue
            s1 = float(p.x1_m if cut_dir == "X" else p.y1_m)
            s2 = float(p.x2_m if cut_dir == "X" else p.y2_m)
            h_m = float(p.h_mm) / 1000.0
            _add_rect(
                fig,
                min(s1, s2),
                z_lvl1 - h_m,
                max(s1, s2),
                z_lvl1,
                line_color=CAD_PLINTH_LINE,
                fill_color="rgba(255, 169, 77, 0.25)",
                line_width=1.9,
                dash="dash",
                name=f"Đà kiềng ({_fmt_elev(z_lvl1)})",
                hover=f"{p.name}: {p.b_mm}×{p.h_mm} mm | Đỉnh {_fmt_elev(z_lvl1)} m",
                layer_tag="plinth_beam",
                showlegend=not dk_leg,
                legendgroup="plinth_beam",
            )
            dk_leg = True
            fig.add_annotation(
                x=(s1 + s2) / 2.0,
                y=z_lvl1 - h_m / 2.0,
                text=f"<b>{p.name}</b> ({p.b_mm}×{p.h_mm})",
                showarrow=False,
                font=dict(size=9.5, color="#FFE8CC", family="Consolas, monospace"),
                bgcolor="rgba(11,15,20,0.85)",
            )

    # 7. MỐC CAO ĐỘ TAM GIÁC TCVN (BÊN PHẢI) & DIM CHIỀU SÂU CHÔN MÓNG Df = H_cổ (BÊN TRÁI)
    x_mark = s_max + max(0.75, span_total * 0.08)
    _add_elev_triangle_marker(fig, x_mark, z_lvl1, f"{_fmt_elev(z_lvl1)} (Tầng 1 / ĐK)", "#FFA94D", align_left=True)
    if neck_h > 1e-6:
        _add_elev_triangle_marker(fig, x_mark, z_top_fnd, f"{_fmt_elev(z_top_fnd)} (Đỉnh Móng / GM)", "#38D9A9", align_left=True)
    if show_foundations:
        _add_elev_triangle_marker(fig, x_mark, z_bot_fnd_ref, f"{_fmt_elev(z_bot_fnd_ref)} (Đáy Móng)", "#CED4DA", align_left=True)

    # Dim đứng bên trái: Df = H_cổ và Hm
    x_dim_v = s_min - max(0.95, span_total * 0.11)
    vx_d, vy_d = [], []
    if neck_h > 1e-6:
        vx_d.extend([x_dim_v, x_dim_v, None, x_dim_v - tick, x_dim_v + tick, None, x_dim_v - tick, x_dim_v + tick, None])
        vy_d.extend([z_top_fnd, z_lvl1, None, z_lvl1 - tick, z_lvl1 + tick, None, z_top_fnd - tick, z_top_fnd + tick, None])
        fig.add_annotation(
            x=x_dim_v - 0.18,
            y=(z_lvl1 + z_top_fnd) / 2.0,
            text=f"Df=H_cổ={int(round(neck_h * 1000))}",
            textangle=-90,
            showarrow=False,
            font=dict(size=9.5, color="#74C0FC", family="Consolas, monospace"),
        )
    if show_foundations:
        vx_d.extend([x_dim_v, x_dim_v, None, x_dim_v - tick, x_dim_v + tick, None])
        vy_d.extend([z_bot_fnd_ref, z_top_fnd, None, z_bot_fnd_ref - tick, z_bot_fnd_ref + tick, None])
        fig.add_annotation(
            x=x_dim_v - 0.18,
            y=(z_top_fnd + z_bot_fnd_ref) / 2.0,
            text=f"Hm={int(round(max_hm * 1000))}",
            textangle=-90,
            showarrow=False,
            font=dict(size=9.5, color=CAD_DIM, family="Consolas, monospace"),
        )
    if vx_d:
        fig.add_trace(
            go.Scatter(
                x=vx_d,
                y=vy_d,
                mode="lines",
                line=dict(color=CAD_DIM, width=1.1),
                hoverinfo="skip",
                showlegend=False,
                meta={"layer": "dim"},
            )
        )

    title_elev = f"MẶT ĐỨNG PHẦN NGẦM — TRỤC {axis_label} (PHƯƠNG {cut_dir}) | Df = H_cổ = {neck_h:.2f} m"
    bounds = (
        left_ext - 0.4,
        right_ext + max(1.6, span_total * 0.18),
        z_lowest - 0.45,
        z_bubble + 0.55,
    )
    return _apply_cad_layout(fig, title_elev, bounds, height=height, show_legend=True)
