"""Phép toán biên tập thanh kết cấu kiểu AutoCAD (Offset, Trim/Extend, Split, Dynamic Input) — Đợt 100.

Thuần Python (0 import streamlit, 0 import ui) phục vụ đồng bộ thuật toán & kiểm thử hồi quy.
"""

from __future__ import annotations

import math
from typing import Dict, List, Optional, Sequence, Tuple


def parse_dynamic_input_vector_m(
    raw_text: str,
    base_xy: Tuple[float, float],
    hover_xy: Tuple[float, float],
    ortho: bool = False,
) -> Optional[Tuple[float, float]]:
    """Giải mã chuỗi Dynamic Input AutoCAD (mm) sang vectơ dịch chuyển (dx_m, dy_m).

    Hỗ trợ 2 định dạng:
    - Tọa độ tương đối: `@2400,-1200` hoặc `2400,-1200` -> (2.4, -1.2) m.
    - Độ dài theo hướng con trỏ chuột: `2400` -> dịch 2.4 m dọc theo hướng `base_xy -> hover_xy` (có xét khóa F8).
    """
    s = str(raw_text or "").strip().replace(" ", "")
    if not s:
        return None
    if "," in s:
        body = s[1:] if s.startswith("@") else s
        parts = body.split(",")
        if len(parts) != 2:
            return None
        try:
            dx_mm = float(parts[0])
            dy_mm = float(parts[1])
        except ValueError:
            return None
        return round(dx_mm / 1000.0, 4), round(dy_mm / 1000.0, 4)

    body = s[1:] if s.startswith("@") else s
    try:
        dist_mm = float(body)
    except ValueError:
        return None
    if abs(dist_mm) < 1.0:
        return None

    vx = float(hover_xy[0]) - float(base_xy[0])
    vy = float(hover_xy[1]) - float(base_xy[1])
    if ortho:
        if abs(vx) >= abs(vy):
            vy = 0.0
        else:
            vx = 0.0
    vlen = math.hypot(vx, vy)
    if vlen < 1e-6:
        ux, uy = 1.0, 0.0
    else:
        ux, uy = vx / vlen, vy / vlen
    d_m = dist_mm / 1000.0
    return round(ux * d_m, 4), round(uy * d_m, 4)


def offset_beam_segment(
    x1_m: float,
    y1_m: float,
    x2_m: float,
    y2_m: float,
    dist_mm: float,
    side_xy: Tuple[float, float],
) -> Optional[Tuple[float, float, float, float]]:
    """Sinh đoạn dầm song song cách đoạn gốc `dist_mm` về phía điểm `side_xy`."""
    dx, dy = float(x2_m) - float(x1_m), float(y2_m) - float(y1_m)
    seg_len = math.hypot(dx, dy)
    d_m = abs(float(dist_mm)) / 1000.0
    if seg_len < 0.15 or d_m < 0.05:
        return None
    nx, ny = -dy / seg_len, dx / seg_len
    mx, my = 0.5 * (x1_m + x2_m), 0.5 * (y1_m + y2_m)
    cross_side = (float(side_xy[0]) - mx) * nx + (float(side_xy[1]) - my) * ny
    sign = 1.0 if cross_side >= 0.0 else -1.0
    ox, oy = nx * d_m * sign, ny * d_m * sign
    return (
        round(x1_m + ox, 3),
        round(y1_m + oy, 3),
        round(x2_m + ox, 3),
        round(y2_m + oy, 3),
    )


def _line_seg_intersection(
    ax1: float, ay1: float, ax2: float, ay2: float,
    bx1: float, by1: float, bx2: float, by2: float,
) -> Optional[Tuple[float, float, float, float]]:
    """Tìm giao điểm giữa đường thẳng vô hạn A(t) và đoạn thẳng B(u). Trả về (t, u, ix, iy)."""
    adx, ady = ax2 - ax1, ay2 - ay1
    bdx, bdy = bx2 - bx1, by2 - by1
    denom = adx * bdy - ady * bdx
    if abs(denom) < 1e-8:
        return None
    rx, ry = bx1 - ax1, by1 - ay1
    t = (rx * bdy - ry * bdx) / denom
    u = (rx * ady - ry * adx) / denom
    if -0.02 <= u <= 1.02:
        return t, u, round(ax1 + t * adx, 3), round(ay1 + t * ady, 3)
    return None


def trim_or_extend_beam_segment(
    target: Tuple[float, float, float, float],
    click_xy: Tuple[float, float],
    other_segments: Sequence[Tuple[float, float, float, float]],
    max_extend_m: float = 6.0,
) -> Optional[Dict[str, object]]:
    """Cắt gọn (Trim) phần đầu thừa hoặc kéo dài (Extend) đầu hụt của đoạn dầm về giao điểm gần nhất."""
    x1, y1, x2, y2 = [float(v) for v in target]
    seg_len = math.hypot(x2 - x1, y2 - y1)
    if seg_len < 0.15:
        return None
    d1 = math.hypot(click_xy[0] - x1, click_xy[1] - y1)
    d2 = math.hypot(click_xy[0] - x2, click_xy[1] - y2)
    modify_end = 0 if d1 <= d2 else 1

    # 1. Ưu tiên Trim: cắt bỏ phần đầu thừa vượt qua giao điểm bên trong đoạn dầm
    trim_best: Optional[Tuple[float, float, float]] = None
    for ox1, oy1, ox2, oy2 in other_segments:
        hit = _line_seg_intersection(x1, y1, x2, y2, ox1, oy1, ox2, oy2)
        if hit is None:
            continue
        t, _u, ix, iy = hit
        if 0.04 < t < 0.96:
            dist_from_end = (t if modify_end == 0 else (1.0 - t)) * seg_len
            rem_len = ((1.0 - t) if modify_end == 0 else t) * seg_len
            if rem_len >= 0.25 and (trim_best is None or dist_from_end < trim_best[0]):
                trim_best = (dist_from_end, ix, iy)
    if trim_best is not None:
        _, ix, iy = trim_best
        nx1, ny1, nx2, ny2 = (ix, iy, x2, y2) if modify_end == 0 else (x1, y1, ix, iy)
        return {"op": "trim", "coords": (nx1, ny1, nx2, ny2)}

    # 2. Extend: kéo dài đầu hụt ra chạm đoạn dầm đỡ gần nhất
    ext_best: Optional[Tuple[float, float, float]] = None
    for ox1, oy1, ox2, oy2 in other_segments:
        hit = _line_seg_intersection(x1, y1, x2, y2, ox1, oy1, ox2, oy2)
        if hit is None:
            continue
        t, _u, ix, iy = hit
        if modify_end == 0 and t < -0.005:
            ext_d = abs(t) * seg_len
            if ext_d <= max_extend_m and (ext_best is None or ext_d < ext_best[0]):
                ext_best = (ext_d, ix, iy)
        elif modify_end == 1 and t > 1.005:
            ext_d = (t - 1.0) * seg_len
            if ext_d <= max_extend_m and (ext_best is None or ext_d < ext_best[0]):
                ext_best = (ext_d, ix, iy)
    if ext_best is not None:
        _, ix, iy = ext_best
        nx1, ny1, nx2, ny2 = (ix, iy, x2, y2) if modify_end == 0 else (x1, y1, ix, iy)
        return {"op": "extend", "coords": (nx1, ny1, nx2, ny2)}
    return None


def split_beam_segment(
    target: Tuple[float, float, float, float],
    click_xy: Tuple[float, float],
    other_segments: Sequence[Tuple[float, float, float, float]],
    min_piece_m: float = 0.25,
) -> Optional[List[Tuple[float, float, float, float]]]:
    """Tách 1 đoạn dầm thành 2 đoạn độc lập tại giao điểm dầm cắt ngang gần con trỏ nhất (hoặc hình chiếu điểm click)."""
    x1, y1, x2, y2 = [float(v) for v in target]
    dx, dy = x2 - x1, y2 - y1
    seg_len = math.hypot(dx, dy)
    if seg_len < 2.0 * min_piece_m:
        return None

    best_pt: Optional[Tuple[float, float, float]] = None
    for ox1, oy1, ox2, oy2 in other_segments:
        hit = _line_seg_intersection(x1, y1, x2, y2, ox1, oy1, ox2, oy2)
        if hit is None:
            continue
        t, _u, ix, iy = hit
        if t * seg_len >= min_piece_m and (1.0 - t) * seg_len >= min_piece_m:
            dc = math.hypot(click_xy[0] - ix, click_xy[1] - iy)
            if best_pt is None or dc < best_pt[0]:
                best_pt = (dc, ix, iy)

    if best_pt is not None:
        _, sx, sy = best_pt
    else:
        t_proj = ((click_xy[0] - x1) * dx + (click_xy[1] - y1) * dy) / (seg_len * seg_len)
        if t_proj * seg_len < min_piece_m or (1.0 - t_proj) * seg_len < min_piece_m:
            return None
        sx, sy = round(x1 + t_proj * dx, 3), round(y1 + t_proj * dy, 3)

    return [
        (round(x1, 3), round(y1, 3), sx, sy),
        (sx, sy, round(x2, 3), round(y2, 3)),
    ]
