"""Vẽ sơ đồ, mặt cắt Cầu thang bộ và chi tiết kết cấu Móng 2D."""

import math
from typing import Any, Dict, List, Tuple

import plotly.graph_objects as go

from core.design.foundation_design import ensure_pile_cap_cage_fields
from core.design.rebar_user_check import parse_mesh_label
from models.project_model import ProjectInfo, get_effective_tie_beam_dims

from ui.components.rebar_drawings_common import _append_cad_dim_h, _append_cad_dim_v, _append_cad_level_mark, _extract_col_neck, _palette


def plot_stair_rebar_plan_2d(info: ProjectInfo, stair_rec: Dict[str, Any], dark_bg: bool = False) -> go.Figure:
    """
    Vẽ Bản vẽ Mặt bằng Kết cấu & Bố trí Cốt thép Cầu thang chuẩn CAD TCVN:
    - Hệ dầm đỡ bản thang (Dầm chân thang, Dầm chiếu nghỉ DCN, Dầm đỉnh thang).
    - Bố trí đầy đủ ký hiệu thép lớp dưới chịu lực ① (nét liền đậm + vạch phân bố),
      thép mũ gối lớp trên ③ (nét đứt vươn L/4 tại các gối dầm), thép phân bố ngang ④.
    - Hướng đi lên, số bậc, tuyến cắt 1-1 khớp với Mặt cắt dọc và chuỗi kích thước CAD (mm).
    """
    p = _palette(dark_bg)
    stype = str(stair_rec.get("stair_type_code", "2_ve_chu_U"))
    sname = str(stair_rec.get("stair_type_name", "Thang 2 vế chữ U"))
    fw = max(0.85, float(stair_rec.get("flight_width_m", 1.05) or 1.05))
    lw = max(0.90, float(stair_rec.get("landing_width_m", 1.10) or 1.10))
    run = max(1.60, float(stair_rec.get("flight_run_m", 2.40) or 2.40))
    gap = 0.20
    beam_w = 0.22
    has_dcn = bool(stair_rec.get("has_landing_beam", True))
    dcn_size = str(stair_rec.get("landing_beam_size", "200×300"))
    bot_lbl = str(stair_rec.get("main_bot_label", "Ø10a120"))
    top_lbl = str(stair_rec.get("top_sup_label", "Ø10a150"))
    dist_lbl = str(stair_rec.get("dist_rebar_label", "Ø8a200"))
    n_f1 = max(5, int(stair_rec.get("flight1_steps", round(int(stair_rec.get("total_steps", 21) or 21) / 2.0))))
    waist_mm = int(stair_rec.get("waist_thickness_mm", info.stairwell.waist_mm or 120))

    fig = go.Figure()
    shapes: List[Dict[str, Any]] = []
    annots: List[Dict[str, Any]] = []
    tread_x: List[Any] = []
    tread_y: List[Any] = []
    bot_x: List[Any] = []
    bot_y: List[Any] = []
    top_x: List[Any] = []
    top_y: List[Any] = []
    dist_x: List[Any] = []
    dist_y: List[Any] = []

    def _add_beam_rect(x0: float, y0: float, x1: float, y1: float) -> None:
        shapes.append(
            dict(
                type="rect",
                x0=x0, y0=y0, x1=x1, y1=y1,
                line=dict(color=p["stirrup"], width=1.6),
                fillcolor="rgba(34,197,94,0.22)" if dark_bg else "rgba(22,163,74,0.16)",
                layer="below",
            )
        )

    def _add_flight_treads(x0: float, y0: float, x1: float, y1: float, horiz_dir: bool, n_lines: int = 8) -> None:
        shapes.append(dict(type="rect", x0=x0, y0=y0, x1=x1, y1=y1, line=dict(color=p["conc_line"], width=1.5), fillcolor=p["conc_fill"], layer="below"))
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

    def _add_rebar_symbol_h(x0: float, x1: float, y_mid: float, span_w: float, is_top: bool = False) -> None:
        tx, ty = (top_x, top_y) if is_top else (bot_x, bot_y)
        hk = 0.09
        tx.extend([x0 + hk, x0, x1, x1 - hk, None])
        ty.extend([y_mid + hk, y_mid, y_mid, y_mid + hk, None])
        xm = 0.5 * (x0 + x1)
        dist_x.extend([xm, xm, None])
        dist_y.extend([y_mid - 0.36 * span_w, y_mid + 0.36 * span_w, None])

    def _add_rebar_symbol_v(y0: float, y1: float, x_mid: float, span_w: float, is_top: bool = False) -> None:
        tx, ty = (top_x, top_y) if is_top else (bot_x, bot_y)
        hk = 0.09
        tx.extend([x_mid + hk, x_mid, x_mid, x_mid + hk, None])
        ty.extend([y0 + hk, y0, y1, y1 - hk, None])
        ym = 0.5 * (y0 + y1)
        dist_x.extend([x_mid - 0.36 * span_w, x_mid + 0.36 * span_w, None])
        dist_y.extend([ym, ym, None])

    if stype == "1_ve_thang":
        _add_beam_rect(-beam_w, 0.0, 0.0, fw)
        _add_beam_rect(run, 0.0, run + beam_w, fw)
        _add_flight_treads(0.0, 0.0, run, fw, True, max(8, min(16, int(stair_rec.get("total_steps", 17) or 17))))
        _add_rebar_symbol_h(-0.14, run + 0.14, fw * 0.35, fw, is_top=False)
        _add_rebar_symbol_h(-0.14, run * 0.28, fw * 0.68, fw * 0.6, is_top=True)
        _add_rebar_symbol_h(run * 0.72, run + 0.14, fw * 0.68, fw * 0.6, is_top=True)
        _add_rebar_symbol_v(0.06, fw - 0.06, run * 0.50, run * 0.75, is_top=False)
        shapes.append(dict(type="line", x0=-0.35, y0=fw * 0.50, x1=run + 0.35, y1=fw * 0.50, line=dict(color=p["warn"], width=1.6, dash="dashdot")))
        annots.extend([
            dict(x=-0.38, y=fw * 0.50, text="<b>1</b>", showarrow=False, font=dict(size=10, color=p["warn"])),
            dict(x=run + 0.38, y=fw * 0.50, text="<b>1</b>", showarrow=False, font=dict(size=10, color=p["warn"])),
            dict(x=run * 0.50, y=fw * 0.20, text=f"<b>① {bot_lbl}</b> (Dưới)", showarrow=False, font=dict(size=9, color=p["main_bar"]), bgcolor=p["label_bg"], borderpad=2),
            dict(x=run * 0.16, y=fw * 0.80, text=f"<b>③ {top_lbl}</b> (Mũ L/4)", showarrow=False, font=dict(size=8.5, color=p["extra_bar"]), bgcolor=p["label_bg"], borderpad=1.5),
            dict(x=run * 0.84, y=fw * 0.80, text=f"<b>③ {top_lbl}</b>", showarrow=False, font=dict(size=8.5, color=p["extra_bar"]), bgcolor=p["label_bg"], borderpad=1.5),
            dict(x=-beam_w * 0.5, y=fw + 0.15, text="<b>Dầm sàn dưới</b>", showarrow=False, font=dict(size=8.5, color=p["stirrup"])),
            dict(x=run + beam_w * 0.5, y=fw + 0.15, text="<b>Dầm sàn trên</b>", showarrow=False, font=dict(size=8.5, color=p["stirrup"])),
        ])
        _append_cad_dim_h(shapes, annots, 0.0, run, -0.28, -0.05, f"L_vế = {int(round(run*1000))}", p["txt"], tick=0.05, font_size=8.8)
        _append_cad_dim_v(shapes, annots, 0.0, fw, run + beam_w + 0.25, run + beam_w + 0.04, f"B = {int(round(fw*1000))}", p["txt"], tick=0.05, font_size=8.8)
        xr, yr = [-0.55, run + beam_w + 0.65], [-0.55, fw + 0.50]

    elif stype == "2_ve_chu_L":
        l_cn = max(lw, fw)
        _add_beam_rect(-beam_w, 0.0, 0.0, fw)
        _add_beam_rect(run + l_cn, 0.0, run + l_cn + beam_w, l_cn)
        _add_beam_rect(run, l_cn + run * 0.85, run + fw, l_cn + run * 0.85 + beam_w)
        _add_flight_treads(0.0, 0.0, run, fw, True, max(6, n_f1))
        shapes.append(dict(type="rect", x0=run, y0=0.0, x1=run + l_cn, y1=l_cn, line=dict(color=p["extra_bar"], width=1.6), fillcolor=p["conc_fill"], layer="below"))
        _add_flight_treads(run, l_cn, run + fw, l_cn + run * 0.85, False, max(6, n_f1))
        _add_rebar_symbol_h(-0.14, run + l_cn + 0.14, fw * 0.42, fw, is_top=False)
        _add_rebar_symbol_h(-0.14, run * 0.30, fw * 0.72, fw * 0.55, is_top=True)
        _add_rebar_symbol_h(run + l_cn * 0.35, run + l_cn + 0.14, fw * 0.72, fw * 0.55, is_top=True)
        _add_rebar_symbol_v(0.08, l_cn + run * 0.85 + 0.14, run + fw * 0.42, fw, is_top=False)
        _add_rebar_symbol_v(l_cn + run * 0.58, l_cn + run * 0.85 + 0.14, run + fw * 0.72, fw * 0.55, is_top=True)
        shapes.append(dict(type="line", x0=-0.35, y0=fw * 0.50, x1=run + l_cn + 0.35, y1=fw * 0.50, line=dict(color=p["warn"], width=1.5, dash="dashdot")))
        annots.extend([
            dict(x=run * 0.50, y=fw * 0.24, text=f"<b>Vế 1 ➜</b> | ① {bot_lbl}", showarrow=False, font=dict(size=8.8, color=p["main_bar"]), bgcolor=p["label_bg"], borderpad=2),
            dict(x=run + l_cn * 0.50, y=l_cn * 0.50, text=f"<b>CN góc 2P</b><br>①② {bot_lbl}", showarrow=False, font=dict(size=8.5, color=p["extra_bar"]), bgcolor=p["label_bg"], borderpad=2),
            dict(x=run + fw * 0.50, y=l_cn + run * 0.42, text=f"<b>Vế 2 ⬆</b><br>① {bot_lbl}", showarrow=False, font=dict(size=8.8, color=p["main_bar"]), bgcolor=p["label_bg"], borderpad=2),
        ])
        _append_cad_dim_h(shapes, annots, 0.0, run, -0.28, -0.05, f"{int(round(run*1000))}", p["txt"], tick=0.05, font_size=8.5)
        _append_cad_dim_h(shapes, annots, run, run + l_cn, -0.28, -0.05, f"{int(round(l_cn*1000))}", p["dim"], tick=0.05, font_size=8.5)
        xr, yr = [-0.55, run + l_cn + beam_w + 0.55], [-0.55, l_cn + run * 0.85 + beam_w + 0.45]

    elif stype == "3_ve_chu_U":
        w_mid = max(1.1, float(stair_rec.get("middle_flight_steps", 3) or 3) * 0.27)
        tot_w = 2.0 * fw + w_mid
        _add_beam_rect(-beam_w, 0.0, 0.0, tot_w)
        if has_dcn:
            _add_beam_rect(run + lw, 0.0, run + lw + beam_w, tot_w)
        _add_flight_treads(0.0, 0.0, run, fw, True, max(6, n_f1))
        shapes.append(dict(type="rect", x0=run, y0=0.0, x1=run + lw, y1=fw, line=dict(color=p["extra_bar"], width=1.6), fillcolor=p["conc_fill"], layer="below"))
        _add_flight_treads(run, fw, run + lw, fw + w_mid, False, 4)
        shapes.append(dict(type="rect", x0=run, y0=fw + w_mid, x1=run + lw, y1=tot_w, line=dict(color=p["extra_bar"], width=1.6), fillcolor=p["conc_fill"], layer="below"))
        _add_flight_treads(0.0, fw + w_mid, run, tot_w, True, max(6, n_f1))
        shapes.append(dict(type="rect", x0=0.0, y0=fw, x1=run, y1=fw + w_mid, line=dict(color=p["warn"], width=1.4, dash="dash"), fillcolor="rgba(245,158,11,0.10)"))
        _add_rebar_symbol_h(-0.14, run + lw + 0.14, fw * 0.40, fw, is_top=False)
        _add_rebar_symbol_h(-0.14, run * 0.28, fw * 0.72, fw * 0.55, is_top=True)
        _add_rebar_symbol_h(run + lw * 0.30, run + lw + 0.14, fw * 0.72, fw * 0.55, is_top=True)
        _add_rebar_symbol_h(-0.14, run + lw + 0.14, fw + w_mid + fw * 0.40, fw, is_top=False)
        _add_rebar_symbol_v(0.08, tot_w - 0.08, run + lw * 0.50, lw * 0.8, is_top=False)
        shapes.append(dict(type="line", x0=-0.35, y0=fw * 0.50, x1=run + lw + 0.35, y1=fw * 0.50, line=dict(color=p["warn"], width=1.5, dash="dashdot")))
        annots.extend([
            dict(x=run * 0.50, y=fw * 0.22, text=f"<b>Vế 1 ➜</b> | ① {bot_lbl}", showarrow=False, font=dict(size=8.8, color=p["main_bar"]), bgcolor=p["label_bg"], borderpad=2),
            dict(x=run + lw * 0.50, y=fw + w_mid * 0.50, text=f"<b>Vế 2 ⬆</b><br>① {bot_lbl}", showarrow=False, font=dict(size=8.5, color=p["main_bar"]), bgcolor=p["label_bg"], borderpad=2),
            dict(x=run * 0.50, y=fw + w_mid + fw * 0.65, text=f"<b>⬅ Vế 3</b> | ① {bot_lbl}", showarrow=False, font=dict(size=8.8, color=p["main_bar"]), bgcolor=p["label_bg"], borderpad=2),
            dict(x=run * 0.50, y=fw + w_mid * 0.50, text="<i>Giếng thang /<br>Thang máy</i>", showarrow=False, font=dict(size=8.5, color=p["warn"])),
        ])
        _append_cad_dim_h(shapes, annots, 0.0, run, -0.28, -0.05, f"{int(round(run*1000))}", p["txt"], tick=0.05, font_size=8.5)
        _append_cad_dim_h(shapes, annots, run, run + lw, -0.28, -0.05, f"{int(round(lw*1000))}", p["dim"], tick=0.05, font_size=8.5)
        _append_cad_dim_v(shapes, annots, 0.0, tot_w, run + lw + beam_w + 0.28, run + lw + beam_w + 0.04, f"{int(round(tot_w*1000))}", p["txt"], tick=0.05, font_size=8.5)
        xr, yr = [-0.55, run + lw + beam_w + 0.65], [-0.55, tot_w + 0.45]

    else:
        tot_w = 2.0 * fw + gap
        _add_beam_rect(-beam_w, 0.0, 0.0, tot_w)
        if has_dcn:
            _add_beam_rect(run + lw, 0.0, run + lw + beam_w, tot_w)
        _add_flight_treads(0.0, 0.0, run, fw, True, max(7, n_f1))
        _add_flight_treads(0.0, fw + gap, run, tot_w, True, max(7, n_f1))
        shapes.append(dict(type="rect", x0=run, y0=0.0, x1=run + lw, y1=tot_w, line=dict(color=p["extra_bar"], width=1.6), fillcolor=p["conc_fill"], layer="below"))
        shapes.append(dict(type="rect", x0=0.0, y0=fw, x1=run, y1=fw + gap, line=dict(color=p["dim"], width=1.0, dash="dot"), fillcolor="rgba(0,0,0,0)"))

        _add_rebar_symbol_h(-0.14, run + lw + 0.14, fw * 0.38, fw, is_top=False)
        _add_rebar_symbol_h(-0.14, run * 0.28, fw * 0.72, fw * 0.55, is_top=True)
        _add_rebar_symbol_h(run - 0.15, run + lw + 0.14, fw * 0.72, fw * 0.55, is_top=True)

        _add_rebar_symbol_h(-0.14, run + lw + 0.14, fw + gap + fw * 0.38, fw, is_top=False)
        _add_rebar_symbol_h(-0.14, run * 0.28, fw + gap + fw * 0.72, fw * 0.55, is_top=True)
        _add_rebar_symbol_h(run - 0.15, run + lw + 0.14, fw + gap + fw * 0.72, fw * 0.55, is_top=True)

        _add_rebar_symbol_v(0.08, tot_w - 0.08, run + lw * 0.52, lw * 0.80, is_top=False)

        shapes.append(dict(type="line", x0=-0.42, y0=fw * 0.52, x1=run + lw + beam_w + 0.36, y1=fw * 0.52, line=dict(color=p["warn"], width=1.6, dash="dashdot")))
        tag_z = " (Ziczac 2 lớp)" if stype == "ban_gap_khuc" else ""
        annots.extend([
            dict(x=-0.46, y=fw * 0.52, text="<b>1</b>", showarrow=False, font=dict(size=10.5, color=p["warn"])),
            dict(x=run + lw + beam_w + 0.40, y=fw * 0.52, text="<b>1</b>", showarrow=False, font=dict(size=10.5, color=p["warn"])),
            dict(x=run * 0.48, y=fw * 0.22, text=f"<b>Vế 1{tag_z} ➜</b>  ① {bot_lbl}", showarrow=False, font=dict(size=8.8, color=p["main_bar"]), bgcolor=p["label_bg"], borderpad=2),
            dict(x=run * 0.48, y=fw + gap + fw * 0.22, text=f"<b>⬅ Vế 2{tag_z}</b>  ① {bot_lbl}", showarrow=False, font=dict(size=8.8, color=p["main_bar"]), bgcolor=p["label_bg"], borderpad=2),
            dict(x=run * 0.16, y=fw + gap + fw * 0.84, text=f"<b>③ {top_lbl}</b> (Mũ L/4)", showarrow=False, font=dict(size=8.2, color=p["extra_bar"]), bgcolor=p["label_bg"], borderpad=1.5),
            dict(x=run + lw * 0.50, y=tot_w * 0.50, text=f"<b>Chiếu nghỉ</b><br>h={waist_mm}mm<br>④ {dist_lbl}", showarrow=False, font=dict(size=8.4, color=p["extra_bar"]), bgcolor=p["label_bg"], borderpad=2),
            dict(x=-beam_w * 0.5, y=tot_w + 0.16, text="<b>Dầm sàn</b>", showarrow=False, font=dict(size=8.4, color=p["stirrup"])),
            dict(x=run + lw + beam_w * 0.5, y=tot_w + 0.16, text=f"<b>DCN {dcn_size}</b>", showarrow=False, font=dict(size=8.4, color=p["stirrup"])),
        ])
        _append_cad_dim_h(shapes, annots, 0.0, run, -0.26, -0.05, f"L_vế = {int(round(run*1000))}", p["txt"], tick=0.05, font_size=8.6)
        _append_cad_dim_h(shapes, annots, run, run + lw, -0.26, -0.05, f"CN = {int(round(lw*1000))}", p["dim"], tick=0.05, font_size=8.6)
        _append_cad_dim_h(shapes, annots, 0.0, run + lw, -0.52, -0.26, f"L_tổng = {int(round((run + lw)*1000))}", p["txt"], tick=0.05, font_size=8.8)
        _append_cad_dim_v(shapes, annots, 0.0, fw, run + lw + beam_w + 0.24, run + lw + beam_w + 0.04, f"{int(round(fw*1000))}", p["dim"], tick=0.045, font_size=8.4)
        _append_cad_dim_v(shapes, annots, fw + gap, tot_w, run + lw + beam_w + 0.24, run + lw + beam_w + 0.04, f"{int(round(fw*1000))}", p["dim"], tick=0.045, font_size=8.4)
        _append_cad_dim_v(shapes, annots, 0.0, tot_w, run + lw + beam_w + 0.52, run + lw + beam_w + 0.24, f"B_ô = {int(round(tot_w*1000))}", p["txt"], tick=0.05, font_size=8.6)
        xr, yr = [-0.60, run + lw + beam_w + 0.78], [-0.72, tot_w + 0.42]

    if tread_x:
        fig.add_trace(go.Scatter(x=tread_x, y=tread_y, mode="lines", line=dict(color=p["dim"], width=0.95), showlegend=False, hoverinfo="skip"))
    if bot_x:
        fig.add_trace(go.Scatter(x=bot_x, y=bot_y, mode="lines", line=dict(color=p["main_bar"], width=2.4), name=f"① Thép chính dưới ({bot_lbl})", hoverinfo="skip"))
    if top_x:
        fig.add_trace(go.Scatter(x=top_x, y=top_y, mode="lines", line=dict(color=p["extra_bar"], width=2.1, dash="dash"), name=f"③ Thép mũ gối ({top_lbl})", hoverinfo="skip"))
    if dist_x:
        fig.add_trace(go.Scatter(x=dist_x, y=dist_y, mode="lines", line=dict(color=p["stirrup"], width=1.4, dash="dot"), name=f"④ Phạm vi phân bố ({dist_lbl})", hoverinfo="skip"))

    fig.update_layout(
        dragmode="pan",
        title=dict(text=f"Mặt bằng Kết cấu & Cốt thép Cầu thang — {sname} (Bản dày {waist_mm}mm)", font=dict(size=12.5, color=p["txt"])),
        shapes=shapes,
        annotations=annots,
        paper_bgcolor=p["bg"],
        plot_bgcolor=p["bg"],
        height=440,
        margin=dict(l=14, r=14, t=42, b=34),
        xaxis=dict(range=xr, showgrid=False, zeroline=False, showticklabels=False, scaleanchor="y", scaleratio=1),
        yaxis=dict(range=yr, showgrid=False, zeroline=False, showticklabels=False),
        legend=dict(orientation="h", yanchor="bottom", y=-0.14, xanchor="center", x=0.5, font=dict(size=9.2, color=p["txt"])),
    )
    return fig


def plot_stair_plan_schematic_2d(info: ProjectInfo, stair_rec: Dict[str, Any], dark_bg: bool = False) -> go.Figure:
    """Alias tương thích ngược: trả về Bản vẽ Mặt bằng Kết cấu & Cốt thép Cầu thang chuẩn CAD TCVN."""
    return plot_stair_rebar_plan_2d(info, stair_rec, dark_bg=dark_bg)


def plot_stair_section_2d(info: ProjectInfo, stair_rec: Dict[str, Any], dark_bg: bool = False) -> go.Figure:
    """
    Vẽ Mặt cắt dọc 1-1 bố trí cốt thép Cầu thang chuẩn bản vẽ CAD TCVN 5574:2018:
    - Tách thép tại góc lõm giao bản nghiêng – chiếu nghỉ trên đúng nguyên tắc cơ học kết cấu:
      + Thanh ① (lớp dưới bản nghiêng) chạy thẳng qua góc lõm lên mặt trên chiếu nghỉ trên & neo vào DCN.
      + Thanh ② (lớp dưới chiếu nghỉ trên) chạy thẳng ngang vào vùng nén của bản nghiêng một đoạn neo >= 40d.
      + Thanh ③ (thép mũ gối trên tại 2 gối dầm) vươn L/4 vào bản nghiêng, móc neo vào dầm đỡ.
      + Thanh ④ (thép phân bố ngang) đặt sát mặt trong lớp thép chính + thép dọc 2 dầm đỡ.
    """
    p = _palette(dark_bg)
    sw = info.stairwell
    stype = str(stair_rec.get("stair_type_code", "2_ve_chu_U"))
    sname = str(stair_rec.get("stair_type_name", "Thang 2 vế chữ U"))
    rise_m = float(stair_rec.get("step_rise_mm", 165) or 165) / 1000.0
    tread_m = float(stair_rec.get("step_tread_mm", 260) or 260) / 1000.0
    waist_m = max(0.10, float(stair_rec.get("waist_thickness_mm", sw.waist_mm or 120)) / 1000.0)
    l_land = max(0.0, float(stair_rec.get("landing_width_m", sw.landing_width_m or 1.10)))
    has_dcn = bool(stair_rec.get("has_landing_beam", True))
    dcn_h = max(0.28, float(stair_rec.get("landing_beam_h_mm", sw.landing_beam_h_mm or 300)) / 1000.0)
    dcn_b = 0.22
    bot_beam_h = max(0.30, float(info.preliminary.main_beam_h_mm or 400) / 1000.0)
    bot_beam_b = 0.22

    bot_lbl = str(stair_rec.get("main_bot_label", "Ø10a120"))
    top_lbl = str(stair_rec.get("top_sup_label", "Ø10a150"))
    dist_lbl = str(stair_rec.get("dist_rebar_label", "Ø8a200"))
    d_bot_mm, _ = parse_mesh_label(bot_lbl, 10, 120)
    l_an_m = max(0.42, 40.0 * d_bot_mm / 1000.0)

    if stype == "1_ve_thang":
        n_flight = max(8, min(18, int(stair_rec.get("total_steps", 19) or 19)))
        l_land_low = 0.55
        l_land_top = 0.55
    else:
        n_flight = max(5, min(14, int(stair_rec.get("flight1_steps", round(int(stair_rec.get("total_steps", 21) or 21) / 2.0)))))
        l_land_low = max(0.85, l_land * 0.85)
        l_land_top = max(0.95, l_land)

    run_x = n_flight * tread_m
    rise_y = n_flight * rise_m
    theta = math.atan2(rise_y, run_x)
    cos_t = max(math.cos(theta), 0.5)
    sin_t = math.sin(theta)
    wt_vert = waist_m / cos_t
    x_bend1 = l_land_low
    x_bend2 = l_land_low + run_x
    x_end = x_bend2 + l_land_top
    cov = 0.025

    fig = go.Figure()
    st_shapes: List[Dict[str, Any]] = []

    if stype == "ban_gap_khuc":
        top_x = [0.0, l_land_low]
        top_y = [0.0, 0.0]
        bot_x_rev = [bot_beam_b, l_land_low + waist_m]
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
        poly_x = top_x + bot_x_rev[::-1] + [bot_beam_b, 0.0, 0.0]
        poly_y = top_y + bot_y_rev[::-1] + [-bot_beam_h, -bot_beam_h, 0.0]
    else:
        poly_x = [0.0, x_bend1]
        poly_y = [0.0, 0.0]
        for i in range(n_flight):
            poly_x.extend([x_bend1 + i * tread_m, x_bend1 + (i + 1) * tread_m])
            poly_y.extend([(i + 1) * rise_m, (i + 1) * rise_m])
        tan_t = rise_y / max(run_x, 1e-6)
        x_int_low = x_bend1 + max(0.0, (wt_vert - waist_m) / max(tan_t, 1e-6))
        x_int_top = min(x_bend2 + max(0.0, (wt_vert - waist_m) / max(tan_t, 1e-6)), x_end - dcn_b - 0.02)
        poly_x.extend([x_end, x_end, x_end - dcn_b, x_end - dcn_b, x_int_top, x_int_low, bot_beam_b, bot_beam_b, 0.0, 0.0])
        poly_y.extend([rise_y, rise_y - dcn_h, rise_y - dcn_h, rise_y - waist_m, rise_y - waist_m, -waist_m, -waist_m, -bot_beam_h, -bot_beam_h, 0.0])

    fig.add_trace(
        go.Scatter(
            x=poly_x,
            y=poly_y,
            fill="toself",
            fillcolor=p["conc_fill"],
            line=dict(color=p["conc_line"], width=1.8),
            name="Bê tông bản thang & Dầm đỡ",
            hoverinfo="skip",
        )
    )

    st_shapes.append(dict(type="rect", x0=0.03, y0=-bot_beam_h + 0.03, x1=bot_beam_b - 0.03, y1=-0.03, line=dict(color=p["stirrup"], width=1.4)))
    st_shapes.append(dict(type="rect", x0=x_end - dcn_b + 0.03, y0=rise_y - dcn_h + 0.03, x1=x_end - 0.03, y1=rise_y - 0.03, line=dict(color=p["stirrup"], width=1.4)))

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
        zb_x.extend([x_end - 0.04, x_end - 0.04])
        zb_y.extend([rise_y - waist_m + cov, rise_y - cov])
        zt_x.extend([x_end - 0.04, x_end - 0.04])
        zt_y.extend([rise_y - cov, rise_y - dcn_h + cov])
        fig.add_trace(go.Scatter(x=zb_x, y=zb_y, mode="lines", line=dict(color=p["main_bar"], width=2.8), name=f"① Thép dưới ziczac ({bot_lbl})", hoverinfo="skip"))
        fig.add_trace(go.Scatter(x=zt_x, y=zt_y, mode="lines", line=dict(color=p["extra_bar"], width=2.6), name=f"③ Thép trên ziczac ({top_lbl})", hoverinfo="skip"))
        fig.add_trace(go.Scatter(x=dx_pts, y=dy_pts, mode="markers", marker=dict(size=5.5, color=p["stirrup"]), name=f"④ Đai kín & phân bố ({dist_lbl})", hoverinfo="skip"))
    else:
        tan_t = rise_y / max(run_x, 1e-6)
        c_off_vert = (waist_m - cov) / cos_t
        x_int_low_bar = x_bend1 + max(0.0, (c_off_vert - (waist_m - cov)) / max(tan_t, 1e-6))
        x_1_top_hit = min(x_bend1 + (rise_y - cov + c_off_vert) / max(tan_t, 1e-6), x_end - dcn_b - 0.08)

        fig.add_trace(
            go.Scatter(
                x=[0.05, 0.05, x_int_low_bar, x_1_top_hit, x_end - 0.05, x_end - 0.05],
                y=[-cov, -waist_m + cov, -waist_m + cov, rise_y - cov, rise_y - cov, rise_y - dcn_h + cov],
                mode="lines",
                line=dict(color=p["main_bar"], width=3.0),
                name=f"① Thép chính dưới bản nghiêng ({bot_lbl}) — tách góc lõm",
                hoverinfo="skip",
            )
        )

        x_2_anch = max(x_bend2 - l_an_m, x_bend1 + 0.35 * run_x)
        fig.add_trace(
            go.Scatter(
                x=[x_2_anch, x_end - 0.05, x_end - 0.05],
                y=[rise_y - waist_m + cov, rise_y - waist_m + cov, rise_y - cov - 0.02],
                mode="lines",
                line=dict(color="#38BDF8" if dark_bg else "#0284C7", width=2.8),
                name=f"② Thép dưới chiếu nghỉ trên neo ≥40d ({bot_lbl})",
                hoverinfo="skip",
            )
        )

        l_mu = max(0.55, 0.25 * run_x)
        x_3a_end = x_bend1 + l_mu * cos_t
        y_3a_end = l_mu * sin_t - cov
        fig.add_trace(
            go.Scatter(
                x=[0.05, 0.05, x_bend1, x_3a_end, x_3a_end],
                y=[-bot_beam_h + cov, -cov, -cov, y_3a_end, y_3a_end - waist_m + 2 * cov],
                mode="lines",
                line=dict(color=p["extra_bar"], width=2.6),
                name=f"③ Thép mũ gối trên L/4 ({top_lbl})",
                hoverinfo="skip",
            )
        )
        x_3b_start = x_bend2 - l_mu * cos_t
        y_3b_start = rise_y - l_mu * sin_t - cov
        fig.add_trace(
            go.Scatter(
                x=[x_3b_start, x_3b_start, x_bend2, x_end - 0.07, x_end - 0.07],
                y=[y_3b_start - waist_m + 2 * cov, y_3b_start, rise_y - cov - 0.015, rise_y - cov - 0.015, rise_y - dcn_h + cov],
                mode="lines",
                line=dict(color=p["extra_bar"], width=2.6, dash="dash"),
                showlegend=False,
                hoverinfo="skip",
            )
        )

        dx_pts, dy_pts = [], []
        for k in (1, 2, 3):
            xv = bot_beam_b + k * (x_int_low_bar - bot_beam_b) / 4.0
            dx_pts.append(xv)
            dy_pts.append(-waist_m + cov + 0.018)
        for k in range(1, 9):
            t = k / 9.0
            xv = x_int_low_bar + t * (x_1_top_hit - x_int_low_bar)
            yv = -waist_m + cov + t * (rise_y - cov - (-waist_m + cov)) + 0.022
            dx_pts.append(xv)
            dy_pts.append(yv)
        for k in (1, 2, 3):
            xv = x_bend2 + k * (x_end - dcn_b - x_bend2) / 4.0
            dx_pts.extend([xv, xv])
            dy_pts.extend([rise_y - waist_m + cov + 0.018, rise_y - cov - 0.022])
        dx_pts.extend([0.05, bot_beam_b - 0.05, 0.05, bot_beam_b - 0.05])
        dy_pts.extend([-0.05, -0.05, -bot_beam_h + 0.05, -bot_beam_h + 0.05])
        dx_pts.extend([x_end - dcn_b + 0.05, x_end - 0.05, x_end - dcn_b + 0.05, x_end - 0.05])
        dy_pts.extend([rise_y - 0.05, rise_y - 0.05, rise_y - dcn_h + 0.05, rise_y - dcn_h + 0.05])

        fig.add_trace(
            go.Scatter(
                x=dx_pts,
                y=dy_pts,
                mode="markers",
                marker=dict(size=5.8, color=p["stirrup"]),
                name=f"④ Thép phân bố ({dist_lbl}) & Thép dọc dầm",
                hoverinfo="skip",
            )
        )

    annots = [
        dict(
            x=x_bend1 + run_x * 0.48,
            y=rise_y * 0.44 - wt_vert - 0.14,
            text=f"<b>① {bot_lbl}</b> (Dưới chính) • <b>④ {dist_lbl}</b> (Phân bố)<br>Bản dày {int(waist_m * 1000)}mm | L_tt = {stair_rec.get('calc_span_m', 0)}m",
            showarrow=True,
            ax=28,
            ay=34,
            arrowcolor=p["main_bar"],
            font=dict(size=9.2, color=p["main_bar"]),
            bgcolor=p["label_bg"],
            borderpad=2.5,
        ),
        dict(
            x=x_bend2 - 0.05,
            y=rise_y - waist_m + 0.02,
            text=(
                "<b>⚠️ Đai kín góc gãy ziczac</b>"
                if stype == "ban_gap_khuc"
                else f"<b>⚠️ Tách thép góc lõm (TCVN)</b><br>① kéo lên mặt trên, ② neo ≥40d={int(round(l_an_m*1000))}mm"
            ),
            showarrow=True,
            ax=-58,
            ay=38,
            arrowcolor=p["warn"],
            font=dict(size=8.8, color=p["warn"]),
            bgcolor=p["label_bg"],
            borderpad=2.5,
        ),
        dict(
            x=x_bend1 + 0.12,
            y=0.02,
            text=f"<b>③ Mũ gối: {top_lbl}</b> (vươn L/4)",
            showarrow=True,
            ax=-36,
            ay=-34,
            arrowcolor=p["extra_bar"],
            font=dict(size=8.8, color=p["extra_bar"]),
            bgcolor=p["label_bg"],
            borderpad=2,
        ),
        dict(
            x=bot_beam_b * 0.5,
            y=-bot_beam_h - 0.06,
            text="<b>Dầm sàn dưới</b>",
            showarrow=False,
            font=dict(size=8.6, color=p["stirrup"]),
            bgcolor=p["label_bg"],
            borderpad=1.5,
        ),
        dict(
            x=x_end - dcn_b * 0.5,
            y=rise_y - dcn_h - 0.10,
            text=f"<b>{'DCN ' + str(stair_rec.get('landing_beam_size', '200×300')) if has_dcn else 'Dầm sàn trên'}</b>",
            showarrow=False,
            font=dict(size=8.6, color=p["stirrup"]),
            bgcolor=p["label_bg"],
            borderpad=1.5,
        ),
    ]

    y_st_dim1 = -max(wt_vert, bot_beam_h) - 0.24
    y_st_dim2 = y_st_dim1 - 0.24
    _append_cad_dim_h(st_shapes, annots, 0.0, x_bend1, y_st_dim1, -waist_m, f"{int(round(l_land_low * 1000))}", p["dim"], tick=0.045, font_size=8.5)
    _append_cad_dim_h(st_shapes, annots, x_bend1, x_bend2, y_st_dim1, -wt_vert, f"{n_flight}×{int(tread_m*1000)}={int(round(run_x * 1000))}", p["txt"], tick=0.045, font_size=8.6)
    _append_cad_dim_h(st_shapes, annots, x_bend2, x_end, y_st_dim1, rise_y - dcn_h, f"{int(round(l_land_top * 1000))}", p["dim"], tick=0.045, font_size=8.5)
    _append_cad_dim_h(st_shapes, annots, 0.0, x_end, y_st_dim2, y_st_dim1, f"L_tổng = {int(round(x_end * 1000))}", p["txt"], tick=0.05, font_size=8.8)
    _append_cad_dim_v(st_shapes, annots, 0.0, rise_y, x_end + 0.26, x_end + 0.04, f"H_vế = {int(round(rise_y * 1000))}", p["txt"], tick=0.05, font_size=8.6)

    _append_cad_level_mark(st_shapes, annots, 0.12, 0.0, "±0.000", p["dim"], size=0.075)
    _append_cad_level_mark(st_shapes, annots, x_end - l_land_top * 0.55, rise_y, f"+{rise_y:.3f}", p["dim"], size=0.075)

    fig.update_layout(
        dragmode="pan",
        title=dict(
            text=f"Mặt cắt dọc 1-1: {sname} ({n_flight} bậc/vế • {int(rise_m*1000)}×{int(tread_m*1000)}mm | Tách thép góc lõm TCVN)",
            font=dict(size=12.5, color=p["txt"]),
        ),
        shapes=st_shapes,
        annotations=annots,
        paper_bgcolor=p["bg"],
        plot_bgcolor=p["bg"],
        height=440,
        margin=dict(l=14, r=14, t=42, b=34),
        xaxis=dict(range=[-0.28, x_end + 0.55], showgrid=False, zeroline=False, showticklabels=False, scaleanchor="y", scaleratio=1),
        yaxis=dict(range=[y_st_dim2 - 0.22, rise_y + 0.42], showgrid=False, zeroline=False, showticklabels=False),
        legend=dict(orientation="h", yanchor="bottom", y=-0.14, xanchor="center", x=0.5, font=dict(size=9.2, color=p["txt"])),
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

