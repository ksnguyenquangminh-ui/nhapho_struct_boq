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


_CAD_LIGHT_COLOR_MAP: Dict[str, str] = {
    "#0B0F14": "#FFFFFF",
    "#0B1120": "#FFFFFF",
    "#141B24": "#F1F5F9",
    "#1E293B": "#F8FAFC",
    "#0F172A": "#F8FAFC",
    "#E9ECEF": "#0F172A",
    "#F8F9FA": "#0F172A",
    "#F1F3F5": "#0F172A",
    "#F1F5F9": "#0F172A",
    "#E2E8F0": "#1E293B",
    "#DEE2E6": "#1E293B",
    "#CED4DA": "#334155",
    "#ADB5BD": "#475569",
    "#FFFFFF": "#0F172A",
    "#8FA3BF": "#475569",
    "#74C0FC": "#1D4ED8",
    "#4DABF7": "#1D4ED8",
    "#D0EBFF": "#1E3A8A",
    "#A5D8FF": "#1D4ED8",
    "#E7F5FF": "#1E3A8A",
    "#38BDF8": "#0369A1",
    "#FFD43B": "#B45309",
    "#FFE066": "#92400E",
    "#FFF3BF": "#92400E",
    "#FACC15": "#B45309",
    "#FDE047": "#92400E",
    "#63E6BE": "#0F766E",
    "#38D9A9": "#0F766E",
    "#96F2D7": "#0F766E",
    "#C3FAE8": "#115E59",
    "#E6FCF5": "#0F766E",
    "#B2F2BB": "#166534",
    "#8CE99A": "#166534",
    "#69DB7C": "#15803D",
    "#FFA94D": "#C2410C",
    "#FFC078": "#C2410C",
    "#FFD8A8": "#9A3412",
    "#FF8787": "#DC2626",
    "#FFA8A8": "#B91C1C",
    "#FCA5A5": "#B91C1C",
    "#C084FC": "#7E22CE",
    "#D0BFFF": "#6B21A8",
    "#E9D5FF": "#6B21A8",
}


def _parse_css_color(col: str) -> Optional[Tuple[int, int, int, Optional[float]]]:
    """Phân tích chuỗi màu #RGB / #RRGGBB / rgb(...) / rgba(...) thành (r, g, b, alpha|None)."""
    import re as _re

    s = col.strip()
    if s.startswith("#"):
        h = s[1:]
        if len(h) == 3:
            h = "".join(c * 2 for c in h)
        if len(h) == 6:
            try:
                return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), None
            except ValueError:
                return None
        if len(h) == 8:
            try:
                return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), round(int(h[6:8], 16) / 255.0, 3)
            except ValueError:
                return None
    m = _re.match(
        r"^rgba?\(\s*([0-9.]+)\s*,\s*([0-9.]+)\s*,\s*([0-9.]+)\s*(?:,\s*([0-9.]+)\s*)?\)$",
        s,
        _re.IGNORECASE,
    )
    if m:
        r = max(0, min(255, int(round(float(m.group(1))))))
        g = max(0, min(255, int(round(float(m.group(2))))))
        b = max(0, min(255, int(round(float(m.group(3))))))
        a = float(m.group(4)) if m.group(4) is not None else None
        return r, g, b, a
    return None


def _rel_luminance(r: int, g: int, b: int) -> float:
    return (0.2126 * r + 0.7152 * g + 0.0722 * b) / 255.0


def _darken_for_white_bg(r: int, g: int, b: int, alpha: Optional[float], *, target_l: float = 0.30) -> str:
    """Hạ độ sáng màu quá nhạt về mực kỹ thuật đậm trên nền trắng, giữ nguyên hệ màu nhận diện."""
    import colorsys

    h, l, s = colorsys.rgb_to_hls(r / 255.0, g / 255.0, b / 255.0)
    if s < 0.16:
        # Tông không sắc (trắng/xám) -> mực đen/xám than kỹ thuật
        nr, ng, nb = (15, 23, 42) if l >= 0.72 else (51, 65, 85)
    else:
        new_l = min(l, target_l)
        new_s = min(0.88, max(s, 0.58))
        fr, fg, fb = colorsys.hls_to_rgb(h, new_l, new_s)
        nr, ng, nb = int(round(fr * 255)), int(round(fg * 255)), int(round(fb * 255))
    if alpha is None:
        return f"#{nr:02X}{ng:02X}{nb:02X}"
    return f"rgba({nr},{ng},{nb},{alpha:.2f})"


def _map_cad_color_to_light(col: Any, *, is_fill: bool = False, is_box: bool = False) -> Any:
    if isinstance(col, (list, tuple)):
        return [_map_cad_color_to_light(c, is_fill=is_fill, is_box=is_box) for c in col]
    if not isinstance(col, str):
        return col
    raw = col.strip()
    if not raw or raw.lower() in ("transparent", "none"):
        return col

    up = raw.upper()
    parsed = _parse_css_color(raw)
    # Giữ nguyên tuyệt đối mọi màu trong suốt hoàn toàn (vd: rgba(0,0,0,0) của nhãn không khung & điểm hover)
    if parsed is not None and parsed[3] is not None and parsed[3] <= 0.01:
        return col

    # 1. Nền hộp chú thích / nhãn (annotation bgcolor) hoặc fill đặc nền tối -> đổi sang nền sáng sạch
    if is_box:
        if parsed is not None:
            r, g, b, a = parsed
            lum = _rel_luminance(r, g, b)
            if lum < 0.32:
                return "rgba(248,250,252,0.95)" if (a is None or a >= 0.65) else "rgba(255,255,255,0.88)"
            if lum > 0.85:
                return "rgba(255,255,255,0.92)"
        return col

    if is_fill:
        if parsed is not None:
            r, g, b, a = parsed
            lum = _rel_luminance(r, g, b)
            # Nền tối đặc (#0B0F14, #141B24, #1E293B...) dùng cho bong bóng trục / tâm lỗ mở
            if (a is None or a >= 0.70) and lum < 0.24:
                return "#FFFFFF" if lum < 0.08 else "#EFF6FF"
            # Fill trong suốt (ô sàn, móng, dầm, giằng móng)
            if a is not None and a < 0.65:
                if lum > 0.82:
                    return f"rgba(15,23,42,{min(0.10, max(0.05, a)):.2f})"
                if lum < 0.18:
                    return "rgba(248,250,252,0.90)"
                return _darken_for_white_bg(r, g, b, min(0.20, max(0.09, a)), target_l=0.40)
            # Fill đặc màu quá nhạt -> hơi dịu xuống để rõ trên nền trắng
            if lum > 0.72:
                return _darken_for_white_bg(r, g, b, a, target_l=0.42)
        if up in ("#0B0F14", "#0B1120"):
            return "#FFFFFF"
        if up in ("#141B24", "#1E293B"):
            return "#EFF6FF"
        return col

    # 2. Nét vẽ & Chữ (stroke / text / annotation font) -> luôn đảm bảo độ tương phản cao trên nền trắng
    if up in _CAD_LIGHT_COLOR_MAP:
        return _CAD_LIGHT_COLOR_MAP[up]
    if parsed is not None:
        r, g, b, a = parsed
        lum = _rel_luminance(r, g, b)
        # Nét lưới mờ (rgba nhạt có alpha thấp) -> giữ nét mảnh xám xanh vừa mắt
        if a is not None and a <= 0.45:
            if lum > 0.45:
                return f"rgba(100,116,139,{max(0.28, min(0.55, a + 0.12)):.2f})"
            return col
        # Mọi chữ / nét có độ sáng > 0.36 trên nền trắng -> tự hạ sáng về mực đậm sắc nét
        if lum > 0.36:
            return _darken_for_white_bg(r, g, b, a, target_l=0.30)
    return col


def apply_cad_light_theme(fig: go.Figure) -> go.Figure:
    """Chuyển bản vẽ CAD 2D nền tối sang nền trắng kỹ thuật độ tương phản cao (chuẩn in ấn / Light Mode)."""
    fig.update_layout(
        paper_bgcolor="#FFFFFF",
        plot_bgcolor="#FFFFFF",
        title_font_color="#0F172A",
        hoverlabel=dict(
            bgcolor="#FFFFFF",
            bordercolor="#2563EB",
            font=dict(color="#0F172A", size=12, family="Consolas, Segoe UI, sans-serif"),
            align="left",
        ),
        legend=dict(
            bgcolor="rgba(255,255,255,0.95)",
            bordercolor="#CBD5E1",
            borderwidth=1,
            font=dict(color="#0F172A", size=11),
        ),
    )
    for tr in fig.data or []:
        if hasattr(tr, "fillcolor") and getattr(tr, "fillcolor", None):
            tr.fillcolor = _map_cad_color_to_light(tr.fillcolor, is_fill=True)
        if hasattr(tr, "line") and tr.line is not None and getattr(tr.line, "color", None):
            tr.line.color = _map_cad_color_to_light(tr.line.color)
        if hasattr(tr, "marker") and tr.marker is not None:
            if getattr(tr.marker, "color", None):
                tr.marker.color = _map_cad_color_to_light(tr.marker.color, is_fill=True)
            if getattr(tr.marker, "line", None) is not None and getattr(tr.marker.line, "color", None):
                tr.marker.line.color = _map_cad_color_to_light(tr.marker.line.color)
        if hasattr(tr, "textfont") and tr.textfont is not None and getattr(tr.textfont, "color", None):
            tr.textfont.color = _map_cad_color_to_light(tr.textfont.color)

    for sh in fig.layout.shapes or []:
        if getattr(sh, "fillcolor", None):
            sh.fillcolor = _map_cad_color_to_light(sh.fillcolor, is_fill=True)
        if getattr(sh, "line", None) is not None and getattr(sh.line, "color", None):
            sh.line.color = _map_cad_color_to_light(sh.line.color)

    for ann in fig.layout.annotations or []:
        orig_bg = getattr(ann, "bgcolor", None)
        parsed_bg = _parse_css_color(str(orig_bg)) if orig_bg else None
        has_visible_bg = bool(
            orig_bg
            and str(orig_bg).strip().lower() not in ("transparent", "none")
            and not (parsed_bg is not None and parsed_bg[3] is not None and parsed_bg[3] <= 0.01)
        )
        is_paper_note = str(getattr(ann, "xref", "") or "") == "paper"

        if has_visible_bg:
            if is_paper_note:
                # Chỉ giữ hộp sáng gọn cho khung ghi chú tổng (góc trên phải xref='paper')
                ann.bgcolor = _map_cad_color_to_light(str(orig_bg), is_box=True)
                if parsed_bg is not None and _rel_luminance(*parsed_bg[:3]) < 0.32 and not getattr(ann, "bordercolor", None):
                    ann.bordercolor = "#94A3B8"
                    ann.borderwidth = max(1, int(getattr(ann, "borderwidth", 1) or 1))
            else:
                # Nhãn cấu kiện trên bản vẽ: KHÔNG đóng khung, KHÔNG nền đặc
                ann.bgcolor = None
                ann.bordercolor = None
                ann.borderwidth = 0
        elif not is_paper_note:
            ann.bgcolor = None
            ann.bordercolor = None
            ann.borderwidth = 0

        if getattr(ann, "font", None) is not None and getattr(ann.font, "color", None):
            ann.font.color = _map_cad_color_to_light(ann.font.color)
        elif has_visible_bg and is_paper_note:
            ann.font = dict(color="#0F172A")
        if getattr(ann, "bordercolor", None):
            ann.bordercolor = _map_cad_color_to_light(ann.bordercolor)

    return fig


def _resolve_cad_dark_bg() -> bool:
    """Đọc trạng thái nền bản vẽ hiện hành (an toàn cả ngoài phiên Streamlit)."""
    try:
        import streamlit as _st
        if "plan_dark_bg" in _st.session_state:
            return bool(_st.session_state["plan_dark_bg"])
        from ui.ui_theme_css import is_light_theme
        return not is_light_theme()
    except Exception:
        return True


def _apply_cad_layout(
    fig: go.Figure,
    title: str,
    bounds: Tuple[float, float, float, float],
    height: int = 560,
    show_legend: bool = False,
    dark_bg: Optional[bool] = None,
) -> go.Figure:
    fig = _apply_cad_layout_dark(fig, title, bounds, height=height, show_legend=show_legend)
    use_dark = _resolve_cad_dark_bg() if dark_bg is None else bool(dark_bg)
    if not use_dark:
        apply_cad_light_theme(fig)
    return fig


def _apply_cad_layout_dark(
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
        is_2cn_w = "2cn_chia_bac" in code
        is_1cn_w = "1cn_chia_bac" in code
        if is_2cn_w:
            type_vi = "Thang 3 vế chữ U (2 CN chia bậc)"
        elif is_1cn_w:
            type_vi = "Thang 3 vế chữ U (1 CN chia bậc)"
        else:
            type_vi = "Thang 3 vế chữ U"
        fw_eff = min(max(flight_w, 0.55), W * 0.36)
        lw_eff = min(max(landing_w, fw_eff), L * 0.42)
        u_split = max(0.35, L - lw_eff)

        add_uv_poly([(0.0, 0.0), (u_split, 0.0), (u_split, fw_eff), (0.0, fw_eff)], fill_col, line_col, 1.7)
        add_uv_poly([(u_split, 0.0), (L, 0.0), (L, fw_eff), (u_split, fw_eff)], fill_col if (is_2cn_w or is_1cn_w) else "rgba(116, 192, 252, 0.18)", line_col, 1.5)
        add_uv_poly([(u_split, fw_eff), (L, fw_eff), (L, W - fw_eff), (u_split, W - fw_eff)], fill_col, line_col, 1.7)
        add_uv_poly([(u_split, W - fw_eff), (L, W - fw_eff), (L, W), (u_split, W)], fill_col if is_2cn_w else "rgba(116, 192, 252, 0.18)", line_col, 1.5)
        add_uv_poly([(0.0, W - fw_eff), (u_split, W - fw_eff), (u_split, W), (0.0, W)], fill_col, line_col, 1.7)

        dcn_segs.append(((u_split, 0.0), (u_split, W)))

        winder_cnt = 4 if is_2cn_w else (2 if is_1cn_w else 0)
        n_mid = max(2, min(mid_steps, max(2, n_steps - winder_cnt - 4)))
        n_side1 = max(2, min(f1_steps, (n_steps - winder_cnt - n_mid) // 2 + 1))
        n_side3 = max(2, n_steps - winder_cnt - n_mid - n_side1)

        for k in range(1, n_side1):
            uk = u_split * (k / float(n_side1))
            tread_segs.append(((uk, 0.0), (uk, fw_eff)))
        for k in range(1, n_mid + 1):
            vk = fw_eff + (W - 2.0 * fw_eff) * (k / float(n_mid + 1))
            tread_segs.append(((u_split, vk), (L, vk)))
        for k in range(1, n_side3):
            uk = u_split * (k / float(n_side3))
            tread_segs.append(((uk, W - fw_eff), (uk, W)))

        # Vẽ bậc chéo trên chiếu nghỉ chia bậc
        if is_2cn_w or is_1cn_w:
            # Chiếu nghỉ 1 (góc dưới-trên u_split..L, 0..fw_eff)
            tread_segs.append(((u_split, fw_eff), (L, 0.0)))
            tread_segs.append(((u_split, fw_eff), (u_split + 0.55 * lw_eff, 0.0)))
            tread_segs.append(((u_split, fw_eff), (L, 0.45 * fw_eff)))
        if is_2cn_w:
            # Chiếu nghỉ 2 (góc u_split..L, W-fw_eff..W)
            tread_segs.append(((u_split, W - fw_eff), (L, W)))
            tread_segs.append(((u_split, W - fw_eff), (u_split + 0.55 * lw_eff, W)))
            tread_segs.append(((u_split, W - fw_eff), (L, W - 0.45 * fw_eff)))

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

    ev_rect = stair.get("elevator_rect_m")
    if isinstance(ev_rect, (list, tuple)) and len(ev_rect) == 4:
        ex0, ey0, ex1, ey1 = [float(v) for v in ev_rect]
        ev_lbl = str(stair.get("elevator_label", "THANG MÁY") or "THANG MÁY")
        _add_rect(
            fig, ex0, ey0, ex1, ey1,
            line_color="#38D9A9",
            fill_color="rgba(56, 217, 169, 0.18)",
            line_width=1.8,
            dash="solid",
            hover=f"<b>🛗 {ev_lbl}</b><br>Lọt lòng: {abs(ex1 - ex0):.2f} × {abs(ey1 - ey0):.2f} m",
            layer_tag="elevator",
        )
        fig.add_trace(
            go.Scatter(
                x=[ex0, ex1, None, ex0, ex1],
                y=[ey0, ey1, None, ey1, ey0],
                mode="lines",
                line=dict(color="#38D9A9", width=1.0, dash="dot"),
                hoverinfo="skip",
                showlegend=False,
                meta={"layer": "elevator_x"},
            )
        )
        fig.add_annotation(
            x=0.5 * (ex0 + ex1),
            y=0.5 * (ey0 + ey1),
            text=f"<b>{ev_lbl}</b><br>{abs(ex1 - ex0):.2f}×{abs(ey1 - ey0):.2f}m",
            showarrow=False,
            font=dict(size=8.8, color="#C3FAE8", family="Consolas, monospace"),
            bgcolor="rgba(11,15,20,0.85)",
            bordercolor="#38D9A9",
            borderwidth=1.0,
        )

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
