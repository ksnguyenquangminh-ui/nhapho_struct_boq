"""
utils/layered_plan_2d.py (Facade tương thích ngược 100%)
Bản vẽ mặt bằng 2D tách lớp riêng cho từng tab của Bước 1 (Cột, Dầm, Sàn, Cầu thang)
và bản vẽ Phần ngầm phong cách AutoCAD theo TCVN (Móng - Giằng móng - Đà kiềng).
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Sequence, Tuple
import plotly.graph_objects as go

from models.substructure_model import (
    ResolvedSubstructure,
    default_x_labels,
    default_y_labels,
)
from utils.layered_plan_primitives import (  # noqa: F401
    CAD_AXIS_BUBBLE_BG,
    CAD_AXIS_BUBBLE_LINE,
    CAD_BEAM_FILL,
    CAD_BEAM_LINE,
    CAD_BG,
    CAD_COL_FILL,
    CAD_COL_LINE,
    CAD_DIM,
    CAD_FOOTING_FILL,
    CAD_FOOTING_LINE,
    CAD_GRID,
    CAD_GRID_FAINT,
    CAD_PILE_LINE,
    CAD_PLINTH_FILL,
    CAD_PLINTH_LINE,
    CAD_SLAB_FILL,
    CAD_SLAB_LINE,
    CAD_STAIR_FILL,
    CAD_STAIR_LINE,
    CAD_TEXT,
    CAD_TIE_FILL,
    CAD_TIE_LINE,
    _add_batched_polys,
    _add_beam_double_line,
    _add_cad_grid_and_dims,
    _add_hover_hit_points,
    _add_rect,
    _apply_cad_layout,
    _beam_cad_style,
    _cum_coords,
    _draw_stair_cad_plan,
    _fmt_elev,
)
from utils.layered_plan_substructure import (  # noqa: F401
    _add_elev_triangle_marker,
    plot_substructure_cad_tcvn,
    plot_substructure_elevation_2d,
)


def plot_layered_story_plan(
    view_mode: str,
    x_spans: Sequence[float],
    y_spans: Sequence[float],
    columns: Optional[List[Dict[str, Any]]] = None,
    beams: Optional[List[Dict[str, Any]]] = None,
    slabs: Optional[List[Dict[str, Any]]] = None,
    stair: Optional[Dict[str, Any]] = None,
    floor_label: str = "Tầng 2",
    x_labels: Optional[Sequence[str]] = None,
    y_labels: Optional[Sequence[str]] = None,
    height: int = 540,
    preview_highlight: bool = False,
) -> go.Figure:
    """
    Vẽ mặt bằng 2D tách lớp chuẩn AutoCAD / TCVN 5898:1995 cho từng sub-tab của Bước 1
    (đã gộp batch trace để chuyển tab nhanh & mượt):
    - 'column_only': Chỉ lưới trục + tiết diện, tên & kích thước cột.
    - 'beam_only'  : Mặt bằng kết cấu dầm (nét đôi chuẩn CAD, cột định vị không nhãn, nhãn dầm tách khỏi nét).
    - 'slab_only'  : Chỉ ô sàn + tên & bề dày sàn.
    - 'stair_only' : Chỉ thông số cầu thang; dầm & ô sàn vẽ nét mờ định vị, KHÔNG ghi nhãn.
    Đưa chuột vào gần bất kỳ cấu kiện nào sẽ hiển thị đầy đủ thông số kỹ thuật.
    """
    valid_modes = {"column_only", "beam_only", "slab_only", "stair_only"}
    if view_mode not in valid_modes:
        raise ValueError(f"view_mode không hợp lệ: {view_mode}. Chọn trong {valid_modes}")

    x_coords = _cum_coords(x_spans)
    y_coords = _cum_coords(y_spans)
    xl = list(x_labels) if x_labels and len(x_labels) == len(x_coords) else default_x_labels(len(x_coords))
    yl = list(y_labels) if y_labels and len(y_labels) == len(y_coords) else default_y_labels(len(y_coords))

    columns = columns or []
    beams = beams or []
    slabs = slabs or []

    fig = go.Figure()
    bounds = _add_cad_grid_and_dims(
        fig,
        x_coords,
        y_coords,
        xl,
        yl,
        faint=(view_mode != "column_only"),
        show_dims=True,
    )

    # ------------------------------------------------------------------
    # CHẾ ĐỘ 1: TAB CỘT (Chỉ cột + lưới trục) — Gộp toàn bộ cột vào 1 trace
    # ------------------------------------------------------------------
    if view_mode == "column_only":
        col_px: List[Optional[float]] = []
        col_py: List[Optional[float]] = []
        hit_x: List[float] = []
        hit_y: List[float] = []
        hit_t: List[str] = []

        for c in columns:
            cx, cy = float(c["x_m"]), float(c["y_m"])
            b_mm = int(c.get("b_mm", 200))
            h_mm = int(c.get("h_mm", 300))
            bx = float(c.get("dim_x_m") or (b_mm / 1000.0))
            hy = float(c.get("dim_y_m") or (h_mm / 1000.0))
            cname = str(c.get("name", "C1"))
            axis_id = str(c.get("axis", "") or cname.replace("C-", ""))
            role_txt = str(c.get("role", "") or "")
            dx_off = float(c.get("dx_m", 0.0) or 0.0)
            dy_off = float(c.get("dy_m", 0.0) or 0.0)
            st_h = c.get("story_height_m")
            c_grade = str(c.get("concrete_grade", "") or "")
            area_cm2 = (b_mm * h_mm) / 100.0

            h_lines = [
                f"<b>🏛️ Cột {cname}</b> (Trục {axis_id}" + (f" — {role_txt}" if role_txt else "") + ")",
                f"Tiết diện: <b>{b_mm} × {h_mm} mm</b> (A = {area_cm2:.0f} cm²)",
                f"Lệch tâm trục: <b>Δx = {dx_off*1000:+.0f} mm, Δy = {dy_off*1000:+.0f} mm</b>",
                f"Đợt cột: <b>{floor_label}</b>" + (f" | H = {float(st_h):.2f} m" if st_h is not None else ""),
            ]
            if c_grade:
                h_lines.append(f"Bê tông: {c_grade}")
            c_hover = "<br>".join(h_lines)

            x0c, x1c = cx - bx / 2.0, cx + bx / 2.0
            y0c, y1c = cy - hy / 2.0, cy + hy / 2.0
            col_px.extend([x0c, x1c, x1c, x0c, x0c, None])
            col_py.extend([y0c, y0c, y1c, y1c, y0c, None])
            hit_x.append(cx)
            hit_y.append(cy)
            hit_t.append(c_hover)

            off_tag = ""
            if abs(dx_off) > 1e-4 or abs(dy_off) > 1e-4:
                off_tag = f"<br><span style='color:#FFD43B'>Δ({dx_off*1000:+.0f},{dy_off*1000:+.0f})</span>"
            fig.add_annotation(
                x=x1c + 0.06,
                y=y1c + 0.06,
                xshift=4,
                yshift=4,
                text=f"<b>{cname}</b><br>{b_mm}x{h_mm}{off_tag}",
                xanchor="left",
                yanchor="bottom",
                showarrow=False,
                font=dict(size=10, color="#D0EBFF", family="Consolas, monospace"),
                bgcolor="rgba(0,0,0,0)",
            )

        _add_batched_polys(fig, col_px, col_py, "#FFD43B" if preview_highlight else CAD_COL_LINE, "rgba(255, 212, 59, 0.38)" if preview_highlight else CAD_COL_FILL, 2.5 if preview_highlight else 1.8, dash="dash" if preview_highlight else "solid", layer_tag="column")
        _add_hover_hit_points(fig, hit_x, hit_y, hit_t, marker_size=24)

        return _apply_cad_layout(
            fig,
            f"MẶT BẰNG ĐỊNH VỊ CỘT — {floor_label.upper()}" + (" [💡 XEM SÁNG VỊ TRÍ ĐÁNH DẤU — CHƯA XÁC NHẬN]" if preview_highlight else ""),
            bounds,
            height=height,
        )

    # ------------------------------------------------------------------
    # CHẾ ĐỘ 2: TAB DẦM (Chuẩn AutoCAD TCVN 5898:1995 — Gộp batch theo loại dầm)
    # ------------------------------------------------------------------
    if view_mode == "beam_only":
        beam_groups: Dict[Tuple[str, str, float], Tuple[List[Optional[float]], List[Optional[float]]]] = {}
        hit_x = []
        hit_y = []
        hit_t = []
        span_ref = max(max(x_coords) - min(x_coords), max(y_coords) - min(y_coords), 4.0)
        lbl_gap_m = max(0.08, min(0.22, span_ref * 0.012))

        for b in beams:
            x1, y1 = float(b["x1_m"]), float(b["y1_m"])
            x2, y2 = float(b["x2_m"]), float(b["y2_m"])
            dx, dy = x2 - x1, y2 - y1
            seg_len = math.hypot(dx, dy)
            if seg_len <= 1e-6:
                continue

            b_mm = int(b.get("b_mm", 200))
            h_mm = int(b.get("h_mm", 350))
            bname = str(b.get("name", "D1"))
            btype = str(b.get("beam_type", "") or ("Dầm phụ" if b.get("is_secondary") else "Dầm khung"))
            c_grade = str(b.get("concrete_grade", "") or "")
            length_m = float(b.get("length_m") or seg_len)

            line_col, fill_col, txt_col, lw = _beam_cad_style(b)
            half_w = max((b_mm / 1000.0) / 2.0, 0.06)
            nx, ny = -dy / seg_len, dx / seg_len

            g_key = (line_col, fill_col, lw)
            gx_b, gy_b = beam_groups.setdefault(g_key, ([], []))
            gx_b.extend([
                x1 + nx * half_w, x2 + nx * half_w,
                x2 - nx * half_w, x1 - nx * half_w,
                x1 + nx * half_w, None,
            ])
            gy_b.extend([
                y1 + ny * half_w, y2 + ny * half_w,
                y2 - ny * half_w, y1 - ny * half_w,
                y1 + ny * half_w, None,
            ])

            pos_role = str(b.get("position_role", "") or "")
            h_lines = [
                f"<b>➖ Dầm {bname}</b> ({btype}" + (f" • {pos_role}" if pos_role else "") + ")",
                f"Tiết diện: <b>{b_mm} × {h_mm} mm</b> | Nhịp L = <b>{length_m:.2f} m</b>",
                f"Mặt bằng: <b>{floor_label}</b>",
            ]
            if c_grade:
                h_lines.append(f"Bê tông: {c_grade}")
            b_hover = "<br>".join(h_lines)

            n_pts = max(5, int(math.ceil(length_m / 0.55)) + 1)
            for k in range(1, n_pts):
                t = k / float(n_pts)
                hit_x.append(x1 + dx * t)
                hit_y.append(y1 + dy * t)
                hit_t.append(b_hover)

            mx, my = (x1 + x2) / 2.0, (y1 + y2) / 2.0
            is_vert = abs(dx) < abs(dy)
            if is_vert:
                fig.add_annotation(
                    x=mx - half_w - lbl_gap_m,
                    y=my,
                    xanchor="center",
                    yanchor="middle",
                    xshift=-12,
                    text=f"<b>{bname}</b> ({b_mm}x{h_mm})",
                    textangle=-90,
                    showarrow=False,
                    font=dict(size=10, color=txt_col, family="Consolas, monospace"),
                    bgcolor="rgba(0,0,0,0)",
                )
            else:
                fig.add_annotation(
                    x=mx,
                    y=my + half_w + lbl_gap_m,
                    xanchor="center",
                    yanchor="bottom",
                    yshift=6,
                    text=f"<b>{bname}</b> ({b_mm}x{h_mm})",
                    textangle=0,
                    showarrow=False,
                    font=dict(size=10, color=txt_col, family="Consolas, monospace"),
                    bgcolor="rgba(0,0,0,0)",
                )

        for (lcol, fcol, lw), (gx_b, gy_b) in beam_groups.items():
            _add_batched_polys(fig, gx_b, gy_b, "#FFD43B" if preview_highlight else lcol, "rgba(255, 212, 59, 0.30)" if preview_highlight else fcol, 2.4 if preview_highlight else lw, dash="dash" if preview_highlight else "solid", layer_tag="beam")

        # Gộp toàn bộ cột định vị tại nút giao trục vào 1 trace duy nhất
        ctx_cx: List[Optional[float]] = []
        ctx_cy: List[Optional[float]] = []
        for c in columns:
            cx, cy = float(c["x_m"]), float(c["y_m"])
            cb = float(c.get("dim_x_m") or (int(c.get("b_mm", 200)) / 1000.0))
            ch = float(c.get("dim_y_m") or (int(c.get("h_mm", 300)) / 1000.0))
            x0c, x1c = cx - cb / 2.0, cx + cb / 2.0
            y0c, y1c = cy - ch / 2.0, cy + ch / 2.0
            ctx_cx.extend([x0c, x1c, x1c, x0c, x0c, None])
            ctx_cy.extend([y0c, y0c, y1c, y1c, y0c, None])
        _add_batched_polys(fig, ctx_cx, ctx_cy, "#74C0FC", "#1B2838", 1.4, layer_tag="context_column")

        _add_hover_hit_points(fig, hit_x, hit_y, hit_t, marker_size=16)

        return _apply_cad_layout(
            fig,
            f"MẶT BẰNG KẾT CẤU DẦM — {floor_label.upper()}" + (" [💡 XEM SÁNG VỊ TRÍ ĐÁNH DẤU — CHƯA XÁC NHẬN]" if preview_highlight else ""),
            bounds,
            height=height,
        )

    # ------------------------------------------------------------------
    # CHẾ ĐỘ 3: TAB SÀN (Gộp batch ô sàn + ban công + nét chéo)
    # ------------------------------------------------------------------
    if view_mode == "slab_only":
        reg_sx: List[Optional[float]] = []
        reg_sy: List[Optional[float]] = []
        bc_sx: List[Optional[float]] = []
        bc_sy: List[Optional[float]] = []
        diag_x: List[Optional[float]] = []
        diag_y: List[Optional[float]] = []
        hit_x = []
        hit_y = []
        hit_t = []

        for s in slabs:
            x0, y0 = float(s["x0_m"]), float(s["y0_m"])
            x1, y1 = float(s["x1_m"]), float(s["y1_m"])
            sname = str(s.get("name", "S1"))
            hs_mm = int(s.get("thickness_mm", 120))
            is_balcony = bool(s.get("is_balcony", False))
            lx_m = float(s.get("lx_m") or abs(x1 - x0))
            ly_m = float(s.get("ly_m") or abs(y1 - y0))
            area_m2 = float(s.get("area_m2") or (lx_m * ly_m))
            axis_rng = str(s.get("axis_range", "") or "")
            s_mode = str(s.get("mode", "") or ("Ban công / Ô văng" if is_balcony else "Sàn chính"))
            sys_note = str(s.get("system", "") or "")

            h_lines = [
                f"<b>🟦 Ô sàn {sname}</b> ({s_mode})",
                f"Chiều dày: <b>h = {hs_mm} mm</b>",
                f"Kích thước: <b>{lx_m:.2f} × {ly_m:.2f} m</b> (S = {area_m2:.2f} m²)",
                f"Mặt bằng: <b>{floor_label}</b>",
            ]
            if axis_rng:
                h_lines.append(f"Vị trí trục: {axis_rng}")
            if sys_note:
                h_lines.append(f"Giải pháp: {sys_note}")
            s_hover = "<br>".join(h_lines)

            if is_balcony:
                bc_sx.extend([x0, x1, x1, x0, x0, None])
                bc_sy.extend([y0, y0, y1, y1, y0, None])
            else:
                reg_sx.extend([x0, x1, x1, x0, x0, None])
                reg_sy.extend([y0, y0, y1, y1, y0, None])

            diag_x.extend([x0, x1, None, x0, x1, None])
            diag_y.extend([y0, y1, None, y1, y0, None])

            for fx in (0.22, 0.5, 0.78):
                for fy in (0.22, 0.5, 0.78):
                    hit_x.append(x0 + (x1 - x0) * fx)
                    hit_y.append(y0 + (y1 - y0) * fy)
                    hit_t.append(s_hover)

            fig.add_annotation(
                x=(x0 + x1) / 2.0,
                y=(y0 + y1) / 2.0,
                text=f"<b>{sname}</b><br>h={hs_mm}",
                showarrow=False,
                font=dict(size=11, color="#C3FAE8", family="Consolas, monospace"),
                bgcolor="rgba(11,15,20,0.72)",
                bordercolor="rgba(99, 230, 190, 0.45)",
                borderwidth=1,
            )

        _add_batched_polys(fig, reg_sx, reg_sy, "#FFD43B" if preview_highlight else CAD_SLAB_LINE, "rgba(255, 212, 59, 0.24)" if preview_highlight else CAD_SLAB_FILL, 2.3 if preview_highlight else 1.6, dash="dash" if preview_highlight else "solid", layer_tag="slab")
        _add_batched_polys(fig, bc_sx, bc_sy, "#74C0FC", "rgba(116, 192, 252, 0.16)", 1.6, dash="dash", layer_tag="slab")
        if diag_x:
            fig.add_trace(
                go.Scatter(
                    x=diag_x,
                    y=diag_y,
                    mode="lines",
                    line=dict(color="rgba(99, 230, 190, 0.25)", width=0.8, dash="dot"),
                    hoverinfo="skip",
                    showlegend=False,
                    meta={"layer": "slab_diag"},
                )
            )
        _add_hover_hit_points(fig, hit_x, hit_y, hit_t, marker_size=18)

        return _apply_cad_layout(
            fig,
            f"MẶT BẰNG Ô SÀN — {floor_label.upper()}" + (" [💡 XEM SÁNG VỊ TRÍ ĐÁNH DẤU — CHƯA XÁC NHẬN]" if preview_highlight else ""),
            bounds,
            height=height,
        )

    # ------------------------------------------------------------------
    # CHẾ ĐỘ 4: TAB CẦU THANG (Gộp toàn bộ dầm & sàn nền mờ vào 2 trace)
    # ------------------------------------------------------------------
    ctx_sx: List[Optional[float]] = []
    ctx_sy: List[Optional[float]] = []
    for s in slabs:
        x0, y0 = float(s["x0_m"]), float(s["y0_m"])
        x1, y1 = float(s["x1_m"]), float(s["y1_m"])
        ctx_sx.extend([x0, x1, x1, x0, x0, None])
        ctx_sy.extend([y0, y0, y1, y1, y0, None])
    _add_batched_polys(fig, ctx_sx, ctx_sy, "rgba(148, 163, 184, 0.30)", "rgba(148, 163, 184, 0.05)", 1.0, layer_tag="context_slab")

    ctx_bx: List[Optional[float]] = []
    ctx_by: List[Optional[float]] = []
    for b in beams:
        x1, y1 = float(b["x1_m"]), float(b["y1_m"])
        x2, y2 = float(b["x2_m"]), float(b["y2_m"])
        dx, dy = x2 - x1, y2 - y1
        seg_len = math.hypot(dx, dy)
        if seg_len <= 1e-6:
            continue
        nx, ny = -dy / seg_len, dx / seg_len
        hw = max((int(b.get("b_mm", 200)) / 1000.0) / 2.0, 0.06)
        ctx_bx.extend([x1 + nx * hw, x2 + nx * hw, x2 - nx * hw, x1 - nx * hw, x1 + nx * hw, None])
        ctx_by.extend([y1 + ny * hw, y2 + ny * hw, y2 - ny * hw, y1 - ny * hw, y1 + ny * hw, None])
    _add_batched_polys(fig, ctx_bx, ctx_by, "rgba(180, 195, 215, 0.32)", "rgba(180, 195, 215, 0.04)", 1.0, layer_tag="context_beam")

    if stair:
        _draw_stair_cad_plan(fig, stair)

    return _apply_cad_layout(
        fig,
        f"MẶT BẰNG ĐỊNH VỊ CẦU THANG — {floor_label.upper()}",
        bounds,
        height=height,
    )
