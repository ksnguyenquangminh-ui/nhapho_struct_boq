"""
core/geometry/layout_resolver.py
Nguồn hình học duy nhất (Geometric SSOT) đồng bộ từ Bước 1 -> Bước 6:
- Phân loại & căn biên Cột (Cột góc: căn 2 trục | Cột biên: căn 1 trục | Cột giữa: tâm trục).
- Căn biên Dầm (Dầm biên: mép ngoài phẳng biên trục/cột | Dầm giữa: đồng tâm trục).
- Định vị Móng bám trực tiếp theo cột thực tế (chỉ sinh móng tại vị trí có cột; tự căn góc/biên/giữa;
  hỗ trợ đảo hướng và đặt đồng tâm).
- Định vị Giằng móng & Đà kiềng bám trực tiếp theo các cột hoạt động mà nó đi qua.
- Tự động tính kích thước giếng Thang máy khi chọn Lồng tâm thang bộ 3 vế.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Sequence, Tuple

COLUMN_ROLE_CORNER = "Cột góc"
COLUMN_ROLE_EDGE = "Cột biên"
COLUMN_ROLE_INNER = "Cột giữa"
COLUMN_ROLE_OPTIONS: List[str] = [COLUMN_ROLE_CORNER, COLUMN_ROLE_EDGE, COLUMN_ROLE_INNER]

BEAM_POS_EDGE = "Dầm biên"
BEAM_POS_INNER = "Dầm giữa"
BEAM_POS_OPTIONS: List[str] = [BEAM_POS_EDGE, BEAM_POS_INNER]


COLUMN_ORIENT_OPTIONS: List[str] = ["0° (Cạnh dài X)", "90° (Cạnh dài Y)"]
COLUMN_EDGE_ALIGN_OPTIONS: List[str] = [
    "Tự động",
    "Trái (+X)",
    "Phải (-X)",
    "Trước (+Y)",
    "Sau (-Y)",
    "Góc Trái-Trước",
    "Góc Phải-Trước",
    "Góc Trái-Sau",
    "Góc Phải-Sau",
    "Tâm trục",
]

_EDGE_ALIGN_TO_PAIR: Dict[str, Tuple[int, int]] = {
    "Trái (+X)": (1, 0),
    "Phải (-X)": (-1, 0),
    "Trước (+Y)": (0, 1),
    "Sau (-Y)": (0, -1),
    "Góc Trái-Trước": (1, 1),
    "Góc Phải-Trước": (-1, 1),
    "Góc Trái-Sau": (1, -1),
    "Góc Phải-Sau": (-1, -1),
    "Tâm trục": (0, 0),
}


def resolve_explicit_edge_align(edge_align: str) -> Optional[Tuple[int, int]]:
    return _EDGE_ALIGN_TO_PAIR.get(str(edge_align or "").strip())


STAIR_U3_CODES = (
    "3_ve_chu_U",
    "3_ve_chu_U_2cn_chia_bac",
    "3_ve_chu_U_1cn_chia_bac",
)


def make_axis_id(x_label: str, y_label: str) -> str:
    return f"{x_label}-{y_label}"


def infer_default_column_role_and_edges(
    ix: int,
    iy: int,
    nx: int,
    ny: int,
) -> Tuple[str, int, int]:
    """
    Tự động nhận diện (role, edge_x, edge_y) từ vị trí giao trục (ix, iy):
    - edge_x: +1 (ép vào trong từ biên trái), -1 (ép vào trong từ biên phải), 0 (tâm trục X).
    - edge_y: +1 (ép vào trong từ biên dưới), -1 (ép vào trong từ biên trên), 0 (tâm trục Y).
    """
    ex = 0
    if nx >= 2:
        if ix == 0:
            ex = 1
        elif ix == nx - 1:
            ex = -1

    ey = 0
    if ny >= 2:
        if iy == 0:
            ey = 1
        elif iy == ny - 1:
            ey = -1

    if ex != 0 and ey != 0:
        return COLUMN_ROLE_CORNER, ex, ey
    if ex != 0 or ey != 0:
        return COLUMN_ROLE_EDGE, ex, ey
    return COLUMN_ROLE_INNER, 0, 0


def infer_edges_for_role(
    role: str,
    ix: int,
    iy: int,
    nx: int,
    ny: int,
    x_coords: Sequence[float],
    y_coords: Sequence[float],
    override_ex: Optional[int] = None,
    override_ey: Optional[int] = None,
) -> Tuple[int, int]:
    """Xác định hướng ép biên (edge_x, edge_y) tương thích với vai trò cột (góc / biên / giữa)."""
    if role == COLUMN_ROLE_INNER:
        return 0, 0

    _, def_ex, def_ey = infer_default_column_role_and_edges(ix, iy, nx, ny)
    mid_x = 0.5 * (float(x_coords[0]) + float(x_coords[-1])) if x_coords else 0.0
    mid_y = 0.5 * (float(y_coords[0]) + float(y_coords[-1])) if y_coords else 0.0
    xv = float(x_coords[ix]) if 0 <= ix < len(x_coords) else 0.0
    yv = float(y_coords[iy]) if 0 <= iy < len(y_coords) else 0.0

    ex_hint = def_ex if def_ex != 0 else (1 if xv <= mid_x else -1)
    ey_hint = def_ey if def_ey != 0 else (1 if yv <= mid_y else -1)

    if role == COLUMN_ROLE_CORNER:
        ex = int(override_ex) if (override_ex in (-1, 1)) else ex_hint
        ey = int(override_ey) if (override_ey in (-1, 1)) else ey_hint
        return ex, ey

    # Cột biên: chỉ căn biên đúng 1 trục
    if override_ex in (-1, 1) and override_ey == 0:
        return int(override_ex), 0
    if override_ey in (-1, 1) and override_ex == 0:
        return 0, int(override_ey)
    if def_ex != 0 and def_ey == 0:
        return def_ex, 0
    if def_ey != 0 and def_ex == 0:
        return 0, def_ey
    # Nếu là cột góc hoặc cột trong được chuyển thủ công sang Cột biên: ưu tiên trục gần biên hơn
    dx_edge = min(abs(xv - float(x_coords[0])), abs(float(x_coords[-1]) - xv)) if len(x_coords) >= 2 else 0.0
    dy_edge = min(abs(yv - float(y_coords[0])), abs(float(y_coords[-1]) - yv)) if len(y_coords) >= 2 else 0.0
    if dx_edge <= dy_edge:
        return ex_hint, 0
    return 0, ey_hint


def build_default_column_layout(info: Any) -> Dict[str, Dict[str, Any]]:
    """Khởi tạo bảng bố trí cột mặc định cho toàn bộ giao trục (tất cả đều bật, tự phân loại góc/biên/giữa)."""
    grid = info.grid
    xs = list(grid.x_coords_m)
    ys = list(grid.y_coords_m)
    x_labels = list(grid.x_labels)
    y_labels = list(grid.y_labels)
    nx, ny = len(x_labels), len(y_labels)

    out: Dict[str, Dict[str, Any]] = {}
    for ix, xl in enumerate(x_labels):
        for iy, yl in enumerate(y_labels):
            ax = make_axis_id(xl, yl)
            role, ex, ey = infer_default_column_role_and_edges(ix, iy, nx, ny)
            out[ax] = {
                "axis_id": ax,
                "ix": ix,
                "iy": iy,
                "x_grid_m": round(float(xs[ix]), 4),
                "y_grid_m": round(float(ys[iy]), 4),
                "role": role,
                "default_role": role,
                "edge_x": ex,
                "edge_y": ey,
                "orientation_deg": 0,
                "edge_align": "Tự động",
                "active": True,
            }
    return out


def _preserve_move_offsets(fresh: Dict[str, Dict[str, Any]], src_map: Any) -> None:
    if not isinstance(src_map, dict):
        return
    for ax_k, frec in fresh.items():
        orec = src_map.get(ax_k)
        if isinstance(orec, dict):
            if "move_dx_m" in orec:
                frec["move_dx_m"] = round(float(orec.get("move_dx_m", 0.0) or 0.0), 4)
            if "move_dy_m" in orec:
                frec["move_dy_m"] = round(float(orec.get("move_dy_m", 0.0) or 0.0), 4)
            if "placement_mode" in orec:
                frec["placement_mode"] = str(orec.get("placement_mode") or "")


def sync_column_layout_with_grid(info: Any, mutate: bool = True) -> Dict[str, Dict[str, Any]]:
    """Đồng bộ bảng bố trí cột theo lưới trục hiện tại, giữ nguyên lựa chọn active/role của người dùng."""
    fresh = build_default_column_layout(info)
    old_map = getattr(info, "column_layout", None)
    xs = list(info.grid.x_coords_m)
    ys = list(info.grid.y_coords_m)
    nx, ny = len(xs), len(ys)

    def _merge_prev_col_rec(rec: Dict[str, Any], prev: Dict[str, Any]) -> None:
        default_new_role = str(rec["role"])
        prev_role = str(prev.get("role", default_new_role) or default_new_role)
        prev_def_role = str(prev.get("default_role", "") or "")
        e_al = str(prev.get("edge_align", "Tự động") or "Tự động")
        if e_al not in COLUMN_EDGE_ALIGN_OPTIONS:
            e_al = "Tự động"
        exp_pair = resolve_explicit_edge_align(e_al)
        is_custom_edge = bool(prev.get("custom_edges")) or (exp_pair is not None)
        topology_changed = (
            (bool(prev_def_role) and prev_role == prev_def_role and prev_def_role != default_new_role)
            or (
                not is_custom_edge
                and default_new_role == COLUMN_ROLE_INNER
                and prev_role in (COLUMN_ROLE_EDGE, COLUMN_ROLE_CORNER)
            )
            or (
                not is_custom_edge
                and default_new_role in (COLUMN_ROLE_EDGE, COLUMN_ROLE_CORNER)
                and prev_role == COLUMN_ROLE_INNER
                and not prev_def_role
                and (
                    abs(float(prev.get("x_grid_m", rec["x_grid_m"]) or rec["x_grid_m"]) - rec["x_grid_m"]) > 1e-3
                    or abs(float(prev.get("y_grid_m", rec["y_grid_m"]) or rec["y_grid_m"]) - rec["y_grid_m"]) > 1e-3
                )
            )
        )
        role = default_new_role if (topology_changed or prev_role not in COLUMN_ROLE_OPTIONS) else prev_role
        rec["role"] = role
        rec["default_role"] = default_new_role
        rec["active"] = bool(prev.get("active", True))
        rec["orientation_deg"] = 90 if int(prev.get("orientation_deg", 0) or 0) == 90 else 0
        rec["edge_align"] = e_al
        if exp_pair is not None:
            rec["edge_x"], rec["edge_y"] = exp_pair
            rec["custom_edges"] = True
        else:
            ov_ex = prev.get("edge_x") if (prev.get("custom_edges") and not topology_changed) else None
            ov_ey = prev.get("edge_y") if (prev.get("custom_edges") and not topology_changed) else None
            ex, ey = infer_edges_for_role(role, rec["ix"], rec["iy"], nx, ny, xs, ys, ov_ex, ov_ey)
            rec["edge_x"] = ex
            rec["edge_y"] = ey
            if prev.get("custom_edges") and not topology_changed:
                rec["custom_edges"] = True

    if isinstance(old_map, dict) and old_map:
        for ax, rec in fresh.items():
            prev = old_map.get(ax)
            if isinstance(prev, dict):
                _merge_prev_col_rec(rec, prev)

    _preserve_move_offsets(fresh, old_map)
    if mutate:
        info.column_layout = fresh
    return fresh


def _get_story_column_layout_container(info: Any, story_index: int) -> Optional[Any]:
    if int(story_index) == -1:
        return getattr(info, "basement", None)
    stories = getattr(info, "stories", None) or []
    if 0 <= int(story_index) < len(stories):
        return stories[int(story_index)]
    return None


def sync_story_column_layout(info: Any, story_index: int, mutate: bool = True) -> Dict[str, Dict[str, Any]]:
    """Đồng bộ bảng bố trí cột RIÊNG cho tầng story_index (-1 = hầm, 0..N-1 = tầng nổi) mà không ảnh hưởng tầng khác."""
    base_map = sync_column_layout_with_grid(info, mutate=mutate)
    container = _get_story_column_layout_container(info, story_index)
    if container is None:
        return base_map

    xs = list(info.grid.x_coords_m)
    ys = list(info.grid.y_coords_m)
    nx, ny = len(xs), len(ys)
    raw_map = getattr(container, "column_layout", None)
    fresh = build_default_column_layout(info)

    src_map = raw_map if (isinstance(raw_map, dict) and raw_map) else base_map
    for ax, rec in fresh.items():
        prev = src_map.get(ax) if isinstance(src_map, dict) else None
        if not isinstance(prev, dict):
            prev = base_map.get(ax)
        if isinstance(prev, dict):
            default_new_role = str(rec["role"])
            prev_role = str(prev.get("role", default_new_role) or default_new_role)
            prev_def_role = str(prev.get("default_role", "") or "")
            e_al = str(prev.get("edge_align", "Tự động") or "Tự động")
            if e_al not in COLUMN_EDGE_ALIGN_OPTIONS:
                e_al = "Tự động"
            exp_pair = resolve_explicit_edge_align(e_al)
            is_custom_edge = bool(prev.get("custom_edges")) or (exp_pair is not None)
            topology_changed = (
                (bool(prev_def_role) and prev_role == prev_def_role and prev_def_role != default_new_role)
                or (
                    not is_custom_edge
                    and default_new_role == COLUMN_ROLE_INNER
                    and prev_role in (COLUMN_ROLE_EDGE, COLUMN_ROLE_CORNER)
                )
                or (
                    not is_custom_edge
                    and default_new_role in (COLUMN_ROLE_EDGE, COLUMN_ROLE_CORNER)
                    and prev_role == COLUMN_ROLE_INNER
                    and not prev_def_role
                    and (
                        abs(float(prev.get("x_grid_m", rec["x_grid_m"]) or rec["x_grid_m"]) - rec["x_grid_m"]) > 1e-3
                        or abs(float(prev.get("y_grid_m", rec["y_grid_m"]) or rec["y_grid_m"]) - rec["y_grid_m"]) > 1e-3
                    )
                )
            )
            role = default_new_role if (topology_changed or prev_role not in COLUMN_ROLE_OPTIONS) else prev_role
            rec["role"] = role
            rec["default_role"] = default_new_role
            rec["active"] = bool(prev.get("active", True))
            rec["orientation_deg"] = 90 if int(prev.get("orientation_deg", 0) or 0) == 90 else 0
            rec["edge_align"] = e_al
            if exp_pair is not None:
                rec["edge_x"], rec["edge_y"] = exp_pair
                rec["custom_edges"] = True
            else:
                ov_ex = prev.get("edge_x") if (prev.get("custom_edges") and not topology_changed) else None
                ov_ey = prev.get("edge_y") if (prev.get("custom_edges") and not topology_changed) else None
                ex, ey = infer_edges_for_role(role, rec["ix"], rec["iy"], nx, ny, xs, ys, ov_ex, ov_ey)
                rec["edge_x"] = ex
                rec["edge_y"] = ey
                if prev.get("custom_edges") and not topology_changed:
                    rec["custom_edges"] = True

    _preserve_move_offsets(fresh, raw_map if (isinstance(raw_map, dict) and raw_map) else base_map)
    if mutate:
        container.column_layout = fresh
    return fresh


def _lookup_column_rec(info: Any, axis_id: str, story_index: Optional[int] = None) -> Optional[Dict[str, Any]]:
    if story_index is not None:
        container = _get_story_column_layout_container(info, int(story_index))
        st_map = getattr(container, "column_layout", None) if container is not None else None
        if isinstance(st_map, dict) and axis_id in st_map and isinstance(st_map[axis_id], dict):
            return st_map[axis_id]
    else:
        bm = getattr(info, "basement", None)
        if bm is not None and bool(getattr(bm, "enabled", False)):
            bm_map = getattr(bm, "column_layout", None)
            if isinstance(bm_map, dict) and axis_id in bm_map and isinstance(bm_map[axis_id], dict):
                return bm_map[axis_id]
        stories = getattr(info, "stories", None) or []
        if stories:
            t1_map = getattr(stories[0], "column_layout", None)
            if isinstance(t1_map, dict) and axis_id in t1_map and isinstance(t1_map[axis_id], dict):
                return t1_map[axis_id]
    cmap = getattr(info, "column_layout", None)
    if isinstance(cmap, dict) and axis_id in cmap and isinstance(cmap[axis_id], dict):
        return cmap[axis_id]
    return None


def get_active_column_axes(info: Any, story_index: Optional[int] = None) -> List[str]:
    """Trả về danh sách các trục cột đang được chọn vẽ & tính toán (toàn nền hoặc riêng tầng story_index)."""
    cmap = sync_story_column_layout(info, story_index, mutate=False) if story_index is not None else sync_column_layout_with_grid(info, mutate=False)
    return [ax for ax in cmap.keys() if is_column_active(info, ax, story_index=story_index)]


def is_column_active(info: Any, axis_id: str, story_index: Optional[int] = None) -> bool:
    rec = _lookup_column_rec(info, axis_id, story_index=story_index)
    if not isinstance(rec, dict):
        return True
    return bool(rec.get("active", True))


def resolve_column_placement(
    info: Any,
    axis_id: str,
    b_mm: int,
    h_mm: int,
    use_eccentric: bool = True,
    story_index: Optional[int] = None,
) -> Dict[str, Any]:
    """
    Giải mã vị trí hình học thực của cột tại nút axis_id:
    Quy ước thống nhất toàn hệ thống (FEM 2D/3D, 3D BIM, DXF, 2D CAD):
    - Cạnh theo phương X: dim_x_m = h_mm / 1000.0
    - Cạnh theo phương Y: dim_y_m = b_mm / 1000.0
    """
    cmap = sync_story_column_layout(info, story_index, mutate=False) if story_index is not None else sync_column_layout_with_grid(info, mutate=False)
    rec = _lookup_column_rec(info, axis_id, story_index=story_index) or cmap.get(axis_id)
    if rec is None:
        return {
            "axis_id": axis_id,
            "active": True,
            "role": COLUMN_ROLE_INNER,
            "edge_x": 0,
            "edge_y": 0,
            "x_grid_m": 0.0,
            "y_grid_m": 0.0,
            "x_center_m": 0.0,
            "y_center_m": 0.0,
            "dx_m": 0.0,
            "dy_m": 0.0,
            "dim_x_m": round(max(0.10, float(h_mm) / 1000.0), 4),
            "dim_y_m": round(max(0.10, float(b_mm) / 1000.0), 4),
            "x0_m": -round(max(0.10, float(h_mm) / 1000.0) / 2.0, 4),
            "x1_m": round(max(0.10, float(h_mm) / 1000.0) / 2.0, 4),
            "y0_m": -round(max(0.10, float(b_mm) / 1000.0) / 2.0, 4),
            "y1_m": round(max(0.10, float(b_mm) / 1000.0) / 2.0, 4),
        }

    orient_deg = 90 if int(rec.get("orientation_deg", 0) or 0) == 90 else 0
    if orient_deg == 90:
        dim_x = max(0.10, float(b_mm) / 1000.0)
        dim_y = max(0.10, float(h_mm) / 1000.0)
    else:
        dim_x = max(0.10, float(h_mm) / 1000.0)
        dim_y = max(0.10, float(b_mm) / 1000.0)
    xg = float(rec["x_grid_m"])
    yg = float(rec["y_grid_m"])
    ex = int(rec.get("edge_x", 0)) if use_eccentric else 0
    ey = int(rec.get("edge_y", 0)) if use_eccentric else 0

    move_dx = float(rec.get("move_dx_m", 0.0) or 0.0)
    move_dy = float(rec.get("move_dy_m", 0.0) or 0.0)
    dx = ex * (0.5 * dim_x) + move_dx
    dy = ey * (0.5 * dim_y) + move_dy
    xc = round(xg + dx, 4)
    yc = round(yg + dy, 4)
    return {
        "axis_id": axis_id,
        "active": bool(rec.get("active", True)),
        "role": str(rec.get("role", COLUMN_ROLE_INNER)),
        "edge_x": ex,
        "edge_y": ey,
        "x_grid_m": round(xg, 4),
        "y_grid_m": round(yg, 4),
        "x_center_m": xc,
        "y_center_m": yc,
        "dx_m": round(dx, 4),
        "dy_m": round(dy, 4),
        "dim_x_m": round(dim_x, 4),
        "dim_y_m": round(dim_y, 4),
        "x0_m": round(xc - 0.5 * dim_x, 4),
        "x1_m": round(xc + 0.5 * dim_x, 4),
        "y0_m": round(yc - 0.5 * dim_y, 4),
        "y1_m": round(yc + 0.5 * dim_y, 4),
    }


def infer_default_beam_position_role(
    info: Any,
    x1_m: float,
    y1_m: float,
    x2_m: float,
    y2_m: float,
    is_secondary: bool = False,
) -> str:
    """Tự động nhận diện Dầm biên / Dầm giữa dựa trên biên hệ lưới trục."""
    if is_secondary:
        return BEAM_POS_INNER
    xs = info.grid.x_coords_m
    ys = info.grid.y_coords_m
    if not xs or not ys:
        return BEAM_POS_INNER
    x_min, x_max = float(xs[0]), float(xs[-1])
    y_min, y_max = float(ys[0]), float(ys[-1])
    tol = 1e-3

    is_horiz = abs(y2_m - y1_m) <= abs(x2_m - x1_m)
    if is_horiz:
        ym = 0.5 * (y1_m + y2_m)
        if abs(ym - y_min) <= tol or abs(ym - y_max) <= tol:
            return BEAM_POS_EDGE
        return BEAM_POS_INNER

    xm = 0.5 * (x1_m + x2_m)
    if abs(xm - x_min) <= tol or abs(xm - x_max) <= tol:
        return BEAM_POS_EDGE
    return BEAM_POS_INNER


def resolve_beam_placement(
    info: Any,
    x1_m: float,
    y1_m: float,
    x2_m: float,
    y2_m: float,
    b_mm: int,
    position_role: str = "",
    is_secondary: bool = False,
) -> Dict[str, Any]:
    """
    Giải tọa độ tim dầm thực tế (x1_eff, y1_eff) -> (x2_eff, y2_eff) và hộp bao mặt bằng:
    - Dầm biên: dịch tim dầm vào phía trong công trình một khoảng ±b_mm/2 để mép ngoài dầm
      phẳng hoàn toàn với mép ngoài cột biên/góc và đường biên lưới.
    - Dầm giữa / Dầm phụ: giữ nguyên tim trùng trục.
    """
    role = position_role if position_role in BEAM_POS_OPTIONS else infer_default_beam_position_role(
        info, x1_m, y1_m, x2_m, y2_m, is_secondary=is_secondary
    )
    b_m = max(0.10, float(b_mm) / 1000.0)
    half_b = 0.5 * b_m
    xs = info.grid.x_coords_m
    ys = info.grid.y_coords_m
    x_min = float(xs[0]) if xs else 0.0
    x_max = float(xs[-1]) if xs else 0.0
    y_min = float(ys[0]) if ys else 0.0
    y_max = float(ys[-1]) if ys else 0.0
    mid_x = 0.5 * (x_min + x_max)
    mid_y = 0.5 * (y_min + y_max)
    tol_edge = 1e-3

    is_horiz = abs(y2_m - y1_m) <= abs(x2_m - x1_m)
    dx_off = 0.0
    dy_off = 0.0
    edge_sign = 0

    if role == BEAM_POS_EDGE:
        if is_horiz:
            ym = 0.5 * (y1_m + y2_m)
            if (ym <= y_min + tol_edge) or (ym >= y_max - tol_edge):
                edge_sign = 1 if ym <= mid_y + 1e-6 else -1
                dy_off = edge_sign * half_b
            else:
                role = BEAM_POS_INNER
        else:
            xm = 0.5 * (x1_m + x2_m)
            if (xm <= x_min + tol_edge) or (xm >= x_max - tol_edge):
                edge_sign = 1 if xm <= mid_x + 1e-6 else -1
                dx_off = edge_sign * half_b
            else:
                role = BEAM_POS_INNER

    ex1 = round(float(x1_m) + dx_off, 4)
    ey1 = round(float(y1_m) + dy_off, 4)
    ex2 = round(float(x2_m) + dx_off, 4)
    ey2 = round(float(y2_m) + dy_off, 4)

    if is_horiz:
        bx0, bx1 = min(ex1, ex2), max(ex1, ex2)
        by0, by1 = round(0.5 * (ey1 + ey2) - half_b, 4), round(0.5 * (ey1 + ey2) + half_b, 4)
    else:
        bx0, bx1 = round(0.5 * (ex1 + ex2) - half_b, 4), round(0.5 * (ex1 + ex2) + half_b, 4)
        by0, by1 = min(ey1, ey2), max(ey1, ey2)

    return {
        "position_role": role,
        "orientation": "X" if is_horiz else "Y",
        "edge_sign": edge_sign,
        "dx_off_m": round(dx_off, 4),
        "dy_off_m": round(dy_off, 4),
        "x1_m": ex1,
        "y1_m": ey1,
        "x2_m": ex2,
        "y2_m": ey2,
        "bbox_2d": (bx0, by0, bx1, by1),
        "b_m": round(b_m, 4),
    }


def resolve_footing_eccentricity_from_column(
    info: Any,
    axis_id: str,
    dim_x_m: float,
    dim_y_m: float,
    col_b_mm: int,
    col_h_mm: int,
    concentric: bool = False,
    position_override: str = "auto",
    edge_x_override: Optional[int] = None,
    edge_y_override: Optional[int] = None,
) -> Dict[str, Any]:
    """
    Tính tự động tọa độ tâm móng & độ lệch tâm thực dựa vào vị trí cột (Cột góc / Cột biên / Cột giữa)
    hoặc tùy biến vị trí móng của người dùng (`position_override`: auto / corner / edge / inner):
    - Nếu concentric=True hoặc position_override='inner': tâm móng trùng tâm cột thực (e_x = e_y = 0).
    - Nếu position_override='corner': ép mép ngoài móng phẳng cả 2 biên (ưu tiên edge_x/y_override nếu có).
    - Nếu position_override='edge': ép mép ngoài móng phẳng 1 biên (ưu tiên edge_x/y_override hoặc biên gần nhất).
    - Nếu position_override='auto': tự nhận diện theo vị trí cột góc / biên / giữa.
    """
    col_p = resolve_column_placement(info, axis_id, col_b_mm, col_h_mm, use_eccentric=True)
    xc = float(col_p["x_center_m"])
    yc = float(col_p["y_center_m"])
    xg = float(col_p["x_grid_m"])
    yg = float(col_p["y_grid_m"])
    ex_dir = int(col_p["edge_x"])
    ey_dir = int(col_p["edge_y"])
    eff_role = col_p["role"]

    grid = getattr(info, "grid", None)
    max_x = sum(float(s) for s in getattr(grid, "x_spans_m", [4.0])) if grid is not None else 4.0
    max_y = sum(float(s) for s in getattr(grid, "y_spans_m", [4.5])) if grid is not None else 4.5
    near_ex = 1 if xg <= 0.5 * max_x else -1
    near_ey = 1 if yg <= 0.5 * max_y else -1

    pos_ov = str(position_override or "auto").strip().lower()
    if pos_ov == "inner":
        ex_dir, ey_dir = 0, 0
        eff_role = globals().get("COLUMN_ROLE_INNER", "Cột giữa")
        concentric = True
    elif pos_ov == "corner":
        ex_dir = int(edge_x_override) if edge_x_override in (-1, 1) else (ex_dir if ex_dir in (-1, 1) else near_ex)
        ey_dir = int(edge_y_override) if edge_y_override in (-1, 1) else (ey_dir if ey_dir in (-1, 1) else near_ey)
        eff_role = globals().get("COLUMN_ROLE_CORNER", "Cột góc")
        concentric = False
    elif pos_ov == "edge":
        if edge_x_override in (-1, 1) and edge_y_override not in (-1, 1):
            ex_dir, ey_dir = int(edge_x_override), 0
        elif edge_y_override in (-1, 1) and edge_x_override not in (-1, 1):
            ex_dir, ey_dir = 0, int(edge_y_override)
        elif (ex_dir in (-1, 1)) ^ (ey_dir in (-1, 1)):
            pass
        else:
            dist_x = min(abs(xg), abs(max_x - xg))
            dist_y = min(abs(yg), abs(max_y - yg))
            if dist_x <= dist_y:
                ex_dir, ey_dir = near_ex, 0
            else:
                ex_dir, ey_dir = 0, near_ey
        eff_role = globals().get("COLUMN_ROLE_EDGE", "Cột biên")
        concentric = False

    dx_f = max(0.4, float(dim_x_m))
    dy_f = max(0.4, float(dim_y_m))

    if concentric:
        xf, yf = xc, yc
    else:
        if ex_dir == 1:
            xf = xg + 0.5 * dx_f
        elif ex_dir == -1:
            xf = xg - 0.5 * dx_f
        else:
            xf = xc

        if ey_dir == 1:
            yf = yg + 0.5 * dy_f
        elif ey_dir == -1:
            yf = yg - 0.5 * dy_f
        else:
            yf = yc

    ecc_x = round(xf - xc, 4)
    ecc_y = round(yf - yc, 4)
    return {
        "axis_id": axis_id,
        "role": eff_role,
        "edge_x": ex_dir,
        "edge_y": ey_dir,
        "active": col_p["active"],
        "x_grid_m": round(xg, 4),
        "y_grid_m": round(yg, 4),
        "x_col_m": round(xc, 4),
        "y_col_m": round(yc, 4),
        "x_fnd_m": round(xf, 4),
        "y_fnd_m": round(yf, 4),
        "ecc_x_m": ecc_x,
        "ecc_y_m": ecc_y,
        "x0_m": round(xf - 0.5 * dx_f, 4),
        "x1_m": round(xf + 0.5 * dx_f, 4),
        "y0_m": round(yf - 0.5 * dy_f, 4),
        "y1_m": round(yf + 0.5 * dy_f, 4),
    }


def resolve_substructure_beam_placement(
    info: Any,
    axis_dir: str,
    axis_id_start: str,
    axis_id_end: str,
    x1_grid: float,
    y1_grid: float,
    x2_grid: float,
    y2_grid: float,
    b_mm: int,
    position_mode: str = "auto",
) -> Dict[str, Any]:
    """
    Căn biên Giằng móng & Đà kiềng dựa vào vị trí của 2 cột đi qua hoặc chỉ định thủ công (`position_mode`):
    - 'auto': tự căn biên nếu cả 2 cột cùng ép biên về 1 phía (hoặc nằm trùng trục biên lưới), ngược lại đồng tâm.
    - 'edge': ép là dầm biên (mép ngoài phẳng đường trục lưới, ăn vào phía trong nhà).
    - 'edge_flip': ép là dầm biên nhưng đảo chiều ép mép sang phía ngược lại.
    - 'inner': đặt là dầm giữa (đồng tâm trục lưới, dx_off = dy_off = 0).
    """
    _bm_sub = getattr(info, "basement", None)
    _has_bm_sub = bool(_bm_sub is not None and getattr(_bm_sub, "enabled", False))
    cmap = sync_story_column_layout(info, -1 if _has_bm_sub else 0, mutate=False)
    c1 = cmap.get(axis_id_start) or {}
    c2 = cmap.get(axis_id_end) or {}
    b_m = max(0.12, float(b_mm) / 1000.0)
    half_b = 0.5 * b_m

    grid = getattr(info, "grid", None)
    max_x = sum(float(s) for s in getattr(grid, "x_spans_m", [4.0])) if grid is not None else 4.0
    max_y = sum(float(s) for s in getattr(grid, "y_spans_m", [4.5])) if grid is not None else 4.5

    d_u = str(axis_dir or "X").upper()
    pmode = str(position_mode or "auto").strip().lower()
    dx_off = 0.0
    dy_off = 0.0
    role = BEAM_POS_INNER

    if d_u == "X":
        ey1 = int(c1.get("edge_y", 0))
        ey2 = int(c2.get("edge_y", 0))
        col_sign = ey1 if (ey1 != 0 and ey1 == ey2) else 0
        y_mid = 0.5 * (float(y1_grid) + float(y2_grid))
        if abs(y_mid) <= 1e-4:
            grid_sign = 1
        elif abs(y_mid - max_y) <= 1e-4:
            grid_sign = -1
        else:
            grid_sign = 1 if y_mid <= 0.5 * max_y else -1

        if pmode == "inner":
            dy_off = 0.0
            role = BEAM_POS_INNER
        elif pmode == "edge":
            sign = col_sign if col_sign != 0 else grid_sign
            dy_off = sign * half_b
            role = BEAM_POS_EDGE
        elif pmode == "edge_flip":
            sign = -(col_sign if col_sign != 0 else grid_sign)
            dy_off = sign * half_b
            role = BEAM_POS_EDGE
        else:
            # auto: chỉ ép biên khi nằm đúng chu vi biên lưới (hoặc 2 cột cùng bị khóa ép mép thủ công)
            on_y_perim = (abs(y_mid) <= 1e-4 or abs(y_mid - max_y) <= 1e-4)
            both_custom_y = bool(c1.get("custom_edges") and c2.get("custom_edges"))
            eff_sign = (col_sign if (on_y_perim or both_custom_y) else 0)
            if eff_sign == 0 and on_y_perim:
                eff_sign = grid_sign
            if eff_sign != 0:
                dy_off = eff_sign * half_b
                role = BEAM_POS_EDGE
    else:
        ex1 = int(c1.get("edge_x", 0))
        ex2 = int(c2.get("edge_x", 0))
        col_sign = ex1 if (ex1 != 0 and ex1 == ex2) else 0
        x_mid = 0.5 * (float(x1_grid) + float(x2_grid))
        if abs(x_mid) <= 1e-4:
            grid_sign = 1
        elif abs(x_mid - max_x) <= 1e-4:
            grid_sign = -1
        else:
            grid_sign = 1 if x_mid <= 0.5 * max_x else -1

        if pmode == "inner":
            dx_off = 0.0
            role = BEAM_POS_INNER
        elif pmode == "edge":
            sign = col_sign if col_sign != 0 else grid_sign
            dx_off = sign * half_b
            role = BEAM_POS_EDGE
        elif pmode == "edge_flip":
            sign = -(col_sign if col_sign != 0 else grid_sign)
            dx_off = sign * half_b
            role = BEAM_POS_EDGE
        else:
            on_x_perim = (abs(x_mid) <= 1e-4 or abs(x_mid - max_x) <= 1e-4)
            both_custom_x = bool(c1.get("custom_edges") and c2.get("custom_edges"))
            eff_sign = (col_sign if (on_x_perim or both_custom_x) else 0)
            if eff_sign == 0 and on_x_perim:
                eff_sign = grid_sign
            if eff_sign != 0:
                dx_off = eff_sign * half_b
                role = BEAM_POS_EDGE

    return {
        "position_role": role,
        "dx_off_m": round(dx_off, 4),
        "dy_off_m": round(dy_off, 4),
        "x1_m": round(float(x1_grid) + dx_off, 4),
        "y1_m": round(float(y1_grid) + dy_off, 4),
        "x2_m": round(float(x2_grid) + dx_off, 4),
        "y2_m": round(float(y2_grid) + dy_off, 4),
    }


def compute_auto_elevator_shaft_in_stair3(info: Any) -> Dict[str, Any]:
    """
    Tự động tính kích thước thông thủy ô Thang máy (shaft_w_m, shaft_l_m) từ kích thước
    ô Cầu thang 3 vế chữ U khi người dùng bật tùy chọn 'Lồng tâm thang bộ'.
    """
    sw = getattr(info, "stairwell", None)
    ev = getattr(info, "elevator", None)
    if sw is None or ev is None or not bool(getattr(sw, "enabled", False)):
        return {
            "auto_applied": False,
            "is_u3": False,
            "shaft_w_m": float(getattr(ev, "shaft_w_m", 1.6) or 1.6) if ev else 1.6,
            "shaft_l_m": float(getattr(ev, "shaft_l_m", 1.6) or 1.6) if ev else 1.6,
            "outer_w_m": 0.0,
            "outer_l_m": 0.0,
            "stair_w_m": 0.0,
            "stair_l_m": 0.0,
            "feasible": True,
            "note": "Chưa bật cầu thang bộ.",
        }

    st_code = str(getattr(sw, "stair_type_code", "2_ve_chu_U") or "2_ve_chu_U")
    is_u3 = st_code in STAIR_U3_CODES
    s0 = max(0, min(int(getattr(sw, "start_story_index", 0) or 0), max(0, len(info.stories) - 1)))
    sw_rect = info.get_stairwell_rect_in_bay(s0, int(sw.bay_ix), int(sw.bay_iy))
    if sw_rect is not None:
        stair_w = max(0.8, float(sw_rect[2] - sw_rect[0]))
        stair_l = max(0.8, float(sw_rect[3] - sw_rect[1]))
    else:
        bay_lx = float(info.grid.x_spans_m[min(int(sw.bay_ix), len(info.grid.x_spans_m) - 1)])
        bay_ly = float(info.grid.y_spans_m[min(int(sw.bay_iy), len(info.grid.y_spans_m) - 1)])
        stair_w = bay_lx if sw.full_bay else min(bay_lx, max(0.8, float(sw.width_m or 2.4)))
        stair_l = bay_ly if sw.full_bay else min(bay_ly, max(0.8, float(sw.length_m or 4.0)))

    fw = max(0.70, float(getattr(sw, "flight_width_m", 1.0) or 1.0))
    lw = max(0.80, float(getattr(sw, "landing_width_m", fw) or fw))
    span_dir = str(getattr(sw, "span_direction", "Y") or "Y").upper()
    gap_m = 0.05  # Khe hở hoàn thiện tay vịn/kính mỗi phía (50 mm)
    if str(getattr(ev, "shaft_type", "khung_btct")) == "vach_btct":
        t_frame = max(0.14, float(getattr(ev, "wall_thick_mm", 180) or 180) / 1000.0)
    else:
        t_frame = max(0.15, float(getattr(ev, "col_size_mm", 200) or 200) / 1000.0)

    if span_dir == "Y":
        outer_w = stair_w - 2.0 * fw - 2.0 * gap_m
        outer_l = stair_l - max(fw, lw) - gap_m
    else:
        outer_w = stair_w - max(fw, lw) - gap_m
        outer_l = stair_l - 2.0 * fw - 2.0 * gap_m

    raw_in_w = outer_w - 2.0 * t_frame
    raw_in_l = outer_l - 2.0 * t_frame
    feasible = is_u3 and (raw_in_w >= 1.10) and (raw_in_l >= 1.10)
    shaft_w = round(max(1.00, min(2.80, raw_in_w)), 2)
    shaft_l = round(max(1.00, min(2.80, raw_in_l)), 2)

    if not is_u3:
        note = (
            f"Cầu thang đang chọn là dạng '{st_code}' (không phải thang 3 vế chữ U). "
            "Khuyến nghị chọn 1 trong 3 dạng Thang 3 vế chữ U để lồng tâm thang máy chuẩn nhất."
        )
    elif not feasible:
        note = (
            f"Lòng trống giữa thang 3 vế còn hẹp ({raw_in_w:.2f}×{raw_in_l:.2f} m < 1.10×1.10 m). "
            f"Ô thang hiện tại {stair_w:.2f}×{stair_l:.2f} m với vế {fw:.2f} m — nên mở rộng ô thang hoặc giảm bề rộng vế."
        )
    else:
        note = (
            f"Tự tính từ thang 3 vế ({stair_w:.2f}×{stair_l:.2f} m, rộng vế {fw:.2f} m, khung/vách {int(t_frame*1000)} mm): "
            f"phủ bì {outer_w:.2f}×{outer_l:.2f} m → thông thủy giếng thang máy **{shaft_w:.2f} × {shaft_l:.2f} m**."
        )

    return {
        "auto_applied": bool(is_u3),
        "is_u3": bool(is_u3),
        "shaft_w_m": shaft_w,
        "shaft_l_m": shaft_l,
        "outer_w_m": round(max(0.0, outer_w), 2),
        "outer_l_m": round(max(0.0, outer_l), 2),
        "stair_w_m": round(stair_w, 2),
        "stair_l_m": round(stair_l, 2),
        "feasible": feasible,
        "note": note,
    }


def get_effective_continuous_beam_span_m(info: Any, bm: Any, story_index: Optional[int] = None) -> Tuple[float, bool]:
    """
    Tính nhịp tính toán sơ bộ hiệu lực của 1 đoạn dầm (m) có xét trường hợp bỏ cột giữa:
    - Nếu là dầm phụ (is_secondary=True): trả về đúng chiều dài đoạn dầm, is_bridged=False.
    - Nếu là dầm lưới (BX-... hoặc BY-...) đi qua 1 hoặc nhiều giao trục đã bỏ cột:
      trả về tổng chiều dài vượt nhịp giữa 2 cột hoạt động gần nhất ở hai phía và is_bridged=True.
    """
    base_len = float(getattr(bm, "length_m", 0.0) or 0.0)
    if bool(getattr(bm, "is_secondary", False)):
        return base_len, False
    bid = str(getattr(bm, "beam_id", "") or "")
    parts = bid.split("-")
    if len(parts) != 3 or parts[0] not in ("BX", "BY"):
        return base_len, False
    try:
        sp_idx = int(parts[2])
    except ValueError:
        return base_len, False

    grid = info.grid
    if parts[0] == "BX":
        axis_lbl = parts[1]
        x_labels = list(grid.x_labels)
        coords = list(grid.x_coords_m)
        n_nodes = len(x_labels)
        if not (0 <= sp_idx < n_nodes - 1):
            return base_len, False
        left_i = sp_idx
        while left_i > 0 and not is_column_active(info, make_axis_id(x_labels[left_i], axis_lbl), story_index=story_index):
            left_i -= 1
        right_i = sp_idx + 1
        while right_i < n_nodes - 1 and not is_column_active(info, make_axis_id(x_labels[right_i], axis_lbl), story_index=story_index):
            right_i += 1
        eff_len = round(abs(float(coords[right_i]) - float(coords[left_i])), 3)
        return eff_len, (left_i != sp_idx or right_i != sp_idx + 1)

    axis_lbl = parts[1]
    y_labels = list(grid.y_labels)
    coords = list(grid.y_coords_m)
    n_nodes = len(y_labels)
    if not (0 <= sp_idx < n_nodes - 1):
        return base_len, False
    left_i = sp_idx
    while left_i > 0 and not is_column_active(info, make_axis_id(axis_lbl, y_labels[left_i]), story_index=story_index):
        left_i -= 1
    right_i = sp_idx + 1
    while right_i < n_nodes - 1 and not is_column_active(info, make_axis_id(axis_lbl, y_labels[right_i]), story_index=story_index):
        right_i += 1
    eff_len = round(abs(float(coords[right_i]) - float(coords[left_i])), 3)
    return eff_len, (left_i != sp_idx or right_i != sp_idx + 1)
