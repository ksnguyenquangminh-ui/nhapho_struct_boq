"""Primitives, bảng màu CAD nền tối và hàm vẽ lưới trục/cầu thang cho bản vẽ 2D tách lớp (Bước 1)."""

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


# Re-export tương thích ngược toàn bộ hàm theme & cầu thang CAD
from utils.layered_plan_stair import _draw_stair_cad_plan  # noqa: E402, F401
from utils.layered_plan_theme import (  # noqa: E402, F401
    _CAD_LIGHT_COLOR_MAP,
    _apply_cad_layout,
    _apply_cad_layout_dark,
    _darken_for_white_bg,
    _map_cad_color_to_light,
    _parse_css_color,
    _rel_luminance,
    _resolve_cad_dark_bg,
    apply_cad_light_theme,
)
