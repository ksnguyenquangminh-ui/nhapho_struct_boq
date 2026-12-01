"""Vẽ mặt cắt ngang bố trí cốt thép Dầm & Cột chuẩn CAD."""

from typing import List, Tuple
import numpy as np
import plotly.graph_objects as go
from config.boq_norms import MIN_CONCRETE_COVER_MM

from utils.plotting_common import _add_sec_cad_dim_h, _add_sec_cad_dim_v, apply_high_contrast_theme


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
