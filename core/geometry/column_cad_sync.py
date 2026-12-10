"""Lõi dữ liệu & đồng bộ 2 chiều cho Khung CAD Cột Tương tác (Đợt 90A -> 93A).

Thuần Python (0 import streamlit).
- Quản lý thống nhất Cột chính trên lưới trục (`column_layout` + `column_sections`) và Cột vẽ thêm (`custom_columns`).
- Tự động kiểm tra tính liên tục theo phương đứng với tầng dưới để nhận diện `Cột liên tục`,
  `Cột độc lập (xuống móng)` và `⚠️ Cột cấy` (đồng bộ ngược sang `info.planted_columns` cho FEM & BOQ).
- Phân tích & cảnh báo rõ nguyên tắc mô hình nội lực FEM khi cột chính bị kéo rời khỏi lưới trục
  hoặc cột vẽ mới/copy không dính lưới trục (nêu rõ cách hệ thống quy đổi nội lực & rủi ro kết cấu).
- Tự động đánh giá cảnh báo tiết diện nhỏ hơn Sơ bộ TCVN (`< Sơ bộ`) khi kỹ sư giảm `b×h` trên CAD.
"""

from __future__ import annotations

import copy
import math
from typing import Any, Dict, List, Optional, Tuple

from core.geometry.layout_resolver import (
    COLUMN_ROLE_INNER,
    infer_edges_for_role,
    resolve_column_placement,
    resolve_explicit_edge_align,
    sync_story_column_layout,
)
from models.project_model import PlantedColumnConfig, make_column_axis_id

_ANCHOR_TO_EDGE: Dict[str, Tuple[int, int]] = {
    "center": (0, 0),
    "left": (1, 0),
    "right": (-1, 0),
    "bottom": (0, 1),
    "top": (0, -1),
    "bl": (1, 1),
    "br": (-1, 1),
    "tl": (1, -1),
    "tr": (-1, -1),
}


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
) -> Dict[str, Any]:
    """Phân tích vị trí cột so với lưới trục và giải thích chính xác cách mô hình nội lực FEM tính toán."""
    xs = [float(v) for v in (getattr(info.grid, "x_coords_m", None) or [0.0])]
    ys = [float(v) for v in (getattr(info.grid, "y_coords_m", None) or [0.0])]
    x_lbls = list(getattr(info.grid, "x_labels", None) or [str(i + 1) for i in range(len(xs))])
    y_lbls = list(getattr(info.grid, "y_labels", None) or [chr(65 + i) for i in range(len(ys))])

    min_x_i = min(range(len(xs)), key=lambda i: abs(xs[i] - x_center_m))
    min_y_i = min(range(len(ys)), key=lambda i: abs(ys[i] - y_center_m))
    dx_line = abs(xs[min_x_i] - x_center_m)
    dy_line = abs(ys[min_y_i] - y_center_m)
    dist_node = math.hypot(dx_line, dy_line)
    on_x_line = dx_line <= 0.20
    on_y_line = dy_line <= 0.20
    on_grid_line = bool(on_x_line or on_y_line)
    near_ax_x = str(x_lbls[min_x_i]) if min_x_i < len(x_lbls) else str(min_x_i + 1)
    near_ax_y = str(y_lbls[min_y_i]) if min_y_i < len(y_lbls) else chr(65 + min_y_i)

    # 1. Cột chính lưới trục (grid)
    if kind == "grid":
        move_dist = math.hypot(float(move_dx_m or 0.0), float(move_dy_m or 0.0))
        dx_mm = round(float(move_dx_m or 0.0) * 1000.0)
        dy_mm = round(float(move_dy_m or 0.0) * 1000.0)
        if move_dist <= 0.01:
            return {
                "fem_status": "ok",
                "fem_badge": "✅ Nút khung FEM",
                "fem_warning": (
                    f"Cột chính nằm đúng nút giao trục {axis_id}. Trong FEM 2D/3D, phần tử cột liên kết cứng "
                    "với hệ dầm chính/dọc tại nút khung (đã xét lệch tâm ép biên tiêu chuẩn)."
                ),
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
        }

    # 2. Cột vẽ mới / Copy (custom) — nằm ngoài lưới trục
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
    }


def _resolve_custom_col_bbox(col: Dict[str, Any]) -> Dict[str, float]:
    b_mm = max(100, int(col.get("b_mm", 200) or 200))
    h_mm = max(100, int(col.get("h_mm", 300) or 300))
    ori = 90 if int(col.get("orientation_deg", 0) or 0) == 90 else 0
    dim_x = (b_mm if ori == 90 else h_mm) / 1000.0
    dim_y = (h_mm if ori == 90 else b_mm) / 1000.0
    x_ref = float(col.get("x_m", 0.0) or 0.0)
    y_ref = float(col.get("y_m", 0.0) or 0.0)
    ex, ey = _ANCHOR_TO_EDGE.get(str(col.get("anchor", "center") or "center"), (0, 0))
    xc = round(x_ref + ex * 0.5 * dim_x, 4)
    yc = round(y_ref + ey * 0.5 * dim_y, 4)
    return {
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
        bb = _resolve_custom_col_bbox(cc)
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
            bb = _resolve_custom_col_bbox(cc)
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
            fem_info = analyze_column_fem_modeling(
                info, "grid", ax, pl["x_center_m"], pl["y_center_m"], mdx, mdy,
                bool(cont_info["is_planted"]), story_index,
            )

            columns_payload.append(
                {
                    "id": f"C-{ax}",
                    "kind": "grid",
                    "axis_id": ax,
                    "active": bool(rec.get("active", True)),
                    "role": str(rec.get("role", COLUMN_ROLE_INNER)),
                    "edge_align": str(rec.get("edge_align", "Tự động") or "Tự động"),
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
                    "needs_fem_warning": fem_info["needs_fem_warning"],
                }
            )

    for idx_c, cc in enumerate(get_story_custom_columns(info, story_index)):
        if not bool(cc.get("active", True)):
            continue
        cur_b = int(cc.get("b_mm", default_rec_b) or default_rec_b)
        cur_h = int(cc.get("h_mm", default_rec_h) or default_rec_h)
        bb = _resolve_custom_col_bbox(cc)
        cont_info = classify_column_continuity(bb, story_index, has_bm, ghost_cols, kind="custom")
        sz_warn = evaluate_column_size_warning(cur_b, cur_h, default_rec_b, default_rec_h)
        fem_info = analyze_column_fem_modeling(
            info, "custom", "", bb["x_center_m"], bb["y_center_m"], 0.0, 0.0,
            bool(cont_info["is_planted"]), story_index,
        )
        columns_payload.append(
            {
                "id": str(cc.get("col_id") or f"CT-{idx_c + 1}"),
                "kind": "custom",
                "axis_id": "",
                "active": True,
                "role": "Cột bổ sung",
                "edge_align": str(cc.get("anchor", "center") or "center"),
                "edge_x": _ANCHOR_TO_EDGE.get(str(cc.get("anchor", "center") or "center"), (0, 0))[0],
                "edge_y": _ANCHOR_TO_EDGE.get(str(cc.get("anchor", "center") or "center"), (0, 0))[1],
                "orientation_deg": 90 if int(cc.get("orientation_deg", 0) or 0) == 90 else 0,
                "x_grid_m": round(float(cc.get("x_m", bb["x_center_m"])), 4),
                "y_grid_m": round(float(cc.get("y_m", bb["y_center_m"])), 4),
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
                "needs_fem_warning": fem_info["needs_fem_warning"],
            }
        )

    return {
        "story_index": int(story_index),
        "story_label": str(story_label),
        "locked": bool(locked),
        "has_basement": has_bm,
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
    xs_g, ys_g = list(info.grid.x_coords_m), list(info.grid.y_coords_m)
    nx_g, ny_g = len(xs_g), len(ys_g)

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

        if kind == "grid":
            ax = str(item.get("axis_id") or "").strip()
            if ax not in cmap:
                continue
            grid_seen.add(ax)
            active = bool(item.get("active", True))
            if active:
                n_grid_active += 1
            e_al = str(item.get("edge_align") or cmap[ax].get("edge_align", "Tự động"))
            exp = resolve_explicit_edge_align(e_al)
            if exp is not None:
                ex, ey = exp
                cmap[ax]["custom_edges"] = True
            else:
                ex, ey = infer_edges_for_role(cmap[ax]["role"], cmap[ax]["ix"], cmap[ax]["iy"], nx_g, ny_g, xs_g, ys_g)
                cmap[ax].pop("custom_edges", None)
            cmap[ax]["active"] = active
            cmap[ax]["edge_align"] = e_al
            cmap[ax]["edge_x"] = ex
            cmap[ax]["edge_y"] = ey
            cmap[ax]["orientation_deg"] = ori
            cmap[ax]["move_dx_m"] = round(float(item.get("move_dx_m", 0.0) or 0.0), 4)
            cmap[ax]["move_dy_m"] = round(float(item.get("move_dy_m", 0.0) or 0.0), 4)
            cont.column_sections[ax] = [b_mm, h_mm]
            if ax in el_by_ax:
                draft[el_by_ax[ax].uid] = (b_mm, h_mm)
        else:
            if not bool(item.get("active", True)):
                continue
            new_customs.append(
                {
                    "col_id": str(item.get("id") or f"CT-{len(new_customs) + 1}"),
                    "x_m": round(float(item.get("x_grid_m", item.get("x_center_m", 0.0)) or 0.0), 4),
                    "y_m": round(float(item.get("y_grid_m", item.get("y_center_m", 0.0)) or 0.0), 4),
                    "b_mm": b_mm,
                    "h_mm": h_mm,
                    "orientation_deg": ori,
                    "anchor": str(item.get("edge_align") or "center"),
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
    """Tổng hợp 100% cấu kiện cột thực tế có trong bản vẽ đã chốt của 1 tầng (dùng hiển thị dưới CAD & ánh xạ sang Tab Sơ bộ toàn nhà)."""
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
