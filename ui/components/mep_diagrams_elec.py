"""Bộ 4 Sơ đồ & Bản vẽ 2D tương tác cho Hệ thống Điện MEP (Plotly):
1. Sơ đồ nguyên lý cấp điện đơn tuyến (SLD)
2. Mặt bằng Bố trí Chiếu sáng & Công tắc
3. Mặt bằng Ổ cắm, Điều hòa & Động lực
4. Sơ đồ Trục đứng Cấp điện (Riser) & Hệ thống Tiếp địa
"""

from __future__ import annotations

from typing import Dict, List

import plotly.graph_objects as go

from core.mep.mep_models import MEPElectricalSummary, MEPProjectInput

_CAT_COLOR: Dict[str, str] = {
    "lighting": "#D97706",
    "socket_general": "#2563EB",
    "socket_wet": "#DC2626",
    "ac": "#7C3AED",
    "kitchen_cooker": "#EA580C",
    "water_heater": "#E11D48",
    "laundry": "#0891B2",
    "pump": "#0D9488",
    "elevator": "#4F46E5",
}

_ROOM_FILL: Dict[str, str] = {
    "living": "rgba(254, 243, 199, 0.35)",
    "kitchen": "rgba(255, 237, 213, 0.45)",
    "bedroom": "rgba(219, 234, 254, 0.35)",
    "wc": "rgba(207, 250, 254, 0.55)",
    "stair_hall": "rgba(229, 231, 235, 0.45)",
    "balcony": "rgba(220, 252, 231, 0.35)",
    "rooftop": "rgba(220, 252, 231, 0.30)",
    "basement_garage": "rgba(226, 232, 240, 0.45)",
    "study": "rgba(237, 233, 254, 0.35)",
}


def _draw_rooms_base(fig: go.Figure, mep_in: MEPProjectInput, story_index: int) -> List:
    rooms = [r for r in mep_in.rooms if r.story_index == story_index]
    # Khung bao lô đất
    fig.add_shape(
        type="rect",
        x0=0,
        y0=0,
        x1=mep_in.width_m,
        y1=mep_in.length_m,
        line=dict(color="#1E293B", width=2.5),
        fillcolor="rgba(248, 250, 252, 0.9)",
        layer="below",
    )
    for r in rooms:
        fig.add_shape(
            type="rect",
            x0=r.x0_m,
            y0=r.y0_m,
            x1=r.x1_m,
            y1=r.y1_m,
            line=dict(color="#475569", width=1.4),
            fillcolor=_ROOM_FILL.get(r.room_type, "rgba(241,245,249,0.4)"),
            layer="below",
        )
        fig.add_annotation(
            x=0.5 * (r.x0_m + r.x1_m),
            y=r.y1_m - 0.32,
            text=f"<b>{r.label}</b> ({r.area_m2:.1f}m²)",
            showarrow=False,
            font=dict(size=10, color="#334155"),
        )
    # Vẽ lưới trục Kết cấu mờ
    for idx, gx in enumerate(mep_in.grid_x_m):
        fig.add_shape(type="line", x0=gx, y0=-0.4, x1=gx, y1=mep_in.length_m + 0.4, line=dict(color="#CBD5E1", width=1, dash="dot"))
        fig.add_annotation(x=gx, y=-0.55, text=f"Trục {idx + 1}", showarrow=False, font=dict(size=9, color="#64748B"))
    for idx, gy in enumerate(mep_in.grid_y_m):
        fig.add_shape(type="line", x0=-0.4, y0=gy, x1=mep_in.width_m + 0.4, y1=gy, line=dict(color="#CBD5E1", width=1, dash="dot"))
        fig.add_annotation(x=-0.55, y=gy, text=chr(65 + idx), showarrow=False, font=dict(size=9, color="#64748B"))
    return rooms


def plot_electrical_sld(elec: MEPElectricalSummary) -> go.Figure:
    """1. Sơ đồ nguyên lý cấp điện đơn tuyến (Single-Line Diagram — SLD)."""
    fig = go.Figure()
    msb = elec.msb_panel
    all_groups = list(elec.db_panels) + [msb]
    n_cols = max(2, len(all_groups))
    col_w = 10.0
    total_w = n_cols * col_w

    # Tầng 1 (đỉnh): Công tơ EVN -> MCCB tổng MSB -> Thanh cái MSB + SPD
    mid_x = total_w * 0.5
    fig.add_shape(type="rect", x0=mid_x - 3.6, y0=12.6, x1=mid_x + 3.6, y1=14.1, line=dict(color="#0F172A", width=2), fillcolor="#EFF6FF")
    fig.add_annotation(
        x=mid_x,
        y=13.35,
        text=f"<b>CÔNG TƠ EVN ({elec.phase_mode})</b><br>P_tt={elec.total_p_calc_kw:.2f} kW • Ib={elec.total_ib_a:.1f} A",
        showarrow=False,
        font=dict(size=11, color="#0F172A"),
    )
    # Đường cáp tổng EVN -> MSB
    fig.add_shape(type="line", x0=mid_x, y0=12.6, x1=mid_x, y1=10.6, line=dict(color="#DC2626", width=3))
    fig.add_annotation(
        x=mid_x + 0.3,
        y=11.6,
        xanchor="left",
        text=f"<b>{msb.main_breaker_type} {msb.main_poles}-{msb.main_in_a}A (RCD {msb.main_rcd_ma}mA)</b><br>{msb.feeder_cable_spec} • PVC D{msb.feeder_conduit_mm}",
        showarrow=False,
        font=dict(size=10, color="#991B1B"),
    )

    # Khối SPD bên trái thanh cái MSB
    fig.add_shape(type="line", x0=mid_x - 3.2, y0=10.6, x1=mid_x - 3.2, y1=11.6, line=dict(color="#16A34A", width=2, dash="dash"))
    fig.add_shape(type="rect", x0=mid_x - 5.6, y0=11.6, x1=mid_x - 0.9, y1=12.4, line=dict(color="#15803D", width=1.5), fillcolor="#DCFCE7")
    fig.add_annotation(
        x=mid_x - 3.25,
        y=12.0,
        text=f"<b>SPD {elec.grounding.spd_imax_ka}kA</b> → PE (R={elec.grounding.r_ground_ohm:.2f}Ω)",
        showarrow=False,
        font=dict(size=9, color="#166534"),
    )

    # Thanh cái chính MSB
    bus_x0 = col_w * 0.5
    bus_x1 = total_w - col_w * 0.5
    fig.add_shape(type="line", x0=bus_x0, y0=10.6, x1=bus_x1, y1=10.6, line=dict(color="#0F172A", width=5))
    bal_txt = (
        f"THANH CÁI MSB ({elec.phase_mode} — L1:{elec.phase_loads_kw.get('L1',0):.1f} / L2:{elec.phase_loads_kw.get('L2',0):.1f} / L3:{elec.phase_loads_kw.get('L3',0):.1f} kW • Lệch {elec.phase_imbalance_pct:.1f}%)"
        if elec.phase_mode == "3P"
        else f"THANH CÁI MSB (1P 220V — P_lắp={elec.total_p_installed_kw:.1f} kW)"
    )
    fig.add_annotation(x=mid_x, y=10.2, text=f"<b>{bal_txt}</b>", showarrow=False, font=dict(size=10, color="#1E293B"))

    # Vẽ từng cột tủ DB tầng và cột lộ chung MSB
    max_circuits = max((len(p.circuits) for p in all_groups), default=3)
    y_bottom = max(0.0, 6.2 - max_circuits * 1.15)

    hover_x, hover_y, hover_txt, hover_col = [], [], [], []
    for idx, pnl in enumerate(all_groups):
        cx = (idx + 0.5) * col_w
        # Đường trục từ thanh cái MSB xuống tủ DB
        fig.add_shape(type="line", x0=cx, y0=10.6, x1=cx, y1=8.6, line=dict(color="#2563EB" if not pnl.is_msb else "#0D9488", width=2.4))
        if not pnl.is_msb:
            fig.add_annotation(
                x=cx,
                y=9.55,
                text=f"{pnl.main_breaker_type} {pnl.main_poles}-{pnl.main_in_a}A<br>{pnl.feeder_phase_mm2:g}mm² ({pnl.feeder_length_m:.0f}m)",
                showarrow=False,
                font=dict(size=8.5, color="#1D4ED8"),
                bgcolor="rgba(255,255,255,0.88)",
            )
        # Hộp tiêu đề tủ DB
        hdr_bg = "#DBEAFE" if not pnl.is_msb else "#CCFBF1"
        hdr_bd = "#1D4ED8" if not pnl.is_msb else "#0F766E"
        title_txt = f"<b>{pnl.panel_id}</b> ({pnl.phase_mode})<br>P={pnl.p_calc_kw:.1f}kW • {pnl.main_in_a}A" if not pnl.is_msb else "<b>LỘ CHUNG MSB</b><br>Bơm / Thang máy"
        fig.add_shape(type="rect", x0=cx - 3.6, y0=7.5, x1=cx + 3.6, y1=8.6, line=dict(color=hdr_bd, width=1.8), fillcolor=hdr_bg)
        fig.add_annotation(x=cx, y=8.05, text=title_txt, showarrow=False, font=dict(size=9.5, color="#0F172A"))

        # Các lộ nhánh dọc dưới tủ DB
        if pnl.circuits:
            fig.add_shape(type="line", x0=cx - 3.3, y0=7.5, x1=cx - 3.3, y1=7.1 - (len(pnl.circuits) - 1) * 1.12, line=dict(color="#475569", width=2))
        for c_idx, c in enumerate(pnl.circuits):
            cy = 6.75 - c_idx * 1.12
            col_c = _CAT_COLOR.get(c.category, "#334155")
            fig.add_shape(type="line", x0=cx - 3.3, y0=cy, x1=cx - 2.6, y1=cy, line=dict(color=col_c, width=2))
            rcbo_tag = " [30mA]" if c.rcd_ma == 30 else ""
            fig.add_shape(
                type="rect",
                x0=cx - 2.6,
                y0=cy - 0.42,
                x1=cx + 4.3,
                y1=cy + 0.42,
                line=dict(color=col_c, width=1.3),
                fillcolor="rgba(255,255,255,0.95)",
            )
            short_desc = c.description[:28] + ("…" if len(c.description) > 28 else "")
            fig.add_annotation(
                x=cx - 2.4,
                y=cy,
                xanchor="left",
                text=(
                    f"<b>{c.circuit_id}</b> [{c.phase}] {c.breaker_type} {c.in_a}A{rcbo_tag}<br>"
                    f"<span style='color:#475569'>{short_desc} | {c.cable_phase_mm2:g}mm² | ΔU={c.total_delta_u_pct:.2f}%</span>"
                ),
                showarrow=False,
                font=dict(size=8.2, color="#0F172A"),
            )
            hover_x.append(cx + 0.8)
            hover_y.append(cy)
            hover_col.append(col_c)
            hover_txt.append(
                f"<b>{c.circuit_id}</b> — {c.description}<br>"
                f"Pha: {c.phase} | P_lắp={c.p_installed_kw:.2f} kW | P_tt={c.p_calc_kw:.2f} kW | Ib={c.ib_a:.1f} A<br>"
                f"Thiết bị: {c.breaker_type} {c.poles} {c.in_a}A" + (f" (RCD {c.rcd_ma}mA)" if c.rcd_ma else "") + "<br>"
                f"Cáp: {c.cable_spec} (Iz={c.iz_a:.1f}A) | Ống PVC D{c.conduit_mm} | L={c.length_m:.1f}m<br>"
                f"Sụt áp tổng ΔU = {c.total_delta_u_pct:.2f}% / {c.total_delta_u_limit_pct:.1f}% → {'ĐẠT' if c.overall_ok else 'KHÔNG ĐẠT'}"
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
    fig.update_layout(
        title="Sơ đồ Nguyên lý Cấp điện Đơn tuyến (Single-Line Diagram — SLD)",
        xaxis=dict(visible=False, range=[-0.5, total_w + 0.5]),
        yaxis=dict(visible=False, range=[y_bottom - 0.8, 14.8]),
        height=max(560, int(360 + max_circuits * 48)),
        margin=dict(l=15, r=15, t=48, b=15),
        plot_bgcolor="white",
    )
    return fig


def plot_lighting_floor_plan(mep_in: MEPProjectInput, elec: MEPElectricalSummary, story_index: int) -> go.Figure:
    """2. Mặt bằng Bố trí Chiếu sáng, Công tắc & Tuyến dây điều khiển theo tầng."""
    fig = go.Figure()
    _draw_rooms_base(fig, mep_in, story_index)

    room_lights = [r for r in elec.lighting_results if r.story_index == story_index]
    # Tủ DB tầng
    db_nodes = [n for n in mep_in.riser_nodes if n.node_type == "DB" and n.story_index == story_index]
    db_x = db_nodes[0].x_m if db_nodes else 0.35
    db_y = db_nodes[0].y_m if db_nodes else mep_in.length_m * 0.5

    fx_x, fx_y, fx_txt = [], [], []
    sw_x, sw_y, sw_txt = [], [], []
    wire_x, wire_y = [], []

    for rl in room_lights:
        # Nhãn độ rọi giữa phòng
        if rl.fixtures:
            mx = sum(f.x_m for f in rl.fixtures) / len(rl.fixtures)
            my = sum(f.y_m for f in rl.fixtures) / len(rl.fixtures)
            fig.add_annotation(
                x=mx,
                y=my - 0.35,
                text=f"<span style='color:#B45309'>E={rl.achieved_lux:.0f}/{rl.target_lux:.0f} lx • {rl.num_fixtures}×{rl.power_per_unit_w:.0f}W</span>",
                showarrow=False,
                font=dict(size=8.5),
            )
            # Nối dây từ công tắc đầu tiên qua chuỗi đèn trong phòng
            prev_x = rl.switches[0].x_m if rl.switches else db_x
            prev_y = rl.switches[0].y_m if rl.switches else db_y
            for f in rl.fixtures:
                wire_x.extend([prev_x, f.x_m, None])
                wire_y.extend([prev_y, f.y_m, None])
                prev_x, prev_y = f.x_m, f.y_m
                fx_x.append(f.x_m)
                fx_y.append(f.y_m)
                fx_txt.append(
                    f"<b>{f.fixture_id}</b> ({rl.label})<br>{f.fixture_type}<br>"
                    f"Lộ: {f.circuit_id} • {f.power_w:.0f}W / {f.lumen_lm:.0f} lm"
                )
            # Nối tuyến cấp nguồn từ tủ DB đến công tắc đầu tiên
            if rl.switches:
                wire_x.extend([db_x, rl.switches[0].x_m, None])
                wire_y.extend([db_y, rl.switches[0].y_m, None])
        for sw in rl.switches:
            sw_x.append(sw.x_m)
            sw_y.append(sw.y_m)
            sw_lbl = "Công tắc đảo chiều (2 chiều)" if sw.switch_type == "dao_chieu" else ("Công tắc 2 hạt" if sw.switch_type == "2_gang" else "Công tắc 1 chiều")
            sw_txt.append(f"<b>{sw.switch_id}</b><br>{sw_lbl} (h={sw.mount_h_m:.2f}m)<br>Lộ: {sw.controls_circuit_id}")

    fig.add_trace(go.Scatter(x=wire_x, y=wire_y, mode="lines", line=dict(color="#F59E0B", width=1.6, dash="dot"), name="Tuyến dây chiếu sáng (1.5mm²)", hoverinfo="skip"))
    fig.add_trace(go.Scatter(x=fx_x, y=fx_y, mode="markers", marker=dict(symbol="circle-cross-open", size=14, color="#D97706", line=dict(width=2.2)), name="Đèn LED chiếu sáng", text=fx_txt, hoverinfo="text"))
    fig.add_trace(go.Scatter(x=sw_x, y=sw_y, mode="markers", marker=dict(symbol="triangle-up", size=12, color="#15803D"), name="Công tắc (h=1.2m)", text=sw_txt, hoverinfo="text"))
    fig.add_trace(go.Scatter(x=[db_x], y=[db_y], mode="markers+text", marker=dict(symbol="square", size=16, color="#1D4ED8"), text=["DB"], textposition="top right", name="Tủ điện tầng DB", hovertext=f"Tủ điện tầng DB ({db_x:.2f}, {db_y:.2f})"))

    s_name = room_lights[0].story_name if room_lights else f"Tầng {story_index + 1}"
    fig.update_layout(
        title=f"Mặt bằng Bố trí Chiếu sáng & Công tắc — {s_name}",
        xaxis=dict(title="X (m)", scaleanchor="y", scaleratio=1, range=[-0.9, mep_in.width_m + 0.8]),
        yaxis=dict(title="Y (m)", range=[-0.9, mep_in.length_m + 0.8]),
        height=540,
        margin=dict(l=40, r=20, t=48, b=40),
        legend=dict(orientation="h", yanchor="bottom", y=-0.18, x=0.0),
        plot_bgcolor="white",
    )
    return fig


def plot_power_sockets_floor_plan(mep_in: MEPProjectInput, elec: MEPElectricalSummary, story_index: int) -> go.Figure:
    """3. Mặt bằng Bố trí Ổ cắm, Điều hòa, Bếp từ & Bình nóng lạnh theo tầng."""
    fig = go.Figure()
    rooms = _draw_rooms_base(fig, mep_in, story_index)

    db_nodes = [n for n in mep_in.riser_nodes if n.node_type == "DB" and n.story_index == story_index]
    db_x = db_nodes[0].x_m if db_nodes else 0.35
    db_y = db_nodes[0].y_m if db_nodes else mep_in.length_m * 0.5

    pnl = next((p for p in elec.db_panels if p.story_index == story_index), None)
    buckets: Dict[str, Dict[str, list]] = {
        "doi_thuong": {"x": [], "y": [], "t": [], "name": "Ổ cắm đôi (h=0.3m)", "sym": "circle", "col": "#2563EB"},
        "chong_am": {"x": [], "y": [], "t": [], "name": "Ổ cắm chống ẩm RCBO (h=1.15m)", "sym": "diamond", "col": "#DC2626"},
        "ac_20A": {"x": [], "y": [], "t": [], "name": "Cấp nguồn Điều hòa (h=2.2m)", "sym": "square", "col": "#7C3AED"},
        "bep_tu": {"x": [], "y": [], "t": [], "name": "Bếp từ 4kW RCBO (h=0.8m)", "sym": "star", "col": "#EA580C"},
        "binh_nong_lanh": {"x": [], "y": [], "t": [], "name": "Bình nóng lạnh RCBO (h=2.1m)", "sym": "hexagon", "col": "#E11D48"},
        "may_giat": {"x": [], "y": [], "t": [], "name": "Máy giặt RCBO (h=1.1m)", "sym": "pentagon", "col": "#0891B2"},
    }
    wire_x, wire_y = [], []

    if pnl is not None:
        for c in pnl.circuits:
            for sk in c.sockets:
                b = buckets.get(sk.socket_type, buckets["doi_thuong"])
                b["x"].append(sk.x_m)
                b["y"].append(sk.y_m)
                b["t"].append(
                    f"<b>{sk.socket_id}</b> — Lộ {c.circuit_id} ({c.breaker_type} {c.in_a}A)<br>"
                    f"Cao độ lắp: h={sk.mount_h_m:.2f} m • Cáp: {c.cable_spec}"
                )
                wire_x.extend([db_x, sk.x_m, None])
                wire_y.extend([db_y, sk.y_m, None])

    fig.add_trace(go.Scatter(x=wire_x, y=wire_y, mode="lines", line=dict(color="rgba(59, 130, 246, 0.35)", width=1.4), name="Tuyến cáp từ DB", hoverinfo="skip"))
    for b in buckets.values():
        if b["x"]:
            fig.add_trace(
                go.Scatter(
                    x=b["x"],
                    y=b["y"],
                    mode="markers",
                    marker=dict(symbol=b["sym"], size=13, color=b["col"], line=dict(width=1.2, color="white")),
                    name=b["name"],
                    text=b["t"],
                    hoverinfo="text",
                )
            )

    fig.add_trace(go.Scatter(x=[db_x], y=[db_y], mode="markers+text", marker=dict(symbol="square", size=16, color="#0F172A"), text=["DB"], textposition="top right", name="Tủ điện tầng DB"))
    s_name = rooms[0].story_name if rooms else f"Tầng {story_index + 1}"
    fig.update_layout(
        title=f"Mặt bằng Ổ cắm, Điều hòa & Thiết bị Động lực — {s_name}",
        xaxis=dict(title="X (m)", scaleanchor="y", scaleratio=1, range=[-0.9, mep_in.width_m + 0.8]),
        yaxis=dict(title="Y (m)", range=[-0.9, mep_in.length_m + 0.8]),
        height=540,
        margin=dict(l=40, r=20, t=48, b=40),
        legend=dict(orientation="h", yanchor="bottom", y=-0.22, x=0.0),
        plot_bgcolor="white",
    )
    return fig


def plot_electrical_riser_and_grounding(mep_in: MEPProjectInput, elec: MEPElectricalSummary) -> go.Figure:
    """4. Sơ đồ Trục đứng Cấp điện (Power Riser) & Hệ thống Tiếp địa An toàn."""
    fig = go.Figure()
    z_levels: Dict[int, float] = {}
    if mep_in.has_basement:
        z_levels[-1] = -mep_in.basement_depth_m
    z_acc = 0.0
    for idx, h in enumerate(mep_in.story_heights_m):
        z_levels[idx] = round(z_acc, 2)
        z_acc += float(h)
    z_roof = round(z_acc, 2)

    # Vẽ các sàn tầng
    for s_idx, zv in z_levels.items():
        lbl = "Tầng hầm" if s_idx == -1 else f"Sàn T{s_idx + 1}"
        fig.add_shape(type="line", x0=0.0, y0=zv, x1=10.0, y1=zv, line=dict(color="#94A3B8", width=1.5, dash="dash"))
        fig.add_annotation(x=0.2, y=zv + 0.22, xanchor="left", text=f"{lbl} ({zv:+.2f}m)", showarrow=False, font=dict(size=9, color="#475569"))
    fig.add_shape(type="line", x0=0.0, y0=z_roof, x1=10.0, y1=z_roof, line=dict(color="#334155", width=2))
    fig.add_annotation(x=0.2, y=z_roof + 0.25, xanchor="left", text=f"Sàn Mái (+{z_roof:.2f}m)", showarrow=False, font=dict(size=9.5, color="#0F172A"))

    # Tủ MSB tại Tầng 1 (+1.5m)
    fig.add_shape(type="rect", x0=2.2, y0=0.9, x1=4.4, y1=2.1, line=dict(color="#DC2626", width=2.2), fillcolor="#FEE2E2")
    fig.add_annotation(
        x=3.3,
        y=1.5,
        text=f"<b>MSB ({elec.phase_mode})</b><br>{elec.msb_panel.main_breaker_type} {elec.msb_panel.main_in_a}A + SPD",
        showarrow=False,
        font=dict(size=9.5, color="#991B1B"),
    )
    # Đường trục đứng cấp lên các tủ DB
    top_db_z = max((z_levels.get(p.story_index, 0.0) + 1.5 for p in elec.db_panels), default=1.5)
    bot_db_z = min((z_levels.get(p.story_index, 0.0) + 1.5 for p in elec.db_panels), default=1.5)
    fig.add_shape(type="line", x0=5.2, y0=min(1.5, bot_db_z), x1=5.2, y1=max(1.5, top_db_z), line=dict(color="#2563EB", width=3.5))
    fig.add_shape(type="line", x0=4.4, y0=1.5, x1=5.2, y1=1.5, line=dict(color="#2563EB", width=3.0))

    for p in elec.db_panels:
        pz = z_levels.get(p.story_index, 0.0) + 1.5
        fig.add_shape(type="line", x0=5.2, y0=pz, x1=6.1, y1=pz, line=dict(color="#2563EB", width=2.2))
        fig.add_shape(type="rect", x0=6.1, y0=pz - 0.55, x1=9.6, y1=pz + 0.55, line=dict(color="#1D4ED8", width=1.6), fillcolor="#DBEAFE")
        fig.add_annotation(
            x=7.85,
            y=pz,
            text=f"<b>{p.panel_id}</b> ({p.main_in_a}A • {len(p.circuits)} lộ)<br>Cáp {p.feeder_phase_mm2:g}mm² • P={p.p_calc_kw:.1f}kW",
            showarrow=False,
            font=dict(size=8.8, color="#1E3A8A"),
        )

    # Hệ thống Tiếp địa phía dưới cốt đất
    gr = elec.grounding
    g_y = min(z_levels.values()) - 1.2
    fig.add_shape(type="line", x0=3.3, y0=0.9, x1=3.3, y1=g_y, line=dict(color="#16A34A", width=2.5))
    fig.add_shape(type="line", x0=1.2, y0=g_y, x1=8.8, y1=g_y, line=dict(color="#15803D", width=3.5))
    n_show = min(6, gr.num_rods)
    for i in range(n_show):
        rx = 1.5 + i * (7.0 / max(1, n_show - 1))
        fig.add_shape(type="line", x0=rx, y0=g_y, x1=rx, y1=g_y - 1.5, line=dict(color="#B45309", width=3.0))
    gem_tag = " + Hóa chất GEM" if gr.use_gem_backfill else ""
    fig.add_annotation(
        x=5.0,
        y=g_y - 2.0,
        text=(
            f"<b>HỆ TIẾP ĐỊA AN TOÀN (PE {gr.earth_cable_mm2:g}mm²):</b> "
            f"{gr.num_rods} cọc đồng D{int(gr.rod_diam_mm)} L={gr.rod_length_m:.1f}m{gem_tag} • "
            f"R_nd = <b>{gr.r_ground_ohm:.2f} Ω</b> ≤ {gr.r_limit_ohm:.1f} Ω"
        ),
        showarrow=False,
        font=dict(size=9.5, color="#166534"),
        bgcolor="#DCFCE7",
    )

    fig.update_layout(
        title="Sơ đồ Trục đứng Cấp điện (Power Riser) & Hệ thống Tiếp địa",
        xaxis=dict(visible=False, range=[-0.3, 10.3]),
        yaxis=dict(title="Cao độ Z (m)", range=[g_y - 2.8, z_roof + 1.4]),
        height=540,
        margin=dict(l=55, r=20, t=48, b=20),
        plot_bgcolor="white",
    )
    return fig
