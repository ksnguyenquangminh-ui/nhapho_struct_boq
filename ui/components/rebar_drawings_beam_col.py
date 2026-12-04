"""Vẽ triển khai mặt đứng & mặt cắt ngang cốt thép Dầm và Cột 2D (Bước 4) đồng bộ 1-1 với DXF qua SSOT detailing_specs."""

from typing import Any, Dict, List, Optional, Sequence

import plotly.graph_objects as go

from core.cad.detailing_specs import (
    BeamCutSectionSpec,
    ColumnSectionSpec,
    build_beam_detailing_spec,
    build_column_section_spec,
)
from core.design.rebar_user_check import parse_stirrup_label
from ui.components.rebar_drawings_common import (
    _append_cad_dim_h,
    _append_cad_dim_v,
    _append_cad_level_mark,
    _palette,
)


def _plot_beam_spec_longitudinal_2d(
    line_spans: List[Dict[str, Any]],
    line_title: str = "",
    dark_bg: bool = False,
    bbs_items: Optional[Sequence[Any]] = None,
    elevation_m: Optional[float] = None,
) -> go.Figure:
    """Engine Plotly dựng Mặt cắt dọc Dầm (1 nhịp hoặc liên tục N nhịp) trực tiếp từ core/cad/detailing_specs.py."""
    if not line_spans:
        return go.Figure()

    p = _palette(dark_bg)
    spec = build_beam_detailing_spec(
        line_spans, info=None, bbs_items=bbs_items, elevation_m=elevation_m
    )
    n_sp = len(spec.spans)
    L_tot_m = max(1.5, spec.total_length_mm / 1000.0)
    H_ref = max(0.95, min(2.0, L_tot_m * (0.22 if n_sp == 1 else 0.145)))
    y_top = H_ref

    fig = go.Figure()
    shapes: List[Dict[str, Any]] = []
    annots: List[Dict[str, Any]] = []

    # 1. Cột đỡ tại N+1 trục
    for ci in range(n_sp + 1):
        cx0 = spec.col_x0_mm[ci] / 1000.0
        cx1 = spec.col_x1_mm[ci] / 1000.0
        shapes.append(
            dict(
                type="rect",
                x0=cx0,
                y0=-H_ref * 0.42,
                x1=cx1,
                y1=y_top + H_ref * 0.48,
                line=dict(color=p["conc_line"], width=1.5),
                fillcolor=p["conc_fill"],
                layer="below",
            )
        )
        annots.append(
            dict(
                x=0.5 * (cx0 + cx1),
                y=y_top + H_ref * 0.62,
                text=f"<b>{spec.support_names[ci]}</b>",
                showarrow=False,
                font=dict(size=9.5, color=p["txt"]),
                bgcolor=p["label_bg"],
                bordercolor=p["conc_line"],
                borderwidth=0.8,
                borderpad=2,
            )
        )

    # 2. Thân bê tông, cốt đai 3 vùng (50 | L_gối | L_nhịp | L_gối | 50) & Dim
    st_x: List[Any] = []
    st_y: List[Any] = []
    tk_b = max(0.04, min(0.075, L_tot_m * 0.012))

    for sp in spec.spans:
        sx0 = sp.x_clear_start_mm / 1000.0
        sx1 = sp.x_clear_end_mm / 1000.0
        hk = H_ref * (float(sp.h_mm) / max(float(spec.h_mm), 1.0))
        yb = y_top - hk
        shapes.append(
            dict(
                type="rect",
                x0=sx0,
                y0=yb,
                x1=sx1,
                y1=y_top,
                line=dict(color=p["conc_line"], width=1.8),
                fillcolor=p["conc_fill"],
                layer="below",
            )
        )

        # Rải đai theo 3 vùng SSOT
        gap_m = sp.edge_gap_mm / 1000.0
        z1_m = sx0 + gap_m + sp.stirrup_sup_l_mm / 1000.0
        z2_m = sx1 - gap_m - sp.stirrup_sup_r_mm / 1000.0
        step_sup = max(0.09, min(0.16, sp.s_sup_mm / 1000.0))
        step_mid = max(0.16, min(0.28, sp.s_mid_mm / 1000.0))

        xc = sx0 + gap_m
        while xc <= z1_m + 1e-4:
            st_x.extend([xc, xc, None])
            st_y.extend([yb + H_ref * 0.10, y_top - H_ref * 0.10, None])
            xc += step_sup
        xc = z1_m + step_mid
        while xc < z2_m - 1e-4:
            st_x.extend([xc, xc, None])
            st_y.extend([yb + H_ref * 0.10, y_top - H_ref * 0.10, None])
            xc += step_mid
        xc = z2_m
        while xc <= sx1 - gap_m + 1e-4:
            st_x.extend([xc, xc, None])
            st_y.extend([yb + H_ref * 0.10, y_top - H_ref * 0.10, None])
            xc += step_sup

        # Hàng Dim trên: 3 vùng cốt đai (khớp 1-1 với DXF 1.pdf/2.pdf)
        y_dim_top = y_top + H_ref * 0.25
        _append_cad_dim_h(
            shapes, annots, sx0 + gap_m, z1_m, y_dim_top, y_top + 0.02,
            f"{int(round(sp.stirrup_sup_l_mm))} ({sp.stirrup_sup_label})", p["stirrup"], tick=tk_b * 0.85, font_size=8.6,
        )
        if sp.stirrup_mid_mm > 150.0:
            _append_cad_dim_h(
                shapes, annots, z1_m, z2_m, y_dim_top, y_top + 0.02,
                f"{int(round(sp.stirrup_mid_mm))} ({sp.stirrup_mid_label})", p["stirrup"], tick=tk_b * 0.85, font_size=8.6,
            )
        _append_cad_dim_h(
            shapes, annots, z2_m, sx1 - gap_m, y_dim_top, y_top + 0.02,
            f"{int(round(sp.stirrup_sup_r_mm))} ({sp.stirrup_sup_label})", p["stirrup"], tick=tk_b * 0.85, font_size=8.6,
        )

        # Hàng Dim dưới: cắt thanh tăng cường nhịp & thông thủy nhịp
        y_d1 = -H_ref * 0.36
        if sp.bot_add_len_mm > 100.0:
            xb1 = sx0 + sp.bot_add_cut_l_mm / 1000.0
            xb2 = sx1 - sp.bot_add_cut_r_mm / 1000.0
            _append_cad_dim_h(shapes, annots, sx0, xb1, y_d1, -0.02, f"{int(round(sp.bot_add_cut_l_mm))}", p["dim"], tick=tk_b * 0.8, font_size=8.3)
            _append_cad_dim_h(shapes, annots, xb1, xb2, y_d1, -0.02, f"{int(round(sp.bot_add_len_mm))}", p["extra_bar"], tick=tk_b * 0.8, font_size=8.5)
            _append_cad_dim_h(shapes, annots, xb2, sx1, y_d1, -0.02, f"{int(round(sp.bot_add_cut_r_mm))}", p["dim"], tick=tk_b * 0.8, font_size=8.3)
        else:
            _append_cad_dim_h(shapes, annots, sx0, sx1, y_d1, -0.02, f"{int(round(sp.clear_span_mm))}", p["dim"], tick=tk_b * 0.85, font_size=8.8)

    fig.add_trace(
        go.Scatter(
            x=st_x, y=st_y, mode="lines",
            line=dict(color=p["stirrup"], width=1.15),
            name="Cốt đai 3 vùng (50 | L/4 | L/2 | L/4 | 50)",
            hoverinfo="skip",
        )
    )

    # 3. Các thanh thép dọc + vòng tròn số hiệu thanh (①/01, ②/02...) đồng bộ 1-1 với DXF & BBS
    _circ_nums = {
        "01": "①", "02": "②", "03": "③", "04": "④", "05": "⑤",
        "06": "⑥", "07": "⑦", "08": "⑧", "09": "⑨", "10": "⑩",
    }
    top_main_x, top_main_y = [], []
    bot_main_x, bot_main_y = [], []
    extra_x, extra_y = [], []
    top_main_lbl = ""
    bot_main_lbl = ""

    for idx_b, bar in enumerate(spec.bars):
        gx0 = bar.x_start_mm / 1000.0
        gx1 = bar.x_end_mm / 1000.0
        y_b = (y_top - (H_ref * 0.13 if bar.layer_idx == 1 else H_ref * 0.27)) if bar.is_top else (H_ref * 0.13 if bar.layer_idx == 1 else H_ref * 0.27)

        pts_x: List[float] = []
        pts_y: List[float] = []
        if bar.hook_left_mm > 0:
            hk = H_ref * (0.28 if bar.layer_idx == 1 else 0.22)
            pts_x.append(gx0)
            pts_y.append(y_b - hk if bar.is_top else y_b + hk)
        pts_x.extend([gx0, gx1])
        pts_y.extend([y_b, y_b])
        if bar.hook_right_mm > 0:
            hk = H_ref * (0.28 if bar.layer_idx == 1 else 0.22)
            pts_x.append(gx1)
            pts_y.append(y_b - hk if bar.is_top else y_b + hk)

        is_main = bar.role in ("top_main", "bot_main")
        if bar.role == "top_main":
            top_main_x.extend(pts_x + [None])
            top_main_y.extend(pts_y + [None])
            top_main_lbl = f"{bar.label} ({bar.mark_no})"
        elif bar.role == "bot_main":
            bot_main_x.extend(pts_x + [None])
            bot_main_y.extend(pts_y + [None])
            bot_main_lbl = f"{bar.label} ({bar.mark_no})"
        else:
            extra_x.extend(pts_x + [None])
            extra_y.extend(pts_y + [None])

        xm_lbl = 0.5 * (gx0 + gx1)
        if bar.role == "top_main":
            xm_lbl = 0.5 * (spec.spans[0].x_clear_start_mm + spec.spans[0].x_clear_end_mm) / 1000.0
        elif bar.role == "bot_main":
            xm_lbl = (spec.spans[0].x_clear_start_mm + 0.22 * spec.spans[0].clear_span_mm) / 1000.0

        circ_sym = _circ_nums.get(bar.mark_no, f"({bar.mark_no})")
        bbs_tag = f" [{bar.bbs_mark}]" if bar.bbs_mark else ""
        y_lbl = (y_top + H_ref * (0.10 if is_main else 0.44)) if bar.is_top else (-H_ref * (0.14 if is_main else 0.22))
        col_lbl = p["main_bar"] if is_main else p["extra_bar"]
        annots.append(
            dict(
                x=xm_lbl,
                y=y_lbl,
                text=f"<b>{circ_sym} ({bar.mark_no}) {bar.label}{bbs_tag}</b>",
                showarrow=True,
                ax=0,
                ay=-14 if bar.is_top else 14,
                arrowcolor=col_lbl,
                font=dict(size=9.2, color=col_lbl),
                bgcolor=p["label_bg"],
                bordercolor=col_lbl,
                borderwidth=0.7,
                borderpad=1.8,
            )
        )

    if top_main_x:
        fig.add_trace(go.Scatter(x=top_main_x, y=top_main_y, mode="lines", line=dict(color=p["main_bar"], width=3.1), name=f"Thép trên chạy suốt {top_main_lbl}", hoverinfo="skip"))
    if bot_main_x:
        fig.add_trace(go.Scatter(x=bot_main_x, y=bot_main_y, mode="lines", line=dict(color=p["main_bar"], width=3.1), name=f"Thép dưới chạy suốt {bot_main_lbl}", hoverinfo="skip"))
    if extra_x:
        fig.add_trace(go.Scatter(x=extra_x, y=extra_y, mode="lines", line=dict(color=p["extra_bar"], width=2.9), name="Thép tăng cường gối/nhịp (02, 04...)", hoverinfo="skip"))

    # 4. Ký hiệu vị trí các mặt cắt ngang MC 1-1..n-n + Cao độ mặt dầm + Tổng chiều dài
    for cut in spec.cut_sections:
        xc = cut.x_cut_mm / 1000.0
        shapes.append(dict(type="line", x0=xc, y0=-H_ref * 0.08, x1=xc, y1=y_top + H_ref * 0.08, line=dict(color=p["dim"], width=1.1, dash="dashdot")))
        annots.append(dict(x=xc, y=y_top + H_ref * 0.09, text=f"<b>{cut.cut_index}-{cut.cut_index}</b>", showarrow=False, font=dict(size=8.8, color=p["dim"])))

    _append_cad_level_mark(shapes, annots, -0.05, y_top, f"+{spec.elevation_m:.3f}", p["txt"], size=H_ref * 0.09)
    _append_cad_dim_h(
        shapes, annots, 0.0, L_tot_m, -H_ref * 0.56, -H_ref * 0.36,
        f"L_tổng = {int(round(spec.total_length_mm))} mm | {spec.title_label}", p["txt"], tick=tk_b, font_size=9.2,
    )

    hdr = line_title or f"{spec.title_label} ({spec.story_name})"
    fig.update_layout(
        dragmode="pan",
        title=dict(text=f"Mặt cắt dọc {hdr} — Đồng bộ SSOT Bước 4 & AutoCAD DXF", font=dict(size=13.2, color=p["txt"])),
        shapes=shapes,
        annotations=annots,
        paper_bgcolor=p["bg"],
        plot_bgcolor=p["bg"],
        height=430,
        margin=dict(l=20, r=20, t=48, b=26),
        xaxis=dict(range=[-0.45, L_tot_m + 0.45], showgrid=False, zeroline=False, showticklabels=False),
        yaxis=dict(range=[-H_ref * 0.72, y_top + H_ref * 0.80], showgrid=False, zeroline=False, showticklabels=False),
        legend=dict(orientation="h", yanchor="bottom", y=-0.12, xanchor="center", x=0.5, font=dict(size=9.8, color=p["txt"])),
    )
    return fig


def plot_beam_longitudinal_2d(
    beam_rec: Dict[str, Any],
    dark_bg: bool = False,
    bbs_items: Optional[Sequence[Any]] = None,
) -> go.Figure:
    """Vẽ mặt cắt dọc bố trí cốt thép dầm đơn 1 nhịp (dùng chung SSOT detailing_specs với DXF)."""
    bid = str(beam_rec.get("beam_id", "D1"))
    story = str(beam_rec.get("story_name", ""))
    b_mm = int(beam_rec.get("b_mm", 200))
    h_mm = int(beam_rec.get("h_mm", 400))
    return _plot_beam_spec_longitudinal_2d(
        [beam_rec],
        line_title=f"Dầm đơn {bid} ({story}) — {b_mm}×{h_mm} mm",
        dark_bg=dark_bg,
        bbs_items=bbs_items,
    )


def plot_continuous_beam_longitudinal_2d(
    line_spans: List[Dict[str, Any]],
    line_title: str = "",
    dark_bg: bool = False,
    bbs_items: Optional[Sequence[Any]] = None,
) -> go.Figure:
    """Vẽ Mặt cắt dọc TOÀN TUYẾN Dầm liên tục (N >= 2 nhịp) dùng chung SSOT detailing_specs với DXF."""
    if not line_spans:
        return go.Figure()
    if len(line_spans) == 1:
        return plot_beam_longitudinal_2d(line_spans[0], dark_bg=dark_bg, bbs_items=bbs_items)
    n_sp = len(line_spans)
    story = str(line_spans[0].get("story_name", ""))
    hdr = line_title or f"{line_spans[0].get('beam_line_title', story)} — {n_sp} nhịp"
    return _plot_beam_spec_longitudinal_2d(
        line_spans,
        line_title=f"Dầm liên tục ({n_sp} nhịp) — {hdr} ({story})",
        dark_bg=dark_bg,
        bbs_items=bbs_items,
    )


def plot_beam_cross_section_2d(cut_spec: BeamCutSectionSpec, dark_bg: bool = False) -> go.Figure:
    """Vẽ mặt cắt ngang dầm (MC 1-1..n-n) khớp 1-1 tọa độ thanh & vòng tròn số hiệu với DXF."""
    p = _palette(dark_bg)
    bw, bh = float(cut_spec.b_mm), float(cut_spec.h_mm)
    cov_s = 29.0
    fig = go.Figure()
    shapes: List[Dict[str, Any]] = [
        dict(type="rect", x0=0.0, y0=0.0, x1=bw, y1=bh, line=dict(color=p["conc_line"], width=2.0), fillcolor=p["conc_fill"], layer="below"),
        dict(type="rect", x0=cov_s, y0=cov_s, x1=bw - cov_s, y1=bh - cov_s, line=dict(color=p["stirrup"], width=1.6)),
    ]
    annots: List[Dict[str, Any]] = []

    main_x = [d.x_mm for d in cut_spec.bars if not d.is_extra]
    main_y = [d.y_mm for d in cut_spec.bars if not d.is_extra]
    ex_x = [d.x_mm for d in cut_spec.bars if d.is_extra]
    ex_y = [d.y_mm for d in cut_spec.bars if d.is_extra]
    if main_x:
        fig.add_trace(go.Scatter(x=main_x, y=main_y, mode="markers", marker=dict(size=10, color=p["main_bar"]), name="Thép chủ"))
    if ex_x:
        fig.add_trace(go.Scatter(x=ex_x, y=ex_y, mode="markers", marker=dict(size=10, color=p["extra_bar"]), name="Thép tăng cường"))

    _append_cad_dim_h(shapes, annots, 0.0, bw, -55.0, -5.0, str(cut_spec.b_mm), p["dim"], tick=14.0, font_size=9.2)
    _append_cad_dim_v(shapes, annots, 0.0, bh, -60.0, -5.0, str(cut_spec.h_mm), p["dim"], tick=14.0, font_size=9.2)
    top_txt = f"({cut_spec.top_main_mark}) {cut_spec.top_main_count}Ø{cut_spec.top_main_diam}" + (
        f" + ({cut_spec.top_add_mark}) {cut_spec.top_add_count}Ø{cut_spec.top_add_diam}" if cut_spec.top_add_count > 0 else ""
    )
    bot_txt = f"({cut_spec.bot_main_mark}) {cut_spec.bot_main_count}Ø{cut_spec.bot_main_diam}" + (
        f" + ({cut_spec.bot_add_mark}) {cut_spec.bot_add_count}Ø{cut_spec.bot_add_diam}" if cut_spec.bot_add_count > 0 else ""
    )
    annots.extend([
        dict(x=bw * 0.5, y=bh + 42.0, text=f"<b>Trên: {top_txt}</b>", showarrow=False, font=dict(size=9.2, color=p["main_bar"])),
        dict(x=bw * 0.5, y=-95.0, text=f"<b>Dưới: {bot_txt} | Đai {cut_spec.stirrup_label}</b>", showarrow=False, font=dict(size=9.0, color=p["txt"])),
    ])
    fig.update_layout(
        dragmode="pan",
        title=dict(text=f"{cut_spec.cut_name} ({cut_spec.b_mm}×{cut_spec.h_mm})", font=dict(size=12.5, color=p["txt"])),
        shapes=shapes,
        annotations=annots,
        paper_bgcolor=p["bg"],
        plot_bgcolor=p["bg"],
        height=340,
        margin=dict(l=16, r=16, t=40, b=20),
        xaxis=dict(range=[-110.0, bw + 90.0], showgrid=False, zeroline=False, showticklabels=False, scaleanchor="y", scaleratio=1),
        yaxis=dict(range=[-125.0, bh + 80.0], showgrid=False, zeroline=False, showticklabels=False),
        showlegend=False,
    )
    return fig


def plot_column_section_2d(col_rec_or_spec: Any, dark_bg: bool = False) -> go.Figure:
    """Vẽ mặt cắt ngang Cột (có đai bao 135° & đai C khi >= 6 thanh) dùng chung SSOT detailing_specs với DXF."""
    spec = col_rec_or_spec if isinstance(col_rec_or_spec, ColumnSectionSpec) else build_column_section_spec(col_rec_or_spec)
    p = _palette(dark_bg)
    bw, bh = float(spec.b_mm), float(spec.h_mm)
    cov_s = 25.0 + float(spec.stirrup_diam_mm) * 0.5
    fig = go.Figure()
    shapes: List[Dict[str, Any]] = [
        dict(type="rect", x0=0.0, y0=0.0, x1=bw, y1=bh, line=dict(color=p["conc_line"], width=2.0), fillcolor=p["conc_fill"], layer="below"),
        dict(type="rect", x0=cov_s, y0=cov_s, x1=bw - cov_s, y1=bh - cov_s, line=dict(color=p["stirrup"], width=1.6)),
    ]
    for (p1, p2) in spec.c_ties_segments_mm:
        shapes.append(dict(type="line", x0=p1[0], y0=p1[1], x1=p2[0], y1=p2[1], line=dict(color=p["stirrup"], width=1.4, dash="dash")))
    fig.add_trace(
        go.Scatter(
            x=[pt[0] for pt in spec.bar_coords_mm],
            y=[pt[1] for pt in spec.bar_coords_mm],
            mode="markers",
            marker=dict(size=10, color=p["main_bar"]),
            name=f"{spec.rebar_count}Ø{spec.rebar_diam_mm}",
        )
    )
    annots: List[Dict[str, Any]] = []
    _append_cad_dim_h(shapes, annots, 0.0, bw, -45.0, -5.0, str(spec.b_mm), p["dim"], tick=12.0, font_size=9.2)
    _append_cad_dim_v(shapes, annots, 0.0, bh, -50.0, -5.0, str(spec.h_mm), p["dim"], tick=12.0, font_size=9.2)
    annots.extend([
        dict(x=bw * 0.5, y=bh + 34.0, text=f"<b>{spec.top_row_count}Ø{spec.rebar_diam_mm}</b>", showarrow=False, font=dict(size=9.5, color=p["main_bar"])),
        dict(x=bw * 0.5, y=-82.0, text=f"<b>{spec.bot_row_count}Ø{spec.rebar_diam_mm} | Đai {spec.stirrup_label}</b>", showarrow=False, font=dict(size=9.2, color=p["txt"])),
    ])
    fig.update_layout(
        dragmode="pan",
        title=dict(text=f"Mặt cắt Cột {spec.type_code} ({spec.b_mm}×{spec.h_mm}) — {spec.rebar_count}Ø{spec.rebar_diam_mm}", font=dict(size=12.5, color=p["txt"])),
        shapes=shapes,
        annotations=annots,
        paper_bgcolor=p["bg"],
        plot_bgcolor=p["bg"],
        height=330,
        margin=dict(l=16, r=16, t=40, b=20),
        xaxis=dict(range=[-95.0, bw + 75.0], showgrid=False, zeroline=False, showticklabels=False, scaleanchor="y", scaleratio=1),
        yaxis=dict(range=[-110.0, bh + 65.0], showgrid=False, zeroline=False, showticklabels=False),
        showlegend=False,
    )
    return fig


def plot_column_elevation_2d(
    col_rec: Dict[str, Any],
    story_height_m: float = 3.4,
    is_top_story: bool = False,
    dark_bg: bool = False,
) -> go.Figure:
    """Vẽ mặt cắt dọc bố trí cốt thép Cột: thép chủ, vùng nối chồng 40d / neo mái và vùng đai dày–thưa."""
    p = _palette(dark_bg)
    cid = str(col_rec.get("col_id", "C1"))
    story = str(col_rec.get("story_name", ""))
    b_mm = int(col_rec.get("b_mm", 220))
    h_mm = int(col_rec.get("h_mm", 300))
    H = max(2.4, float(col_rec.get("height_m") or story_height_m or 3.4))
    cnt = max(4, int(col_rec.get("rebar_count", 4)))
    d = int(col_rec.get("rebar_diam_mm", 16))
    sd, s_sup, s_mid = parse_stirrup_label(col_rec.get("stirrup_label", ""), 8, 100, 200)

    w_vis = max(0.55, min(0.85, H * 0.20))
    beam_h = 0.40
    z_dense = max(0.55, H / 6.0)
    lap_len = round(max(0.45, 40.0 * d / 1000.0), 2)

    fig = go.Figure()
    shapes: List[Dict[str, Any]] = []
    annots: List[Dict[str, Any]] = []

    for y0, y1 in ((-beam_h, 0.0), (H - beam_h, H)):
        shapes.append(dict(type="rect", x0=-w_vis * 1.45, y0=y0, x1=w_vis * 1.45, y1=y1, line=dict(color=p["conc_line"], width=1.2), fillcolor=p["conc_fill"], layer="below"))
    shapes.append(dict(type="rect", x0=-w_vis / 2.0, y0=-beam_h, x1=w_vis / 2.0, y1=H + (0.0 if is_top_story else 0.70), line=dict(color=p["conc_line"], width=1.8), fillcolor=p["conc_fill"], layer="below"))

    ys_st: List[float] = []
    y_c = 0.05
    while y_c <= z_dense:
        ys_st.append(y_c)
        y_c += max(0.09, s_sup / 1000.0)
    y_c = z_dense + max(0.16, s_mid / 1000.0)
    while y_c < (H - beam_h - z_dense):
        ys_st.append(y_c)
        y_c += max(0.16, s_mid / 1000.0)
    y_c = H - beam_h - z_dense
    while y_c <= H - beam_h - 0.05:
        ys_st.append(y_c)
        y_c += max(0.09, s_sup / 1000.0)

    sx, sy = [], []
    x_bar_l, x_bar_r = -w_vis * 0.37, w_vis * 0.37
    for yv in ys_st:
        sx.extend([x_bar_l - 0.03, x_bar_r + 0.03, None])
        sy.extend([yv, yv, None])
    fig.add_trace(go.Scatter(x=sx, y=sy, mode="lines", line=dict(color=p["stirrup"], width=1.2), name=f"Đai {col_rec.get('stirrup_label', f'Ø{sd}a{s_sup}/{s_mid}')}", hoverinfo="skip"))

    bar_xs = [x_bar_l, x_bar_r] + ([0.0] if cnt >= 6 else [])
    y_lap_bot = z_dense * 0.95
    y_lap_top = min(H - beam_h - 0.25, y_lap_bot + lap_len)

    lx_all, ly_all = [], []
    for bx in bar_xs:
        if is_top_story:
            hook_dir = -1.0 if bx <= 0 else 1.0
            lx_all.extend([bx, bx, bx + hook_dir * 0.30, None])
            ly_all.extend([-beam_h + 0.06, H - 0.06, H - 0.06, None])
        else:
            lx_all.extend([bx, bx, None])
            ly_all.extend([-beam_h + 0.06, H + 0.62, None])
    fig.add_trace(go.Scatter(x=lx_all, y=ly_all, mode="lines", line=dict(color=p["main_bar"], width=3.0), name=f"Thép dọc {cnt}Ø{d}", hoverinfo="skip"))

    if not is_top_story:
        sp_x, sp_y = [], []
        for bx in (x_bar_l, x_bar_r):
            off = 0.05 if bx < 0 else -0.05
            sp_x.extend([bx + off, bx + off, None])
            sp_y.extend([y_lap_bot, y_lap_top, None])
        fig.add_trace(go.Scatter(x=sp_x, y=sp_y, mode="lines", line=dict(color=p["extra_bar"], width=2.8), name=f"Vùng nối chồng L_lap={lap_len:.2f}m (40d)", hoverinfo="skip"))
        annots.append(dict(x=w_vis * 0.55, y=0.5 * (y_lap_bot + y_lap_top), text=f"<b>Nối chồng 40d = {lap_len:.2f}m</b><br>(ngoài vùng khớp dẻo)", showarrow=True, ax=58, ay=0, arrowcolor=p["extra_bar"], xanchor="left", font=dict(size=9.5, color=p["extra_bar"]), bgcolor=p["label_bg"], borderpad=2))
    else:
        annots.append(dict(x=w_vis * 0.55, y=H - 0.10, text="<b>Neo bẻ mỏ mái ≥ 20d</b>", showarrow=True, ax=45, ay=0, arrowcolor=p["main_bar"], xanchor="left", font=dict(size=9.5, color=p["main_bar"]), bgcolor=p["label_bg"], borderpad=2))

    _append_cad_dim_v(shapes, annots, 0.0, z_dense, -w_vis * 0.85, -w_vis * 0.52, f"{int(round(z_dense * 1000))}", p["stirrup"], tick=0.05, font_size=8.8)
    _append_cad_dim_v(shapes, annots, z_dense, H - beam_h - z_dense, -w_vis * 0.85, -w_vis * 0.52, f"{int(round((H - beam_h - 2 * z_dense) * 1000))}", p["dim"], tick=0.05, font_size=8.8)
    _append_cad_dim_v(shapes, annots, H - beam_h - z_dense, H - beam_h, -w_vis * 0.85, -w_vis * 0.52, f"{int(round(z_dense * 1000))}", p["stirrup"], tick=0.05, font_size=8.8)
    _append_cad_dim_v(shapes, annots, 0.0, H, -w_vis * 1.48, -w_vis * 0.90, f"H = {int(round(H * 1000))}", p["txt"], tick=0.055, font_size=9.4)
    _append_cad_level_mark(shapes, annots, w_vis * 0.72, 0.0, "Sàn dưới", p["dim"], size=0.09)
    _append_cad_level_mark(shapes, annots, w_vis * 0.72, H, f"+{H:.2f}m", p["dim"], size=0.09)

    annots.extend(
        [
            dict(
                x=-w_vis * 0.65,
                y=z_dense * 0.5,
                text=f"② Đai dày Ø{sd}a{s_sup}<br>(H/6={int(round(z_dense * 1000))})",
                showarrow=False,
                xanchor="right",
                font=dict(size=9.2, color=p["stirrup"]),
            ),
            dict(
                x=-w_vis * 0.65,
                y=(H - beam_h) * 0.52,
                text=f"Đai giữa Ø{sd}a{s_mid}",
                showarrow=False,
                xanchor="right",
                font=dict(size=9.5, color=p["stirrup"]),
            ),
            dict(
                x=-w_vis * 0.65,
                y=H - beam_h - z_dense * 0.45,
                text=f"Đai dày Ø{sd}a{s_sup}",
                showarrow=False,
                xanchor="right",
                font=dict(size=9.5, color=p["stirrup"]),
            ),
            dict(
                x=w_vis * 0.55,
                y=H * 0.68,
                text=f"<b>Thép dọc: {cnt}Ø{d}</b><br>Tiết diện: {b_mm}×{h_mm} mm<br>Đai: Ø{sd}a{s_sup}/{s_mid}",
                showarrow=False,
                xanchor="left",
                font=dict(size=10, color=p["txt"]),
                bgcolor=p["label_bg"],
                borderpad=3,
            ),
        ]
    )

    fig.update_layout(
        dragmode="pan",
        title=dict(text=f"Mặt cắt dọc Cột {cid} ({story}) — {cnt}Ø{d} | {col_rec.get('stirrup_label', '')}", font=dict(size=13, color=p["txt"])),
        shapes=shapes,
        annotations=annots,
        paper_bgcolor=p["bg"],
        plot_bgcolor=p["bg"],
        height=440,
        margin=dict(l=14, r=14, t=44, b=24),
        xaxis=dict(range=[-w_vis * 2.1, w_vis * 2.35], showgrid=False, zeroline=False, showticklabels=False),
        yaxis=dict(range=[-beam_h - 0.15, H + (0.25 if is_top_story else 0.85)], showgrid=False, zeroline=False, showticklabels=False),
        legend=dict(orientation="h", yanchor="bottom", y=-0.10, xanchor="center", x=0.5, font=dict(size=9.5, color=p["txt"])),
    )
    return fig
