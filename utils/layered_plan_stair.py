"""Vẽ chi tiết mặt bằng Cầu thang chuẩn CAD 2D (tách từ layered_plan_primitives.py)."""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Sequence, Tuple

import plotly.graph_objects as go

from utils.layered_plan_primitives import (
    CAD_BG,
    CAD_GRID,
    CAD_GRID_FAINT,
    CAD_DIM,
    CAD_TEXT,
    CAD_AXIS_BUBBLE_BG,
    CAD_AXIS_BUBBLE_LINE,
    CAD_COL_FILL,
    CAD_COL_LINE,
    CAD_BEAM_LINE,
    CAD_BEAM_FILL,
    CAD_SLAB_LINE,
    CAD_SLAB_FILL,
    CAD_STAIR_LINE,
    CAD_STAIR_FILL,
    CAD_FOOTING_LINE,
    CAD_FOOTING_FILL,
    CAD_PILE_LINE,
    CAD_TIE_LINE,
    CAD_TIE_FILL,
    CAD_PLINTH_LINE,
    CAD_PLINTH_FILL,
    _add_hover_hit_points,
    _add_rect,
)


def _draw_stair_cad_plan(fig: go.Figure, stair: Dict[str, Any]) -> None:
    """
    Vẽ chi tiết mặt bằng CAD cho Ô Cầu thang theo đúng kiểu thang & mọi thông số nhập:
    - 1 vế thẳng | 2 vế chữ U | 2 vế chữ L (90°) | 3 vế chữ U | Bậc quạt / Xoắn.
    - Xoay tức thì theo Phương vế thang (Dọc Y / Ngang X).
    - Hỗ trợ hover chi tiết toàn bộ thông số khi đưa chuột gần ô cầu thang.
    """
    sx0, sy0 = float(stair.get("x0_m", 0.0)), float(stair.get("y0_m", 0.0))
    sx1, sy1 = float(stair.get("x1_m", 2.5)), float(stair.get("y1_m", 2.2))
    raw_code = str(stair.get("stair_type_code", "2_ve_chu_U") or "2_ve_chu_U")
    code = raw_code.lower()
    span_dir = str(stair.get("span_direction", "Y") or "Y").upper()

    hs_mm = int(stair.get("thickness_mm", 130) or 130)
    n_steps = max(4, int(stair.get("num_steps", 21) or 21))
    tread_mm = float(stair.get("tread_mm", 260.0) or 260.0)
    flight_w = float(stair.get("flight_width_m", float(stair.get("flight_width_mm", 1100)) / 1000.0) or 1.1)
    landing_w = float(stair.get("landing_width_m", 1.1) or 1.1)
    dcn_h_mm = int(stair.get("landing_beam_h_mm", 300) or 300)
    f1_steps = max(2, int(stair.get("flight1_steps", max(2, n_steps // 2)) or max(2, n_steps // 2)))
    mid_steps = max(1, int(stair.get("middle_flight_steps", 3) or 3))

    # Hệ tọa độ cục bộ (u: dọc theo phương vế chính [0..L], v: vuông góc [0..W])
    if span_dir == "X":
        L = max(0.6, sx1 - sx0)
        W = max(0.6, sy1 - sy0)
        def to_xy(u: float, v: float) -> Tuple[float, float]:
            return (sx0 + u, sy0 + v)
    else:
        L = max(0.6, sy1 - sy0)
        W = max(0.6, sx1 - sx0)
        def to_xy(u: float, v: float) -> Tuple[float, float]:
            return (sx0 + v, sy0 + u)

    line_col = CAD_STAIR_LINE
    fill_col = CAD_STAIR_FILL
    tread_col = "rgba(255, 135, 135, 0.78)"
    arrow_col = "#FFE066"
    dcn_col = "#74C0FC"

    def add_uv_poly(uv_pts: List[Tuple[float, float]], fcol: str, lcol: str = line_col, lw_px: float = 1.6, dash: str = "solid", tag: str = "stair") -> None:
        xs_p = [to_xy(u, v)[0] for u, v in uv_pts] + [to_xy(uv_pts[0][0], uv_pts[0][1])[0]]
        ys_p = [to_xy(u, v)[1] for u, v in uv_pts] + [to_xy(uv_pts[0][0], uv_pts[0][1])[1]]
        fig.add_trace(
            go.Scatter(
                x=xs_p,
                y=ys_p,
                mode="lines",
                fill="toself",
                fillcolor=fcol,
                line=dict(color=lcol, width=lw_px, dash=dash),
                hoverinfo="skip",
                showlegend=False,
                meta={"layer": tag},
            )
        )

    def add_uv_segments(segs: List[Tuple[Tuple[float, float], Tuple[float, float]]], col: str, lw_px: float = 1.1, dash: str = "solid", tag: str = "stair_treads") -> None:
        if not segs:
            return
        xs_s: List[Optional[float]] = []
        ys_s: List[Optional[float]] = []
        for (u1, v1), (u2, v2) in segs:
            x1, y1 = to_xy(u1, v1)
            x2, y2 = to_xy(u2, v2)
            xs_s.extend([x1, x2, None])
            ys_s.extend([y1, y2, None])
        fig.add_trace(
            go.Scatter(
                x=xs_s,
                y=ys_s,
                mode="lines",
                line=dict(color=col, width=lw_px, dash=dash),
                hoverinfo="skip",
                showlegend=False,
                meta={"layer": tag},
            )
        )

    def add_uv_arrow_path(uv_path: List[Tuple[float, float]]) -> None:
        if len(uv_path) < 2:
            return
        pts = [to_xy(u, v) for u, v in uv_path]
        fig.add_trace(
            go.Scatter(
                x=[p[0] for p in pts],
                y=[p[1] for p in pts],
                mode="lines",
                line=dict(color=arrow_col, width=2.0),
                hoverinfo="skip",
                showlegend=False,
                meta={"layer": "stair_arrow"},
            )
        )
        x1, y1 = pts[-2]
        x2, y2 = pts[-1]
        dx, dy = x2 - x1, y2 - y1
        dl = math.hypot(dx, dy)
        if dl > 1e-6:
            ux, uy = dx / dl, dy / dl
            head = min(0.22, max(0.10, dl * 0.22))
            ang = math.radians(28)
            lx = x2 - head * (ux * math.cos(ang) - uy * math.sin(ang))
            ly = y2 - head * (ux * math.sin(ang) + uy * math.cos(ang))
            rx = x2 - head * (ux * math.cos(-ang) - uy * math.sin(-ang))
            ry = y2 - head * (ux * math.sin(-ang) + uy * math.cos(-ang))
            fig.add_trace(
                go.Scatter(
                    x=[lx, x2, rx],
                    y=[ly, y2, ry],
                    mode="lines",
                    line=dict(color=arrow_col, width=2.2),
                    hoverinfo="skip",
                    showlegend=False,
                    meta={"layer": "stair_arrow"},
                )
            )

    tread_segs: List[Tuple[Tuple[float, float], Tuple[float, float]]] = []
    dcn_segs: List[Tuple[Tuple[float, float], Tuple[float, float]]] = []

    if "xoan" in code or "spiral" in code:
        type_vi = "Thang xoắn"
        cu, cv = L / 2.0, W / 2.0
        r_out = min(L, W) * 0.45
        r_in = max(0.12, r_out * 0.22)
        angs = [2 * math.pi * k / 48.0 for k in range(48)]
        add_uv_poly([(cu + r_out * math.cos(a), cv + r_out * math.sin(a)) for a in angs], fill_col, line_col, 1.8)
        add_uv_poly([(cu + r_in * math.cos(a), cv + r_in * math.sin(a)) for a in angs], CAD_BG, line_col, 1.4)
        for k in range(n_steps):
            a = 2 * math.pi * k / float(n_steps)
            tread_segs.append(((cu + r_in * math.cos(a), cv + r_in * math.sin(a)), (cu + r_out * math.cos(a), cv + r_out * math.sin(a))))
        r_mid = (r_in + r_out) / 2.0
        arc_pts = [(cu + r_mid * math.cos(a), cv + r_mid * math.sin(a)) for a in [math.radians(d) for d in range(20, 310, 15)]]
        add_uv_arrow_path(arc_pts)

    elif "1_ve" in code or ("thang" in code and "2_ve" not in code and "3_ve" not in code):
        type_vi = "Thang 1 vế thẳng"
        fw1 = min(max(flight_w, 0.65), W)
        v0 = (W - fw1) / 2.0
        v1 = v0 + fw1
        lw1 = min(max(landing_w, 0.0), L * 0.30) if ("chieu_nghi" in code or L > n_steps * (tread_mm / 1000.0) + 0.4) else 0.0
        u_run = max(0.4, L - lw1)
        add_uv_poly([(0.0, v0), (u_run, v0), (u_run, v1), (0.0, v1)], fill_col, line_col, 1.8)
        if lw1 > 0.15:
            add_uv_poly([(u_run, v0), (L, v0), (L, v1), (u_run, v1)], "rgba(116, 192, 252, 0.16)", line_col, 1.5)
            dcn_segs.append(((u_run, v0), (u_run, v1)))
        n_lines = max(2, min(n_steps, 32))
        for k in range(1, n_lines):
            uk = u_run * (k / float(n_lines))
            tread_segs.append(((uk, v0), (uk, v1)))
        add_uv_arrow_path([(u_run * 0.08, (v0 + v1) / 2.0), (u_run * 0.92, (v0 + v1) / 2.0)])

    elif "chu_l" in code or "_l" in code or "90" in code:
        type_vi = "Thang 2 vế chữ L (90°)"
        fw1 = min(max(flight_w, 0.65), W * 0.55)
        lw_u = min(max(landing_w, fw1), L * 0.48)
        lw_v = min(max(landing_w, fw1), W * 0.55)
        fw2 = min(fw1, lw_u)
        u_split = max(0.35, L - lw_u)

        add_uv_poly([(0.0, 0.0), (u_split, 0.0), (u_split, fw1), (0.0, fw1)], fill_col, line_col, 1.8)
        add_uv_poly([(u_split, 0.0), (L, 0.0), (L, lw_v), (u_split, lw_v)], "rgba(116, 192, 252, 0.18)", line_col, 1.6)
        if W - lw_v > 0.15:
            add_uv_poly([(L - fw2, lw_v), (L, lw_v), (L, W), (L - fw2, W)], fill_col, line_col, 1.8)

        dcn_segs.append(((u_split, 0.0), (u_split, lw_v)))
        dcn_segs.append(((u_split, lw_v), (L, lw_v)))

        n1 = max(2, min(f1_steps, n_steps - 2))
        n2 = max(2, n_steps - n1)
        for k in range(1, n1):
            uk = u_split * (k / float(n1))
            tread_segs.append(((uk, 0.0), (uk, fw1)))
        if W - lw_v > 0.15:
            for k in range(1, n2):
                vk = lw_v + (W - lw_v) * (k / float(n2))
                tread_segs.append(((L - fw2, vk), (L, vk)))

        add_uv_arrow_path([
            (u_split * 0.10, fw1 * 0.5),
            (u_split + lw_u * 0.5, fw1 * 0.5),
            (L - fw2 * 0.5, lw_v + (W - lw_v) * 0.88),
        ])

    elif "3_ve" in code:
        is_2cn_w = "2cn_chia_bac" in code
        is_1cn_w = "1cn_chia_bac" in code
        if is_2cn_w:
            type_vi = "Thang 3 vế chữ U (2 CN chia bậc)"
        elif is_1cn_w:
            type_vi = "Thang 3 vế chữ U (1 CN chia bậc)"
        else:
            type_vi = "Thang 3 vế chữ U"
        fw_eff = min(max(flight_w, 0.55), W * 0.36)
        lw_eff = min(max(landing_w, fw_eff), L * 0.42)
        u_split = max(0.35, L - lw_eff)

        add_uv_poly([(0.0, 0.0), (u_split, 0.0), (u_split, fw_eff), (0.0, fw_eff)], fill_col, line_col, 1.7)
        add_uv_poly([(u_split, 0.0), (L, 0.0), (L, fw_eff), (u_split, fw_eff)], fill_col if (is_2cn_w or is_1cn_w) else "rgba(116, 192, 252, 0.18)", line_col, 1.5)
        add_uv_poly([(u_split, fw_eff), (L, fw_eff), (L, W - fw_eff), (u_split, W - fw_eff)], fill_col, line_col, 1.7)
        add_uv_poly([(u_split, W - fw_eff), (L, W - fw_eff), (L, W), (u_split, W)], fill_col if is_2cn_w else "rgba(116, 192, 252, 0.18)", line_col, 1.5)
        add_uv_poly([(0.0, W - fw_eff), (u_split, W - fw_eff), (u_split, W), (0.0, W)], fill_col, line_col, 1.7)

        dcn_segs.append(((u_split, 0.0), (u_split, W)))

        winder_cnt = 4 if is_2cn_w else (2 if is_1cn_w else 0)
        n_mid = max(2, min(mid_steps, max(2, n_steps - winder_cnt - 4)))
        n_side1 = max(2, min(f1_steps, (n_steps - winder_cnt - n_mid) // 2 + 1))
        n_side3 = max(2, n_steps - winder_cnt - n_mid - n_side1)

        for k in range(1, n_side1):
            uk = u_split * (k / float(n_side1))
            tread_segs.append(((uk, 0.0), (uk, fw_eff)))
        for k in range(1, n_mid + 1):
            vk = fw_eff + (W - 2.0 * fw_eff) * (k / float(n_mid + 1))
            tread_segs.append(((u_split, vk), (L, vk)))
        for k in range(1, n_side3):
            uk = u_split * (k / float(n_side3))
            tread_segs.append(((uk, W - fw_eff), (uk, W)))

        # Vẽ bậc chéo trên chiếu nghỉ chia bậc
        if is_2cn_w or is_1cn_w:
            # Chiếu nghỉ 1 (góc dưới-trên u_split..L, 0..fw_eff)
            tread_segs.append(((u_split, fw_eff), (L, 0.0)))
            tread_segs.append(((u_split, fw_eff), (u_split + 0.55 * lw_eff, 0.0)))
            tread_segs.append(((u_split, fw_eff), (L, 0.45 * fw_eff)))
        if is_2cn_w:
            # Chiếu nghỉ 2 (góc u_split..L, W-fw_eff..W)
            tread_segs.append(((u_split, W - fw_eff), (L, W)))
            tread_segs.append(((u_split, W - fw_eff), (u_split + 0.55 * lw_eff, W)))
            tread_segs.append(((u_split, W - fw_eff), (L, W - 0.45 * fw_eff)))

        add_uv_arrow_path([
            (u_split * 0.10, fw_eff * 0.5),
            (u_split + lw_eff * 0.5, fw_eff * 0.5),
            (u_split + lw_eff * 0.5, W - fw_eff * 0.5),
            (u_split * 0.10, W - fw_eff * 0.5),
        ])

    else:
        is_winder = any(k in code for k in ("quat", "cheo", "winder"))
        type_vi = "Thang 2 vế bậc quạt" if is_winder else "Thang 2 vế chữ U"
        fw_eff = min(max(flight_w, 0.60), W * 0.49)
        lw_eff = min(max(landing_w, 0.70), L * 0.45)
        u_split = max(0.35, L - lw_eff)

        add_uv_poly([(0.0, 0.0), (u_split, 0.0), (u_split, fw_eff), (0.0, fw_eff)], fill_col, line_col, 1.7)
        add_uv_poly([(0.0, W - fw_eff), (u_split, W - fw_eff), (u_split, W), (0.0, W)], fill_col, line_col, 1.7)
        add_uv_poly([(u_split, 0.0), (L, 0.0), (L, W), (u_split, W)], "rgba(116, 192, 252, 0.18)", line_col, 1.6)

        dcn_segs.append(((u_split, 0.0), (u_split, W)))

        n1 = max(2, min(f1_steps, n_steps - 2))
        n2 = max(2, n_steps - n1)
        for k in range(1, n1):
            uk = u_split * (k / float(n1))
            tread_segs.append(((uk, 0.0), (uk, fw_eff)))
        for k in range(1, n2):
            uk = u_split * (k / float(n2))
            tread_segs.append(((uk, W - fw_eff), (uk, W)))

        if is_winder:
            p_hub = (u_split, W / 2.0)
            tread_segs.extend([
                (p_hub, (L, 0.0)),
                (p_hub, (L, W * 0.30)),
                (p_hub, (L, W * 0.50)),
                (p_hub, (L, W * 0.70)),
                (p_hub, (L, W)),
            ])

        add_uv_arrow_path([
            (u_split * 0.10, fw_eff * 0.5),
            (u_split + lw_eff * 0.5, fw_eff * 0.5),
            (u_split + lw_eff * 0.5, W - fw_eff * 0.5),
            (u_split * 0.10, W - fw_eff * 0.5),
        ])

    dir_lbl = "Ngang X" if span_dir == "X" else "Dọc Y"
    sw_dx = abs(sx1 - sx0)
    sw_dy = abs(sy1 - sy0)
    sw_area = sw_dx * sw_dy
    bay_lbl = str(stair.get("bay_label", "") or "")
    floor_rng = str(stair.get("story_range", "") or "")
    hover_lines = [
        f"<b>🪜 {type_vi}</b> ({dir_lbl})",
        f"Kích thước ô thang: <b>{sw_dx:.2f} × {sw_dy:.2f} m</b> (S = {sw_area:.2f} m²)",
        f"Số bậc: <b>{n_steps} bậc</b> | Mặt bậc: <b>{int(round(tread_mm))} mm</b>",
        f"Rộng 1 vế: <b>{int(round(flight_w * 1000))} mm</b> | Chiếu nghỉ: <b>{int(round(landing_w * 1000))} mm</b>",
        f"Bản thang: <b>h = {hs_mm} mm</b> | Dầm chiếu nghỉ DCN: <b>h = {dcn_h_mm} mm</b>",
    ]
    if bay_lbl:
        hover_lines.append(f"Vị trí ô lưới: {bay_lbl}")
    if floor_rng:
        hover_lines.append(f"Phạm vi tầng: {floor_rng}")
    stair_hover = "<br>".join(hover_lines)

    # Khung bao ô lỗ thang tổng (bật hover trên toàn vùng ô thang)
    _add_rect(
        fig,
        sx0,
        sy0,
        sx1,
        sy1,
        line_color=line_col,
        fill_color="rgba(255, 107, 107, 0.05)",
        line_width=1.8,
        dash="solid",
        hover=stair_hover,
        layer_tag="stair",
    )

    add_uv_segments(tread_segs, tread_col, lw_px=1.05, dash="solid", tag="stair_treads")
    add_uv_segments(dcn_segs, dcn_col, lw_px=1.6, dash="dash", tag="stair_dcn")

    ev_rect = stair.get("elevator_rect_m")
    if isinstance(ev_rect, (list, tuple)) and len(ev_rect) == 4:
        ex0, ey0, ex1, ey1 = [float(v) for v in ev_rect]
        ev_lbl = str(stair.get("elevator_label", "THANG MÁY") or "THANG MÁY")
        _add_rect(
            fig, ex0, ey0, ex1, ey1,
            line_color="#38D9A9",
            fill_color="rgba(56, 217, 169, 0.18)",
            line_width=1.8,
            dash="solid",
            hover=f"<b>🛗 {ev_lbl}</b><br>Lọt lòng: {abs(ex1 - ex0):.2f} × {abs(ey1 - ey0):.2f} m",
            layer_tag="elevator",
        )
        fig.add_trace(
            go.Scatter(
                x=[ex0, ex1, None, ex0, ex1],
                y=[ey0, ey1, None, ey1, ey0],
                mode="lines",
                line=dict(color="#38D9A9", width=1.0, dash="dot"),
                hoverinfo="skip",
                showlegend=False,
                meta={"layer": "elevator_x"},
            )
        )
        fig.add_annotation(
            x=0.5 * (ex0 + ex1),
            y=0.5 * (ey0 + ey1),
            text=f"<b>{ev_lbl}</b><br>{abs(ex1 - ex0):.2f}×{abs(ey1 - ey0):.2f}m",
            showarrow=False,
            font=dict(size=8.8, color="#C3FAE8", family="Consolas, monospace"),
            bgcolor="rgba(11,15,20,0.85)",
            bordercolor="#38D9A9",
            borderwidth=1.0,
        )

    # Lớp điểm bắt hover 3×3 bên trong ô cầu thang
    hx_s, hy_s, ht_s = [], [], []
    for fx in (0.2, 0.5, 0.8):
        for fy in (0.2, 0.5, 0.8):
            hx_s.append(sx0 + (sx1 - sx0) * fx)
            hy_s.append(sy0 + (sy1 - sy0) * fy)
            ht_s.append(stair_hover)
    _add_hover_hit_points(fig, hx_s, hy_s, ht_s, marker_size=18)

    lbl_lines = [
        f"<b>{type_vi}</b> ({dir_lbl})",
        f"{n_steps} bậc | b={int(round(tread_mm))} | B_vế={int(round(flight_w * 1000))}",
        f"CN={int(round(landing_w * 1000))} | h_bản={hs_mm} | DCN={dcn_h_mm}",
    ]
    fig.add_annotation(
        x=sx1 + 0.15,
        y=(sy0 + sy1) / 2.0,
        xanchor="left",
        yanchor="middle",
        align="left",
        text="<br>".join(lbl_lines),
        showarrow=True,
        arrowhead=2,
        arrowsize=0.8,
        arrowwidth=1.2,
        arrowcolor=line_col,
        ax=22,
        ay=0,
        font=dict(size=9.5, color="#FFE3E3", family="Consolas, monospace"),
        bgcolor="rgba(11,15,20,0.92)",
        bordercolor=line_col,
        borderwidth=1.2,
        borderpad=4,
    )
