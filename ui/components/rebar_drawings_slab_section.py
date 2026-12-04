"""Vẽ Mặt cắt ngang & dọc bố trí cốt thép bản sàn 2D."""

from typing import Any, Dict, List, Optional, Tuple
import plotly.graph_objects as go
from models.project_model import ProjectInfo
from ui.components.rebar_drawings_common import _append_axis_circle, _append_cad_dim_h, _append_cad_dim_v, _append_cad_level_mark, _extract_slab_panels_map, _lookup_story_beam_dims_mm, _palette, _pick_stronger_rebar_label, _round_up_50_mm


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

        # Tránh vẽ mũ gối đâm vào lỗ mở cầu thang trên mặt cắt 2D
        open_l = sp_l.get("opening_interval") if (has_l and sp_l) else None
        open_r = sp_r.get("opening_interval") if (has_r and sp_r) else None
        if open_l is not None and open_l[1] >= xc - 0.5 * bw_m - 0.18:
            has_l = False
        if open_r is not None and open_r[0] <= xc + 0.5 * bw_m + 0.18:
            has_r = False
        if not has_l and not has_r and not is_left_bc and not is_right_bc:
            continue

        # Xác định đầu trái & đầu phải của thanh mũ qua gối ax_i
        if is_left_bc:
            x_left = -l_cant + 0.03
            z_left_end = -(float(left_cant["h_mm"]) / 1000.0 - cov_s)
            cap_l_mm = int(round(l_cant * 1000))
        elif has_l:
            span_l = coords_m[ax_i] - coords_m[ax_i - 1]
            cap_l_mm = _round_up_50_mm(span_l / 4.0)
            x_left = max(coords_m[ax_i - 1] + 0.35 * span_l, xc - 0.5 * bw_m - cap_l_mm / 1000.0)
            if open_l is not None and x_left < open_l[1] + 0.04:
                x_left = open_l[1] + 0.04
                cap_l_mm = max(0, int(round((xc - 0.5 * bw_m - x_left) * 1000.0 / 50.0) * 50))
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
            if open_r is not None and x_right > open_r[0] - 0.04:
                x_right = open_r[0] - 0.04
                cap_r_mm = max(0, int(round((x_right - (xc + 0.5 * bw_m)) * 1000.0 / 50.0) * 50))
            z_right_end = leg_z
        else:
            x_right = xc + 0.5 * bw_m - 0.035
            z_right_end = anc_beam_z
            cap_r_mm = 0

        if is_right_bc and has_l:
            span_l = coords_m[ax_i] - coords_m[ax_i - 1]
            cap_l_mm = _round_up_50_mm(max(r_cant * 1.5, span_l / 4.0), min_mm=1000)
            x_left = max(coords_m[ax_i - 1] + 0.35 * span_l, xc - 0.5 * bw_m - cap_l_mm / 1000.0)
            if open_l is not None and x_left < open_l[1] + 0.04:
                x_left = open_l[1] + 0.04
                cap_l_mm = max(0, int(round((xc - 0.5 * bw_m - x_left) * 1000.0 / 50.0) * 50))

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

