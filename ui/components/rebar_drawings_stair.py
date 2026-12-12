"""Vẽ Mặt bằng & Mặt cắt dọc bố trí cốt thép Cầu thang bộ 2D."""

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

    elif stype in ("3_ve_chu_U", "3_ve_chu_U_2cn_chia_bac", "3_ve_chu_U_1cn_chia_bac"):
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

    elif stype in ("thang_tron", "thang_xoan_oc"):
        is_sp = (stype == "thang_xoan_oc")
        r_out = max(1.15, float(stair_rec.get("well_width_m", 2.6) or 2.6) * 0.5)
        r_in = max(0.18, 0.16 * r_out) if is_sp else max(0.38, r_out - min(fw, 0.62 * r_out))
        n_st_d = max(12, min(24, int(stair_rec.get("total_steps", 21) or 21)))
        sweep_d = math.radians(315.0 if is_sp else 240.0)
        a0_d = -0.5 * math.pi
        # Vẽ vòng cung ngoài, vòng trong / trụ lõi và bậc rẽ quạt
        n_arc = 48
        arc_ox = [r_out * math.cos(a0_d + sweep_d * i / n_arc) for i in range(n_arc + 1)]
        arc_oy = [r_out * math.sin(a0_d + sweep_d * i / n_arc) for i in range(n_arc + 1)]
        arc_ix = [r_in * math.cos(a0_d + sweep_d * i / n_arc) for i in range(n_arc + 1)]
        arc_iy = [r_in * math.sin(a0_d + sweep_d * i / n_arc) for i in range(n_arc + 1)]
        tread_x.extend(arc_ox + [None] + arc_ix + [None])
        tread_y.extend(arc_oy + [None] + arc_iy + [None])
        for k_t in range(n_st_d + 1):
            ak = a0_d + sweep_d * k_t / n_st_d
            tread_x.extend([r_in * math.cos(ak), r_out * math.cos(ak), None])
            tread_y.extend([r_in * math.sin(ak), r_out * math.sin(ak), None])
        if is_sp:
            shapes.append(dict(type="circle", x0=-r_in, y0=-r_in, x1=r_in, y1=r_in, line=dict(color=p["stirrup"], width=2.2), fillcolor="rgba(34,197,94,0.28)")) 
        # Thép dọc cong chịu uốn/xoắn (①) và thép mũ/console (③)
        r_b1 = r_in + 0.35 * (r_out - r_in)
        r_b2 = r_in + 0.70 * (r_out - r_in)
        bot_x.extend([r_b1 * math.cos(a0_d + sweep_d * i / n_arc) for i in range(n_arc + 1)] + [None])
        bot_y.extend([r_b1 * math.sin(a0_d + sweep_d * i / n_arc) for i in range(n_arc + 1)] + [None])
        top_x.extend([r_b2 * math.cos(a0_d + sweep_d * i / n_arc) for i in range(n_arc + 1)] + [None])
        top_y.extend([r_b2 * math.sin(a0_d + sweep_d * i / n_arc) for i in range(n_arc + 1)] + [None])
        for k_r in (2, n_st_d // 2, n_st_d - 2):
            ak = a0_d + sweep_d * k_r / n_st_d
            dist_x.extend([r_in * math.cos(ak), r_out * math.cos(ak), None])
            dist_y.extend([r_in * math.sin(ak), r_out * math.sin(ak), None])
        annots.extend([
            dict(x=0.0, y=0.0, text=(f"<b>TRỤ LÕI<br>Ø{int(round(2*r_in*1000))}</b>" if is_sp else f"<b>LÒNG RỖNG<br>R={r_in:.2f}m</b>"), showarrow=False, font=dict(size=8.4, color=p["stirrup"] if is_sp else p["warn"]), bgcolor=p["label_bg"], borderpad=2),
            dict(x=0.0, y=-r_out - 0.25, text=f"<b>CT (Chân thang) • ① {bot_lbl} • ③ {top_lbl} • ④ {dist_lbl}</b>", showarrow=False, font=dict(size=8.6, color=p["main_bar"]), bgcolor=p["label_bg"], borderpad=2),
            dict(x=0.0, y=r_out + 0.24, text=f"<b>{sname} (R_ngoài={r_out:.2f}m • DT đỉnh thang)</b>", showarrow=False, font=dict(size=8.8, color=p["txt"])),
        ])
        _append_cad_dim_h(shapes, annots, -r_out, r_out, -r_out - 0.52, -r_out - 0.06, f"D_ngoài = {int(round(2*r_out*1000))}", p["txt"], tick=0.05, font_size=8.6)
        xr, yr = [-r_out - 0.55, r_out + 0.55], [-r_out - 0.75, r_out + 0.52]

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

