"""Facade Mô hình 3D MEP: Three.js WebGL 60 FPS (re-export) + lớp dự phòng Plotly 3D tương thích ngược."""

from __future__ import annotations

import plotly.graph_objects as go

from core.mep.mep_plumbing_models import MEPFullDesignResult
from ui.components.mep_3d_scene_payload import _build_mep_webgl_scene_payload  # noqa: F401
from ui.components.mep_3d_webgl_html import (  # noqa: F401
    build_mep_3d_webgl_html,
    render_mep_3d_webgl_viewer,
)


def plot_mep_3d_overlay(
    full_res: MEPFullDesignResult,
    show_structure: bool = True,
    show_electrical: bool = True,
    show_water: bool = True,
    show_drainage: bool = True,
) -> go.Figure:
    """Biểu đồ Plotly 3D đầy đủ 4 lớp (Kết cấu + Điện + Cấp nước + Thoát nước), tương thích ngược."""
    mep_in = full_res.mep_input
    elec = full_res.electrical
    fig = go.Figure()

    z_levels = []
    if mep_in.has_basement:
        z_levels.append(-mep_in.basement_depth_m)
    z_acc = 0.0
    z_map = {-1: -mep_in.basement_depth_m}
    for idx_s, h in enumerate(mep_in.story_heights_m):
        z_levels.append(round(z_acc, 2))
        z_map[idx_s] = round(z_acc, 2)
        z_acc += float(h)
    z_roof = round(z_acc, 2)
    z_levels.append(z_roof)

    xs = list(mep_in.grid_x_m or [0.0, mep_in.width_m])
    ys = list(mep_in.grid_y_m or [0.0, mep_in.length_m])

    # 1. Lớp khung Kết cấu mờ
    if show_structure:
        sx, sy, sz = [], [], []
        z_min = min(z_levels)
        for gx in xs:
            for gy in ys:
                sx.extend([gx, gx, None])
                sy.extend([gy, gy, None])
                sz.extend([z_min, z_roof, None])
        for zv in z_levels:
            for gy in ys:
                sx.extend([xs[0], xs[-1], None])
                sy.extend([gy, gy, None])
                sz.extend([zv, zv, None])
            for gx in xs:
                sx.extend([gx, gx, None])
                sy.extend([ys[0], ys[-1], None])
                sz.extend([zv, zv, None])
        fig.add_trace(
            go.Scatter3d(
                x=sx,
                y=sy,
                z=sz,
                mode="lines",
                line=dict(color="rgba(148, 163, 184, 0.45)", width=2.5),
                name="Khung Kết cấu (Cột/Dầm/Sàn)",
                hoverinfo="skip",
            )
        )

    # 2. Lớp Hệ thống Điện (MSB, trục đứng DB, đèn LED)
    if show_electrical:
        msb = elec.msb_panel
        db_pts_x = [msb.x_m] + [p_db.x_m for p_db in elec.db_panels]
        db_pts_y = [msb.y_m] + [p_db.y_m for p_db in elec.db_panels]
        db_pts_z = [1.5] + [z_map.get(p_db.story_index, 0.0) + 1.5 for p_db in elec.db_panels]
        db_lbls = [f"MSB ({msb.main_in_a}A)"] + [f"{p_db.panel_id} ({p_db.main_in_a}A)" for p_db in elec.db_panels]

        ex, ey, ez = [], [], []
        for p_db in elec.db_panels:
            pz = z_map.get(p_db.story_index, 0.0) + 1.5
            ex.extend([msb.x_m, p_db.x_m, p_db.x_m, None])
            ey.extend([msb.y_m, p_db.y_m, p_db.y_m, None])
            ez.extend([1.5, 1.5, pz, None])
        fig.add_trace(go.Scatter3d(x=ex, y=ey, z=ez, mode="lines", line=dict(color="#F59E0B", width=5), name="Trục cáp Điện (MSB → DB)"))
        fig.add_trace(
            go.Scatter3d(
                x=db_pts_x,
                y=db_pts_y,
                z=db_pts_z,
                mode="markers+text",
                marker=dict(size=7, color="#DC2626", symbol="square"),
                text=db_lbls,
                textposition="top center",
                name="Tủ điện MSB & DB tầng",
            )
        )
        lx, ly, lz = [], [], []
        for rl in elec.lighting_results:
            base_z = z_map.get(rl.story_index, 0.0)
            ceil_z = base_z + (mep_in.story_heights_m[rl.story_index] if 0 <= rl.story_index < len(mep_in.story_heights_m) else mep_in.basement_depth_m) - 0.25
            for fx in rl.fixtures:
                lx.append(fx.x_m)
                ly.append(fx.y_m)
                lz.append(round(ceil_z, 2))
        if lx:
            fig.add_trace(go.Scatter3d(x=lx, y=ly, z=lz, mode="markers", marker=dict(size=3.2, color="#FBBF24"), name=f"Đèn LED ({len(lx)} bộ)"))

    # 3. Lớp Hệ thống Cấp nước
    shafts = [n for n in mep_in.riser_nodes if n.node_type == "WATER_SHAFT"]
    sh_x = shafts[0].x_m if shafts else mep_in.width_m - 0.30
    sh_y = shafts[0].y_m if shafts else mep_in.length_m * 0.50
    z_ug = -mep_in.basement_depth_m - 1.0 if mep_in.has_basement else -1.4

    if show_water:
        fig.add_trace(
            go.Scatter3d(
                x=[sh_x, sh_x],
                y=[sh_y, sh_y],
                z=[z_ug, z_roof + 1.2],
                mode="lines",
                line=dict(color="#0284C7", width=6),
                name="Trục đứng Cấp nước Lạnh PPR",
            )
        )
        if mep_in.has_solar_water_heater:
            fig.add_trace(
                go.Scatter3d(
                    x=[sh_x - 0.20, sh_x - 0.20],
                    y=[sh_y, sh_y],
                    z=[0.8, z_roof + 1.0],
                    mode="lines",
                    line=dict(color="#EF4444", width=5),
                    name="Trục đứng Nước nóng NLMT",
                )
            )
        fig.add_trace(
            go.Scatter3d(
                x=[sh_x, max(0.8, sh_x - 1.2), mep_in.width_m * 0.35],
                y=[sh_y, sh_y, 2.2],
                z=[z_roof + 1.3, z_roof + 1.0, z_ug],
                mode="markers+text",
                marker=dict(size=9, color=["#0284C7", "#EF4444", "#0369A1"], symbol="diamond"),
                text=[f"Bồn mái {full_res.water_supply.roof_tank.volume_l}L", "NLMT", f"Bể ngầm {full_res.water_supply.underground_tank.volume_m3:.1f}m³"],
                name="Bồn mái / NLMT / Bể ngầm",
            )
        )

    # 4. Lớp Hệ thống Thoát nước
    if show_drainage:
        fig.add_trace(
            go.Scatter3d(
                x=[sh_x, sh_x, mep_in.width_m * 0.5],
                y=[sh_y + 0.25, sh_y + 0.25, sh_y + 1.4],
                z=[z_roof, z_ug, z_ug],
                mode="lines",
                line=dict(color="#7E22CE", width=6),
                name="Trục Thoát phân D114 → Bể phốt",
            )
        )
        fig.add_trace(
            go.Scatter3d(
                x=[sh_x, sh_x, sh_x],
                y=[sh_y - 0.25, sh_y - 0.25, 0.0],
                z=[z_roof, -0.6, -0.8],
                mode="lines",
                line=dict(color="#15803D", width=5),
                name="Trục Thoát nước xám → Hố ga",
            )
        )
        fig.add_trace(
            go.Scatter3d(
                x=[0.25, 0.25, None, mep_in.width_m - 0.25, mep_in.width_m - 0.25],
                y=[0.25, 0.25, None, mep_in.length_m - 0.25, mep_in.length_m - 0.25],
                z=[z_roof, 0.0, None, z_roof, 0.0],
                mode="lines",
                line=dict(color="#0EA5E9", width=4),
                name="Trục Thoát nước mưa mái",
            )
        )
        fig.add_trace(
            go.Scatter3d(
                x=[mep_in.width_m * 0.5],
                y=[sh_y + 1.4],
                z=[z_ug],
                mode="markers+text",
                marker=dict(size=10, color="#7E22CE", symbol="square"),
                text=[f"Bể tự hoại {full_res.drainage.septic_tank.volume_useful_m3:.1f}m³"],
                name="Bể tự hoại 3 ngăn",
            )
        )

    fig.update_layout(
        title="Mô hình 3D Hệ thống MEP chồng lớp Khung Kết cấu",
        scene=dict(xaxis_title="X (m)", yaxis_title="Y (m)", zaxis_title="Cao độ Z (m)", aspectmode="data"),
        height=620,
        margin=dict(l=0, r=0, t=42, b=0),
        legend=dict(orientation="h", yanchor="bottom", y=-0.05, x=0.0),
    )
    return fig
