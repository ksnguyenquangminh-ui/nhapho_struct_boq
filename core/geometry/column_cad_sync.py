"""Lõi dữ liệu & đồng bộ 2 chiều cho Khung CAD Cột Tương tác (Đợt 90A -> 94).

Thuần Python (0 import streamlit).
- Quản lý thống nhất 3 kiểu định vị cột trực quan:
  1) `Cột biên`: tự động bắt biên phẳng các trục ngoài (góc tự ép 2 trục, cạnh tự ép 1 trục vào lòng nhà).
  2) `Cột giữa`: tự động bắt đồng tâm (0, 0) vào giao tim trục lưới.
  3) `Cột tự do`: đặt tự do tại bất kỳ tọa độ nào trên mặt bằng.
- Đồng bộ chuẩn xác vị trí & bóng mờ Tầng dưới (`ghost_columns`) giữa các tầng, nhận diện `⚠️ Cột cấy`
  và phân tích 6 trường hợp mô hình nội lực FEM + cảnh báo tiết diện `< Sơ bộ`.
"""

from __future__ import annotations

import copy
import math
from typing import Any, Dict, List, Optional, Tuple

from core.geometry.layout_resolver import (
    COLUMN_ROLE_CORNER,
    COLUMN_ROLE_EDGE,
    COLUMN_ROLE_INNER,
    resolve_column_placement,
    resolve_explicit_edge_align,
    sync_story_column_layout,
)
from models.project_model import PlantedColumnConfig, make_column_axis_id

COLUMN_PLACEMENT_MODES: Tuple[str, str, str] = ("Cột biên", "Cột giữa", "Cột tự do")

# Giữ tương thích ngược cho các tệp dự án cũ & bài kiểm thử legacy
_ANCHOR_TO_EDGE: Dict[str, Tuple[int, int]] = {
    "center": (0, 0),
    "Đồng tâm": (0, 0),
    "Cột giữa": (0, 0),
    "Cột tự do": (0, 0),
    "left": (1, 0),
    "Ép Trái": (1, 0),
    "right": (-1, 0),
    "Ép Phải": (-1, 0),
    "bottom": (0, 1),
    "Ép Trước": (0, 1),
    "top": (0, -1),
    "Ép Sau": (0, -1),
    "bl": (1, 1),
    "Góc Trái-Trước": (1, 1),
    "br": (-1, 1),
    "Góc Phải-Trước": (-1, 1),
    "tl": (1, -1),
    "Góc Trái-Sau": (1, -1),
    "tr": (-1, -1),
    "Góc Phải-Sau": (-1, -1),
}


def _resolve_anchor_edge(anchor: Any) -> Optional[Tuple[int, int]]:
    """Giải mã hướng ép biên (ex, ey) cho cả khóa cũ (Ép Trái/Phải...) lẫn kiểu định vị mới."""
    raw = str(anchor or "").strip()
    if not raw or raw in ("Tự động", "Cột biên"):
        return None
    exp = resolve_explicit_edge_align(raw)
    if exp is not None:
        return (int(exp[0]), int(exp[1]))
    if raw in _ANCHOR_TO_EDGE:
        return _ANCHOR_TO_EDGE[raw]
    low = raw.lower()
    if low in _ANCHOR_TO_EDGE:
        return _ANCHOR_TO_EDGE[low]
    return None


def compute_outer_boundary_snap(
    info: Any,
    x_m: float,
    y_m: float,
    snap_to_nearest_if_inside: bool = False,
    tol_m: float = 0.25,
) -> Tuple[float, float, int, int]:
    """Tự động bắt biên theo các trục ngoài (x_min/x_max/y_min/y_max), trả về (x_snapped, y_snapped, edge_x, edge_y)."""
    xs = [float(v) for v in (getattr(info.grid, "x_coords_m", None) or [0.0])]
    ys = [float(v) for v in (getattr(info.grid, "y_coords_m", None) or [0.0])]
    x_min, x_max = min(xs), max(xs)
    y_min, y_max = min(ys), max(ys)

    sx, sy = float(x_m), float(y_m)
    ex, ey = 0, 0
    d_left, d_right = abs(sx - x_min), abs(sx - x_max)
    d_front, d_rear = abs(sy - y_min), abs(sy - y_max)

    if d_left <= tol_m and d_left <= d_right:
        sx, ex = x_min, 1
    elif d_right <= tol_m:
        sx, ex = x_max, -1

    if d_front <= tol_m and d_front <= d_rear:
        sy, ey = y_min, 1
    elif d_rear <= tol_m:
        sy, ey = y_max, -1

    if snap_to_nearest_if_inside and ex == 0 and ey == 0:
        best = min(
            (d_left, "left"),
            (d_right, "right"),
            (d_front, "front"),
            (d_rear, "rear"),
            key=lambda t: t[0],
        )[1]
        if best == "left":
            sx, ex = x_min, 1
        elif best == "right":
            sx, ex = x_max, -1
        elif best == "front":
            sy, ey = y_min, 1
        else:
            sy, ey = y_max, -1

    return round(sx, 4), round(sy, 4), ex, ey


def snap_to_nearest_grid_intersection(info: Any, x_m: float, y_m: float) -> Tuple[float, float]:
    """Bắt điểm về nút giao tim trục lưới gần nhất cho kiểu `Cột giữa`."""
    xs = [float(v) for v in (getattr(info.grid, "x_coords_m", None) or [0.0])]
    ys = [float(v) for v in (getattr(info.grid, "y_coords_m", None) or [0.0])]
    bx = min(xs, key=lambda v: abs(v - float(x_m)))
    by = min(ys, key=lambda v: abs(v - float(y_m)))
    return round(bx, 4), round(by, 4)


def infer_column_placement_mode(rec: Dict[str, Any], kind: str = "grid") -> str:
    """Suy luận kiểu định vị chuẩn (`Cột biên` / `Cột giữa` / `Cột tự do`) từ bản ghi hiện tại hoặc dữ liệu cũ."""
    pm = str(rec.get("placement_mode") or "").strip()
    if pm in COLUMN_PLACEMENT_MODES:
        return pm
    if kind == "grid":
        move_dist = math.hypot(float(rec.get("move_dx_m", 0.0) or 0.0), float(rec.get("move_dy_m", 0.0) or 0.0))
        if move_dist > 0.01:
            return "Cột tự do"
        ex = int(rec.get("edge_x", 0) or 0)
        ey = int(rec.get("edge_y", 0) or 0)
        role = str(rec.get("role", "") or "")
        e_al = str(rec.get("edge_align", "") or "")
        if e_al == "Cột tự do":
            return "Cột tự do"
        if e_al in ("Đồng tâm", "Cột giữa") or (ex == 0 and ey == 0 and role == COLUMN_ROLE_INNER):
            return "Cột giữa"
        if ex != 0 or ey != 0 or role in (COLUMN_ROLE_CORNER, COLUMN_ROLE_EDGE):
            return "Cột biên"
        return "Cột giữa"

    # Cột vẽ thêm (`custom`)
    anc = str(rec.get("anchor", "") or "").strip()
    if anc in COLUMN_PLACEMENT_MODES:
        return anc
    if anc and anc not in ("center", "Đồng tâm"):
        return "Cột biên"
    return "Cột tự do"


def _get_story_container(info: Any, story_index: int) -> Optional[Any]:
    if int(story_index) == -1:
        bm = getattr(info, "basement", None)
        return bm if (bm is not None and bool(getattr(bm, "enabled", False))) else None
    stories = getattr(info, "stories", None) or []
    if 0 <= int(story_index) < len(stories):
        return stories[int(story_index)]
    return None


def get_story_custom_columns(info: Any, story_index: int) -> List[Dict[str, Any]]:
    """Trả về danh sách cột vẽ thêm (ngoài lưới trục) của tầng `story_index`."""
    cont = _get_story_container(info, story_index)
    if cont is None:
        return []
    raw = getattr(cont, "custom_columns", None)
    if not isinstance(raw, list):
        cont.custom_columns = []
        return cont.custom_columns
    return raw


def evaluate_column_size_warning(
    b_mm: int,
    h_mm: int,
    rec_b_mm: int,
    rec_h_mm: int,
) -> Dict[str, Any]:
    """Đánh giá cảnh báo khi kích thước chọn nhỏ hơn kích thước sơ bộ khuyến nghị TCVN."""
    b_i, h_i = max(100, int(b_mm)), max(100, int(h_mm))
    rb, rh = max(200, int(rec_b_mm)), max(200, int(rec_h_mm))
    a_cur = b_i * h_i
    a_rec = rb * rh
    too_thin = min(b_i, h_i) < 200
    smaller_area = a_cur < a_rec
    smaller_side = min(b_i, h_i) < min(rb, rh) or max(b_i, h_i) < max(rb, rh)
    is_warn = bool(too_thin or smaller_area or smaller_side)
    if not is_warn:
        return {
            "is_smaller": False,
            "badge": "✅ Đạt SB",
            "message": f"Đạt sơ bộ ({b_i}×{h_i} ≥ {rb}×{rh} mm)",
            "pct_diff": round(((a_cur - a_rec) / max(1, a_rec)) * 100.0, 1),
        }
    pct = round(((a_rec - a_cur) / max(1, a_rec)) * 100.0, 1)
    if too_thin:
        msg = f"⚠️ Cạnh nhỏ {min(b_i, h_i)}mm < 200mm (TCVN 5574) & nhỏ hơn sơ bộ {rb}×{rh} mm"
    elif smaller_area:
        msg = f"⚠️ {b_i}×{h_i} nhỏ hơn sơ bộ {rb}×{rh} mm (giảm {pct:.0f}% diện tích tiết diện)"
    else:
        msg = f"⚠️ {b_i}×{h_i} có cạnh nhỏ hơn sơ bộ {rb}×{rh} mm"
    return {
        "is_smaller": True,
        "badge": "⚠️ < Sơ bộ",
        "message": msg,
        "pct_diff": -pct,
    }


def analyze_column_fem_modeling(
    info: Any,
    kind: str,
    axis_id: str,
    x_center_m: float,
    y_center_m: float,
    move_dx_m: float,
    move_dy_m: float,
    is_planted: bool,
    story_index: int,
    edge_x: int = 0,
    edge_y: int = 0,
    b_mm: int = 200,
    h_mm: int = 300,
    orientation_deg: int = 0,
    placement_mode: str = "",
) -> Dict[str, Any]:
    """Phân tích vị trí cột so với lưới trục và giải thích chính xác cách mô hình nội lực FEM 2D/3D tính toán."""
    xs = [float(v) for v in (getattr(info.grid, "x_coords_m", None) or [0.0])]
    ys = [float(v) for v in (getattr(info.grid, "y_coords_m", None) or [0.0])]
    x_lbls = list(getattr(info.grid, "x_labels", None) or [str(i + 1) for i in range(len(xs))])
    y_lbls = list(getattr(info.grid, "y_labels", None) or [chr(65 + i) for i in range(len(ys))])

    min_x_i = min(range(len(xs)), key=lambda i: abs(xs[i] - x_center_m))
    min_y_i = min(range(len(ys)), key=lambda i: abs(ys[i] - y_center_m))
    dx_line = abs(xs[min_x_i] - x_center_m)
    dy_line = abs(ys[min_y_i] - y_center_m)
    dist_node = math.hypot(dx_line, dy_line)
    on_grid_line = bool(dx_line <= 0.20 or dy_line <= 0.20)
    near_ax_x = str(x_lbls[min_x_i]) if min_x_i < len(x_lbls) else str(min_x_i + 1)
    near_ax_y = str(y_lbls[min_y_i]) if min_y_i < len(y_lbls) else chr(65 + min_y_i)

    ori = 90 if int(orientation_deg or 0) == 90 else 0
    dim_x_mm = int(b_mm if ori == 90 else h_mm)
    dim_y_mm = int(h_mm if ori == 90 else b_mm)
    pm_norm = str(placement_mode or "").strip()
    ex_i = int(edge_x or 0) if pm_norm in ("", "Cột biên") else 0
    ey_i = int(edge_y or 0) if pm_norm in ("", "Cột biên") else 0
    ecc_ex_mm = round(ex_i * 0.5 * dim_x_mm)
    ecc_ey_mm = round(ey_i * 0.5 * dim_y_mm)
    has_edge_ecc = bool(abs(ecc_ex_mm) >= 1 or abs(ecc_ey_mm) >= 1)
    use_ecc_3d = bool(getattr(info, "use_eccentric_fem_coords", False))
    has_bm = bool(getattr(getattr(info, "basement", None), "enabled", False))

    fem_features: List[str] = []
    if has_edge_ecc:
        if use_ecc_3d:
            fem_features.append(
                f"Lệch tâm ép biên ({ecc_ex_mm:+d}, {ecc_ey_mm:+d}) mm: FEM 3D tự gắn tay đòn cứng Rigid Offset 6 DOF; FEM 2D/3D kể đến mô-men lệch tâm bổ sung M = N·e."
            )
        else:
            fem_features.append(
                f"Đã tính lệch tâm ép biên hình học ({ecc_ex_mm:+d}, {ecc_ey_mm:+d}) mm (khớp nút khung biên & móng lệch tâm; bật Rigid Offset 3D ở Bước 3 nếu muốn kể lệch tâm thanh 6 DOF)."
            )
    if ori == 90:
        fem_features.append(
            f"Xoay tiết diện 90°: FEM 2D & 3D tự hoán đổi độ cứng uốn Ix ↔ Iy (cạnh {h_mm} mm làm việc theo phương Y, cạnh {b_mm} mm theo phương X)."
        )
    if int(story_index) == -1:
        fem_features.append("Cột tầng hầm: phần tử cột ngàm xuống bản đáy móng, chịu đồng thời tải đứng phần thân và áp lực ngang đất/nước qua vách hầm trong FEM 2D/3D.")
    elif int(story_index) == 0 and not has_bm:
        fem_features.append("Chân cột Tầng 1: liên kết cứng vào cổ móng / đài móng (xét lò xo nền SSI 6 DOF nếu bật) và hệ Đà kiềng cốt ±0.000.")

    if kind == "grid":
        move_dist = math.hypot(float(move_dx_m or 0.0), float(move_dy_m or 0.0))
        dx_mm = round(float(move_dx_m or 0.0) * 1000.0)
        dy_mm = round(float(move_dy_m or 0.0) * 1000.0)
        if move_dist <= 0.01:
            if has_edge_ecc:
                msg_ok = (
                    f"Cột chính nằm đúng nút giao trục {axis_id} — đã tính lệch tâm ép biên "
                    f"(e_x={ecc_ex_mm:+d} mm, e_y={ecc_ey_mm:+d} mm). Trong FEM 2D/3D, phần tử cột liên kết cứng với dầm chính/dọc tại nút khung."
                )
            else:
                msg_ok = (
                    f"Cột chính đặt đồng tâm tại nút giao trục {axis_id}. Trong FEM 2D/3D, phần tử cột liên kết cứng "
                    "trực tiếp với hệ dầm chính/dọc tại nút khung."
                )
            return {
                "fem_status": "ok",
                "fem_badge": "✅ Nút khung FEM",
                "fem_warning": msg_ok,
                "fem_features": fem_features,
                "has_edge_eccentricity": has_edge_ecc,
                "ecc_edge_mm": [ecc_ex_mm, ecc_ey_mm],
                "needs_fem_warning": False,
                "on_grid_line": True,
                "grid_snap_dist_m": round(dist_node, 3),
            }
        if move_dist <= 0.15:
            return {
                "fem_status": "eccentric",
                "fem_badge": "⚠️ Lệch nút lưới",
                "fem_warning": (
                    f"Cột chính trục {axis_id} đang dịch ({dx_mm:+d}, {dy_mm:+d}) mm so với nút lưới (≤ 150 mm). "
                    "Trong mô hình nội lực FEM, cột vẫn quy về nút khung gốc và tự động cộng mô-men lệch tâm bổ sung M = N·e."
                ),
                "needs_fem_warning": True,
                "on_grid_line": True,
                "grid_snap_dist_m": round(move_dist, 3),
                "fem_features": fem_features,
                "has_edge_eccentricity": has_edge_ecc,
                "ecc_edge_mm": [ecc_ex_mm, ecc_ey_mm],
            }
        return {
            "fem_status": "off_grid_main",
            "fem_badge": "🚨 Rời lưới trục!",
            "fem_warning": (
                f"CẢNH BÁO NỘI LỰC: Cột chính trục {axis_id} đã bị kéo rời khỏi nút lưới ({dx_mm:+d}, {dy_mm:+d} mm > 150 mm)! "
                "Mô hình khung trục 2D/3D vẫn liên kết dầm tại nút lưới gốc — kéo lệch quá xa sẽ làm sai nhịp tính toán & phân phối mô-men. "
                "Hãy bấm 'Đưa về đúng nút trục' hoặc xóa cột trục này và vẽ mới thành Cột cấy/bổ sung (hoặc điều chỉnh bước lưới ở Bước 0)."
            ),
            "needs_fem_warning": True,
            "on_grid_line": on_grid_line,
            "grid_snap_dist_m": round(move_dist, 3),
            "fem_features": fem_features,
            "has_edge_eccentricity": has_edge_ecc,
            "ecc_edge_mm": [ecc_ex_mm, ecc_ey_mm],
        }

    if is_planted:
        if on_grid_line:
            beam_ax = f"trục {near_ax_y} (dầm phương X)" if dy_line <= dx_line else f"trục {near_ax_x} (dầm phương Y)"
            return {
                "fem_status": "planted_on_beam",
                "fem_badge": "⚠️ Cột cấy / Dầm",
                "fem_warning": (
                    f"CÁCH TÍNH NỘI LỰC (CỘT CẤY TRÊN DẦM CHUYỂN): Cột không có cột đỡ ở tầng dưới và nằm dọc theo {beam_ax}. "
                    "Hệ thống tự đồng bộ sang `PlantedColumnConfig` (CAD-CC), quy đổi phản lực chân cột thành lực tập trung P "
                    "đặt trực tiếp lên dầm chuyển tầng dưới trong FEM 2D/3D và tính cốt treo/vai bò ở Bước 4."
                ),
                "needs_fem_warning": True,
                "on_grid_line": True,
                "grid_snap_dist_m": round(min(dx_line, dy_line), 3),
                "fem_features": fem_features,
                "has_edge_eccentricity": has_edge_ecc,
                "ecc_edge_mm": [ecc_ex_mm, ecc_ey_mm],
            }
        return {
            "fem_status": "planted_on_slab",
            "fem_badge": "🚨 Cấy giữa sàn!",
            "fem_warning": (
                f"CẢNH BÁO NỘI LỰC (CỘT CẤY GIỮA Ô SÀN — KHÔNG DÍNH TRỤC DẦM): Cột cách trục gần nhất {min(dx_line, dy_line):.2f} m "
                "và không có cột đỡ ở tầng dưới. FEM hiện quy đổi gần đúng lực tập trung về dầm lưới gần nhất (nguy cơ CHỌC THỦNG SÀN & sai nội lực). "
                "Bắt buộc phải vẽ thêm Dầm phụ chuyển đỡ chân cột tại Tab 2. Dầm hoặc Move cột về đúng đường trục dầm!"
            ),
            "needs_fem_warning": True,
            "on_grid_line": False,
            "grid_snap_dist_m": round(min(dx_line, dy_line), 3),
            "fem_features": fem_features,
            "has_edge_eccentricity": has_edge_ecc,
            "ecc_edge_mm": [ecc_ex_mm, ecc_ey_mm],
        }

    if dist_node <= 0.12:
        return {
            "fem_status": "off_grid_ground",
            "fem_badge": "ℹ️ Ngoài lưới (gần trục)",
            "fem_warning": (
                f"CÁCH TÍNH NỘI LỰC: Cột bổ sung đang trùng vùng giao trục {near_ax_x}-{near_ax_y}. "
                "Nếu muốn cột tham gia trực tiếp khung phẳng 2D/3D và tự động sinh móng tại nút này, hãy bật lại cột chính tại bảng trên."
            ),
            "needs_fem_warning": True,
            "on_grid_line": True,
            "grid_snap_dist_m": round(dist_node, 3),
            "fem_features": fem_features,
            "has_edge_eccentricity": has_edge_ecc,
            "ecc_edge_mm": [ecc_ex_mm, ecc_ey_mm],
        }

    st_txt = "Tầng hầm" if int(story_index) == -1 else f"Tầng {int(story_index) + 1}"
    return {
        "fem_status": "off_grid_ground",
        "fem_badge": "ℹ️ Cột ngoài lưới",
        "fem_warning": (
            f"CÁCH TÍNH NỘI LỰC (CỘT ĐỘC LẬP NGOÀI LƯỚI — {st_txt}): Cột đi thẳng xuống móng nhưng KHÔNG nằm trên giao lưới khung chính "
            f"(cách nút {near_ax_x}-{near_ax_y} {dist_node:.2f} m). Hệ thống tính tải đứng quy đổi để kiểm tra tiết diện & thống kê BOQ, "
            "nhưng KHÔNG nằm trong khung phẳng 2D trục chính và KHÔNG tự sinh đài móng riêng — khuyến nghị bổ sung trục lưới tại Bước 0 nếu là cột chịu lực chính."
        ),
        "needs_fem_warning": True,
        "on_grid_line": on_grid_line,
        "grid_snap_dist_m": round(dist_node, 3),
        "fem_features": fem_features,
        "has_edge_eccentricity": has_edge_ecc,
        "ecc_edge_mm": [ecc_ex_mm, ecc_ey_mm],
    }


def _resolve_custom_col_bbox(col: Dict[str, Any], info: Any = None) -> Dict[str, Any]:
    """Giải mã bbox thực của cột vẽ thêm (hỗ trợ 3 kiểu định vị mới lẫn khóa ép biên cũ)."""
    b_mm = max(100, int(col.get("b_mm", 200) or 200))
    h_mm = max(100, int(col.get("h_mm", 300) or 300))
    ori = 90 if int(col.get("orientation_deg", 0) or 0) == 90 else 0
    dim_x = (b_mm if ori == 90 else h_mm) / 1000.0
    dim_y = (h_mm if ori == 90 else b_mm) / 1000.0
    x_ref = float(col.get("x_m", 0.0) or 0.0)
    y_ref = float(col.get("y_m", 0.0) or 0.0)

    pm = str(col.get("placement_mode") or "").strip()
    anc = str(col.get("anchor", "") or "").strip()
    ex, ey = 0, 0

    if pm == "Cột biên" or anc == "Cột biên":
        if info is not None:
            x_ref, y_ref, ex, ey = compute_outer_boundary_snap(info, x_ref, y_ref, snap_to_nearest_if_inside=True)
        elif "edge_x" in col or "edge_y" in col:
            ex, ey = int(col.get("edge_x", 0) or 0), int(col.get("edge_y", 0) or 0)
    elif pm in ("Cột giữa", "Cột tự do") or anc in ("Cột giữa", "Cột tự do"):
        if pm == "Cột giữa" and info is not None:
            x_ref, y_ref = snap_to_nearest_grid_intersection(info, x_ref, y_ref)
        ex, ey = 0, 0
    else:
        exp = _resolve_anchor_edge(anc)
        if exp is not None:
            ex, ey = exp
        elif "edge_x" in col or "edge_y" in col:
            ex, ey = int(col.get("edge_x", 0) or 0), int(col.get("edge_y", 0) or 0)

    xc = round(x_ref + ex * 0.5 * dim_x, 4)
    yc = round(y_ref + ey * 0.5 * dim_y, 4)
    return {
        "x_ref_m": round(x_ref, 4),
        "y_ref_m": round(y_ref, 4),
        "edge_x": int(ex),
        "edge_y": int(ey),
        "x_center_m": xc,
        "y_center_m": yc,
        "dim_x_m": round(dim_x, 4),
        "dim_y_m": round(dim_y, 4),
        "x0_m": round(xc - 0.5 * dim_x, 4),
        "x1_m": round(xc + 0.5 * dim_x, 4),
        "y0_m": round(yc - 0.5 * dim_y, 4),
        "y1_m": round(yc + 0.5 * dim_y, 4),
    }


def _get_story_active_bboxes(info: Any, story_index: int) -> List[Dict[str, Any]]:
    """Lấy danh sách bbox thực của toàn bộ cột đang bật (lưới trục + vẽ thêm) tại tầng `story_index`."""
    cont = _get_story_container(info, story_index)
    if cont is None:
        return []
    out: List[Dict[str, Any]] = []
    cmap = sync_story_column_layout(info, story_index, mutate=False)
    for xl in info.grid.x_labels:
        for yl in info.grid.y_labels:
            ax = make_column_axis_id(xl, yl)
            if not bool(cmap.get(ax, {}).get("active", True)):
                continue
            if story_index == -1:
                cb, ch = info.get_basement_column_section_mm(ax)
            else:
                cb, ch = info.get_column_section_mm(cont, ax)
            pl = resolve_column_placement(info, ax, cb, ch, use_eccentric=True, story_index=story_index)
            out.append(
                {
                    "id": f"C-{ax}",
                    "axis_id": ax,
                    "kind": "grid",
                    "b_mm": int(cb),
                    "h_mm": int(ch),
                    "orientation_deg": 90 if int(cmap.get(ax, {}).get("orientation_deg", 0) or 0) == 90 else 0,
                    **pl,
                }
            )
    for cc in get_story_custom_columns(info, story_index):
        if not bool(cc.get("active", True)):
            continue
        bb = _resolve_custom_col_bbox(cc, info=info)
        out.append(
            {
                "id": str(cc.get("col_id") or "CT-1"),
                "axis_id": "",
                "kind": "custom",
                "b_mm": int(cc.get("b_mm", 200) or 200),
                "h_mm": int(cc.get("h_mm", 300) or 300),
                "orientation_deg": 90 if int(cc.get("orientation_deg", 0) or 0) == 90 else 0,
                **bb,
            }
        )
    return out


def _bboxes_overlap(a: Dict[str, Any], b: Dict[str, Any], tol_m: float = 0.02) -> bool:
    return (
        a["x0_m"] <= b["x1_m"] + tol_m
        and a["x1_m"] >= b["x0_m"] - tol_m
        and a["y0_m"] <= b["y1_m"] + tol_m
        and a["y1_m"] >= b["y0_m"] - tol_m
    )


def classify_column_continuity(
    col_bbox: Dict[str, Any],
    story_index: int,
    has_basement: bool,
    lower_bboxes: List[Dict[str, Any]],
    kind: str = "grid",
) -> Dict[str, Any]:
    """Phân loại cột theo tính liên tục phương đứng với tầng ngay bên dưới."""
    is_bottom_story = (story_index == -1) or (story_index == 0 and not has_basement)
    if is_bottom_story:
        if kind == "custom":
            return {
                "is_planted": False,
                "continuity_label": "Cột bổ sung (xuống móng)",
                "support_note": "Cột ngoài lưới trục tại tầng đáy — đi thẳng xuống móng riêng",
            }
        return {
            "is_planted": False,
            "continuity_label": "Cột chính (xuống móng)",
            "support_note": "Cột lưới trục truyền thẳng xuống móng",
        }

    for lb in lower_bboxes:
        if _bboxes_overlap(col_bbox, lb, tol_m=0.02):
            dx_mm = round((col_bbox["x_center_m"] - lb["x_center_m"]) * 1000.0)
            dy_mm = round((col_bbox["y_center_m"] - lb["y_center_m"]) * 1000.0)
            ecc_txt = f" (lệch tâm {dx_mm:+.0f}, {dy_mm:+.0f} mm)" if (abs(dx_mm) > 5 or abs(dy_mm) > 5) else ""
            return {
                "is_planted": False,
                "continuity_label": "Cột liên tục",
                "support_note": f"Truyền thẳng xuống {lb['id']}{ecc_txt}",
            }

    return {
        "is_planted": True,
        "continuity_label": "⚠️ Cột cấy",
        "support_note": "Không có cột đỡ trực tiếp ở tầng dưới — truyền tải tập trung lên dầm/sàn chuyển",
    }


def sync_cad_planted_columns_to_project(info: Any) -> int:
    """Đồng bộ toàn bộ cột cấy sinh từ CAD (`CAD-CC-*`) vào `info.planted_columns` (giữ nguyên cột cấy thủ công cũ)."""
    has_bm = bool(getattr(getattr(info, "basement", None), "enabled", False))
    xs = list(info.grid.x_coords_m)
    ys = list(info.grid.y_coords_m)
    x_lbls = list(info.grid.x_labels)
    y_lbls = list(info.grid.y_labels)
    n_st = len(info.stories)

    kept = [pc for pc in (getattr(info, "planted_columns", None) or []) if not str(getattr(pc, "col_id", "")).startswith("CAD-CC-")]
    generated: List[PlantedColumnConfig] = []

    for s_idx in range(1, n_st):
        lower_bbs = _get_story_active_bboxes(info, s_idx - 1)
        cur_customs = get_story_custom_columns(info, s_idx)
        for idx_c, cc in enumerate(cur_customs):
            if not bool(cc.get("active", True)):
                continue
            bb = _resolve_custom_col_bbox(cc, info=info)
            cont_info = classify_column_continuity(bb, s_idx, has_bm, lower_bbs, kind="custom")
            cc["is_planted"] = bool(cont_info["is_planted"])
            if not cont_info["is_planted"]:
                continue

            xc, yc = bb["x_center_m"], bb["y_center_m"]
            best_y_i = min(range(len(ys)), key=lambda i: abs(ys[i] - yc))
            best_x_i = min(range(len(xs)), key=lambda i: abs(xs[i] - xc))
            if abs(ys[best_y_i] - yc) <= abs(xs[best_x_i] - xc):
                b_dir = "X"
                ax_lbl = str(y_lbls[best_y_i])
                sp_i = max(0, min(len(xs) - 2, next((i for i in range(len(xs) - 1) if xs[i] <= xc <= xs[i + 1]), 0)))
                span_l = max(0.5, xs[sp_i + 1] - xs[sp_i])
                ratio = round(max(0.15, min(0.85, (xc - xs[sp_i]) / span_l)), 2)
            else:
                b_dir = "Y"
                ax_lbl = str(x_lbls[best_x_i])
                sp_i = max(0, min(len(ys) - 2, next((i for i in range(len(ys) - 1) if ys[i] <= yc <= ys[i + 1]), 0)))
                span_l = max(0.5, ys[sp_i + 1] - ys[sp_i])
                ratio = round(max(0.15, min(0.85, (yc - ys[sp_i]) / span_l)), 2)

            cid = str(cc.get("col_id") or f"CT-{idx_c + 1}")
            generated.append(
                PlantedColumnConfig(
                    col_id=f"CAD-CC-T{s_idx + 1}-{cid}",
                    enabled=True,
                    transfer_story_index=s_idx - 1,
                    end_story_index=s_idx,
                    beam_direction=b_dir,
                    axis_label=ax_lbl,
                    span_index=sp_i,
                    pos_ratio=ratio,
                    b_mm=int(cc.get("b_mm", 200) or 200),
                    h_mm=int(cc.get("h_mm", 300) or 300),
                    trib_area_m2=round(float(cc.get("trib_area_m2", 10.0) or 10.0), 1),
                )
            )

    info.planted_columns = kept + generated
    return len(generated)


def build_story_column_cad_payload(
    info: Any,
    story_index: int,
    story_label: str,
    story_col_els: List[Any],
    draft: Dict[str, Tuple[int, int]],
    locked: bool = False,
) -> Dict[str, Any]:
    """Đóng gói toàn bộ dữ liệu cột của 1 tầng (cột lưới, cột vẽ thêm, bóng mờ tầng dưới, sơ bộ, phân tích FEM) cho khung CAD."""
    has_bm = bool(getattr(getattr(info, "basement", None), "enabled", False))
    cont = _get_story_container(info, story_index)
    cmap = sync_story_column_layout(info, story_index, mutate=False)

    lower_idx = (story_index - 1) if (story_index > 0 or (story_index == 0 and has_bm)) else None
    ghost_cols = _get_story_active_bboxes(info, lower_idx) if lower_idx is not None else []

    el_by_ax: Dict[str, Any] = {}
    for el in story_col_els:
        loc = str(getattr(el, "location_desc", "") or "")
        for xl in info.grid.x_labels:
            for yl in info.grid.y_labels:
                ax = make_column_axis_id(xl, yl)
                if f"Trục {ax}" in loc or str(getattr(el, "element_id", "")).startswith(f"C{ax}-") or str(getattr(el, "element_id", "")).startswith(f"CH-{ax}"):
                    el_by_ax[ax] = el

    default_rec_b = int(getattr(info.preliminary, "col_b_mm", 200) or 200)
    default_rec_h = int(getattr(info.preliminary, "col_h_mm", 300) or 300)

    from models.project_model import get_story_slab_level_name

    stories_all = list(getattr(info, "stories", None) or [])
    first_st_nm = stories_all[0].name if stories_all else "Tầng 1"
    if int(story_index) == -1:
        bm_cfg = getattr(info, "basement", None)
        col_h_m = round(max(1.80, float(getattr(bm_cfg, "clear_height_m", 2.40) or 2.40)), 3)
        z_base_m = round(-col_h_m, 3)
        z_top_m = 0.0
        base_lvl_lbl = "Sàn đáy hầm"
        top_lvl_lbl = f"Cốt ±0.000 ({first_st_nm})"
    elif 0 <= int(story_index) < len(stories_all):
        z_base_m = round(sum(float(s.height_m) for s in stories_all[: int(story_index)]), 3)
        col_h_m = round(float(stories_all[int(story_index)].height_m), 3)
        z_top_m = round(z_base_m + col_h_m, 3)
        base_lvl_lbl = (
            f"Cốt ±0.000 ({first_st_nm})"
            if int(story_index) == 0
            else f"Sàn {get_story_slab_level_name(stories_all, int(story_index) - 1)}"
        )
        top_lvl_lbl = f"Sàn {get_story_slab_level_name(stories_all, int(story_index))}"
    else:
        z_base_m, z_top_m, col_h_m = 0.0, 3.6, 3.6
        base_lvl_lbl, top_lvl_lbl = f"Cốt ±0.000 ({first_st_nm})", "Sàn tầng trên"

    columns_payload: List[Dict[str, Any]] = []
    for xl in info.grid.x_labels:
        for yl in info.grid.y_labels:
            ax = make_column_axis_id(xl, yl)
            rec = cmap[ax]
            el = el_by_ax.get(ax)
            rec_b = int(getattr(el, "rec_b_mm", default_rec_b)) if el is not None else default_rec_b
            rec_h = int(getattr(el, "rec_h_mm", default_rec_h)) if el is not None else default_rec_h
            if el is not None and el.uid in draft:
                cur_b, cur_h = int(draft[el.uid][0]), int(draft[el.uid][1])
            elif story_index == -1:
                cur_b, cur_h = info.get_basement_column_section_mm(ax)
            elif cont is not None:
                cur_b, cur_h = info.get_column_section_mm(cont, ax)
            else:
                cur_b, cur_h = rec_b, rec_h

            pl = resolve_column_placement(info, ax, cur_b, cur_h, use_eccentric=True, story_index=story_index)
            cont_info = classify_column_continuity(pl, story_index, has_bm, ghost_cols, kind="grid")
            sz_warn = evaluate_column_size_warning(cur_b, cur_h, rec_b, rec_h)
            mdx = round(float(rec.get("move_dx_m", 0.0) or 0.0), 4)
            mdy = round(float(rec.get("move_dy_m", 0.0) or 0.0), 4)
            pmode = infer_column_placement_mode(rec, kind="grid")
            ori_deg_g = 90 if int(rec.get("orientation_deg", 0) or 0) == 90 else 0
            fem_info = analyze_column_fem_modeling(
                info, "grid", ax, pl["x_center_m"], pl["y_center_m"], mdx, mdy,
                bool(cont_info["is_planted"]), story_index,
                edge_x=int(rec.get("edge_x", 0)), edge_y=int(rec.get("edge_y", 0)),
                b_mm=cur_b, h_mm=cur_h, orientation_deg=ori_deg_g, placement_mode=pmode,
            )

            columns_payload.append(
                {
                    "id": f"C-{ax}",
                    "kind": "grid",
                    "axis_id": ax,
                    "active": bool(rec.get("active", True)),
                    "role": str(rec.get("role", COLUMN_ROLE_INNER)),
                    "placement_mode": pmode,
                    "edge_align": pmode,
                    "edge_x": int(rec.get("edge_x", 0)),
                    "edge_y": int(rec.get("edge_y", 0)),
                    "orientation_deg": 90 if int(rec.get("orientation_deg", 0) or 0) == 90 else 0,
                    "x_grid_m": pl["x_grid_m"],
                    "y_grid_m": pl["y_grid_m"],
                    "move_dx_m": mdx,
                    "move_dy_m": mdy,
                    "x_center_m": pl["x_center_m"],
                    "y_center_m": pl["y_center_m"],
                    "b_mm": cur_b,
                    "h_mm": cur_h,
                    "rec_b_mm": rec_b,
                    "rec_h_mm": rec_h,
                    "is_smaller_than_prelim": sz_warn["is_smaller"],
                    "size_warning": sz_warn["message"] if sz_warn["is_smaller"] else "",
                    "is_planted": cont_info["is_planted"],
                    "continuity_label": cont_info["continuity_label"],
                    "support_note": cont_info["support_note"],
                    "fem_status": fem_info["fem_status"],
                    "fem_badge": fem_info["fem_badge"],
                    "fem_warning": fem_info["fem_warning"],
                    "fem_features": fem_info.get("fem_features", []),
                    "has_edge_eccentricity": bool(fem_info.get("has_edge_eccentricity", False)),
                    "needs_fem_warning": fem_info["needs_fem_warning"],
                    "z_base_m": z_base_m,
                    "z_top_m": z_top_m,
                    "height_m": col_h_m,
                }
            )

    for idx_c, cc in enumerate(get_story_custom_columns(info, story_index)):
        if not bool(cc.get("active", True)):
            continue
        cur_b = int(cc.get("b_mm", default_rec_b) or default_rec_b)
        cur_h = int(cc.get("h_mm", default_rec_h) or default_rec_h)
        bb = _resolve_custom_col_bbox(cc, info=info)
        pmode = infer_column_placement_mode(cc, kind="custom")
        cont_info = classify_column_continuity(bb, story_index, has_bm, ghost_cols, kind="custom")
        sz_warn = evaluate_column_size_warning(cur_b, cur_h, default_rec_b, default_rec_h)
        ori_deg_c = 90 if int(cc.get("orientation_deg", 0) or 0) == 90 else 0
        fem_info = analyze_column_fem_modeling(
            info, "custom", "", bb["x_center_m"], bb["y_center_m"], 0.0, 0.0,
            bool(cont_info["is_planted"]), story_index,
            edge_x=int(bb["edge_x"]), edge_y=int(bb["edge_y"]),
            b_mm=cur_b, h_mm=cur_h, orientation_deg=ori_deg_c, placement_mode=pmode,
        )
        columns_payload.append(
            {
                "id": str(cc.get("col_id") or f"CT-{idx_c + 1}"),
                "kind": "custom",
                "axis_id": "",
                "active": True,
                "role": "Cột bổ sung",
                "placement_mode": pmode,
                "edge_align": pmode,
                "edge_x": int(bb["edge_x"]),
                "edge_y": int(bb["edge_y"]),
                "orientation_deg": 90 if int(cc.get("orientation_deg", 0) or 0) == 90 else 0,
                "x_grid_m": bb["x_ref_m"],
                "y_grid_m": bb["y_ref_m"],
                "move_dx_m": 0.0,
                "move_dy_m": 0.0,
                "x_center_m": bb["x_center_m"],
                "y_center_m": bb["y_center_m"],
                "b_mm": cur_b,
                "h_mm": cur_h,
                "rec_b_mm": default_rec_b,
                "rec_h_mm": default_rec_h,
                "is_smaller_than_prelim": sz_warn["is_smaller"],
                "size_warning": sz_warn["message"] if sz_warn["is_smaller"] else "",
                "is_planted": cont_info["is_planted"],
                "continuity_label": cont_info["continuity_label"],
                "support_note": cont_info["support_note"],
                "fem_status": fem_info["fem_status"],
                "fem_badge": fem_info["fem_badge"],
                "fem_warning": fem_info["fem_warning"],
                "fem_features": fem_info.get("fem_features", []),
                "has_edge_eccentricity": bool(fem_info.get("has_edge_eccentricity", False)),
                "needs_fem_warning": fem_info["needs_fem_warning"],
                "z_base_m": z_base_m,
                "z_top_m": z_top_m,
                "height_m": col_h_m,
            }
        )

    from core.geometry.unified_cad_scene import attach_unified_scene_to_payload

    payload_col = {
        "story_index": int(story_index),
        "story_label": str(story_label),
        "locked": bool(locked),
        "has_basement": has_bm,
        "z_base_m": z_base_m,
        "z_top_m": z_top_m,
        "story_height_m": col_h_m,
        "base_level_label": base_lvl_lbl,
        "top_level_label": top_lvl_lbl,
        "use_eccentric_fem_coords": bool(getattr(info, "use_eccentric_fem_coords", False)),
        "width_m": round(float(info.grid.total_width_m), 3),
        "length_m": round(float(info.grid.total_length_m), 3),
        "grid_x_m": [round(float(v), 4) for v in info.grid.x_coords_m],
        "grid_y_m": [round(float(v), 4) for v in info.grid.y_coords_m],
        "grid_x_labels": list(info.grid.x_labels),
        "grid_y_labels": list(info.grid.y_labels),
        "default_rec_b_mm": default_rec_b,
        "default_rec_h_mm": default_rec_h,
        "columns": columns_payload,
        "ghost_columns": [
            {
                "id": g["id"],
                "x0_m": g["x0_m"], "y0_m": g["y0_m"], "x1_m": g["x1_m"], "y1_m": g["y1_m"],
                "x_center_m": g["x_center_m"], "y_center_m": g["y_center_m"],
            }
            for g in ghost_cols
        ],
    }
    return attach_unified_scene_to_payload(payload_col, info, int(story_index), mode="columns")


def apply_story_column_cad_commit(
    info: Any,
    story_index: int,
    cad_columns: List[Dict[str, Any]],
    story_col_els: List[Any],
    draft: Dict[str, Tuple[int, int]],
    lock_after_commit: bool = True,
) -> Dict[str, int]:
    """Lưu toàn bộ thay đổi cột từ Khung CAD về ProjectInfo + draft, đồng bộ cột cấy & chốt bản vẽ tầng."""
    cont = _get_story_container(info, story_index)
    if cont is None:
        return {"grid_active": 0, "custom_active": 0, "planted_count": 0}

    cmap = sync_story_column_layout(info, story_index, mutate=True)

    el_by_ax: Dict[str, Any] = {}
    for el in story_col_els:
        loc = str(getattr(el, "location_desc", "") or "")
        for xl in info.grid.x_labels:
            for yl in info.grid.y_labels:
                ax = make_column_axis_id(xl, yl)
                if f"Trục {ax}" in loc or str(getattr(el, "element_id", "")).startswith(f"C{ax}-") or str(getattr(el, "element_id", "")).startswith(f"CH-{ax}"):
                    el_by_ax[ax] = el

    if not isinstance(getattr(cont, "column_sections", None), dict):
        cont.column_sections = {}

    grid_seen = set()
    new_customs: List[Dict[str, Any]] = []
    n_grid_active = 0

    for item in cad_columns or []:
        if not isinstance(item, dict):
            continue
        kind = str(item.get("kind", "grid") or "grid")
        b_mm = max(150, min(1200, int(item.get("b_mm", 200) or 200)))
        h_mm = max(150, min(1200, int(item.get("h_mm", 300) or 300)))
        ori = 90 if int(item.get("orientation_deg", 0) or 0) == 90 else 0
        raw_pm = str(item.get("placement_mode") or "").strip()
        raw_ea = str(item.get("edge_align") or "").strip()

        if kind == "grid":
            ax = str(item.get("axis_id") or "").strip()
            if ax not in cmap:
                continue
            grid_seen.add(ax)
            active = bool(item.get("active", True))
            if active:
                n_grid_active += 1

            mdx = round(float(item.get("move_dx_m", 0.0) or 0.0), 4)
            mdy = round(float(item.get("move_dy_m", 0.0) or 0.0), 4)
            xg, yg = float(cmap[ax]["x_grid_m"]), float(cmap[ax]["y_grid_m"])

            if raw_pm in COLUMN_PLACEMENT_MODES:
                pmode = raw_pm
            elif raw_ea in COLUMN_PLACEMENT_MODES:
                pmode = raw_ea
            elif math.hypot(mdx, mdy) > 0.01:
                pmode = "Cột tự do"
            else:
                pmode = infer_column_placement_mode(cmap[ax], kind="grid")

            if pmode == "Cột biên":
                _, _, ex, ey = compute_outer_boundary_snap(info, xg + mdx, yg + mdy, snap_to_nearest_if_inside=False)
                cmap[ax]["role"] = COLUMN_ROLE_CORNER if (ex != 0 and ey != 0) else (COLUMN_ROLE_EDGE if (ex != 0 or ey != 0) else COLUMN_ROLE_INNER)
                cmap[ax]["edge_align"] = "Tự động"
                cmap[ax]["edge_x"], cmap[ax]["edge_y"] = ex, ey
                cmap[ax].pop("custom_edges", None)
            elif pmode == "Cột giữa":
                cmap[ax]["role"] = COLUMN_ROLE_INNER
                cmap[ax]["edge_align"] = "Đồng tâm"
                cmap[ax]["edge_x"], cmap[ax]["edge_y"] = 0, 0
                cmap[ax]["custom_edges"] = True
                mdx, mdy = 0.0, 0.0
            else:
                # Cột tự do: đặt tự do tại bất kỳ vị trí nào (giữ nguyên move_dx_m / move_dy_m)
                cmap[ax]["role"] = COLUMN_ROLE_INNER
                cmap[ax]["edge_align"] = "Cột tự do"
                cmap[ax]["edge_x"], cmap[ax]["edge_y"] = 0, 0
                cmap[ax]["custom_edges"] = True

            cmap[ax]["placement_mode"] = pmode
            cmap[ax]["active"] = active
            cmap[ax]["orientation_deg"] = ori
            cmap[ax]["move_dx_m"] = mdx
            cmap[ax]["move_dy_m"] = mdy
            cont.column_sections[ax] = [b_mm, h_mm]
            if ax in el_by_ax:
                draft[el_by_ax[ax].uid] = (b_mm, h_mm)
        else:
            if not bool(item.get("active", True)):
                continue
            xr = round(float(item.get("x_grid_m", item.get("x_center_m", 0.0)) or 0.0), 4)
            yr = round(float(item.get("y_grid_m", item.get("y_center_m", 0.0)) or 0.0), 4)

            if raw_pm in COLUMN_PLACEMENT_MODES:
                pmode = raw_pm
            elif raw_ea in COLUMN_PLACEMENT_MODES:
                pmode = raw_ea
            else:
                pmode = ""

            if pmode == "Cột biên":
                xr, yr, ex, ey = compute_outer_boundary_snap(info, xr, yr, snap_to_nearest_if_inside=True)
                anc_save = "Cột biên"
            elif pmode == "Cột giữa":
                xr, yr = snap_to_nearest_grid_intersection(info, xr, yr)
                ex, ey = 0, 0
                anc_save = "Cột giữa"
            elif pmode == "Cột tự do":
                ex, ey = 0, 0
                anc_save = "Cột tự do"
            else:
                # Tương thích ngược với các bài test gửi edge_align="Ép Trái" / "center"
                exp_old = _resolve_anchor_edge(raw_ea)
                ex, ey = exp_old if exp_old is not None else (0, 0)
                pmode = "Cột biên" if (ex != 0 or ey != 0) else "Cột tự do"
                anc_save = raw_ea or pmode

            new_customs.append(
                {
                    "col_id": str(item.get("id") or f"CT-{len(new_customs) + 1}"),
                    "x_m": xr,
                    "y_m": yr,
                    "b_mm": b_mm,
                    "h_mm": h_mm,
                    "orientation_deg": ori,
                    "placement_mode": pmode,
                    "anchor": anc_save,
                    "edge_x": int(ex),
                    "edge_y": int(ey),
                    "active": True,
                }
            )

    for ax in list(cmap.keys()):
        if ax not in grid_seen and cad_columns:
            cmap[ax]["active"] = False

    cont.custom_columns = new_customs
    has_bm = bool(getattr(getattr(info, "basement", None), "enabled", False))
    if (story_index == 0 and not has_bm) or (story_index == -1 and has_bm):
        info.column_layout = copy.deepcopy(cmap)

    info.set_column_draw_confirmed(story_index, True)
    info.set_column_cad_locked(story_index, bool(lock_after_commit))
    n_planted = sync_cad_planted_columns_to_project(info)
    return {
        "grid_active": n_grid_active,
        "custom_active": len(new_customs),
        "planted_count": n_planted,
    }


def build_confirmed_story_column_rows(
    info: Any,
    story_index: int,
    story_label: str,
    story_col_els: List[Any],
    draft: Dict[str, Tuple[int, int]],
) -> List[Dict[str, Any]]:
    """Tổng hợp 100% cấu kiện cột thực tế có trong bản vẽ đã chốt của 1 tầng (hiển thị dưới CAD & đồng bộ Tab Sơ bộ toàn nhà)."""
    payload = build_story_column_cad_payload(info, story_index, story_label, story_col_els, draft, locked=True)
    rows: List[Dict[str, Any]] = []
    for c in payload["columns"]:
        if not c["active"]:
            continue
        dx_mm = round((c["x_center_m"] - c["x_grid_m"]) * 1000.0)
        dy_mm = round((c["y_center_m"] - c["y_grid_m"]) * 1000.0)
        pos_txt = f"Trục {c['axis_id']}" if c["kind"] == "grid" else f"Ngoài lưới ({c['x_center_m']:.2f}, {c['y_center_m']:.2f}m)"
        status = "⚠️ < Sơ bộ" if c["is_smaller_than_prelim"] else "✅ Đạt SB"
        if c["is_planted"]:
            status = f"{status} • ⚠️ Cột cấy"
        rows.append(
            {
                "Tầng / Đợt": story_label,
                "Ký hiệu": c["id"],
                "Kiểu định vị": c["placement_mode"],
                "Loại cột": c["continuity_label"],
                "Vị trí": pos_txt,
                "Tọa độ tâm (m)": f"({c['x_center_m']:.2f}, {c['y_center_m']:.2f})",
                "Lệch / Move (mm)": f"({dx_mm:+d}, {dy_mm:+d})",
                "Phương": f"{c['orientation_deg']}°",
                "Đề xuất TCVN (mm)": f"{c['rec_b_mm']}×{c['rec_h_mm']}",
                "Kích thước chốt (mm)": f"{c['b_mm']}×{c['h_mm']}",
                "Mô hình nội lực FEM": c["fem_badge"],
                "Đánh giá": status,
            }
        )
    return rows
