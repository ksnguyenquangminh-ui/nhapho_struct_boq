"""
Bộ bản vẽ bố trí cốt thép 2D chuẩn thi công (Plotly CAD):
1. Dầm: Mặt cắt dọc (thép chạy suốt, tăng cường gối L/3, nhịp 0.75L, vùng đai L/4-L/2-L/4).
2. Cột: Mặt cắt dọc cột (thép chủ, vùng nối chồng 40d / neo mái, đai dày-thưa).
3. Bản sàn: Mặt bằng bố trí thép lớp dưới, thép mũ gối L/4, ban công & lỗ cầu thang.
4. Cầu thang: Mặt cắt dọc bản thang (tách thép chịu kéo góc lõm, chiếu nghỉ & DCN).
5. Móng: Mặt bằng & Mặt cắt đứng bố trí thép (Móng đơn / Móng băng / Đài cọc ép).
"""

import math
import re
from typing import Any, Dict, List, Optional, Tuple

import plotly.graph_objects as go

from core.design.foundation_design import ensure_pile_cap_cage_fields
from core.design.rebar_user_check import parse_mesh_label, parse_stirrup_label
from models.project_model import ProjectInfo, get_effective_tie_beam_dims, get_story_slab_level_name, make_slab_panel_id


def _palette(dark_bg: bool) -> Dict[str, str]:
    if dark_bg:
        return {
            "bg": "#0d1512",
            "txt": "#e2e8f0",
            "dim": "#94a3b8",
            "conc_fill": "rgba(148, 163, 184, 0.14)",
            "conc_line": "#cbd5e1",
            "lean_fill": "rgba(100, 116, 139, 0.25)",
            "main_bar": "#f87171",
            "extra_bar": "#38bdf8",
            "stirrup": "#4ade80",
            "grid": "rgba(148, 163, 184, 0.38)",
            "bubble_bg": "#1d4ed8",
            "bubble_txt": "#ffffff",
            "label_bg": "rgba(15, 23, 42, 0.82)",
            "pile_fill": "rgba(250, 204, 21, 0.22)",
            "pile_line": "#facc15",
            "warn": "#fbbf24",
        }
    return {
        "bg": "#ffffff",
        "txt": "#0f172a",
        "dim": "#475569",
        "conc_fill": "rgba(226, 232, 240, 0.55)",
        "conc_line": "#1e293b",
        "lean_fill": "rgba(203, 213, 225, 0.70)",
        "main_bar": "#dc2626",
        "extra_bar": "#2563eb",
        "stirrup": "#15803d",
        "grid": "rgba(100, 116, 139, 0.40)",
        "bubble_bg": "#1d4ed8",
        "bubble_txt": "#ffffff",
        "label_bg": "rgba(255, 255, 255, 0.88)",
        "pile_fill": "rgba(217, 119, 6, 0.16)",
        "pile_line": "#b45309",
        "warn": "#b45309",
    }


def _extract_col_neck(label: str, default_b: int = 250, default_h: int = 250) -> Tuple[int, int]:
    m = re.search(r"(\d+)\s*[×xX]\s*(\d+)", str(label or ""))
    if m:
        return int(m.group(1)), int(m.group(2))
    return default_b, default_h


def _append_cad_dim_h(
    shapes: List[Dict[str, Any]],
    annots: List[Dict[str, Any]],
    x0: float,
    x1: float,
    y_dim: float,
    y_ref: float,
    text: str,
    color: str,
    tick: float = 0.055,
    font_size: float = 9.2,
) -> None:
    """Thêm đường kích thước ngang chuẩn CAD (2 đường gióng + gạch chéo 45° + số mm)."""
    if abs(x1 - x0) <= 1e-4:
        return
    ext = tick * 1.15 if y_dim >= y_ref else -tick * 1.15
    for sx0, sy0, sx1, sy1 in (
        (x0, y_ref, x0, y_dim + ext),
        (x1, y_ref, x1, y_dim + ext),
        (x0 - tick, y_dim, x1 + tick, y_dim),
        (x0 - tick * 0.65, y_dim - tick * 0.65, x0 + tick * 0.65, y_dim + tick * 0.65),
        (x1 - tick * 0.65, y_dim - tick * 0.65, x1 + tick * 0.65, y_dim + tick * 0.65),
    ):
        shapes.append(dict(type="line", x0=sx0, y0=sy0, x1=sx1, y1=sy1, line=dict(color=color, width=1.05)))
    annots.append(
        dict(
            x=0.5 * (x0 + x1),
            y=y_dim + (tick * 1.25 if y_dim >= y_ref else -tick * 1.35),
            text=f"<b>{text}</b>",
            showarrow=False,
            font=dict(size=font_size, color=color),
        )
    )


def _append_cad_dim_v(
    shapes: List[Dict[str, Any]],
    annots: List[Dict[str, Any]],
    y0: float,
    y1: float,
    x_dim: float,
    x_ref: float,
    text: str,
    color: str,
    tick: float = 0.055,
    font_size: float = 9.2,
) -> None:
    """Thêm đường kích thước đứng chuẩn CAD (2 đường gióng + gạch chéo 45° + số mm)."""
    if abs(y1 - y0) <= 1e-4:
        return
    ext = tick * 1.15 if x_dim >= x_ref else -tick * 1.15
    for sx0, sy0, sx1, sy1 in (
        (x_ref, y0, x_dim + ext, y0),
        (x_ref, y1, x_dim + ext, y1),
        (x_dim, y0 - tick, x_dim, y1 + tick),
        (x_dim - tick * 0.65, y0 - tick * 0.65, x_dim + tick * 0.65, y0 + tick * 0.65),
        (x_dim - tick * 0.65, y1 - tick * 0.65, x_dim + tick * 0.65, y1 + tick * 0.65),
    ):
        shapes.append(dict(type="line", x0=sx0, y0=sy0, x1=sx1, y1=sy1, line=dict(color=color, width=1.05)))
    annots.append(
        dict(
            x=x_dim + (tick * 1.55 if x_dim >= x_ref else -tick * 1.55),
            y=0.5 * (y0 + y1),
            text=f"<b>{text}</b>",
            textangle=-90,
            showarrow=False,
            font=dict(size=font_size, color=color),
        )
    )


def _append_cad_level_mark(
    shapes: List[Dict[str, Any]],
    annots: List[Dict[str, Any]],
    x: float,
    y: float,
    elev_text: str,
    color: str,
    size: float = 0.09,
) -> None:
    """Ký hiệu cao độ tam giác chuẩn bản vẽ TCVN (VD: ±0.000, -1.500)."""
    shapes.append(
        dict(
            type="path",
            path=f"M {x},{y} L {x - size * 0.7},{y + size} L {x + size * 0.7},{y + size} Z",
            line=dict(color=color, width=1.2),
            fillcolor=color,
        )
    )
    shapes.append(
        dict(type="line", x0=x - size * 0.7, y0=y + size, x1=x + size * 3.8, y1=y + size, line=dict(color=color, width=1.1))
    )
    annots.append(
        dict(
            x=x + size * 0.9,
            y=y + size * 1.55,
            text=f"<b>{elev_text}</b>",
            xanchor="left",
            showarrow=False,
            font=dict(size=8.8, color=color),
        )
    )


# ==============================================================================
# 1. MẶT CẮT DỌC DẦM (LONGITUDINAL ELEVATION)
# ==============================================================================
def plot_beam_longitudinal_2d(beam_rec: Dict[str, Any], dark_bg: bool = False) -> go.Figure:
    """Vẽ mặt cắt dọc bố trí cốt thép dầm (kèm vùng đai L/4 - L/2 - L/4 & mặt cắt 1-1, 2-2, 3-3)."""
    p = _palette(dark_bg)
    bid = str(beam_rec.get("beam_id", "D1"))
    story = str(beam_rec.get("story_name", ""))
    L = max(1.5, float(beam_rec.get("span_m", 4.0) or 4.0))
    b_mm = int(beam_rec.get("b_mm", 200))
    h_mm = int(beam_rec.get("h_mm", 400))

    tl = beam_rec.get("top_left", {})
    bm = beam_rec.get("bot_mid", {})
    tr = beam_rec.get("top_right", {})
    sh = beam_rec.get("shear", {})

    t_mc, t_md = int(tl.get("main_count", 2)), int(tl.get("main_diam_mm", 16))
    tl_ac, tl_ad = int(tl.get("add_count", 0)), int(tl.get("add_diam_mm", 0))
    tr_ac, tr_ad = int(tr.get("add_count", 0)), int(tr.get("add_diam_mm", 0))
    b_mc, b_md = int(bm.get("main_count", 2)), int(bm.get("main_diam_mm", 16))
    bm_ac, bm_ad = int(bm.get("add_count", 0)), int(bm.get("add_diam_mm", 0))
    sd, s_sup, s_mid = parse_stirrup_label(sh.get("label", ""), 8, 100, 200)

    # Tỷ lệ phóng đứng hợp lý để 2 lớp thép tách bạch, dễ đọc
    H = max(0.85, min(1.25, L * 0.24))
    cw = max(0.28, min(0.45, L * 0.08))
    cov_x = 0.06
    y_top1 = H * 0.87
    y_top2 = H * 0.74
    y_bot1 = H * 0.13
    y_bot2 = H * 0.26

    fig = go.Figure()
    shapes: List[Dict[str, Any]] = []
    annots: List[Dict[str, Any]] = []

    # 1. Cột gối trái & cột gối phải
    for x0, x1 in ((-cw, 0.0), (L, L + cw)):
        shapes.append(
            dict(
                type="rect",
                x0=x0,
                y0=-H * 0.42,
                x1=x1,
                y1=H * 1.42,
                line=dict(color=p["conc_line"], width=1.4),
                fillcolor=p["conc_fill"],
                layer="below",
            )
        )

    # 2. Thân dầm bê tông
    shapes.append(
        dict(
            type="rect",
            x0=0.0,
            y0=0.0,
            x1=L,
            y1=H,
            line=dict(color=p["conc_line"], width=1.8),
            fillcolor=p["conc_fill"],
            layer="below",
        )
    )

    # 3. Cốt đai rải dọc thân dầm (vùng gối L/4 dày, vùng nhịp L/2 thưa)
    l4 = L / 4.0
    xs_st: List[float] = []
    step_sup_vis = max(0.08, min(0.14, (s_sup / 1000.0) * 1.15))
    step_mid_vis = max(0.15, min(0.26, (s_mid / 1000.0) * 1.15))
    x_cur = 0.05
    while x_cur <= l4 + 1e-4:
        xs_st.append(x_cur)
        x_cur += step_sup_vis
    x_cur = l4 + step_mid_vis
    while x_cur < L - l4 - 1e-4:
        xs_st.append(x_cur)
        x_cur += step_mid_vis
    x_cur = L - l4
    while x_cur <= L - 0.04:
        xs_st.append(x_cur)
        x_cur += step_sup_vis

    st_x, st_y = [], []
    for xv in xs_st:
        st_x.extend([xv, xv, None])
        st_y.extend([y_bot1 - 0.03, y_top1 + 0.03, None])
    fig.add_trace(
        go.Scatter(
            x=st_x,
            y=st_y,
            mode="lines",
            line=dict(color=p["stirrup"], width=1.2),
            name=f"Đai {sh.get('label', f'Ø{sd}a{s_sup}/{s_mid}')}",
            hoverinfo="skip",
        )
    )

    # 4. Thép trên chạy suốt (neo bẻ mỏ 90° vào cột)
    fig.add_trace(
        go.Scatter(
            x=[-cw + cov_x, -cw + cov_x, L + cw - cov_x, L + cw - cov_x],
            y=[y_top1 - 0.30, y_top1, y_top1, y_top1 - 0.30],
            mode="lines",
            line=dict(color=p["main_bar"], width=3.2),
            name=f"Thép trên suốt ({t_mc}Ø{t_md})",
            hovertemplate=f"Thép trên chạy suốt: {t_mc}Ø{t_md}<extra></extra>",
        )
    )
    annots.append(
        dict(
            x=L * 0.50,
            y=H * 1.16,
            text=f"<b>Thép trên suốt: {t_mc}Ø{t_md}</b>",
            showarrow=True,
            ax=0,
            ay=-14,
            arrowcolor=p["main_bar"],
            font=dict(size=10.5, color=p["main_bar"]),
            bgcolor=p["label_bg"],
            borderpad=2,
        )
    )

    # 5. Thép tăng cường gối trái (cắt L/3)
    l3 = L / 3.0
    if tl_ac > 0 and tl_ad > 0:
        fig.add_trace(
            go.Scatter(
                x=[-cw + cov_x * 1.6, -cw + cov_x * 1.6, l3],
                y=[y_top2 - 0.24, y_top2, y_top2],
                mode="lines",
                line=dict(color=p["extra_bar"], width=3.0),
                name=f"Tăng cường gối trái ({tl_ac}Ø{tl_ad})",
                hovertemplate=f"Tăng cường gối trái: {tl_ac}Ø{tl_ad} (dài L/3 = {l3:.2f}m)<extra></extra>",
            )
        )
        annots.append(
            dict(
                x=l3 * 0.52,
                y=H * 1.36,
                text=f"<b>Gối trái: +{tl_ac}Ø{tl_ad} (L/3={l3:.2f}m)</b>",
                showarrow=True,
                ax=0,
                ay=-18,
                arrowcolor=p["extra_bar"],
                font=dict(size=10, color=p["extra_bar"]),
                bgcolor=p["label_bg"],
                borderpad=2,
            )
        )

    # 6. Thép tăng cường gối phải (cắt L/3)
    if tr_ac > 0 and tr_ad > 0:
        fig.add_trace(
            go.Scatter(
                x=[L - l3, L + cw - cov_x * 1.6, L + cw - cov_x * 1.6],
                y=[y_top2, y_top2, y_top2 - 0.24],
                mode="lines",
                line=dict(color=p["extra_bar"], width=3.0),
                name=f"Tăng cường gối phải ({tr_ac}Ø{tr_ad})",
                hovertemplate=f"Tăng cường gối phải: {tr_ac}Ø{tr_ad} (dài L/3 = {l3:.2f}m)<extra></extra>",
            )
        )
        annots.append(
            dict(
                x=L - l3 * 0.52,
                y=H * 1.36,
                text=f"<b>Gối phải: +{tr_ac}Ø{tr_ad} (L/3={l3:.2f}m)</b>",
                showarrow=True,
                ax=0,
                ay=-18,
                arrowcolor=p["extra_bar"],
                font=dict(size=10, color=p["extra_bar"]),
                bgcolor=p["label_bg"],
                borderpad=2,
            )
        )

    # 7. Thép dưới chạy suốt
    fig.add_trace(
        go.Scatter(
            x=[-cw + cov_x, -cw + cov_x, L + cw - cov_x, L + cw - cov_x],
            y=[y_bot1 + 0.26, y_bot1, y_bot1, y_bot1 + 0.26],
            mode="lines",
            line=dict(color=p["main_bar"], width=3.2),
            name=f"Thép dưới suốt ({b_mc}Ø{b_md})",
            hovertemplate=f"Thép dưới chạy suốt: {b_mc}Ø{b_md}<extra></extra>",
        )
    )
    annots.append(
        dict(
            x=L * 0.22,
            y=-H * 0.18,
            text=f"<b>Thép dưới suốt: {b_mc}Ø{b_md}</b>",
            showarrow=True,
            ax=0,
            ay=14,
            arrowcolor=p["main_bar"],
            font=dict(size=10.5, color=p["main_bar"]),
            bgcolor=p["label_bg"],
            borderpad=2,
        )
    )

    # 8. Thép tăng cường giữa nhịp (dài 0.75L)
    if bm_ac > 0 and bm_ad > 0:
        fig.add_trace(
            go.Scatter(
                x=[L * 0.125, L * 0.875],
                y=[y_bot2, y_bot2],
                mode="lines",
                line=dict(color=p["extra_bar"], width=3.0),
                name=f"Tăng cường nhịp ({bm_ac}Ø{bm_ad})",
                hovertemplate=f"Tăng cường giữa nhịp: {bm_ac}Ø{bm_ad} (dài 0.75L = {0.75 * L:.2f}m)<extra></extra>",
            )
        )
        annots.append(
            dict(
                x=L * 0.65,
                y=-H * 0.18,
                text=f"<b>Tăng cường nhịp: +{bm_ac}Ø{bm_ad} (0.75L={0.75 * L:.2f}m)</b>",
                showarrow=True,
                ax=0,
                ay=14,
                arrowcolor=p["extra_bar"],
                font=dict(size=10, color=p["extra_bar"]),
                bgcolor=p["label_bg"],
                borderpad=2,
            )
        )

    # 9. Ký hiệu vị trí 3 mặt cắt ngang 1-1, 2-2, 3-3
    for cx, tag in ((L * 0.12, "1-1"), (L * 0.50, "2-2"), (L * 0.88, "3-3")):
        shapes.append(
            dict(
                type="line",
                x0=cx,
                y0=-H * 0.08,
                x1=cx,
                y1=H * 1.08,
                line=dict(color=p["dim"], width=1.1, dash="dashdot"),
            )
        )
        annots.append(
            dict(x=cx, y=H * 1.08, text=f"<b>{tag}</b>", showarrow=False, font=dict(size=9.5, color=p["dim"]))
        )

    # 10. Đường kích thước CAD gạch chéo 45° phân vùng đai L/4 - L/2 - L/4 & tổng nhịp L (mm)
    y_d1 = -H * 0.36
    y_d2 = -H * 0.54
    tk_b = max(0.04, min(0.07, L * 0.014))
    for x0, x1, txt in (
        (0.0, l4, f"{int(round(l4 * 1000))} (⑤ Ø{sd}a{s_sup})"),
        (l4, L - l4, f"{int(round((L - 2 * l4) * 1000))} (⑤ Ø{sd}a{s_mid})"),
        (L - l4, L, f"{int(round(l4 * 1000))} (⑤ Ø{sd}a{s_sup})"),
    ):
        _append_cad_dim_h(shapes, annots, x0, x1, y_d1, -0.02, txt, p["stirrup"], tick=tk_b, font_size=9.0)
    _append_cad_dim_h(
        shapes,
        annots,
        0.0,
        L,
        y_d2,
        y_d1,
        f"L = {int(round(L * 1000))} mm | ① Trên {t_mc}Ø{t_md} • ② Dưới {b_mc}Ø{b_md} | {b_mm}×{h_mm} mm",
        p["txt"],
        tick=tk_b,
        font_size=9.4,
    )
    if h_mm >= 700:
        fig.add_trace(
            go.Scatter(
                x=[0.02, L - 0.02],
                y=[H * 0.5, H * 0.5],
                mode="lines",
                line=dict(color="#a855f7", width=1.8, dash="dash"),
                name="⑥ Thép giá hông 2Ø12 (§10.3.3)",
                hoverinfo="skip",
            )
        )

    fig.update_layout(
        dragmode="pan",
        title=dict(text=f"Mặt cắt dọc Dầm đơn (1 nhịp) {bid} ({story}) — {b_mm}×{h_mm} mm (Neo bẻ mỏ 2 gối biên)", font=dict(size=13.5, color=p["txt"])),
        shapes=shapes,
        annotations=annots,
        paper_bgcolor=p["bg"],
        plot_bgcolor=p["bg"],
        height=390,
        margin=dict(l=20, r=20, t=46, b=24),
        xaxis=dict(range=[-cw - 0.25, L + cw + 0.25], showgrid=False, zeroline=False, showticklabels=False),
        yaxis=dict(range=[-H * 0.62, H * 1.58], showgrid=False, zeroline=False, showticklabels=False),
        legend=dict(orientation="h", yanchor="bottom", y=-0.12, xanchor="center", x=0.5, font=dict(size=10, color=p["txt"])),
    )
    return fig




# ==============================================================================
# 1B. MẶT CẮT DỌC DẦM LIÊN TỤC NHIỀU NHỊP (CONTINUOUS MULTI-SPAN BEAM ELEVATION)
# ==============================================================================
def plot_continuous_beam_longitudinal_2d(
    line_spans: List[Dict[str, Any]],
    line_title: str = "",
    dark_bg: bool = False,
) -> go.Figure:
    """
    Vẽ Mặt cắt dọc bố trí cốt thép TOÀN TUYẾN Dầm liên tục (N >= 2 nhịp):
    - Đầy đủ N+1 cột đỡ kèm nhãn trục (A, B, C... hoặc 1, 2, 3...).
    - Thép chạy suốt trên & dưới xuyên qua toàn bộ gối giữa, chỉ bẻ mỏ neo 90° ở 2 cột biên.
    - Thép tăng cường gối giữa vẽ thành 1 thanh thẳng liên tục xuyên cột sang 2 bên (L_k/3 + b_cột + L_{k+1}/3).
    - Thép tăng cường nhịp dưới (0.75 L_k) & vùng rải đai dày (L_k/4) – thưa (L_k/2) cho từng nhịp.
    - Ký hiệu rõ mặt cắt ngang Gối biên (1-1), Giữa nhịp (2-2) và Gối giữa (3-3).
    """
    if not line_spans:
        return go.Figure()
    if len(line_spans) == 1:
        return plot_beam_longitudinal_2d(line_spans[0], dark_bg=dark_bg)

    p = _palette(dark_bg)
    n_sp = len(line_spans)
    story = str(line_spans[0].get("story_name", ""))
    spans_L = [max(1.2, float(sp.get("span_m", 4.0) or 4.0)) for sp in line_spans]
    total_L_clear = sum(spans_L)
    cw = max(0.32, min(0.48, total_L_clear * 0.028))

    # Tọa độ cột và từng nhịp dọc trục X
    col_x0: List[float] = []
    col_x1: List[float] = []
    span_x0: List[float] = []
    span_x1: List[float] = []

    cur_x = 0.0
    for k in range(n_sp):
        col_x0.append(cur_x)
        col_x1.append(cur_x + cw)
        span_x0.append(cur_x + cw)
        span_x1.append(cur_x + cw + spans_L[k])
        cur_x += cw + spans_L[k]
    col_x0.append(cur_x)
    col_x1.append(cur_x + cw)
    x_total_end = cur_x + cw

    # Tỷ lệ chiều cao hiển thị (phóng đứng vừa đủ tách bạch 2 lớp thép)
    max_h_mm = max(int(sp.get("h_mm", 400)) for sp in line_spans)
    H_ref = max(1.15, min(2.2, total_L_clear * 0.145))

    def _span_h_vis(sp: Dict[str, Any]) -> float:
        return H_ref * (int(sp.get("h_mm", max_h_mm)) / max(max_h_mm, 1))

    y_top_beam = H_ref
    cov_x = cw * 0.22
    y_top1 = y_top_beam - H_ref * 0.12
    y_top2 = y_top_beam - H_ref * 0.25

    fig = go.Figure()
    shapes: List[Dict[str, Any]] = []
    annots: List[Dict[str, Any]] = []

    # 1. Vẽ N+1 cột đỡ & tên trục cột phía trên
    sup_names: List[str] = [str(line_spans[0].get("left_support_name", "Gối 1"))]
    for sp in line_spans:
        sup_names.append(str(sp.get("right_support_name", "Gối")))

    for ci in range(n_sp + 1):
        cx0, cx1 = col_x0[ci], col_x1[ci]
        cmid = 0.5 * (cx0 + cx1)
        is_end = ci in (0, n_sp)
        shapes.append(
            dict(
                type="rect",
                x0=cx0,
                y0=-H_ref * 0.45,
                x1=cx1,
                y1=y_top_beam + H_ref * 0.55,
                line=dict(color=p["conc_line"], width=1.5),
                fillcolor=p["conc_fill"],
                layer="below",
            )
        )
        annots.append(
            dict(
                x=cmid,
                y=y_top_beam + H_ref * 0.72,
                text=f"<b>{sup_names[ci]}</b>" + ("<br>(Biên)" if is_end else "<br>(Giữa)"),
                showarrow=False,
                font=dict(size=9.5, color=p["txt"]),
                bgcolor=p["label_bg"],
                bordercolor=p["conc_line"],
                borderwidth=0.8,
                borderpad=2,
            )
        )

    # 2. Vẽ thân bê tông từng nhịp (đỉnh dầm bằng cốt mặt sàn y_top_beam) + Cốt đai từng nhịp
    st_x: List[Any] = []
    st_y: List[Any] = []
    bot_main_x: List[Any] = []
    bot_main_y: List[Any] = []
    ex_top_x: List[Any] = []
    ex_top_y: List[Any] = []
    ex_bot_x: List[Any] = []
    ex_bot_y: List[Any] = []

    for k, sp in enumerate(line_spans):
        sx0, sx1 = span_x0[k], span_x1[k]
        Lk = spans_L[k]
        hk = _span_h_vis(sp)
        yb_k = y_top_beam - hk
        y_bot1_k = yb_k + H_ref * 0.12
        y_bot2_k = yb_k + H_ref * 0.25

        shapes.append(
            dict(
                type="rect",
                x0=sx0,
                y0=yb_k,
                x1=sx1,
                y1=y_top_beam,
                line=dict(color=p["conc_line"], width=1.8),
                fillcolor=p["conc_fill"],
                layer="below",
            )
        )

        # Cốt đai dày L/4 hai đầu - thưa L/2 giữa nhịp
        sh = sp.get("shear", {})
        sd, s_sup, s_mid = parse_stirrup_label(sh.get("label", ""), 8, 100, 200)
        l4 = Lk / 4.0
        step_sup_v = max(0.11, min(0.18, (s_sup / 1000.0) * 1.25))
        step_mid_v = max(0.20, min(0.32, (s_mid / 1000.0) * 1.25))

        xs_st: List[float] = []
        xc = sx0 + 0.06
        while xc <= sx0 + l4 + 1e-4:
            xs_st.append(xc)
            xc += step_sup_v
        xc = sx0 + l4 + step_mid_v
        while xc < sx1 - l4 - 1e-4:
            xs_st.append(xc)
            xc += step_mid_v
        xc = sx1 - l4
        while xc <= sx1 - 0.05:
            xs_st.append(xc)
            xc += step_sup_v

        for xv in xs_st:
            st_x.extend([xv, xv, None])
            st_y.extend([y_bot1_k - 0.03, y_top1 + 0.03, None])

        # Thép dưới chạy suốt nhịp k (nếu cao độ đáy bằng nhau sẽ nối thẳng xuyên cột)
        x_b_start = col_x0[0] + cov_x if k == 0 else col_x0[k]
        x_b_end = col_x1[n_sp] - cov_x if k == n_sp - 1 else col_x1[k + 1]
        if k == 0:
            bot_main_x.extend([x_b_start, x_b_start])
            bot_main_y.extend([y_bot1_k + H_ref * 0.28, y_bot1_k])
        else:
            bot_main_x.append(x_b_start)
            bot_main_y.append(y_bot1_k)
        bot_main_x.append(x_b_end)
        bot_main_y.append(y_bot1_k)
        if k == n_sp - 1:
            bot_main_x.extend([x_b_end, None])
            bot_main_y.extend([y_bot1_k + H_ref * 0.28, None])

        # Thép dưới tăng cường giữa nhịp k (dài 0.75 * L_k)
        bm = sp.get("bot_mid", {})
        bm_ac, bm_ad = int(bm.get("add_count", 0)), int(bm.get("add_diam_mm", 0))
        if bm_ac > 0 and bm_ad > 0:
            ex_bot_x.extend([sx0 + 0.125 * Lk, sx1 - 0.125 * Lk, None])
            ex_bot_y.extend([y_bot2_k, y_bot2_k, None])
            annots.append(
                dict(
                    x=0.5 * (sx0 + sx1),
                    y=yb_k - H_ref * 0.16,
                    text=f"<b>+{bm_ac}Ø{bm_ad}</b> (0.75L={0.75 * Lk:.2f}m)",
                    showarrow=False,
                    font=dict(size=9.2, color=p["extra_bar"]),
                    bgcolor=p["label_bg"],
                    borderpad=1.5,
                )
            )

        # Nhãn nhịp & bước đai phía dưới từng nhịp
        y_d1 = -H_ref * 0.36
        shapes.append(dict(type="line", x0=sx0, y0=y_d1, x1=sx1, y1=y_d1, line=dict(color=p["stirrup"], width=1.1)))
        annots.append(
            dict(
                x=0.5 * (sx0 + sx1),
                y=y_d1 - H_ref * 0.10,
                text=f"<b>{sp['beam_id']}</b> ({sp['b_mm']}×{sp['h_mm']}) • L={Lk:.2f}m • Ø{sd}a{s_sup}/{s_mid}",
                showarrow=False,
                font=dict(size=9.2, color=p["txt"]),
            )
        )

    # 3. Thép trên chạy suốt TOÀN TUYẾN (chỉ bẻ mỏ neo 90° ở 2 cột biên!)
    t_mc = int(line_spans[0]["top_left"].get("main_count", 2))
    t_md = int(line_spans[0]["top_left"].get("main_diam_mm", 16))
    b_mc = int(line_spans[0]["bot_mid"].get("main_count", 2))
    b_md = int(line_spans[0]["bot_mid"].get("main_diam_mm", 16))

    fig.add_trace(
        go.Scatter(
            x=st_x,
            y=st_y,
            mode="lines",
            line=dict(color=p["stirrup"], width=1.1),
            name="Cốt đai (dày L/4 gối, thưa L/2 nhịp)",
            hoverinfo="skip",
        )
    )
    fig.add_trace(
        go.Scatter(
            x=[col_x0[0] + cov_x, col_x0[0] + cov_x, col_x1[n_sp] - cov_x, col_x1[n_sp] - cov_x],
            y=[y_top1 - H_ref * 0.32, y_top1, y_top1, y_top1 - H_ref * 0.32],
            mode="lines",
            line=dict(color=p["main_bar"], width=3.2),
            name=f"Thép trên chạy suốt toàn tuyến ({t_mc}Ø{t_md})",
            hovertemplate=f"Thép trên chạy suốt toàn tuyến: {t_mc}Ø{t_md}<extra></extra>",
        )
    )
    fig.add_trace(
        go.Scatter(
            x=bot_main_x,
            y=bot_main_y,
            mode="lines",
            line=dict(color=p["main_bar"], width=3.2),
            name=f"Thép dưới chạy suốt toàn tuyến ({b_mc}Ø{b_md})",
            hovertemplate=f"Thép dưới chạy suốt toàn tuyến: {b_mc}Ø{b_md}<extra></extra>",
        )
    )

    # 4. Thép tăng cường GỐI BIÊN (bẻ mỏ neo 90° vào cột biên) & GỐI GIỮA (chạy thẳng xuyên cột sang 2 bên!)
    # 4a. Gối biên trái (nhịp 0)
    tl0 = line_spans[0]["top_left"]
    if int(tl0.get("add_count", 0)) > 0 and int(tl0.get("add_diam_mm", 0)) > 0:
        ac, ad = int(tl0["add_count"]), int(tl0["add_diam_mm"])
        cut_l = spans_L[0] / 3.0
        ex_top_x.extend([col_x0[0] + cov_x * 1.6, col_x0[0] + cov_x * 1.6, span_x0[0] + cut_l, None])
        ex_top_y.extend([y_top2 - H_ref * 0.24, y_top2, y_top2, None])
        annots.append(
            dict(
                x=span_x0[0] + cut_l * 0.55,
                y=y_top_beam + H_ref * 0.22,
                text=f"<b>+{ac}Ø{ad}</b> (L/3={cut_l:.2f}m)",
                showarrow=False,
                font=dict(size=9.2, color=p["extra_bar"]),
                bgcolor=p["label_bg"],
                borderpad=1.5,
            )
        )

    # 4b. Các GỐI GIỮA (k = 1 .. n_sp - 1): 1 thanh thẳng xuyên cột sang 2 bên
    for k in range(1, n_sp):
        z_sup = line_spans[k]["top_left"]
        ac, ad = int(z_sup.get("add_count", 0)), int(z_sup.get("add_diam_mm", 0))
        if ac > 0 and ad > 0:
            cut_l = spans_L[k - 1] / 3.0
            cut_r = spans_L[k] / 3.0
            x_s = span_x1[k - 1] - cut_l
            x_e = span_x0[k] + cut_r
            tot_cut = round(cut_l + cw + cut_r, 2)
            ex_top_x.extend([x_s, x_e, None])
            ex_top_y.extend([y_top2, y_top2, None])
            annots.append(
                dict(
                    x=0.5 * (col_x0[k] + col_x1[k]),
                    y=y_top_beam + H_ref * 0.24,
                    text=f"<b>Gối {sup_names[k]}: +{ac}Ø{ad}</b><br>({cut_l:.2f}+{cut_r:.2f}m)",
                    showarrow=False,
                    font=dict(size=9.0, color=p["extra_bar"]),
                    bgcolor=p["label_bg"],
                    bordercolor=p["extra_bar"],
                    borderwidth=0.8,
                    borderpad=1.5,
                )
            )

    # 4c. Gối biên phải (nhịp cuối)
    trn = line_spans[-1]["top_right"]
    if int(trn.get("add_count", 0)) > 0 and int(trn.get("add_diam_mm", 0)) > 0:
        ac, ad = int(trn["add_count"]), int(trn["add_diam_mm"])
        cut_r = spans_L[-1] / 3.0
        ex_top_x.extend([span_x1[-1] - cut_r, col_x1[n_sp] - cov_x * 1.6, col_x1[n_sp] - cov_x * 1.6, None])
        ex_top_y.extend([y_top2, y_top2, y_top2 - H_ref * 0.24, None])
        annots.append(
            dict(
                x=span_x1[-1] - cut_r * 0.55,
                y=y_top_beam + H_ref * 0.22,
                text=f"<b>+{ac}Ø{ad}</b> (L/3={cut_r:.2f}m)",
                showarrow=False,
                font=dict(size=9.2, color=p["extra_bar"]),
                bgcolor=p["label_bg"],
                borderpad=1.5,
            )
        )

    if ex_top_x:
        fig.add_trace(
            go.Scatter(
                x=ex_top_x,
                y=ex_top_y,
                mode="lines",
                line=dict(color=p["extra_bar"], width=3.0),
                name="Thép trên tăng cường gối (xuyên cột giữa L/3)",
                hoverinfo="skip",
            )
        )
    if ex_bot_x:
        fig.add_trace(
            go.Scatter(
                x=ex_bot_x,
                y=ex_bot_y,
                mode="lines",
                line=dict(color="#f59e0b", width=3.0),
                name="Thép dưới tăng cường nhịp (0.75L)",
                hoverinfo="skip",
            )
        )

    # 5. Đánh dấu vị trí mặt cắt ngang điển hình (1-1 Gối biên, 2-2 Nhịp 1, 3-3 Gối giữa)
    cut_marks = [
        (span_x0[0] + spans_L[0] * 0.12, "1-1"),
        (0.5 * (span_x0[0] + span_x1[0]), "2-2"),
        (span_x1[0] - spans_L[0] * 0.10, "3-3"),
    ]
    for cx_m, tag_m in cut_marks:
        shapes.append(
            dict(
                type="line",
                x0=cx_m,
                y0=-H_ref * 0.12,
                x1=cx_m,
                y1=y_top_beam + H_ref * 0.12,
                line=dict(color=p["dim"], width=1.0, dash="dashdot"),
            )
        )
        annots.append(
            dict(x=cx_m, y=y_top_beam + H_ref * 0.12, text=f"<b>{tag_m}</b>", showarrow=False, font=dict(size=9.0, color=p["dim"]))
        )

    # Ghi chú tổng chiều dài tuyến & quy tắc nối chồng TCVN 5574:2018
    annots.append(
        dict(
            x=0.5 * x_total_end,
            y=-H_ref * 0.66,
            text=(
                f"Tổng dài tuyến = {total_L_clear:.2f} m ({n_sp} nhịp) | "
                f"Chạy suốt: Trên {t_mc}Ø{t_md} • Dưới {b_mc}Ø{b_md} | "
                f"Nối chồng (TCVN 5574): Thép trên nối giữa nhịp (L/2), thép dưới nối vùng gối (≤ L/4)"
            ),
            showarrow=False,
            font=dict(size=9.5, color=p["dim"]),
        )
    )

    hdr = line_title or f"{line_spans[0].get('beam_line_title', story)} — {n_sp} nhịp"
    fig.update_layout(
        dragmode="pan",
        title=dict(
            text=f"Mặt cắt dọc Dầm liên tục ({n_sp} nhịp) — {hdr} ({story})",
            font=dict(size=13.5, color=p["txt"]),
        ),
        shapes=shapes,
        annotations=annots,
        paper_bgcolor=p["bg"],
        plot_bgcolor=p["bg"],
        height=430,
        margin=dict(l=18, r=18, t=48, b=26),
        xaxis=dict(range=[-cw * 0.8, x_total_end + cw * 0.8], showgrid=False, zeroline=False, showticklabels=False),
        yaxis=dict(range=[-H_ref * 0.82, y_top_beam + H_ref * 0.96], showgrid=False, zeroline=False, showticklabels=False),
        legend=dict(orientation="h", yanchor="bottom", y=-0.12, xanchor="center", x=0.5, font=dict(size=9.8, color=p["txt"])),
    )
    return fig


# ==============================================================================
# 2. MẶT CẮT DỌC CỘT (COLUMN LONGITUDINAL ELEVATION)
# ==============================================================================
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

    # Dầm sàn chân cột & đỉnh cột
    for y0, y1 in ((-beam_h, 0.0), (H - beam_h, H)):
        shapes.append(
            dict(
                type="rect",
                x0=-w_vis * 1.45,
                y0=y0,
                x1=w_vis * 1.45,
                y1=y1,
                line=dict(color=p["conc_line"], width=1.2),
                fillcolor=p["conc_fill"],
                layer="below",
            )
        )

    # Thân cột bê tông
    shapes.append(
        dict(
            type="rect",
            x0=-w_vis / 2.0,
            y0=-beam_h,
            x1=w_vis / 2.0,
            y1=H + (0.0 if is_top_story else 0.70),
            line=dict(color=p["conc_line"], width=1.8),
            fillcolor=p["conc_fill"],
            layer="below",
        )
    )

    # Cốt đai ngang (dày 2 đầu cột, thưa giữa cột)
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
    x_bar_l = -w_vis * 0.37
    x_bar_r = w_vis * 0.37
    for yv in ys_st:
        sx.extend([x_bar_l - 0.03, x_bar_r + 0.03, None])
        sy.extend([yv, yv, None])
    fig.add_trace(
        go.Scatter(
            x=sx,
            y=sy,
            mode="lines",
            line=dict(color=p["stirrup"], width=1.2),
            name=f"Đai {col_rec.get('stirrup_label', f'Ø{sd}a{s_sup}/{s_mid}')}",
            hoverinfo="skip",
        )
    )

    # Thép dọc cột (trái, phải, và thanh giữa nếu >= 6 thanh)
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
            # Thanh dưới lên nối chồng & thanh tầng trên đi lên
            lx_all.extend([bx, bx, None])
            ly_all.extend([-beam_h + 0.06, H + 0.62, None])
    fig.add_trace(
        go.Scatter(
            x=lx_all,
            y=ly_all,
            mode="lines",
            line=dict(color=p["main_bar"], width=3.0),
            name=f"Thép dọc {cnt}Ø{d}",
            hovertemplate=f"Thép dọc cột: {cnt}Ø{d}<extra></extra>",
        )
    )

    # Minh họa đoạn nối chồng 40d ngoài vùng chân cột (nếu chưa phải tầng mái)
    if not is_top_story:
        sp_x, sp_y = [], []
        for bx in (x_bar_l, x_bar_r):
            off = 0.05 if bx < 0 else -0.05
            sp_x.extend([bx + off, bx + off, None])
            sp_y.extend([y_lap_bot, y_lap_top, None])
        fig.add_trace(
            go.Scatter(
                x=sp_x,
                y=sp_y,
                mode="lines",
                line=dict(color=p["extra_bar"], width=2.8),
                name=f"Vùng nối chồng L_lap={lap_len:.2f}m (40d)",
                hovertemplate=f"Vùng nối chồng cột: 40d = {lap_len:.2f} m<extra></extra>",
            )
        )
        annots.append(
            dict(
                x=w_vis * 0.55,
                y=0.5 * (y_lap_bot + y_lap_top),
                text=f"<b>Nối chồng 40d = {lap_len:.2f}m</b><br>(ngoài vùng khớp dẻo)",
                showarrow=True,
                ax=58,
                ay=0,
                arrowcolor=p["extra_bar"],
                xanchor="left",
                font=dict(size=9.5, color=p["extra_bar"]),
                bgcolor=p["label_bg"],
                borderpad=2,
            )
        )
    else:
        annots.append(
            dict(
                x=w_vis * 0.55,
                y=H - 0.10,
                text=f"<b>Neo bẻ mỏ mái ≥ 20d</b>",
                showarrow=True,
                ax=45,
                ay=0,
                arrowcolor=p["main_bar"],
                xanchor="left",
                font=dict(size=9.5, color=p["main_bar"]),
                bgcolor=p["label_bg"],
                borderpad=2,
            )
        )

    # Đường kích thước CAD đứng H (mm) + phân vùng đai dày H/6 - thưa - H/6 + ký hiệu cao độ
    _append_cad_dim_v(shapes, annots, 0.0, z_dense, -w_vis * 0.85, -w_vis * 0.52, f"{int(round(z_dense * 1000))}", p["stirrup"], tick=0.05, font_size=8.8)
    _append_cad_dim_v(shapes, annots, z_dense, H - beam_h - z_dense, -w_vis * 0.85, -w_vis * 0.52, f"{int(round((H - beam_h - 2 * z_dense) * 1000))}", p["dim"], tick=0.05, font_size=8.8)
    _append_cad_dim_v(shapes, annots, H - beam_h - z_dense, H - beam_h, -w_vis * 0.85, -w_vis * 0.52, f"{int(round(z_dense * 1000))}", p["stirrup"], tick=0.05, font_size=8.8)
    _append_cad_dim_v(shapes, annots, 0.0, H, -w_vis * 1.48, -w_vis * 0.90, f"H = {int(round(H * 1000))}", p["txt"], tick=0.055, font_size=9.4)
    _append_cad_level_mark(shapes, annots, w_vis * 0.72, 0.0, "Sàn dưới", p["dim"], size=0.09)
    _append_cad_level_mark(shapes, annots, w_vis * 0.72, H, f"+{H:.2f}m", p["dim"], size=0.09)

    # Chú thích vùng đai dày - thưa & số hiệu cốt thép TCVN
    annots.extend(
        [
            dict(
                x=-w_vis * 0.65,
                y=z_dense * 0.5,
                text=f"② Đai dày Ø{sd}a{s_sup}<br>(H/6={int(round(z_dense*1000))})",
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
                text=f"<b>Thép dọc: {cnt}Ø{d}</b><br>Tiết diện: {b_mm}×{h_mm} mm<br>Chiều cao H = {H:.2f} m",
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


# ==============================================================================
# 3. MẶT BẰNG BỐ TRÍ THÉP BẢN SÀN (SLAB REBAR PLAN 2D)
# ==============================================================================
def _round_up_50_mm(val_m: float, min_mm: int = 600) -> int:
    """Làm tròn chiều dài vươn thép mũ theo bội số 50 mm chuẩn bản vẽ thi công TCVN."""
    raw_mm = max(float(min_mm), float(val_m) * 1000.0)
    return int(math.ceil(raw_mm / 50.0) * 50)


def _lookup_story_beam_dims_mm(
    info: ProjectInfo,
    story: Any,
    direction: str,
    axis_idx: int,
) -> Tuple[int, int]:
    """Lấy kích thước (b_mm, h_mm) thực tế của dầm tại trục theo phương X hoặc Y từ StoryBeam & info.preliminary."""
    prelim = getattr(info, "preliminary", None)
    default_b = int(
        getattr(prelim, "main_beam_b_mm", 200)
        if direction.upper() == "X"
        else getattr(prelim, "sec_beam_b_mm", 200)
    )
    default_h = int(
        getattr(prelim, "main_beam_h_mm", 400)
        if direction.upper() == "X"
        else getattr(prelim, "sec_beam_h_mm", 350)
    )

    x_coords = [0.0]
    for s in info.grid.x_spans_m:
        x_coords.append(round(x_coords[-1] + float(s), 4))
    y_coords = [0.0]
    for s in info.grid.y_spans_m:
        y_coords.append(round(y_coords[-1] + float(s), 4))

    dir_u = direction.upper()
    target_coord = (
        y_coords[axis_idx]
        if (dir_u == "X" and 0 <= axis_idx < len(y_coords))
        else (x_coords[axis_idx] if (dir_u == "Y" and 0 <= axis_idx < len(x_coords)) else None)
    )

    matched: List[Tuple[int, int]] = []
    for bm in (getattr(story, "beams", None) or []):
        if not getattr(bm, "active", True):
            continue
        x1 = float(getattr(bm, "x1_m", 0.0))
        y1 = float(getattr(bm, "y1_m", 0.0))
        x2 = float(getattr(bm, "x2_m", 0.0))
        y2 = float(getattr(bm, "y2_m", 0.0))
        is_x_beam = abs(y1 - y2) < 1e-3 and abs(x2 - x1) > 1e-3
        is_y_beam = abs(x1 - x2) < 1e-3 and abs(y2 - y1) > 1e-3
        hit = False
        if target_coord is not None:
            if dir_u == "X" and is_x_beam and abs(y1 - target_coord) < 0.06:
                hit = True
            elif dir_u == "Y" and is_y_beam and abs(x1 - target_coord) < 0.06:
                hit = True
        if hit:
            bw = int(getattr(bm, "b_mm", default_b) or default_b)
            bh = int(getattr(bm, "h_mm", default_h) or default_h)
            if bw > 0 and bh > 0:
                matched.append((bw, bh))

    if matched:
        return max(m[0] for m in matched), max(m[1] for m in matched)
    return default_b, default_h


def _append_axis_circle(
    shapes: List[Dict[str, Any]],
    annots: List[Dict[str, Any]],
    cx: float,
    cy: float,
    label: str,
    p: Dict[str, str],
    rx: float = 0.24,
    ry: Optional[float] = None,
    font_size: float = 10.0,
) -> None:
    """Vẽ vòng tròn ký hiệu trục chuẩn bản vẽ AutoCAD TCVN."""
    ry_v = rx if ry is None else ry
    shapes.append(
        dict(
            type="circle",
            x0=cx - rx,
            y0=cy - ry_v,
            x1=cx + rx,
            y1=cy + ry_v,
            line=dict(color=p["conc_line"], width=1.25),
            fillcolor=p["bubble_bg"],
        )
    )
    annots.append(
        dict(
            x=cx,
            y=cy,
            text=f"<b>{label}</b>",
            showarrow=False,
            font=dict(size=font_size, color=p["bubble_txt"]),
        )
    )


def _extract_slab_panels_map(
    info: ProjectInfo,
    slab_results: List[Dict[str, Any]],
    s_idx: int,
) -> Tuple[str, Dict[Tuple[int, int], Dict[str, Any]], Dict[str, Dict[str, Any]]]:
    """Chuẩn hóa ánh xạ kết quả thiết kế từng ô sàn (ix, iy) + ban công cho tầng s_idx."""
    story = info.stories[s_idx]
    slab_lvl_name = get_story_slab_level_name(info.stories, s_idx)
    res_map: Dict[str, Dict[str, Any]] = {}
    for r in slab_results or []:
        if r.get("story_name") == slab_lvl_name:
            res_map[str(r.get("panel_id", ""))] = r
    if not res_map:
        for r in slab_results or []:
            if r.get("story_name") == story.name:
                res_map[str(r.get("panel_id", ""))] = r

    x_spans = list(info.grid.x_spans_m)
    y_spans = list(info.grid.y_spans_m)
    bay_map: Dict[Tuple[int, int], Dict[str, Any]] = {}
    main_cnt, roof_cnt = 0, 0
    for ix, lx in enumerate(x_spans):
        for iy, ly in enumerate(y_spans):
            mode = info.get_bay_mode(story, ix, iy)
            sw_rect = info.get_stairwell_rect_in_bay(s_idx, ix, iy)
            sw_area = (
                max(0.0, (sw_rect[2] - sw_rect[0]) * (sw_rect[3] - sw_rect[1]))
                if sw_rect is not None
                else 0.0
            )
            rem_area = 0.0 if mode in ("Trống", "Cầu thang") else max(0.0, float(lx) * float(ly) - sw_area)
            if rem_area <= 1e-6:
                bay_map[(ix, iy)] = {
                    "has_slab": False,
                    "mode": mode,
                    "sw_rect": sw_rect,
                    "panel_id": "",
                    "h_mm": 0,
                }
                continue

            if mode == "Sân thượng":
                roof_cnt += 1
                pid = make_slab_panel_id(mode, roof_cnt)
            else:
                main_cnt += 1
                pid = make_slab_panel_id(mode, main_cnt)

            rec = res_map.get(pid)
            bs_lbl = rec["bot_short"]["label"] if rec else "Ø10a150"
            bl_lbl = rec["bot_long"]["label"] if rec else "Ø10a200"
            ts_lbl = rec["top_short"]["label"] if rec else "Ø10a150"
            tl_lbl = rec["top_long"]["label"] if rec else "Ø10a200"
            h_s = int(rec["thickness_mm"]) if rec else int(info.get_bay_thickness_mm(story, ix, iy))
            x_is_short = float(lx) <= float(ly)
            bay_map[(ix, iy)] = {
                "has_slab": True,
                "mode": mode,
                "sw_rect": sw_rect,
                "panel_id": pid,
                "h_mm": h_s,
                "x_is_short": x_is_short,
                "bot_x": bs_lbl if x_is_short else bl_lbl,
                "bot_y": bl_lbl if x_is_short else bs_lbl,
                "top_x": ts_lbl if x_is_short else tl_lbl,
                "top_y": tl_lbl if x_is_short else ts_lbl,
                "top_x_as": float((rec["top_short"] if x_is_short else rec["top_long"]).get("As_prov_mm2_m", 0.0)) if rec else 0.0,
                "top_y_as": float((rec["top_long"] if x_is_short else rec["top_short"]).get("As_prov_mm2_m", 0.0)) if rec else 0.0,
                "rec": rec,
            }
    return slab_lvl_name, bay_map, res_map


def _pick_stronger_rebar_label(lbl_a: str, as_a: float, lbl_b: str, as_b: float) -> str:
    """Chọn nhãn thép mũ gối giữa lớn hơn giữa 2 ô sàn kề nhau."""
    if as_a > 0.0 or as_b > 0.0:
        return lbl_a if as_a >= as_b else lbl_b
    try:
        da, sa = parse_mesh_label(lbl_a)
        db, sb = parse_mesh_label(lbl_b)
        area_a = (math.pi * da * da / 4.0) * (1000.0 / max(sa, 50.0))
        area_b = (math.pi * db * db / 4.0) * (1000.0 / max(sb, 50.0))
        return lbl_a if area_a >= area_b else lbl_b
    except Exception:
        return lbl_a or lbl_b


def plot_slab_rebar_plan_2d(
    info: ProjectInfo,
    slab_results: List[Dict[str, Any]],
    story_idx: int = 0,
    layer_mode: str = "Tổng hợp (2 lớp)",
    dark_bg: bool = False,
    cut_x_bay_iy: int = 0,
    cut_y_bay_ix: int = 0,
    show_section_cuts: bool = True,
) -> go.Figure:
    """
    Vẽ Mặt bằng bố trí cốt thép Sàn 2D chuẩn bản vẽ AutoCAD TCVN 5898:1995 & TCVN 5574:2018:
    - Hệ dầm (nét khuất đúng bề rộng b_d), cột tô đặc, lưới trục chấm-gạch + vòng tròn trục CAD.
    - Thép lớp dưới (①, ②): móc xiên 45° hướng lên/sang trái, neo vào tâm dầm.
    - Thép lớp trên mũ gối L/4 (③, ④): bẻ chân vuông 90° quay xuống/sang phải, vắt liên tục qua dầm giữa + ghi chiều dài vươn (mm).
    - Ban công công xôn (⑥), lỗ mở cầu thang gia cường 2Ø12, đường cắt MC 1-1 & MC 2-2 và chuỗi kích thước 2 lớp.
    """
    p = _palette(dark_bg)
    s_idx = max(0, min(int(story_idx), len(info.stories) - 1))
    story = info.stories[s_idx]

    x_spans = [float(s) for s in info.grid.x_spans_m]
    y_spans = [float(s) for s in info.grid.y_spans_m]
    x_coords = [0.0]
    for s in x_spans:
        x_coords.append(round(x_coords[-1] + s, 3))
    y_coords = [0.0]
    for s in y_spans:
        y_coords.append(round(y_coords[-1] + s, 3))
    w_tot, l_tot = x_coords[-1], y_coords[-1]

    slab_lvl_name, bay_map, res_map = _extract_slab_panels_map(info, slab_results, s_idx)
    show_bot = layer_mode in ("Tổng hợp (2 lớp)", "Lớp dưới (Nhịp)")
    show_top = layer_mode in ("Tổng hợp (2 lớp)", "Lớp trên (Mũ gối)")

    fc = float(story.front_cantilever_m or 0.0)
    rc = float(story.rear_cantilever_m or 0.0)
    elev_m = sum(float(info.stories[k].height_m) for k in range(s_idx + 1))

    fig = go.Figure()
    shapes: List[Dict[str, Any]] = []
    annots: List[Dict[str, Any]] = []
    bot_x, bot_y = [], []
    top_x, top_y = [], []
    aux_x, aux_y = [], []
    dot_x, dot_y = [], []

    # 1. Lưới trục chấm-gạch & vòng tròn ký hiệu trục chuẩn CAD
    ext_l, ext_r = 0.72, 0.72
    ext_b = fc + 0.72
    ext_t = rc + 0.72
    r_ax = 0.25

    for xc, xl in zip(x_coords, info.grid.x_labels):
        shapes.append(
            dict(
                type="line",
                x0=xc,
                y0=-ext_b,
                x1=xc,
                y1=l_tot + ext_t,
                line=dict(color=p["grid"], width=0.95, dash="dashdot"),
                layer="below",
            )
        )
        _append_axis_circle(shapes, annots, xc, l_tot + ext_t + r_ax + 0.08, str(xl), p, rx=r_ax, font_size=10.5)

    for yc, yl in zip(y_coords, info.grid.y_labels):
        shapes.append(
            dict(
                type="line",
                x0=-ext_l,
                y0=yc,
                x1=w_tot + ext_r,
                y1=yc,
                line=dict(color=p["grid"], width=0.95, dash="dashdot"),
                layer="below",
            )
        )
        _append_axis_circle(shapes, annots, -ext_l - r_ax - 0.10, yc, str(yl), p, rx=r_ax, font_size=10.5)

    # 2. Vẽ ô sàn nền + hệ dầm nét khuất (đúng bề rộng b_d) + lỗ cầu thang
    for ix, lx in enumerate(x_spans):
        for iy, ly in enumerate(y_spans):
            x0, x1 = x_coords[ix], x_coords[ix + 1]
            y0, y1 = y_coords[iy], y_coords[iy + 1]
            binfo = bay_map[(ix, iy)]
            shapes.append(
                dict(
                    type="rect",
                    x0=x0,
                    y0=y0,
                    x1=x1,
                    y1=y1,
                    line=dict(color=p["conc_line"], width=1.15),
                    fillcolor=p["conc_fill"] if binfo["has_slab"] else "rgba(0,0,0,0)",
                    layer="below",
                )
            )

    # Nét khuất hệ dầm chính (phương X) & dầm dọc (phương Y)
    beam_line_col = "rgba(148,163,184,0.68)" if dark_bg else "rgba(51,65,85,0.62)"
    for iy, yc in enumerate(y_coords):
        bd_mm, _ = _lookup_story_beam_dims_mm(info, story, "X", iy)
        hb = max(0.08, bd_mm / 2000.0)
        shapes.append(
            dict(
                type="rect",
                x0=0.0,
                y0=yc - hb,
                x1=w_tot,
                y1=yc + hb,
                line=dict(color=beam_line_col, width=0.9, dash="dot"),
                fillcolor="rgba(148,163,184,0.08)" if dark_bg else "rgba(100,116,139,0.10)",
                layer="below",
            )
        )
    for ix, xc in enumerate(x_coords):
        bd_mm, _ = _lookup_story_beam_dims_mm(info, story, "Y", ix)
        hb = max(0.08, bd_mm / 2000.0)
        shapes.append(
            dict(
                type="rect",
                x0=xc - hb,
                y0=0.0,
                x1=xc + hb,
                y1=l_tot,
                line=dict(color=beam_line_col, width=0.9, dash="dot"),
                fillcolor="rgba(148,163,184,0.08)" if dark_bg else "rgba(100,116,139,0.10)",
                layer="below",
            )
        )

    # 3. Vẽ chi tiết từng ô sàn: tên ô, lỗ thang + thép gia cường mép, thép lớp dưới (①, ②)
    hook_bot = 0.14
    hook_top = 0.14
    for ix, lx in enumerate(x_spans):
        for iy, ly in enumerate(y_spans):
            x0, x1 = x_coords[ix], x_coords[ix + 1]
            y0, y1 = y_coords[iy], y_coords[iy + 1]
            cx, cy = 0.5 * (x0 + x1), 0.5 * (y0 + y1)
            binfo = bay_map[(ix, iy)]
            mode = binfo["mode"]
            sw_rect = binfo["sw_rect"]

            # Lỗ cầu thang + thép gia cường mép lỗ 2Ø12
            if mode == "Cầu thang" or sw_rect is not None:
                rx0, ry0, rx1, ry1 = sw_rect if sw_rect is not None else (x0 + 0.10, y0 + 0.10, x1 - 0.10, y1 - 0.10)
                shapes.append(
                    dict(
                        type="rect",
                        x0=rx0,
                        y0=ry0,
                        x1=rx1,
                        y1=ry1,
                        line=dict(color=p["warn"], width=1.65, dash="dash"),
                        fillcolor="rgba(245,158,11,0.12)",
                    )
                )
                shapes.append(dict(type="line", x0=rx0, y0=ry0, x1=rx1, y1=ry1, line=dict(color=p["warn"], width=0.95, dash="dot")))
                shapes.append(dict(type="line", x0=rx0, y0=ry1, x1=rx1, y1=ry0, line=dict(color=p["warn"], width=0.95, dash="dot")))
                # 4 thanh thép gia cường mép lỗ mở vươn qua góc >= 40d (~0.45m)
                ov = 0.40
                aux_x.extend([rx0 - ov, rx1 + ov, None, rx0 - ov, rx1 + ov, None])
                aux_y.extend([ry0 - 0.08, ry0 - 0.08, None, ry1 + 0.08, ry1 + 0.08, None])
                aux_x.extend([rx0 - 0.08, rx0 - 0.08, None, rx1 + 0.08, rx1 + 0.08, None])
                aux_y.extend([ry0 - ov, ry1 + ov, None, ry0 - ov, ry1 + ov, None])
                annots.append(
                    dict(
                        x=0.5 * (rx0 + rx1),
                        y=0.5 * (ry0 + ry1),
                        text="<b>Ô THANG</b><br>GC mép 2Ø12",
                        showarrow=False,
                        font=dict(size=8.6, color=p["warn"]),
                        bgcolor=p["label_bg"],
                        borderpad=2,
                    )
                )

            if not binfo["has_slab"]:
                if mode == "Trống":
                    annots.append(dict(x=cx, y=cy, text="<i>Thông tầng</i>", showarrow=False, font=dict(size=9.2, color=p["dim"])))
                continue

            pid = binfo["panel_id"]
            h_s = binfo["h_mm"]
            # Nhãn ô sàn gọn chuẩn CAD (đặt hơi lệch phải trên tâm để không cắt thanh thép)
            annots.append(
                dict(
                    x=cx,
                    y=cy + 0.05,
                    text=f"<b>{pid}</b> (h={h_s})",
                    showarrow=False,
                    font=dict(size=9.4, color=p["txt"]),
                    bgcolor=p["label_bg"],
                    bordercolor=p["conc_line"],
                    borderwidth=0.7,
                    borderpad=2.2,
                )
            )

            # Thép lớp dưới: đặt lệch xuống dưới (thanh X) & sang trái (thanh Y) theo quy ước CAD TCVN
            # Móc 45° hướng lên trên (thanh X) và hướng sang trái (thanh Y)
            if show_bot:
                y_bx = y0 + ly * 0.34
                x_by = x0 + lx * 0.34
                # Thanh phương X (neo vào tâm dầm 2 bên, móc 45° quay lên)
                bot_x.extend([x0 + hook_bot * 0.85, x0, x1, x1 - hook_bot * 0.85, None])
                bot_y.extend([y_bx + hook_bot * 0.85, y_bx, y_bx, y_bx + hook_bot * 0.85, None])
                # Thanh phương Y (neo vào tâm dầm 2 đầu, móc 45° quay sang trái)
                bot_x.extend([x_by - hook_bot * 0.85, x_by, x_by, x_by - hook_bot * 0.85, None])
                bot_y.extend([y0 + hook_bot * 0.85, y0, y1, y1 - hook_bot * 0.85, None])

                annots.append(
                    dict(
                        x=x0 + lx * 0.62,
                        y=y_bx - 0.22,
                        text=f"<b>① {binfo['bot_x']}</b>",
                        showarrow=False,
                        font=dict(size=8.6, color=p["main_bar"]),
                        bgcolor=p["label_bg"],
                        borderpad=1.0,
                    )
                )
                annots.append(
                    dict(
                        x=x_by - 0.24,
                        y=y0 + ly * 0.64,
                        text=f"<b>② {binfo['bot_y']}</b>",
                        textangle=-90,
                        showarrow=False,
                        font=dict(size=8.6, color=p["main_bar"]),
                        bgcolor=p["label_bg"],
                        borderpad=1.0,
                    )
                )

    # 4. Vẽ Thép lớp trên — Mũ gối L/4 chuẩn TCVN (vắt liên tục qua gối giữa, bẻ chân 90° quay xuống/phải)
    if show_top:
        # 4a. Mũ gối phương X (nằm trên các dầm dọc tại x_coords[ix_ax])
        for iy, ly in enumerate(y_spans):
            y0, y1 = y_coords[iy], y_coords[iy + 1]
            y_m = y0 + ly * 0.68
            for ix_ax, xc in enumerate(x_coords):
                left_b = bay_map.get((ix_ax - 1, iy)) if ix_ax > 0 else None
                right_b = bay_map.get((ix_ax, iy)) if ix_ax < len(x_spans) else None
                has_l = bool(left_b and left_b["has_slab"])
                has_r = bool(right_b and right_b["has_slab"])
                if not has_l and not has_r:
                    continue

                if has_l and has_r:
                    cap_l_mm = _round_up_50_mm(x_spans[ix_ax - 1] / 4.0)
                    cap_r_mm = _round_up_50_mm(x_spans[ix_ax] / 4.0)
                    cap_l = min(x_spans[ix_ax - 1] * 0.34, cap_l_mm / 1000.0)
                    cap_r = min(x_spans[ix_ax] * 0.34, cap_r_mm / 1000.0)
                    top_x.extend([xc - cap_l, xc - cap_l, xc + cap_r, xc + cap_r, None])
                    top_y.extend([y_m - hook_top, y_m, y_m, y_m - hook_top, None])
                    dot_x.append(xc)
                    dot_y.append(y_m)
                    lbl_m = _pick_stronger_rebar_label(
                        left_b["top_x"], left_b["top_x_as"], right_b["top_x"], right_b["top_x_as"]
                    )
                    annots.append(
                        dict(
                            x=xc,
                            y=y_m + 0.21,
                            text=f"<b>③ {lbl_m}</b> ({cap_l_mm}/{cap_r_mm})",
                            showarrow=False,
                            font=dict(size=8.2, color=p["extra_bar"]),
                            bgcolor=p["label_bg"],
                            borderpad=1.0,
                        )
                    )
                elif has_r:
                    cap_r_mm = _round_up_50_mm(x_spans[ix_ax] / 4.0)
                    cap_r = min(x_spans[ix_ax] * 0.34, cap_r_mm / 1000.0)
                    top_x.extend([xc, xc, xc + cap_r, xc + cap_r, None])
                    top_y.extend([y_m - hook_top, y_m, y_m, y_m - hook_top, None])
                    annots.append(
                        dict(
                            x=xc + cap_r * 0.52,
                            y=y_m + 0.19,
                            text=f"<b>③ {right_b['top_x']}</b> ({cap_r_mm})",
                            showarrow=False,
                            font=dict(size=8.1, color=p["extra_bar"]),
                            bgcolor=p["label_bg"],
                            borderpad=1.0,
                        )
                    )
                else:
                    cap_l_mm = _round_up_50_mm(x_spans[ix_ax - 1] / 4.0)
                    cap_l = min(x_spans[ix_ax - 1] * 0.34, cap_l_mm / 1000.0)
                    top_x.extend([xc - cap_l, xc - cap_l, xc, xc, None])
                    top_y.extend([y_m - hook_top, y_m, y_m, y_m - hook_top, None])
                    # Ghi kích thước vươn mũ biên phải ngắn gọn
                    annots.append(
                        dict(
                            x=xc - cap_l * 0.50,
                            y=y_m + 0.19,
                            text=f"<b>{cap_l_mm}</b>",
                            showarrow=False,
                            font=dict(size=7.9, color=p["extra_bar"]),
                            bgcolor=p["label_bg"],
                            borderpad=0.8,
                        )
                    )

        # 4b. Mũ gối phương Y (nằm trên các dầm chính tại y_coords[iy_ax])
        for ix, lx in enumerate(x_spans):
            x0, x1 = x_coords[ix], x_coords[ix + 1]
            x_m = x0 + lx * 0.72
            for iy_ax, yc in enumerate(y_coords):
                bot_b = bay_map.get((ix, iy_ax - 1)) if iy_ax > 0 else None
                top_b = bay_map.get((ix, iy_ax)) if iy_ax < len(y_spans) else None
                has_b = bool(bot_b and bot_b["has_slab"])
                has_t = bool(top_b and top_b["has_slab"])
                if not has_b and not has_t:
                    continue

                if has_b and has_t:
                    cap_b_mm = _round_up_50_mm(y_spans[iy_ax - 1] / 4.0)
                    cap_t_mm = _round_up_50_mm(y_spans[iy_ax] / 4.0)
                    cap_b = min(y_spans[iy_ax - 1] * 0.32, cap_b_mm / 1000.0)
                    cap_t = min(y_spans[iy_ax] * 0.32, cap_t_mm / 1000.0)
                    top_x.extend([x_m + hook_top, x_m, x_m, x_m + hook_top, None])
                    top_y.extend([yc - cap_b, yc - cap_b, yc + cap_t, yc + cap_t, None])
                    dot_x.append(x_m)
                    dot_y.append(yc)
                    lbl_m = _pick_stronger_rebar_label(
                        bot_b["top_y"], bot_b["top_y_as"], top_b["top_y"], top_b["top_y_as"]
                    )
                    annots.append(
                        dict(
                            x=x_m + 0.28,
                            y=yc + 0.08,
                            text=f"<b>④ {lbl_m}</b><br>{cap_b_mm}/{cap_t_mm}",
                            showarrow=False,
                            font=dict(size=8.0, color=p["extra_bar"]),
                            bgcolor=p["label_bg"],
                            borderpad=1.0,
                        )
                    )
                elif has_t:
                    cap_t_mm = _round_up_50_mm(y_spans[iy_ax] / 4.0)
                    cap_t = min(y_spans[iy_ax] * 0.32, cap_t_mm / 1000.0)
                    top_x.extend([x_m + hook_top, x_m, x_m, x_m + hook_top, None])
                    top_y.extend([yc, yc, yc + cap_t, yc + cap_t, None])
                    annots.append(
                        dict(
                            x=x_m + 0.28,
                            y=yc + cap_t * 0.52,
                            text=f"<b>④ {top_b['top_y']}</b> ({cap_t_mm})",
                            showarrow=False,
                            font=dict(size=8.0, color=p["extra_bar"]),
                            bgcolor=p["label_bg"],
                            borderpad=1.0,
                        )
                    )
                else:
                    cap_b_mm = _round_up_50_mm(y_spans[iy_ax - 1] / 4.0)
                    cap_b = min(y_spans[iy_ax - 1] * 0.32, cap_b_mm / 1000.0)
                    top_x.extend([x_m + hook_top, x_m, x_m, x_m + hook_top, None])
                    top_y.extend([yc - cap_b, yc - cap_b, yc, yc, None])
                    annots.append(
                        dict(
                            x=x_m + 0.28,
                            y=yc - cap_b * 0.52,
                            text=f"<b>④ {bot_b['top_y']}</b> ({cap_b_mm})",
                            showarrow=False,
                            font=dict(size=8.0, color=p["extra_bar"]),
                            bgcolor=p["label_bg"],
                            borderpad=1.0,
                        )
                    )

    # 5. Ban công mặt tiền (y < 0) & ban công sau (y > l_tot)
    if fc > 0.0:
        rec_fc = res_map.get("BC-Truoc")
        bc_lbl = rec_fc["top_short"]["label"] if rec_fc else "Ø10a150"
        h_bc = int(rec_fc["thickness_mm"]) if rec_fc else int(getattr(story, "front_cantilever_h_mm", getattr(info.preliminary, "slab_h_mm", 120)))
        shapes.append(
            dict(
                type="rect",
                x0=0.0,
                y0=-fc,
                x1=w_tot,
                y1=0.0,
                line=dict(color=p["conc_line"], width=1.4),
                fillcolor=p["conc_fill"],
                layer="below",
            )
        )
        if show_top:
            anc_fc_mm = _round_up_50_mm(max(fc * 1.5, 1.0), min_mm=1000)
            anc_fc = min(y_spans[0] * 0.65, anc_fc_mm / 1000.0)
            x_bc = w_tot * 0.45
            top_x.extend([x_bc + hook_top, x_bc, x_bc, x_bc + hook_top, None])
            top_y.extend([-fc + 0.06, -fc + 0.06, anc_fc, anc_fc, None])
            dot_x.append(x_bc)
            dot_y.append(0.0)
        annots.append(
            dict(
                x=w_tot * 0.5,
                y=-fc * 0.5,
                text=f"<b>BC-Trước (h={h_bc}, L={int(round(fc*1000))})</b> • ⑥ {bc_lbl}",
                showarrow=False,
                font=dict(size=8.6, color=p["extra_bar"]),
                bgcolor=p["label_bg"],
                borderpad=2,
            )
        )

    if rc > 0.0:
        rec_rc = res_map.get("BC-Sau")
        bc_lbl = rec_rc["top_short"]["label"] if rec_rc else "Ø10a150"
        h_bc = int(rec_rc["thickness_mm"]) if rec_rc else int(getattr(story, "rear_cantilever_h_mm", getattr(info.preliminary, "slab_h_mm", 120)))
        shapes.append(
            dict(
                type="rect",
                x0=0.0,
                y0=l_tot,
                x1=w_tot,
                y1=l_tot + rc,
                line=dict(color=p["conc_line"], width=1.4),
                fillcolor=p["conc_fill"],
                layer="below",
            )
        )
        if show_top:
            anc_rc_mm = _round_up_50_mm(max(rc * 1.5, 1.0), min_mm=1000)
            anc_rc = min(y_spans[-1] * 0.65, anc_rc_mm / 1000.0)
            x_bc = w_tot * 0.45
            top_x.extend([x_bc + hook_top, x_bc, x_bc, x_bc + hook_top, None])
            top_y.extend([l_tot + rc - 0.06, l_tot + rc - 0.06, l_tot - anc_rc, l_tot - anc_rc, None])
            dot_x.append(x_bc)
            dot_y.append(l_tot)
        annots.append(
            dict(
                x=w_tot * 0.5,
                y=l_tot + rc * 0.5,
                text=f"<b>BC-Sau (h={h_bc}, L={int(round(rc*1000))})</b> • ⑥ {bc_lbl}",
                showarrow=False,
                font=dict(size=8.6, color=p["extra_bar"]),
                bgcolor=p["label_bg"],
                borderpad=2,
            )
        )

    # 6. Traces cốt thép
    if bot_x:
        fig.add_trace(
            go.Scatter(
                x=bot_x,
                y=bot_y,
                mode="lines",
                line=dict(color=p["main_bar"], width=2.2),
                name="①② Thép lớp dưới (móc 45° lên/trái)",
                hoverinfo="skip",
            )
        )
    if top_x:
        fig.add_trace(
            go.Scatter(
                x=top_x,
                y=top_y,
                mode="lines",
                line=dict(color=p["extra_bar"], width=2.2),
                name="③④⑥ Thép lớp trên mũ gối L/4 (chân 90° xuống/phải)",
                hoverinfo="skip",
            )
        )
    if dot_x:
        fig.add_trace(
            go.Scatter(
                x=dot_x,
                y=dot_y,
                mode="markers",
                marker=dict(size=5.5, color=p["extra_bar"]),
                showlegend=False,
                hoverinfo="skip",
            )
        )
    if aux_x:
        fig.add_trace(
            go.Scatter(
                x=aux_x,
                y=aux_y,
                mode="lines",
                line=dict(color=p["warn"], width=1.9),
                name="Thép gia cường mép lỗ thang (2Ø12)",
                hoverinfo="skip",
            )
        )

    # 7. Cột bê tông tại giao trục (tô đặc, lấy đúng tiết diện từng cột từ story.column_sections)
    def_cb = float(getattr(info.preliminary, "col_b_mm", 200))
    def_ch = float(getattr(info.preliminary, "col_h_mm", 300))
    col_secs = getattr(story, "column_sections", None) or {}
    for xc, xl in zip(x_coords, info.grid.x_labels):
        for yc, yl in zip(y_coords, info.grid.y_labels):
            sec = col_secs.get(f"{xl}-{yl}") or col_secs.get(f"{yl}-{xl}")
            cb_mm = float(sec[0]) if (isinstance(sec, (list, tuple)) and len(sec) >= 2) else def_cb
            ch_mm = float(sec[1]) if (isinstance(sec, (list, tuple)) and len(sec) >= 2) else def_ch
            hw_c = max(0.09, cb_mm / 2000.0)
            hh_c = max(0.09, ch_mm / 2000.0)
            shapes.append(
                dict(
                    type="rect",
                    x0=xc - hw_c,
                    y0=yc - hh_c,
                    x1=xc + hw_c,
                    y1=yc + hh_c,
                    line=dict(color=p["conc_line"], width=1.1),
                    fillcolor=p["conc_line"],
                )
            )

    # 8. Ký hiệu đường cắt Mặt cắt ngang 1-1 & Mặt cắt dọc 2-2 chuẩn TCVN
    if show_section_cuts:
        cut_col = "#facc15" if dark_bg else "#b45309"
        c_iy = max(0, min(int(cut_x_bay_iy), len(y_spans) - 1))
        c_ix = max(0, min(int(cut_y_bay_ix), len(x_spans) - 1))
        y_cut1 = 0.5 * (y_coords[c_iy] + y_coords[c_iy + 1])
        x_cut2 = 0.5 * (x_coords[c_ix] + x_coords[c_ix + 1])

        # Đường cắt 1-1 (ngang theo phương X, hướng nhìn lên trên)
        shapes.append(dict(type="line", x0=-0.52, y0=y_cut1, x1=-0.05, y1=y_cut1, line=dict(color=cut_col, width=3.0)))
        shapes.append(dict(type="line", x0=w_tot + 0.05, y0=y_cut1, x1=w_tot + 0.52, y1=y_cut1, line=dict(color=cut_col, width=3.0)))
        shapes.append(dict(type="line", x0=-0.05, y0=y_cut1, x1=w_tot + 0.05, y1=y_cut1, line=dict(color=cut_col, width=1.1, dash="longdash")))
        for x_ar in (-0.42, w_tot + 0.42):
            shapes.append(
                dict(
                    type="path",
                    path=f"M {x_ar},{y_cut1 + 0.34} L {x_ar - 0.09},{y_cut1 + 0.14} L {x_ar + 0.09},{y_cut1 + 0.14} Z",
                    line=dict(color=cut_col, width=1.0),
                    fillcolor=cut_col,
                )
            )
            shapes.append(dict(type="line", x0=x_ar, y0=y_cut1, x1=x_ar, y1=y_cut1 + 0.18, line=dict(color=cut_col, width=1.8)))
            annots.append(
                dict(
                    x=x_ar,
                    y=y_cut1 + 0.52,
                    text="<b>1</b>",
                    showarrow=False,
                    font=dict(size=10.5, color="#0f172a"),
                    bgcolor=cut_col,
                    borderpad=2.4,
                )
            )

        # Đường cắt 2-2 (dọc theo phương Y, hướng nhìn sang trái)
        y2_bot = -(fc + 0.48)
        y2_top = l_tot + rc + 0.48
        shapes.append(dict(type="line", x0=x_cut2, y0=y2_bot, x1=x_cut2, y1=-fc - 0.06, line=dict(color=cut_col, width=3.0)))
        shapes.append(dict(type="line", x0=x_cut2, y0=l_tot + rc + 0.06, x1=x_cut2, y1=y2_top, line=dict(color=cut_col, width=3.0)))
        shapes.append(dict(type="line", x0=x_cut2, y0=-fc - 0.06, x1=x_cut2, y1=l_tot + rc + 0.06, line=dict(color=cut_col, width=1.1, dash="longdash")))
        for y_ar in (y2_bot + 0.08, y2_top - 0.08):
            shapes.append(
                dict(
                    type="path",
                    path=f"M {x_cut2 - 0.34},{y_ar} L {x_cut2 - 0.14},{y_ar - 0.09} L {x_cut2 - 0.14},{y_ar + 0.09} Z",
                    line=dict(color=cut_col, width=1.0),
                    fillcolor=cut_col,
                )
            )
            shapes.append(dict(type="line", x0=x_cut2, y0=y_ar, x1=x_cut2 - 0.18, y1=y_ar, line=dict(color=cut_col, width=1.8)))
            annots.append(
                dict(
                    x=x_cut2 - 0.52,
                    y=y_ar,
                    text="<b>2</b>",
                    showarrow=False,
                    font=dict(size=10.5, color="#0f172a"),
                    bgcolor=cut_col,
                    borderpad=2.4,
                )
            )

    # 9. Chuỗi kích thước 2 lớp chuẩn AutoCAD (lớp 1: từng nhịp, lớp 2: tổng chiều dài)
    y_dim1 = -(fc + 0.65)
    y_dim2 = -(fc + 1.15)
    for ix_d in range(len(x_spans)):
        _append_cad_dim_h(
            shapes, annots, x_coords[ix_d], x_coords[ix_d + 1], y_dim1, -fc - 0.10,
            f"{int(round(x_spans[ix_d] * 1000))}", p["dim"], tick=0.075, font_size=9.2
        )
    if len(x_spans) > 1:
        _append_cad_dim_h(
            shapes, annots, 0.0, w_tot, y_dim2, -fc - 0.10,
            f"{int(round(w_tot * 1000))}", p["txt"], tick=0.075, font_size=9.4
        )

    x_dim1 = w_tot + 0.68
    x_dim2 = w_tot + 1.22
    if fc > 0.0:
        _append_cad_dim_v(shapes, annots, -fc, 0.0, x_dim1, w_tot + 0.10, f"{int(round(fc * 1000))}", p["dim"], tick=0.075, font_size=8.8)
    for iy_d in range(len(y_spans)):
        _append_cad_dim_v(
            shapes, annots, y_coords[iy_d], y_coords[iy_d + 1], x_dim1, w_tot + 0.10,
            f"{int(round(y_spans[iy_d] * 1000))}", p["dim"], tick=0.075, font_size=9.2
        )
    if rc > 0.0:
        _append_cad_dim_v(shapes, annots, l_tot, l_tot + rc, x_dim1, w_tot + 0.10, f"{int(round(rc * 1000))}", p["dim"], tick=0.075, font_size=8.8)
    _append_cad_dim_v(
        shapes, annots, -fc, l_tot + rc, x_dim2, w_tot + 0.10,
        f"{int(round((l_tot + fc + rc) * 1000))}", p["txt"], tick=0.075, font_size=9.5
    )

    y_note = (y_dim2 if len(x_spans) > 1 else y_dim1) - 0.55
    annots.append(
        dict(
            x=0.5 * w_tot,
            y=y_note,
            text=(
                f"Cao độ sàn: +{elev_m:.3f}m • Bê tông {info.materials.concrete_grade} • Thép {info.materials.main_rebar_grade} • "
                "TCVN 5574:2018 & TCVN 5898:1995: a₀ = 20mm • Mũ gối L/4 bẻ chân 90° • Thép phân bố ⑤ Ø8a200 • Nối chồng ≥ 40d"
            ),
            showarrow=False,
            font=dict(size=8.6, color=p["dim"]),
        )
    )

    y_min_v = y_note - 0.45
    y_max_v = l_tot + ext_t + 2.0 * r_ax + 0.35
    fig.update_layout(
        dragmode="pan",
        title=dict(
            text=f"Mặt bằng bố trí cốt thép Sàn — {slab_lvl_name} (Đỉnh {story.name}, Cốt +{elev_m:.3f}m) [{layer_mode}]",
            font=dict(size=13.5, color=p["txt"]),
        ),
        shapes=shapes,
        annotations=annots,
        paper_bgcolor=p["bg"],
        plot_bgcolor=p["bg"],
        height=690,
        margin=dict(l=20, r=20, t=46, b=28),
        xaxis=dict(
            range=[-1.55, w_tot + 1.85],
            showgrid=False,
            zeroline=False,
            showticklabels=False,
            scaleanchor="y",
            scaleratio=1,
        ),
        yaxis=dict(range=[y_min_v, y_max_v], showgrid=False, zeroline=False, showticklabels=False),
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=-0.07,
            xanchor="center",
            x=0.5,
            font=dict(size=10.2, color=p["txt"]),
        ),
    )
    return fig


def _build_slab_section_2d_core(
    info: ProjectInfo,
    story_idx: int,
    section_code: str,
    section_title: str,
    coords_m: List[float],
    axis_labels: List[str],
    beam_dims_mm: List[Tuple[int, int]],
    span_items: List[Dict[str, Any]],
    left_cant: Optional[Dict[str, Any]] = None,
    right_cant: Optional[Dict[str, Any]] = None,
    dark_bg: bool = False,
) -> go.Figure:
    """
    Engine vẽ Mặt cắt cốt thép Sàn 2D chuẩn AutoCAD TCVN 5898:1995 & TCVN 5574:2018:
    - Tỉ lệ đứng phóng đại kỹ thuật (hiển thị rõ lớp bảo vệ a₀ = 20mm, 2 lớp thép, móc neo & lồng thép dầm).
    - Thể hiện chính xác giật đáy sàn (nếu các ô dày khác nhau), dầm biên/dầm giữa, lỗ mở cầu thang, ban công công xôn.
    - Đầy đủ kích thước chiều dài vươn thép mũ L/4 (mm), bề dày sàn h_s, chiều cao dầm h_d, chuỗi dim 2 lớp và cao độ TCVN.
    """
    p = _palette(dark_bg)
    s_idx = max(0, min(int(story_idx), len(info.stories) - 1))
    elev_m = sum(float(info.stories[k].height_m) for k in range(s_idx + 1))

    l_cant = float(left_cant["length_m"]) if left_cant else 0.0
    r_cant = float(right_cant["length_m"]) if right_cant else 0.0
    x_start = -l_cant
    x_end = coords_m[-1] + r_cant
    total_len = max(2.5, x_end - x_start)

    # Tỉ lệ phóng đại phương đứng để sàn dày 100-150mm luôn nhìn sắc nét (không bị dẹt như sợi chỉ)
    v_scale = max(2.8, min(6.2, total_len * 0.34))
    y_top = 0.0  # Cốt mặt trên bê tông sàn = 0 trong hệ trục cục bộ

    def sy(z_m: float) -> float:
        return z_m * v_scale

    fig = go.Figure()
    shapes: List[Dict[str, Any]] = []
    annots: List[Dict[str, Any]] = []

    bot_line_x, bot_line_y = [], []
    top_line_x, top_line_y = [], []
    bot_dot_x, bot_dot_y = [], []
    top_dot_x, top_dot_y = [], []
    bm_stir_x, bm_stir_y = [], []
    bm_bar_x, bm_bar_y = [], []

    max_hd_m = max((bh / 1000.0 for _, bh in beam_dims_mm), default=0.40)
    y_ax_top = sy(0.36)
    y_ax_bot = sy(-(max_hd_m + 0.14))

    # 1. Trục kết cấu & vòng tròn trục chuẩn CAD phía trên
    r_ax_x = max(0.18, min(0.34, total_len * 0.024))
    r_ax_y = sy(0.055)
    for xc, albl in zip(coords_m, axis_labels):
        shapes.append(
            dict(
                type="line",
                x0=xc,
                y0=y_ax_bot,
                x1=xc,
                y1=y_ax_top,
                line=dict(color=p["grid"], width=0.95, dash="dashdot"),
                layer="below",
            )
        )
        _append_axis_circle(
            shapes,
            annots,
            xc,
            y_ax_top + r_ax_y + sy(0.015),
            str(albl),
            p,
            rx=r_ax_x,
            ry=r_ax_y,
            font_size=10.0,
        )

    # 2. Vẽ bê tông Bản sàn từng nhịp (có xét lỗ mở cầu thang / ô trống) & Ban công 2 đầu
    conc_fill = "rgba(148,163,184,0.18)" if dark_bg else "rgba(203,213,225,0.55)"
    if left_cant and l_cant > 0:
        hs_lc = float(left_cant["h_mm"]) / 1000.0
        shapes.append(
            dict(
                type="rect",
                x0=-l_cant,
                y0=sy(-hs_lc),
                x1=0.0,
                y1=y_top,
                line=dict(color=p["conc_line"], width=1.6),
                fillcolor=conc_fill,
                layer="below",
            )
        )
    if right_cant and r_cant > 0:
        hs_rc = float(right_cant["h_mm"]) / 1000.0
        shapes.append(
            dict(
                type="rect",
                x0=coords_m[-1],
                y0=sy(-hs_rc),
                x1=coords_m[-1] + r_cant,
                y1=y_top,
                line=dict(color=p["conc_line"], width=1.6),
                fillcolor=conc_fill,
                layer="below",
            )
        )

    for idx_s, sp in enumerate(span_items):
        x0, x1 = coords_m[idx_s], coords_m[idx_s + 1]
        if not sp.get("has_slab", False):
            # Lỗ mở cầu thang hoặc thông tầng: vẽ khung gạch chéo ký hiệu lỗ mở
            shapes.append(
                dict(
                    type="rect",
                    x0=x0 + beam_dims_mm[idx_s][0] / 2000.0,
                    y0=sy(-0.12),
                    x1=x1 - beam_dims_mm[idx_s + 1][0] / 2000.0,
                    y1=y_top,
                    line=dict(color=p["warn"], width=1.2, dash="dash"),
                    fillcolor="rgba(245,158,11,0.10)",
                )
            )
            annots.append(
                dict(
                    x=0.5 * (x0 + x1),
                    y=sy(-0.06),
                    text=f"<b>{'LỖ THANG' if sp.get('mode') == 'Cầu thang' else 'THÔNG TẦNG'}</b>",
                    showarrow=False,
                    font=dict(size=8.6, color=p["warn"]),
                    bgcolor=p["label_bg"],
                    borderpad=1.5,
                )
            )
            continue

        hs_m = float(sp["h_mm"]) / 1000.0
        open_seg = sp.get("opening_interval")  # Optional (ox0, ox1) nếu lỗ thang cắt một phần nhịp
        if open_seg is not None:
            ox0, ox1 = open_seg
            segs = []
            if ox0 - x0 > 0.15:
                segs.append((x0, ox0))
            if x1 - ox1 > 0.15:
                segs.append((ox1, x1))
            for sx0, sx1 in segs:
                shapes.append(
                    dict(
                        type="rect",
                        x0=sx0,
                        y0=sy(-hs_m),
                        x1=sx1,
                        y1=y_top,
                        line=dict(color=p["conc_line"], width=1.6),
                        fillcolor=conc_fill,
                        layer="below",
                    )
                )
            shapes.append(
                dict(
                    type="rect",
                    x0=ox0,
                    y0=sy(-hs_m),
                    x1=ox1,
                    y1=y_top,
                    line=dict(color=p["warn"], width=1.2, dash="dash"),
                    fillcolor="rgba(245,158,11,0.10)",
                )
            )
            annots.append(
                dict(
                    x=0.5 * (ox0 + ox1),
                    y=sy(-0.5 * hs_m),
                    text="<b>Ô THANG</b>",
                    showarrow=False,
                    font=dict(size=8.2, color=p["warn"]),
                )
            )
        else:
            shapes.append(
                dict(
                    type="rect",
                    x0=x0,
                    y0=sy(-hs_m),
                    x1=x1,
                    y1=y_top,
                    line=dict(color=p["conc_line"], width=1.6),
                    fillcolor=conc_fill,
                    layer="below",
                )
            )

    # 3. Vẽ tiết diện các Dầm (b_d x h_d) + lồng thép đai & thép chủ tượng trưng
    beam_fill = "rgba(100,116,139,0.28)" if dark_bg else "rgba(148,163,184,0.45)"
    for xc, (bw_mm, bh_mm) in zip(coords_m, beam_dims_mm):
        bw_m = bw_mm / 1000.0
        bh_m = bh_mm / 1000.0
        bx0, bx1 = xc - 0.5 * bw_m, xc + 0.5 * bw_m
        shapes.append(
            dict(
                type="rect",
                x0=bx0,
                y0=sy(-bh_m),
                x1=bx1,
                y1=y_top,
                line=dict(color=p["conc_line"], width=1.8),
                fillcolor=beam_fill,
            )
        )
        # Đai dầm & 4 chấm thép chủ trong dầm
        cov_b = 0.032
        sx0, sx1 = bx0 + cov_b, bx1 - cov_b
        sy0, sy1 = sy(-bh_m + cov_b), sy(-cov_b)
        bm_stir_x.extend([sx0, sx1, sx1, sx0, sx0, None])
        bm_stir_y.extend([sy0, sy0, sy1, sy1, sy0, None])
        for rx in (sx0 + 0.015, sx1 - 0.015):
            for ry in (sy0 + sy(0.018), sy1 - sy(0.018)):
                bm_bar_x.append(rx)
                bm_bar_y.append(ry)
        # Nhãn tiết diện dầm bên dưới đáy dầm
        annots.append(
            dict(
                x=xc,
                y=sy(-bh_m - 0.055),
                text=f"<b>D {bw_mm}×{bh_mm}</b>",
                showarrow=False,
                font=dict(size=8.2, color=p["dim"]),
            )
        )

    # 4. Vẽ Cốt thép Sàn: Lớp dưới (① chạy dọc, ② chấm cắt ngang) & Mũ lớp trên (③/④ + ⑤ chấm phân bố)
    cov_s = 0.022  # Lớp bảo vệ a0 = 20mm
    bar_gap = 0.014  # Khoảng cách tâm giữa 2 lớp thép vuông góc
    n_spans = len(span_items)

    # 4a. Thép lớp dưới cho từng nhịp có sàn
    first_labeled_bot = False
    for idx_s, sp in enumerate(span_items):
        if not sp.get("has_slab", False):
            continue
        x0, x1 = coords_m[idx_s], coords_m[idx_s + 1]
        bw_l = beam_dims_mm[idx_s][0] / 1000.0
        bw_r = beam_dims_mm[idx_s + 1][0] / 1000.0
        hs_m = float(sp["h_mm"]) / 1000.0
        along_is_short = bool(sp.get("along_is_short", True))

        # Theo TCVN: thép phương ngắn đặt ngoài cùng sát đáy sàn để tăng h0
        z_bot_along = -hs_m + (cov_s if along_is_short else cov_s + bar_gap)
        z_bot_perp = -hs_m + (cov_s + bar_gap if along_is_short else cov_s)

        # Vẽ thanh dọc lớp dưới (có neo vào dầm biên, bẻ móc ngắn lên trong dầm)
        open_seg = sp.get("opening_interval")
        sub_segs = [(x0, x1)]
        if open_seg is not None:
            ox0, ox1 = open_seg
            sub_segs = []
            if ox0 - x0 > 0.25:
                sub_segs.append((x0, ox0 - 0.03))
            if x1 - ox1 > 0.25:
                sub_segs.append((ox1 + 0.03, x1))

        for sx0, sx1 in sub_segs:
            is_left_edge = (idx_s == 0 and abs(sx0 - x0) < 1e-4)
            is_right_edge = (idx_s == n_spans - 1 and abs(sx1 - x1) < 1e-4)
            xa = sx0 - (0.35 * bw_l if is_left_edge else 0.0)
            xb = sx1 + (0.35 * bw_r if is_right_edge else 0.0)
            hk_z = min(0.055, hs_m * 0.45)
            pts_x = [xa, xb]
            pts_y = [sy(z_bot_along), sy(z_bot_along)]
            if is_left_edge:
                pts_x.insert(0, xa)
                pts_y.insert(0, sy(z_bot_along + hk_z))
            if is_right_edge:
                pts_x.append(xb)
                pts_y.append(sy(z_bot_along + hk_z))
            bot_line_x.extend(pts_x + [None])
            bot_line_y.extend(pts_y + [None])

            # Chấm tròn thép phương vuông góc lớp dưới
            dot_step = max(0.28, min(0.42, (sx1 - sx0) / 10.0))
            cur_dx = sx0 + 0.5 * bw_l + 0.14
            while cur_dx < sx1 - 0.5 * bw_r - 0.10:
                bot_dot_x.append(cur_dx)
                bot_dot_y.append(sy(z_bot_perp))
                cur_dx += dot_step

        # Nhãn ô sàn & bề dày sàn giữa nhịp
        mid_x = 0.5 * (x0 + x1)
        if open_seg is None:
            annots.append(
                dict(
                    x=mid_x,
                    y=sy(-hs_m - 0.075),
                    text=f"<b>{sp['panel_id']} (h={sp['h_mm']})</b>",
                    showarrow=False,
                    font=dict(size=8.6, color=p["txt"]),
                    bgcolor=p["label_bg"],
                    borderpad=1.2,
                )
            )
            # Chỉ dẫn thép lớp dưới ở nhịp đầu tiên có sàn (hoặc nhịp rộng nhất)
            if not first_labeled_bot:
                first_labeled_bot = True
                annots.append(
                    dict(
                        x=mid_x - 0.18 * (x1 - x0),
                        y=sy(z_bot_along),
                        ax=mid_x - 0.18 * (x1 - x0),
                        ay=sy(-hs_m - 0.19),
                        axref="x",
                        ayref="y",
                        text=f"<b>① {sp['bot_along']}</b> (Lớp dưới)",
                        showarrow=True,
                        arrowhead=2,
                        arrowsize=0.9,
                        arrowwidth=1.2,
                        arrowcolor=p["main_bar"],
                        font=dict(size=8.6, color=p["main_bar"]),
                        bgcolor=p["label_bg"],
                        borderpad=1.5,
                    )
                )
                annots.append(
                    dict(
                        x=mid_x + 0.18 * (x1 - x0),
                        y=sy(z_bot_perp),
                        ax=mid_x + 0.18 * (x1 - x0),
                        ay=sy(-hs_m - 0.19),
                        axref="x",
                        ayref="y",
                        text=f"<b>② {sp['bot_perp']}</b> (Vuông góc)",
                        showarrow=True,
                        arrowhead=2,
                        arrowsize=0.9,
                        arrowwidth=1.2,
                        arrowcolor=p["main_bar"],
                        font=dict(size=8.6, color=p["main_bar"]),
                        bgcolor=p["label_bg"],
                        borderpad=1.5,
                    )
                )

    # 4b. Thép lớp trên (Mũ gối L/4 tại mỗi gối dầm & Ban công công xôn)
    y_dim_cap = sy(0.115)
    cap_labeled_once = False
    dist_labeled_once = False

    for ax_i, xc in enumerate(coords_m):
        bw_m = beam_dims_mm[ax_i][0] / 1000.0
        bh_m = beam_dims_mm[ax_i][1] / 1000.0
        sp_l = span_items[ax_i - 1] if ax_i > 0 else None
        sp_r = span_items[ax_i] if ax_i < n_spans else None
        has_l = bool(sp_l and sp_l.get("has_slab"))
        has_r = bool(sp_r and sp_r.get("has_slab"))

        # Kiểm tra ban công liền kề trục biên đầu/cuối
        is_left_bc = (ax_i == 0 and left_cant and l_cant > 0)
        is_right_bc = (ax_i == len(coords_m) - 1 and right_cant and r_cant > 0)

        if not has_l and not has_r and not is_left_bc and not is_right_bc:
            continue

        hs_ref = min(
            [
                float(sp["h_mm"]) / 1000.0
                for sp in (sp_l, sp_r, left_cant if is_left_bc else None, right_cant if is_right_bc else None)
                if sp and sp.get("h_mm", 0) > 0
            ]
            or [0.11]
        )
        z_top_bar = -cov_s
        z_dist_dot = -(cov_s + bar_gap)
        leg_z = -(hs_ref - cov_s - 0.006)
        anc_beam_z = -min(bh_m - 0.05, max(0.22, hs_ref * 1.9))

        # Xác định đầu trái & đầu phải của thanh mũ qua gối ax_i
        if is_left_bc:
            x_left = -l_cant + 0.03
            z_left_end = -(float(left_cant["h_mm"]) / 1000.0 - cov_s)
            cap_l_mm = int(round(l_cant * 1000))
        elif has_l:
            span_l = coords_m[ax_i] - coords_m[ax_i - 1]
            cap_l_mm = _round_up_50_mm(span_l / 4.0)
            x_left = max(coords_m[ax_i - 1] + 0.35 * span_l, xc - 0.5 * bw_m - cap_l_mm / 1000.0)
            z_left_end = leg_z
        else:
            x_left = xc - 0.5 * bw_m + 0.035
            z_left_end = anc_beam_z
            cap_l_mm = 0

        if is_right_bc:
            x_right = coords_m[-1] + r_cant - 0.03
            z_right_end = -(float(right_cant["h_mm"]) / 1000.0 - cov_s)
            cap_r_mm = int(round(r_cant * 1000))
        elif has_r:
            span_r = coords_m[ax_i + 1] - coords_m[ax_i]
            if is_left_bc:
                cap_r_mm = _round_up_50_mm(max(l_cant * 1.5, span_r / 4.0), min_mm=1000)
            else:
                cap_r_mm = _round_up_50_mm(span_r / 4.0)
            x_right = min(coords_m[ax_i + 1] - 0.35 * span_r, xc + 0.5 * bw_m + cap_r_mm / 1000.0)
            z_right_end = leg_z
        else:
            x_right = xc + 0.5 * bw_m - 0.035
            z_right_end = anc_beam_z
            cap_r_mm = 0

        if is_right_bc and has_l:
            span_l = coords_m[ax_i] - coords_m[ax_i - 1]
            cap_l_mm = _round_up_50_mm(max(r_cant * 1.5, span_l / 4.0), min_mm=1000)
            x_left = max(coords_m[ax_i - 1] + 0.35 * span_l, xc - 0.5 * bw_m - cap_l_mm / 1000.0)

        top_line_x.extend([x_left, x_left, x_right, x_right, None])
        top_line_y.extend([sy(z_left_end), sy(z_top_bar), sy(z_top_bar), sy(z_right_end), None])

        # Chấm thép phân bố cấu tạo Ø8a200 nằm ngay dưới thanh mũ gối
        d_step = max(0.20, min(0.32, (x_right - x_left) / 6.0))
        for seg_a, seg_b in ((x_left + 0.08, xc - 0.5 * bw_m - 0.06), (xc + 0.5 * bw_m + 0.06, x_right - 0.08)):
            cur_d = seg_a
            while cur_d <= seg_b:
                top_dot_x.append(cur_d)
                top_dot_y.append(sy(z_dist_dot))
                cur_d += d_step

        # Đường kích thước chiều dài vươn mũ L/4 (mm) phía trên mặt sàn
        if cap_l_mm > 0 and not is_left_bc:
            _append_cad_dim_h(shapes, annots, x_left, xc - 0.5 * bw_m, y_dim_cap, sy(0.015), f"{cap_l_mm}", p["extra_bar"], tick=0.055, font_size=8.4)
        if cap_r_mm > 0 and not is_right_bc:
            _append_cad_dim_h(shapes, annots, xc + 0.5 * bw_m, x_right, y_dim_cap, sy(0.015), f"{cap_r_mm}", p["extra_bar"], tick=0.055, font_size=8.4)

        # Nhãn thép mũ & thép phân bố cấu tạo
        lbl_top = (
            left_cant["top_lbl"]
            if is_left_bc
            else (
                right_cant["top_lbl"]
                if is_right_bc
                else (
                    _pick_stronger_rebar_label(
                        sp_l["top_along"], sp_l["top_as"], sp_r["top_along"], sp_r["top_as"]
                    )
                    if (has_l and has_r)
                    else (sp_r["top_along"] if has_r else sp_l["top_along"])
                )
            )
        )
        mark_no = "⑥" if (is_left_bc or is_right_bc) else ("③" if section_code == "1-1" else "④")
        if not cap_labeled_once or is_left_bc or is_right_bc or (has_l and has_r and ax_i == 1):
            cap_labeled_once = True
            tx_lbl = xc + (0.45 * (x_right - xc) if (x_right - xc) > (xc - x_left) else -0.45 * (xc - x_left))
            annots.append(
                dict(
                    x=tx_lbl,
                    y=sy(z_top_bar),
                    ax=tx_lbl,
                    ay=sy(0.245),
                    axref="x",
                    ayref="y",
                    text=f"<b>{mark_no} {lbl_top}</b> ({'Mũ BC' if (is_left_bc or is_right_bc) else 'Mũ L/4'})",
                    showarrow=True,
                    arrowhead=2,
                    arrowsize=0.9,
                    arrowwidth=1.2,
                    arrowcolor=p["extra_bar"],
                    font=dict(size=8.5, color=p["extra_bar"]),
                    bgcolor=p["label_bg"],
                    borderpad=1.4,
                )
            )
        if not dist_labeled_once and top_dot_x:
            dist_labeled_once = True
            annots.append(
                dict(
                    x=top_dot_x[-1],
                    y=top_dot_y[-1],
                    ax=top_dot_x[-1] + min(0.85, total_len * 0.08),
                    ay=sy(0.245),
                    axref="x",
                    ayref="y",
                    text="<b>⑤ Ø8a200</b> (Phân bố)",
                    showarrow=True,
                    arrowhead=2,
                    arrowsize=0.85,
                    arrowwidth=1.1,
                    arrowcolor=p["stirrup"],
                    font=dict(size=8.3, color=p["stirrup"]),
                    bgcolor=p["label_bg"],
                    borderpad=1.3,
                )
            )

    # 5. Thêm traces vào Figure
    if bm_stir_x:
        fig.add_trace(
            go.Scatter(
                x=bm_stir_x,
                y=bm_stir_y,
                mode="lines",
                line=dict(color=p["stirrup"], width=1.15),
                name="Đai & thép chủ dầm",
                hoverinfo="skip",
            )
        )
    if bm_bar_x:
        fig.add_trace(
            go.Scatter(
                x=bm_bar_x,
                y=bm_bar_y,
                mode="markers",
                marker=dict(size=5.0, color=p["dim"]),
                showlegend=False,
                hoverinfo="skip",
            )
        )
    if bot_line_x:
        fig.add_trace(
            go.Scatter(
                x=bot_line_x,
                y=bot_line_y,
                mode="lines",
                line=dict(color=p["main_bar"], width=2.4),
                name="① Thép lớp dưới dọc mặt cắt",
                hoverinfo="skip",
            )
        )
    if bot_dot_x:
        fig.add_trace(
            go.Scatter(
                x=bot_dot_x,
                y=bot_dot_y,
                mode="markers",
                marker=dict(size=4.6, color=p["main_bar"]),
                name="② Thép lớp dưới vuông góc",
                hoverinfo="skip",
            )
        )
    if top_line_x:
        fig.add_trace(
            go.Scatter(
                x=top_line_x,
                y=top_line_y,
                mode="lines",
                line=dict(color=p["extra_bar"], width=2.4),
                name="③④⑥ Thép lớp trên mũ gối L/4 & Ban công",
                hoverinfo="skip",
            )
        )
    if top_dot_x:
        fig.add_trace(
            go.Scatter(
                x=top_dot_x,
                y=top_dot_y,
                mode="markers",
                marker=dict(size=4.4, color=p["stirrup"]),
                name="⑤ Thép phân bố mũ Ø8a200",
                hoverinfo="skip",
            )
        )

    # 6. Ký hiệu cao độ tam giác chuẩn TCVN & Kích thước h_s, h_d bên trái
    _append_cad_level_mark(
        shapes,
        annots,
        x_start - 0.15,
        y_top,
        f"+{elev_m:.3f}",
        p["txt"],
        size=sy(0.036),
    )

    # Kích thước chiều cao dầm & bề dày sàn bên phải/trái
    first_hs_m = next((float(sp["h_mm"]) / 1000.0 for sp in span_items if sp.get("has_slab")), 0.12)
    x_dim_l = x_start - max(0.45, total_len * 0.045)
    _append_cad_dim_v(
        shapes,
        annots,
        sy(-beam_dims_mm[0][1] / 1000.0),
        y_top,
        x_dim_l,
        x_start - 0.08,
        f"h_d={beam_dims_mm[0][1]}",
        p["dim"],
        tick=0.055,
        font_size=8.6,
    )
    x_dim_r = x_end + max(0.35, total_len * 0.038)
    _append_cad_dim_v(
        shapes,
        annots,
        sy(-first_hs_m),
        y_top,
        x_dim_r,
        x_end + 0.06,
        f"h_s={int(round(first_hs_m * 1000))}",
        p["txt"],
        tick=0.05,
        font_size=8.6,
    )

    # 7. Chuỗi kích thước 2 lớp phía dưới (từng nhịp + tổng chiều dài, mm)
    y_dim1 = sy(-(max_hd_m + 0.22))
    y_dim2 = sy(-(max_hd_m + 0.36))
    if left_cant and l_cant > 0:
        _append_cad_dim_h(shapes, annots, -l_cant, 0.0, y_dim1, sy(-max_hd_m - 0.04), f"{int(round(l_cant * 1000))}", p["dim"], tick=0.06, font_size=8.8)
    for ix_d in range(len(coords_m) - 1):
        _append_cad_dim_h(
            shapes,
            annots,
            coords_m[ix_d],
            coords_m[ix_d + 1],
            y_dim1,
            sy(-max_hd_m - 0.04),
            f"{int(round((coords_m[ix_d + 1] - coords_m[ix_d]) * 1000))}",
            p["dim"],
            tick=0.06,
            font_size=9.0,
        )
    if right_cant and r_cant > 0:
        _append_cad_dim_h(
            shapes,
            annots,
            coords_m[-1],
            coords_m[-1] + r_cant,
            y_dim1,
            sy(-max_hd_m - 0.04),
            f"{int(round(r_cant * 1000))}",
            p["dim"],
            tick=0.06,
            font_size=8.8,
        )
    if len(coords_m) > 2 or l_cant > 0 or r_cant > 0:
        _append_cad_dim_h(
            shapes,
            annots,
            x_start,
            x_end,
            y_dim2,
            sy(-max_hd_m - 0.04),
            f"{int(round(total_len * 1000))}",
            p["txt"],
            tick=0.06,
            font_size=9.3,
        )

    y_note = (y_dim2 if (len(coords_m) > 2 or l_cant > 0 or r_cant > 0) else y_dim1) - sy(0.11)
    annots.append(
        dict(
            x=0.5 * (x_start + x_end),
            y=y_note,
            text=(
                f"MC {section_code} (Phóng đại phương đứng {v_scale:.1f}× để rõ cấu tạo 2 lớp thép) • "
                f"BT {info.materials.concrete_grade} • Thép {info.materials.main_rebar_grade} • "
                "a₀ = 20mm • Neo vào dầm biên ≥ 10d • Mũ gối cắt L/4, bẻ chân 90° (TCVN 5574:2018)"
            ),
            showarrow=False,
            font=dict(size=8.4, color=p["dim"]),
        )
    )

    x_pad_l = max(0.95, total_len * 0.095)
    x_pad_r = max(0.85, total_len * 0.085)
    fig.update_layout(
        dragmode="pan",
        title=dict(text=section_title, font=dict(size=13.0, color=p["txt"])),
        shapes=shapes,
        annotations=annots,
        paper_bgcolor=p["bg"],
        plot_bgcolor=p["bg"],
        height=400,
        margin=dict(l=18, r=18, t=44, b=24),
        xaxis=dict(
            range=[x_start - x_pad_l, x_end + x_pad_r],
            showgrid=False,
            zeroline=False,
            showticklabels=False,
        ),
        yaxis=dict(
            range=[y_note - sy(0.08), y_ax_top + 2.5 * r_ax_y + sy(0.06)],
            showgrid=False,
            zeroline=False,
            showticklabels=False,
        ),
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=-0.11,
            xanchor="center",
            x=0.5,
            font=dict(size=9.8, color=p["txt"]),
        ),
    )
    return fig


def plot_slab_cross_section_x_2d(
    info: ProjectInfo,
    slab_results: List[Dict[str, Any]],
    story_idx: int = 0,
    bay_iy: int = 0,
    dark_bg: bool = False,
) -> go.Figure:
    """Vẽ Mặt cắt ngang cốt thép Sàn MC 1–1 (cắt theo phương ngang X qua các trục 1, 2, ...)."""
    s_idx = max(0, min(int(story_idx), len(info.stories) - 1))
    story = info.stories[s_idx]
    x_spans = [float(s) for s in info.grid.x_spans_m]
    y_spans = [float(s) for s in info.grid.y_spans_m]
    c_iy = max(0, min(int(bay_iy), len(y_spans) - 1))

    x_coords = [0.0]
    for s in x_spans:
        x_coords.append(round(x_coords[-1] + s, 3))
    y_coords = [0.0]
    for s in y_spans:
        y_coords.append(round(y_coords[-1] + s, 3))
    y_cut = 0.5 * (y_coords[c_iy] + y_coords[c_iy + 1])

    slab_lvl_name, bay_map, _ = _extract_slab_panels_map(info, slab_results, s_idx)
    beam_dims = [_lookup_story_beam_dims_mm(info, story, "Y", ix) for ix in range(len(x_coords))]

    span_items: List[Dict[str, Any]] = []
    for ix in range(len(x_spans)):
        binfo = bay_map[(ix, c_iy)]
        open_seg = None
        sw_rect = binfo.get("sw_rect")
        if sw_rect is not None and sw_rect[1] <= y_cut <= sw_rect[3]:
            open_seg = (float(sw_rect[0]), float(sw_rect[2]))
        span_items.append(
            {
                "has_slab": binfo["has_slab"],
                "mode": binfo["mode"],
                "panel_id": binfo.get("panel_id", ""),
                "h_mm": binfo.get("h_mm", 0),
                "along_is_short": binfo.get("x_is_short", True),
                "bot_along": binfo.get("bot_x", "Ø10a150"),
                "bot_perp": binfo.get("bot_y", "Ø10a200"),
                "top_along": binfo.get("top_x", "Ø10a150"),
                "top_as": binfo.get("top_x_as", 0.0),
                "opening_interval": open_seg,
            }
        )

    bay_lbl = f"Nhịp {info.grid.y_labels[c_iy]}–{info.grid.y_labels[c_iy + 1]}"
    return _build_slab_section_2d_core(
        info=info,
        story_idx=s_idx,
        section_code="1-1",
        section_title=f"Mặt cắt ngang cốt thép Sàn MC 1–1 (Phương X, qua {bay_lbl}) — {slab_lvl_name}",
        coords_m=x_coords,
        axis_labels=list(info.grid.x_labels),
        beam_dims_mm=beam_dims,
        span_items=span_items,
        left_cant=None,
        right_cant=None,
        dark_bg=dark_bg,
    )


def plot_slab_long_section_y_2d(
    info: ProjectInfo,
    slab_results: List[Dict[str, Any]],
    story_idx: int = 0,
    bay_ix: int = 0,
    dark_bg: bool = False,
) -> go.Figure:
    """Vẽ Mặt cắt dọc cốt thép Sàn MC 2–2 (cắt theo phương dọc Y qua các trục A, B, C... + Ban công trước/sau)."""
    s_idx = max(0, min(int(story_idx), len(info.stories) - 1))
    story = info.stories[s_idx]
    x_spans = [float(s) for s in info.grid.x_spans_m]
    y_spans = [float(s) for s in info.grid.y_spans_m]
    c_ix = max(0, min(int(bay_ix), len(x_spans) - 1))

    x_coords = [0.0]
    for s in x_spans:
        x_coords.append(round(x_coords[-1] + s, 3))
    y_coords = [0.0]
    for s in y_spans:
        y_coords.append(round(y_coords[-1] + s, 3))
    x_cut = 0.5 * (x_coords[c_ix] + x_coords[c_ix + 1])

    slab_lvl_name, bay_map, res_map = _extract_slab_panels_map(info, slab_results, s_idx)
    beam_dims = [_lookup_story_beam_dims_mm(info, story, "X", iy) for iy in range(len(y_coords))]

    span_items: List[Dict[str, Any]] = []
    for iy in range(len(y_spans)):
        binfo = bay_map[(c_ix, iy)]
        open_seg = None
        sw_rect = binfo.get("sw_rect")
        if sw_rect is not None and sw_rect[0] <= x_cut <= sw_rect[2]:
            open_seg = (float(sw_rect[1]), float(sw_rect[3]))
        span_items.append(
            {
                "has_slab": binfo["has_slab"],
                "mode": binfo["mode"],
                "panel_id": binfo.get("panel_id", ""),
                "h_mm": binfo.get("h_mm", 0),
                "along_is_short": not bool(binfo.get("x_is_short", True)),
                "bot_along": binfo.get("bot_y", "Ø10a150"),
                "bot_perp": binfo.get("bot_x", "Ø10a150"),
                "top_along": binfo.get("top_y", "Ø10a150"),
                "top_as": binfo.get("top_y_as", 0.0),
                "opening_interval": open_seg,
            }
        )

    left_cant = None
    if float(story.front_cantilever_m or 0.0) > 0:
        rec_fc = res_map.get("BC-Truoc")
        left_cant = {
            "length_m": float(story.front_cantilever_m),
            "h_mm": int(rec_fc["thickness_mm"]) if rec_fc else int(getattr(story, "front_cantilever_h_mm", getattr(info.preliminary, "slab_h_mm", 120))),
            "top_lbl": rec_fc["top_short"]["label"] if rec_fc else "Ø10a150",
        }
    right_cant = None
    if float(story.rear_cantilever_m or 0.0) > 0:
        rec_rc = res_map.get("BC-Sau")
        right_cant = {
            "length_m": float(story.rear_cantilever_m),
            "h_mm": int(rec_rc["thickness_mm"]) if rec_rc else int(getattr(story, "rear_cantilever_h_mm", getattr(info.preliminary, "slab_h_mm", 120))),
            "top_lbl": rec_rc["top_short"]["label"] if rec_rc else "Ø10a150",
        }

    bay_lbl = f"Nhịp {info.grid.x_labels[c_ix]}–{info.grid.x_labels[c_ix + 1]}"
    return _build_slab_section_2d_core(
        info=info,
        story_idx=s_idx,
        section_code="2-2",
        section_title=f"Mặt cắt dọc cốt thép Sàn MC 2–2 (Phương Y, qua {bay_lbl}) — {slab_lvl_name}",
        coords_m=y_coords,
        axis_labels=list(info.grid.y_labels),
        beam_dims_mm=beam_dims,
        span_items=span_items,
        left_cant=left_cant,
        right_cant=right_cant,
        dark_bg=dark_bg,
    )


# ==============================================================================
# 4. MẶT CẮT DỌC CỐT THÉP CẦU THANG (TÁCH THÉP GÓC LÕM)
# ==============================================================================
def plot_stair_plan_schematic_2d(info: ProjectInfo, stair_rec: Dict[str, Any], dark_bg: bool = False) -> go.Figure:
    """Vẽ Sơ đồ Mặt bằng kiến trúc/kết cấu tương ứng với 1 trong 5 dạng Cầu thang đang chọn."""
    p = _palette(dark_bg)
    stype = str(stair_rec.get("stair_type_code", "2_ve_chu_U"))
    sname = str(stair_rec.get("stair_type_name", "Thang 2 vế chữ U"))
    fw = max(0.85, float(stair_rec.get("flight_width_m", 1.05) or 1.05))
    lw = max(0.90, float(stair_rec.get("landing_width_m", 1.10) or 1.10))
    run = max(1.60, float(stair_rec.get("flight_run_m", 2.40) or 2.40))
    gap = 0.20

    fig = go.Figure()
    shapes: List[Dict[str, Any]] = []
    annots: List[Dict[str, Any]] = []
    tread_x: List[Any] = []
    tread_y: List[Any] = []

    def _add_flight_treads(x0: float, y0: float, x1: float, y1: float, horiz_dir: bool, n_lines: int = 8) -> None:
        shapes.append(dict(type="rect", x0=x0, y0=y0, x1=x1, y1=y1, line=dict(color=p["conc_line"], width=1.6), fillcolor=p["conc_fill"], layer="below"))
        if horiz_dir:
            for i in range(1, n_lines):
                xv = x0 + i * (x1 - x0) / n_lines
                tread_x.extend([xv, xv, None])
                tread_y.extend([y0, y1, None])
        else:
            for i in range(1, n_lines):
                yv = y0 + i * (y1 - y0) / n_lines
                tread_x.extend([x0, x1, None])
                tread_y.extend([yv, yv, None])

    if stype == "1_ve_thang":
        _add_flight_treads(0.0, 0.0, run, fw, True, 14)
        annots.append(dict(x=run * 0.5, y=fw * 0.5, text=f"<b>VẾ THẲNG LÊN ➜</b><br>L={run:.2f}m • B={fw:.2f}m", showarrow=False, font=dict(size=10, color=p["main_bar"]), bgcolor=p["label_bg"], borderpad=3))
        xr, yr = [-0.4, run + 0.4], [-0.6, fw + 0.6]
    elif stype == "2_ve_chu_L":
        l_cn = max(lw, fw)
        _add_flight_treads(0.0, 0.0, run, fw, True, 9)
        shapes.append(dict(type="rect", x0=run, y0=0.0, x1=run + l_cn, y1=l_cn, line=dict(color=p["extra_bar"], width=1.8), fillcolor=p["conc_fill"], layer="below"))
        _add_flight_treads(run, l_cn, run + fw, l_cn + run * 0.85, False, 8)
        annots.extend([
            dict(x=run * 0.5, y=fw * 0.5, text="<b>Vế 1 ➜</b>", showarrow=False, font=dict(size=9.5, color=p["main_bar"]), bgcolor=p["label_bg"], borderpad=2),
            dict(x=run + l_cn * 0.5, y=l_cn * 0.5, text="<b>Chiếu nghỉ<br>góc 2P</b>", showarrow=False, font=dict(size=9, color=p["extra_bar"]), bgcolor=p["label_bg"], borderpad=2),
            dict(x=run + fw * 0.5, y=l_cn + run * 0.42, text="<b>Vế 2 ⬆</b>", showarrow=False, font=dict(size=9.5, color=p["main_bar"]), bgcolor=p["label_bg"], borderpad=2),
        ])
        xr, yr = [-0.4, run + l_cn + 0.5], [-0.4, l_cn + run * 0.85 + 0.4]
    elif stype == "3_ve_chu_U":
        w_mid = max(1.1, float(stair_rec.get("middle_flight_steps", 3) or 3) * 0.27)
        tot_w = 2.0 * fw + w_mid
        _add_flight_treads(0.0, 0.0, run, fw, True, 8)
        shapes.append(dict(type="rect", x0=run, y0=0.0, x1=run + lw, y1=fw, line=dict(color=p["extra_bar"], width=1.8), fillcolor=p["conc_fill"], layer="below"))
        _add_flight_treads(run, fw, run + lw, fw + w_mid, False, 4)
        shapes.append(dict(type="rect", x0=run, y0=fw + w_mid, x1=run + lw, y1=tot_w, line=dict(color=p["extra_bar"], width=1.8), fillcolor=p["conc_fill"], layer="below"))
        _add_flight_treads(0.0, fw + w_mid, run, tot_w, True, 8)
        shapes.append(dict(type="rect", x0=0.0, y0=fw, x1=run, y1=fw + w_mid, line=dict(color=p["warn"], width=1.4, dash="dash"), fillcolor="rgba(245,158,11,0.10)"))
        annots.extend([
            dict(x=run * 0.5, y=fw * 0.5, text="<b>Vế 1 ➜</b>", showarrow=False, font=dict(size=9.5, color=p["main_bar"]), bgcolor=p["label_bg"], borderpad=2),
            dict(x=run + lw * 0.5, y=fw + w_mid * 0.5, text="<b>Vế 2 ⬆</b>", showarrow=False, font=dict(size=9.0, color=p["main_bar"]), bgcolor=p["label_bg"], borderpad=2),
            dict(x=run * 0.5, y=fw + w_mid + fw * 0.5, text="<b>⬅ Vế 3</b>", showarrow=False, font=dict(size=9.5, color=p["main_bar"]), bgcolor=p["label_bg"], borderpad=2),
            dict(x=run * 0.5, y=fw + w_mid * 0.5, text="<i>Giếng trời /<br>Thang máy</i>", showarrow=False, font=dict(size=8.8, color=p["warn"])),
        ])
        xr, yr = [-0.4, run + lw + 0.5], [-0.4, tot_w + 0.4]
    else:
        tot_w = 2.0 * fw + gap
        _add_flight_treads(0.0, 0.0, run, fw, True, 9)
        _add_flight_treads(0.0, fw + gap, run, tot_w, True, 9)
        shapes.append(dict(type="rect", x0=run, y0=0.0, x1=run + lw, y1=tot_w, line=dict(color=p["extra_bar"], width=1.8), fillcolor=p["conc_fill"], layer="below"))
        shapes.append(dict(type="line", x0=run + lw - 0.12, y0=0.0, x1=run + lw - 0.12, y1=tot_w, line=dict(color=p["stirrup"], width=3.5)))
        tag_z = " (Ziczac)" if stype == "ban_gap_khuc" else ""
        annots.extend([
            dict(x=run * 0.5, y=fw * 0.5, text=f"<b>Vế 1{tag_z} ➜</b>", showarrow=False, font=dict(size=9.5, color=p["main_bar"]), bgcolor=p["label_bg"], borderpad=2),
            dict(x=run * 0.5, y=fw + gap + fw * 0.5, text=f"<b>⬅ Vế 2{tag_z}</b>", showarrow=False, font=dict(size=9.5, color=p["main_bar"]), bgcolor=p["label_bg"], borderpad=2),
            dict(x=run + lw * 0.48, y=tot_w * 0.5, text=f"<b>Chiếu nghỉ</b><br>({lw:.2f}m)<br>+ DCN", showarrow=False, font=dict(size=9, color=p["extra_bar"]), bgcolor=p["label_bg"], borderpad=2),
        ])
        xr, yr = [-0.4, run + lw + 0.45], [-0.4, tot_w + 0.4]

    if tread_x:
        fig.add_trace(go.Scatter(x=tread_x, y=tread_y, mode="lines", line=dict(color=p["dim"], width=1.0), showlegend=False, hoverinfo="skip"))

    fig.update_layout(
        dragmode="pan",
        title=dict(text=f"Sơ đồ Mặt bằng: {sname}", font=dict(size=12.5, color=p["txt"])),
        shapes=shapes,
        annotations=annots,
        paper_bgcolor=p["bg"],
        plot_bgcolor=p["bg"],
        height=410,
        margin=dict(l=14, r=14, t=42, b=20),
        xaxis=dict(range=xr, showgrid=False, zeroline=False, showticklabels=False, scaleanchor="y", scaleratio=1),
        yaxis=dict(range=yr, showgrid=False, zeroline=False, showticklabels=False),
    )
    return fig


def plot_stair_section_2d(info: ProjectInfo, stair_rec: Dict[str, Any], dark_bg: bool = False) -> go.Figure:
    """Vẽ mặt cắt dọc bố trí thép bản thang tương ứng cho cả 5 dạng cầu thang (TCVN 5574:2018)."""
    p = _palette(dark_bg)
    sw = info.stairwell
    stype = str(stair_rec.get("stair_type_code", "2_ve_chu_U"))
    sname = str(stair_rec.get("stair_type_name", "Thang 2 vế chữ U"))
    rise_m = float(stair_rec.get("step_rise_mm", 165) or 165) / 1000.0
    tread_m = float(stair_rec.get("step_tread_mm", 260) or 260) / 1000.0
    waist_m = max(0.10, float(stair_rec.get("waist_thickness_mm", sw.waist_mm or 120)) / 1000.0)
    l_land = max(0.0, float(stair_rec.get("landing_width_m", sw.landing_width_m or 1.10)))
    has_dcn = bool(stair_rec.get("has_landing_beam", True))
    dcn_h = max(0.25, float(stair_rec.get("landing_beam_h_mm", sw.landing_beam_h_mm or 300)) / 1000.0)
    dcn_b = 0.20

    bot_lbl = str(stair_rec.get("main_bot_label", "Ø10a120"))
    top_lbl = str(stair_rec.get("top_sup_label", "Ø10a150"))
    dist_lbl = str(stair_rec.get("dist_rebar_label", "Ø8a200"))

    if stype == "1_ve_thang":
        n_flight = max(8, min(18, int(stair_rec.get("total_steps", 19) or 19)))
        l_land_low = 0.45
        l_land_top = 0.45
    else:
        n_flight = max(5, min(14, int(stair_rec.get("flight1_steps", round(int(stair_rec.get("total_steps", 21) or 21) / 2.0)))))
        l_land_low = max(0.75, l_land * 0.8)
        l_land_top = max(0.85, l_land)

    run_x = n_flight * tread_m
    rise_y = n_flight * rise_m
    theta = math.atan2(rise_y, run_x)
    wt_vert = waist_m / max(math.cos(theta), 0.5)
    x_end = l_land_low + run_x + l_land_top
    cov = 0.030

    fig = go.Figure()

    if stype == "ban_gap_khuc":
        top_x = [0.0, l_land_low]
        top_y = [0.0, 0.0]
        bot_x_rev = [0.0, l_land_low + waist_m]
        bot_y_rev = [-waist_m, -waist_m]
        for i in range(n_flight):
            xa = l_land_low + i * tread_m
            xb = xa + tread_m
            yb = (i + 1) * rise_m
            top_x.extend([xa, xb])
            top_y.extend([yb, yb])
            bot_x_rev.extend([xa + waist_m, xb + waist_m])
            bot_y_rev.extend([yb - waist_m, yb - waist_m])
        top_x.extend([x_end, x_end, x_end - dcn_b, x_end - dcn_b])
        top_y.extend([rise_y, rise_y - dcn_h, rise_y - dcn_h, rise_y - waist_m])
        poly_x = top_x + bot_x_rev[::-1] + [0.0]
        poly_y = top_y + bot_y_rev[::-1] + [0.0]
    else:
        poly_x = [0.0, l_land_low]
        poly_y = [0.0, 0.0]
        for i in range(n_flight):
            poly_x.extend([l_land_low + i * tread_m, l_land_low + (i + 1) * tread_m])
            poly_y.extend([(i + 1) * rise_m, (i + 1) * rise_m])
        if has_dcn:
            poly_x.extend([x_end, x_end, x_end - dcn_b, x_end - dcn_b, l_land_low + run_x, l_land_low, 0.0, 0.0])
            poly_y.extend([rise_y, rise_y - dcn_h, rise_y - dcn_h, rise_y - waist_m, rise_y - wt_vert, -wt_vert, -waist_m, 0.0])
        else:
            poly_x.extend([x_end, x_end, x_end - dcn_b, x_end - dcn_b, l_land_low + run_x, l_land_low, dcn_b, dcn_b, 0.0, 0.0])
            poly_y.extend([rise_y, rise_y - dcn_h, rise_y - dcn_h, rise_y - waist_m, rise_y - wt_vert, -wt_vert, -waist_m, -dcn_h, -dcn_h, 0.0])

    fig.add_trace(
        go.Scatter(
            x=poly_x,
            y=poly_y,
            fill="toself",
            fillcolor=p["conc_fill"],
            line=dict(color=p["conc_line"], width=1.8),
            name="Bê tông bản thang",
            hoverinfo="skip",
        )
    )

    if stype == "ban_gap_khuc":
        zb_x, zb_y = [0.04, l_land_low + waist_m - cov], [-waist_m + cov, -waist_m + cov]
        zt_x, zt_y = [0.04, l_land_low + cov], [-cov, -cov]
        dx_pts, dy_pts = [], []
        for i in range(n_flight):
            xa = l_land_low + i * tread_m
            xb = xa + tread_m
            yb = (i + 1) * rise_m
            zb_x.extend([xa + waist_m - cov, xb + waist_m - cov])
            zb_y.extend([yb - waist_m + cov, yb - waist_m + cov])
            zt_x.extend([xa + cov, xb + cov])
            zt_y.extend([yb - cov, yb - cov])
            dx_pts.extend([xa + waist_m * 0.5, xb - cov])
            dy_pts.extend([yb - waist_m * 0.5, yb - cov * 1.3])
        zb_x.extend([x_end - 0.05, x_end - 0.05])
        zb_y.extend([rise_y - waist_m + cov, rise_y - cov])
        zt_x.extend([x_end - 0.05, x_end - 0.05])
        zt_y.extend([rise_y - cov, rise_y - dcn_h + cov])

        fig.add_trace(go.Scatter(x=zb_x, y=zb_y, mode="lines", line=dict(color=p["main_bar"], width=2.8), name=f"Thép dưới gấp khúc ({bot_lbl})", hoverinfo="skip"))
        fig.add_trace(go.Scatter(x=zt_x, y=zt_y, mode="lines", line=dict(color=p["extra_bar"], width=2.6), name=f"Thép trên gấp khúc ({top_lbl})", hoverinfo="skip"))
        fig.add_trace(go.Scatter(x=dx_pts, y=dy_pts, mode="markers", marker=dict(size=5.5, color=p["stirrup"]), name=f"Đai kín bậc ({dist_lbl})", hoverinfo="skip"))
    else:
        x_bend1 = l_land_low
        y_bot_low = -waist_m + cov
        x_ext_up = x_bend1 + 0.55 * math.cos(theta)
        y_ext_up = 0.0 + 0.55 * math.sin(theta) - cov * 1.5
        fig.add_trace(
            go.Scatter(
                x=[0.04, x_bend1 + 0.14, x_ext_up],
                y=[y_bot_low, y_bot_low, y_ext_up],
                mode="lines",
                line=dict(color=p["main_bar"], width=3.0),
                name=f"Thép dưới chính ({bot_lbl})",
                hoverinfo="skip",
            )
        )
        fig.add_trace(
            go.Scatter(
                x=[x_bend1 - 0.42, x_bend1, l_land_low + run_x, x_end - 0.06, x_end - 0.06],
                y=[-cov, -wt_vert + cov, rise_y - wt_vert + cov, rise_y - waist_m + cov, rise_y - cov],
                mode="lines",
                line=dict(color=p["main_bar"], width=3.0),
                showlegend=False,
                hoverinfo="skip",
            )
        )
        fig.add_trace(
            go.Scatter(
                x=[0.04, 0.04, l_land_low + 0.45 * math.cos(theta), l_land_low + 0.45 * math.cos(theta)],
                y=[-waist_m + cov, -cov, 0.45 * math.sin(theta) - wt_vert * 0.4, 0.45 * math.sin(theta) - wt_vert + cov],
                mode="lines",
                line=dict(color=p["extra_bar"], width=2.8),
                name=f"Thép mũ gối ({top_lbl})",
                hoverinfo="skip",
            )
        )
        fig.add_trace(
            go.Scatter(
                x=[l_land_low + run_x - 0.55 * math.cos(theta), l_land_low + run_x, x_end - 0.05, x_end - 0.05],
                y=[rise_y - 0.55 * math.sin(theta) - cov * 2.2, rise_y - cov, rise_y - cov, rise_y - dcn_h + cov],
                mode="lines",
                line=dict(color=p["extra_bar"], width=2.8),
                showlegend=False,
                hoverinfo="skip",
            )
        )
        dx_pts, dy_pts = [], []
        for k in range(1, 9):
            t = k / 9.0
            dx_pts.append(l_land_low + t * run_x)
            dy_pts.append(-wt_vert + cov + 0.03 + t * rise_y)
        dx_pts.extend([x_end - dcn_b + 0.04, x_end - 0.04, x_end - dcn_b + 0.04, x_end - 0.04])
        dy_pts.extend([rise_y - 0.04, rise_y - 0.04, rise_y - dcn_h + 0.04, rise_y - dcn_h + 0.04])
        fig.add_trace(
            go.Scatter(
                x=dx_pts,
                y=dy_pts,
                mode="markers",
                marker=dict(size=6, color=p["stirrup"]),
                name=f"Thép phân bố ({dist_lbl})" + (" & DCN" if has_dcn else " & Dầm sàn"),
                hoverinfo="skip",
            )
        )

    annots = [
        dict(
            x=l_land_low + run_x * 0.50,
            y=rise_y * 0.45 - wt_vert - 0.16,
            text=f"<b>Thép dưới: {bot_lbl}</b> • Phân bố: {dist_lbl}<br>Bản dày {int(waist_m * 1000)}mm | L_tt={stair_rec.get('calc_span_m', 0)}m",
            showarrow=True,
            ax=24,
            ay=34,
            arrowcolor=p["main_bar"],
            font=dict(size=9.5, color=p["main_bar"]),
            bgcolor=p["label_bg"],
            borderpad=2.5,
        ),
        dict(
            x=l_land_low + 0.18,
            y=-0.02,
            text="<b>⚠️ Đai kín góc gãy ziczac</b>" if stype == "ban_gap_khuc" else "<b>⚠️ Tách thép góc lõm</b><br>(Neo ≥ 40d vào vùng nén)",
            showarrow=True,
            ax=-45,
            ay=-40,
            arrowcolor=p["warn"],
            font=dict(size=9.0, color=p["warn"]),
            bgcolor=p["label_bg"],
            borderpad=2,
        ),
        dict(
            x=x_end - dcn_b * 0.5,
            y=rise_y - dcn_h - 0.14,
            text=f"<b>{'DCN ' + str(stair_rec.get('landing_beam_size', '200×300')) if has_dcn else 'Dầm sàn tầng trên'}</b>",
            showarrow=True,
            ax=-18,
            ay=22,
            arrowcolor=p["stirrup"],
            font=dict(size=9.0, color=p["stirrup"]),
            bgcolor=p["label_bg"],
            borderpad=2,
        ),
    ]

    st_shapes: List[Dict[str, Any]] = []
    y_st_dim = -max(wt_vert, dcn_h) - 0.25
    _append_cad_dim_h(st_shapes, annots, 0.0, l_land_low, y_st_dim, -waist_m, f"{int(round(l_land_low * 1000))}", p["dim"], tick=0.045, font_size=8.8)
    _append_cad_dim_h(st_shapes, annots, l_land_low, l_land_low + run_x, y_st_dim, -wt_vert, f"{n_flight}×{int(tread_m*1000)}={int(round(run_x * 1000))}", p["txt"], tick=0.045, font_size=8.8)
    _append_cad_dim_h(st_shapes, annots, l_land_low + run_x, x_end, y_st_dim, rise_y - dcn_h, f"{int(round(l_land_top * 1000))}", p["dim"], tick=0.045, font_size=8.8)
    _append_cad_level_mark(st_shapes, annots, 0.08, 0.0, "±0.000", p["dim"], size=0.075)
    _append_cad_level_mark(st_shapes, annots, x_end - l_land_top * 0.65, rise_y, f"+{rise_y:.3f}", p["dim"], size=0.075)

    fig.update_layout(
        dragmode="pan",
        title=dict(
            text=f"Mặt cắt dọc: {sname} ({n_flight} bậc/vế • {int(rise_m*1000)}×{int(tread_m*1000)}mm | a₀=20mm)",
            font=dict(size=12.5, color=p["txt"]),
        ),
        shapes=st_shapes,
        annotations=annots,
        paper_bgcolor=p["bg"],
        plot_bgcolor=p["bg"],
        height=410,
        margin=dict(l=14, r=14, t=42, b=26),
        xaxis=dict(range=[-0.25, x_end + 0.30], showgrid=False, zeroline=False, showticklabels=False, scaleanchor="y", scaleratio=1),
        yaxis=dict(range=[-max(wt_vert, dcn_h) - 0.45, rise_y + 0.45], showgrid=False, zeroline=False, showticklabels=False),
        legend=dict(orientation="h", yanchor="bottom", y=-0.12, xanchor="center", x=0.5, font=dict(size=9.5, color=p["txt"])),
    )
    return fig



# ==============================================================================
# 5. MẶT BẰNG & MẶT CẮT ĐỨNG BỐ TRÍ THÉP MÓNG (ĐƠN / BĂNG / ĐÀI CỌC)
# ==============================================================================
def plot_foundation_detail_2d(
    info: ProjectInfo,
    fnd_rec: Dict[str, Any],
    dark_bg: bool = False,
) -> Tuple[go.Figure, go.Figure]:
    """Trả về cặp bản vẽ 2D (Mặt bằng thép móng, Mặt cắt đứng thép móng) cho Móng đơn / Băng / Cọc ép."""
    p = _palette(dark_bg)
    fid = str(fnd_rec.get("foundation_id", "M1"))
    ftype = str(fnd_rec.get("foundation_type", info.soil.foundation_type))
    ax_id = str(fnd_rec.get("axis_id", ""))
    L = max(0.8, float(fnd_rec.get("L_m", 1.4) or 1.4))
    B = max(0.8, float(fnd_rec.get("B_m", 1.2) or 1.2))
    H = max(0.35, float(fnd_rec.get("H_m", 0.5) or 0.5))
    df = max(H + 0.3, float(info.soil.foundation_depth_m or 1.5))

    rx_lbl = str(fnd_rec.get("rebar_x_label", "Ø12a150"))
    ry_lbl = str(fnd_rec.get("rebar_y_label", "Ø12a150"))
    dx, sx = parse_mesh_label(rx_lbl, 12, 150)
    dy, sy = parse_mesh_label(ry_lbl, 12, 150)
    cb_mm, ch_mm = _extract_col_neck(fnd_rec.get("col_neck_label", ""), info.preliminary.col_b_mm, info.preliminary.col_h_mm)
    cb_m, ch_m = cb_mm / 1000.0, ch_mm / 1000.0

    # --- A. MẶT BẰNG THÉP MÓNG ---
    fig_plan = go.Figure()
    p_shapes: List[Dict[str, Any]] = []
    p_annots: List[Dict[str, Any]] = []

    # Nếu là móng băng, cắt trích đoạn điển hình dài 3.2m để nhìn rõ vỉ thép & dầm móng
    L_draw = min(L, 3.2) if ftype == "Móng băng" else L
    x0, x1 = -L_draw / 2.0, L_draw / 2.0
    y0, y1 = -B / 2.0, B / 2.0

    p_shapes.append(dict(type="rect", x0=x0, y0=y0, x1=x1, y1=y1, line=dict(color=p["conc_line"], width=2.0), fillcolor=p["conc_fill"], layer="below"))

    # Lưới thép đáy X (đỏ) và Y (xanh dương)
    cov = 0.06
    n_x_vis = max(4, min(9, int(round(B / max(0.12, sx / 1000.0)))))
    n_y_vis = max(4, min(9, int(round(L_draw / max(0.12, sy / 1000.0)))))
    gx_x, gx_y = [], []
    for i in range(n_x_vis):
        yv = (y0 + cov) + i * (B - 2 * cov) / max(1, n_x_vis - 1)
        gx_x.extend([x0 + cov, x1 - cov, None])
        gx_y.extend([yv, yv, None])
    gy_x, gy_y = [], []
    for j in range(n_y_vis):
        xv = (x0 + cov) + j * (L_draw - 2 * cov) / max(1, n_y_vis - 1)
        gy_x.extend([xv, xv, None])
        gy_y.extend([y0 + cov, y1 - cov, None])

    fig_plan.add_trace(go.Scatter(x=gx_x, y=gx_y, mode="lines", line=dict(color=p["main_bar"], width=1.8), name=f"Thép đáy X: {rx_lbl}", hoverinfo="skip"))
    fig_plan.add_trace(go.Scatter(x=gy_x, y=gy_y, mode="lines", line=dict(color=p["extra_bar"], width=1.8), name=f"Thép đáy Y: {ry_lbl}", hoverinfo="skip"))

    if ftype == "Móng băng":
        # Dầm móng băng chạy dọc tâm
        bw = 0.30
        p_shapes.append(dict(type="rect", x0=x0, y0=-bw / 2.0, x1=x1, y1=bw / 2.0, line=dict(color=p["conc_line"], width=1.5), fillcolor=p["conc_fill"]))
        p_shapes.append(dict(type="rect", x0=-cb_m / 2.0, y0=-ch_m / 2.0, x1=cb_m / 2.0, y1=ch_m / 2.0, line=dict(color=p["conc_line"], width=1.5), fillcolor=p["conc_line"]))
    elif ftype == "Móng cọc ép":
        n_p = max(1, int(fnd_rec.get("pile_count", 2) or 2))
        pd_m = max(0.20, float(fnd_rec.get("pile_section_mm", info.soil.pile_section_mm or 250)) / 1000.0)
        sp_m = pd_m * 3.0
        if n_p == 1:
            p_pts = [(0.0, 0.0)]
        elif n_p == 2:
            p_pts = [(-sp_m / 2.0, 0.0), (sp_m / 2.0, 0.0)]
        elif n_p == 3:
            hp = sp_m * math.sqrt(3.0) / 2.0
            p_pts = [(-sp_m / 2.0, -hp / 3.0), (sp_m / 2.0, -hp / 3.0), (0.0, 2.0 * hp / 3.0)]
        elif n_p == 4:
            p_pts = [(-sp_m / 2.0, -sp_m / 2.0), (sp_m / 2.0, -sp_m / 2.0), (-sp_m / 2.0, sp_m / 2.0), (sp_m / 2.0, sp_m / 2.0)]
        else:
            p_pts = [(-sp_m, -sp_m / 2.0), (0.0, -sp_m / 2.0), (sp_m, -sp_m / 2.0), (-sp_m, sp_m / 2.0), (0.0, sp_m / 2.0), (sp_m, sp_m / 2.0)][:n_p]
        for px, py in p_pts:
            p_shapes.append(dict(type="rect", x0=px - pd_m / 2.0, y0=py - pd_m / 2.0, x1=px + pd_m / 2.0, y1=py + pd_m / 2.0, line=dict(color=p["pile_line"], width=1.6), fillcolor=p["pile_fill"]))
        p_shapes.append(dict(type="rect", x0=-cb_m / 2.0, y0=-ch_m / 2.0, x1=cb_m / 2.0, y1=ch_m / 2.0, line=dict(color=p["conc_line"], width=1.4), fillcolor=p["conc_line"]))
    else:
        # Móng đơn: đường vát chóp + cổ cột
        for gx, gy, cx_k, cy_k in (
            (x0, y0, -cb_m / 2.0, -ch_m / 2.0),
            (x1, y0, cb_m / 2.0, -ch_m / 2.0),
            (x0, y1, -cb_m / 2.0, ch_m / 2.0),
            (x1, y1, cb_m / 2.0, ch_m / 2.0),
        ):
            p_shapes.append(dict(type="line", x0=gx, y0=gy, x1=cx_k, y1=cy_k, line=dict(color=p["dim"], width=1.0)))
        p_shapes.append(dict(type="rect", x0=-cb_m / 2.0, y0=-ch_m / 2.0, x1=cb_m / 2.0, y1=ch_m / 2.0, line=dict(color=p["conc_line"], width=1.4), fillcolor=p["conc_line"]))

    if ftype == "Móng cọc ép":
        ensure_pile_cap_cage_fields(fnd_rec)
        p_shapes.append(
            dict(
                type="rect",
                x0=x0 + 0.045,
                y0=y0 + 0.045,
                x1=x1 - 0.045,
                y1=y1 - 0.045,
                line=dict(color=p["stirrup"], width=2.0, dash="dash"),
            )
        )
        top_x_lbl = str(fnd_rec.get("top_rebar_x_label", "Ø10a200"))
        top_y_lbl = str(fnd_rec.get("top_rebar_y_label", "Ø10a200"))
        sh_lbl_p = str(fnd_rec.get("side_hoop_label", "2 lớp Ø10a200"))
        p_annots.append(
            dict(
                x=0.0,
                y=y1 + 0.16,
                text=f"<b>Rọ trên: {top_x_lbl} / {top_y_lbl}</b> • Đai hông: {sh_lbl_p}",
                showarrow=False,
                font=dict(size=9.5, color=p["stirrup"]),
                bgcolor=p["label_bg"],
                borderpad=2,
            )
        )

    # Đường kích thước CAD gạch chéo 45° cho L & B trên mặt bằng móng (mm)
    _append_cad_dim_h(p_shapes, p_annots, x0, x1, y0 - 0.22, y0 - 0.04, f"L = {int(round(L * 1000))} (① {rx_lbl})", p["main_bar"], tick=0.05, font_size=9.2)
    _append_cad_dim_v(p_shapes, p_annots, y0, y1, x1 + 0.22, x1 + 0.04, f"B = {int(round(B * 1000))} (② {ry_lbl})", p["extra_bar"], tick=0.05, font_size=9.2)

    fig_plan.update_layout(
        dragmode="pan",
        title=dict(text=f"Mặt bằng thép {fid} ({ftype} — Trục {ax_id})", font=dict(size=13, color=p["txt"])),
        shapes=p_shapes,
        annotations=p_annots,
        paper_bgcolor=p["bg"],
        plot_bgcolor=p["bg"],
        height=390,
        margin=dict(l=16, r=16, t=42, b=24),
        xaxis=dict(range=[x0 - 0.35, x1 + 0.85], showgrid=False, zeroline=False, showticklabels=False, scaleanchor="y", scaleratio=1),
        yaxis=dict(range=[y0 - 0.42, y1 + 0.35], showgrid=False, zeroline=False, showticklabels=False),
        legend=dict(orientation="h", yanchor="bottom", y=-0.12, xanchor="center", x=0.5, font=dict(size=9.5, color=p["txt"])),
    )

    # --- B. MẶT CẮT ĐỨNG THÉP MÓNG ---
    fig_sec = go.Figure()
    s_shapes: List[Dict[str, Any]] = []
    s_annots: List[Dict[str, Any]] = []

    W_sec = B if ftype == "Móng băng" else L
    sx0, sx1 = -W_sec / 2.0, W_sec / 2.0
    lean_h = 0.10
    neck_h = min(0.85, max(0.45, df - H))
    h_edge = max(0.22, H * 0.48) if ftype != "Móng cọc ép" else H
    cw_s = 0.30 if ftype == "Móng băng" else max(0.22, ch_m)

    # 1. Bê tông lót B7.5 dày 100mm
    s_shapes.append(dict(type="rect", x0=sx0 - 0.10, y0=-lean_h, x1=sx1 + 0.10, y1=0.0, line=dict(color=p["dim"], width=1.1), fillcolor=p["lean_fill"], layer="below"))

    # 2. Thân bê tông móng + cổ cột
    if ftype == "Móng cọc ép":
        s_shapes.append(dict(type="rect", x0=sx0, y0=0.0, x1=sx1, y1=H, line=dict(color=p["conc_line"], width=1.8), fillcolor=p["conc_fill"], layer="below"))
        # Vẽ 2 đầu cọc ngàm 100mm vào đài
        pd_m = max(0.20, float(fnd_rec.get("pile_section_mm", info.soil.pile_section_mm or 250)) / 1000.0)
        p_off = min(W_sec * 0.30, pd_m * 1.5)
        for px in (-p_off, p_off):
            s_shapes.append(dict(type="rect", x0=px - pd_m / 2.0, y0=-0.55, x1=px + pd_m / 2.0, y1=0.10, line=dict(color=p["pile_line"], width=1.6), fillcolor=p["pile_fill"]))
        s_annots.append(dict(x=p_off + pd_m * 0.6, y=-0.28, text=f"Cọc {int(pd_m*1000)}×{int(pd_m*1000)}<br>(ngàm 100mm)", showarrow=False, xanchor="left", font=dict(size=9, color=p["pile_line"])))
    else:
        # Móng đơn hoặc Móng băng tiết diện vát
        fig_sec.add_trace(
            go.Scatter(
                x=[sx0, sx1, sx1, cw_s / 2.0 + 0.05, -cw_s / 2.0 - 0.05, sx0, sx0],
                y=[0.0, 0.0, h_edge, H, H, h_edge, 0.0],
                fill="toself",
                fillcolor=p["conc_fill"],
                line=dict(color=p["conc_line"], width=1.8),
                showlegend=False,
                hoverinfo="skip",
            )
        )

    # Cổ cột phía trên móng (đồng bộ chiều cao cổ móng thật & đầu Giằng móng / Đà kiềng tại cốt ±0.000)
    real_neck_h = float(getattr(info.soil, "foundation_neck_height_m", 1.0) or 0.0)
    neck_h = min(1.15, max(0.45, real_neck_h if real_neck_h > 0.05 else max(0.45, df - H)))
    s_shapes.append(dict(type="rect", x0=-cw_s / 2.0, y0=H, x1=cw_s / 2.0, y1=H + neck_h, line=dict(color=p["conc_line"], width=1.6), fillcolor=p["conc_fill"], layer="below"))

    # Đầu Giằng móng (tại đỉnh đài móng) và/hoặc Đà kiềng (tại cốt ±0.000) theo cấu hình
    from models.project_model import get_tie_beam_role_meta

    tb_meta_f = get_tie_beam_role_meta(info)
    dk_b_f, dk_h_f = get_effective_tie_beam_dims(info)
    dk_cnt_f = int(getattr(info.soil, "tie_beam_rebar_count", 4) or 4)
    dk_d_f = int(getattr(info.soil, "tie_beam_rebar_diam_mm", 16) or 16)
    y_gl = H + neck_h

    if tb_meta_f["has_foundation_tie"]:
        gm_h_vis = min(H * 0.85, max(0.24, dk_h_f / 1000.0))
        y_gm_top = H
        y_gm_bot = max(0.06, H - gm_h_vis)
        for dx0, dx1 in ((sx0 - 0.22, sx0), (sx1, sx1 + 0.22)):
            s_shapes.append(
                dict(
                    type="rect",
                    x0=dx0,
                    y0=y_gm_bot,
                    x1=dx1,
                    y1=y_gm_top,
                    line=dict(color="#f97316", width=1.6),
                    fillcolor="rgba(249, 115, 22, 0.18)",
                    layer="below",
                )
            )
        fig_sec.add_trace(
            go.Scatter(
                x=[sx0 - 0.20, sx1 + 0.20, None, sx0 - 0.20, sx1 + 0.20],
                y=[y_gm_top - 0.04, y_gm_top - 0.04, None, y_gm_bot + 0.04, y_gm_bot + 0.04],
                mode="lines",
                line=dict(color="#f97316", width=2.4),
                name=f"Giằng móng {dk_b_f}×{dk_h_f} ({dk_cnt_f}Ø{dk_d_f})",
                hoverinfo="skip",
            )
        )
        _append_cad_level_mark(s_shapes, s_annots, sx0 - 0.20, y_gm_top, f"-{real_neck_h:.2f}m (GM)", "#f97316", size=0.07)

    if tb_meta_f["has_ground_tie"]:
        dk_h_vis = min(neck_h * 0.78, max(0.24, dk_h_f / 1000.0))
        y_dk_bot = y_gl - dk_h_vis
        for dx0, dx1 in ((sx0 - 0.12, -cw_s / 2.0), (cw_s / 2.0, sx1 + 0.12)):
            s_shapes.append(
                dict(
                    type="rect",
                    x0=dx0,
                    y0=y_dk_bot,
                    x1=dx1,
                    y1=y_gl,
                    line=dict(color=p["conc_line"], width=1.5),
                    fillcolor=p["conc_fill"],
                    layer="below",
                )
            )
        fig_sec.add_trace(
            go.Scatter(
                x=[sx0 - 0.10, sx1 + 0.10, None, sx0 - 0.10, sx1 + 0.10],
                y=[y_gl - 0.04, y_gl - 0.04, None, y_dk_bot + 0.04, y_dk_bot + 0.04],
                mode="lines",
                line=dict(color="#eab308", width=2.2),
                name=f"Đà kiềng {dk_b_f}×{dk_h_f} ({dk_cnt_f}Ø{dk_d_f})",
                hoverinfo="skip",
            )
        )
    _append_cad_level_mark(s_shapes, s_annots, sx0 - 0.15, y_gl, "±0.000 (T1)", p["txt"], size=0.075)
    _append_cad_level_mark(s_shapes, s_annots, sx0 - 0.15, 0.0, f"-{df:.2f0}" if False else f"-{df:.2f}m", p["dim"], size=0.07)
    _append_cad_dim_v(s_shapes, s_annots, 0.0, H, sx1 + 0.24, sx1 + 0.04, f"H={int(round(H * 1000))}", p["txt"], tick=0.045, font_size=9.0)
    _append_cad_dim_v(s_shapes, s_annots, H, H + neck_h, sx1 + 0.24, cw_s / 2.0 + 0.05, f"H_cổ={int(round((real_neck_h if real_neck_h > 0 else neck_h) * 1000))}", p["dim"], tick=0.045, font_size=8.8)

    # 3. Thép đáy vỉ móng (uốn mỏ U 2 đầu) & chấm thép phương vuông góc
    y_rb = 0.08 if ftype != "Móng cọc ép" else 0.12
    hook_u = min(0.22, h_edge - 0.08)
    fig_sec.add_trace(
        go.Scatter(
            x=[sx0 + 0.05, sx0 + 0.05, sx1 - 0.05, sx1 - 0.05],
            y=[y_rb + hook_u, y_rb, y_rb, y_rb + hook_u],
            mode="lines",
            line=dict(color=p["main_bar"], width=3.0),
            name=f"Thép đáy {rx_lbl}",
            hoverinfo="skip",
        )
    )
    n_dots = max(6, min(12, int(round(W_sec / 0.16))))
    dot_xs = [(sx0 + 0.10) + k * (W_sec - 0.20) / max(1, n_dots - 1) for k in range(n_dots)]
    fig_sec.add_trace(
        go.Scatter(
            x=dot_xs,
            y=[y_rb + 0.03] * len(dot_xs),
            mode="markers",
            marker=dict(size=6, color=p["extra_bar"]),
            name=f"Thép vuông góc {ry_lbl}",
            hoverinfo="skip",
        )
    )

    # 4. Thép chờ cổ cột bẻ mỏ L cắm xuống sát vỉ thép đáy + đai cổ cột
    col_bx = cw_s * 0.34
    fig_sec.add_trace(
        go.Scatter(
            x=[-col_bx - 0.22, -col_bx, -col_bx, None, col_bx + 0.22, col_bx, col_bx],
            y=[y_rb + 0.04, y_rb + 0.04, H + neck_h + 0.28, None, y_rb + 0.04, y_rb + 0.04, H + neck_h + 0.28],
            mode="lines",
            line=dict(color=p["stirrup"], width=2.8),
            name="Thép chờ cổ cột (nối 40d)",
            hoverinfo="skip",
        )
    )

    # Nếu là Móng cọc ép -> VẼ ĐẦY ĐỦ RỌ THÉP HỘP ĐÀI CỌC (Lưới trên úp ngược + Đai hông + Râu đầu cọc + Chân chó)
    if ftype == "Móng cọc ép":
        ensure_pile_cap_cage_fields(fnd_rec)
        top_x_lbl = str(fnd_rec.get("top_rebar_x_label", "Ø10a200"))
        top_y_lbl = str(fnd_rec.get("top_rebar_y_label", "Ø10a200"))
        sh_layers = max(1, int(fnd_rec.get("side_hoop_layers", 2) or 2))
        sh_d = int(fnd_rec.get("side_hoop_diam_mm", 10) or 10)
        pd_d = int(fnd_rec.get("pile_dowel_diam_mm", 16) or 16)
        ch_d = int(fnd_rec.get("chair_bar_diam_mm", 12) or 12)

        y_rt = H - 0.06
        hook_dn = min(H - y_rb - 0.05, max(0.24, H * 0.48))
        fig_sec.add_trace(
            go.Scatter(
                x=[sx0 + 0.065, sx0 + 0.065, sx1 - 0.065, sx1 - 0.065],
                y=[y_rt - hook_dn, y_rt, y_rt, y_rt - hook_dn],
                mode="lines",
                line=dict(color="#f59e0b", width=2.8),
                name=f"Rọ thép lớp trên ({top_x_lbl} / {top_y_lbl})",
                hoverinfo="skip",
            )
        )
        fig_sec.add_trace(
            go.Scatter(
                x=dot_xs,
                y=[y_rt - 0.03] * len(dot_xs),
                mode="markers",
                marker=dict(size=5.5, color="#f59e0b"),
                showlegend=False,
                hoverinfo="skip",
            )
        )
        hx_l, hy_l = [], []
        for li in range(1, sh_layers + 1):
            yh = y_rb + li * (y_rt - y_rb) / (sh_layers + 1)
            hx_l.extend([sx0 + 0.055, sx1 - 0.055, None])
            hy_l.extend([yh, yh, None])
        if hx_l:
            fig_sec.add_trace(
                go.Scatter(
                    x=hx_l,
                    y=hy_l,
                    mode="lines",
                    line=dict(color="#22c55e", width=1.8, dash="dash"),
                    name=f"Đai hông ({sh_layers} lớp Ø{sh_d})",
                    hoverinfo="skip",
                )
            )
        pd_m = max(0.20, float(fnd_rec.get("pile_section_mm", info.soil.pile_section_mm or 250)) / 1000.0)
        p_off = min(W_sec * 0.30, pd_m * 1.5)
        dw_x, dw_y = [], []
        for px in (-p_off, p_off):
            dw_x.extend([px - pd_m * 0.28, px - pd_m * 0.28, px - pd_m * 0.55, None])
            dw_y.extend([-0.22, 0.14, min(y_rt - 0.06, 0.46), None])
            dw_x.extend([px + pd_m * 0.28, px + pd_m * 0.28, px + pd_m * 0.55, None])
            dw_y.extend([-0.22, 0.14, min(y_rt - 0.06, 0.46), None])
        fig_sec.add_trace(
            go.Scatter(
                x=dw_x,
                y=dw_y,
                mode="lines",
                line=dict(color=p["pile_line"], width=2.4),
                name=f"Râu đầu cọc (4Ø{pd_d}/cọc)",
                hoverinfo="skip",
            )
        )
        ch_x, ch_y = [], []
        for cx_ch in (sx0 * 0.62, sx1 * 0.62):
            ch_x.extend([cx_ch - 0.09, cx_ch - 0.06, cx_ch + 0.06, cx_ch + 0.09, None])
            ch_y.extend([y_rb + 0.02, y_rt - 0.02, y_rt - 0.02, y_rb + 0.02, None])
        fig_sec.add_trace(
            go.Scatter(
                x=ch_x,
                y=ch_y,
                mode="lines",
                line=dict(color=p["dim"], width=1.6),
                name=f"Chân chó kê (Ø{ch_d})",
                hoverinfo="skip",
            )
        )
        s_annots.append(
            dict(
                x=sx0 + 0.10,
                y=H + 0.16,
                text=f"<b>Rọ trên: {top_x_lbl}/{top_y_lbl}</b> • Đai hông {sh_layers}Ø{sh_d}",
                showarrow=True,
                ax=0,
                ay=-18,
                arrowcolor="#f59e0b",
                xanchor="left",
                font=dict(size=9.2, color="#f59e0b"),
                bgcolor=p["label_bg"],
                borderpad=2,
            )
        )

    # Nếu là móng băng -> vẽ thêm thép dọc dầm móng trên/dưới
    if ftype == "Móng băng":
        fig_sec.add_trace(
            go.Scatter(
                x=[-col_bx, 0.0, col_bx],
                y=[H - 0.06, H - 0.06, H - 0.06],
                mode="markers",
                marker=dict(size=7, color=p["main_bar"]),
                name="Thép dọc trên dầm móng",
                hoverinfo="skip",
            )
        )

    s_annots.extend(
        [
            dict(x=0.0, y=H + neck_h + 0.36, text=f"<b>Thép chờ cổ cột</b> (cổ {cb_mm}×{ch_mm})", showarrow=False, font=dict(size=9.5, color=p["stirrup"])),
            dict(x=sx1 + 0.14, y=H * 0.5, text=f"<b>H = {H:.2f} m</b><br>Df = {df:.2f} m", showarrow=False, xanchor="left", font=dict(size=10, color=p["txt"])),
            dict(x=sx0 - 0.06, y=-0.05, text="BT lót 100", showarrow=False, xanchor="right", font=dict(size=8.8, color=p["dim"])),
            dict(x=0.0, y=-0.26 if ftype != "Móng cọc ép" else -0.66, text=f"<b>Đáy {rx_lbl} / {ry_lbl}</b> ({fnd_rec.get('rebar_source', '🤖 Mặc định')})", showarrow=False, font=dict(size=9.5, color=p["main_bar"])),
        ]
    )

    y_lo = -0.78 if ftype == "Móng cọc ép" else -0.40
    fig_sec.update_layout(
        dragmode="pan",
        title=dict(text=f"Mặt cắt đứng bố trí thép {fid} (H = {H:.2f} m)", font=dict(size=13, color=p["txt"])),
        shapes=s_shapes,
        annotations=s_annots,
        paper_bgcolor=p["bg"],
        plot_bgcolor=p["bg"],
        height=390,
        margin=dict(l=16, r=16, t=42, b=24),
        xaxis=dict(range=[sx0 - 0.55, sx1 + 0.72], showgrid=False, zeroline=False, showticklabels=False, scaleanchor="y", scaleratio=1),
        yaxis=dict(range=[y_lo, H + neck_h + 0.52], showgrid=False, zeroline=False, showticklabels=False),
        legend=dict(orientation="h", yanchor="bottom", y=-0.12, xanchor="center", x=0.5, font=dict(size=9.5, color=p["txt"])),
    )
    return fig_plan, fig_sec
