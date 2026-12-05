"""
utils/overview_cad_2d.py
Bản vẽ 2D chuẩn AutoCAD cho Tab 6 — Sơ bộ toàn nhà:
1. Mặt bằng 2D tổng hợp theo từng tầng (Phần ngầm / Sàn Tầng 1 / Tầng 2 → Tầng Mái),
   hiển thị đúng tọa độ lệch biên SSOT của Cột, Dầm biên/Dầm giữa, Sàn/Ban công, Cầu thang & Thang máy.
2. Mặt đứng 2D chuẩn AutoCAD theo từng trục X hoặc Y (Móng, Cổ móng/Hầm, Giằng móng, Đà kiềng,
   Cột lệch biên từng tầng, Dầm sàn, Ban công, Cos cao độ tam giác TCVN & Dim mm 2 lớp).
"""

from __future__ import annotations

import math
from typing import (
    Dict,
    List,
    Optional,
    Tuple,
)
import plotly.graph_objects as go

from core.geometry.layout_resolver import (
    resolve_beam_placement,
    resolve_column_placement,
    sync_column_layout_with_grid,
)
from models.project_model import (
    ProjectInfo,
    get_story_slab_level_name,
    make_column_axis_id,
    make_slab_panel_id,
)
from models.substructure_model import (
    get_or_sync_substructure_config,
    resolve_substructure_beams,
    sync_foundation_depth_with_neck,
)
from utils.layered_plan_primitives import (
    CAD_AXIS_BUBBLE_BG,
    CAD_AXIS_BUBBLE_LINE,
    CAD_BEAM_FILL,
    CAD_BEAM_LINE,
    CAD_COL_FILL,
    CAD_COL_LINE,
    CAD_DIM,
    CAD_FOOTING_FILL,
    CAD_FOOTING_LINE,
    CAD_GRID,
    CAD_PILE_LINE,
    CAD_PLINTH_FILL,
    CAD_PLINTH_LINE,
    CAD_SLAB_LINE,
    CAD_TIE_FILL,
    CAD_TIE_LINE,
    _add_batched_polys,
    _add_cad_grid_and_dims,
    _add_hover_hit_points,
    _apply_cad_layout,
    _beam_cad_style,
    _cum_coords,
    _draw_stair_cad_plan,
    _fmt_elev,
)
from utils.layered_plan_substructure import _add_elev_triangle_marker, plot_substructure_cad_tcvn


def plot_overview_plan_cad_2d(
    info: ProjectInfo,
    floor_key: str = "story_0",
    height: int = 600,
    dark_bg: bool = True,
    only_drawn: bool = False,
) -> go.Figure:
    """
    Vẽ Mặt bằng 2D tổng hợp chuẩn AutoCAD cho từng tầng tại Tab Sơ bộ toàn nhà:
    - floor_key == "substructure": Mặt bằng Phần ngầm (Móng + Giằng móng + Đà kiềng).
    - floor_key == "ground": Mặt bằng Tầng 1 (Cốt ±0.000: Cột T1 + Đà kiềng + Sàn nền T1).
    - floor_key == "story_<i>": Mặt bằng Kết cấu đỉnh đợt cột i (Tầng 2 → Tầng Mái).
    """
    info.ensure_story_layouts()
    sync_column_layout_with_grid(info)
    grid = info.grid
    xs = _cum_coords(list(grid.x_spans_m))
    ys = _cum_coords(list(grid.y_spans_m))

    # 1. Mặt bằng Phần ngầm (tái sử dụng plot_substructure_cad_tcvn đã đồng bộ SSOT)
    if floor_key == "substructure":
        from ui.components.foundation_plan_2d import ensure_foundation_layout
        from ui.components.p1_substructure_tab import _build_cad_foundations_from_layout

        neck_h = sync_foundation_depth_with_neck(info)
        cfg = get_or_sync_substructure_config(info)
        resolved = resolve_substructure_beams(cfg, neck_column_height_m=neck_h, level1_z_m=0.0)
        layout = ensure_foundation_layout(info)
        from ui.components.p1_overview_helpers import is_foundation_prelim_suggested

        _fnd_ok = (not only_drawn) or is_foundation_prelim_suggested(info)
        fnds_cad, strips_cad, _ = _build_cad_foundations_from_layout(info, layout)
        return _apply_print_theme_if_light(plot_substructure_cad_tcvn(
            x_spans=grid.x_spans_m,
            y_spans=grid.y_spans_m,
            resolved=resolved,
            foundations=fnds_cad if _fnd_ok else [],
            x_labels=grid.x_labels,
            y_labels=grid.y_labels,
            title=f"MẶT BẰNG PHẦN NGẦM CHUẨN AUTOCAD ({info.soil.foundation_type.upper()})",
            height=height,
            show_foundations=_fnd_ok,
            show_tie_beams=_fnd_ok,
            show_plinth_beams=_fnd_ok,
            show_boundary=False,
            boundary_offset_m=0.0,
            strips=strips_cad if _fnd_ok else [],
        ), dark_bg=dark_bg)

    fig = go.Figure()
    bounds = _add_cad_grid_and_dims(
        fig, xs, ys, list(grid.x_labels), list(grid.y_labels), faint=False, show_dims=True
    )

    hit_x: List[float] = []
    hit_y: List[float] = []
    hit_t: List[str] = []

    # 2. Mặt bằng Tầng 1 (Cốt ±0.000: Sàn Tầng 1 + Đà kiềng + Cột Tầng 1 lệch biên)
    if floor_key == "ground":
        from ui.components.p1_ground_slab import get_or_sync_ground_slab
        from ui.components.p1_overview_helpers import (
            is_column_story_drawn,
            is_foundation_prelim_suggested,
            is_slab_story_drawn,
        )

        _g_slab_ok = (not only_drawn) or is_slab_story_drawn(info, -1)
        _g_dk_ok = (not only_drawn) or is_foundation_prelim_suggested(info)
        _g_col_ok = (not only_drawn) or is_column_story_drawn(info, 0)

        gcfg = get_or_sync_ground_slab(info)
        s_px: List[Optional[float]] = []
        s_py: List[Optional[float]] = []
        m_c = 0
        for ix in (range(len(grid.x_spans_m)) if _g_slab_ok else []):
            for iy in range(len(grid.y_spans_m)):
                kb = f"{ix}-{iy}"
                md = str(gcfg["bay_modes"].get(kb, "Sàn chính"))
                if md == "Trống":
                    continue
                m_c += 1
                h_mm = int(gcfg["bay_thickness_mm"].get(kb, 100) or 100)
                x0, x1, y0, y1 = xs[ix], xs[ix + 1], ys[iy], ys[iy + 1]
                s_px.extend([x0, x1, x1, x0, x0, None])
                s_py.extend([y0, y0, y1, y1, y0, None])
                fig.add_annotation(
                    x=0.5 * (x0 + x1), y=0.5 * (y0 + y1),
                    text=f"<b>S{m_c}-T1</b><br>h={h_mm}",
                    showarrow=False,
                    font=dict(size=9.5, color="#C3FAE8", family="Consolas, monospace"),
                    bgcolor="rgba(11,15,20,0.70)",
                )
        _add_batched_polys(fig, s_px, s_py, CAD_SLAB_LINE, "rgba(56, 217, 169, 0.08)", 1.1, layer_tag="slab")

        neck_h = sync_foundation_depth_with_neck(info)
        resolved = resolve_substructure_beams(get_or_sync_substructure_config(info), neck_column_height_m=neck_h, level1_z_m=0.0)
        dk_px: List[Optional[float]] = []
        dk_py: List[Optional[float]] = []
        _dk_segs_g = (list(resolved.active_plinth_beams) + (list(resolved.active_tie_beams) if resolved.same_elevation else [])) if _g_dk_ok else []
        for seg in _dk_segs_g:
            dx_o = float(getattr(seg, "dx_off_m", 0.0) or 0.0)
            dy_o = float(getattr(seg, "dy_off_m", 0.0) or 0.0)
            x1, y1 = float(seg.x1_m) + dx_o, float(seg.y1_m) + dy_o
            x2, y2 = float(seg.x2_m) + dx_o, float(seg.y2_m) + dy_o
            dx, dy = x2 - x1, y2 - y1
            L = math.hypot(dx, dy)
            if L <= 1e-6:
                continue
            hw = max(0.06, (int(seg.b_mm) / 1000.0) / 2.0)
            nx, ny = -dy / L, dx / L
            dk_px.extend([x1 + nx * hw, x2 + nx * hw, x2 - nx * hw, x1 - nx * hw, x1 + nx * hw, None])
            dk_py.extend([y1 + ny * hw, y2 + ny * hw, y2 - ny * hw, y1 - ny * hw, y1 + ny * hw, None])
            hit_x.append(0.5 * (x1 + x2))
            hit_y.append(0.5 * (y1 + y2))
            hit_t.append(f"<b>{seg.name}</b> ({seg.b_mm}×{seg.h_mm} mm) | L={seg.length_m:.2f} m")
        _add_batched_polys(fig, dk_px, dk_py, CAD_PLINTH_LINE, CAD_PLINTH_FILL, 1.7, layer_tag="plinth")

        t1_s = info.stories[0] if info.stories else None
        col_px: List[Optional[float]] = []
        col_py: List[Optional[float]] = []
        for xl in (grid.x_labels if _g_col_ok else []):
            for yl in grid.y_labels:
                ax = make_column_axis_id(xl, yl)
                if not info.is_column_active(ax, story_index=0):
                    continue
                cb, ch = info.get_column_section_mm(t1_s, ax) if t1_s else (200, 300)
                pl_c = resolve_column_placement(info, ax, cb, ch, use_eccentric=True, story_index=0)
                col_px.extend([pl_c["x0_m"], pl_c["x1_m"], pl_c["x1_m"], pl_c["x0_m"], pl_c["x0_m"], None])
                col_py.extend([pl_c["y0_m"], pl_c["y0_m"], pl_c["y1_m"], pl_c["y1_m"], pl_c["y0_m"], None])
                hit_x.append(pl_c["x_center_m"])
                hit_y.append(pl_c["y_center_m"])
                hit_t.append(f"<b>Cột C-{ax}</b> ({pl_c['role']}) • {cb}×{ch} mm • Δ=({pl_c['dx_m']*1000:+.0f}, {pl_c['dy_m']*1000:+.0f}) mm")
                fig.add_annotation(
                    x=pl_c["x1_m"] + 0.05, y=pl_c["y1_m"] + 0.05,
                    xanchor="left", yanchor="bottom",
                    text=f"<b>C-{ax}</b> ({cb}×{ch})",
                    showarrow=False,
                    font=dict(size=8.8, color="#D0EBFF", family="Consolas, monospace"),
                )
        _add_batched_polys(fig, col_px, col_py, CAD_COL_LINE, CAD_COL_FILL, 1.8, layer_tag="column")
        _add_hover_hit_points(fig, hit_x, hit_y, hit_t, marker_size=18)
        return _apply_print_theme_if_light(_apply_cad_layout(fig, "MẶT BẰNG TẦNG 1 (±0.000) — CỘT • ĐÀ KIỀNG • SÀN NỀN", bounds, height=height), dark_bg=dark_bg)

    # 3. Mặt bằng Kết cấu các tầng trên (story_0 -> Tầng 2, ..., story_{N-1} -> Tầng Mái)
    try:
        s_idx = int(str(floor_key).replace("story_", ""))
    except ValueError:
        s_idx = 0
    s_idx = max(0, min(s_idx, len(info.stories) - 1))
    story = info.stories[s_idx]
    slab_lvl = get_story_slab_level_name(info.stories, s_idx)
    elev_m = sum(float(s.height_m) for s in info.stories[: s_idx + 1])

    from ui.components.p1_overview_helpers import (
        is_beam_story_drawn,
        is_column_story_drawn,
        is_slab_story_drawn,
    )

    _draw_slabs_here = (not only_drawn) or is_slab_story_drawn(info, s_idx)
    _draw_beams_here = (not only_drawn) or is_beam_story_drawn(info, s_idx)
    _draw_cols_here = (not only_drawn) or is_column_story_drawn(info, s_idx)

    # 3a. Ô sàn & Ban công
    s_px, s_py, bc_px, bc_py = [], [], [], []
    m_c, r_c = 0, 0
    for ix in (range(len(grid.x_spans_m)) if _draw_slabs_here else []):
        for iy in range(len(grid.y_spans_m)):
            md = info.get_bay_mode(story, ix, iy)
            if md in ("Trống", "Cầu thang"):
                continue
            if md == "Sân thượng":
                r_c += 1
                sname = make_slab_panel_id(md, r_c)
            else:
                m_c += 1
                sname = make_slab_panel_id(md, m_c)
            hs = info.get_bay_thickness_mm(story, ix, iy)
            x0, x1, y0, y1 = xs[ix], xs[ix + 1], ys[iy], ys[iy + 1]
            s_px.extend([x0, x1, x1, x0, x0, None])
            s_py.extend([y0, y0, y1, y1, y0, None])
            fig.add_annotation(
                x=0.5 * (x0 + x1), y=0.5 * (y0 + y1),
                text=f"<b>{sname}</b><br>h={hs}",
                showarrow=False,
                font=dict(size=9.5, color="#C3FAE8", family="Consolas, monospace"),
                bgcolor="rgba(11,15,20,0.72)",
            )
    fc = float(getattr(story, "front_cantilever_m", 0.0) or 0.0) if _draw_slabs_here else 0.0
    if fc > 0.01:
        bc_px.extend([xs[0], xs[-1], xs[-1], xs[0], xs[0], None])
        bc_py.extend([ys[0] - fc, ys[0] - fc, ys[0], ys[0], ys[0] - fc, None])
        fig.add_annotation(
            x=0.5 * (xs[0] + xs[-1]), y=ys[0] - 0.5 * fc,
            text=f"<b>BC-Trước</b> ({fc:.2f}m, h={story.front_cantilever_h_mm})",
            showarrow=False, font=dict(size=9.0, color="#A5D8FF", family="Consolas, monospace"),
        )
    rc = float(getattr(story, "rear_cantilever_m", 0.0) or 0.0) if _draw_slabs_here else 0.0
    if rc > 0.01:
        bc_px.extend([xs[0], xs[-1], xs[-1], xs[0], xs[0], None])
        bc_py.extend([ys[-1], ys[-1], ys[-1] + rc, ys[-1] + rc, ys[-1], None])
        fig.add_annotation(
            x=0.5 * (xs[0] + xs[-1]), y=ys[-1] + 0.5 * rc,
            text=f"<b>BC-Sau</b> ({rc:.2f}m, h={story.rear_cantilever_h_mm})",
            showarrow=False, font=dict(size=9.0, color="#A5D8FF", family="Consolas, monospace"),
        )
    lc = float(getattr(story, "left_cantilever_m", 0.0) or 0.0) if _draw_slabs_here else 0.0
    if lc > 0.01:
        bc_px.extend([xs[0] - lc, xs[0], xs[0], xs[0] - lc, xs[0] - lc, None])
        bc_py.extend([ys[0], ys[0], ys[-1], ys[-1], ys[0], None])
        fig.add_annotation(
            x=xs[0] - 0.5 * lc, y=0.5 * (ys[0] + ys[-1]),
            text=f"<b>BC-Trái</b><br>{lc:.2f}m",
            showarrow=False, textangle=-90, font=dict(size=8.6, color="#A5D8FF", family="Consolas, monospace"),
        )
    rrc = float(getattr(story, "right_cantilever_m", 0.0) or 0.0) if _draw_slabs_here else 0.0
    if rrc > 0.01:
        bc_px.extend([xs[-1], xs[-1] + rrc, xs[-1] + rrc, xs[-1], xs[-1], None])
        bc_py.extend([ys[0], ys[0], ys[-1], ys[-1], ys[0], None])
        fig.add_annotation(
            x=xs[-1] + 0.5 * rrc, y=0.5 * (ys[0] + ys[-1]),
            text=f"<b>BC-Phải</b><br>{rrc:.2f}m",
            showarrow=False, textangle=-90, font=dict(size=8.6, color="#A5D8FF", family="Consolas, monospace"),
        )
    if lc > 0.01 or rrc > 0.01 or fc > 0.01 or rc > 0.01:
        bounds = (
            min(bounds[0], xs[0] - lc - 0.5),
            max(bounds[1], xs[-1] + rrc + 0.5),
            min(bounds[2], ys[0] - fc - 0.5),
            max(bounds[3], ys[-1] + rc + 0.5),
        )
    _add_batched_polys(fig, s_px, s_py, CAD_SLAB_LINE, "rgba(56, 217, 169, 0.07)", 1.0, layer_tag="slab")
    _add_batched_polys(fig, bc_px, bc_py, "#74C0FC", "rgba(116, 192, 252, 0.14)", 1.4, dash="dash", layer_tag="balcony")

    # 3a2. Lỗ mở giếng trời bán phần (story.slab_openings)
    if _draw_slabs_here:
        op_px, op_py = [], []
        for _op in getattr(story, "slab_openings", None) or []:
            _ox0 = float(_op.get("x0_m", 0.0) if isinstance(_op, dict) else getattr(_op, "x0_m", 0.0))
            _oy0 = float(_op.get("y0_m", 0.0) if isinstance(_op, dict) else getattr(_op, "y0_m", 0.0))
            _ox1 = float(_op.get("x1_m", 0.0) if isinstance(_op, dict) else getattr(_op, "x1_m", 0.0))
            _oy1 = float(_op.get("y1_m", 0.0) if isinstance(_op, dict) else getattr(_op, "y1_m", 0.0))
            if _ox1 > _ox0 + 0.05 and _oy1 > _oy0 + 0.05:
                op_px.extend([_ox0, _ox1, _ox1, _ox0, _ox0, None, _ox0, _ox1, None, _ox0, _ox1, None])
                op_py.extend([_oy0, _oy0, _oy1, _oy1, _oy0, None, _oy0, _oy1, None, _oy1, _oy0, None])
                _olbl = str((_op.get("label", "GIẾNG TRỜI") if isinstance(_op, dict) else getattr(_op, "label", "GIẾNG TRỜI")) or "GIẾNG TRỜI")
                fig.add_annotation(
                    x=0.5 * (_ox0 + _ox1), y=0.5 * (_oy0 + _oy1),
                    text=f"<b>{_olbl}</b>",
                    showarrow=False, font=dict(size=8.5, color="#FDE047", family="Consolas, monospace"),
                    bgcolor="rgba(11,15,20,0.82)",
                )
        if op_px:
            fig.add_trace(
                go.Scatter(
                    x=op_px, y=op_py, mode="lines",
                    line=dict(color="#FDE047", width=1.4, dash="dash"),
                    hoverinfo="skip", showlegend=False,
                )
            )

    # 3b. Dầm đúng tọa độ lệch biên SSOT
    beam_groups: Dict[Tuple[str, str, float], Tuple[List[Optional[float]], List[Optional[float]]]] = {}
    for bm in (story.beams if _draw_beams_here else []):
        if not bm.active:
            continue
        pl_b = resolve_beam_placement(
            info, bm.x1_m, bm.y1_m, bm.x2_m, bm.y2_m,
            b_mm=int(bm.b_mm),
            position_role=str(getattr(bm, "position_role", "") or ""),
            is_secondary=bool(bm.is_secondary),
        )
        x1, y1, x2, y2 = pl_b["x1_m"], pl_b["y1_m"], pl_b["x2_m"], pl_b["y2_m"]
        dx, dy = x2 - x1, y2 - y1
        L = math.hypot(dx, dy)
        if L <= 1e-6:
            continue
        lcol, fcol, tcol, lw = _beam_cad_style({"beam_type": bm.beam_type, "name": bm.label, "is_secondary": bm.is_secondary})
        hw = max(0.06, (int(bm.b_mm) / 1000.0) / 2.0)
        nx, ny = -dy / L, dx / L
        gx_b, gy_b = beam_groups.setdefault((lcol, fcol, lw), ([], []))
        gx_b.extend([x1 + nx * hw, x2 + nx * hw, x2 - nx * hw, x1 - nx * hw, x1 + nx * hw, None])
        gy_b.extend([y1 + ny * hw, y2 + ny * hw, y2 - ny * hw, y1 - ny * hw, y1 + ny * hw, None])
        mx, my = 0.5 * (x1 + x2), 0.5 * (y1 + y2)
        hit_x.append(mx)
        hit_y.append(my)
        hit_t.append(f"<b>{bm.label}</b> ({bm.beam_type} • {pl_b['position_role']})<br>{bm.b_mm}×{bm.h_mm} mm | L={bm.length_m:.2f} m")
        is_v = abs(dx) < abs(dy)
        fig.add_annotation(
            x=mx - (hw + 0.14 if is_v else 0.0),
            y=my + (0.0 if is_v else hw + 0.14),
            text=f"<b>{bm.label}</b> ({bm.b_mm}×{bm.h_mm})",
            textangle=-90 if is_v else 0,
            showarrow=False,
            font=dict(size=8.6, color=tcol, family="Consolas, monospace"),
        )
    for (lcol, fcol, lw), (gx_b, gy_b) in beam_groups.items():
        _add_batched_polys(fig, gx_b, gy_b, lcol, fcol, lw, layer_tag="beam")

    # 3c. Ô cầu thang & Thang máy (nếu có tại tầng này)
    sw = info.stairwell
    if sw.enabled and int(sw.start_story_index) <= s_idx <= int(sw.end_story_index):
        sw_rect = info.get_stairwell_rect_in_bay(s_idx, sw.bay_ix, sw.bay_iy)
        if sw_rect is not None:
            ev_r = info.get_elevator_rect_in_bay(s_idx) if info.elevator.enabled else None
            _draw_stair_cad_plan(
                fig,
                {
                    "x0_m": sw_rect[0], "y0_m": sw_rect[1], "x1_m": sw_rect[2], "y1_m": sw_rect[3],
                    "stair_type_code": sw.stair_type_code,
                    "span_direction": sw.span_direction,
                    "thickness_mm": sw.waist_mm,
                    "num_steps": sw.num_steps,
                    "tread_mm": sw.tread_mm,
                    "flight_width_m": sw.flight_width_m,
                    "landing_width_m": sw.landing_width_m,
                    "landing_beam_h_mm": sw.landing_beam_h_mm,
                    "flight1_steps": getattr(sw, "flight1_steps", 12),
                    "middle_flight_steps": getattr(sw, "middle_flight_steps", 3),
                    "elevator_rect_m": list(ev_r) if ev_r is not None else None,
                    "elevator_label": f"THANG MÁY {info.elevator.capacity_kg}kg" if ev_r is not None else "",
                },
            )

    # 3d. Cột đúng tọa độ lệch biên SSOT (nổi trên cùng)
    col_px, col_py = [], []
    for xl in grid.x_labels:
        for yl in grid.y_labels:
            ax = make_column_axis_id(xl, yl)
            if (not _draw_cols_here) or (not info.is_column_active(ax, story_index=s_idx)):
                continue
            cb, ch = info.get_column_section_mm(story, ax)
            pl_c = resolve_column_placement(info, ax, cb, ch, use_eccentric=True, story_index=s_idx)
            col_px.extend([pl_c["x0_m"], pl_c["x1_m"], pl_c["x1_m"], pl_c["x0_m"], pl_c["x0_m"], None])
            col_py.extend([pl_c["y0_m"], pl_c["y0_m"], pl_c["y1_m"], pl_c["y1_m"], pl_c["y0_m"], None])
            hit_x.append(pl_c["x_center_m"])
            hit_y.append(pl_c["y_center_m"])
            hit_t.append(f"<b>Cột C-{ax}</b> ({pl_c['role']}) • {cb}×{ch} mm • Δ=({pl_c['dx_m']*1000:+.0f}, {pl_c['dy_m']*1000:+.0f}) mm")
            fig.add_annotation(
                x=pl_c["x1_m"] + 0.04, y=pl_c["y1_m"] + 0.04,
                xanchor="left", yanchor="bottom",
                text=f"<b>C-{ax}</b>",
                showarrow=False,
                font=dict(size=8.6, color="#D0EBFF", family="Consolas, monospace"),
            )
    _add_batched_polys(fig, col_px, col_py, CAD_COL_LINE, CAD_COL_FILL, 1.8, layer_tag="column")
    _add_hover_hit_points(fig, hit_x, hit_y, hit_t, marker_size=18)

    y_min_b = min(bounds[2], ys[0] - fc - 0.6)
    y_max_b = max(bounds[3], ys[-1] + rc + 0.6)
    return _apply_print_theme_if_light(
        _apply_cad_layout(
            fig,
            f"MẶT BẰNG KẾT CẤU CHUẨN AUTOCAD — {slab_lvl.upper()} (+{elev_m:.2f}m)",
            (bounds[0], bounds[1], y_min_b, y_max_b),
            height=height,
        ),
        dark_bg=dark_bg,
    )


def plot_overview_elevation_cad_2d(
    info: ProjectInfo,
    cut_direction: str = "X",
    axis_label: Optional[str] = None,
    height: int = 600,
    dark_bg: bool = True,
    only_drawn: bool = False,
) -> go.Figure:
    """
    Vẽ Mặt đứng kết cấu 2D toàn nhà chuẩn AutoCAD theo đúng 1 trục chọn:
    - Cột lệch biên chính xác theo trục cắt, giảm tiết diện theo tầng, chỉ vẽ cột active.
    - Dầm sàn, Ban công vươn (trên mặt đứng phương Y), Giằng móng, Đà kiềng, Móng/Cọc ép.
    - Hệ trục đứng + bong bóng trục + Dim nhịp phía trên + Dim chiều cao tầng bên trái + Cos cao độ TCVN bên phải.
    """
    from ui.components.foundation_plan_2d import ensure_foundation_layout, get_effective_footing_xy_dims, get_pile_local_offsets

    info.ensure_story_layouts()
    sync_column_layout_with_grid(info)
    grid = info.grid
    xs = _cum_coords(list(grid.x_spans_m))
    ys = _cum_coords(list(grid.y_spans_m))
    xl = list(grid.x_labels)
    yl = list(grid.y_labels)

    cut_dir = "Y" if str(cut_direction).upper() == "Y" else "X"
    if cut_dir == "X":
        ax_lbl = axis_label if (axis_label in yl) else yl[0]
        fixed_coord = ys[yl.index(ax_lbl)]
        s_coords = xs
        s_labels = xl
        col_axes = [make_column_axis_id(x_l, ax_lbl) for x_l in xl]
    else:
        ax_lbl = axis_label if (axis_label in xl) else xl[0]
        fixed_coord = xs[xl.index(ax_lbl)]
        s_coords = ys
        s_labels = yl
        col_axes = [make_column_axis_id(ax_lbl, y_l) for y_l in yl]

    s_min, s_max = min(s_coords), max(s_coords)
    span_total = max(s_max - s_min, 3.5)

    neck_h = sync_foundation_depth_with_neck(info)
    resolved_sub = resolve_substructure_beams(get_or_sync_substructure_config(info), neck_column_height_m=neck_h, level1_z_m=0.0)
    z_levels = [0.0]
    for st_cfg in info.stories:
        z_levels.append(round(z_levels[-1] + float(st_cfg.height_m), 3))
    z_top_max = z_levels[-1]
    z_top_fnd = -neck_h
    ftype = str(info.soil.foundation_type)
    is_pile = ftype == "Móng cọc ép"
    f_hm_def = 0.70 if is_pile else 0.50
    z_bot_fnd_ref = z_top_fnd - f_hm_def
    z_lowest = z_bot_fnd_ref - (1.45 if is_pile else 0.45)

    if cut_dir == "Y":
        max_fc = max((float(s.front_cantilever_m) for s in info.stories), default=0.0)
        max_rc = max((float(s.rear_cantilever_m) for s in info.stories), default=0.0)
    else:
        max_fc = max((float(getattr(s, "left_cantilever_m", 0.0) or 0.0) for s in info.stories), default=0.0)
        max_rc = max((float(getattr(s, "right_cantilever_m", 0.0) or 0.0) for s in info.stories), default=0.0)

    fig = go.Figure()

    # 1. Đường trục đứng + Bong bóng trục + Dim nhịp ngang phía trên
    z_dim_top = z_top_max + 0.95
    z_bub_top = z_dim_top + 0.65
    gx, gy = [], []
    for sv in s_coords:
        gx.extend([sv, sv, None])
        gy.extend([z_lowest, z_bub_top - 0.25, None])
    fig.add_trace(go.Scatter(x=gx, y=gy, mode="lines", line=dict(color=CAD_GRID, width=0.95, dash="dashdot"), hoverinfo="skip", showlegend=False))
    fig.add_trace(
        go.Scatter(
            x=s_coords, y=[z_bub_top] * len(s_coords), mode="markers+text",
            text=s_labels, textposition="middle center",
            textfont=dict(color="#E7F5FF", size=11, family="Consolas, monospace"),
            marker=dict(size=24, color=CAD_AXIS_BUBBLE_BG, line=dict(color=CAD_AXIS_BUBBLE_LINE, width=1.4)),
            hoverinfo="skip", showlegend=False,
        )
    )
    tick = max(0.08, min(0.14, span_total * 0.015))
    dx_l, dy_l = [s_min, s_max, None], [z_dim_top, z_dim_top, None]
    for sv in s_coords:
        dx_l.extend([sv - tick, sv + tick, None])
        dy_l.extend([z_dim_top - tick, z_dim_top + tick, None])
    fig.add_trace(go.Scatter(x=dx_l, y=dy_l, mode="lines", line=dict(color=CAD_DIM, width=1.0), hoverinfo="skip", showlegend=False))
    for i in range(len(s_coords) - 1):
        fig.add_annotation(
            x=0.5 * (s_coords[i] + s_coords[i + 1]), y=z_dim_top + 0.14,
            text=f"{int(round((s_coords[i + 1] - s_coords[i]) * 1000))}",
            showarrow=False, font=dict(size=9.5, color=CAD_DIM, family="Consolas, monospace"),
        )

    # Đường cao trình nền ±0.000
    x_l_ext = s_min - max_fc - max(1.4, span_total * 0.16)
    x_r_ext = s_max + max_rc + max(1.9, span_total * 0.20)
    fig.add_trace(go.Scatter(x=[x_l_ext, x_r_ext], y=[0.0, 0.0], mode="lines", line=dict(color="rgba(255,169,77,0.55)", width=1.2, dash="longdash"), hoverinfo="skip", showlegend=False))

    from ui.components.p1_overview_helpers import (
        is_beam_story_drawn,
        is_column_story_drawn,
        is_foundation_prelim_suggested,
        is_slab_story_drawn,
    )

    _fnd_el_ok = (not only_drawn) or is_foundation_prelim_suggested(info)

    # 2. Vẽ Móng / Đài cọc bám đúng cột trên trục cắt
    f_lay = ensure_foundation_layout(info)
    fnd_px, fnd_py, pile_px, pile_py = [], [], [], []
    hit_x, hit_y, hit_t = [], [], []
    dp = max(0.20, (info.soil.pile_section_mm or 250) / 1000.0)
    sp_m = round(dp * float(f_lay.get("pile_spacing_d", 3.0) or 3.0), 3)

    for it in (f_lay.get("items", []) if _fnd_el_ok else []):
        ax = str(it.get("axis", "") or "")
        if ax not in col_axes or not bool(it.get("active", True)) or not info.is_column_active(ax):
            continue
        dx_f, dy_f = get_effective_footing_xy_dims(it, is_pile=is_pile)
        hm_f = max(0.30, float(it.get("h_m", f_hm_def) or f_hm_def))
        fw = dx_f if cut_dir == "X" else dy_f
        sc = float(it.get("x_col", 0.0)) if cut_dir == "X" else float(it.get("y_col", 0.0))
        ecc = float(it.get("ecc_x_m", 0.0)) if cut_dir == "X" else float(it.get("ecc_y_m", 0.0))
        fs = sc + ecc
        z_b = z_top_fnd - hm_f
        fnd_px.extend([fs - fw / 2.0, fs + fw / 2.0, fs + fw / 2.0, fs - fw / 2.0, fs - fw / 2.0, None])
        fnd_py.extend([z_b, z_b, z_top_fnd, z_top_fnd, z_b, None])
        hit_x.append(fs)
        hit_y.append(0.5 * (z_b + z_top_fnd))
        hit_t.append(f"<b>Móng {it.get('code', 'M')} ({ax})</b><br>B_cắt={fw:.2f}m × H={hm_f:.2f}m | e={ecc:+.2f}m")
        if is_pile:
            p_offs = get_pile_local_offsets(int(it.get("n_piles", 2) or 2), str(it.get("orientation", "Phương X")), sp_m)
            seen_s = sorted({round(o[0] if cut_dir == "X" else o[1], 3) for o in p_offs})
            for po in seen_s:
                ps = fs + po
                pile_px.extend([ps - dp / 2.0, ps + dp / 2.0, ps + dp / 2.0, ps - dp / 2.0, ps - dp / 2.0, None])
                pile_py.extend([z_b - 1.20, z_b - 1.20, z_b, z_b, z_b - 1.20, None])
    _add_batched_polys(fig, fnd_px, fnd_py, CAD_FOOTING_LINE, CAD_FOOTING_FILL, 1.9, layer_tag="foundation")
    _add_batched_polys(fig, pile_px, pile_py, CAD_PILE_LINE, "rgba(116,192,252,0.16)", 1.3, layer_tag="pile")

    # 3. Cột lệch biên theo trục cắt (Cổ móng + Thân các tầng)
    col_px, col_py, nk_px, nk_py = [], [], [], []
    t1_s = info.stories[0] if info.stories else None
    for ax in col_axes:
        if neck_h > 1e-4 and t1_s is not None and ((not only_drawn) or is_column_story_drawn(info, 0) or _fnd_el_ok) and info.is_column_active(ax, story_index=0):
            cb0, ch0 = info.get_column_section_mm(t1_s, ax)
            pl0 = resolve_column_placement(info, ax, cb0, ch0, use_eccentric=True, story_index=0)
            s0, s1 = (pl0["x0_m"], pl0["x1_m"]) if cut_dir == "X" else (pl0["y0_m"], pl0["y1_m"])
            nk_px.extend([s0, s1, s1, s0, s0, None])
            nk_py.extend([z_top_fnd, z_top_fnd, 0.0, 0.0, z_top_fnd, None])
        for s_idx, st_cfg in enumerate(info.stories):
            if (only_drawn and not is_column_story_drawn(info, s_idx)) or (not info.is_column_active(ax, story_index=s_idx)):
                continue
            cb, ch = info.get_column_section_mm(st_cfg, ax)
            pl_c = resolve_column_placement(info, ax, cb, ch, use_eccentric=True, story_index=s_idx)
            s0, s1 = (pl_c["x0_m"], pl_c["x1_m"]) if cut_dir == "X" else (pl_c["y0_m"], pl_c["y1_m"])
            z0, z1 = z_levels[s_idx], z_levels[s_idx + 1]
            col_px.extend([s0, s1, s1, s0, s0, None])
            col_py.extend([z0, z0, z1, z1, z0, None])
            hit_x.append(0.5 * (s0 + s1))
            hit_y.append(0.5 * (z0 + z1))
            hit_t.append(f"<b>Cột C{ax}-T{s_idx+1}</b> ({pl_c['role']})<br>{cb}×{ch} mm | H={st_cfg.height_m:.2f} m")
    _add_batched_polys(fig, nk_px, nk_py, "#FB7185", "rgba(251,113,133,0.35)", 1.6, layer_tag="neck")
    _add_batched_polys(fig, col_px, col_py, CAD_COL_LINE, CAD_COL_FILL, 1.6, layer_tag="column")

    # 4. Giằng móng & Đà kiềng trên trục cắt (tôn trọng only_drawn)
    gm_px, gm_py, dk_px, dk_py = [], [], [], []
    for tb in (resolved_sub.active_tie_beams if _fnd_el_ok else []):
        if tb.axis_dir != cut_dir or str(tb.axis_line) != str(ax_lbl):
            continue
        s1 = float(tb.x1_m if cut_dir == "X" else tb.y1_m)
        s2 = float(tb.x2_m if cut_dir == "X" else tb.y2_m)
        hm = float(tb.h_mm) / 1000.0
        gm_px.extend([min(s1, s2), max(s1, s2), max(s1, s2), min(s1, s2), min(s1, s2), None])
        gm_py.extend([z_top_fnd - hm, z_top_fnd - hm, z_top_fnd, z_top_fnd, z_top_fnd - hm, None])
    for pb in (resolved_sub.active_plinth_beams if _fnd_el_ok else []):
        if pb.axis_dir != cut_dir or str(pb.axis_line) != str(ax_lbl):
            continue
        s1 = float(pb.x1_m if cut_dir == "X" else pb.y1_m)
        s2 = float(pb.x2_m if cut_dir == "X" else pb.y2_m)
        hm = float(pb.h_mm) / 1000.0
        dk_px.extend([min(s1, s2), max(s1, s2), max(s1, s2), min(s1, s2), min(s1, s2), None])
        dk_py.extend([-hm, -hm, 0.0, 0.0, -hm, None])
    _add_batched_polys(fig, gm_px, gm_py, CAD_TIE_LINE, CAD_TIE_FILL, 1.8, layer_tag="tie_beam")
    _add_batched_polys(fig, dk_px, dk_py, CAD_PLINTH_LINE, CAD_PLINTH_FILL, 1.8, dash="dash", layer_tag="plinth_beam")

    # 5. Dầm sàn & Ban công từng tầng nằm trên trục cắt (tôn trọng only_drawn + đủ 4 phía)
    bm_px, bm_py, bc_px, bc_py = [], [], [], []
    for s_idx, st_cfg in enumerate(info.stories):
        z_top = z_levels[s_idx + 1]
        _el_bm_ok = (not only_drawn) or is_beam_story_drawn(info, s_idx)
        _el_sl_ok = (not only_drawn) or is_slab_story_drawn(info, s_idx)
        for bm in (st_cfg.beams if _el_bm_ok else []):
            if not bm.active or bm.is_secondary:
                continue
            is_h = abs(bm.y2_m - bm.y1_m) <= abs(bm.x2_m - bm.x1_m)
            if (cut_dir == "X" and not is_h) or (cut_dir == "Y" and is_h):
                continue
            coord_chk = float(bm.y1_m) if cut_dir == "X" else float(bm.x1_m)
            if abs(coord_chk - fixed_coord) > 1e-3:
                continue
            s1 = float(bm.x1_m if cut_dir == "X" else bm.y1_m)
            s2 = float(bm.x2_m if cut_dir == "X" else bm.y2_m)
            bh = max(0.20, float(bm.h_mm) / 1000.0)
            bm_px.extend([min(s1, s2), max(s1, s2), max(s1, s2), min(s1, s2), min(s1, s2), None])
            bm_py.extend([z_top - bh, z_top - bh, z_top, z_top, z_top - bh, None])
            hit_x.append(0.5 * (s1 + s2))
            hit_y.append(z_top - 0.5 * bh)
            hit_t.append(f"<b>{bm.label}</b> ({bm.b_mm}×{bm.h_mm} mm)<br>{get_story_slab_level_name(info.stories, s_idx)} (+{z_top:.2f}m)")
        if _el_sl_ok:
            if cut_dir == "Y":
                if float(st_cfg.front_cantilever_m) > 0.01:
                    fc_s = float(st_cfg.front_cantilever_m)
                    hs_c = max(0.10, float(st_cfg.front_cantilever_h_mm) / 1000.0)
                    bc_px.extend([s_min - fc_s, s_min, s_min, s_min - fc_s, s_min - fc_s, None])
                    bc_py.extend([z_top - hs_c, z_top - hs_c, z_top, z_top, z_top - hs_c, None])
                if float(st_cfg.rear_cantilever_m) > 0.01:
                    rc_s = float(st_cfg.rear_cantilever_m)
                    hs_c = max(0.10, float(st_cfg.rear_cantilever_h_mm) / 1000.0)
                    bc_px.extend([s_max, s_max + rc_s, s_max + rc_s, s_max, s_max, None])
                    bc_py.extend([z_top - hs_c, z_top - hs_c, z_top, z_top, z_top - hs_c, None])
            else:
                lc_s = float(getattr(st_cfg, "left_cantilever_m", 0.0) or 0.0)
                if lc_s > 0.01:
                    hs_c = max(0.10, float(getattr(st_cfg, "left_cantilever_h_mm", 120) or 120) / 1000.0)
                    bc_px.extend([s_min - lc_s, s_min, s_min, s_min - lc_s, s_min - lc_s, None])
                    bc_py.extend([z_top - hs_c, z_top - hs_c, z_top, z_top, z_top - hs_c, None])
                rrc_s = float(getattr(st_cfg, "right_cantilever_m", 0.0) or 0.0)
                if rrc_s > 0.01:
                    hs_c = max(0.10, float(getattr(st_cfg, "right_cantilever_h_mm", 120) or 120) / 1000.0)
                    bc_px.extend([s_max, s_max + rrc_s, s_max + rrc_s, s_max, s_max, None])
                    bc_py.extend([z_top - hs_c, z_top - hs_c, z_top, z_top, z_top - hs_c, None])
    _add_batched_polys(fig, bm_px, bm_py, CAD_BEAM_LINE, CAD_BEAM_FILL, 1.7, layer_tag="beam")
    _add_batched_polys(fig, bc_px, bc_py, "#74C0FC", "rgba(116,192,252,0.22)", 1.5, layer_tag="balcony")
    _add_hover_hit_points(fig, hit_x, hit_y, hit_t, marker_size=18)

    # 6. Mốc cao độ tam giác TCVN bên phải & Dim chiều cao tầng bên trái
    x_mark = s_max + max_rc + max(0.60, span_total * 0.08)
    _add_elev_triangle_marker(fig, x_mark, 0.0, "±0.000 (Tầng 1)", "#FFA94D", align_left=True)
    if neck_h > 1e-4:
        _add_elev_triangle_marker(fig, x_mark, z_top_fnd, f"{_fmt_elev(z_top_fnd)} (Đỉnh móng)", "#38D9A9", align_left=True)
    for s_idx in range(len(info.stories)):
        zv = z_levels[s_idx + 1]
        _add_elev_triangle_marker(fig, x_mark, zv, f"{_fmt_elev(zv)} ({get_story_slab_level_name(info.stories, s_idx)})", "#74C0FC", align_left=True)

    x_d1 = s_min - max_fc - max(0.75, span_total * 0.10)
    x_d2 = x_d1 - max(0.55, span_total * 0.07)
    all_zs = ([z_top_fnd] if neck_h > 1e-4 else []) + z_levels
    vx_d, vy_d = [x_d1, x_d1, None], [all_zs[0], all_zs[-1], None]
    for zv in all_zs:
        vx_d.extend([x_d1 - tick, x_d1 + tick, None])
        vy_d.extend([zv - tick, zv + tick, None])
    for i in range(len(all_zs) - 1):
        dh_mm = int(round((all_zs[i + 1] - all_zs[i]) * 1000))
        fig.add_annotation(
            x=x_d1 - 0.16, y=0.5 * (all_zs[i] + all_zs[i + 1]),
            text=f"{dh_mm}", textangle=-90, showarrow=False,
            font=dict(size=9.2, color=CAD_DIM, family="Consolas, monospace"),
        )
    vx_d.extend([x_d2, x_d2, None, x_d2 - tick, x_d2 + tick, None, x_d2 - tick, x_d2 + tick, None])
    vy_d.extend([0.0, z_top_max, None, -tick, tick, None, z_top_max - tick, z_top_max + tick, None])
    fig.add_annotation(
        x=x_d2 - 0.16, y=0.5 * z_top_max,
        text=f"{int(round(z_top_max * 1000))}", textangle=-90, showarrow=False,
        font=dict(size=9.5, color="#A5D8FF", family="Consolas, monospace"),
    )
    fig.add_trace(go.Scatter(x=vx_d, y=vy_d, mode="lines", line=dict(color=CAD_DIM, width=1.0), hoverinfo="skip", showlegend=False))

    dir_lbl = "PHƯƠNG X (MẶT TIỀN)" if cut_dir == "X" else "PHƯƠNG Y (CHIỀU SÂU)"
    bounds = (x_d2 - 0.55, x_r_ext + max(1.1, span_total * 0.14), z_lowest - 0.40, z_bub_top + 0.55)
    return _apply_print_theme_if_light(
        _apply_cad_layout(
            fig,
            f"MẶT ĐỨNG KẾT CẤU CHUẨN AUTOCAD — TRỤC {ax_lbl} ({dir_lbl})",
            bounds,
            height=height,
        ),
        dark_bg=dark_bg,
    )


def _apply_print_theme_if_light(fig: go.Figure, dark_bg: bool) -> go.Figure:
    """Chuyển bản vẽ CAD 2D sang nền trắng in ấn khi người dùng tắt chế độ nền đen AutoCAD."""
    if dark_bg:
        return fig
    fig.update_layout(
        paper_bgcolor="#FFFFFF",
        plot_bgcolor="#FFFFFF",
        title_font_color="#0F172A",
    )
    for ann in fig.layout.annotations or []:
        if ann.font and str(ann.font.color or "").upper() in ("#D0EBFF", "#C3FAE8", "#A5D8FF", "#E9ECEF", "#FFE066", "#FFF3BF", "#B2F2BB", "#FFD8A8"):
            ann.font.color = "#0F172A"
        if ann.bgcolor and "11,15,20" in str(ann.bgcolor):
            ann.bgcolor = "rgba(255,255,255,0.88)"
    return fig
