"""
ui/components/p1_layered_adapter.py
Cầu nối chuyển đổi dữ liệu từ ProjectInfo sang bản vẽ mặt bằng 2D tách lớp
(sử dụng lõi hình học lệch biên SSOT) và tạo chữ ký dữ liệu (payload) ổn định cho từng sub-tab của Bước 1.
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Tuple
import plotly.graph_objects as go

from core.geometry.layout_resolver import (
    resolve_beam_placement,
    resolve_column_placement,
    sync_column_layout_with_grid,
)
from models.project_model import ProjectInfo, make_column_axis_id, make_slab_panel_id
from models.substructure_model import get_or_sync_substructure_config
from utils.layered_plan_2d import plot_layered_story_plan


def _cum_coords(spans: List[float]) -> List[float]:
    coords = [0.0]
    acc = 0.0
    for s in spans:
        acc += float(s)
        coords.append(round(acc, 6))
    return coords


def build_layered_plan_for_subtab(
    info: ProjectInfo,
    story_index: int,
    subtab_id: str,
    floor_label: str,
    pv_beam_dims: Optional[Dict[str, Tuple[int, int]]] = None,
    pv_col_dims: Optional[Dict[str, Tuple[int, int]]] = None,
    pv_bay_h: Optional[Dict[str, int]] = None,
    pv_cant_h: Optional[Dict[str, int]] = None,
    highlight_stairwell: bool = False,
    height: int = 560,
    show_cols: bool = True,
    show_beams: bool = True,
    show_slabs: bool = True,
    live_preview: Optional[Dict[str, Any]] = None,
) -> go.Figure:
    """Chuyển đổi dữ liệu của tầng hiện hành sang bản vẽ 2D tách lớp đúng cho từng sub-tab."""
    mode_map = {
        "col": "column_only",
        "beam": "beam_only",
        "slab": "slab_only",
        "stair": "stair_only",
    }
    view_mode = mode_map.get(subtab_id, "beam_only")

    grid = info.grid
    is_bm_col = (int(story_index) == -1 and subtab_id == "col")
    safe_s_idx = 0 if is_bm_col else max(0, min(int(story_index), len(info.stories) - 1))
    story = info.stories[safe_s_idx]
    xs = _cum_coords(list(grid.x_spans_m))
    ys = _cum_coords(list(grid.y_spans_m))
    sync_column_layout_with_grid(info)

    pv_beam_dims = pv_beam_dims or {}
    pv_col_dims = pv_col_dims or {}
    pv_bay_h = pv_bay_h or {}
    pv_cant_h = pv_cant_h or {}
    conc_grade = str(getattr(info.materials, "concrete_grade", "B25") or "B25")

    lp = live_preview if (isinstance(live_preview, dict) and live_preview.get("enabled") and int(live_preview.get("story_idx", -999)) == int(story_index)) else None
    preview_highlight = bool(lp is not None)
    eff_show_cols = bool(show_cols or (subtab_id == "col" and preview_highlight))
    eff_show_beams = bool(show_beams or (subtab_id == "beam" and preview_highlight))
    eff_show_slabs = bool(show_slabs or (subtab_id == "slab" and preview_highlight))

    # 1. Danh sách Cột (độc lập theo tầng story_index & hỗ trợ preview sáng)
    columns: List[Dict[str, Any]] = []
    if eff_show_cols:
        def_cb = int(getattr(info.preliminary, "col_b_mm", 200) or 200)
        def_ch = int(getattr(info.preliminary, "col_h_mm", 300) or 300)
        col_secs = (getattr(getattr(info, "basement", None), "column_sections", {}) or {}) if is_bm_col else (getattr(story, "column_sections", {}) or {})
        live_c_map = lp.get("live_map") if (subtab_id == "col" and lp is not None) else None
        for ix, xl in enumerate(grid.x_labels):
            for iy, yl in enumerate(grid.y_labels):
                ax = make_column_axis_id(xl, yl)
                if isinstance(live_c_map, dict) and ax in live_c_map:
                    lrec = live_c_map[ax]
                    if not bool(lrec.get("active", True)):
                        continue
                    if ax in pv_col_dims:
                        cb, ch = pv_col_dims[ax]
                    elif ax in col_secs and isinstance(col_secs[ax], (tuple, list)) and len(col_secs[ax]) >= 2:
                        cb, ch = int(col_secs[ax][0]), int(col_secs[ax][1])
                    else:
                        cb, ch = def_cb, def_ch
                    ori_d = 90 if int(lrec.get("orientation_deg", 0) or 0) == 90 else 0
                    dim_x = max(0.10, float(cb if ori_d == 90 else ch) / 1000.0)
                    dim_y = max(0.10, float(ch if ori_d == 90 else cb) / 1000.0)
                    dx_m = int(lrec.get("edge_x", 0)) * 0.5 * dim_x
                    dy_m = int(lrec.get("edge_y", 0)) * 0.5 * dim_y
                    pl = {
                        "role": str(lrec.get("role", "")),
                        "x_center_m": round(float(xs[ix]) + dx_m, 4),
                        "y_center_m": round(float(ys[iy]) + dy_m, 4),
                        "dx_m": round(dx_m, 4),
                        "dy_m": round(dy_m, 4),
                        "dim_x_m": round(dim_x, 4),
                        "dim_y_m": round(dim_y, 4),
                    }
                else:
                    if not info.is_column_active(ax, story_index=int(story_index)):
                        continue
                    if ax in pv_col_dims:
                        cb, ch = pv_col_dims[ax]
                    elif ax in col_secs and isinstance(col_secs[ax], (tuple, list)) and len(col_secs[ax]) >= 2:
                        cb, ch = int(col_secs[ax][0]), int(col_secs[ax][1])
                    else:
                        cb, ch = def_cb, def_ch
                    pl = resolve_column_placement(info, ax, int(cb), int(ch), use_eccentric=True, story_index=int(story_index))
                columns.append(
                    {
                        "name": f"C-{ax}",
                        "axis": ax,
                        "role": pl["role"],
                        "x_m": pl["x_center_m"],
                        "y_m": pl["y_center_m"],
                        "dx_m": pl["dx_m"],
                        "dy_m": pl["dy_m"],
                        "dim_x_m": pl["dim_x_m"],
                        "dim_y_m": pl["dim_y_m"],
                        "b_mm": int(cb),
                        "h_mm": int(ch),
                        "story_height_m": float(getattr(story, "height_m", 3.4) or 3.4),
                        "concrete_grade": conc_grade,
                    }
                )

    # 2. Danh sách Dầm (chỉ lấy dầm đang active & căn biên theo Dầm biên / Dầm giữa)
    beams: List[Dict[str, Any]] = []
    if eff_show_beams:
        live_b_map = lp.get("live_map") if (subtab_id == "beam" and lp is not None) else None
        for bm in getattr(story, "beams", []) or []:
            lbm = live_b_map.get(bm.beam_id) if isinstance(live_b_map, dict) else None
            bm_act = bool(lbm["active"]) if isinstance(lbm, dict) else bool(getattr(bm, "active", True))
            if not bm_act:
                continue
            bb, bh = pv_beam_dims.get(bm.beam_id, (int(bm.b_mm), int(bm.h_mm)))
            bm_pos_r = str(lbm["position_role"]) if isinstance(lbm, dict) else str(getattr(bm, "position_role", "") or "")
            pl_b = resolve_beam_placement(
                info,
                float(bm.x1_m),
                float(bm.y1_m),
                float(bm.x2_m),
                float(bm.y2_m),
                b_mm=int(bb),
                position_role=bm_pos_r,
                is_secondary=bool(getattr(bm, "is_secondary", False)),
            )
            beams.append(
                {
                    "name": str(bm.label or bm.beam_id),
                    "beam_id": str(bm.beam_id),
                    "beam_type": str(getattr(bm, "beam_type", "Dầm chính") or "Dầm chính"),
                    "position_role": pl_b["position_role"],
                    "is_secondary": bool(getattr(bm, "is_secondary", False)),
                    "x1_m": pl_b["x1_m"],
                    "y1_m": pl_b["y1_m"],
                    "x2_m": pl_b["x2_m"],
                    "y2_m": pl_b["y2_m"],
                    "length_m": round(float(getattr(bm, "length_m", 0.0) or math.hypot(pl_b["x2_m"] - pl_b["x1_m"], pl_b["y2_m"] - pl_b["y1_m"])), 2),
                    "b_mm": int(bb),
                    "h_mm": int(bh),
                    "concrete_grade": conc_grade,
                }
            )

    # 3. Danh sách Ô sàn & Ban công
    slabs: List[Dict[str, Any]] = []
    if eff_show_slabs:
        live_s_modes = lp.get("bay_modes") if (subtab_id == "slab" and lp is not None) else None
        live_s_cants = lp.get("cantilevers") if (subtab_id == "slab" and lp is not None) else None
        m_c, r_c = 0, 0
        def_hs = int(getattr(info.preliminary, "slab_h_mm", 120) or 120)
        for ix in range(len(grid.x_spans_m)):
            for iy in range(len(grid.y_spans_m)):
                kb = f"{ix}-{iy}"
                md = live_s_modes[kb] if (isinstance(live_s_modes, dict) and kb in live_s_modes) else info.get_bay_mode(story, ix, iy)
                if md in ("Trống", "Cầu thang"):
                    continue
                if md == "Sân thượng":
                    r_c += 1
                    sname = make_slab_panel_id(md, r_c)
                else:
                    m_c += 1
                    sname = make_slab_panel_id(md, m_c)
                hs_val = int(pv_bay_h.get(kb, story.bay_thickness_mm.get(kb, def_hs)))
                lx_m = float(grid.x_spans_m[ix])
                ly_m = float(grid.y_spans_m[iy])
                ax_rng = f"({grid.x_labels[ix]}–{grid.x_labels[ix + 1]}) × ({grid.y_labels[iy]}–{grid.y_labels[iy + 1]})"
                slabs.append(
                    {
                        "name": sname,
                        "bay_key": kb,
                        "axis_range": ax_rng,
                        "mode": md,
                        "lx_m": lx_m,
                        "ly_m": ly_m,
                        "area_m2": round(lx_m * ly_m, 2),
                        "x0_m": xs[ix],
                        "y0_m": ys[iy],
                        "x1_m": xs[ix + 1],
                        "y1_m": ys[iy + 1],
                        "thickness_mm": hs_val,
                        "is_balcony": False,
                    }
                )

        front_c = float(live_s_cants["BC-FRONT"]) if (isinstance(live_s_cants, dict) and "BC-FRONT" in live_s_cants) else float(getattr(story, "front_cantilever_m", 0.0) or 0.0)
        if front_c > 1e-4:
            slabs.append(
                {
                    "name": "BC-Trước",
                    "mode": "Ban công mặt tiền",
                    "axis_range": f"Mặt tiền (trục {grid.y_labels[0]})",
                    "lx_m": float(xs[-1] - xs[0]),
                    "ly_m": front_c,
                    "area_m2": round(float(xs[-1] - xs[0]) * front_c, 2),
                    "x0_m": xs[0],
                    "y0_m": ys[0] - front_c,
                    "x1_m": xs[-1],
                    "y1_m": ys[0],
                    "thickness_mm": int(pv_cant_h.get("front", getattr(story, "front_cantilever_h_mm", def_hs) or def_hs)),
                    "is_balcony": True,
                }
            )
        rear_c = float(live_s_cants["BC-REAR"]) if (isinstance(live_s_cants, dict) and "BC-REAR" in live_s_cants) else float(getattr(story, "rear_cantilever_m", 0.0) or 0.0)
        if rear_c > 1e-4:
            slabs.append(
                {
                    "name": "BC-Sau",
                    "mode": "Ban công mặt hậu",
                    "axis_range": f"Mặt hậu (trục {grid.y_labels[-1]})",
                    "lx_m": float(xs[-1] - xs[0]),
                    "ly_m": rear_c,
                    "area_m2": round(float(xs[-1] - xs[0]) * rear_c, 2),
                    "x0_m": xs[0],
                    "y0_m": ys[-1],
                    "x1_m": xs[-1],
                    "y1_m": ys[-1] + rear_c,
                    "thickness_mm": int(pv_cant_h.get("rear", getattr(story, "rear_cantilever_h_mm", def_hs) or def_hs)),
                    "is_balcony": True,
                }
            )
        left_c = float(live_s_cants["BC-LEFT"]) if (isinstance(live_s_cants, dict) and "BC-LEFT" in live_s_cants) else float(getattr(story, "left_cantilever_m", 0.0) or 0.0)
        if left_c > 1e-4:
            slabs.append(
                {
                    "name": "BC-Trái",
                    "mode": "Ban công hông trái (lô góc)",
                    "axis_range": f"Hông trái (trục {grid.x_labels[0]})",
                    "lx_m": left_c,
                    "ly_m": float(ys[-1] - ys[0]),
                    "area_m2": round(left_c * float(ys[-1] - ys[0]), 2),
                    "x0_m": xs[0] - left_c,
                    "y0_m": ys[0],
                    "x1_m": xs[0],
                    "y1_m": ys[-1],
                    "thickness_mm": int(pv_cant_h.get("left", getattr(story, "left_cantilever_h_mm", def_hs) or def_hs)),
                    "is_balcony": True,
                }
            )
        right_c = float(live_s_cants["BC-RIGHT"]) if (isinstance(live_s_cants, dict) and "BC-RIGHT" in live_s_cants) else float(getattr(story, "right_cantilever_m", 0.0) or 0.0)
        if right_c > 1e-4:
            slabs.append(
                {
                    "name": "BC-Phải",
                    "mode": "Ban công hông phải (lô góc)",
                    "axis_range": f"Hông phải (trục {grid.x_labels[-1]})",
                    "lx_m": right_c,
                    "ly_m": float(ys[-1] - ys[0]),
                    "area_m2": round(right_c * float(ys[-1] - ys[0]), 2),
                    "x0_m": xs[-1],
                    "y0_m": ys[0],
                    "x1_m": xs[-1] + right_c,
                    "y1_m": ys[-1],
                    "thickness_mm": int(pv_cant_h.get("right", getattr(story, "right_cantilever_h_mm", def_hs) or def_hs)),
                    "is_balcony": True,
                }
            )

    # 4. Thông số Ô Cầu thang (+ Thang máy lồng tâm nếu bật)
    stair_dict: Optional[Dict[str, Any]] = None
    sw = getattr(info, "stairwell", None)
    if (
        sw is not None
        and bool(getattr(sw, "enabled", False))
        and int(sw.start_story_index) <= story_index <= int(sw.end_story_index)
    ):
        bix = max(0, min(int(sw.bay_ix), len(grid.x_spans_m) - 1))
        biy = max(0, min(int(sw.bay_iy), len(grid.y_spans_m) - 1))
        bx0, bx1 = xs[bix], xs[bix + 1]
        by0, by1 = ys[biy], ys[biy + 1]
        if bool(getattr(sw, "full_bay", True)):
            sx0, sy0, sx1, sy1 = bx0, by0, bx1, by1
        else:
            w_m = min(float(getattr(sw, "width_m", 2.4) or 2.4), bx1 - bx0)
            l_m = min(float(getattr(sw, "length_m", 4.0) or 4.0), by1 - by0)
            anc = str(getattr(sw, "anchor", "Trái") or "Trái")
            if anc == "Phải":
                sx0, sx1 = bx1 - w_m, bx1
                sy0, sy1 = by0, by0 + l_m
            elif anc == "Trên":
                sx0, sx1 = bx0, bx0 + w_m
                sy0, sy1 = by1 - l_m, by1
            elif anc == "Dưới":
                sx0, sx1 = bx0, bx0 + w_m
                sy0, sy1 = by0, by0 + l_m
            else:
                sx0, sx1 = bx0, bx0 + w_m
                sy0, sy1 = by0, by0 + l_m

        st0_i = max(0, min(int(sw.start_story_index), len(info.stories) - 1))
        st1_i = max(0, min(int(sw.end_story_index), len(info.stories) - 1))
        ev_cfg = getattr(info, "elevator", None)
        ev_rect_m = None
        ev_lbl = ""
        if ev_cfg is not None and bool(getattr(ev_cfg, "enabled", False)):
            ev_r = info.get_elevator_rect_in_bay(story_index)
            if ev_r is not None:
                ev_rect_m = list(ev_r)
                ev_lbl = f"THANG MÁY {int(getattr(ev_cfg, 'capacity_kg', 450) or 450)}kg"

        stair_dict = {
            "name": f"CẦU THANG ({getattr(sw, 'stair_type_code', '2_ve_chu_U')})",
            "stair_type_code": str(getattr(sw, "stair_type_code", "2_ve_chu_U") or "2_ve_chu_U"),
            "span_direction": str(getattr(sw, "span_direction", "Y") or "Y"),
            "bay_label": f"({grid.x_labels[bix]}–{grid.x_labels[bix + 1]}) × ({grid.y_labels[biy]}–{grid.y_labels[biy + 1]})",
            "story_range": f"{info.stories[st0_i].name} → {info.stories[st1_i].name}",
            "x0_m": sx0,
            "y0_m": sy0,
            "x1_m": sx1,
            "y1_m": sy1,
            "thickness_mm": int(getattr(sw, "waist_mm", 130) or 130),
            "num_steps": int(getattr(sw, "num_steps", 21) or 21),
            "tread_mm": float(getattr(sw, "tread_mm", 260.0) or 260.0),
            "flight_width_m": float(getattr(sw, "flight_width_m", 1.1) or 1.1),
            "flight_width_mm": int(round(float(getattr(sw, "flight_width_m", 1.1) or 1.1) * 1000)),
            "landing_width_m": float(getattr(sw, "landing_width_m", 1.1) or 1.1),
            "landing_beam_h_mm": int(getattr(sw, "landing_beam_h_mm", 300) or 300),
            "flight1_steps": int(getattr(sw, "flight1_steps", 12) or 12),
            "middle_flight_steps": int(getattr(sw, "middle_flight_steps", 3) or 3),
            "elevator_rect_m": ev_rect_m,
            "elevator_label": ev_lbl,
            "highlight": False,
        }

    return plot_layered_story_plan(
        view_mode=view_mode,
        x_spans=list(grid.x_spans_m),
        y_spans=list(grid.y_spans_m),
        columns=columns,
        beams=beams,
        slabs=slabs,
        stair=stair_dict,
        floor_label=floor_label,
        x_labels=list(grid.x_labels),
        y_labels=list(grid.y_labels),
        height=height,
        preview_highlight=preview_highlight,
    )


def _norm_dim_pair(val: Any) -> Optional[Tuple[int, int]]:
    if isinstance(val, (tuple, list)) and len(val) >= 2:
        return (int(val[0]), int(val[1]))
    return None


def _build_draft_by_category(
    draft: Dict[str, Tuple[int, int]],
    all_detailed: List[Any],
    category: str,
) -> Dict[str, Tuple[int, int]]:
    out: Dict[str, Tuple[int, int]] = {}
    for el in all_detailed:
        if getattr(el, "category", "") != category:
            continue
        pair = _norm_dim_pair(draft.get(el.uid))
        if pair is None:
            pair = (int(getattr(el, "cur_b_mm", 0) or 0), int(getattr(el, "cur_h_mm", 0) or 0))
        out[str(el.uid)] = pair
    return out


def build_subtab_payload(
    subtab_id: str,
    info: ProjectInfo,
    draft: Dict[str, Tuple[int, int]],
    all_detailed: List[Any],
    k_ecc: float,
) -> Dict[str, Any]:
    """Tạo chữ ký dữ liệu chuẩn cho từng sub-tab (col/beam/slab/stair/substructure/overview_3d)."""
    mat_sig = {
        "c": str(info.materials.concrete_grade),
        "m": str(info.materials.main_rebar_grade),
        "s": str(info.materials.slab_rebar_grade),
        "st": str(info.materials.stirrup_rebar_grade),
    }

    if subtab_id == "col":
        col_draft = _build_draft_by_category(draft, all_detailed, "Cột")
        cmap = sync_column_layout_with_grid(info)
        col_layout_sig = {
            ax: (str(rec.get("role", "")), bool(rec.get("active", True)), int(rec.get("edge_x", 0)), int(rec.get("edge_y", 0)), int(rec.get("orientation_deg", 0) or 0), str(rec.get("edge_align", "Tự động") or "Tự động"))
            for ax, rec in sorted(cmap.items())
        }
        per_story_col_sig = {
            str(si): {
                ax: (str(r.get("role", "")), bool(r.get("active", True)), int(r.get("edge_x", 0)), int(r.get("edge_y", 0)), int(r.get("orientation_deg", 0) or 0))
                for ax, r in sorted(info.get_story_column_layout(si).items())
            }
            for si in (([-1] if (getattr(info, "basement", None) is not None and info.basement.enabled) else []) + list(range(len(info.stories))))
        }
        return {
            "mat": mat_sig,
            "k_ecc": round(float(k_ecc), 3),
            "col_layout": col_layout_sig,
            "per_story_col_layout": per_story_col_sig,
            "col_draft": col_draft,
        }

    if subtab_id == "beam":
        beam_draft = _build_draft_by_category(draft, all_detailed, "Dầm")
        story_beams_meta = [
            [
                (
                    str(b.beam_id),
                    str(b.label),
                    str(getattr(b, "beam_type", "")),
                    str(getattr(b, "position_role", "")),
                    bool(b.active),
                    bool(b.is_secondary),
                    round(float(b.x1_m), 3),
                    round(float(b.y1_m), 3),
                    round(float(b.x2_m), 3),
                    round(float(b.y2_m), 3),
                )
                for b in s.beams
            ]
            for s in info.stories
        ]
        return {
            "mat": mat_sig,
            "beam_draft": beam_draft,
            "story_beams_meta": story_beams_meta,
        }

    if subtab_id == "slab":
        slab_draft = _build_draft_by_category(draft, all_detailed, "Sàn & Ban công")
        story_slabs_meta = [
            {
                "modes": {str(k): str(v) for k, v in (s.bay_modes or {}).items()},
                "funcs": {str(k): str(v) for k, v in (getattr(s, "bay_functions", None) or {}).items()},
                "fc": round(float(getattr(s, "front_cantilever_m", 0.0) or 0.0), 3),
                "rc": round(float(getattr(s, "rear_cantilever_m", 0.0) or 0.0), 3),
                "lc": round(float(getattr(s, "left_cantilever_m", 0.0) or 0.0), 3),
                "rgc": round(float(getattr(s, "right_cantilever_m", 0.0) or 0.0), 3),
                "ops": list(getattr(s, "slab_openings", None) or []),
            }
            for s in info.stories
        ]
        from ui.components.p1_ground_slab import get_or_sync_ground_slab

        g_slab = get_or_sync_ground_slab(info)
        return {
            "mat": mat_sig,
            "ground_slab": {
                "system": str(g_slab.get("system", "")),
                "default_h_mm": int(g_slab.get("default_h_mm", 100) or 100),
                "bay_modes": {str(k): str(v) for k, v in (g_slab.get("bay_modes") or {}).items()},
                "bay_thickness_mm": {str(k): int(v) for k, v in (g_slab.get("bay_thickness_mm") or {}).items()},
            },
            "slab_draft": slab_draft,
            "story_slabs_meta": story_slabs_meta,
        }

    if subtab_id == "wall":
        flay_w = getattr(info.soil, "foundation_layout", None)
        return {
            "story_walls": [
                [
                    (
                        str(w.segment_id),
                        int(w.thickness_mm),
                        round(float(w.opening_ratio), 3),
                        str(w.brick_type),
                        round(float(w.custom_height_m), 2),
                    )
                    for w in s.walls
                ]
                for s in info.stories
            ],
            "part_walls": [
                [
                    (str(pw.wall_id), str(pw.bay_key), round(float(pw.length_m), 2), int(pw.thickness_mm), str(pw.orientation))
                    for pw in s.slab_partition_walls
                ]
                for s in info.stories
            ],
            "ground_walls": (flay_w.get("ground_walls") if isinstance(flay_w, dict) else None),
        }

    if subtab_id == "stair":
        sw = info.stairwell
        ev = info.elevator
        return {
            "enabled": bool(sw.enabled),
            "type": str(getattr(sw, "stair_type_code", "")),
            "bay": (int(sw.bay_ix), int(sw.bay_iy), bool(sw.full_bay)),
            "dims": (
                round(float(sw.width_m), 3),
                round(float(sw.length_m), 3),
                str(sw.anchor),
                str(sw.span_direction),
                int(sw.start_story_index),
                int(sw.end_story_index),
                int(sw.num_steps),
                round(float(sw.tread_mm), 1),
                int(sw.waist_mm),
                round(float(sw.flight_width_m), 3),
                round(float(sw.landing_width_m), 3),
                int(sw.landing_beam_h_mm),
                int(getattr(sw, "flight1_steps", 12) or 12),
                int(getattr(sw, "middle_flight_steps", 3) or 3),
            ),
            "elevator": (
                bool(ev.enabled),
                bool(ev.inside_stair_u3),
                int(ev.capacity_kg),
                str(ev.shaft_type),
                round(float(ev.shaft_w_m), 2),
                round(float(ev.shaft_l_m), 2),
                round(float(ev.pit_depth_m), 2),
            ),
        }

    if subtab_id == "substructure":
        fnd_draft = _build_draft_by_category(draft, all_detailed, "Móng")
        sub_cfg = get_or_sync_substructure_config(info)
        soil = info.soil
        return {
            "mat": mat_sig,
            "fnd_type": str(getattr(soil, "foundation_type", "")),
            "neck_h": round(float(getattr(soil, "foundation_neck_height_m", 0.0) or 0.0), 3),
            "wall_load": round(float(getattr(soil, "tie_beam_wall_load_kN_m", 0.0) or 0.0), 3),
            "pile_sec": int(getattr(soil, "pile_section_mm", 250) or 250),
            "pile_len": round(float(getattr(soil, "pile_length_m", 12.0) or 12.0), 2),
            "pile_cap": round(float(getattr(soil, "pile_capacity_kN", 250.0) or 250.0), 1),
            "prelim_suggested": bool((getattr(soil, "foundation_layout", None) or {}).get("prelim_suggested", False)),
            "fnd_confirm_rev": int((getattr(soil, "foundation_layout", None) or {}).get("fnd_confirm_rev", 0)),
            "fnd_draft": fnd_draft,
            "sub_v2": sub_cfg.to_dict(),
        }

    from ui.components.p1_overview_helpers import (
        filter_drawn_prelim_elements,
        get_drawn_summary_status,
    )

    sub_cfg = get_or_sync_substructure_config(info)
    drawn_map = filter_drawn_prelim_elements(info, all_detailed)
    drawn_els = drawn_map["all"]
    drawn_stat = get_drawn_summary_status(info)
    drawn_draft_norm = {
        str(el.uid): (_norm_dim_pair(draft.get(el.uid)) or (int(el.cur_b_mm), int(el.cur_h_mm)))
        for el in drawn_els
    }
    cmap = sync_column_layout_with_grid(info)
    flay = getattr(info.soil, "foundation_layout", None)
    return {
        "mat": mat_sig,
        "col_layout": {ax: (rec.get("role"), bool(rec.get("active", True))) for ax, rec in sorted(cmap.items())},
        "draw_status": {
            "col": list(drawn_stat["col_drawn"]),
            "beam": list(drawn_stat["beam_drawn"]),
            "slab": list(drawn_stat["slab_drawn"]),
            "fnd": bool(drawn_stat["fnd_suggested"]),
        },
        "fnd_confirm_rev": int(flay.get("fnd_confirm_rev", 0)) if isinstance(flay, dict) else 0,
        "draft": drawn_draft_norm,
        "sub_v2": sub_cfg.to_dict(),
        "stair_enabled": bool(info.stairwell.enabled),
        "elevator_enabled": bool(getattr(getattr(info, "elevator", None), "enabled", False)),
        "ground_slab": flay.get("ground_floor_slab") if isinstance(flay, dict) else None,
    }
