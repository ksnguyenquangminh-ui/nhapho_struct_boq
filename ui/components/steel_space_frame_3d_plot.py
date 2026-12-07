"""Đồ họa Plotly 3D cho kết quả giải Khung thép Không gian 3D (Biến dạng phóng đại & Cường độ nội lực M/N)."""

from __future__ import annotations

import math
from typing import Any, Dict, List

import plotly.graph_objects as go

from ui.components.steel_zamil_plots import _theme_colors


def plot_steel_space_frame_3d(res_3d: Dict[str, Any], combo_code: str, mode: str = "DEFORM") -> go.Figure:
    """Vẽ sơ đồ khung dây 3D kết quả giải không gian: DEFORM (biến dạng 3D phóng đại) hoặc FORCE (màu theo |My|/|N|)."""
    c = _theme_colors()
    nodes = res_3d["nodes"]
    members = res_3d["members"]
    cr = res_3d["combo_results"][combo_code]
    disp = cr["displacements"]
    m_forces = cr["member_forces"]

    fig = go.Figure()

    # Khung gốc (nét mảnh)
    ox, oy, oz = [], [], []
    for m in members:
        ni, nj = nodes[m.node_i], nodes[m.node_j]
        ox.extend([ni.x_m, nj.x_m, None])
        oy.extend([ni.y_m, nj.y_m, None])
        oz.extend([ni.z_m, nj.z_m, None])

    fig.add_trace(
        go.Scatter3d(
            x=ox, y=oy, z=oz, mode="lines",
            line=dict(color=c["axis"], width=1.8 if mode == "DEFORM" else 1.2, dash="dot" if mode == "DEFORM" else "solid"),
            name="Khung ban đầu", hoverinfo="skip",
        )
    )

    if mode == "DEFORM":
        max_x = max((n.x_m for n in nodes), default=10.0)
        max_y = max((n.y_m for n in nodes), default=10.0)
        max_z = max((n.z_m for n in nodes), default=8.0)
        diag = max(8.0, math.hypot(max_x, max_y, max_z))
        max_u = max((math.sqrt(u[0] ** 2 + u[1] ** 2 + u[2] ** 2) for u in disp.values()), default=1e-6)
        scale = min(80.0, max(5.0, (0.06 * diag) / max(max_u, 1e-6)))

        dx, dy, dz = [], [], []
        for m in members:
            ni, nj = nodes[m.node_i], nodes[m.node_j]
            ui, uj = disp[m.node_i], disp[m.node_j]
            dx.extend([ni.x_m + ui[0] * scale, nj.x_m + uj[0] * scale, None])
            dy.extend([ni.y_m + ui[1] * scale, nj.y_m + uj[1] * scale, None])
            dz.extend([ni.z_m + ui[2] * scale, nj.z_m + uj[2] * scale, None])

        fig.add_trace(
            go.Scatter3d(
                x=dx, y=dy, z=dz, mode="lines",
                line=dict(color=c["steel_line"], width=4.0),
                name=f"Biến dạng 3D ({scale:.0f}×)",
            )
        )
        title_txt = f"Biến dạng Khung không gian 3D ({combo_code}, {scale:.0f}×) — Max ux={cr['max_ux_mm']}mm, uy={cr['max_uy_mm']}mm, uz={cr['max_uz_mm']}mm"
    else:
        key_f = "My_max_abs" if mode == "M" else "N_abs_max"
        unit = "kN·m" if mode == "M" else "kN"
        max_val = max((m_forces[m.id][key_f] for m in members), default=1.0) or 1.0

        # Phân 3 dải màu cường độ lực (Thấp <40%, Trung bình 40-75%, Cao >75%)
        buckets: Dict[str, Tuple[str, str, List[Any], List[Any], List[Any]]] = {
            "low": ("#10B981", f"Thấp (<40% max)", [], [], []),
            "mid": ("#F59E0B", f"Trung bình (40–75%)", [], [], []),
            "high": ("#EF4444", f"Cực trị (>75% max)", [], [], []),
        }
        for m in members:
            val = m_forces[m.id][key_f]
            ratio = val / max_val
            bk = "high" if ratio >= 0.75 else ("mid" if ratio >= 0.40 else "low")
            ni, nj = nodes[m.node_i], nodes[m.node_j]
            buckets[bk][2].extend([ni.x_m, nj.x_m, None])
            buckets[bk][3].extend([ni.y_m, nj.y_m, None])
            buckets[bk][4].extend([ni.z_m, nj.z_m, None])

        for col_hex, lbl, xs, ys, zs in buckets.values():
            if xs:
                fig.add_trace(go.Scatter3d(x=xs, y=ys, z=zs, mode="lines", line=dict(color=col_hex, width=5.0), name=lbl))
        title_txt = f"Phân bố {'Mô-men |My|' if mode == 'M' else 'Lực dọc |N|'} Không gian 3D — {combo_code} (Max = {max_val:.1f} {unit})"

    fig.update_layout(
        title=dict(text=title_txt, font=dict(size=13, color=c["text"])),
        paper_bgcolor=c["paper_bg"],
        font=dict(color=c["text"]),
        height=470,
        margin=dict(l=10, r=10, t=44, b=10),
        scene=dict(
            bgcolor=c["plot_bg"],
            xaxis=dict(title="X (m)", gridcolor=c["grid"]),
            yaxis=dict(title="Y (m)", gridcolor=c["grid"]),
            zaxis=dict(title="Z (m)", gridcolor=c["grid"]),
            aspectmode="data",
        ),
        legend=dict(orientation="h", yanchor="bottom", y=0.01, xanchor="left", x=0.01),
    )
    return fig
