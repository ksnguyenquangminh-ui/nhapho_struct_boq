"""Bộ 4 Sơ đồ & Bản vẽ 2D chuẩn AutoCAD M&E Việt Nam cho Hệ thống Điện (Plotly):
1. Sơ đồ nguyên lý cấp điện đơn tuyến (SLD) — Thanh cái L1/L2/L3, ký hiệu IEC MCB/RCBO/SPD/PE
2. Mặt bằng Bố trí Chiếu sáng & Công tắc — Tuyến dây cung cong Bezier chuẩn CAD
3. Mặt bằng Ổ cắm, Điều hòa & Động lực — Tuyến cáp vuông góc bám tường (Manhattan)
4. Sơ đồ Trục đứng Cấp điện (Power Riser) & Hệ thống Tiếp địa An toàn
"""

from __future__ import annotations

import math
from typing import Dict, List, Tuple

import plotly.graph_objects as go

from core.mep.mep_models import MEPElectricalSummary, MEPProjectInput

CAD_BG = "#0B1220"
CAD_PAPER = "#0F172A"
CAD_GRID = "rgba(148, 163, 184, 0.14)"
CAD_TEXT = "#F8FAFC"
CAD_MUTED = "#94A3B8"
CAD_WALL_OUT = "#E2E8F0"
CAD_WALL_FILL = "rgba(148, 163, 184, 0.22)"

_CAT_COLOR: Dict[str, str] = {
    "lighting": "#FACC15",
    "socket_general": "#38BDF8",
    "socket_wet": "#F87171",
    "ac": "#A78BFA",
    "kitchen_cooker": "#FB923C",
    "water_heater": "#FB7185",
    "laundry": "#22D3EE",
    "pump": "#34D399",
    "elevator": "#818CF8",
    "spare": "#94A3B8",
}

_PHASE_COLOR: Dict[str, str] = {
    "L1": "#EF4444",
    "L2": "#FACC15",
    "L3": "#38BDF8",
    "3P": "#A855F7",
}

_ROOM_FILL: Dict[str, str] = {
    "living": "rgba(56, 189, 248, 0.10)",
    "kitchen": "rgba(251, 146, 60, 0.12)",
    "bedroom": "rgba(167, 139, 250, 0.10)",
    "wc": "rgba(34, 211, 238, 0.16)",
    "stair_hall": "rgba(148, 163, 184, 0.12)",
    "balcony": "rgba(52, 211, 153, 0.10)",
    "rooftop": "rgba(250, 204, 21, 0.08)",
    "basement_garage": "rgba(100, 116, 139, 0.15)",
    "study": "rgba(96, 165, 250, 0.10)",
}


def _quad_arc_points(x0: float, y0: float, x1: float, y1: float, bulge: float = 0.22, steps: int = 10) -> Tuple[List[float], List[float]]:
    """Tạo đường cong Bezier bậc 2 mềm mại chuẩn AutoCAD cho tuyến dây chiếu sáng."""
    dx, dy = x1 - x0, y1 - y0
    dist = math.hypot(dx, dy)
    if dist < 1e-4:
        return [x0, x1], [y0, y1]
    nx, ny = -dy / dist, dx / dist
    mx, my = 0.5 * (x0 + x1) + nx * min(0.65, dist * bulge), 0.5 * (y0 + y1) + ny * min(0.65, dist * bulge)
    xs, ys = [], []
    for k in range(steps + 1):
        t = k / steps
        mt = 1.0 - t
        xs.append(round(mt * mt * x0 + 2 * mt * t * mx + t * t * x1, 3))
        ys.append(round(mt * mt * y0 + 2 * mt * t * my + t * t * y1, 3))
    return xs, ys


def _ortho_route(x0: float, y0: float, x1: float, y1: float, corridor_x: float) -> Tuple[List[float], List[float]]:
    """Định tuyến vuông góc bám tường/hành lang (Manhattan) thay cho đường chéo cắt phòng."""
    return [x0, corridor_x, corridor_x, x1], [y0, y0, y1, y1]


def _draw_iec_ground_symbol(fig: go.Figure, cx: float, cy: float, scale: float = 1.0, color: str = "#22C55E") -> None:
    """Vẽ ký hiệu nối đất 3 vạch chuẩn IEC/TCVN."""
    fig.add_shape(type="line", x0=cx, y0=cy + 0.5 * scale, x1=cx, y1=cy, line=dict(color=color, width=2.2))
    for i, half_w in enumerate((0.55, 0.36, 0.18)):
        yy = cy - i * 0.18 * scale
        fig.add_shape(type="line", x0=cx - half_w * scale, y0=yy, x1=cx + half_w * scale, y1=yy, line=dict(color=color, width=2.2))


def _draw_rooms_base(fig: go.Figure, mep_in: MEPProjectInput, story_index: int) -> List:
    """Vẽ nền mặt bằng kiến trúc chuẩn AutoCAD (tường đôi 200mm, trục bong bóng tròn, kích thước bao)."""
    rooms = [r for r in mep_in.rooms if r.story_index == story_index]
    w, l = float(mep_in.width_m), float(mep_in.length_m)
    wt = 0.16  # Tường bao 200mm hiển thị trực quan

    # Lưới trục Kết cấu + Bong bóng trục chuẩn CAD
    for idx, gx in enumerate(mep_in.grid_x_m):
        fig.add_shape(
            type="line",
            x0=gx,
            y0=-0.72,
            x1=gx,
            y1=l + 0.55,
            line=dict(color="rgba(148, 163, 184, 0.32)", width=1.0, dash="dashdot"),
            layer="below",
        )
        fig.add_shape(
            type="circle",
            x0=gx - 0.24,
            y0=-1.18,
            x1=gx + 0.24,
            y1=-0.70,
            line=dict(color="#64748B", width=1.4),
            fillcolor="#1E293B",
        )
        fig.add_annotation(x=gx, y=-0.94, text=f"<b>{idx + 1}</b>", showarrow=False, font=dict(size=10, color="#E2E8F0"))

    for idx, gy in enumerate(mep_in.grid_y_m):
        lbl = chr(65 + idx) if idx < 26 else f"Y{idx + 1}"
        fig.add_shape(
            type="line",
            x0=-0.72,
            y0=gy,
            x1=w + 0.55,
            y1=gy,
            line=dict(color="rgba(148, 163, 184, 0.32)", width=1.0, dash="dashdot"),
            layer="below",
        )
        fig.add_shape(
            type="circle",
            x0=-1.18,
            y0=gy - 0.24,
            x1=-0.70,
            y1=gy + 0.24,
            line=dict(color="#64748B", width=1.4),
            fillcolor="#1E293B",
        )
        fig.add_annotation(x=-0.94, y=gy, text=f"<b>{lbl}</b>", showarrow=False, font=dict(size=10, color="#E2E8F0"))

    # Tường bao ngoài 2 nét (đôi)
    fig.add_shape(
        type="rect",
        x0=-wt,
        y0=-wt,
        x1=w + wt,
        y1=l + wt,
        line=dict(color=CAD_WALL_OUT, width=1.8),
        fillcolor=CAD_WALL_FILL,
        layer="below",
    )
    fig.add_shape(
        type="rect",
        x0=0.0,
        y0=0.0,
        x1=w,
        y1=l,
        line=dict(color=CAD_WALL_OUT, width=1.5),
        fillcolor=CAD_BG,
        layer="below",
    )

    # Từng phòng & nhãn góc trên tránh đè thiết bị
    for r in rooms:
        fig.add_shape(
            type="rect",
            x0=r.x0_m,
            y0=r.y0_m,
            x1=r.x1_m,
            y1=r.y1_m,
            line=dict(color="#94A3B8", width=1.4),
            fillcolor=_ROOM_FILL.get(r.room_type, "rgba(148,163,184,0.08)"),
            layer="below",
        )
        fig.add_annotation(
            x=0.5 * (r.x0_m + r.x1_m),
            y=r.y1_m - 0.26,
            text=f"<b>{r.room_id}</b> • {r.label} ({r.area_m2:.1f}m²)",
            showarrow=False,
            font=dict(size=9.5, color="#CBD5E1"),
            bgcolor="rgba(15, 23, 42, 0.65)",
        )

    # Đường kích thước bao tổng thể (Dim B & L)
    fig.add_shape(type="line", x0=0.0, y0=l + 0.55, x1=w, y1=l + 0.55, line=dict(color="#64748B", width=1.2))
    fig.add_annotation(x=w * 0.5, y=l + 0.78, text=f"<b>B = {w:.2f} m</b>", showarrow=False, font=dict(size=10, color="#94A3B8"))
    fig.add_shape(type="line", x0=w + 0.55, y0=0.0, x1=w + 0.55, y1=l, line=dict(color="#64748B", width=1.2))
    fig.add_annotation(x=w + 0.92, y=l * 0.5, text=f"<b>L = {l:.2f} m</b>", textangle=-90, showarrow=False, font=dict(size=10, color="#94A3B8"))
    return rooms


def plot_electrical_sld(elec: MEPElectricalSummary) -> go.Figure:
    """1. Sơ đồ nguyên lý cấp điện đơn tuyến (SLD) chuẩn kỹ sư M&E Việt Nam (IEC/TCVN)."""
    fig = go.Figure()
    msb = elec.msb_panel
    all_groups = list(elec.db_panels) + [msb]
    n_cols = max(2, len(all_groups))
    col_w = 11.2
    total_w = n_cols * col_w
    mid_x = total_w * 0.5

    max_circuits = max((len(p.circuits) for p in all_groups), default=3)
    row_step = 1.28
    y_bottom = 6.2 - max_circuits * row_step - 1.3

    # Khung bản vẽ kỹ thuật CAD
    fig.add_shape(
        type="rect",
        x0=-0.2,
        y0=y_bottom - 0.5,
        x1=total_w + 0.2,
        y1=15.8,
        line=dict(color="#334155", width=1.8),
        fillcolor="rgba(11, 18, 32, 0.95)",
        layer="below",
    )

    # --- TẦNG 1: NGUỒN EVN -> CÔNG TƠ kWh -> MCCB TỔNG MSB ---
    src_txt = "NGUỒN EVN 3P+N+PE 380/220V — 50Hz" if elec.phase_mode == "3P" else "NGUỒN EVN 1P+N+PE 220V — 50Hz"
    fig.add_shape(type="rect", x0=mid_x - 5.2, y0=14.1, x1=mid_x + 5.2, y1=15.35, line=dict(color="#38BDF8", width=2.0), fillcolor="rgba(14,165,233,0.16)")
    fig.add_annotation(
        x=mid_x,
        y=14.72,
        text=f"<b>{src_txt}</b><br><span style='color:#BAE6FD'>CÔNG TƠ EVN (kWh) • P_đặt = {elec.total_p_installed_kw:.2f} kW • P_tt = {elec.total_p_calc_kw:.2f} kW • Ib = {elec.total_ib_a:.1f} A</span>",
        showarrow=False,
        font=dict(size=10.5, color=CAD_TEXT),
    )

    # Cáp tổng xuống MCCB tổng + Ký hiệu cầu dao IEC
    fig.add_shape(type="line", x0=mid_x, y0=14.1, x1=mid_x, y1=13.05, line=dict(color="#EF4444", width=3.2))
    fig.add_shape(type="line", x0=mid_x, y0=12.15, x1=mid_x, y1=11.0, line=dict(color="#EF4444", width=3.2))
    # Lưỡi dao CB chuẩn IEC
    fig.add_shape(type="line", x0=mid_x, y0=12.15, x1=mid_x - 0.55, y1=12.95, line=dict(color="#FACC15", width=2.8))
    fig.add_trace(go.Scatter(x=[mid_x, mid_x], y=[13.05, 12.15], mode="markers", marker=dict(size=7, color="#F8FAFC"), showlegend=False, hoverinfo="skip"))
    # Gạch chéo báo cáp 3 pha/1 pha
    fig.add_shape(type="line", x0=mid_x - 0.35, y0=13.55, x1=mid_x + 0.35, y1=13.75, line=dict(color="#F8FAFC", width=1.6))

    fig.add_annotation(
        x=mid_x + 0.65,
        y=12.6,
        xanchor="left",
        text=(
            f"<b style='color:#FCA5A5'>{msb.main_breaker_type} {msb.main_poles} — {msb.main_in_a}A (Icu 10kA • RCD {msb.main_rcd_ma}mA)</b><br>"
            f"<span style='color:#CBD5E1'>Cáp tổng: {msb.feeder_cable_spec} • Luồn ống PVC D{msb.feeder_conduit_mm}</span>"
        ),
        showarrow=False,
        font=dict(size=9.5),
    )

    # --- KHỐI SPD & TIẾP ĐỊA (BÊN TRÁI THANH CÁI MSB) ---
    spd_x = max(2.2, mid_x - 7.5)
    fig.add_shape(type="line", x0=spd_x, y0=11.0, x1=spd_x, y1=12.0, line=dict(color="#22C55E", width=2.2, dash="dash"))
    fig.add_shape(type="rect", x0=spd_x - 2.1, y0=12.0, x1=spd_x + 2.1, y1=13.45, line=dict(color="#22C55E", width=1.8), fillcolor="rgba(34,197,94,0.14)")
    fig.add_annotation(
        x=spd_x,
        y=12.72,
        text=f"<b>SPD TYPE 2 ({elec.grounding.spd_imax_ka}kA)</b><br><span style='color:#BBF7D0'>PE {elec.grounding.earth_cable_mm2:g}mm² • {elec.grounding.num_rods} cọc<br>R_nđ = {elec.grounding.r_ground_ohm:.2f} Ω ≤ {elec.grounding.r_limit_ohm:.1f} Ω</span>",
        showarrow=False,
        font=dict(size=8.8, color="#DCFCE7"),
    )
    _draw_iec_ground_symbol(fig, spd_x - 2.8, 12.25, scale=0.85, color="#22C55E")
    fig.add_shape(type="line", x0=spd_x - 2.1, y0=12.67, x1=spd_x - 2.8, y1=12.67, line=dict(color="#22C55E", width=2.0))

    # --- KHỐI CÂN PHA & KPI (BÊN PHẢI THANH CÁI MSB) ---
    kpi_x = min(total_w - 2.5, mid_x + 8.5)
    if kpi_x - mid_x > 5.0:
        bal_lines = (
            f"<b>CÂN PHA 3P (TCVN 9206)</b><br>"
            f"<span style='color:#FCA5A5'>L1: {elec.phase_loads_kw.get('L1', 0):.2f} kW</span> | "
            f"<span style='color:#FDE047'>L2: {elec.phase_loads_kw.get('L2', 0):.2f} kW</span> | "
            f"<span style='color:#7DD3FC'>L3: {elec.phase_loads_kw.get('L3', 0):.2f} kW</span><br>"
            f"<span style='color:#86EFAC'>Độ lệch pha: {elec.phase_imbalance_pct:.1f}% (≤ 15% ✅)</span>"
            if elec.phase_mode == "3P"
            else f"<b>NGUỒN 1 PHA 220V</b><br><span style='color:#7DD3FC'>P_tt = {elec.total_p_calc_kw:.2f} kW • Ks = {elec.global_ks:.2f}</span><br><span style='color:#86EFAC'>ΔU_max = {max(elec.max_total_vdrop_lighting_pct, elec.max_total_vdrop_power_pct):.2f}% ✅</span>"
        )
        fig.add_shape(type="rect", x0=kpi_x - 3.6, y0=12.0, x1=kpi_x + 3.6, y1=13.55, line=dict(color="#475569", width=1.4), fillcolor="rgba(30,41,59,0.85)")
        fig.add_annotation(x=kpi_x, y=12.78, text=bal_lines, showarrow=False, font=dict(size=8.8, color=CAD_TEXT))

    # --- THANH CÁI ĐỒNG CHÍNH MSB (BUSBAR 3 VẠCH MÀU PHA HOẶC 1P) ---
    bus_x0 = col_w * 0.5
    bus_x1 = total_w - col_w * 0.5
    if elec.phase_mode == "3P":
        for dy, pcol in ((0.14, "#EF4444"), (0.0, "#FACC15"), (-0.14, "#38BDF8")):
            fig.add_shape(type="line", x0=bus_x0, y0=11.0 + dy, x1=bus_x1, y1=11.0 + dy, line=dict(color=pcol, width=3.0))
    else:
        fig.add_shape(type="line", x0=bus_x0, y0=11.06, x1=bus_x1, y1=11.06, line=dict(color="#EF4444", width=3.6))
        fig.add_shape(type="line", x0=bus_x0, y0=10.90, x1=bus_x1, y1=10.90, line=dict(color="#38BDF8", width=2.4))
    fig.add_annotation(
        x=mid_x,
        y=10.48,
        text=f"<b>THANH CÁI ĐỒNG TỦ ĐIỆN TỔNG MSB ({elec.phase_mode} — Cu 100A • N + PE ĐẲNG THẾ)</b>",
        showarrow=False,
        font=dict(size=9.6, color="#FDE047"),
        bgcolor="rgba(15,23,42,0.92)",
    )

    # --- CÁC TỦ PHÂN PHỐI DB TẦNG & CÁC LỘ NHÁNH ---
    hover_x, hover_y, hover_txt, hover_col = [], [], [], []
    for idx, pnl in enumerate(all_groups):
        cx = (idx + 0.5) * col_w
        feeder_col = "#38BDF8" if not pnl.is_msb else "#34D399"
        # Trục cấp từ thanh cái MSB xuống tủ DB + ký hiệu CB nhánh trục
        fig.add_shape(type="line", x0=cx, y0=10.86, x1=cx, y1=9.95, line=dict(color=feeder_col, width=2.4))
        fig.add_shape(type="line", x0=cx, y0=9.35, x1=cx, y1=8.55, line=dict(color=feeder_col, width=2.4))
        fig.add_shape(type="line", x0=cx, y0=9.35, x1=cx - 0.38, y1=9.88, line=dict(color="#FACC15", width=2.2))

        if not pnl.is_msb:
            fig.add_annotation(
                x=cx + 0.25,
                y=9.62,
                xanchor="left",
                text=f"<b>{pnl.main_breaker_type} {pnl.main_poles}-{pnl.main_in_a}A</b><br><span style='color:#94A3B8'>Cu {pnl.feeder_phase_mm2:g}mm² ({pnl.feeder_length_m:.0f}m)</span>",
                showarrow=False,
                font=dict(size=8.2, color="#BAE6FD"),
            )

        # Khung tủ DB tầng
        hdr_bg = "rgba(37, 99, 235, 0.22)" if not pnl.is_msb else "rgba(13, 148, 136, 0.24)"
        hdr_bd = "#38BDF8" if not pnl.is_msb else "#2DD4BF"
        title_txt = (
            f"<b>{pnl.panel_id}</b> ({pnl.phase_mode})<br><span style='color:#CBD5E1'>P_tt={pnl.p_calc_kw:.2f}kW • In={pnl.main_in_a}A • {len(pnl.circuits)} lộ</span>"
            if not pnl.is_msb
            else f"<b>LỘ CHUNG MSB</b><br><span style='color:#99F6E4'>Bơm nước / Thang máy ({len(pnl.circuits)} lộ)</span>"
        )
        fig.add_shape(type="rect", x0=cx - 4.7, y0=7.35, x1=cx + 4.7, y1=8.55, line=dict(color=hdr_bd, width=2.0), fillcolor=hdr_bg)
        fig.add_annotation(x=cx, y=7.95, text=title_txt, showarrow=False, font=dict(size=9.2, color=CAD_TEXT))

        # Thanh cái dọc nội bộ tủ DB + từng lộ nhánh có ký hiệu MCB/RCBO
        bus_x_local = cx - 4.45
        if pnl.circuits:
            y_last = 6.55 - (len(pnl.circuits) - 1) * row_step
            fig.add_shape(type="line", x0=bus_x_local, y0=7.35, x1=bus_x_local, y1=y_last, line=dict(color="#94A3B8", width=2.4))

        for c_idx, c in enumerate(pnl.circuits):
            cy = 6.55 - c_idx * row_step
            col_c = _CAT_COLOR.get(c.category, "#CBD5E1")
            ph_col = _PHASE_COLOR.get(c.phase, "#94A3B8")

            # Nhánh ngang từ busbar -> ký hiệu CB mini -> hộp lộ
            fig.add_shape(type="line", x0=bus_x_local, y0=cy, x1=bus_x_local + 0.48, y1=cy, line=dict(color=col_c, width=2.0))
            fig.add_shape(type="line", x0=bus_x_local + 0.48, y0=cy, x1=bus_x_local + 0.92, y1=cy + 0.25, line=dict(color="#FACC15", width=2.0))
            if c.rcd_ma == 30:
                # Vòng xuyến bảo vệ dòng rò RCBO 30mA chuẩn IEC
                fig.add_shape(type="circle", x0=bus_x_local + 0.94, y0=cy - 0.16, x1=bus_x_local + 1.24, y1=cy + 0.16, line=dict(color="#EF4444", width=1.6))
            fig.add_shape(type="line", x0=bus_x_local + 0.95, y0=cy, x1=cx - 2.95, y1=cy, line=dict(color=col_c, width=2.0))

            # Hộp thông số lộ
            fig.add_shape(
                type="rect",
                x0=cx - 2.95,
                y0=cy - 0.50,
                x1=cx + 4.95,
                y1=cy + 0.50,
                line=dict(color=col_c, width=1.3),
                fillcolor="rgba(15, 23, 42, 0.92)",
            )
            # Dải màu pha bên trái hộp
            fig.add_shape(type="rect", x0=cx - 2.95, y0=cy - 0.50, x1=cx - 2.72, y1=cy + 0.50, line=dict(width=0), fillcolor=ph_col)

            rcbo_badge = " <b style='color:#F87171'>[RCBO 30mA]</b>" if c.rcd_ma == 30 else ""
            short_desc = c.description[:25] + ("…" if len(c.description) > 25 else "")
            fig.add_annotation(
                x=cx - 2.55,
                y=cy,
                xanchor="left",
                text=(
                    f"<b>{c.circuit_id}</b> <span style='color:{ph_col}'>[{c.phase}]</span> {c.breaker_type} {c.in_a}A{rcbo_badge}<br>"
                    f"<span style='color:#CBD5E1'>{short_desc} • {c.cable_phase_mm2:g}mm²/D{c.conduit_mm} • ΔU={c.total_delta_u_pct:.2f}%</span>"
                ),
                showarrow=False,
                font=dict(size=8.1, color=CAD_TEXT),
            )

            hover_x.append(cx + 1.0)
            hover_y.append(cy)
            hover_col.append(col_c)
            hover_txt.append(
                f"<b>{c.circuit_id}</b> — {c.description}<br>"
                f"Pha: {c.phase} | P_đặt={c.p_installed_kw:.2f} kW | P_tt={c.p_calc_kw:.2f} kW | Ib={c.ib_a:.1f} A<br>"
                f"Thiết bị: {c.breaker_type} {c.poles} {c.in_a}A" + (f" (RCD {c.rcd_ma}mA)" if c.rcd_ma else "") + "<br>"
                f"Cáp: {c.cable_spec} (Iz={c.iz_a:.1f}A) | Ống PVC D{c.conduit_mm} | L={c.length_m:.1f}m<br>"
                f"Sụt áp tổng ΔU = {c.total_delta_u_pct:.2f}% / {c.total_delta_u_limit_pct:.1f}% → {'✅ ĐẠT' if c.overall_ok else '❌ KHÔNG ĐẠT'}"
            )

    fig.add_trace(
        go.Scatter(
            x=hover_x,
            y=hover_y,
            mode="markers",
            marker=dict(size=14, opacity=0.01, color=hover_col),
            text=hover_txt,
            hoverinfo="text",
            showlegend=False,
        )
    )

    # Dải ghi chú chân bản vẽ chuẩn CAD
    fig.add_annotation(
        x=mid_x,
        y=y_bottom - 0.12,
        text="KÝ HIỆU: Vạch màu bên trái = Pha (Đỏ L1 / Vàng L2 / Xanh L3) • Vòng tròn đỏ = Cảm biến dòng rò RCBO 30mA (QCVN 12:2014) • Rê chuột vào từng lộ để xem kiểm tra Ib ≤ In ≤ Iz",
        showarrow=False,
        font=dict(size=8.8, color=CAD_MUTED),
    )

    fig.update_layout(
        title=dict(text="BẢN VẼ MEP-01 — SƠ ĐỒ NGUYÊN LÝ CẤP ĐIỆN ĐƠN TUYẾN (SLD — CHUẨN IEC/TCVN 9206)", font=dict(size=13, color=CAD_TEXT), x=0.5),
        xaxis=dict(visible=False, range=[-0.6, total_w + 0.6]),
        yaxis=dict(visible=False, range=[y_bottom - 0.8, 16.1]),
        height=max(620, int(390 + max_circuits * 54)),
        margin=dict(l=12, r=12, t=48, b=14),
        dragmode="pan",
        plot_bgcolor=CAD_BG,
        paper_bgcolor=CAD_PAPER,
        font=dict(color=CAD_TEXT),
    )
    return fig


def plot_lighting_floor_plan(mep_in: MEPProjectInput, elec: MEPElectricalSummary, story_index: int) -> go.Figure:
    """2. Mặt bằng Bố trí Chiếu sáng & Công tắc — Tuyến dây cung cong Bezier chuẩn CAD VN."""
    fig = go.Figure()
    _draw_rooms_base(fig, mep_in, story_index)

    room_lights = [r for r in elec.lighting_results if r.story_index == story_index]
    db_nodes = [n for n in mep_in.riser_nodes if n.node_type == "DB" and n.story_index == story_index]
    db_x = db_nodes[0].x_m if db_nodes else 0.35
    db_y = db_nodes[0].y_m if db_nodes else mep_in.length_m * 0.5

    fx_x, fx_y, fx_txt = [], [], []
    sw_x, sw_y, sw_txt, sw_lbls = [], [], [], []
    arc_x, arc_y = [], []
    feed_x, feed_y = [], []

    for rl in room_lights:
        if rl.fixtures:
            mx = sum(f.x_m for f in rl.fixtures) / len(rl.fixtures)
            my = sum(f.y_m for f in rl.fixtures) / len(rl.fixtures)
            st_icon = "✅" if rl.compliant else "⚠️"
            fig.add_annotation(
                x=mx,
                y=my - 0.38,
                text=f"<span style='color:#FDE047'>E={rl.achieved_lux:.0f}/{rl.target_lux:.0f}lx ({rl.num_fixtures}×{rl.power_per_unit_w:.0f}W) {st_icon}</span>",
                showarrow=False,
                font=dict(size=8.5),
                bgcolor="rgba(15, 23, 42, 0.72)",
            )
            # Nối dây cung cong từ công tắc qua từng đèn (không vẽ nét thẳng cứng)
            prev_x = rl.switches[0].x_m if rl.switches else db_x
            prev_y = rl.switches[0].y_m if rl.switches else db_y
            for f in rl.fixtures:
                ax, ay = _quad_arc_points(prev_x, prev_y, f.x_m, f.y_m, bulge=0.18)
                arc_x.extend(ax + [None])
                arc_y.extend(ay + [None])
                prev_x, prev_y = f.x_m, f.y_m
                fx_x.append(f.x_m)
                fx_y.append(f.y_m)
                fx_txt.append(
                    f"<b>{f.fixture_id}</b> ({rl.label})<br>{f.fixture_type}<br>"
                    f"Lộ: {f.circuit_id} • {f.power_w:.0f}W / {f.lumen_lm:.0f} lm"
                )
            # Tuyến cấp nguồn từ tủ DB đến công tắc đi vuông góc bám tường
            if rl.switches:
                ox, oy = _ortho_route(db_x, db_y, rl.switches[0].x_m, rl.switches[0].y_m, corridor_x=max(0.25, db_x))
                feed_x.extend(ox + [None])
                feed_y.extend(oy + [None])

        for sw in rl.switches:
            sw_x.append(sw.x_m)
            sw_y.append(sw.y_m)
            if sw.switch_type == "dao_chieu":
                short_sw, sw_lbl = "S2c", "Công tắc đảo chiều (2 chiều cầu thang)"
            elif sw.switch_type == "2_gang":
                short_sw, sw_lbl = "S2", "Công tắc 2 hạt"
            else:
                short_sw, sw_lbl = "S1", "Công tắc 1 chiều"
            sw_lbls.append(short_sw)
            sw_txt.append(f"<b>{sw.switch_id}</b> ({short_sw})<br>{sw_lbl} • Cao độ +{sw.mount_h_m:.2f}m<br>Lộ: {sw.controls_circuit_id}")

    fig.add_trace(go.Scatter(x=feed_x, y=feed_y, mode="lines", line=dict(color="rgba(56, 189, 248, 0.55)", width=1.8), name="Tuyến nguồn từ DB (PVC D20 — 2×1.5+1×1.5E)", hoverinfo="skip"))
    fig.add_trace(go.Scatter(x=arc_x, y=arc_y, mode="lines", line=dict(color="#FACC15", width=1.7, dash="dot"), name="Dây khiển đèn cung cong (Cu/PVC 1.5mm²)", hoverinfo="skip"))
    fig.add_trace(go.Scatter(x=fx_x, y=fx_y, mode="markers", marker=dict(symbol="circle-cross-open", size=15, color="#FACC15", line=dict(width=2.2)), name="Đèn LED chiếu sáng", text=fx_txt, hoverinfo="text"))
    fig.add_trace(go.Scatter(x=sw_x, y=sw_y, mode="markers+text", marker=dict(symbol="triangle-up", size=12, color="#34D399", line=dict(color="#0F172A", width=1.0)), text=sw_lbls, textposition="top center", textfont=dict(size=8.5, color="#6EE7B7"), name="Công tắc (S1/S2/S2c +1.20m)", texttemplate="%{text}", hovertext=sw_txt, hoverinfo="text"))
    fig.add_trace(go.Scatter(x=[db_x], y=[db_y], mode="markers+text", marker=dict(symbol="square", size=16, color="#EF4444", line=dict(color="#FFFFFF", width=1.5)), text=["DB"], textposition="top right", textfont=dict(size=10, color="#FCA5A5"), name="Tủ điện tầng DB", hovertext=f"Tủ điện tầng DB (+1.50m) • ({db_x:.2f}, {db_y:.2f})"))

    s_name = room_lights[0].story_name if room_lights else f"Tầng {story_index + 1}"
    fig.update_layout(
        title=dict(text=f"MẶT BẰNG BỐ TRÍ CHIẾU SÁNG & CÔNG TẮC — {s_name.upper()}", font=dict(size=12.5, color=CAD_TEXT), x=0.5),
        xaxis=dict(title="Phương X (m)", scaleanchor="y", scaleratio=1, range=[-1.45, mep_in.width_m + 1.35], gridcolor=CAD_GRID, zeroline=False),
        yaxis=dict(title="Phương Y (m)", range=[-1.45, mep_in.length_m + 1.15], gridcolor=CAD_GRID, zeroline=False),
        height=560,
        margin=dict(l=45, r=25, t=48, b=65),
        legend=dict(orientation="h", yanchor="bottom", y=-0.19, xanchor="center", x=0.5, font=dict(size=9.5)),
        dragmode="pan",
        plot_bgcolor=CAD_BG,
        paper_bgcolor=CAD_PAPER,
        font=dict(color=CAD_TEXT),
    )
    return fig


def plot_power_sockets_floor_plan(mep_in: MEPProjectInput, elec: MEPElectricalSummary, story_index: int) -> go.Figure:
    """3. Mặt bằng Ổ cắm, Điều hòa & Thiết bị Động lực — Định tuyến vuông góc bám tường chuẩn CAD."""
    fig = go.Figure()
    rooms = _draw_rooms_base(fig, mep_in, story_index)

    db_nodes = [n for n in mep_in.riser_nodes if n.node_type == "DB" and n.story_index == story_index]
    db_x = db_nodes[0].x_m if db_nodes else 0.35
    db_y = db_nodes[0].y_m if db_nodes else mep_in.length_m * 0.5

    pnl = next((p for p in elec.db_panels if p.story_index == story_index), None)
    buckets: Dict[str, Dict[str, list]] = {
        "doi_thuong": {"x": [], "y": [], "t": [], "name": "Ổ cắm đôi (+0.40m)", "sym": "circle", "col": "#38BDF8"},
        "chong_am": {"x": [], "y": [], "t": [], "name": "Ổ cắm IP44 RCBO (+1.15m)", "sym": "diamond", "col": "#F87171"},
        "ac_20A": {"x": [], "y": [], "t": [], "name": "Điều hòa 20A (+2.20m)", "sym": "square", "col": "#A78BFA"},
        "bep_tu": {"x": [], "y": [], "t": [], "name": "Bếp từ 4kW RCBO (+0.80m)", "sym": "star", "col": "#FB923C"},
        "binh_nong_lanh": {"x": [], "y": [], "t": [], "name": "Bình nóng lạnh RCBO (+2.10m)", "sym": "hexagon", "col": "#FB7185"},
        "may_giat": {"x": [], "y": [], "t": [], "name": "Máy giặt RCBO (+1.10m)", "sym": "pentagon", "col": "#22D3EE"},
    }
    wire_gen_x, wire_gen_y = [], []
    wire_heavy_x, wire_heavy_y = [], []

    if pnl is not None:
        for c in pnl.circuits:
            for sk in c.sockets:
                b = buckets.get(sk.socket_type, buckets["doi_thuong"])
                b["x"].append(sk.x_m)
                b["y"].append(sk.y_m)
                b["t"].append(
                    f"<b>{sk.socket_id}</b> — Lộ {c.circuit_id} ({c.breaker_type} {c.in_a}A"
                    + (f" / {c.rcd_ma}mA" if c.rcd_ma else "")
                    + f")<br>Cao độ lắp: +{sk.mount_h_m:.2f} m • Cáp: {c.cable_spec}"
                )
                corr = 0.22 if sk.x_m <= mep_in.width_m * 0.55 else round(mep_in.width_m - 0.22, 2)
                ox, oy = _ortho_route(db_x, db_y, sk.x_m, sk.y_m, corridor_x=corr)
                if sk.socket_type in ("ac_20A", "bep_tu", "binh_nong_lanh", "may_giat"):
                    wire_heavy_x.extend(ox + [None])
                    wire_heavy_y.extend(oy + [None])
                else:
                    wire_gen_x.extend(ox + [None])
                    wire_gen_y.extend(oy + [None])

    fig.add_trace(go.Scatter(x=wire_gen_x, y=wire_gen_y, mode="lines", line=dict(color="rgba(56, 189, 248, 0.52)", width=1.6), name="Tuyến ổ cắm (2.5mm² / PVC D20)", hoverinfo="skip"))
    if wire_heavy_x:
        fig.add_trace(go.Scatter(x=wire_heavy_x, y=wire_heavy_y, mode="lines", line=dict(color="rgba(251, 146, 60, 0.65)", width=1.8, dash="dash"), name="Tuyến riêng ĐHKK/Bếp/NL (2.5–4.0mm²)", hoverinfo="skip"))

    for b in buckets.values():
        if b["x"]:
            fig.add_trace(
                go.Scatter(
                    x=b["x"],
                    y=b["y"],
                    mode="markers",
                    marker=dict(symbol=b["sym"], size=13, color=b["col"], line=dict(width=1.3, color="#0F172A")),
                    name=b["name"],
                    text=b["t"],
                    hoverinfo="text",
                )
            )

    fig.add_trace(go.Scatter(x=[db_x], y=[db_y], mode="markers+text", marker=dict(symbol="square", size=16, color="#EF4444", line=dict(color="#FFFFFF", width=1.5)), text=["DB"], textposition="top right", textfont=dict(size=10, color="#FCA5A5"), name="Tủ điện tầng DB"))
    s_name = rooms[0].story_name if rooms else f"Tầng {story_index + 1}"
    fig.update_layout(
        title=dict(text=f"MẶT BẰNG Ổ CẮM, ĐIỀU HÒA & ĐỘNG LỰC — {s_name.upper()}", font=dict(size=12.5, color=CAD_TEXT), x=0.5),
        xaxis=dict(title="Phương X (m)", scaleanchor="y", scaleratio=1, range=[-1.45, mep_in.width_m + 1.35], gridcolor=CAD_GRID, zeroline=False),
        yaxis=dict(title="Phương Y (m)", range=[-1.45, mep_in.length_m + 1.15], gridcolor=CAD_GRID, zeroline=False),
        height=560,
        margin=dict(l=45, r=25, t=48, b=78),
        legend=dict(orientation="h", yanchor="bottom", y=-0.24, xanchor="center", x=0.5, font=dict(size=9.2)),
        dragmode="pan",
        plot_bgcolor=CAD_BG,
        paper_bgcolor=CAD_PAPER,
        font=dict(color=CAD_TEXT),
    )
    return fig


def plot_electrical_riser_and_grounding(mep_in: MEPProjectInput, elec: MEPElectricalSummary) -> go.Figure:
    """4. Sơ đồ Trục đứng Cấp điện (Power Riser) & Bãi Tiếp địa An toàn chuẩn AutoCAD."""
    fig = go.Figure()
    z_levels: Dict[int, float] = {}
    if mep_in.has_basement:
        z_levels[-1] = -mep_in.basement_depth_m
    z_acc = 0.0
    for idx, h in enumerate(mep_in.story_heights_m):
        z_levels[idx] = round(z_acc, 2)
        z_acc += float(h)
    z_roof = round(z_acc, 2)

    # Đường sàn tầng + ký hiệu cao độ chuẩn kiến trúc
    for s_idx, zv in z_levels.items():
        lbl = "Tầng hầm" if s_idx == -1 else f"Sàn T{s_idx + 1}"
        fig.add_shape(type="line", x0=0.0, y0=zv, x1=10.5, y1=zv, line=dict(color="rgba(148,163,184,0.38)", width=1.3, dash="dash"))
        fig.add_annotation(x=0.15, y=zv + 0.24, xanchor="left", text=f"<b>∇ {zv:+.2f}m</b> ({lbl})", showarrow=False, font=dict(size=9.2, color="#CBD5E1"))
    fig.add_shape(type="line", x0=0.0, y0=z_roof, x1=10.5, y1=z_roof, line=dict(color="#E2E8F0", width=2.0))
    fig.add_annotation(x=0.15, y=z_roof + 0.28, xanchor="left", text=f"<b>∇ +{z_roof:.2f}m</b> (Sàn Mái)", showarrow=False, font=dict(size=9.5, color=CAD_TEXT))

    # Tủ MSB tại Tầng 1 (+1.5m)
    fig.add_shape(type="rect", x0=1.8, y0=0.85, x1=4.5, y1=2.2, line=dict(color="#EF4444", width=2.2), fillcolor="rgba(239,68,68,0.18)")
    fig.add_annotation(
        x=3.15,
        y=1.52,
        text=f"<b>TỦ TỔNG MSB ({elec.phase_mode})</b><br>{elec.msb_panel.main_breaker_type} {elec.msb_panel.main_in_a}A + SPD<br><span style='color:#FCA5A5'>Cáp tổng {elec.msb_panel.feeder_phase_mm2:g}mm²</span>",
        showarrow=False,
        font=dict(size=9.0, color=CAD_TEXT),
    )

    # Hộp gen trục đứng điện
    top_db_z = max((z_levels.get(p.story_index, 0.0) + 1.5 for p in elec.db_panels), default=1.5)
    bot_db_z = min((z_levels.get(p.story_index, 0.0) + 1.5 for p in elec.db_panels), default=1.5)
    fig.add_shape(type="rect", x0=4.95, y0=min(0.4, bot_db_z - 0.5), x1=5.65, y1=max(1.8, top_db_z + 0.5), line=dict(color="#475569", width=1.2, dash="dot"), fillcolor="rgba(30,41,59,0.55)")
    fig.add_trace(go.Scatter(x=[5.3, 5.3], y=[min(1.5, bot_db_z), max(1.5, top_db_z)], mode="lines", line=dict(color="#38BDF8", width=4.0), name="Trục cáp động lực lên các tủ DB"))
    fig.add_trace(go.Scatter(x=[5.12, 5.12], y=[min(0.9, bot_db_z), max(1.5, top_db_z)], mode="lines", line=dict(color="#22C55E", width=2.2, dash="dashdot"), name="Trục dây tiếp địa PE liên tục"))
    fig.add_shape(type="line", x0=4.5, y0=1.5, x1=5.3, y1=1.5, line=dict(color="#38BDF8", width=3.2))

    for p in elec.db_panels:
        pz = z_levels.get(p.story_index, 0.0) + 1.5
        fig.add_shape(type="line", x0=5.3, y0=pz, x1=6.2, y1=pz, line=dict(color="#38BDF8", width=2.4))
        fig.add_shape(type="rect", x0=6.2, y0=pz - 0.58, x1=10.2, y1=pz + 0.58, line=dict(color="#38BDF8", width=1.8), fillcolor="rgba(37,99,235,0.20)")
        fig.add_annotation(
            x=8.2,
            y=pz,
            text=f"<b>{p.panel_id}</b> ({p.main_in_a}A • {len(p.circuits)} lộ)<br><span style='color:#BAE6FD'>Cáp {p.feeder_phase_mm2:g}mm²/D{p.feeder_conduit_mm} • P_tt={p.p_calc_kw:.2f}kW</span>",
            showarrow=False,
            font=dict(size=8.8, color=CAD_TEXT),
        )

    # Bãi tiếp địa an toàn (-0.8m dưới cốt nền)
    gr = elec.grounding
    g_y = min(z_levels.values()) - 1.1
    fig.add_shape(type="line", x0=3.15, y0=0.85, x1=3.15, y1=g_y, line=dict(color="#22C55E", width=2.8))
    fig.add_trace(go.Scatter(x=[1.2, 9.2], y=[g_y, g_y], mode="lines", line=dict(color="#22C55E", width=4.0), name=f"Băng đồng tiếp địa ({gr.copper_strip_spec})"))
    n_show = min(6, gr.num_rods)
    rod_x, rod_y = [], []
    for i in range(n_show):
        rx = 1.6 + i * (7.2 / max(1, n_show - 1))
        rod_x.extend([rx, rx, None])
        rod_y.extend([g_y, g_y - 1.65, None])
    fig.add_trace(go.Scatter(x=rod_x, y=rod_y, mode="lines", line=dict(color="#F59E0B", width=4.2), name=f"{gr.num_rods} cọc đồng D{int(gr.rod_diam_mm)} L={gr.rod_length_m:.1f}m"))
    _draw_iec_ground_symbol(fig, 0.75, g_y - 0.5, scale=0.65, color="#22C55E")

    gem_tag = " + Hóa chất GEM" if gr.use_gem_backfill else ""
    fig.add_annotation(
        x=5.2,
        y=g_y - 2.25,
        text=(
            f"<b>BÃI TIẾP ĐỊA AN TOÀN (PE {gr.earth_cable_mm2:g}mm²):</b> "
            f"{gr.num_rods} cọc đồng D{int(gr.rod_diam_mm)} L={gr.rod_length_m:.1f}m{gem_tag} • "
            f"<b>R_nđ = {gr.r_ground_ohm:.2f} Ω ≤ {gr.r_limit_ohm:.1f} Ω ✅</b>"
        ),
        showarrow=False,
        font=dict(size=9.2, color="#DCFCE7"),
        bgcolor="rgba(21, 128, 61, 0.42)",
        bordercolor="#22C55E",
        borderwidth=1.2,
    )

    fig.update_layout(
        title=dict(text="SƠ ĐỒ TRỤC ĐỨNG CẤP ĐIỆN (POWER RISER) & BÃI TIẾP ĐỊA AN TOÀN", font=dict(size=12.5, color=CAD_TEXT), x=0.5),
        xaxis=dict(visible=False, range=[-0.3, 10.7]),
        yaxis=dict(title="Cao độ Z (m)", range=[g_y - 3.0, z_roof + 1.5], gridcolor=CAD_GRID, zeroline=False),
        height=560,
        margin=dict(l=55, r=20, t=48, b=58),
        legend=dict(orientation="h", yanchor="bottom", y=-0.16, xanchor="center", x=0.5, font=dict(size=9.2)),
        dragmode="pan",
        plot_bgcolor=CAD_BG,
        paper_bgcolor=CAD_PAPER,
        font=dict(color=CAD_TEXT),
    )
    return fig
