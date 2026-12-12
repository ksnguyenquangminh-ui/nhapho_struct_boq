"""Đồng bộ dữ liệu CAD Tương tác cho 3 phân hệ Tường, Cầu thang/Thang máy & Phần ngầm — Đợt 102B.

Thuần Python (0 import streamlit, 0 import ui).
"""

from __future__ import annotations

import copy
import math
from typing import Any, Dict, List, Optional, Tuple

from core.design.stair_design import STAIR_TYPE_OPTIONS
from core.geometry.cad_story_scope import resolve_target_story_indices
from core.geometry.column_cad_sync import _get_story_active_bboxes
from core.geometry.layout_resolver import resolve_beam_placement
from core.loads.dead_live_load import (
    WALL_DRAW_PRESETS,
    WALL_MATERIAL_LABELS,
    calc_wall_line_load,
    get_wall_material_physics_map,
)
from models.project_submodels import (
    STAIR_ANCHORS,
    WALL_BRICK_TYPES,
    SlabPartitionWall,
    get_wall_height_on_story_beam_m,
)
from models.substructure_model import save_substructure_config


def _resolve_story_support_beams(info: Any, story: Any) -> List[Dict[str, Any]]:
    from core.geometry.unified_cad_scene import resolve_unified_story_beam_geometry

    out: List[Dict[str, Any]] = []
    for bm in getattr(story, "beams", None) or []:
        if not getattr(bm, "active", True):
            continue
        g = resolve_unified_story_beam_geometry(info, bm)
        out.append(
            {
                "beam_id": str(bm.beam_id),
                "label": str(bm.label),
                "beam_type": str(bm.beam_type),
                "is_secondary": bool(bm.is_secondary),
                "b_mm": int(bm.b_mm),
                "h_mm": int(bm.h_mm),
                "x1_m": g["x1_m"],
                "y1_m": g["y1_m"],
                "x2_m": g["x2_m"],
                "y2_m": g["y2_m"],
            }
        )
    return out


def _wall_segment_coords(info: Any, story: Any, w: Any) -> Tuple[float, float, float, float, bool, int]:
    """Lấy tọa độ tim dầm mang tường (đã ép mép cột thống nhất qua Unified Scene), trạng thái active dầm và h_dầm."""
    from core.geometry.unified_cad_scene import resolve_unified_story_beam_geometry

    bid = str(getattr(w, "beam_id", "") or f"B{str(w.direction).upper()}-{w.axis_label}-{w.span_index}")
    bm_map = {str(b.beam_id): b for b in getattr(story, "beams", None) or []}
    bm = bm_map.get(bid)
    if bm is not None:
        g = resolve_unified_story_beam_geometry(info, bm)
        return (g["x1_m"], g["y1_m"], g["x2_m"], g["y2_m"], bool(bm.active), int(bm.h_mm))
    xs, ys = list(info.grid.x_coords_m), list(info.grid.y_coords_m)
    xl, yl = list(info.grid.x_labels), list(info.grid.y_labels)
    d_up = str(getattr(w, "direction", "X") or "X").upper()
    sp_i = int(getattr(w, "span_index", 0) or 0)
    if d_up == "X" and w.axis_label in yl and 0 <= sp_i < len(xs) - 1:
        y_v = float(ys[yl.index(w.axis_label)])
        return xs[sp_i], y_v, xs[sp_i + 1], y_v, True, int(info.preliminary.main_beam_h_mm)
    if d_up == "Y" and w.axis_label in xl and 0 <= sp_i < len(ys) - 1:
        x_v = float(xs[xl.index(w.axis_label)])
        return x_v, ys[sp_i], x_v, ys[sp_i + 1], True, int(info.preliminary.sec_beam_h_mm)
    return 0.0, 0.0, 0.0, 0.0, False, int(info.preliminary.sec_beam_h_mm)


def _partition_wall_coords(info: Any, pw: Any) -> Tuple[float, float, float, float]:
    xs, ys = list(info.grid.x_coords_m), list(info.grid.y_coords_m)
    try:
        ix, iy = (int(v) for v in str(pw.bay_key).split("-"))
    except Exception:
        ix, iy = 0, 0
    ix = max(0, min(ix, len(xs) - 2))
    iy = max(0, min(iy, len(ys) - 2))
    bx0, bx1 = float(xs[ix]), float(xs[ix + 1])
    by0, by1 = float(ys[iy]), float(ys[iy + 1])
    off = max(0.08, min(0.92, float(getattr(pw, "offset_ratio", 0.5) or 0.5)))
    wlen = max(0.4, float(getattr(pw, "length_m", 2.0) or 2.0))
    if str(getattr(pw, "orientation", "X") or "X").upper() == "X":
        ym = by0 + off * (by1 - by0)
        eff_l = min(wlen, max(0.4, bx1 - bx0))
        xm = 0.5 * (bx0 + bx1)
        return round(xm - 0.5 * eff_l, 3), round(ym, 3), round(xm + 0.5 * eff_l, 3), round(ym, 3)
    xm = bx0 + off * (bx1 - bx0)
    eff_l = min(wlen, max(0.4, by1 - by0))
    ym = 0.5 * (by0 + by1)
    return round(xm, 3), round(ym - 0.5 * eff_l, 3), round(xm, 3), round(ym + 0.5 * eff_l, 3)


def _default_partition_height_m(info: Any, story_index: int) -> float:
    """Chiều cao mặc định vách ngăn trên sàn (H tầng tương ứng trừ chiều dày sàn)."""
    stories = getattr(info, "stories", None) or []
    if not stories:
        return 3.0
    if int(story_index) == -1:
        st0 = stories[0]
        h_s = float(getattr(st0, "height_m", 3.6) or 3.6)
        h_sl = float(getattr(info.preliminary, "slab_h_mm", 120) or 120) / 1000.0
        return round(max(1.0, h_s - h_sl), 2)
    s_idx = max(0, min(int(story_index), len(stories) - 1))
    st = stories[s_idx]
    h_room = float(stories[s_idx + 1].height_m) if (not st.is_roof and s_idx + 1 < len(stories)) else float(st.height_m)
    h_sl = float(getattr(info.preliminary, "slab_h_mm", 120) or 120) / 1000.0
    return round(max(1.0, h_room - h_sl), 2)


def _wall_align_label(align_mode: str) -> str:
    m = str(align_mode or "center").strip().lower()
    if m == "edge_left":
        return "Biên trái"
    if m == "edge_right":
        return "Biên phải"
    return "Tim tường"


def build_story_wall_cad_payload(
    info: Any,
    story_index: int,
    story_label: str,
    locked: bool = False,
) -> Dict[str, Any]:
    """Đóng gói dữ liệu CAD Tương tác cho Tab 4. Tường — thống nhất cả Tầng 1 Đà kiềng (-1) & các tầng trên (0..N-1)."""
    info.ensure_story_layouts()
    xs = [round(float(v), 4) for v in info.grid.x_coords_m]
    ys = [round(float(v), 4) for v in info.grid.y_coords_m]
    xl = list(info.grid.x_labels)
    yl = list(info.grid.y_labels)
    is_ground = (int(story_index) == -1)

    walls_out: List[Dict[str, Any]] = []
    part_out: List[Dict[str, Any]] = []

    if is_ground:
        from ui.components.p2_ground_loads_calc import (
            _default_t1_wall_height_m,
            _get_datum_wall_support_segments,
            get_or_sync_ground_wall_configs,
        )

        from core.geometry.unified_cad_scene import resolve_unified_ground_support_beams

        segs = _get_datum_wall_support_segments(info)
        unified_g_beams = resolve_unified_ground_support_beams(info, include_same_elev_ties=True)
        unified_g_by_key = {str(b["seg_key"]): b for b in unified_g_beams}
        w_cfgs = get_or_sync_ground_wall_configs(info)
        support_beams: List[Dict[str, Any]] = []
        for seg in segs:
            sk = str(seg["seg_key"])
            ub = unified_g_by_key.get(sk)
            wc = w_cfgs.get(sk, {})
            th = int(wc.get("thickness_mm", 0) or 0)
            op_r = round(float(wc.get("opening_ratio", 0.0) or 0.0), 3)
            bt = str(wc.get("brick_type", WALL_BRICK_TYPES[0]))
            bt = bt if bt in WALL_BRICK_TYPES else WALL_BRICK_TYPES[0]
            cust_h = round(float(wc.get("custom_height_m", 0.0) or 0.0), 2)
            auto_h = round(float(_default_t1_wall_height_m(info, seg)), 2)
            eff_h = cust_h if cust_h > 0.05 else auto_h
            align_m = str(wc.get("align_mode", "center") or "center")
            wl = calc_wall_line_load(eff_h, th, brick_type=bt, opening_ratio=op_r) if th > 0 else {"gk_kN_m": 0.0, "gd_kN_m": 0.0}
            if ub is not None:
                x1, y1, x2, y2 = float(ub["x1_m"]), float(ub["y1_m"]), float(ub["x2_m"]), float(ub["y2_m"])
            else:
                x1, y1, x2, y2 = round(float(seg["x1_m"]), 4), round(float(seg["y1_m"]), 4), round(float(seg["x2_m"]), 4), round(float(seg["y2_m"]), 4)
            bm_b = int(seg.get("b_mm", 200) or 200)
            bm_h = int(seg.get("h_mm", 350) or 350)
            support_beams.append(
                {
                    "beam_id": sk,
                    "label": str(seg.get("beam_name", sk)),
                    "beam_type": str(seg.get("kind", "Đà kiềng")),
                    "is_secondary": False,
                    "b_mm": bm_b,
                    "h_mm": bm_h,
                    "x1_m": x1, "y1_m": y1, "x2_m": x2, "y2_m": y2,
                }
            )
            walls_out.append(
                {
                    "segment_id": sk,
                    "span_name": f"{seg.get('beam_name', sk)} ({seg.get('node_start', '')}–{seg.get('node_end', '')})",
                    "direction": str(seg.get("axis_dir", "X")),
                    "beam_id": sk,
                    "beam_b_mm": bm_b,
                    "beam_h_mm": bm_h,
                    "beam_active": True,
                    "x1_m": x1, "y1_m": y1, "x2_m": x2, "y2_m": y2,
                    "length_m": round(float(seg.get("length_m", math.hypot(x2 - x1, y2 - y1))), 2),
                    "thickness_mm": th,
                    "opening_ratio": op_r,
                    "brick_type": bt,
                    "align_mode": align_m,
                    "height_mode": "custom" if cust_h > 0.05 else "auto",
                    "custom_height_m": cust_h,
                    "auto_height_m": auto_h,
                    "eff_height_m": round(float(eff_h), 2),
                    "gk_kN_m": round(float(wl["gk_kN_m"]), 2),
                    "gd_kN_m": round(float(wl["gd_kN_m"]), 2),
                }
            )

        lay = getattr(info.soil, "foundation_layout", None) or {}
        raw_pws = lay.get("substructure_v2_partition_walls") if isinstance(lay.get("substructure_v2_partition_walls"), list) else []
        def_pw_h = _default_partition_height_m(info, -1)
        for k_p, pw in enumerate(raw_pws, start=1):
            if not isinstance(pw, dict):
                continue
            th_p = int(pw.get("thickness_mm", 100) or 100)
            op_p = round(float(pw.get("opening_ratio", 0.0) or 0.0), 3)
            bt_p = str(pw.get("brick_type", WALL_BRICK_TYPES[0]))
            bt_p = bt_p if bt_p in WALL_BRICK_TYPES else WALL_BRICK_TYPES[0]
            h_mode_p = str(pw.get("height_mode", "auto") or "auto")
            h_val_p = round(float(pw.get("height_m", def_pw_h) or def_pw_h), 2)
            eff_hp = def_pw_h if h_mode_p == "auto" else max(0.5, h_val_p)
            wl_p = calc_wall_line_load(eff_hp, th_p, brick_type=bt_p, opening_ratio=op_p)
            part_out.append(
                {
                    "wall_id": str(pw.get("wall_id") or f"SPW-T1-{k_p}"),
                    "bay_key": str(pw.get("bay_key") or "0-0"),
                    "name": str(pw.get("name") or f"Vách ngăn T1-{k_p}"),
                    "orientation": str(pw.get("orientation") or "X"),
                    "offset_ratio": round(float(pw.get("offset_ratio", 0.5) or 0.5), 3),
                    "length_m": round(float(pw.get("length_m", 2.0) or 2.0), 2),
                    "height_mode": h_mode_p,
                    "auto_height_m": def_pw_h,
                    "height_m": eff_hp,
                    "thickness_mm": th_p,
                    "opening_ratio": op_p,
                    "brick_type": bt_p,
                    "align_mode": str(pw.get("align_mode") or "center"),
                    "x1_m": round(float(pw.get("x1_m", 0.0) or 0.0), 3),
                    "y1_m": round(float(pw.get("y1_m", 0.0) or 0.0), 3),
                    "x2_m": round(float(pw.get("x2_m", 1.0) or 1.0), 3),
                    "y2_m": round(float(pw.get("y2_m", 0.0) or 0.0), 3),
                    "gk_kN_m": round(float(wl_p["gk_kN_m"]), 2),
                    "gd_kN_m": round(float(wl_p["gd_kN_m"]), 2),
                    "bay_mode": "Sàn Tầng 1",
                }
            )
        story_h_m = round(float(info.stories[0].height_m), 2) if info.stories else 3.6
        support_cols = _get_story_active_bboxes(info, 0)
        bay_modes = {f"{ix}-{iy}": "Sàn Tầng 1" for ix in range(len(info.grid.x_spans_m)) for iy in range(len(info.grid.y_spans_m))}
        s_idx_out = -1
    else:
        s_idx = max(0, min(int(story_index), len(info.stories) - 1))
        story = info.stories[s_idx]
        s_idx_out = s_idx
        support_beams = _resolve_story_support_beams(info, story)
        support_cols = _get_story_active_bboxes(info, s_idx)
        bm_b_map = {str(b.beam_id): int(b.b_mm) for b in getattr(story, "beams", None) or []}
        align_store = (getattr(info.soil, "foundation_layout", None) or {}).get(f"wall_align_s{s_idx}", {})
        if not isinstance(align_store, dict):
            align_store = {}

        for w in getattr(story, "walls", None) or []:
            x1, y1, x2, y2, bm_act, h_bm_mm = _wall_segment_coords(info, story, w)
            is_perim = (
                (str(w.direction).upper() == "X" and w.axis_label in (yl[0], yl[-1]))
                or (str(w.direction).upper() == "Y" and w.axis_label in (xl[0], xl[-1]))
            )
            auto_h = get_wall_height_on_story_beam_m(info, s_idx, h_bm_mm, is_perim, 0.0)
            cust_h = round(float(getattr(w, "custom_height_m", 0.0) or 0.0), 2)
            eff_h = get_wall_height_on_story_beam_m(info, s_idx, h_bm_mm, is_perim, cust_h)
            op_r = 0.0 if (story.is_roof and is_perim and cust_h <= 0.0) else float(w.opening_ratio)
            bt = str(w.brick_type) if str(w.brick_type) in WALL_BRICK_TYPES else WALL_BRICK_TYPES[0]
            wl = calc_wall_line_load(eff_h, int(w.thickness_mm), brick_type=bt, opening_ratio=op_r) if bm_act else {"gd_kN_m": 0.0, "gk_kN_m": 0.0}
            bid = str(getattr(w, "beam_id", "") or f"B{str(w.direction).upper()}-{w.axis_label}-{w.span_index}")
            walls_out.append(
                {
                    "segment_id": str(w.segment_id),
                    "span_name": str(w.span_name),
                    "direction": str(w.direction),
                    "beam_id": bid,
                    "beam_b_mm": bm_b_map.get(bid, int(info.preliminary.main_beam_b_mm)),
                    "beam_h_mm": int(h_bm_mm),
                    "beam_active": bool(bm_act),
                    "x1_m": x1, "y1_m": y1, "x2_m": x2, "y2_m": y2,
                    "length_m": round(math.hypot(x2 - x1, y2 - y1), 2),
                    "thickness_mm": int(w.thickness_mm),
                    "opening_ratio": round(float(w.opening_ratio), 3),
                    "brick_type": bt,
                    "align_mode": str(align_store.get(str(w.segment_id), "center") or "center"),
                    "height_mode": "custom" if cust_h > 0.05 else "auto",
                    "custom_height_m": cust_h,
                    "auto_height_m": round(float(auto_h), 2),
                    "eff_height_m": round(float(eff_h), 2),
                    "gk_kN_m": round(float(wl["gk_kN_m"]), 2),
                    "gd_kN_m": round(float(wl["gd_kN_m"]), 2),
                }
            )

        def_pw_h = _default_partition_height_m(info, s_idx)
        pw_meta_store = (getattr(info.soil, "foundation_layout", None) or {}).get(f"pwall_meta_s{s_idx}", {})
        if not isinstance(pw_meta_store, dict):
            pw_meta_store = {}
        for pw in getattr(story, "slab_partition_walls", None) or []:
            pm = pw_meta_store.get(str(pw.wall_id), {}) if isinstance(pw_meta_store.get(str(pw.wall_id)), dict) else {}
            if all(k in pm for k in ("x1_m", "y1_m", "x2_m", "y2_m")):
                px1, py1, px2, py2 = float(pm["x1_m"]), float(pm["y1_m"]), float(pm["x2_m"]), float(pm["y2_m"])
            else:
                px1, py1, px2, py2 = _partition_wall_coords(info, pw)
            bt_p = str(pw.brick_type) if str(pw.brick_type) in WALL_BRICK_TYPES else WALL_BRICK_TYPES[0]
            h_mode_p = str(pm.get("height_mode") or ("auto" if abs(float(pw.height_m) - def_pw_h) < 0.06 else "custom"))
            wl_p = calc_wall_line_load(float(pw.height_m), int(pw.thickness_mm), bt_p, opening_ratio=float(pw.opening_ratio))
            part_out.append(
                {
                    "wall_id": str(pw.wall_id),
                    "bay_key": str(pw.bay_key),
                    "name": str(pw.name),
                    "orientation": str(pw.orientation),
                    "offset_ratio": round(float(getattr(pw, "offset_ratio", 0.5) or 0.5), 3),
                    "length_m": round(float(pw.length_m), 2),
                    "height_mode": h_mode_p,
                    "auto_height_m": def_pw_h,
                    "height_m": round(float(pw.height_m), 2),
                    "thickness_mm": int(pw.thickness_mm),
                    "opening_ratio": round(float(pw.opening_ratio), 3),
                    "brick_type": bt_p,
                    "align_mode": str(pm.get("align_mode") or "center"),
                    "x1_m": round(px1, 3), "y1_m": round(py1, 3), "x2_m": round(px2, 3), "y2_m": round(py2, 3),
                    "gk_kN_m": round(float(wl_p["gk_kN_m"]), 2),
                    "gd_kN_m": round(float(wl_p["gd_kN_m"]), 2),
                    "bay_mode": str((story.bay_modes or {}).get(str(pw.bay_key), "Sàn chính")),
                }
            )
        story_h_m = round(float(story.height_m), 2)
        bay_modes = {
            f"{ix}-{iy}": str(info.get_bay_mode(story, ix, iy))
            for ix in range(len(info.grid.x_spans_m))
            for iy in range(len(info.grid.y_spans_m))
        }

    from core.geometry.cad_inspector_meta import build_cad_inspector_meta
    from core.geometry.unified_cad_scene import attach_unified_scene_to_payload

    payload = {
        "story_index": s_idx_out,
        "story_label": str(story_label),
        "is_ground": is_ground,
        "locked": bool(locked),
        "not_drawn": False,
        "width_m": round(float(info.grid.total_width_m), 3),
        "length_m": round(float(info.grid.total_length_m), 3),
        "grid_x_m": xs,
        "grid_y_m": ys,
        "grid_x_labels": xl,
        "grid_y_labels": yl,
        "story_height_m": story_h_m,
        "default_partition_height_m": _default_partition_height_m(info, story_index),
        "support_columns": support_cols,
        "support_beams": support_beams,
        "bay_modes": bay_modes,
        "walls": walls_out,
        "partition_walls": part_out,
        "brick_types": list(WALL_BRICK_TYPES),
        "brick_labels": dict(WALL_MATERIAL_LABELS),
        "wall_presets": list(WALL_DRAW_PRESETS),
        "wall_physics": get_wall_material_physics_map(),
        "cad_inspector_meta": build_cad_inspector_meta(info, s_idx_out, "walls"),
    }
    return attach_unified_scene_to_payload(payload, info, s_idx_out, mode="walls")


def apply_story_wall_cad_commit(
    info: Any,
    story_index: int,
    cad_walls: List[Dict[str, Any]],
    cad_partition_walls: List[Dict[str, Any]],
    edit_scope: str = "one",
) -> Dict[str, Any]:
    """Ghi ngược thay đổi Tường từ CAD Tương tác (cả Tầng 1 Đà kiềng -1 & Tầng trên 0..N-1) vào ProjectInfo."""
    xs, ys = list(info.grid.x_coords_m), list(info.grid.y_coords_m)
    if getattr(info, "soil", None) is not None and not isinstance(getattr(info.soil, "foundation_layout", None), dict):
        info.soil.foundation_layout = {}
    flay = info.soil.foundation_layout if getattr(info, "soil", None) is not None else {}

    if int(story_index) == -1:
        from ui.components.p2_ground_loads_calc import get_or_sync_ground_wall_configs

        w_cfgs = get_or_sync_ground_wall_configs(info)
        for raw in cad_walls or []:
            sk = str(raw.get("segment_id") or "")
            if sk not in w_cfgs:
                continue
            bt = str(raw.get("brick_type") or w_cfgs[sk].get("brick_type") or WALL_BRICK_TYPES[0])
            h_mode = str(raw.get("height_mode") or ("custom" if float(raw.get("custom_height_m", 0.0) or 0.0) > 0.05 else "auto"))
            cust_h = 0.0 if h_mode == "auto" else max(0.5, round(float(raw.get("custom_height_m", 0.0) or 0.0), 2))
            w_cfgs[sk] = {
                "thickness_mm": max(0, int(raw.get("thickness_mm", 0) or 0)),
                "opening_ratio": max(0.0, min(0.7, round(float(raw.get("opening_ratio", 0.0) or 0.0), 3))),
                "brick_type": bt if bt in WALL_BRICK_TYPES else WALL_BRICK_TYPES[0],
                "custom_height_m": cust_h,
                "align_mode": str(raw.get("align_mode") or "center"),
            }
        flay["substructure_v2_walls"] = w_cfgs

        def_h_t1 = _default_partition_height_m(info, -1)
        new_t1_pws: List[Dict[str, Any]] = []
        for k_i, raw_p in enumerate(cad_partition_walls or [], start=1):
            x1 = float(raw_p.get("x1_m", 0.0) or 0.0)
            y1 = float(raw_p.get("y1_m", 0.0) or 0.0)
            x2 = float(raw_p.get("x2_m", 0.0) or 0.0)
            y2 = float(raw_p.get("y2_m", 0.0) or 0.0)
            mx, my = 0.5 * (x1 + x2), 0.5 * (y1 + y2)
            ix = next((i for i in range(len(xs) - 1) if xs[i] - 0.05 <= mx <= xs[i + 1] + 0.05), 0)
            iy = next((j for j in range(len(ys) - 1) if ys[j] - 0.05 <= my <= ys[j + 1] + 0.05), 0)
            seg_len = math.hypot(x2 - x1, y2 - y1)
            length_m = round(max(0.35, float(raw_p.get("length_m") or seg_len or 2.0)), 2)
            orient = "X" if abs(x2 - x1) >= abs(y2 - y1) else "Y"
            off_r = ((my - ys[iy]) / max(ys[iy + 1] - ys[iy], 0.2)) if orient == "X" else ((mx - xs[ix]) / max(xs[ix + 1] - xs[ix], 0.2))
            bt_p = str(raw_p.get("brick_type") or WALL_BRICK_TYPES[0])
            h_mode_p = str(raw_p.get("height_mode") or "auto")
            h_p = def_h_t1 if h_mode_p == "auto" else round(max(0.5, float(raw_p.get("height_m", def_h_t1) or def_h_t1)), 2)
            new_t1_pws.append(
                {
                    "wall_id": str(raw_p.get("wall_id") or f"SPW-T1-{k_i}"),
                    "bay_key": f"{ix}-{iy}",
                    "name": str(raw_p.get("name") or f"Vách ngăn T1-{k_i}").strip() or f"Vách ngăn T1-{k_i}",
                    "orientation": orient,
                    "offset_ratio": round(max(0.05, min(0.95, off_r)), 3),
                    "length_m": length_m,
                    "height_mode": h_mode_p,
                    "height_m": h_p,
                    "thickness_mm": max(50, int(raw_p.get("thickness_mm", 100) or 100)),
                    "opening_ratio": max(0.0, min(0.7, round(float(raw_p.get("opening_ratio", 0.0) or 0.0), 3))),
                    "brick_type": bt_p if bt_p in WALL_BRICK_TYPES else WALL_BRICK_TYPES[0],
                    "align_mode": str(raw_p.get("align_mode") or "center"),
                    "x1_m": round(x1, 3), "y1_m": round(y1, 3), "x2_m": round(x2, 3), "y2_m": round(y2, 3),
                }
            )
        flay["substructure_v2_partition_walls"] = new_t1_pws
        flay["t1_wall_cad_confirmed"] = True
        return {
            "active_walls": sum(1 for v in w_cfgs.values() if int(v.get("thickness_mm", 0) or 0) > 0),
            "partition_walls": len(new_t1_pws),
            "synced_stories": [],
        }

    s_idx = max(0, min(int(story_index), len(info.stories) - 1))
    story = info.stories[s_idx]
    w_by_id = {str(w.segment_id): w for w in story.walls}
    align_store: Dict[str, str] = {}
    for raw in cad_walls or []:
        wid = str(raw.get("segment_id") or "")
        seg = w_by_id.get(wid)
        if seg is None:
            continue
        seg.thickness_mm = max(0, int(raw.get("thickness_mm", seg.thickness_mm) or 0))
        seg.opening_ratio = max(0.0, min(0.7, round(float(raw.get("opening_ratio", seg.opening_ratio) or 0.0), 3)))
        bt = str(raw.get("brick_type") or seg.brick_type)
        seg.brick_type = bt if bt in WALL_BRICK_TYPES else WALL_BRICK_TYPES[0]
        h_mode = str(raw.get("height_mode") or ("custom" if float(raw.get("custom_height_m", 0.0) or 0.0) > 0.05 else "auto"))
        seg.custom_height_m = 0.0 if h_mode == "auto" else max(0.5, round(float(raw.get("custom_height_m", seg.custom_height_m) or 0.0), 2))
        align_store[wid] = str(raw.get("align_mode") or "center")
    flay[f"wall_align_s{s_idx}"] = align_store

    def_pw_h = _default_partition_height_m(info, s_idx)
    new_pws: List[SlabPartitionWall] = []
    pw_meta_store: Dict[str, Dict[str, Any]] = {}
    for k_i, raw_p in enumerate(cad_partition_walls or [], start=1):
        x1 = float(raw_p.get("x1_m", 0.0) or 0.0)
        y1 = float(raw_p.get("y1_m", 0.0) or 0.0)
        x2 = float(raw_p.get("x2_m", 0.0) or 0.0)
        y2 = float(raw_p.get("y2_m", 0.0) or 0.0)
        mx, my = 0.5 * (x1 + x2), 0.5 * (y1 + y2)
        ix = next((i for i in range(len(xs) - 1) if xs[i] - 0.05 <= mx <= xs[i + 1] + 0.05), 0)
        iy = next((j for j in range(len(ys) - 1) if ys[j] - 0.05 <= my <= ys[j + 1] + 0.05), 0)
        bk = str(raw_p.get("bay_key") or f"{ix}-{iy}")
        if "-" not in bk:
            bk = f"{ix}-{iy}"
        seg_len = math.hypot(x2 - x1, y2 - y1)
        length_m = round(max(0.4, float(raw_p.get("length_m") or seg_len or 2.0)), 2)
        if seg_len >= 0.35:
            orient = "X" if abs(x2 - x1) >= abs(y2 - y1) else "Y"
            length_m = round(seg_len, 2)
            off_r = ((my - ys[iy]) / max(ys[iy + 1] - ys[iy], 0.2)) if orient == "X" else ((mx - xs[ix]) / max(xs[ix + 1] - xs[ix], 0.2))
            off_r = round(max(0.05, min(0.95, off_r)), 3)
            bk = f"{ix}-{iy}"
        else:
            orient = str(raw_p.get("orientation") or "X").upper()
            off_r = round(max(0.05, min(0.95, float(raw_p.get("offset_ratio", 0.5) or 0.5))), 3)
        bt_p = str(raw_p.get("brick_type") or WALL_BRICK_TYPES[0])
        h_mode_p = str(raw_p.get("height_mode") or "auto")
        h_p = def_pw_h if h_mode_p == "auto" else round(max(0.5, float(raw_p.get("height_m", def_pw_h) or def_pw_h)), 2)
        pw_id = str(raw_p.get("wall_id") or f"SPW-{s_idx}-{k_i}")
        new_pws.append(
            SlabPartitionWall(
                wall_id=pw_id,
                bay_key=bk,
                name=str(raw_p.get("name") or "Tường ngăn trên sàn").strip() or "Tường ngăn trên sàn",
                length_m=length_m,
                height_m=h_p,
                thickness_mm=max(50, int(raw_p.get("thickness_mm", 100) or 100)),
                opening_ratio=max(0.0, min(0.7, round(float(raw_p.get("opening_ratio", 0.15) or 0.0), 3))),
                brick_type=bt_p if bt_p in WALL_BRICK_TYPES else WALL_BRICK_TYPES[0],
                orientation="X" if orient == "X" else "Y",
                offset_ratio=off_r,
            )
        )
        if seg_len >= 0.35:
            pw_meta_store[pw_id] = {
                "x1_m": round(x1, 3), "y1_m": round(y1, 3), "x2_m": round(x2, 3), "y2_m": round(y2, 3),
                "align_mode": str(raw_p.get("align_mode") or "center"),
                "height_mode": h_mode_p,
            }
    story.slab_partition_walls = new_pws
    flay[f"pwall_meta_s{s_idx}"] = pw_meta_store

    targets = resolve_target_story_indices(info, s_idx, edit_scope, include_basement_in_all=False)
    others = [t for t in targets if t != s_idx and 0 <= t < len(info.stories)]
    for t_idx in others:
        st_t = info.stories[t_idx]
        st_t.walls = copy.deepcopy(story.walls)
        st_t.slab_partition_walls = copy.deepcopy(story.slab_partition_walls)
        flay[f"wall_align_s{t_idx}"] = dict(align_store)
        flay[f"pwall_meta_s{t_idx}"] = copy.deepcopy(pw_meta_store)
    info.ensure_story_layouts()
    return {
        "active_walls": sum(1 for w in story.walls if w.thickness_mm > 0),
        "partition_walls": len(story.slab_partition_walls),
        "synced_stories": others,
    }


def build_confirmed_story_wall_load_rows(
    info: Any,
    story_index: int,
    story_label: str,
) -> Dict[str, Any]:
    """Tổng hợp Bảng Tải trọng Tường Đã Chốt từ hệ tường trên CAD (cả Tầng 1 Đà kiềng & tầng trên) để nạp Bước 2-3."""
    pl = build_story_wall_cad_payload(info, story_index, story_label, locked=True)
    is_ground = bool(pl.get("is_ground", False))
    rows: List[Dict[str, Any]] = []
    tot_len = 0.0
    tot_gk = 0.0
    tot_gd = 0.0

    for w in pl.get("walls") or []:
        th = int(w.get("thickness_mm", 0) or 0)
        if th <= 0 or not bool(w.get("beam_active", True)):
            continue
        L_m = float(w.get("length_m", 0.0) or 0.0)
        gk_m = float(w.get("gk_kN_m", 0.0) or 0.0)
        gd_m = float(w.get("gd_kN_m", 0.0) or 0.0)
        tot_len += L_m
        tot_gk += gk_m * L_m
        tot_gd += gd_m * L_m
        h_mode_lbl = "Mặc định (H tầng − h dầm)" if str(w.get("height_mode", "auto")) == "auto" else "Tùy chọn (nhập tay)"
        rows.append(
            {
                "Mã tường": str(w.get("segment_id", "")),
                "Vị trí": f"{'Trên đà kiềng' if is_ground else 'Trên dầm'} • {w.get('span_name', '')}",
                "Loại tường": WALL_MATERIAL_LABELS.get(str(w.get("brick_type", "")), str(w.get("brick_type", ""))),
                "Định vị": _wall_align_label(str(w.get("align_mode", "center"))),
                "Dày (mm)": th,
                "Dài L (m)": round(L_m, 2),
                "Cửa (%)": int(round(float(w.get("opening_ratio", 0.0) or 0.0) * 100)),
                "Chế độ cao": h_mode_lbl,
                "Cao H (m)": round(float(w.get("eff_height_m", 0.0) or 0.0), 2),
                "g_tc (kN/m)": round(gk_m, 2),
                "g_tt (kN/m)": round(gd_m, 2),
                "Tổng G_tt (kN)": round(gd_m * L_m, 2),
            }
        )

    for pw in pl.get("partition_walls") or []:
        th = int(pw.get("thickness_mm", 0) or 0)
        L_m = float(pw.get("length_m", 0.0) or 0.0)
        if th <= 0 or L_m <= 0.05:
            continue
        gk_m = float(pw.get("gk_kN_m", 0.0) or 0.0)
        gd_m = float(pw.get("gd_kN_m", 0.0) or 0.0)
        tot_len += L_m
        tot_gk += gk_m * L_m
        tot_gd += gd_m * L_m
        h_mode_lbl = "Mặc định (H tầng − h sàn)" if str(pw.get("height_mode", "auto")) == "auto" else "Tùy chọn (nhập tay)"
        rows.append(
            {
                "Mã tường": str(pw.get("wall_id", "")),
                "Vị trí": f"Vách ngăn trên sàn (Ô {pw.get('bay_key', '')}) • {pw.get('name', '')}",
                "Loại tường": WALL_MATERIAL_LABELS.get(str(pw.get("brick_type", "")), str(pw.get("brick_type", ""))),
                "Định vị": _wall_align_label(str(pw.get("align_mode", "center"))),
                "Dày (mm)": th,
                "Dài L (m)": round(L_m, 2),
                "Cửa (%)": int(round(float(pw.get("opening_ratio", 0.0) or 0.0) * 100)),
                "Chế độ cao": h_mode_lbl,
                "Cao H (m)": round(float(pw.get("height_m", 0.0) or 0.0), 2),
                "g_tc (kN/m)": round(gk_m, 2),
                "g_tt (kN/m)": round(gd_m, 2),
                "Tổng G_tt (kN)": round(gd_m * L_m, 2),
            }
        )

    return {
        "rows": rows,
        "count": len(rows),
        "total_length_m": round(tot_len, 2),
        "total_gk_kN": round(tot_gk, 2),
        "total_gd_kN": round(tot_gd, 2),
    }


def _compute_elevator_rect(info: Any, story_index: int) -> Optional[List[float]]:
    ev = getattr(info, "elevator", None)
    if ev is None or not getattr(ev, "enabled", False):
        return None
    xs, ys = list(info.grid.x_coords_m), list(info.grid.y_coords_m)
    sw = getattr(info, "stairwell", None)
    sw_rect = (
        info.get_stairwell_rect_in_bay(story_index, int(sw.bay_ix), int(sw.bay_iy))
        if (sw is not None and getattr(sw, "enabled", False))
        else None
    )
    w_m = max(0.8, float(getattr(ev, "shaft_w_m", 1.6) or 1.6))
    l_m = max(0.8, float(getattr(ev, "shaft_l_m", 1.6) or 1.6))
    if bool(getattr(ev, "inside_stair_u3", False)) and sw_rect is not None:
        cx = 0.5 * (float(sw_rect[0]) + float(sw_rect[2]))
        cy = 0.5 * (float(sw_rect[1]) + float(sw_rect[3]))
        return [round(cx - 0.5 * w_m, 3), round(cy - 0.5 * l_m, 3), round(cx + 0.5 * w_m, 3), round(cy + 0.5 * l_m, 3)]
    ix = max(0, min(int(getattr(ev, "bay_ix", 0) or 0), len(xs) - 2))
    iy = max(0, min(int(getattr(ev, "bay_iy", 0) or 0), len(ys) - 2))
    bx0, bx1 = float(xs[ix]), float(xs[ix + 1])
    by0, by1 = float(ys[iy]), float(ys[iy + 1])
    anc = str(getattr(ev, "anchor", "Giữa ô") or "Giữa ô")
    if anc == "Trái":
        x0, x1 = bx0, min(bx1, bx0 + w_m)
        cy = 0.5 * (by0 + by1)
        y0, y1 = cy - 0.5 * l_m, cy + 0.5 * l_m
    elif anc == "Phải":
        x0, x1 = max(bx0, bx1 - w_m), bx1
        cy = 0.5 * (by0 + by1)
        y0, y1 = cy - 0.5 * l_m, cy + 0.5 * l_m
    elif anc == "Trước":
        cx = 0.5 * (bx0 + bx1)
        x0, x1 = cx - 0.5 * w_m, cx + 0.5 * w_m
        y0, y1 = by0, min(by1, by0 + l_m)
    elif anc == "Sau":
        cx = 0.5 * (bx0 + bx1)
        x0, x1 = cx - 0.5 * w_m, cx + 0.5 * w_m
        y0, y1 = max(by0, by1 - l_m), by1
    else:
        cx, cy = 0.5 * (bx0 + bx1), 0.5 * (by0 + by1)
        x0, x1 = cx - 0.5 * w_m, cx + 0.5 * w_m
        y0, y1 = cy - 0.5 * l_m, cy + 0.5 * l_m
    return [round(x0, 3), round(y0, 3), round(x1, 3), round(y1, 3)]


def build_story_stair_cad_payload(
    info: Any,
    story_index: int,
    story_label: str,
    locked: bool = False,
) -> Dict[str, Any]:
    """Đóng gói dữ liệu CAD Tương tác cho Tab 5. Cầu thang & Thang máy."""
    info.ensure_story_layouts()
    s_idx = max(0, min(int(story_index), len(info.stories) - 1))
    story = info.stories[s_idx]
    xs = [round(float(v), 4) for v in info.grid.x_coords_m]
    ys = [round(float(v), 4) for v in info.grid.y_coords_m]
    xl = list(info.grid.x_labels)
    yl = list(info.grid.y_labels)

    bays = [
        {
            "bay_key": f"{ix}-{iy}",
            "bay_ix": ix,
            "bay_iy": iy,
            "label": f"({xl[ix]}–{xl[ix + 1]})×({yl[iy]}–{yl[iy + 1]})",
            "x0_m": xs[ix], "y0_m": ys[iy], "x1_m": xs[ix + 1], "y1_m": ys[iy + 1],
            "mode": str(info.get_bay_mode(story, ix, iy)),
        }
        for ix in range(len(xs) - 1)
        for iy in range(len(ys) - 1)
    ]

    from core.geometry.beam_cad_sync import collect_project_stair_beams
    from core.geometry.cad_inspector_meta import build_cad_inspector_meta
    from core.geometry.unified_cad_scene import attach_unified_scene_to_payload
    from models.project_info_helpers import _resolve_stairwell_global_rect_from_dt
    from models.project_submodels import STAIR_DT_ANCHORS

    sw = info.stairwell
    sb_col = collect_project_stair_beams(info)
    dt_all = list(sb_col.get("dt_beams") or [])
    ct_all = list(sb_col.get("ct_beams") or [])
    dt_cur = [b for b in dt_all if int(b.get("story_index", -99)) == s_idx]
    dt_list = dt_cur if dt_cur else dt_all
    start_foot_idx = int(sw.start_story_index) - 1
    ct_cur = [b for b in ct_all if int(b.get("story_index", -99)) in (start_foot_idx, s_idx, -1)]
    ct_list = ct_cur if ct_cur else ct_all
    cur_dt_id = str(getattr(sw, "landing_dt_beam_id", "") or "").strip()
    if cur_dt_id and not any(b["beam_id"] == cur_dt_id for b in dt_all):
        cur_dt_id = ""
    if not cur_dt_id and dt_list:
        cur_dt_id = str(dt_list[0]["beam_id"])
    cur_ct_id = str(getattr(sw, "foot_ct_beam_id", "") or "").strip()
    if not cur_ct_id and ct_list:
        cur_ct_id = str(ct_list[0]["beam_id"])

    sw_rect_global = _resolve_stairwell_global_rect_from_dt(info, s_idx) if sw.enabled else None
    sw_rect = sw_rect_global or (info.get_stairwell_rect_in_bay(s_idx, int(sw.bay_ix), int(sw.bay_iy)) if sw.enabled else None)
    ev = info.elevator
    ev_rect = _compute_elevator_rect(info, s_idx)

    role_by_bid = {str(bm.beam_id): str(getattr(bm, "stair_beam_role", "") or "").upper() for bm in getattr(story, "beams", None) or []}
    sup_beams = _resolve_story_support_beams(info, story)
    for sb in sup_beams:
        sb["stair_beam_role"] = role_by_bid.get(str(sb.get("beam_id", "")), "")

    payload_st = {
        "cad_inspector_meta": build_cad_inspector_meta(info, s_idx, "stairs"),
        "story_index": s_idx,
        "story_label": str(story_label),
        "story_names": [str(st.name) for st in info.stories],
        "story_height_m": round(float(story.height_m), 2),
        "num_stories": len(info.stories),
        "locked": bool(locked),
        "not_drawn": False,
        "width_m": round(float(info.grid.total_width_m), 3),
        "length_m": round(float(info.grid.total_length_m), 3),
        "grid_x_m": xs,
        "grid_y_m": ys,
        "grid_x_labels": xl,
        "grid_y_labels": yl,
        "support_columns": _get_story_active_bboxes(info, s_idx),
        "support_beams": sup_beams,
        "dt_beams": dt_list,
        "ct_beams": ct_list,
        "stair_beam_status": {
            "has_dt": len(dt_all) > 0,
            "has_ct": len(ct_all) > 0,
            "has_dt_story": len(dt_cur) > 0,
            "missing_dt": len(dt_all) == 0,
            "missing_ct": len(ct_all) == 0,
            "dt_count": len(dt_all),
            "ct_count": len(ct_all),
        },
        "bays": bays,
        "stair": {
            "enabled": bool(sw.enabled),
            "bay_ix": int(sw.bay_ix),
            "bay_iy": int(sw.bay_iy),
            "full_bay": bool(sw.full_bay),
            "width_m": round(float(sw.width_m), 2),
            "length_m": round(float(sw.length_m), 2),
            "anchor": str(sw.anchor),
            "dt_anchor": str(getattr(sw, "dt_anchor", "Giữa") or "Giữa"),
            "dt_extend_side": -1 if int(getattr(sw, "dt_extend_side", 1) or 1) < 0 else 1,
            "dt_offset_m": round(float(getattr(sw, "dt_offset_m", 0.0) or 0.0), 2),
            "mirror_flip": bool(getattr(sw, "mirror_flip", False)),
            "landing_dt_beam_id": cur_dt_id,
            "foot_ct_beam_id": cur_ct_id,
            "has_landing_beam": bool(getattr(sw, "has_landing_beam", True)),
            "span_direction": str(sw.span_direction),
            "stair_type_code": str(getattr(sw, "stair_type_code", "2_ve_chu_U") or "2_ve_chu_U"),
            "num_steps": int(sw.num_steps),
            "tread_mm": float(sw.tread_mm),
            "waist_mm": int(sw.waist_mm),
            "flight_width_m": round(float(sw.flight_width_m), 2),
            "landing_width_m": round(float(sw.landing_width_m), 2),
            "landing_beam_h_mm": int(sw.landing_beam_h_mm),
            "flight1_steps": int(getattr(sw, "flight1_steps", 12) or 12),
            "middle_flight_steps": int(getattr(sw, "middle_flight_steps", 3) or 3),
            "winder_landing_pos": str(getattr(sw, "winder_landing_pos", "Dưới") or "Dưới"),
            "winder_steps_per_landing": int(getattr(sw, "winder_steps_per_landing", 2) or 2),
            "start_story_index": int(sw.start_story_index),
            "end_story_index": int(sw.end_story_index),
            "rect": list(sw_rect) if sw_rect is not None else None,
        },
        "elevator": {
            "enabled": bool(ev.enabled),
            "capacity_kg": int(ev.capacity_kg),
            "shaft_type": str(ev.shaft_type),
            "inside_stair_u3": bool(ev.inside_stair_u3),
            "bay_ix": int(ev.bay_ix),
            "bay_iy": int(ev.bay_iy),
            "shaft_w_m": round(float(ev.shaft_w_m), 2),
            "shaft_l_m": round(float(ev.shaft_l_m), 2),
            "anchor": str(getattr(ev, "anchor", "Giữa ô") or "Giữa ô"),
            "pit_depth_m": round(float(ev.pit_depth_m), 2),
            "pit_wall_mm": int(getattr(ev, "pit_wall_mm", 200) or 200),
            "pit_slab_mm": int(getattr(ev, "pit_slab_mm", 250) or 250),
            "overhead_beam_h_mm": int(getattr(ev, "overhead_beam_h_mm", 350) or 350),
            "start_story_index": int(getattr(ev, "start_story_index", 0) or 0),
            "end_story_index": int(getattr(ev, "end_story_index", max(0, len(info.stories) - 1)) or 0),
            "rect": list(ev_rect) if ev_rect is not None else None,
        },
        "stair_type_options": dict(STAIR_TYPE_OPTIONS),
        "anchor_options": list(STAIR_DT_ANCHORS),
    }
    return attach_unified_scene_to_payload(payload_st, info, s_idx, mode="stairs")


def apply_story_stair_cad_commit(
    info: Any,
    cad_stair: Optional[Dict[str, Any]],
    cad_elevator: Optional[Dict[str, Any]],
) -> Dict[str, Any]:
    """Ghi ngược thay đổi Cầu thang & Thang máy từ Khung CAD Tương tác vào ProjectInfo."""
    nx_b = max(1, len(info.grid.x_spans_m))
    ny_b = max(1, len(info.grid.y_spans_m))
    n_st = max(1, len(getattr(info, "stories", None) or [1]))
    if isinstance(cad_stair, dict):
        sw = info.stairwell
        sw.enabled = bool(cad_stair.get("enabled", sw.enabled))
        sw.bay_ix = max(0, min(int(cad_stair.get("bay_ix", sw.bay_ix) or 0), nx_b - 1))
        sw.bay_iy = max(0, min(int(cad_stair.get("bay_iy", sw.bay_iy) or 0), ny_b - 1))
        sw.full_bay = False
        max_w = max(float(info.grid.total_width_m), float(info.grid.x_spans_m[sw.bay_ix]))
        max_l = max(float(info.grid.total_length_m), float(info.grid.y_spans_m[sw.bay_iy]))
        sw.width_m = round(max(0.8, min(max_w, float(cad_stair.get("width_m", sw.width_m) or sw.width_m))), 2)
        sw.length_m = round(max(0.8, min(max_l, float(cad_stair.get("length_m", sw.length_m) or sw.length_m))), 2)
        dt_anc = str(cad_stair.get("dt_anchor", getattr(sw, "dt_anchor", "Giữa")) or "Giữa")
        if dt_anc in ("Trái", "Giữa", "Phải"):
            sw.dt_anchor = dt_anc
        anc = str(cad_stair.get("anchor", dt_anc) or sw.anchor)
        if anc in ("Trái", "Giữa", "Phải", "Dưới", "Trên"):
            sw.anchor = anc
        sw.dt_extend_side = -1 if int(cad_stair.get("dt_extend_side", getattr(sw, "dt_extend_side", 1)) or 1) < 0 else 1
        sw.dt_offset_m = round(max(-6.0, min(6.0, float(cad_stair.get("dt_offset_m", getattr(sw, "dt_offset_m", 0.0)) or 0.0))), 2)
        sw.mirror_flip = bool(cad_stair.get("mirror_flip", getattr(sw, "mirror_flip", False)))
        sw.landing_dt_beam_id = str(cad_stair.get("landing_dt_beam_id", getattr(sw, "landing_dt_beam_id", "")) or "").strip()
        sw.foot_ct_beam_id = str(cad_stair.get("foot_ct_beam_id", getattr(sw, "foot_ct_beam_id", "")) or "").strip()
        sw.has_landing_beam = bool(cad_stair.get("has_landing_beam", getattr(sw, "has_landing_beam", True)))
        sd = str(cad_stair.get("span_direction", sw.span_direction) or sw.span_direction).upper()
        sw.span_direction = "X" if sd == "X" else "Y"
        stc = str(cad_stair.get("stair_type_code", sw.stair_type_code) or sw.stair_type_code)
        if stc in STAIR_TYPE_OPTIONS:
            sw.stair_type_code = stc
        if sw.stair_type_code in ("1_ve_thang", "thang_tron", "thang_xoan_oc"):
            sw.has_landing_beam = False
        sw.num_steps = max(13, min(31, int(cad_stair.get("num_steps", sw.num_steps) or sw.num_steps)))
        sw.tread_mm = float(max(200, min(340, float(cad_stair.get("tread_mm", sw.tread_mm) or sw.tread_mm))))
        sw.waist_mm = max(100, min(220, int(cad_stair.get("waist_mm", sw.waist_mm) or sw.waist_mm)))
        sw.flight_width_m = round(max(0.8, min(1.8, float(cad_stair.get("flight_width_m", sw.flight_width_m) or sw.flight_width_m))), 2)
        sw.landing_width_m = round(max(0.9, min(2.2, float(cad_stair.get("landing_width_m", sw.landing_width_m) or sw.landing_width_m))), 2)
        dcn_h_in = int(cad_stair.get("landing_beam_h_mm", sw.landing_beam_h_mm) or sw.landing_beam_h_mm)
        sw.landing_beam_h_mm = max(200, min(500, dcn_h_in))
        sw.flight1_steps = max(4, min(sw.num_steps - 3, int(cad_stair.get("flight1_steps", getattr(sw, "flight1_steps", 12)) or 12)))
        sw.middle_flight_steps = max(2, min(8, int(cad_stair.get("middle_flight_steps", getattr(sw, "middle_flight_steps", 3)) or 3)))
        w_pos = str(cad_stair.get("winder_landing_pos", getattr(sw, "winder_landing_pos", "Dưới")) or "Dưới")
        sw.winder_landing_pos = "Trên" if w_pos == "Trên" else "Dưới"
        sw.winder_steps_per_landing = 3 if int(cad_stair.get("winder_steps_per_landing", getattr(sw, "winder_steps_per_landing", 2)) or 2) == 3 else 2
        s0_in = max(0, min(int(cad_stair.get("start_story_index", sw.start_story_index) or 0), n_st - 1))
        s1_in = max(s0_in, min(int(cad_stair.get("end_story_index", sw.end_story_index) or (n_st - 1)), n_st - 1))
        sw.start_story_index = s0_in
        sw.end_story_index = s1_in
        if sw.landing_dt_beam_id:
            from models.project_info_helpers import _resolve_stairwell_global_rect_from_dt
            g_r = _resolve_stairwell_global_rect_from_dt(info, s0_in)
            if g_r is not None:
                cx_g = 0.5 * (g_r[0] + g_r[2])
                cy_g = 0.5 * (g_r[1] + g_r[3])
                xs_g = list(info.grid.x_coords_m)
                ys_g = list(info.grid.y_coords_m)
                for _ix in range(nx_b):
                    if xs_g[_ix] - 1e-4 <= cx_g <= xs_g[_ix + 1] + 1e-4:
                        sw.bay_ix = _ix
                        break
                for _iy in range(ny_b):
                    if ys_g[_iy] - 1e-4 <= cy_g <= ys_g[_iy + 1] + 1e-4:
                        sw.bay_iy = _iy
                        break

    if isinstance(cad_elevator, dict):
        ev = info.elevator
        ev.enabled = bool(cad_elevator.get("enabled", ev.enabled))
        cap_v = int(cad_elevator.get("capacity_kg", ev.capacity_kg) or ev.capacity_kg)
        ev.capacity_kg = cap_v if cap_v in (300, 350, 450, 630) else 450
        sh_t = str(cad_elevator.get("shaft_type", ev.shaft_type) or ev.shaft_type)
        ev.shaft_type = sh_t if sh_t in ("khung_btct", "vach_btct") else "khung_btct"
        ev.inside_stair_u3 = bool(cad_elevator.get("inside_stair_u3", ev.inside_stair_u3))
        ev.bay_ix = max(0, min(int(cad_elevator.get("bay_ix", ev.bay_ix) or 0), nx_b - 1))
        ev.bay_iy = max(0, min(int(cad_elevator.get("bay_iy", ev.bay_iy) or 0), ny_b - 1))
        ev.shaft_w_m = round(max(1.0, min(2.8, float(cad_elevator.get("shaft_w_m", ev.shaft_w_m) or ev.shaft_w_m))), 2)
        ev.shaft_l_m = round(max(1.0, min(2.8, float(cad_elevator.get("shaft_l_m", ev.shaft_l_m) or ev.shaft_l_m))), 2)
        ev.pit_depth_m = round(max(0.6, min(2.2, float(cad_elevator.get("pit_depth_m", ev.pit_depth_m) or ev.pit_depth_m))), 2)
        ev.pit_wall_mm = max(150, min(300, int(cad_elevator.get("pit_wall_mm", getattr(ev, "pit_wall_mm", 200)) or 200)))
        ev.pit_slab_mm = max(200, min(350, int(cad_elevator.get("pit_slab_mm", getattr(ev, "pit_slab_mm", 250)) or 250)))
        ev.overhead_beam_h_mm = max(250, min(500, int(cad_elevator.get("overhead_beam_h_mm", getattr(ev, "overhead_beam_h_mm", 350)) or 350)))
        ev.start_story_index = 0
        ev.end_story_index = max(0, n_st - 1)
        e_anc = str(cad_elevator.get("anchor", getattr(ev, "anchor", "Giữa ô")) or "Giữa ô")
        if e_anc in ("Giữa ô", "Trái", "Phải", "Trước", "Sau"):
            ev.anchor = e_anc

    info.ensure_story_layouts()
    return {
        "stair_enabled": bool(info.stairwell.enabled),
        "stair_bay": f"{info.stairwell.bay_ix}-{info.stairwell.bay_iy}",
        "elevator_enabled": bool(info.elevator.enabled),
    }


def build_substructure_cad_payload(
    info: Any,
    layout: Dict[str, Any],
    cfg: Any,
    resolved: Any,
    foundations_cad: List[Dict[str, Any]],
    strips_cad: List[Dict[str, Any]],
    show_fnd: bool = True,
    show_tie: bool = True,
    show_dk: bool = True,
    locked: bool = False,
) -> Dict[str, Any]:
    """Đóng gói dữ liệu CAD Tương tác cho Tab 6. Phần ngầm (Móng – Giằng móng – Đà kiềng)."""
    soil = getattr(info, "soil", None)
    ft = str(getattr(soil, "foundation_type", "Móng đơn") or "Móng đơn")
    has_bm = bool(getattr(getattr(info, "basement", None), "enabled", False))
    cols = _get_story_active_bboxes(info, -1 if has_bm else 0)

    from core.geometry.cad_inspector_meta import build_cad_inspector_meta
    from core.geometry.unified_cad_scene import attach_unified_scene_to_payload, resolve_unified_plinth_beam_geometry

    ties_out = []
    for t in getattr(cfg, "tie_pairs", None) or []:
        gt = resolve_unified_plinth_beam_geometry(info, t)
        ties_out.append(
            {
                "pair_id": str(t.pair_id),
                "name": str(t.name),
                "node_start": str(t.node_start),
                "node_end": str(t.node_end),
                "x1_m": gt["x1_m"], "y1_m": gt["y1_m"], "x2_m": gt["x2_m"], "y2_m": gt["y2_m"],
                "b_mm": int(t.b_mm),
                "h_mm": int(t.h_mm),
                "enabled": bool(t.enabled),
                "length_m": round(float(t.length_m), 2),
            }
        )
    plinths_out = []
    for p in getattr(resolved, "active_plinth_beams", None) or []:
        gp = resolve_unified_plinth_beam_geometry(info, p)
        plinths_out.append(
            {
                "segment_id": str(p.segment_id),
                "name": str(p.name),
                "x1_m": gp["x1_m"], "y1_m": gp["y1_m"], "x2_m": gp["x2_m"], "y2_m": gp["y2_m"],
                "b_mm": int(p.b_mm),
                "h_mm": int(p.h_mm),
            }
        )

    payload_sub = {
        "story_index": -2,
        "story_label": f"Phần ngầm ({ft})",
        "locked": bool(locked),
        "not_drawn": False,
        "width_m": round(float(info.grid.total_width_m), 3),
        "length_m": round(float(info.grid.total_length_m), 3),
        "grid_x_m": [round(float(v), 4) for v in info.grid.x_coords_m],
        "grid_y_m": [round(float(v), 4) for v in info.grid.y_coords_m],
        "grid_x_labels": list(info.grid.x_labels),
        "grid_y_labels": list(info.grid.y_labels),
        "foundation_type": ft,
        "neck_h_m": round(float(getattr(resolved, "neck_column_height_m", 0.0) or 0.0), 2),
        "same_elevation": bool(getattr(resolved, "same_elevation", False)),
        "show_fnd": bool(show_fnd),
        "show_tie": bool(show_tie),
        "show_dk": bool(show_dk),
        "support_columns": cols,
        "foundations": copy.deepcopy(foundations_cad or []),
        "strips": copy.deepcopy(strips_cad or []),
        "tie_beams": ties_out,
        "plinth_beams": plinths_out,
        "cad_inspector_meta": build_cad_inspector_meta(info, -2, "substructure", resolved=resolved),
    }
    return attach_unified_scene_to_payload(payload_sub, info, -2, mode="substructure")


def apply_substructure_cad_commit(
    info: Any,
    layout: Dict[str, Any],
    cfg: Any,
    cad_foundations: List[Dict[str, Any]],
    cad_tie_beams: List[Dict[str, Any]],
) -> Dict[str, int]:
    """Ghi ngược thay đổi Móng & Giằng móng từ Khung CAD Tương tác vào foundation_layout và substructure_v2."""
    soil = getattr(info, "soil", None)
    ft = str(getattr(soil, "foundation_type", "Móng đơn") or "Móng đơn")
    is_pile = (ft == "Móng cọc ép")

    f_by_uid: Dict[str, Dict[str, Any]] = {}
    for raw in cad_foundations or []:
        uid = str(raw.get("uid") or "")
        ax = str(raw.get("axis_id") or "")
        if uid:
            f_by_uid[uid] = raw
        if ax:
            f_by_uid[f"AX::{ax}"] = raw

    n_fnd_upd = 0
    for it in layout.get("items") or []:
        ax_id = str(it.get("axis") or "")
        uid_k = f"F_{ax_id.replace('-', '_')}" if ax_id else str(it.get("uid") or "")
        raw = f_by_uid.get(uid_k) or f_by_uid.get(f"AX::{ax_id}")
        if raw is None:
            continue
        it["active"] = bool(raw.get("active", it.get("active", True)))
        it["ecc_x_m"] = round(float(raw.get("ecc_x_m", it.get("ecc_x_m", 0.0)) or 0.0), 3)
        it["ecc_y_m"] = round(float(raw.get("ecc_y_m", it.get("ecc_y_m", 0.0)) or 0.0), 3)
        it["h_m"] = round(max(0.30, min(2.00, float(raw.get("hm_m", it.get("h_m", 0.6)) or 0.6))), 2)
        if is_pile:
            it["n_piles"] = max(1, min(9, int(raw.get("n_piles", it.get("n_piles", 2)) or 2)))
        else:
            it["b_m"] = round(max(0.60, min(5.00, float(raw.get("bx_m", it.get("b_m", 1.2)) or 1.2))), 2)
            it["l_m"] = round(max(0.60, min(5.00, float(raw.get("by_m", it.get("l_m", 1.4)) or 1.4))), 2)
        it["user_customized"] = True
        n_fnd_upd += 1

    t_by_id = {str(t.pair_id): t for t in getattr(cfg, "tie_pairs", None) or []}
    n_tie_upd = 0
    for raw_t in cad_tie_beams or []:
        tp = t_by_id.get(str(raw_t.get("pair_id") or ""))
        if tp is None:
            continue
        tp.b_mm = max(150, min(600, int(raw_t.get("b_mm", tp.b_mm) or tp.b_mm)))
        tp.h_mm = max(200, min(900, int(raw_t.get("h_mm", tp.h_mm) or tp.h_mm)))
        tp.enabled = bool(raw_t.get("enabled", tp.enabled))
        n_tie_upd += 1

    save_substructure_config(info, cfg)
    return {"foundations_updated": n_fnd_upd, "ties_updated": n_tie_upd}
