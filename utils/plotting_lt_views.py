"""Vẽ sơ đồ Sankey, Mặt đứng truyền tải 2D & Sơ đồ lý thuyết truyền tải."""

import logging
from typing import Dict, List, Tuple
import numpy as np
import plotly.graph_objects as go
from models.project_model import ProjectInfo, get_story_slab_level_name
from utils.plotting_common import _append_cad_axis_bubble, _append_cad_dim_h, _append_cad_dim_v, _append_stairwell_tread_lines, _calc_beam_label_outside, _label_center_avoiding_stairwell, _stair_short_tag, apply_high_contrast_theme
from utils.plotting_plans import plot_master_grid_plan

from utils.plotting_lt_plan import (
    logger,
)


def plot_load_transfer_sankey(
    report,
    load_state: str = "design",
    dark_bg: bool = False,
    height: int = 470,
) -> go.Figure:
    """
    Vẽ sơ đồ dòng truyền tải trọng Sankey toàn công trình:
    Nguồn tải (Tĩnh tải, Hoạt tải) -> Sàn & Ban công -> Hệ Dầm -> Hệ Cột -> Nền móng.
    """
    is_des = load_state == "design"
    flows = report.sankey_flows_des_kN if is_des else report.sankey_flows_std_kN
    state_lbl = "TÍNH TOÁN (TTGH1 - ULS)" if is_des else "TIÊU CHUẨN (TTGH2 - SLS)"

    # Danh sách nút theo thứ tự cột từ trái sang phải
    ordered_nodes: List[str] = []
    for src, dst in flows.keys():
        if src not in ordered_nodes:
            ordered_nodes.append(src)
        if dst not in ordered_nodes:
            ordered_nodes.append(dst)

    node_idx = {name: i for i, name in enumerate(ordered_nodes)}

    # Tính tổng trị số kN đi qua từng nút để gắn trực tiếp lên nhãn
    in_sum = {n: 0.0 for n in ordered_nodes}
    out_sum = {n: 0.0 for n in ordered_nodes}
    for (src, dst), val in flows.items():
        if val > 0:
            out_sum[src] += val
            in_sum[dst] += val

    node_colors_map = {
        "BT bản thân sàn": "#3B82F6",
        "Lớp hoàn thiện sàn": "#6366F1",
        "Hoạt tải sàn & BC": "#F59E0B",
        "Tường xây trên dầm": "#EF4444",
        "Tường ngăn trên sàn": "#F97316",
        "Tải trọng đặc biệt": "#14B8A6",
        "BT bản thân dầm": "#EC4899",
        "BT bản thân cột": "#8B5CF6",
        "Sàn chính & Sân thượng": "#0284C7",
        "Cầu thang bộ": "#A855F7",
        "Ban công": "#D97706",
        "Dầm chính": "#DC2626",
        "Dầm dọc": "#2563EB",
        "Dầm phụ": "#CA8A04",
        "Cột góc": "#059669",
        "Cột biên": "#10B981",
        "Cột giữa": "#047857",
        "Giảm hoạt tải ψ_n (TCVN 2737)": "#64748B",
    }

    labels: List[str] = []
    colors: List[str] = []
    for n in ordered_nodes:
        val_n = max(in_sum[n], out_sum[n])
        labels.append(f"{n}<br>({val_n:,.1f} kN)")
        colors.append(node_colors_map.get(n, "#0F766E"))

    sources, targets, values, link_colors = [], [], [], []
    for (src, dst), val in flows.items():
        if val <= 0.05:
            continue
        sources.append(node_idx[src])
        targets.append(node_idx[dst])
        values.append(round(val, 2))
        link_colors.append("rgba(148, 163, 184, 0.34)" if dark_bg else "rgba(100, 116, 139, 0.28)")

    fig = go.Figure(
        data=[
            go.Sankey(
                arrangement="snap",
                node=dict(
                    pad=16,
                    thickness=20,
                    line=dict(color="#1E293B" if dark_bg else "#FFFFFF", width=1.0),
                    label=labels,
                    color=colors,
                    hovertemplate="<b>%{label}</b><br>Tổng tải: %{value:,.1f} kN<extra></extra>",
                ),
                link=dict(
                    source=sources,
                    target=targets,
                    value=values,
                    color=link_colors,
                    hovertemplate="%{source.label} → %{target.label}<br><b>%{value:,.1f} kN</b><extra></extra>",
                ),
            )
        ]
    )

    tot_kN = report.total_source_des_kN if is_des else report.total_source_std_kN
    title_str = f"Sơ đồ Dòng Truyền Tải trọng toàn công trình — {state_lbl} (Tổng = {tot_kN:,.1f} kN)"
    apply_high_contrast_theme(
        fig,
        title_str,
        height=height,
        dark_bg=dark_bg,
        uirevision=f"sankey-{load_state}-{int(dark_bg)}",
    )
    fig.update_layout(margin=dict(l=16, r=16, t=54, b=20))
    return fig


def plot_load_transfer_elevation(
    info: ProjectInfo,
    report,
    direction: str = "X",
    axis_index: int = 0,
    load_state: str = "design",
    dark_bg: bool = False,
    height: int = 600,
) -> go.Figure:
    """
    Vẽ Sơ đồ Truyền tải trọng trên Mặt đứng Khung 2D (Phương X hoặc Phương Y):
    - Thể hiện rõ luồng tải từ Mái → các Tầng → Dầm (q kN/m) → Cột (cộng dồn N tăng dần xuống chân)
      → Cổ móng / Đà kiềng / Giằng móng → Móng (N_móng & mũi tên phản lực nền/cọc).
    - Hỗ trợ đầy đủ ULS (TTGH1) / SLS (TTGH2), nền Đen CAD / Nền Trắng và hover thông số chi tiết.
    """
    from models.project_model import get_story_slab_level_name, make_column_axis_id

    if not info.stories:
        return go.Figure()

    is_des = load_state == "design"
    cut_dir = "Y" if str(direction).upper() == "Y" else "X"
    if cut_dir == "X":
        axis_idx = max(0, min(int(axis_index), len(info.grid.y_labels) - 1))
        axis_label = info.grid.y_labels[axis_idx]
        s_coords = list(info.grid.x_coords_m)
        s_labels = list(info.grid.x_labels)
        col_axes = [make_column_axis_id(xl, axis_label) for xl in s_labels]
        beam_prefix = f"BX-{axis_label}-"
    else:
        axis_idx = max(0, min(int(axis_index), len(info.grid.x_labels) - 1))
        axis_label = info.grid.x_labels[axis_idx]
        s_coords = list(info.grid.y_coords_m)
        s_labels = list(info.grid.y_labels)
        col_axes = [make_column_axis_id(axis_label, yl) for yl in s_labels]
        beam_prefix = f"BY-{axis_label}-"

    s_min, s_max = min(s_coords), max(s_coords)
    span_total = max(s_max - s_min, 3.5)
    n_st = len(info.stories)

    neck_h = max(0.0, float(getattr(info.soil, "foundation_neck_height_m", 0.0) or 0.0))
    z_levels = [0.0]
    for st_obj in info.stories:
        z_levels.append(round(z_levels[-1] + float(st_obj.height_m), 3))
    z_top_max = z_levels[-1]
    z_fnd_top = -neck_h
    is_pile = "cọc" in str(getattr(info.soil, "foundation_type", "")).lower()
    fnd_hm = 0.65 if is_pile else 0.48
    z_fnd_bot = z_fnd_top - fnd_hm
    z_lowest = z_fnd_bot - (1.05 if is_pile else 0.72)

    max_fc = max((float(getattr(s, "front_cantilever_m", 0.0) or 0.0) for s in info.stories), default=0.0) if cut_dir == "Y" else 0.0
    max_rc = max((float(getattr(s, "rear_cantilever_m", 0.0) or 0.0) for s in info.stories), default=0.0) if cut_dir == "Y" else 0.0

    # Bảng màu CAD tương phản cao
    if dark_bg:
        grid_c = "rgba(148, 163, 184, 0.28)"
        dim_c = "#94A3B8"
        beam_c = "#FACC15"
        beam_fill = "rgba(250, 204, 21, 0.18)"
        col_c = "#74C0FC"
        col_fill = "rgba(77, 171, 247, 0.16)"
        udl_c = "#38BDF8"
        flow_c = "#34D399"
        fnd_c = "#F8FAFC"
        fnd_fill = "rgba(248, 249, 250, 0.12)"
        react_c = "#FB7185"
        dk_c = "#FFA94D"
        gm_c = "#2DD4BF"
        lbl_bg = "rgba(11, 17, 32, 0.90)"
        txt_main = "#F1F5F9"
    else:
        grid_c = "#CBD5E1"
        dim_c = "#475569"
        beam_c = "#B45309"
        beam_fill = "rgba(217, 119, 6, 0.14)"
        col_c = "#1D4ED8"
        col_fill = "rgba(37, 99, 235, 0.10)"
        udl_c = "#0284C7"
        flow_c = "#059669"
        fnd_c = "#0F172A"
        fnd_fill = "rgba(15, 23, 42, 0.08)"
        react_c = "#DC2626"
        dk_c = "#D97706"
        gm_c = "#0D9488"
        lbl_bg = "rgba(255, 255, 255, 0.92)"
        txt_main = "#0F172A"

    fig = go.Figure()

    # Bản đồ tra cứu nhanh số liệu truyền tải
    beam_map: Dict[Tuple[int, int], Any] = {}
    for b_it in report.beam_items:
        if b_it.beam_id.startswith(beam_prefix):
            try:
                sp_i = int(b_it.beam_id.rsplit("-", 1)[-1])
                beam_map[(int(b_it.story_index), sp_i)] = b_it
            except ValueError:
                logger.debug("Bỏ qua mã dầm không có chỉ số nhịp hợp lệ khi vẽ mặt đứng truyền tải: %s", b_it.beam_id)

    col_map: Dict[Tuple[int, str], Any] = {
        (int(c.story_index), str(c.axis_id)): c for c in report.column_story_items
    }
    fnd_by_ax: Dict[str, Any] = {}
    for f_it in report.foundation_items:
        parts = [x.strip() for x in str(getattr(f_it, "axes_included", "")).replace(";", ",").split(",") if x.strip()]
        for p_ax in parts:
            fnd_by_ax[p_ax] = f_it

    # 1. Đường trục đứng + Bong bóng trục + Dim nhịp phía trên
    z_dim = z_top_max + 1.05
    z_bub = z_dim + 0.65
    gx: List[Optional[float]] = []
    gy: List[Optional[float]] = []
    for sv in s_coords:
        gx.extend([sv, sv, None])
        gy.extend([z_lowest + 0.15, z_bub - 0.25, None])
    fig.add_trace(
        go.Scatter(
            x=gx, y=gy, mode="lines",
            line=dict(color=grid_c, width=0.95, dash="dashdot"),
            showlegend=False, hoverinfo="skip",
        )
    )
    fig.add_trace(
        go.Scatter(
            x=s_coords,
            y=[z_bub] * len(s_coords),
            mode="markers+text",
            text=s_labels,
            textposition="middle center",
            textfont=dict(color="#E7F5FF" if dark_bg else "#0F172A", size=11, family="Consolas, monospace"),
            marker=dict(
                size=24,
                color="#141B24" if dark_bg else "#FFFFFF",
                line=dict(color="#74C0FC" if dark_bg else "#1D4ED8", width=1.5),
            ),
            showlegend=False, hoverinfo="skip",
        )
    )
    # Dim nhịp ngang phía trên
    tick = max(0.08, min(0.14, span_total * 0.014))
    dx_l: List[Optional[float]] = [s_min, s_max, None]
    dy_l: List[Optional[float]] = [z_dim, z_dim, None]
    for sv in s_coords:
        dx_l.extend([sv - tick, sv + tick, None])
        dy_l.extend([z_dim - tick, z_dim + tick, None])
    fig.add_trace(
        go.Scatter(
            x=dx_l, y=dy_l, mode="lines",
            line=dict(color=dim_c, width=1.0),
            showlegend=False, hoverinfo="skip",
        )
    )
    for i in range(len(s_coords) - 1):
        sp_mm = int(round((s_coords[i + 1] - s_coords[i]) * 1000))
        fig.add_annotation(
            x=0.5 * (s_coords[i] + s_coords[i + 1]),
            y=z_dim,
            yanchor="bottom",
            yshift=4,
            text=f"{sp_mm}",
            showarrow=False,
            font=dict(size=9.5, color=dim_c, family="Consolas, monospace"),
        )

    # Đường cao trình nền ±0.000
    x_l_ext = s_min - max_fc - max(1.15, span_total * 0.14)
    x_r_ext = s_max + max_rc + max(1.55, span_total * 0.18)
    fig.add_trace(
        go.Scatter(
            x=[x_l_ext, x_r_ext], y=[0.0, 0.0], mode="lines",
            line=dict(color="rgba(255,169,77,0.55)" if dark_bg else "rgba(217,119,6,0.55)", width=1.2, dash="longdash"),
            showlegend=False, hoverinfo="skip",
        )
    )

    # 2. Vẽ thân Cột + Cổ cột + Dầm tầng + Đà kiềng/Giằng móng (gộp batch)
    col_px: List[Optional[float]] = []
    col_py: List[Optional[float]] = []
    beam_px: List[Optional[float]] = []
    beam_py: List[Optional[float]] = []
    udl_x: List[Optional[float]] = []
    udl_y: List[Optional[float]] = []
    fnd_px: List[Optional[float]] = []
    fnd_py: List[Optional[float]] = []
    react_x: List[Optional[float]] = []
    react_y: List[Optional[float]] = []
    hover_x: List[float] = []
    hover_y: List[float] = []
    hover_t: List[str] = []

    all_w_vals = [
        (b.total_line_des_kN_m if is_des else b.total_line_std_kN_m)
        for b in beam_map.values()
    ]
    max_w = max(all_w_vals + [1.0])

    all_n_vals = [
        (c.cum_des_kN if is_des else c.cum_std_kN)
        for (_, ax), c in col_map.items()
        if ax in col_axes
    ]
    max_n = max(all_n_vals + [1.0])

    col_vis_hw = max(0.11, min(0.18, span_total * 0.017))
    ah_w = max(0.06, min(0.11, span_total * 0.011))
    ah_h = 0.14

    # 2a. Khung Dầm từng tầng + Khối mũi tên tải phân bố (Sàn + Tường + BT dầm → Dầm)
    for st_idx, st_obj in enumerate(info.stories):
        z_fl = z_levels[st_idx + 1]
        slab_lvl = get_story_slab_level_name(info.stories, st_idx)
        for sp_i in range(len(s_coords) - 1):
            b_it = beam_map.get((st_idx, sp_i))
            x0b, x1b = s_coords[sp_i], s_coords[sp_i + 1]
            bh_m = (float(b_it.h_mm) / 1000.0) if b_it else 0.35
            bh_vis = max(0.24, min(0.55, bh_m))
            beam_px.extend([x0b, x1b, x1b, x0b, x0b, None])
            beam_py.extend([z_fl - bh_vis, z_fl - bh_vis, z_fl, z_fl, z_fl - bh_vis, None])

            if b_it is not None:
                w_val = float(b_it.total_line_des_kN_m if is_des else b_it.total_line_std_kN_m)
                p_tot = float(b_it.total_des_kN if is_des else b_it.total_std_kN)
                if w_val > 0.05:
                    blk_h = min(0.78, max(0.28, (w_val / max_w) * 0.72))
                    xa = x0b + col_vis_hw + 0.08
                    xb = x1b - col_vis_hw - 0.08
                    if xb > xa + 0.25:
                        y_top_u = z_fl + blk_h
                        udl_x.extend([xa, xb, None, xa, xb, None])
                        udl_y.extend([y_top_u, y_top_u, None, z_fl + 0.02, z_fl + 0.02, None])
                        n_arr = max(4, min(7, int(round((xb - xa) / 0.75)) + 1))
                        for xf in np.linspace(xa, xb, n_arr):
                            xf = float(xf)
                            udl_x.extend([xf, xf, None, xf - ah_w * 0.7, xf, xf + ah_w * 0.7, None])
                            udl_y.extend([y_top_u, z_fl + 0.03, None, z_fl + 0.03 + min(ah_h * 0.7, blk_h * 0.4), z_fl + 0.03, z_fl + 0.03 + min(ah_h * 0.7, blk_h * 0.4), None])
                        fig.add_annotation(
                            x=0.5 * (xa + xb),
                            y=y_top_u,
                            yanchor="bottom",
                            yshift=2,
                            text=f"<b>{w_val:.1f} kN/m</b>",
                            showarrow=False,
                            bgcolor=lbl_bg,
                            borderpad=1.5,
                            font=dict(size=8.8, color=udl_c, family="Consolas, monospace"),
                        )
                g_s = b_it.g_slab_des_kN_m if is_des else b_it.g_slab_std_kN_m
                q_s = b_it.q_slab_des_kN_m if is_des else b_it.q_slab_std_kN_m
                g_w = b_it.g_wall_des_kN_m if is_des else b_it.g_wall_std_kN_m
                g_b = b_it.g_self_des_kN_m if is_des else b_it.g_self_std_kN_m
                hover_x.append(0.5 * (x0b + x1b))
                hover_y.append(z_fl - 0.5 * bh_vis)
                hover_t.append(
                    f"<b>➖ {b_it.full_id}</b> ({b_it.b_mm}×{b_it.h_mm} mm | {slab_lvl})<br>"
                    f"Tổng tải phân bố: <b>q = {w_val:.2f} kN/m</b> (P = {p_tot:.1f} kN)<br>"
                    f"• Từ sàn: g={g_s:.2f}, q={q_s:.2f} kN/m<br>"
                    f"• Tường xây: {g_w:.2f} | BT dầm: {g_b:.2f} kN/m"
                )

        # Ban công công xôn trên mặt đứng phương Y
        if cut_dir == "Y":
            fc_s = float(getattr(st_obj, "front_cantilever_m", 0.0) or 0.0)
            rc_s = float(getattr(st_obj, "rear_cantilever_m", 0.0) or 0.0)
            if fc_s > 0.05:
                beam_px.extend([s_min - fc_s, s_min, s_min, s_min - fc_s, s_min - fc_s, None])
                beam_py.extend([z_fl - 0.16, z_fl - 0.16, z_fl, z_fl, z_fl - 0.16, None])
                for xf in np.linspace(s_min - fc_s + 0.1, s_min - 0.15, 3):
                    xf = float(xf)
                    udl_x.extend([xf, xf, None, xf - ah_w * 0.6, xf, xf + ah_w * 0.6, None])
                    udl_y.extend([z_fl + 0.35, z_fl + 0.03, None, z_fl + 0.13, z_fl + 0.03, z_fl + 0.13, None])
            if rc_s > 0.05:
                beam_px.extend([s_max, s_max + rc_s, s_max + rc_s, s_max, s_max, None])
                beam_py.extend([z_fl - 0.16, z_fl - 0.16, z_fl, z_fl, z_fl - 0.16, None])
                for xf in np.linspace(s_max + 0.15, s_max + rc_s - 0.1, 3):
                    xf = float(xf)
                    udl_x.extend([xf, xf, None, xf - ah_w * 0.6, xf, xf + ah_w * 0.6, None])
                    udl_y.extend([z_fl + 0.35, z_fl + 0.03, None, z_fl + 0.13, z_fl + 0.03, z_fl + 0.13, None])

    # 2b. Đà kiềng (±0.000) & Giằng móng (-H_cổ)
    if neck_h > 0.05:
        fig.add_trace(
            go.Scatter(
                x=[s_min, s_max, None, s_min, s_max],
                y=[-0.16, -0.16, None, z_fnd_top - 0.16, z_fnd_top - 0.16],
                mode="lines",
                line=dict(color=dk_c, width=3.0, dash="dash"),
                name="Đà kiềng (±0.000) & Giằng móng",
                hoverinfo="skip",
            )
        )

    # 2c. Thân Cột & Mũi tên dòng lực dọc cộng dồn từ Mái xuống Chân cột
    flow_traces_by_bucket: Dict[int, Tuple[List[Optional[float]], List[Optional[float]]]] = {
        1: ([], []), 2: ([], []), 3: ([], [])
    }
    for col_i, (sv, ax_id) in enumerate(zip(s_coords, col_axes)):
        # Cổ cột
        if neck_h > 0.05:
            col_px.extend([sv - col_vis_hw, sv + col_vis_hw, sv + col_vis_hw, sv - col_vis_hw, sv - col_vis_hw, None])
            col_py.extend([z_fnd_top, z_fnd_top, 0.0, 0.0, z_fnd_top, None])

        for st_idx in range(n_st):
            z0 = z_levels[st_idx]
            z1 = z_levels[st_idx + 1]
            col_px.extend([sv - col_vis_hw, sv + col_vis_hw, sv + col_vis_hw, sv - col_vis_hw, sv - col_vis_hw, None])
            col_py.extend([z0, z0, z1, z1, z0, None])

            c_it = col_map.get((st_idx, ax_id))
            if c_it is not None:
                n_cum = float(c_it.cum_des_kN if is_des else c_it.cum_std_kN)
                n_del = float(c_it.delta_des_kN if is_des else c_it.delta_std_kN)
                ratio = n_cum / max_n
                bucket = 3 if ratio >= 0.67 else (2 if ratio >= 0.34 else 1)
                fx_b, fy_b = flow_traces_by_bucket[bucket]
                y_arr_top = z1 - 0.42
                y_arr_bot = z0 + 0.22
                if y_arr_top > y_arr_bot + 0.35:
                    fx_b.extend([sv, sv, None, sv - ah_w, sv, sv + ah_w, None])
                    fy_b.extend([y_arr_top, y_arr_bot, None, y_arr_bot + ah_h, y_arr_bot, y_arr_bot + ah_h, None])

                # Nhãn lực dọc cộng dồn gọn bên cạnh thân cột
                side_sgn = -1 if (col_i == 0 and len(s_coords) > 1) else 1
                fig.add_annotation(
                    x=sv + side_sgn * (col_vis_hw + 0.06),
                    y=0.5 * (z0 + z1),
                    xanchor="right" if side_sgn < 0 else "left",
                    yanchor="middle",
                    text=f"<b>{n_cum:,.0f}</b> kN",
                    showarrow=False,
                    bgcolor=lbl_bg,
                    bordercolor=flow_c,
                    borderwidth=0.7,
                    borderpad=1.8,
                    font=dict(size=8.6, color=flow_c, family="Consolas, monospace"),
                )
                hover_x.append(sv)
                hover_y.append(0.5 * (z0 + z1))
                hover_t.append(
                    f"<b>🏛️ {c_it.col_full_id}</b> ({c_it.b_mm}×{c_it.h_mm} mm • {c_it.position_type})<br>"
                    f"Lực dọc cộng dồn: <b>N = {n_cum:,.1f} kN</b><br>"
                    f"Nhận thêm tầng này: <b>ΔN = {n_del:,.1f} kN</b> (ψ_n = {c_it.psi_n})<br>"
                    f"• Từ dầm TT: {(c_it.from_beams_dead_des_kN if is_des else c_it.from_beams_dead_std_kN):.1f} kN | "
                    f"HT: {(c_it.from_beams_live_des_kN if is_des else c_it.from_beams_live_std_kN):.1f} kN<br>"
                    f"• BT bản thân cột: {(c_it.col_self_des_kN if is_des else c_it.col_self_std_kN):.1f} kN"
                )

        # 2d. Móng / Đài cọc & Mũi tên phản lực nền/cọc
        fw_vis = min(1.35, max(0.85, (min(np.diff(s_coords)) if len(s_coords) > 1 else 4.0) * 0.34))
        if is_pile:
            fnd_px.extend([sv - fw_vis / 2.0, sv + fw_vis / 2.0, sv + fw_vis / 2.0, sv - fw_vis / 2.0, sv - fw_vis / 2.0, None])
            fnd_py.extend([z_fnd_bot, z_fnd_bot, z_fnd_top, z_fnd_top, z_fnd_bot, None])
            for p_off in (-fw_vis * 0.28, fw_vis * 0.28):
                pw = 0.14
                fnd_px.extend([sv + p_off - pw / 2.0, sv + p_off + pw / 2.0, sv + p_off + pw / 2.0, sv + p_off - pw / 2.0, sv + p_off - pw / 2.0, None])
                fnd_py.extend([z_fnd_bot - 0.55, z_fnd_bot - 0.55, z_fnd_bot, z_fnd_bot, z_fnd_bot - 0.55, None])
                react_x.extend([sv + p_off, sv + p_off, None, sv + p_off - ah_w * 0.7, sv + p_off, sv + p_off + ah_w * 0.7, None])
                react_y.extend([z_fnd_bot - 0.90, z_fnd_bot - 0.57, None, z_fnd_bot - 0.67, z_fnd_bot - 0.57, z_fnd_bot - 0.67, None])
        else:
            h_step = fnd_hm * 0.45
            fnd_px.extend([
                sv - fw_vis / 2.0, sv + fw_vis / 2.0, sv + fw_vis / 2.0,
                sv + col_vis_hw + 0.05, sv - col_vis_hw - 0.05,
                sv - fw_vis / 2.0, sv - fw_vis / 2.0, None,
            ])
            fnd_py.extend([
                z_fnd_bot, z_fnd_bot, z_fnd_bot + h_step,
                z_fnd_top, z_fnd_top,
                z_fnd_bot + h_step, z_fnd_bot, None,
            ])
            for rx_off in (-fw_vis * 0.30, 0.0, fw_vis * 0.30):
                rxp = sv + rx_off
                react_x.extend([rxp, rxp, None, rxp - ah_w * 0.65, rxp, rxp + ah_w * 0.65, None])
                react_y.extend([z_fnd_bot - 0.42, z_fnd_bot - 0.04, None, z_fnd_bot - 0.14, z_fnd_bot - 0.04, z_fnd_bot - 0.14, None])

        f_it = fnd_by_ax.get(ax_id)
        c_t1 = col_map.get((0, ax_id))
        if f_it is not None:
            n_fnd = float(f_it.N_design_total_kN if is_des else f_it.N_std_total_kN)
            f_tag = f_it.foundation_id
            f_hover = (
                f"<b>⚓ Móng {f_tag}</b> (Trục {ax_id} • {f_it.foundation_type})<br>"
                f"Tổng tải xuống móng: <b>N = {n_fnd:,.1f} kN</b> ({f_it.share_pct:.1f}% toàn nhà)<br>"
                f"• Tĩnh tải tc: {f_it.N_dead_std_kN:,.1f} kN | Hoạt tải tc: {f_it.N_live_std_kN:,.1f} kN"
            )
        elif c_t1 is not None:
            n_fnd = float(c_t1.cum_des_kN if is_des else c_t1.cum_std_kN)
            f_tag = f"M-{ax_id}"
            f_hover = f"<b>⚓ Móng {f_tag}</b> (Trục {ax_id})<br>N chân cột T1 = <b>{n_fnd:,.1f} kN</b>"
        else:
            n_fnd = 0.0
            f_tag = f"M-{ax_id}"
            f_hover = f"Móng {f_tag}"

        hover_x.append(sv)
        hover_y.append(0.5 * (z_fnd_top + z_fnd_bot))
        hover_t.append(f_hover)
        fig.add_annotation(
            x=sv,
            y=z_lowest + 0.02,
            yanchor="top",
            text=f"<b>{f_tag}</b><br>{n_fnd:,.0f} kN",
            showarrow=False,
            bgcolor=lbl_bg,
            bordercolor=react_c,
            borderwidth=0.9,
            borderpad=2.5,
            font=dict(size=8.6, color=react_c, family="Consolas, monospace"),
        )

    # Thêm các trace hình học gộp
    if col_px:
        fig.add_trace(go.Scatter(x=col_px, y=col_py, mode="lines", fill="toself", fillcolor=col_fill, line=dict(color=col_c, width=1.4), name="Hệ Cột & Cổ móng", hoverinfo="skip"))
    if beam_px:
        fig.add_trace(go.Scatter(x=beam_px, y=beam_py, mode="lines", fill="toself", fillcolor=beam_fill, line=dict(color=beam_c, width=1.5), name="Hệ Dầm sàn", hoverinfo="skip"))
    if udl_x:
        fig.add_trace(go.Scatter(x=udl_x, y=udl_y, mode="lines", line=dict(color=udl_c, width=1.3), name="Tải truyền xuống Dầm (kN/m)", hoverinfo="skip"))
    flow_widths = {1: 2.0, 2: 3.3, 3: 4.8}
    flow_leg_done = False
    for bkt in (1, 2, 3):
        fx_b, fy_b = flow_traces_by_bucket[bkt]
        if fx_b:
            fig.add_trace(
                go.Scatter(
                    x=fx_b, y=fy_b, mode="lines",
                    line=dict(color=flow_c, width=flow_widths[bkt]),
                    name="Dòng lực dọc cộng dồn trong Cột (kN)",
                    showlegend=not flow_leg_done,
                    legendgroup="col_flow",
                    hoverinfo="skip",
                )
            )
            flow_leg_done = True
    if fnd_px:
        fig.add_trace(go.Scatter(x=fnd_px, y=fnd_py, mode="lines", fill="toself", fillcolor=fnd_fill, line=dict(color=fnd_c, width=1.8), name="Móng / Đài cọc", hoverinfo="skip"))
    if react_x:
        fig.add_trace(go.Scatter(x=react_x, y=react_y, mode="lines", line=dict(color=react_c, width=1.5), name="Phản lực Nền đất / Cọc", hoverinfo="skip"))
    if hover_x:
        fig.add_trace(
            go.Scatter(
                x=hover_x, y=hover_y, mode="markers",
                marker=dict(size=18, color="rgba(0,0,0,0)"),
                text=hover_t,
                hovertemplate="%{text}<extra></extra>",
                hoverinfo="text",
                showlegend=False,
            )
        )

    # 3. Mốc cao độ tầng bên phải
    x_el_lbl = s_max + max_rc + max(0.55, span_total * 0.065)
    elev_marks = [(0.0, "±0.000 (Tầng 1)")]
    if neck_h > 0.05:
        elev_marks.append((z_fnd_top, f"{z_fnd_top:+.2f} (Đỉnh móng)"))
    for idx_s, st_obj in enumerate(info.stories):
        elev_marks.append((z_levels[idx_s + 1], f"+{z_levels[idx_s + 1]:.2f} ({get_story_slab_level_name(info.stories, idx_s)})"))
    for zv, ztxt in elev_marks:
        fig.add_annotation(
            x=x_el_lbl,
            y=zv,
            xanchor="left",
            yanchor="middle",
            text=f"▸ {ztxt}",
            showarrow=False,
            font=dict(size=8.8, color=dim_c, family="Consolas, monospace"),
        )

    st_tag_lbl = "TTGH1 - ULS" if is_des else "TTGH2 - SLS"
    dir_txt = f"Khung ngang X — Trục {axis_label}" if cut_dir == "X" else f"Khung dọc Y — Trục {axis_label}"
    title_str = f"Mặt đứng Truyền tải 2D — {dir_txt} ({st_tag_lbl})"
    apply_high_contrast_theme(
        fig,
        title_str,
        height=height,
        dark_bg=dark_bg,
        uirevision=f"lt-elev-{cut_dir}-{axis_label}-{load_state}-{int(dark_bg)}",
    )
    fig.update_layout(
        title=dict(text=title_str, x=0.015, xanchor="left", y=0.97, font=dict(size=13.5)),
        margin=dict(l=12, r=12, t=54, b=16),
        hovermode="closest",
        hoverdistance=32,
        legend=dict(orientation="h", yanchor="top", y=-0.04, xanchor="center", x=0.5, font=dict(size=10.5)),
    )
    fig.update_xaxes(range=[x_l_ext - 0.2, x_r_ext + max(1.1, span_total * 0.14)], visible=False, scaleanchor="y", scaleratio=1)
    fig.update_yaxes(range=[z_lowest - 0.85, z_bub + 0.55], visible=False)
    return fig


def plot_load_transfer_theory_diagrams(dark_bg: bool = True) -> Tuple[go.Figure, go.Figure]:
    """
    Sinh 2 sơ đồ kỹ thuật minh họa trực quan cho phần Thuyết minh Quy trình Truyền tải trọng:
    1) fig_slab_rules: Quy tắc phân vùng Sàn 1 phương, Sàn 2 phương (45° tam giác–hình thang) & Công xôn.
    2) fig_4level_flow: Sơ đồ khối dòng truyền tải 4 cấp (Sàn → Dầm → Cột → Móng) & Diện truyền về Cột.
    """
    bg = "#0B1120" if dark_bg else "#FFFFFF"
    ink = "#E2E8F0" if dark_bg else "#0F172A"
    muted = "#94A3B8" if dark_bg else "#475569"
    beam_c = "#FACC15" if dark_bg else "#1E3A8A"
    arr_c = "#38BDF8" if dark_bg else "#0284C7"
    tri_fill = "rgba(56, 189, 248, 0.16)" if dark_bg else "rgba(2, 132, 199, 0.12)"
    trap_fill = "rgba(52, 211, 153, 0.16)" if dark_bg else "rgba(5, 150, 105, 0.12)"
    cant_fill = "rgba(251, 146, 60, 0.18)" if dark_bg else "rgba(234, 88, 12, 0.14)"

    def _add_arrow(fig_t: go.Figure, x0: float, y0: float, x1: float, y1: float, col: str = arr_c) -> None:
        fig_t.add_annotation(
            x=x1, y=y1, ax=x0, ay=y0,
            xref="x", yref="y", axref="x", ayref="y",
            showarrow=True, arrowhead=3, arrowsize=1.0, arrowwidth=1.8, arrowcolor=col,
        )

    # =========================================================================
    # HÌNH 1: QUY TẮC CHIA Ô SÀN (1 PHƯƠNG | 2 PHƯƠNG 45° | CÔNG XÔN)
    # =========================================================================
    fig1 = go.Figure()

    # Panel A: Bản 1 phương (x: 0.4..4.8, y: 1.4..3.4 -> r = 4.4/2.0 = 2.2 > 2)
    fig1.add_shape(type="rect", x0=0.4, y0=1.4, x1=4.8, y1=3.4, fillcolor=tri_fill, line=dict(color=beam_c, width=2.6))
    fig1.add_shape(type="line", x0=0.4, y0=2.4, x1=4.8, y1=2.4, line=dict(color=ink, width=1.4, dash="dash"))
    for xa in (1.5, 2.6, 3.7):
        _add_arrow(fig1, xa, 2.35, xa, 1.52)
        _add_arrow(fig1, xa, 2.45, xa, 3.28)
    fig1.add_annotation(x=2.6, y=3.95, text="<b>1. SÀN 1 PHƯƠNG (l₂ / l₁ &gt; 2.0)</b>", showarrow=False, font=dict(size=11.5, color=beam_c))
    fig1.add_annotation(x=2.6, y=0.72, text="Truyền 50%–50% về 2 dầm cạnh dài<br><b>q = p · l₁ / 2</b> (phân bố đều)", showarrow=False, font=dict(size=10, color=ink))
    fig1.add_annotation(x=0.12, y=2.4, text="l₁", showarrow=False, font=dict(size=10, color=muted))
    fig1.add_annotation(x=2.6, y=1.18, text="l₂ &gt; 2·l₁", showarrow=False, font=dict(size=9.5, color=muted))

    # Panel B: Bản 2 phương 45° (x: 6.2..10.6, y: 1.1..3.7 -> l2=4.4, l1=2.6, r=1.69 <= 2)
    # 2 tam giác (trái, phải) & 2 hình thang (dưới, trên)
    fig1.add_trace(go.Scatter(x=[6.2, 7.5, 6.2, 6.2], y=[1.1, 2.4, 3.7, 1.1], mode="lines", fill="toself", fillcolor=tri_fill, line=dict(color=ink, width=1.3), hoverinfo="skip", showlegend=False))
    fig1.add_trace(go.Scatter(x=[10.6, 9.3, 10.6, 10.6], y=[1.1, 2.4, 3.7, 1.1], mode="lines", fill="toself", fillcolor=tri_fill, line=dict(color=ink, width=1.3), hoverinfo="skip", showlegend=False))
    fig1.add_trace(go.Scatter(x=[6.2, 10.6, 9.3, 7.5, 6.2], y=[1.1, 1.1, 2.4, 2.4, 1.1], mode="lines", fill="toself", fillcolor=trap_fill, line=dict(color=ink, width=1.3), hoverinfo="skip", showlegend=False))
    fig1.add_trace(go.Scatter(x=[6.2, 10.6, 9.3, 7.5, 6.2], y=[3.7, 3.7, 2.4, 2.4, 3.7], mode="lines", fill="toself", fillcolor=trap_fill, line=dict(color=ink, width=1.3), hoverinfo="skip", showlegend=False))
    fig1.add_shape(type="rect", x0=6.2, y0=1.1, x1=10.6, y1=3.7, fillcolor="rgba(0,0,0,0)", line=dict(color=beam_c, width=2.6))
    _add_arrow(fig1, 8.4, 2.25, 8.4, 1.22, "#34D399" if dark_bg else "#059669")
    _add_arrow(fig1, 8.4, 2.55, 8.4, 3.58, "#34D399" if dark_bg else "#059669")
    _add_arrow(fig1, 7.25, 2.4, 6.32, 2.4, arr_c)
    _add_arrow(fig1, 9.55, 2.4, 10.48, 2.4, arr_c)
    fig1.add_annotation(x=6.78, y=1.34, text="45°", showarrow=False, font=dict(size=9.2, color=ink))
    fig1.add_annotation(x=8.4, y=3.95, text="<b>2. SÀN 2 PHƯƠNG 45° (l₂ / l₁ ≤ 2.0)</b>", showarrow=False, font=dict(size=11.5, color=beam_c))
    fig1.add_annotation(x=8.4, y=0.66, text="Cạnh ngắn: <b>Tam giác</b> (A = l₁²/4)<br>Cạnh dài: <b>Hình thang</b> (A = l₁(2l₂−l₁)/4)", showarrow=False, font=dict(size=10, color=ink))

    # Panel C: Ban công công xôn (x: 12.0..15.8, y: 1.4..3.4, dầm đỡ tại y=1.4)
    fig1.add_shape(type="rect", x0=12.0, y0=1.4, x1=15.8, y1=3.4, fillcolor=cant_fill, line=dict(color="#FB923C", width=1.6, dash="dash"))
    fig1.add_shape(type="line", x0=12.0, y0=1.4, x1=15.8, y1=1.4, line=dict(color=beam_c, width=4.0))
    for xa in (12.8, 13.9, 15.0):
        _add_arrow(fig1, xa, 3.22, xa, 1.52, "#FB923C")
    fig1.add_annotation(x=13.9, y=3.95, text="<b>3. BAN CÔNG CÔNG XÔN (1 CẠNH ĐỠ)</b>", showarrow=False, font=dict(size=11.5, color="#FB923C"))
    fig1.add_annotation(x=13.9, y=0.72, text="100% tải dồn về dầm biên đỡ<br><b>q = p · L_bc</b> | M_xoắn = p · L_bc² / 2", showarrow=False, font=dict(size=10, color=ink))
    fig1.add_annotation(x=11.7, y=2.4, text="L_bc", showarrow=False, font=dict(size=9.5, color=muted))

    fig1.update_layout(
        paper_bgcolor=bg, plot_bgcolor=bg, height=285,
        margin=dict(l=8, r=8, t=34, b=8),
        title=dict(text="Sơ đồ 1 — Nguyên lý phân vùng truyền tải Sàn → Dầm (TCVN 5574:2018)", x=0.015, font=dict(size=12.5, color=ink)),
        xaxis=dict(range=[-0.2, 16.3], visible=False),
        yaxis=dict(range=[0.1, 4.4], visible=False, scaleanchor="x", scaleratio=1),
    )

    # =========================================================================
    # HÌNH 2: CHUỖI TRUYỀN TẢI 4 CẤP & DIỆN TRUYỀN VỀ CỘT
    # =========================================================================
    fig2 = go.Figure()

    # Bên trái: Chuỗi 4 cấp từ trên xuống
    boxes = [
        (0.4, 4.55, 8.6, 5.35, "rgba(59,130,246,0.18)", "#3B82F6", "<b>CẤP 0 — NGUỒN TẢI:</b> BT sàn + Hoàn thiện + Hoạt tải + Tường + Tải ĐB"),
        (0.4, 3.45, 8.6, 4.20, "rgba(14,165,233,0.18)", "#0EA5E9", "<b>CẤP 1 — Ô SÀN / CẦU THANG / BC:</b> Phân vùng 1P / 2P 45° / Công xôn"),
        (0.4, 2.35, 8.6, 3.10, "rgba(250,204,21,0.18)", "#EAB308", "<b>CẤP 2 — HỆ DẦM (DC, DD, DP):</b> Nhận tải sàn + Tường xây + BT bản thân"),
        (0.4, 1.25, 8.6, 2.00, "rgba(16,185,129,0.18)", "#10B981", "<b>CẤP 3 — HỆ CỘT TỪNG TẦNG:</b> Cộng dồn từ Mái → T1 (áp hệ số giảm ψ_n)"),
        (0.4, 0.15, 8.6, 0.90, "rgba(244,63,94,0.18)", "#F43F5E", "<b>CẤP 4 — NỀN MÓNG:</b> Chân cột T1 + Cổ móng + ĐK/GM + Sàn T1 → Móng"),
    ]
    for x0, y0, x1, y1, fcol, lcol, txt in boxes:
        fig2.add_shape(type="rect", x0=x0, y0=y0, x1=x1, y1=y1, fillcolor=fcol, line=dict(color=lcol, width=1.6))
        fig2.add_annotation(x=0.5 * (x0 + x1), y=0.5 * (y0 + y1), text=txt, showarrow=False, font=dict(size=9.5, color=ink))
    for y_top_a in (4.55, 3.45, 2.35, 1.25):
        _add_arrow(fig2, 4.5, y_top_a - 0.02, 4.5, y_top_a - 0.33, ink)
    fig2.add_annotation(x=4.5, y=5.72, text="<b>A. CHUỖI TRUYỀN TẢI ĐỨNG 4 CẤP (BẢO TOÀN 100%)</b>", showarrow=False, font=dict(size=11, color=beam_c))

    # Bên phải: Diện truyền tải về Cột (Góc / Biên / Giữa) trên lưới 2x2
    ox, oy = 10.2, 0.75
    gx_t = [ox, ox + 2.6, ox + 5.2]
    gy_t = [oy, oy + 2.1, oy + 4.2]
    # Vùng cột góc (vàng), cột biên (xanh), cột giữa (đỏ)
    trib_rects = [
        (ox, oy, ox + 1.3, oy + 1.05, "rgba(245,158,11,0.22)", "#F59E0B", "Góc"),
        (ox + 1.3, oy, ox + 3.9, oy + 1.05, "rgba(16,185,129,0.22)", "#10B981", "Biên"),
        (ox + 3.9, oy, ox + 5.2, oy + 1.05, "rgba(245,158,11,0.22)", "#F59E0B", "Góc"),
        (ox, oy + 1.05, ox + 1.3, oy + 3.15, "rgba(16,185,129,0.22)", "#10B981", "Biên"),
        (ox + 1.3, oy + 1.05, ox + 3.9, oy + 3.15, "rgba(239,68,68,0.26)", "#EF4444", "Cột Giữa"),
        (ox + 3.9, oy + 1.05, ox + 5.2, oy + 3.15, "rgba(16,185,129,0.22)", "#10B981", "Biên"),
        (ox, oy + 3.15, ox + 1.3, oy + 4.2, "rgba(245,158,11,0.22)", "#F59E0B", "Góc"),
        (ox + 1.3, oy + 3.15, ox + 3.9, oy + 4.2, "rgba(16,185,129,0.22)", "#10B981", "Biên"),
        (ox + 3.9, oy + 3.15, ox + 5.2, oy + 4.2, "rgba(245,158,11,0.22)", "#F59E0B", "Góc"),
    ]
    for rx0, ry0, rx1, ry1, fc_r, lc_r, rlbl in trib_rects:
        fig2.add_shape(type="rect", x0=rx0, y0=ry0, x1=rx1, y1=ry1, fillcolor=fc_r, line=dict(color=lc_r, width=1.1, dash="dot"))
        fig2.add_annotation(x=0.5 * (rx0 + rx1), y=0.5 * (ry0 + ry1), text=f"<b>{rlbl}</b>", showarrow=False, font=dict(size=9.0, color=ink))
    # Lưới dầm & nút cột
    for xv in gx_t:
        fig2.add_shape(type="line", x0=xv, y0=oy, x1=xv, y1=oy + 4.2, line=dict(color=ink, width=1.2))
    for yv in gy_t:
        fig2.add_shape(type="line", x0=ox, y0=yv, x1=ox + 5.2, y1=yv, line=dict(color=ink, width=1.2))
    cx_pts = [x for x in gx_t for _ in gy_t]
    cy_pts = [y for _ in gx_t for y in gy_t]
    fig2.add_trace(go.Scatter(x=cx_pts, y=cy_pts, mode="markers", marker=dict(symbol="square", size=9, color=beam_c, line=dict(color=ink, width=1)), showlegend=False, hoverinfo="skip"))
    fig2.add_annotation(x=ox + 2.6, y=5.72, text="<b>B. DIỆN TRUYỀN TẢI VỀ CỘT</b>", showarrow=False, font=dict(size=11, color=beam_c))
    fig2.add_annotation(x=ox + 2.6, y=0.30, text="A_truyền = (L_x1+L_x2)/2 × (L_y1+L_y2)/2", showarrow=False, font=dict(size=9.5, color=muted))

    fig2.update_layout(
        paper_bgcolor=bg, plot_bgcolor=bg, height=320,
        margin=dict(l=8, r=8, t=34, b=8),
        title=dict(text="Sơ đồ 2 — Quy trình truyền tải 4 cấp & Phân vùng diện truyền về Cột", x=0.015, font=dict(size=12.5, color=ink)),
        xaxis=dict(range=[0.0, 16.0], visible=False),
        yaxis=dict(range=[0.0, 6.1], visible=False),
    )

    return fig1, fig2

