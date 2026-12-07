"""Đồ họa Plotly 3D Biểu đồ Nội lực (My, Mz, V, N, T, Biến dạng) & Biểu đồ So sánh 2D vs 3D cho Nhà Thép."""

from __future__ import annotations

import math
from typing import Any, Dict, List

import numpy as np
import plotly.graph_objects as go

from core.analysis.space_frame_solver_3d import _local_axes_3d
from ui.components.steel_zamil_plots import _theme_colors


def plot_steel_space_frame_3d(res_3d: Dict[str, Any], combo_code: str, mode: str = "MY") -> go.Figure:
    """
    Vẽ biểu đồ nội lực không gian 3D có tung độ thực bám dọc từng thanh:
    - MY: Mô-men uốn trục mạnh My (kN·m) vẽ theo phương ez địa phương (3 điểm i, mid, j)
    - MZ: Mô-men uốn ngoài MP Mz (kN·m) vẽ theo phương ey địa phương
    - V : Lực cắt tổng hợp V (kN)
    - N : Lực dọc trục N (kN, phân biệt Đỏ = Nén / Xanh dương = Kéo)
    - T : Mô-men xoắn T (kN·m)
    - DEFORM: Hình dạng biến dạng 3D phóng đại
    """
    c = _theme_colors()
    nodes = res_3d["nodes"]
    members = res_3d["members"]
    cr = res_3d["combo_results"][combo_code]
    disp = cr["displacements"]
    m_forces = cr["member_forces"]

    # Tương thích ngược nếu gọi mode="M"
    mode_u = "MY" if str(mode).upper() == "M" else str(mode).upper()

    max_x = max((n.x_m for n in nodes), default=10.0)
    max_y = max((n.y_m for n in nodes), default=10.0)
    max_z = max((n.z_m for n in nodes), default=8.0)
    diag = max(8.0, math.hypot(max_x, max_y, max_z))

    fig = go.Figure()

    # 1. Khung gốc (nét mảnh)
    ox, oy, oz = [], [], []
    for m in members:
        ni, nj = nodes[m.node_i], nodes[m.node_j]
        ox.extend([ni.x_m, nj.x_m, None])
        oy.extend([ni.y_m, nj.y_m, None])
        oz.extend([ni.z_m, nj.z_m, None])
    fig.add_trace(
        go.Scatter3d(
            x=ox, y=oy, z=oz, mode="lines",
            line=dict(color=c["axis"], width=2.2 if mode_u == "DEFORM" else 2.5, dash="dot" if mode_u == "DEFORM" else "solid"),
            name="Khung thép gốc", hoverinfo="skip",
        )
    )

    if mode_u == "DEFORM":
        max_u = max((math.sqrt(u[0] ** 2 + u[1] ** 2 + u[2] ** 2) for u in disp.values()), default=1e-6)
        scale = min(80.0, max(5.0, (0.07 * diag) / max(max_u, 1e-6)))
        dx, dy, dz, dtxt = [], [], [], []
        for m in members:
            ni, nj = nodes[m.node_i], nodes[m.node_j]
            ui, uj = disp[m.node_i], disp[m.node_j]
            dx.extend([ni.x_m + ui[0] * scale, nj.x_m + uj[0] * scale, None])
            dy.extend([ni.y_m + ui[1] * scale, nj.y_m + uj[1] * scale, None])
            dz.extend([ni.z_m + ui[2] * scale, nj.z_m + uj[2] * scale, None])
            ht = f"{m.id}: ux={ui[0]*1000:+.1f}→{uj[0]*1000:+.1f}mm, uy={ui[1]*1000:+.1f}→{uj[1]*1000:+.1f}mm, uz={ui[2]*1000:+.1f}→{uj[2]*1000:+.1f}mm"
            dtxt.extend([ht, ht, ""])
        fig.add_trace(
            go.Scatter3d(
                x=dx, y=dy, z=dz, mode="lines",
                line=dict(color=c["steel_line"], width=4.5),
                name=f"Biến dạng 3D ({scale:.0f}×)",
                text=dtxt, hoverinfo="text",
            )
        )
        title_txt = f"Biến dạng 3D ({combo_code}, {scale:.0f}×) — Max ux={cr['max_ux_mm']}mm | uy={cr['max_uy_mm']}mm | uz={cr['max_uz_mm']}mm"
    else:
        # Xác định cực đại để chuẩn hóa chiều cao tung độ biểu đồ (~ 9% đường chéo mô hình)
        def _vals_for_member(f: Dict[str, float]) -> tuple[float, float, float]:
            if mode_u == "MY":
                return f["My_i"], f["My_mid"], f["My_j"]
            if mode_u == "MZ":
                return f["Mz_i"], f["Mz_mid"], f["Mz_j"]
            if mode_u == "V":
                v_i = f["Vz_i"] if abs(f["Vz_i"]) >= abs(f["Vy_i"]) else f["Vy_i"]
                v_j = f["Vz_j"] if abs(f["Vz_j"]) >= abs(f["Vy_j"]) else f["Vy_j"]
                return v_i, 0.5 * (v_i + v_j), v_j
            if mode_u == "N":
                return f["N_i"], 0.5 * (f["N_i"] + f["N_j"]), f["N_j"]
            return f["T"], f["T"], f["T"]

        all_abs = [max(abs(a), abs(b), abs(d)) for m in members for a, b, d in [_vals_for_member(m_forces[m.id])]]
        max_val = max(all_abs) if all_abs else 1.0
        scale = (0.085 * diag) / max(max_val, 1e-6)

        unit_map = {"MY": "kN·m", "MZ": "kN·m", "V": "kN", "N": "kN", "T": "kN·m"}
        lbl_map = {
            "MY": "Mô-men uốn trục chính My (kN·m)",
            "MZ": "Mô-men uốn ngoài MP Mz (kN·m)",
            "V": "Lực cắt V (kN)",
            "N": "Lực dọc N (kN — Đỏ: Nén / Xanh: Kéo)",
            "T": "Mô-men xoắn T (kN·m)",
        }
        unit = unit_map.get(mode_u, "kN")

        pos_x: List[Any] = []
        pos_y: List[Any] = []
        pos_z: List[Any] = []
        pos_t: List[str] = []
        neg_x: List[Any] = []
        neg_y: List[Any] = []
        neg_z: List[Any] = []
        neg_t: List[str] = []
        # Các điểm nhãn cực trị lớn nhất
        peak_pts: List[tuple[float, float, float, float, str]] = []

        for m in members:
            ni, nj = nodes[m.node_i], nodes[m.node_j]
            f = m_forces[m.id]
            v_i, v_m, v_j = _vals_for_member(f)
            peak_m = max(abs(v_i), abs(v_m), abs(v_j))
            if peak_m < 1e-4 * max_val:
                continue

            _, R = _local_axes_3d(ni, nj)
            # Hướng nhô tung độ biểu đồ: MY/V/N/T theo ez (trong MP khung), MZ theo ey (ngoài MP khung)
            nvec = R[1] if mode_u == "MZ" else R[2]
            p0 = np.array([ni.x_m, ni.y_m, ni.z_m], dtype=float)
            p1 = np.array([nj.x_m, nj.y_m, nj.z_m], dtype=float)
            pm = 0.5 * (p0 + p1)

            q0 = p0 + nvec * (v_i * scale)
            qm = pm + nvec * (v_m * scale)
            q1 = p1 + nvec * (v_j * scale)

            hover = f"<b>{m.id}</b> ({m.label})<br>{mode_u}: i={v_i:+.1f} | giữa={v_m:+.1f} | j={v_j:+.1f} {unit}"
            # Chọn nhánh màu: đối với N -> dương (nén) màu Đỏ, âm (kéo) màu Xanh dương; các lực khác theo dấu giá trị cực đại
            is_pos = (v_m >= 0.0) if mode_u == "N" else (abs(v_m) >= 0 and (v_i + v_m + v_j) >= 0)
            tx, ty, tz, tt = (pos_x, pos_y, pos_z, pos_t) if is_pos else (neg_x, neg_y, neg_z, neg_t)

            # Vẽ viền khép kín tung độ (p0 -> q0 -> qm -> q1 -> p1) + 1 đường gióng giữa (pm -> qm)
            pts_seq = [p0, q0, qm, q1, p1]
            for pt in pts_seq:
                tx.append(float(pt[0])); ty.append(float(pt[1])); tz.append(float(pt[2])); tt.append(hover)
            tx.append(None); ty.append(None); tz.append(None); tt.append("")
            tx.extend([float(pm[0]), float(qm[0]), None])
            ty.extend([float(pm[1]), float(qm[1]), None])
            tz.extend([float(pm[2]), float(qm[2]), None])
            tt.extend([hover, hover, ""])

            # Lưu ứng viên gắn nhãn số cực trị
            best_pt, best_v = max([(q0, v_i), (qm, v_m), (q1, v_j)], key=lambda kv: abs(kv[1]))
            peak_pts.append((abs(best_v), float(best_pt[0]), float(best_pt[1]), float(best_pt[2]), f"{best_v:+.1f}"))

        c_pos = "#EF4444" if mode_u in ("MY", "N") else ("#F59E0B" if mode_u == "V" else "#A855F7")
        c_neg = "#3B82F6" if mode_u == "N" else ("#0EA5E9" if mode_u == "MY" else "#10B981")
        n_pos = "Nén (+)" if mode_u == "N" else f"{mode_u} (+)"
        n_neg = "Kéo (-)" if mode_u == "N" else f"{mode_u} (-)"

        if pos_x:
            fig.add_trace(go.Scatter3d(x=pos_x, y=pos_y, z=pos_z, mode="lines", line=dict(color=c_pos, width=3.6), name=n_pos, text=pos_t, hoverinfo="text"))
        if neg_x:
            fig.add_trace(go.Scatter3d(x=neg_x, y=neg_y, z=neg_z, mode="lines", line=dict(color=c_neg, width=3.6), name=n_neg, text=neg_t, hoverinfo="text"))

        # Gắn nhãn số trực tiếp cho top 8 cực trị cao nhất trên mô hình 3D (không gây rối)
        peak_pts.sort(key=lambda t: t[0], reverse=True)
        top_peaks = peak_pts[:8]
        if top_peaks:
            fig.add_trace(
                go.Scatter3d(
                    x=[p[1] for p in top_peaks],
                    y=[p[2] for p in top_peaks],
                    z=[p[3] for p in top_peaks],
                    mode="markers+text",
                    marker=dict(size=4, color="#F43F5E"),
                    text=[p[4] for p in top_peaks],
                    textposition="top center",
                    textfont=dict(size=10, color=c["text"]),
                    name="Cực trị lớn nhất",
                    hoverinfo="skip",
                )
            )
        title_txt = f"Biểu đồ 3D {lbl_map.get(mode_u, mode_u)} — {combo_code} (Cực đại = {max_val:.1f} {unit})"

    fig.update_layout(
        title=dict(text=title_txt, font=dict(size=13, color=c["text"])),
        paper_bgcolor=c["paper_bg"],
        font=dict(color=c["text"]),
        height=500,
        margin=dict(l=10, r=10, t=46, b=10),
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


def plot_2d_vs_3d_comparison_bar(detailed_rows: List[Dict[str, Any]], title: str) -> go.Figure:
    """Biểu đồ cột ghép so sánh trực quan Nội lực & Chuyển vị giữa Khung phẳng 2D và Khung Không gian 3D."""
    c = _theme_colors()
    labels = [r["Chỉ tiêu so sánh"] for r in detailed_rows]
    v2d = [float(r["2D"]) for r in detailed_rows]
    v3d = [float(r["3D"]) for r in detailed_rows]

    fig = go.Figure()
    fig.add_trace(go.Bar(y=labels, x=v2d, name="Khung phẳng 2D", orientation="h", marker_color=c["dead"]))
    fig.add_trace(go.Bar(y=labels, x=v3d, name="Khung Không gian 3D (6 DOF)", orientation="h", marker_color=c["wind"]))
    fig.update_layout(
        title=dict(text=title, font=dict(size=13.5, color=c["text"])),
        barmode="group",
        paper_bgcolor=c["paper_bg"],
        plot_bgcolor=c["plot_bg"],
        font=dict(color=c["text"]),
        height=370,
        margin=dict(l=210, r=25, t=46, b=36),
        xaxis=dict(title="Giá trị (kN / kN·m / mm)", gridcolor=c["grid"]),
        yaxis=dict(autorange="reversed", gridcolor=c["grid"]),
        legend=dict(orientation="h", yanchor="bottom", y=1.01, xanchor="right", x=1.0),
    )
    return fig
