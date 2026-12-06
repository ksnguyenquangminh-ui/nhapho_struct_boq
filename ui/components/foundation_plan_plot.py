"""Vẽ Mặt bằng Móng 2D tỷ lệ chuẩn CAD (Móng đơn, Móng băng, Móng cọc ép)."""

import copy
import math
from typing import Any, Dict, List, Tuple
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from models.project_model import ProjectInfo
from ui.ui_helpers import render_zone_header

from ui.components.foundation_plan_layout import (
    get_grid_coords_and_labels,
    get_pile_local_offsets,
    get_effective_footing_xy_dims,
    _get_ground_col_sec_mm,
)


def plot_foundation_plan_2d(
    info: ProjectInfo,
    layout: Dict[str, Any],
    dark_bg: bool = False,
    highlight_uid: str | None = None,
    height: int = 560,
) -> Tuple[go.Figure, Dict[str, Any]]:
    """Vẽ bản vẽ Mặt bằng Móng 2D tỷ lệ chuẩn CAD bằng Plotly và trả về thống kê kiểm tra ranh đất."""
    x_coords, x_labels, y_coords, y_labels = get_grid_coords_and_labels(info)
    w_tot = x_coords[-1]
    l_tot = y_coords[-1]
    ft = str(info.soil.foundation_type)
    is_pile = ft == "Móng cọc ép"
    is_strip = ft == "Móng băng"

    b_off = float(layout.get("boundary_offset_m", 0.15) or 0.0)
    show_boundary = bool(layout.get("show_boundary", True))
    show_tie = bool(layout.get("show_tie_beams", True))
    tie_b_m = max(0.15, float(layout.get("tie_beam_b_mm", 200) or 200) / 1000.0)
    x_min_lot, x_max_lot = -b_off, w_tot + b_off
    y_min_lot, y_max_lot = -b_off, l_tot + b_off

    # Bảng màu chuẩn CAD (Nền trắng / Nền đen)
    if dark_bg:
        bg_col = "#0d1512"
        txt_col = "#e2e8f0"
        grid_col = "rgba(148, 163, 184, 0.45)"
        bubble_fill = "#1d4ed8"
        bubble_txt = "#ffffff"
        fnd_fill = "rgba(34, 197, 94, 0.18)"
        fnd_line = "#4ade80"
        fnd_inner = "rgba(74, 222, 128, 0.55)"
        col_fill = "#f8fafc"
        col_line = "#0f172a"
        tie_fill = "rgba(56, 189, 248, 0.22)"
        tie_line = "#38bdf8"
        pile_fill = "rgba(250, 204, 21, 0.35)"
        pile_line = "#facc15"
        bound_col = "#fb7185"
        warn_fill = "rgba(239, 68, 68, 0.28)"
        warn_line = "#ef4444"
        hi_line = "#f59e0b"
        dim_col = "#94a3b8"
    else:
        bg_col = "#ffffff"
        txt_col = "#0f172a"
        grid_col = "rgba(100, 116, 139, 0.45)"
        bubble_fill = "#1d4ed8"
        bubble_txt = "#ffffff"
        fnd_fill = "rgba(22, 163, 74, 0.14)"
        fnd_line = "#15803d"
        fnd_inner = "rgba(21, 128, 61, 0.45)"
        col_fill = "#0f172a"
        col_line = "#0f172a"
        tie_fill = "rgba(2, 132, 199, 0.14)"
        tie_line = "#0284c7"
        pile_fill = "rgba(217, 119, 6, 0.22)"
        pile_line = "#b45309"
        bound_col = "#dc2626"
        warn_fill = "rgba(220, 38, 38, 0.20)"
        warn_line = "#dc2626"
        hi_line = "#d97706"
        dim_col = "#475569"

    fig = go.Figure()
    shapes: List[Dict[str, Any]] = []
    annotations: List[Dict[str, Any]] = []

    pad_x = max(1.3, w_tot * 0.24)
    pad_y = max(1.3, l_tot * 0.14)

    # 1. Đường ranh đất (Boundary)
    if show_boundary:
        shapes.append(
            dict(
                type="rect",
                x0=x_min_lot,
                y0=y_min_lot,
                x1=x_max_lot,
                y1=y_max_lot,
                line=dict(color=bound_col, width=1.8, dash="dashdot"),
                fillcolor="rgba(0,0,0,0)",
                layer="below",
            )
        )
        annotations.append(
            dict(
                x=x_max_lot,
                y=y_max_lot + 0.18,
                text="Ranh đất",
                showarrow=False,
                xanchor="right",
                font=dict(size=10, color=bound_col),
            )
        )

    # 2. Hệ lưới trục chuẩn & nhãn trục (1, 2... và A, B, C...)
    ext_g = 0.65
    for xc, xl in zip(x_coords, x_labels):
        shapes.append(
            dict(
                type="line",
                x0=xc,
                y0=-ext_g,
                x1=xc,
                y1=l_tot + ext_g,
                line=dict(color=grid_col, width=1.0, dash="dot"),
                layer="below",
            )
        )
        annotations.append(
            dict(
                x=xc,
                y=l_tot + ext_g + 0.35,
                text=f"<b>{xl}</b>",
                showarrow=False,
                font=dict(size=12, color=bubble_txt),
                bgcolor=bubble_fill,
                bordercolor=bubble_fill,
                borderwidth=1,
                borderpad=4,
            )
        )

    for yc, yl in zip(y_coords, y_labels):
        shapes.append(
            dict(
                type="line",
                x0=-ext_g,
                y0=yc,
                x1=w_tot + ext_g,
                y1=yc,
                line=dict(color=grid_col, width=1.0, dash="dot"),
                layer="below",
            )
        )
        annotations.append(
            dict(
                x=-ext_g - 0.38,
                y=yc,
                text=f"<b>{yl}</b>",
                showarrow=False,
                font=dict(size=12, color=bubble_txt),
                bgcolor=bubble_fill,
                bordercolor=bubble_fill,
                borderwidth=1,
                borderpad=4,
            )
        )

    # Kích thước nhịp (Dim) phía dưới (X) và bên phải (Y)
    for i in range(len(x_coords) - 1):
        xm = 0.5 * (x_coords[i] + x_coords[i + 1])
        sp = x_coords[i + 1] - x_coords[i]
        annotations.append(
            dict(
                x=xm,
                y=-ext_g - 0.35,
                text=f"{sp:.2f} m",
                showarrow=False,
                font=dict(size=10, color=dim_col),
            )
        )
    for j in range(len(y_coords) - 1):
        ym = 0.5 * (y_coords[j] + y_coords[j + 1])
        sp = y_coords[j + 1] - y_coords[j]
        annotations.append(
            dict(
                x=w_tot + ext_g + 0.45,
                y=ym,
                text=f"{sp:.2f} m",
                showarrow=False,
                font=dict(size=10, color=dim_col),
            )
        )

    # 3. Hệ Đà kiềng / Giằng móng nối theo lưới trục
    if show_tie:
        half_tb = tie_b_m / 2.0
        for xc in x_coords:
            shapes.append(
                dict(
                    type="rect",
                    x0=xc - half_tb,
                    y0=0.0,
                    x1=xc + half_tb,
                    y1=l_tot,
                    line=dict(color=tie_line, width=1.0, dash="dash"),
                    fillcolor=tie_fill,
                    layer="below",
                )
            )
        for yc in y_coords:
            shapes.append(
                dict(
                    type="rect",
                    x0=0.0,
                    y0=yc - half_tb,
                    x1=w_tot,
                    y1=yc + half_tb,
                    line=dict(color=tie_line, width=1.0, dash="dash"),
                    fillcolor=tie_fill,
                    layer="below",
                )
            )

    hover_x: List[float] = []
    hover_y: List[float] = []
    hover_txt: List[str] = []

    n_active = 0
    total_piles = 0
    total_area = 0.0
    out_of_bounds_codes: List[str] = []

    # 4A. Vẽ MÓNG BĂNG
    if is_strip:
        for stp in layout.get("strips", []):
            if not stp.get("active", True):
                continue
            n_active += 1
            code = str(stp.get("code", "MB"))
            adir = str(stp.get("axis_dir", "Y"))
            c = float(stp.get("coord_m", 0.0))
            w = max(0.5, float(stp.get("width_m", 1.2) or 1.2))
            bw = min(w * 0.6, max(0.2, float(stp.get("beam_w_m", 0.30) or 0.30)))
            ecc = float(stp.get("ecc_m", 0.0) or 0.0)
            es = max(0.0, float(stp.get("ext_start_m", 0.15) or 0.0))
            ee = max(0.0, float(stp.get("ext_end_m", 0.15) or 0.0))

            if adir == "Y":
                x0 = c + ecc - w / 2.0
                x1 = c + ecc + w / 2.0
                y0 = -es
                y1 = l_tot + ee
                bx0, bx1, by0, by1 = c - bw / 2.0, c + bw / 2.0, y0, y1
                length_strip = y1 - y0
            else:
                x0 = -es
                x1 = w_tot + ee
                y0 = c + ecc - w / 2.0
                y1 = c + ecc + w / 2.0
                bx0, bx1, by0, by1 = x0, x1, c - bw / 2.0, c + bw / 2.0
                length_strip = x1 - x0

            oob = show_boundary and (
                x0 < x_min_lot - 1e-3
                or x1 > x_max_lot + 1e-3
                or y0 < y_min_lot - 1e-3
                or y1 > y_max_lot + 1e-3
            )
            if oob:
                out_of_bounds_codes.append(code)

            is_hi = highlight_uid is not None and stp.get("uid") == highlight_uid
            total_area += w * length_strip

            # Bản cánh móng băng
            shapes.append(
                dict(
                    type="rect",
                    x0=x0,
                    y0=y0,
                    x1=x1,
                    y1=y1,
                    line=dict(
                        color=hi_line if is_hi else (warn_line if oob else fnd_line),
                        width=3.0 if is_hi else (2.4 if oob else 1.8),
                    ),
                    fillcolor=warn_fill if oob else fnd_fill,
                )
            )
            # Dầm móng băng nằm tại tim trục cột
            shapes.append(
                dict(
                    type="rect",
                    x0=bx0,
                    y0=by0,
                    x1=bx1,
                    y1=by1,
                    line=dict(color=fnd_inner, width=1.0),
                    fillcolor="rgba(0,0,0,0)",
                )
            )

            cx, cy = 0.5 * (x0 + x1), 0.5 * (y0 + y1)
            lbl_extra = f" | e={ecc:+.2f}m" if abs(ecc) > 1e-3 else ""
            _is_h_stp = (x1 - x0) >= (y1 - y0)
            annotations.append(
                dict(
                    x=cx if _is_h_stp else (x1 + 0.14),
                    y=(y1 + 0.14) if _is_h_stp else cy,
                    xanchor="center" if _is_h_stp else "left",
                    yanchor="bottom" if _is_h_stp else "middle",
                    textangle=0 if _is_h_stp else -90,
                    text=f"<b>{code}</b> (B={w:.2f}m{lbl_extra})",
                    showarrow=False,
                    font=dict(size=10, color=warn_line if oob else txt_col),
                )
            )
            hover_x.append(cx)
            hover_y.append(cy)
            hover_txt.append(
                f"<b>{code} ({stp.get('axis_label', '')})</b><br>"
                f"Hướng dải: Phương {adir}<br>"
                f"Bề rộng B = {w:.2f} m | Dài L = {length_strip:.2f} m<br>"
                f"Lệch tâm e = {ecc:+.2f} m<br>"
                f"Diện tích đáy = {w * length_strip:.2f} m²"
                + ("<br><b style='color:red'>⚠️ VƯỢT RANH ĐẤT!</b>" if oob else "")
            )

    # 4B. Vẽ MÓNG ĐƠN hoặc MÓNG CỌC ÉP
    else:
        pile_d = max(0.20, float(info.soil.pile_section_mm or 250) / 1000.0)
        sp_m = round(pile_d * float(layout.get("pile_spacing_d", 3.0) or 3.0), 3)
        pile_cross_x: List[Any] = []
        pile_cross_y: List[Any] = []

        for it in layout.get("items", []):
            if not it.get("active", True):
                continue
            n_active += 1
            code = str(it.get("code", "M"))
            xc = float(it.get("x_col", 0.0))
            yc = float(it.get("y_col", 0.0))
            ex = float(it.get("ecc_x_m", 0.0) or 0.0)
            ey = float(it.get("ecc_y_m", 0.0) or 0.0)
            xf, yf = xc + ex, yc + ey
            dx, dy = get_effective_footing_xy_dims(it, is_pile=is_pile)
            x0, x1 = xf - dx / 2.0, xf + dx / 2.0
            y0, y1 = yf - dy / 2.0, yf + dy / 2.0

            oob = show_boundary and (
                x0 < x_min_lot - 1e-3
                or x1 > x_max_lot + 1e-3
                or y0 < y_min_lot - 1e-3
                or y1 > y_max_lot + 1e-3
            )
            if oob:
                out_of_bounds_codes.append(code)

            is_hi = highlight_uid is not None and it.get("uid") == highlight_uid
            total_area += dx * dy

            # Bao ngoài bản móng / đài cọc
            shapes.append(
                dict(
                    type="rect",
                    x0=x0,
                    y0=y0,
                    x1=x1,
                    y1=y1,
                    line=dict(
                        color=hi_line if is_hi else (warn_line if oob else fnd_line),
                        width=3.2 if is_hi else (2.4 if oob else 1.8),
                    ),
                    fillcolor=warn_fill if oob else fnd_fill,
                )
            )

            if is_pile:
                n_p = max(1, min(6, int(it.get("n_piles", 2) or 2)))
                total_piles += n_p
                pts = get_pile_local_offsets(n_p, str(it.get("orientation", "Phương X")), sp_m)
                hp = pile_d / 2.0
                for px_l, py_l in pts:
                    px, py = xf + px_l, yf + py_l
                    shapes.append(
                        dict(
                            type="rect",
                            x0=px - hp,
                            y0=py - hp,
                            x1=px + hp,
                            y1=py + hp,
                            line=dict(color=pile_line, width=1.4),
                            fillcolor=pile_fill,
                        )
                    )
                    # Dấu chéo định vị tim cọc
                    pile_cross_x.extend([px - hp, px + hp, None, px - hp, px + hp, None])
                    pile_cross_y.extend([py - hp, py + hp, None, py + hp, py - hp, None])
                sub_lbl = f"{n_p}C•{dx:.2f}×{dy:.2f}"
            else:
                # Vẽ đường vát chóp móng đơn nối 4 góc đế về cổ cột
                c_hw = 0.16
                for gx, gy, cx_k, cy_k in (
                    (x0, y0, xc - c_hw, yc - c_hw),
                    (x1, y0, xc + c_hw, yc - c_hw),
                    (x0, y1, xc - c_hw, yc + c_hw),
                    (x1, y1, xc + c_hw, yc + c_hw),
                ):
                    shapes.append(
                        dict(
                            type="line",
                            x0=gx,
                            y0=gy,
                            x1=cx_k,
                            y1=cy_k,
                            line=dict(color=fnd_inner, width=0.9),
                        )
                    )
                sub_lbl = f"{dx:.2f}×{dy:.2f}"

            _put_below = y0 > -0.2
            annotations.append(
                dict(
                    x=xf,
                    y=(y0 - 0.14) if _put_below else (y1 + 0.14),
                    yanchor="top" if _put_below else "bottom",
                    text=f"<b>{code}</b> ({sub_lbl})",
                    showarrow=False,
                    font=dict(size=9.5, color=warn_line if oob else txt_col),
                )
            )
            hover_x.append(xf)
            hover_y.append(yf)
            hover_txt.append(
                f"<b>{code} (Trục {it.get('axis', '')})</b><br>"
                f"Hướng: {it.get('orientation', 'Phương X')}<br>"
                f"Kích thước X×Y: {dx:.2f} × {dy:.2f} m (H={float(it.get('h_m', 0.5)):.2f} m)<br>"
                f"Lệch tâm (ex, ey): ({ex:+.2f}, {ey:+.2f}) m<br>"
                + (f"Số cọc: {int(it.get('n_piles', 2))} cọc {info.soil.pile_section_mm}×{info.soil.pile_section_mm}<br>" if is_pile else "")
                + f"Diện tích đáy: {dx * dy:.2f} m²"
                + ("<br><b style='color:red'>⚠️ VƯỢT RANH ĐẤT!</b>" if oob else "")
            )

        if pile_cross_x:
            fig.add_trace(
                go.Scatter(
                    x=pile_cross_x,
                    y=pile_cross_y,
                    mode="lines",
                    line=dict(color=pile_line, width=1.0),
                    hoverinfo="skip",
                    name=f"Cọc {info.soil.pile_section_mm}×{info.soil.pile_section_mm}",
                    showlegend=True,
                )
            )

    # 5. Vẽ tiết diện cột BTCT chỉ tại các giao trục có cột hoạt động (đúng tọa độ lệch biên SSOT)
    from core.geometry.layout_resolver import resolve_column_placement

    _fpp_base_si = -1 if bool(getattr(getattr(info, "basement", None), "enabled", False)) else 0
    for xl in x_labels:
        for yl in y_labels:
            ax_c = f"{xl}-{yl}"
            if not info.is_column_active(ax_c, story_index=_fpp_base_si):
                continue
            cb_c, ch_c = _get_ground_col_sec_mm(info, ax_c)
            pl_c = resolve_column_placement(info, ax_c, cb_c, ch_c, use_eccentric=True)
            shapes.append(
                dict(
                    type="rect",
                    x0=pl_c["x0_m"],
                    y0=pl_c["y0_m"],
                    x1=pl_c["x1_m"],
                    y1=pl_c["y1_m"],
                    line=dict(color=col_line, width=1.0),
                    fillcolor=col_fill,
                )
            )
    # Vẽ cột cho các móng bổ sung (custom) không nằm trên lưới trục
    if not is_strip:
        for it in layout.get("items", []):
            if it.get("active", True) and it.get("is_custom", False):
                xc, yc = float(it["x_col"]), float(it["y_col"])
                shapes.append(
                    dict(
                        type="rect",
                        x0=xc - col_hw,
                        y0=yc - col_hw,
                        x1=xc + col_hw,
                        y1=yc + col_hw,
                        line=dict(color=col_line, width=1.0),
                        fillcolor=col_fill,
                    )
                )

    # Trace ẩn mang Tooltip chi tiết & Legend trực quan
    if hover_x:
        fig.add_trace(
            go.Scatter(
                x=hover_x,
                y=hover_y,
                mode="markers",
                marker=dict(size=10, color=fnd_line, opacity=0.01),
                hovertext=hover_txt,
                hoverinfo="text",
                name=ft,
                showlegend=True,
            )
        )

    # Mục Legend minh họa Cột & Ranh đất
    fig.add_trace(
        go.Scatter(
            x=[None],
            y=[None],
            mode="markers",
            marker=dict(symbol="square", size=9, color=col_fill, line=dict(color=col_line, width=1)),
            name="Cột BTCT",
        )
    )
    if show_tie:
        fig.add_trace(
            go.Scatter(
                x=[None],
                y=[None],
                mode="lines",
                line=dict(color=tie_line, width=2, dash="dash"),
                name=f"{str(layout.get('tie_beam_label') or ('Giằng móng' if str(getattr(info.soil, 'tie_beam_placement', 'Giằng móng (đỉnh đài/móng)')).startswith(('Giằng móng', 'Cả hai')) else 'Đà kiềng'))} {int(layout.get('tie_beam_b_mm', 200))}×{int(layout.get('tie_beam_h_mm', 400))}",
            )
        )
    if show_boundary:
        fig.add_trace(
            go.Scatter(
                x=[None],
                y=[None],
                mode="lines",
                line=dict(color=bound_col, width=2, dash="dashdot"),
                name="Ranh đất lô",
            )
        )

    title_txt = (
        f"Mặt bằng {ft} 2D ({w_tot:.2f}m × {l_tot:.2f}m) — "
        + (f"{n_active} dải băng" if is_strip else (f"{n_active} đài / {total_piles} cọc" if is_pile else f"{n_active} móng đơn"))
    )

    fig.update_layout(
        dragmode="pan",
        title=dict(text=title_txt, font=dict(size=14, color=txt_col), x=0.02),
        shapes=shapes,
        annotations=annotations,
        plot_bgcolor=bg_col,
        paper_bgcolor=bg_col,
        height=height,
        margin=dict(l=28, r=28, t=46, b=28),
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=-0.09,
            xanchor="center",
            x=0.5,
            font=dict(size=11, color=txt_col),
        ),
        xaxis=dict(
            range=[-pad_x, w_tot + pad_x],
            showgrid=False,
            zeroline=False,
            showticklabels=False,
            scaleanchor="y",
            scaleratio=1,
        ),
        yaxis=dict(
            range=[-pad_y, l_tot + pad_y],
            showgrid=False,
            zeroline=False,
            showticklabels=False,
        ),
        uirevision=f"fnd2d-{ft}-{int(dark_bg)}",
    )

    lot_area = max(1.0, (x_max_lot - x_min_lot) * (y_max_lot - y_min_lot))
    stats = {
        "n_active": n_active,
        "total_piles": total_piles,
        "total_area_m2": round(total_area, 2),
        "coverage_pct": round(min(100.0, 100.0 * total_area / lot_area), 1),
        "out_of_bounds_codes": out_of_bounds_codes,
    }
    return fig, stats

