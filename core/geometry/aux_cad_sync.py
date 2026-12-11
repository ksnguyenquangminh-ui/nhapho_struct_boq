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
from core.loads.dead_live_load import WALL_MATERIAL_LABELS, calc_wall_line_load
from models.project_submodels import (
    STAIR_ANCHORS,
    WALL_BRICK_TYPES,
    SlabPartitionWall,
    get_wall_height_on_story_beam_m,
)
from models.substructure_model import save_substructure_config


def _resolve_story_support_beams(info: Any, story: Any) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    for bm in getattr(story, "beams", None) or []:
        if not getattr(bm, "active", True):
            continue
        pl = resolve_beam_placement(
            info,
            float(bm.x1_m), float(bm.y1_m), float(bm.x2_m), float(bm.y2_m),
            b_mm=int(bm.b_mm),
            position_role=str(getattr(bm, "position_role", "") or ""),
            is_secondary=bool(bm.is_secondary),
        )
        out.append(
            {
                "beam_id": str(bm.beam_id),
                "label": str(bm.label),
                "beam_type": str(bm.beam_type),
                "is_secondary": bool(bm.is_secondary),
                "b_mm": int(bm.b_mm),
                "h_mm": int(bm.h_mm),
                "x1_m": round(float(pl["x1_m"]), 3),
                "y1_m": round(float(pl["y1_m"]), 3),
                "x2_m": round(float(pl["x2_m"]), 3),
                "y2_m": round(float(pl["y2_m"]), 3),
            }
        )
    return out


def _wall_segment_coords(info: Any, story: Any, w: Any) -> Tuple[float, float, float, float, bool, int]:
    """Lấy tọa độ tim dầm mang tường (x1, y1, x2, y2), trạng thái active dầm và h_dầm."""
    bid = str(getattr(w, "beam_id", "") or f"B{str(w.direction).upper()}-{w.axis_label}-{w.span_index}")
    bm_map = {str(b.beam_id): b for b in getattr(story, "beams", None) or []}
    bm = bm_map.get(bid)
    if bm is not None:
        pl = resolve_beam_placement(
            info,
            float(bm.x1_m), float(bm.y1_m), float(bm.x2_m), float(bm.y2_m),
            b_mm=int(bm.b_mm),
            position_role=str(getattr(bm, "position_role", "") or ""),
            is_secondary=bool(bm.is_secondary),
        )
        return (
            round(float(pl["x1_m"]), 3),
            round(float(pl["y1_m"]), 3),
            round(float(pl["x2_m"]), 3),
            round(float(pl["y2_m"]), 3),
            bool(bm.active),
            int(bm.h_mm),
        )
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


def build_story_wall_cad_payload(
    info: Any,
    story_index: int,
    story_label: str,
    locked: bool = False,
) -> Dict[str, Any]:
    """Đóng gói dữ liệu CAD Tương tác cho Tab 4. Tường (Tường trên dầm + Tường ngăn trên sàn)."""
    info.ensure_story_layouts()
    s_idx = max(0, min(int(story_index), len(info.stories) - 1))
    story = info.stories[s_idx]
    xs = [round(float(v), 4) for v in info.grid.x_coords_m]
    ys = [round(float(v), 4) for v in info.grid.y_coords_m]
    xl = list(info.grid.x_labels)
    yl = list(info.grid.y_labels)

    walls_out: List[Dict[str, Any]] = []
    for w in getattr(story, "walls", None) or []:
        x1, y1, x2, y2, bm_act, h_bm_mm = _wall_segment_coords(info, story, w)
        is_perim = (
            (str(w.direction).upper() == "X" and w.axis_label in (yl[0], yl[-1]))
            or (str(w.direction).upper() == "Y" and w.axis_label in (xl[0], xl[-1]))
        )
        eff_h = get_wall_height_on_story_beam_m(info, s_idx, h_bm_mm, is_perim, float(getattr(w, "custom_height_m", 0.0) or 0.0))
        op_r = 0.0 if (story.is_roof and is_perim and float(getattr(w, "custom_height_m", 0.0) or 0.0) <= 0.0) else float(w.opening_ratio)
        wl = calc_wall_line_load(eff_h, int(w.thickness_mm), brick_type=str(w.brick_type), opening_ratio=op_r) if bm_act else {"gd_kN_m": 0.0, "gk_kN_m": 0.0}
        walls_out.append(
            {
                "segment_id": str(w.segment_id),
                "span_name": str(w.span_name),
                "direction": str(w.direction),
                "beam_id": str(getattr(w, "beam_id", "") or ""),
                "beam_active": bool(bm_act),
                "x1_m": x1, "y1_m": y1, "x2_m": x2, "y2_m": y2,
                "length_m": round(math.hypot(x2 - x1, y2 - y1), 2),
                "thickness_mm": int(w.thickness_mm),
                "opening_ratio": round(float(w.opening_ratio), 3),
                "brick_type": str(w.brick_type) if str(w.brick_type) in WALL_BRICK_TYPES else WALL_BRICK_TYPES[0],
                "custom_height_m": round(float(getattr(w, "custom_height_m", 0.0) or 0.0), 2),
                "eff_height_m": round(float(eff_h), 2),
                "gd_kN_m": round(float(wl["gd_kN_m"]), 2),
            }
        )

    part_out: List[Dict[str, Any]] = []
    for pw in getattr(story, "slab_partition_walls", None) or []:
        px1, py1, px2, py2 = _partition_wall_coords(info, pw)
        wl_p = calc_wall_line_load(float(pw.height_m), int(pw.thickness_mm), str(pw.brick_type), opening_ratio=float(pw.opening_ratio))
        part_out.append(
            {
                "wall_id": str(pw.wall_id),
                "bay_key": str(pw.bay_key),
                "name": str(pw.name),
                "orientation": str(pw.orientation),
                "offset_ratio": round(float(getattr(pw, "offset_ratio", 0.5) or 0.5), 3),
                "length_m": round(float(pw.length_m), 2),
                "height_m": round(float(pw.height_m), 2),
                "thickness_mm": int(pw.thickness_mm),
                "opening_ratio": round(float(pw.opening_ratio), 3),
                "brick_type": str(pw.brick_type) if str(pw.brick_type) in WALL_BRICK_TYPES else WALL_BRICK_TYPES[0],
                "x1_m": px1, "y1_m": py1, "x2_m": px2, "y2_m": py2,
                "gd_kN_m": round(float(wl_p["gd_kN_m"]), 2),
                "bay_mode": str((story.bay_modes or {}).get(str(pw.bay_key), "Sàn chính")),
            }
        )

    bay_modes = {
        f"{ix}-{iy}": str(info.get_bay_mode(story, ix, iy))
        for ix in range(len(info.grid.x_spans_m))
        for iy in range(len(info.grid.y_spans_m))
    }

    return {
        "story_index": s_idx,
        "story_label": str(story_label),
        "locked": bool(locked),
        "not_drawn": False,
        "width_m": round(float(info.grid.total_width_m), 3),
        "length_m": round(float(info.grid.total_length_m), 3),
        "grid_x_m": xs,
        "grid_y_m": ys,
        "grid_x_labels": xl,
        "grid_y_labels": yl,
        "story_height_m": round(float(story.height_m), 2),
        "support_columns": _get_story_active_bboxes(info, s_idx),
        "support_beams": _resolve_story_support_beams(info, story),
        "bay_modes": bay_modes,
        "walls": walls_out,
        "partition_walls": part_out,
        "brick_types": list(WALL_BRICK_TYPES),
        "brick_labels": dict(WALL_MATERIAL_LABELS),
    }


def apply_story_wall_cad_commit(
    info: Any,
    story_index: int,
    cad_walls: List[Dict[str, Any]],
    cad_partition_walls: List[Dict[str, Any]],
    edit_scope: str = "one",
) -> Dict[str, Any]:
    """Ghi ngược thay đổi Tường trên dầm & Tường ngăn trên sàn từ CAD Tương tác vào ProjectInfo (hỗ trợ phạm vi ETABS)."""
    s_idx = max(0, min(int(story_index), len(info.stories) - 1))
    story = info.stories[s_idx]
    w_by_id = {str(w.segment_id): w for w in story.walls}
    for raw in cad_walls or []:
        seg = w_by_id.get(str(raw.get("segment_id") or ""))
        if seg is None:
            continue
        seg.thickness_mm = max(0, int(raw.get("thickness_mm", seg.thickness_mm) or 0))
        seg.opening_ratio = max(0.0, min(0.7, round(float(raw.get("opening_ratio", seg.opening_ratio) or 0.0), 3)))
        bt = str(raw.get("brick_type") or seg.brick_type)
        seg.brick_type = bt if bt in WALL_BRICK_TYPES else WALL_BRICK_TYPES[0]
        seg.custom_height_m = max(0.0, round(float(raw.get("custom_height_m", seg.custom_height_m) or 0.0), 2))

    xs, ys = list(info.grid.x_coords_m), list(info.grid.y_coords_m)
    new_pws: List[SlabPartitionWall] = []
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
            if orient == "X":
                off_r = (my - ys[iy]) / max(ys[iy + 1] - ys[iy], 0.2)
            else:
                off_r = (mx - xs[ix]) / max(xs[ix + 1] - xs[ix], 0.2)
            off_r = round(max(0.08, min(0.92, off_r)), 3)
            bk = f"{ix}-{iy}"
        else:
            orient = str(raw_p.get("orientation") or "X").upper()
            off_r = round(max(0.08, min(0.92, float(raw_p.get("offset_ratio", 0.5) or 0.5))), 3)
        bt_p = str(raw_p.get("brick_type") or WALL_BRICK_TYPES[0])
        new_pws.append(
            SlabPartitionWall(
                wall_id=str(raw_p.get("wall_id") or f"SPW-{s_idx}-{k_i}"),
                bay_key=bk,
                name=str(raw_p.get("name") or "Tường ngăn trên sàn").strip() or "Tường ngăn trên sàn",
                length_m=length_m,
                height_m=round(max(0.5, float(raw_p.get("height_m", max(1.0, story.height_m - 0.12)) or 2.8)), 2),
                thickness_mm=max(50, int(raw_p.get("thickness_mm", 100) or 100)),
                opening_ratio=max(0.0, min(0.7, round(float(raw_p.get("opening_ratio", 0.15) or 0.0), 3))),
                brick_type=bt_p if bt_p in WALL_BRICK_TYPES else WALL_BRICK_TYPES[0],
                orientation="X" if orient == "X" else "Y",
                offset_ratio=off_r,
            )
        )
    story.slab_partition_walls = new_pws

    targets = resolve_target_story_indices(info, s_idx, edit_scope, include_basement_in_all=False)
    others = [t for t in targets if t != s_idx and 0 <= t < len(info.stories)]
    for t_idx in others:
        st_t = info.stories[t_idx]
        st_t.walls = copy.deepcopy(story.walls)
        st_t.slab_partition_walls = copy.deepcopy(story.slab_partition_walls)
    info.ensure_story_layouts()
    return {
        "active_walls": sum(1 for w in story.walls if w.thickness_mm > 0),
        "partition_walls": len(story.slab_partition_walls),
        "synced_stories": others,
    }


def _compute_elevator_rect(info: Any, story_index: int) -> Optional[Tuple[float, float, float, float]]:
    ev = getattr(info, "elevator", None)
    if ev is None or not bool(getattr(ev, "enabled", False)):
        return None
    sw = getattr(info, "stairwell", None)
    w_m = max(0.8, float(getattr(ev, "shaft_w_m", 1.6) or 1.6))
    l_m = max(0.8, float(getattr(ev, "shaft_l_m", 1.6) or 1.6))
    if bool(getattr(ev, "inside_stair_u3", False)) and sw is not None and bool(getattr(sw, "enabled", False)):
        sr = info.get_stairwell_rect_in_bay(story_index, int(sw.bay_ix), int(sw.bay_iy))
        if sr is not None:
            cx, cy = 0.5 * (sr[0] + sr[2]), 0.5 * (sr[1] + sr[3])
            return (round(cx - 0.5 * w_m, 3), round(cy - 0.5 * l_m, 3), round(cx + 0.5 * w_m, 3), round(cy + 0.5 * l_m, 3))
    xs, ys = list(info.grid.x_coords_m), list(info.grid.y_coords_m)
    ix = max(0, min(int(getattr(ev, "bay_ix", 0) or 0), len(xs) - 2))
    iy = max(0, min(int(getattr(ev, "bay_iy", 0) or 0), len(ys) - 2))
    bx0, bx1, by0, by1 = float(xs[ix]), float(xs[ix + 1]), float(ys[iy]), float(ys[iy + 1])
    w_e = min(w_m, bx1 - bx0)
    l_e = min(l_m, by1 - by0)
    anc = str(getattr(ev, "anchor", "Giữa ô") or "Giữa ô")
    if anc == "Trái":
        x0, y0 = bx0, 0.5 * (by0 + by1) - 0.5 * l_e
    elif anc == "Phải":
        x0, y0 = bx1 - w_e, 0.5 * (by0 + by1) - 0.5 * l_e
    elif anc == "Trước":
        x0, y0 = 0.5 * (bx0 + bx1) - 0.5 * w_e, by0
    elif anc == "Sau":
        x0, y0 = 0.5 * (bx0 + bx1) - 0.5 * w_e, by1 - l_e
    else:
        x0, y0 = 0.5 * (bx0 + bx1) - 0.5 * w_e, 0.5 * (by0 + by1) - 0.5 * l_e
    return (round(x0, 3), round(y0, 3), round(x0 + w_e, 3), round(y0 + l_e, 3))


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

    sw = info.stairwell
    sw_rect = info.get_stairwell_rect_in_bay(s_idx, int(sw.bay_ix), int(sw.bay_iy)) if sw.enabled else None
    ev = info.elevator
    ev_rect = _compute_elevator_rect(info, s_idx)

    return {
        "story_index": s_idx,
        "story_label": str(story_label),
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
        "support_beams": _resolve_story_support_beams(info, story),
        "bays": bays,
        "stair": {
            "enabled": bool(sw.enabled),
            "bay_ix": int(sw.bay_ix),
            "bay_iy": int(sw.bay_iy),
            "full_bay": bool(sw.full_bay),
            "width_m": round(float(sw.width_m), 2),
            "length_m": round(float(sw.length_m), 2),
            "anchor": str(sw.anchor),
            "span_direction": str(sw.span_direction),
            "stair_type_code": str(getattr(sw, "stair_type_code", "2_ve_chu_U") or "2_ve_chu_U"),
            "num_steps": int(sw.num_steps),
            "tread_mm": float(sw.tread_mm),
            "waist_mm": int(sw.waist_mm),
            "flight_width_m": round(float(sw.flight_width_m), 2),
            "landing_width_m": round(float(sw.landing_width_m), 2),
            "landing_beam_h_mm": int(sw.landing_beam_h_mm),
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
            "rect": list(ev_rect) if ev_rect is not None else None,
        },
        "stair_type_options": dict(STAIR_TYPE_OPTIONS),
        "anchor_options": list(STAIR_ANCHORS),
    }


def apply_story_stair_cad_commit(
    info: Any,
    cad_stair: Optional[Dict[str, Any]],
    cad_elevator: Optional[Dict[str, Any]],
) -> Dict[str, Any]:
    """Ghi ngược thay đổi Cầu thang & Thang máy từ Khung CAD Tương tác vào ProjectInfo."""
    nx_b = max(1, len(info.grid.x_spans_m))
    ny_b = max(1, len(info.grid.y_spans_m))
    if isinstance(cad_stair, dict):
        sw = info.stairwell
        sw.enabled = bool(cad_stair.get("enabled", sw.enabled))
        sw.bay_ix = max(0, min(int(cad_stair.get("bay_ix", sw.bay_ix) or 0), nx_b - 1))
        sw.bay_iy = max(0, min(int(cad_stair.get("bay_iy", sw.bay_iy) or 0), ny_b - 1))
        sw.full_bay = bool(cad_stair.get("full_bay", sw.full_bay))
        sw.width_m = round(max(0.8, min(float(info.grid.x_spans_m[sw.bay_ix]), float(cad_stair.get("width_m", sw.width_m) or sw.width_m))), 2)
        sw.length_m = round(max(0.8, min(float(info.grid.y_spans_m[sw.bay_iy]), float(cad_stair.get("length_m", sw.length_m) or sw.length_m))), 2)
        anc = str(cad_stair.get("anchor", sw.anchor) or sw.anchor)
        if anc in STAIR_ANCHORS:
            sw.anchor = anc
        sd = str(cad_stair.get("span_direction", sw.span_direction) or sw.span_direction).upper()
        sw.span_direction = "X" if sd == "X" else "Y"
        stc = str(cad_stair.get("stair_type_code", sw.stair_type_code) or sw.stair_type_code)
        if stc in STAIR_TYPE_OPTIONS:
            sw.stair_type_code = stc
        sw.num_steps = max(13, min(31, int(cad_stair.get("num_steps", sw.num_steps) or sw.num_steps)))
        sw.waist_mm = max(100, min(220, int(cad_stair.get("waist_mm", sw.waist_mm) or sw.waist_mm)))
        sw.flight_width_m = round(max(0.8, min(1.8, float(cad_stair.get("flight_width_m", sw.flight_width_m) or sw.flight_width_m))), 2)
        sw.landing_width_m = round(max(0.9, min(2.2, float(cad_stair.get("landing_width_m", sw.landing_width_m) or sw.landing_width_m))), 2)

    if isinstance(cad_elevator, dict):
        ev = info.elevator
        ev.enabled = bool(cad_elevator.get("enabled", ev.enabled))
        ev.inside_stair_u3 = bool(cad_elevator.get("inside_stair_u3", ev.inside_stair_u3))
        ev.bay_ix = max(0, min(int(cad_elevator.get("bay_ix", ev.bay_ix) or 0), nx_b - 1))
        ev.bay_iy = max(0, min(int(cad_elevator.get("bay_iy", ev.bay_iy) or 0), ny_b - 1))
        ev.shaft_w_m = round(max(1.0, min(2.8, float(cad_elevator.get("shaft_w_m", ev.shaft_w_m) or ev.shaft_w_m))), 2)
        ev.shaft_l_m = round(max(1.0, min(2.8, float(cad_elevator.get("shaft_l_m", ev.shaft_l_m) or ev.shaft_l_m))), 2)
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

    ties_out = [
        {
            "pair_id": str(t.pair_id),
            "name": str(t.name),
            "node_start": str(t.node_start),
            "node_end": str(t.node_end),
            "x1_m": round(float(t.x1_m) + float(getattr(t, "dx_off_m", 0.0) or 0.0), 3),
            "y1_m": round(float(t.y1_m) + float(getattr(t, "dy_off_m", 0.0) or 0.0), 3),
            "x2_m": round(float(t.x2_m) + float(getattr(t, "dx_off_m", 0.0) or 0.0), 3),
            "y2_m": round(float(t.y2_m) + float(getattr(t, "dy_off_m", 0.0) or 0.0), 3),
            "b_mm": int(t.b_mm),
            "h_mm": int(t.h_mm),
            "enabled": bool(t.enabled),
            "length_m": round(float(t.length_m), 2),
        }
        for t in getattr(cfg, "tie_pairs", None) or []
    ]
    plinths_out = [
        {
            "segment_id": str(p.segment_id),
            "name": str(p.name),
            "x1_m": round(float(p.x1_m) + float(getattr(p, "dx_off_m", 0.0) or 0.0), 3),
            "y1_m": round(float(p.y1_m) + float(getattr(p, "dy_off_m", 0.0) or 0.0), 3),
            "x2_m": round(float(p.x2_m) + float(getattr(p, "dx_off_m", 0.0) or 0.0), 3),
            "y2_m": round(float(p.y2_m) + float(getattr(p, "dy_off_m", 0.0) or 0.0), 3),
            "b_mm": int(p.b_mm),
            "h_mm": int(p.h_mm),
        }
        for p in getattr(resolved, "active_plinth_beams", None) or []
    ]

    return {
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
    }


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
