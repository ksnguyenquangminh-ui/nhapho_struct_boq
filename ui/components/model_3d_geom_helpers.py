"""Hàm hình học cơ sở BIM 3D (Hex8, hộp, bản dốc, danh mục cấu kiện & tra cứu click)."""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Tuple
import plotly.graph_objects as go
from models.project_model import (
    ProjectInfo,
    get_story_scope_note,
    get_story_slab_level_name,
    make_column_axis_id,
)

_BOX_TRIS = (
    (0, 1, 2), (0, 2, 3),  # đáy
    (4, 6, 5), (4, 7, 6),  # đỉnh
    (0, 4, 5), (0, 5, 1),  # trước
    (2, 6, 7), (2, 7, 3),  # sau
    (0, 3, 7), (0, 7, 4),  # trái
    (1, 5, 6), (1, 6, 2),  # phải
)
_BOX_EDGES = (
    (0, 1), (1, 2), (2, 3), (3, 0),
    (4, 5), (5, 6), (6, 7), (7, 4),
    (0, 4), (1, 5), (2, 6), (3, 7),
)


def _append_hex8(
    buf: Tuple[List[float], List[float], List[float], List[int], List[int], List[int], List[str]],
    ex: Optional[List[Optional[float]]],
    ey: Optional[List[Optional[float]]],
    ez: Optional[List[Optional[float]]],
    xs_l: List[float],
    ys_l: List[float],
    zs_l: List[float],
    uid: str,
) -> None:
    """Thêm 1 khối 8 đỉnh (12 tam giác) vào bộ đệm gộp + gắn ánh xạ uid."""
    vx, vy, vz, ii, jj, kk, uids = buf
    base = len(vx)
    vx.extend(round(v, 3) for v in xs_l)
    vy.extend(round(v, 3) for v in ys_l)
    vz.extend(round(v, 3) for v in zs_l)
    for a, b, c in _BOX_TRIS:
        ii.append(base + a)
        jj.append(base + b)
        kk.append(base + c)
    uids.append(uid)

    if ex is not None and ey is not None and ez is not None:
        for u, v in _BOX_EDGES:
            ex.extend([round(xs_l[u], 3), round(xs_l[v], 3), None])
            ey.extend([round(ys_l[u], 3), round(ys_l[v], 3), None])
            ez.extend([round(zs_l[u], 3), round(zs_l[v], 3), None])


def _append_box(
    buf: Tuple[List[float], List[float], List[float], List[int], List[int], List[int], List[str]],
    ex: Optional[List[Optional[float]]],
    ey: Optional[List[Optional[float]]],
    ez: Optional[List[Optional[float]]],
    x0: float,
    y0: float,
    z0: float,
    x1: float,
    y1: float,
    z1: float,
    uid: str = "",
) -> None:
    """Thêm 1 khối hộp chữ nhật (8 đỉnh, 12 tam giác) vào bộ đệm gộp."""
    if x1 <= x0 + 1e-4 or y1 <= y0 + 1e-4 or z1 <= z0 + 1e-4:
        return
    xs_l = [x0, x1, x1, x0, x0, x1, x1, x0]
    ys_l = [y0, y0, y1, y1, y0, y0, y1, y1]
    zs_l = [z0, z0, z0, z0, z1, z1, z1, z1]
    _append_hex8(buf, ex, ey, ez, xs_l, ys_l, zs_l, uid)


def _make_ramp_verts(
    x0: float,
    y0: float,
    x1: float,
    y1: float,
    z_start: float,
    z_end: float,
    thickness: float,
    slope_axis: str,
) -> Optional[Tuple[List[float], List[float], List[float]]]:
    if x1 <= x0 + 1e-4 or y1 <= y0 + 1e-4:
        return None
    xs_l = [round(v, 3) for v in (x0, x1, x1, x0, x0, x1, x1, x0)]
    ys_l = [round(v, 3) for v in (y0, y0, y1, y1, y0, y0, y1, y1)]
    t = max(0.08, float(thickness))
    zs_top = [z_start, z_start, z_end, z_end] if slope_axis == "Y" else [z_start, z_end, z_end, z_start]
    zs_l = [round(z - t, 3) for z in zs_top] + [round(z, 3) for z in zs_top]
    return xs_l, ys_l, zs_l


def _append_ramp(
    buf: Tuple[List[float], List[float], List[float], List[int], List[int], List[int], List[str]],
    ex: Optional[List[Optional[float]]],
    ey: Optional[List[Optional[float]]],
    ez: Optional[List[Optional[float]]],
    x0: float,
    y0: float,
    x1: float,
    y1: float,
    z_start: float,
    z_end: float,
    thickness: float,
    slope_axis: str,
    uid: str = "",
) -> Optional[Dict[str, List[float]]]:
    """Thêm 1 bản thang nghiêng BTCT (1 khối 8 đỉnh) và trả về tọa độ đỉnh cho Three.js."""
    verts = _make_ramp_verts(x0, y0, x1, y1, z_start, z_end, thickness, slope_axis)
    if verts is None:
        return None
    xs_l, ys_l, zs_l = verts
    _append_hex8(buf, ex, ey, ez, xs_l, ys_l, zs_l, uid)
    return {"x": xs_l, "y": ys_l, "z": zs_l}


def _make_mesh_trace(
    buf: Tuple[List[float], List[float], List[float], List[int], List[int], List[int], List[str]],
    color: str,
    opacity: float,
    name: str,
    group: str = "",
) -> Optional[go.Mesh3d]:
    vx, vy, vz, ii, jj, kk, uids = buf
    if not ii:
        return None
    return go.Mesh3d(
        x=vx,
        y=vy,
        z=vz,
        i=ii,
        j=jj,
        k=kk,
        color=color,
        opacity=opacity,
        flatshading=True,
        lighting=dict(ambient=0.52, diffuse=0.85, specular=0.14, roughness=0.75, fresnel=0.12),
        lightposition=dict(x=80, y=-100, z=140),
        name=name,
        meta={"group": group, "boxUids": uids},
        hoverinfo="none",
    )


def _register_element(
    catalog: List[Dict[str, Any]],
    uid: str,
    group: str,
    name: str,
    category: str,
    dimensions: str,
    location: str,
    level: str,
    material: str,
    note: str,
    bbox: Tuple[float, float, float, float, float, float],
    boxes: Optional[List[Tuple[float, float, float, float, float, float]]] = None,
    ramps: Optional[List[Dict[str, List[float]]]] = None,
    piles: Optional[List[Tuple[float, float, float, float, float, float]]] = None,
) -> None:
    x0, y0, z0, x1, y1, z1 = bbox
    rec: Dict[str, Any] = {
        "uid": uid,
        "group": group,
        "name": name,
        "category": category,
        "dimensions": dimensions,
        "location": location,
        "level": level,
        "material": material,
        "note": note,
        "cx": round(0.5 * (x0 + x1), 3),
        "cy": round(0.5 * (y0 + y1), 3),
        "cz": round(0.5 * (z0 + z1), 3),
        "bbox": [round(x0, 3), round(y0, 3), round(z0, 3), round(x1, 3), round(y1, 3), round(z1, 3)],
    }
    if boxes is not None:
        rec["boxes"] = [[round(v, 3) for v in b] for b in boxes]
    if ramps:
        rec["ramps"] = ramps
    if piles:
        rec["piles"] = [[round(v, 3) for v in p] for p in piles]
    catalog.append(rec)


def find_clicked_3d_element(
    catalog: List[Dict[str, Any]],
    selection_point: Dict[str, Any],
) -> Optional[Dict[str, Any]]:
    """Ánh xạ điểm vừa click trên biểu đồ 3D về đúng cấu kiện trong danh mục."""
    if not catalog or not isinstance(selection_point, dict):
        return None

    uid_direct = selection_point.get("uid")
    if isinstance(uid_direct, str) and uid_direct:
        for el in catalog:
            if el["uid"] == uid_direct:
                return el

    box_uids = selection_point.get("boxUids")
    vert_idx = selection_point.get("i")
    if vert_idx is None:
        vert_idx = selection_point.get("pointNumber")
    if isinstance(box_uids, list) and isinstance(vert_idx, (int, float)) and not isinstance(vert_idx, bool):
        b_idx = int(vert_idx) // 8
        if 0 <= b_idx < len(box_uids):
            target_uid = box_uids[b_idx]
            for el in catalog:
                if el["uid"] == target_uid:
                    return el

    cd = selection_point.get("customdata")
    if isinstance(cd, (list, tuple)) and cd:
        cd = cd[0]
    if isinstance(cd, (int, float)) and not isinstance(cd, bool):
        idx = int(cd)
        if 0 <= idx < len(catalog):
            return catalog[idx]
    elif isinstance(cd, str):
        for el in catalog:
            if el["uid"] == cd:
                return el

    px = selection_point.get("x")
    py = selection_point.get("y")
    pz = selection_point.get("z")
    if px is None or py is None or pz is None:
        return None
    px, py, pz = float(px), float(py), float(pz)

    grp = selection_point.get("group")
    pool = [el for el in catalog if el.get("group") == grp] if grp else catalog
    if not pool:
        pool = catalog

    tol = 0.12
    inside: List[Tuple[float, Dict[str, Any]]] = []
    for el in pool:
        x0, y0, z0, x1, y1, z1 = el["bbox"]
        if (x0 - tol <= px <= x1 + tol) and (y0 - tol <= py <= y1 + tol) and (z0 - tol <= pz <= z1 + tol):
            dist = math.sqrt((px - el["cx"]) ** 2 + (py - el["cy"]) ** 2 + (pz - el["cz"]) ** 2)
            inside.append((dist, el))
    if inside:
        inside.sort(key=lambda t: t[0])
        return inside[0][1]

    best_el: Optional[Dict[str, Any]] = None
    best_d = float("inf")
    for el in pool:
        x0, y0, z0, x1, y1, z1 = el["bbox"]
        dx = max(x0 - px, 0.0, px - x1)
        dy = max(y0 - py, 0.0, py - y1)
        dz = max(z0 - pz, 0.0, pz - z1)
        d = math.sqrt(dx * dx + dy * dy + dz * dz)
        if d < best_d:
            best_d = d
            best_el = el
    max_d = 4.0 if grp == "fnd" else 1.5
    return best_el if best_d <= max_d else None

