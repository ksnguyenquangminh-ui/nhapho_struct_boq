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


from utils.layered_plan_substructure_elev import (  # noqa: E402, F401
    _add_elev_triangle_marker,
    plot_substructure_elevation_2d,
)
