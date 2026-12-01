"""Vẽ sơ đồ, mặt cắt Cầu thang bộ và chi tiết kết cấu Móng 2D."""

import math
from typing import Any, Dict, List, Tuple

import plotly.graph_objects as go

from core.design.foundation_design import ensure_pile_cap_cage_fields
from core.design.rebar_user_check import parse_mesh_label
from models.project_model import ProjectInfo, get_effective_tie_beam_dims

from ui.components.rebar_drawings_common import _append_cad_dim_h, _append_cad_dim_v, _append_cad_level_mark, _extract_col_neck, _palette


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
