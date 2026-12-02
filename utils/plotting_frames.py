"""Vẽ sơ đồ khung phẳng 2D, sơ đồ tải trọng khung và biểu đồ bao nội lực (M, Q, N)."""

from typing import List
import numpy as np
import plotly.graph_objects as go
from plotly.subplots import make_subplots
from core.analysis.frame_solver import FrameMember, FrameNode, FrameSolution
from models.project_model import ProjectInfo

from utils.plotting_common import apply_high_contrast_theme


def plot_frame_diagram(
    nodes: List[FrameNode],
    members: List[FrameMember],
    solution: FrameSolution,
    diagram_type: str = "M",
) -> go.Figure:
    """Vẽ biểu đồ nội lực khung phẳng 2D (M, Q, N) với độ tương phản cao."""
    node_map = {n.id: n for n in nodes}
    fig = go.Figure()

    max_x = max(n.x_m for n in nodes)
    min_y = min((n.y_m for n in nodes), default=0.0)
    max_y = max(n.y_m for n in nodes)
    ref_dim = max(max_x, max_y - min_y, 1.0)

    all_vals = []
    for m in members:
        mf = solution.member_forces[m.id]
        pts = mf.M_pts if diagram_type == "M" else (mf.V_pts if diagram_type == "V" else mf.N_pts)
        all_vals.extend(abs(v) for v in pts)
    max_val = max(all_vals) if all_vals and max(all_vals) > 1e-6 else 1.0
    scale = (0.14 * ref_dim) / max_val

    color_map = {
        "M": ("rgba(220, 38, 38, 0.22)", "#B91C1C", "Mô men uốn M (kN·m)"),
        "V": ("rgba(37, 99, 235, 0.22)", "#1D4ED8", "Lực cắt Q (kN)"),
        "N": ("rgba(22, 163, 74, 0.22)", "#15803D", "Lực dọc N (kN)"),
    }
    fill_rgba, line_hex, title_text = color_map[diagram_type]

    for m in members:
        ni, nj = node_map[m.node_i], node_map[m.node_j]
        fig.add_trace(
            go.Scatter(
                x=[ni.x_m, nj.x_m],
                y=[ni.y_m, nj.y_m],
                mode="lines",
                line=dict(color="#0F172A", width=3),
                showlegend=False,
                hovertext=f"{m.id} ({m.b_mm}×{m.h_mm})",
                hoverinfo="text",
            )
        )

        mf = solution.member_forces[m.id]
        dx = nj.x_m - ni.x_m
        dy = nj.y_m - ni.y_m
        L = float(np.hypot(dx, dy))
        c, s = dx / L, dy / L
        sign_dir = -1.0 if diagram_type == "M" else 1.0
        nx_dir, ny_dir = -s * sign_dir, c * sign_dir

        vals = mf.M_pts if diagram_type == "M" else (mf.V_pts if diagram_type == "V" else mf.N_pts)
        xs = mf.x_pts

        base_x = [ni.x_m + c * x for x in xs]
        base_y = [ni.y_m + s * x for x in xs]
        diag_x = [bx + nx_dir * v * scale for bx, v in zip(base_x, vals)]
        diag_y = [by + ny_dir * v * scale for by, v in zip(base_y, vals)]

        poly_x = base_x + diag_x[::-1] + [base_x[0]]
        poly_y = base_y + diag_y[::-1] + [base_y[0]]

        fig.add_trace(
            go.Scatter(
                x=poly_x,
                y=poly_y,
                fill="toself",
                fillcolor=fill_rgba,
                line=dict(color=line_hex, width=1.8),
                mode="lines",
                showlegend=False,
                hoverinfo="skip",
            )
        )

        idx_ext = int(np.argmax([abs(v) for v in vals]))
        if abs(vals[idx_ext]) > 0.5:
            fig.add_annotation(
                x=diag_x[idx_ext],
                y=diag_y[idx_ext],
                text=f"<b>{vals[idx_ext]:.1f}</b>",
                showarrow=False,
                font=dict(size=10, color=line_hex),
                bgcolor="rgba(255,255,255,0.92)",
                bordercolor=line_hex,
                borderwidth=0.8,
            )

    base_nodes = [n for n in nodes if any(n.restraints)]
    fig.add_trace(
        go.Scatter(
            x=[n.x_m for n in base_nodes],
            y=[n.y_m for n in base_nodes],
            mode="markers",
            marker=dict(symbol="triangle-up", size=14, color="#0F172A"),
            name="Ngàm chân cột",
        )
    )

    pad = ref_dim * 0.20
    apply_high_contrast_theme(fig, f"Biểu đồ {title_text} — Tổ hợp {solution.combo_code}", height=540)
    fig.update_xaxes(range=[-pad, max_x + pad], title="Phương ngang (m)", scaleanchor="y", scaleratio=1)
    if min_y < -1e-3:
        fig.add_hline(y=0.0, line_dash="dot", line_color="#94a3b8", line_width=1.1, annotation_text="Cốt ±0.00 (Đà kiềng)", annotation_position="top right")
    fig.update_yaxes(range=[min_y - pad * 0.65, max_y + pad * 0.7], title="Cao độ (m)")
    return fig


def plot_frame_geometry_preview(
    info: ProjectInfo,
    direction: str,
    axis_index: int,
    beam_b_mm: int,
    beam_h_mm: int,
    col_b_mm: int,
    col_h_mm: int,
    height: int = 440,
) -> go.Figure:
    """Vẽ sơ đồ đứng khung phẳng 2D đồng bộ 100% hình học tính FEM (Cổ móng, Giằng móng, Đà kiềng, Cột giật cấp, Dầm thực tế & Ban công)."""
    from models.project_model import make_column_axis_id
    from ui.components.p2_ground_loads import _nearest_grid_axis_id, resolve_substructure_for_project

    dir_u = direction.upper()
    if dir_u == "X":
        spans = info.grid.x_spans_m
        col_labels = info.grid.x_labels
        perp_labels = info.grid.y_labels
    else:
        spans = info.grid.y_spans_m
        col_labels = info.grid.y_labels
        perp_labels = info.grid.x_labels

    ax_lbl = perp_labels[max(0, min(axis_index, len(perp_labels) - 1))]

    def _axis_id_at(c_idx: int) -> str:
        if dir_u == "X":
            return make_column_axis_id(col_labels[c_idx], ax_lbl)
        return make_column_axis_id(ax_lbl, col_labels[c_idx])

    x_coords = [0.0]
    for s in spans:
        x_coords.append(round(x_coords[-1] + float(s), 3))
    y_coords = [0.0]
    for st in info.stories:
        y_coords.append(round(y_coords[-1] + float(st.height_m), 3))

    _sub_role_pf = info.get_sub_column_role_labels() if hasattr(info, "get_sub_column_role_labels") else {"is_basement": False, "col_label": "Cổ móng", "code_prefix": "CM", "height_sym": "H_cổ", "height_m": 0.0}
    resolved_sub = resolve_substructure_for_project(info)
    neck_h_m = float(_sub_role_pf["height_m"]) if _sub_role_pf.get("is_basement") else max(0.0, float(resolved_sub.neck_column_height_m))
    has_neck = neck_h_m > 1e-4
    y_base = round(-neck_h_m, 3) if has_neck else 0.0

    # Tra cứu từng đoạn Đà kiềng & Giằng móng nằm trên khung trục đang xét
    plinth_by_edge = {}
    for pb in resolved_sub.active_plinth_beams:
        e1 = _nearest_grid_axis_id(info, pb.x1_m, pb.y1_m)
        e2 = _nearest_grid_axis_id(info, pb.x2_m, pb.y2_m)
        plinth_by_edge[tuple(sorted((e1, e2)))] = pb

    tie_by_edge = {}
    for tb in resolved_sub.active_tie_beams:
        e1 = _nearest_grid_axis_id(info, tb.x1_m, tb.y1_m)
        e2 = _nearest_grid_axis_id(info, tb.x2_m, tb.y2_m)
        tie_by_edge[tuple(sorted((e1, e2)))] = tb

    max_x, max_y = x_coords[-1], y_coords[-1]
    front_c_max = max((float(st.front_cantilever_m) for st in info.stories), default=0.0) if dir_u == "Y" else 0.0
    rear_c_max = max((float(st.rear_cantilever_m) for st in info.stories), default=0.0) if dir_u == "Y" else 0.0

    # Lề 2 bên đủ rộng để nhãn cao độ bên trái & nhãn chiều cao tầng bên phải không chạm cột
    side_base = max(max_x * 0.36, 1.85)
    pad_x_l = side_base + front_c_max
    pad_x_r = side_base + rear_c_max
    lbl_gap_x = max(max_x * 0.04, 0.16)
    span_h = max(max_y - y_base, 3.0)
    pad_y_top = span_h * 0.16
    pad_y_bot = span_h * 0.24

    fig = go.Figure()

    # Đường mốc cốt nền ±0.00 khi có cổ móng
    if has_neck:
        fig.add_shape(
            type="line",
            x0=-lbl_gap_x * 0.8,
            y0=0.0,
            x1=max_x + lbl_gap_x * 0.8,
            y1=0.0,
            line=dict(color="#94A3B8", width=1.1, dash="dot"),
        )
        fig.add_annotation(
            x=-lbl_gap_x,
            y=0.0,
            xanchor="right",
            yshift=6,
            text="<b>±0.00m</b>",
            showarrow=False,
            bgcolor="#FFF7ED",
            bordercolor="#F97316",
            borderwidth=1,
            borderpad=2,
            font=dict(size=8.8, color="#9A3412"),
        )
        fig.add_annotation(
            x=-lbl_gap_x,
            y=y_base,
            xanchor="right",
            yshift=-7,
            text=f"<b>{y_base:+.2f}m</b>",
            showarrow=False,
            bgcolor="#FFF1F2",
            bordercolor="#E11D48",
            borderwidth=1,
            borderpad=2,
            font=dict(size=8.8, color="#9F1239"),
        )
        fig.add_annotation(
            x=max_x + lbl_gap_x,
            y=0.5 * y_base,
            xanchor="left",
            text=f"<b>{_sub_role_pf['height_sym']}={neck_h_m:.2f}m</b>",
            showarrow=False,
            bgcolor="#FFF1F2",
            bordercolor="#FB7185",
            borderwidth=1,
            borderpad=2,
            font=dict(size=8.8, color="#9F1239"),
        )

    # 1. CỘT CỔ MÓNG (-H_cổ -> ±0.00) & CỘT THÂN TỪNG TẦNG (theo đúng tiết diện giật cấp)
    col_secs_seen = set()
    first_neck_drawn = False
    first_col_drawn = False
    for c_idx, x in enumerate(x_coords):
        ax_id = _axis_id_at(c_idx)
        if has_neck and info.stories:
            cb0, ch0 = info.get_column_section_mm(info.stories[0], ax_id)
            fig.add_trace(
                go.Scatter(
                    x=[x, x],
                    y=[y_base, 0.0],
                    mode="lines",
                    line=dict(color="#E11D48", width=6),
                    name=_sub_role_pf["col_label"] if not first_neck_drawn else None,
                    showlegend=(not first_neck_drawn),
                    hovertext=f"{_sub_role_pf['col_label']} {_sub_role_pf['code_prefix']}-{ax_id} ({y_base:+.2f} → ±0.00m) — {cb0}×{ch0} mm",
                    hoverinfo="text",
                )
            )
            first_neck_drawn = True

        for s_idx, story in enumerate(info.stories):
            yb, yt = y_coords[s_idx], y_coords[s_idx + 1]
            cb, ch = info.get_column_section_mm(story, ax_id)
            col_secs_seen.add(f"{cb}×{ch}")
            fig.add_trace(
                go.Scatter(
                    x=[x, x],
                    y=[yb, yt],
                    mode="lines",
                    line=dict(color="#1E3A8A", width=5),
                    name="Cột" if not first_col_drawn else None,
                    showlegend=(not first_col_drawn),
                    hovertext=f"{story.name} — Cột {ax_id}: {cb}×{ch} mm",
                    hoverinfo="text",
                )
            )
            first_col_drawn = True

        fig.add_annotation(
            x=x,
            y=max_y,
            yshift=18,
            text=f"<b>{col_labels[c_idx]}</b>",
            showarrow=False,
            bgcolor="#1D4ED8",
            bordercolor="#1E40AF",
            borderwidth=1.5,
            borderpad=3.5,
            font=dict(size=10.5, color="#FFFFFF"),
        )

    # 2. HỆ ĐÀ KIỀNG (Cốt ±0.00) & GIẰNG MÓNG (Cốt -H_cổ hoặc ±0.00 nếu H_cổ = 0)
    dk_secs_seen = set()
    gm_secs_seen = set()
    first_dk_drawn = False
    first_gm_drawn = False
    has_gm_below = False
    for i in range(len(spans)):
        ax_l = _axis_id_at(i)
        ax_r = _axis_id_at(i + 1)
        ek = tuple(sorted((ax_l, ax_r)))
        x0, x1 = x_coords[i], x_coords[i + 1]
        xm = 0.5 * (x0 + x1)

        pb = plinth_by_edge.get(ek)
        if pb is not None:
            dk_secs_seen.add(f"{int(pb.b_mm)}×{int(pb.h_mm)}")
            fig.add_trace(
                go.Scatter(
                    x=[x0, x1],
                    y=[0.0, 0.0],
                    mode="lines",
                    line=dict(color="#EA580C", width=4.6),
                    name="ĐK (±0.00)" if not first_dk_drawn else None,
                    showlegend=(not first_dk_drawn),
                    hovertext=f"Đà kiềng {pb.name} ({pb.node_start}–{pb.node_end}) • Cốt ±0.00m • {int(pb.b_mm)}×{int(pb.h_mm)} mm",
                    hoverinfo="text",
                )
            )
            fig.add_annotation(
                x=xm,
                y=0.0,
                yshift=11,
                text=f"<b>ĐK {int(pb.b_mm)}×{int(pb.h_mm)}</b>",
                showarrow=False,
                bgcolor="#FFF7ED",
                bordercolor="#EA580C",
                borderwidth=1,
                borderpad=1.5,
                font=dict(size=8.5, color="#9A3412"),
            )
            first_dk_drawn = True

        tb = tie_by_edge.get(ek)
        if tb is not None:
            y_gm = y_base if has_neck else 0.0
            if has_neck:
                has_gm_below = True
            gm_secs_seen.add(f"{int(tb.b_mm)}×{int(tb.h_mm)}")
            fig.add_trace(
                go.Scatter(
                    x=[x0, x1],
                    y=[y_gm, y_gm],
                    mode="lines",
                    line=dict(color="#059669", width=4.2, dash="dash" if has_neck else "solid"),
                    name=f"GM ({y_gm:+.2f}m)" if not first_gm_drawn else None,
                    showlegend=(not first_gm_drawn),
                    hovertext=f"Giằng móng {tb.name} ({tb.node_start}–{tb.node_end}) • Cốt {y_gm:+.2f}m • {int(tb.b_mm)}×{int(tb.h_mm)} mm",
                    hoverinfo="text",
                )
            )
            fig.add_annotation(
                x=xm,
                y=y_gm,
                yshift=-12 if has_neck else 11,
                text=f"<b>GM {int(tb.b_mm)}×{int(tb.h_mm)}</b>",
                showarrow=False,
                bgcolor="#ECFDF5",
                bordercolor="#059669",
                borderwidth=1,
                borderpad=1.5,
                font=dict(size=8.5, color="#065F46"),
            )
            first_gm_drawn = True

    # 3. DẦM THÂN TỪNG NHỊP (lấy tiết diện thực từng tầng, phân biệt dầm bật / dầm tắt) & BAN CÔNG
    beam_secs_seen = set()
    first_bm_drawn = False
    first_off_drawn = False
    first_bc_drawn = False
    for s_idx, story in enumerate(info.stories):
        y_top = y_coords[s_idx + 1]
        y_bot = y_coords[s_idx]
        bm_map = {bm.beam_id: bm for bm in (story.beams or [])}

        for i in range(len(spans)):
            bid = f"B{dir_u}-{ax_lbl}-{i}"
            bm_obj = bm_map.get(bid)
            is_act = True if bm_obj is None else bool(bm_obj.active)
            bb = int(bm_obj.b_mm) if bm_obj is not None else int(beam_b_mm)
            bh = int(bm_obj.h_mm) if bm_obj is not None else int(beam_h_mm)
            if is_act:
                beam_secs_seen.add(f"{bb}×{bh}")
                fig.add_trace(
                    go.Scatter(
                        x=[x_coords[i], x_coords[i + 1]],
                        y=[y_top, y_top],
                        mode="lines",
                        line=dict(color="#DC2626", width=4),
                        name="Dầm" if not first_bm_drawn else None,
                        showlegend=(not first_bm_drawn),
                        hovertext=f"{story.name} (+{y_top:.2f}m) — Dầm {bid}: {bb}×{bh} mm",
                        hoverinfo="text",
                    )
                )
                first_bm_drawn = True
            else:
                fig.add_trace(
                    go.Scatter(
                        x=[x_coords[i], x_coords[i + 1]],
                        y=[y_top, y_top],
                        mode="lines",
                        line=dict(color="#94A3B8", width=1.6, dash="dot"),
                        name="Dầm tắt" if not first_off_drawn else None,
                        showlegend=(not first_off_drawn),
                        hovertext=f"{story.name} (+{y_top:.2f}m) — Dầm {bid} (ĐÃ TẮT ở Bước 1)",
                        hoverinfo="text",
                    )
                )
                first_off_drawn = True

        # Ban công công xôn trên khung dọc phương Y
        if dir_u == "Y":
            if float(story.front_cantilever_m) > 1e-3:
                fc = float(story.front_cantilever_m)
                fig.add_trace(
                    go.Scatter(
                        x=[-fc, 0.0],
                        y=[y_top, y_top],
                        mode="lines",
                        line=dict(color="#D97706", width=3.5),
                        name="Ban công" if not first_bc_drawn else None,
                        showlegend=(not first_bc_drawn),
                        hovertext=f"{story.name} — Ban công trước vươn {fc:.2f}m",
                        hoverinfo="text",
                    )
                )
                first_bc_drawn = True
            if float(story.rear_cantilever_m) > 1e-3:
                rc = float(story.rear_cantilever_m)
                fig.add_trace(
                    go.Scatter(
                        x=[max_x, max_x + rc],
                        y=[y_top, y_top],
                        mode="lines",
                        line=dict(color="#D97706", width=3.5),
                        name="Ban công" if not first_bc_drawn else None,
                        showlegend=(not first_bc_drawn),
                        hovertext=f"{story.name} — Ban công sau vươn {rc:.2f}m",
                        hoverinfo="text",
                    )
                )
                first_bc_drawn = True

        fig.add_annotation(
            x=-lbl_gap_x - (front_c_max if (dir_u == "Y" and float(story.front_cantilever_m) > 1e-3) else 0.0),
            y=y_top,
            xanchor="right",
            text=f"<b>+{y_top:.2f}m</b>",
            showarrow=False,
            bgcolor="#FFFFFF",
            bordercolor="#94A3B8",
            borderwidth=1,
            borderpad=2,
            font=dict(size=9.2, color="#0F172A"),
        )
        fig.add_annotation(
            x=max_x + lbl_gap_x + (rear_c_max if (dir_u == "Y" and float(story.rear_cantilever_m) > 1e-3) else 0.0),
            y=(y_bot + y_top) / 2.0,
            xanchor="left",
            text=f"<b>H={story.height_m:.1f}m</b>",
            showarrow=False,
            bgcolor="#F1F5F9",
            bordercolor="#94A3B8",
            borderwidth=1,
            borderpad=2,
            font=dict(size=9.2, color="#0F172A"),
        )

    # 4. KÍCH THƯỚC NHỊP & NGÀM CHÂN CỘT ĐÚNG CAO ĐỘ ĐÁY MÓNG
    dim_yshift = -32 if has_gm_below else -18
    for i, sp in enumerate(spans):
        mid_x = (x_coords[i] + x_coords[i + 1]) / 2.0
        fig.add_annotation(
            x=mid_x,
            y=y_base,
            yshift=dim_yshift,
            text=f"<b>L={sp:.2f}m</b>",
            showarrow=False,
            bgcolor="#FFFFFF",
            bordercolor="#94A3B8",
            borderwidth=1,
            borderpad=2,
            font=dict(size=9.2, color="#0F172A"),
        )

    fig.add_trace(
        go.Scatter(
            x=x_coords,
            y=[y_base] * len(x_coords),
            mode="markers",
            marker=dict(symbol="triangle-up", size=12, color="#0F172A"),
            name=f"Ngàm ({y_base:+.2f}m)" if has_neck else "Ngàm (±0.00)",
        )
    )

    # Hộp tóm tắt tiết diện canh giữa theo khung giấy (tách 2 dòng để không bị cắt mép phải)
    bm_lbl = ", ".join(sorted(beam_secs_seen)) or f"{beam_b_mm}×{beam_h_mm}"
    col_lbl = ", ".join(sorted(col_secs_seen)) or f"{col_b_mm}×{col_h_mm}"
    sub_parts = []
    if dk_secs_seen:
        sub_parts.append(f"ĐK: {', '.join(sorted(dk_secs_seen))}")
    if gm_secs_seen:
        sub_parts.append(f"GM: {', '.join(sorted(gm_secs_seen))}")
    if sub_parts:
        summary_txt = f"<b>Dầm: {bm_lbl} | Cột: {col_lbl}</b><br><b>{' | '.join(sub_parts)} (mm)</b>"
    else:
        summary_txt = f"<b>Dầm: {bm_lbl} | Cột: {col_lbl} (mm)</b>"

    fig.add_annotation(
        xref="paper",
        yref="paper",
        x=0.5,
        y=1.01,
        xanchor="center",
        yanchor="bottom",
        text=summary_txt,
        showarrow=False,
        bgcolor="#EFF6FF",
        bordercolor="#3B82F6",
        borderwidth=1,
        borderpad=3,
        font=dict(size=9.5, color="#1E3A8A"),
    )

    title_str = f"Khung Trục {ax_lbl} — Phương {dir_u} ({len(spans)} nhịp × {info.num_stories} tầng)"
    apply_high_contrast_theme(fig, title_str, height=max(int(height), 450))
    fig.update_layout(
        title=dict(text=f"<b>{title_str}</b>", font=dict(size=12.5), x=0.5, xanchor="center", y=0.98),
        legend=dict(
            orientation="h",
            yanchor="top",
            y=-0.02,
            xanchor="center",
            x=0.5,
            font=dict(size=9.2),
            bgcolor="rgba(255,255,255,0.94)",
            bordercolor="#CBD5E1",
            borderwidth=1,
            itemsizing="constant",
            tracegroupgap=4,
        ),
        margin=dict(l=8, r=8, t=76, b=78),
    )
    fig.update_xaxes(range=[-pad_x_l, max_x + pad_x_r], visible=False)
    fig.update_yaxes(range=[y_base - pad_y_bot, max_y + pad_y_top], visible=False)
    return fig


def plot_frame_envelope_diagram(bundle, diagram_type: str = "M") -> go.Figure:
    """Vẽ biểu đồ BAO nội lực (Max dương + Min âm) toàn khung từ tất cả 7 tổ hợp TTGH1."""
    node_map = {n.id: n for n in bundle.nodes}
    sols = list(bundle.combo_solutions.values())
    fig = go.Figure()

    max_x = max(n.x_m for n in bundle.nodes)
    min_y = min((n.y_m for n in bundle.nodes), default=0.0)
    max_y = max(n.y_m for n in bundle.nodes)
    ref_dim = max(max_x, max_y - min_y, 1.0)

    env_cache = {}
    all_abs = []
    for m in bundle.members:
        xs = sols[0].member_forces[m.id].x_pts
        n_pts = len(xs)
        max_pts = [-1e12] * n_pts
        min_pts = [1e12] * n_pts
        for sol in sols:
            mf = sol.member_forces[m.id]
            pts = mf.M_pts if diagram_type == "M" else (mf.V_pts if diagram_type == "V" else mf.N_pts)
            for k in range(n_pts):
                max_pts[k] = max(max_pts[k], pts[k])
                min_pts[k] = min(min_pts[k], pts[k])
        env_cache[m.id] = (xs, max_pts, min_pts)
        all_abs.extend(abs(v) for v in max_pts)
        all_abs.extend(abs(v) for v in min_pts)

    max_val = max(all_abs) if all_abs and max(all_abs) > 1e-6 else 1.0
    scale = (0.14 * ref_dim) / max_val

    title_map = {
        "M": f"BAO Mô men uốn M (kN·m) — {len(bundle.combo_solutions)} Tổ hợp ULS",
        "V": f"BAO Lực cắt Q (kN) — {len(bundle.combo_solutions)} Tổ hợp ULS",
        "N": f"BAO Lực dọc N (kN) — {len(bundle.combo_solutions)} Tổ hợp ULS",
    }

    for idx_m, m in enumerate(bundle.members):
        ni, nj = node_map[m.node_i], node_map[m.node_j]
        fig.add_trace(
            go.Scatter(
                x=[ni.x_m, nj.x_m],
                y=[ni.y_m, nj.y_m],
                mode="lines",
                line=dict(color="#0F172A", width=3),
                showlegend=False,
                hovertext=f"{m.id} ({m.b_mm}×{m.h_mm})",
                hoverinfo="text",
            )
        )

        xs, max_pts, min_pts = env_cache[m.id]
        dx, dy = nj.x_m - ni.x_m, nj.y_m - ni.y_m
        L = float(np.hypot(dx, dy))
        c, s = dx / L, dy / L
        sign_dir = -1.0 if diagram_type == "M" else 1.0
        nx_dir, ny_dir = -s * sign_dir, c * sign_dir

        base_x = [ni.x_m + c * x for x in xs]
        base_y = [ni.y_m + s * x for x in xs]
        hi_x = [bx + nx_dir * v * scale for bx, v in zip(base_x, max_pts)]
        hi_y = [by + ny_dir * v * scale for by, v in zip(base_y, max_pts)]
        lo_x = [bx + nx_dir * v * scale for bx, v in zip(base_x, min_pts)]
        lo_y = [by + ny_dir * v * scale for by, v in zip(base_y, min_pts)]

        fig.add_trace(
            go.Scatter(
                x=hi_x + lo_x[::-1] + [hi_x[0]],
                y=hi_y + lo_y[::-1] + [hi_y[0]],
                fill="toself",
                fillcolor="rgba(220, 38, 38, 0.20)" if diagram_type == "M" else "rgba(37, 99, 235, 0.20)",
                line=dict(width=0),
                mode="lines",
                showlegend=False,
                hoverinfo="skip",
            )
        )
        fig.add_trace(
            go.Scatter(
                x=hi_x,
                y=hi_y,
                mode="lines",
                line=dict(color="#DC2626", width=1.8),
                name="Đường bao Max (+)" if idx_m == 0 else None,
                showlegend=(idx_m == 0),
                hoverinfo="skip",
            )
        )
        fig.add_trace(
            go.Scatter(
                x=lo_x,
                y=lo_y,
                mode="lines",
                line=dict(color="#1D4ED8", width=1.8),
                name="Đường bao Min (-)" if idx_m == 0 else None,
                showlegend=(idx_m == 0),
                hoverinfo="skip",
            )
        )

        i_max = int(np.argmax(max_pts))
        i_min = int(np.argmin(min_pts))
        if abs(max_pts[i_max]) > 1.0:
            fig.add_annotation(
                x=hi_x[i_max],
                y=hi_y[i_max],
                text=f"<b>{max_pts[i_max]:.1f}</b>",
                showarrow=False,
                font=dict(size=9.5, color="#B91C1C"),
                bgcolor="rgba(255,255,255,0.92)",
            )
        if abs(min_pts[i_min]) > 1.0 and abs(min_pts[i_min] - max_pts[i_max]) > 1.5:
            fig.add_annotation(
                x=lo_x[i_min],
                y=lo_y[i_min],
                text=f"<b>{min_pts[i_min]:.1f}</b>",
                showarrow=False,
                font=dict(size=9.5, color="#1D4ED8"),
                bgcolor="rgba(255,255,255,0.92)",
            )

    base_nodes = [n for n in bundle.nodes if any(n.restraints)]
    fig.add_trace(
        go.Scatter(
            x=[n.x_m for n in base_nodes],
            y=[n.y_m for n in base_nodes],
            mode="markers",
            marker=dict(symbol="triangle-up", size=14, color="#0F172A"),
            name="Ngàm chân cột",
        )
    )

    pad = ref_dim * 0.20
    apply_high_contrast_theme(fig, f"Biểu đồ {title_map[diagram_type]}", height=550)
    fig.update_xaxes(range=[-pad, max_x + pad], title="Phương ngang (m)", scaleanchor="y", scaleratio=1)
    if min_y < -1e-3:
        fig.add_hline(y=0.0, line_dash="dot", line_color="#94a3b8", line_width=1.1, annotation_text="Cốt ±0.00 (Đà kiềng)", annotation_position="top right")
    fig.update_yaxes(range=[min_y - pad * 0.65, max_y + pad * 0.7], title="Cao độ (m)")
    return fig


def plot_beam_envelope_chart(bundle, story_name: str) -> go.Figure:
    """Vẽ biểu đồ Bao Mô men (M_max, M_min) và Bao Lực cắt (Q_max, Q_min) dọc tuyến dầm 1 tầng."""
    node_map = {n.id: n for n in bundle.nodes}
    sols = list(bundle.combo_solutions.values())
    story_beams = [
        m for m in bundle.members if m.member_type == "beam" and m.story_name == story_name
    ]
    story_beams.sort(key=lambda m: node_map[m.node_i].x_m)

    fig = make_subplots(
        rows=2,
        cols=1,
        shared_xaxes=True,
        vertical_spacing=0.12,
        subplot_titles=(
            f"Biểu đồ Bao Mô men Dầm — {story_name} (kN·m | trục Y đảo: âm trên gối, dương dưới nhịp)",
            f"Biểu đồ Bao Lực cắt Dầm — {story_name} (kN)",
        ),
    )

    x_all, m_hi_all, m_lo_all, v_hi_all, v_lo_all = [], [], [], [], []
    support_xs = set()

    for m in story_beams:
        x0 = node_map[m.node_i].x_m
        x1 = node_map[m.node_j].x_m
        support_xs.add(x0)
        support_xs.add(x1)
        xs = sols[0].member_forces[m.id].x_pts
        n_pts = len(xs)
        m_hi, m_lo = [-1e12] * n_pts, [1e12] * n_pts
        v_hi, v_lo = [-1e12] * n_pts, [1e12] * n_pts
        for sol in sols:
            mf = sol.member_forces[m.id]
            for k in range(n_pts):
                m_hi[k] = max(m_hi[k], mf.M_pts[k])
                m_lo[k] = min(m_lo[k], mf.M_pts[k])
                v_hi[k] = max(v_hi[k], mf.V_pts[k])
                v_lo[k] = min(v_lo[k], mf.V_pts[k])

        x_all.extend(round(x0 + x, 4) for x in xs)
        m_hi_all.extend(m_hi)
        m_lo_all.extend(m_lo)
        v_hi_all.extend(v_hi)
        v_lo_all.extend(v_lo)

    fig.add_trace(
        go.Scatter(x=x_all, y=m_hi_all, mode="lines", line=dict(color="#DC2626", width=2.2), name="Bao M⁺ (căng dưới)"),
        row=1,
        col=1,
    )
    fig.add_trace(
        go.Scatter(
            x=x_all,
            y=m_lo_all,
            mode="lines",
            fill="tonexty",
            fillcolor="rgba(220, 38, 38, 0.16)",
            line=dict(color="#1D4ED8", width=2.2),
            name="Bao M⁻ (căng trên gối)",
        ),
        row=1,
        col=1,
    )
    fig.add_trace(
        go.Scatter(x=x_all, y=v_hi_all, mode="lines", line=dict(color="#0284C7", width=2.2), name="Bao Q⁺ (kN)"),
        row=2,
        col=1,
    )
    fig.add_trace(
        go.Scatter(
            x=x_all,
            y=v_lo_all,
            mode="lines",
            fill="tonexty",
            fillcolor="rgba(2, 132, 199, 0.16)",
            line=dict(color="#0F766E", width=2.2),
            name="Bao Q⁻ (kN)",
        ),
        row=2,
        col=1,
    )

    for sx in sorted(support_xs):
        fig.add_vline(x=sx, line_dash="dash", line_color="#64748B", line_width=1.2)

    apply_high_contrast_theme(fig, f"Đường bao Nội lực Dầm liên tục — {story_name}", height=540)
    fig.update_yaxes(autorange="reversed", title_text="M (kN·m)", row=1, col=1)
    fig.update_yaxes(title_text="Q (kN)", row=2, col=1)
    fig.update_xaxes(title_text="Chiều dài dọc dầm x (m)", row=2, col=1)
    for ann in fig.layout.annotations:
        ann.font.color = "#0F172A"
        ann.font.size = 12
    return fig


def plot_column_envelope_chart(bundle) -> go.Figure:
    """Vẽ biểu đồ Bao nội lực Cột (N_max, M_max, V_max) theo từng tầng & trục cột."""
    envs = bundle.column_envelopes
    labels = [f"{c.member_id} ({c.story_name})" for c in envs]

    fig = make_subplots(
        rows=1,
        cols=3,
        shared_yaxes=True,
        horizontal_spacing=0.06,
        subplot_titles=("Bao Lực nén N_max (kN)", "Bao Mô men M_max (kN·m)", "Bao Lực cắt V_max (kN)"),
    )

    fig.add_trace(
        go.Bar(
            y=labels,
            x=[c.N_max_kN for c in envs],
            orientation="h",
            marker_color="#15803D",
            text=[f"{c.N_max_kN:.0f}" for c in envs],
            textposition="outside",
        ),
        row=1,
        col=1,
    )
    fig.add_trace(
        go.Bar(
            y=labels,
            x=[c.M_max_kNm for c in envs],
            orientation="h",
            marker_color="#DC2626",
            text=[f"{c.M_max_kNm:.1f}" for c in envs],
            textposition="outside",
        ),
        row=1,
        col=2,
    )
    fig.add_trace(
        go.Bar(
            y=labels,
            x=[c.V_max_kN for c in envs],
            orientation="h",
            marker_color="#1D4ED8",
            text=[f"{c.V_max_kN:.1f}" for c in envs],
            textposition="outside",
        ),
        row=1,
        col=3,
    )

    chart_h = max(380, 32 * len(envs) + 140)
    apply_high_contrast_theme(fig, "Biểu đồ Bao Nội lực Cột toàn khung (7 Tổ hợp TTGH1)", height=chart_h)
    fig.update_layout(showlegend=False)
    for ann in fig.layout.annotations:
        ann.font.color = "#0F172A"
        ann.font.size = 12
    return fig


def plot_frame_load_diagram(
    bundle,
    load_case: str = "TT",
    height: int = 440,
    dark_bg: bool = False,
) -> go.Figure:
    """
    Vẽ sơ đồ tải trọng tác dụng lên khung phẳng 2D theo từng trường hợp tải (TT, HT, GIO_TRAI, GIO_PHAI, ULS-1...):
    - Nét khung cột/dầm kèm ký hiệu đế móng chữ nhật tại chân cột.
    - Khối mũi tên tải phân bố đều (kN/m) trên từng nhịp dầm & dầm ban công công xôn.
    - Mũi tên đứng lực tập trung tại nút cột (kN) ghi số dọc trục gọn nét như bản vẽ SAP2000/ETABS.
    - Mũi tên ngang tải trọng gió (kN) tại cao trình từng tầng cho Gió Trái / Gió Phải.
    """
    node_map = {n.id: n for n in bundle.nodes}
    cases = getattr(bundle, "basic_load_cases", {}) or {}
    case_data = cases.get(load_case)
    if case_data is None and load_case in getattr(bundle, "combo_applied_loads", {}):
        app_c = bundle.combo_applied_loads[load_case]
        case_data = {
            "label": f"Tổ hợp {load_case}",
            "udls": app_c.get("udls", {}),
            "nodal": app_c.get("nodal", {}),
            "cantilevers": [],
            "is_wind": any(abs(fx) > 1e-4 for fx, _, _ in app_c.get("nodal", {}).values()),
        }
    if case_data is None:
        case_data = {"label": load_case, "udls": {}, "nodal": {}, "cantilevers": [], "is_wind": False}

    udls = case_data.get("udls", {})
    nodal = case_data.get("nodal", {})
    cantilevers = case_data.get("cantilevers", [])
    case_label = case_data.get("label", load_case)

    max_x = max((n.x_m for n in bundle.nodes), default=4.5)
    min_y = min((n.y_m for n in bundle.nodes), default=0.0)
    max_y = max((n.y_m for n in bundle.nodes), default=10.0)
    y_levels = sorted({round(n.y_m, 3) for n in bundle.nodes})
    story_hs = [y_levels[i + 1] - y_levels[i] for i in range(len(y_levels) - 1) if y_levels[i + 1] > y_levels[i]]
    min_h = min(story_hs) if story_hs else 3.2

    cant_l = max((float(c["len_m"]) for c in cantilevers if c.get("side") == "left"), default=0.0)
    cant_r = max((float(c["len_m"]) for c in cantilevers if c.get("side") == "right"), default=0.0)

    has_wind_l = any(fx > 1e-3 for fx, _, _ in nodal.values())
    has_wind_r = any(fx < -1e-3 for fx, _, _ in nodal.values())
    wind_pad_l = max(1.15, 0.28 * max_x) if has_wind_l else 0.0
    wind_pad_r = max(1.15, 0.28 * max_x) if has_wind_r else 0.0

    pad_x_l = max(0.75, 0.16 * max_x) + cant_l + wind_pad_l
    pad_x_r = max(0.75, 0.16 * max_x) + cant_r + wind_pad_r
    pad_y_b = max(0.90, 0.08 * max_y)
    pad_y_t = max(2.10, 0.68 * min_h)

    x_view = max_x + pad_x_l + pad_x_r
    y_view = (max_y - min_y) + pad_y_b + pad_y_t
    ah_w_v = 0.014 * x_view   # Nửa bề rộng đầu mũi tên đứng (đơn vị X)
    ah_h_v = 0.020 * y_view   # Chiều cao đầu mũi tên đứng (đơn vị Y)
    ah_h_h = 0.022 * x_view   # Chiều dài đầu mũi tên ngang gió (đơn vị X)
    ah_w_h = 0.014 * y_view   # Nửa bề rộng đầu mũi tên ngang gió (đơn vị Y)

    # Bảng màu nét vẽ sắc nét chuẩn bản vẽ kết cấu
    if dark_bg:
        frame_c = "#475569"
        foot_c = "#94A3B8"
        udl_palette = {"TT": "#CBD5E1", "TT_STD": "#CBD5E1", "HT": "#38BDF8", "HT_STD": "#38BDF8", "ULS-1": "#FBBF24", "SLS-1": "#A7F3D0"}
        udl_c = udl_palette.get(load_case, "#CBD5E1")
        nodal_c = "#F8FAFC"
        wind_c = "#F87171"
        lbl_bg = "rgba(15, 23, 42, 0.88)"
    else:
        frame_c = "#94A3B8"
        foot_c = "#475569"
        udl_palette = {"TT": "#334155", "TT_STD": "#475569", "HT": "#0369A1", "HT_STD": "#0284C7", "ULS-1": "#9A3412", "SLS-1": "#065F46"}
        udl_c = udl_palette.get(load_case, "#334155")
        nodal_c = "#0F172A"
        wind_c = "#DC2626"
        lbl_bg = "rgba(255, 255, 255, 0.88)"

    fig = go.Figure()

    # 1. Nét sơ đồ khung phẳng (Cột + Dầm + Stub ban công) gộp 1 trace
    fx_l: List[float | None] = []
    fy_l: List[float | None] = []
    for m in bundle.members:
        ni, nj = node_map[m.node_i], node_map[m.node_j]
        fx_l.extend([ni.x_m, nj.x_m, None])
        fy_l.extend([ni.y_m, nj.y_m, None])
    for c_it in cantilevers:
        y_c = float(c_it["y_m"])
        l_c = float(c_it["len_m"])
        if c_it.get("side") == "left":
            fx_l.extend([-l_c, 0.0, None])
        else:
            fx_l.extend([max_x, max_x + l_c, None])
        fy_l.extend([y_c, y_c, None])

    fig.add_trace(
        go.Scatter(
            x=fx_l,
            y=fy_l,
            mode="lines",
            line=dict(color=frame_c, width=1.6),
            name="Sơ đồ khung",
            hoverinfo="skip",
        )
    )

    # 2. Ký hiệu đế móng chữ nhật tại các nút chân cột (y = 0) gộp 1 trace
    foot_x: List[float | None] = []
    foot_y: List[float | None] = []
    fw = 0.068 * x_view
    fh = 0.030 * y_view
    for n in bundle.nodes:
        if any(n.restraints):
            x0f, x1f = n.x_m - 0.5 * fw, n.x_m + 0.5 * fw
            y0f, y1f = n.y_m - fh, n.y_m
            foot_x.extend([x0f, x1f, x1f, x0f, x0f, None, n.x_m, n.x_m, None])
            foot_y.extend([y0f, y0f, y1f, y1f, y0f, None, y0f, y1f, None])
    if foot_x:
        fig.add_trace(
            go.Scatter(
                x=foot_x,
                y=foot_y,
                mode="lines",
                line=dict(color=foot_c, width=1.2),
                showlegend=False,
                hoverinfo="skip",
            )
        )

    # 3. Tải phân bố đều (UDL) trên dầm & ban công công xôn
    beam_udl_vals = [abs(float(udls.get(m.id, 0.0))) for m in bundle.members if m.member_type == "beam"]
    cant_udl_vals = [abs(float(c.get("q_kN_m", 0.0))) for c in cantilevers]
    max_udl = max(beam_udl_vals + cant_udl_vals + [0.0])

    ux_l: List[float | None] = []
    uy_l: List[float | None] = []
    u_hover_x: List[float] = []
    u_hover_y: List[float] = []
    u_hover_t: List[str] = []

    def _add_udl_block(x0: float, x1: float, y_base: float, w_val: float, n_arrows: int, title_hover: str, compact_lbl: bool = False) -> None:
        if w_val <= 1e-4 or max_udl <= 1e-6:
            return
        h_blk = min(0.32 * min_h, max(0.11 * min_h, (w_val / max_udl) * 0.30 * min_h))
        y_top = y_base + h_blk
        # Đường biên trên & đáy tải phân bố
        ux_l.extend([x0, x1, None, x0, x1, None])
        uy_l.extend([y_top, y_top, None, y_base, y_base, None])
        # Các mũi tên hướng xuống dọc nhịp
        xs_arr = np.linspace(x0, x1, max(3, n_arrows))
        loc_ah_h = min(ah_h_v * 0.78, h_blk * 0.38)
        loc_ah_w = ah_w_v * (0.65 if compact_lbl else 0.85)
        for xa in xs_arr:
            xf = float(xa)
            ux_l.extend([xf, xf, None, xf - loc_ah_w, xf, xf + loc_ah_w, None])
            uy_l.extend([y_top, y_base, None, y_base + loc_ah_h, y_base, y_base + loc_ah_h, None])

        u_hover_x.append(0.5 * (x0 + x1))
        u_hover_y.append(y_base + 0.5 * h_blk)
        u_hover_t.append(f"<b>{title_hover}</b><br>w = {w_val:.2f} kN/m")

        fig.add_annotation(
            x=0.5 * (x0 + x1),
            y=y_top + 0.022 * y_view,
            text=f"<b>{w_val:.2f}</b>",
            showarrow=False,
            bgcolor=lbl_bg,
            borderpad=1.5,
            font=dict(size=9.2 if not compact_lbl else 8.4, color=udl_c),
        )

    for m in bundle.members:
        if m.member_type != "beam":
            continue
        w_val = float(udls.get(m.id, 0.0))
        if w_val <= 1e-4:
            continue
        ni, nj = node_map[m.node_i], node_map[m.node_j]
        xa, xb = min(ni.x_m, nj.x_m), max(ni.x_m, nj.x_m)
        span_l = xb - xa
        inset = min(0.06 * span_l, 0.22)
        n_arr = max(5, min(9, int(round(span_l / 0.65)) + 1))
        _add_udl_block(xa + inset, xb - inset, ni.y_m, w_val, n_arr, f"Dầm {m.id} ({m.story_name})")

    for c_it in cantilevers:
        q_c = float(c_it.get("q_kN_m", 0.0))
        if q_c <= 1e-4:
            continue
        l_c = float(c_it["len_m"])
        y_c = float(c_it["y_m"])
        if c_it.get("side") == "left":
            _add_udl_block(-l_c, -0.06, y_c, q_c, 4, f"Ban công trước ({c_it['story_name']})", compact_lbl=True)
        else:
            _add_udl_block(max_x + 0.06, max_x + l_c, y_c, q_c, 4, f"Ban công sau ({c_it['story_name']})", compact_lbl=True)

    if ux_l:
        fig.add_trace(
            go.Scatter(
                x=ux_l,
                y=uy_l,
                mode="lines",
                line=dict(color=udl_c, width=1.15),
                name="Tải phân bố trên dầm (kN/m)",
                hoverinfo="skip",
            )
        )
        fig.add_trace(
            go.Scatter(
                x=u_hover_x,
                y=u_hover_y,
                mode="markers",
                marker=dict(size=10, color="rgba(0,0,0,0)"),
                showlegend=False,
                hovertext=u_hover_t,
                hoverinfo="text",
            )
        )

    # 4. Lực đứng tập trung tại nút cột (Fy < 0 -> mũi tên dọc hướng xuống đúng kiểu SAP2000/ETABS)
    fy_mags = [abs(fy) for nid, (_, fy, _) in nodal.items() if not any(node_map[nid].restraints) and abs(fy) > 1e-3]
    max_fy = max(fy_mags) if fy_mags else 0.0
    nx_l: List[float | None] = []
    ny_l: List[float | None] = []
    n_hover_x: List[float] = []
    n_hover_y: List[float] = []
    n_hover_t: List[str] = []

    for nid, (fx, fy, mz) in nodal.items():
        n = node_map[nid]
        if any(n.restraints) or abs(fy) <= 1e-3 or max_fy <= 1e-6:
            continue
        p_down = -fy  # dương khi hướng xuống
        arr_len = min(0.56 * min_h, max(0.24 * min_h, (abs(p_down) / max_fy) * 0.54 * min_h))
        y_tip = n.y_m
        y_tail = n.y_m + arr_len if p_down >= 0 else n.y_m - arr_len
        ah_dir = 1.0 if p_down >= 0 else -1.0

        nx_l.extend([n.x_m, n.x_m, None, n.x_m - ah_w_v, n.x_m, n.x_m + ah_w_v, None])
        ny_l.extend([y_tail, y_tip, None, y_tip + ah_dir * ah_h_v, y_tip, y_tip + ah_dir * ah_h_v, None])

        n_hover_x.append(n.x_m)
        n_hover_y.append(0.5 * (y_tail + y_tip))
        mz_note = f" | Mz = {mz:+.2f} kN·m" if abs(mz) > 0.05 else ""
        n_hover_t.append(f"<b>Nút {n.label}</b><br>P = {abs(p_down):.2f} kN{mz_note}")

        # Đặt trị số dọc sát bên trái thân mũi tên (giống 117.79, 89.95 trong hình mẫu)
        lbl_x_off = -0.028 * x_view if n.x_m <= max_x - 1e-3 else -0.028 * x_view
        fig.add_annotation(
            x=n.x_m + lbl_x_off,
            y=y_tip + ah_dir * 0.48 * arr_len,
            text=f"<b>{abs(p_down):.2f}</b>",
            textangle=-90,
            showarrow=False,
            bgcolor=lbl_bg,
            borderpad=1,
            font=dict(size=9.2, color=nodal_c),
        )

    if nx_l:
        fig.add_trace(
            go.Scatter(
                x=nx_l,
                y=ny_l,
                mode="lines",
                line=dict(color=nodal_c, width=1.6),
                name="Lực tập trung nút cột (kN)",
                hoverinfo="skip",
            )
        )
        fig.add_trace(
            go.Scatter(
                x=n_hover_x,
                y=n_hover_y,
                mode="markers",
                marker=dict(size=10, color="rgba(0,0,0,0)"),
                showlegend=False,
                hovertext=n_hover_t,
                hoverinfo="text",
            )
        )

    # 5. Tải trọng gió ngang (Fx != 0 -> mũi tên ngang đặt vào các nút biên tầng)
    fx_mags = [abs(fx) for nid, (fx, _, _) in nodal.items() if not any(node_map[nid].restraints) and abs(fx) > 1e-3]
    max_fx = max(fx_mags) if fx_mags else 0.0
    wx_l: List[float | None] = []
    wy_l: List[float | None] = []
    w_hover_x: List[float] = []
    w_hover_y: List[float] = []
    w_hover_t: List[str] = []

    for nid, (fx, _, _) in nodal.items():
        n = node_map[nid]
        if any(n.restraints) or abs(fx) <= 1e-3 or max_fx <= 1e-6:
            continue
        max_w_len = max(0.85, 0.22 * max_x)
        w_len = max(0.35 * max_w_len, (abs(fx) / max_fx) * max_w_len)
        x_tip = n.x_m
        if fx > 0:
            x_tail = x_tip - w_len
            wx_l.extend([x_tail, x_tip, None, x_tip - ah_h_h, x_tip, x_tip - ah_h_h, None])
            wy_l.extend([n.y_m, n.y_m, None, n.y_m + ah_w_h, n.y_m, n.y_m - ah_w_h, None])
            lbl_x = 0.5 * (x_tail + x_tip)
        else:
            x_tail = x_tip + w_len
            wx_l.extend([x_tail, x_tip, None, x_tip + ah_h_h, x_tip, x_tip + ah_h_h, None])
            wy_l.extend([n.y_m, n.y_m, None, n.y_m + ah_w_h, n.y_m, n.y_m - ah_w_h, None])
            lbl_x = 0.5 * (x_tail + x_tip)

        w_hover_x.append(lbl_x)
        w_hover_y.append(n.y_m)
        w_hover_t.append(f"<b>Nút {n.label} (+{n.y_m:.2f}m)</b><br>Lực gió Fx = {fx:+.2f} kN")

        fig.add_annotation(
            x=lbl_x,
            y=n.y_m + 0.025 * y_view,
            text=f"<b>{abs(fx):.1f} kN</b>",
            showarrow=False,
            bgcolor=lbl_bg,
            borderpad=1.5,
            font=dict(size=9.2, color=wind_c),
        )

    if wx_l:
        fig.add_trace(
            go.Scatter(
                x=wx_l,
                y=wy_l,
                mode="lines",
                line=dict(color=wind_c, width=2.2),
                name="Tải trọng Gió ngang (kN)",
                hoverinfo="skip",
            )
        )
        fig.add_trace(
            go.Scatter(
                x=w_hover_x,
                y=w_hover_y,
                mode="markers",
                marker=dict(size=10, color="rgba(0,0,0,0)"),
                showlegend=False,
                hovertext=w_hover_t,
                hoverinfo="text",
            )
        )

    if not ux_l and not nx_l and not wx_l:
        fig.add_annotation(
            x=0.5 * max_x,
            y=0.5 * max_y,
            text="<b>Không có tải trọng trong trường hợp đang chọn</b><br>(Kiểm tra tùy chọn bật Gió hoặc hoạt tải)",
            showarrow=False,
            bgcolor=lbl_bg,
            bordercolor=frame_c,
            borderwidth=1,
            borderpad=6,
            font=dict(size=11, color=nodal_c),
        )

    frame_ttl = getattr(bundle, "frame_title", "") or "Khung phẳng 2D"
    title_str = f"Sơ đồ Tải trọng — {case_label} ({frame_ttl})"
    apply_high_contrast_theme(
        fig,
        title_str,
        height=height,
        dark_bg=dark_bg,
        uirevision=f"frame-load-{frame_ttl}-{load_case}-{int(dark_bg)}",
    )
    if not dark_bg:
        fig.update_layout(plot_bgcolor="#FFFFFF")
    fig.update_xaxes(range=[-pad_x_l, max_x + pad_x_r], visible=False)
    if min_y < -1e-3:
        fig.add_hline(y=0.0, line_dash="dot", line_color="#94a3b8", line_width=1.1, annotation_text="Cốt ±0.00 (Đà kiềng)", annotation_position="top right")
    fig.update_yaxes(range=[min_y - pad_y_b, max_y + pad_y_t], visible=False)
    return fig
