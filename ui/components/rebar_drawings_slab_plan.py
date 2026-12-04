"""Vẽ Mặt bằng bố trí cốt thép bản sàn 2D chuẩn CAD."""

from typing import Any, Dict, List, Optional, Tuple
import plotly.graph_objects as go
from core.cad.plan_detailing_specs import build_slab_plan_spec
from models.project_model import ProjectInfo
from ui.components.rebar_drawings_common import _append_axis_circle, _append_cad_dim_h, _append_cad_dim_v, _append_cad_level_mark, _extract_slab_panels_map, _lookup_story_beam_dims_mm, _palette, _pick_stronger_rebar_label, _round_up_50_mm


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

    def _subtract_interval_1d(a: float, b: float, cut_a: float, cut_b: float, min_len: float = 0.22) -> List[Tuple[float, float]]:
        if cut_b <= a or cut_a >= b:
            return [(a, b)] if (b - a) >= min_len else []
        out: List[Tuple[float, float]] = []
        if cut_a - a >= min_len:
            out.append((a, cut_a))
        if b - cut_b >= min_len:
            out.append((cut_b, b))
        return out

    def _intersect_intervals_1d(
        segs_a: List[Tuple[float, float]], segs_b: List[Tuple[float, float]], min_len: float = 0.22
    ) -> List[Tuple[float, float]]:
        out: List[Tuple[float, float]] = []
        for a0, a1 in segs_a:
            for b0, b1 in segs_b:
                lo, hi = max(a0, b0), min(a1, b1)
                if hi - lo >= min_len:
                    out.append((lo, hi))
        return out

    def _pick_coord_in_segs(segs: List[Tuple[float, float]], pref: float, frac: float = 0.62) -> Optional[float]:
        if not segs:
            return None
        for s0, s1 in segs:
            pad = min(0.14, 0.18 * (s1 - s0))
            if (s0 + pad) <= pref <= (s1 - pad):
                return pref
        best = max(segs, key=lambda it: it[1] - it[0])
        return best[0] + frac * (best[1] - best[0])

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
            free_edges = binfo.get("free_edges") or []

            # Lỗ cầu thang + thép gia cường mép lỗ 2Ø12 (chỉ vẽ tại các mép cắt qua bản sàn thực tế)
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
                ov = 0.40
                for fe in free_edges:
                    if fe["orientation"] == "Y":
                        gx = fe["x0"] + 0.07 * float(fe["outward_dir"])
                        gy0 = max(0.0, fe["y0"] - ov)
                        gy1 = min(l_tot, fe["y1"] + ov)
                        aux_x.extend([gx, gx, None])
                        aux_y.extend([gy0, gy1, None])
                    else:
                        gy = fe["y0"] + 0.07 * float(fe["outward_dir"])
                        gx0 = max(0.0, fe["x0"] - ov)
                        gx1 = min(w_tot, fe["x1"] + ov)
                        aux_x.extend([gx0, gx1, None])
                        aux_y.extend([gy, gy, None])
                sw_lbl = "<b>Ô THANG</b><br>GC mép 2Ø12" if free_edges else "<b>Ô THANG</b>"
                annots.append(
                    dict(
                        x=0.5 * (rx0 + rx1),
                        y=0.5 * (ry0 + ry1),
                        text=sw_lbl,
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
            rem_rect = binfo.get("rem_rect") or (x0, y0, x1, y1)
            sx0, sy0, sx1, sy1 = rem_rect
            slx, sly = max(0.25, sx1 - sx0), max(0.25, sy1 - sy0)
            scx, scy = 0.5 * (sx0 + sx1), 0.5 * (sy0 + sy1)

            # Nhãn ô sàn đặt tại tâm vùng bản sàn đặc còn lại (tránh đè lên Ô THANG)
            annots.append(
                dict(
                    x=scx,
                    y=scy + 0.05,
                    text=f"<b>{pid}</b> (h={h_s})",
                    showarrow=False,
                    font=dict(size=9.2 if sw_rect else 9.4, color=p["txt"]),
                    bgcolor=p["label_bg"],
                    bordercolor=p["conc_line"],
                    borderwidth=0.7,
                    borderpad=2.0,
                )
            )

            # Thép lớp dưới: cắt bỏ hoàn toàn khỏi vùng lỗ mở cầu thang sw_rect
            if show_bot:
                if sw_rect is not None and not binfo.get("is_strip_cut", False):
                    rx0, ry0, rx1, ry1 = sw_rect
                    y_free = _subtract_interval_1d(y0, y1, ry0, ry1, min_len=0.55)
                    x_free = _subtract_interval_1d(x0, x1, rx0, rx1, min_len=0.55)
                    y_bx = _pick_coord_in_segs(y_free, y0 + ly * 0.34, frac=0.45) or (sy0 + sly * 0.34)
                    x_by = _pick_coord_in_segs(x_free, x0 + lx * 0.34, frac=0.45) or (sx0 + slx * 0.34)
                    segs_x = (
                        _subtract_interval_1d(x0, x1, rx0 - 0.04, rx1 + 0.04, min_len=0.30)
                        if (ry0 - 0.05 <= y_bx <= ry1 + 0.05)
                        else [(x0, x1)]
                    )
                    segs_y = (
                        _subtract_interval_1d(y0, y1, ry0 - 0.04, ry1 + 0.04, min_len=0.30)
                        if (rx0 - 0.05 <= x_by <= rx1 + 0.05)
                        else [(y0, y1)]
                    )
                else:
                    y_bx = sy0 + sly * 0.34
                    x_by = sx0 + slx * 0.34
                    segs_x = [(sx0, sx1)]
                    segs_y = [(sy0, sy1)]

                hk_x = min(hook_bot, slx * 0.22)
                hk_y = min(hook_bot, sly * 0.22)
                for ax0, ax1 in segs_x:
                    bot_x.extend([ax0 + hk_x * 0.85, ax0, ax1, ax1 - hk_x * 0.85, None])
                    bot_y.extend([y_bx + hk_x * 0.85, y_bx, y_bx, y_bx + hk_x * 0.85, None])
                for ay0, ay1 in segs_y:
                    bot_x.extend([x_by - hk_y * 0.85, x_by, x_by, x_by - hk_y * 0.85, None])
                    bot_y.extend([ay0 + hk_y * 0.85, ay0, ay1, ay1 - hk_y * 0.85, None])

                if segs_x:
                    main_sx = max(segs_x, key=lambda it: it[1] - it[0])
                    annots.append(
                        dict(
                            x=main_sx[0] + (main_sx[1] - main_sx[0]) * (0.52 if sw_rect else 0.62),
                            y=y_bx - 0.22,
                            text=f"<b>① {binfo['bot_x']}</b>",
                            showarrow=False,
                            font=dict(size=8.3 if sw_rect else 8.6, color=p["main_bar"]),
                            bgcolor=p["label_bg"],
                            borderpad=1.0,
                        )
                    )
                if segs_y:
                    main_sy = max(segs_y, key=lambda it: it[1] - it[0])
                    annots.append(
                        dict(
                            x=x_by - 0.22,
                            y=main_sy[0] + (main_sy[1] - main_sy[0]) * 0.64,
                            text=f"<b>② {binfo['bot_y']}</b>",
                            textangle=-90,
                            showarrow=False,
                            font=dict(size=8.3 if sw_rect else 8.6, color=p["main_bar"]),
                            bgcolor=p["label_bg"],
                            borderpad=1.0,
                        )
                    )

    # 4. Vẽ Thép lớp trên — Mũ gối L/4 chuẩn TCVN (vắt liên tục qua gối giữa, cắt/dời tránh lỗ thang)
    if show_top:
        # 4a. Mũ gối phương X (nằm trên các dầm dọc tại x_coords[ix_ax])
        for iy, ly in enumerate(y_spans):
            y0, y1 = y_coords[iy], y_coords[iy + 1]
            y_m_pref = y0 + ly * 0.68
            for ix_ax, xc in enumerate(x_coords):
                left_b = bay_map.get((ix_ax - 1, iy)) if ix_ax > 0 else None
                right_b = bay_map.get((ix_ax, iy)) if ix_ax < len(x_spans) else None
                has_l = bool(left_b and left_b["has_slab"])
                has_r = bool(right_b and right_b["has_slab"])
                if not has_l and not has_r:
                    continue

                segs_l = [(y0, y1)] if has_l else []
                if has_l and left_b.get("sw_rect") is not None:
                    rx0, ry0, rx1, ry1 = left_b["sw_rect"]
                    if rx1 >= xc - 0.08:
                        segs_l = _subtract_interval_1d(y0, y1, ry0, ry1, min_len=0.35)
                segs_r = [(y0, y1)] if has_r else []
                if has_r and right_b.get("sw_rect") is not None:
                    rx0, ry0, rx1, ry1 = right_b["sw_rect"]
                    if rx0 <= xc + 0.08:
                        segs_r = _subtract_interval_1d(y0, y1, ry0, ry1, min_len=0.35)

                has_l = bool(segs_l)
                has_r = bool(segs_r)
                if not has_l and not has_r:
                    continue

                common_y = _intersect_intervals_1d(segs_l, segs_r, min_len=0.30) if (has_l and has_r) else (segs_r if has_r else segs_l)
                if not common_y:
                    if segs_r and (not segs_l or max(b - a for a, b in segs_r) >= max(b - a for a, b in segs_l)):
                        has_l = False
                        common_y = segs_r
                    else:
                        has_r = False
                        common_y = segs_l

                y_m = _pick_coord_in_segs(common_y, y_m_pref, frac=0.65)
                if y_m is None:
                    continue

                cap_l = 0.0
                cap_l_mm = 0
                if has_l:
                    span_l_eff = float(left_b.get("design_lx_m") or x_spans[ix_ax - 1])
                    cap_l_mm = _round_up_50_mm(span_l_eff / 4.0)
                    cap_l = min(span_l_eff * 0.34, cap_l_mm / 1000.0)
                    if left_b.get("sw_rect") is not None:
                        rx0, ry0, rx1, ry1 = left_b["sw_rect"]
                        if ry0 - 0.05 <= y_m <= ry1 + 0.05 and rx1 < xc - 0.08:
                            max_l = max(0.0, xc - rx1 - 0.06)
                            cap_l = min(cap_l, max_l)
                            cap_l_mm = int(round(cap_l * 1000.0 / 50.0) * 50)
                    if cap_l < 0.22:
                        has_l = False

                cap_r = 0.0
                cap_r_mm = 0
                if has_r:
                    span_r_eff = float(right_b.get("design_lx_m") or x_spans[ix_ax])
                    cap_r_mm = _round_up_50_mm(span_r_eff / 4.0)
                    cap_r = min(span_r_eff * 0.34, cap_r_mm / 1000.0)
                    if right_b.get("sw_rect") is not None:
                        rx0, ry0, rx1, ry1 = right_b["sw_rect"]
                        if ry0 - 0.05 <= y_m <= ry1 + 0.05 and rx0 > xc + 0.08:
                            max_r = max(0.0, rx0 - xc - 0.06)
                            cap_r = min(cap_r, max_r)
                            cap_r_mm = int(round(cap_r * 1000.0 / 50.0) * 50)
                    if cap_r < 0.22:
                        has_r = False

                if not has_l and not has_r:
                    continue

                if has_l and has_r:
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
                    top_x.extend([xc - cap_l, xc - cap_l, xc, xc, None])
                    top_y.extend([y_m - hook_top, y_m, y_m, y_m - hook_top, None])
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
            x_m_pref = x0 + lx * 0.72
            for iy_ax, yc in enumerate(y_coords):
                bot_b = bay_map.get((ix, iy_ax - 1)) if iy_ax > 0 else None
                top_b = bay_map.get((ix, iy_ax)) if iy_ax < len(y_spans) else None
                has_b = bool(bot_b and bot_b["has_slab"])
                has_t = bool(top_b and top_b["has_slab"])
                if not has_b and not has_t:
                    continue

                segs_b = [(x0, x1)] if has_b else []
                if has_b and bot_b.get("sw_rect") is not None:
                    rx0, ry0, rx1, ry1 = bot_b["sw_rect"]
                    if ry1 >= yc - 0.08:
                        segs_b = _subtract_interval_1d(x0, x1, rx0, rx1, min_len=0.35)
                segs_t = [(x0, x1)] if has_t else []
                if has_t and top_b.get("sw_rect") is not None:
                    rx0, ry0, rx1, ry1 = top_b["sw_rect"]
                    if ry0 <= yc + 0.08:
                        segs_t = _subtract_interval_1d(x0, x1, rx0, rx1, min_len=0.35)

                has_b = bool(segs_b)
                has_t = bool(segs_t)
                if not has_b and not has_t:
                    continue

                common_x = _intersect_intervals_1d(segs_b, segs_t, min_len=0.30) if (has_b and has_t) else (segs_t if has_t else segs_b)
                if not common_x:
                    if segs_t and (not segs_b or max(b - a for a, b in segs_t) >= max(b - a for a, b in segs_b)):
                        has_b = False
                        common_x = segs_t
                    else:
                        has_t = False
                        common_x = segs_b

                x_m = _pick_coord_in_segs(common_x, x_m_pref, frac=0.62)
                if x_m is None:
                    continue

                cap_b = 0.0
                cap_b_mm = 0
                if has_b:
                    span_b_eff = float(bot_b.get("design_ly_m") or y_spans[iy_ax - 1])
                    cap_b_mm = _round_up_50_mm(span_b_eff / 4.0)
                    cap_b = min(span_b_eff * 0.32, cap_b_mm / 1000.0)
                    if bot_b.get("sw_rect") is not None:
                        rx0, ry0, rx1, ry1 = bot_b["sw_rect"]
                        if rx0 - 0.05 <= x_m <= rx1 + 0.05 and ry1 < yc - 0.08:
                            max_b = max(0.0, yc - ry1 - 0.06)
                            cap_b = min(cap_b, max_b)
                            cap_b_mm = int(round(cap_b * 1000.0 / 50.0) * 50)
                    if cap_b < 0.22:
                        has_b = False

                cap_t = 0.0
                cap_t_mm = 0
                if has_t:
                    span_t_eff = float(top_b.get("design_ly_m") or y_spans[iy_ax])
                    cap_t_mm = _round_up_50_mm(span_t_eff / 4.0)
                    cap_t = min(span_t_eff * 0.32, cap_t_mm / 1000.0)
                    if top_b.get("sw_rect") is not None:
                        rx0, ry0, rx1, ry1 = top_b["sw_rect"]
                        if rx0 - 0.05 <= x_m <= rx1 + 0.05 and ry0 > yc + 0.08:
                            max_t = max(0.0, ry0 - yc - 0.06)
                            cap_t = min(cap_t, max_t)
                            cap_t_mm = int(round(cap_t * 1000.0 / 50.0) * 50)
                    if cap_t < 0.22:
                        has_t = False

                if not has_b and not has_t:
                    continue

                if has_b and has_t:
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

    # 5B. Đồng bộ SSOT: Ban công Trái/Phải (4 phía) & Lỗ mở giếng trời bán phần (GC 2Ø12)
    ssot_slab_spec = build_slab_plan_spec(info, slab_results, story_index=s_idx)
    lc_m, rc_side_m = 0.0, 0.0
    for bc in ssot_slab_spec.balconies:
        if bc.side not in ("left", "right"):
            continue
        bx0, by0, bx1, by1 = bc.x0_mm / 1000.0, bc.y0_mm / 1000.0, bc.x1_mm / 1000.0, bc.y1_mm / 1000.0
        if bc.side == "left":
            lc_m = max(lc_m, abs(bx0))
        else:
            rc_side_m = max(rc_side_m, bx1 - w_tot)
        shapes.append(dict(type="rect", x0=bx0, y0=by0, x1=bx1, y1=by1, line=dict(color=p["conc_line"], width=1.4), fillcolor=p["conc_fill"], layer="below"))
        if show_top:
            anc_s = min(x_spans[0] * 0.65, max(1.0, (bc.cantilever_mm / 1000.0) * 1.5))
            y_mid_bc = 0.5 * (by0 + by1)
            if bc.side == "left":
                top_x.extend([bx0 + 0.06, anc_s, None])
                top_y.extend([y_mid_bc, y_mid_bc, None])
            else:
                top_x.extend([w_tot - anc_s, bx1 - 0.06, None])
                top_y.extend([y_mid_bc, y_mid_bc, None])
        annots.append(dict(x=0.5 * (bx0 + bx1), y=0.5 * (by0 + by1), text=f"<b>{bc.label}</b><br>{bc.top_rebar_label}", textangle=-90, showarrow=False, font=dict(size=8.2, color=p["extra_bar"]), bgcolor=p["label_bg"], borderpad=1.5))

    for op in ssot_slab_spec.openings:
        if op.kind != "slab_opening":
            continue
        ox0, oy0, ox1, oy1 = op.x0_mm / 1000.0, op.y0_mm / 1000.0, op.x1_mm / 1000.0, op.y1_mm / 1000.0
        shapes.append(dict(type="rect", x0=ox0, y0=oy0, x1=ox1, y1=oy1, line=dict(color=p["warn"], width=1.6, dash="dash"), fillcolor="rgba(245,158,11,0.12)"))
        shapes.append(dict(type="line", x0=ox0, y0=oy0, x1=ox1, y1=oy1, line=dict(color=p["warn"], width=0.95, dash="dot")))
        shapes.append(dict(type="line", x0=ox0, y0=oy1, x1=ox1, y1=oy0, line=dict(color=p["warn"], width=0.95, dash="dot")))
        ov_op = 0.38
        for gx in (ox0 - 0.06, ox1 + 0.06):
            aux_x.extend([gx, gx, None])
            aux_y.extend([max(0.0, oy0 - ov_op), min(l_tot, oy1 + ov_op), None])
        for gy in (oy0 - 0.06, oy1 + 0.06):
            aux_x.extend([max(0.0, ox0 - ov_op), min(w_tot, ox1 + ov_op), None])
            aux_y.extend([gy, gy, None])
        annots.append(dict(x=0.5 * (ox0 + ox1), y=0.5 * (oy0 + oy1), text=f"<b>{op.label}</b><br>GC 2Ø12", showarrow=False, font=dict(size=8.3, color=p["warn"]), bgcolor=p["label_bg"], borderpad=1.5))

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
            range=[-1.55 - lc_m, w_tot + 1.85 + rc_side_m],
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

