"""Vẽ triển khai mặt đứng cốt thép Dầm đơn nhịp, Dầm liên tục và Cột khung 2D."""

from typing import Any, Dict, List

import plotly.graph_objects as go

from core.design.rebar_user_check import parse_stirrup_label

from ui.components.rebar_drawings_common import _append_cad_dim_h, _append_cad_dim_v, _append_cad_level_mark, _palette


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
