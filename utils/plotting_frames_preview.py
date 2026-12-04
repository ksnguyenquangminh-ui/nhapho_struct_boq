"""Vẽ sơ đồ hình học khung phẳng 2D (đồng bộ cổ móng, đà kiềng, giằng móng, ban công)."""

from typing import List
import numpy as np
import plotly.graph_objects as go
from plotly.subplots import make_subplots
from core.analysis.frame_solver import FrameMember, FrameNode, FrameSolution
from models.project_model import ProjectInfo
from utils.plotting_common import apply_high_contrast_theme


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

