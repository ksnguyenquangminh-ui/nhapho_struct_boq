"""Bản vẽ Phần ngầm 2D chuẩn AutoCAD TCVN: Mặt bằng (Móng - Giằng móng - Đà kiềng) & Mặt đứng cao độ."""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Sequence, Tuple
import plotly.graph_objects as go

from models.substructure_model import (
    ResolvedSubstructure,
    default_x_labels,
    default_y_labels,
)
from utils.layered_plan_primitives import (
    CAD_AXIS_BUBBLE_BG,
    CAD_AXIS_BUBBLE_LINE,
    CAD_BEAM_FILL,
    CAD_BEAM_LINE,
    CAD_BG,
    CAD_COL_FILL,
    CAD_COL_LINE,
    CAD_DIM,
    CAD_FOOTING_FILL,
    CAD_FOOTING_LINE,
    CAD_GRID,
    CAD_GRID_FAINT,
    CAD_PILE_LINE,
    CAD_PLINTH_FILL,
    CAD_PLINTH_LINE,
    CAD_SLAB_FILL,
    CAD_SLAB_LINE,
    CAD_STAIR_FILL,
    CAD_STAIR_LINE,
    CAD_TEXT,
    CAD_TIE_FILL,
    CAD_TIE_LINE,
    _add_batched_polys,
    _add_beam_double_line,
    _add_cad_grid_and_dims,
    _add_hover_hit_points,
    _add_rect,
    _apply_cad_layout,
    _beam_cad_style,
    _cum_coords,
    _draw_stair_cad_plan,
    _fmt_elev,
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
            _is_strip_h = (rx1 - rx0) >= (ry1 - ry0)
            fig.add_annotation(
                x=(rx0 + rx1) / 2.0 if _is_strip_h else (rx1 + 0.14),
                y=(ry1 + 0.14) if _is_strip_h else (ry0 + ry1) / 2.0,
                xanchor="center" if _is_strip_h else "left",
                yanchor="bottom" if _is_strip_h else "middle",
                textangle=0 if _is_strip_h else -90,
                text=f"<b>{sname}</b> (B={int(round(w_m*1000))})",
                showarrow=False,
                font=dict(size=9.5, color=lcol, family="Consolas, monospace"),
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
                x=fx1 + 0.14,
                y=fy0 - 0.10,
                xshift=4,
                yshift=-2,
                text=f"<b>{fname}</b> ({dim_lbl})",
                xanchor="left",
                yanchor="top",
                showarrow=False,
                font=dict(size=9.5, color="#FFE066" if is_hl else ("#FFA8A8" if is_oob else "#F1F3F5"), family="Consolas, monospace"),
            )

    # 2. VẼ GIẰNG MÓNG (nét liền cyan tại cao độ z_tie_m — căn biên đúng theo cột đi qua)
    tie_legend_added = False
    for t in (resolved.active_tie_beams if show_tie_beams else []):
        tx1 = float(t.x1_m) + float(getattr(t, "dx_off_m", 0.0) or 0.0)
        ty1 = float(t.y1_m) + float(getattr(t, "dy_off_m", 0.0) or 0.0)
        tx2 = float(t.x2_m) + float(getattr(t, "dx_off_m", 0.0) or 0.0)
        ty2 = float(t.y2_m) + float(getattr(t, "dy_off_m", 0.0) or 0.0)
        _add_beam_double_line(
            fig,
            tx1,
            ty1,
            tx2,
            ty2,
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

        mx, my = (tx1 + tx2) / 2.0, (ty1 + ty2) / 2.0
        is_vert = t.axis_dir == "Y"
        _t_hw = (float(t.b_mm) / 1000.0) / 2.0
        fig.add_annotation(
            x=mx - (_t_hw + 0.14 if is_vert else 0.0),
            y=my + (0.0 if is_vert else _t_hw + 0.14),
            xanchor="right" if is_vert else "center",
            yanchor="middle" if is_vert else "bottom",
            xshift=-4 if is_vert else 0,
            yshift=0 if is_vert else 4,
            text=f"<b>{t.name}</b> ({t.b_mm}×{t.h_mm})",
            textangle=-90 if is_vert else 0,
            showarrow=False,
            font=dict(size=9.5, color="#96F2D7", family="Consolas, monospace"),
        )

    # 3. VẼ ĐÀ KIỀNG (nét đứt cam tại cao độ z_plinth_m — đã tự khử trùng khi h_co_cot == 0)
    plinth_legend_added = False
    for p in (resolved.active_plinth_beams if show_plinth_beams else []):
        off = 0.04 if not resolved.same_elevation else 0.0
        _vis_off = off if (show_tie_beams and show_plinth_beams and abs(float(getattr(p, "dx_off_m", 0.0) or 0.0)) < 1e-6 and abs(float(getattr(p, "dy_off_m", 0.0) or 0.0)) < 1e-6) else 0.0
        ox = (_vis_off if p.axis_dir == "Y" else 0.0) + float(getattr(p, "dx_off_m", 0.0) or 0.0)
        oy = (-_vis_off if p.axis_dir == "X" else 0.0) + float(getattr(p, "dy_off_m", 0.0) or 0.0)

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

        mx, my = (p.x1_m + p.x2_m) / 2.0 + ox, (p.y1_m + p.y2_m) / 2.0 + oy
        is_vert = p.axis_dir == "Y"
        _p_hw = (float(p.b_mm) / 1000.0) / 2.0
        fig.add_annotation(
            x=mx + (_p_hw + 0.14 if is_vert else 0.0),
            y=my - (0.0 if is_vert else _p_hw + 0.14),
            xanchor="left" if is_vert else "center",
            yanchor="middle" if is_vert else "top",
            xshift=4 if is_vert else 0,
            yshift=0 if is_vert else -4,
            text=f"<b>{p.name}</b> ({p.b_mm}×{p.h_mm})",
            textangle=-90 if is_vert else 0,
            showarrow=False,
            font=dict(size=9.5, color="#FFD8A8", family="Consolas, monospace"),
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
    basement_info: Optional[Dict[str, Any]] = None,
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
    neck_h = float(resolved.neck_column_height_m) # = Df (hoặc H_hầm + t_đáy khi bật hầm)
    z_top_fnd = float(resolved.z_tie_m)          # -H_cổ = -Df (hoặc -(H_hầm + t_đáy))
    col_stub_top = z_lvl1 + 0.85

    has_bm = bool(isinstance(basement_info, dict) and basement_info.get("enabled"))
    bm_lbl = str((basement_info or {}).get("label", "Tầng hầm")) if has_bm else "Cổ cột"
    bm_clear_h = float((basement_info or {}).get("clear_height_m", 2.40) or 2.40) if has_bm else 0.0
    bm_bot_t = float((basement_info or {}).get("bottom_slab_m", 0.30) or 0.30) if has_bm else 0.0
    bm_wall_t = max(0.20, float((basement_info or {}).get("wall_thick_m", 0.25) or 0.25)) if has_bm else 0.0
    bm_above_g = max(0.0, float((basement_info or {}).get("above_ground_m", 0.0) or 0.0)) if has_bm else 0.0
    z_bm_floor = round(z_lvl1 - bm_clear_h, 4) if has_bm else z_top_fnd
    z_bm_bot = round(z_bm_floor - bm_bot_t, 4) if has_bm else z_top_fnd
    z_gl_natural = round(z_lvl1 - bm_above_g, 4) if (has_bm and bm_above_g > 0.05) else z_lvl1

    # Lọc móng nằm trên trục cắt (ưu tiên khớp axis_id để luôn giữ đủ móng biên/góc đã lệch tâm)
    cut_axes = (
        {f"{x_l}-{axis_label}" for x_l in xl}
        if cut_dir == "X"
        else {f"{axis_label}-{y_l}" for y_l in yl}
    )
    fnd_on_cut: List[Dict[str, Any]] = []
    for f in foundations or []:
        if not bool(f.get("active", True)):
            continue
        ax_f = str(f.get("axis_id", "") or "").strip()
        if ax_f:
            if ax_f in cut_axes:
                fnd_on_cut.append(f)
        else:
            coord_chk = float(f["y_m"]) if cut_dir == "X" else float(f["x_m"])
            if abs(coord_chk - fixed_coord) <= 0.40:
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

            # Cột Tầng hầm (từ mặt sàn hầm lên ±0.000) HOẶC Cổ cột (từ đỉnh móng lên ±0.000)
            if neck_h > 1e-6:
                _col_z_bot = z_bm_floor if has_bm else z_top_fnd
                _col_hover = (
                    f"Cột {bm_lbl} (CH) tại {fname}: H_hầm = {bm_clear_h:.2f} m ({_fmt_elev(_col_z_bot)} → ±0.000 m)"
                    if has_bm
                    else f"Cổ cột {fname}: H_cổ = Df = {neck_h:.2f} m"
                )
                _add_rect(
                    fig,
                    sc - cw / 2.0,
                    _col_z_bot,
                    sc + cw / 2.0,
                    z_lvl1,
                    line_color="#F472B6" if has_bm else "#A5D8FF",
                    fill_color="rgba(244, 114, 182, 0.35)" if has_bm else "rgba(77, 171, 247, 0.45)",
                    line_width=1.7 if has_bm else 1.6,
                    hover=_col_hover,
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
                y=z_bot - 0.14,
                yanchor="top",
                text=f"<b>{fname}</b> ({int(round(fw*1000))}×H{int(round(hm*1000))})",
                showarrow=False,
                font=dict(size=9.5, color="#F1F3F5", family="Consolas, monospace"),
            )

    # 4b. VẼ TƯỜNG CHẮN ĐẤT BTCT + BẢN ĐÁY HẦM + MẶT ĐẤT TỰ NHIÊN (KHI BẬT BÁN HẦM / TẦNG HẦM)
    if has_bm:
        # Bản đáy hầm chống thấm nằm gọn trong biên lưới trục (mép ngoài trùng s_min..s_max)
        _add_rect(
            fig,
            s_min,
            z_bm_bot,
            s_max,
            z_bm_floor,
            line_color="#C084FC",
            fill_color="rgba(168, 85, 247, 0.28)",
            line_width=2.0,
            name=f"Bản đáy {bm_lbl} (dày {int(round(bm_bot_t * 1000))}mm)",
            hover=f"Bản đáy {bm_lbl} BTCT chống thấm dày {int(round(bm_bot_t * 1000))} mm | Cos {_fmt_elev(z_bm_bot)} → {_fmt_elev(z_bm_floor)} m",
            layer_tag="basement_bottom_slab",
            showlegend=True,
            legendgroup="basement_slab",
        )
        # 2 tường chắn đất biên trái & phải
        _wall_leg = False
        for _wx0, _wx1, _wside in (
            (s_min, s_min + bm_wall_t, "trái"),
            (s_max - bm_wall_t, s_max, "phải"),
        ):
            _add_rect(
                fig,
                _wx0,
                z_bm_floor,
                _wx1,
                z_lvl1,
                line_color="#E879F9",
                fill_color="rgba(217, 70, 239, 0.30)",
                line_width=2.0,
                name=f"Tường chắn đất {bm_lbl} (dày {int(round(bm_wall_t * 1000))}mm)",
                hover=f"Tường chắn đất biên {_wside} dày {int(round(bm_wall_t * 1000))} mm | H = {bm_clear_h:.2f} m",
                layer_tag="basement_retaining_wall",
                showlegend=not _wall_leg,
                legendgroup="basement_wall",
            )
            _wall_leg = True
        fig.add_annotation(
            x=(s_min + s_max) / 2.0,
            y=z_bm_bot - 0.14,
            yanchor="top",
            text=f"<b>BẢN ĐÁY {bm_lbl.upper()} (t={int(round(bm_bot_t * 1000))}mm)</b>",
            showarrow=False,
            font=dict(size=9.5, color="#F3E8FF", family="Consolas, monospace"),
        )
        # Đường nét đứt mặt sàn hầm
        fig.add_trace(
            go.Scatter(
                x=[left_ext, right_ext],
                y=[z_bm_floor, z_bm_floor],
                mode="lines",
                line=dict(color="rgba(217, 70, 239, 0.55)", width=1.1, dash="dash"),
                hoverinfo="skip",
                showlegend=False,
                meta={"layer": "level_line"},
            )
        )
        # Đường mặt đất tự nhiên cho Bán hầm nổi
        if bm_above_g > 0.05:
            fig.add_trace(
                go.Scatter(
                    x=[left_ext, s_min, None, s_max, right_ext],
                    y=[z_gl_natural, z_gl_natural, None, z_gl_natural, z_gl_natural],
                    mode="lines",
                    line=dict(color="#86EFAC", width=1.6, dash="longdashdot"),
                    name=f"Mặt đất tự nhiên ({_fmt_elev(z_gl_natural)} m)",
                    hoverinfo="skip",
                    showlegend=True,
                    meta={"layer": "ground_line"},
                )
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
                y=z_top_fnd + 0.08,
                yanchor="bottom",
                text=f"<b>{t.name}</b> ({t.b_mm}×{t.h_mm})",
                showarrow=False,
                font=dict(size=9.5, color="#C3FAE8", family="Consolas, monospace"),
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
                name=f"{'Dầm nắp hầm / ĐK' if has_bm else 'Đà kiềng'} ({_fmt_elev(z_lvl1)})",
                hover=f"{p.name}: {p.b_mm}×{p.h_mm} mm | Đỉnh {_fmt_elev(z_lvl1)} m",
                layer_tag="plinth_beam",
                showlegend=not dk_leg,
                legendgroup="plinth_beam",
            )
            dk_leg = True
            fig.add_annotation(
                x=(s1 + s2) / 2.0,
                y=z_lvl1 + 0.08,
                yanchor="bottom",
                text=f"<b>{p.name}</b> ({p.b_mm}×{p.h_mm})",
                showarrow=False,
                font=dict(size=9.5, color="#FFE8CC", family="Consolas, monospace"),
            )

    # 7. MỐC CAO ĐỘ TAM GIÁC TCVN (BÊN PHẢI) & DIM CHIỀU SÂU (BÊN TRÁI)
    x_mark = s_max + max(0.75, span_total * 0.08)
    _add_elev_triangle_marker(
        fig,
        x_mark,
        z_lvl1,
        f"{_fmt_elev(z_lvl1)} ({'Nắp hầm / Tầng 1' if has_bm else 'Tầng 1 / ĐK'})",
        "#FFA94D",
        align_left=True,
    )
    if has_bm:
        _add_elev_triangle_marker(fig, x_mark, z_bm_floor, f"{_fmt_elev(z_bm_floor)} (Mặt sàn {bm_lbl})", "#E879F9", align_left=True)
    if neck_h > 1e-6:
        _add_elev_triangle_marker(
            fig,
            x_mark,
            z_top_fnd,
            f"{_fmt_elev(z_top_fnd)} ({'Đáy hầm / Đỉnh Móng' if has_bm else 'Đỉnh Móng / GM'})",
            "#38D9A9",
            align_left=True,
        )
    if show_foundations:
        _add_elev_triangle_marker(fig, x_mark, z_bot_fnd_ref, f"{_fmt_elev(z_bot_fnd_ref)} (Đáy Móng)", "#CED4DA", align_left=True)

    # Dim đứng bên trái: H_hầm + t_đáy (khi có hầm) HOẶC Df = H_cổ, và Hm
    x_dim_v = s_min - max(0.95, span_total * 0.11)
    vx_d, vy_d = [], []
    if has_bm:
        vx_d.extend([
            x_dim_v, x_dim_v, None,
            x_dim_v - tick, x_dim_v + tick, None,
            x_dim_v - tick, x_dim_v + tick, None,
            x_dim_v - tick, x_dim_v + tick, None,
        ])
        vy_d.extend([
            z_bm_bot, z_lvl1, None,
            z_lvl1 - tick, z_lvl1 + tick, None,
            z_bm_floor - tick, z_bm_floor + tick, None,
            z_bm_bot - tick, z_bm_bot + tick, None,
        ])
        fig.add_annotation(
            x=x_dim_v - 0.18,
            y=(z_lvl1 + z_bm_floor) / 2.0,
            text=f"H_hầm={int(round(bm_clear_h * 1000))}",
            textangle=-90,
            showarrow=False,
            font=dict(size=9.5, color="#F472B6", family="Consolas, monospace"),
        )
    elif neck_h > 1e-6:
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

    title_elev = (
        f"MẶT ĐỨNG PHẦN NGẦM & {bm_lbl.upper()} — TRỤC {axis_label} (PHƯƠNG {cut_dir}) | H_hầm = {bm_clear_h:.2f} m • Đáy hầm = {_fmt_elev(z_bm_bot)} m"
        if has_bm
        else f"MẶT ĐỨNG PHẦN NGẦM — TRỤC {axis_label} (PHƯƠNG {cut_dir}) | Df = H_cổ = {neck_h:.2f} m"
    )
    bounds = (
        left_ext - 0.4,
        right_ext + max(1.6, span_total * 0.18),
        z_lowest - 0.45,
        z_bubble + 0.55,
    )
    return _apply_cad_layout(fig, title_elev, bounds, height=height, show_legend=True)
