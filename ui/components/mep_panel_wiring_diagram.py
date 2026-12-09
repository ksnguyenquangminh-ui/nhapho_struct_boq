"""Sơ đồ Đấu nối Tủ điện thực tế 2D (DIN-Rail Panel Wiring Layout) cho Tủ tổng MSB & từng Tủ tầng DB.

Chuẩn thi công M&E Việt Nam:
- Bố trí thanh cài DIN-Rail: CB Tổng -> SPD (nếu MSB) -> các tép MCB & RCBO 30mA từ trái qua phải.
- Thanh cái lược đồng (Comb Busbar L1/L2/L3), Thanh trung tính N-Bar (Xanh dương), Thanh tiếp địa PE-Bar (Vàng-Xanh).
- Thể hiện trực quan quy tắc đấu nguội sống còn: MCB dùng N chung từ N-Bar, RCBO 30mA tách dây N riêng từ cực N-out ra tải!
"""

from __future__ import annotations

from typing import Dict, List

import plotly.graph_objects as go

from core.mep.mep_models import MEPElectricalSummary, PanelBoardResult
from ui.components.mep_diagrams_elec import CAD_BG, CAD_MUTED, CAD_PAPER, CAD_TEXT

_PH_COL: Dict[str, str] = {
    "L1": "#EF4444",
    "L2": "#FACC15",
    "L3": "#38BDF8",
    "3P": "#A855F7",
}


def plot_panel_din_wiring_2d(
    panel: PanelBoardResult,
    elec: MEPElectricalSummary,
) -> go.Figure:
    """Vẽ Sơ đồ đấu dây thực tế trong tủ điện (MSB hoặc DB tầng) trên thanh ray DIN-Rail."""
    fig = go.Figure()

    # Danh sách thiết bị xếp trên thanh ray DIN: [Main CB, (SPD nếu MSB), Các lộ ra]
    # Với MSB: các lộ ra bao gồm cả các CB cấp trục lên các tủ DB tầng + các lộ dùng chung MSB
    out_slots: List[Dict[str, object]] = []
    if panel.is_msb:
        for dbp in elec.db_panels:
            out_slots.append(
                {
                    "id": f"F-{dbp.panel_id}",
                    "type": dbp.main_breaker_type,
                    "poles": dbp.main_poles,
                    "in_a": dbp.main_in_a,
                    "rcd": 0,
                    "phase": "3P" if dbp.phase_mode == "3P" else "L1",
                    "cable": f"{dbp.feeder_phase_mm2:g}mm²",
                    "desc": f"Cấp trục {dbp.panel_id}",
                }
            )
    for c in panel.circuits:
        out_slots.append(
            {
                "id": c.circuit_id,
                "type": c.breaker_type,
                "poles": c.poles,
                "in_a": c.in_a,
                "rcd": c.rcd_ma,
                "phase": c.phase,
                "cable": f"{c.cable_phase_mm2:g}mm²",
                "desc": c.description[:18],
            }
        )

    n_slots = max(2, len(out_slots))
    slot_w = 2.05
    x_start_out = 5.4 if panel.is_msb else 3.4
    total_w = max(14.5, x_start_out + n_slots * slot_w + 1.4)

    # 1. Vỏ tủ điện kim loại (IP40/IP54)
    fig.add_shape(type="rect", x0=0.3, y0=0.4, x1=total_w - 0.3, y1=11.6, line=dict(color="#64748B", width=2.4), fillcolor="rgba(15, 23, 42, 0.88)")
    fig.add_shape(type="rect", x0=0.55, y0=0.65, x1=total_w - 0.55, y1=11.35, line=dict(color="#334155", width=1.2, dash="dot"))

    # 2. Thanh trung tính N-Bar (trên phải) & Thanh tiếp địa PE-Bar (dưới đáy)
    nbar_x0, nbar_x1, nbar_y = 3.2, total_w - 1.1, 10.35
    fig.add_shape(type="rect", x0=nbar_x0, y0=nbar_y - 0.25, x1=nbar_x1, y1=nbar_y + 0.25, line=dict(color="#38BDF8", width=1.8), fillcolor="rgba(14,165,233,0.28)")
    fig.add_annotation(x=0.5 * (nbar_x0 + nbar_x1), y=nbar_y, text="<b>THANH CÁI TRUNG TÍNH (N-BAR — XANH DƯƠNG) • Chỉ đấu chung cho các lộ MCB thường</b>", showarrow=False, font=dict(size=8.6, color="#E0F2FE"))

    pe_x0, pe_x1, pe_y = 1.0, total_w - 1.1, 1.25
    fig.add_shape(type="rect", x0=pe_x0, y0=pe_y - 0.24, x1=pe_x1, y1=pe_y + 0.24, line=dict(color="#22C55E", width=1.8), fillcolor="rgba(34,197,94,0.28)")
    fig.add_annotation(x=0.5 * (pe_x0 + pe_x1), y=pe_y, text=f"<b>THANH CÁI TIẾP ĐỊA (PE-BAR — VÀNG/XANH) • Nối đất toàn bộ vỏ tủ & dây PE mọi lộ (R={elec.grounding.r_ground_ohm:.2f} Ω)</b>", showarrow=False, font=dict(size=8.6, color="#DCFCE7"))

    # 3. Thanh ray cài DIN-Rail 35mm ngang giữa tủ
    din_y = 6.2
    fig.add_shape(type="rect", x0=0.8, y0=din_y - 0.18, x1=total_w - 0.8, y1=din_y + 0.18, line=dict(color="#94A3B8", width=1.2), fillcolor="rgba(148,163,184,0.30)")

    # 4. Áptômát tổng (MCCB/MCB Main) bên trái
    mx0, mx1 = 1.0, 2.9
    fig.add_shape(type="rect", x0=mx0, y0=4.5, x1=mx1, y1=8.1, line=dict(color="#EF4444", width=2.4), fillcolor="rgba(239,68,68,0.18)")
    fig.add_annotation(
        x=0.5 * (mx0 + mx1),
        y=6.3,
        text=f"<b>{panel.main_breaker_type} TỔNG</b><br>{panel.main_poles} — {panel.main_in_a}A<br><span style='color:#FCA5A5'>{panel.phase_mode}</span>",
        showarrow=False,
        font=dict(size=9.2, color=CAD_TEXT),
    )
    # Nguồn vào từ đỉnh vào CB tổng (L + N)
    fig.add_trace(go.Scatter(x=[1.55, 1.55], y=[11.35, 8.1], mode="lines", line=dict(color="#EF4444", width=3.8), name="Dây Pha L1 / Nguồn vào (Đỏ)"))
    if panel.phase_mode == "3P":
        fig.add_trace(go.Scatter(x=[1.85, 1.85], y=[11.35, 8.1], mode="lines", line=dict(color="#FACC15", width=3.2), name="Dây Pha L2 (Vàng)"))
        fig.add_trace(go.Scatter(x=[2.15, 2.15], y=[11.35, 8.1], mode="lines", line=dict(color="#38BDF8", width=3.2), name="Dây Pha L3 (Xanh đậm)"))
    fig.add_trace(go.Scatter(x=[2.55, 2.55, 2.55, nbar_x0], y=[11.35, 8.1, 4.5, 4.5], mode="lines", line=dict(color="#0EA5E9", width=2.8), name="Dây Trung tính N (Xanh dương)"))
    # Nối N-out của CB tổng lên thanh N-Bar
    fig.add_shape(type="line", x0=2.55, y0=4.5, x1=2.55, y1=3.8, line=dict(color="#0EA5E9", width=2.6))
    fig.add_shape(type="line", x0=2.55, y0=3.8, x1=3.15, y1=3.8, line=dict(color="#0EA5E9", width=2.6))
    fig.add_shape(type="line", x0=3.15, y0=3.8, x1=3.15, y1=nbar_y, line=dict(color="#0EA5E9", width=2.6))

    # 5. Chống sét lan truyền SPD (nếu là Tủ tổng MSB)
    if panel.is_msb:
        sx0, sx1 = 3.35, 4.95
        fig.add_shape(type="rect", x0=sx0, y0=4.7, x1=sx1, y1=7.8, line=dict(color="#22C55E", width=2.0), fillcolor="rgba(34,197,94,0.16)")
        fig.add_annotation(x=0.5 * (sx0 + sx1), y=6.25, text=f"<b>SPD</b><br>Type 2<br>{elec.grounding.spd_imax_ka}kA", showarrow=False, font=dict(size=9.0, color="#BBF7D0"))
        # Dây tiếp địa từ chân SPD thẳng xuống PE-Bar
        fig.add_trace(go.Scatter(x=[4.15, 4.15], y=[4.7, pe_y + 0.24], mode="lines", line=dict(color="#22C55E", width=3.2, dash="dashdot"), name="Dây Tiếp địa PE (Vàng-Xanh)"))

    # 6. Thanh cái lược đồng (Comb Busbar) cấp pha từ đầu ra CB tổng sang đỉnh tất cả CB nhánh
    bus_top_y = 8.75
    last_slot_cx = x_start_out + (len(out_slots) - 1) * slot_w + 0.85
    fig.add_shape(type="line", x0=1.55, y0=4.5, x1=1.55, y1=3.55, line=dict(color="#EF4444", width=3.0))
    fig.add_shape(type="line", x0=1.55, y0=3.55, x1=0.72, y1=3.55, line=dict(color="#EF4444", width=3.0))
    fig.add_shape(type="line", x0=0.72, y0=3.55, x1=0.72, y1=bus_top_y, line=dict(color="#EF4444", width=3.0))
    if panel.phase_mode == "3P":
        for dy, col_b in ((0.16, "#EF4444"), (0.0, "#FACC15"), (-0.16, "#38BDF8")):
            fig.add_shape(type="line", x0=0.72, y0=bus_top_y + dy, x1=last_slot_cx, y1=bus_top_y + dy, line=dict(color=col_b, width=2.4))
    else:
        fig.add_shape(type="line", x0=0.72, y0=bus_top_y, x1=last_slot_cx, y1=bus_top_y, line=dict(color="#EF4444", width=3.0))

    # 7. Từng tép MCB & RCBO 30mA + dây ra tải + quy tắc tách N cho RCBO
    rcbo_n_x, rcbo_n_y = [], []
    hover_x, hover_y, hover_txt = [], [], []

    for idx, sl in enumerate(out_slots):
        bx0 = x_start_out + idx * slot_w
        bx1 = bx0 + 1.72
        bcx = 0.5 * (bx0 + bx1)
        is_rcbo = int(sl["rcd"]) == 30
        ph = str(sl["phase"])
        pcol = _PH_COL.get(ph, "#EF4444")
        bd_col = "#F87171" if is_rcbo else "#38BDF8"
        bg_col = "rgba(248, 113, 113, 0.16)" if is_rcbo else "rgba(56, 189, 248, 0.14)"

        # Hộp tép CB
        fig.add_shape(type="rect", x0=bx0, y0=4.7, x1=bx1, y1=7.8, line=dict(color=bd_col, width=2.0), fillcolor=bg_col)
        # Nút TEST màu vàng nếu là RCBO 30mA
        if is_rcbo:
            fig.add_shape(type="rect", x0=bx1 - 0.45, y0=7.25, x1=bx1 - 0.12, y1=7.58, line=dict(color="#FACC15", width=1.2), fillcolor="#FACC15")
        fig.add_annotation(
            x=bcx,
            y=6.25,
            text=(
                f"<b>{sl['id']}</b><br>{sl['type']} {sl['in_a']}A<br>"
                + ("<span style='color:#FCA5A5'><b>30mA</b></span>" if is_rcbo else f"<span style='color:#7DD3FC'>{sl['poles']}</span>")
                + f"<br><span style='color:{pcol}'>[{ph}]</span>"
            ),
            showarrow=False,
            font=dict(size=8.2, color=CAD_TEXT),
        )

        # Dây pha từ Thanh cái lược đồng xuống cực L-in của tép CB
        fig.add_shape(type="line", x0=bcx - 0.25, y0=bus_top_y, x1=bcx - 0.25, y1=7.8, line=dict(color=pcol, width=2.4))
        # Dây pha ra tải từ chân L-out xuống cầu đấu dưới
        fig.add_shape(type="line", x0=bcx - 0.25, y0=4.7, x1=bcx - 0.25, y1=2.2, line=dict(color=pcol, width=2.2))

        if is_rcbo:
            # RCBO 30mA: Lấy N-in từ N-Bar vào đỉnh RCBO, và lấy N-out TÁCH RIÊNG đi thẳng ra tải!
            fig.add_shape(type="line", x0=bcx + 0.30, y0=nbar_y - 0.25, x1=bcx + 0.30, y1=7.8, line=dict(color="#0EA5E9", width=2.0, dash="dot"))
            rcbo_n_x.extend([bcx + 0.30, bcx + 0.30, None])
            rcbo_n_y.extend([4.7, 2.2, None])
        else:
            # MCB thường: N ra tải lấy trực tiếp từ N-Bar (vẽ mũi tên ghi chú gọn)
            fig.add_shape(type="line", x0=bcx + 0.30, y0=2.65, x1=bcx + 0.30, y1=2.2, line=dict(color="#38BDF8", width=1.6, dash="dot"))
            fig.add_annotation(x=bcx + 0.30, y=2.82, text="N-Bar", showarrow=False, font=dict(size=7.2, color="#7DD3FC"))

        # Dây PE từ thanh PE-Bar ra lộ
        fig.add_shape(type="line", x0=bcx + 0.55, y0=pe_y + 0.24, x1=bcx + 0.55, y1=2.2, line=dict(color="#22C55E", width=1.6, dash="dashdot"))

        # Nhãn dây ra chân tủ
        fig.add_annotation(
            x=bcx,
            y=1.95,
            text=f"<b>{sl['cable']}</b>",
            showarrow=False,
            font=dict(size=7.8, color="#CBD5E1"),
        )
        hover_x.append(bcx)
        hover_y.append(6.25)
        hover_txt.append(
            f"<b>{sl['id']}</b> — {sl['desc']}<br>"
            f"Khí cụ: {sl['type']} {sl['poles']} {sl['in_a']}A" + (" (Chống giật 30mA)" if is_rcbo else "") + "<br>"
            f"Pha: {ph} • Cáp: {sl['cable']}<br>"
            + ("⚠️ BẮT BUỘC đấu dây Nguội N riêng từ cực N-out của RCBO!" if is_rcbo else "✅ Dây Nguội N đấu về thanh cái N-Bar chung.")
        )

    if rcbo_n_x:
        fig.add_trace(
            go.Scatter(
                x=rcbo_n_x,
                y=rcbo_n_y,
                mode="lines",
                line=dict(color="#FB7185", width=2.4, dash="dash"),
                name="Dây Nguội N TÁCH RIÊNG của RCBO 30mA (tuyệt đối không chập N-Bar)",
            )
        )

    fig.add_trace(
        go.Scatter(
            x=hover_x,
            y=hover_y,
            mode="markers",
            marker=dict(size=18, opacity=0.01, color="#38BDF8"),
            text=hover_txt,
            hoverinfo="text",
            showlegend=False,
        )
    )

    fig.update_layout(
        title=dict(
            text=f"SƠ ĐỒ ĐẤU DÂY TỦ ĐIỆN {panel.panel_id} ({panel.story_name.upper()}) — DIN-RAIL, N-BAR, PE-BAR & TÁCH N CHO RCBO 30mA",
            font=dict(size=12.5, color=CAD_TEXT),
            x=0.5,
        ),
        xaxis=dict(visible=False, range=[0.0, total_w]),
        yaxis=dict(visible=False, range=[0.0, 12.0]),
        dragmode="pan",
        plot_bgcolor=CAD_BG,
        paper_bgcolor=CAD_PAPER,
        font=dict(color=CAD_TEXT),
        legend=dict(orientation="h", yanchor="bottom", y=-0.13, xanchor="center", x=0.5, font=dict(size=9.2)),
        height=520,
        margin=dict(l=12, r=12, t=48, b=66),
    )
    return fig
