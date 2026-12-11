"""Lõi dữ liệu & đồng bộ 2 chiều cho Khung CAD Sàn Tương tác (Đợt 92A -> 97A).

Thuần Python (0 import streamlit, 0 import ui).
- Tự động phân nhỏ ô sàn khi có dầm đi qua (dầm phụ chữ thập, chữ T, chia ngang/dọc) thành các ô sàn con
  với đúng kích thước, phương làm việc (2 phương / 1 phương), bề dày sơ bộ & diện tích riêng.
- Cho phép xóa từng ô sàn / ô con (đặt Trống — ví dụ ô cầu thang không cần vẽ lỗ mở) và vẽ thêm ô sàn
  qua 4 điểm (`custom_slabs`, tính diện tích đa giác Shoelace).
- Bỏ công năng `Cầu thang + WC (ô ghép)` khỏi danh sách chọn & hiển thị mặc định trên Tab Sàn.
- Ban công 4 phía (`BC-FRONT/REAR/LEFT/RIGHT`) hỗ trợ tùy chỉnh vị trí bắt đầu (`start_m`), chiều dài (`length_m`),
  chế độ vẽ **Dầm console** & **Dầm môi** — tự động đồng bộ ngược sang `story.beams` (Tab 2. Dầm & Tab Sơ bộ toàn nhà).
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Tuple

from core.geometry.column_cad_sync import _get_story_active_bboxes
from core.geometry.layout_resolver import resolve_beam_placement
from core.room_function_catalog import (
    HIDDEN_UI_ROOM_FUNCTION_KEYS,
    ROOM_FUNCTION_CATALOG,
    SLAB_UI_ROOM_FUNCTION_LABELS,
    ensure_story_bay_functions,
    get_room_function_label,
    infer_default_bay_function,
    resolve_room_function_key,
    sync_bay_function_to_load_config,
)
from models.project_submodels import StoryBeam, make_slab_panel_id

_GROUND_SYSTEM_DEFAULT = "Sàn BTCT chịu lực (truyền tải lên đà kiềng/móng)"
_GROUND_MODES = ("Sàn chính", "Trống", "Cầu thang")
_UPPER_MODES = ("Sàn chính", "Sân thượng", "Cầu thang", "Trống")

BALCONY_BEAM_PREFIX = "BCBM-"


def _round_up_10(val_mm: float) -> int:
    return int(math.ceil(max(80.0, float(val_mm)) / 10.0) * 10)


def _pick_stair_fallback_fn_key() -> str:
    for k in ROOM_FUNCTION_CATALOG:
        if k not in HIDDEN_UI_ROOM_FUNCTION_KEYS and any(w in k for w in ("thang", "hanh_lang", "sanh")):
            return k
    for k in ROOM_FUNCTION_CATALOG:
        if k not in HIDDEN_UI_ROOM_FUNCTION_KEYS:
            return k
    return "phong_ngu"


def _sanitize_ui_fn_key(fn_key: str, default: str = "phong_ngu") -> str:
    k = str(fn_key or "").strip()
    if k in HIDDEN_UI_ROOM_FUNCTION_KEYS:
        return _pick_stair_fallback_fn_key()
    if k not in ROOM_FUNCTION_CATALOG:
        return default if default not in HIDDEN_UI_ROOM_FUNCTION_KEYS else "phong_ngu"
    return k


def _get_or_init_ground_slab_pure(info: Any) -> Dict[str, Any]:
    """Đọc/khởi tạo thuần Python cho `ground_floor_slab` (không phụ thuộc ui/)."""
    soil = getattr(info, "soil", None)
    grid = info.grid
    if soil is not None and not isinstance(getattr(soil, "foundation_layout", None), dict):
        soil.foundation_layout = {}
    lay = soil.foundation_layout if soil is not None else {}
    cfg = lay.get("ground_floor_slab")
    has_bm = bool(getattr(getattr(info, "basement", None), "enabled", False))
    if not isinstance(cfg, dict):
        cfg = {
            "system": _GROUND_SYSTEM_DEFAULT,
            "default_h_mm": 120 if has_bm else 100,
            "bay_modes": {},
            "bay_thickness_mm": {},
            "bay_functions": {},
            "subpanel_overrides": {},
            "custom_slabs": [],
        }
    def_h = int(cfg.get("default_h_mm", 120 if has_bm else 100) or 100)
    old_m = cfg.get("bay_modes") or {}
    old_h = cfg.get("bay_thickness_mm") or {}
    old_f = cfg.get("bay_functions") or {}
    nx, ny = len(grid.x_spans_m), len(grid.y_spans_m)
    sw = getattr(info, "stairwell", None)
    st_bay = (int(sw.bay_ix), int(sw.bay_iy)) if (sw is not None and bool(getattr(sw, "enabled", False))) else None

    new_m, new_h, new_f = {}, {}, {}
    for ix in range(nx):
        for iy in range(ny):
            kb = f"{ix}-{iy}"
            md = str(old_m.get(kb, "Sàn chính") or "Sàn chính")
            if md not in _GROUND_MODES:
                md = "Sàn chính"
            new_m[kb] = md
            new_h[kb] = int(old_h.get(kb, def_h) or def_h)
            fk = str(old_f.get(kb, "") or "")
            if fk not in ROOM_FUNCTION_CATALOG or fk in HIDDEN_UI_ROOM_FUNCTION_KEYS:
                fk = infer_default_bay_function(-1, len(info.stories), ix, iy, nx, ny, bay_mode=md, stair_bay=st_bay)
            new_f[kb] = _sanitize_ui_fn_key(fk, default="phong_khach")
    cfg["bay_modes"] = new_m
    cfg["bay_thickness_mm"] = new_h
    cfg["bay_functions"] = new_f
    cfg["default_h_mm"] = def_h
    if not isinstance(cfg.get("subpanel_overrides"), dict):
        cfg["subpanel_overrides"] = {}
    if not isinstance(cfg.get("custom_slabs"), list):
        cfg["custom_slabs"] = []
    if soil is not None:
        lay["ground_floor_slab"] = cfg
    return cfg


def classify_slab_working_mode(
    lx_m: float,
    ly_m: float,
    is_cantilever: bool = False,
) -> Dict[str, Any]:
    """Phân loại làm việc bản sàn theo tỷ lệ cạnh L2/L1 (TCVN 5574:2018)."""
    if is_cantilever:
        return {
            "work_code": "cantilever",
            "work_label": "Bản Console",
            "ratio": round(max(lx_m, ly_m) / max(0.2, min(lx_m, ly_m)), 2),
        }
    l_min = max(0.3, min(float(lx_m), float(ly_m)))
    l_max = max(0.3, max(float(lx_m), float(ly_m)))
    ratio = round(l_max / l_min, 2)
    if ratio <= 2.0 + 1e-6:
        return {"work_code": "2_way", "work_label": f"Bản 2 phương (L2/L1={ratio:.2f})", "ratio": ratio}
    if float(lx_m) <= float(ly_m):
        return {"work_code": "1_way_x", "work_label": f"Bản 1 phương X (L2/L1={ratio:.2f})", "ratio": ratio}
    return {"work_code": "1_way_y", "work_label": f"Bản 1 phương Y (L2/L1={ratio:.2f})", "ratio": ratio}


def recommend_slab_thickness_mm(
    lx_m: float,
    ly_m: float,
    is_cantilever: bool = False,
    is_ground: bool = False,
    has_basement: bool = False,
) -> int:
    """Đề xuất bề dày sơ bộ bản sàn BTCT (mm) theo TCVN 5574:2018."""
    if is_cantilever:
        span_c = max(0.5, min(float(lx_m), float(ly_m)))
        return max(100, min(220, _round_up_10((span_c * 1000.0) / 10.0)))
    wm = classify_slab_working_mode(lx_m, ly_m, is_cantilever=False)
    l_short_mm = max(1000.0, min(float(lx_m), float(ly_m)) * 1000.0)
    div = 38.0 if wm["work_code"] == "2_way" else 32.0
    h_calc = _round_up_10(l_short_mm / div)
    min_h = (120 if has_basement else 100) if is_ground else 100
    return max(min_h, min(250, h_calc))


def evaluate_slab_thickness_warning(
    h_mm: int,
    rec_h_mm: int,
    l_short_m: float,
    is_cantilever: bool = False,
    is_ground_non_struct: bool = False,
) -> Dict[str, Any]:
    """Đánh giá cảnh báo khi bề dày sàn chọn nhỏ hơn sơ bộ TCVN 5574:2018."""
    hi = max(60, int(h_mm))
    rh = max(80, int(rec_h_mm))
    min_abs = 80 if is_ground_non_struct else 100
    ratio_h = (float(l_short_m) * 1000.0) / (12.0 if is_cantilever else 40.0)
    too_thin = hi < min_abs
    below_rec = hi < rh
    below_ratio = (not is_ground_non_struct) and (float(l_short_m) > 0.5) and (hi < ratio_h - 1.0)
    is_warn = bool(too_thin or below_rec or below_ratio)

    if not is_warn:
        return {
            "is_smaller": False,
            "badge": "✅ Đạt SB",
            "message": f"Đạt sơ bộ (h={hi} ≥ {rh} mm)",
            "diff_mm": hi - rh,
        }
    if too_thin:
        msg = f"⚠️ h={hi}mm < {min_abs}mm (mỏng hơn chuẩn tối thiểu TCVN 5574 & sơ bộ {rh}mm)"
    elif below_rec:
        msg = f"⚠️ h={hi}mm nhỏ hơn sơ bộ TCVN {rh}mm (thiếu {rh - hi}mm — nguy cơ võng/nứt sàn)"
    else:
        msg = f"⚠️ h={hi}mm nhỏ hơn tỷ lệ nhịp L/{12 if is_cantilever else 40} (L={l_short_m:.2f}m)"
    return {
        "is_smaller": True,
        "badge": "⚠️ < Sơ bộ",
        "message": msg,
        "diff_mm": hi - rh,
    }


# =========================================================================
# 1. TỰ ĐỘNG PHÂN NHỎ Ô SÀN THEO CÁC DẦM ĐI QUA (CHỮ THẬP, CHỮ T, CHIA Ô)
# =========================================================================

def _dedup_sorted_coords(vals: List[float], tol: float = 0.12) -> List[float]:
    arr = sorted(vals)
    out: List[float] = []
    for v in arr:
        if not out or abs(v - out[-1]) > tol:
            out.append(round(v, 4))
    return out


def _edge_has_beam_vertical(x_edge: float, y0: float, y1: float, beams: List[Dict[str, Any]], tol: float = 0.16) -> bool:
    seg_len = max(1e-4, y1 - y0)
    covered = 0.0
    for bm in beams:
        if abs(bm["x2_m"] - bm["x1_m"]) > 0.14:
            continue
        bx = 0.5 * (bm["x1_m"] + bm["x2_m"])
        if abs(bx - x_edge) > tol:
            continue
        by0, by1 = min(bm["y1_m"], bm["y2_m"]), max(bm["y1_m"], bm["y2_m"])
        ov = max(0.0, min(y1, by1) - max(y0, by0))
        covered = max(covered, ov)
    return covered >= 0.65 * seg_len


def _edge_has_beam_horizontal(y_edge: float, x0: float, x1: float, beams: List[Dict[str, Any]], tol: float = 0.16) -> bool:
    seg_len = max(1e-4, x1 - x0)
    covered = 0.0
    for bm in beams:
        if abs(bm["y2_m"] - bm["y1_m"]) > 0.14:
            continue
        by = 0.5 * (bm["y1_m"] + bm["y2_m"])
        if abs(by - y_edge) > tol:
            continue
        bx0, bx1 = min(bm["x1_m"], bm["x2_m"]), max(bm["x1_m"], bm["x2_m"])
        ov = max(0.0, min(x1, bx1) - max(x0, bx0))
        covered = max(covered, ov)
    return covered >= 0.65 * seg_len


def subdivide_bay_by_beams(
    bx0: float,
    by0: float,
    bx1: float,
    by1: float,
    active_beams: List[Dict[str, Any]],
) -> List[Tuple[float, float, float, float]]:
    """Tự động phân nhỏ 1 ô lưới `[bx0, bx1] × [by0, by1]` theo các đoạn dầm thực tế đi qua (hỗ trợ cả chữ thập & chữ T)."""
    margin = 0.20
    x_cuts = [bx0, bx1]
    y_cuts = [by0, by1]

    for bm in active_beams or []:
        x1, y1 = float(bm["x1_m"]), float(bm["y1_m"])
        x2, y2 = float(bm["x2_m"]), float(bm["y2_m"])
        if abs(x2 - x1) <= 0.14:
            bx = 0.5 * (x1 + x2)
            by_lo, by_hi = min(y1, y2), max(y1, y2)
            if (bx0 + margin) < bx < (bx1 - margin) and (min(by1, by_hi) - max(by0, by_lo)) >= 0.25:
                x_cuts.append(bx)
        elif abs(y2 - y1) <= 0.14:
            by = 0.5 * (y1 + y2)
            bx_lo, bx_hi = min(x1, x2), max(x1, x2)
            if (by0 + margin) < by < (by1 - margin) and (min(bx1, bx_hi) - max(bx0, bx_lo)) >= 0.25:
                y_cuts.append(by)

    xs = _dedup_sorted_coords(x_cuts, tol=0.14)
    ys = _dedup_sorted_coords(y_cuts, tol=0.14)
    xs[0], xs[-1] = round(bx0, 4), round(bx1, 4)
    ys[0], ys[-1] = round(by0, 4), round(by1, 4)

    if len(xs) <= 2 and len(ys) <= 2:
        return [(xs[0], ys[0], xs[-1], ys[-1])]

    # Bước 1: Gộp ngang các ô con kề nhau không có dầm ngăn ở cạnh dọc chung
    row_strips: List[List[Tuple[float, float, float, float]]] = []
    for j in range(len(ys) - 1):
        y0, y1 = ys[j], ys[j + 1]
        cur_row: List[Tuple[float, float, float, float]] = [(xs[0], y0, xs[1], y1)]
        for i in range(1, len(xs) - 1):
            x_shared = xs[i]
            if not _edge_has_beam_vertical(x_shared, y0, y1, active_beams):
                prev = cur_row[-1]
                cur_row[-1] = (prev[0], prev[1], xs[i + 1], prev[3])
            else:
                cur_row.append((x_shared, y0, xs[i + 1], y1))
        row_strips.append(cur_row)

    # Bước 2: Gộp dọc các dải có cùng [x0, x1] mà không có dầm ngăn ở cạnh ngang chung
    merged: List[Tuple[float, float, float, float]] = []
    for r in row_strips:
        for rect in r:
            x0, y0, x1, y1 = rect
            did_merge = False
            for idx_m, prev in enumerate(merged):
                px0, py0, px1, py1 = prev
                if abs(px0 - x0) <= 1e-3 and abs(px1 - x1) <= 1e-3 and abs(py1 - y0) <= 1e-3:
                    if not _edge_has_beam_horizontal(y0, x0, x1, active_beams):
                        merged[idx_m] = (px0, py0, px1, y1)
                        did_merge = True
                        break
            if not did_merge:
                merged.append(rect)

    merged.sort(key=lambda r: (round(r[0], 3), round(r[1], 3)))
    return merged


# =========================================================================
# 2. Ô SÀN VẼ THÊM QUA 4 ĐIỂM (CUSTOM SLAB POLYGON)
# =========================================================================

def polygon_area_m2(points: List[List[float]]) -> float:
    """Tính diện tích đa giác phẳng bất kỳ theo công thức Shoelace (m²)."""
    if len(points) < 3:
        return 0.0
    s = 0.0
    n = len(points)
    for i in range(n):
        x0, y0 = float(points[i][0]), float(points[i][1])
        x1, y1 = float(points[(i + 1) % n][0]), float(points[(i + 1) % n][1])
        s += x0 * y1 - x1 * y0
    return round(abs(s) * 0.5, 2)


def normalize_custom_slab_dict(raw: Dict[str, Any], idx: int, default_h_mm: int = 120) -> Optional[Dict[str, Any]]:
    """Chuẩn hóa 1 ô sàn vẽ thêm qua 4 điểm (hoặc 4 góc x0..y1)."""
    if not isinstance(raw, dict):
        return None
    pts_raw = raw.get("points")
    pts: List[List[float]] = []
    if isinstance(pts_raw, list) and len(pts_raw) >= 3:
        for pt in pts_raw[:4]:
            if isinstance(pt, (list, tuple)) and len(pt) >= 2:
                pts.append([round(float(pt[0]), 3), round(float(pt[1]), 3)])
    if len(pts) < 3 and all(k in raw for k in ("x0_m", "y0_m", "x1_m", "y1_m")):
        x0, y0 = round(float(raw["x0_m"]), 3), round(float(raw["y0_m"]), 3)
        x1, y1 = round(float(raw["x1_m"]), 3), round(float(raw["y1_m"]), 3)
        pts = [[x0, y0], [x1, y0], [x1, y1], [x0, y1]]
    if len(pts) < 3:
        return None

    area_m2 = polygon_area_m2(pts)
    if area_m2 < 0.05:
        return None
    xs_p = [p[0] for p in pts]
    ys_p = [p[1] for p in pts]
    x0, x1 = round(min(xs_p), 3), round(max(xs_p), 3)
    y0, y1 = round(min(ys_p), 3), round(max(ys_p), 3)
    lx_m = round(max(0.2, x1 - x0), 2)
    ly_m = round(max(0.2, y1 - y0), 2)
    cid = str(raw.get("id") or f"CS-{idx + 1}").strip() or f"CS-{idx + 1}"
    ptag = str(raw.get("panel_tag") or f"ST{idx + 1}").strip() or f"ST{idx + 1}"
    md = str(raw.get("mode") or "Sàn chính")
    if md not in ("Sàn chính", "Sân thượng", "Cầu thang"):
        md = "Sàn chính"
    fn_raw = raw.get("func_label") or raw.get("func_key") or "phong_ngu"
    fn_k = _sanitize_ui_fn_key(resolve_room_function_key(str(fn_raw), default="phong_ngu"))
    h_mm = max(80, min(300, int(raw.get("h_mm", default_h_mm) or default_h_mm)))
    rec_h = recommend_slab_thickness_mm(lx_m, ly_m, is_cantilever=False)
    wm = classify_slab_working_mode(lx_m, ly_m, is_cantilever=False)
    sw = evaluate_slab_thickness_warning(h_mm, rec_h, min(lx_m, ly_m), is_cantilever=False)
    return {
        "id": cid,
        "kind": "custom_slab",
        "bay_key": cid,
        "parent_bay_key": cid,
        "panel_tag": ptag,
        "mode": md,
        "active": bool(raw.get("active", True)),
        "func_key": fn_k,
        "func_label": get_room_function_label(fn_k, default="phong_ngu"),
        "points": pts,
        "x0_m": x0, "y0_m": y0, "x1_m": x1, "y1_m": y1,
        "lx_m": lx_m, "ly_m": ly_m,
        "area_m2": area_m2,
        "cantilever_m": 0.0,
        "h_mm": h_mm, "rec_h_mm": rec_h,
        "work_code": wm["work_code"], "work_label": wm["work_label"],
        "is_smaller_than_prelim": sw["is_smaller"],
        "size_warning": sw["message"] if sw["is_smaller"] else "",
    }


# =========================================================================
# 3. BAN CÔNG TÙY CHỈNH CHIỀU DÀI + TỰ SINH DẦM CONSOLE & DẦM MÔI (SSOT)
# =========================================================================

def get_balcony_config(story: Any, bc_id: str, host_len_m: float) -> Dict[str, Any]:
    """Đọc cấu hình mở rộng (start_m, length_m, dầm console, dầm môi) của 1 phía ban công."""
    cfgs = getattr(story, "balcony_configs", None)
    raw = cfgs.get(bc_id, {}) if isinstance(cfgs, dict) else {}
    if not isinstance(raw, dict):
        raw = {}
    h_len = round(max(0.5, float(host_len_m)), 2)
    start_m = round(max(0.0, min(h_len - 0.3, float(raw.get("start_m", 0.0) or 0.0))), 2)
    raw_len = float(raw.get("length_m", 0.0) or 0.0)
    length_m = round(h_len - start_m, 2) if raw_len <= 0.05 else round(max(0.4, min(h_len - start_m, raw_len)), 2)
    return {
        "start_m": start_m,
        "length_m": length_m,
        "host_len_m": h_len,
        "has_console_beams": bool(raw.get("has_console_beams", True)),
        "console_b_mm": max(150, min(400, int(raw.get("console_b_mm", 200) or 200))),
        "console_h_mm": max(200, min(600, int(raw.get("console_h_mm", 350) or 350))),
        "has_edge_beam": bool(raw.get("has_edge_beam", True)),
        "edge_b_mm": max(120, min(350, int(raw.get("edge_b_mm", 150) or 150))),
        "edge_h_mm": max(200, min(500, int(raw.get("edge_h_mm", 250) or 250))),
    }


def _balcony_rect(bc_id: str, v: float, start_m: float, length_m: float, width_m: float, length_tot_m: float) -> Tuple[float, float, float, float]:
    s0 = max(0.0, start_m)
    if bc_id == "BC-FRONT":
        s1 = min(width_m, s0 + length_m)
        return round(s0, 3), round(-v, 3), round(s1, 3), 0.0
    if bc_id == "BC-REAR":
        s1 = min(width_m, s0 + length_m)
        return round(s0, 3), round(length_tot_m, 3), round(s1, 3), round(length_tot_m + v, 3)
    if bc_id == "BC-LEFT":
        s1 = min(length_tot_m, s0 + length_m)
        return round(-v, 3), round(s0, 3), 0.0, round(s1, 3)
    s1 = min(length_tot_m, s0 + length_m)
    return round(width_m, 3), round(s0, 3), round(width_m + v, 3), round(s1, 3)


def sync_balcony_beams_to_story(info: Any, story: Any, story_index: int) -> int:
    """Tự động sinh / cập nhật / xóa các đoạn Dầm console & Dầm môi ban công (`BCBM-*`) vào `story.beams` để đồng bộ sang Tab Dầm & Tab Sơ bộ toàn nhà."""
    width_m = round(float(info.grid.total_width_m), 3)
    length_m = round(float(info.grid.total_length_m), 3)
    xs_g = [round(float(v), 4) for v in info.grid.x_coords_m]
    ys_g = [round(float(v), 4) for v in info.grid.y_coords_m]

    kept = [
        bm for bm in (getattr(story, "beams", None) or [])
        if not str(getattr(bm, "beam_id", "")).startswith(BALCONY_BEAM_PREFIX)
    ]
    generated: List[StoryBeam] = []

    sides = (
        ("BC-FRONT", "Tr", float(story.front_cantilever_m), width_m, xs_g),
        ("BC-REAR", "S", float(story.rear_cantilever_m), width_m, xs_g),
        ("BC-LEFT", "L", float(getattr(story, "left_cantilever_m", 0.0) or 0.0), length_m, ys_g),
        ("BC-RIGHT", "R", float(getattr(story, "right_cantilever_m", 0.0) or 0.0), length_m, ys_g),
    )

    for bc_id, code_s, v_raw, host_l, axis_coords in sides:
        v = round(max(0.0, float(v_raw or 0.0)), 2)
        if v <= 0.01:
            continue
        bcfg = get_balcony_config(story, bc_id, host_l)
        s0 = bcfg["start_m"]
        s1 = round(min(host_l, s0 + bcfg["length_m"]), 3)
        if s1 - s0 < 0.30:
            continue

        # 1. Dầm console vươn ra tại 2 đầu ban công (ép phẳng mép ngoài vào trong b/2 trùng dầm biên) + các trục cột giữa
        if bcfg["has_console_beams"]:
            raw_pos = [s0, s1] + [ax for ax in axis_coords if (s0 + 0.35) < ax < (s1 - 0.35)]
            c_pos = _dedup_sorted_coords(raw_pos, tol=0.25)
            cb, ch = bcfg["console_b_mm"], bcfg["console_h_mm"]
            half_cb = (float(cb) / 1000.0) * 0.5
            for k_i, cp in enumerate(c_pos, start=1):
                if abs(cp - s0) <= 0.05 and (s1 - s0) >= (2.0 * half_cb + 0.05):
                    cp_eff = cp + half_cb
                elif abs(cp - s1) <= 0.05 and (s1 - s0) >= (2.0 * half_cb + 0.05):
                    cp_eff = cp - half_cb
                else:
                    cp_eff = cp
                if bc_id == "BC-FRONT":
                    x1, y1, x2, y2 = cp_eff, 0.0, cp_eff, -v
                elif bc_id == "BC-REAR":
                    x1, y1, x2, y2 = cp_eff, length_m, cp_eff, length_m + v
                elif bc_id == "BC-LEFT":
                    x1, y1, x2, y2 = 0.0, cp_eff, -v, cp_eff
                else:
                    x1, y1, x2, y2 = width_m, cp_eff, width_m + v, cp_eff
                generated.append(
                    StoryBeam(
                        beam_id=f"{BALCONY_BEAM_PREFIX}{code_s}-C{k_i}",
                        label=f"DCX-{code_s}{k_i}",
                        beam_type="Dầm console",
                        end_release="cantilever",
                        position_role="Dầm giữa",
                        x1_m=round(x1, 3), y1_m=round(y1, 3),
                        x2_m=round(x2, 3), y2_m=round(y2, 3),
                        b_mm=cb, h_mm=ch,
                        is_secondary=True,
                        active=True,
                    )
                )

        # 2. Dầm môi (viền đầu mút ban công — lùi tim vào trong b_môi/2 để mép ngoài phẳng ranh ban công, không bị dịch 2 lần)
        if bcfg["has_edge_beam"]:
            eb, eh = bcfg["edge_b_mm"], bcfg["edge_h_mm"]
            half_eb = min(v * 0.45, (float(eb) / 1000.0) * 0.5)
            if bc_id == "BC-FRONT":
                x1, y1, x2, y2 = s0, -v + half_eb, s1, -v + half_eb
            elif bc_id == "BC-REAR":
                x1, y1, x2, y2 = s0, length_m + v - half_eb, s1, length_m + v - half_eb
            elif bc_id == "BC-LEFT":
                x1, y1, x2, y2 = -v + half_eb, s0, -v + half_eb, s1
            else:
                x1, y1, x2, y2 = width_m + v - half_eb, s0, width_m + v - half_eb, s1
            generated.append(
                StoryBeam(
                    beam_id=f"{BALCONY_BEAM_PREFIX}{code_s}-EDGE",
                    label=f"DM-{code_s}",
                    beam_type="Dầm môi",
                    end_release="pin_pin",
                    position_role="Dầm giữa",
                    x1_m=round(x1, 3), y1_m=round(y1, 3),
                    x2_m=round(x2, 3), y2_m=round(y2, 3),
                    b_mm=eb, h_mm=eh,
                    is_secondary=True,
                    active=True,
                )
            )

    story.beams = kept + generated
    return len(generated)


def _find_bay_key_for_point(xs: List[float], ys: List[float], x_m: float, y_m: float) -> str:
    ix = max(0, min(len(xs) - 2, next((i for i in range(len(xs) - 1) if xs[i] <= x_m <= xs[i + 1]), 0)))
    iy = max(0, min(len(ys) - 2, next((i for i in range(len(ys) - 1) if ys[i] <= y_m <= ys[i + 1]), 0)))
    return f"{ix}-{iy}"


def _normalize_opening_dict(raw: Dict[str, Any], xs: List[float], ys: List[float], idx: int) -> Optional[Dict[str, Any]]:
    """Chuẩn hóa 1 lỗ mở sàn (hỗ trợ cả 2 định dạng cũ & mới để tương thích 100% BOQ/DXF/Word)."""
    if not isinstance(raw, dict):
        return None
    name = str(raw.get("name") or raw.get("label") or f"GT-{idx + 1}").strip() or f"GT-{idx + 1}"
    oid = str(raw.get("id") or f"OP-{idx + 1}")
    if all(k in raw for k in ("x0_m", "y0_m", "x1_m", "y1_m")):
        x0 = round(min(float(raw["x0_m"]), float(raw["x1_m"])), 3)
        x1 = round(max(float(raw["x0_m"]), float(raw["x1_m"])), 3)
        y0 = round(min(float(raw["y0_m"]), float(raw["y1_m"])), 3)
        y1 = round(max(float(raw["y0_m"]), float(raw["y1_m"])), 3)
        w_m = round(max(0.2, x1 - x0), 2)
        l_m = round(max(0.2, y1 - y0), 2)
        bk = str(raw.get("bay_key") or _find_bay_key_for_point(xs, ys, 0.5 * (x0 + x1), 0.5 * (y0 + y1)))
    else:
        bk = str(raw.get("bay_key") or "0-0")
        try:
            ix, iy = (int(v) for v in bk.split("-"))
        except ValueError:
            ix, iy = 0, 0
        ix = max(0, min(len(xs) - 2, ix))
        iy = max(0, min(len(ys) - 2, iy))
        bx0, bx1 = xs[ix], xs[ix + 1]
        by0, by1 = ys[iy], ys[iy + 1]
        w_m = round(max(0.2, min(bx1 - bx0 - 0.1, float(raw.get("width_m", raw.get("width_x_m", 1.0)) or 1.0))), 2)
        l_m = round(max(0.2, min(by1 - by0 - 0.1, float(raw.get("length_m", raw.get("length_y_m", 1.2)) or 1.2))), 2)
        cx, cy = 0.5 * (bx0 + bx1), 0.5 * (by0 + by1)
        x0, x1 = round(cx - 0.5 * w_m, 3), round(cx + 0.5 * w_m, 3)
        y0, y1 = round(cy - 0.5 * l_m, 3), round(cy + 0.5 * l_m, 3)
        bk = f"{ix}-{iy}"

    need_trimmer = bool(max(w_m, l_m) >= 1.0 - 1e-6)
    return {
        "id": oid,
        "name": name,
        "label": name,
        "bay_key": bk,
        "x0_m": x0, "y0_m": y0, "x1_m": x1, "y1_m": y1,
        "width_m": w_m, "length_m": l_m,
        "need_trimmer_rebar": need_trimmer,
        "note": "Gia cường mép 2Ø12–2Ø14 (TCVN 5574)" if need_trimmer else "Lỗ nhỏ < 1.0m (thép cấu tạo)",
    }


def _match_slab_el_pure(bay_key: str, panel_tag: str, story_slab_els: List[Any], is_cant: bool = False) -> Optional[Any]:
    side_map = {"BC-FRONT": "trước", "BC-REAR": "sau", "BC-LEFT": "trái", "BC-RIGHT": "phải"}
    for el in story_slab_els or []:
        eid = str(getattr(el, "element_id", "") or "")
        loc = str(getattr(el, "location_desc", "") or "").lower()
        uid = str(getattr(el, "uid", "") or "")
        if is_cant:
            side_vn = side_map.get(bay_key, "")
            if side_vn and ("ban công" in loc or "bc" in eid.lower()) and side_vn in loc:
                return el
        else:
            if bay_key in uid or (panel_tag and (eid == panel_tag or eid.startswith(f"{panel_tag}-") or panel_tag.lower() in loc)):
                return el
    return None


def _collect_ground_support_beams(info: Any) -> List[Dict[str, Any]]:
    try:
        from models.substructure_model import get_or_sync_substructure_config
        cfg = get_or_sync_substructure_config(info)
        return [
            {
                "label": str(pb.name),
                "x1_m": round(float(pb.x1_m), 4), "y1_m": round(float(pb.y1_m), 4),
                "x2_m": round(float(pb.x2_m), 4), "y2_m": round(float(pb.y2_m), 4),
                "b_mm": int(pb.b_mm),
            }
            for pb in (cfg.plinth_beams or [])
            if bool(pb.enabled)
        ]
    except Exception:
        return []


def build_story_slab_cad_payload(
    info: Any,
    story_index: int,
    slab_lvl_lbl: str,
    story_slab_els: List[Any],
    draft: Dict[str, Tuple[int, int]],
    locked: bool = False,
) -> Dict[str, Any]:
    """Đóng gói toàn bộ Ô sàn (đã tự tách theo dầm đi qua), Sàn vẽ thêm 4 điểm, Ban công 4 phía, Lỗ mở & nền Cột/Dầm cho Khung CAD Sàn."""
    ensure_story_bay_functions(info)
    xs = [round(float(v), 4) for v in info.grid.x_coords_m]
    ys = [round(float(v), 4) for v in info.grid.y_coords_m]
    x_lbls = list(info.grid.x_labels)
    y_lbls = list(info.grid.y_labels)
    width_m = round(float(info.grid.total_width_m), 3)
    length_m = round(float(info.grid.total_length_m), 3)
    has_bm = bool(getattr(getattr(info, "basement", None), "enabled", False))
    is_ground = (int(story_index) == -1)

    panels: List[Dict[str, Any]] = []
    openings: List[Dict[str, Any]] = []
    support_beams: List[Dict[str, Any]] = []

    if is_ground:
        gcfg = _get_or_init_ground_slab_pure(info)
        is_non_struct = str(gcfg.get("system", "")).startswith("Nền lát")
        support_beams = _collect_ground_support_beams(info)
        sub_ov = gcfg.get("subpanel_overrides") or {}
        m_c = 0
        for ix, _lx in enumerate(info.grid.x_spans_m):
            for iy, _ly in enumerate(info.grid.y_spans_m):
                parent_kb = f"{ix}-{iy}"
                rects = subdivide_bay_by_beams(xs[ix], ys[iy], xs[ix + 1], ys[iy + 1], support_beams)
                is_split = len(rects) > 1
                for sub_i, (rx0, ry0, rx1, ry1) in enumerate(rects, start=1):
                    kb = f"{parent_kb}_p{sub_i}" if is_split else parent_kb
                    ov = sub_ov.get(kb, {}) if (is_split and isinstance(sub_ov, dict)) else {}
                    lx = round(rx1 - rx0, 2)
                    ly = round(ry1 - ry0, 2)
                    md = str(ov.get("mode") if ov else gcfg["bay_modes"].get(parent_kb, "Sàn chính")) or "Sàn chính"
                    active = bool(ov.get("active", md != "Trống")) if ov else (md != "Trống")
                    if not active:
                        md = "Trống"
                    if active:
                        m_c += 1
                        ptag = make_slab_panel_id(md, m_c)
                    else:
                        ptag = "Trống"
                    fn_raw = ov.get("func_key") if ov else gcfg["bay_functions"].get(parent_kb, "phong_khach")
                    fn_k = _sanitize_ui_fn_key(str(fn_raw or "phong_khach"), default="phong_khach")
                    cur_h = int((ov.get("h_mm") if ov else gcfg["bay_thickness_mm"].get(parent_kb, 100)) or 100)
                    rec_h = recommend_slab_thickness_mm(lx, ly, is_cantilever=False, is_ground=True, has_basement=has_bm)
                    wm = classify_slab_working_mode(lx, ly, is_cantilever=False)
                    sw = evaluate_slab_thickness_warning(cur_h, rec_h, min(lx, ly), is_cantilever=False, is_ground_non_struct=is_non_struct)
                    panels.append(
                        {
                            "id": kb,
                            "kind": "bay",
                            "bay_key": kb,
                            "parent_bay_key": parent_kb,
                            "is_subpanel": is_split,
                            "panel_tag": ptag,
                            "mode": md,
                            "active": active,
                            "func_key": fn_k,
                            "func_label": get_room_function_label(fn_k, default="phong_khach"),
                            "x0_m": rx0, "y0_m": ry0, "x1_m": rx1, "y1_m": ry1,
                            "lx_m": lx, "ly_m": ly,
                            "area_m2": round(lx * ly, 2),
                            "cantilever_m": 0.0,
                            "h_mm": cur_h, "rec_h_mm": rec_h,
                            "work_code": wm["work_code"], "work_label": wm["work_label"],
                            "is_smaller_than_prelim": sw["is_smaller"] if active else False,
                            "size_warning": sw["message"] if (active and sw["is_smaller"]) else "",
                        }
                    )
        for idx_cs, raw_cs in enumerate(gcfg.get("custom_slabs") or []):
            ncs = normalize_custom_slab_dict(raw_cs, idx_cs, default_h_mm=int(gcfg.get("default_h_mm", 100) or 100))
            if ncs is not None and ncs["active"]:
                panels.append(ncs)
        active_cols = _get_story_active_bboxes(info, 0)
    else:
        stories = getattr(info, "stories", None) or []
        s_idx = max(0, min(int(story_index), len(stories) - 1))
        story = stories[s_idx]

        # Thu thập toàn bộ dầm đang bật của tầng TRƯỚC để phân nhỏ ô sàn chính xác
        active_cols = _get_story_active_bboxes(info, s_idx)
        for bm in getattr(story, "beams", None) or []:
            if not getattr(bm, "active", True):
                continue
            pl_b = resolve_beam_placement(
                info, float(bm.x1_m), float(bm.y1_m), float(bm.x2_m), float(bm.y2_m),
                b_mm=int(bm.b_mm), position_role=str(getattr(bm, "position_role", "") or ""),
                is_secondary=bool(bm.is_secondary),
            )
            support_beams.append(
                {
                    "beam_id": str(bm.beam_id),
                    "label": str(bm.label),
                    "x1_m": pl_b["x1_m"], "y1_m": pl_b["y1_m"],
                    "x2_m": pl_b["x2_m"], "y2_m": pl_b["y2_m"],
                    "b_mm": int(bm.b_mm),
                    "is_balcony_beam": str(bm.beam_id).startswith(BALCONY_BEAM_PREFIX),
                }
            )

        sub_ov = getattr(story, "slab_subpanel_overrides", None) or {}
        main_c, roof_c = 0, 0
        for ix, _lx in enumerate(info.grid.x_spans_m):
            for iy, _ly in enumerate(info.grid.y_spans_m):
                parent_kb = f"{ix}-{iy}"
                rects = subdivide_bay_by_beams(xs[ix], ys[iy], xs[ix + 1], ys[iy + 1], support_beams)
                is_split = len(rects) > 1
                parent_md = info.get_bay_mode(story, ix, iy)
                parent_h = int(info.get_bay_thickness_mm(story, ix, iy))
                parent_fn = _sanitize_ui_fn_key(str((story.bay_functions or {}).get(parent_kb, "phong_ngu") or "phong_ngu"))

                for sub_i, (rx0, ry0, rx1, ry1) in enumerate(rects, start=1):
                    kb = f"{parent_kb}_p{sub_i}" if is_split else parent_kb
                    ov = sub_ov.get(kb, {}) if (is_split and isinstance(sub_ov, dict)) else {}
                    lx = round(rx1 - rx0, 2)
                    ly = round(ry1 - ry0, 2)

                    md = str(ov.get("mode") if ov else parent_md) or parent_md
                    active = bool(ov.get("active", md != "Trống")) if ov else (md != "Trống")
                    if not active:
                        md = "Trống"

                    if md == "Sân thượng":
                        roof_c += 1
                        ptag = make_slab_panel_id(md, roof_c)
                    elif md not in ("Trống", "Cầu thang"):
                        main_c += 1
                        ptag = make_slab_panel_id(md, main_c)
                    else:
                        ptag = md

                    fn_k = _sanitize_ui_fn_key(str((ov.get("func_key") if ov else parent_fn) or "phong_ngu"))
                    el_s = _match_slab_el_pure(parent_kb, ptag, story_slab_els, is_cant=False) if not is_split else None
                    rec_h = int(el_s.rec_h_mm) if el_s is not None else recommend_slab_thickness_mm(lx, ly, is_cantilever=False)
                    if ov and "h_mm" in ov:
                        cur_h = int(ov["h_mm"])
                    elif el_s is not None and el_s.uid in draft:
                        cur_h = int(draft[el_s.uid][1])
                    else:
                        cur_h = parent_h

                    wm = classify_slab_working_mode(lx, ly, is_cantilever=False)
                    sw = evaluate_slab_thickness_warning(cur_h, rec_h, min(lx, ly), is_cantilever=False)
                    panels.append(
                        {
                            "id": kb,
                            "kind": "bay",
                            "bay_key": kb,
                            "parent_bay_key": parent_kb,
                            "is_subpanel": is_split,
                            "panel_tag": ptag,
                            "mode": md,
                            "active": active,
                            "func_key": fn_k,
                            "func_label": get_room_function_label(fn_k, default="phong_ngu"),
                            "x0_m": rx0, "y0_m": ry0, "x1_m": rx1, "y1_m": ry1,
                            "lx_m": lx, "ly_m": ly,
                            "area_m2": round(lx * ly, 2),
                            "cantilever_m": 0.0,
                            "h_mm": cur_h, "rec_h_mm": rec_h,
                            "work_code": wm["work_code"], "work_label": wm["work_label"],
                            "is_smaller_than_prelim": sw["is_smaller"] if active else False,
                            "size_warning": sw["message"] if (active and sw["is_smaller"]) else "",
                        }
                    )

        # Ô sàn vẽ thêm qua 4 điểm
        for idx_cs, raw_cs in enumerate(getattr(story, "custom_slabs", None) or []):
            ncs = normalize_custom_slab_dict(raw_cs, idx_cs, default_h_mm=int(getattr(info.preliminary, "slab_h_mm", 120) or 120))
            if ncs is not None and ncs["active"]:
                panels.append(ncs)

        # 4 phía Ban công (tùy chỉnh chiều dài + điểm đầu + chế độ Dầm console & Dầm môi)
        bc_defs = (
            ("BC-FRONT", "Ban công trước", float(story.front_cantilever_m), int(story.front_cantilever_h_mm), width_m),
            ("BC-REAR", "Ban công sau", float(story.rear_cantilever_m), int(story.rear_cantilever_h_mm), width_m),
            ("BC-LEFT", "Ban công trái", float(getattr(story, "left_cantilever_m", 0.0) or 0.0), int(getattr(story, "left_cantilever_h_mm", 120) or 120), length_m),
            ("BC-RIGHT", "Ban công phải", float(getattr(story, "right_cantilever_m", 0.0) or 0.0), int(getattr(story, "right_cantilever_h_mm", 120) or 120), length_m),
        )
        for bc_id, bc_tag, bc_v, bc_h_raw, host_l in bc_defs:
            active_bc = bc_v > 0.01
            eff_v = round(bc_v, 2) if active_bc else 0.0
            bcfg = get_balcony_config(story, bc_id, host_l)
            x0, y0, x1, y1 = _balcony_rect(bc_id, eff_v, bcfg["start_m"], bcfg["length_m"], width_m, length_m)
            lx_bc = round(abs(x1 - x0), 2) if active_bc else 0.0
            ly_bc = round(abs(y1 - y0), 2) if active_bc else 0.0
            el_c = _match_slab_el_pure(bc_id, bc_id, story_slab_els, is_cant=True) if active_bc else None
            rec_h = int(el_c.rec_h_mm) if el_c is not None else recommend_slab_thickness_mm(max(0.9, eff_v), max(bcfg["length_m"], 1.0), is_cantilever=True)
            cur_h = int(draft[el_c.uid][1]) if (el_c is not None and el_c.uid in draft) else int(bc_h_raw)
            fn_k = _sanitize_ui_fn_key(str((story.bay_functions or {}).get(bc_id, "ban_cong") or "ban_cong"), default="ban_cong")
            sw = evaluate_slab_thickness_warning(cur_h, rec_h, max(0.5, eff_v), is_cantilever=True)
            panels.append(
                {
                    "id": bc_id,
                    "kind": "balcony",
                    "bay_key": bc_id,
                    "parent_bay_key": bc_id,
                    "panel_tag": bc_tag,
                    "mode": "Ban công",
                    "active": active_bc,
                    "func_key": fn_k,
                    "func_label": get_room_function_label(fn_k, default="ban_cong"),
                    "x0_m": x0, "y0_m": y0, "x1_m": x1, "y1_m": y1,
                    "lx_m": lx_bc, "ly_m": ly_bc,
                    "area_m2": round(lx_bc * ly_bc, 2),
                    "cantilever_m": eff_v,
                    "bc_start_m": bcfg["start_m"],
                    "bc_length_m": bcfg["length_m"],
                    "bc_host_len_m": bcfg["host_len_m"],
                    "has_console_beams": bcfg["has_console_beams"],
                    "console_b_mm": bcfg["console_b_mm"],
                    "console_h_mm": bcfg["console_h_mm"],
                    "has_edge_beam": bcfg["has_edge_beam"],
                    "edge_b_mm": bcfg["edge_b_mm"],
                    "edge_h_mm": bcfg["edge_h_mm"],
                    "h_mm": cur_h, "rec_h_mm": rec_h,
                    "work_code": "cantilever", "work_label": "Bản Console",
                    "is_smaller_than_prelim": sw["is_smaller"] if active_bc else False,
                    "size_warning": sw["message"] if (active_bc and sw["is_smaller"]) else "",
                }
            )

        for idx_o, raw_op in enumerate(getattr(story, "slab_openings", None) or []):
            norm = _normalize_opening_dict(raw_op, xs, ys, idx_o)
            if norm is not None:
                openings.append(norm)

    return {
        "story_index": int(story_index),
        "story_label": str(slab_lvl_lbl),
        "is_ground": is_ground,
        "locked": bool(locked),
        "width_m": width_m,
        "length_m": length_m,
        "grid_x_m": xs,
        "grid_y_m": ys,
        "grid_x_labels": x_lbls,
        "grid_y_labels": y_lbls,
        "room_function_labels": list(SLAB_UI_ROOM_FUNCTION_LABELS),
        "default_slab_h_mm": int(getattr(info.preliminary, "slab_h_mm", 120) or 120),
        "panels": panels,
        "openings": openings,
        "support_beams": support_beams,
        "support_columns": [
            {"id": c["id"], "x0_m": c["x0_m"], "y0_m": c["y0_m"], "x1_m": c["x1_m"], "y1_m": c["y1_m"]}
            for c in active_cols
        ],
    }


def apply_story_slab_cad_commit(
    info: Any,
    story_index: int,
    cad_panels: List[Dict[str, Any]],
    cad_openings: List[Dict[str, Any]],
    story_slab_els: List[Any],
    draft: Dict[str, Tuple[int, int]],
    lock_after_commit: bool = True,
) -> Dict[str, Any]:
    """Lưu toàn bộ thay đổi Ô sàn (gồm ô con tách theo dầm, xóa ô, sàn 4 điểm), Ban công (+ tự sinh Dầm console & Dầm môi) & Lỗ mở về ProjectInfo."""
    xs = [round(float(v), 4) for v in info.grid.x_coords_m]
    ys = [round(float(v), 4) for v in info.grid.y_coords_m]
    width_m = round(float(info.grid.total_width_m), 3)
    length_m = round(float(info.grid.total_length_m), 3)
    is_ground = (int(story_index) == -1)

    if not isinstance(getattr(info, "slab_draw_confirmed", None), dict):
        info.slab_draw_confirmed = {}

    if is_ground:
        gcfg = _get_or_init_ground_slab_pure(info)
        new_sub_ov: Dict[str, Dict[str, Any]] = {}
        new_customs: List[Dict[str, Any]] = []
        parent_active_seen: Dict[str, bool] = {}

        for p in cad_panels or []:
            if not isinstance(p, dict):
                continue
            kind = str(p.get("kind", "bay") or "bay")
            if kind == "custom_slab":
                if bool(p.get("active", True)):
                    ncs = normalize_custom_slab_dict(p, len(new_customs), default_h_mm=int(gcfg.get("default_h_mm", 100) or 100))
                    if ncs is not None:
                        new_customs.append(ncs)
                continue
            if kind != "bay":
                continue
            kb = str(p.get("bay_key") or p.get("id") or "")
            pkb = str(p.get("parent_bay_key") or kb.split("_p")[0])
            if pkb not in gcfg["bay_modes"]:
                continue
            active = bool(p.get("active", True))
            md = "Trống" if not active else str(p.get("mode") or "Sàn chính")
            if md not in _GROUND_MODES:
                md = "Sàn chính"
            nh = max(60, min(300, int(p.get("h_mm", 100) or 100)))
            fn_raw = p.get("func_label") or p.get("func_key") or ("thong_tang" if not active else "phong_khach")
            fn_k = _sanitize_ui_fn_key(resolve_room_function_key(str(fn_raw), default="phong_khach"), default="phong_khach")

            if "_p" in kb:
                new_sub_ov[kb] = {"active": active, "mode": md, "h_mm": nh, "func_key": fn_k}
                parent_active_seen[pkb] = parent_active_seen.get(pkb, False) or active
                if active:
                    gcfg["bay_modes"][pkb] = md
                    gcfg["bay_thickness_mm"][pkb] = nh
                    gcfg["bay_functions"][pkb] = fn_k
            else:
                gcfg["bay_modes"][pkb] = md
                gcfg["bay_thickness_mm"][pkb] = nh
                gcfg["bay_functions"][pkb] = fn_k

        for pkb, any_act in parent_active_seen.items():
            if not any_act:
                gcfg["bay_modes"][pkb] = "Trống"

        gcfg["subpanel_overrides"] = new_sub_ov
        gcfg["custom_slabs"] = new_customs
        info.slab_draw_confirmed["-1"] = True
        info.set_slab_cad_locked(-1, bool(lock_after_commit))
        verify_g = build_story_slab_cad_payload(info, -1, "Sàn Tầng 1", [], draft, locked=lock_after_commit)
        act_p = [p for p in verify_g["panels"] if p["active"]]
        return {"active_panels": len(act_p), "opening_count": 0, "small_count": sum(1 for p in act_p if p["is_smaller_than_prelim"]), "balcony_beams_count": 0}

    stories = getattr(info, "stories", None) or []
    s_idx = max(0, min(int(story_index), len(stories) - 1))
    story = stories[s_idx]
    if not isinstance(getattr(story, "bay_thickness_mm", None), dict):
        story.bay_thickness_mm = {}
    if not isinstance(getattr(story, "balcony_configs", None), dict):
        story.balcony_configs = {}

    new_sub_ov: Dict[str, Dict[str, Any]] = {}
    new_customs: List[Dict[str, Any]] = []
    parent_active_seen: Dict[str, bool] = {}

    for p in cad_panels or []:
        if not isinstance(p, dict):
            continue
        kind = str(p.get("kind", "bay") or "bay")
        kb = str(p.get("bay_key") or p.get("id") or "")
        active = bool(p.get("active", True))
        nh = max(80, min(300, int(p.get("h_mm", info.preliminary.slab_h_mm) or info.preliminary.slab_h_mm)))
        fn_raw = str(p.get("func_label") or p.get("func_key") or ("thong_tang" if not active else "phong_ngu"))
        fn_k = _sanitize_ui_fn_key(resolve_room_function_key(fn_raw, default="phong_ngu"))

        if kind == "custom_slab":
            if active:
                ncs = normalize_custom_slab_dict(p, len(new_customs), default_h_mm=int(info.preliminary.slab_h_mm))
                if ncs is not None:
                    new_customs.append(ncs)
            continue

        if kind == "balcony" or kb in ("BC-FRONT", "BC-REAR", "BC-LEFT", "BC-RIGHT"):
            v_bc = round(max(0.0, min(2.5, float(p.get("cantilever_m", 0.0) or 0.0))), 2) if active else 0.0
            if active and v_bc <= 0.05:
                v_bc = 1.0
            host_l = width_m if kb in ("BC-FRONT", "BC-REAR") else length_m
            b_start = round(max(0.0, min(host_l - 0.3, float(p.get("bc_start_m", 0.0) or 0.0))), 2)
            raw_blen = float(p.get("bc_length_m", host_l) or host_l)
            b_len = round(max(0.4, min(host_l - b_start, raw_blen)), 2)

            if kb == "BC-FRONT":
                story.front_cantilever_m, story.front_cantilever_h_mm = v_bc, nh
            elif kb == "BC-REAR":
                story.rear_cantilever_m, story.rear_cantilever_h_mm = v_bc, nh
            elif kb == "BC-LEFT":
                story.left_cantilever_m, story.left_cantilever_h_mm = v_bc, nh
            elif kb == "BC-RIGHT":
                story.right_cantilever_m, story.right_cantilever_h_mm = v_bc, nh

            story.balcony_configs[kb] = {
                "start_m": b_start,
                "length_m": b_len,
                "has_console_beams": bool(p.get("has_console_beams", True)),
                "console_b_mm": max(150, min(400, int(p.get("console_b_mm", 200) or 200))),
                "console_h_mm": max(200, min(600, int(p.get("console_h_mm", 350) or 350))),
                "has_edge_beam": bool(p.get("has_edge_beam", True)),
                "edge_b_mm": max(120, min(350, int(p.get("edge_b_mm", 150) or 150))),
                "edge_h_mm": max(200, min(500, int(p.get("edge_h_mm", 250) or 250))),
            }
            sync_bay_function_to_load_config(story, kb, fn_k if active else "ban_cong", overwrite_custom=True)
            el_c = _match_slab_el_pure(kb, kb, story_slab_els, is_cant=True)
            if el_c is not None:
                draft[el_c.uid] = (0, nh)
        else:
            pkb = str(p.get("parent_bay_key") or kb.split("_p")[0])
            md = "Trống" if not active else str(p.get("mode") or ("Sân thượng" if story.is_roof else "Sàn chính"))
            if active and md not in ("Sàn chính", "Sân thượng", "Cầu thang"):
                md = "Sân thượng" if story.is_roof else "Sàn chính"

            if "_p" in kb:
                new_sub_ov[kb] = {"active": active, "mode": md, "h_mm": nh, "func_key": "thong_tang" if not active else fn_k}
                parent_active_seen[pkb] = parent_active_seen.get(pkb, False) or active
                if active:
                    story.bay_modes[pkb] = md
                    story.bay_thickness_mm[pkb] = nh
                    sync_bay_function_to_load_config(story, pkb, fn_k, overwrite_custom=True)
            else:
                if not active:
                    story.bay_modes[pkb] = "Trống"
                    sync_bay_function_to_load_config(story, pkb, "thong_tang", overwrite_custom=True)
                else:
                    story.bay_modes[pkb] = md
                    story.bay_thickness_mm[pkb] = nh
                    sync_bay_function_to_load_config(story, pkb, fn_k, overwrite_custom=True)
                    el_b = _match_slab_el_pure(pkb, str(p.get("panel_tag") or ""), story_slab_els, is_cant=False)
                    if el_b is not None:
                        draft[el_b.uid] = (0, nh)

    for pkb, any_act in parent_active_seen.items():
        if not any_act:
            story.bay_modes[pkb] = "Trống"
            sync_bay_function_to_load_config(story, pkb, "thong_tang", overwrite_custom=True)

    story.slab_subpanel_overrides = new_sub_ov
    story.custom_slabs = new_customs

    # Đồng bộ tự động Dầm console & Dầm môi ban công ngược về Tab Dầm & Tab Sơ bộ toàn nhà
    n_bc_beams = sync_balcony_beams_to_story(info, story, s_idx)

    new_ops: List[Dict[str, Any]] = []
    for idx_o, raw_op in enumerate(cad_openings or []):
        norm = _normalize_opening_dict(raw_op, xs, ys, idx_o)
        if norm is not None:
            new_ops.append(
                {
                    "id": norm["id"],
                    "name": norm["name"],
                    "label": norm["name"],
                    "bay_key": norm["bay_key"],
                    "x0_m": norm["x0_m"],
                    "y0_m": norm["y0_m"],
                    "x1_m": norm["x1_m"],
                    "y1_m": norm["y1_m"],
                    "width_m": norm["width_m"],
                    "length_m": norm["length_m"],
                }
            )
    story.slab_openings = new_ops
    info.slab_draw_confirmed[str(s_idx)] = True
    info.set_slab_cad_locked(s_idx, bool(lock_after_commit))

    verify = build_story_slab_cad_payload(info, s_idx, story.name, story_slab_els, draft, locked=lock_after_commit)
    act_p = [p for p in verify["panels"] if p["active"]]
    return {
        "active_panels": len(act_p),
        "opening_count": len(new_ops),
        "small_count": sum(1 for p in act_p if p["is_smaller_than_prelim"]),
        "balcony_beams_count": n_bc_beams,
    }


def _opening_overlap_area(p: Dict[str, Any], op: Dict[str, Any]) -> float:
    ox0 = max(float(p["x0_m"]), float(op["x0_m"]))
    ox1 = min(float(p["x1_m"]), float(op["x1_m"]))
    oy0 = max(float(p["y0_m"]), float(op["y0_m"]))
    oy1 = min(float(p["y1_m"]), float(op["y1_m"]))
    if ox1 <= ox0 or oy1 <= oy0:
        return 0.0
    return round((ox1 - ox0) * (oy1 - oy0), 2)


def build_confirmed_story_slab_rows(
    info: Any,
    story_index: int,
    slab_lvl_lbl: str,
    story_slab_els: List[Any],
    draft: Dict[str, Tuple[int, int]],
) -> List[Dict[str, Any]]:
    """Tổng hợp 100% Ô sàn (đã tách theo dầm), Sàn vẽ thêm 4 điểm & Ban công thực tế có trong bản vẽ đã chốt."""
    payload = build_story_slab_cad_payload(info, story_index, slab_lvl_lbl, story_slab_els, draft, locked=True)
    ops = payload["openings"] or []

    rows: List[Dict[str, Any]] = []
    for p in payload["panels"]:
        if not p["active"]:
            continue
        op_a = round(sum(_opening_overlap_area(p, op) for op in ops), 2)
        net_a = round(max(0.0, float(p["area_m2"]) - op_a), 2)
        status = "⚠️ < Sơ bộ" if p["is_smaller_than_prelim"] else "✅ Đạt SB"
        if op_a > 0.0:
            status = f"{status} • Có lỗ mở (-{op_a:.2f}m²)"
        if p["kind"] == "balcony":
            bm_tags = []
            if p.get("has_console_beams"):
                bm_tags.append(f"Dầm console {p.get('console_b_mm', 200)}×{p.get('console_h_mm', 350)}")
            if p.get("has_edge_beam"):
                bm_tags.append(f"Dầm môi {p.get('edge_b_mm', 150)}×{p.get('edge_h_mm', 250)}")
            if bm_tags:
                status = f"{status} • {' + '.join(bm_tags)}"
        rows.append(
            {
                "Tầng / Sàn": slab_lvl_lbl,
                "Mã ô": p["bay_key"],
                "Ký hiệu": p["panel_tag"],
                "Loại ô": ("Sàn vẽ thêm (4 điểm)" if p["kind"] == "custom_slab" else p["mode"]),
                "Công năng phòng": p["func_label"],
                "Làm việc": p["work_label"],
                "Kích thước (m)": f"{p['lx_m']:.2f}×{p['ly_m']:.2f}",
                "S thực (m²)": net_a,
                "Đề xuất h (mm)": int(p["rec_h_mm"]),
                "Bề dày chốt (mm)": int(p["h_mm"]),
                "Đánh giá": status,
            }
        )
    return rows
