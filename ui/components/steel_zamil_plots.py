"""Đồ họa Plotly tương tác cho Khung Zamil (Sơ đồ tiết diện vát 2D, Mặt bằng lưới khung & Sơ đồ Tải trọng)."""

from __future__ import annotations

import math
from typing import Any, Dict, List, Tuple

import plotly.graph_objects as go

from models.steel_zamil_model import SteelZamilConfig
from ui.ui_theme_css import is_light_theme


def _theme_colors() -> Dict[str, str]:
    if is_light_theme():
        return {
            "paper_bg": "#FFFFFF",
            "plot_bg": "#F8FAFC",
            "text": "#0F172A",
            "muted": "#475569",
            "grid": "rgba(148,163,184,0.35)",
            "steel_fill": "rgba(37,99,235,0.22)",
            "steel_line": "#1D4ED8",
            "axis": "#94A3B8",
            "dim": "#0F766E",
            "wind": "#DC2626",
            "dead": "#0284C7",
            "crane": "#D97706",
            "brace": "#16A34A",
        }
    return {
        "paper_bg": "rgba(15,23,42,0.0)",
        "plot_bg": "rgba(15,23,42,0.55)",
        "text": "#E2E8F0",
        "muted": "#94A3B8",
        "grid": "rgba(148,163,184,0.18)",
        "steel_fill": "rgba(56,189,248,0.28)",
        "steel_line": "#38BDF8",
        "axis": "#64748B",
        "dim": "#34D399",
        "wind": "#F87171",
        "dead": "#60A5FA",
        "crane": "#FBBF24",
        "brace": "#4ADE80",
    }


def _tapered_polygon(
    p0: Tuple[float, float],
    p1: Tuple[float, float],
    h0_m: float,
    h1_m: float,
    inward_side: float = 1.0,
) -> Tuple[List[float], List[float]]:
    """Tạo đa giác bao tiết diện vát giữa 2 điểm (vẽ mặt ngoài bám đường tim, vát vào phía trong)."""
    dx, dz = p1[0] - p0[0], p1[1] - p0[1]
    length = max(math.hypot(dx, dz), 1e-6)
    nx, nz = (-dz / length) * inward_side, (dx / length) * inward_side
    # Mặt ngoài giữ phẳng theo biên ngoài; mặt trong giật vào theo chiều cao h0 -> h1
    a = p0
    b = p1
    c = (p1[0] + nx * h1_m, p1[1] + nz * h1_m)
    d = (p0[0] + nx * h0_m, p0[1] + nz * h0_m)
    xs = [a[0], b[0], c[0], d[0], a[0]]
    zs = [a[1], b[1], c[1], d[1], a[1]]
    return xs, zs


def plot_zamil_frame_elevation(cfg: SteelZamilConfig, geom: Dict[str, Any]) -> go.Figure:
    """Vẽ mặt đứng Khung Zamil tỉ lệ thực (hiển thị đúng độ vát cột, nách kèo, đỉnh mái, chân cột & cầu trục)."""
    c = _theme_colors()
    fig = go.Figure()

    L = geom["span_m"]
    n_sp = geom["num_spans"]
    He = geom["eave_height_m"]
    Hr = geom["ridge_height_m"]
    hx = geom["haunch_x_m"]
    slope = (Hr - He) / (0.5 * L)

    # Hệ số phóng nhẹ chiều cao tiết diện (1.15x) để dễ nhìn độ vát trên nhịp lớn 24-36m
    vis = 1.15
    h_cb = (cfg.col_h_bot_mm / 1000.0) * vis
    h_ct = (cfg.col_h_top_mm / 1000.0) * vis
    h_re = (cfg.rafter_h_eave_mm / 1000.0) * vis
    h_rm = (cfg.rafter_h_mid_mm / 1000.0) * vis
    h_rr = (cfg.rafter_h_ridge_mm / 1000.0) * vis

    def _add_poly(xs: List[float], zs: List[float], name: str, hover: str) -> None:
        fig.add_trace(
            go.Scatter(
                x=xs,
                y=zs,
                fill="toself",
                fillcolor=c["steel_fill"],
                line=dict(color=c["steel_line"], width=2.0),
                mode="lines",
                name=name,
                text=hover,
                hoverinfo="text",
                showlegend=False,
            )
        )

    # 1. Cột biên trái (bám ngoài x=0, vát vào trong +X)
    xs, zs = _tapered_polygon((0.0, 0.0), (0.0, He), h_cb, h_ct, inward_side=-1.0)
    _add_poly(xs, zs, "Cột biên trái", f"Cột biên C1: H({cfg.col_h_bot_mm}→{cfg.col_h_top_mm})×{cfg.col_bf_mm}×{cfg.col_tw_mm}×{cfg.col_tf_mm}")

    # 2. Cột biên phải (bám ngoài x=W, vát vào trong -X)
    W = geom["total_width_m"]
    xs, zs = _tapered_polygon((W, 0.0), (W, He), h_cb, h_ct, inward_side=1.0)
    _add_poly(xs, zs, "Cột biên phải", f"Cột biên C1: H({cfg.col_h_bot_mm}→{cfg.col_h_top_mm})×{cfg.col_bf_mm}×{cfg.col_tw_mm}×{cfg.col_tf_mm}")

    # 3. Cột giữa (nếu 2 nhịp)
    if n_sp == 2:
        hm = (cfg.mid_col_h_mm / 1000.0) * vis
        xs_m = [L - 0.5 * hm, L + 0.5 * hm, L + 0.5 * hm, L - 0.5 * hm, L - 0.5 * hm]
        zs_m = [0.0, 0.0, He, He, 0.0]
        _add_poly(xs_m, zs_m, "Cột giữa C2", f"Cột giữa C2: H{cfg.mid_col_h_mm}×{cfg.mid_col_bf_mm}×{cfg.mid_col_tw_mm}×{cfg.mid_col_tf_mm}")

    # 4. Các nhịp kèo vát (trái & phải của mỗi khẩu độ)
    for sp_i in range(n_sp):
        x0 = sp_i * L
        xm = x0 + 0.5 * L
        x1 = x0 + L
        # Nửa kèo trái: đoạn nách (x0 -> x0+hx) + đoạn giữa (x0+hx -> xm)
        z_h = He + hx * slope
        xs, zs = _tapered_polygon((x0, He), (x0 + hx, z_h), h_re, h_rm, inward_side=-1.0)
        _add_poly(xs, zs, "Kèo nách trái", f"Kèo nách R1 (L={hx:.1f}m): H({cfg.rafter_h_eave_mm}→{cfg.rafter_h_mid_mm})")
        xs, zs = _tapered_polygon((x0 + hx, z_h), (xm, Hr), h_rm, h_rr, inward_side=-1.0)
        _add_poly(xs, zs, "Kèo giữa trái", f"Kèo giữa R2: H({cfg.rafter_h_mid_mm}→{cfg.rafter_h_ridge_mm})")
        # Nửa kèo phải: đoạn giữa (xm -> x1-hx) + đoạn nách (x1-hx -> x1)
        xs, zs = _tapered_polygon((xm, Hr), (x1 - hx, z_h), h_rr, h_rm, inward_side=-1.0)
        _add_poly(xs, zs, "Kèo giữa phải", f"Kèo giữa R2: H({cfg.rafter_h_ridge_mm}→{cfg.rafter_h_mid_mm})")
        xs, zs = _tapered_polygon((x1 - hx, z_h), (x1, He), h_rm, h_re, inward_side=-1.0)
        _add_poly(xs, zs, "Kèo nách phải", f"Kèo nách R1 (L={hx:.1f}m): H({cfg.rafter_h_mid_mm}→{cfg.rafter_h_eave_mm})")

    # 5. Ký hiệu liên kết chân cột (Khớp: tam giác; Ngàm: thanh ngang dày)
    base_xs = [0.0, W] + ([L] if n_sp == 2 else [])
    for bx in base_xs:
        if cfg.base_support == "Khớp":
            fig.add_trace(
                go.Scatter(
                    x=[bx - 0.35, bx + 0.35, bx, bx - 0.35],
                    y=[-0.45, -0.45, 0.0, -0.45],
                    mode="lines",
                    fill="toself",
                    fillcolor=c["dim"],
                    line=dict(color=c["dim"], width=1.5),
                    showlegend=False,
                    hoverinfo="skip",
                )
            )
        else:
            fig.add_trace(
                go.Scatter(
                    x=[bx - 0.45, bx + 0.45],
                    y=[-0.08, -0.08],
                    mode="lines",
                    line=dict(color=c["dim"], width=6),
                    showlegend=False,
                    hoverinfo="skip",
                )
            )

    # 6. Vai cầu trục (nếu bật)
    if cfg.crane_enabled:
        hc = min(float(cfg.crane_bracket_height_m), He - 0.8)
        ecc = float(cfg.crane_eccentricity_m)
        for bx, sign in [(0.0, 1.0), (W, -1.0)]:
            fig.add_trace(
                go.Scatter(
                    x=[bx + sign * h_cb, bx + sign * (h_cb + ecc + 0.15)],
                    y=[hc, hc],
                    mode="lines+markers",
                    line=dict(color=c["crane"], width=4),
                    marker=dict(size=7, symbol="triangle-down", color=c["crane"]),
                    showlegend=False,
                    hovertext=f"Vai cầu trục {cfg.crane_capacity_ton:.0f}T (Z=+{hc:.2f}m, e={ecc:.2f}m)",
                    hoverinfo="text",
                )
            )
        fig.add_annotation(
            x=W * 0.5,
            y=hc + 0.35,
            text=f"Cầu trục {cfg.crane_capacity_ton:.0f}T — Cao độ vai +{hc:.2f} m",
            showarrow=False,
            font=dict(size=11, color=c["crane"]),
        )

    # 7. Đường mặt nền & kích thước tổng quan
    fig.add_hline(y=0.0, line_dash="dot", line_color=c["axis"], line_width=1.2)
    fig.add_annotation(x=W * 0.5, y=-1.05, text=f"Tổng rộng khung = {W:.1f} m ({n_sp} nhịp × {L:.1f} m) | Chân cột: {cfg.base_support}", showarrow=False, font=dict(size=12, color=c["dim"]))
    fig.add_annotation(x=-1.1, y=He * 0.5, text=f"He={He:.1f}m", textangle=-90, showarrow=False, font=dict(size=11, color=c["dim"]))
    fig.add_annotation(x=0.5 * L, y=Hr + 0.65, text=f"Đỉnh mái +{Hr:.2f} m (i={cfg.roof_slope_pct:.1f}%)", showarrow=False, font=dict(size=11, color=c["text"]))

    fig.update_layout(
        title=dict(text=f"Sơ đồ Khung Zamil 2D — {cfg.steel_grade} (Bước cột B = {cfg.bay_spacing_m:.1f} m)", font=dict(size=14, color=c["text"])),
        paper_bgcolor=c["paper_bg"],
        plot_bgcolor=c["plot_bg"],
        font=dict(color=c["text"]),
        height=430,
        margin=dict(l=40, r=25, t=48, b=36),
        xaxis=dict(title="Phương ngang X (m)", gridcolor=c["grid"], range=[-2.2, W + 2.2], zeroline=False),
        yaxis=dict(title="Cao độ Z (m)", gridcolor=c["grid"], range=[-1.6, Hr + 1.6], scaleanchor="x", scaleratio=1.0, zeroline=False),
    )
    return fig


def plot_zamil_plan_grid(cfg: SteelZamilConfig, geom: Dict[str, Any]) -> go.Figure:
    """Vẽ mặt bằng lưới khung dọc nhà xưởng (bước gian B, các trục khung & vị trí giằng mái X)."""
    c = _theme_colors()
    fig = go.Figure()

    W = geom["total_width_m"]
    L_tot = geom["total_length_m"]
    B = float(cfg.bay_spacing_m)
    n_bays = max(1, int(cfg.num_bays))
    n_sp = geom["num_spans"]
    L = geom["span_m"]

    # Lưới trục khung (theo phương dài Y đặt nằm ngang cho dễ xem trên màn hình rộng)
    for i in range(n_bays + 1):
        yi = i * B
        fig.add_trace(
            go.Scatter(
                x=[yi, yi],
                y=[0.0, W],
                mode="lines",
                line=dict(color=c["steel_line"], width=2.2 if i in (0, n_bays) else 1.6),
                showlegend=False,
                hovertext=f"Trục khung {i + 1} (Y = {yi:.1f} m)",
                hoverinfo="text",
            )
        )
        fig.add_annotation(x=yi, y=-1.6, text=f"{i + 1}", showarrow=False, font=dict(size=11, color=c["text"]))

    # Trục biên & trục cột giữa
    x_lines = [(0.0, "A"), (W, "B" if n_sp == 1 else "C")]
    if n_sp == 2:
        x_lines.insert(1, (L, "B"))
    for xi, lbl in x_lines:
        fig.add_trace(
            go.Scatter(
                x=[0.0, L_tot],
                y=[xi, xi],
                mode="lines",
                line=dict(color=c["axis"], width=1.4, dash="dash"),
                showlegend=False,
                hoverinfo="skip",
            )
        )
        fig.add_annotation(x=-1.6, y=xi, text=lbl, showarrow=False, font=dict(size=11, color=c["text"]))

    # Ký hiệu giằng mái chữ X ở gian đầu & gian cuối (cấu tạo chuẩn nhà xưởng Zamil)
    brace_bays = sorted({0, n_bays - 1} if n_bays >= 2 else {0})
    if n_bays >= 7:
        brace_bays.append(n_bays // 2)
    for bi in brace_bays:
        y0, y1 = bi * B, (bi + 1) * B
        fig.add_trace(
            go.Scatter(
                x=[y0, y1, None, y0, y1],
                y=[0.0, W, None, W, 0.0],
                mode="lines",
                line=dict(color=c["brace"], width=1.6, dash="dot"),
                showlegend=False,
                hovertext=f"Khoang giằng mái & giằng cột X (Gian {bi + 1})",
                hoverinfo="text",
            )
        )

    fig.update_layout(
        title=dict(text=f"Mặt bằng Lưới khung Nhà xưởng ({L_tot:.1f} × {W:.1f} m = {geom['floor_area_m2']:,.0f} m²)", font=dict(size=13, color=c["text"])),
        paper_bgcolor=c["paper_bg"],
        plot_bgcolor=c["plot_bg"],
        font=dict(color=c["text"]),
        height=310,
        margin=dict(l=38, r=20, t=44, b=36),
        xaxis=dict(title="Chiều dài nhà Y (m)", gridcolor=c["grid"], range=[-3.0, L_tot + 2.5], zeroline=False),
        yaxis=dict(title="Chiều rộng X (m)", gridcolor=c["grid"], range=[-3.0, W + 2.5], zeroline=False),
    )
    return fig


def plot_zamil_wind_load_diagram(loads: Dict[str, Any], case_index: int = 0) -> go.Figure:
    """Vẽ sơ đồ phân bố tải trọng Gió (tính toán kN/m) tác dụng lên tường D, E và mái H, J."""
    c = _theme_colors()
    geom = loads["geom"]
    wcase = loads["wind_cases"][min(case_index, len(loads["wind_cases"]) - 1)]
    qd = wcase["q_d_kN_m"]

    L = geom["span_m"]
    W = geom["total_width_m"]
    He = geom["eave_height_m"]
    Hr = geom["ridge_height_m"]
    n_sp = geom["num_spans"]

    fig = go.Figure()

    # Vẽ đường tim khung
    if n_sp == 1:
        fx = [0.0, 0.0, 0.5 * L, L, L]
        fz = [0.0, He, Hr, He, 0.0]
    else:
        fx = [0.0, 0.0, 0.5 * L, L, L + 0.5 * L, W, W]
        fz = [0.0, He, Hr, He, Hr, He, 0.0]
        fig.add_trace(go.Scatter(x=[L, L], y=[0.0, He], mode="lines", line=dict(color=c["steel_line"], width=3), showlegend=False))

    fig.add_trace(go.Scatter(x=fx, y=fz, mode="lines+markers", line=dict(color=c["steel_line"], width=3.5), name="Khung Zamil", showlegend=False))

    # Tỉ lệ độ dài mũi tên gió
    max_q = max(abs(v) for v in qd.values()) or 1.0
    arrow_scale = max(1.2, min(2.6, 0.14 * W)) / max_q

    def _draw_segment_arrows(p0: Tuple[float, float], p1: Tuple[float, float], q_val: float, label: str, n_arr: int = 5) -> None:
        dx, dz = p1[0] - p0[0], p1[1] - p0[1]
        seg_l = max(math.hypot(dx, dz), 1e-6)
        # Pháp tuyến hướng RA NGOÀI vỏ khung (trái của vector p0->p1 khi đi từ chân trái -> đỉnh -> chân phải)
        nx_out, nz_out = -dz / seg_l, dx / seg_l
        mag = abs(q_val) * arrow_scale
        for k in range(1, n_arr + 1):
            t = k / (n_arr + 1)
            px, pz = p0[0] + t * dx, p0[1] + t * dz
            qx, qz = px + nx_out * mag, pz + nz_out * mag
            # Nếu q_val > 0 (ĐẨY vào mặt): mũi tên từ ngoài (qx,qz) chỉ vào (px,pz); nếu q_val < 0 (HÚT ra): từ (px,pz) chỉ ra (qx,qz)
            ax, ay, tip_x, tip_y = (qx, qz, px, pz) if q_val >= 0 else (px, pz, qx, qz)
            fig.add_annotation(
                x=tip_x, y=tip_y, ax=ax, ay=ay,
                xref="x", yref="y", axref="x", ayref="y",
                showarrow=True, arrowhead=2, arrowsize=1.1, arrowwidth=1.8, arrowcolor=c["wind"],
            )
        mx, mz = 0.5 * (p0[0] + p1[0]) + nx_out * (mag + 0.75), 0.5 * (p0[1] + p1[1]) + nz_out * (mag + 0.75)
        dir_txt = "Đẩy" if q_val >= 0 else "Hút"
        fig.add_annotation(
            x=mx, y=mz,
            text=f"<b>{label}</b><br>{dir_txt}: {q_val:+.2f} kN/m",
            showarrow=False,
            font=dict(size=10.5, color=c["wind"]),
        )

    _draw_segment_arrows((0.0, 0.0), (0.0, He), qd["wall_D"], "Tường D")
    _draw_segment_arrows((0.0, He), (0.5 * L, Hr), qd["roof_H"], "Mái H")
    _draw_segment_arrows((0.5 * L, Hr), (L, He), qd["roof_J"], "Mái J")
    _draw_segment_arrows((W, He), (W, 0.0), qd["wall_E"], "Tường E")

    fig.update_layout(
        title=dict(text=f"Sơ đồ Tải trọng Gió tính toán (ULS) — {wcase['title']}", font=dict(size=13.5, color=c["text"])),
        paper_bgcolor=c["paper_bg"],
        plot_bgcolor=c["plot_bg"],
        font=dict(color=c["text"]),
        height=410,
        margin=dict(l=35, r=35, t=48, b=35),
        xaxis=dict(title="Phương ngang X (m)", gridcolor=c["grid"], range=[-4.0, W + 4.0], zeroline=False),
        yaxis=dict(title="Cao độ Z (m)", gridcolor=c["grid"], range=[-1.2, Hr + 4.0], scaleanchor="x", scaleratio=1.0, zeroline=False),
    )
    return fig


def plot_zamil_internal_force_diagram(
    fem_result: Dict[str, Any],
    combo_code: str,
    diagram_type: str = "M",
    show_values: bool = True,
) -> go.Figure:
    """Vẽ biểu đồ Nội lực M (kN·m), V (kN), N (kN) có gắn trị số trực tiếp (chống chồng chữ) hoặc Biến dạng SLS."""
    c = _theme_colors()
    mesh = fem_result["mesh"]
    segments = mesh["segments"]
    cr = fem_result["combo_results"][combo_code]
    geom = mesh["geom"]
    W = float(geom["total_width_m"])
    Hr = float(geom["ridge_height_m"])

    fig = go.Figure()

    # Khung gốc (nét mảnh)
    for seg in segments:
        fig.add_trace(
            go.Scatter(
                x=[seg.x_i, seg.x_j],
                y=[seg.y_i, seg.y_j],
                mode="lines",
                line=dict(color=c["axis"], width=1.6, dash="dot" if diagram_type == "DEFORM" else "solid"),
                showlegend=False,
                hoverinfo="skip",
            )
        )

    if diagram_type == "DEFORM":
        max_u = max((math.hypot(u[0], u[1]) for u in cr.displacements.values()), default=1e-6)
        scale = min(40.0, max(5.0, (0.09 * W) / max(max_u, 1e-6)))
        for seg in segments:
            ui = cr.displacements[seg.node_i]
            uj = cr.displacements[seg.node_j]
            fig.add_trace(
                go.Scatter(
                    x=[seg.x_i + ui[0] * scale, seg.x_j + uj[0] * scale],
                    y=[seg.y_i + ui[1] * scale, seg.y_j + uj[1] * scale],
                    mode="lines",
                    line=dict(color=c["steel_line"], width=3.0),
                    showlegend=False,
                    hovertext=f"{seg.seg_id}: ux={ui[0]*1000:+.1f}→{uj[0]*1000:+.1f} mm, uy={ui[1]*1000:+.1f}→{uj[1]*1000:+.1f} mm",
                    hoverinfo="text",
                )
            )
        title_txt = f"Hình dạng Biến dạng ({combo_code}, phóng đại {scale:.0f}×) — Δ_vai={cr.max_eave_drift_mm:.1f} mm, f_đỉnh={cr.max_ridge_deflection_mm:.1f} mm"
    else:
        vals_all: List[float] = []
        for seg in segments:
            sf = cr.segment_forces[seg.seg_id]
            if diagram_type == "M":
                vals_all.extend([abs(sf.M_i_kNm), abs(sf.M_j_kNm), abs(sf.M_mid_kNm)])
            elif diagram_type == "V":
                vals_all.extend([abs(sf.V_i_kN), abs(sf.V_j_kN)])
            else:
                vals_all.extend([abs(sf.N_i_kN), abs(sf.N_j_kN)])
        max_val = max(vals_all) if vals_all else 1.0
        scale = max(1.0, 0.14 * W) / max(max_val, 1e-6)

        unit = "kN·m" if diagram_type == "M" else "kN"
        color_line = c["wind"] if diagram_type == "M" else (c["crane"] if diagram_type == "V" else c["dead"])
        color_fill = "rgba(239,68,68,0.22)" if diagram_type == "M" else ("rgba(245,158,11,0.22)" if diagram_type == "V" else "rgba(59,130,246,0.22)")

        # Gom ứng viên nhãn trị số theo từng nhóm cấu kiện để ghi đúng các vị trí kỹ thuật quan trọng (chân cột, nách, giữa nhịp, đỉnh)
        by_grp: Dict[str, List[Tuple[Any, float, float, float, float, float]]] = {}
        for seg in segments:
            sf = cr.segment_forces[seg.seg_id]
            dx, dy = seg.x_j - seg.x_i, seg.y_j - seg.y_i
            L = max(math.hypot(dx, dy), 1e-6)
            nx, ny = -dy / L, dx / L
            if diagram_type == "M":
                v0, vm, v1 = sf.M_i_kNm, sf.M_mid_kNm, sf.M_j_kNm
                xm, ym = 0.5 * (seg.x_i + seg.x_j), 0.5 * (seg.y_i + seg.y_j)
                px = [seg.x_i, seg.x_i - nx * v0 * scale, xm - nx * vm * scale, seg.x_j - nx * v1 * scale, seg.x_j]
                py = [seg.y_i, seg.y_i - ny * v0 * scale, ym - ny * vm * scale, seg.y_j - ny * v1 * scale, seg.y_j]
                hover = f"{seg.seg_id}: M_i={v0:+.1f}, M_mid={vm:+.1f}, M_j={v1:+.1f} {unit}"
                by_grp.setdefault(seg.group_code, []).append((seg, nx, ny, v0, vm, v1))
            else:
                v0, v1 = (sf.V_i_kN, sf.V_j_kN) if diagram_type == "V" else (sf.N_i_kN, sf.N_j_kN)
                px = [seg.x_i, seg.x_i + nx * v0 * scale, seg.x_j + nx * v1 * scale, seg.x_j]
                py = [seg.y_i, seg.y_i + ny * v0 * scale, seg.y_j + ny * v1 * scale, seg.y_j]
                hover = f"{seg.seg_id}: {diagram_type}_i={v0:+.1f}, {diagram_type}_j={v1:+.1f} {unit}"
                by_grp.setdefault(seg.group_code, []).append((seg, nx, ny, v0, 0.5 * (v0 + v1), v1))

            fig.add_trace(
                go.Scatter(
                    x=px,
                    y=py,
                    fill="toself",
                    fillcolor=color_fill,
                    line=dict(color=color_line, width=1.8),
                    mode="lines",
                    showlegend=False,
                    hovertext=hover,
                    hoverinfo="text",
                )
            )

        if show_values and max_val > 1e-4:
            # Danh sách ứng viên: (priority, abs_val, x_lbl, y_lbl, val)
            candidates: List[Tuple[int, float, float, float, float]] = []
            dir_sgn = -1.0 if diagram_type == "M" else 1.0
            pad_n = max(0.42, 0.024 * W)

            def _pt_offset(bx: float, by: float, nx_v: float, ny_v: float, val: float) -> Tuple[float, float]:
                sgn = (1.0 if val >= 0.0 else -1.0) * dir_sgn
                return (
                    bx + dir_sgn * nx_v * val * scale + sgn * nx_v * pad_n,
                    by + dir_sgn * ny_v * val * scale + sgn * ny_v * pad_n,
                )

            for g_code, seg_items in by_grp.items():
                if not seg_items:
                    continue
                # 1. Đầu bắt đầu nhóm (chân cột / đầu nách) & đầu kết thúc nhóm (đỉnh cột / đỉnh mái)
                s_first, nxf, nyf, v0f, _, _ = seg_items[0]
                s_last, nxl, nyl, _, _, v1l = seg_items[-1]
                if abs(v0f) >= 0.04 * max_val:
                    lx, ly = _pt_offset(s_first.x_i, s_first.y_i, nxf, nyf, v0f)
                    candidates.append((2, abs(v0f), lx, ly, v0f))
                if abs(v1l) >= 0.04 * max_val:
                    lx, ly = _pt_offset(s_last.x_j, s_last.y_j, nxl, nyl, v1l)
                    candidates.append((2, abs(v1l), lx, ly, v1l))

                # 2. Cực trị dương & cực trị âm lớn nhất trong nhóm (bắt trọn mô-men nhịp kèo, nách, đỉnh)
                best_pos = max(seg_items, key=lambda it: max(it[3], it[4], it[5]))
                best_neg = min(seg_items, key=lambda it: min(it[3], it[4], it[5]))
                for item, pick_pos in ((best_pos, True), (best_neg, False)):
                    sg, nx_i, ny_i, vi, vm_i, vj = item
                    pts_v = [
                        (sg.x_i, sg.y_i, vi),
                        (0.5 * (sg.x_i + sg.x_j), 0.5 * (sg.y_i + sg.y_j), vm_i),
                        (sg.x_j, sg.y_j, vj),
                    ]
                    bx, by, bv = max(pts_v, key=lambda t: t[2]) if pick_pos else min(pts_v, key=lambda t: t[2])
                    if abs(bv) >= 0.06 * max_val:
                        lx, ly = _pt_offset(bx, by, nx_i, ny_i, bv)
                        candidates.append((3, abs(bv), lx, ly, bv))

            # Sắp ưu tiên cực trị cao nhất trước + lọc chống chồng chữ (nhãn chữ đậm sạch không khung bao)
            candidates.sort(key=lambda t: (t[0], t[1]), reverse=True)
            placed: List[Tuple[float, float]] = []
            min_dist = max(1.35, 0.072 * W)
            for _, _, lx, ly, val in candidates:
                if any(math.hypot(lx - px0, ly - py0) < min_dist for px0, py0 in placed):
                    continue
                placed.append((lx, ly))
                fig.add_annotation(
                    x=lx,
                    y=ly,
                    text=f"<b>{val:+.1f}</b>",
                    showarrow=False,
                    font=dict(size=10.5, color=color_line),
                )
                if len(placed) >= 18:
                    break

        lbl_map = {"M": "Mô-men uốn M (kN·m)", "V": "Lực cắt V (kN)", "N": "Lực dọc N (kN, +Nén / -Kéo)"}
        title_txt = f"Biểu đồ {lbl_map[diagram_type]} — Tổ hợp {combo_code} (Cực đại = {max_val:.1f} {unit})"

    fig.update_layout(
        title=dict(text=title_txt, font=dict(size=13.5, color=c["text"])),
        paper_bgcolor=c["paper_bg"],
        plot_bgcolor=c["plot_bg"],
        font=dict(color=c["text"]),
        height=440,
        margin=dict(l=35, r=30, t=48, b=35),
        xaxis=dict(title="Phương ngang X (m)", gridcolor=c["grid"], range=[-4.2, W + 4.2], zeroline=False),
        yaxis=dict(title="Cao độ Z (m)", gridcolor=c["grid"], range=[-1.8, Hr + 4.2], scaleanchor="x", scaleratio=1.0, zeroline=False),
    )
    return fig


def plot_zamil_dc_ratio_map(fem_result: Dict[str, Any], design_result: Dict[str, Any]) -> go.Figure:
    """Vẽ sơ đồ màu tỷ số ứng suất D/C (TCVN 5575:2024) trực tiếp lên từng đoạn vát Khung Zamil."""
    c = _theme_colors()
    mesh = fem_result["mesh"]
    geom = mesh["geom"]
    W = geom["total_width_m"]
    Hr = geom["ridge_height_m"]
    chk_map = {r["seg_id"]: r for r in design_result["segment_checks"]}

    fig = go.Figure()
    for seg in mesh["segments"]:
        rec = chk_map[seg.seg_id]
        dc = float(rec["dc_ratio"])
        if (not rec["ok"]) or dc > 1.0:
            col = "#EF4444"
        elif dc > 0.85:
            col = "#F59E0B"
        else:
            col = "#10B981"
        fig.add_trace(
            go.Scatter(
                x=[seg.x_i, seg.x_j],
                y=[seg.y_i, seg.y_j],
                mode="lines",
                line=dict(color=col, width=7.5),
                showlegend=False,
                hovertext=(
                    f"<b>{seg.seg_id}</b> ({rec['section_label']})<br>"
                    f"D/C = {dc:.3f} ({rec['status']}) — {rec['gov_mode']} [{rec['gov_combo']}]<br>"
                    f"N={rec['N_kN']:.1f} kN | M={rec['M_kNm']:.1f} kN·m | V={rec['V_kN']:.1f} kN"
                ),
                hoverinfo="text",
            )
        )
        # Ghi nhanh nhãn D/C ở giữa mỗi đoạn lớn tiêu biểu (đoạn 1 và đoạn 4)
        if seg.seg_id.endswith(("-1", "-4")):
            mx, my = 0.5 * (seg.x_i + seg.x_j), 0.5 * (seg.y_i + seg.y_j)
            fig.add_annotation(
                x=mx, y=my + 0.45,
                text=f"{dc:.2f}",
                showarrow=False,
                font=dict(size=9.5, color=col),
            )

    fig.update_layout(
        title=dict(
            text=f"Bản đồ Tỷ số Ứng suất D/C theo TCVN 5575:2024 (Xanh ≤0.85 • Vàng 0.85–1.00 • Đỏ >1.00 | Max D/C = {design_result['max_dc_ratio']:.3f})",
            font=dict(size=13, color=c["text"]),
        ),
        paper_bgcolor=c["paper_bg"],
        plot_bgcolor=c["plot_bg"],
        font=dict(color=c["text"]),
        height=410,
        margin=dict(l=35, r=30, t=48, b=35),
        xaxis=dict(title="Phương ngang X (m)", gridcolor=c["grid"], range=[-2.5, W + 2.5], zeroline=False),
        yaxis=dict(title="Cao độ Z (m)", gridcolor=c["grid"], range=[-1.2, Hr + 2.2], scaleanchor="x", scaleratio=1.0, zeroline=False),
    )
    return fig
