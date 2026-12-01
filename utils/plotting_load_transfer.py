"""Vẽ mặt bằng truyền tải 2D, mặt đứng truyền tải, sơ đồ lý thuyết và Sankey."""

import logging
from typing import Dict, List, Tuple
import numpy as np
import plotly.graph_objects as go
from models.project_model import ProjectInfo, get_story_slab_level_name

from utils.plotting_common import _append_cad_axis_bubble, _append_cad_dim_h, _append_cad_dim_v, _append_stairwell_tread_lines, _calc_beam_label_outside, _label_center_avoiding_stairwell, _stair_short_tag, apply_high_contrast_theme
from utils.plotting_plans import plot_master_grid_plan

logger = logging.getLogger(__name__)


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


def plot_load_transfer_plan(
    info: ProjectInfo,
    report,
    story_index: int = 0,
    view_mode: str = "slab_to_beam",
    load_state: str = "design",
    dark_bg: bool = False,
    height: int = 560,
    show_load_values: bool = False,
) -> go.Figure:
    """
    Vẽ mặt bằng truyền tải trọng 2D của 1 tầng (gộp <= 9 trace siêu nhẹ, hỗ trợ nền Trắng CAD / Đen CAD):
    - view_mode="slab_to_beam": Thể hiện đúng chuẩn TCVN 5574:2018 cho cả 5 sơ đồ:
      1 phương (r>2 hoặc 2 cạnh đối), 2 phương 45° (r<=2), 3 cạnh, 2 cạnh kề và Công xôn 1 cạnh,
      kèm mũi tên chỉ hướng truyền tải, nhãn 1P/2P/Công xôn + tỷ số r, ô Trống chữ X nét đứt, dim mm & trục tròn.
    - view_mode="tributary_to_col": Vẽ vùng diện tích truyền tải quanh từng nút cột kèm ΔN tầng & N cộng dồn.
    """
    if not info.stories:
        return plot_master_grid_plan(info, height=height, dark_bg=dark_bg)

    from core.analysis.load_transfer import (
        build_bay_subpanels,
        classify_and_split_panel,
        ensure_layouts_preserving_walls,
    )
    from models.project_model import make_column_axis_id, make_slab_panel_id

    ensure_layouts_preserving_walls(info)
    st_idx = max(0, min(story_index, len(info.stories) - 1))
    story = info.stories[st_idx]
    is_des = load_state == "design"
    x_coords = info.grid.x_coords_m
    y_coords = info.grid.y_coords_m
    max_x, max_y = x_coords[-1], y_coords[-1]
    fc = max(0.0, float(story.front_cantilever_m))
    rc = max(0.0, float(story.rear_cantilever_m))
    y_min_all = -fc
    y_max_all = max_y + rc
    span_ref = max(max_x, y_max_all - y_min_all, 3.0)
    pad = span_ref * 0.17

    fig = go.Figure()

    if view_mode == "slab_to_beam":
        ink_c = "#E2E8F0" if dark_bg else "#0F172A"
        beam_line_c = "#FACC15" if dark_bg else "#1E3A8A"
        beam_txt_c = "#FEF08A" if dark_bg else "#1E3A8A"
        hatch_c = "rgba(148, 163, 184, 0.30)" if dark_bg else "rgba(100, 116, 139, 0.34)"
        arrow_c = "#38BDF8" if dark_bg else "#0284C7"
        dim_c = "#94A3B8" if dark_bg else "#334155"
        void_c = "#94A3B8" if dark_bg else "#475569"
        axis_c = "rgba(148, 163, 184, 0.28)" if dark_bg else "#CBD5E1"
        beam_fill = "rgba(250, 204, 21, 0.12)" if dark_bg else "rgba(30, 58, 138, 0.08)"
        col_fill = "#74C0FC" if dark_bg else "#0F172A"
        col_line_c = "#E7F5FF" if dark_bg else "#0F172A"
        lbl_bg = "rgba(11, 17, 32, 0.88)" if dark_bg else "rgba(255, 255, 255, 0.92)"

        active_beams = [b for b in story.beams if b.active]
        active_edge_ids = {b.beam_id for b in active_beams}
        beam_hw_map = {
            b.beam_id: min(0.15, max(0.085, (b.b_mm / 1000.0) / 2.0))
            for b in active_beams
        }
        beam_by_id = {b.beam_id: b for b in report.beam_items if b.story_index == st_idx}

        # 1. Đường trục mảnh (nét chấm gạch bên dưới dầm)
        gx, gy = [], []
        for x in x_coords:
            gx.extend([x, x, None])
            gy.extend([y_min_all - pad * 0.18, y_max_all + pad * 0.18, None])
        for y in y_coords:
            gx.extend([-pad * 0.18, max_x + pad * 0.18, None])
            gy.extend([y, y, None])
        fig.add_trace(
            go.Scatter(
                x=gx,
                y=gy,
                mode="lines",
                line=dict(color=axis_c, width=0.85, dash="dashdot"),
                showlegend=False,
                hoverinfo="skip",
            )
        )

        # 2. Gạch sọc phân tải, đường phân giác 45° / sống giữa, mũi tên hướng truyền & ô Trống
        hatch_x: List[float | None] = []
        hatch_y: List[float | None] = []
        diag_x: List[float | None] = []
        diag_y: List[float | None] = []
        arr_x: List[float | None] = []
        arr_y: List[float | None] = []
        void_x: List[float | None] = []
        void_y: List[float | None] = []
        dim_x: List[float | None] = []
        dim_y: List[float | None] = []

        hatch_step = max(0.24, min(0.36, span_ref / 34.0))
        tick_sz = pad * 0.082
        ah = max(0.11, min(0.18, span_ref * 0.015))

        def _add_rect_border(lx_arr, ly_arr, ax0, ay0, ax1, ay1) -> None:
            lx_arr.extend([ax0, ax1, ax1, ax0, ax0, None])
            ly_arr.extend([ay0, ay0, ay1, ay1, ay0, None])

        def _add_dir_arrow(x_s: float, y_s: float, x_e: float, y_e: float) -> None:
            """Vẽ 1 mũi tên chỉ hướng truyền tải từ (x_s, y_s) hướng về dầm tại (x_e, y_e)."""
            dx_a, dy_a = x_e - x_s, y_e - y_s
            l_a = float(np.hypot(dx_a, dy_a))
            if l_a <= 0.16:
                return
            ux, uy = dx_a / l_a, dy_a / l_a
            px, py = -uy, ux
            head_l = min(ah, l_a * 0.42)
            head_w = head_l * 0.55
            arr_x.extend([x_s, x_e, None, x_e - ux * head_l + px * head_w, x_e, x_e - ux * head_l - px * head_w, None])
            arr_y.extend([y_s, y_e, None, y_e - uy * head_l + py * head_w, y_e, y_e - uy * head_l - py * head_w, None])

        def _draw_subpanel_transfer(
            sx0: float,
            sy0: float,
            sx1: float,
            sy1: float,
            bot_id: str,
            top_id: str,
            left_id: str,
            right_id: str,
        ) -> Tuple[str, float]:
            """Vẽ phân vùng & mũi tên hướng truyền tải chuẩn TCVN; trả về (nhãn chế độ ngắn, tỷ số r)."""
            bot_ok = bot_id in active_edge_ids
            top_ok = top_id in active_edge_ids
            left_ok = left_id in active_edge_ids
            right_ok = right_id in active_edge_ids

            lx_s = max(0.01, sx1 - sx0)
            ly_s = max(0.01, sy1 - sy0)
            r_val = round(max(lx_s, ly_s) / max(min(lx_s, ly_s), 1e-6), 2)
            sp_mode, a_bot, a_top, a_left, a_right = classify_and_split_panel(
                lx_s, ly_s, bot_ok=bot_ok, top_ok=top_ok, left_ok=left_ok, right_ok=right_ok
            )

            ix0 = sx0 + (beam_hw_map.get(left_id, 0.0) if left_ok else 0.0)
            ix1 = sx1 - (beam_hw_map.get(right_id, 0.0) if right_ok else 0.0)
            iy0 = sy0 + (beam_hw_map.get(bot_id, 0.0) if bot_ok else 0.0)
            iy1 = sy1 - (beam_hw_map.get(top_id, 0.0) if top_ok else 0.0)
            w_in = ix1 - ix0
            h_in = iy1 - iy0
            if w_in <= 0.08 or h_in <= 0.08:
                return "2P", r_val

            cx, cy = 0.5 * (ix0 + ix1), 0.5 * (iy0 + iy1)

            # 1) CÔNG XÔN 1 CẠNH (100% tải truyền 1 chiều thẳng về dầm đỡ duy nhất)
            if sp_mode == "Công xôn (1 cạnh)":
                if a_bot > 0 or a_top > 0:
                    x_cur = ix0 + hatch_step
                    while x_cur < ix1 - 0.04:
                        hatch_x.extend([x_cur, x_cur, None])
                        hatch_y.extend([iy0, iy1, None])
                        x_cur += hatch_step
                    for f_pos in (0.28, 0.72):
                        ax_p = ix0 + f_pos * w_in
                        if a_bot > 0:
                            _add_dir_arrow(ax_p, iy1 - 0.14 * h_in, ax_p, iy0 + 0.06)
                        else:
                            _add_dir_arrow(ax_p, iy0 + 0.14 * h_in, ax_p, iy1 - 0.06)
                else:
                    y_cur = iy0 + hatch_step
                    while y_cur < iy1 - 0.04:
                        hatch_x.extend([ix0, ix1, None])
                        hatch_y.extend([y_cur, y_cur, None])
                        y_cur += hatch_step
                    for f_pos in (0.28, 0.72):
                        ay_p = iy0 + f_pos * h_in
                        if a_left > 0:
                            _add_dir_arrow(ix1 - 0.14 * w_in, ay_p, ix0 + 0.06, ay_p)
                        else:
                            _add_dir_arrow(ix0 + 0.14 * w_in, ay_p, ix1 - 0.06, ay_p)
                return "Công xôn", r_val

            # 2) SÀN 1 PHƯƠNG (r > 2 hoặc chỉ có 2 dầm đối diện đỡ)
            if sp_mode == "1 phương":
                if a_bot > 0 and a_top > 0:
                    # Truyền theo phương Y về 2 dầm phương X (trên & dưới)
                    diag_x.extend([ix0, ix1, None])
                    diag_y.extend([cy, cy, None])
                    x_cur = ix0 + hatch_step
                    while x_cur < ix1 - 0.04:
                        hatch_x.extend([x_cur, x_cur, None])
                        hatch_y.extend([iy0, iy1, None])
                        x_cur += hatch_step
                    for f_pos in (0.25, 0.75):
                        ax_p = ix0 + f_pos * w_in
                        _add_dir_arrow(ax_p, cy - 0.06, ax_p, iy0 + 0.06)
                        _add_dir_arrow(ax_p, cy + 0.06, ax_p, iy1 - 0.06)
                else:
                    # Truyền theo phương X về 2 dầm phương Y (trái & phải)
                    diag_x.extend([cx, cx, None])
                    diag_y.extend([iy0, iy1, None])
                    y_cur = iy0 + hatch_step
                    while y_cur < iy1 - 0.04:
                        hatch_x.extend([ix0, ix1, None])
                        hatch_y.extend([y_cur, y_cur, None])
                        y_cur += hatch_step
                    for f_pos in (0.25, 0.75):
                        ay_p = iy0 + f_pos * h_in
                        _add_dir_arrow(cx - 0.06, ay_p, ix0 + 0.06, ay_p)
                        _add_dir_arrow(cx + 0.06, ay_p, ix1 - 0.06, ay_p)
                return "1P", r_val

            # 3) SÀN 2 PHƯƠNG — 3 CẠNH ĐỠ (1 cạnh tự do)
            if sp_mode == "2 phương (3 cạnh)":
                if (not top_ok) or (not bot_ok):
                    is_top_free = not top_ok
                    y_supp = iy0 if is_top_free else iy1
                    y_free = iy1 if is_top_free else iy0
                    sgn = 1.0 if is_top_free else -1.0
                    h_tri = min(0.5 * w_in, h_in)
                    y_meet = y_supp + sgn * h_tri
                    if h_in >= 0.5 * w_in:
                        diag_x.extend([ix0, cx, None, ix1, cx, None, cx, cx, None])
                        diag_y.extend([y_supp, y_meet, None, y_supp, y_meet, None, y_meet, y_free, None])
                    else:
                        diag_x.extend([ix0, ix0 + h_in, None, ix1, ix1 - h_in, None])
                        diag_y.extend([y_supp, y_free, None, y_supp, y_free, None])
                    # Sọc đứng cho cạnh đỡ ngang
                    x_cur = ix0 + hatch_step
                    while x_cur < ix1 - 0.04:
                        lim = min(x_cur - ix0, ix1 - x_cur, h_in)
                        if lim > 0.04:
                            hatch_x.extend([x_cur, x_cur, None])
                            hatch_y.extend([y_supp, y_supp + sgn * lim, None])
                        x_cur += hatch_step
                    # Sọc ngang cho 2 cạnh đỡ đứng
                    y_cur = iy0 + hatch_step
                    while y_cur < iy1 - 0.04:
                        dy_s = abs(y_cur - y_supp)
                        lim = min(dy_s, 0.5 * w_in)
                        if lim > 0.04:
                            hatch_x.extend([ix0, ix0 + lim, None, ix1 - lim, ix1, None])
                            hatch_y.extend([y_cur, y_cur, None, y_cur, y_cur, None])
                        y_cur += hatch_step
                    _add_dir_arrow(cx, y_supp + sgn * min(0.32 * h_in, 0.30 * w_in), cx, y_supp + sgn * 0.06)
                    _add_dir_arrow(ix0 + 0.30 * w_in, cy, ix0 + 0.06, cy)
                    _add_dir_arrow(ix1 - 0.30 * w_in, cy, ix1 - 0.06, cy)
                else:
                    is_right_free = not right_ok
                    x_supp = ix0 if is_right_free else ix1
                    x_free = ix1 if is_right_free else ix0
                    sgn = 1.0 if is_right_free else -1.0
                    w_tri = min(0.5 * h_in, w_in)
                    x_meet = x_supp + sgn * w_tri
                    if w_in >= 0.5 * h_in:
                        diag_x.extend([x_supp, x_meet, None, x_supp, x_meet, None, x_meet, x_free, None])
                        diag_y.extend([iy0, cy, None, iy1, cy, None, cy, cy, None])
                    else:
                        diag_x.extend([x_supp, x_free, None, x_supp, x_free, None])
                        diag_y.extend([iy0, iy0 + w_in, None, iy1, iy1 - w_in, None])
                    y_cur = iy0 + hatch_step
                    while y_cur < iy1 - 0.04:
                        lim = min(y_cur - iy0, iy1 - y_cur, w_in)
                        if lim > 0.04:
                            hatch_x.extend([x_supp, x_supp + sgn * lim, None])
                            hatch_y.extend([y_cur, y_cur, None])
                        y_cur += hatch_step
                    x_cur = ix0 + hatch_step
                    while x_cur < ix1 - 0.04:
                        dx_s = abs(x_cur - x_supp)
                        lim = min(dx_s, 0.5 * h_in)
                        if lim > 0.04:
                            hatch_x.extend([x_cur, x_cur, None, x_cur, x_cur, None])
                            hatch_y.extend([iy0, iy0 + lim, None, iy1 - lim, iy1, None])
                        x_cur += hatch_step
                    _add_dir_arrow(x_supp + sgn * min(0.32 * w_in, 0.30 * h_in), cy, x_supp + sgn * 0.06, cy)
                    _add_dir_arrow(cx, iy0 + 0.30 * h_in, cx, iy0 + 0.06)
                    _add_dir_arrow(cx, iy1 - 0.30 * h_in, cx, iy1 - 0.06)
                return "2P-3c", r_val

            # 4) SÀN 2 PHƯƠNG — 2 CẠNH KỀ ĐỠ
            if sp_mode == "2 phương (2 cạnh kề)":
                x_c = ix0 if left_ok else ix1
                y_c = iy0 if bot_ok else iy1
                sx_d = 1.0 if left_ok else -1.0
                sy_d = 1.0 if bot_ok else -1.0
                d_min = min(w_in, h_in)
                diag_x.extend([x_c, x_c + sx_d * d_min, None])
                diag_y.extend([y_c, y_c + sy_d * d_min, None])
                _add_dir_arrow(cx, y_c + sy_d * 0.28 * h_in, cx, y_c + sy_d * 0.06)
                _add_dir_arrow(x_c + sx_d * 0.28 * w_in, cy, x_c + sx_d * 0.06, cy)
                return "2P-2c", r_val

            # 5) SÀN 2 PHƯƠNG ĐỦ 4 CẠNH (r <= 2.0): phân vùng 45° + gạch sọc + 4 mũi tên hướng về 4 dầm
            if w_in >= h_in:
                half = 0.5 * h_in
                xa = ix0 + half
                xb = ix1 - half
                diag_x.extend([ix0, xa, None, ix0, xa, None, ix1, xb, None, ix1, xb, None])
                diag_y.extend([iy0, cy, None, iy1, cy, None, iy0, cy, None, iy1, cy, None])
                if xb > xa + 1e-4:
                    diag_x.extend([xa, xb, None])
                    diag_y.extend([cy, cy, None])

                x_cur = ix0 + hatch_step
                while x_cur < ix1 - 0.04:
                    lim = min(x_cur - ix0, ix1 - x_cur, half)
                    if lim > 0.04:
                        hatch_x.extend([x_cur, x_cur, None, x_cur, x_cur, None])
                        hatch_y.extend([iy0, iy0 + lim, None, iy1 - lim, iy1, None])
                    x_cur += hatch_step

                y_cur = iy0 + hatch_step
                while y_cur < iy1 - 0.04:
                    d_e = min(y_cur - iy0, iy1 - y_cur)
                    if d_e > 0.04:
                        hatch_x.extend([ix0, ix0 + d_e, None, ix1 - d_e, ix1, None])
                        hatch_y.extend([y_cur, y_cur, None, y_cur, y_cur, None])
                    y_cur += hatch_step

                _add_dir_arrow(cx, iy0 + 0.34 * h_in, cx, iy0 + 0.14 * h_in)
                _add_dir_arrow(cx, iy1 - 0.34 * h_in, cx, iy1 - 0.10 * h_in)
                _add_dir_arrow(ix0 + 0.32 * half * 2.0, cy, ix0 + 0.08 * w_in, cy)
                _add_dir_arrow(ix1 - 0.32 * half * 2.0, cy, ix1 - 0.08 * w_in, cy)
            else:
                half = 0.5 * w_in
                ya = iy0 + half
                yb = iy1 - half
                diag_x.extend([ix0, cx, None, ix1, cx, None, ix0, cx, None, ix1, cx, None])
                diag_y.extend([iy0, ya, None, iy0, ya, None, iy1, yb, None, iy1, yb, None])
                if yb > ya + 1e-4:
                    diag_x.extend([cx, cx, None])
                    diag_y.extend([ya, yb, None])

                y_cur = iy0 + hatch_step
                while y_cur < iy1 - 0.04:
                    lim = min(y_cur - iy0, iy1 - y_cur, half)
                    if lim > 0.04:
                        hatch_x.extend([ix0, ix0 + lim, None, ix1 - lim, ix1, None])
                        hatch_y.extend([y_cur, y_cur, None, y_cur, y_cur, None])
                    y_cur += hatch_step

                x_cur = ix0 + hatch_step
                while x_cur < ix1 - 0.04:
                    d_e = min(x_cur - ix0, ix1 - x_cur)
                    if d_e > 0.04:
                        hatch_x.extend([x_cur, x_cur, None, x_cur, x_cur, None])
                        hatch_y.extend([iy0, iy0 + d_e, None, iy1 - d_e, iy1, None])
                    x_cur += hatch_step

                _add_dir_arrow(ix0 + 0.34 * w_in, cy, ix0 + 0.10 * w_in, cy)
                _add_dir_arrow(ix1 - 0.34 * w_in, cy, ix1 - 0.10 * w_in, cy)
                _add_dir_arrow(cx, iy0 + 0.34 * half * 2.0, cx, iy0 + 0.14 * h_in)
                _add_dir_arrow(cx, iy1 - 0.34 * half * 2.0, cx, iy1 - 0.10 * h_in)

            return "2P", r_val

        slab_by_bay = {
            s.bay_key: s
            for s in report.slab_items
            if s.story_index == st_idx and s.sub_type != "Cầu thang" and not s.bay_key.startswith("BC-")
        }
        stair_by_bay = {
            s.bay_key: s
            for s in report.slab_items
            if s.story_index == st_idx and s.sub_type == "Cầu thang"
        }
        stair_cad_x: List[float | None] = []
        stair_cad_y: List[float | None] = []

        main_cnt = 0
        roof_cnt = 0
        for ix, lx in enumerate(info.grid.x_spans_m):
            for iy, ly in enumerate(info.grid.y_spans_m):
                x0, x1 = x_coords[ix], x_coords[ix + 1]
                y0, y1 = y_coords[iy], y_coords[iy + 1]
                bay_key = f"{ix}-{iy}"
                mode = info.get_bay_mode(story, ix, iy)
                sw_rect = info.get_stairwell_rect_in_bay(st_idx, ix, iy)
                b_bot = f"BX-{info.grid.y_labels[iy]}-{ix}"
                b_top = f"BX-{info.grid.y_labels[iy + 1]}-{ix}"
                b_left = f"BY-{info.grid.x_labels[ix]}-{iy}"
                b_right = f"BY-{info.grid.x_labels[ix + 1]}-{iy}"

                if mode == "Trống" and sw_rect is None:
                    vx0 = x0 + beam_hw_map.get(b_left, 0.0)
                    vx1 = x1 - beam_hw_map.get(b_right, 0.0)
                    vy0 = y0 + beam_hw_map.get(b_bot, 0.0)
                    vy1 = y1 - beam_hw_map.get(b_top, 0.0)
                    if vx1 > vx0 + 0.05 and vy1 > vy0 + 0.05:
                        void_x.extend([vx0, vx1, None, vx0, vx1, None])
                        void_y.extend([vy0, vy1, None, vy1, vy0, None])
                    continue

                full_stair = False
                if sw_rect is not None:
                    sx0, sy0, sx1, sy1 = sw_rect
                    sw_a = max(0.0, (sx1 - sx0) * (sy1 - sy0))
                    full_stair = (mode == "Cầu thang") or (sw_a >= 0.95 * lx * ly)
                    _append_stairwell_tread_lines(stair_cad_x, stair_cad_y, sx0, sy0, sx1, sy1, info.stairwell.span_direction, getattr(info.stairwell, "stair_type_code", "2_ve_chu_U"))
                    cx_st, cy_st = 0.5 * (sx0 + sx1), 0.5 * (sy0 + sy1)
                    sw_dir = str(info.stairwell.span_direction or "Y").upper()
                    sw_tc = str(getattr(info.stairwell, "stair_type_code", "2_ve_chu_U") or "2_ve_chu_U")
                    sw_tag = _stair_short_tag(sw_tc)
                    if sw_tc in ("2_ve_chu_L", "3_ve_chu_U"):
                        _add_dir_arrow(cx_st, cy_st - 0.06, cx_st, sy0 + 0.12)
                        _add_dir_arrow(cx_st, cy_st + 0.06, cx_st, sy1 - 0.12)
                        _add_dir_arrow(cx_st - 0.06, cy_st, sx0 + 0.12, cy_st)
                        _add_dir_arrow(cx_st + 0.06, cy_st, sx1 - 0.12, cy_st)
                        st_mode_txt = f"{sw_tag} (2P biên)"
                    elif sw_dir == "Y":
                        _add_dir_arrow(cx_st, cy_st - 0.06, cx_st, sy0 + 0.12)
                        _add_dir_arrow(cx_st, cy_st + 0.06, cx_st, sy1 - 0.12)
                        st_mode_txt = f"{sw_tag} (1P dọc Y)"
                    else:
                        _add_dir_arrow(cx_st - 0.06, cy_st, sx0 + 0.12, cy_st)
                        _add_dir_arrow(cx_st + 0.06, cy_st, sx1 - 0.12, cy_st)
                        st_mode_txt = f"{sw_tag} (1P dọc X)"
                    st_it = stair_by_bay.get(bay_key)
                    st_q = ((st_it.gd_kN_m2 + st_it.qd_kN_m2) if is_des else (st_it.gk_kN_m2 + st_it.qk_kN_m2)) if st_it else 0.0
                    st_lbl = f"<b>THANG</b><br>{st_mode_txt}<br>{st_q:.1f} kN/m²" if (show_load_values and st_q > 0) else f"<b>THANG</b><br>{st_mode_txt}"
                    fig.add_annotation(
                        x=cx_st, y=cy_st, text=st_lbl, showarrow=False,
                        bgcolor=lbl_bg, bordercolor="#A855F7", borderwidth=1.0, borderpad=2.5,
                        font=dict(family="Consolas, Segoe UI, sans-serif", size=8.8, color="#E9D5FF" if dark_bg else "#6B21A8"),
                    )

                if full_stair or mode == "Trống":
                    continue

                if mode == "Sân thượng":
                    roof_cnt += 1
                    base_tag = make_slab_panel_id(mode, roof_cnt)
                else:
                    main_cnt += 1
                    base_tag = make_slab_panel_id(mode, main_cnt)

                s_item = slab_by_bay.get(bay_key)
                subpanels = build_bay_subpanels(info, story, ix, iy)
                q_m2 = (
                    ((s_item.gd_kN_m2 + s_item.qd_kN_m2) if is_des else (s_item.gk_kN_m2 + s_item.qk_kN_m2))
                    if s_item is not None
                    else 0.0
                )

                for sp_i, sp in enumerate(subpanels):
                    mode_tag, r_sp = _draw_subpanel_transfer(
                        sp["x0"], sp["y0"], sp["x1"], sp["y1"],
                        sp["bot_id"], sp["top_id"], sp["left_id"], sp["right_id"],
                    )
                    sp_lbl = base_tag if len(subpanels) == 1 else f"{base_tag}.{sp_i + 1}"
                    mode_line = f"{mode_tag} (r={r_sp:.2f})" if mode_tag in ("1P", "2P") else mode_tag
                    txt_slab = (
                        f"<b>{sp_lbl}</b><br>{mode_line}<br>{q_m2:.1f} kN/m²"
                        if (show_load_values and q_m2 > 0)
                        else f"<b>{sp_lbl}</b><br>{mode_line}"
                    )
                    lx_p, ly_p = _label_center_avoiding_stairwell(sp["x0"], sp["y0"], sp["x1"], sp["y1"], sw_rect)
                    fig.add_annotation(
                        x=lx_p, y=ly_p, text=txt_slab, showarrow=False,
                        bgcolor=lbl_bg,
                        bordercolor=arrow_c if mode_tag == "1P" else ("rgba(148,163,184,0.35)" if dark_bg else "#CBD5E1"),
                        borderwidth=1.0 if mode_tag == "1P" else 0.7,
                        borderpad=3,
                        font=dict(family="Consolas, Segoe UI, sans-serif", size=9.6, color=ink_c),
                    )

                if len(subpanels) > 1:
                    uniq_xs = sorted({round(sp["x0"], 4) for sp in subpanels} | {round(sp["x1"], 4) for sp in subpanels})
                    uniq_ys = sorted({round(sp["y0"], 4) for sp in subpanels} | {round(sp["y1"], 4) for sp in subpanels})
                    if len(uniq_xs) > 2:
                        y_sub_dim = y0 - pad * 0.24 if iy == 0 else y1 - 0.22
                        for k_i in range(len(uniq_xs) - 1):
                            _append_cad_dim_h(dim_x, dim_y, fig, uniq_xs[k_i], uniq_xs[k_i + 1], y_sub_dim, y0 if iy == 0 else y1, tick_sz * 0.75, dim_c, font_size=9.0)
                    if len(uniq_ys) > 2:
                        x_sub_dim = x1 - 0.28
                        for k_j in range(len(uniq_ys) - 1):
                            _append_cad_dim_v(dim_x, dim_y, fig, uniq_ys[k_j], uniq_ys[k_j + 1], x_sub_dim, x1 - 0.12, tick_sz * 0.75, dim_c, font_size=9.0)

        if stair_cad_x:
            fig.add_trace(
                go.Scatter(
                    x=stair_cad_x, y=stair_cad_y, mode="lines",
                    line=dict(color="#C084FC" if dark_bg else "#7E22CE", width=1.25),
                    name="Ô Cầu thang bộ", hoverinfo="skip",
                )
            )

        # 3. Ban công mặt tiền & mặt hậu — Công xôn 100% truyền về 1 dầm biên (không kẻ đường chia giữa)
        bc_defs = []
        if fc > 0:
            bc_defs.append(("BC-Truoc", -fc, 0.0, 0, True))
        if rc > 0:
            bc_defs.append(("BC-Sau", max_y, max_y + rc, len(info.grid.y_labels) - 1, False))

        for bc_tag, y_s, y_e, y_lbl_i, is_front in bc_defs:
            y_lbl_e = info.grid.y_labels[y_lbl_i]
            edge_hw = max((beam_hw_map.get(f"BX-{y_lbl_e}-{ix}", 0.0) for ix in range(len(info.grid.x_spans_m))), default=0.09)
            in_y0 = y_s + 0.05 if is_front else y_s + edge_hw
            in_y1 = y_e - edge_hw if is_front else y_e - 0.05
            _add_rect_border(diag_x, diag_y, 0.0, y_s, max_x, y_e)
            if in_y1 > in_y0 + 0.05:
                x_cur = 0.08 + hatch_step
                while x_cur < max_x - 0.06:
                    hatch_x.extend([x_cur, x_cur, None])
                    hatch_y.extend([in_y0, in_y1, None])
                    x_cur += hatch_step
                for f_pos in (0.22, 0.78):
                    ax_bc = f_pos * max_x
                    if is_front:
                        _add_dir_arrow(ax_bc, in_y0 + 0.06, ax_bc, in_y1 - 0.03)
                    else:
                        _add_dir_arrow(ax_bc, in_y1 - 0.06, ax_bc, in_y0 + 0.03)
            fig.add_annotation(
                x=0.5 * max_x,
                y=0.5 * (y_s + y_e),
                text=f"<b>{bc_tag}</b> (Công xôn)",
                showarrow=False,
                bgcolor=lbl_bg,
                borderpad=2,
                font=dict(family="Times New Roman, Georgia, serif", size=9.6, color=ink_c),
            )

        if hatch_x:
            fig.add_trace(
                go.Scatter(
                    x=hatch_x,
                    y=hatch_y,
                    mode="lines",
                    line=dict(color=hatch_c, width=0.9),
                    name="Hướng gạch truyền tải (Sàn → Dầm)",
                    hoverinfo="skip",
                )
            )
        if diag_x:
            fig.add_trace(
                go.Scatter(
                    x=diag_x,
                    y=diag_y,
                    mode="lines",
                    line=dict(color=ink_c, width=1.3),
                    name="Đường phân vùng 45° / 1 phương",
                    hoverinfo="skip",
                )
            )
        if arr_x:
            fig.add_trace(
                go.Scatter(
                    x=arr_x,
                    y=arr_y,
                    mode="lines",
                    line=dict(color=arrow_c, width=1.75),
                    name="Mũi tên hướng truyền tải (1P / 2P / CX)",
                    hoverinfo="skip",
                )
            )
        if void_x:
            fig.add_trace(
                go.Scatter(
                    x=void_x,
                    y=void_y,
                    mode="lines",
                    line=dict(color=void_c, width=1.15, dash="dash"),
                    name="Ô trống / Thông tầng",
                    hoverinfo="skip",
                )
            )

        # 4. Hệ Dầm 2 nét (gộp toàn bộ DC + DD + DP đang bật vào 1 trace) & đặt nhãn không chồng chữ
        bm_px: List[float | None] = []
        bm_py: List[float | None] = []
        bm_ht: List[str] = []

        for bm in active_beams:
            dx, dy = bm.x2_m - bm.x1_m, bm.y2_m - bm.y1_m
            L = float(np.hypot(dx, dy))
            if L <= 1e-4:
                continue
            hw = beam_hw_map[bm.beam_id]
            nx_u, ny_u = -dy / L, dx / L
            px = [
                bm.x1_m + nx_u * hw,
                bm.x2_m + nx_u * hw,
                bm.x2_m - nx_u * hw,
                bm.x1_m - nx_u * hw,
                bm.x1_m + nx_u * hw,
            ]
            py = [
                bm.y1_m + ny_u * hw,
                bm.y2_m + ny_u * hw,
                bm.y2_m - ny_u * hw,
                bm.y1_m - ny_u * hw,
                bm.y1_m + ny_u * hw,
            ]
            b_it = beam_by_id.get(bm.beam_id)
            if b_it is not None:
                w_val = b_it.total_line_des_kN_m if is_des else b_it.total_line_std_kN_m
                p_tot = b_it.total_des_kN if is_des else b_it.total_std_kN
                htxt = f"<b>{b_it.full_id}</b> ({b_it.b_mm}×{b_it.h_mm})<br>q = {w_val:.2f} kN/m | Tổng = {p_tot:.1f} kN"
            else:
                w_val = 0.0
                htxt = f"<b>{bm.label}</b> ({bm.b_mm}×{bm.h_mm})"

            bm_px.extend(px + [None])
            bm_py.extend(py + [None])
            bm_ht.extend([htxt] * 5 + [""])

            lx_pos, ly_pos, xs_px, ys_px, txt_angle = _calc_beam_label_outside(
                bm.x1_m, bm.y1_m, bm.x2_m, bm.y2_m, hw, max_x, max_y, fc=fc, rc=rc, pixel_shift=12
            )
            bm_txt = f"{bm.label} ({w_val:.1f})" if (show_load_values and w_val > 0) else bm.label
            fig.add_annotation(
                x=lx_pos,
                y=ly_pos,
                xshift=xs_px,
                yshift=ys_px,
                text=bm_txt,
                textangle=txt_angle,
                showarrow=False,
                bgcolor="rgba(0,0,0,0)" if abs(bm.x2_m - bm.x1_m) < abs(bm.y2_m - bm.y1_m) else lbl_bg,
                borderpad=1.0,
                font=dict(family="Consolas, Segoe UI, sans-serif", size=9.0, color=beam_txt_c),
            )

        if bm_px:
            fig.add_trace(
                go.Scatter(
                    x=bm_px,
                    y=bm_py,
                    mode="lines",
                    fill="toself",
                    fillcolor=beam_fill,
                    line=dict(color=beam_line_c, width=1.85),
                    name="Hệ Dầm (DC / DD / DP)",
                    hovertext=bm_ht,
                    hoverinfo="text",
                    hoveron="fills+points",
                )
            )

        # 5. Cột tô đặc đúng tiết diện từng trục (1 trace đa giác + 1 trace hover)
        col_px: List[float | None] = []
        col_py: List[float | None] = []
        col_mx: List[float] = []
        col_my: List[float] = []
        col_ht: List[str] = []
        col_by_ax_all = {c.axis_id: c for c in report.column_story_items if c.story_index == st_idx}

        for x, xl in zip(x_coords, info.grid.x_labels):
            for y, yl in zip(y_coords, info.grid.y_labels):
                ax = make_column_axis_id(xl, yl)
                cb_mm, ch_mm = info.get_column_section_mm(story, ax)
                hx = max(0.125, (ch_mm / 1000.0) / 2.0)
                hy = max(0.125, (cb_mm / 1000.0) / 2.0)
                _add_rect_border(col_px, col_py, x - hx, y - hy, x + hx, y + hy)
                col_mx.append(x)
                col_my.append(y)
                c_it = col_by_ax_all.get(ax)
                if c_it:
                    col_ht.append(
                        f"<b>{c_it.col_full_id}</b> ({cb_mm}×{ch_mm} mm, {c_it.position_type})<br>"
                        f"N_tc = {c_it.cum_std_kN:.1f} kN | N_tt = {c_it.cum_des_kN:.1f} kN"
                    )
                else:
                    col_ht.append(f"<b>Cột {ax}</b> ({cb_mm}×{ch_mm} mm)")

        if col_px:
            fig.add_trace(
                go.Scatter(
                    x=col_px,
                    y=col_py,
                    mode="lines",
                    fill="toself",
                    fillcolor=col_fill,
                    line=dict(color=col_line_c, width=1.2),
                    name="Cột BTCT",
                    hoverinfo="skip",
                )
            )
            fig.add_trace(
                go.Scatter(
                    x=col_mx,
                    y=col_my,
                    mode="markers",
                    marker=dict(size=10, color="rgba(0,0,0,0)"),
                    showlegend=False,
                    hovertext=col_ht,
                    hoverinfo="text",
                )
            )

        # 6. Chuỗi đường kích thước CAD (mm) & Ký hiệu trục tròn có gạch tâm (đẩy thoáng khỏi nhãn dầm biên)
        y_dim_top = y_max_all + pad * 0.62
        for i in range(len(info.grid.x_spans_m)):
            _append_cad_dim_h(dim_x, dim_y, fig, x_coords[i], x_coords[i + 1], y_dim_top, y_max_all + 0.14, tick_sz, dim_c)

        x_dim_left = -pad * 0.68
        if fc > 0:
            _append_cad_dim_v(dim_x, dim_y, fig, -fc, 0.0, x_dim_left, -0.10, tick_sz, dim_c)
        for j in range(len(info.grid.y_spans_m)):
            _append_cad_dim_v(dim_x, dim_y, fig, y_coords[j], y_coords[j + 1], x_dim_left, -0.10, tick_sz, dim_c)
        if rc > 0:
            _append_cad_dim_v(dim_x, dim_y, fig, max_y, max_y + rc, x_dim_left, -0.10, tick_sz, dim_c)

        x_dim_right = max_x + pad * 0.66
        for j in range(len(info.grid.y_spans_m)):
            _append_cad_dim_v(dim_x, dim_y, fig, y_coords[j], y_coords[j + 1], x_dim_right, max_x + 0.10, tick_sz, dim_c)

        r_bub = min(0.36, max(0.22, span_ref * 0.034))
        y_bub_bot = y_min_all - pad * 0.84
        for x, xl in zip(x_coords, info.grid.x_labels):
            _append_cad_axis_bubble(dim_x, dim_y, fig, x, y_bub_bot, r_bub, xl, dim_c)

        x_bub_right = max_x + pad * 1.16
        for y, yl in zip(y_coords, info.grid.y_labels):
            _append_cad_axis_bubble(dim_x, dim_y, fig, x_bub_right, y, r_bub, yl, dim_c)

        if dim_x:
            fig.add_trace(
                go.Scatter(
                    x=dim_x,
                    y=dim_y,
                    mode="lines",
                    line=dict(color=dim_c, width=0.95),
                    showlegend=False,
                    hoverinfo="skip",
                )
            )

        from models.project_model import get_story_slab_level_name
        slab_lvl = get_story_slab_level_name(info.stories, st_idx)
        st_tag_lbl = "TTGH1 - ULS" if is_des else "TTGH2 - SLS"
        title_str = f"Mặt bằng Truyền tải 2D — {slab_lvl} ({st_tag_lbl})"
        apply_high_contrast_theme(
            fig,
            title_str,
            height=height,
            dark_bg=dark_bg,
            uirevision=f"lt-plan-cad-s{st_idx}-{max_x:.2f}x{max_y:.2f}-{load_state}-{int(dark_bg)}-{int(show_load_values)}",
        )
        fig.update_layout(
            title=dict(text=title_str, x=0.015, xanchor="left", y=0.97, font=dict(size=13.5)),
            margin=dict(l=12, r=12, t=54, b=16),
            hovermode="closest",
            hoverdistance=32,
        )
        if not dark_bg:
            fig.update_layout(plot_bgcolor="#FFFFFF")
        fig.update_xaxes(range=[-pad * 1.15, max_x + pad * 1.56], visible=False, scaleanchor="y", scaleratio=1)
        fig.update_yaxes(range=[y_min_all - pad * 1.24, y_max_all + pad * 1.06], visible=False)
        return fig

    # =========================================================================
    # CHẾ ĐỘ 2: DIỆN TÍCH TRUYỀN TẢI & LỰC DỌC CỘNG DỒN VỀ TỪNG CỘT
    # =========================================================================
    axis_c = "#475569" if dark_bg else "#94A3B8"
    axis_bg = "#2563EB" if dark_bg else "#1D4ED8"
    col_fill = "#F8FAFC" if dark_bg else "#0F172A"
    col_line = "#0F172A" if dark_bg else "#FFFFFF"
    dim_bg = "#1E293B" if dark_bg else "#FFFFFF"
    dim_txt = "#F8FAFC" if dark_bg else "#0F172A"
    dim_border = "#64748B" if dark_bg else "#94A3B8"

    gx, gy = [], []
    for x, label in zip(x_coords, info.grid.x_labels):
        gx.extend([x, x, None])
        gy.extend([y_min_all - pad * 0.4, y_max_all + pad * 0.4, None])
        fig.add_annotation(
            x=x,
            y=y_max_all + pad * 0.68,
            text=f"<b>{label}</b>",
            showarrow=False,
            bgcolor=axis_bg,
            bordercolor="#60A5FA" if dark_bg else "#1E40AF",
            borderwidth=1.8,
            borderpad=3,
            font=dict(size=11, color="#FFFFFF"),
        )
    for y, label in zip(y_coords, info.grid.y_labels):
        gx.extend([-pad * 0.4, max_x + pad * 0.4, None])
        gy.extend([y, y, None])
        fig.add_annotation(
            x=-pad * 0.72,
            y=y,
            text=f"<b>{label}</b>",
            showarrow=False,
            bgcolor=axis_bg,
            bordercolor="#60A5FA" if dark_bg else "#1E40AF",
            borderwidth=1.8,
            borderpad=3,
            font=dict(size=11, color="#FFFFFF"),
        )
    fig.add_trace(
        go.Scatter(
            x=gx,
            y=gy,
            mode="lines",
            line=dict(color=axis_c, width=1.1, dash="dashdot"),
            showlegend=False,
            hoverinfo="skip",
        )
    )

    col_by_ax = {c.axis_id: c for c in report.column_story_items if c.story_index == st_idx}
    pos_colors = (
        {
            "Cột góc": ("rgba(245, 158, 11, 0.25)", "#FBBF24"),
            "Cột biên": ("rgba(16, 185, 129, 0.25)", "#34D399"),
            "Cột giữa": ("rgba(239, 68, 68, 0.28)", "#F87171"),
        }
        if dark_bg
        else {
            "Cột góc": ("rgba(254, 243, 199, 0.78)", "#D97706"),
            "Cột biên": ("rgba(209, 250, 229, 0.78)", "#059669"),
            "Cột giữa": ("rgba(254, 226, 226, 0.80)", "#DC2626"),
        }
    )
    nx, ny = len(x_coords), len(y_coords)
    for ix, xl in enumerate(info.grid.x_labels):
        x_l = x_coords[ix] - (info.grid.x_spans_m[ix - 1] / 2.0 if ix > 0 else 0.0)
        x_r = x_coords[ix] + (info.grid.x_spans_m[ix] / 2.0 if ix < nx - 1 else 0.0)
        for iy, yl in enumerate(info.grid.y_labels):
            y_b = y_coords[iy] - (info.grid.y_spans_m[iy - 1] / 2.0 if iy > 0 else fc)
            y_t = y_coords[iy] + (info.grid.y_spans_m[iy] / 2.0 if iy < ny - 1 else rc)
            ax = f"{xl}-{yl}"
            c_it = col_by_ax.get(ax)
            if c_it is None:
                continue
            fill_c, brd_c = pos_colors.get(c_it.position_type, pos_colors["Cột biên"])
            fig.add_shape(
                type="rect",
                x0=x_l, y0=y_b, x1=x_r, y1=y_t,
                fillcolor=fill_c,
                line=dict(color=brd_c, width=1.6, dash="dot"),
                layer="below",
            )
            n_cum = c_it.cum_des_kN if is_des else c_it.cum_std_kN
            n_del = c_it.delta_des_kN if is_des else c_it.delta_std_kN
            fig.add_annotation(
                x=(x_l + x_r) / 2.0,
                y=(y_b + y_t) / 2.0,
                text=f"<b>{ax}</b><br>A={c_it.trib_area_story_m2:.1f}m²<br>ΔN={n_del:.0f} | N={n_cum:.0f}kN",
                showarrow=False,
                bgcolor="rgba(15, 23, 42, 0.86)" if dark_bg else "rgba(255, 255, 255, 0.90)",
                bordercolor=brd_c,
                borderwidth=1.0,
                font=dict(size=8.8, color="#F8FAFC" if dark_bg else "#0F172A"),
            )

    col_x, col_y, col_txt = [], [], []
    for x, xl in zip(x_coords, info.grid.x_labels):
        for y, yl in zip(y_coords, info.grid.y_labels):
            ax = f"{xl}-{yl}"
            c_it = col_by_ax.get(ax)
            col_x.append(x)
            col_y.append(y)
            if c_it:
                col_txt.append(
                    f"{c_it.col_full_id} ({c_it.position_type})<br>"
                    f"N_tc = {c_it.cum_std_kN:.1f} kN | N_tt = {c_it.cum_des_kN:.1f} kN"
                )
            else:
                col_txt.append(f"Cột {ax}")
    fig.add_trace(
        go.Scatter(
            x=col_x,
            y=col_y,
            mode="markers",
            marker=dict(symbol="square", size=11, color=col_fill, line=dict(color=col_line, width=1.5)),
            name="Cột",
            hovertext=col_txt,
            hoverinfo="text",
        )
    )

    for i, span in enumerate(info.grid.x_spans_m):
        fig.add_annotation(
            x=(x_coords[i] + x_coords[i + 1]) / 2.0,
            y=y_min_all - pad * 0.68,
            text=f"<b>{span:.2f} m</b>",
            showarrow=False,
            bgcolor=dim_bg,
            bordercolor=dim_border,
            borderwidth=1,
            borderpad=2.5,
            font=dict(size=10.5, color=dim_txt),
        )
    for i, span in enumerate(info.grid.y_spans_m):
        fig.add_annotation(
            x=max_x + pad * 0.78,
            y=(y_coords[i] + y_coords[i + 1]) / 2.0,
            text=f"<b>{span:.2f} m</b>",
            showarrow=False,
            bgcolor=dim_bg,
            bordercolor=dim_border,
            borderwidth=1,
            borderpad=2.5,
            font=dict(size=10.5, color=dim_txt),
        )

    from models.project_model import get_story_slab_level_name
    slab_lvl = get_story_slab_level_name(info.stories, st_idx)
    st_tag_lbl = "TTGH1 - ULS" if is_des else "TTGH2 - SLS"
    title_str = f"Diện truyền tải & Lực dọc về Cột — {slab_lvl} ({st_tag_lbl})"
    apply_high_contrast_theme(
        fig,
        title_str,
        height=height,
        dark_bg=dark_bg,
        uirevision=f"lt-plan-s{st_idx}-{max_x:.2f}x{max_y:.2f}-{view_mode}-{load_state}-{int(dark_bg)}",
    )
    fig.update_layout(
        title=dict(text=title_str, x=0.015, xanchor="left", y=0.97, font=dict(size=13.5)),
        margin=dict(l=12, r=12, t=54, b=16),
        hovermode="closest",
        hoverdistance=32,
    )
    fig.update_xaxes(range=[-pad * 1.35, max_x + pad * 1.55], visible=False, scaleanchor="y", scaleratio=1)
    fig.update_yaxes(range=[y_min_all - pad * 1.25, y_max_all + pad * 1.25], visible=False)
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
