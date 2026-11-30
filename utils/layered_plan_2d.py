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
    fig.add_trace(
        go.Scatter(
            x=[x0, x1, x1, x0, x0],
            y=[y0, y0, y1, y1, y0],
            mode="lines",
            fill="toself",
            fillcolor=fill_color,
            line=dict(color=line_color, width=line_width, dash=dash),
            name=name,
            showlegend=showlegend,
            legendgroup=legendgroup,
            hoverinfo="text" if hover else "skip",
            text=hover,
            meta={"layer": layer_tag},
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

    fig.add_trace(
        go.Scatter(
            x=px,
            y=py,
            mode="lines",
            fill="toself",
            fillcolor=fill_color,
            line=dict(color=line_color, width=line_width, dash=dash),
            name=name,
            showlegend=showlegend,
            legendgroup=legendgroup,
            hoverinfo="text" if hover else "skip",
            text=hover,
            meta={"layer": layer_tag},
        )
    )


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
    Vẽ lưới trục nét gạch chấm (TCVN), bong bóng trục hai đầu
    và 2 lớp đường kích thước (dim từng nhịp + dim tổng, đơn vị mm).
    Trả về khung bao (xmin, xmax, ymin, ymax).
    """
    x_min, x_max = min(x_coords), max(x_coords)
    y_min, y_max = min(y_coords), max(y_coords)
    span_ref = max(x_max - x_min, y_max - y_min, 4.0)

    ext = max(0.75, span_ref * 0.09)
    dim1_off = ext + max(0.45, span_ref * 0.05)
    dim2_off = dim1_off + max(0.50, span_ref * 0.055)
    bubble_off = dim2_off + max(0.55, span_ref * 0.06) if show_dims else ext + 0.55
    tick = max(0.10, span_ref * 0.012)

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
            line=dict(color=grid_color, width=1.0, dash="dashdot"),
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
            line=dict(color=grid_color, width=1.0, dash="dashdot"),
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
        dx_lines, dy_lines = [], []

        # Lớp dim 1 & 2 theo phương X (nằm dưới)
        y_d1 = y_min - dim1_off
        y_d2 = y_min - dim2_off
        dx_lines.extend([x_min, x_max, None, x_min, x_max, None])
        dy_lines.extend([y_d1, y_d1, None, y_d2, y_d2, None])

        for xv in x_coords:
            dx_lines.extend([xv - tick, xv + tick, None])
            dy_lines.extend([y_d1 - tick, y_d1 + tick, None])
        for xv in (x_min, x_max):
            dx_lines.extend([xv - tick, xv + tick, None])
            dy_lines.extend([y_d2 - tick, y_d2 + tick, None])

        for i in range(len(x_coords) - 1):
            span_mm = int(round((x_coords[i + 1] - x_coords[i]) * 1000))
            fig.add_annotation(
                x=(x_coords[i] + x_coords[i + 1]) / 2.0,
                y=y_d1 + tick * 1.4,
                text=f"{span_mm}",
                showarrow=False,
                font=dict(size=10, color=CAD_DIM, family="Consolas, monospace"),
            )
        total_x_mm = int(round((x_max - x_min) * 1000))
        fig.add_annotation(
            x=(x_min + x_max) / 2.0,
            y=y_d2 + tick * 1.4,
            text=f"{total_x_mm}",
            showarrow=False,
            font=dict(size=10, color="#A5D8FF", family="Consolas, monospace"),
        )

        # Lớp dim 1 & 2 theo phương Y (nằm trái)
        x_d1 = x_min - dim1_off
        x_d2 = x_min - dim2_off
        dx_lines.extend([x_d1, x_d1, None, x_d2, x_d2, None])
        dy_lines.extend([y_min, y_max, None, y_min, y_max, None])

        for yv in y_coords:
            dx_lines.extend([x_d1 - tick, x_d1 + tick, None])
            dy_lines.extend([yv - tick, yv + tick, None])
        for yv in (y_min, y_max):
            dx_lines.extend([x_d2 - tick, x_d2 + tick, None])
            dy_lines.extend([yv - tick, yv + tick, None])

        for i in range(len(y_coords) - 1):
            span_mm = int(round((y_coords[i + 1] - y_coords[i]) * 1000))
            fig.add_annotation(
                x=x_d1 - tick * 1.6,
                y=(y_coords[i] + y_coords[i + 1]) / 2.0,
                text=f"{span_mm}",
                textangle=-90,
                showarrow=False,
                font=dict(size=10, color=CAD_DIM, family="Consolas, monospace"),
            )
        total_y_mm = int(round((y_max - y_min) * 1000))
        fig.add_annotation(
            x=x_d2 - tick * 1.6,
            y=(y_min + y_max) / 2.0,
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
                line=dict(color=CAD_DIM, width=1.0),
                hoverinfo="skip",
                showlegend=False,
                meta={"layer": "dim"},
            )
        )

    pad_extra = max(0.7, span_ref * 0.08)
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
    Vẽ mặt bằng 2D tách lớp nghiêm ngặt cho từng sub-tab của Bước 1:
    - 'column_only': Chỉ lưới trục + tiết diện, tên & kích thước cột.
    - 'beam_only'  : Chỉ nét cấu kiện dầm + tên & kích thước dầm (tầng 2 -> mái).
    - 'slab_only'  : Chỉ ô sàn + tên & bề dày sàn.
    - 'stair_only' : Chỉ thông số cầu thang; dầm & ô sàn vẽ nét mờ định vị, KHÔNG ghi nhãn.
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
    # CHẾ ĐỘ 1: TAB CỘT (Chỉ cột + lưới trục)
    # ------------------------------------------------------------------
    if view_mode == "column_only":
        for c in columns:
            cx, cy = float(c["x_m"]), float(c["y_m"])
            b_mm = int(c.get("b_mm", 200))
            h_mm = int(c.get("h_mm", 300))
            bx, hy = b_mm / 1000.0, h_mm / 1000.0
            cname = str(c.get("name", "C1"))

            _add_rect(
                fig,
                cx - bx / 2.0,
                cy - hy / 2.0,
                cx + bx / 2.0,
                cy + hy / 2.0,
                line_color=CAD_COL_LINE,
                fill_color=CAD_COL_FILL,
                line_width=1.8,
                hover=f"{cname}: {b_mm}x{h_mm} mm",
                layer_tag="column",
            )
            fig.add_annotation(
                x=cx + bx / 2.0 + 0.10,
                y=cy + hy / 2.0 + 0.12,
                text=f"<b>{cname}</b><br>{b_mm}x{h_mm}",
                xanchor="left",
                yanchor="bottom",
                showarrow=False,
                font=dict(size=10, color="#D0EBFF", family="Consolas, monospace"),
                bgcolor="rgba(11,15,20,0.75)",
            )

        return _apply_cad_layout(
            fig,
            f"MẶT BẰNG ĐỊNH VỊ CỘT — {floor_label.upper()}",
            bounds,
            height=height,
        )

    # ------------------------------------------------------------------
    # CHẾ ĐỘ 2: TAB DẦM (Chỉ nét dầm + tên & kích thước dầm)
    # ------------------------------------------------------------------
    if view_mode == "beam_only":
        for b in beams:
            x1, y1 = float(b["x1_m"]), float(b["y1_m"])
            x2, y2 = float(b["x2_m"]), float(b["y2_m"])
            b_mm = int(b.get("b_mm", 200))
            h_mm = int(b.get("h_mm", 350))
            bname = str(b.get("name", "D1"))

            _add_beam_double_line(
                fig,
                x1,
                y1,
                x2,
                y2,
                width_m=b_mm / 1000.0,
                line_color=CAD_BEAM_LINE,
                fill_color=CAD_BEAM_FILL,
                line_width=1.7,
                hover=f"{bname}: {b_mm}x{h_mm} mm",
                layer_tag="beam",
            )
            mx, my = (x1 + x2) / 2.0, (y1 + y2) / 2.0
            is_vert = abs(x2 - x1) < abs(y2 - y1)
            fig.add_annotation(
                x=mx - (0.18 if is_vert else 0.0),
                y=my + (0.0 if is_vert else 0.22),
                text=f"<b>{bname}</b> ({b_mm}x{h_mm})",
                textangle=-90 if is_vert else 0,
                showarrow=False,
                font=dict(size=10, color="#FFF3BF", family="Consolas, monospace"),
                bgcolor="rgba(11,15,20,0.78)",
            )

        return _apply_cad_layout(
            fig,
            f"MẶT BẰNG KẾT CẤU DẦM — {floor_label.upper()}",
            bounds,
            height=height,
        )

    # ------------------------------------------------------------------
    # CHẾ ĐỘ 3: TAB SÀN (Chỉ ô sàn + tên & bề dày sàn)
    # ------------------------------------------------------------------
    if view_mode == "slab_only":
        for s in slabs:
            x0, y0 = float(s["x0_m"]), float(s["y0_m"])
            x1, y1 = float(s["x1_m"]), float(s["y1_m"])
            sname = str(s.get("name", "S1"))
            hs_mm = int(s.get("thickness_mm", 120))
            is_balcony = bool(s.get("is_balcony", False))

            _add_rect(
                fig,
                x0,
                y0,
                x1,
                y1,
                line_color="#74C0FC" if is_balcony else CAD_SLAB_LINE,
                fill_color="rgba(116, 192, 252, 0.16)" if is_balcony else CAD_SLAB_FILL,
                line_width=1.6,
                dash="dash" if is_balcony else "solid",
                hover=f"{sname}: h = {hs_mm} mm",
                layer_tag="slab",
            )
            # Nét chéo mảnh ký hiệu ô sàn
            fig.add_trace(
                go.Scatter(
                    x=[x0, x1, None, x0, x1],
                    y=[y0, y1, None, y1, y0],
                    mode="lines",
                    line=dict(color="rgba(99, 230, 190, 0.25)", width=0.8, dash="dot"),
                    hoverinfo="skip",
                    showlegend=False,
                    meta={"layer": "slab_diag"},
                )
            )
            fig.add_annotation(
                x=(x0 + x1) / 2.0,
                y=(y0 + y1) / 2.0,
                text=f"<b>{sname}</b><br>h={hs_mm}",
                showarrow=False,
                font=dict(size=11, color="#C3FAE8", family="Consolas, monospace"),
                bgcolor="rgba(11,15,20,0.82)",
                bordercolor="rgba(99, 230, 190, 0.5)",
                borderwidth=1,
            )

        return _apply_cad_layout(
            fig,
            f"MẶT BẰNG Ô SÀN — {floor_label.upper()}",
            bounds,
            height=height,
        )

    # ------------------------------------------------------------------
    # CHẾ ĐỘ 4: TAB CẦU THANG (Vẫn vẽ dầm & ô sàn mờ định vị, KHÔNG ghi nhãn dầm/sàn)
    # ------------------------------------------------------------------
    for s in slabs:
        _add_rect(
            fig,
            float(s["x0_m"]),
            float(s["y0_m"]),
            float(s["x1_m"]),
            float(s["y1_m"]),
            line_color="rgba(148, 163, 184, 0.30)",
            fill_color="rgba(148, 163, 184, 0.05)",
            line_width=1.0,
            layer_tag="context_slab",
        )

    for b in beams:
        _add_beam_double_line(
            fig,
            float(b["x1_m"]),
            float(b["y1_m"]),
            float(b["x2_m"]),
            float(b["y2_m"]),
            width_m=int(b.get("b_mm", 200)) / 1000.0,
            line_color="rgba(180, 195, 215, 0.32)",
            fill_color="rgba(180, 195, 215, 0.04)",
            line_width=1.0,
            layer_tag="context_beam",
        )

    if stair:
        sx0, sy0 = float(stair.get("x0_m", 0.0)), float(stair.get("y0_m", 0.0))
        sx1, sy1 = float(stair.get("x1_m", 2.5)), float(stair.get("y1_m", 2.2))
        st_name = str(stair.get("name", "CẦU THANG"))
        hs_mm = int(stair.get("thickness_mm", 120))
        n_steps = int(stair.get("num_steps", 21))
        flight_w_mm = int(stair.get("flight_width_mm", 1000))

        _add_rect(
            fig,
            sx0,
            sy0,
            sx1,
            sy1,
            line_color=CAD_STAIR_LINE,
            fill_color=CAD_STAIR_FILL,
            line_width=2.0,
            hover=f"{st_name}: {n_steps} bậc, h={hs_mm}mm",
            layer_tag="stair",
        )

        # Vẽ nét bậc thang tượng trưng theo phương dài hơn
        tread_x, tread_y = [], []
        n_draw = max(4, min(10, n_steps // 2))
        if (sx1 - sx0) >= (sy1 - sy0):
            mid_y = (sy0 + sy1) / 2.0
            tread_x.extend([sx0, sx1, None])
            tread_y.extend([mid_y, mid_y, None])
            for k in range(1, n_draw):
                xk = sx0 + (sx1 - sx0) * (k / n_draw)
                tread_x.extend([xk, xk, None])
                tread_y.extend([sy0, sy1, None])
        else:
            mid_x = (sx0 + sx1) / 2.0
            tread_x.extend([mid_x, mid_x, None])
            tread_y.extend([sy0, sy1, None])
            for k in range(1, n_draw):
                yk = sy0 + (sy1 - sy0) * (k / n_draw)
                tread_x.extend([sx0, sx1, None])
                tread_y.extend([yk, yk, None])

        fig.add_trace(
            go.Scatter(
                x=tread_x,
                y=tread_y,
                mode="lines",
                line=dict(color="rgba(255, 135, 135, 0.70)", width=1.1),
                hoverinfo="skip",
                showlegend=False,
                meta={"layer": "stair_treads"},
            )
        )

        fig.add_annotation(
            x=(sx0 + sx1) / 2.0,
            y=(sy0 + sy1) / 2.0,
            text=f"<b>{st_name}</b><br>{n_steps} bậc | B={flight_w_mm}<br>h_bản={hs_mm} mm",
            showarrow=False,
            font=dict(size=10, color="#FFE3E3", family="Consolas, monospace"),
            bgcolor="rgba(11,15,20,0.88)",
            bordercolor=CAD_STAIR_LINE,
            borderwidth=1,
        )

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
    height: int = 600,
) -> go.Figure:
    """
    Bản vẽ Phần ngầm phong cách AutoCAD theo TCVN:
    - Chỉ vẽ: Hệ lưới trục + dim mm, Móng (đơn/cọc/băng) + cổ cột, Giằng móng và Đà kiềng.
    - Phân biệt trực quan bằng nét vẽ:
      * Móng / Đài cọc : Nét liền trắng đậm + vát móng hoặc tim cọc chữ thập.
      * Giằng móng (GM): Nét liền màu cyan/ngọc (tại cao độ dưới cổ cột).
      * Đà kiềng (ĐK)  : Nét đứt màu cam (tại cao độ tầng 1). Khi h_co_cot == 0,
                         đà kiềng trùng giằng móng đã tự động bị loại khỏi bản vẽ.
    """
    x_coords = _cum_coords(x_spans)
    y_coords = _cum_coords(y_spans)
    xl = list(x_labels) if x_labels and len(x_labels) == len(x_coords) else default_x_labels(len(x_coords))
    yl = list(y_labels) if y_labels and len(y_labels) == len(y_coords) else default_y_labels(len(y_coords))

    fig = go.Figure()
    bounds = _add_cad_grid_and_dims(fig, x_coords, y_coords, xl, yl, faint=False, show_dims=True)

    # 1. VẼ MÓNG / ĐÀI CỌC + CỔ CỘT
    foundations = foundations or []
    footing_legend_added = False
    for f in foundations:
        cx, cy = float(f["x_m"]), float(f["y_m"])
        bx = float(f.get("bx_m", 1.4))
        by = float(f.get("by_m", 1.4))
        ex = float(f.get("ecc_x_m", 0.0))
        ey = float(f.get("ecc_y_m", 0.0))
        fx, fy = cx + ex, cy + ey

        fname = str(f.get("name", "M1"))
        ftype = str(f.get("type", "single")).lower()
        col_b = float(f.get("col_b_m", 0.25))
        col_h = float(f.get("col_h_m", 0.30))

        # Biên ngoài đài móng (nét liền đậm chuẩn CAD)
        _add_rect(
            fig,
            fx - bx / 2.0,
            fy - by / 2.0,
            fx + bx / 2.0,
            fy + by / 2.0,
            line_color=CAD_FOOTING_LINE,
            fill_color=CAD_FOOTING_FILL,
            line_width=2.0,
            name="Móng / Đài cọc",
            hover=f"{fname}: {int(round(bx*1000))}x{int(round(by*1000))} mm",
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
            fill_color="rgba(77, 171, 247, 0.55)",
            line_width=1.4,
            layer_tag="neck_column",
        )

        # Chi tiết đặc trưng theo loại móng
        if ftype == "pile":
            piles = f.get("pile_offsets_m") or [
                (-bx * 0.28, -by * 0.28),
                (bx * 0.28, -by * 0.28),
                (bx * 0.28, by * 0.28),
                (-bx * 0.28, by * 0.28),
            ]
            px_list = [fx + ox for ox, _ in piles]
            py_list = [fy + oy for _, oy in piles]
            fig.add_trace(
                go.Scatter(
                    x=px_list,
                    y=py_list,
                    mode="markers",
                    marker=dict(
                        symbol="circle-cross-open",
                        size=10,
                        color=CAD_PILE_LINE,
                        line=dict(color=CAD_PILE_LINE, width=1.4),
                    ),
                    hoverinfo="skip",
                    showlegend=False,
                    meta={"layer": "pile"},
                )
            )
        else:
            # 4 đường vát móng đơn từ góc đài móng vào cổ cột
            vx = [
                fx - bx / 2.0, cx - col_b / 2.0, None,
                fx + bx / 2.0, cx + col_b / 2.0, None,
                fx + bx / 2.0, cx + col_b / 2.0, None,
                fx - bx / 2.0, cx - col_b / 2.0, None,
            ]
            vy = [
                fy - by / 2.0, cy - col_h / 2.0, None,
                fy - by / 2.0, cy - col_h / 2.0, None,
                fy + by / 2.0, cy + col_h / 2.0, None,
                fy + by / 2.0, cy + col_h / 2.0, None,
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

        fig.add_annotation(
            x=fx + bx / 2.0 + 0.08,
            y=fy - by / 2.0 - 0.08,
            text=f"<b>{fname}</b> ({int(round(bx*1000))}x{int(round(by*1000))})",
            xanchor="left",
            yanchor="top",
            showarrow=False,
            font=dict(size=9.5, color="#F1F3F5", family="Consolas, monospace"),
            bgcolor="rgba(11,15,20,0.78)",
        )

    # 2. VẼ GIẰNG MÓNG (nét liền cyan tại cao độ z_tie_m)
    tie_legend_added = False
    for t in resolved.active_tie_beams:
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
            hover=f"{t.name} [{t.pair_id}]: {t.b_mm}x{t.h_mm} mm | Cao độ {_fmt_elev(t.z_m)}",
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
            text=f"<b>{t.name}</b> ({t.b_mm}x{t.h_mm})",
            textangle=-90 if is_vert else 0,
            showarrow=False,
            font=dict(size=9.5, color="#96F2D7", family="Consolas, monospace"),
            bgcolor="rgba(11,15,20,0.82)",
        )

    # 3. VẼ ĐÀ KIỀNG (nét đứt cam tại cao độ z_plinth_m — đã tự khử trùng khi h_co_cot == 0)
    plinth_legend_added = False
    for p in resolved.active_plinth_beams:
        # Nếu cùng vị trí giằng móng (khi h_co_cot > 0), offset nhẹ nét vẽ 40mm để thấy rõ cả 2 lớp trên mặt bằng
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
            hover=f"{p.name} [{p.segment_id}]: {p.b_mm}x{p.h_mm} mm | Cao độ {_fmt_elev(p.z_m)}",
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
            text=f"<b>{p.name}</b> ({p.b_mm}x{p.h_mm})",
            textangle=-90 if is_vert else 0,
            showarrow=False,
            font=dict(size=9.5, color="#FFD8A8", family="Consolas, monospace"),
            bgcolor="rgba(11,15,20,0.82)",
        )

    # 4. KHUNG GHI CHÚ CAO ĐỘ CHUẨN CAD (Góc trên phải)
    note_lines = [
        f"Cao độ Đà kiềng (Tầng 1): {_fmt_elev(resolved.z_plinth_m)} m",
        f"Cao độ Giằng móng (Dưới cổ cột): {_fmt_elev(resolved.z_tie_m)} m",
    ]
    if resolved.same_elevation:
        note_lines.append(
            f"Cổ cột = 0 -> Cùng cao độ (Đã loại {len(resolved.suppressed_plinth_beams)} đà kiềng trùng giằng móng)"
        )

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
        font=dict(size=10, color="#CED4DA", family="Consolas, monospace"),
        bgcolor="rgba(20, 27, 36, 0.90)",
        bordercolor="#495057",
        borderwidth=1,
        borderpad=5,
    )

    return _apply_cad_layout(fig, title, bounds, height=height, show_legend=True)
