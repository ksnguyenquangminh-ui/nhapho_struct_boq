"""Vẽ Mặt bằng & Mặt cắt chi tiết cốt thép Móng và Tầng hầm 2D."""

import math
from typing import Any, Dict, List, Tuple
import plotly.graph_objects as go
from core.design.foundation_design import ensure_pile_cap_cage_fields
from core.design.rebar_user_check import parse_mesh_label
from models.project_model import ProjectInfo, get_effective_tie_beam_dims
from ui.components.rebar_drawings_common import _append_cad_dim_h, _append_cad_dim_v, _append_cad_level_mark, _extract_col_neck, _palette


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


def plot_basement_rebar_plan_2d(
    info: ProjectInfo,
    bm_rec: Dict[str, Any],
    dark_bg: bool = False,
) -> go.Figure:
    """
    Vẽ Bản vẽ Mặt bằng Kết cấu & Bố trí Cốt thép Tầng hầm / Bán hầm chuẩn CAD TCVN:
    - Hệ lưới trục X–Y, vách chắn đất BTCT 4 biên dày thực tế, vị trí cột & cọc neo (nếu chọn).
    - Ký hiệu thép bản đáy chống thấm 2 lớp 2 phương (① phương X, ② phương Y), thép vách 4 biên,
      ram dốc xe xuống hầm (nếu bật), tuyến cắt A-A và chuỗi kích thước CAD (mm).
    """
    p = _palette(dark_bg)
    x_coords = list(info.grid.x_coords_m)
    y_coords = list(info.grid.y_coords_m)
    x_labels = list(info.grid.x_labels)
    y_labels = list(info.grid.y_labels)
    W = max(3.0, float(bm_rec.get("plan_W_m", x_coords[-1] if x_coords else 4.5)))
    L = max(4.0, float(bm_rec.get("plan_L_m", y_coords[-1] if y_coords else 16.0)))
    tw_mm = int(bm_rec.get("wall_thick_mm", 250) or 250)
    tb_mm = int(bm_rec.get("bottom_slab_mm", 300) or 300)
    tw_m = max(0.20, tw_mm / 1000.0)
    slab_lbl = str(bm_rec.get("slab_rebar_label", "Ø12a150 (2 lớp)"))
    w_out_lbl = str(bm_rec.get("wall_rebar_v_outer", "Ø12a150 (2 lớp)"))
    w_h_lbl = str(bm_rec.get("wall_rebar_h", "Ø10a180 (2 lớp)"))
    mode_lbl = str(bm_rec.get("mode_label", "Bán hầm / Tầng hầm"))

    fig = go.Figure()
    shapes: List[Dict[str, Any]] = []
    annots: List[Dict[str, Any]] = []
    span_ref = max(W, L, 4.0)
    pad = span_ref * 0.16

    wall_fill = "rgba(168,85,247,0.34)" if dark_bg else "rgba(126,34,206,0.22)"
    wall_line = "#C084FC" if dark_bg else "#7E22CE"
    shapes.append(dict(type="rect", x0=-tw_m, y0=-tw_m, x1=W + tw_m, y1=L + tw_m, line=dict(color=wall_line, width=2.2), fillcolor=wall_fill, layer="below"))
    shapes.append(dict(type="rect", x0=0.0, y0=0.0, x1=W, y1=L, line=dict(color=wall_line, width=1.4), fillcolor=p["conc_fill"], layer="below"))

    gx, gy = [], []
    for xv, xl in zip(x_coords, x_labels):
        gx.extend([xv, xv, None])
        gy.extend([-pad * 0.45, L + pad * 0.55, None])
        annots.append(dict(x=xv, y=L + pad * 0.68, text=f"<b>{xl}</b>", showarrow=False, font=dict(size=9.5, color=p["warn"]), bgcolor=p["label_bg"], bordercolor=p["warn"], borderwidth=1.0, borderpad=2))
    for yv, yl in zip(y_coords, y_labels):
        gx.extend([-pad * 0.55, W + pad * 0.45, None])
        gy.extend([yv, yv, None])
        annots.append(dict(x=-pad * 0.68, y=yv, text=f"<b>{yl}</b>", showarrow=False, font=dict(size=9.5, color=p["warn"]), bgcolor=p["label_bg"], bordercolor=p["warn"], borderwidth=1.0, borderpad=2))
    fig.add_trace(go.Scatter(x=gx, y=gy, mode="lines", line=dict(color="rgba(239,68,68,0.48)", width=1.0, dash="dashdot"), showlegend=False, hoverinfo="skip"))

    rx_x, rx_y = [], []
    ry_x, ry_y = [], []
    hk = min(0.28, span_ref * 0.025)
    for iy in range(len(y_coords) - 1):
        ym = 0.5 * (y_coords[iy] + y_coords[iy + 1])
        rx_x.extend([0.12 + hk, 0.12, W - 0.12, W - 0.12 - hk, None])
        rx_y.extend([ym + hk, ym, ym, ym + hk, None])
    for ix in range(len(x_coords) - 1):
        xm = 0.5 * (x_coords[ix] + x_coords[ix + 1])
        ry_x.extend([xm + hk, xm, xm, xm + hk, None])
        ry_y.extend([0.12 + hk, 0.12, L - 0.12, L - 0.12 - hk, None])

    fig.add_trace(go.Scatter(x=rx_x, y=rx_y, mode="lines", line=dict(color=p["main_bar"], width=2.2), name=f"① Thép bản đáy X — {slab_lbl}", hoverinfo="skip"))
    fig.add_trace(go.Scatter(x=ry_x, y=ry_y, mode="lines", line=dict(color=p["extra_bar"], width=2.0, dash="dash"), name=f"② Thép bản đáy Y — {slab_lbl}", hoverinfo="skip"))

    cx_pts, cy_pts = [], []
    for xv in x_coords:
        for yv in y_coords:
            shapes.append(dict(type="rect", x0=xv - 0.15, y0=yv - 0.18, x1=xv + 0.15, y1=yv + 0.18, line=dict(color=p["conc_line"], width=1.2), fillcolor=p["conc_line"]))
            cx_pts.append(xv)
            cy_pts.append(yv)
    fig.add_trace(go.Scatter(x=cx_pts, y=cy_pts, mode="markers", marker=dict(symbol="square", size=7, color=p["conc_line"]), name=f"Chân cột tầng hầm ({len(cx_pts)} trục)", hoverinfo="skip"))

    if str(bm_rec.get("anti_uplift_method", "")) == "coc_neo_chong_noi" and int(bm_rec.get("anchor_pile_count", 0) or 0) > 0:
        ax_p, ay_p = [], []
        for ix in range(len(x_coords) - 1):
            for iy in range(len(y_coords) - 1):
                ax_p.append(0.5 * (x_coords[ix] + x_coords[ix + 1]))
                ay_p.append(0.5 * (y_coords[iy] + y_coords[iy + 1]))
        fig.add_trace(go.Scatter(x=ax_p, y=ay_p, mode="markers", marker=dict(symbol="circle-open", size=12, line=dict(width=2.0, color=p["stirrup"])), name=f"Cọc neo chống nổi ({bm_rec['anchor_pile_count']} cọc)", hoverinfo="skip"))

    if bool(bm_rec.get("has_ramp", False)):
        rw = min(W * 0.65, max(1.8, float(bm_rec.get("ramp_width_m", 2.8) or 2.8)))
        rl = min(L * 0.42, max(2.2, float(bm_rec.get("ramp_length_m", 5.5) or 5.5)))
        shapes.append(dict(type="rect", x0=0.06, y0=0.06, x1=0.06 + rw, y1=0.06 + rl, line=dict(color=p["stirrup"], width=1.6, dash="dash"), fillcolor="rgba(34,197,94,0.12)"))
        annots.append(dict(x=0.06 + 0.5 * rw, y=0.06 + 0.5 * rl, text=f"<b>⬇ RAM DỐC</b><br>h={bm_rec.get('ramp_slab_mm', 180)}mm<br>{bm_rec.get('ramp_rebar_label', 'Ø12a150')}", showarrow=False, font=dict(size=8.4, color=p["stirrup"]), bgcolor=p["label_bg"], borderpad=2))

    y_cut = L * 0.52
    shapes.append(dict(type="line", x0=-tw_m - pad * 0.35, y0=y_cut, x1=W + tw_m + pad * 0.35, y1=y_cut, line=dict(color=p["warn"], width=1.8, dash="dashdot")))
    annots.extend([
        dict(x=-tw_m - pad * 0.42, y=y_cut, text="<b>A</b>", showarrow=False, font=dict(size=10.5, color=p["warn"])),
        dict(x=W + tw_m + pad * 0.42, y=y_cut, text="<b>A</b>", showarrow=False, font=dict(size=10.5, color=p["warn"])),
        dict(x=W * 0.50, y=L * 0.78, text=f"<b>Bản đáy dày {tb_mm}mm</b><br>①② {slab_lbl}", showarrow=False, font=dict(size=9.0, color=p["main_bar"]), bgcolor=p["label_bg"], borderpad=2.5),
        dict(x=W * 0.50, y=-tw_m - pad * 0.14, text=f"<b>Vách chắn 4 biên dày {tw_mm}mm:</b> Đứng {w_out_lbl} • Ngang {w_h_lbl}", showarrow=False, font=dict(size=8.6, color=wall_line), bgcolor=p["label_bg"], borderpad=2),
    ])

    _append_cad_dim_h(shapes, annots, 0.0, W, -tw_m - pad * 0.48, -tw_m - 0.05, f"W = {int(round(W*1000))} (Ngoài: {int(round((W+2*tw_m)*1000))})", p["txt"], tick=pad * 0.06, font_size=8.8)
    _append_cad_dim_v(shapes, annots, 0.0, L, W + tw_m + pad * 0.42, W + tw_m + 0.05, f"L = {int(round(L*1000))}", p["txt"], tick=pad * 0.06, font_size=8.8)

    fig.update_layout(
        dragmode="pan",
        title=dict(text=f"Mặt bằng Kết cấu & Thép {mode_lbl} (Vách {tw_mm}mm • Đáy {tb_mm}mm)", font=dict(size=12.5, color=p["txt"])),
        shapes=shapes,
        annotations=annots,
        paper_bgcolor=p["bg"],
        plot_bgcolor=p["bg"],
        height=460,
        margin=dict(l=14, r=14, t=42, b=36),
        xaxis=dict(range=[-tw_m - pad * 0.95, W + tw_m + pad * 0.85], showgrid=False, zeroline=False, showticklabels=False, scaleanchor="y", scaleratio=1),
        yaxis=dict(range=[-tw_m - pad * 0.85, L + tw_m + pad * 0.95], showgrid=False, zeroline=False, showticklabels=False),
        legend=dict(orientation="h", yanchor="bottom", y=-0.14, xanchor="center", x=0.5, font=dict(size=9.0, color=p["txt"])),
    )
    return fig


def plot_basement_section_2d(
    info: ProjectInfo,
    bm_rec: Dict[str, Any],
    dark_bg: bool = False,
) -> go.Figure:
    """
    Vẽ Mặt cắt đứng A-A chi tiết Kết cấu & Cốt thép Tầng hầm / Bán hầm chuẩn CAD TCVN:
    - Hai vách chắn đất BTCT, bản đáy chống thấm, bê tông lót 100mm, sàn tầng trệt (±0.00) giằng đỉnh vách.
    - Đường mặt đất tự nhiên, Mực nước ngầm (MNN) & Biểu đồ áp lực đất + nước ngầm 2 vùng bên ngoài vách.
    - Chi tiết 2 lớp thép đứng vách, thép ngang 2 lớp, thép bản đáy 2 lớp, PVC Waterstop & cọc neo (nếu có).
    """
    p = _palette(dark_bg)
    W_real = max(3.0, float(bm_rec.get("plan_W_m", 4.5) or 4.5))
    W_vis = min(W_real, 5.2)
    ch = max(1.8, float(bm_rec.get("clear_height_m", 2.4) or 2.4))
    above = max(0.0, float(bm_rec.get("above_ground_m", 0.0) or 0.0))
    tw_mm = int(bm_rec.get("wall_thick_mm", 250) or 250)
    tb_mm = int(bm_rec.get("bottom_slab_mm", 300) or 300)
    tw = max(0.20, tw_mm / 1000.0)
    tb = max(0.25, tb_mm / 1000.0)
    lean_h = 0.10
    top_slab_h = max(0.12, float(info.preliminary.slab_h_mm or 120) / 1000.0)
    zw = max(0.0, float(bm_rec.get("water_table_depth_m", 2.0) or 2.0))

    z_flr = -ch
    z_bot = z_flr - tb
    z_lean = z_bot - lean_h
    z_gnd = -above if str(bm_rec.get("mode", "ban_ham")) == "ban_ham" else 0.0
    z_mnn = z_gnd - zw

    w_out_lbl = str(bm_rec.get("wall_rebar_v_outer", "Ø12a150 (2 lớp)"))
    w_in_lbl = str(bm_rec.get("wall_rebar_v_inner", "Ø12a150 (2 lớp)"))
    w_h_lbl = str(bm_rec.get("wall_rebar_h", "Ø10a180 (2 lớp)"))
    slab_lbl = str(bm_rec.get("slab_rebar_label", "Ø12a150 (2 lớp)"))

    fig = go.Figure()
    shapes: List[Dict[str, Any]] = []
    annots: List[Dict[str, Any]] = []

    shapes.append(dict(type="rect", x0=-tw - 0.12, y0=z_lean, x1=W_vis + tw + 0.12, y1=z_bot, line=dict(color=p["dim"], width=1.0), fillcolor=p["lean_fill"], layer="below"))
    shapes.append(dict(type="rect", x0=-tw, y0=z_bot, x1=W_vis + tw, y1=z_flr, line=dict(color=p["conc_line"], width=1.8), fillcolor=p["conc_fill"], layer="below"))
    shapes.append(dict(type="rect", x0=-tw, y0=z_flr, x1=0.0, y1=0.0, line=dict(color=p["conc_line"], width=1.8), fillcolor=p["conc_fill"], layer="below"))
    shapes.append(dict(type="rect", x0=W_vis, y0=z_flr, x1=W_vis + tw, y1=0.0, line=dict(color=p["conc_line"], width=1.8), fillcolor=p["conc_fill"], layer="below"))
    shapes.append(dict(type="rect", x0=-tw, y0=-top_slab_h, x1=W_vis + tw, y1=0.0, line=dict(color=p["conc_line"], width=1.5), fillcolor=p["conc_fill"], layer="below"))

    gnd_c = "#F59E0B" if dark_bg else "#B45309"
    mnn_c = "#38BDF8" if dark_bg else "#0284C7"
    shapes.append(dict(type="line", x0=-tw - 1.35, y0=z_gnd, x1=-tw, y1=z_gnd, line=dict(color=gnd_c, width=2.0)))
    shapes.append(dict(type="line", x0=W_vis + tw, y0=z_gnd, x1=W_vis + tw + 0.95, y1=z_gnd, line=dict(color=gnd_c, width=2.0)))
    if z_mnn >= z_lean - 0.8:
        z_mnn_vis = max(z_mnn, z_lean - 0.5)
        shapes.append(dict(type="line", x0=-tw - 1.35, y0=z_mnn_vis, x1=-tw, y1=z_mnn_vis, line=dict(color=mnn_c, width=1.5, dash="dash")))
        shapes.append(dict(type="line", x0=W_vis + tw, y0=z_mnn_vis, x1=W_vis + tw + 0.95, y1=z_mnn_vis, line=dict(color=mnn_c, width=1.5, dash="dash")))
        annots.append(dict(x=W_vis + tw + 0.48, y=z_mnn_vis + 0.12, text=f"<b>▽ MNN ({z_mnn:.2f}m)</b>", showarrow=False, font=dict(size=8.4, color=mnn_c)))

    p_max_d = max(1.0, float(bm_rec.get("p_wall_des_max_kPa", 30.0) or 30.0))
    p_q_d = float(bm_rec.get("wall_p_surcharge_des_kPa", 5.0) or 5.0)
    scale_p = 1.05 / p_max_d
    bx_p = [-tw, -tw - p_q_d * scale_p]
    by_p = [z_gnd, z_gnd]
    if z_gnd > z_mnn > z_flr:
        h_dry_v = z_gnd - z_mnn
        p_at_mnn = p_q_d + 1.15 * float(bm_rec.get("Ke_used", 0.45)) * float(bm_rec.get("soil_gamma_kN_m3", 18.5)) * h_dry_v
        bx_p.append(-tw - p_at_mnn * scale_p)
        by_p.append(z_mnn)
    bx_p.extend([-tw - p_max_d * scale_p, -tw, -tw])
    by_p.extend([z_flr, z_flr, z_gnd])
    fig.add_trace(
        go.Scatter(
            x=bx_p, y=by_p, fill="toself",
            fillcolor="rgba(245,158,11,0.20)",
            line=dict(color=gnd_c, width=1.4),
            name=f"Áp lực ngang p_max,tt = {p_max_d:.1f} kPa",
            hoverinfo="skip",
        )
    )

    c_out = 0.045
    c_in = 0.035
    w1_x = [
        -tw + c_out, -tw + c_out, 0.35, None,
        W_vis + tw - c_out, W_vis + tw - c_out, W_vis - 0.35, None,
    ]
    w1_y = [
        -c_in, z_bot + c_out, z_bot + c_out, None,
        -c_in, z_bot + c_out, z_bot + c_out, None,
    ]
    fig.add_trace(go.Scatter(x=w1_x, y=w1_y, mode="lines", line=dict(color=p["main_bar"], width=2.8), name=f"① Thép đứng mặt ngoài ({w_out_lbl})", hoverinfo="skip"))

    w2_x = [
        -c_in, -c_in, 0.25, None,
        W_vis + c_in, W_vis + c_in, W_vis - 0.25, None,
    ]
    w2_y = [
        -c_in, z_bot + c_out + 0.03, z_bot + c_out + 0.03, None,
        -c_in, z_bot + c_out + 0.03, z_bot + c_out + 0.03, None,
    ]
    fig.add_trace(go.Scatter(x=w2_x, y=w2_y, mode="lines", line=dict(color=p["extra_bar"], width=2.5), name=f"② Thép đứng mặt trong ({w_in_lbl})", hoverinfo="skip"))

    sb_x = [
        -tw + c_out + 0.02, -tw + c_out + 0.02, W_vis + tw - c_out - 0.02, W_vis + tw - c_out - 0.02, None,
        -tw + c_out + 0.02, -tw + c_out + 0.02, W_vis + tw - c_out - 0.02, W_vis + tw - c_out - 0.02, None,
    ]
    sb_y = [
        z_flr - c_in - 0.14, z_flr - c_in, z_flr - c_in, z_flr - c_in - 0.14, None,
        z_bot + c_out + 0.14, z_bot + c_out + 0.015, z_bot + c_out + 0.015, z_bot + c_out + 0.14, None,
    ]
    fig.add_trace(go.Scatter(x=sb_x, y=sb_y, mode="lines", line=dict(color="#38BDF8" if dark_bg else "#0369A1", width=2.6), name=f"④ Thép bản đáy 2 lớp ({slab_lbl})", hoverinfo="skip"))

    h_pts_x, h_pts_y = [], []
    for k in range(1, 8):
        zv = z_flr + k * (ch - top_slab_h) / 8.0
        h_pts_x.extend([-tw + c_out + 0.02, -c_in - 0.02, W_vis + c_in + 0.02, W_vis + tw - c_out - 0.02])
        h_pts_y.extend([zv, zv, zv, zv])
    fig.add_trace(go.Scatter(x=h_pts_x, y=h_pts_y, mode="markers", marker=dict(size=5.0, color=p["stirrup"]), name=f"③ Thép ngang vách ({w_h_lbl})", hoverinfo="skip"))

    z_joint = z_flr + 0.30
    ws_x = [-0.5 * tw, -0.5 * tw, None, W_vis + 0.5 * tw, W_vis + 0.5 * tw, None]
    ws_y = [z_joint - 0.10, z_joint + 0.10, None, z_joint - 0.10, z_joint + 0.10, None]
    fig.add_trace(go.Scatter(x=ws_x, y=ws_y, mode="lines", line=dict(color=p["warn"], width=4.0), name="Băng cản nước PVC Waterstop (mạch ngừng +300mm)", hoverinfo="skip"))

    if str(bm_rec.get("anti_uplift_method", "")) == "coc_neo_chong_noi" and int(bm_rec.get("anchor_pile_count", 0) or 0) > 0:
        for px in (W_vis * 0.28, W_vis * 0.72):
            shapes.append(dict(type="rect", x0=px - 0.14, y0=z_lean - 0.65, x1=px + 0.14, y1=z_bot + 0.10, line=dict(color=p["pile_line"], width=1.6), fillcolor=p["pile_fill"]))
        annots.append(dict(x=W_vis * 0.50, y=z_lean - 0.42, text=f"<b>Cọc neo chống nổi ({bm_rec['anchor_pile_count']} cọc)</b>", showarrow=False, font=dict(size=8.6, color=p["pile_line"]), bgcolor=p["label_bg"], borderpad=2))

    annots.extend([
        dict(x=-tw - 0.62, y=0.5 * (z_gnd + z_flr), text=f"<b>Áp lực đất+nước</b><br>p_max={p_max_d:.1f} kPa", showarrow=False, font=dict(size=8.4, color=gnd_c), bgcolor=p["label_bg"], borderpad=2),
        dict(x=W_vis * 0.50, y=-top_slab_h - 0.16, text=f"<b>Sàn Tầng 1 giằng đỉnh vách (R_đỉnh = {bm_rec.get('wall_R_top_des_kN_m', 0)} kN/m)</b>", showarrow=False, font=dict(size=8.6, color=p["txt"]), bgcolor=p["label_bg"], borderpad=2),
        dict(x=W_vis * 0.50, y=z_flr + 0.35, text="<b>PVC Waterstop O200</b> (mạch ngừng chân vách +300mm)", showarrow=True, ax=0, ay=-26, arrowcolor=p["warn"], font=dict(size=8.4, color=p["warn"]), bgcolor=p["label_bg"], borderpad=2),
        dict(x=W_vis * 0.50, y=z_bot - 0.24, text=f"<b>④ Bản đáy dày {tb_mm}mm: {slab_lbl}</b> • BT lót B7.5 dày 100mm", showarrow=False, font=dict(size=8.8, color=p["txt"]), bgcolor=p["label_bg"], borderpad=2),
    ])

    _append_cad_level_mark(shapes, annots, W_vis * 0.18, 0.0, "±0.000", p["dim"], size=0.09)
    _append_cad_level_mark(shapes, annots, W_vis * 0.18, z_flr, f"{z_flr:.3f}", p["dim"], size=0.09)
    _append_cad_level_mark(shapes, annots, W_vis * 0.82, z_bot, f"{z_bot:.3f}", p["dim"], size=0.09)
    if abs(z_gnd) > 0.05:
        _append_cad_level_mark(shapes, annots, W_vis + tw + 0.38, z_gnd, f"MĐTN {z_gnd:.2f}", gnd_c, size=0.085)

    _append_cad_dim_v(shapes, annots, z_flr, 0.0, W_vis + tw + 0.58, W_vis + tw + 0.06, f"H_th = {int(round(ch*1000))}", p["txt"], tick=0.06, font_size=8.6)
    _append_cad_dim_v(shapes, annots, z_bot, z_flr, W_vis + tw + 0.58, W_vis + tw + 0.06, f"t_b = {tb_mm}", p["dim"], tick=0.06, font_size=8.4)
    _append_cad_dim_h(shapes, annots, -tw, W_vis + tw, 0.32, 0.05, f"W_thực = {int(round(W_real*1000))} (Vách {tw_mm}mm)", p["txt"], tick=0.06, font_size=8.8)

    y_min_v = (z_lean - 0.82) if (str(bm_rec.get("anti_uplift_method", "")) == "coc_neo_chong_noi") else (z_lean - 0.45)
    fig.update_layout(
        dragmode="pan",
        title=dict(
            text=f"Mặt cắt đứng A-A: Chi tiết Cốt thép {bm_rec.get('mode_label', 'Tầng hầm')} (a_crc ≤ 0.20mm • W8)",
            font=dict(size=12.5, color=p["txt"]),
        ),
        shapes=shapes,
        annotations=annots,
        paper_bgcolor=p["bg"],
        plot_bgcolor=p["bg"],
        height=460,
        margin=dict(l=14, r=14, t=42, b=36),
        xaxis=dict(range=[-tw - 1.48, W_vis + tw + 1.15], showgrid=False, zeroline=False, showticklabels=False, scaleanchor="y", scaleratio=1),
        yaxis=dict(range=[y_min_v, 0.62], showgrid=False, zeroline=False, showticklabels=False),
        legend=dict(orientation="h", yanchor="bottom", y=-0.16, xanchor="center", x=0.5, font=dict(size=8.8, color=p["txt"])),
    )
    return fig



def plot_foundation_plan_2d(
    info: ProjectInfo,
    results: Any,
    dark_bg: bool = False,
) -> go.Figure:
    """Vẽ Mặt bằng Móng – Giằng móng – Đà kiềng 2D (Bước 4) dùng chung SSOT plan_detailing_specs với DXF mbt1.pdf."""
    from core.cad.plan_detailing_specs import build_foundation_plan_spec

    p = _palette(dark_bg)
    spec = build_foundation_plan_spec(info, results)
    w_m = (spec.x_coords_mm[-1] / 1000.0) if spec.x_coords_mm else 4.0
    l_m = (spec.y_coords_mm[-1] / 1000.0) if spec.y_coords_mm else 12.0

    fig = go.Figure()
    shapes: List[Dict[str, Any]] = []
    annots: List[Dict[str, Any]] = []

    for xc_mm, xl in zip(spec.x_coords_mm, spec.x_labels):
        xc = xc_mm / 1000.0
        shapes.append(dict(type="line", x0=xc, y0=-0.7, x1=xc, y1=l_m + 0.7, line=dict(color=p["grid"], width=1.0, dash="dashdot"), layer="below"))
        annots.append(dict(x=xc, y=l_m + 0.95, text=f"<b>{xl}</b>", showarrow=False, font=dict(size=9.5, color=p["txt"]), bgcolor=p["label_bg"], bordercolor=p["conc_line"], borderwidth=0.8, borderpad=2))
    for yc_mm, yl in zip(spec.y_coords_mm, spec.y_labels):
        yc = yc_mm / 1000.0
        shapes.append(dict(type="line", x0=-0.7, y0=yc, x1=w_m + 0.7, y1=yc, line=dict(color=p["grid"], width=1.0, dash="dashdot"), layer="below"))
        annots.append(dict(x=-0.95, y=yc, text=f"<b>{yl}</b>", showarrow=False, font=dict(size=9.5, color=p["txt"]), bgcolor=p["label_bg"], bordercolor=p["conc_line"], borderwidth=0.8, borderpad=2))

    # Giằng móng & Đà kiềng
    for tb in spec.tie_beams:
        col_tb = "#f97316" if tb.role == "GM" else p["extra_bar"]
        shapes.append(dict(type="rect", x0=tb.x0_mm / 1000.0, y0=tb.y0_mm / 1000.0, x1=tb.x1_mm / 1000.0, y1=tb.y1_mm / 1000.0, line=dict(color=col_tb, width=1.4), fillcolor="rgba(56,189,248,0.12)", layer="below"))

    # Đài móng, cọc & cột tô đặc
    pile_x: List[float] = []
    pile_y: List[float] = []
    for inst in spec.instances:
        shapes.append(dict(type="rect", x0=inst.x0_mm / 1000.0, y0=inst.y0_mm / 1000.0, x1=inst.x1_mm / 1000.0, y1=inst.y1_mm / 1000.0, line=dict(color=p["conc_line"], width=1.8), fillcolor=p["conc_fill"]))
        shapes.append(dict(type="rect", x0=inst.col_x0_mm / 1000.0, y0=inst.col_y0_mm / 1000.0, x1=inst.col_x1_mm / 1000.0, y1=inst.col_y1_mm / 1000.0, line=dict(color=p["conc_line"], width=1.0), fillcolor=p["conc_line"]))
        for (px_m, py_m) in inst.pile_centers_mm:
            pile_x.append(px_m / 1000.0)
            pile_y.append(py_m / 1000.0)
        annots.append(dict(x=inst.cx_mm / 1000.0, y=inst.y1_mm / 1000.0 + 0.16, text=f"<b>{inst.type_code}</b> ({inst.B_mm}×{inst.L_mm})", showarrow=False, font=dict(size=8.4, color=p["txt"]), bgcolor=p["label_bg"], borderpad=1.2))

    if pile_x:
        fig.add_trace(go.Scatter(x=pile_x, y=pile_y, mode="markers", marker=dict(symbol="square-open", size=9, line=dict(width=1.8, color=p["pile_line"])), name="Cọc BTCT (tâm chữ thập)", hoverinfo="skip"))

    _append_cad_dim_h(shapes, annots, 0.0, w_m, -0.58, -0.10, f"W = {int(round(w_m * 1000))}", p["txt"], tick=0.07, font_size=9.2)
    _append_cad_dim_v(shapes, annots, 0.0, l_m, w_m + 0.58, w_m + 0.10, f"L = {int(round(l_m * 1000))}", p["txt"], tick=0.07, font_size=9.2)

    fig.update_layout(
        dragmode="pan",
        title=dict(text=f"Mặt bằng Bố trí Móng – Giằng móng – Đà kiềng (BT {spec.concrete_grade}) — Đồng bộ SSOT & DXF", font=dict(size=13.0, color=p["txt"])),
        shapes=shapes,
        annotations=annots,
        paper_bgcolor=p["bg"],
        plot_bgcolor=p["bg"],
        height=520,
        margin=dict(l=16, r=16, t=44, b=28),
        xaxis=dict(range=[-1.45, w_m + 1.35], showgrid=False, zeroline=False, showticklabels=False, scaleanchor="y", scaleratio=1),
        yaxis=dict(range=[-1.05, l_m + 1.35], showgrid=False, zeroline=False, showticklabels=False),
        legend=dict(orientation="h", yanchor="bottom", y=-0.10, xanchor="center", x=0.5, font=dict(size=9.5, color=p["txt"])),
    )
    return fig
