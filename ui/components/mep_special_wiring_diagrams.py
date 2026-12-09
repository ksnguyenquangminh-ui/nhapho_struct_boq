"""Sơ đồ Đấu nối Kỹ thuật 2D & Mô phỏng 3D cho các hạng mục MEP đặc biệt (chuẩn thi công VN).

Gồm:
1. Mặt bằng phân khu công năng phòng 2D (Bước 1 MEP).
2. Sơ đồ đấu dây Công tắc đảo chiều (2 vị trí) & Công tắc trung gian (3 vị trí) cầu thang — 2D & 3D.
3. Sơ đồ đấu nối cụm Bể ngầm + Bơm đẩy + 2 Phao điện an toàn + Bồn mái + NLMT + Van 1 chiều + Bơm tăng áp — 2D & 3D.
4. Sơ đồ đấu nối Khu ẩm ướt (WC / Bình nóng lạnh / Máy giặt) qua RCBO 30mA + đẳng thế tiếp địa PE — 2D.
"""

from __future__ import annotations

from typing import Dict, List, Tuple

import plotly.graph_objects as go

from core.mep.mep_models import MEPProjectInput
from core.mep.mep_plumbing_models import WaterSupplyResult

_BG_DARK = "#0B1220"
_PAPER_DARK = "#0F172A"
_GRID_LINE = "rgba(148, 163, 184, 0.16)"
_TEXT_LIGHT = "#F8FAFC"
_TEXT_MUTED = "#CBD5E1"

_ROOM_FILL: Dict[str, str] = {
    "living": "rgba(56, 189, 248, 0.18)",
    "kitchen": "rgba(249, 115, 22, 0.20)",
    "bedroom": "rgba(167, 139, 250, 0.18)",
    "wc": "rgba(34, 211, 238, 0.24)",
    "stair_hall": "rgba(148, 163, 184, 0.20)",
    "balcony": "rgba(52, 211, 153, 0.18)",
    "rooftop": "rgba(250, 204, 21, 0.16)",
    "basement_garage": "rgba(100, 116, 139, 0.24)",
    "study": "rgba(96, 165, 250, 0.18)",
}


def plot_room_zoning_floor_plan(mep_in: MEPProjectInput, story_index: int) -> go.Figure:
    """Vẽ mặt bằng 2D phân khu chức năng phòng & nút kỹ thuật theo tầng (chuẩn CAD nền tối)."""
    rooms = [r for r in mep_in.rooms if r.story_index == story_index]
    story_name = rooms[0].story_name if rooms else f"Tầng {story_index + 1}"
    fig = go.Figure()

    # Lưới trục Kết cấu
    for idx, gx in enumerate(mep_in.grid_x_m):
        fig.add_shape(
            type="line",
            x0=gx,
            y0=-0.6,
            x1=gx,
            y1=mep_in.length_m + 0.6,
            line=dict(color="rgba(148,163,184,0.35)", width=1, dash="dashdot"),
        )
        fig.add_annotation(
            x=gx,
            y=-0.95,
            text=f"<b>{idx + 1}</b>",
            showarrow=False,
            font=dict(color="#94A3B8", size=11),
            bgcolor="#1E293B",
            bordercolor="#64748B",
            borderwidth=1,
        )
    for idx, gy in enumerate(mep_in.grid_y_m):
        lbl = chr(65 + idx) if idx < 26 else f"Y{idx + 1}"
        fig.add_shape(
            type="line",
            x0=-0.6,
            y0=gy,
            x1=mep_in.width_m + 0.6,
            y1=gy,
            line=dict(color="rgba(148,163,184,0.35)", width=1, dash="dashdot"),
        )
        fig.add_annotation(
            x=-0.95,
            y=gy,
            text=f"<b>{lbl}</b>",
            showarrow=False,
            font=dict(color="#94A3B8", size=11),
            bgcolor="#1E293B",
            bordercolor="#64748B",
            borderwidth=1,
        )

    # Khung bao nhà
    fig.add_shape(
        type="rect",
        x0=0.0,
        y0=0.0,
        x1=mep_in.width_m,
        y1=mep_in.length_m,
        line=dict(color="#E2E8F0", width=2.5),
        fillcolor="rgba(15,23,42,0.4)",
    )

    for r in rooms:
        fill = _ROOM_FILL.get(r.room_type, "rgba(148,163,184,0.18)")
        border = "#22D3EE" if r.is_wet_zone else "#94A3B8"
        fig.add_shape(
            type="rect",
            x0=r.x0_m,
            y0=r.y0_m,
            x1=r.x1_m,
            y1=r.y1_m,
            line=dict(color=border, width=1.8),
            fillcolor=fill,
        )
        cx = 0.5 * (r.x0_m + r.x1_m)
        cy = 0.5 * (r.y0_m + r.y1_m)
        badges: List[str] = []
        if r.is_wet_zone:
            badges.append("RCBO")
        if r.has_ac and r.ac_btu:
            badges.append(f"AC {r.ac_btu // 1000}k")
        if r.has_induction_cooker:
            badges.append("Bếp từ")
        if r.has_water_heater:
            badges.append("NL")
        if r.has_washing_machine:
            badges.append("M.Giặt")
        badge_str = f"<br><span style='color:#FDE047;font-size:10px'>{' • '.join(badges)}</span>" if badges else ""
        fig.add_annotation(
            x=cx,
            y=cy,
            text=f"<b>{r.room_id}: {r.label}</b><br>{r.width_m:.1f}×{r.length_m:.1f}m ({r.area_m2:.1f} m²){badge_str}",
            showarrow=False,
            font=dict(color=_TEXT_LIGHT, size=10.5),
        )

    # Hiển thị tường bao & tường ngăn thật nạp từ Bước 1 (4. Tường)
    w_x_200, w_y_200 = [], []
    w_x_100, w_y_100 = [], []
    for ws_seg in (getattr(mep_in, "wall_segments", None) or []):
        if int(ws_seg.get("story_index", -99)) == story_index or (story_index == 0 and int(ws_seg.get("story_index", -99)) == 0):
            th_w = int(ws_seg.get("thickness_mm", 100) or 100)
            if th_w >= 200:
                w_x_200.extend([float(ws_seg["x0_m"]), float(ws_seg["x1_m"]), None])
                w_y_200.extend([float(ws_seg["y0_m"]), float(ws_seg["y1_m"]), None])
            else:
                w_x_100.extend([float(ws_seg["x0_m"]), float(ws_seg["x1_m"]), None])
                w_y_100.extend([float(ws_seg["y0_m"]), float(ws_seg["y1_m"]), None])
    if w_x_200:
        fig.add_trace(go.Scatter(x=w_x_200, y=w_y_200, mode="lines", line=dict(color="#F8FAFC", width=4.5), name="Tường bao 200mm (từ Bước 1)", hoverinfo="skip"))
    if w_x_100:
        fig.add_trace(go.Scatter(x=w_x_100, y=w_y_100, mode="lines", line=dict(color="#FB923C", width=3.0), name="Tường ngăn 100mm (từ Bước 1)", hoverinfo="skip"))

    # Hiển thị nút kỹ thuật trên tầng
    shaft = next((n for n in mep_in.riser_nodes if n.node_type == "WATER_SHAFT"), None)
    if shaft is not None:
        fig.add_trace(
            go.Scatter(
                x=[shaft.x_m],
                y=[shaft.y_m],
                mode="markers+text",
                marker=dict(symbol="square", size=14, color="#06B6D4", line=dict(color="#FFFFFF", width=1.5)),
                text=["Hộp Gen Nước"],
                textposition="bottom left",
                textfont=dict(color="#67E8F9", size=10),
                name="Hộp kỹ thuật nước",
            )
        )
    db_node = next((n for n in mep_in.riser_nodes if n.node_type == "DB" and n.story_index == story_index), None)
    if db_node is not None:
        fig.add_trace(
            go.Scatter(
                x=[db_node.x_m],
                y=[db_node.y_m],
                mode="markers+text",
                marker=dict(symbol="diamond", size=14, color="#EF4444", line=dict(color="#FFFFFF", width=1.5)),
                text=[db_node.label],
                textposition="top right",
                textfont=dict(color="#FCA5A5", size=10),
                name="Tủ điện tầng DB",
            )
        )

    fig.update_layout(
        title=dict(
            text=f"MẶT BẰNG PHÂN KHU CÔNG NĂNG & HỘP KỸ THUẬT MEP — {story_name.upper()}",
            font=dict(color=_TEXT_LIGHT, size=13),
            x=0.5,
        ),
        dragmode="pan",
        plot_bgcolor=_BG_DARK,
        paper_bgcolor=_PAPER_DARK,
        font=dict(color=_TEXT_LIGHT),
        xaxis=dict(title="Phương X — Mặt tiền (m)", range=[-1.4, mep_in.width_m + 1.4], gridcolor=_GRID_LINE, zeroline=False, scaleanchor="y", scaleratio=1),
        yaxis=dict(title="Phương Y — Chiều sâu (m)", range=[-1.4, mep_in.length_m + 1.4], gridcolor=_GRID_LINE, zeroline=False),
        legend=dict(orientation="h", yanchor="bottom", y=-0.16, xanchor="center", x=0.5, font=dict(size=10.5)),
        height=520,
        margin=dict(l=45, r=30, t=52, b=65),
    )
    return fig


def plot_stair_switch_wiring_2d(mode: str = "2way") -> go.Figure:
    """Sơ đồ nguyên lý đấu nối 2D Công tắc đảo chiều (2 vị trí) hoặc Trung gian (3 vị trí) cầu thang."""
    is_3way = (mode == "3way")
    fig = go.Figure()

    # Khung tiêu chuẩn bản vẽ CAD
    fig.add_shape(type="rect", x0=0.2, y0=0.4, x1=15.8, y1=9.6, line=dict(color="#475569", width=1.8), fillcolor="rgba(15,23,42,0.55)")

    # Tủ DB / MCB 10A
    fig.add_shape(type="rect", x0=0.7, y0=5.8, x1=2.6, y1=8.6, line=dict(color="#EF4444", width=2), fillcolor="rgba(239,68,68,0.14)")
    fig.add_annotation(x=1.65, y=7.95, text="<b>TỦ ĐIỆN DB</b><br>MCB 1P 10A<br>Lộ Chiếu sáng", showarrow=False, font=dict(color="#FCA5A5", size=10.5))
    fig.add_annotation(x=2.3, y=6.9, text="<b>L</b>", showarrow=False, font=dict(color="#EF4444", size=11))
    fig.add_annotation(x=2.3, y=6.3, text="<b>N</b>", showarrow=False, font=dict(color="#38BDF8", size=11))
    fig.add_annotation(x=2.3, y=5.95, text="<b>PE</b>", showarrow=False, font=dict(color="#22C55E", size=10))

    # Thanh trung tính N chạy trên cùng tới Đèn
    fig.add_trace(
        go.Scatter(
            x=[2.6, 13.8, 13.8],
            y=[6.3, 6.3, 4.95],
            mode="lines",
            line=dict(color="#38BDF8", width=3.2),
            name="Dây trung tính N (Xanh dương — 1.5 mm²)",
        )
    )
    # Dây PE chạy thẳng tới vỏ đèn
    fig.add_trace(
        go.Scatter(
            x=[2.6, 14.35, 14.35],
            y=[5.95, 5.95, 4.85],
            mode="lines",
            line=dict(color="#22C55E", width=2.2, dash="dashdot"),
            name="Dây tiếp địa PE (Vàng-Xanh — 1.5 mm²)",
        )
    )

    if not is_3way:
        # --- MẠCH 2 VỊ TRÍ: CT1 (Tầng dưới) + CT2 (Tầng trên) ---
        # Dây pha L từ MCB tới cực chung C của CT1
        fig.add_trace(
            go.Scatter(
                x=[2.6, 3.6, 3.6, 4.4],
                y=[6.9, 6.9, 3.8, 3.8],
                mode="lines",
                line=dict(color="#EF4444", width=3.4),
                name="Dây pha L (Đỏ — 1.5 mm²)",
            )
        )
        # Hộp CT1
        fig.add_shape(type="rect", x0=4.2, y0=2.3, x1=6.8, y1=5.1, line=dict(color="#F8FAFC", width=1.8), fillcolor="rgba(30,41,59,0.9)")
        fig.add_annotation(x=5.5, y=4.75, text="<b>CT1 — Đảo chiều (3 cực)</b><br><span style='color:#94A3B8;font-size:9.5px'>Tầng dưới (Cao +1.20m)</span>", showarrow=False, font=dict(color=_TEXT_LIGHT, size=10))
        # Cực C - L1 - L2 của CT1
        fig.add_trace(go.Scatter(x=[4.5, 6.4, 6.4], y=[3.8, 4.2, 3.0], mode="markers+text", marker=dict(size=10, color="#FACC15", line=dict(color="#0F172A", width=1.5)), text=["C", "L1", "L2"], textposition="top center", textfont=dict(color="#FDE047", size=10), showlegend=False))
        fig.add_shape(type="line", x0=4.5, y0=3.8, x1=6.35, y1=4.2, line=dict(color="#FACC15", width=2.6))

        # Hộp CT2
        fig.add_shape(type="rect", x0=9.2, y0=2.3, x1=11.8, y1=5.1, line=dict(color="#F8FAFC", width=1.8), fillcolor="rgba(30,41,59,0.9)")
        fig.add_annotation(x=10.5, y=4.75, text="<b>CT2 — Đảo chiều (3 cực)</b><br><span style='color:#94A3B8;font-size:9.5px'>Tầng trên (Cao +1.20m)</span>", showarrow=False, font=dict(color=_TEXT_LIGHT, size=10))
        fig.add_trace(go.Scatter(x=[9.6, 9.6, 11.5], y=[4.2, 3.0, 3.8], mode="markers+text", marker=dict(size=10, color="#FACC15", line=dict(color="#0F172A", width=1.5)), text=["L1", "L2", "C"], textposition="top center", textfont=dict(color="#FDE047", size=10), showlegend=False))
        fig.add_shape(type="line", x0=11.5, y0=3.8, x1=9.65, y1=4.2, line=dict(color="#FACC15", width=2.6))

        # 2 dây đảo chiều T1 & T2
        fig.add_trace(go.Scatter(x=[6.4, 9.6], y=[4.2, 4.2], mode="lines", line=dict(color="#F59E0B", width=3.2), name="Dây đảo chiều T1 (Cam — 1.5 mm²)"))
        fig.add_trace(go.Scatter(x=[6.4, 9.6], y=[3.0, 3.0], mode="lines", line=dict(color="#C084FC", width=3.2), name="Dây đảo chiều T2 (Tím — 1.5 mm²)"))
        fig.add_annotation(x=8.0, y=4.45, text="T1 (L1↔L1)", showarrow=False, font=dict(color="#FBBF24", size=10))
        fig.add_annotation(x=8.0, y=2.72, text="T2 (L2↔L2)", showarrow=False, font=dict(color="#D8B4FE", size=10))

        # Dây khiển đèn L' từ cực C của CT2 tới Đèn
        fig.add_trace(go.Scatter(x=[11.5, 13.3, 13.3], y=[3.8, 3.8, 4.15], mode="lines", line=dict(color="#FDE047", width=3.4), name="Dây khiển đèn L' (Vàng — 1.5 mm²)"))
        title_txt = "SƠ ĐỒ NGUYÊN LÝ ĐẤU NỐI CÔNG TẮC ĐẢO CHIỀU CẦU THANG (2 VỊ TRÍ — 2 CÔNG TẮC 3 CỰC)"
        note_txt = "💡 Nguyên lý: Lửa (L) vào cực chung C của CT1 → 2 dây đảo chiều T1/T2 nối L1↔L1 & L2↔L2 sang CT2 → cực C của CT2 cấp lên Đèn → Nguội (N) về tủ DB. Luồn ống PVC D20 âm tường."
    else:
        # --- MẠCH 3 VỊ TRÍ: CT1 (3 cực) + CT-TG (Trung gian 4 cực) + CT3 (3 cực) ---
        fig.add_trace(go.Scatter(x=[2.6, 3.1, 3.1, 3.55], y=[6.9, 6.9, 3.8, 3.8], mode="lines", line=dict(color="#EF4444", width=3.4), name="Dây pha L (Đỏ — 1.5 mm²)"))

        # CT1
        fig.add_shape(type="rect", x0=3.4, y0=2.3, x1=5.4, y1=5.0, line=dict(color="#F8FAFC", width=1.8), fillcolor="rgba(30,41,59,0.9)")
        fig.add_annotation(x=4.4, y=4.68, text="<b>CT1 (3 cực)</b><br><span style='color:#94A3B8;font-size:9px'>Tầng 1</span>", showarrow=False, font=dict(color=_TEXT_LIGHT, size=9.5))
        fig.add_trace(go.Scatter(x=[3.6, 5.15, 5.15], y=[3.8, 4.15, 3.0], mode="markers+text", marker=dict(size=9, color="#FACC15"), text=["C", "L1", "L2"], textposition="top center", textfont=dict(color="#FDE047", size=9.5), showlegend=False))
        fig.add_shape(type="line", x0=3.6, y0=3.8, x1=5.1, y1=4.15, line=dict(color="#FACC15", width=2.4))

        # CT Trung gian 4 cực
        fig.add_shape(type="rect", x0=6.6, y0=2.2, x1=9.2, y1=5.1, line=dict(color="#38BDF8", width=2.0), fillcolor="rgba(14,116,144,0.22)")
        fig.add_annotation(x=7.9, y=4.72, text="<b>CT-TG (Trung gian 4 cực)</b><br><span style='color:#7DD3FC;font-size:9px'>Tầng 2 (Chiếu nghỉ)</span>", showarrow=False, font=dict(color=_TEXT_LIGHT, size=9.5))
        fig.add_trace(go.Scatter(x=[6.9, 6.9, 8.9, 8.9], y=[4.15, 3.0, 4.15, 3.0], mode="markers+text", marker=dict(size=9, color="#38BDF8"), text=["1", "2", "3", "4"], textposition="top center", textfont=dict(color="#BAE6FD", size=9.5), showlegend=False))
        fig.add_shape(type="line", x0=6.9, y0=4.15, x1=8.9, y1=3.0, line=dict(color="#7DD3FC", width=2.0, dash="dot"))
        fig.add_shape(type="line", x0=6.9, y0=3.0, x1=8.9, y1=4.15, line=dict(color="#7DD3FC", width=2.0, dash="dot"))

        # CT3
        fig.add_shape(type="rect", x0=10.4, y0=2.3, x1=12.4, y1=5.0, line=dict(color="#F8FAFC", width=1.8), fillcolor="rgba(30,41,59,0.9)")
        fig.add_annotation(x=11.4, y=4.68, text="<b>CT3 (3 cực)</b><br><span style='color:#94A3B8;font-size:9px'>Tầng 3</span>", showarrow=False, font=dict(color=_TEXT_LIGHT, size=9.5))
        fig.add_trace(go.Scatter(x=[10.65, 10.65, 12.2], y=[4.15, 3.0, 3.8], mode="markers+text", marker=dict(size=9, color="#FACC15"), text=["L1", "L2", "C"], textposition="top center", textfont=dict(color="#FDE047", size=9.5), showlegend=False))
        fig.add_shape(type="line", x0=12.2, y0=3.8, x1=10.7, y1=4.15, line=dict(color="#FACC15", width=2.4))

        # Cặp dây đảo chiều 2 đoạn
        fig.add_trace(go.Scatter(x=[5.15, 6.9, None, 8.9, 10.65], y=[4.15, 4.15, None, 4.15, 4.15], mode="lines", line=dict(color="#F59E0B", width=3.0), name="Dây đảo chiều T1 (Cam — 1.5 mm²)"))
        fig.add_trace(go.Scatter(x=[5.15, 6.9, None, 8.9, 10.65], y=[3.0, 3.0, None, 3.0, 3.0], mode="lines", line=dict(color="#C084FC", width=3.0), name="Dây đảo chiều T2 (Tím — 1.5 mm²)"))
        fig.add_trace(go.Scatter(x=[12.2, 13.3, 13.3], y=[3.8, 3.8, 4.15], mode="lines", line=dict(color="#FDE047", width=3.4), name="Dây khiển đèn L' (Vàng — 1.5 mm²)"))
        title_txt = "SƠ ĐỒ NGUYÊN LÝ ĐẤU NỐI CÔNG TẮC TRUNG GIAN CẦU THANG (3 VỊ TRÍ — BẬT/TẮT TẠI 3 TẦNG)"
        note_txt = "💡 Nguyên lý: Hai đầu dùng công tắc đảo chiều 3 cực (CT1, CT3), các tầng giữa chèn công tắc trung gian 4 cực (đảo chéo cặp T1–T2). Có thể mở rộng 4–5 tầng bằng cách nối tiếp thêm công tắc 4 cực."

    # Biểu tượng Đèn cầu thang
    fig.add_shape(type="circle", x0=13.0, y0=4.0, x1=14.6, y1=5.1, line=dict(color="#FDE047", width=2.5), fillcolor="rgba(250,204,21,0.18)")
    fig.add_shape(type="line", x0=13.25, y0=4.18, x1=14.35, y1=4.92, line=dict(color="#FDE047", width=1.8))
    fig.add_shape(type="line", x0=13.25, y0=4.92, x1=14.35, y1=4.18, line=dict(color="#FDE047", width=1.8))
    fig.add_annotation(x=13.8, y=3.55, text="<b>ĐÈN CẦU THANG</b><br>LED 12W (220V)", showarrow=False, font=dict(color="#FEF08A", size=10))

    # Hộp ghi chú chân bản vẽ
    fig.add_shape(type="rect", x0=0.6, y0=0.7, x1=15.4, y1=1.85, line=dict(color="#334155", width=1.2), fillcolor="rgba(30,41,59,0.78)")
    fig.add_annotation(x=8.0, y=1.28, text=note_txt, showarrow=False, font=dict(color=_TEXT_MUTED, size=10))

    fig.update_layout(
        title=dict(text=title_txt, font=dict(color=_TEXT_LIGHT, size=13), x=0.5),
        dragmode="pan",
        plot_bgcolor=_BG_DARK,
        paper_bgcolor=_PAPER_DARK,
        font=dict(color=_TEXT_LIGHT),
        xaxis=dict(range=[0, 16], visible=False),
        yaxis=dict(range=[0, 10], visible=False),
        legend=dict(orientation="h", yanchor="bottom", y=-0.12, xanchor="center", x=0.5, font=dict(size=10)),
        height=460,
        margin=dict(l=16, r=16, t=48, b=62),
    )
    return fig


def plot_stair_switch_wiring_3d(num_stories: int = 3) -> go.Figure:
    """Mô phỏng 3D tuyến ống luồn dây công tắc cầu thang xuyên tầng (Cao độ CT +1.20m & Đèn chiếu nghỉ)."""
    n_st = max(2, min(5, int(num_stories)))
    h_st = 3.3
    fig = go.Figure()

    # Khung giếng thang 3D (2.4m x 3.6m)
    wx, ly = 2.4, 3.6
    z_top = n_st * h_st
    for cx, cy in [(0, 0), (wx, 0), (wx, ly), (0, ly)]:
        fig.add_trace(
            go.Scatter3d(
                x=[cx, cx],
                y=[cy, cy],
                z=[0, z_top],
                mode="lines",
                line=dict(color="rgba(148,163,184,0.4)", width=3),
                showlegend=False,
            )
        )
    for k in range(n_st + 1):
        zk = k * h_st
        fig.add_trace(
            go.Scatter3d(
                x=[0, wx, wx, 0, 0],
                y=[0, 0, ly, ly, 0],
                z=[zk, zk, zk, zk, zk],
                mode="lines",
                line=dict(color="rgba(148,163,184,0.45)", width=2),
                showlegend=False,
            )
        )

    # Tủ DB tầng 1
    fig.add_trace(
        go.Scatter3d(
            x=[0.1],
            y=[0.4],
            z=[1.5],
            mode="markers+text",
            marker=dict(size=8, color="#EF4444", symbol="square"),
            text=["Tủ DB-T1 (MCB 10A)"],
            textfont=dict(color="#FCA5A5", size=10),
            name="Tủ điện DB",
        )
    )

    # Các hộp công tắc tại từng tầng (x=0.1, y=1.6, z=k*h_st + 1.2)
    sw_x, sw_y, sw_z, sw_lbl = [], [], [], []
    for k in range(n_st):
        zk = k * h_st + 1.2
        sw_x.append(0.1)
        sw_y.append(1.6)
        sw_z.append(zk)
        if k == 0:
            sw_lbl.append(f"CT1 (3 cực) T{k+1}")
        elif k == n_st - 1:
            sw_lbl.append(f"CT{k+1} (3 cực) T{k+1}")
        else:
            sw_lbl.append(f"CT-TG (4 cực) T{k+1}")

    fig.add_trace(
        go.Scatter3d(
            x=sw_x,
            y=sw_y,
            z=sw_z,
            mode="markers+text",
            marker=dict(size=8, color="#FACC15", symbol="diamond"),
            text=sw_lbl,
            textfont=dict(color="#FEF08A", size=10),
            name="Hộp công tắc (+1.20m)",
        )
    )

    # Tuyến dây pha L từ DB -> CT1
    fig.add_trace(
        go.Scatter3d(
            x=[0.1, 0.1, 0.1],
            y=[0.4, 1.6, 1.6],
            z=[1.5, 1.5, 1.2],
            mode="lines",
            line=dict(color="#EF4444", width=6),
            name="Dây pha L (Đỏ)",
        )
    )

    # Trục 2 dây đảo chiều T1/T2 đi ống PVC D20 dọc tường buồng thang giữa các hộp công tắc
    fig.add_trace(
        go.Scatter3d(
            x=[0.1] * n_st,
            y=[1.6] * n_st,
            z=sw_z,
            mode="lines",
            line=dict(color="#F59E0B", width=6),
            name="Cặp dây đảo chiều T1/T2 (Ống D20)",
        )
    )

    # Đèn chiếu nghỉ & Đèn trần các tầng
    lx_pts, ly_pts, lz_pts, l_lbls = [], [], [], []
    for k in range(n_st):
        lx_pts.append(wx * 0.5)
        ly_pts.append(ly * 0.55)
        lz_pts.append((k + 1) * h_st - 0.15)
        l_lbls.append(f"Đèn thang T{k+1}")

    fig.add_trace(
        go.Scatter3d(
            x=lx_pts,
            y=ly_pts,
            z=lz_pts,
            mode="markers+text",
            marker=dict(size=9, color="#38BDF8", symbol="circle"),
            text=l_lbls,
            textfont=dict(color="#BAE6FD", size=10),
            name="Đèn cầu thang (LED 12W)",
        )
    )

    # Dây khiển đèn L' từ công tắc trên cùng lên đèn đỉnh rồi rẽ xuống các đèn chiếu nghỉ
    fig.add_trace(
        go.Scatter3d(
            x=[0.1, 0.1, wx * 0.5] + lx_pts[::-1],
            y=[1.6, ly * 0.55, ly * 0.55] + ly_pts[::-1],
            z=[sw_z[-1], lz_pts[-1], lz_pts[-1]] + lz_pts[::-1],
            mode="lines",
            line=dict(color="#FDE047", width=5),
            name="Dây khiển đèn L' (Vàng)",
        )
    )

    fig.update_layout(
        title=dict(text=f"MÔ PHỎNG 3D TUYẾN ỐNG ĐI DÂY CÔNG TẮC CẦU THANG ({n_st} TẦNG)", font=dict(color=_TEXT_LIGHT, size=12.5), x=0.5),
        paper_bgcolor=_PAPER_DARK,
        font=dict(color=_TEXT_LIGHT),
        scene=dict(
            bgcolor=_BG_DARK,
            xaxis=dict(title="X (m)", gridcolor=_GRID_LINE),
            yaxis=dict(title="Y (m)", gridcolor=_GRID_LINE),
            zaxis=dict(title="Cao độ Z (m)", gridcolor=_GRID_LINE),
            camera=dict(eye=dict(x=1.6, y=-1.5, z=0.85)),
        ),
        legend=dict(orientation="h", yanchor="bottom", y=-0.05, xanchor="center", x=0.5, font=dict(size=9.5)),
        height=460,
        margin=dict(l=10, r=10, t=44, b=36),
    )
    return fig


def plot_roof_tank_pump_solar_2d(
    water: WaterSupplyResult,
    has_solar: bool = True,
    has_booster: bool = True,
) -> go.Figure:
    """Sơ đồ nguyên lý đấu nối 2D: Bể ngầm + Bơm đẩy + 2 Phao điện + Bồn mái + NLMT + Van 1 chiều + Bơm tăng áp."""
    fig = go.Figure()

    # Đường phân tách Cốt mái & Cốt nền T1
    fig.add_shape(type="line", x0=0.4, y0=5.3, x1=15.6, y1=5.3, line=dict(color="#64748B", width=1.6, dash="dash"))
    fig.add_annotation(x=1.45, y=5.55, text="<b>SÀN MÁI</b>", showarrow=False, font=dict(color="#94A3B8", size=10))
    fig.add_shape(type="line", x0=0.4, y0=2.4, x1=15.6, y1=2.4, line=dict(color="#64748B", width=1.6, dash="dash"))
    fig.add_annotation(x=1.45, y=2.62, text="<b>CỐT ±0.000</b>", showarrow=False, font=dict(color="#94A3B8", size=10))

    # 1. BỂ NƯỚC NGẦM
    fig.add_shape(type="rect", x0=0.8, y0=0.5, x1=4.4, y1=2.2, line=dict(color="#38BDF8", width=2.2), fillcolor="rgba(14,165,233,0.18)")
    fig.add_annotation(x=2.6, y=1.35, text=f"<b>BỂ NƯỚC NGẦM</b><br>{water.underground_tank.volume_m3:.1f} m³<br>Phao cơ cấp + Phao điện dưới (B1-B2)", showarrow=False, font=dict(color="#E0F2FE", size=9.5))

    # 2. BƠM ĐẨY + TỦ RƠ-LE 12V
    fig.add_shape(type="circle", x0=5.2, y0=2.55, x1=6.6, y1=3.75, line=dict(color="#22C55E", width=2.4), fillcolor="rgba(34,197,94,0.18)")
    fig.add_annotation(x=5.9, y=3.15, text="<b>BƠM<br>ĐẨY</b>", showarrow=False, font=dict(color="#DCFCE7", size=9.5))
    fig.add_shape(type="rect", x0=7.2, y0=2.55, x1=10.6, y1=4.25, line=dict(color="#F59E0B", width=1.8), fillcolor="rgba(245,158,11,0.14)")
    fig.add_annotation(x=8.9, y=3.4, text="<b>RƠ-LE PHAO AN TOÀN 12V/24V</b><br>Chế độ MAN – OFF – AUTO<br>Phao trên (A1-A2): Chống tràn<br>Phao dưới (B1-B2): Chống cạn", showarrow=False, font=dict(color="#FEF3C7", size=9))

    # 3. BỒN NƯỚC MÁI INOX
    fig.add_shape(type="rect", x0=3.4, y0=6.3, x1=6.8, y1=8.7, line=dict(color="#38BDF8", width=2.4), fillcolor="rgba(56,189,248,0.20)")
    fig.add_annotation(x=5.1, y=7.65, text=f"<b>BỒN MÁI INOX</b><br>{water.roof_tank.volume_l:,} L<br>Chân đế +1.0m<br>Phao điện trên (A1-A2)", showarrow=False, font=dict(color="#E0F2FE", size=9.5))

    # 4. MÁY NLMT (nếu có)
    if has_solar:
        fig.add_shape(type="rect", x0=8.6, y0=6.1, x1=12.4, y1=7.9, line=dict(color="#F97316", width=2.4), fillcolor="rgba(249,115,22,0.18)")
        vol_s = water.solar_heater.volume_l or 200
        fig.add_annotation(x=10.5, y=7.0, text=f"<b>MÁY NLMT</b><br>{vol_s} L (PPR PN20)<br>Đặt thấp hơn đáy bồn lạnh", showarrow=False, font=dict(color="#FFEDD5", size=9.5))
        # Ống thông hơi NLMT cao hơn đỉnh bồn lạnh 300mm
        fig.add_trace(go.Scatter(x=[10.5, 10.5], y=[7.9, 9.2], mode="lines", line=dict(color="#FB923C", width=3, dash="dot"), name="Ống thông hơi NLMT (PPR PN20 ≥ đỉnh bồn +300mm)"))
        fig.add_annotation(x=11.6, y=9.15, text="Thông hơi NLMT (+300mm)", showarrow=False, font=dict(color="#FDBA74", size=9))
        # Nhánh cấp lạnh từ bồn mái -> Van 1 chiều lá lật -> NLMT
        fig.add_trace(go.Scatter(x=[6.8, 8.6], y=[6.65, 6.65], mode="lines", line=dict(color="#38BDF8", width=3.4), name="Ống cấp nước lạnh PPR PN16"))
        fig.add_trace(go.Scatter(x=[7.7], y=[6.65], mode="markers+text", marker=dict(symbol="triangle-right", size=14, color="#FDE047"), text=["Van 1 chiều<br>lá lật đồng"], textposition="top center", textfont=dict(color="#FEF08A", size=8.8), showlegend=False))
        # Trục cấp nước nóng xuống các tầng
        fig.add_trace(go.Scatter(x=[12.4, 13.8, 13.8], y=[6.5, 6.5, 0.8], mode="lines", line=dict(color="#EF4444", width=3.6), name="Trục nước nóng PPR PN20 xuống tầng"))
        fig.add_annotation(x=14.65, y=3.6, text="Nước nóng<br>PPR PN20<br>xuống WC/Bếp", showarrow=False, font=dict(color="#FCA5A5", size=9))
    else:
        fig.add_trace(go.Scatter(x=[6.8, 7.2], y=[6.65, 6.65], mode="lines", line=dict(color="#38BDF8", width=3.4), name="Ống cấp nước lạnh PPR PN16"))

    # 5. BƠM TĂNG ÁP MÁI (nếu có) & TRỤC CẤP LẠNH XUỐNG TẦNG
    if has_booster:
        fig.add_shape(type="circle", x0=6.9, y0=5.35, x1=8.1, y1=6.2, line=dict(color="#A855F7", width=2.2), fillcolor="rgba(168,85,247,0.22)")
        fig.add_annotation(x=7.5, y=5.78, text="<b>Bơm<br>tăng áp</b>", showarrow=False, font=dict(color="#F3E8FF", size=8.5))
        fig.add_trace(go.Scatter(x=[5.1, 5.1, 6.9, None, 8.1, 12.9, 12.9], y=[6.3, 5.78, 5.78, None, 5.78, 5.78, 0.8], mode="lines", line=dict(color="#0EA5E9", width=3.4), showlegend=False))
    else:
        fig.add_trace(go.Scatter(x=[5.1, 5.1, 12.9, 12.9], y=[6.3, 5.75, 5.75, 0.8], mode="lines", line=dict(color="#0EA5E9", width=3.4), showlegend=False))
    fig.add_annotation(x=12.15, y=3.6, text="Nước lạnh<br>PPR PN16<br>xuống tầng", showarrow=False, font=dict(color="#7DD3FC", size=9))

    # 6. TUYẾN HÚT & ĐẨY TỪ BỂ NGẦM -> BƠM -> BỒN MÁI
    fig.add_trace(
        go.Scatter(
            x=[3.8, 3.8, 5.2, None, 5.9, 5.9, 2.2, 2.2, 3.4],
            y=[1.0, 3.15, 3.15, None, 3.75, 4.75, 4.75, 8.2, 8.2],
            mode="lines",
            line=dict(color="#22C55E", width=3.6),
            name="Ống hút (Lúp-pê) & Trục bơm đẩy PPR PN20",
        )
    )
    fig.add_trace(go.Scatter(x=[3.8, 2.2], y=[1.0, 6.5], mode="markers+text", marker=dict(symbol="triangle-up", size=12, color="#4ADE80"), text=["Lúp-pê đồng", "Van 1 chiều đẩy"], textposition="middle right", textfont=dict(color="#BBF7D0", size=8.8), showlegend=False))

    # 7. DÂY TÍN HIỆU 2 PHAO ĐIỆN (12V/24V)
    fig.add_trace(
        go.Scatter(
            x=[4.4, 8.2, 8.2, None, 6.0, 6.0, 8.9, 8.9],
            y=[1.85, 1.85, 2.55, None, 8.7, 9.25, 9.25, 4.25],
            mode="lines",
            line=dict(color="#F59E0B", width=2.4, dash="dash"),
            name="Dây tín hiệu 2 Phao điện an toàn (12V/24V — 2×1.0 mm²)",
        )
    )

    fig.update_layout(
        title=dict(text="SƠ ĐỒ NGUYÊN LÝ ĐẤU NỐI BỂ NGẦM – BƠM ĐẨY – 2 PHAO ĐIỆN – BỒN MÁI – NLMT – BƠM TĂNG ÁP", font=dict(color=_TEXT_LIGHT, size=12.5), x=0.5),
        dragmode="pan",
        plot_bgcolor=_BG_DARK,
        paper_bgcolor=_PAPER_DARK,
        font=dict(color=_TEXT_LIGHT),
        xaxis=dict(range=[0.2, 15.8], visible=False),
        yaxis=dict(range=[0.2, 9.6], visible=False),
        legend=dict(orientation="h", yanchor="bottom", y=-0.12, xanchor="center", x=0.5, font=dict(size=9.5)),
        height=490,
        margin=dict(l=16, r=16, t=48, b=66),
    )
    return fig


def plot_roof_tank_pump_3d(mep_in: MEPProjectInput, water: WaterSupplyResult) -> go.Figure:
    """Mô phỏng 3D cụm kỹ thuật Bể ngầm -> Bơm đẩy -> Trục đứng -> Bồn mái -> NLMT -> Bơm tăng áp."""
    fig = go.Figure()
    h_tot = float(mep_in.total_height_m)
    wx, ly = float(mep_in.width_m), float(mep_in.length_m)
    shaft = next((n for n in mep_in.riser_nodes if n.node_type == "WATER_SHAFT"), None)
    sx = shaft.x_m if shaft else wx - 0.35
    sy = shaft.y_m if shaft else ly * 0.55

    # Khung nhà 3D nét mờ
    for cx, cy in [(0, 0), (wx, 0), (wx, ly), (0, ly)]:
        fig.add_trace(go.Scatter3d(x=[cx, cx], y=[cy, cy], z=[0, h_tot], mode="lines", line=dict(color="rgba(148,163,184,0.28)", width=2), showlegend=False))
    for zk in [0.0, h_tot]:
        fig.add_trace(go.Scatter3d(x=[0, wx, wx, 0, 0], y=[0, 0, ly, ly, 0], z=[zk] * 5, mode="lines", line=dict(color="rgba(148,163,184,0.38)", width=2), showlegend=False))

    # Bể ngầm, Bơm đẩy, Bồn mái, NLMT
    ug_x, ug_y, ug_z = wx * 0.35, 2.2, -1.2
    pump_x, pump_y, pump_z = wx * 0.35 + 0.7, 2.2, 0.3
    rt_x, rt_y, rt_z = sx, sy, h_tot + 1.2
    sl_x, sl_y, sl_z = max(0.8, sx - 1.5), sy, h_tot + 0.75

    fig.add_trace(
        go.Scatter3d(
            x=[ug_x, pump_x, rt_x, sl_x],
            y=[ug_y, pump_y, rt_y, sl_y],
            z=[ug_z, pump_z, rt_z, sl_z],
            mode="markers+text",
            marker=dict(size=[13, 10, 14, 12], color=["#0284C7", "#22C55E", "#38BDF8", "#F97316"], symbol=["square", "diamond", "circle", "square"]),
            text=[
                f"Bể ngầm {water.underground_tank.volume_m3:.1f}m³",
                "Bơm đẩy + Rơ-le 12V",
                f"Bồn mái {water.roof_tank.volume_l}L",
                f"NLMT {water.solar_heater.volume_l}L" if mep_in.has_solar_water_heater else "Cụm van mái",
            ],
            textfont=dict(color=_TEXT_LIGHT, size=9.5),
            name="Thiết bị chính",
        )
    )

    # Tuyến bơm đẩy lên bồn mái
    fig.add_trace(
        go.Scatter3d(
            x=[ug_x, pump_x, sx - 0.15, sx - 0.15, rt_x],
            y=[ug_y, pump_y, sy, sy, rt_y],
            z=[ug_z, pump_z, 0.3, rt_z, rt_z],
            mode="lines",
            line=dict(color="#22C55E", width=6),
            name="Trục bơm đẩy PPR PN20",
        )
    )
    # Tuyến cấp lạnh xuống tầng
    fig.add_trace(
        go.Scatter3d(
            x=[rt_x, sx, sx],
            y=[rt_y, sy + 0.12, sy + 0.12],
            z=[rt_z - 0.3, h_tot + 0.2, 0.4],
            mode="lines",
            line=dict(color="#38BDF8", width=6),
            name="Trục cấp lạnh PPR PN16",
        )
    )
    # Tuyến nước nóng NLMT xuống tầng
    if mep_in.has_solar_water_heater:
        fig.add_trace(
            go.Scatter3d(
                x=[rt_x, sl_x, sx + 0.12, sx + 0.12],
                y=[rt_y, sl_y, sy - 0.12, sy - 0.12],
                z=[rt_z - 0.2, sl_z, h_tot + 0.2, 0.4],
                mode="lines",
                line=dict(color="#EF4444", width=6),
                name="Trục nước nóng NLMT PPR PN20",
            )
        )
    # Dây tín hiệu phao điện
    fig.add_trace(
        go.Scatter3d(
            x=[ug_x, pump_x, sx - 0.25, sx - 0.25, rt_x],
            y=[ug_y, pump_y, sy - 0.2, sy - 0.2, rt_y],
            z=[ug_z + 0.5, pump_z + 0.2, 0.5, rt_z + 0.3, rt_z + 0.3],
            mode="lines",
            line=dict(color="#F59E0B", width=4, dash="dash"),
            name="Dây tín hiệu 2 Phao điện 12V",
        )
    )

    fig.update_layout(
        title=dict(text="MÔ PHỎNG 3D CỤM BỂ NGẦM – BƠM ĐẨY – BỒN MÁI – NLMT – PHAO ĐIỆN", font=dict(color=_TEXT_LIGHT, size=12.5), x=0.5),
        paper_bgcolor=_PAPER_DARK,
        font=dict(color=_TEXT_LIGHT),
        scene=dict(
            bgcolor=_BG_DARK,
            xaxis=dict(title="X (m)", gridcolor=_GRID_LINE),
            yaxis=dict(title="Y (m)", gridcolor=_GRID_LINE),
            zaxis=dict(title="Cao độ Z (m)", gridcolor=_GRID_LINE),
            camera=dict(eye=dict(x=1.55, y=-1.55, z=0.8)),
        ),
        legend=dict(orientation="h", yanchor="bottom", y=-0.05, xanchor="center", x=0.5, font=dict(size=9.5)),
        height=490,
        margin=dict(l=10, r=10, t=44, b=36),
    )
    return fig


def plot_wet_zone_rcbo_wiring_2d() -> go.Figure:
    """Sơ đồ đấu nối 2D khu ẩm ướt (WC / Bình nóng lạnh / Máy giặt) qua RCBO 30mA + đẳng thế PE."""
    fig = go.Figure()
    fig.add_shape(type="rect", x0=0.3, y0=0.5, x1=15.7, y1=8.8, line=dict(color="#475569", width=1.6), fillcolor="rgba(15,23,42,0.55)")

    # Tủ DB + RCBO 30mA
    fig.add_shape(type="rect", x0=0.8, y0=4.2, x1=4.0, y1=7.8, line=dict(color="#EF4444", width=2.2), fillcolor="rgba(239,68,68,0.14)")
    fig.add_annotation(x=2.4, y=6.8, text="<b>TỦ ĐIỆN TẦNG DB</b><br>RCBO 2P 20A / 30mA<br>Cắt đồng thời L & N<br>Thanh cái PE nối đất", showarrow=False, font=dict(color="#FCA5A5", size=9.5))

    # Công tắc 2 cực 20A ngoài cửa WC
    fig.add_shape(type="rect", x0=5.8, y0=5.1, x1=8.6, y1=7.3, line=dict(color="#FACC15", width=2.0), fillcolor="rgba(250,204,21,0.14)")
    fig.add_annotation(x=7.2, y=6.2, text="<b>CÔNG TẮC 2P 20A</b><br>Có đèn báo (Đặt ngoài WC)<br>Cao độ +1.30m", showarrow=False, font=dict(color="#FEF08A", size=9.5))

    # Bình nóng lạnh + Hộp đẳng thế WC
    fig.add_shape(type="rect", x0=10.6, y0=4.9, x1=14.8, y1=7.7, line=dict(color="#38BDF8", width=2.2), fillcolor="rgba(14,165,233,0.16)")
    fig.add_annotation(x=12.7, y=6.3, text="<b>BÌNH NÓNG LẠNH 2.5 kW</b><br>(Hoặc Ổ cắm IP44 Máy giặt)<br>Đặt ngoài Vùng 0–1 (QCVN 12)<br>Cáp Cu/PVC 2×2.5 + 1×2.5E", showarrow=False, font=dict(color="#E0F2FE", size=9.5))

    # Thanh đẳng thế phụ WC
    fig.add_shape(type="rect", x0=10.6, y0=2.3, x1=14.8, y1=3.7, line=dict(color="#22C55E", width=2.0), fillcolor="rgba(34,197,94,0.16)")
    fig.add_annotation(x=12.7, y=3.0, text="<b>LIÊN KẾT ĐẲNG THẾ PHỤ (PE)</b><br>Nối vỏ Bình NL + Ống kim loại + Vỏ máy giặt", showarrow=False, font=dict(color="#BBF7D0", size=9.2))

    # Dây L, N, PE
    fig.add_trace(go.Scatter(x=[4.0, 5.8, None, 8.6, 10.6], y=[6.8, 6.8, None, 6.8, 6.8], mode="lines", line=dict(color="#EF4444", width=3.4), name="Dây pha L (Đỏ — 2.5 mm²)"))
    fig.add_trace(go.Scatter(x=[4.0, 5.8, None, 8.6, 10.6], y=[5.7, 5.7, None, 5.7, 5.7], mode="lines", line=dict(color="#38BDF8", width=3.4), name="Dây trung tính N (Xanh — 2.5 mm²)"))
    fig.add_trace(go.Scatter(x=[4.0, 12.7, 12.7], y=[4.6, 4.6, 4.9], mode="lines", line=dict(color="#22C55E", width=2.8, dash="dashdot"), name="Dây tiếp địa PE (Vàng-Xanh — 2.5 mm²)"))
    fig.add_trace(go.Scatter(x=[9.5, 9.5, 10.6], y=[4.6, 3.0, 3.0], mode="lines", line=dict(color="#22C55E", width=2.4, dash="dashdot"), showlegend=False))

    fig.add_shape(type="rect", x0=0.8, y0=0.8, x1=15.2, y1=1.8, line=dict(color="#334155", width=1.2), fillcolor="rgba(30,41,59,0.78)")
    fig.add_annotation(
        x=8.0,
        y=1.3,
        text="🛡️ QCVN 12:2014/BXD: Mọi thiết bị điện trong khu ẩm ướt bắt buộc dùng RCBO 30mA (cắt < 0.04s khi rò điện), dây PE nối liên tục về bãi tiếp địa R_nd ≤ 4 Ω.",
        showarrow=False,
        font=dict(color=_TEXT_MUTED, size=10),
    )

    fig.update_layout(
        title=dict(text="SƠ ĐỒ ĐẤU NỐI AN TOÀN KHU ẨM ƯỚT (BÌNH NÓNG LẠNH / WC / MÁY GIẶT) QUA RCBO 30mA", font=dict(color=_TEXT_LIGHT, size=12.5), x=0.5),
        dragmode="pan",
        plot_bgcolor=_BG_DARK,
        paper_bgcolor=_PAPER_DARK,
        font=dict(color=_TEXT_LIGHT),
        xaxis=dict(range=[0, 16], visible=False),
        yaxis=dict(range=[0, 9.2], visible=False),
        legend=dict(orientation="h", yanchor="bottom", y=-0.12, xanchor="center", x=0.5, font=dict(size=10)),
        height=420,
        margin=dict(l=16, r=16, t=48, b=62),
    )
    return fig
