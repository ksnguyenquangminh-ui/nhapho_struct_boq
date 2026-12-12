"""Đồng bộ Khung CAD Tương tác cho Layer Lưới trục chuẩn X–Y tại Tab Thông tin dự án (Đợt 110B).

Thuần Python (0 import streamlit, 0 import ui.*):
- Dùng chung chuẩn dữ liệu tọa độ với Khung CAD hợp nhất từ Tab Cột → Tab Sơ bộ toàn nhà.
- Chỉ hiển thị và cho phép chỉnh sửa duy nhất Layer Trục (6 Layer kết cấu khác đặt OFF).
"""

from __future__ import annotations

from typing import Any, Dict, List

from core.geometry.unified_cad_scene import CAD_LAYER_LABELS, CAD_LAYER_ORDER


def build_grid_layer_matrix() -> Dict[str, Dict[str, Any]]:
    """Ma trận Layer cho Tab Thông tin dự án: chỉ bật & cho phép EDIT duy nhất Layer Trục."""
    mat: Dict[str, Dict[str, Any]] = {
        "grid": {
            "layer": "grid",
            "label": "Lưới trục chuẩn X–Y",
            "state": "EDIT",
            "visible": True,
            "editable": True,
            "dashed": False,
            "reference": False,
        }
    }
    for lyr in CAD_LAYER_ORDER:
        mat[lyr] = {
            "layer": lyr,
            "label": CAD_LAYER_LABELS.get(lyr, lyr),
            "state": "OFF",
            "visible": False,
            "editable": False,
            "dashed": False,
            "reference": False,
        }
    return mat


def normalize_grid_coords_to_spans(
    coords_m: List[float],
    min_span_m: float = 0.50,
    max_span_m: float = 15.0,
) -> List[float]:
    """Chuẩn hóa danh sách tọa độ trục (m) -> danh sách bước nhịp dương (m), khử trục trùng."""
    vals: List[float] = []
    for raw in coords_m or []:
        try:
            v = float(raw)
        except (TypeError, ValueError):
            continue
        if v == v and abs(v) < 1e5:
            vals.append(round(v, 4))
    if len(vals) < 2:
        return []
    vals.sort()
    dedup: List[float] = [vals[0]]
    for v in vals[1:]:
        if v - dedup[-1] >= 0.15:
            dedup.append(v)
    if len(dedup) < 2:
        return []
    spans: List[float] = []
    for i in range(len(dedup) - 1):
        sp = round(dedup[i + 1] - dedup[i], 3)
        sp = max(float(min_span_m), min(float(max_span_m), sp))
        spans.append(round(sp, 3))
    return spans


def build_grid_cad_payload(info: Any, locked: bool = False) -> Dict[str, Any]:
    """Đóng gói dữ liệu Hệ lưới trục chuẩn X–Y cho Khung CAD hợp nhất `struct_cad_editor` (mode='grid')."""
    info.ensure_story_layouts(force_reset=False)
    grid = info.grid
    return {
        "mode": "grid",
        "story_index": 0,
        "story_label": "Hệ lưới trục chuẩn X–Y",
        "locked": bool(locked),
        "not_drawn": False,
        "width_m": round(float(grid.total_width_m), 3),
        "length_m": round(float(grid.total_length_m), 3),
        "grid_x_m": [round(float(v), 4) for v in grid.x_coords_m],
        "grid_y_m": [round(float(v), 4) for v in grid.y_coords_m],
        "grid_x_labels": list(grid.x_labels),
        "grid_y_labels": list(grid.y_labels),
        "x_spans_m": [round(float(v), 3) for v in grid.x_spans_m],
        "y_spans_m": [round(float(v), 3) for v in grid.y_spans_m],
        "footprint_area_m2": round(float(grid.footprint_area_m2), 2),
        "layer_matrix": build_grid_layer_matrix(),
        "scene_layers": {
            "columns": [],
            "beams": [],
            "slabs": [],
            "openings": [],
            "walls": [],
            "partition_walls": [],
            "stair": None,
            "elevator": None,
        },
    }


def apply_grid_cad_commit(
    info: Any,
    grid_x_m: List[float],
    grid_y_m: List[float],
) -> Dict[str, Any]:
    """Ghi ngược hệ lưới trục chỉnh sửa từ Khung CAD vào `info.grid` và đồng bộ toàn bộ tầng."""
    new_x = normalize_grid_coords_to_spans(grid_x_m)
    new_y = normalize_grid_coords_to_spans(grid_y_m)
    old_x = [round(float(v), 3) for v in info.grid.x_spans_m]
    old_y = [round(float(v), 3) for v in info.grid.y_spans_m]

    eff_x = new_x if new_x else old_x
    eff_y = new_y if new_y else old_y
    changed = (eff_x != old_x) or (eff_y != old_y)

    if changed:
        info.grid.x_spans_m = eff_x
        info.grid.y_spans_m = eff_y
        info.ensure_story_layouts(force_reset=False)

    return {
        "changed": bool(changed),
        "x_spans_m": list(info.grid.x_spans_m),
        "y_spans_m": list(info.grid.y_spans_m),
        "n_axes_x": len(info.grid.x_labels),
        "n_axes_y": len(info.grid.y_labels),
        "footprint_area_m2": round(float(info.grid.footprint_area_m2), 2),
    }
