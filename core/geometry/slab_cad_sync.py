"""Lõi dữ liệu & đồng bộ 2 chiều cho Khung CAD Sàn Tương tác (Đợt 92A).

Thuần Python (0 import streamlit, 0 import ui).
- Quản lý thống nhất cả Sàn Tầng 1 (`story_index == -1`, lưu tại `ground_floor_slab`) lẫn
  Sàn Tầng 2 → Tầng Mái (`story_index == 0..N-1`, lưu trên `story.bay_modes`, `bay_functions`,
  `bay_thickness_mm`, 4 phía ban công `BC-FRONT/REAR/LEFT/RIGHT` và lỗ mở `slab_openings`).
- Tự động phân loại làm việc bản sàn (2 phương / 1 phương / Console), đánh giá cảnh báo
  bề dày `< Sơ bộ` theo TCVN 5574:2018 & cảnh báo thép gia cường mép lỗ mở 2Ø12–2Ø14.
- Đồng bộ 2 chiều Công năng phòng sang Hoạt tải Bước 2 và Phân hệ Thiết kế MEP.
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Tuple

from core.geometry.column_cad_sync import _get_story_active_bboxes
from core.geometry.layout_resolver import resolve_beam_placement
from core.room_function_catalog import (
    ROOM_FUNCTION_CATALOG,
    ROOM_FUNCTION_LABELS,
    ensure_story_bay_functions,
    get_room_function_label,
    infer_default_bay_function,
    resolve_room_function_key,
    sync_bay_function_to_load_config,
)
from models.project_submodels import make_slab_panel_id

_GROUND_SYSTEM_DEFAULT = "Sàn BTCT chịu lực (truyền tải lên đà kiềng/móng)"
_GROUND_MODES = ("Sàn chính", "Trống", "Cầu thang")
_UPPER_MODES = ("Sàn chính", "Sân thượng", "Cầu thang", "Trống")


def _round_up_10(val_mm: float) -> int:
    return int(math.ceil(max(80.0, float(val_mm)) / 10.0) * 10)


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
            if fk not in ROOM_FUNCTION_CATALOG:
                fk = infer_default_bay_function(-1, len(info.stories), ix, iy, nx, ny, bay_mode=md, stair_bay=st_bay)
            new_f[kb] = fk
    cfg["bay_modes"] = new_m
    cfg["bay_thickness_mm"] = new_h
    cfg["bay_functions"] = new_f
    cfg["default_h_mm"] = def_h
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


def build_story_slab_cad_payload(
    info: Any,
    story_index: int,
    slab_lvl_lbl: str,
    story_slab_els: List[Any],
    draft: Dict[str, Tuple[int, int]],
    locked: bool = False,
) -> Dict[str, Any]:
    """Đóng gói toàn bộ Ô sàn, Ban công 4 phía, Lỗ mở giếng trời & nền Cột/Dầm cho Khung CAD Sàn."""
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
        m_c = 0
        for ix, lx in enumerate(info.grid.x_spans_m):
            for iy, ly in enumerate(info.grid.y_spans_m):
                kb = f"{ix}-{iy}"
                md = str(gcfg["bay_modes"].get(kb, "Sàn chính") or "Sàn chính")
                active = (md != "Trống")
                if active:
                    m_c += 1
                    ptag = make_slab_panel_id(md, m_c)
                else:
                    ptag = "Trống"
                fn_k = str(gcfg["bay_functions"].get(kb, "phong_khach") or "phong_khach")
                cur_h = int(gcfg["bay_thickness_mm"].get(kb, 100) or 100)
                rec_h = recommend_slab_thickness_mm(lx, ly, is_cantilever=False, is_ground=True, has_basement=has_bm)
                wm = classify_slab_working_mode(lx, ly, is_cantilever=False)
                sw = evaluate_slab_thickness_warning(cur_h, rec_h, min(lx, ly), is_cantilever=False, is_ground_non_struct=is_non_struct)
                panels.append(
                    {
                        "id": kb,
                        "kind": "bay",
                        "bay_key": kb,
                        "panel_tag": ptag,
                        "mode": md,
                        "active": active,
                        "func_key": fn_k,
                        "func_label": get_room_function_label(fn_k, default="phong_khach"),
                        "x0_m": xs[ix], "y0_m": ys[iy], "x1_m": xs[ix + 1], "y1_m": ys[iy + 1],
                        "lx_m": round(float(lx), 2), "ly_m": round(float(ly), 2),
                        "area_m2": round(float(lx) * float(ly), 2),
                        "cantilever_m": 0.0,
                        "h_mm": cur_h, "rec_h_mm": rec_h,
                        "work_code": wm["work_code"], "work_label": wm["work_label"],
                        "is_smaller_than_prelim": sw["is_smaller"] if active else False,
                        "size_warning": sw["message"] if (active and sw["is_smaller"]) else "",
                    }
                )
        active_cols = _get_story_active_bboxes(info, 0)
    else:
        stories = getattr(info, "stories", None) or []
        s_idx = max(0, min(int(story_index), len(stories) - 1))
        story = stories[s_idx]
        main_c, roof_c = 0, 0
        for ix, lx in enumerate(info.grid.x_spans_m):
            for iy, ly in enumerate(info.grid.y_spans_m):
                kb = f"{ix}-{iy}"
                md = info.get_bay_mode(story, ix, iy)
                active = (md != "Trống")
                if md == "Sân thượng":
                    roof_c += 1
                    ptag = make_slab_panel_id(md, roof_c)
                elif md not in ("Trống", "Cầu thang"):
                    main_c += 1
                    ptag = make_slab_panel_id(md, main_c)
                else:
                    ptag = md
                fn_k = str((story.bay_functions or {}).get(kb, "phong_ngu") or "phong_ngu")
                el_s = _match_slab_el_pure(kb, ptag, story_slab_els, is_cant=False)
                rec_h = int(el_s.rec_h_mm) if el_s is not None else recommend_slab_thickness_mm(lx, ly, is_cantilever=False)
                if el_s is not None and el_s.uid in draft:
                    cur_h = int(draft[el_s.uid][1])
                else:
                    cur_h = int(info.get_bay_thickness_mm(story, ix, iy))
                wm = classify_slab_working_mode(lx, ly, is_cantilever=False)
                sw = evaluate_slab_thickness_warning(cur_h, rec_h, min(lx, ly), is_cantilever=False)
                panels.append(
                    {
                        "id": kb,
                        "kind": "bay",
                        "bay_key": kb,
                        "panel_tag": ptag,
                        "mode": md,
                        "active": active,
                        "func_key": fn_k,
                        "func_label": get_room_function_label(fn_k, default="phong_ngu"),
                        "x0_m": xs[ix], "y0_m": ys[iy], "x1_m": xs[ix + 1], "y1_m": ys[iy + 1],
                        "lx_m": round(float(lx), 2), "ly_m": round(float(ly), 2),
                        "area_m2": round(float(lx) * float(ly), 2),
                        "cantilever_m": 0.0,
                        "h_mm": cur_h, "rec_h_mm": rec_h,
                        "work_code": wm["work_code"], "work_label": wm["work_label"],
                        "is_smaller_than_prelim": sw["is_smaller"] if active else False,
                        "size_warning": sw["message"] if (active and sw["is_smaller"]) else "",
                    }
                )

        # 4 phía Ban công (BC-FRONT / BC-REAR / BC-LEFT / BC-RIGHT)
        bc_defs = (
            ("BC-FRONT", "Ban công trước", float(story.front_cantilever_m), int(story.front_cantilever_h_mm), 0.0, -float(story.front_cantilever_m), width_m, 0.0),
            ("BC-REAR", "Ban công sau", float(story.rear_cantilever_m), int(story.rear_cantilever_h_mm), 0.0, length_m, width_m, length_m + float(story.rear_cantilever_m)),
            ("BC-LEFT", "Ban công trái", float(getattr(story, "left_cantilever_m", 0.0) or 0.0), int(getattr(story, "left_cantilever_h_mm", 120) or 120), -float(getattr(story, "left_cantilever_m", 0.0) or 0.0), 0.0, 0.0, length_m),
            ("BC-RIGHT", "Ban công phải", float(getattr(story, "right_cantilever_m", 0.0) or 0.0), int(getattr(story, "right_cantilever_h_mm", 120) or 120), width_m, 0.0, width_m + float(getattr(story, "right_cantilever_m", 0.0) or 0.0), length_m),
        )
        for bc_id, bc_tag, bc_v, bc_h_raw, x0, y0, x1, y1 in bc_defs:
            active_bc = bc_v > 0.01
            eff_v = round(bc_v, 2) if active_bc else 0.0
            lx_bc = round(abs(x1 - x0), 2) if active_bc else 0.0
            ly_bc = round(abs(y1 - y0), 2) if active_bc else 0.0
            el_c = _match_slab_el_pure(bc_id, bc_id, story_slab_els, is_cant=True) if active_bc else None
            rec_h = int(el_c.rec_h_mm) if el_c is not None else recommend_slab_thickness_mm(max(0.9, eff_v), max(width_m, length_m), is_cantilever=True)
            cur_h = int(draft[el_c.uid][1]) if (el_c is not None and el_c.uid in draft) else int(bc_h_raw)
            fn_k = str((story.bay_functions or {}).get(bc_id, "ban_cong") or "ban_cong")
            sw = evaluate_slab_thickness_warning(cur_h, rec_h, max(0.5, eff_v), is_cantilever=True)
            panels.append(
                {
                    "id": bc_id,
                    "kind": "balcony",
                    "bay_key": bc_id,
                    "panel_tag": bc_tag,
                    "mode": "Ban công",
                    "active": active_bc,
                    "func_key": fn_k,
                    "func_label": get_room_function_label(fn_k, default="ban_cong"),
                    "x0_m": round(x0, 3), "y0_m": round(y0, 3), "x1_m": round(x1, 3), "y1_m": round(y1, 3),
                    "lx_m": lx_bc, "ly_m": ly_bc,
                    "area_m2": round(lx_bc * ly_bc, 2),
                    "cantilever_m": eff_v,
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
                    "label": str(bm.label),
                    "x1_m": pl_b["x1_m"], "y1_m": pl_b["y1_m"],
                    "x2_m": pl_b["x2_m"], "y2_m": pl_b["y2_m"],
                    "b_mm": int(bm.b_mm),
                }
            )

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
        "room_function_labels": list(ROOM_FUNCTION_LABELS),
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
    """Lưu toàn bộ thay đổi Ô sàn, Ban công, Công năng, Bề dày h & Lỗ mở từ Khung CAD về ProjectInfo."""
    xs = [round(float(v), 4) for v in info.grid.x_coords_m]
    ys = [round(float(v), 4) for v in info.grid.y_coords_m]
    is_ground = (int(story_index) == -1)

    if not isinstance(getattr(info, "slab_draw_confirmed", None), dict):
        info.slab_draw_confirmed = {}

    if is_ground:
        gcfg = _get_or_init_ground_slab_pure(info)
        for p in cad_panels or []:
            if not isinstance(p, dict) or str(p.get("kind", "bay")) != "bay":
                continue
            kb = str(p.get("bay_key") or p.get("id") or "")
            if kb not in gcfg["bay_modes"]:
                continue
            active = bool(p.get("active", True))
            md = "Trống" if not active else str(p.get("mode") or "Sàn chính")
            if md not in _GROUND_MODES:
                md = "Sàn chính"
            gcfg["bay_modes"][kb] = md
            gcfg["bay_thickness_mm"][kb] = max(60, min(300, int(p.get("h_mm", 100) or 100)))
            fn_raw = p.get("func_label") or p.get("func_key") or ("thong_tang" if not active else "phong_khach")
            gcfg["bay_functions"][kb] = resolve_room_function_key(str(fn_raw), default="phong_khach")
        info.slab_draw_confirmed["-1"] = True
        info.set_slab_cad_locked(-1, bool(lock_after_commit))
        act_bays = sum(1 for v in gcfg["bay_modes"].values() if v != "Trống")
        return {"active_panels": act_bays, "opening_count": 0, "small_count": 0}

    stories = getattr(info, "stories", None) or []
    s_idx = max(0, min(int(story_index), len(stories) - 1))
    story = stories[s_idx]
    if not isinstance(getattr(story, "bay_thickness_mm", None), dict):
        story.bay_thickness_mm = {}

    for p in cad_panels or []:
        if not isinstance(p, dict):
            continue
        kind = str(p.get("kind", "bay") or "bay")
        kb = str(p.get("bay_key") or p.get("id") or "")
        active = bool(p.get("active", True))
        nh = max(80, min(300, int(p.get("h_mm", info.preliminary.slab_h_mm) or info.preliminary.slab_h_mm)))
        fn_raw = str(p.get("func_label") or p.get("func_key") or ("thong_tang" if not active else "phong_ngu"))

        if kind == "balcony" or kb in ("BC-FRONT", "BC-REAR", "BC-LEFT", "BC-RIGHT"):
            v_bc = round(max(0.0, min(2.5, float(p.get("cantilever_m", 0.0) or 0.0))), 2) if active else 0.0
            if active and v_bc <= 0.05:
                v_bc = 1.0
            if kb == "BC-FRONT":
                story.front_cantilever_m, story.front_cantilever_h_mm = v_bc, nh
            elif kb == "BC-REAR":
                story.rear_cantilever_m, story.rear_cantilever_h_mm = v_bc, nh
            elif kb == "BC-LEFT":
                story.left_cantilever_m, story.left_cantilever_h_mm = v_bc, nh
            elif kb == "BC-RIGHT":
                story.right_cantilever_m, story.right_cantilever_h_mm = v_bc, nh
            sync_bay_function_to_load_config(story, kb, fn_raw if active else "ban_cong", overwrite_custom=True)
            el_c = _match_slab_el_pure(kb, kb, story_slab_els, is_cant=True)
            if el_c is not None:
                draft[el_c.uid] = (0, nh)
        else:
            if not active:
                story.bay_modes[kb] = "Trống"
                sync_bay_function_to_load_config(story, kb, "thong_tang", overwrite_custom=True)
            else:
                md = str(p.get("mode") or ("Sân thượng" if story.is_roof else "Sàn chính"))
                if md not in ("Sàn chính", "Sân thượng", "Cầu thang"):
                    md = "Sân thượng" if story.is_roof else "Sàn chính"
                story.bay_modes[kb] = md
                story.bay_thickness_mm[kb] = nh
                sync_bay_function_to_load_config(story, kb, fn_raw, overwrite_custom=True)
                el_b = _match_slab_el_pure(kb, str(p.get("panel_tag") or ""), story_slab_els, is_cant=False)
                if el_b is not None:
                    draft[el_b.uid] = (0, nh)

    # Lưu lỗ mở sàn đầy đủ cả bay_key + width_m/length_m lẫn x0_m..y1_m (tương thích 100% BOQ/DXF/Word)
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
    }


def build_confirmed_story_slab_rows(
    info: Any,
    story_index: int,
    slab_lvl_lbl: str,
    story_slab_els: List[Any],
    draft: Dict[str, Tuple[int, int]],
) -> List[Dict[str, Any]]:
    """Tổng hợp 100% Ô sàn & Ban công thực tế có trong bản vẽ đã chốt của 1 tầng (dưới CAD & đồng bộ Tab Sơ bộ toàn nhà)."""
    payload = build_story_slab_cad_payload(info, story_index, slab_lvl_lbl, story_slab_els, draft, locked=True)
    ops_by_bay: Dict[str, float] = {}
    for op in payload["openings"]:
        bk = str(op.get("bay_key") or "")
        ops_by_bay[bk] = round(ops_by_bay.get(bk, 0.0) + float(op["width_m"]) * float(op["length_m"]), 2)

    rows: List[Dict[str, Any]] = []
    for p in payload["panels"]:
        if not p["active"]:
            continue
        op_a = ops_by_bay.get(p["bay_key"], 0.0)
        net_a = round(max(0.0, float(p["area_m2"]) - op_a), 2)
        status = "⚠️ < Sơ bộ" if p["is_smaller_than_prelim"] else "✅ Đạt SB"
        if op_a > 0.0:
            status = f"{status} • Có lỗ mở (-{op_a:.2f}m²)"
        rows.append(
            {
                "Tầng / Sàn": slab_lvl_lbl,
                "Mã ô": p["bay_key"],
                "Ký hiệu": p["panel_tag"],
                "Loại ô": p["mode"],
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
