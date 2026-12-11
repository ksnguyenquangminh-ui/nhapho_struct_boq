"""Lõi Dựng Cảnh 3D Hợp nhất từ SSOT unified_cad_scene.py (Đợt 109A).

Thuần Python (0 import streamlit, 0 import ui.*):
- Đưa toàn bộ Dầm thân & Đà kiềng cốt ±0.000 trong 3D về chung nguồn tọa độ SSOT với CAD 2D.
- Dựng hệ Tường 3D (Tầng 1 trên Đà kiềng, tầng trên & vách ngăn) theo đúng align_mode (center/left/right)
  và chiều cao thực đã trừ dầm/sàn hoặc nhập tay.
- Dựng dữ liệu Sơ đồ tính Analytical 3D (nút khung + tim thanh + độ lệch tâm ecc_mm) và chuẩn hóa
  story_index cho 100% cấu kiện trong catalog để phục vụ Cô lập tầng & Mặt cắt động (Đợt 109B).
"""

from __future__ import annotations

import math
import re
from typing import Any, Dict, List, Optional, Tuple

from core.geometry.layout_resolver import resolve_column_placement
from core.geometry.unified_cad_scene import (
    resolve_unified_ground_support_beams,
    resolve_unified_level_beams,
    resolve_unified_plinth_beam_geometry,
    resolve_unified_story_beam_geometry,
)
from models.project_model import (
    get_story_slab_level_name,
    make_column_axis_id,
)

_ALIGN_LABELS_VN: Dict[str, str] = {
    "center": "Vẽ tim",
    "left": "Biên trái",
    "right": "Biên phải",
}


def _is_col_drawn_pure(info: Any, story_index: int) -> bool:
    if hasattr(info, "is_column_draw_confirmed"):
        return bool(info.is_column_draw_confirmed(int(story_index)))
    raw = getattr(info, "column_draw_confirmed", None)
    if isinstance(raw, dict):
        return bool(raw.get(str(int(story_index)), False))
    return bool(raw)


def _is_map_drawn_pure(raw: Any, story_index: int) -> bool:
    if isinstance(raw, dict):
        return bool(raw.get(str(int(story_index)), False))
    return bool(raw)


def _segment_bbox_2d(
    x1: float,
    y1: float,
    x2: float,
    y2: float,
    width_m: float,
    orientation: str = "",
) -> Tuple[float, float, float, float]:
    """Tính hộp bao 2D (x0, y0, x1, y1) từ đoạn tim (x1,y1)->(x2,y2) và bề rộng tiết diện."""
    half_w = max(0.02, float(width_m) * 0.5)
    dx, dy = abs(x2 - x1), abs(y2 - y1)
    ori = str(orientation or "").upper()
    if ori == "X" or (ori == "" and dx >= dy and dy <= 1e-4):
        ym = 0.5 * (y1 + y2)
        return (round(min(x1, x2), 4), round(ym - half_w, 4), round(max(x1, x2), 4), round(ym + half_w, 4))
    if ori == "Y" or (ori == "" and dy > dx and dx <= 1e-4):
        xm = 0.5 * (x1 + x2)
        return (round(xm - half_w, 4), round(min(y1, y2), 4), round(xm + half_w, 4), round(max(y1, y2), 4))
    return (
        round(min(x1, x2) - half_w, 4),
        round(min(y1, y2) - half_w, 4),
        round(max(x1, x2) + half_w, 4),
        round(max(y1, y2) + half_w, 4),
    )


def _wall_shifted_geometry_2d(
    x1: float,
    y1: float,
    x2: float,
    y2: float,
    beam_b_mm: int,
    thickness_mm: int,
    align_mode: str = "center",
) -> Tuple[Tuple[float, float, float, float], List[List[float]], float, float, float]:
    """Dịch tim tường theo align_mode (center/left/right) so với tim dầm đỡ; trả về (bbox2d, footprint_xy, shift_m, length_m, angle_rad)."""
    dx, dy = float(x2) - float(x1), float(y2) - float(y1)
    seg_l = math.hypot(dx, dy)
    if seg_l < 1e-4:
        return (round(x1, 4), round(y1, 4), round(x1, 4), round(y1, 4)), [], 0.0, 0.0, 0.0

    ux, uy = dx / seg_l, dy / seg_l
    nx, ny = -uy, ux  # Pháp tuyến bên trái hướng (x1,y1)->(x2,y2)

    t_m = max(0.05, float(thickness_mm) / 1000.0)
    b_m = max(0.05, float(beam_b_mm) / 1000.0) if int(beam_b_mm or 0) > 0 else t_m
    mode = str(align_mode or "center").strip().lower()
    if mode == "left":
        shift_m = 0.5 * (b_m - t_m)
    elif mode == "right":
        shift_m = -0.5 * (b_m - t_m)
    else:
        shift_m = 0.0

    sx1, sy1 = float(x1) + nx * shift_m, float(y1) + ny * shift_m
    sx2, sy2 = float(x2) + nx * shift_m, float(y2) + ny * shift_m
    half_t = 0.5 * t_m

    pts = [
        [round(sx1 + nx * half_t, 4), round(sy1 + ny * half_t, 4)],
        [round(sx2 + nx * half_t, 4), round(sy2 + ny * half_t, 4)],
        [round(sx2 - nx * half_t, 4), round(sy2 - ny * half_t, 4)],
        [round(sx1 - nx * half_t, 4), round(sy1 - ny * half_t, 4)],
    ]
    xs_p = [p[0] for p in pts]
    ys_p = [p[1] for p in pts]
    bbox_2d = (round(min(xs_p), 4), round(min(ys_p), 4), round(max(xs_p), 4), round(max(ys_p), 4))
    return bbox_2d, pts, round(shift_m, 4), round(seg_l, 3), round(math.atan2(dy, dx), 5)


def resolve_3d_story_beam_bbox(
    info: Any,
    bm: Any,
    z_top: float,
) -> Tuple[Tuple[float, float, float, float, float, float], Dict[str, Any], float]:
    """Giải hộp 3D & siêu dữ liệu cho 1 StoryBeam tầng trên trực tiếp từ SSOT unified_cad_scene."""
    g = resolve_unified_story_beam_geometry(info, bm)
    bh = max(0.20, float(bm.h_mm) / 1000.0)
    bw = max(0.10, float(bm.b_mm) / 1000.0)
    bx0, by0, bx1, by1 = _segment_bbox_2d(
        float(g["x1_m"]),
        float(g["y1_m"]),
        float(g["x2_m"]),
        float(g["y2_m"]),
        bw,
        orientation=str(g["orientation"]),
    )
    span_l = math.hypot(float(g["x2_m"]) - float(g["x1_m"]), float(g["y2_m"]) - float(g["y1_m"]))
    bb = (bx0, by0, round(float(z_top) - bh, 4), bx1, by1, round(float(z_top), 4))
    return bb, g, span_l


def resolve_3d_plinth_beam_bbox(
    info: Any,
    pb: Any,
    z_plinth_m: float,
) -> Tuple[Tuple[float, float, float, float, float, float], float, float, Dict[str, Any]]:
    """Giải hộp 3D cho 1 đoạn Đà kiềng cốt ±0.000 trực tiếp từ SSOT unified_cad_scene (khớp 100% CAD 2D)."""
    g = resolve_unified_plinth_beam_geometry(info, pb)
    pb_b = max(0.10, float(pb.b_mm) / 1000.0)
    pb_h = max(0.15, float(pb.h_mm) / 1000.0)
    z_top = round(float(z_plinth_m), 3)
    z_bot = round(z_top - pb_h, 3)
    bx0, by0, bx1, by1 = _segment_bbox_2d(
        float(g["x1_m"]),
        float(g["y1_m"]),
        float(g["x2_m"]),
        float(g["y2_m"]),
        pb_b,
        orientation=str(g["orientation"]),
    )
    bb = (bx0, by0, z_bot, bx1, by1, z_top)
    return bb, z_bot, z_top, g


def _default_t1_wall_height_pure_m(info: Any, seg: Dict[str, Any]) -> float:
    """Chiều cao mặc định tường Tầng 1 = H_T1 - h_dầm_T2 (cùng trục), thuần Python."""
    stories = getattr(info, "stories", None) or []
    if not stories:
        return 3.2
    st0 = stories[0]
    h_story = float(st0.height_m)
    h_bm_mm = int(getattr(getattr(info, "preliminary", None), "main_beam_h_mm", 400) or 400)
    s_dir = str(seg.get("axis_dir", "") or "").upper()
    s_ax = str(seg.get("axis_line", "") or "").upper()
    for bm in getattr(st0, "beams", None) or []:
        if not getattr(bm, "active", True):
            continue
        bm_id = str(getattr(bm, "beam_id", "") or "").upper()
        bm_dir = str(getattr(bm, "direction", "") or getattr(bm, "orientation", "") or "").upper()
        bm_ax = str(getattr(bm, "axis_label", "") or "").upper()
        if (s_dir and s_ax and bm_id.startswith(f"B{s_dir}-{s_ax}-")) or (bm_dir == s_dir and bm_ax == s_ax):
            h_bm_mm = int(bm.h_mm)
            break
    return round(max(0.5, h_story - h_bm_mm / 1000.0), 2)


def _default_upper_wall_height_pure_m(
    info: Any,
    story_index: int,
    h_bm_mm: int,
    is_perimeter: bool,
    custom_height_m: float = 0.0,
) -> float:
    """Chiều cao tường xây trên dầm đỉnh tầng `story_index` (khớp logic core/loads nhưng thuần Python an toàn)."""
    if float(custom_height_m or 0.0) > 0.05:
        return round(max(0.3, float(custom_height_m)), 2)
    stories = getattr(info, "stories", None) or []
    if 0 <= int(story_index) < len(stories) - 1:
        next_st = stories[int(story_index) + 1]
        h_next = float(next_st.height_m)
        h_deduct = max(0.20, float(h_bm_mm or 350) / 1000.0)
        return round(max(0.5, h_next - h_deduct), 2)
    # Tầng mái (lan can / tường chắn mái)
    return 1.10 if is_perimeter else 1.10


def _is_beam_on_perimeter(info: Any, x1: float, y1: float, x2: float, y2: float, tol: float = 0.30) -> bool:
    w_m = float(info.grid.total_width_m)
    l_m = float(info.grid.total_length_m)
    if max(x1, x2) <= tol or min(x1, x2) >= w_m - tol:
        return True
    if max(y1, y2) <= tol or min(y1, y2) >= l_m - tol:
        return True
    return False


def build_unified_3d_walls(
    info: Any,
    z_levels: List[float],
    z_plinth_m: float = 0.0,
    only_drawn: bool = False,
) -> List[Dict[str, Any]]:
    """Dựng đầy đủ danh sách khối tường 3D (T1 trên Đà kiềng + Tầng trên + Vách ngăn) khớp SSOT CAD 2D."""
    walls_3d: List[Dict[str, Any]] = []
    lay = getattr(getattr(info, "soil", None), "foundation_layout", None) or {}
    stories = getattr(info, "stories", None) or []
    beam_conf = getattr(info, "beam_draw_confirmed", None)
    wall_conf = getattr(info, "wall_draw_confirmed", None)

    # 1. Tường Tầng 1 trên Đà kiềng / Giằng móng cốt ±0.000 (story_index không gian = 0)
    g_beams = resolve_unified_ground_support_beams(info, include_same_elev_ties=True)
    w_cfgs_t1 = lay.get("substructure_v2_walls") if isinstance(lay.get("substructure_v2_walls"), dict) else {}
    z_t1_bot = round(float(z_plinth_m), 3)
    z_t1_cap = float(z_levels[1]) if len(z_levels) > 1 else 3.6
    t1_name = stories[0].name if stories else "Tầng 1"

    for seg in g_beams:
        sk = str(seg.get("seg_key") or "")
        wc = w_cfgs_t1.get(sk) if isinstance(w_cfgs_t1.get(sk), dict) else {}
        th = int(wc.get("thickness_mm", 0) or 0)
        if th <= 0:
            continue
        cust_h = float(wc.get("custom_height_m", 0.0) or 0.0)
        eff_h = round(max(0.3, cust_h), 2) if cust_h > 0.05 else _default_t1_wall_height_pure_m(info, seg)
        z_top = round(min(z_t1_cap, z_t1_bot + eff_h), 3) if cust_h <= 0.05 else round(z_t1_bot + eff_h, 3)
        align_m = str(wc.get("align_mode") or "center").strip().lower()
        bb2d, pts, shift_m, seg_l, ang = _wall_shifted_geometry_2d(
            float(seg["x1_m"]),
            float(seg["y1_m"]),
            float(seg["x2_m"]),
            float(seg["y2_m"]),
            int(seg.get("b_mm", 200) or 200),
            th,
            align_mode=align_m,
        )
        if seg_l < 0.05:
            continue
        bb = (bb2d[0], bb2d[1], z_t1_bot, bb2d[2], bb2d[3], z_top)
        brick_t = str(wc.get("brick_type") or "tuong_gach_ong_xay_vua")
        walls_3d.append(
            {
                "uid": f"WALL-T1-{sk.replace(':', '-')}",
                "group": "wall",
                "wall_kind": "beam_wall",
                "story_index": 0,
                "cad_story_index": -1,
                "name": f"Tường {t1_name} ({seg.get('label', sk)})",
                "category": f"Tường xây {t1_name} (trên Đà kiềng)",
                "dimensions": f"Dày {th} mm • Cao {round(z_top - z_t1_bot, 2):.2f} m • Dài {seg_l:.2f} m",
                "location": f"Trên {seg.get('label', sk)} • Định vị: {_ALIGN_LABELS_VN.get(align_m, 'Vẽ tim')} (lệch {shift_m*1000:+.0f} mm)",
                "level": f"{t1_name} • Cos {z_t1_bot:+.2f} → {z_top:+.2f} m",
                "material": brick_t,
                "note": f"Tường xây trên Đà kiềng cốt ±0.000 • Tỷ lệ cửa {int(round(float(wc.get('opening_ratio', 0.0) or 0.0)*100))}%.",
                "thickness_mm": th,
                "height_m": round(z_top - z_t1_bot, 3),
                "length_m": seg_l,
                "align_mode": align_m,
                "shift_m": shift_m,
                "angle_rad": ang,
                "footprint_xy": pts,
                "cx": round(0.5 * (bb[0] + bb[3]), 3),
                "cy": round(0.5 * (bb[1] + bb[4]), 3),
                "cz": round(0.5 * (bb[2] + bb[5]), 3),
                "bbox": [round(v, 4) for v in bb],
            }
        )

    # 1b. Vách ngăn trên Sàn nền Tầng 1
    for p_idx, pw in enumerate(lay.get("substructure_v2_partition_walls") or []):
        if not isinstance(pw, dict):
            continue
        th = int(pw.get("thickness_mm", 0) or 0)
        if th <= 0:
            continue
        h_pw = float(pw.get("height_m", 0.0) or 0.0)
        if h_pw <= 0.1:
            h_pw = round(max(0.5, (float(stories[0].height_m) if stories else 3.6) - 0.12), 2)
        align_m = str(pw.get("align_mode") or "center").strip().lower()
        bb2d, pts, shift_m, seg_l, ang = _wall_shifted_geometry_2d(
            float(pw.get("x1_m", 0.0) or 0.0),
            float(pw.get("y1_m", 0.0) or 0.0),
            float(pw.get("x2_m", 0.0) or 0.0),
            float(pw.get("y2_m", 0.0) or 0.0),
            th,
            th,
            align_mode=align_m,
        )
        if seg_l < 0.05:
            continue
        z_top = round(0.0 + h_pw, 3)
        bb = (bb2d[0], bb2d[1], 0.0, bb2d[2], bb2d[3], z_top)
        wid = str(pw.get("wall_id") or f"PWT1-{p_idx + 1}")
        walls_3d.append(
            {
                "uid": f"PWALL-T1-{wid}",
                "group": "wall",
                "wall_kind": "partition_wall",
                "story_index": 0,
                "cad_story_index": -1,
                "name": str(pw.get("name") or f"Vách ngăn {t1_name} {p_idx + 1}"),
                "category": f"Vách ngăn trên sàn ({t1_name})",
                "dimensions": f"Dày {th} mm • Cao {h_pw:.2f} m • Dài {seg_l:.2f} m",
                "location": f"Sàn nền {t1_name} • ({float(pw.get('x1_m', 0.0)):.2f},{float(pw.get('y1_m', 0.0)):.2f}) → ({float(pw.get('x2_m', 0.0)):.2f},{float(pw.get('y2_m', 0.0)):.2f}) m",
                "level": f"{t1_name} • Cos +0.00 → +{z_top:.2f} m",
                "material": str(pw.get("brick_type") or "tuong_gach_ong_xay_vua"),
                "note": f"Vách ngăn xây trực tiếp trên sàn nền {t1_name}.",
                "thickness_mm": th,
                "height_m": round(h_pw, 3),
                "length_m": seg_l,
                "align_mode": align_m,
                "shift_m": shift_m,
                "angle_rad": ang,
                "footprint_xy": pts,
                "cx": round(0.5 * (bb[0] + bb[3]), 3),
                "cy": round(0.5 * (bb[1] + bb[4]), 3),
                "cz": round(0.5 * (bb[2] + bb[5]), 3),
                "bbox": [round(v, 4) for v in bb],
            }
        )

    # 2. Tường các tầng trên (s_idx = 0 -> trên dầm Sàn Tầng 2, thuộc không gian Tầng 2 [story_index = 1]; ..., mái = N)
    xs, ys = list(info.grid.x_coords_m), list(info.grid.y_coords_m)
    for s_idx, st_cfg in enumerate(stories):
        if only_drawn:
            if isinstance(wall_conf, dict) and wall_conf:
                if not _is_map_drawn_pure(wall_conf, s_idx):
                    continue
            elif not _is_map_drawn_pure(beam_conf, s_idx):
                continue

        z_base = round(float(z_levels[s_idx + 1]), 3)
        slab_lvl = get_story_slab_level_name(stories, s_idx)
        space_story_idx = s_idx + 1  # Tường trên Sàn T2 nằm trong không gian Tầng 2 (idx=1); trên Sàn Mái -> idx=N
        u_beams = resolve_unified_level_beams(info, s_idx)
        bm_map = {str(b["beam_id"]): b for b in u_beams}
        align_store = lay.get(f"wall_align_s{s_idx}") if isinstance(lay.get(f"wall_align_s{s_idx}"), dict) else {}

        for w in getattr(st_cfg, "walls", None) or []:
            th = int(getattr(w, "thickness_mm", 0) or 0)
            if th <= 0:
                continue
            bid = str(getattr(w, "beam_id", "") or f"B{str(w.direction).upper()}-{w.axis_label}-{w.span_index}")
            bm = bm_map.get(bid)
            if bm is None:
                continue
            is_perim = _is_beam_on_perimeter(info, float(bm["x1_m"]), float(bm["y1_m"]), float(bm["x2_m"]), float(bm["y2_m"]))
            cust_h = float(getattr(w, "custom_height_m", 0.0) or 0.0)
            eff_h = _default_upper_wall_height_pure_m(info, s_idx, int(bm.get("h_mm", 350) or 350), is_perim, cust_h)
            z_top = round(z_base + eff_h, 3)
            align_m = str(align_store.get(str(w.segment_id), "center") or "center").strip().lower()
            bb2d, pts, shift_m, seg_l, ang = _wall_shifted_geometry_2d(
                float(bm["x1_m"]),
                float(bm["y1_m"]),
                float(bm["x2_m"]),
                float(bm["y2_m"]),
                int(bm.get("b_mm", 200) or 200),
                th,
                align_mode=align_m,
            )
            if seg_l < 0.05:
                continue
            bb = (bb2d[0], bb2d[1], z_base, bb2d[2], bb2d[3], z_top)
            walls_3d.append(
                {
                    "uid": f"WALL-S{s_idx + 1}-{w.segment_id}",
                    "group": "wall",
                    "wall_kind": "beam_wall",
                    "story_index": space_story_idx,
                    "cad_story_index": s_idx,
                    "name": f"Tường {slab_lvl} ({bm.get('label', bid)})",
                    "category": f"Tường xây trên dầm ({slab_lvl})",
                    "dimensions": f"Dày {th} mm • Cao {eff_h:.2f} m • Dài {seg_l:.2f} m",
                    "location": f"Trên {bm.get('label', bid)} • Định vị: {_ALIGN_LABELS_VN.get(align_m, 'Vẽ tim')} (lệch {shift_m*1000:+.0f} mm)",
                    "level": f"{slab_lvl} • Cos +{z_base:.2f} → +{z_top:.2f} m",
                    "material": str(getattr(w, "brick_type", "") or "tuong_gach_ong_xay_vua"),
                    "note": f"Tường xây trên dầm {bm.get('label', bid)} ({slab_lvl}) • Tỷ lệ cửa {int(round(float(getattr(w, 'opening_ratio', 0.0) or 0.0)*100))}%.",
                    "thickness_mm": th,
                    "height_m": round(eff_h, 3),
                    "length_m": seg_l,
                    "align_mode": align_m,
                    "shift_m": shift_m,
                    "angle_rad": ang,
                    "footprint_xy": pts,
                    "cx": round(0.5 * (bb[0] + bb[3]), 3),
                    "cy": round(0.5 * (bb[1] + bb[4]), 3),
                    "cz": round(0.5 * (bb[2] + bb[5]), 3),
                    "bbox": [round(v, 4) for v in bb],
                }
            )

        # 2b. Vách ngăn trên sàn tầng trên
        pw_meta = lay.get(f"pwall_meta_s{s_idx}") if isinstance(lay.get(f"pwall_meta_s{s_idx}"), dict) else {}
        for pw in getattr(st_cfg, "slab_partition_walls", None) or []:
            th = int(getattr(pw, "thickness_mm", 0) or 0)
            if th <= 0:
                continue
            pm = pw_meta.get(str(pw.wall_id), {}) if isinstance(pw_meta.get(str(pw.wall_id)), dict) else {}
            if all(k in pm for k in ("x1_m", "y1_m", "x2_m", "y2_m")):
                px1, py1, px2, py2 = float(pm["x1_m"]), float(pm["y1_m"]), float(pm["x2_m"]), float(pm["y2_m"])
            else:
                try:
                    ix, iy = (int(v) for v in str(pw.bay_key).split("-"))
                except Exception:
                    ix, iy = 0, 0
                ix = max(0, min(ix, len(xs) - 2))
                iy = max(0, min(iy, len(ys) - 2))
                off = max(0.08, min(0.92, float(getattr(pw, "offset_ratio", 0.5) or 0.5)))
                wlen = max(0.4, float(getattr(pw, "length_m", 2.0) or 2.0))
                if str(getattr(pw, "orientation", "X") or "X").upper() == "X":
                    ym = ys[iy] + off * (ys[iy + 1] - ys[iy])
                    xm = 0.5 * (xs[ix] + xs[ix + 1])
                    eff = min(wlen, max(0.4, xs[ix + 1] - xs[ix]))
                    px1, py1, px2, py2 = xm - 0.5 * eff, ym, xm + 0.5 * eff, ym
                else:
                    xm = xs[ix] + off * (xs[ix + 1] - xs[ix])
                    ym = 0.5 * (ys[iy] + ys[iy + 1])
                    eff = min(wlen, max(0.4, ys[iy + 1] - ys[iy]))
                    px1, py1, px2, py2 = xm, ym - 0.5 * eff, xm, ym + 0.5 * eff

            h_pw = round(max(0.3, float(getattr(pw, "height_m", 3.0) or 3.0)), 2)
            align_m = str(pm.get("align_mode") or "center").strip().lower()
            bb2d, pts, shift_m, seg_l, ang = _wall_shifted_geometry_2d(px1, py1, px2, py2, th, th, align_mode=align_m)
            if seg_l < 0.05:
                continue
            z_top = round(z_base + h_pw, 3)
            bb = (bb2d[0], bb2d[1], z_base, bb2d[2], bb2d[3], z_top)
            walls_3d.append(
                {
                    "uid": f"PWALL-S{s_idx + 1}-{pw.wall_id}",
                    "group": "wall",
                    "wall_kind": "partition_wall",
                    "story_index": space_story_idx,
                    "cad_story_index": s_idx,
                    "name": f"{pw.name} ({slab_lvl})",
                    "category": f"Vách ngăn trên sàn ({slab_lvl})",
                    "dimensions": f"Dày {th} mm • Cao {h_pw:.2f} m • Dài {seg_l:.2f} m",
                    "location": f"Ô sàn {pw.bay_key} • ({px1:.2f},{py1:.2f}) → ({px2:.2f},{py2:.2f}) m",
                    "level": f"{slab_lvl} • Cos +{z_base:.2f} → +{z_top:.2f} m",
                    "material": str(getattr(pw, "brick_type", "") or "tuong_gach_ong_xay_vua"),
                    "note": f"Vách ngăn xây trực tiếp trên bản sàn {slab_lvl}.",
                    "thickness_mm": th,
                    "height_m": round(h_pw, 3),
                    "length_m": seg_l,
                    "align_mode": align_m,
                    "shift_m": shift_m,
                    "angle_rad": ang,
                    "footprint_xy": pts,
                    "cx": round(0.5 * (bb[0] + bb[3]), 3),
                    "cy": round(0.5 * (bb[1] + bb[4]), 3),
                    "cz": round(0.5 * (bb[2] + bb[5]), 3),
                    "bbox": [round(v, 4) for v in bb],
                }
            )

    return walls_3d


def _classify_beam_kind_pure(bm: Dict[str, Any]) -> str:
    btype = str(bm.get("beam_type") or "").strip().lower()
    lbl = str(bm.get("label") or "").strip().upper()
    bid = str(bm.get("beam_id") or "").strip().upper()
    if "console" in btype or lbl.startswith("DCX"):
        return "beam_console"
    if "môi" in btype or "moi" in btype or lbl.startswith("DM") or bid.endswith("-EDGE"):
        return "beam_edge"
    if bool(bm.get("is_secondary", False)) or "phụ" in btype or lbl.startswith("DP"):
        return "beam_secondary"
    return "beam_main"


def build_unified_3d_analytical_model(
    info: Any,
    z_levels: List[float],
    z_top_f: float,
    z_plinth_m: float = 0.0,
    only_drawn: bool = False,
) -> Dict[str, Any]:
    """Dựng dữ liệu Sơ đồ tính Analytical 3D (nút khung + tim thanh + độ lệch tâm ecc_mm) từ SSOT."""
    from models.substructure_model import (
        get_or_sync_substructure_config,
        resolve_substructure_beams,
        sync_foundation_depth_with_neck,
    )

    xs = [float(v) for v in info.grid.x_coords_m]
    ys = [float(v) for v in info.grid.y_coords_m]
    x_labels = list(info.grid.x_labels)
    y_labels = list(info.grid.y_labels)
    stories = getattr(info, "stories", None) or []

    bm_cfg = getattr(info, "basement", None)
    has_bm = bool(bm_cfg is not None and getattr(bm_cfg, "enabled", False))
    bm_ch = max(1.80, round(float(getattr(bm_cfg, "clear_height_m", 2.40) or 2.40), 3)) if has_bm else 0.0
    neck_h = sync_foundation_depth_with_neck(info)
    beam_conf = getattr(info, "beam_draw_confirmed", None)

    nodes: List[Dict[str, Any]] = []
    members: List[Dict[str, Any]] = []
    node_map: Dict[Tuple[int, int, int], str] = {}

    def _add_node(x: float, y: float, z: float, kind: str, story_index: int, label: str = "") -> str:
        key = (int(round(x * 1000)), int(round(y * 1000)), int(round(z * 1000)))
        if key in node_map:
            return node_map[key]
        nid = f"N{len(nodes) + 1}"
        node_map[key] = nid
        nodes.append(
            {
                "id": nid,
                "x": round(x, 4),
                "y": round(y, 4),
                "z": round(z, 4),
                "kind": kind,
                "story_index": int(story_index),
                "label": label or nid,
            }
        )
        return nid

    # 1. Cột thân & Cổ móng / Cột hầm
    for s_idx, st_cfg in enumerate(stories):
        if only_drawn and not _is_col_drawn_pure(info, s_idx):
            continue
        z0, z1 = float(z_levels[s_idx]), float(z_levels[s_idx + 1])
        for x, xl in zip(xs, x_labels):
            for y, yl in zip(ys, y_labels):
                ax = make_column_axis_id(xl, yl)
                if hasattr(info, "is_column_active") and not info.is_column_active(ax, story_index=s_idx):
                    continue
                cb, ch = info.get_column_section_mm(st_cfg, ax)
                pl_c = resolve_column_placement(info, ax, int(cb), int(ch), use_eccentric=True, story_index=s_idx)
                xc, yc = float(pl_c["x_center_m"]), float(pl_c["y_center_m"])
                _add_node(xc, yc, z0, "base" if s_idx == 0 else "joint", s_idx, f"C{ax}-B{s_idx + 1}")
                _add_node(xc, yc, z1, "joint", s_idx, f"C{ax}-T{s_idx + 1}")
                members.append(
                    {
                        "uid": f"COL-{ax}-S{s_idx + 1}",
                        "kind": "col",
                        "story_index": s_idx,
                        "p0": [round(xc, 4), round(yc, 4), round(z0, 4)],
                        "p1": [round(xc, 4), round(yc, 4), round(z1, 4)],
                        "section_label": f"{cb}×{ch}",
                        "ecc_mm": [round((xc - x) * 1000.0, 1), round((yc - y) * 1000.0, 1)],
                    }
                )

    if neck_h > 1e-4:
        z_bot_nk = -bm_ch if has_bm else float(z_top_f)
        t1_s = stories[0] if stories else None
        for x, xl in zip(xs, x_labels):
            for y, yl in zip(ys, y_labels):
                ax = make_column_axis_id(xl, yl)
                if hasattr(info, "is_column_active") and not info.is_column_active(ax, story_index=(-1 if has_bm else 0)):
                    continue
                cb, ch = info.get_basement_column_section_mm(ax) if has_bm else (info.get_column_section_mm(t1_s, ax) if t1_s else (220, 300))
                pl_c = resolve_column_placement(info, ax, int(cb), int(ch), use_eccentric=True)
                xc, yc = float(pl_c["x_center_m"]), float(pl_c["y_center_m"])
                _add_node(xc, yc, z_bot_nk, "support", -1, f"SUP-{ax}")
                _add_node(xc, yc, 0.0, "base", -1, f"C{ax}-0")
                members.append(
                    {
                        "uid": f"CH-{ax}" if has_bm else f"NECK-{ax}",
                        "kind": "neck",
                        "story_index": -1,
                        "p0": [round(xc, 4), round(yc, 4), round(z_bot_nk, 4)],
                        "p1": [round(xc, 4), round(yc, 4), 0.0],
                        "section_label": f"{cb}×{ch}",
                        "ecc_mm": [round((xc - x) * 1000.0, 1), round((yc - y) * 1000.0, 1)],
                    }
                )

    # 2. Dầm thân (đọc trực tiếp từ SSOT unified_cad_scene)
    for s_idx, _st_cfg in enumerate(stories):
        if only_drawn and not _is_map_drawn_pure(beam_conf, s_idx):
            continue
        z_top = float(z_levels[s_idx + 1])
        u_beams = resolve_unified_level_beams(info, s_idx)
        for b_idx, bm in enumerate(u_beams):
            z_cl = round(z_top - max(0.10, float(bm["h_mm"]) / 2000.0), 4)
            x1, y1, x2, y2 = float(bm["x1_m"]), float(bm["y1_m"]), float(bm["x2_m"]), float(bm["y2_m"])
            x1r, y1r = float(bm["x1_raw_m"]), float(bm["y1_raw_m"])
            _add_node(x1, y1, z_cl, "joint", s_idx)
            _add_node(x2, y2, z_cl, "joint", s_idx)
            members.append(
                {
                    "uid": f"BM-S{s_idx + 1}-{b_idx}-{bm['beam_id']}",
                    "kind": _classify_beam_kind_pure(bm),
                    "story_index": s_idx,
                    "p0": [round(x1, 4), round(y1, 4), z_cl],
                    "p1": [round(x2, 4), round(y2, 4), z_cl],
                    "section_label": f"{bm['b_mm']}×{bm['h_mm']}",
                    "ecc_mm": [round((x1 - x1r) * 1000.0, 1), round((y1 - y1r) * 1000.0, 1)],
                }
            )

    # 3. Đà kiềng & Giằng móng (SSOT unified_cad_scene)
    sub_cfg = get_or_sync_substructure_config(info)
    resolved_sub = resolve_substructure_beams(sub_cfg, neck_column_height_m=neck_h)
    for pb in resolved_sub.active_plinth_beams:
        g = resolve_unified_plinth_beam_geometry(info, pb)
        z_cl = round(float(z_plinth_m) - max(0.08, float(pb.h_mm) / 2000.0), 4)
        _add_node(float(g["x1_m"]), float(g["y1_m"]), z_cl, "base", -1)
        _add_node(float(g["x2_m"]), float(g["y2_m"]), z_cl, "base", -1)
        members.append(
            {
                "uid": f"DK-{pb.segment_id}",
                "kind": "plinth",
                "story_index": -1,
                "p0": [float(g["x1_m"]), float(g["y1_m"]), z_cl],
                "p1": [float(g["x2_m"]), float(g["y2_m"]), z_cl],
                "section_label": f"{int(pb.b_mm)}×{int(pb.h_mm)}",
                "ecc_mm": [
                    round((float(g["x1_m"]) - float(g["x1_raw_m"])) * 1000.0, 1),
                    round((float(g["y1_m"]) - float(g["y1_raw_m"])) * 1000.0, 1),
                ],
            }
        )
    for tb in resolved_sub.active_tie_beams:
        g = resolve_unified_plinth_beam_geometry(info, tb)
        z_cl = round(float(resolved_sub.z_tie_m) - max(0.08, float(tb.h_mm) / 2000.0), 4)
        _add_node(float(g["x1_m"]), float(g["y1_m"]), z_cl, "support", -2)
        _add_node(float(g["x2_m"]), float(g["y2_m"]), z_cl, "support", -2)
        members.append(
            {
                "uid": f"GM-{tb.pair_id}",
                "kind": "tie",
                "story_index": -2,
                "p0": [float(g["x1_m"]), float(g["y1_m"]), z_cl],
                "p1": [float(g["x2_m"]), float(g["y2_m"]), z_cl],
                "section_label": f"{int(tb.b_mm)}×{int(tb.h_mm)}",
                "ecc_mm": [
                    round((float(g["x1_m"]) - float(g["x1_raw_m"])) * 1000.0, 1),
                    round((float(g["y1_m"]) - float(g["y1_raw_m"])) * 1000.0, 1),
                ],
            }
        )

    return {
        "nodes": nodes,
        "members": members,
    }


def build_3d_stories_metadata(
    info: Any,
    z_levels: List[float],
    neck_h_m: float,
    z_bot_f: float,
    has_roof_walls: bool = False,
) -> List[Dict[str, Any]]:
    """Dựng danh sách tầng chuẩn hóa cho bộ lọc Cô lập tầng & Thanh trượt Mặt cắt Z (Đợt 109B)."""
    stories = getattr(info, "stories", None) or []
    first_st = stories[0].name if stories else "Tầng 1"
    bm_cfg = getattr(info, "basement", None)
    has_bm = bool(bm_cfg is not None and getattr(bm_cfg, "enabled", False))
    neck_lbl = (
        ("Bán hầm" if str(getattr(bm_cfg, "mode", "ban_ham")) == "ban_ham" else "Tầng hầm")
        if has_bm
        else "Cổ móng & Cốt ±0.000"
    )
    meta: List[Dict[str, Any]] = [
        {
            "story_index": -2,
            "code": "SUB",
            "label": "Phần ngầm (Móng • Cọc • Giằng móng)",
            "z_min": round(float(z_bot_f), 3),
            "z_max": round(-float(neck_h_m), 3),
        },
        {
            "story_index": -1,
            "code": "DATUM",
            "label": f"{neck_lbl} (Đà kiềng • Sàn nền {first_st})",
            "z_min": round(-float(neck_h_m), 3),
            "z_max": 0.0,
        },
    ]
    for s_idx, st_cfg in enumerate(stories):
        z0 = round(float(z_levels[s_idx]), 3)
        z1 = round(float(z_levels[s_idx + 1]), 3)
        slab_lvl = get_story_slab_level_name(stories, s_idx)
        meta.append(
            {
                "story_index": s_idx,
                "code": f"S{s_idx + 1}",
                "label": f"{st_cfg.name} → {slab_lvl} (+{z0:.2f} → +{z1:.2f}m)",
                "z_min": z0,
                "z_max": z1,
            }
        )
    if has_roof_walls and z_levels:
        z_r = round(float(z_levels[-1]), 3)
        meta.append(
            {
                "story_index": len(stories),
                "code": "ROOF_PARAPET",
                "label": f"Tầng Mái — Tường chắn mái (+{z_r:.2f}m)",
                "z_min": z_r,
                "z_max": round(z_r + 1.5, 3),
            }
        )
    return meta


def _infer_element_story_index(el: Dict[str, Any], z_levels: List[float]) -> int:
    """Suy luận chính xác story_index cho từng phần tử catalog 3D theo uid, group và cao độ Z."""
    if isinstance(el.get("story_index"), int):
        return int(el["story_index"])
    uid = str(el.get("uid") or "").upper()
    grp = str(el.get("group") or "").lower()

    if grp in ("fnd", "tie") or uid.startswith(("FND-", "GM-", "PIT-", "ELEV-PIT")):
        return -2
    if grp in ("neck", "plinth", "slab1") or uid.startswith(("NECK-", "CH-", "DK-", "SLAB-T1-", "BSM-")):
        return -1

    m = re.search(r"-S(\d+)(?:-|$)", uid)
    if m:
        s_num = int(m.group(1))
        if s_num >= 1:
            return s_num - 1

    # Fallback theo cao độ trọng tâm cz
    cz = float(el.get("cz", 0.0) or 0.0)
    if cz < -0.05:
        return -1
    for i in range(len(z_levels) - 1):
        if z_levels[i] - 0.15 <= cz <= z_levels[i + 1] + 0.15:
            return i
    return max(0, len(z_levels) - 2)


def tag_catalog_story_indices(
    info: Any,
    catalog: List[Dict[str, Any]],
    z_levels: List[float],
) -> None:
    """Gắn story_index và story_label chuẩn hóa cho 100% cấu kiện trong catalog 3D."""
    stories = getattr(info, "stories", None) or []
    for el in catalog:
        s_idx = _infer_element_story_index(el, z_levels)
        el["story_index"] = int(s_idx)
        if s_idx == -2:
            el["story_label"] = "Phần ngầm (Móng & Giằng)"
        elif s_idx == -1:
            el["story_label"] = "Cổ móng / Cốt ±0.000"
        elif 0 <= s_idx < len(stories):
            el["story_label"] = str(stories[s_idx].name)
        else:
            el["story_label"] = "Tầng Mái"


def build_unified_3d_extension_payload(
    info: Any,
    catalog: List[Dict[str, Any]],
    z_levels: List[float],
    neck_h_m: float,
    z_top_f: float,
    z_bot_f: float,
    z_plinth_m: float = 0.0,
    only_drawn: bool = False,
) -> Dict[str, Any]:
    """Đóng gói toàn bộ dữ liệu 3D hợp nhất SSOT (tường, analytical, stories_meta, bounds) vào scene_payload."""
    walls_3d = build_unified_3d_walls(info, z_levels, z_plinth_m=z_plinth_m, only_drawn=only_drawn)
    analytical_3d = build_unified_3d_analytical_model(
        info,
        z_levels,
        z_top_f=z_top_f,
        z_plinth_m=z_plinth_m,
        only_drawn=only_drawn,
    )
    n_st = len(getattr(info, "stories", None) or [])
    has_roof_walls = any(int(w["story_index"]) >= n_st for w in walls_3d)
    stories_meta = build_3d_stories_metadata(
        info,
        z_levels,
        neck_h_m=neck_h_m,
        z_bot_f=z_bot_f,
        has_roof_walls=has_roof_walls,
    )

    all_bbs = [el["bbox"] for el in catalog if isinstance(el.get("bbox"), (list, tuple)) and len(el["bbox"]) == 6]
    all_bbs.extend(w["bbox"] for w in walls_3d)
    if all_bbs:
        bounds = {
            "x_min": round(min(b[0] for b in all_bbs), 3),
            "y_min": round(min(b[1] for b in all_bbs), 3),
            "z_min": round(min(b[2] for b in all_bbs), 3),
            "x_max": round(max(b[3] for b in all_bbs), 3),
            "y_max": round(max(b[4] for b in all_bbs), 3),
            "z_max": round(max(b[5] for b in all_bbs), 3),
        }
    else:
        bounds = {"x_min": 0.0, "y_min": 0.0, "z_min": round(z_bot_f, 3), "x_max": 4.5, "y_max": 12.0, "z_max": round(z_levels[-1] if z_levels else 10.0, 3)}

    return {
        "ssot_source": "core.geometry.unified_cad_scene",
        "stories_meta": stories_meta,
        "walls": walls_3d,
        "analytical_3d": analytical_3d,
        "bounds": bounds,
        "stats": {
            "n_catalog": len(catalog),
            "n_walls": len(walls_3d),
            "n_nodes": len(analytical_3d["nodes"]),
            "n_members": len(analytical_3d["members"]),
        },
    }
