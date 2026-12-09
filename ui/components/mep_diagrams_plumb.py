"""Bộ 4 Sơ đồ & Bản vẽ 2D chuẩn AutoCAD M&E Việt Nam cho Hệ thống Cấp Thoát Nước (Plotly):
5. Mặt bằng Cấp nước Lạnh (PPR PN16) & Nóng NLMT (PPR PN20) — Định tuyến vuông góc bám tường
6. Mặt bằng Thoát nước Đen, Xám, Nước mưa & Bể tự hoại — Định tuyến vuông góc + ký hiệu FD/CO/BM
7. Sơ đồ Nguyên lý & Không gian Trục đứng Cấp – Thoát nước toàn nhà
8. Chi tiết Mặt bằng & Mặt cắt dọc Bể tự hoại 3 ngăn (50%–25%–25%) chuẩn thi công VN
"""

from __future__ import annotations

from typing import List, Tuple

import plotly.graph_objects as go
from plotly.subplots import make_subplots

from core.mep.mep_models import MEPProjectInput, MEPRoomSpec
from core.mep.mep_plumbing_models import DrainageResult, SepticTankResult, WaterSupplyResult
from ui.components.mep_diagrams_elec import CAD_BG, CAD_GRID, CAD_MUTED, CAD_PAPER, CAD_TEXT, _draw_rooms_base


def _fixture_positions_in_room(room: MEPRoomSpec) -> List[Tuple[str, float, float, str]]:
    """Sinh tọa độ thiết bị vệ sinh bám sát tường kỹ thuật trong phòng WC / Bếp / Sân thượng."""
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
        pts.append(("kitchen_sink", round(x1 - 0.45, 2), round(y1 - 0.40, 2), "Chậu rửa bếp + Bẫy mỡ (BM)"))
    if fx.get("washing_machine"):
        pts.append(("washing_machine", round(x0 + 0.40, 2), round(y1 - 0.38, 2), "Máy giặt"))
    if fx.get("floor_drain"):
        pts.append(("floor_drain", round(x0 + 0.5 * w, 2), round(y0 + 0.55 * l, 2), "Phễu thu sàn (FD)"))
    if fx.get("bibcock"):
        pts.append(("bibcock", round(x0 + 0.32, 2), round(y0 + 0.32, 2), "Vòi rửa (Bibcock)"))
    return pts


def plot_water_supply_floor_plan(mep_in: MEPProjectInput, water: WaterSupplyResult, story_index: int) -> go.Figure:
    """5. Mặt bằng Cấp nước Lạnh (PPR PN16) & Nước nóng NLMT (PPR PN20) — Ống vuông góc bám tường."""
    fig = go.Figure()
    rooms = _draw_rooms_base(fig, mep_in, story_index)

    shafts = [n for n in mep_in.riser_nodes if n.node_type == "WATER_SHAFT"]
    sx = shafts[0].x_m if shafts else mep_in.width_m - 0.30
    sy = shafts[0].y_m if shafts else mep_in.length_m * 0.50

    cold_x, cold_y = [], []
    hot_x, hot_y = [], []
    fx_x, fx_y, fx_txt, fx_tag = [], [], [], []
    val_x, val_y = [], []

    tag_map = {
        "wc": "WC",
        "lavabo": "LV",
        "shower": "SEN",
        "kitchen_sink": "CR",
        "washing_machine": "MG",
        "bibcock": "VR",
    }

    for r in rooms:
        pts = _fixture_positions_in_room(r)
        if not pts:
            continue
        vx = round(min(r.x1_m - 0.22, max(r.x0_m + 0.22, sx - 0.28)), 2)
        vy = round(min(r.y1_m - 0.22, max(r.y0_m + 0.22, sy)), 2)
        val_x.append(vx)
        val_y.append(vy)
        # Trục nhánh từ GEN -> Van khóa vuông góc
        cold_x.extend([sx, sx, vx, None])
        cold_y.extend([sy, vy, vy, None])
        for fk, px, py, flbl in pts:
            if fk == "floor_drain":
                continue
            # Đi vuông góc L từ van khóa đến thiết bị
            cold_x.extend([vx, vx, px, None])
            cold_y.extend([vy, py, py, None])
            if mep_in.has_solar_water_heater and fk in ("lavabo", "shower", "kitchen_sink"):
                hot_x.extend([sx - 0.14, sx - 0.14, vx - 0.12, vx - 0.12, px - 0.10, None])
                hot_y.extend([sy, vy - 0.10, vy - 0.10, py - 0.10, py - 0.10, None])
            fx_x.append(px)
            fx_y.append(py)
            fx_tag.append(tag_map.get(fk, "TB"))
            fx_txt.append(
                f"<b>{flbl}</b> ({r.label})<br>Cấp lạnh PPR DN20 (PN16)"
                + (" + Cấp nóng PPR DN20 (PN20)" if fk in ("lavabo", "shower", "kitchen_sink") and mep_in.has_solar_water_heater else "")
            )

    fig.add_trace(go.Scatter(x=cold_x, y=cold_y, mode="lines", line=dict(color="#38BDF8", width=3.0), name="Ống cấp lạnh PPR PN16 (DN25/20)", hoverinfo="skip"))
    if hot_x:
        fig.add_trace(go.Scatter(x=hot_x, y=hot_y, mode="lines", line=dict(color="#F87171", width=2.6, dash="dash"), name="Ống nước nóng NLMT PPR PN20 (DN20)", hoverinfo="skip"))
    fig.add_trace(go.Scatter(x=fx_x, y=fx_y, mode="markers+text", marker=dict(size=13, color="#0EA5E9", symbol="circle", line=dict(color="#FFFFFF", width=1.2)), text=fx_tag, textposition="top center", textfont=dict(size=8.5, color="#BAE6FD"), name="Điểm cấp thiết bị (WC/LV/SEN/CR)", hovertext=fx_txt, hoverinfo="text"))
    fig.add_trace(go.Scatter(x=val_x, y=val_y, mode="markers", marker=dict(size=13, color="#FACC15", symbol="bowtie-open", line=dict(width=2.0)), name="Van khóa tổng khu vực (VK)", hovertext="Van khóa tổng đồng/PPR DN25 đặt gần cửa khu ướt"))
    fig.add_trace(go.Scatter(x=[sx], y=[sy], mode="markers+text", marker=dict(size=16, color="#0284C7", symbol="square", line=dict(color="#FFFFFF", width=1.5)), text=["GEN"], textposition="top left", textfont=dict(size=9.5, color="#7DD3FC"), name="Hộp kỹ thuật nước (GEN)"))

    s_name = rooms[0].story_name if rooms else f"Tầng {story_index + 1}"
    fig.update_layout(
        title=dict(text=f"MẶT BẰNG CẤP NƯỚC LẠNH & NÓNG NLMT — {s_name.upper()}", font=dict(size=12.5, color=CAD_TEXT), x=0.5),
        xaxis=dict(title="Phương X (m)", scaleanchor="y", scaleratio=1, range=[-1.45, mep_in.width_m + 1.35], gridcolor=CAD_GRID, zeroline=False),
        yaxis=dict(title="Phương Y (m)", range=[-1.45, mep_in.length_m + 1.15], gridcolor=CAD_GRID, zeroline=False),
        height=560,
        margin=dict(l=45, r=25, t=48, b=72),
        legend=dict(orientation="h", yanchor="bottom", y=-0.21, xanchor="center", x=0.5, font=dict(size=9.2)),
        dragmode="pan",
        plot_bgcolor=CAD_BG,
        paper_bgcolor=CAD_PAPER,
        font=dict(color=CAD_TEXT),
    )
    return fig


def plot_drainage_floor_plan(mep_in: MEPProjectInput, drainage: DrainageResult, story_index: int) -> go.Figure:
    """6. Mặt bằng Thoát nước Đen (D114), Xám (D60/90), Mưa, Bẫy mỡ & Bể tự hoại — Định tuyến vuông góc."""
    fig = go.Figure()
    rooms = _draw_rooms_base(fig, mep_in, story_index)

    shafts = [n for n in mep_in.riser_nodes if n.node_type == "WATER_SHAFT"]
    sx = shafts[0].x_m if shafts else mep_in.width_m - 0.30
    sy = shafts[0].y_m if shafts else mep_in.length_m * 0.50

    blk_x, blk_y = [], []
    gry_x, gry_y = [], []
    pts_x, pts_y, pts_txt, pts_col, pts_lbl = [], [], [], [], []

    for r in rooms:
        for fk, px, py, flbl in _fixture_positions_in_room(r):
            if fk == "bibcock":
                continue
            if fk == "wc":
                blk_x.extend([px, sx, sx, None])
                blk_y.extend([py, py, sy, None])
                pts_col.append("#C084FC")
                pts_lbl.append("WC")
                pts_txt.append(f"<b>{flbl}</b> ({r.label})<br>Thoát phân uPVC D114 (i=2.0%) → Trục nước đen")
            else:
                gx_s = sx - 0.18
                gy_s = sy + 0.18
                gry_x.extend([px, gx_s, gx_s, None])
                gry_y.extend([py, py, gy_s, None])
                pts_col.append("#34D399")
                pts_lbl.append("BM" if fk == "kitchen_sink" else ("FD" if fk == "floor_drain" else "X"))
                pts_txt.append(f"<b>{flbl}</b> ({r.label})<br>Thoát xám uPVC D60/90 (i=2.0%)" + (f" qua Bẫy mỡ {drainage.grease_trap_l}L" if fk == "kitchen_sink" else ""))
            pts_x.append(px)
            pts_y.append(py)

    # Tầng trệt/hầm: hiển thị Bể tự hoại 3 ngăn + Hố ga tổng mặt tiền + hướng dốc ra cống
    if (story_index == 0 and not mep_in.has_basement) or (story_index == -1 and mep_in.has_basement):
        sp = drainage.septic_tank
        s_nodes = [n for n in mep_in.riser_nodes if n.node_type == "SEPTIC_TANK"]
        cx = s_nodes[0].x_m if s_nodes else mep_in.width_m * 0.5
        cy = s_nodes[0].y_m if s_nodes else mep_in.length_m * 0.6
        bx0 = max(0.3, cx - 0.5 * sp.width_m)
        bx1 = min(mep_in.width_m - 0.3, bx0 + sp.width_m)
        by0 = max(0.6, cy - 0.5 * sp.length_m)
        by1 = min(mep_in.length_m - 0.6, by0 + sp.length_m)
        fig.add_shape(type="rect", x0=bx0, y0=by0, x1=bx1, y1=by1, line=dict(color="#C084FC", width=2.2), fillcolor="rgba(168, 85, 247, 0.22)")
        fig.add_annotation(
            x=0.5 * (bx0 + bx1),
            y=0.5 * (by0 + by1),
            text=f"<b>BỂ TỰ HOẠI 3 NGĂN</b><br>{sp.length_m:.2f}×{sp.width_m:.2f}m ({sp.volume_useful_m3:.2f}m³)",
            showarrow=False,
            font=dict(size=9.2, color="#F3E8FF"),
        )
        bmid_x = 0.5 * (bx0 + bx1)
        blk_x.extend([sx, bmid_x, bmid_x, None, bmid_x, bmid_x, None])
        blk_y.extend([sy, sy, by1, None, by0, -0.35, None])
        # Hố ga mặt tiền
        fig.add_shape(type="rect", x0=bmid_x - 0.35, y0=-0.48, x1=bmid_x + 0.35, y1=-0.05, line=dict(color="#34D399", width=1.8), fillcolor="rgba(16,185,129,0.22)")
        fig.add_annotation(x=bmid_x, y=-0.27, text="<b>HG</b>", showarrow=False, font=dict(size=8.5, color="#A7F3D0"))
        fig.add_annotation(x=bmid_x + 0.95, y=0.35, text="i=2% → Cống TP", showarrow=False, font=dict(size=8.5, color="#D8B4FE"))

    stm_x = [0.25, mep_in.width_m - 0.25]
    stm_y = [0.25, mep_in.length_m - 0.25]

    fig.add_trace(go.Scatter(x=blk_x, y=blk_y, mode="lines", line=dict(color="#C084FC", width=3.4), name="Thoát đen uPVC D114 (i=2%)", hoverinfo="skip"))
    fig.add_trace(go.Scatter(x=gry_x, y=gry_y, mode="lines", line=dict(color="#34D399", width=2.6, dash="dash"), name="Thoát xám uPVC D60/90 (i=2%)", hoverinfo="skip"))
    fig.add_trace(go.Scatter(x=pts_x, y=pts_y, mode="markers+text", marker=dict(size=12, color=pts_col, line=dict(color="#0F172A", width=1.0)), text=pts_lbl, textposition="top center", textfont=dict(size=8.2, color=CAD_TEXT), name="Thiết bị thoát (WC / FD / BM)", hovertext=pts_txt, hoverinfo="text"))
    fig.add_trace(go.Scatter(x=stm_x, y=stm_y, mode="markers+text", marker=dict(size=13, color="#38BDF8", symbol="triangle-down"), text=["MƯA 1", "MƯA 2"], textposition="top center", textfont=dict(size=8.8, color="#7DD3FC"), name=f"Trục nước mưa D{drainage.storm_riser_dn_mm}"))
    fig.add_trace(go.Scatter(x=[sx], y=[sy], mode="markers+text", marker=dict(size=16, color="#A855F7", symbol="square", line=dict(color="#FFFFFF", width=1.5)), text=["GEN+CO"], textposition="top left", textfont=dict(size=9.2, color="#E9D5FF"), name="Hộp gen thoát + Thông tắc CO"))

    s_name = rooms[0].story_name if rooms else f"Tầng {story_index + 1}"
    fig.update_layout(
        title=dict(text=f"MẶT BẰNG THOÁT NƯỚC ĐEN, XÁM, MƯA & BẪY MỠ — {s_name.upper()}", font=dict(size=12.5, color=CAD_TEXT), x=0.5),
        xaxis=dict(title="Phương X (m)", scaleanchor="y", scaleratio=1, range=[-1.45, mep_in.width_m + 1.35], gridcolor=CAD_GRID, zeroline=False),
        yaxis=dict(title="Phương Y (m)", range=[-1.45, mep_in.length_m + 1.15], gridcolor=CAD_GRID, zeroline=False),
        height=560,
        margin=dict(l=45, r=25, t=48, b=74),
        legend=dict(orientation="h", yanchor="bottom", y=-0.22, xanchor="center", x=0.5, font=dict(size=9.2)),
        dragmode="pan",
        plot_bgcolor=CAD_BG,
        paper_bgcolor=CAD_PAPER,
        font=dict(color=CAD_TEXT),
    )
    return fig


def plot_plumbing_riser_diagram(mep_in: MEPProjectInput, water: WaterSupplyResult, drainage: DrainageResult) -> go.Figure:
    """7. Sơ đồ Nguyên lý & Không gian Trục đứng Cấp – Thoát nước toàn nhà chuẩn CAD."""
    fig = go.Figure()
    z_acc = 0.0
    z_floors = []
    if mep_in.has_basement:
        z_floors.append((-1, -mep_in.basement_depth_m, "Tầng hầm"))
    for idx, h in enumerate(mep_in.story_heights_m):
        z_floors.append((idx, round(z_acc, 2), f"Tầng {idx + 1}"))
        z_acc += float(h)
    z_roof = round(z_acc, 2)
    z_bot = (z_floors[0][1] if z_floors else 0.0) - 2.2

    for _, zv, lbl in z_floors:
        fig.add_shape(type="line", x0=0.0, y0=zv, x1=14.4, y1=zv, line=dict(color="rgba(148,163,184,0.32)", width=1.2, dash="dash"))
        fig.add_annotation(x=0.1, y=zv + 0.22, xanchor="left", text=f"<b>∇ {zv:+.1f}m</b> {lbl}", showarrow=False, font=dict(size=8.8, color="#CBD5E1"))
    fig.add_shape(type="line", x0=0.0, y0=z_roof, x1=14.4, y1=z_roof, line=dict(color="#E2E8F0", width=2.0))
    fig.add_annotation(x=0.1, y=z_roof + 0.24, xanchor="left", text=f"<b>∇ +{z_roof:.1f}m</b> Sàn Mái", showarrow=False, font=dict(size=9.0, color=CAD_TEXT))

    # Đường ngăn giữa Cấp nước (trái) và Thoát nước (phải)
    fig.add_shape(type="line", x0=7.2, y0=z_bot - 0.3, x1=7.2, y1=z_roof + 2.7, line=dict(color="#475569", width=1.4, dash="dot"))
    fig.add_annotation(x=3.8, y=z_roof + 2.75, text="<b>PHẦN 1: HỆ THỐNG CẤP NƯỚC (PPR)</b>", showarrow=False, font=dict(size=9.8, color="#7DD3FC"))
    fig.add_annotation(x=10.8, y=z_roof + 2.75, text="<b>PHẦN 2: HỆ THỐNG THOÁT NƯỚC (uPVC)</b>", showarrow=False, font=dict(size=9.8, color="#D8B4FE"))

    # Bồn mái + NLMT + Bể ngầm
    fig.add_shape(type="rect", x0=1.6, y0=z_roof + 1.0, x1=4.4, y1=z_roof + 2.35, line=dict(color="#38BDF8", width=2.2), fillcolor="rgba(56,189,248,0.20)")
    fig.add_annotation(x=3.0, y=z_roof + 1.68, text=f"<b>BỒN MÁI INOX</b><br>{water.roof_tank.volume_l:,} L (+1.0m)", showarrow=False, font=dict(size=8.8, color="#E0F2FE"))
    if water.solar_heater.volume_l > 0:
        fig.add_shape(type="rect", x0=4.7, y0=z_roof + 0.9, x1=6.8, y1=z_roof + 2.05, line=dict(color="#F97316", width=2.0), fillcolor="rgba(249,115,22,0.20)")
        fig.add_annotation(x=5.75, y=z_roof + 1.48, text=f"<b>NLMT {water.solar_heater.volume_l}L</b><br>PPR PN20", showarrow=False, font=dict(size=8.6, color="#FFEDD5"))

    fig.add_shape(type="rect", x0=1.2, y0=z_bot, x1=4.6, y1=z_bot + 1.5, line=dict(color="#0EA5E9", width=2.0), fillcolor="rgba(14,165,233,0.18)")
    fig.add_annotation(x=2.9, y=z_bot + 0.75, text=f"<b>BỂ NƯỚC NGẦM {water.underground_tank.volume_m3:.1f}m³</b><br>Bơm đẩy {water.transfer_pump.power_kw:.2f}kW + 2 Phao 12V", showarrow=False, font=dict(size=8.4, color="#E0F2FE"))

    fig.add_trace(go.Scatter(x=[2.1, 2.1], y=[z_bot + 1.5, z_roof + 2.0], mode="lines", line=dict(color="#22C55E", width=2.8, dash="dot"), name="Bơm đẩy lên mái (PPR PN20)"))
    fig.add_trace(go.Scatter(x=[3.6, 3.6], y=[z_roof + 1.0, max(0.5, z_floors[0][1] + 0.8)], mode="lines", line=dict(color="#38BDF8", width=3.6), name="Trục nước lạnh (PPR PN16)"))
    if water.solar_heater.volume_l > 0:
        fig.add_trace(go.Scatter(x=[5.6, 5.6], y=[z_roof + 0.9, max(0.5, z_floors[0][1] + 0.8)], mode="lines", line=dict(color="#EF4444", width=3.0, dash="dash"), name="Trục nước nóng NLMT (PPR PN20)"))

    if water.booster_pump.required and mep_in.has_booster_pump:
        fig.add_annotation(x=3.6, y=z_roof + 0.52, text="<b>BƠM TĂNG ÁP</b>", showarrow=False, font=dict(size=8.2, color="#F3E8FF"), bgcolor="rgba(168,85,247,0.55)")

    for _, zv, _ in z_floors:
        fig.add_shape(type="line", x0=3.6, y0=zv + 0.85, x1=4.9, y1=zv + 0.85, line=dict(color="#38BDF8", width=2.2))
        if water.solar_heater.volume_l > 0:
            fig.add_shape(type="line", x0=5.6, y0=zv + 1.12, x1=6.6, y1=zv + 1.12, line=dict(color="#EF4444", width=2.0, dash="dash"))

    # Thoát nước 4 trục riêng biệt
    fig.add_trace(go.Scatter(x=[8.6, 8.6], y=[z_bot + 1.45, z_roof], mode="lines", line=dict(color="#C084FC", width=3.8), name="Trục thoát phân D114 (Đen)"))
    fig.add_trace(go.Scatter(x=[10.2, 10.2], y=[z_bot + 1.45, z_roof], mode="lines", line=dict(color="#34D399", width=3.2), name="Trục thoát nước xám D90/114"))
    fig.add_trace(go.Scatter(x=[11.6, 11.6], y=[z_bot + 1.45, z_roof + 1.1], mode="lines", line=dict(color="#94A3B8", width=2.2, dash="dot"), name=f"Trục thông hơi D{drainage.vent_riser_dn_mm} (+0.7m mái)"))
    fig.add_trace(go.Scatter(x=[13.1, 13.1], y=[z_bot + 1.1, z_roof], mode="lines", line=dict(color="#0EA5E9", width=3.0), name=f"Trục nước mưa ({drainage.num_storm_risers}×D{drainage.storm_riser_dn_mm})"))

    sp = drainage.septic_tank
    fig.add_shape(type="rect", x0=7.5, y0=z_bot, x1=10.4, y1=z_bot + 1.45, line=dict(color="#C084FC", width=2.0), fillcolor="rgba(168,85,247,0.20)")
    fig.add_annotation(x=8.95, y=z_bot + 0.72, text=f"<b>BỂ TỰ HOẠI 3 NGĂN</b><br>{sp.volume_useful_m3:.2f}m³ ({sp.length_m}×{sp.width_m}m)", showarrow=False, font=dict(size=8.4, color="#F3E8FF"))
    fig.add_shape(type="rect", x0=10.8, y0=z_bot, x1=14.1, y1=z_bot + 1.25, line=dict(color="#34D399", width=1.8), fillcolor="rgba(16,185,129,0.18)")
    fig.add_annotation(x=12.45, y=z_bot + 0.62, text=f"<b>HỐ GA & BẪY MỠ {drainage.grease_trap_l}L</b><br>Xả cống thành phố", showarrow=False, font=dict(size=8.3, color="#D1FAE5"))

    fig.update_layout(
        title=dict(text="SƠ ĐỒ NGUYÊN LÝ & KHÔNG GIAN TRỤC ĐỨNG CẤP – THOÁT NƯỚC TOÀN NHÀ", font=dict(size=12.5, color=CAD_TEXT), x=0.5),
        xaxis=dict(visible=False, range=[-0.3, 14.6]),
        yaxis=dict(title="Cao độ Z (m)", range=[z_bot - 0.8, z_roof + 3.2], gridcolor=CAD_GRID, zeroline=False),
        height=575,
        margin=dict(l=55, r=20, t=48, b=70),
        legend=dict(orientation="h", yanchor="bottom", y=-0.20, xanchor="center", x=0.5, font=dict(size=9.0)),
        dragmode="pan",
        plot_bgcolor=CAD_BG,
        paper_bgcolor=CAD_PAPER,
        font=dict(color=CAD_TEXT),
    )
    return fig


def plot_septic_tank_detail(septic: SepticTankResult) -> go.Figure:
    """8. Chi tiết Mặt bằng & Mặt cắt dọc 1–1 Bể tự hoại 3 ngăn chuẩn thi công Việt Nam."""
    fig = make_subplots(
        rows=2,
        cols=1,
        subplot_titles=(
            f"MẶT BẰNG BỂ TỰ HOẠI 3 NGĂN (50%–25%–25%) — L={septic.length_m:.2f}m × B={septic.width_m:.2f}m (V_u={septic.volume_useful_m3:.2f} m³)",
            f"MẶT CẮT DỌC 1–1 — H_nước={septic.water_depth_m:.2f}m • H_tổng={septic.total_depth_m:.2f}m • Tường gạch/BTCT {septic.wall_thickness_mm}mm",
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
    fig.add_shape(type="rect", x0=-wt, y0=-wt, x1=L + wt, y1=W + wt, line=dict(color="#E2E8F0", width=2.0), fillcolor="rgba(148,163,184,0.32)", row=1, col=1)
    fig.add_shape(type="rect", x0=0, y0=0, x1=L, y1=W, line=dict(color="#94A3B8", width=1.5), fillcolor=CAD_BG, row=1, col=1)
    fig.add_shape(type="rect", x0=x_w1 - 0.055, y0=0, x1=x_w1 + 0.055, y1=W, fillcolor="#64748B", line=dict(color="#E2E8F0", width=1), row=1, col=1)
    fig.add_shape(type="rect", x0=x_w2 - 0.055, y0=0, x1=x_w2 + 0.055, y1=W, fillcolor="#64748B", line=dict(color="#E2E8F0", width=1), row=1, col=1)

    for x_mid, title in (
        (0.5 * l1, f"NGĂN 1: CHỨA (50%)<br>{l1:.2f} m"),
        (l1 + 0.5 * l2, f"NGĂN 2: LẮNG (25%)<br>{l2:.2f} m"),
        (x_w2 + 0.5 * l3, f"NGĂN 3: LỌC (25%)<br>{l3:.2f} m"),
    ):
        # Nắp thăm tròn D400
        fig.add_shape(type="circle", x0=x_mid - 0.16, y0=0.5 * W - 0.16, x1=x_mid + 0.16, y1=0.5 * W + 0.16, line=dict(color="#94A3B8", width=1.2, dash="dot"), row=1, col=1)
        fig.add_annotation(x=x_mid, y=0.5 * W, text=f"<b>{title}</b>", showarrow=False, font=dict(size=9.2, color=CAD_TEXT), row=1, col=1)

    # Ống vào D114 & ống ra D114
    fig.add_shape(type="line", x0=-0.65, y0=0.5 * W, x1=0.22, y1=0.5 * W, line=dict(color="#C084FC", width=4.2), row=1, col=1)
    fig.add_shape(type="line", x0=L - 0.22, y0=0.5 * W, x1=L + 0.65, y1=0.5 * W, line=dict(color="#34D399", width=4.2), row=1, col=1)
    fig.add_annotation(x=-0.52, y=0.5 * W + 0.25, text=f"<b>VÀO D{septic.inlet_dn_mm} →</b>", showarrow=False, font=dict(size=9.0, color="#D8B4FE"), row=1, col=1)
    fig.add_annotation(x=L + 0.52, y=0.5 * W + 0.25, text=f"<b>→ RA D{septic.outlet_dn_mm}</b>", showarrow=False, font=dict(size=9.0, color="#6EE7B7"), row=1, col=1)

    # --- ROW 2: MẶT CẮT DỌC 1–1 ---
    fig.add_shape(type="rect", x0=-wt, y0=-wt, x1=L + wt, y1=H + 0.14, line=dict(color="#E2E8F0", width=2.0), fillcolor="rgba(148,163,184,0.32)", row=2, col=1)
    fig.add_shape(type="rect", x0=0, y0=0, x1=L, y1=H, line=dict(color="#94A3B8", width=1.5), fillcolor=CAD_BG, row=2, col=1)
    fig.add_shape(type="rect", x0=0, y0=0, x1=L, y1=Hw, line=dict(color="#38BDF8", width=1.4, dash="dash"), fillcolor="rgba(14, 165, 233, 0.24)", row=2, col=1)
    fig.add_annotation(x=0.5 * l1, y=Hw + 0.12, text=f"<b>∇ Mực nước H_w = {Hw:.2f} m</b>", showarrow=False, font=dict(size=8.8, color="#7DD3FC"), row=2, col=1)

    # Vách ngăn 1 & 2 (có lỗ thông lệch chữ T dưới mực nước)
    fig.add_shape(type="rect", x0=x_w1 - 0.055, y0=0, x1=x_w1 + 0.055, y1=H - 0.15, fillcolor="#64748B", line=dict(width=0), row=2, col=1)
    fig.add_shape(type="rect", x0=x_w2 - 0.055, y0=0, x1=x_w2 + 0.055, y1=H - 0.15, fillcolor="#64748B", line=dict(width=0), row=2, col=1)
    # Ống thông vách lệch độ cao (lỗ thông ngăn 1->2 ở 0.55Hw, ngăn 2->3 ở 0.65Hw)
    fig.add_shape(type="line", x0=x_w1 - 0.18, y0=0.55 * Hw, x1=x_w1 + 0.18, y1=0.55 * Hw, line=dict(color="#FACC15", width=3.5), row=2, col=1)
    fig.add_shape(type="line", x0=x_w2 - 0.18, y0=0.65 * Hw, x1=x_w2 + 0.18, y1=0.65 * Hw, line=dict(color="#FACC15", width=3.5), row=2, col=1)

    # Ống chữ T giảm chấn vào & ra (chênh cốt ra thấp hơn vào 100mm) + Thông hơi D60
    fig.add_shape(type="line", x0=-0.60, y0=Hw + 0.10, x1=0.22, y1=Hw + 0.10, line=dict(color="#C084FC", width=4.0), row=2, col=1)
    fig.add_shape(type="line", x0=0.22, y0=Hw + 0.25, x1=0.22, y1=Hw - 0.42, line=dict(color="#C084FC", width=3.6), row=2, col=1)
    fig.add_shape(type="line", x0=L - 0.22, y0=Hw, x1=L + 0.60, y1=Hw, line=dict(color="#34D399", width=4.0), row=2, col=1)
    fig.add_shape(type="line", x0=L - 0.22, y0=Hw + 0.22, x1=L - 0.22, y1=Hw - 0.42, line=dict(color="#34D399", width=3.6), row=2, col=1)
    fig.add_shape(type="line", x0=0.5 * l1, y0=H - 0.08, x1=0.5 * l1, y1=H + 0.58, line=dict(color="#94A3B8", width=3.2, dash="dot"), row=2, col=1)
    fig.add_annotation(x=0.5 * l1 + 0.12, y=H + 0.44, xanchor="left", text=f"<b>Thông hơi D{septic.vent_dn_mm}</b> (nối trục mái)", showarrow=False, font=dict(size=8.8, color="#CBD5E1"), row=2, col=1)
    fig.add_annotation(x=0.32, y=Hw - 0.35, xanchor="left", text="Tê giảm chấn<br>ngập 0.35m", showarrow=False, font=dict(size=8.2, color="#E9D5FF"), row=2, col=1)
    fig.add_annotation(x=L - 0.32, y=Hw - 0.35, xanchor="right", text="Tê xả ngập 0.35m<br>(-100mm so với vào)", showarrow=False, font=dict(size=8.2, color="#A7F3D0"), row=2, col=1)

    fig.update_xaxes(range=[-0.9, L + 0.9], showgrid=False, title_text="Chiều dài bể L (m)", row=2, col=1)
    fig.update_xaxes(range=[-0.9, L + 0.9], showgrid=False, row=1, col=1)
    fig.update_yaxes(range=[-0.45, W + 0.45], scaleanchor="x", scaleratio=1, showgrid=False, row=1, col=1)
    fig.update_yaxes(range=[-0.45, H + 0.78], showgrid=False, title_text="Cao độ (m)", row=2, col=1)
    fig.update_layout(
        height=600,
        margin=dict(l=45, r=25, t=54, b=42),
        showlegend=False,
        dragmode="pan",
        plot_bgcolor=CAD_BG,
        paper_bgcolor=CAD_PAPER,
        font=dict(color=CAD_TEXT),
    )
    return fig
