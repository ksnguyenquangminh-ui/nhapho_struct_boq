"""Trích xuất chỉ-đọc Hình học Kết cấu & Tường đúng tầng từ ProjectInfo sang MEP (SSOT 1-1).

Thuần Python (0 import streamlit, 0 import ui, tuyệt đối không mutate ProjectInfo).
Quy ước ánh xạ tầng chuẩn giữa Bước 1 Kết cấu và MEP:
- story_index = 0 (Tầng 1): Sàn từ `ground_floor_slab`, Tường từ `substructure_v2_walls` (cốt ±0.000).
- story_index = k (1..N-1, Tầng 2..N): Sàn, Ban công 4 phía & Tường từ `stories[k - 1]`.
- story_index = N (Sân thượng / Tầng Mái, khi `stories[N - 1].is_roof=True` có ô sử dụng):
  Sàn, Ban công & Tường lan can/tum từ `stories[N - 1]`.
"""

from __future__ import annotations

import logging

from typing import Any, Dict, List, Tuple

logger = logging.getLogger(__name__)


def _resolve_t1_ground_walls_readonly(
    info: Any,
    xs: List[float],
    ys: List[float],
    x_labels: List[str],
    y_labels: List[str],
) -> List[Dict[str, Any]]:
    """Đọc tường xây Tầng 1 từ `soil.foundation_layout['substructure_v2_walls']` (không mutate info)."""
    soil = getattr(info, "soil", None)
    flay = getattr(soil, "foundation_layout", None)
    if not isinstance(flay, dict):
        return []
    raw_walls = flay.get("substructure_v2_walls")
    if not isinstance(raw_walls, dict) or not raw_walls:
        return []

    # Dựng bảng tọa độ các đoạn đà kiềng / giằng móng từ substructure_v2 nếu có
    seg_coords: Dict[str, Tuple[float, float, float, float]] = {}
    sub_v2 = flay.get("substructure_v2")
    if isinstance(sub_v2, dict):
        for pb in sub_v2.get("plinth_beams") or []:
            if isinstance(pb, dict) and pb.get("segment_id"):
                try:
                    seg_coords[f"DK:{pb['segment_id']}"] = (
                        float(pb["x1_m"]), float(pb["y1_m"]), float(pb["x2_m"]), float(pb["y2_m"])
                    )
                except (KeyError, TypeError, ValueError) as exc:
                    logger.debug('Bỏ qua đoạn móng lỗi tọa độ: %s', exc)
                    continue
        for tb in sub_v2.get("tie_beams") or []:
            if isinstance(tb, dict) and tb.get("pair_id"):
                try:
                    seg_coords[f"GM:{tb['pair_id']}"] = (
                        float(tb["x1_m"]), float(tb["y1_m"]), float(tb["x2_m"]), float(tb["y2_m"])
                    )
                except (KeyError, TypeError, ValueError) as exc:
                    logger.debug('Bỏ qua đoạn móng lỗi tọa độ: %s', exc)
                    continue

    # Bổ sung ánh xạ theo lưới trục chuẩn cho mọi mã đoạn DK/GM có dạng trục
    x_map = {str(lbl): float(v) for lbl, v in zip(x_labels, xs)}
    y_map = {str(lbl): float(v) for lbl, v in zip(y_labels, ys)}
    node_xy: Dict[str, Tuple[float, float]] = {}
    for xl, xv in x_map.items():
        for yl, yv in y_map.items():
            node_xy[f"{xl}-{yl}"] = (xv, yv)

    walls_t1: List[Dict[str, Any]] = []
    for sk, wcfg in raw_walls.items():
        if not isinstance(wcfg, dict):
            continue
        th = int(wcfg.get("thickness_mm", 0) or 0)
        if th <= 0:
            continue
        coords = seg_coords.get(str(sk))
        if coords is None:
            # Thử phân tích định dạng DK:X-A-0 / DK:1-A_2-A
            body = str(sk).split(":", 1)[-1]
            if "_" in body:
                p_a, p_b = body.split("_", 1)
                if p_a in node_xy and p_b in node_xy:
                    coords = (*node_xy[p_a], *node_xy[p_b])
            elif body.startswith(("X-", "Y-")):
                parts = body.split("-")
                if len(parts) >= 3:
                    d_dir, ax_lbl = parts[0], parts[1]
                    try:
                        sp_i = int(parts[2])
                    except ValueError:
                        sp_i = -1
                    if d_dir == "X" and ax_lbl in y_map and 0 <= sp_i < len(xs) - 1:
                        coords = (xs[sp_i], y_map[ax_lbl], xs[sp_i + 1], y_map[ax_lbl])
                    elif d_dir == "Y" and ax_lbl in x_map and 0 <= sp_i < len(ys) - 1:
                        coords = (x_map[ax_lbl], ys[sp_i], x_map[ax_lbl], ys[sp_i + 1])
        if coords is None:
            continue
        x0, y0, x1, y1 = coords
        walls_t1.append(
            {
                "story_index": 0,
                "kind": "ground_wall",
                "x0_m": round(x0, 3),
                "y0_m": round(y0, 3),
                "x1_m": round(x1, 3),
                "y1_m": round(y1, 3),
                "thickness_mm": th,
                "opening_ratio": round(float(wcfg.get("opening_ratio", 0.0) or 0.0), 2),
            }
        )
    return walls_t1


def extract_structure_walls_synced(info: Any) -> List[Dict[str, Any]]:
    """Trích xuất tường đúng tầng: Tầng 1 từ `substructure_v2_walls`, Tầng k+2 từ `stories[k]`."""
    walls_out: List[Dict[str, Any]] = []
    grid = getattr(info, "grid", None)
    xs = [float(v) for v in (getattr(grid, "x_coords_m", None) or [0.0, 5.0])]
    ys = [float(v) for v in (getattr(grid, "y_coords_m", None) or [0.0, 4.0, 8.0, 12.0, 16.0])]
    x_labels = list(getattr(grid, "x_labels", None) or [str(i + 1) for i in range(len(xs))])
    y_labels = list(getattr(grid, "y_labels", None) or [chr(65 + i) for i in range(len(ys))])
    x_idx_map = {str(lbl): idx for idx, lbl in enumerate(x_labels)}
    y_idx_map = {str(lbl): idx for idx, lbl in enumerate(y_labels)}

    # 1. Tường Tầng 1 (story_index = 0)
    t1_walls = _resolve_t1_ground_walls_readonly(info, xs, ys, x_labels, y_labels)
    if t1_walls:
        walls_out.extend(t1_walls)
    else:
        # Dự phòng tường bao ngoài 200mm khi người dùng chưa bấm khởi tạo tường Tầng 1
        x_min, x_max, y_min, y_max = xs[0], xs[-1], ys[0], ys[-1]
        for x0, y0, x1, y1, op in (
            (x_min, y_min, x_max, y_min, 0.40),
            (x_min, y_max, x_max, y_max, 0.0),
            (x_min, y_min, x_min, y_max, 0.0),
            (x_max, y_min, x_max, y_max, 0.0),
        ):
            walls_out.append(
                {
                    "story_index": 0,
                    "kind": "ground_wall_default",
                    "x0_m": round(x0, 3),
                    "y0_m": round(y0, 3),
                    "x1_m": round(x1, 3),
                    "y1_m": round(y1, 3),
                    "thickness_mm": 200,
                    "opening_ratio": op,
                }
            )

    # 2. Tường xây trên Sàn Tầng 2..Mái (`stories[s_idx]` -> tường của tầng `s_idx + 1`)
    stories = list(getattr(info, "stories", None) or [])
    for s_idx, st_cfg in enumerate(stories):
        target_story_idx = s_idx + 1
        for w in (getattr(st_cfg, "walls", None) or []):
            th = int(getattr(w, "thickness_mm", 0) or 0)
            if th <= 0:
                continue
            d = str(getattr(w, "direction", "X") or "X").upper()
            ax = str(getattr(w, "axis_label", "") or "")
            sp_i = int(getattr(w, "span_index", 0) or 0)
            if d == "X":
                iy = y_idx_map.get(ax, 0)
                if 0 <= sp_i < len(xs) - 1 and 0 <= iy < len(ys):
                    x0, y0, x1, y1 = xs[sp_i], ys[iy], xs[sp_i + 1], ys[iy]
                else:
                    continue
            else:
                ix = x_idx_map.get(ax, 0)
                if 0 <= ix < len(xs) and 0 <= sp_i < len(ys) - 1:
                    x0, y0, x1, y1 = xs[ix], ys[sp_i], xs[ix], ys[sp_i + 1]
                else:
                    continue
            walls_out.append(
                {
                    "story_index": target_story_idx,
                    "kind": "beam_wall",
                    "x0_m": round(x0, 3),
                    "y0_m": round(y0, 3),
                    "x1_m": round(x1, 3),
                    "y1_m": round(y1, 3),
                    "thickness_mm": th,
                    "opening_ratio": round(float(getattr(w, "opening_ratio", 0.0) or 0.0), 2),
                }
            )
        for pw in (getattr(st_cfg, "slab_partition_walls", None) or []):
            bk = str(getattr(pw, "bay_key", "0-0") or "0-0")
            try:
                ix_p, iy_p = (int(v) for v in bk.split("-"))
            except ValueError:
                continue
            if not (0 <= ix_p < len(xs) - 1 and 0 <= iy_p < len(ys) - 1):
                continue
            ori = str(getattr(pw, "orientation", "X") or "X").upper()
            off = max(0.15, min(0.85, float(getattr(pw, "offset_ratio", 0.5) or 0.5)))
            bx0, bx1 = xs[ix_p], xs[ix_p + 1]
            by0, by1 = ys[iy_p], ys[iy_p + 1]
            if ori == "X":
                yy = by0 + off * (by1 - by0)
                x0, y0, x1, y1 = bx0, yy, bx1, yy
            else:
                xx = bx0 + off * (bx1 - bx0)
                x0, y0, x1, y1 = xx, by0, xx, by1
            walls_out.append(
                {
                    "story_index": target_story_idx,
                    "kind": "partition_wall",
                    "bay_key": bk,
                    "name": str(getattr(pw, "name", "Tường ngăn") or "Tường ngăn"),
                    "x0_m": round(x0, 3),
                    "y0_m": round(y0, 3),
                    "x1_m": round(x1, 3),
                    "y1_m": round(y1, 3),
                    "thickness_mm": int(getattr(pw, "thickness_mm", 100) or 100),
                }
            )
    return walls_out


def extract_structure_geometry_snapshot(info: Any) -> Dict[str, Any]:
    """Chụp hình học 3D thực tế của Sơ bộ toàn nhà (cột, dầm, ô sàn trừ ô trống, ban công 4 phía, lỗ mở)."""
    from core.geometry.layout_resolver import resolve_beam_placement, resolve_column_placement
    from core.room_function_catalog import get_room_function_label
    from models.project_model import make_column_axis_id

    grid = getattr(info, "grid", None)
    xs = [float(v) for v in (getattr(grid, "x_coords_m", None) or [0.0, 5.0])]
    ys = [float(v) for v in (getattr(grid, "y_coords_m", None) or [0.0, 4.0, 8.0, 12.0, 16.0])]
    x_labels = list(getattr(grid, "x_labels", None) or [str(i + 1) for i in range(len(xs))])
    y_labels = list(getattr(grid, "y_labels", None) or [chr(65 + i) for i in range(len(ys))])
    stories = list(getattr(info, "stories", None) or [])
    n_x, n_y = max(1, len(xs) - 1), max(1, len(ys) - 1)
    width_m = round(xs[-1] - xs[0], 3)
    length_m = round(ys[-1] - ys[0], 3)

    z_levels: List[float] = [0.0]
    for st_cfg in stories:
        z_levels.append(round(z_levels[-1] + max(2.2, float(getattr(st_cfg, "height_m", 3.3) or 3.3)), 3))

    bm = getattr(info, "basement", None)
    has_bm = bool(bm is not None and getattr(bm, "enabled", False))
    bm_h = round(max(1.8, float(getattr(bm, "clear_height_m", getattr(bm, "depth_m", 2.6)) or 2.6)), 3) if has_bm else 0.0

    soil = getattr(info, "soil", None)
    flay = getattr(soil, "foundation_layout", None)
    gslab = flay.get("ground_floor_slab") if isinstance(flay, dict) else None
    pre = getattr(info, "preliminary", None)
    def_slab_h = round(float(getattr(pre, "slab_h_mm", 120) or 120) / 1000.0, 3)

    slabs: List[Dict[str, Any]] = []
    columns: List[Dict[str, Any]] = []
    beams: List[Dict[str, Any]] = []
    openings: List[Dict[str, Any]] = []

    # 1. Ô sàn tầng hầm (nếu có)
    if has_bm:
        slabs.append(
            {
                "story": -1,
                "bay_key": "BM-ALL",
                "x0": 0.0, "y0": 0.0, "x1": width_m, "y1": length_m,
                "z0": round(-bm_h, 3), "thick": 0.25, "kind": "basement",
                "label": "Sàn Tầng hầm",
            }
        )

    # 2. Ô Sàn Tầng 1 (cốt ±0.000)
    g_modes = (gslab.get("bay_modes") or {}) if isinstance(gslab, dict) else {}
    g_funcs = (gslab.get("bay_functions") or {}) if isinstance(gslab, dict) else {}
    g_hs = (gslab.get("bay_thickness_mm") or {}) if isinstance(gslab, dict) else {}
    for ix in range(n_x):
        for iy in range(n_y):
            kb = f"{ix}-{iy}"
            md = str(g_modes.get(kb, "Sàn chính") or "Sàn chính")
            if md == "Trống":
                continue
            th_m = round(max(0.08, float(g_hs.get(kb, 100) or 100) / 1000.0), 3)
            slabs.append(
                {
                    "story": 0,
                    "bay_key": kb,
                    "x0": round(xs[ix] - xs[0], 3), "y0": round(ys[iy] - ys[0], 3),
                    "x1": round(xs[ix + 1] - xs[0], 3), "y1": round(ys[iy + 1] - ys[0], 3),
                    "z0": 0.0, "thick": th_m, "kind": "slab",
                    "label": get_room_function_label(g_funcs.get(kb, "phong_khach")),
                }
            )

    # 3. Ô Sàn, Ban công 4 phía, Cột, Dầm & Lỗ mở của từng tầng stories[0..N-1]
    for s_idx, st_cfg in enumerate(stories):
        z_bot = z_levels[s_idx]
        z_top = z_levels[s_idx + 1]
        slab_story_idx = s_idx + 1  # stories[0] mang sàn Tầng 2 (story_index=1), ..., stories[N-1] mang Sàn Mái (N)

        # 3a. Ô sàn (bỏ qua Trống)
        b_modes = getattr(st_cfg, "bay_modes", None) or {}
        b_funcs = getattr(st_cfg, "bay_functions", None) or {}
        b_hs = getattr(st_cfg, "bay_thickness_mm", None) or {}
        for ix in range(n_x):
            for iy in range(n_y):
                kb = f"{ix}-{iy}"
                md = info.get_bay_mode(st_cfg, ix, iy) if hasattr(info, "get_bay_mode") else str(b_modes.get(kb, "Sàn chính") or "Sàn chính")
                if md == "Trống":
                    continue
                th_m = round(max(0.08, float(b_hs.get(kb, def_slab_h * 1000) or (def_slab_h * 1000)) / 1000.0), 3)
                slabs.append(
                    {
                        "story": slab_story_idx,
                        "bay_key": kb,
                        "x0": round(xs[ix] - xs[0], 3), "y0": round(ys[iy] - ys[0], 3),
                        "x1": round(xs[ix + 1] - xs[0], 3), "y1": round(ys[iy + 1] - ys[0], 3),
                        "z0": z_top, "thick": th_m, "kind": "roof" if st_cfg.is_roof else "slab",
                        "label": get_room_function_label(b_funcs.get(kb, "phong_ngu")),
                    }
                )

        # 3b. Ban công 4 phía (Trước/Sau/Trái/Phải)
        f_bc = float(getattr(st_cfg, "front_cantilever_m", 0.0) or 0.0)
        r_bc = float(getattr(st_cfg, "rear_cantilever_m", 0.0) or 0.0)
        l_bc = float(getattr(st_cfg, "left_cantilever_m", 0.0) or 0.0)
        rt_bc = float(getattr(st_cfg, "right_cantilever_m", 0.0) or 0.0)
        for bc_key, x0, y0, x1, y1 in (
            ("BC-FRONT", 0.0, -f_bc, width_m, 0.0) if f_bc > 0.05 else ("", 0, 0, 0, 0),
            ("BC-REAR", 0.0, length_m, width_m, length_m + r_bc) if r_bc > 0.05 else ("", 0, 0, 0, 0),
            ("BC-LEFT", -l_bc, 0.0, 0.0, length_m) if l_bc > 0.05 else ("", 0, 0, 0, 0),
            ("BC-RIGHT", width_m, 0.0, width_m + rt_bc, length_m) if rt_bc > 0.05 else ("", 0, 0, 0, 0),
        ):
            if bc_key:
                slabs.append(
                    {
                        "story": slab_story_idx,
                        "bay_key": bc_key,
                        "x0": round(x0, 3), "y0": round(y0, 3),
                        "x1": round(x1, 3), "y1": round(y1, 3),
                        "z0": z_top, "thick": 0.12, "kind": "balcony",
                        "label": get_room_function_label(b_funcs.get(bc_key, "ban_cong")),
                    }
                )

        # 3c. Lỗ mở giếng trời / thông tầng cục bộ
        for op in (getattr(st_cfg, "slab_openings", None) or []):
            try:
                openings.append(
                    {
                        "story": slab_story_idx,
                        "bay_key": str(getattr(op, "bay_key", "")),
                        "w_m": float(getattr(op, "width_x_m", 1.0) or 1.0),
                        "l_m": float(getattr(op, "length_y_m", 1.0) or 1.0),
                    }
                )
            except (TypeError, ValueError) as exc:
                logger.debug('Bỏ qua lỗ mở sàn không hợp lệ: %s', exc)
                continue

        # 3d. Cột thực tế của đợt cột `s_idx` (từ z_bot đến z_top)
        for ix, xl in enumerate(x_labels):
            for iy, yl in enumerate(y_labels):
                ax = make_column_axis_id(xl, yl)
                if hasattr(info, "is_column_active") and not info.is_column_active(ax, story_index=s_idx):
                    continue
                cb, ch = info.get_column_section_mm(st_cfg, ax) if hasattr(info, "get_column_section_mm") else (220, 300)
                try:
                    pl_c = resolve_column_placement(info, ax, cb, ch, use_eccentric=True, story_index=s_idx)
                    cx0, cy0, cx1, cy1 = pl_c["x0_m"] - xs[0], pl_c["y0_m"] - ys[0], pl_c["x1_m"] - xs[0], pl_c["y1_m"] - ys[0]
                except Exception:
                    hw, hl = (cb / 2000.0), (ch / 2000.0)
                    cx0, cy0, cx1, cy1 = (xs[ix] - xs[0] - hw), (ys[iy] - ys[0] - hl), (xs[ix] - xs[0] + hw), (ys[iy] - ys[0] + hl)
                columns.append(
                    {
                        "story": s_idx,
                        "axis": ax,
                        "x0": round(cx0, 3), "y0": round(cy0, 3),
                        "x1": round(cx1, 3), "y1": round(cy1, 3),
                        "z0": z_bot, "z1": z_top,
                        "b_mm": int(cb), "h_mm": int(ch),
                    }
                )

        # 3e. Dầm thực tế tại đỉnh tầng `s_idx` (z_top)
        for bm_cfg in (getattr(st_cfg, "beams", None) or []):
            if not getattr(bm_cfg, "active", True):
                continue
            bh = round(max(0.20, int(getattr(bm_cfg, "h_mm", 400) or 400) / 1000.0), 3)
            bb = int(getattr(bm_cfg, "b_mm", 200) or 200)
            try:
                pl_b = resolve_beam_placement(
                    info,
                    float(bm_cfg.x1_m), float(bm_cfg.y1_m), float(bm_cfg.x2_m), float(bm_cfg.y2_m),
                    b_mm=bb,
                    position_role=str(getattr(bm_cfg, "position_role", "") or ""),
                    is_secondary=bool(getattr(bm_cfg, "is_secondary", False)),
                )
                bx0, by0, bx1, by1 = pl_b["x0_m"] - xs[0], pl_b["y0_m"] - ys[0], pl_b["x1_m"] - xs[0], pl_b["y1_m"] - ys[0]
            except Exception:
                hw = bb / 2000.0
                bx0 = min(float(bm_cfg.x1_m), float(bm_cfg.x2_m)) - xs[0] - hw
                bx1 = max(float(bm_cfg.x1_m), float(bm_cfg.x2_m)) - xs[0] + hw
                by0 = min(float(bm_cfg.y1_m), float(bm_cfg.y2_m)) - ys[0] - hw
                by1 = max(float(bm_cfg.y1_m), float(bm_cfg.y2_m)) - ys[0] + hw
            beams.append(
                {
                    "story": s_idx,
                    "label": str(getattr(bm_cfg, "label", "")),
                    "x0": round(bx0, 3), "y0": round(by0, 3),
                    "x1": round(bx1, 3), "y1": round(by1, 3),
                    "z0": round(z_top - bh, 3), "z1": z_top,
                    "b_mm": bb, "h_mm": int(bh * 1000),
                }
            )

    return {
        "grid_x_labels": x_labels,
        "grid_y_labels": y_labels,
        "story_names": [str(getattr(s, "name", f"Tầng {i + 1}")) for i, s in enumerate(stories)],
        "z_levels": z_levels,
        "slabs": slabs,
        "columns": columns,
        "beams": beams,
        "openings": openings,
    }
