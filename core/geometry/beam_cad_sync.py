"""Lõi dữ liệu & đồng bộ 2 chiều cho Khung CAD Dầm Tương tác (Đợt 91A).

Thuần Python (0 import streamlit, 0 import ui).
- Quản lý thống nhất Dầm chính (BX), Dầm dọc (BY), Dầm phụ (DP) & Dầm vẽ thêm trên `story.beams`.
- Lấy hệ Cột đang bật của đúng tầng (`_get_story_active_bboxes`) làm nền bắt điểm & kiểm tra liên kết gối tựa.
- Đánh giá tức thì cảnh báo tiết diện nhỏ hơn Sơ bộ TCVN (`< Sơ bộ`) & cảnh báo dầm không có gối tựa.
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Tuple

from core.geometry.column_cad_sync import _get_story_active_bboxes
from core.geometry.layout_resolver import (
    BEAM_POS_INNER,
    BEAM_POS_OPTIONS,
    infer_default_beam_position_role,
    resolve_beam_placement,
)
from models.project_submodels import BEAM_END_RELEASES, BEAM_TYPES, STAIR_BEAM_ROLES, StoryBeam

_VALID_BEAM_TYPES = tuple(BEAM_TYPES)
_VALID_END_RELEASES = tuple(BEAM_END_RELEASES)
_VALID_STAIR_BEAM_ROLES = tuple(STAIR_BEAM_ROLES)


def normalize_stair_beam_role(val: Any) -> str:
    """Chuẩn hóa vai trò dầm cầu thang: '' (thường) | 'DT' (chiếu tới) | 'CT' (chân thang)."""
    s = str(val or "").strip().upper()
    return s if s in ("DT", "CT") else ""
_RELEASE_SHORT_TAG = {
    "semi_fixed": "",
    "pin_pin": "Khớp 2 đầu",
    "fixed_fixed": "Ngàm 2 đầu",
    "cantilever": "Console",
}


def _round_up_50(val_mm: float) -> int:
    return int(math.ceil(max(200.0, float(val_mm)) / 50.0) * 50)


def recommend_beam_section_mm(
    info: Any,
    length_m: float,
    is_secondary: bool = False,
    beam_type: str = "",
) -> Tuple[int, int]:
    """Đề xuất nhanh tiết diện sơ bộ (b_mm, h_mm) theo nhịp L, loại kết cấu dầm và TCVN 5574:2018."""
    pre = getattr(info, "preliminary", None)
    def_main_b = int(getattr(pre, "main_beam_b_mm", 200) or 200)
    def_sec_b = int(getattr(pre, "sec_beam_b_mm", 200) or 200)
    def_b = def_sec_b if is_secondary else def_main_b
    def_h = int(getattr(pre, "sec_beam_h_mm" if is_secondary else "main_beam_h_mm", 350 if is_secondary else 400) or 350)
    span_mm = max(600.0, float(length_m) * 1000.0)
    bt = str(beam_type or "").strip()

    if bt == "Dầm console":
        h_by_span = _round_up_50(span_mm / 7.0)
        rec_h = max(250, min(700, h_by_span))
        rec_b = max(180, def_sec_b)
        return int(rec_b), int(rec_h)
    if bt == "Dầm chuyển (đỡ cột)":
        h_by_span = _round_up_50(max(1200.0, span_mm) / 8.0)
        rec_h = max(450, min(1000, h_by_span))
        rec_b = max(250, def_main_b)
        return int(rec_b), int(rec_h)
    if bt == "Dầm môi":
        h_by_span = _round_up_50(max(1000.0, span_mm) / 15.0)
        rec_h = max(200, min(500, h_by_span))
        return 150, int(rec_h)

    span_std = max(1000.0, span_mm)
    h_by_span = _round_up_50(span_std / (14.0 if is_secondary else 12.0))
    rec_h = max(250 if is_secondary else 300, min(800, max(def_h if not is_secondary else 250, h_by_span)))
    rec_b = max(150 if is_secondary else 200, def_b)
    if rec_h >= 550 and rec_b < 220:
        rec_b = 220
    return int(rec_b), int(rec_h)


def evaluate_beam_size_warning(
    b_mm: int,
    h_mm: int,
    rec_b_mm: int,
    rec_h_mm: int,
    length_m: float = 0.0,
    is_secondary: bool = False,
    beam_type: str = "",
) -> Dict[str, Any]:
    """Đánh giá cảnh báo khi kích thước dầm chọn nhỏ hơn sơ bộ khuyến nghị TCVN."""
    bt = str(beam_type or "").strip()
    bi, hi = max(100, int(b_mm)), max(150, int(h_mm))
    rb, rh = max(120, int(rec_b_mm)), max(200, int(rec_h_mm))
    a_cur, a_rec = bi * hi, rb * rh
    if bt == "Dầm chuyển (đỡ cột)":
        min_b_req, ratio_lim = 220, 10.0
    elif bt == "Dầm console":
        min_b_req, ratio_lim = 150, 8.0
    elif bt == "Dầm môi":
        min_b_req, ratio_lim = 120, 18.0
    else:
        min_b_req = 150 if is_secondary else 180
        ratio_lim = 18.0 if is_secondary else 16.0
    too_narrow = bi < min_b_req
    too_shallow = hi < rh
    smaller_area = a_cur < a_rec
    span_ratio_warn = bool(length_m > 0.5 and hi < (length_m * 1000.0) / ratio_lim)
    is_warn = bool(too_narrow or too_shallow or smaller_area or span_ratio_warn)

    if not is_warn:
        return {
            "is_smaller": False,
            "badge": "✅ Đạt SB",
            "message": f"Đạt sơ bộ ({bi}×{hi} ≥ {rb}×{rh} mm)",
            "pct_diff": round(((a_cur - a_rec) / max(1, a_rec)) * 100.0, 1),
        }

    pct = round(((a_rec - a_cur) / max(1, a_rec)) * 100.0, 1)
    if too_narrow:
        msg = f"⚠️ Bề rộng b={bi}mm < {min_b_req}mm & nhỏ hơn sơ bộ {rb}×{rh} mm"
    elif too_shallow and smaller_area:
        msg = f"⚠️ {bi}×{hi} nhỏ hơn sơ bộ {rb}×{rh} mm (giảm {pct:.0f}% tiết diện, h thiếu {rh - hi}mm)"
    elif too_shallow:
        msg = f"⚠️ Chiều cao h={hi}mm nhỏ hơn sơ bộ h={rh}mm (nguy cơ võng vượt L/250)"
    elif smaller_area:
        msg = f"⚠️ {bi}×{hi} có diện tích nhỏ hơn sơ bộ {rb}×{rh} mm (giảm {pct:.0f}%)"
    else:
        msg = f"⚠️ h={hi}mm nhỏ hơn tỷ lệ nhịp L/{int(ratio_lim)} (L={length_m:.2f}m)"

    return {
        "is_smaller": True,
        "badge": "⚠️ < Sơ bộ",
        "message": msg,
        "pct_diff": -max(0.0, pct),
    }


def _pt_hits_column(px: float, py: float, col_bb: Dict[str, Any], tol_m: float = 0.22) -> bool:
    return (
        col_bb["x0_m"] - tol_m <= px <= col_bb["x1_m"] + tol_m
        and col_bb["y0_m"] - tol_m <= py <= col_bb["y1_m"] + tol_m
    )


def _pt_dist_to_segment(px: float, py: float, x1: float, y1: float, x2: float, y2: float) -> float:
    dx, dy = x2 - x1, y2 - y1
    l2 = dx * dx + dy * dy
    if l2 <= 1e-9:
        return math.hypot(px - x1, py - y1)
    t = max(0.0, min(1.0, ((px - x1) * dx + (py - y1) * dy) / l2))
    return math.hypot(px - (x1 + t * dx), py - (y1 + t * dy))


def classify_beam_support(
    beam_id: str,
    x1_m: float,
    y1_m: float,
    x2_m: float,
    y2_m: float,
    active_col_bboxes: List[Dict[str, Any]],
    other_active_beams: List[Dict[str, Any]],
    tol_m: float = 0.22,
) -> Dict[str, Any]:
    """Phân loại điều kiện gối tựa 2 đầu dầm: Cột–Cột, Cột–Dầm, Dầm–Dầm, Console hoặc Không gối tựa."""
    def _endpoint_support(px: float, py: float) -> Tuple[str, str]:
        for c in active_col_bboxes:
            if _pt_hits_column(px, py, c, tol_m=tol_m):
                return "col", str(c.get("id", "C"))
        for ob in other_active_beams:
            if ob["beam_id"] == beam_id:
                continue
            d = _pt_dist_to_segment(px, py, ob["x1_m"], ob["y1_m"], ob["x2_m"], ob["y2_m"])
            if d <= tol_m:
                return "beam", str(ob.get("label", ob["beam_id"]))
        return "free", ""

    s1_kind, s1_id = _endpoint_support(x1_m, y1_m)
    s2_kind, s2_id = _endpoint_support(x2_m, y2_m)

    if s1_kind == "col" and s2_kind == "col":
        return {"is_floating": False, "is_console": False, "support_label": "Gối Cột–Cột", "support_note": f"Gối lên {s1_id} & {s2_id}"}
    if (s1_kind == "col" and s2_kind == "beam") or (s1_kind == "beam" and s2_kind == "col"):
        return {"is_floating": False, "is_console": False, "support_label": "Gối Cột–Dầm", "support_note": f"Gối lên {s1_id} & {s2_id}"}
    if s1_kind == "beam" and s2_kind == "beam":
        return {"is_floating": False, "is_console": False, "support_label": "Dầm phụ (Dầm–Dầm)", "support_note": f"Gối lên {s1_id} & {s2_id}"}
    if s1_kind != "free" or s2_kind != "free":
        sup_id = s1_id or s2_id
        return {"is_floating": False, "is_console": True, "support_label": "Dầm Console (1 đầu ngàm)", "support_note": f"Ngàm vào {sup_id}, 1 đầu tự do"}
    return {
        "is_floating": True,
        "is_console": False,
        "support_label": "⚠️ Không có gối tựa",
        "support_note": "Cả 2 đầu dầm chưa chạm cột hay dầm đỡ nào — kiểm tra lại vị trí!",
    }


def _match_beam_el_pure(bm: StoryBeam, story_beam_els: List[Any]) -> Optional[Any]:
    """Khớp StoryBeam với DetailedPreliminaryElement thuần Python (không phụ thuộc ui/)."""
    bid = str(getattr(bm, "beam_id", "") or "")
    lbl = str(getattr(bm, "label", "") or "")
    for el in story_beam_els or []:
        eid = str(getattr(el, "element_id", "") or "")
        loc = str(getattr(el, "location_desc", "") or "")
        uid = str(getattr(el, "uid", "") or "")
        if bid and (bid == eid or bid in uid or f"[{bid}]" in loc):
            return el
    for el in story_beam_els or []:
        eid = str(getattr(el, "element_id", "") or "")
        loc = str(getattr(el, "location_desc", "") or "")
        if lbl and (eid == lbl or eid.startswith(f"{lbl}-") or f"({lbl})" in loc or lbl in loc):
            return el
    return None


def build_story_beam_cad_payload(
    info: Any,
    story_index: int,
    slab_lvl_lbl: str,
    story_beam_els: List[Any],
    draft: Dict[str, Tuple[int, int]],
    locked: bool = False,
) -> Dict[str, Any]:
    """Đóng gói toàn bộ dữ liệu Dầm & nền Cột của tầng `story_index` cho Khung CAD Tương tác."""
    stories = getattr(info, "stories", None) or []
    if not (0 <= int(story_index) < len(stories)):
        return {"story_index": int(story_index), "story_label": slab_lvl_lbl, "locked": bool(locked), "beams": [], "support_columns": []}

    story = stories[int(story_index)]
    active_cols = _get_story_active_bboxes(info, int(story_index))
    pre = getattr(info, "preliminary", None)
    def_main_b = int(getattr(pre, "main_beam_b_mm", 200) or 200)
    def_main_h = int(getattr(pre, "main_beam_h_mm", 400) or 400)
    def_sec_b = int(getattr(pre, "sec_beam_b_mm", 200) or 200)
    def_sec_h = int(getattr(pre, "sec_beam_h_mm", 350) or 350)

    # Bước 1: Giải tọa độ thực của mọi dầm trong tầng để phục vụ kiểm tra gối tựa chéo
    raw_items: List[Dict[str, Any]] = []
    for bm in getattr(story, "beams", None) or []:
        el = _match_beam_el_pure(bm, story_beam_els)
        l_m = round(math.hypot(float(bm.x2_m) - float(bm.x1_m), float(bm.y2_m) - float(bm.y1_m)), 3)
        if el is not None:
            rec_b, rec_h = int(el.rec_b_mm), int(el.rec_h_mm)
            if bm.is_secondary:
                # Dầm phụ / Dầm console / Dầm môi: luôn lấy b×h SSOT từ StoryBeam, đồng bộ ngược vào draft
                cur_b, cur_h = int(bm.b_mm), int(bm.h_mm)
                if isinstance(draft, dict):
                    draft[el.uid] = (cur_b, cur_h)
            else:
                cur_b, cur_h = draft.get(el.uid, (int(bm.b_mm), int(bm.h_mm)))
        else:
            rec_b, rec_h = recommend_beam_section_mm(info, l_m, is_secondary=bool(bm.is_secondary), beam_type=str(bm.beam_type))
            cur_b, cur_h = int(bm.b_mm), int(bm.h_mm)

        pos_r = getattr(bm, "position_role", "") or infer_default_beam_position_role(
            info, bm.x1_m, bm.y1_m, bm.x2_m, bm.y2_m, is_secondary=bool(bm.is_secondary)
        )
        if pos_r not in BEAM_POS_OPTIONS:
            pos_r = BEAM_POS_INNER
        pl = resolve_beam_placement(
            info, float(bm.x1_m), float(bm.y1_m), float(bm.x2_m), float(bm.y2_m),
            b_mm=int(cur_b), position_role=pos_r, is_secondary=bool(bm.is_secondary),
        )
        eff_pos_r = str(pl["position_role"])
        if not bm.is_secondary and getattr(bm, "position_role", "") != eff_pos_r:
            bm.position_role = eff_pos_r
        raw_items.append(
            {
                "beam_id": str(bm.beam_id),
                "label": str(bm.label),
                "beam_type": str(bm.beam_type) if str(bm.beam_type) in _VALID_BEAM_TYPES else ("Dầm phụ" if bm.is_secondary else "Dầm chính"),
                "position_role": eff_pos_r,
                "end_release": (
                    str(getattr(bm, "end_release", "semi_fixed") or "semi_fixed")
                    if str(getattr(bm, "end_release", "semi_fixed") or "semi_fixed") in _VALID_END_RELEASES
                    else ("cantilever" if str(bm.beam_type) == "Dầm console" else "semi_fixed")
                ),
                "stair_beam_role": normalize_stair_beam_role(getattr(bm, "stair_beam_role", "")),
                "is_secondary": bool(bm.is_secondary),
                "active": bool(bm.active),
                "x1_m": round(float(bm.x1_m), 4),
                "y1_m": round(float(bm.y1_m), 4),
                "x2_m": round(float(bm.x2_m), 4),
                "y2_m": round(float(bm.y2_m), 4),
                "x1_eff_m": pl["x1_m"],
                "y1_eff_m": pl["y1_m"],
                "x2_eff_m": pl["x2_m"],
                "y2_eff_m": pl["y2_m"],
                "orientation": pl["orientation"],
                "length_m": round(l_m, 2),
                "b_mm": int(cur_b),
                "h_mm": int(cur_h),
                "rec_b_mm": int(rec_b),
                "rec_h_mm": int(rec_h),
            }
        )

    active_beams_for_check = [it for it in raw_items if it["active"]]
    for it in raw_items:
        sz = evaluate_beam_size_warning(
            it["b_mm"], it["h_mm"], it["rec_b_mm"], it["rec_h_mm"],
            length_m=it["length_m"], is_secondary=it["is_secondary"], beam_type=it["beam_type"],
        )
        sup = classify_beam_support(
            it["beam_id"], it["x1_eff_m"], it["y1_eff_m"], it["x2_eff_m"], it["y2_eff_m"],
            active_col_bboxes=active_cols,
            other_active_beams=active_beams_for_check,
        )
        it["is_smaller_than_prelim"] = sz["is_smaller"]
        it["size_warning"] = sz["message"] if sz["is_smaller"] else ""
        it["is_floating"] = sup["is_floating"]
        it["is_console"] = sup["is_console"]
        it["support_label"] = sup["support_label"]
        it["support_note"] = sup["support_note"]

    from core.geometry.cad_inspector_meta import build_cad_inspector_meta
    from core.geometry.unified_cad_scene import attach_unified_scene_to_payload

    payload = {
        "story_index": int(story_index),
        "story_label": str(slab_lvl_lbl),
        "locked": bool(locked),
        "width_m": round(float(info.grid.total_width_m), 3),
        "length_m": round(float(info.grid.total_length_m), 3),
        "grid_x_m": [round(float(v), 4) for v in info.grid.x_coords_m],
        "grid_y_m": [round(float(v), 4) for v in info.grid.y_coords_m],
        "grid_x_labels": list(info.grid.x_labels),
        "grid_y_labels": list(info.grid.y_labels),
        "default_main_b_mm": def_main_b,
        "default_main_h_mm": def_main_h,
        "default_sec_b_mm": def_sec_b,
        "default_sec_h_mm": def_sec_h,
        "beams": raw_items,
        "support_columns": [
            {
                "id": c["id"],
                "axis_id": c.get("axis_id", ""),
                "x0_m": c["x0_m"], "y0_m": c["y0_m"], "x1_m": c["x1_m"], "y1_m": c["y1_m"],
                "x_center_m": c["x_center_m"], "y_center_m": c["y_center_m"],
                "b_mm": c["b_mm"], "h_mm": c["h_mm"],
            }
            for c in active_cols
        ],
        "cad_inspector_meta": build_cad_inspector_meta(info, int(story_index), "beams"),
    }
    return attach_unified_scene_to_payload(payload, info, int(story_index), mode="beams")


def apply_story_beam_cad_commit(
    info: Any,
    story_index: int,
    cad_beams: List[Dict[str, Any]],
    story_beam_els: List[Any],
    draft: Dict[str, Tuple[int, int]],
    lock_after_commit: bool = True,
) -> Dict[str, int]:
    """Lưu toàn bộ thay đổi Dầm từ Khung CAD về `story.beams` + `draft` và chốt bản vẽ tầng."""
    stories = getattr(info, "stories", None) or []
    if not (0 <= int(story_index) < len(stories)):
        return {"grid_active": 0, "custom_active": 0, "floating_count": 0, "small_count": 0}

    story = stories[int(story_index)]
    existing_grid = {b.beam_id: b for b in story.beams if not b.is_secondary}
    grid_seen = set()
    updated_grid: List[StoryBeam] = []
    updated_custom: List[StoryBeam] = []

    for idx_i, raw in enumerate(cad_beams or []):
        if not isinstance(raw, dict):
            continue
        bid = str(raw.get("beam_id") or f"DP-{story_index}-{idx_i + 1}").strip()
        is_sec = bool(raw.get("is_secondary", False)) or (bid not in existing_grid)
        b_mm = max(120, min(800, int(raw.get("b_mm", 200) or 200)))
        h_mm = max(150, min(1200, int(raw.get("h_mm", 350) or 350)))
        b_type = str(raw.get("beam_type") or ("Dầm phụ" if is_sec else "Dầm chính"))
        if b_type not in _VALID_BEAM_TYPES:
            b_type = "Dầm phụ" if is_sec else "Dầm chính"
        pos_r = str(raw.get("position_role") or BEAM_POS_INNER)
        if pos_r not in BEAM_POS_OPTIONS:
            pos_r = BEAM_POS_INNER
        end_rel = str(raw.get("end_release") or ("cantilever" if b_type == "Dầm console" else "semi_fixed"))
        if end_rel not in _VALID_END_RELEASES:
            end_rel = "semi_fixed"
        sbr = normalize_stair_beam_role(raw.get("stair_beam_role", ""))
        lbl = str(raw.get("label") or bid).strip() or bid
        active = bool(raw.get("active", True))

        if not is_sec and bid in existing_grid:
            grid_seen.add(bid)
            bm = existing_grid[bid]
            bm.label = lbl
            bm.beam_type = b_type
            bm.position_role = pos_r
            bm.end_release = end_rel
            bm.stair_beam_role = sbr
            bm.b_mm = b_mm
            bm.h_mm = h_mm
            bm.active = active
            updated_grid.append(bm)
            el = _match_beam_el_pure(bm, story_beam_els)
            if el is not None:
                draft[el.uid] = (b_mm, h_mm)
        else:
            if not active:
                continue
            x1 = round(float(raw.get("x1_m", 0.0) or 0.0), 3)
            y1 = round(float(raw.get("y1_m", 0.0) or 0.0), 3)
            x2 = round(float(raw.get("x2_m", 0.0) or 0.0), 3)
            y2 = round(float(raw.get("y2_m", 0.0) or 0.0), 3)
            if math.hypot(x2 - x1, y2 - y1) < 0.20:
                continue
            nbm = StoryBeam(
                beam_id=bid,
                label=lbl,
                beam_type=b_type,
                x1_m=x1, y1_m=y1, x2_m=x2, y2_m=y2,
                b_mm=b_mm, h_mm=h_mm,
                active=True,
                is_secondary=True,
                position_role=pos_r,
                end_release=end_rel,
                stair_beam_role=sbr,
            )
            updated_custom.append(nbm)
            el = _match_beam_el_pure(nbm, story_beam_els)
            if el is not None:
                draft[el.uid] = (b_mm, h_mm)

    # Giữ lại dầm lưới không có trong cad_beams ở trạng thái active=False để có thể bật lại từ bảng trên
    for bid, bm in existing_grid.items():
        if bid not in grid_seen:
            if cad_beams:
                bm.active = False
            updated_grid.append(bm)

    story.beams = updated_grid + updated_custom
    if not isinstance(getattr(info, "beam_draw_confirmed", None), dict):
        info.beam_draw_confirmed = {}
    info.beam_draw_confirmed[str(int(story_index))] = True
    info.set_beam_cad_locked(int(story_index), bool(lock_after_commit))

    # Đánh giá lại số lượng dầm lơ lửng & dầm < Sơ bộ sau khi lưu
    verify = build_story_beam_cad_payload(info, story_index, story.name, story_beam_els, draft, locked=lock_after_commit)
    act_list = [b for b in verify["beams"] if b["active"]]
    return {
        "grid_active": sum(1 for b in act_list if not b["is_secondary"]),
        "custom_active": sum(1 for b in act_list if b["is_secondary"]),
        "floating_count": sum(1 for b in act_list if b["is_floating"]),
        "small_count": sum(1 for b in act_list if b["is_smaller_than_prelim"]),
    }


def build_confirmed_story_beam_rows(
    info: Any,
    story_index: int,
    slab_lvl_lbl: str,
    story_beam_els: List[Any],
    draft: Dict[str, Tuple[int, int]],
) -> List[Dict[str, Any]]:
    """Tổng hợp 100% đoạn dầm thực tế có trong bản vẽ đã chốt của 1 tầng (hiển thị dưới CAD & ánh xạ sang Tab Sơ bộ toàn nhà)."""
    payload = build_story_beam_cad_payload(info, story_index, slab_lvl_lbl, story_beam_els, draft, locked=True)
    rows: List[Dict[str, Any]] = []
    for b in payload["beams"]:
        if not b["active"]:
            continue
        status = "⚠️ < Sơ bộ" if b["is_smaller_than_prelim"] else "✅ Đạt SB"
        if b["is_floating"]:
            status = f"{status} • ⚠️ Không gối"
        elif b["is_console"]:
            status = f"{status} • Console"
        rows.append(
            {
                "Tầng / Sàn": slab_lvl_lbl,
                "Ký hiệu": b["label"],
                "Loại dầm": (
                    f"{b['beam_type']} ({b['position_role']}) • {b['stair_beam_role']}"
                    if b.get("stair_beam_role")
                    else f"{b['beam_type']} ({b['position_role']})"
                ),
                "Liên kết gối": (
                    f"{b['support_label']} • {_RELEASE_SHORT_TAG.get(str(b.get('end_release', 'semi_fixed')), '')}"
                    if _RELEASE_SHORT_TAG.get(str(b.get("end_release", "semi_fixed")), "")
                    else b["support_label"]
                ),
                "Tọa độ (m)": f"({b['x1_m']:.2f},{b['y1_m']:.2f})→({b['x2_m']:.2f},{b['y2_m']:.2f})",
                "Chiều dài L (m)": b["length_m"],
                "Đề xuất TCVN (mm)": f"{b['rec_b_mm']}×{b['rec_h_mm']}",
                "Kích thước chốt (mm)": f"{b['b_mm']}×{b['h_mm']}",
                "Đánh giá": status,
            }
        )
    return rows


# =========================================================================
# ĐÀ KIỀNG (PLINTH BEAMS — ĐỒNG BỘ 2 CHIỀU TAB DẦM <-> PHẦN NGẦM / FEM / BOQ)
# =========================================================================

def recommend_plinth_section_mm(info: Any, length_m: float) -> Tuple[int, int]:
    """Đề xuất tiết diện sơ bộ Đà kiềng (b_mm, h_mm) theo TCVN 5574:2018 (h ≈ L/10..L/14, tối thiểu 200×300 mm)."""
    span_mm = max(1000.0, float(length_m) * 1000.0)
    h_calc = _round_up_50(span_mm / 12.0)
    rec_h = max(300, min(600, h_calc))
    rec_b = 200 if rec_h < 500 else 220
    return int(rec_b), int(rec_h)


def is_plinth_beam_drawn(info: Any) -> bool:
    """Kiểm tra hệ Đà kiềng đã được xác nhận vẽ ở Tab Dầm (key '-1') hoặc từ Tab Phần ngầm chưa."""
    mp = getattr(info, "beam_draw_confirmed", None)
    if isinstance(mp, dict) and "-1" in mp:
        return bool(mp["-1"])
    return False


def is_plinth_beam_locked(info: Any) -> bool:
    """Kiểm tra bản vẽ Đà kiềng đã bấm Chốt khóa ở Tab Dầm chưa."""
    if hasattr(info, "is_beam_cad_locked"):
        return bool(info.is_beam_cad_locked(-1))
    lk = getattr(info, "beam_cad_locked_by_story", None)
    return bool(isinstance(lk, dict) and lk.get("-1", False))


def get_plinth_elevation_m(info: Any) -> float:
    """Đọc cos cao độ Đà kiềng hiện tại (mặc định 0.000 m bằng cos chân Tầng 1)."""
    from models.substructure_model import get_or_sync_substructure_config

    cfg = get_or_sync_substructure_config(info)
    return round(float(getattr(cfg, "plinth_elevation_m", 0.0) or 0.0), 4)


def set_plinth_elevation_m(info: Any, elev_m: float) -> float:
    """Cập nhật cos cao độ Đà kiềng và lưu đồng bộ vào SubstructureBeamConfig."""
    from models.substructure_model import get_or_sync_substructure_config, save_substructure_config

    cfg = get_or_sync_substructure_config(info)
    z_val = round(float(elev_m), 4)
    cfg.plinth_elevation_m = z_val
    for pb in cfg.plinth_beams:
        pb.z_m = z_val
    save_substructure_config(info, cfg)
    return z_val


def _plinth_pos_role(info: Any, pb: Any) -> str:
    pm = str(getattr(pb, "position_mode", "auto") or "auto")
    if pm == "inner":
        return BEAM_POS_INNER
    if pm in ("edge", "edge_flip"):
        return "Dầm biên"
    if abs(float(getattr(pb, "dx_off_m", 0.0) or 0.0)) > 1e-5 or abs(float(getattr(pb, "dy_off_m", 0.0) or 0.0)) > 1e-5:
        return "Dầm biên"
    return infer_default_beam_position_role(
        info, float(pb.x1_m), float(pb.y1_m), float(pb.x2_m), float(pb.y2_m),
        is_secondary=str(getattr(pb, "segment_id", "")).startswith("DK-CAD-"),
    )


def build_plinth_beam_cad_payload(
    info: Any,
    locked: bool = False,
) -> Dict[str, Any]:
    """Đóng gói toàn bộ đoạn Đà kiềng (SSOT từ SubstructureBeamConfig) & nền Cột Tầng 1 cho Khung CAD Dầm."""
    from models.substructure_model import get_or_sync_substructure_config

    cfg = get_or_sync_substructure_config(info)
    z_dk = round(float(getattr(cfg, "plinth_elevation_m", 0.0) or 0.0), 4)
    z_lbl = "±0.000 m" if abs(z_dk) <= 1e-6 else f"{z_dk:+.3f} m"
    has_bm = bool(getattr(getattr(info, "basement", None), "enabled", False))
    dk_title = f"Dầm nắp hầm / Đà kiềng (Cos {z_lbl})" if has_bm else f"Đà kiềng (Cos {z_lbl})"

    # Nền cột đỡ tại chân Tầng 1 (hoặc Tầng hầm nếu có hầm)
    active_cols = _get_story_active_bboxes(info, 0)
    raw_items: List[Dict[str, Any]] = []

    for pb in cfg.plinth_beams:
        is_cad_extra = str(pb.segment_id).startswith("DK-CAD-")
        l_m = round(math.hypot(float(pb.x2_m) - float(pb.x1_m), float(pb.y2_m) - float(pb.y1_m)), 3)
        rec_b, rec_h = recommend_plinth_section_mm(info, l_m)
        pos_r = _plinth_pos_role(info, pb)
        pl = resolve_beam_placement(
            info, float(pb.x1_m), float(pb.y1_m), float(pb.x2_m), float(pb.y2_m),
            b_mm=int(pb.b_mm), position_role=pos_r, is_secondary=is_cad_extra,
        )
        eff_dk_pos = str(pl["position_role"])
        raw_items.append(
            {
                "beam_id": str(pb.segment_id),
                "label": str(pb.name or pb.segment_id),
                "beam_type": "Đà kiềng",
                "position_role": eff_dk_pos,
                "stair_beam_role": normalize_stair_beam_role(getattr(pb, "stair_beam_role", "")),
                "is_secondary": is_cad_extra,
                "active": bool(pb.enabled),
                "x1_m": round(float(pb.x1_m), 4),
                "y1_m": round(float(pb.y1_m), 4),
                "x2_m": round(float(pb.x2_m), 4),
                "y2_m": round(float(pb.y2_m), 4),
                "x1_eff_m": pl["x1_m"],
                "y1_eff_m": pl["y1_m"],
                "x2_eff_m": pl["x2_m"],
                "y2_eff_m": pl["y2_m"],
                "orientation": pl["orientation"],
                "length_m": round(l_m, 2),
                "b_mm": int(pb.b_mm),
                "h_mm": int(pb.h_mm),
                "rec_b_mm": int(rec_b),
                "rec_h_mm": int(rec_h),
            }
        )

    act_check = [it for it in raw_items if it["active"]]
    for it in raw_items:
        sz = evaluate_beam_size_warning(
            it["b_mm"], it["h_mm"], it["rec_b_mm"], it["rec_h_mm"],
            length_m=it["length_m"], is_secondary=it["is_secondary"], beam_type=it["beam_type"],
        )
        sup = classify_beam_support(
            it["beam_id"], it["x1_eff_m"], it["y1_eff_m"], it["x2_eff_m"], it["y2_eff_m"],
            active_col_bboxes=active_cols,
            other_active_beams=act_check,
        )
        it["is_smaller_than_prelim"] = sz["is_smaller"]
        it["size_warning"] = sz["message"] if sz["is_smaller"] else ""
        it["is_floating"] = sup["is_floating"]
        it["is_console"] = sup["is_console"]
        it["support_label"] = sup["support_label"]
        it["support_note"] = sup["support_note"]

    from core.geometry.cad_inspector_meta import build_cad_inspector_meta
    from core.geometry.unified_cad_scene import attach_unified_scene_to_payload

    payload = {
        "story_index": -1,
        "story_label": dk_title,
        "is_plinth": True,
        "plinth_elevation_m": z_dk,
        "locked": bool(locked),
        "width_m": round(float(info.grid.total_width_m), 3),
        "length_m": round(float(info.grid.total_length_m), 3),
        "grid_x_m": [round(float(v), 4) for v in info.grid.x_coords_m],
        "grid_y_m": [round(float(v), 4) for v in info.grid.y_coords_m],
        "grid_x_labels": list(info.grid.x_labels),
        "grid_y_labels": list(info.grid.y_labels),
        "default_main_b_mm": int(cfg.default_plinth_b_mm),
        "default_main_h_mm": int(cfg.default_plinth_h_mm),
        "default_sec_b_mm": int(cfg.default_plinth_b_mm),
        "default_sec_h_mm": int(cfg.default_plinth_h_mm),
        "beams": raw_items,
        "support_columns": [
            {
                "id": c["id"],
                "axis_id": c.get("axis_id", ""),
                "x0_m": c["x0_m"], "y0_m": c["y0_m"], "x1_m": c["x1_m"], "y1_m": c["y1_m"],
                "x_center_m": c["x_center_m"], "y_center_m": c["y_center_m"],
                "b_mm": c["b_mm"], "h_mm": c["h_mm"],
            }
            for c in active_cols
        ],
        "cad_inspector_meta": build_cad_inspector_meta(info, -1, "beams", extra={"plinth_elevation_m": z_dk}),
    }
    return attach_unified_scene_to_payload(payload, info, -1, mode="beams")


def apply_plinth_beam_cad_commit(
    info: Any,
    cad_beams: List[Dict[str, Any]],
    lock_after_commit: bool = True,
) -> Dict[str, int]:
    """Lưu toàn bộ thay đổi Đà kiềng từ Khung CAD về SubstructureBeamConfig + SoilConfig và chốt bản vẽ."""
    from models.substructure_model import (
        PlinthBeamSpec,
        get_or_sync_substructure_config,
        save_substructure_config,
    )

    cfg = get_or_sync_substructure_config(info)
    z_dk = round(float(getattr(cfg, "plinth_elevation_m", 0.0) or 0.0), 4)
    existing_grid = {pb.segment_id: pb for pb in cfg.plinth_beams if not str(pb.segment_id).startswith("DK-CAD-")}
    seen_grid = set()
    updated_grid: List[PlinthBeamSpec] = []
    updated_extra: List[PlinthBeamSpec] = []

    for idx_i, raw in enumerate(cad_beams or []):
        if not isinstance(raw, dict):
            continue
        bid = str(raw.get("beam_id") or f"DK-CAD-{idx_i + 1}").strip()
        b_mm = max(150, min(600, int(raw.get("b_mm", cfg.default_plinth_b_mm) or cfg.default_plinth_b_mm)))
        h_mm = max(200, min(1000, int(raw.get("h_mm", cfg.default_plinth_h_mm) or cfg.default_plinth_h_mm)))
        pos_r = str(raw.get("position_role") or BEAM_POS_INNER)
        pmode = "edge" if pos_r == "Dầm biên" else "inner"
        sbr = normalize_stair_beam_role(raw.get("stair_beam_role", ""))
        lbl = str(raw.get("label") or bid).strip() or bid
        active = bool(raw.get("active", True))

        if bid in existing_grid:
            seen_grid.add(bid)
            pb = existing_grid[bid]
            pb.name = lbl
            pb.b_mm = b_mm
            pb.h_mm = h_mm
            pb.enabled = active
            pb.position_mode = pmode
            pb.stair_beam_role = sbr
            pb.z_m = z_dk
            updated_grid.append(pb)
        else:
            if not active:
                continue
            x1 = round(float(raw.get("x1_m", 0.0) or 0.0), 3)
            y1 = round(float(raw.get("y1_m", 0.0) or 0.0), 3)
            x2 = round(float(raw.get("x2_m", 0.0) or 0.0), 3)
            y2 = round(float(raw.get("y2_m", 0.0) or 0.0), 3)
            l_m = round(math.hypot(x2 - x1, y2 - y1), 3)
            if l_m < 0.20:
                continue
            seg_id = bid if bid.startswith("DK-CAD-") else f"DK-CAD-{idx_i + 1}"
            ax_dir = "X" if abs(y2 - y1) <= abs(x2 - x1) else "Y"
            _keep_lbl = lbl.upper().startswith(("DK", "CT", "DT"))
            _pb_name = lbl if _keep_lbl else (f"{sbr}{len(updated_extra) + 1}" if sbr in ("CT", "DT") else f"DKP{len(updated_extra) + 1}")
            updated_extra.append(
                PlinthBeamSpec(
                    segment_id=seg_id,
                    node_start=f"P1({x1:.1f},{y1:.1f})",
                    node_end=f"P2({x2:.1f},{y2:.1f})",
                    axis_dir=ax_dir,
                    axis_line="CAD",
                    x1_m=x1, y1_m=y1, x2_m=x2, y2_m=y2,
                    length_m=l_m,
                    enabled=True,
                    b_mm=b_mm,
                    h_mm=h_mm,
                    name=_pb_name,
                    z_m=z_dk,
                    position_mode=pmode,
                    stair_beam_role=sbr,
                )
            )

    for bid, pb in existing_grid.items():
        if bid not in seen_grid:
            if cad_beams:
                pb.enabled = False
            updated_grid.append(pb)

    cfg.plinth_beams = updated_grid + updated_extra
    act_all = [p for p in cfg.plinth_beams if p.enabled]
    if act_all:
        cfg.default_plinth_b_mm = int(act_all[0].b_mm)
        cfg.default_plinth_h_mm = int(act_all[0].h_mm)
    save_substructure_config(info, cfg)

    if not isinstance(getattr(info, "beam_draw_confirmed", None), dict):
        info.beam_draw_confirmed = {}
    info.beam_draw_confirmed["-1"] = True
    info.set_beam_cad_locked(-1, bool(lock_after_commit))

    verify = build_plinth_beam_cad_payload(info, locked=lock_after_commit)
    act_v = [b for b in verify["beams"] if b["active"]]
    return {
        "grid_active": sum(1 for b in act_v if not b["is_secondary"]),
        "custom_active": sum(1 for b in act_v if b["is_secondary"]),
        "floating_count": sum(1 for b in act_v if b["is_floating"]),
        "small_count": sum(1 for b in act_v if b["is_smaller_than_prelim"]),
    }


def build_confirmed_plinth_beam_rows(info: Any) -> List[Dict[str, Any]]:
    """Tổng hợp 100% đoạn Đà kiềng thực tế có trong bản vẽ đã chốt (hiển thị dưới CAD & đồng bộ Phần ngầm/Tab Sơ bộ)."""
    payload = build_plinth_beam_cad_payload(info, locked=True)
    z_dk = float(payload.get("plinth_elevation_m", 0.0) or 0.0)
    z_txt = "±0.000 m" if abs(z_dk) <= 1e-6 else f"{z_dk:+.3f} m"
    rows: List[Dict[str, Any]] = []
    for b in payload["beams"]:
        if not b["active"]:
            continue
        status = "⚠️ < Sơ bộ" if b["is_smaller_than_prelim"] else "✅ Đạt SB"
        if b["is_floating"]:
            status = f"{status} • ⚠️ Không gối"
        rows.append(
            {
                "Cao độ (Cos)": z_txt,
                "Ký hiệu": b["label"],
                "Loại": (
                    f"Đà kiềng ({'Biên' if b['position_role'] == 'Dầm biên' else 'Giữa'}) • {b['stair_beam_role']}"
                    if b.get("stair_beam_role")
                    else f"Đà kiềng ({'Biên' if b['position_role'] == 'Dầm biên' else 'Giữa'})"
                ),
                "Liên kết gối": (
                    f"{b['support_label']} • {_RELEASE_SHORT_TAG.get(str(b.get('end_release', 'semi_fixed')), '')}"
                    if _RELEASE_SHORT_TAG.get(str(b.get("end_release", "semi_fixed")), "")
                    else b["support_label"]
                ),
                "Tọa độ (m)": f"({b['x1_m']:.2f},{b['y1_m']:.2f})→({b['x2_m']:.2f},{b['y2_m']:.2f})",
                "Chiều dài L (m)": b["length_m"],
                "Đề xuất TCVN (mm)": f"{b['rec_b_mm']}×{b['rec_h_mm']}",
                "Kích thước chốt (mm)": f"{b['b_mm']}×{b['h_mm']}",
                "Đánh giá": status,
            }
        )
    return rows


def collect_project_stair_beams(info: Any) -> Dict[str, Any]:
    """Thu thập toàn bộ Dầm chiếu tới (DT) và Dầm chân thang (CT) trên Đà kiềng (story_index=-1) và mọi tầng thân."""
    from models.substructure_model import get_or_sync_substructure_config

    dt_beams: List[Dict[str, Any]] = []
    ct_beams: List[Dict[str, Any]] = []
    by_story: Dict[int, Dict[str, List[Dict[str, Any]]]] = {}

    def _add_rec(s_idx: int, role: str, rec: Dict[str, Any]) -> None:
        bucket = by_story.setdefault(int(s_idx), {"DT": [], "CT": []})
        bucket[role].append(rec)
        if role == "DT":
            dt_beams.append(rec)
        elif role == "CT":
            ct_beams.append(rec)

    try:
        cfg = get_or_sync_substructure_config(info)
        for pb in getattr(cfg, "plinth_beams", None) or []:
            if not getattr(pb, "enabled", True):
                continue
            role = normalize_stair_beam_role(getattr(pb, "stair_beam_role", ""))
            if not role:
                continue
            pos_r = _plinth_pos_role(info, pb)
            pl = resolve_beam_placement(
                info, float(pb.x1_m), float(pb.y1_m), float(pb.x2_m), float(pb.y2_m),
                b_mm=int(pb.b_mm), position_role=pos_r, is_secondary=str(pb.segment_id).startswith("DK-CAD-"),
            )
            _add_rec(
                -1,
                role,
                {
                    "story_index": -1,
                    "story_name": "Đà kiềng (Cốt ±0.000)",
                    "beam_id": str(pb.segment_id),
                    "label": str(pb.name or pb.segment_id),
                    "stair_beam_role": role,
                    "x1_m": round(float(pl["x1_m"]), 4),
                    "y1_m": round(float(pl["y1_m"]), 4),
                    "x2_m": round(float(pl["x2_m"]), 4),
                    "y2_m": round(float(pl["y2_m"]), 4),
                    "b_mm": int(pb.b_mm),
                    "h_mm": int(pb.h_mm),
                    "length_m": round(math.hypot(float(pl["x2_m"]) - float(pl["x1_m"]), float(pl["y2_m"]) - float(pl["y1_m"])), 3),
                },
            )
    except Exception as exc:
        import logging
        logging.getLogger(__name__).debug("collect_project_stair_beams plinth skipped: %s", exc)

    for s_idx, st in enumerate(getattr(info, "stories", None) or []):
        for bm in getattr(st, "beams", None) or []:
            if not getattr(bm, "active", True):
                continue
            role = normalize_stair_beam_role(getattr(bm, "stair_beam_role", ""))
            if not role:
                continue
            pos_r = getattr(bm, "position_role", "") or infer_default_beam_position_role(
                info, bm.x1_m, bm.y1_m, bm.x2_m, bm.y2_m, is_secondary=bool(bm.is_secondary)
            )
            pl = resolve_beam_placement(
                info, float(bm.x1_m), float(bm.y1_m), float(bm.x2_m), float(bm.y2_m),
                b_mm=int(bm.b_mm), position_role=pos_r, is_secondary=bool(bm.is_secondary),
            )
            _add_rec(
                s_idx,
                role,
                {
                    "story_index": int(s_idx),
                    "story_name": str(getattr(st, "name", f"Tầng {s_idx + 1}")),
                    "beam_id": str(bm.beam_id),
                    "label": str(bm.label or bm.beam_id),
                    "stair_beam_role": role,
                    "x1_m": round(float(pl["x1_m"]), 4),
                    "y1_m": round(float(pl["y1_m"]), 4),
                    "x2_m": round(float(pl["x2_m"]), 4),
                    "y2_m": round(float(pl["y2_m"]), 4),
                    "b_mm": int(bm.b_mm),
                    "h_mm": int(bm.h_mm),
                    "length_m": round(math.hypot(float(pl["x2_m"]) - float(pl["x1_m"]), float(pl["y2_m"]) - float(pl["y1_m"])), 3),
                },
            )

    return {
        "dt_beams": dt_beams,
        "ct_beams": ct_beams,
        "by_story": by_story,
        "has_dt": len(dt_beams) > 0,
        "has_ct": len(ct_beams) > 0,
    }
