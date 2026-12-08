"""Bộ 4 Sơ đồ & Bản vẽ 2D tương tác cho Hệ thống Cấp Thoát Nước MEP (Plotly):
5. Mặt bằng Cấp nước Lạnh & Nóng NLMT
6. Mặt bằng Thoát nước Đen, Xám & Nước mưa
7. Sơ đồ Nguyên lý & Trục đứng Cấp – Thoát nước toàn nhà
8. Chi tiết Mặt bằng & Mặt cắt Bể tự hoại 3 ngăn (50-25-25%)
"""

from __future__ import annotations

from typing import List, Tuple

import plotly.graph_objects as go
from plotly.subplots import make_subplots

from core.mep.mep_models import MEPProjectInput, MEPRoomSpec
from core.mep.mep_plumbing_models import DrainageResult, SepticTankResult, WaterSupplyResult
from ui.components.mep_diagrams_elec import _draw_rooms_base


def _fixture_positions_in_room(room: MEPRoomSpec) -> List[Tuple[str, float, float, str]]:
    """Sinh tọa độ tương đối cho các thiết bị vệ sinh trong phòng WC / Bếp / Sân thượng."""
    pts: List[Tuple[str, float, float, str]] = []
    fx = room.fixtures or {}
    x0, x1, y0, y1 = room.x0_m, room.x1_m, room.y0_m, room.y1_m
    w, l = room.width_m, room.length_m
    if fx.get("wc"):
        pts.append(("wc", round(x1 - 0.35, 2), round(y0 + 0.30 * l, 2), "Bồn cầu (WC)"))
    if fx.get("lavabo"):
        pts.append(("lavabo", round(x0 + 0.35, 2), round(y0 + 0.30 * l, 2), "Lavabo nóng/lạnh"))
    if fx.get("shower"):
        pts.append(("shower", round(x1 - 0.35, 2), round(y1 - 0.35, 2), "Sen tắm nóng/lạnh"))
    if fx.get("kitchen_sink"):
        pts.append(("kitchen_sink", round(x1 - 0.50, 2), round(y1 - 0.45, 2), "Chậu rửa bếp + Bẫy mỡ"))
    if fx.get("washing_machine"):
        pts.append(("washing_machine", round(x0 + 0.40, 2), round(y1 - 0.40, 2), "Máy giặt"))
    if fx.get("floor_drain"):
        pts.append(("floor_drain", round(x0 + 0.5 * w, 2), round(y0 + 0.55 * l, 2), "Phễu thu sàn (FD)"))
    if fx.get("bibcock"):
        pts.append(("bibcock", round(x0 + 0.30, 2), round(y0 + 0.30, 2), "Vòi rửa (Bibcock)"))
    return pts


def plot_water_supply_floor_plan(mep_in: MEPProjectInput, water: WaterSupplyResult, story_index: int) -> go.Figure:
    """5. Mặt bằng Cấp nước Lạnh (PPR PN16) & Nước nóng NLMT (PPR PN20) theo tầng."""
    fig = go.Figure()
    rooms = _draw_rooms_base(fig, mep_in, story_index)

    shafts = [n for n in mep_in.riser_nodes if n.node_type == "WATER_SHAFT"]
    sx = shafts[0].x_m if shafts else mep_in.width_m - 0.30
    sy = shafts[0].y_m if shafts else mep_in.length_m * 0.50

    cold_x, cold_y = [], []
    hot_x, hot_y = [], []
    fx_x, fx_y, fx_txt = [], [], []
    val_x, val_y = [], []

    for r in rooms:
        pts = _fixture_positions_in_room(r)
        if not pts:
            continue
        # Van khóa tổng đặt gần cửa/vách hộp gen của khu ướt
        vx = round(min(r.x1_m - 0.20, max(r.x0_m + 0.20, sx - 0.25)), 2)
        vy = round(min(r.y1_m - 0.20, max(r.y0_m + 0.20, sy)), 2)
        val_x.append(vx)
        val_y.append(vy)
        for fk, px, py, flbl in pts:
            if fk == "floor_drain":
                continue
            cold_x.extend([sx, vx, px, None])
            cold_y.extend([sy, vy, py, None])
            if mep_in.has_solar_water_heater and fk in ("lavabo", "shower", "kitchen_sink"):
                hot_x.extend([sx - 0.12, vx - 0.10, px - 0.10, None])
                hot_y.extend([sy, vy - 0.08, py - 0.08, None])
            fx_x.append(px)
            fx_y.append(py)
            fx_txt.append(f"<b>{flbl}</b> ({r.label})<br>Cấp lạnh PPR PN16" + (" + Nóng PPR PN20" if fk in ("lavabo", "shower", "kitchen_sink") and mep_in.has_solar_water_heater else ""))

    fig.add_trace(go.Scatter(x=cold_x, y=cold_y, mode="lines", line=dict(color="#0284C7", width=2.6), name="Ống cấp nước lạnh PPR PN16", hoverinfo="skip"))
    if hot_x:
        fig.add_trace(go.Scatter(x=hot_x, y=hot_y, mode="lines", line=dict(color="#EF4444", width=2.4, dash="dash"), name="Ống nước nóng NLMT PPR PN20", hoverinfo="skip"))
    fig.add_trace(go.Scatter(x=fx_x, y=fx_y, mode="markers", marker=dict(size=12, color="#0369A1", symbol="circle"), name="Điểm cấp thiết bị", text=fx_txt, hoverinfo="text"))
    fig.add_trace(go.Scatter(x=val_x, y=val_y, mode="markers", marker=dict(size=11, color="#0F766E", symbol="bowtie-open"), name="Van khóa khu vực", hovertext="Van khóa tổng khu ướt (PPR/Đồng)"))
    fig.add_trace(go.Scatter(x=[sx], y=[sy], mode="markers+text", marker=dict(size=16, color="#1E3A8A", symbol="square"), text=["GEN"], textposition="top left", name="Hộp kỹ thuật nước"))

    s_name = rooms[0].story_name if rooms else f"Tầng {story_index + 1}"
    fig.update_layout(
        title=f"Mặt bằng Cấp nước Lạnh & Nóng — {s_name}",
        xaxis=dict(title="X (m)", scaleanchor="y", scaleratio=1, range=[-0.9, mep_in.width_m + 0.8]),
        yaxis=dict(title="Y (m)", range=[-0.9, mep_in.length_m + 0.8]),
        height=540,
        margin=dict(l=40, r=20, t=48, b=40),
        legend=dict(orientation="h", yanchor="bottom", y=-0.18, x=0.0),
        plot_bgcolor="white",
    )
    return fig


def plot_drainage_floor_plan(mep_in: MEPProjectInput, drainage: DrainageResult, story_index: int) -> go.Figure:
    """6. Mặt bằng Thoát nước Đen (D114), Xám (D60/90), Nước mưa & Bể tự hoại (nếu trệt/hầm)."""
    fig = go.Figure()
    rooms = _draw_rooms_base(fig, mep_in, story_index)

    shafts = [n for n in mep_in.riser_nodes if n.node_type == "WATER_SHAFT"]
    sx = shafts[0].x_m if shafts else mep_in.width_m - 0.30
    sy = shafts[0].y_m if shafts else mep_in.length_m * 0.50

    blk_x, blk_y = [], []
    gry_x, gry_y = [], []
    pts_x, pts_y, pts_txt, pts_col = [], [], [], []

    for r in rooms:
        for fk, px, py, flbl in _fixture_positions_in_room(r):
            if fk == "bibcock":
                continue
            if fk == "wc":
                blk_x.extend([px, sx, None])
                blk_y.extend([py, sy, None])
                pts_col.append("#7E22CE")
                pts_txt.append(f"<b>{flbl}</b> ({r.label})<br>Thoát phân uPVC D114 (i=2%) → Trục đen")
            else:
                gry_x.extend([px, sx - 0.15, None])
                gry_y.extend([py, sy + 0.15, None])
                pts_col.append("#15803D")
                pts_txt.append(f"<b>{flbl}</b> ({r.label})<br>Thoát xám uPVC D60/90 (i=2%) → Trục xám")
            pts_x.append(px)
            pts_y.append(py)

    # Nếu ở tầng trệt (0) hoặc hầm (-1): vẽ vị trí Bể tự hoại 3 ngăn & tuyến thoát ra cống trước nhà
    if (story_index == 0 and not mep_in.has_basement) or (story_index == -1 and mep_in.has_basement):
        sp = drainage.septic_tank
        s_nodes = [n for n in mep_in.riser_nodes if n.node_type == "SEPTIC_TANK"]
        cx = s_nodes[0].x_m if s_nodes else mep_in.width_m * 0.5
        cy = s_nodes[0].y_m if s_nodes else mep_in.length_m * 0.6
        bx0 = max(0.3, cx - 0.5 * sp.width_m)
        bx1 = min(mep_in.width_m - 0.3, bx0 + sp.width_m)
        by0 = max(0.5, cy - 0.5 * sp.length_m)
        by1 = min(mep_in.length_m - 0.5, by0 + sp.length_m)
        fig.add_shape(type="rect", x0=bx0, y0=by0, x1=bx1, y1=by1, line=dict(color="#7E22CE", width=2.2), fillcolor="rgba(233, 213, 255, 0.55)")
        fig.add_annotation(x=0.5 * (bx0 + bx1), y=0.5 * (by0 + by1), text=f"<b>BỂ TỰ HOẠI 3 NGĂN</b><br>{sp.length_m}×{sp.width_m}m ({sp.volume_useful_m3:.1f}m³)", showarrow=False, font=dict(size=9, color="#581C87"))
        # Tuyến ống gom ra hố ga mặt tiền (y=0)
        blk_x.extend([sx, 0.5 * (bx0 + bx1), 0.5 * (bx0 + bx1), None])
        blk_y.extend([sy, by1, 0.0, None])

    # 2 trục thoát nước mưa ở 2 góc trước/sau
    stm_x = [0.25, mep_in.width_m - 0.25]
    stm_y = [0.25, mep_in.length_m - 0.25]

    fig.add_trace(go.Scatter(x=blk_x, y=blk_y, mode="lines", line=dict(color="#7E22CE", width=3.2), name="Thoát nước đen uPVC D114 (i=2%)", hoverinfo="skip"))
    fig.add_trace(go.Scatter(x=gry_x, y=gry_y, mode="lines", line=dict(color="#15803D", width=2.4, dash="dot"), name="Thoát nước xám uPVC D60/90 (i=2%)", hoverinfo="skip"))
    fig.add_trace(go.Scatter(x=pts_x, y=pts_y, mode="markers", marker=dict(size=12, color=pts_col), name="Thiết bị thoát / Phễu sàn", text=pts_txt, hoverinfo="text"))
    fig.add_trace(go.Scatter(x=stm_x, y=stm_y, mode="markers+text", marker=dict(size=13, color="#0284C7", symbol="triangle-down"), text=["MƯA 1", "MƯA 2"], textposition="top center", name=f"Trục thoát nước mưa D{drainage.storm_riser_dn_mm}"))
    fig.add_trace(go.Scatter(x=[sx], y=[sy], mode="markers+text", marker=dict(size=16, color="#581C87", symbol="square"), text=["GEN+CO"], textposition="top left", name="Hộp gen thoát + Thông hơi"))

    s_name = rooms[0].story_name if rooms else f"Tầng {story_index + 1}"
    fig.update_layout(
        title=f"Mặt bằng Thoát nước Đen, Xám, Mưa & Bẫy mỡ — {s_name}",
        xaxis=dict(title="X (m)", scaleanchor="y", scaleratio=1, range=[-0.9, mep_in.width_m + 0.8]),
        yaxis=dict(title="Y (m)", range=[-0.9, mep_in.length_m + 0.8]),
        height=540,
        margin=dict(l=40, r=20, t=48, b=40),
        legend=dict(orientation="h", yanchor="bottom", y=-0.20, x=0.0),
        plot_bgcolor="white",
    )
    return fig


def plot_plumbing_riser_diagram(mep_in: MEPProjectInput, water: WaterSupplyResult, drainage: DrainageResult) -> go.Figure:
    """7. Sơ đồ Nguyên lý & Trục đứng Cấp – Thoát nước toàn nhà."""
    fig = go.Figure()
    z_acc = 0.0
    z_floors = []
    if mep_in.has_basement:
        z_floors.append((-1, -mep_in.basement_depth_m, "Tầng hầm"))
    for idx, h in enumerate(mep_in.story_heights_m):
        z_floors.append((idx, round(z_acc, 2), f"Tầng {idx + 1}"))
        z_acc += float(h)
    z_roof = round(z_acc, 2)
    z_bot = (z_floors[0][1] if z_floors else 0.0) - 2.0

    for _, zv, lbl in z_floors:
        fig.add_shape(type="line", x0=0.0, y0=zv, x1=14.0, y1=zv, line=dict(color="#CBD5E1", width=1.2, dash="dash"))
        fig.add_annotation(x=0.1, y=zv + 0.2, xanchor="left", text=f"{lbl} ({zv:+.1f}m)", showarrow=False, font=dict(size=8.8, color="#64748B"))
    fig.add_shape(type="line", x0=0.0, y0=z_roof, x1=14.0, y1=z_roof, line=dict(color="#334155", width=2))

    # --- NỬA TRÁI (X=1..6): HỆ THỐNG CẤP NƯỚC ---
    # Bồn mái + NLMT + Bơm tăng áp
    fig.add_shape(type="rect", x0=1.5, y0=z_roof + 0.9, x1=4.3, y1=z_roof + 2.3, line=dict(color="#0284C7", width=2), fillcolor="#E0F2FE")
    fig.add_annotation(x=2.9, y=z_roof + 1.6, text=f"<b>BỒN MÁI {water.roof_tank.volume_l:,}L</b><br>PPR Cấp xuống", showarrow=False, font=dict(size=9, color="#0369A1"))
    if water.solar_heater.volume_l > 0:
        fig.add_shape(type="rect", x0=4.6, y0=z_roof + 0.9, x1=6.6, y1=z_roof + 2.1, line=dict(color="#DC2626", width=1.8), fillcolor="#FEE2E2")
        fig.add_annotation(x=5.6, y=z_roof + 1.5, text=f"<b>NLMT {water.solar_heater.volume_l}L</b>", showarrow=False, font=dict(size=8.8, color="#991B1B"))

    # Bể ngầm + Bơm đẩy
    fig.add_shape(type="rect", x0=1.2, y0=z_bot, x1=4.4, y1=z_bot + 1.5, line=dict(color="#0369A1", width=2), fillcolor="#BAE6FD")
    fig.add_annotation(x=2.8, y=z_bot + 0.75, text=f"<b>BỂ NGẦM {water.underground_tank.volume_m3:.1f}m³</b><br>Bơm đẩy {water.transfer_pump.power_kw:.2f}kW", showarrow=False, font=dict(size=8.8, color="#0C4A6E"))

    # Các trục đứng cấp nước
    fig.add_trace(go.Scatter(x=[2.0, 2.0], y=[z_bot + 1.5, z_roof + 1.8], mode="lines", line=dict(color="#0284C7", width=2.5, dash="dot"), name="Ống bơm đẩy lên mái"))
    fig.add_trace(go.Scatter(x=[3.6, 3.6], y=[z_roof + 0.9, max(0.5, z_floors[0][1] + 0.8)], mode="lines", line=dict(color="#0369A1", width=3.5), name="Trục đứng nước lạnh PPR PN16"))
    if water.solar_heater.volume_l > 0:
        fig.add_trace(go.Scatter(x=[5.4, 5.4], y=[z_roof + 0.9, max(0.5, z_floors[0][1] + 0.8)], mode="lines", line=dict(color="#EF4444", width=2.8, dash="dash"), name="Trục đứng nước nóng PPR PN20"))

    if water.booster_pump.required and mep_in.has_booster_pump:
        fig.add_annotation(x=3.6, y=z_roof + 0.45, text="<b>[BƠM TĂNG ÁP 0.37kW]</b>", showarrow=False, font=dict(size=8.5, color="#B91C1C"), bgcolor="#FEF2F2")

    # Nhánh cấp từng tầng
    for _, zv, _ in z_floors:
        fig.add_shape(type="line", x0=3.6, y0=zv + 0.9, x1=4.8, y1=zv + 0.9, line=dict(color="#0369A1", width=2))
        if water.solar_heater.volume_l > 0:
            fig.add_shape(type="line", x0=5.4, y0=zv + 1.15, x1=6.4, y1=zv + 1.15, line=dict(color="#EF4444", width=1.8, dash="dash"))

    # --- NỬA PHẢI (X=8..13.5): HỆ THỐNG THOÁT NƯỚC ---
    fig.add_trace(go.Scatter(x=[8.8, 8.8], y=[z_bot + 1.4, z_roof], mode="lines", line=dict(color="#7E22CE", width=3.6), name="Trục thoát phân D114 (Nước đen)"))
    fig.add_trace(go.Scatter(x=[10.2, 10.2], y=[z_bot + 1.4, z_roof], mode="lines", line=dict(color="#15803D", width=3.0), name="Trục thoát nước xám D90/114"))
    fig.add_trace(go.Scatter(x=[11.4, 11.4], y=[z_bot + 1.4, z_roof + 1.1], mode="lines", line=dict(color="#64748B", width=2.2, dash="dot"), name=f"Trục thông hơi D{drainage.vent_riser_dn_mm} (+0.7m mái)"))
    fig.add_trace(go.Scatter(x=[12.8, 12.8], y=[z_bot + 1.0, z_roof], mode="lines", line=dict(color="#0EA5E9", width=2.8), name=f"Trục nước mưa ({drainage.num_storm_risers}×D{drainage.storm_riser_dn_mm})"))

    # Bể tự hoại 3 ngăn & Hố ga
    sp = drainage.septic_tank
    fig.add_shape(type="rect", x0=7.5, y0=z_bot, x1=10.3, y1=z_bot + 1.4, line=dict(color="#7E22CE", width=2), fillcolor="#F3E8FF")
    fig.add_annotation(x=8.9, y=z_bot + 0.7, text=f"<b>BỂ TỰ HOẠI 3 NGĂN</b><br>{sp.volume_useful_m3:.1f}m³ ({sp.length_m}×{sp.width_m}m)", showarrow=False, font=dict(size=8.6, color="#581C87"))
    fig.add_shape(type="rect", x0=10.7, y0=z_bot, x1=13.5, y1=z_bot + 1.2, line=dict(color="#15803D", width=1.8), fillcolor="#DCFCE7")
    fig.add_annotation(x=12.1, y=z_bot + 0.6, text=f"<b>HỐ GA & BẪY MỠ {drainage.grease_trap_l}L</b><br>Ra cống thành phố", showarrow=False, font=dict(size=8.5, color="#166534"))

    fig.update_layout(
        title="Sơ đồ Nguyên lý & Không gian Trục đứng Cấp – Thoát nước Toàn nhà",
        xaxis=dict(visible=False, range=[-0.3, 14.2]),
        yaxis=dict(title="Cao độ Z (m)", range=[z_bot - 0.8, z_roof + 3.0]),
        height=560,
        margin=dict(l=55, r=20, t=48, b=45),
        legend=dict(orientation="h", yanchor="bottom", y=-0.18, x=0.0),
        plot_bgcolor="white",
    )
    return fig


def plot_septic_tank_detail(septic: SepticTankResult) -> go.Figure:
    """8. Chi tiết Mặt bằng & Mặt cắt dọc Bể tự hoại 3 ngăn (50% Chứa - 25% Lắng - 25% Lọc)."""
    fig = make_subplots(
        rows=2,
        cols=1,
        subplot_titles=(
            f"MẶT BẰNG BỂ TỰ HOẠI 3 NGĂN — L={septic.length_m:.2f}m × B={septic.width_m:.2f}m (V_u={septic.volume_useful_m3:.2f} m³)",
            f"MẶT CẮT DỌC 1–1 — H_nước={septic.water_depth_m:.2f}m, H_tổng={septic.total_depth_m:.2f}m, Tường {septic.wall_thickness_mm}mm",
        ),
        vertical_spacing=0.18,
    )

    L = septic.length_m
    W = septic.width_m
    H = septic.total_depth_m
    Hw = septic.water_depth_m
    l1, l2, l3 = septic.chamber_lengths_m
    x_w1 = l1
    x_w2 = l1 + l2
    wt = septic.wall_thickness_mm / 1000.0

    # --- ROW 1: MẶT BẰNG ---
    fig.add_shape(type="rect", x0=-wt, y0=-wt, x1=L + wt, y1=W + wt, line=dict(color="#1E293B", width=2), fillcolor="#CBD5E1", row=1, col=1)
    fig.add_shape(type="rect", x0=0, y0=0, x1=L, y1=W, line=dict(color="#334155", width=1.5), fillcolor="#F8FAFC", row=1, col=1)
    fig.add_shape(type="rect", x0=x_w1 - 0.05, y0=0, x1=x_w1 + 0.05, y1=W, fillcolor="#64748B", line=dict(color="#334155", width=1), row=1, col=1)
    fig.add_shape(type="rect", x0=x_w2 - 0.05, y0=0, x1=x_w2 + 0.05, y1=W, fillcolor="#64748B", line=dict(color="#334155", width=1), row=1, col=1)

    for x_mid, title in ((0.5 * l1, f"NGĂN CHỨA 50%<br>{l1:.2f}m"), (l1 + 0.5 * l2, f"LẮNG 25%<br>{l2:.2f}m"), (x_w2 + 0.5 * l3, f"LỌC 25%<br>{l3:.2f}m")):
        fig.add_annotation(x=x_mid, y=0.5 * W, text=f"<b>{title}</b>", showarrow=False, font=dict(size=10, color="#0F172A"), row=1, col=1)

    # Ống vào D114 & ống ra D114
    fig.add_shape(type="line", x0=-0.55, y0=0.5 * W, x1=0.22, y1=0.5 * W, line=dict(color="#7E22CE", width=4), row=1, col=1)
    fig.add_shape(type="line", x0=L - 0.22, y0=0.5 * W, x1=L + 0.55, y1=0.5 * W, line=dict(color="#15803D", width=4), row=1, col=1)
    fig.add_annotation(x=-0.55, y=0.5 * W + 0.25, text=f"VÀO D{septic.inlet_dn_mm}", showarrow=False, font=dict(size=9, color="#7E22CE"), row=1, col=1)
    fig.add_annotation(x=L + 0.55, y=0.5 * W + 0.25, text=f"RA D{septic.outlet_dn_mm}", showarrow=False, font=dict(size=9, color="#15803D"), row=1, col=1)

    # --- ROW 2: MẶT CẮT DỌC ---
    fig.add_shape(type="rect", x0=-wt, y0=-wt, x1=L + wt, y1=H + 0.12, line=dict(color="#1E293B", width=2), fillcolor="#CBD5E1", row=2, col=1)
    fig.add_shape(type="rect", x0=0, y0=0, x1=L, y1=H, line=dict(color="#334155", width=1.5), fillcolor="#FFFFFF", row=2, col=1)
    # Mực nước hữu ích
    fig.add_shape(type="rect", x0=0, y0=0, x1=L, y1=Hw, line=dict(color="#0284C7", width=1.2, dash="dash"), fillcolor="rgba(186, 230, 253, 0.55)", row=2, col=1)
    # Vách ngăn 1 & 2 (có lỗ thông lệch giữa mực nước)
    fig.add_shape(type="rect", x0=x_w1 - 0.05, y0=0, x1=x_w1 + 0.05, y1=H - 0.15, fillcolor="#475569", line=dict(width=0), row=2, col=1)
    fig.add_shape(type="rect", x0=x_w2 - 0.05, y0=0, x1=x_w2 + 0.05, y1=H - 0.15, fillcolor="#475569", line=dict(width=0), row=2, col=1)
    # Ống chữ T vào & ra + ống thông hơi D60
    fig.add_shape(type="line", x0=-0.50, y0=Hw + 0.10, x1=0.20, y1=Hw + 0.10, line=dict(color="#7E22CE", width=4), row=2, col=1)
    fig.add_shape(type="line", x0=0.20, y0=Hw + 0.25, x1=0.20, y1=Hw - 0.45, line=dict(color="#7E22CE", width=3.5), row=2, col=1)
    fig.add_shape(type="line", x0=L - 0.20, y0=Hw, x1=L + 0.50, y1=Hw, line=dict(color="#15803D", width=4), row=2, col=1)
    fig.add_shape(type="line", x0=L - 0.20, y0=Hw + 0.20, x1=L - 0.20, y1=Hw - 0.45, line=dict(color="#15803D", width=3.5), row=2, col=1)
    fig.add_shape(type="line", x0=0.5 * l1, y0=H - 0.10, x1=0.5 * l1, y1=H + 0.55, line=dict(color="#64748B", width=3, dash="dot"), row=2, col=1)
    fig.add_annotation(x=0.5 * l1 + 0.12, y=H + 0.40, xanchor="left", text=f"Thông hơi D{septic.vent_dn_mm}", showarrow=False, font=dict(size=9, color="#475569"), row=2, col=1)

    fig.update_xaxes(range=[-0.85, L + 0.85], showgrid=False, title_text="Chiều dài L (m)", row=2, col=1)
    fig.update_xaxes(range=[-0.85, L + 0.85], showgrid=False, row=1, col=1)
    fig.update_yaxes(range=[-0.4, W + 0.45], scaleanchor="x", scaleratio=1, showgrid=False, row=1, col=1)
    fig.update_yaxes(range=[-0.4, H + 0.70], showgrid=False, title_text="Cao độ (m)", row=2, col=1)
    fig.update_layout(height=580, margin=dict(l=45, r=25, t=50, b=40), showlegend=False, plot_bgcolor="white")
    return fig
