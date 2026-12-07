"""Đồ họa Plotly tương tác cho Nhà phố Khung thép nhiều tầng + Sàn Deck (Mặt đứng, Mặt bằng dầm & Biểu đồ Gió)."""

from __future__ import annotations

from typing import Any, Dict

import plotly.graph_objects as go

from models.steel_townhouse_model import SteelTownhouseConfig
from ui.components.steel_zamil_plots import _theme_colors


def plot_steel_townhouse_elevation(cfg: SteelTownhouseConfig, geom: Dict[str, Any]) -> go.Figure:
    """Vẽ mặt đứng khung ngang phương X (cột thép H, dầm chính I, sàn Deck các tầng & chân cột)."""
    c = _theme_colors()
    fig = go.Figure()

    x_coords = geom["x_coords_m"]
    stories = geom["stories"]
    H = geom["total_height_m"]
    W = geom["width_x_m"]
    slab_h_m = geom["slab_total_h_mm"] / 1000.0

    # Cột thép các trục X
    for idx, x in enumerate(x_coords):
        fig.add_trace(
            go.Scatter(
                x=[x, x],
                y=[0.0, H],
                mode="lines",
                line=dict(color=c["steel_line"], width=5.5),
                showlegend=False,
                hovertext=f"Trục {chr(65 + idx)}: Cột {cfg.col_profile} (H={H:.2f} m)",
                hoverinfo="text",
            )
        )
        # Chân cột
        if cfg.base_support == "Ngàm":
            fig.add_trace(go.Scatter(x=[x - 0.35, x + 0.35], y=[-0.05, -0.05], mode="lines", line=dict(color=c["dim"], width=6), showlegend=False, hoverinfo="skip"))
        else:
            fig.add_trace(go.Scatter(x=[x - 0.28, x + 0.28, x, x - 0.28], y=[-0.35, -0.35, 0.0, -0.35], mode="lines", fill="toself", fillcolor=c["dim"], line=dict(color=c["dim"], width=1.5), showlegend=False, hoverinfo="skip"))
        fig.add_annotation(x=x, y=-0.85, text=f"Trục {chr(65 + idx)}", showarrow=False, font=dict(size=11, color=c["text"]))

    # Dầm chính & dải sàn Deck từng tầng
    for s in stories:
        zt = s["z_top_m"]
        # Dải sàn Deck phía trên dầm
        fig.add_trace(
            go.Scatter(
                x=[0.0, W, W, 0.0, 0.0],
                y=[zt, zt, zt + slab_h_m, zt + slab_h_m, zt],
                mode="lines",
                fill="toself",
                fillcolor=c["steel_fill"],
                line=dict(color=c["brace"], width=1.4),
                showlegend=False,
                hovertext=f"{s['name']}: Sàn Deck h={geom['slab_total_h_mm']}mm ({cfg.concrete_grade})",
                hoverinfo="text",
            )
        )
        # Dầm chính phương X
        fig.add_trace(
            go.Scatter(
                x=[0.0, W],
                y=[zt - 0.08, zt - 0.08],
                mode="lines",
                line=dict(color=c["steel_line"], width=4.0),
                showlegend=False,
                hovertext=f"{s['name']}: Dầm chính {cfg.main_beam_profile}",
                hoverinfo="text",
            )
        )
        fig.add_annotation(x=W + 0.55, y=zt, text=f"+{zt:.2f} m ({s['name']})", showarrow=False, xanchor="left", font=dict(size=10.5, color=c["dim"]))

    fig.add_hline(y=0.0, line_dash="dot", line_color=c["axis"], line_width=1.2)
    fig.update_layout(
        title=dict(text=f"Mặt đứng Khung thép Nhà phố — {geom['num_stories']} tầng (H={H:.2f} m, Chân cột: {cfg.base_support})", font=dict(size=13.5, color=c["text"])),
        paper_bgcolor=c["paper_bg"],
        plot_bgcolor=c["plot_bg"],
        font=dict(color=c["text"]),
        height=430,
        margin=dict(l=40, r=110, t=46, b=36),
        xaxis=dict(title="Mặt tiền X (m)", gridcolor=c["grid"], range=[-1.2, W + 2.6], zeroline=False),
        yaxis=dict(title="Cao độ Z (m)", gridcolor=c["grid"], range=[-1.3, H + 1.2], scaleanchor="x", scaleratio=1.0, zeroline=False),
    )
    return fig


def plot_steel_townhouse_plan(cfg: SteelTownhouseConfig, geom: Dict[str, Any]) -> go.Figure:
    """Vẽ mặt bằng hệ dầm thép & hướng sóng sàn Deck điển hình (đặt chiều sâu Y nằm ngang để xem rõ)."""
    c = _theme_colors()
    fig = go.Figure()

    xs = geom["x_coords_m"]
    ys = geom["y_coords_m"]
    W = geom["width_x_m"]
    L = geom["total_length_y_m"]
    bal = geom["balcony_front_m"]
    sb_cnt = geom["sec_beam_count_per_bay"]

    # Vùng ban công mặt tiền (phía Y < 0)
    if bal > 0.05:
        fig.add_trace(
            go.Scatter(
                x=[-bal, 0.0, 0.0, -bal, -bal],
                y=[0.0, 0.0, W, W, 0.0],
                mode="lines",
                fill="toself",
                fillcolor=c["steel_fill"],
                line=dict(color=c["crane"], width=1.8, dash="dash"),
                showlegend=False,
                hovertext=f"Ban công công-xôn mặt tiền vươn {bal:.2f} m",
                hoverinfo="text",
            )
        )

    # Dầm dọc Y
    for idx, x in enumerate(xs):
        fig.add_trace(
            go.Scatter(
                x=[0.0, L],
                y=[x, x],
                mode="lines",
                line=dict(color=c["steel_line"], width=2.4),
                showlegend=False,
                hovertext=f"Dầm dọc {cfg.tie_beam_profile} (Trục {chr(65 + idx)})",
                hoverinfo="text",
            )
        )
        fig.add_annotation(x=-bal - 0.7, y=x, text=chr(65 + idx), showarrow=False, font=dict(size=11, color=c["text"]))

    # Dầm chính X & Dầm phụ Deck
    for j, y in enumerate(ys):
        fig.add_trace(
            go.Scatter(
                x=[y, y],
                y=[0.0, W],
                mode="lines",
                line=dict(color=c["steel_line"], width=3.2),
                showlegend=False,
                hovertext=f"Dầm chính {cfg.main_beam_profile} (Trục {j + 1})",
                hoverinfo="text",
            )
        )
        fig.add_annotation(x=y, y=-0.65, text=str(j + 1), showarrow=False, font=dict(size=11, color=c["text"]))

        # Dầm phụ chia nhịp sàn Deck trong gian j -> j+1
        if j < len(ys) - 1 and sb_cnt > 0:
            step = (ys[j + 1] - y) / (sb_cnt + 1)
            for k in range(1, sb_cnt + 1):
                yk = y + k * step
                fig.add_trace(
                    go.Scatter(
                        x=[yk, yk],
                        y=[0.0, W],
                        mode="lines",
                        line=dict(color=c["brace"], width=1.8, dash="dot"),
                        showlegend=False,
                        hovertext=f"Dầm phụ Deck {cfg.sec_beam_profile} (Nhịp Deck Ld={geom['deck_span_m']:.2f} m)",
                        hoverinfo="text",
                    )
                )

    # Nút cột thép H/SHS
    col_y = [y for y in ys for _ in xs]
    col_x = [x for _ in ys for x in xs]
    fig.add_trace(
        go.Scatter(
            x=col_y,
            y=col_x,
            mode="markers",
            marker=dict(size=10, symbol="square", color=c["wind"]),
            showlegend=False,
            hovertext=f"Cột thép {cfg.col_profile}",
            hoverinfo="text",
        )
    )

    # Mũi tên chỉ hướng sóng sàn Deck (chạy dọc Y vuông góc dầm chính & dầm phụ)
    if len(ys) >= 2:
        ym = 0.5 * (ys[0] + ys[1])
        fig.add_annotation(
            x=ym + 0.9, y=0.5 * W, ax=ym - 0.9, ay=0.5 * W,
            xref="x", yref="y", axref="x", ayref="y",
            showarrow=True, arrowhead=2, arrowwidth=2, arrowcolor=c["dim"],
        )
        fig.add_annotation(x=ym, y=0.5 * W + 0.45, text=f"Hướng sóng Deck (Ld={geom['deck_span_m']:.2f} m)", showarrow=False, font=dict(size=10.5, color=c["dim"]))

    fig.update_layout(
        title=dict(text=f"Mặt bằng Hệ dầm Sàn Deck điển hình ({L:.1f} × {W:.1f} m • {geom['n_cols_plan']} cột {cfg.col_profile})", font=dict(size=13, color=c["text"])),
        paper_bgcolor=c["paper_bg"],
        plot_bgcolor=c["plot_bg"],
        font=dict(color=c["text"]),
        height=310,
        margin=dict(l=38, r=20, t=44, b=36),
        xaxis=dict(title="Chiều sâu nhà Y (m)", gridcolor=c["grid"], range=[-bal - 1.5, L + 1.2], zeroline=False),
        yaxis=dict(title="Mặt tiền X (m)", gridcolor=c["grid"], range=[-1.2, W + 1.2], scaleanchor="x", scaleratio=1.0, zeroline=False),
    )
    return fig


def plot_steel_townhouse_wind_profile(loads: Dict[str, Any]) -> go.Figure:
    """Biểu đồ lực gió tính toán từng tầng theo 2 phương X (mặt hông) và Y (mặt tiền) — TCVN 2737:2023."""
    c = _theme_colors()
    rows = loads["story_wind_rows"]
    names = [r["story_name"] for r in rows]
    fx = [r["Fx_total_d_kN"] for r in rows]
    fy = [r["Fy_total_d_kN"] for r in rows]

    fig = go.Figure()
    fig.add_trace(go.Bar(y=names, x=fx, name="Gió phương X (thổi mặt hông)", orientation="h", marker_color=c["wind"]))
    fig.add_trace(go.Bar(y=names, x=fy, name="Gió phương Y (thổi mặt tiền)", orientation="h", marker_color=c["dead"]))

    fig.update_layout(
        title=dict(
            text=f"Phân bố Lực gió Tính toán (ULS) từng tầng — ΣVx={loads['wind_meta']['base_shear_x_d_kN']:.1f} kN | ΣVy={loads['wind_meta']['base_shear_y_d_kN']:.1f} kN",
            font=dict(size=13.5, color=c["text"]),
        ),
        barmode="group",
        paper_bgcolor=c["paper_bg"],
        plot_bgcolor=c["plot_bg"],
        font=dict(color=c["text"]),
        height=340,
        margin=dict(l=60, r=25, t=48, b=36),
        xaxis=dict(title="Tổng lực gió tầng ULS (kN)", gridcolor=c["grid"]),
        yaxis=dict(title="Tầng", gridcolor=c["grid"]),
        legend=dict(orientation="h", yanchor="bottom", y=1.01, xanchor="right", x=1.0),
    )
    return fig


def plot_steel_townhouse_fem_diagram(
    fem: Dict[str, Any],
    direction: str,
    combo_code: str,
    diagram_type: str = "M",
    show_values: bool = True,
) -> go.Figure:
    """Vẽ biểu đồ Nội lực M/V/N có gắn trị số trực tiếp (chống chồng chữ) hoặc Biến dạng phóng đại cho khung X / Y."""
    import math as _m

    c = _theme_colors()
    sol_dir = fem["frame_X"] if direction.upper() == "X" else fem["frame_Y"]
    mesh = sol_dir["mesh"]
    cr = sol_dir["combo_solutions"][combo_code]
    nodes = mesh["nodes"]
    members = mesh["members"]
    W = max((n.x_m for n in nodes), default=5.0)
    H = max((n.y_m for n in nodes), default=12.0)

    fig = go.Figure()
    for m in members:
        fig.add_trace(
            go.Scatter(
                x=[m.x_i, m.x_j], y=[m.y_i, m.y_j], mode="lines",
                line=dict(color=c["axis"], width=1.6, dash="dot" if diagram_type == "DEFORM" else "solid"),
                showlegend=False, hoverinfo="skip",
            )
        )

    if diagram_type == "DEFORM":
        max_u = max((_m.hypot(u[0], u[1]) for u in cr.displacements.values()), default=1e-6)
        scale = min(60.0, max(8.0, (0.12 * max(W, H * 0.5)) / max(max_u, 1e-6)))
        for m in members:
            ui, uj = cr.displacements[m.node_i], cr.displacements[m.node_j]
            fig.add_trace(
                go.Scatter(
                    x=[m.x_i + ui[0] * scale, m.x_j + uj[0] * scale],
                    y=[m.y_i + ui[1] * scale, m.y_j + uj[1] * scale],
                    mode="lines", line=dict(color=c["steel_line"], width=3.0),
                    showlegend=False,
                    hovertext=f"{m.mem_id}: ux={ui[0]*1000:+.1f}→{uj[0]*1000:+.1f} mm",
                    hoverinfo="text",
                )
            )
        title_txt = f"Biến dạng Khung phương {direction} ({combo_code}, {scale:.0f}×) — Đỉnh = {cr.top_drift_mm:.2f} mm"
    else:
        vals = []
        for m in members:
            mf = cr.member_forces[m.mem_id]
            if diagram_type == "M":
                vals.extend([abs(mf.M_i_kNm), abs(mf.M_j_kNm), abs(mf.M_mid_kNm)])
            elif diagram_type == "V":
                vals.extend([abs(mf.V_i_kN), abs(mf.V_j_kN)])
            else:
                vals.extend([abs(mf.N_i_kN), abs(mf.N_j_kN)])
        max_v = max(vals) if vals else 1.0
        scale = max(0.6, 0.14 * W) / max(max_v, 1e-6)
        unit = "kN·m" if diagram_type == "M" else "kN"
        col_l = c["wind"] if diagram_type == "M" else (c["crane"] if diagram_type == "V" else c["dead"])
        col_f = "rgba(239,68,68,0.22)" if diagram_type == "M" else ("rgba(245,158,11,0.22)" if diagram_type == "V" else "rgba(59,130,246,0.22)")

        candidates = []
        dir_sgn = -1.0 if diagram_type == "M" else 1.0
        pad_n = max(0.24, 0.032 * max(W, H * 0.45))

        for m in members:
            mf = cr.member_forces[m.mem_id]
            dx, dy = m.x_j - m.x_i, m.y_j - m.y_i
            L = max(_m.hypot(dx, dy), 1e-6)
            ux, uy = dx / L, dy / L
            nx, ny = -dy / L, dx / L
            if diagram_type == "M":
                v0, vm, v1 = mf.M_i_kNm, mf.M_mid_kNm, mf.M_j_kNm
                xm, ym = 0.5 * (m.x_i + m.x_j), 0.5 * (m.y_i + m.y_j)
                px = [m.x_i, m.x_i - nx * v0 * scale, xm - nx * vm * scale, m.x_j - nx * v1 * scale, m.x_j]
                py = [m.y_i, m.y_i - ny * v0 * scale, ym - ny * vm * scale, m.y_j - ny * v1 * scale, m.y_j]
                hover = f"{m.mem_id}: Mi={v0:+.1f}, Mmid={vm:+.1f}, Mj={v1:+.1f} {unit}"
                if show_values:
                    sh = 0.12 * L
                    pts_cand = [
                        (2, m.x_i + ux * sh, m.y_i + uy * sh, v0),
                        (3 if m.role == "beam" else 1, xm, ym, vm),
                        (2, m.x_j - ux * sh, m.y_j - uy * sh, v1),
                    ]
                    for prio, bx, by, bv in pts_cand:
                        if abs(bv) >= 0.06 * max_v:
                            sgn = (1.0 if bv >= 0.0 else -1.0) * dir_sgn
                            lx = bx + dir_sgn * nx * bv * scale + sgn * nx * pad_n
                            ly = by + dir_sgn * ny * bv * scale + sgn * ny * pad_n
                            candidates.append((prio, abs(bv), lx, ly, bv))
            else:
                v0, v1 = (mf.V_i_kN, mf.V_j_kN) if diagram_type == "V" else (mf.N_i_kN, mf.N_j_kN)
                px = [m.x_i, m.x_i + nx * v0 * scale, m.x_j + nx * v1 * scale, m.x_j]
                py = [m.y_i, m.y_i + ny * v0 * scale, m.y_j + ny * v1 * scale, m.y_j]
                hover = f"{m.mem_id}: {diagram_type}i={v0:+.1f}, {diagram_type}j={v1:+.1f} {unit}"
                if show_values:
                    if diagram_type == "N" or abs(v0 - v1) < 0.08 * max_v:
                        vm = 0.5 * (v0 + v1)
                        if abs(vm) >= 0.05 * max_v:
                            sgn = 1.0 if vm >= 0.0 else -1.0
                            lx = 0.5 * (m.x_i + m.x_j) + nx * vm * scale + sgn * nx * pad_n
                            ly = 0.5 * (m.y_i + m.y_j) + ny * vm * scale + sgn * ny * pad_n
                            candidates.append((3, abs(vm), lx, ly, vm))
                    else:
                        sh = 0.14 * L
                        for bx, by, bv in ((m.x_i + ux * sh, m.y_i + uy * sh, v0), (m.x_j - ux * sh, m.y_j - uy * sh, v1)):
                            if abs(bv) >= 0.08 * max_v:
                                sgn = 1.0 if bv >= 0.0 else -1.0
                                lx = bx + nx * bv * scale + sgn * nx * pad_n
                                ly = by + ny * bv * scale + sgn * ny * pad_n
                                candidates.append((2, abs(bv), lx, ly, bv))
            fig.add_trace(go.Scatter(x=px, y=py, fill="toself", fillcolor=col_f, line=dict(color=col_l, width=1.8), mode="lines", showlegend=False, hovertext=hover, hoverinfo="text"))

        if show_values and candidates:
            candidates.sort(key=lambda t: (t[0], t[1]), reverse=True)
            placed = []
            min_dist = max(0.55, 0.068 * max(W, H * 0.55))
            for _, _, lx, ly, bv in candidates:
                if any(_m.hypot(lx - px0, ly - py0) < min_dist for px0, py0 in placed):
                    continue
                placed.append((lx, ly))
                fig.add_annotation(
                    x=lx, y=ly,
                    text=f"<b>{bv:+.1f}</b>",
                    showarrow=False,
                    font=dict(size=10, color=col_l),
                )
                if len(placed) >= 26:
                    break

        lbl_m = {"M": "Mô-men uốn M", "V": "Lực cắt V", "N": "Lực dọc N"}
        title_txt = f"Biểu đồ {lbl_m.get(diagram_type, diagram_type)} Khung phương {direction} — {combo_code} (Max = {max_v:.1f} {unit})"

    fig.update_layout(
        title=dict(text=title_txt, font=dict(size=13.5, color=c["text"])),
        paper_bgcolor=c["paper_bg"], plot_bgcolor=c["plot_bg"], font=dict(color=c["text"]),
        height=460, margin=dict(l=35, r=30, t=48, b=35),
        xaxis=dict(title=f"Phương {direction} (m)", gridcolor=c["grid"], range=[-2.2, W + 2.2], zeroline=False),
        yaxis=dict(title="Cao độ Z (m)", gridcolor=c["grid"], range=[-1.2, H + 1.8], scaleanchor="x", scaleratio=1.0, zeroline=False),
    )
    return fig


def plot_steel_townhouse_drift_chart(fem: Dict[str, Any]) -> go.Figure:
    """Vẽ biểu đồ chuyển vị tầng & độ lệch tầng tương đối (2 phương X & Y) so với giới hạn h/300."""
    c = _theme_colors()
    srv = fem["serviceability"]
    dx = srv["story_drifts_x"]
    dy = srv["story_drifts_y"]
    names = [r["story_name"] for r in dx]

    fig = go.Figure()
    fig.add_trace(go.Bar(y=names, x=[r["drift_mm"] for r in dx], name="Lệch tầng phương X (mm)", orientation="h", marker_color=c["wind"]))
    fig.add_trace(go.Bar(y=names, x=[r["drift_mm"] for r in dy], name="Lệch tầng phương Y (mm)", orientation="h", marker_color=c["dead"]))
    fig.add_trace(go.Scatter(y=names, x=[r["drift_limit_mm"] for r in dx], name="Giới hạn [h/300] (mm)", mode="lines+markers", line=dict(color=c["dim"], width=2.5, dash="dash")))

    fig.update_layout(
        title=dict(text="Kiểm tra Độ lệch tầng Tương đối SLS so với Giới hạn [h/300]", font=dict(size=13.5, color=c["text"])),
        barmode="group",
        paper_bgcolor=c["paper_bg"], plot_bgcolor=c["plot_bg"], font=dict(color=c["text"]),
        height=330, margin=dict(l=60, r=25, t=46, b=35),
        xaxis=dict(title="Độ lệch tầng Δi (mm)", gridcolor=c["grid"]),
        yaxis=dict(title="Tầng", gridcolor=c["grid"]),
        legend=dict(orientation="h", yanchor="bottom", y=1.01, xanchor="right", x=1.0),
    )
    return fig


def plot_steel_townhouse_dc_map(fem: Dict[str, Any], design: Dict[str, Any]) -> go.Figure:
    """Vẽ bản đồ màu tỷ số ứng suất D/C (TCVN 5575:2024) lên khung ngang phương X."""
    c = _theme_colors()
    mesh = fem["frame_X"]["mesh"]
    W = fem["geom"]["width_x_m"]
    H = fem["geom"]["total_height_m"]
    col_dc_map = {r["story_index"]: r["dc_ratio"] for r in design["column_checks"]}
    beam_dc = design["beam_checks"][0]["max_dc"]

    fig = go.Figure()
    for m in mesh["members"]:
        dc = col_dc_map[m.story_index] if m.role == "column" else beam_dc
        col = "#EF4444" if dc > 1.0 else ("#F59E0B" if dc > 0.85 else "#10B981")
        fig.add_trace(
            go.Scatter(
                x=[m.x_i, m.x_j], y=[m.y_i, m.y_j], mode="lines",
                line=dict(color=col, width=7.0), showlegend=False,
                hovertext=f"<b>{m.mem_id}</b> ({m.section.name})<br>D/C = {dc:.3f} ({'ĐẠT' if dc <= 1.0 else 'KHÔNG ĐẠT'})",
                hoverinfo="text",
            )
        )
        if m.role == "column" and m.bay_or_axis == 1:
            fig.add_annotation(x=m.x_i - 0.35, y=0.5 * (m.y_i + m.y_j), text=f"{dc:.2f}", showarrow=False, font=dict(size=10, color=col))
        elif m.role == "beam" and m.bay_or_axis == 1:
            fig.add_annotation(x=0.5 * (m.x_i + m.x_j), y=m.y_i + 0.32, text=f"{dc:.2f}", showarrow=False, font=dict(size=10, color=col))

    fig.update_layout(
        title=dict(text=f"Bản đồ Tỷ số D/C Khung thép Nhà phố (Xanh ≤0.85 • Vàng 0.85–1.00 • Đỏ >1.00 | Max D/C = {design['max_dc_ratio']:.3f})", font=dict(size=13, color=c["text"])),
        paper_bgcolor=c["paper_bg"], plot_bgcolor=c["plot_bg"], font=dict(color=c["text"]),
        height=420, margin=dict(l=40, r=30, t=46, b=35),
        xaxis=dict(title="Mặt tiền X (m)", gridcolor=c["grid"], range=[-1.2, W + 1.2], zeroline=False),
        yaxis=dict(title="Cao độ Z (m)", gridcolor=c["grid"], range=[-0.8, H + 1.2], scaleanchor="x", scaleratio=1.0, zeroline=False),
    )
    return fig


def plot_townhouse_modal_shapes(modal_res: Dict[str, Any]) -> go.Figure:
    """Vẽ dạng dao động riêng Mode 1–3 cho khung thép phương X & phương Y (Modal Analysis)."""
    from plotly.subplots import make_subplots

    c = _theme_colors()
    stories = modal_res["stories"]
    zs = [0.0] + [float(s["z_top_m"]) for s in stories]
    fig = make_subplots(
        rows=1,
        cols=2,
        shared_yaxes=True,
        subplot_titles=(
            f"Phương X (Mặt hông) — T1 = {modal_res['T1_X_s']:.3f} s",
            f"Phương Y (Mặt tiền) — T1 = {modal_res['T1_Y_s']:.3f} s",
        ),
        horizontal_spacing=0.08,
    )
    palette = [c["wind"], c["dead"], c["brace"]]
    dashes = ["solid", "dash", "dot"]

    for col_i, dir_k in enumerate(("X", "Y"), 1):
        modes = modal_res[dir_k]["modes"][:3]
        for idx, m in enumerate(modes):
            xs = [0.0] + list(m["shape"])
            fig.add_trace(
                go.Scatter(
                    x=xs,
                    y=zs,
                    mode="lines+markers",
                    name=f"Mode {m['mode']} ({dir_k}): T={m['period_s']:.3f}s ({m['mass_pct']:.0f}%)",
                    line=dict(color=palette[idx % 3], width=3.0 if idx == 0 else 2.2, dash=dashes[idx % 3]),
                    marker=dict(size=7),
                ),
                row=1,
                col=col_i,
            )
        fig.add_vline(x=0.0, line_dash="dot", line_color=c["axis"], line_width=1.2, row=1, col=col_i)

    fig.update_layout(
        title=dict(
            text=f"Dạng Dao động riêng (Mode 1–3) — f1_min = {modal_res['f1_min_Hz']:.2f} Hz | Tổng khối lượng M = {modal_res['total_mass_ton']:.1f} tấn",
            font=dict(size=13.5, color=c["text"]),
        ),
        paper_bgcolor=c["paper_bg"],
        plot_bgcolor=c["plot_bg"],
        font=dict(color=c["text"]),
        height=390,
        margin=dict(l=45, r=25, t=64, b=36),
        legend=dict(orientation="h", yanchor="top", y=-0.16, xanchor="center", x=0.5, font=dict(size=10.5)),
    )
    fig.update_xaxes(title_text="Biên độ chuẩn hóa Φ", gridcolor=c["grid"], range=[-1.18, 1.18])
    fig.update_yaxes(title_text="Cao độ Z (m)", gridcolor=c["grid"], row=1, col=1)
    return fig
