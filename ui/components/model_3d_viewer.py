"""Trình xem Mô hình Kết cấu 3D (BIM-lite Plotly Mesh3d) siêu mượt 60 FPS — xoay 360° & Click trực tiếp cấu kiện xem thông tin."""

import json
import math
from typing import Any, Dict, List, Optional, Tuple

import plotly.graph_objects as go
import streamlit as st
import streamlit.components.v1 as components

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
    """Thêm 1 khối 8 đỉnh (12 tam giác) vào bộ đệm gộp + gắn ánh xạ uid (O(1) khi click)."""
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
) -> None:
    """Thêm 1 bản thang nghiêng BTCT (chỉ 1 khối 8 đỉnh thay vì hàng chục bậc rời -> giảm 77% tam giác)."""
    if x1 <= x0 + 1e-4 or y1 <= y0 + 1e-4:
        return
    xs_l = [x0, x1, x1, x0, x0, x1, x1, x0]
    ys_l = [y0, y0, y1, y1, y0, y0, y1, y1]
    t = max(0.08, float(thickness))
    if slope_axis == "Y":
        # y0 -> z_start, y1 -> z_end
        zs_top = [z_start, z_start, z_end, z_end]
    else:
        # x0 -> z_start, x1 -> z_end
        zs_top = [z_start, z_end, z_end, z_start]
    zs_l = [z - t for z in zs_top] + zs_top
    _append_hex8(buf, ex, ey, ez, xs_l, ys_l, zs_l, uid)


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
) -> None:
    x0, y0, z0, x1, y1, z1 = bbox
    catalog.append(
        {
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
            "bbox": (round(x0, 3), round(y0, 3), round(z0, 3), round(x1, 3), round(y1, 3), round(z1, 3)),
        }
    )


def find_clicked_3d_element(
    catalog: List[Dict[str, Any]],
    selection_point: Dict[str, Any],
) -> Optional[Dict[str, Any]]:
    """Ánh xạ điểm vừa click trên biểu đồ Plotly 3D về đúng cấu kiện trong danh mục."""
    if not catalog or not isinstance(selection_point, dict):
        return None

    # 1. Tra O(1) trực tiếp từ boxUids + chỉ số đỉnh (i hoặc pointNumber) của Mesh3d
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

    # 2. Tra từ customdata (chấm tâm cấu kiện)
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

    # 3. Dự phòng dò theo tọa độ (x, y, z)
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


def build_building_3d_model_with_catalog(
    info: ProjectInfo,
    show_slabs: bool = True,
    show_beams: bool = True,
    show_columns: bool = True,
    show_foundations: bool = True,
    show_stairs: bool = True,
    show_level_markers: bool = True,
    show_wireframe: bool = False,
    show_pickers: bool = False,
    dark_bg: bool = True,
    height: int = 530,
    selected_uid: Optional[str] = None,
) -> Tuple[go.Figure, List[Dict[str, Any]]]:
    """Dựng mô hình kết cấu 3D nhẹ (WebGL tối ưu FPS) kèm danh mục cấu kiện & ánh xạ click O(1)."""
    info.ensure_story_layouts()
    xs = info.grid.x_coords_m
    ys = info.grid.y_coords_m
    max_x, max_y = xs[-1], ys[-1]

    neck_h_m = max(0.0, round(float(getattr(info.soil, "foundation_neck_height_m", 1.0) or 0.0), 3))
    z_levels: List[float] = [0.0]
    for st_cfg in info.stories:
        z_levels.append(round(z_levels[-1] + float(st_cfg.height_m), 3))

    ftype = info.soil.foundation_type
    f_h = 0.70 if ftype == "Móng cọc ép" else 0.50
    z_top_f = -neck_h_m
    z_bot_f = round(z_top_f - f_h, 3)

    conc_g = info.materials.concrete_grade
    main_r = info.materials.main_rebar_grade
    slab_r = info.materials.slab_rebar_grade
    stir_r = info.materials.stirrup_rebar_grade
    mat_frame = f"Bê tông {conc_g} • Thép dọc {main_r} • Đai {stir_r}"
    mat_slab = f"Bê tông {conc_g} • Thép sàn {slab_r}"
    mat_fnd = f"Bê tông {conc_g} • Thép móng {main_r}"

    def _new_buf():
        return [], [], [], [], [], [], []

    c_buf = _new_buf()
    nk_buf = _new_buf()
    b_buf = _new_buf()
    s1_buf = _new_buf()
    s_buf = _new_buf()
    bc_buf = _new_buf()
    st_buf = _new_buf()
    f_buf = _new_buf()
    p_buf = _new_buf()
    ex: Optional[List[Optional[float]]] = [] if show_wireframe else None
    ey: Optional[List[Optional[float]]] = [] if show_wireframe else None
    ez: Optional[List[Optional[float]]] = [] if show_wireframe else None
    catalog: List[Dict[str, Any]] = []

    t1_s = info.stories[0] if info.stories else None
    first_st_name = t1_s.name if t1_s else "Tầng 1"

    # 1. CỘT THÂN
    if show_columns:
        for s_idx, st_cfg in enumerate(info.stories):
            z0, z1 = z_levels[s_idx], z_levels[s_idx + 1]
            scope_txt = get_story_scope_note(info.stories, s_idx)
            for x, xl in zip(xs, info.grid.x_labels):
                for y, yl in zip(ys, info.grid.y_labels):
                    ax = make_column_axis_id(xl, yl)
                    cb, ch = info.get_column_section_mm(st_cfg, ax)
                    hx = max(0.10, (ch / 1000.0) / 2.0)
                    hy = max(0.10, (cb / 1000.0) / 2.0)
                    uid = f"COL-{ax}-S{s_idx + 1}"
                    bb = (x - hx, y - hy, z0, x + hx, y + hy, z1)
                    _append_box(c_buf, ex, ey, ez, *bb, uid=uid)
                    _register_element(
                        catalog,
                        uid=uid,
                        group="col",
                        name=f"Cột C{ax}-T{s_idx + 1}",
                        category="Cột BTCT (Phần thân)",
                        dimensions=f"b×h = {cb}×{ch} mm • Chiều cao H = {st_cfg.height_m:.2f} m",
                        location=f"Giao trục {xl}-{yl} • Tọa độ ({x:.2f} m, {y:.2f} m)",
                        level=f"{st_cfg.name} ({scope_txt}) • Cos +{z0:.2f} → +{z1:.2f} m",
                        material=mat_frame,
                        note=f"Cột chịu nén lệch tâm 2 phương X–Y; công năng {st_cfg.usage}.",
                        bbox=bb,
                    )

    # 1b. CỔ MÓNG / CỔ CỘT
    if neck_h_m > 1e-4 and (show_columns or show_foundations):
        for x, xl in zip(xs, info.grid.x_labels):
            for y, yl in zip(ys, info.grid.y_labels):
                ax = make_column_axis_id(xl, yl)
                cb, ch = info.get_column_section_mm(t1_s, ax) if t1_s else (220, 300)
                hx = max(0.11, (ch / 1000.0) / 2.0)
                hy = max(0.11, (cb / 1000.0) / 2.0)
                uid = f"NECK-{ax}"
                bb = (x - hx, y - hy, z_top_f, x + hx, y + hy, 0.0)
                _append_box(nk_buf, ex, ey, ez, *bb, uid=uid)
                _register_element(
                    catalog,
                    uid=uid,
                    group="neck",
                    name=f"Cổ móng CM-{ax}",
                    category="Cổ móng / Cổ cột (Kết cấu ngầm)",
                    dimensions=f"b×h = {cb}×{ch} mm • Chiều cao H_cổ = {neck_h_m:.2f} m",
                    location=f"Giao trục {xl}-{yl} • Tọa độ ({x:.2f} m, {y:.2f} m)",
                    level=f"Cổ móng (Móng → {first_st_name}) • Cos -{neck_h_m:.2f} → ±0.00 m",
                    material=mat_frame,
                    note="Đốt cổ cột nối từ mặt móng lên cốt ±0.00; thép chờ đồng bộ ≥ cột Tầng 1.",
                    bbox=bb,
                )

    # 2. HỆ DẦM THÂN & ĐÀ KIỀNG
    if show_beams:
        for s_idx, st_cfg in enumerate(info.stories):
            z_top = z_levels[s_idx + 1]
            slab_lvl = get_story_slab_level_name(info.stories, s_idx)
            for b_idx, bm in enumerate(st_cfg.beams):
                if not bm.active:
                    continue
                bw = max(0.12, bm.b_mm / 1000.0)
                bh = max(0.20, bm.h_mm / 1000.0)
                x0, x1 = min(bm.x1_m, bm.x2_m), max(bm.x1_m, bm.x2_m)
                y0, y1 = min(bm.y1_m, bm.y2_m), max(bm.y1_m, bm.y2_m)
                span_l = math.hypot(x1 - x0, y1 - y0)
                uid = f"BM-S{s_idx + 1}-{b_idx}-{bm.beam_id}"
                if abs(x1 - x0) >= abs(y1 - y0):
                    bb = (x0, y0 - bw / 2.0, z_top - bh, x1, y0 + bw / 2.0, z_top)
                    dir_txt = f"Phương X (từ x={x0:.2f}m → {x1:.2f}m, y={y0:.2f}m)"
                else:
                    bb = (x0 - bw / 2.0, y0, z_top - bh, x0 + bw / 2.0, y1, z_top)
                    dir_txt = f"Phương Y (từ y={y0:.2f}m → {y1:.2f}m, x={x0:.2f}m)"
                _append_box(b_buf, ex, ey, ez, *bb, uid=uid)
                _register_element(
                    catalog,
                    uid=uid,
                    group="beam",
                    name=f"{bm.label or bm.beam_id} ({slab_lvl})",
                    category=f"Hệ Dầm ({bm.beam_type})",
                    dimensions=f"b×h = {bm.b_mm}×{bm.h_mm} mm • Nhịp L = {span_l:.2f} m",
                    location=dir_txt,
                    level=f"{slab_lvl} • Cao độ đỉnh dầm +{z_top:.2f} m",
                    material=mat_frame,
                    note=f"Mã dầm {bm.beam_id} thuộc mặt bằng kết cấu {slab_lvl}.",
                    bbox=bb,
                )

        dk_h = min(0.40, neck_h_m) if neck_h_m >= 0.25 else 0.40
        dk_b_mm, dk_h_mm = 200, int(round(dk_h * 1000))
        for y, yl in zip(ys, info.grid.y_labels):
            uid = f"DK-X-{yl}"
            bb = (0.0, y - 0.10, -dk_h, max_x, y + 0.10, 0.0)
            _append_box(b_buf, ex, ey, ez, *bb, uid=uid)
            _register_element(
                catalog,
                uid=uid,
                group="beam",
                name=f"Đà kiềng DK-X (Trục {yl})",
                category="Hệ Đà kiềng (Giằng móng ±0.00)",
                dimensions=f"b×h = {dk_b_mm}×{dk_h_mm} mm • Tổng dài L = {max_x:.2f} m",
                location=f"Dọc trục {yl} (phương X, y = {y:.2f} m)",
                level=f"{first_st_name} (Cốt ±0.00) • Cos -{dk_h:.2f} → ±0.00 m",
                material=mat_frame,
                note="Hệ giằng liên kết chân cột / đỉnh Cổ móng, đỡ tường & sàn nền Tầng 1.",
                bbox=bb,
            )
        for x, xl in zip(xs, info.grid.x_labels):
            uid = f"DK-Y-{xl}"
            bb = (x - 0.10, 0.0, -dk_h, x + 0.10, max_y, 0.0)
            _append_box(b_buf, ex, ey, ez, *bb, uid=uid)
            _register_element(
                catalog,
                uid=uid,
                group="beam",
                name=f"Đà kiềng DK-Y (Trục {xl})",
                category="Hệ Đà kiềng (Giằng móng ±0.00)",
                dimensions=f"b×h = {dk_b_mm}×{dk_h_mm} mm • Tổng dài L = {max_y:.2f} m",
                location=f"Dọc trục {xl} (phương Y, x = {x:.2f} m)",
                level=f"{first_st_name} (Cốt ±0.00) • Cos -{dk_h:.2f} → ±0.00 m",
                material=mat_frame,
                note="Hệ giằng liên kết chân cột / đỉnh Cổ móng theo chiều sâu nhà.",
                bbox=bb,
            )

    # 3. BẢN SÀN NỀN TẦNG 1 (±0.00) + BẢN SÀN TẦNG 2 → TẦNG MÁI & BAN CÔNG
    if show_slabs:
        h_s1 = 0.10
        for ix in range(len(info.grid.x_spans_m)):
            for iy in range(len(info.grid.y_spans_m)):
                bx0, bx1 = xs[ix], xs[ix + 1]
                by0, by1 = ys[iy], ys[iy + 1]
                uid = f"SLAB-T1-{ix}-{iy}"
                bb = (bx0, by0, -h_s1, bx1, by1, 0.0)
                _append_box(s1_buf, ex, ey, ez, *bb, uid=uid)
                ax_range = f"Trục {info.grid.x_labels[ix]}–{info.grid.x_labels[ix + 1]} / {info.grid.y_labels[iy]}–{info.grid.y_labels[iy + 1]}"
                _register_element(
                    catalog,
                    uid=uid,
                    group="slab1",
                    name=f"Sàn nền {first_st_name} — Ô ({ix},{iy})",
                    category="Bản sàn nền Tầng 1 (Cốt ±0.00)",
                    dimensions=f"Lx×Ly = {bx1 - bx0:.2f}×{by1 - by0:.2f} m • Dày h = {int(round(h_s1 * 1000))} mm • S = {(bx1 - bx0) * (by1 - by0):.2f} m²",
                    location=f"Ô lưới ({ix},{iy}) • {ax_range}",
                    level=f"{first_st_name} (Nền / Đà kiềng) • Cao độ ±0.00 m",
                    material=mat_slab,
                    note="Bản sàn nền Tầng 1 đặt tại cốt ±0.00 (tựa hệ đà kiềng / nền đất đầm chặt).",
                    bbox=bb,
                )

        for s_idx, st_cfg in enumerate(info.stories):
            z_top = z_levels[s_idx + 1]
            slab_lvl = get_story_slab_level_name(info.stories, s_idx)
            for ix in range(len(info.grid.x_spans_m)):
                for iy in range(len(info.grid.y_spans_m)):
                    mode = info.get_bay_mode(st_cfg, ix, iy)
                    if mode in ("Trống", "Cầu thang"):
                        continue
                    hs_mm = info.get_bay_thickness_mm(st_cfg, ix, iy)
                    hs = max(0.08, hs_mm / 1000.0)
                    bx0, bx1 = xs[ix], xs[ix + 1]
                    by0, by1 = ys[iy], ys[iy + 1]
                    sw_rect = info.get_stairwell_rect_in_bay(s_idx, ix, iy)
                    drawn_boxes: List[Tuple[float, float, float, float, float, float]] = []
                    if sw_rect is not None:
                        sx0, sy0, sx1, sy1 = sw_rect
                        if (sx1 - sx0) * (sy1 - sy0) >= 0.90 * (bx1 - bx0) * (by1 - by0):
                            continue
                        if bx1 - sx1 > 0.25:
                            drawn_boxes.append((sx1, by0, z_top - hs, bx1, by1, z_top))
                        if sx0 - bx0 > 0.25:
                            drawn_boxes.append((bx0, by0, z_top - hs, sx0, by1, z_top))
                        if by1 - sy1 > 0.25:
                            drawn_boxes.append((sx0, sy1, z_top - hs, sx1, by1, z_top))
                        if sy0 - by0 > 0.25:
                            drawn_boxes.append((sx0, by0, z_top - hs, sx1, sy0, z_top))
                    else:
                        drawn_boxes.append((bx0, by0, z_top - hs, bx1, by1, z_top))

                    uid = f"SLAB-S{s_idx + 1}-{ix}-{iy}"
                    for db in drawn_boxes:
                        _append_box(s_buf, ex, ey, ez, *db, uid=uid)
                    if drawn_boxes:
                        ax_range = f"Trục {info.grid.x_labels[ix]}–{info.grid.x_labels[ix + 1]} / {info.grid.y_labels[iy]}–{info.grid.y_labels[iy + 1]}"
                        _register_element(
                            catalog,
                            uid=uid,
                            group="slab",
                            name=f"Sàn Ô ({ix},{iy}) — {slab_lvl}",
                            category="Bản sàn BTCT" + (" (Sàn Mái)" if slab_lvl == "Tầng Mái" else ""),
                            dimensions=f"Lx×Ly = {bx1 - bx0:.2f}×{by1 - by0:.2f} m • Dày h = {hs_mm} mm • S = {(bx1 - bx0) * (by1 - by0):.2f} m²",
                            location=f"Ô lưới ({ix},{iy}) • {ax_range}",
                            level=f"{slab_lvl} • Cao độ mặt sàn +{z_top:.2f} m",
                            material=mat_slab,
                            note=f"Trạng thái: {mode} • Công năng tầng: {st_cfg.usage}.",
                            bbox=(bx0, by0, z_top - hs, bx1, by1, z_top),
                        )

            fc = max(0.0, float(st_cfg.front_cantilever_m))
            if fc > 0.05:
                h_fc = max(0.08, float(st_cfg.front_cantilever_h_mm) / 1000.0)
                uid = f"BC-F-S{s_idx + 1}"
                bb = (0.0, -fc, z_top - h_fc, max_x, 0.0, z_top)
                _append_box(bc_buf, ex, ey, ez, *bb, uid=uid)
                _register_element(
                    catalog,
                    uid=uid,
                    group="balcony",
                    name=f"Ban công Trước — {slab_lvl}",
                    category="Ban công / Ô văng công-xôn",
                    dimensions=f"Rộng × Vươn = {max_x:.2f}×{fc:.2f} m • Dày h = {int(st_cfg.front_cantilever_h_mm)} mm",
                    location=f"Mặt tiền (vươn ra trước trục {info.grid.y_labels[0]}: y = -{fc:.2f} → 0.00 m)",
                    level=f"{slab_lvl} • Cao độ +{z_top:.2f} m",
                    material=mat_slab,
                    note="Bản sàn công-xôn vươn mặt tiền (thép chịu mô-men âm lớp trên).",
                    bbox=bb,
                )
            rc = max(0.0, float(st_cfg.rear_cantilever_m))
            if rc > 0.05:
                h_rc = max(0.08, float(st_cfg.rear_cantilever_h_mm) / 1000.0)
                uid = f"BC-R-S{s_idx + 1}"
                bb = (0.0, max_y, z_top - h_rc, max_x, max_y + rc, z_top)
                _append_box(bc_buf, ex, ey, ez, *bb, uid=uid)
                _register_element(
                    catalog,
                    uid=uid,
                    group="balcony",
                    name=f"Ban công Sau — {slab_lvl}",
                    category="Ban công / Ô văng công-xôn",
                    dimensions=f"Rộng × Vươn = {max_x:.2f}×{rc:.2f} m • Dày h = {int(st_cfg.rear_cantilever_h_mm)} mm",
                    location=f"Mặt hậu (vươn ra sau trục {info.grid.y_labels[-1]}: y = {max_y:.2f} → {max_y + rc:.2f} m)",
                    level=f"{slab_lvl} • Cao độ +{z_top:.2f} m",
                    material=mat_slab,
                    note="Bản sàn công-xôn vươn mặt hậu.",
                    bbox=bb,
                )

    # 4. BẢN CẦU THANG BỘ 2 VẾ (3 khối bản nghiêng + chiếu nghỉ/tầng — nhẹ & sắc nét)
    if show_stairs and info.stairwell.enabled:
        sw = info.stairwell
        waist_m = max(0.12, float(getattr(sw, "waist_mm", 140) or 140) / 1000.0)
        for s_idx in range(len(info.stories)):
            sw_rect = info.get_stairwell_rect_in_bay(s_idx, sw.bay_ix, sw.bay_iy)
            if sw_rect is None:
                continue
            sx0, sy0, sx1, sy1 = sw_rect
            z0, z1 = z_levels[s_idx], z_levels[s_idx + 1]
            z_mid = 0.5 * (z0 + z1)
            lx_s, ly_s = sx1 - sx0, sy1 - sy0
            if lx_s <= 0.4 or ly_s <= 0.4:
                continue
            uid = f"STAIR-S{s_idx + 1}"
            if str(sw.span_direction).upper() == "Y":
                land_l = min(0.32 * ly_s, 1.1)
                y_land = sy1 - land_l
                xm = 0.5 * (sx0 + sx1)
                _append_box(st_buf, ex, ey, ez, sx0, y_land, z_mid - waist_m, sx1, sy1, z_mid, uid=uid)
                _append_ramp(st_buf, ex, ey, ez, sx0, sy0, xm - 0.03, y_land, z0, z_mid, waist_m, "Y", uid=uid)
                _append_ramp(st_buf, ex, ey, ez, xm + 0.03, sy0, sx1, y_land, z1, z_mid, waist_m, "Y", uid=uid)
            else:
                land_l = min(0.32 * lx_s, 1.1)
                x_land = sx1 - land_l
                ym = 0.5 * (sy0 + sy1)
                _append_box(st_buf, ex, ey, ez, x_land, sy0, z_mid - waist_m, sx1, sy1, z_mid, uid=uid)
                _append_ramp(st_buf, ex, ey, ez, sx0, sy0, x_land, ym - 0.03, z0, z_mid, waist_m, "X", uid=uid)
                _append_ramp(st_buf, ex, ey, ez, sx0, ym + 0.03, x_land, sy1, z1, z_mid, waist_m, "X", uid=uid)

            scope_txt = get_story_scope_note(info.stories, s_idx)
            _register_element(
                catalog,
                uid=uid,
                group="stair",
                name=f"Cầu thang bộ ({scope_txt})",
                category="Cầu thang bộ BTCT",
                dimensions=f"Ô thang {lx_s:.2f}×{ly_s:.2f} m • Bản dày {sw.waist_mm} mm • {sw.num_steps} bậc",
                location=f"Ô lưới ({sw.bay_ix},{sw.bay_iy}) • Phương vế {sw.span_direction}",
                level=f"{scope_txt} • Cos +{z0:.2f} → +{z1:.2f} m",
                material=mat_slab,
                note=f"Bề rộng vế {sw.flight_width_m:.2f} m • Chiếu nghỉ {sw.landing_width_m:.2f} m.",
                bbox=(sx0, sy0, z0, sx1, sy1, z1),
            )

    # 5. HỆ MÓNG & CỌC ÉP
    if show_foundations:
        if ftype == "Móng băng":
            for x, xl in zip(xs, info.grid.x_labels):
                uid = f"FND-MB-{xl}"
                bb = (x - 0.65, -0.5, z_bot_f, x + 0.65, max_y + 0.5, z_top_f)
                _append_box(f_buf, ex, ey, ez, *bb, uid=uid)
                _register_element(
                    catalog,
                    uid=uid,
                    group="fnd",
                    name=f"Móng băng MB-Trục {xl}",
                    category=f"Hệ Móng ({ftype})",
                    dimensions=f"B = 1.30 m • H = {f_h:.2f} m • Dài = {max_y + 1.0:.2f} m",
                    location=f"Dọc trục {xl} (x = {x:.2f} m)",
                    level=f"Phần Móng • Cos {z_bot_f:.2f} → {z_top_f:.2f} m",
                    material=mat_fnd,
                    note="Móng băng BTCT đỡ hàng cột dọc nhà.",
                    bbox=bb,
                )
        else:
            fl = 1.45 if ftype == "Móng cọc ép" else 1.55
            fb = 1.15 if ftype == "Móng cọc ép" else 1.55
            for x, xl in zip(xs, info.grid.x_labels):
                for y, yl in zip(ys, info.grid.y_labels):
                    ax = make_column_axis_id(xl, yl)
                    uid = f"FND-{ax}"
                    bb = (x - fl / 2.0, y - fb / 2.0, z_bot_f, x + fl / 2.0, y + fb / 2.0, z_top_f)
                    _append_box(f_buf, ex, ey, ez, *bb, uid=uid)
                    pile_note = (
                        f"Đài cọc ép BTCT tiết diện cọc {info.soil.pile_section_mm}×{info.soil.pile_section_mm} mm, L_cọc ≈ {getattr(info.soil, 'pile_length_m', 12.0):.1f} m."
                        if ftype == "Móng cọc ép"
                        else f"Móng đơn BTCT đặt trên nền đất {info.soil.soil_type}."
                    )
                    _register_element(
                        catalog,
                        uid=uid,
                        group="fnd",
                        name=f"Móng M-{ax}",
                        category=f"Hệ Móng ({ftype})",
                        dimensions=f"L×B×H ≈ {fl:.2f}×{fb:.2f}×{f_h:.2f} m (mô hình 3D sơ bộ)",
                        location=f"Giao trục {xl}-{yl} • Tọa độ ({x:.2f} m, {y:.2f} m)",
                        level=f"Phần Móng • Cos {z_bot_f:.2f} → {z_top_f:.2f} m",
                        material=mat_fnd,
                        note=pile_note,
                        bbox=bb,
                    )
                    if ftype == "Móng cọc ép":
                        dp = max(0.20, (info.soil.pile_section_mm or 250) / 1000.0)
                        p_vis_len = min(3.2, max(2.0, float(getattr(info.soil, "pile_length_m", 12.0)) * 0.22))
                        for dx_p in (-0.38, 0.38):
                            _append_box(p_buf, ex, ey, ez, x + dx_p - dp / 2.0, y - dp / 2.0, z_bot_f - p_vis_len, x + dx_p + dp / 2.0, y + dp / 2.0, z_bot_f, uid=uid)

    # Khối đặc dùng opacity=1.0 để GPU bỏ qua bước depth-peeling nặng -> tăng FPS rõ rệt
    fig = go.Figure()
    traces = [
        _make_mesh_trace(c_buf, "#22D3EE" if dark_bg else "#0284C7", 1.0, "Cột BTCT (Phần thân)", group="col"),
        _make_mesh_trace(nk_buf, "#FB7185" if dark_bg else "#E11D48", 1.0, f"Cổ móng / Cổ cột (H={neck_h_m:.2f}m)", group="neck"),
        _make_mesh_trace(b_buf, "#FACC15" if dark_bg else "#D97706", 1.0, "Hệ Dầm & Đà kiềng", group="beam"),
        _make_mesh_trace(s1_buf, "#14B8A6" if dark_bg else "#5EEAD4", 0.48, f"Bản sàn nền {first_st_name} (±0.00)", group="slab1"),
        _make_mesh_trace(s_buf, "#3B82F6" if dark_bg else "#93C5FD", 0.42, "Bản sàn BTCT (Tầng 2 → Tầng Mái)", group="slab"),
        _make_mesh_trace(bc_buf, "#F59E0B", 0.60, "Ban công công-xôn", group="balcony"),
        _make_mesh_trace(st_buf, "#C084FC" if dark_bg else "#9333EA", 1.0, "Cầu thang bộ", group="stair"),
        _make_mesh_trace(f_buf, "#10B981" if dark_bg else "#059669", 1.0, f"Hệ Móng ({ftype})", group="fnd"),
        _make_mesh_trace(p_buf, "#94A3B8" if dark_bg else "#475569", 1.0, "Thân cọc ép BTCT", group="fnd"),
    ]
    for tr in traces:
        if tr is not None:
            fig.add_trace(tr)

    if show_wireframe and ex:
        fig.add_trace(
            go.Scatter3d(
                x=ex,
                y=ey,
                z=ez,
                mode="lines",
                line=dict(color="rgba(226, 232, 240, 0.30)" if dark_bg else "rgba(15, 23, 42, 0.32)", width=1.1),
                showlegend=False,
                hoverinfo="skip",
                meta={"group": "wire"},
            )
        )

    if selected_uid:
        sel_el = next((el for el in catalog if el["uid"] == selected_uid), None)
        if sel_el is not None:
            hl_buf = _new_buf()
            x0, y0, z0, x1, y1, z1 = sel_el["bbox"]
            pad_hl = 0.03
            _append_box(hl_buf, None, None, None, x0 - pad_hl, y0 - pad_hl, z0 - pad_hl, x1 + pad_hl, y1 + pad_hl, z1 + pad_hl, uid=selected_uid)
            hl_tr = _make_mesh_trace(hl_buf, "#F43F5E", 0.65, f"🔍 Đang chọn: {sel_el['name']}", group="highlight")
            if hl_tr is not None:
                fig.add_trace(hl_tr)

    if show_pickers and catalog:
        fig.add_trace(
            go.Scatter3d(
                x=[el["cx"] for el in catalog],
                y=[el["cy"] for el in catalog],
                z=[el["cz"] for el in catalog],
                mode="markers",
                marker=dict(
                    size=[7.5 if el["uid"] == selected_uid else 4.0 for el in catalog],
                    color=["#F43F5E" if el["uid"] == selected_uid else ("rgba(248,250,252,0.72)" if dark_bg else "rgba(15,23,42,0.58)") for el in catalog],
                ),
                text=[f"{el['name']} — {el['category']}" for el in catalog],
                customdata=list(range(len(catalog))),
                hovertemplate="<b>%{text}</b><extra></extra>",
                name="🎯 Điểm tâm chọn",
                meta={"group": "picker"},
            )
        )

    bg_c = "#0B1120" if dark_bg else "#FFFFFF"
    txt_c = "#F8FAFC" if dark_bg else "#0F172A"
    grid_c = "#1E293B" if dark_bg else "#CBD5E1"
    lvl_line_c = "#38BDF8" if dark_bg else "#0369A1"
    lvl_txt_c = "#FDE047" if dark_bg else "#0F172A"

    # 6. COS TÊN TẦNG, CAO ĐỘ TỪNG TẦNG & NHÃN LƯỚI TRỤC
    levels_info: List[Tuple[float, str, str]] = []
    if neck_h_m > 1e-4:
        levels_info.append(
            (
                -neck_h_m,
                f"Cổ móng (-{neck_h_m:.2f}m)",
                f"Chân Cổ móng / Mặt móng | Cao độ: -{neck_h_m:.2f} m | H_cổ = {neck_h_m:.2f} m (Móng → {first_st_name})",
            )
        )
    levels_info.append(
        (
            0.0,
            f"Cốt ±0.00 ({first_st_name} / ĐK)",
            f"Cốt nền ±0.00 m | Đỉnh Cổ móng, Đà kiềng & Sàn nền {first_st_name}",
        )
    )
    for s_idx, st_cfg in enumerate(info.stories):
        zv = z_levels[s_idx + 1]
        scope_txt = get_story_scope_note(info.stories, s_idx)
        slab_lvl = get_story_slab_level_name(info.stories, s_idx)
        lbl_3d = f"{slab_lvl} (+{zv:.2f}m)"
        hov_3d = f"{slab_lvl} (Đỉnh {st_cfg.name} • {scope_txt}) | Chiều cao H = {st_cfg.height_m:.2f} m | Cao độ: +{zv:.2f} m"
        levels_info.append((zv, lbl_3d, hov_3d))

    if show_level_markers and levels_info:
        front_ext = max([0.0] + [float(s.front_cantilever_m) for s in info.stories])
        px_lbl = round(-max(1.05, 0.24 * max_x), 3)
        py_lbl = round(-max(0.85, front_ext + 0.65), 3)
        z_min_pole = min(z for z, _, _ in levels_info)
        z_max_pole = max(z for z, _, _ in levels_info)

        lx: List[Optional[float]] = [px_lbl, px_lbl, None]
        ly: List[Optional[float]] = [py_lbl, py_lbl, None]
        lz: List[Optional[float]] = [z_min_pole, z_max_pole, None]
        for zv, _, _ in levels_info:
            lx.extend([px_lbl, 0.0, 0.0, None])
            ly.extend([py_lbl, py_lbl, 0.0, None])
            lz.extend([zv, zv, zv, None])

        fig.add_trace(
            go.Scatter3d(
                x=lx,
                y=ly,
                z=lz,
                mode="lines",
                line=dict(color=lvl_line_c, width=2.0, dash="dash"),
                showlegend=False,
                hoverinfo="skip",
                meta={"group": "levels"},
            )
        )
        fig.add_trace(
            go.Scatter3d(
                x=[px_lbl] * len(levels_info),
                y=[py_lbl] * len(levels_info),
                z=[z for z, _, _ in levels_info],
                mode="markers+text",
                marker=dict(size=5.0, color=lvl_line_c, symbol="diamond"),
                text=[lbl for _, lbl, _ in levels_info],
                textposition="middle left",
                textfont=dict(size=11, color=lvl_txt_c),
                customdata=[hov for _, _, hov in levels_info],
                hovertemplate="%{customdata}<extra></extra>",
                name="Cos cao độ & Tên tầng",
                meta={"group": "levels"},
            )
        )

        ax_x_pts = list(xs) + [round(max_x + 0.55, 3)] * len(ys)
        ax_y_pts = [round(-max(0.45, front_ext + 0.30), 3)] * len(xs) + list(ys)
        ax_z_pts = [0.0] * (len(xs) + len(ys))
        ax_txts = [f"Trục {xl}" for xl in info.grid.x_labels] + [f"Trục {yl}" for yl in info.grid.y_labels]
        fig.add_trace(
            go.Scatter3d(
                x=ax_x_pts,
                y=ax_y_pts,
                z=ax_z_pts,
                mode="text",
                text=ax_txts,
                textfont=dict(size=10, color="#94A3B8" if dark_bg else "#475569"),
                showlegend=False,
                hoverinfo="skip",
                meta={"group": "levels"},
            )
        )

    tick_zs = [round(z, 2) for z, _, _ in levels_info]
    tick_txts = ["±0.00" if abs(z) < 1e-4 else f"{z:+.2f}" for z in tick_zs]
    neck_ttl = f" | Cổ móng={neck_h_m:.2f}m" if neck_h_m > 1e-4 else ""

    fig.update_layout(
        title=dict(
            text=f"<b>Mô hình Kết cấu 3D (BIM-lite) — {info.project_name} ({info.num_stories} tầng + Tầng Mái, H={info.total_height_m:.2f}m{neck_ttl})</b>",
            font=dict(size=13.5, color=txt_c),
            x=0.02,
        ),
        paper_bgcolor=bg_c,
        height=height,
        margin=dict(l=0, r=0, t=40, b=6),
        uirevision="bim-3d-v2",
        legend=dict(orientation="h", yanchor="bottom", y=0.01, xanchor="center", x=0.5, font=dict(size=10.0, color=txt_c)),
        scene=dict(
            bgcolor=bg_c,
            aspectmode="data",
            xaxis=dict(title="X (m)", color=txt_c, gridcolor=grid_c, backgroundcolor=bg_c),
            yaxis=dict(title="Y (m)", color=txt_c, gridcolor=grid_c, backgroundcolor=bg_c),
            zaxis=dict(
                title="Cao độ Z (m)",
                color=txt_c,
                gridcolor=grid_c,
                backgroundcolor=bg_c,
                tickmode="array",
                tickvals=tick_zs,
                ticktext=tick_txts,
            ),
            camera=dict(eye=dict(x=1.65, y=-1.75, z=1.05)),
        ),
    )
    return fig, catalog


def plot_building_3d_model(
    info: ProjectInfo,
    show_slabs: bool = True,
    show_beams: bool = True,
    show_columns: bool = True,
    show_foundations: bool = True,
    show_stairs: bool = True,
    show_level_markers: bool = True,
    dark_bg: bool = True,
    height: int = 580,
) -> go.Figure:
    """Hàm dựng mô hình 3D tương thích ngược (trả về đối tượng Figure)."""
    fig, _ = build_building_3d_model_with_catalog(
        info=info,
        show_slabs=show_slabs,
        show_beams=show_beams,
        show_columns=show_columns,
        show_foundations=show_foundations,
        show_stairs=show_stairs,
        show_level_markers=show_level_markers,
        dark_bg=dark_bg,
        height=height,
    )
    return fig


def build_interactive_3d_html(
    fig: go.Figure,
    catalog: List[Dict[str, Any]],
    dark_bg: bool = True,
    chart_height: int = 520,
) -> str:
    """Tạo gói HTML/JS nhẹ dùng plotly-gl3d (tải nhanh gấp 3x), bắt trực tiếp plotly_click O(1) không mất góc xoay."""
    fig_json = fig.to_json().replace("</", "<\\/")
    cat_json = json.dumps(catalog, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")

    bg = "#0B1120" if dark_bg else "#FFFFFF"
    card_bg = "#111C33" if dark_bg else "#F8FAFC"
    border = "#1E293B" if dark_bg else "#CBD5E1"
    fg = "#F1F5F9" if dark_bg else "#0F172A"
    muted = "#94A3B8" if dark_bg else "#475569"
    accent = "#38BDF8" if dark_bg else "#0284C7"
    hl_bg = "rgba(244, 63, 94, 0.14)" if dark_bg else "rgba(225, 29, 72, 0.08)"

    tpl = """<!DOCTYPE html>
<html lang="vi">
<head>
<meta charset="utf-8" />
<script src="https://cdn.plot.ly/plotly-gl3d-2.35.2.min.js" onerror="var s=document.createElement('script');s.src='https://cdn.jsdelivr.net/npm/plotly.js-gl3d-dist-min@2.35.2/plotly-gl3d.min.js';s.onerror=function(){var f=document.createElement('script');f.src='https://cdn.plot.ly/plotly-2.35.2.min.js';document.head.appendChild(f);};document.head.appendChild(s);"></script>
<style>
  * { box-sizing: border-box; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; }
  body { margin: 0; padding: 0; background: __BG__; color: __FG__; }
  .wrap { border: 1px solid __BORDER__; border-radius: 10px; overflow: hidden; background: __BG__; }
  .top-bar {
    display: flex; align-items: center; justify-content: space-between; gap: 10px; flex-wrap: wrap;
    padding: 8px 12px; background: __CARD_BG__; border-bottom: 1px solid __BORDER__; font-size: 13px;
  }
  .badge { font-weight: 600; color: __ACCENT__; flex: 1 1 280px; }
  .badge.active { color: #FB7185; }
  .ctrl { display: flex; align-items: center; gap: 8px; flex: 1 1 280px; justify-content: flex-end; }
  select {
    background: __BG__; color: __FG__; border: 1px solid __BORDER__; border-radius: 6px;
    padding: 5px 8px; font-size: 12.5px; max-width: 340px; width: 100%;
  }
  button {
    background: __BG__; color: __FG__; border: 1px solid __BORDER__; border-radius: 6px;
    padding: 5px 10px; font-size: 12.5px; cursor: pointer; white-space: nowrap;
  }
  button:hover { border-color: __ACCENT__; color: __ACCENT__; }
  #plot3d { width: 100%; height: __CH__px; }
  .info-panel {
    padding: 12px 14px; background: __CARD_BG__; border-top: 1px solid __BORDER__;
  }
  .info-empty { color: __MUTED__; font-size: 13px; padding: 4px 2px; }
  .info-title {
    font-size: 14px; font-weight: 700; margin: 0 0 8px 0; padding: 6px 10px;
    border-radius: 6px; background: __HL_BG__; border-left: 4px solid #F43F5E;
  }
  table.prop-tbl { width: 100%; border-collapse: collapse; font-size: 13px; }
  table.prop-tbl th, table.prop-tbl td {
    text-align: left; padding: 6px 10px; border-bottom: 1px solid __BORDER__; vertical-align: top;
  }
  table.prop-tbl th { width: 210px; color: __MUTED__; font-weight: 600; }
  table.prop-tbl tr:last-child th, table.prop-tbl tr:last-child td { border-bottom: none; }
</style>
</head>
<body>
<div class="wrap">
  <div class="top-bar">
    <div id="liveBadge" class="badge">🖱️ Click trực tiếp lên bất kỳ khối cấu kiện nào trên mô hình 3D để xem thông tin chi tiết</div>
    <div class="ctrl">
      <select id="elSelect"><option value="">— Chọn nhanh cấu kiện (tổng __N_CAT__ cấu kiện) —</option></select>
      <button id="btnClear" type="button">🧹 Bỏ chọn</button>
    </div>
  </div>
  <div id="plot3d"></div>
  <div id="infoPanel" class="info-panel">
    <div class="info-empty">💡 Bấm chuột trực tiếp lên khối <b>Cột, Cổ móng, Dầm, Đà kiềng, Sàn Tầng 1 → Tầng Mái, Ban công, Cầu thang hoặc Móng</b> — cấu kiện sẽ phát sáng đỏ và bảng thông số hiện tức thì mà không làm mất góc xoay.</div>
  </div>
</div>

<script>
(function() {
  const FIG = __FIG_JSON__;
  const CATALOG = __CAT_JSON__;
  const BY_UID = {};
  CATALOG.forEach(el => { BY_UID[el.uid] = el; });

  const sel = document.getElementById('elSelect');
  const frag = document.createDocumentFragment();
  CATALOG.forEach(el => {
    const opt = document.createElement('option');
    opt.value = el.uid;
    opt.textContent = '[' + el.category + '] ' + el.name;
    frag.appendChild(opt);
  });
  sel.appendChild(frag);

  function esc(s) {
    return String(s == null ? '' : s)
      .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;');
  }

  function makeBoxMesh(bbox) {
    const pad = 0.03;
    const x0 = bbox[0] - pad, y0 = bbox[1] - pad, z0 = bbox[2] - pad;
    const x1 = bbox[3] + pad, y1 = bbox[4] + pad, z1 = bbox[5] + pad;
    return {
      x: [x0, x1, x1, x0, x0, x1, x1, x0],
      y: [y0, y0, y1, y1, y0, y0, y1, y1],
      z: [z0, z0, z0, z0, z1, z1, z1, z1],
      i: [0, 0, 4, 4, 0, 0, 2, 2, 0, 0, 1, 1],
      j: [1, 2, 6, 7, 4, 5, 6, 7, 3, 7, 5, 6],
      k: [2, 3, 5, 6, 5, 1, 7, 3, 7, 4, 6, 2]
    };
  }

  function matchByPoint(pt, grp) {
    const pool = grp ? CATALOG.filter(e => e.group === grp) : CATALOG;
    const list = pool.length ? pool : CATALOG;
    const px = Number(pt.x), py = Number(pt.y), pz = Number(pt.z);
    if (!Number.isFinite(px) || !Number.isFinite(py) || !Number.isFinite(pz)) return null;

    const tol = 0.12;
    const inside = [];
    for (const el of list) {
      const [x0, y0, z0, x1, y1, z1] = el.bbox;
      if (px >= x0 - tol && px <= x1 + tol && py >= y0 - tol && py <= y1 + tol && pz >= z0 - tol && pz <= z1 + tol) {
        const d = Math.hypot(px - el.cx, py - el.cy, pz - el.cz);
        inside.push({ d, el });
      }
    }
    if (inside.length) {
      inside.sort((a, b) => a.d - b.d);
      return inside[0].el;
    }
    let best = null, bestD = Infinity;
    for (const el of list) {
      const [x0, y0, z0, x1, y1, z1] = el.bbox;
      const dx = Math.max(x0 - px, 0, px - x1);
      const dy = Math.max(y0 - py, 0, py - y1);
      const dz = Math.max(z0 - pz, 0, pz - z1);
      const d = Math.hypot(dx, dy, dz);
      if (d < bestD) { bestD = d; best = el; }
    }
    const maxD = (grp === 'fnd') ? 4.0 : 1.5;
    return (best && bestD <= maxD) ? best : null;
  }

  let gd = null;
  let hlIdx = -1;

  function renderInfo(el) {
    const badge = document.getElementById('liveBadge');
    const panel = document.getElementById('infoPanel');
    if (!el) {
      sel.value = '';
      badge.className = 'badge';
      badge.textContent = '🖱️ Click trực tiếp lên bất kỳ khối cấu kiện nào trên mô hình 3D để xem thông tin chi tiết';
      panel.innerHTML = '<div class="info-empty">💡 Bấm chuột trực tiếp lên khối <b>Cột, Cổ móng, Dầm, Đà kiềng, Sàn Tầng 1 → Tầng Mái, Ban công, Cầu thang hoặc Móng</b> để xem bảng thông số chi tiết.</div>';
      if (gd && hlIdx >= 0 && window.Plotly) {
        Plotly.restyle(gd, { x: [[]], y: [[]], z: [[]], i: [[]], j: [[]], k: [[]], showlegend: false }, [hlIdx]);
      }
      return;
    }

    sel.value = el.uid;
    badge.className = 'badge active';
    badge.textContent = '🔍 Đang chọn: ' + el.name + '  |  ' + el.category + '  |  ' + el.dimensions;
    panel.innerHTML =
      '<div class="info-title">📋 Thông tin chi tiết cấu kiện: ' + esc(el.name) + '</div>' +
      '<table class="prop-tbl">' +
      '<tr><th>Tên / Ký hiệu cấu kiện</th><td><b>' + esc(el.name) + '</b></td></tr>' +
      '<tr><th>Loại cấu kiện</th><td>' + esc(el.category) + '</td></tr>' +
      '<tr><th>Kích thước hình học</th><td><b>' + esc(el.dimensions) + '</b></td></tr>' +
      '<tr><th>Vị trí lưới trục / Ô sàn</th><td>' + esc(el.location) + '</td></tr>' +
      '<tr><th>Tầng / Mặt bằng &amp; Cao độ</th><td>' + esc(el.level) + '</td></tr>' +
      '<tr><th>Vật liệu thiết kế</th><td>' + esc(el.material) + '</td></tr>' +
      '<tr><th>Ghi chú kỹ thuật</th><td>' + esc(el.note) + '</td></tr>' +
      '</table>';

    if (gd && hlIdx >= 0 && window.Plotly) {
      const m = makeBoxMesh(el.bbox);
      Plotly.restyle(gd, {
        x: [m.x], y: [m.y], z: [m.z], i: [m.i], j: [m.j], k: [m.k],
        name: '🔍 ' + el.name, showlegend: true
      }, [hlIdx]);
    }
  }

  sel.addEventListener('change', function() {
    renderInfo(BY_UID[sel.value] || null);
  });
  document.getElementById('btnClear').addEventListener('click', function() {
    renderInfo(null);
  });

  function initPlot() {
    if (!window.Plotly) {
      setTimeout(initPlot, 80);
      return;
    }
    gd = document.getElementById('plot3d');
    const data = (FIG.data || []).slice();
    data.push({
      type: 'mesh3d',
      x: [], y: [], z: [], i: [], j: [], k: [],
      color: '#F43F5E',
      opacity: 0.68,
      flatshading: true,
      name: '🔍 Đang chọn',
      showlegend: false,
      hoverinfo: 'skip',
      meta: { group: 'highlight' }
    });
    hlIdx = data.length - 1;

    const layout = Object.assign({}, FIG.layout || {}, { height: __CH__, autosize: true });
    Plotly.newPlot(gd, data, layout, { displaylogo: false, responsive: true }).then(function() {
      gd.on('plotly_click', function(evt) {
        if (!evt || !evt.points || !evt.points.length) return;
        let chosen = null;
        for (const pt of evt.points) {
          const meta = (pt.data && pt.data.meta) ? pt.data.meta : {};
          const grp = meta.group || null;
          if (grp === 'picker') {
            const idx = Array.isArray(pt.customdata) ? pt.customdata[0] : pt.customdata;
            if (typeof idx === 'number' && idx >= 0 && idx < CATALOG.length) {
              chosen = CATALOG[idx];
              break;
            }
          }
          if (Array.isArray(meta.boxUids)) {
            const vIdx = (typeof pt.i === 'number') ? pt.i : ((typeof pt.pointNumber === 'number') ? pt.pointNumber : -1);
            if (vIdx >= 0) {
              const uid = meta.boxUids[Math.floor(vIdx / 8)];
              if (uid && BY_UID[uid]) {
                chosen = BY_UID[uid];
                break;
              }
            }
          }
        }
        if (!chosen) {
          for (const pt of evt.points) {
            const grp = pt.data && pt.data.meta ? pt.data.meta.group : null;
            if (!grp || grp === 'highlight' || grp === 'levels' || grp === 'wire') continue;
            chosen = matchByPoint(pt, grp);
            if (chosen) break;
          }
        }
        if (!chosen && evt.points[0]) {
          chosen = matchByPoint(evt.points[0], null);
        }
        if (chosen) {
          renderInfo(chosen);
        }
      });
    });
  }
  initPlot();
})();
</script>
</body>
</html>
"""
    return (
        tpl.replace("__BG__", bg)
        .replace("__CARD_BG__", card_bg)
        .replace("__BORDER__", border)
        .replace("__FG__", fg)
        .replace("__MUTED__", muted)
        .replace("__ACCENT__", accent)
        .replace("__HL_BG__", hl_bg)
        .replace("__CH__", str(int(chart_height)))
        .replace("__N_CAT__", str(len(catalog)))
        .replace("__FIG_JSON__", fig_json)
        .replace("__CAT_JSON__", cat_json)
    )


def render_building_3d_expander(info: ProjectInfo, key_prefix: str = "p1") -> None:
    """Hộp thu gọn hiển thị Mô hình Kết cấu 3D siêu mượt & Click trực tiếp cấu kiện xem bảng thông tin."""
    with st.expander("🧊 Xem Mô hình Kết cấu 3D Toàn công trình (BIM-lite — xoay 360° & Click soi cấu kiện)", expanded=False):
        if st.toggle("👁️ Dựng mô hình khối 3D (Cổ móng, Cột, Dầm, Sàn Tầng 1 → Tầng Mái, Cầu thang & Móng)", value=False, key=f"tgl_3d_{key_prefix}"):
            c1, c2, c3, c4, c5, c6, c7 = st.columns(7, gap="small")
            sh_col = c1.checkbox("Cột & Cổ móng", value=True, key=f"3d_col_{key_prefix}")
            sh_bm = c2.checkbox("Dầm & ĐK", value=True, key=f"3d_bm_{key_prefix}")
            sh_sl = c3.checkbox("Sàn T1–Mái", value=True, key=f"3d_sl_{key_prefix}")
            sh_st = c4.checkbox("Cầu thang", value=True, key=f"3d_st_{key_prefix}")
            sh_fn = c5.checkbox("Móng", value=True, key=f"3d_fn_{key_prefix}")
            sh_lv = c6.checkbox("Cos cao độ", value=True, key=f"3d_lv_{key_prefix}")
            sh_wf = c7.checkbox("Khung dây", value=False, help="Bật đường viền cạnh (nặng GPU hơn)", key=f"3d_wf_{key_prefix}")

            dark_bg = bool(st.session_state.get("plan_dark_bg", True))
            fig_3d, catalog = build_building_3d_model_with_catalog(
                info,
                show_slabs=sh_sl,
                show_beams=sh_bm,
                show_columns=sh_col,
                show_foundations=sh_fn,
                show_stairs=sh_st,
                show_level_markers=sh_lv,
                show_wireframe=sh_wf,
                show_pickers=False,
                dark_bg=dark_bg,
                height=520,
            )
            html_3d = build_interactive_3d_html(fig_3d, catalog, dark_bg=dark_bg, chart_height=520)
            components.html(html_3d, height=820, scrolling=True)
