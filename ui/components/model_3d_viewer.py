"""Trình xem Mô hình Kết cấu 3D (BIM-lite Three.js WebGL 60 FPS) — xoay 360°, Cos cao độ & Click trực tiếp cấu kiện xem thông tin."""

import json
import math
from typing import Any, Dict, List, Optional, Tuple

import plotly.graph_objects as go
import streamlit as st
import streamlit.components.v1 as components

from core.design.status_map_3d import enrich_3d_catalog_with_design_results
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


def _build_scene_core(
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
) -> Tuple[go.Figure, List[Dict[str, Any]], Dict[str, Any]]:
    """Dựng đồng bộ dữ liệu hình học BIM (cho cả Three.js WebGL siêu mượt và Plotly tương thích ngược)."""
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
    tie_buf = _new_buf()
    plinth_buf = _new_buf()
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

        from models.substructure_model import (
            get_or_sync_substructure_config,
            resolve_substructure_beams,
            sync_foundation_depth_with_neck,
        )

        neck_h_m = sync_foundation_depth_with_neck(info)
        _sub_cfg_3d = get_or_sync_substructure_config(info)
        _resolved_sub_3d = resolve_substructure_beams(_sub_cfg_3d, neck_column_height_m=neck_h_m)

        # 2a. Hệ GIẰNG MÓNG (GM) đọc chính xác từng đoạn & phương từ Tab 5 (Phần ngầm) tại cốt -H_cổ
        for _tb in _resolved_sub_3d.active_tie_beams:
            _tb_b = max(0.10, float(_tb.b_mm) / 1000.0)
            _tb_h = max(0.15, float(_tb.h_mm) / 1000.0)
            _half_b = _tb_b / 2.0
            _z_top = round(float(_resolved_sub_3d.z_tie_m), 3)
            _z_bot = round(_z_top - _tb_h, 3)
            _x1, _y1 = float(_tb.x1_m), float(_tb.y1_m)
            _x2, _y2 = float(_tb.x2_m), float(_tb.y2_m)
            if str(_tb.axis_dir).upper() == "X" or abs(_x2 - _x1) >= abs(_y2 - _y1):
                _ym = 0.5 * (_y1 + _y2)
                bb = (min(_x1, _x2), _ym - _half_b, _z_bot, max(_x1, _x2), _ym + _half_b, _z_top)
            else:
                _xm = 0.5 * (_x1 + _x2)
                bb = (_xm - _half_b, min(_y1, _y2), _z_bot, _xm + _half_b, max(_y1, _y2), _z_top)
            uid = f"GM-{_tb.pair_id}"
            _append_box(tie_buf, ex, ey, ez, *bb, uid=uid)
            _register_element(
                catalog,
                uid=uid,
                group="tie",
                name=f"Giằng móng {_tb.name} ({_tb.node_start}–{_tb.node_end})",
                category="Hệ Giằng móng (Cốt đỉnh đài/móng)",
                dimensions=f"b×h = {int(_tb.b_mm)}×{int(_tb.h_mm)} mm • Nhịp L = {float(_tb.length_m):.2f} m",
                location=f"Trục {_tb.axis_line} (phương {_tb.axis_dir}) • Nhịp {_tb.node_start}–{_tb.node_end}",
                level=f"Đỉnh đài/móng • Cos {_z_bot:+.2f} → {_z_top:+.2f} m",
                material=mat_fnd,
                note="Giằng móng đồng bộ trực tiếp từ Tab 5 (Phần ngầm), nối trực tiếp giữa các đài/móng.",
                bbox=bb,
            )

        # 2b. Hệ ĐÀ KIỀNG (ĐK) đọc chính xác từng đoạn đã khử trùng từ Tab 5 (Phần ngầm) tại cốt ±0.00
        for _pb in _resolved_sub_3d.active_plinth_beams:
            _pb_b = max(0.10, float(_pb.b_mm) / 1000.0)
            _pb_h = max(0.15, float(_pb.h_mm) / 1000.0)
            _half_b = _pb_b / 2.0
            _z_top = round(float(_resolved_sub_3d.z_plinth_m), 3)
            _z_bot = round(_z_top - _pb_h, 3)
            _x1, _y1 = float(_pb.x1_m), float(_pb.y1_m)
            _x2, _y2 = float(_pb.x2_m), float(_pb.y2_m)
            if str(_pb.axis_dir).upper() == "X" or abs(_x2 - _x1) >= abs(_y2 - _y1):
                _ym = 0.5 * (_y1 + _y2)
                bb = (min(_x1, _x2), _ym - _half_b, _z_bot, max(_x1, _x2), _ym + _half_b, _z_top)
            else:
                _xm = 0.5 * (_x1 + _x2)
                bb = (_xm - _half_b, min(_y1, _y2), _z_bot, _xm + _half_b, max(_y1, _y2), _z_top)
            uid = f"DK-{_pb.segment_id}"
            _append_box(plinth_buf, ex, ey, ez, *bb, uid=uid)
            _register_element(
                catalog,
                uid=uid,
                group="plinth",
                name=f"Đà kiềng {_pb.name} ({_pb.node_start}–{_pb.node_end})",
                category="Hệ Đà kiềng (Cốt nền ±0.00)",
                dimensions=f"b×h = {int(_pb.b_mm)}×{int(_pb.h_mm)} mm • Nhịp L = {float(_pb.length_m):.2f} m",
                location=f"Trục {_pb.axis_line} (phương {_pb.axis_dir}) • Nhịp {_pb.node_start}–{_pb.node_end}",
                level=f"{first_st_name} (Cốt ±0.00) • Cos {_z_bot:+.2f} → {_z_top:+.2f} m",
                material=mat_frame,
                note="Đà kiềng tại cốt ±0.00 nối đỉnh cổ cột, đỡ tường xây và sàn Tầng 1 (đồng bộ từ Tab 5).",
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
                            boxes=drawn_boxes if len(drawn_boxes) > 1 else None,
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

    # 4. BẢN CẦU THANG BỘ 2 VẾ (2 bản thang nghiêng + 1 chiếu nghỉ / tầng)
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
            land_boxes: List[Tuple[float, float, float, float, float, float]] = []
            ramps_list: List[Dict[str, List[float]]] = []
            if str(sw.span_direction).upper() == "Y":
                land_l = min(0.32 * ly_s, 1.1)
                y_land = sy1 - land_l
                xm = 0.5 * (sx0 + sx1)
                lb = (sx0, y_land, z_mid - waist_m, sx1, sy1, z_mid)
                _append_box(st_buf, ex, ey, ez, *lb, uid=uid)
                land_boxes.append(lb)
                r1 = _append_ramp(st_buf, ex, ey, ez, sx0, sy0, xm - 0.03, y_land, z0, z_mid, waist_m, "Y", uid=uid)
                r2 = _append_ramp(st_buf, ex, ey, ez, xm + 0.03, sy0, sx1, y_land, z1, z_mid, waist_m, "Y", uid=uid)
                if r1:
                    ramps_list.append(r1)
                if r2:
                    ramps_list.append(r2)
            else:
                land_l = min(0.32 * lx_s, 1.1)
                x_land = sx1 - land_l
                ym = 0.5 * (sy0 + sy1)
                lb = (x_land, sy0, z_mid - waist_m, sx1, sy1, z_mid)
                _append_box(st_buf, ex, ey, ez, *lb, uid=uid)
                land_boxes.append(lb)
                r1 = _append_ramp(st_buf, ex, ey, ez, sx0, sy0, x_land, ym - 0.03, z0, z_mid, waist_m, "X", uid=uid)
                r2 = _append_ramp(st_buf, ex, ey, ez, sx0, ym + 0.03, x_land, sy1, z1, z_mid, waist_m, "X", uid=uid)
                if r1:
                    ramps_list.append(r1)
                if r2:
                    ramps_list.append(r2)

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
                boxes=land_boxes,
                ramps=ramps_list,
            )

    # 4D. CỘT CẤY TRÊN DẦM CHUYỂN (BẮT ĐẦU TỪ TẦNG 2 TRỞ LÊN)
    if show_columns and getattr(info, "planted_columns", None):
        for pc in info.planted_columns:
            if not bool(getattr(pc, "enabled", True)):
                continue
            pg = info.get_planted_column_geometry(pc)
            if pg is None:
                continue
            s_st_p = int(pg["start_s_idx"])
            s_en_p = int(pg["end_s_idx"])
            if s_st_p >= len(z_levels) or (s_en_p + 1) >= len(z_levels):
                continue
            z0_p = z_levels[s_st_p]
            z1_p = z_levels[s_en_p + 1]
            px_m = float(pg["x_m"])
            py_m = float(pg["y_m"])
            hx_p = max(0.10, (int(pg["col_h_mm"]) / 1000.0) / 2.0)
            hy_p = max(0.10, (int(pg["col_b_mm"]) / 1000.0) / 2.0)
            p_uid = f"PCOL-{pc.col_id}"
            p_bb = (px_m - hx_p, py_m - hy_p, z0_p, px_m + hx_p, py_m + hy_p, z1_p)
            _append_box(c_buf, ex, ey, ez, *p_bb, uid=p_uid)
            _register_element(
                catalog,
                uid=p_uid,
                group="col",
                name=f"Cột cấy {pc.col_id} (trên {pg['transfer_beam_label']})",
                category="Cột cấy BTCT trên Dầm chuyển",
                dimensions=f"b×h = {pg['col_b_mm']}×{pg['col_h_mm']} mm • Cao {z1_p - z0_p:.2f} m",
                location=f"Đặt trên {pg['transfer_beam_label']} tại {pg['pos_m']} m ({px_m:.2f}m, {py_m:.2f}m)",
                level=f"{pg['story_range_label']} • Cos +{z0_p:.2f} → +{z1_p:.2f} m",
                material=mat_frame,
                note="Cột cấy bắt đầu từ tầng trên truyền lực tập trung xuống dầm chuyển (gia cường cốt treo / vai bò).",
                bbox=p_bb,
                boxes=[p_bb],
            )

    # 4C. BÁN HẦM / TẦNG HẦM BTCT (VÁCH CHẮN ĐẤT 4 BIÊN + BẢN ĐÁY CHỐNG THẤM)
    if getattr(info, "basement", None) is not None and info.basement.enabled and xs and ys:
        bm = info.basement
        x_min_b, x_max_b = float(min(xs)), float(max(xs))
        y_min_b, y_max_b = float(min(ys)), float(max(ys))
        tw_b = max(0.20, float(getattr(bm, "wall_thick_mm", 250) or 250) / 1000.0)
        tb_b = max(0.25, float(getattr(bm, "bottom_slab_mm", 300) or 300) / 1000.0)
        ch_b = max(1.80, float(getattr(bm, "clear_height_m", 2.40) or 2.40))
        z_bm_top = 0.0
        z_bm_flr = -ch_b
        z_bm_bot = z_bm_flr - tb_b
        slab_bb = (x_min_b - tw_b, y_min_b - tw_b, z_bm_bot, x_max_b + tw_b, y_max_b + tw_b, z_bm_flr)
        _append_box(f_buf, ex, ey, ez, *slab_bb, uid="BSM-SLAB")
        _register_element(
            catalog,
            uid="BSM-SLAB",
            group="fnd",
            name="Bản đáy chống thấm Tầng hầm",
            category="Bản đáy hầm BTCT chống thấm",
            dimensions=f"{x_max_b - x_min_b + 2*tw_b:.2f}×{y_max_b - y_min_b + 2*tw_b:.2f} m • Dày {bm.bottom_slab_mm} mm",
            location="Toàn mặt bằng tầng hầm",
            level=f"Cos {z_bm_bot:.2f} → {z_bm_flr:.2f} m",
            material=mat_slab,
            note="Bản đáy BTCT chống thấm chịu áp lực đẩy nổi nước ngầm (a_crc <= 0.20 mm).",
            bbox=slab_bb,
            boxes=[slab_bb],
        )
        wall_defs = [
            ("BSM-WALL-L", "Vách chắn đất Trái (Trục X đầu)", (x_min_b - tw_b, y_min_b - tw_b, z_bm_flr, x_min_b, y_max_b + tw_b, z_bm_top)),
            ("BSM-WALL-R", "Vách chắn đất Phải (Trục X cuối)", (x_max_b, y_min_b - tw_b, z_bm_flr, x_max_b + tw_b, y_max_b + tw_b, z_bm_top)),
            ("BSM-WALL-F", "Vách chắn đất Trước (Trục Y đầu)", (x_min_b, y_min_b - tw_b, z_bm_flr, x_max_b, y_min_b, z_bm_top)),
            ("BSM-WALL-B", "Vách chắn đất Sau (Trục Y cuối)", (x_min_b, y_max_b, z_bm_flr, x_max_b, y_max_b + tw_b, z_bm_top)),
        ]
        for w_uid, w_name, w_bb in wall_defs:
            _append_box(f_buf, ex, ey, ez, *w_bb, uid=w_uid)
            _register_element(
                catalog,
                uid=w_uid,
                group="fnd",
                name=w_name,
                category="Tường chắn đất hầm BTCT",
                dimensions=f"Dày {bm.wall_thick_mm} mm • Cao {ch_b:.2f} m (Chôn -{bm.buried_depth_m:.2f} m)",
                location="Chu vi biên tầng hầm",
                level=f"Cos {z_bm_flr:.2f} → ±0.00 m",
                material=mat_slab,
                note="Vách BTCT chống thấm chịu áp lực đất + hoạt tải mặt đất + nước ngầm (a_crc <= 0.20 mm).",
                bbox=w_bb,
                boxes=[w_bb],
            )

    # 4B. THANG MÁY GIA ĐÌNH (HỐ PIT + GIẾNG THANG + DẦM ĐỈNH MÓC TREO)
    if getattr(info, "elevator", None) is not None and info.elevator.enabled and info.stories:
        ev = info.elevator
        s0_ev = max(0, min(int(ev.start_story_index), len(info.stories) - 1))
        s1_ev = max(s0_ev, min(int(ev.end_story_index), len(info.stories) - 1))
        ev_rect = info.get_elevator_rect_in_bay(s0_ev)
        if ev_rect is not None:
            ex0, ey0, ex1, ey1 = ev_rect
            pit_d = max(0.6, float(ev.pit_depth_m or 1.4))
            tw_p = max(0.15, float(ev.pit_wall_mm or 200) / 1000.0)
            tb_p = max(0.20, float(ev.pit_slab_mm or 250) / 1000.0)
            z_ev_top = z_levels[s1_ev + 1]
            # Hố pit âm dưới cốt ±0.000
            pit_bb = (ex0 - tw_p, ey0 - tw_p, -pit_d - tb_p, ex1 + tw_p, ey1 + tw_p, 0.0)
            _append_box(f_buf, ex, ey, ez, *pit_bb, uid="ELEV-PIT")
            _register_element(
                catalog,
                uid="ELEV-PIT",
                group="fnd",
                name=f"Hố pit Thang máy {ev.capacity_kg}kg",
                category="Hố pit BTCT chống thấm",
                dimensions=f"Lọt lòng {ex1 - ex0:.2f}×{ey1 - ey0:.2f} m • Sâu -{pit_d:.2f} m (Đáy {ev.pit_slab_mm}mm / Vách {ev.pit_wall_mm}mm)",
                location=f"Ô lưới {info.get_elevator_bay()}",
                level=f"Cos -{pit_d + tb_p:.2f} → ±0.00 m",
                material=mat_slab,
                note="Kiểm tra chống đẩy nổi, xung lực phanh & nứt a_crc <= 0.20mm.",
                bbox=pit_bb,
                boxes=[pit_bb],
            )
            # 4 cột góc hoặc vách giếng thang
            sh_boxes = []
            bc_e = max(0.18, float(ev.col_size_mm or 200) / 1000.0)
            for cx_e in (ex0, ex1):
                for cy_e in (ey0, ey1):
                    cb_e = (cx_e - 0.5 * bc_e, cy_e - 0.5 * bc_e, 0.0, cx_e + 0.5 * bc_e, cy_e + 0.5 * bc_e, z_ev_top)
                    _append_box(c_buf, ex, ey, ez, *cb_e, uid="ELEV-SHAFT")
                    sh_boxes.append(cb_e)
            _register_element(
                catalog,
                uid="ELEV-SHAFT",
                group="col",
                name=f"Giếng Thang máy {ev.capacity_kg}kg",
                category="Vách BTCT giếng thang" if ev.shaft_type == "vach_btct" else "Khung cột BTCT giếng thang",
                dimensions=f"{ex1 - ex0:.2f}×{ey1 - ey0:.2f} m • Cao {z_ev_top:.2f} m",
                location=f"Ô lưới {info.get_elevator_bay()}",
                level=f"Cos ±0.00 → +{z_ev_top:.2f} m",
                material=mat_slab,
                note="Hệ giếng thang máy gia đình đồng bộ Truyền tải, BOQ & BBS.",
                bbox=(ex0, ey0, 0.0, ex1, ey1, z_ev_top),
                boxes=sh_boxes,
            )
            # Dầm đỉnh móc treo / đỡ máy kéo
            oh_b_m = max(0.20, float(ev.overhead_beam_b_mm or 200) / 1000.0)
            oh_h_m = max(0.25, float(ev.overhead_beam_h_mm or 350) / 1000.0)
            cy_mid_e = 0.5 * (ey0 + ey1)
            oh_bb = (ex0 - 0.15, cy_mid_e - 0.5 * oh_b_m, z_ev_top - oh_h_m, ex1 + 0.15, cy_mid_e + 0.5 * oh_b_m, z_ev_top)
            _append_box(b_buf, ex, ey, ez, *oh_bb, uid="ELEV-OVERHEAD")
            _register_element(
                catalog,
                uid="ELEV-OVERHEAD",
                group="beam",
                name="Dầm đỉnh móc treo Thang máy",
                category="Dầm đỉnh đỡ máy kéo / palăng",
                dimensions=f"{ev.overhead_beam_b_mm}×{ev.overhead_beam_h_mm} mm • L={ex1 - ex0:.2f} m",
                location=f"Đỉnh giếng ô {info.get_elevator_bay()}",
                level=f"Cos +{z_ev_top:.2f} m",
                material=mat_slab,
                note="Tính uốn-cắt TCVN 5574:2018 + móc treo chữ U.",
                bbox=oh_bb,
                boxes=[oh_bb],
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
                    pile_boxes: List[Tuple[float, float, float, float, float, float]] = []
                    if ftype == "Móng cọc ép":
                        dp = max(0.20, (info.soil.pile_section_mm or 250) / 1000.0)
                        p_vis_len = min(3.2, max(2.0, float(getattr(info.soil, "pile_length_m", 12.0)) * 0.22))
                        for dx_p in (-0.38, 0.38):
                            pb = (x + dx_p - dp / 2.0, y - dp / 2.0, z_bot_f - p_vis_len, x + dx_p + dp / 2.0, y + dp / 2.0, z_bot_f)
                            _append_box(p_buf, ex, ey, ez, *pb, uid=uid)
                            pile_boxes.append(pb)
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
                        piles=pile_boxes or None,
                    )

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

    front_ext = max([0.0] + [float(s.front_cantilever_m) for s in info.stories])
    neck_ttl = f" | Cổ móng={neck_h_m:.2f}m" if neck_h_m > 1e-4 else ""
    title_plain = f"Mô hình Kết cấu 3D (BIM-lite) — {info.project_name} ({info.num_stories} tầng + Tầng Mái, H={info.total_height_m:.2f}m{neck_ttl})"

    scene_payload: Dict[str, Any] = {
        "title": title_plain,
        "ftype": ftype,
        "first_st_name": first_st_name,
        "neck_h_m": neck_h_m,
        "max_x": round(max_x, 3),
        "max_y": round(max_y, 3),
        "max_z": round(z_levels[-1], 3),
        "min_z": round(z_bot_f - (2.6 if ftype == "Móng cọc ép" else 0.0), 3),
        "front_ext": round(front_ext, 3),
        "xs": [round(v, 3) for v in xs],
        "ys": [round(v, 3) for v in ys],
        "x_labels": list(info.grid.x_labels),
        "y_labels": list(info.grid.y_labels),
        "levels": [
            {
                "z": round(z, 3),
                "label": lbl,
                "detail": hov,
                "is_datum": abs(z) < 1e-4,
                "is_neck": z < -1e-4,
            }
            for z, lbl, hov in levels_info
        ],
    }

    # Dựng Plotly Figure (tương thích ngược với các test / xuất tĩnh)
    fig = go.Figure()
    traces = [
        _make_mesh_trace(c_buf, "#22D3EE" if dark_bg else "#0284C7", 1.0, "Cột BTCT (Phần thân)", group="col"),
        _make_mesh_trace(nk_buf, "#FB7185" if dark_bg else "#E11D48", 1.0, f"Cổ móng / Cổ cột (H={neck_h_m:.2f}m)", group="neck"),
        _make_mesh_trace(b_buf, "#FACC15" if dark_bg else "#D97706", 1.0, "Hệ Dầm phần thân", group="beam"),
        _make_mesh_trace(tie_buf, "#F97316" if dark_bg else "#EA580C", 1.0, "Hệ Giằng móng / Đà kiềng", group="tie"),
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
                x=ex, y=ey, z=ez, mode="lines",
                line=dict(color="rgba(226, 232, 240, 0.30)" if dark_bg else "rgba(15, 23, 42, 0.32)", width=1.1),
                showlegend=False, hoverinfo="skip", meta={"group": "wire"},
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

    if show_level_markers and levels_info:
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
                x=lx, y=ly, z=lz, mode="lines",
                line=dict(color=lvl_line_c, width=2.0, dash="dash"),
                showlegend=False, hoverinfo="skip", meta={"group": "levels"},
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

    tick_zs = [round(z, 2) for z, _, _ in levels_info]
    tick_txts = ["±0.00" if abs(z) < 1e-4 else f"{z:+.2f}" for z in tick_zs]
    fig.update_layout(
        title=dict(text=f"<b>{title_plain}</b>", font=dict(size=13.5, color=txt_c), x=0.02),
        paper_bgcolor=bg_c,
        height=height,
        margin=dict(l=0, r=0, t=40, b=6),
        scene=dict(
            bgcolor=bg_c,
            aspectmode="data",
            xaxis=dict(title="X (m)", color=txt_c, gridcolor=grid_c, backgroundcolor=bg_c),
            yaxis=dict(title="Y (m)", color=txt_c, gridcolor=grid_c, backgroundcolor=bg_c),
            zaxis=dict(title="Cao độ Z (m)", color=txt_c, gridcolor=grid_c, backgroundcolor=bg_c, tickmode="array", tickvals=tick_zs, ticktext=tick_txts),
            camera=dict(eye=dict(x=1.65, y=-1.75, z=1.05)),
        ),
    )
    return fig, catalog, scene_payload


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
    """Dựng mô hình kết cấu 3D kèm danh mục cấu kiện."""
    fig, catalog, _ = _build_scene_core(
        info=info,
        show_slabs=show_slabs,
        show_beams=show_beams,
        show_columns=show_columns,
        show_foundations=show_foundations,
        show_stairs=show_stairs,
        show_level_markers=show_level_markers,
        show_wireframe=show_wireframe,
        show_pickers=show_pickers,
        dark_bg=dark_bg,
        height=height,
        selected_uid=selected_uid,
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
    fig, _, _ = _build_scene_core(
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
    fig: Optional[go.Figure],
    catalog: List[Dict[str, Any]],
    dark_bg: bool = True,
    chart_height: int = 520,
    scene_payload: Optional[Dict[str, Any]] = None,
    show_status_mode: bool = True,
    controls_bottom: bool = False,
) -> str:
    """Trình xem Three.js WebGL 60 FPS — Raycaster click tức thì, xoay mượt không lag, bật/tắt lớp & góc nhìn client-side."""
    if scene_payload is None:
        max_x = max((el["bbox"][3] for el in catalog), default=4.5)
        max_y = max((el["bbox"][4] for el in catalog), default=15.0)
        max_z = max((el["bbox"][5] for el in catalog), default=13.8)
        min_z = min((el["bbox"][2] for el in catalog), default=-1.5)
        scene_payload = {
            "title": "Mô hình Kết cấu 3D (BIM-lite)",
            "ftype": "Móng",
            "first_st_name": "Tầng 1",
            "neck_h_m": 1.0,
            "max_x": round(max_x, 3),
            "max_y": round(max_y, 3),
            "max_z": round(max_z, 3),
            "min_z": round(min_z, 3),
            "front_ext": 0.0,
            "xs": [0.0, round(max_x, 3)],
            "ys": [0.0, round(max_y, 3)],
            "x_labels": ["1", "2"],
            "y_labels": ["A", "B"],
            "levels": [],
        }

    scene_json = json.dumps(scene_payload, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    cat_json = json.dumps(catalog, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")

    bg = "#0B1120" if dark_bg else "#F8FAFC"
    card_bg = "#111C33" if dark_bg else "#FFFFFF"
    border = "#1E293B" if dark_bg else "#CBD5E1"
    fg = "#F1F5F9" if dark_bg else "#0F172A"
    muted = "#94A3B8" if dark_bg else "#475569"
    accent = "#38BDF8" if dark_bg else "#0284C7"
    hl_bg = "rgba(244, 63, 94, 0.16)" if dark_bg else "rgba(225, 29, 72, 0.09)"
    dark_flag = "true" if dark_bg else "false"

    tpl = r"""<!DOCTYPE html>
<html lang="vi">
<head>
<meta charset="utf-8" />
<script src="https://cdnjs.cloudflare.com/ajax/libs/three.js/r147/three.min.js" onerror="var s=document.createElement('script');s.src='https://cdn.jsdelivr.net/npm/three@0.147.0/build/three.min.js';s.onerror=function(){var u=document.createElement('script');u.src='https://unpkg.com/three@0.147.0/build/three.min.js';document.head.appendChild(u);};document.head.appendChild(s);"></script>
<style>
  * { box-sizing: border-box; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; }
  body { margin: 0; padding: 0; background: __BG__; color: __FG__; }
  .wrap { display: flex; flex-direction: column; border: 1px solid __BORDER__; border-radius: 10px; overflow: hidden; background: __BG__; }
  .wrap.hide-status #modeBar { display: none !important; }
  .wrap.controls-bottom #stageWrap { order: 1; }
  .wrap.controls-bottom .hdr { order: 2; border-top: 1px solid __BORDER__; border-bottom: 1px solid __BORDER__; }
  .wrap.controls-bottom .layers { order: 3; }
  .wrap.controls-bottom #modeBar { order: 4; }
  .wrap.controls-bottom .top-bar { order: 5; }
  .wrap.controls-bottom #infoPanel { order: 6; }
  .hdr {
    display: flex; align-items: center; justify-content: space-between; gap: 8px; flex-wrap: wrap;
    padding: 8px 12px; background: __CARD_BG__; border-bottom: 1px solid __BORDER__;
  }
  .ttl { font-size: 13.5px; font-weight: 700; color: __FG__; }
  .views { display: flex; gap: 5px; flex-wrap: wrap; }
  .layers {
    display: flex; align-items: center; gap: 10px; flex-wrap: wrap;
    padding: 6px 12px; background: __CARD_BG__; border-bottom: 1px solid __BORDER__; font-size: 12.2px;
  }
  .layers label { display: inline-flex; align-items: center; gap: 4px; cursor: pointer; user-select: none; color: __FG__; }
  .dot { width: 9px; height: 9px; border-radius: 2px; display: inline-block; }
  .top-bar {
    display: flex; align-items: center; justify-content: space-between; gap: 10px; flex-wrap: wrap;
    padding: 7px 12px; background: __CARD_BG__; border-bottom: 1px solid __BORDER__; font-size: 12.8px;
  }
  .badge { font-weight: 600; color: __ACCENT__; flex: 1 1 280px; }
  .badge.active { color: #FB7185; }
  .ctrl { display: flex; align-items: center; gap: 6px; flex: 1 1 260px; justify-content: flex-end; }
  select {
    background: __BG__; color: __FG__; border: 1px solid __BORDER__; border-radius: 6px;
    padding: 4px 8px; font-size: 12.3px; max-width: 340px; width: 100%;
  }
  button {
    background: __BG__; color: __FG__; border: 1px solid __BORDER__; border-radius: 6px;
    padding: 4px 9px; font-size: 12px; cursor: pointer; white-space: nowrap;
  }
  button:hover { border-color: __ACCENT__; color: __ACCENT__; }
  #stageWrap { position: relative; width: 100%; height: __CH__px; background: __BG__; overflow: hidden; }
  #stageCanvas { width: 100%; height: 100%; display: block; cursor: grab; touch-action: none; }
  #stageCanvas:active { cursor: grabbing; }
  .hint-pill {
    position: absolute; left: 10px; bottom: 8px; font-size: 11.5px; color: __MUTED__;
    background: rgba(11,17,32,0.68); padding: 3px 8px; border-radius: 6px; pointer-events: none;
  }
  .info-panel {
    padding: 11px 14px; background: __CARD_BG__; border-top: 1px solid __BORDER__;
  }
  .info-empty { color: __MUTED__; font-size: 12.8px; padding: 3px 2px; }
  .info-title {
    font-size: 13.8px; font-weight: 700; margin: 0 0 8px 0; padding: 6px 10px;
    border-radius: 6px; background: __HL_BG__; border-left: 4px solid #F43F5E;
  }
  table.prop-tbl { width: 100%; border-collapse: collapse; font-size: 12.8px; }
  table.prop-tbl th, table.prop-tbl td {
    text-align: left; padding: 5px 10px; border-bottom: 1px solid __BORDER__; vertical-align: top;
  }
  table.prop-tbl th { width: 205px; color: __MUTED__; font-weight: 600; }
  table.prop-tbl tr:last-child th, table.prop-tbl tr:last-child td { border-bottom: none; }
  .mode-bar {
    display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between;
    gap: 8px; padding: 7px 14px; background: __CARD_BG__; border-bottom: 1px solid __BORDER__;
    font-size: 12.2px;
  }
  .mode-btns { display: flex; flex-wrap: wrap; gap: 6px; align-items: center; }
  .mode-btn {
    padding: 4px 10px; border-radius: 6px; border: 1px solid __BORDER__;
    background: transparent; color: __FG__; cursor: pointer; font-size: 12px; font-weight: 600;
  }
  .mode-btn.active {
    background: __ACCENT__; color: #ffffff; border-color: __ACCENT__;
  }
  .status-legend { display: flex; flex-wrap: wrap; gap: 10px; align-items: center; color: __MUTED__; }
  .st-pill { display: inline-flex; align-items: center; gap: 5px; font-weight: 600; }
  .st-tag { display: inline-block; padding: 2px 8px; border-radius: 999px; font-weight: 700; font-size: 11.8px; }
  .st-PASS { background: rgba(22,163,74,0.22); color: #4ADE80; border: 1px solid #16A34A; }
  .st-WARN { background: rgba(245,158,11,0.22); color: #FBBF24; border: 1px solid #F59E0B; }
  .st-FAIL { background: rgba(239,68,68,0.25); color: #F87171; border: 1px solid #EF4444; }
  .st-NONE { background: rgba(100,116,139,0.20); color: __MUTED__; border: 1px solid __BORDER__; }
</style>
</head>
<body>
<div class="wrap __WRAP_CLS__">
  <div class="hdr">
    <div id="sceneTitle" class="ttl"></div>
    <div class="views">
      <button type="button" data-view="iso">🧊 Iso 3D</button>
      <button type="button" data-view="front">↔️ Mặt đứng X</button>
      <button type="button" data-view="side">↕️ Mặt đứng Y</button>
      <button type="button" data-view="top">⬇️ Mặt bằng</button>
      <button type="button" data-view="reset">🔄 Đặt lại</button>
    </div>
  </div>
  <div class="layers">
    <label><input type="checkbox" data-layer="col" checked /><span class="dot" style="background:#22D3EE"></span>Cột</label>
    <label><input type="checkbox" data-layer="neck" checked /><span class="dot" style="background:#FB7185"></span>Cổ móng</label>
    <label><input type="checkbox" data-layer="beam" checked /><span class="dot" style="background:#FACC15"></span>Dầm thân</label>
    <label><input type="checkbox" data-layer="tie" checked /><span class="dot" style="background:#F97316"></span>Giằng móng</label>
    <label><input type="checkbox" data-layer="plinth" checked /><span class="dot" style="background:#A3E635"></span>Đà kiềng</label>
    <label><input type="checkbox" data-layer="slab1" checked /><span class="dot" style="background:#14B8A6"></span>Sàn nền T1</label>
    <label><input type="checkbox" data-layer="slab" checked /><span class="dot" style="background:#3B82F6"></span>Sàn T2–Mái</label>
    <label><input type="checkbox" data-layer="balcony" checked /><span class="dot" style="background:#F59E0B"></span>Ban công</label>
    <label><input type="checkbox" data-layer="stair" checked /><span class="dot" style="background:#C084FC"></span>Cầu thang</label>
    <label><input type="checkbox" data-layer="fnd" checked /><span class="dot" style="background:#10B981"></span>Móng &amp; Cọc</label>
    <label><input type="checkbox" data-layer="levels" checked /><span class="dot" style="background:#38BDF8"></span>Cos cao độ</label>
    <label><input type="checkbox" id="chkEdges" checked />Viền cạnh CAD</label>
  </div>
  <div id="modeBar" class="mode-bar">
    <div class="mode-btns">
      <button type="button" id="btnModeType" class="mode-btn active">🎨 Màu theo cấu kiện</button>
      <button type="button" id="btnModeStatus" class="mode-btn">🚦 Bản đồ Kiểm tra Đạt / Không đạt</button>
    </div>
    <div id="statusLegend" class="status-legend"></div>
  </div>
  <div class="top-bar">
    <div id="liveBadge" class="badge">🖱️ Click trực tiếp lên bất kỳ cấu kiện nào trên mô hình 3D để xem thông tin chi tiết</div>
    <div class="ctrl">
      <select id="elSelect"><option value="">— Chọn nhanh cấu kiện (__N_CAT__ mục) —</option></select>
      <button id="btnClear" type="button">🧹 Bỏ chọn</button>
    </div>
  </div>
  <div id="stageWrap">
    <canvas id="stageCanvas"></canvas>
    <div class="hint-pill">Kéo trái: Xoay 360° · Kéo phải: Di chuyển · Lăn chuột: Zoom · Click: Soi cấu kiện (Click lại cùng chỗ để chọn lớp sau)</div>
  </div>
  <div id="infoPanel" class="info-panel">
    <div class="info-empty">💡 Bấm chuột trực tiếp lên bất kỳ khối <b>Cột, Cổ móng, Dầm, Đà kiềng, Sàn Tầng 1 → Tầng Mái, Ban công, Cầu thang hoặc Móng</b> — cấu kiện phát sáng đỏ và bảng thông số bật ra ngay lập tức (không lag, không mất góc xoay).</div>
  </div>
</div>

<script>
(function() {
  const SCENE_META = __SCENE_JSON__;
  const CATALOG = __CAT_JSON__;
  const DARK_BG = __DARK_BG__;
  const BY_UID = {};
  CATALOG.forEach(el => { BY_UID[el.uid] = el; });

  document.getElementById('sceneTitle').textContent = SCENE_META.title || 'Mô hình Kết cấu 3D (BIM-lite)';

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
      .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
  }

  let highlightFn = function() {};

  function renderInfo(el) {
    const badge = document.getElementById('liveBadge');
    const panel = document.getElementById('infoPanel');
    if (!el) {
      sel.value = '';
      badge.className = 'badge';
      badge.textContent = '🖱️ Click trực tiếp lên bất kỳ cấu kiện nào trên mô hình 3D để xem thông tin chi tiết';
      panel.innerHTML = '<div class="info-empty">💡 Bấm chuột trực tiếp lên khối <b>Cột, Cổ móng, Dầm, Đà kiềng, Sàn Tầng 1 → Tầng Mái, Ban công, Cầu thang hoặc Móng</b> để xem bảng thông số chi tiết.</div>';
      highlightFn(null);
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
      (el.check_status && el.check_status !== 'NONE'
        ? '<tr><th>Trạng thái kiểm tra TCVN</th><td><span class="st-tag st-' + esc(el.check_status) + '">' + esc(el.status_label || el.check_status) + '</span></td></tr>' +
          '<tr><th>Cốt thép bố trí (Bước 4)</th><td><b>' + esc(el.rebar_summary || '—') + '</b></td></tr>' +
          '<tr><th>Chỉ số chịu lực / Hàm lượng</th><td>' + esc(el.check_metric || '—') + '</td></tr>'
        : '') +
      '<tr><th>Ghi chú kỹ thuật</th><td>' + esc(el.note) + '</td></tr>' +
      '</table>';
    highlightFn(el);
  }

  sel.addEventListener('change', function() { renderInfo(BY_UID[sel.value] || null); });
  document.getElementById('btnClear').addEventListener('click', function() { renderInfo(null); });

  function startThree() {
    if (!window.THREE) {
      setTimeout(startThree, 70);
      return;
    }
    const THREE = window.THREE;
    const wrap = document.getElementById('stageWrap');
    const canvas = document.getElementById('stageCanvas');

    let renderer;
    try {
      renderer = new THREE.WebGLRenderer({ canvas: canvas, antialias: true, powerPreference: 'high-performance' });
    } catch (err) {
      document.getElementById('liveBadge').textContent = '⚠️ Trình duyệt chưa bật WebGL — vẫn có thể tra cấu kiện ở danh sách bên phải.';
      return;
    }
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    renderer.setClearColor(DARK_BG ? 0x0B1120 : 0xF8FAFC, 1);

    const scene = new THREE.Scene();
    const camera = new THREE.PerspectiveCamera(42, 1, 0.1, 400);

    // Ánh sáng khối rõ cạnh (Revit/SketchUp style)
    scene.add(new THREE.HemisphereLight(0xFFFFFF, DARK_BG ? 0x1E293B : 0x94A3B8, 0.72));
    const dir1 = new THREE.DirectionalLight(0xFFFFFF, 0.78);
    dir1.position.set(24, 38, 28);
    scene.add(dir1);
    const dir2 = new THREE.DirectionalLight(0xBAE6FD, 0.32);
    dir2.position.set(-22, 16, -26);
    scene.add(dir2);

    // Hệ trục BIM (x, y, z) -> Three.js right-handed (x, z, -y) để Z hướng lên trời & Mặt tiền y=0 hướng về người xem
    function toT(x, y, z) { return new THREE.Vector3(x, z, -y); }

    const layerGroups = {
      col: new THREE.Group(),
      neck: new THREE.Group(),
      beam: new THREE.Group(),
      tie: new THREE.Group(),
      plinth: new THREE.Group(),
      slab1: new THREE.Group(),
      slab: new THREE.Group(),
      balcony: new THREE.Group(),
      stair: new THREE.Group(),
      fnd: new THREE.Group(),
      levels: new THREE.Group()
    };
    Object.values(layerGroups).forEach(g => scene.add(g));

    const matDefs = {
      col:     { color: DARK_BG ? 0x22D3EE : 0x0284C7, opacity: 1.0, transparent: false },
      neck:    { color: DARK_BG ? 0xFB7185 : 0xE11D48, opacity: 1.0, transparent: false },
      beam:    { color: DARK_BG ? 0xFACC15 : 0xD97706, opacity: 1.0, transparent: false },
      tie:     { color: DARK_BG ? 0xF97316 : 0xEA580C, opacity: 1.0, transparent: false },
      plinth:  { color: DARK_BG ? 0xA3E635 : 0x65A30D, opacity: 1.0, transparent: false },
      slab1:   { color: DARK_BG ? 0x14B8A6 : 0x2DD4BF, opacity: 0.48, transparent: true },
      slab:    { color: DARK_BG ? 0x3B82F6 : 0x60A5FA, opacity: 0.42, transparent: true },
      balcony: { color: 0xF59E0B, opacity: 0.62, transparent: true },
      stair:   { color: DARK_BG ? 0xC084FC : 0x9333EA, opacity: 1.0, transparent: false },
      fnd:     { color: DARK_BG ? 0x10B981 : 0x059669, opacity: 1.0, transparent: false },
      pile:    { color: DARK_BG ? 0x94A3B8 : 0x64748B, opacity: 1.0, transparent: false }
    };

    const mats = {};
    Object.keys(matDefs).forEach(k => {
      const d = matDefs[k];
      mats[k] = new THREE.MeshLambertMaterial({
        color: d.color,
        transparent: d.transparent,
        opacity: d.opacity,
        depthWrite: !d.transparent,
        side: (k === 'stair') ? THREE.DoubleSide : THREE.FrontSide
      });
    });

    // Bộ vật liệu Bản đồ Kiểm tra (Đạt / Sát ngưỡng / Không đạt / Chưa thiết kế)
    const statusPalette = {
      PASS: { color: 0x16A34A, emissive: 0x052E16 },
      WARN: { color: 0xF59E0B, emissive: 0x451A03 },
      FAIL: { color: 0xEF4444, emissive: 0x7F1D1D },
      NONE: { color: 0x64748B, emissive: 0x000000 }
    };
    const statusMats = {};
    Object.keys(statusPalette).forEach(st => {
      const sp = statusPalette[st];
      statusMats[st + '_solid'] = new THREE.MeshLambertMaterial({
        color: sp.color,
        emissive: sp.emissive,
        transparent: (st === 'NONE'),
        opacity: (st === 'NONE') ? 0.38 : 0.96,
        depthWrite: (st !== 'NONE'),
        side: THREE.DoubleSide
      });
      statusMats[st + '_slab'] = new THREE.MeshLambertMaterial({
        color: sp.color,
        emissive: (st === 'FAIL') ? sp.emissive : 0x000000,
        transparent: true,
        opacity: (st === 'FAIL') ? 0.72 : ((st === 'WARN') ? 0.56 : 0.34),
        depthWrite: false,
        side: THREE.DoubleSide
      });
    });
    let currentColorMode = (SCENE_META.default_color_mode === 'status' && SCENE_META.status_stats && SCENE_META.status_stats.has_design) ? 'status' : 'type';
    function getMeshDisplayMat(m) {
      if (currentColorMode !== 'status') return m.userData.baseMat || getMeshDisplayMat(m) || mats.col;
      return m.userData.statusMat || statusMats.NONE_solid;
    }

    const unitBoxGeo = new THREE.BoxGeometry(1, 1, 1);
    const unitEdgeGeo = new THREE.EdgesGeometry(unitBoxGeo);
    const edgeMat = new THREE.LineBasicMaterial({
      color: DARK_BG ? 0xCBD5E1 : 0x1E293B,
      transparent: true,
      opacity: DARK_BG ? 0.28 : 0.35
    });

    const pickableMeshes = [];
    const edgeLines = [];

    function addBoxMesh(bb, mat, parentGrp, uid, groupKey, addEdge) {
      const dx = bb[3] - bb[0], dy = bb[4] - bb[1], dz = bb[5] - bb[2];
      if (dx <= 1e-4 || dy <= 1e-4 || dz <= 1e-4) return;
      const mesh = new THREE.Mesh(unitBoxGeo, mat);
      mesh.position.set(0.5 * (bb[0] + bb[3]), 0.5 * (bb[2] + bb[5]), -0.5 * (bb[1] + bb[4]));
      mesh.scale.set(dx, dz, dy);
      const _elInfo = BY_UID[uid] || {}; const _stC = _elInfo.check_status || 'NONE'; const _isSlabG = (groupKey === 'slab' || groupKey === 'slab1' || groupKey === 'balcony'); const _stM = statusMats[_stC + (_isSlabG ? '_slab' : '_solid')] || statusMats.NONE_solid; mesh.userData = { uid: uid, group: groupKey, baseMat: mat, statusMat: _stM };
      parentGrp.add(mesh);
      pickableMeshes.push(mesh);
      if (addEdge) {
        const ln = new THREE.LineSegments(unitEdgeGeo, edgeMat);
        ln.position.copy(mesh.position);
        ln.scale.copy(mesh.scale);
        parentGrp.add(ln);
        edgeLines.push(ln);
      }
    }

    const rampIndices = [0,1,2, 0,2,3, 4,6,5, 4,7,6, 0,4,5, 0,5,1, 2,6,7, 2,7,3, 0,3,7, 0,7,4, 1,5,6, 1,6,2];
    function addRampMesh(rmp, mat, parentGrp, uid, groupKey) {
      const pos = [];
      for (let k = 0; k < 8; k++) {
        pos.push(rmp.x[k], rmp.z[k], -rmp.y[k]);
      }
      const geo = new THREE.BufferGeometry();
      geo.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3));
      geo.setIndex(rampIndices);
      geo.computeVertexNormals();
      const mesh = new THREE.Mesh(geo, mat);
      const _elInfo = BY_UID[uid] || {}; const _stC = _elInfo.check_status || 'NONE'; const _isSlabG = (groupKey === 'slab' || groupKey === 'slab1' || groupKey === 'balcony'); const _stM = statusMats[_stC + (_isSlabG ? '_slab' : '_solid')] || statusMats.NONE_solid; mesh.userData = { uid: uid, group: groupKey, baseMat: mat, statusMat: _stM };
      parentGrp.add(mesh);
      pickableMeshes.push(mesh);
    }

    // Dựng toàn bộ cấu kiện từ danh mục BIM
    CATALOG.forEach(el => {
      const grp = layerGroups[el.group] || layerGroups.col;
      const mat = mats[el.group] || mats.col;
      const drawEdge = (el.group !== 'pile');
      if (el.ramps && el.ramps.length) {
        (el.boxes || []).forEach(b => addBoxMesh(b, mat, grp, el.uid, el.group, drawEdge));
        el.ramps.forEach(r => addRampMesh(r, mat, grp, el.uid, el.group));
      } else if (el.boxes && el.boxes.length) {
        el.boxes.forEach(b => addBoxMesh(b, mat, grp, el.uid, el.group, drawEdge));
      } else {
        addBoxMesh(el.bbox, mat, grp, el.uid, el.group, drawEdge);
      }
      if (el.piles && el.piles.length) {
        el.piles.forEach(pb => addBoxMesh(pb, mats.pile, grp, el.uid, el.group, false));
      }
    });

    // Dựng Cos cao độ tầng & Nhãn lưới trục (Sprite chữ siêu nét luôn hướng về camera)
    function makeTextSprite(text, colorHex, bgRgba, scaleW) {
      const c = document.createElement('canvas');
      const ctx = c.getContext('2d');
      const fontPx = 30;
      ctx.font = '700 ' + fontPx + 'px -apple-system, Segoe UI, sans-serif';
      const tw = Math.ceil(ctx.measureText(text).width) + 28;
      const th = fontPx + 18;
      c.width = tw;
      c.height = th;
      if (bgRgba) {
        ctx.fillStyle = bgRgba;
        ctx.beginPath();
        ctx.roundRect ? ctx.roundRect(2, 2, tw - 4, th - 4, 8) : ctx.fillRect(2, 2, tw - 4, th - 4);
        ctx.fill();
      }
      ctx.font = '700 ' + fontPx + 'px -apple-system, Segoe UI, sans-serif';
      ctx.fillStyle = colorHex;
      ctx.textAlign = 'center';
      ctx.textBaseline = 'middle';
      ctx.fillText(text, tw / 2, th / 2 + 1);
      const tex = new THREE.CanvasTexture(c);
      tex.minFilter = THREE.LinearFilter;
      const sp = new THREE.Sprite(new THREE.SpriteMaterial({ map: tex, transparent: true, depthTest: false }));
      const aspect = tw / th;
      const hWorld = scaleW || 0.72;
      sp.scale.set(hWorld * aspect, hWorld, 1);
      return sp;
    }

    const maxX = SCENE_META.max_x || 4.5;
    const maxY = SCENE_META.max_y || 15.0;
    const frontExt = SCENE_META.front_ext || 0.0;
    const levels = SCENE_META.levels || [];
    if (levels.length) {
      const pxLbl = -Math.max(1.35, 0.30 * maxX);
      const pyLbl = -Math.max(1.0, frontExt + 0.75);
      const zMinP = Math.min.apply(null, levels.map(l => l.z));
      const zMaxP = Math.max.apply(null, levels.map(l => l.z));
      const poleMat = new THREE.LineDashedMaterial({ color: DARK_BG ? 0x38BDF8 : 0x0369A1, dashSize: 0.35, gapSize: 0.22 });
      const poleGeo = new THREE.BufferGeometry().setFromPoints([toT(pxLbl, pyLbl, zMinP), toT(pxLbl, pyLbl, zMaxP)]);
      const poleLine = new THREE.Line(poleGeo, poleMat);
      poleLine.computeLineDistances();
      layerGroups.levels.add(poleLine);

      const tickGeo = new THREE.OctahedronGeometry(0.16, 0);
      const tickMat = new THREE.MeshBasicMaterial({ color: DARK_BG ? 0x38BDF8 : 0x0284C7 });
      levels.forEach(lv => {
        const gLine = new THREE.BufferGeometry().setFromPoints([
          toT(pxLbl, pyLbl, lv.z),
          toT(0, pyLbl, lv.z),
          toT(0, 0, lv.z)
        ]);
        const ln = new THREE.Line(gLine, poleMat);
        ln.computeLineDistances();
        layerGroups.levels.add(ln);

        const dm = new THREE.Mesh(tickGeo, tickMat);
        dm.position.copy(toT(pxLbl, pyLbl, lv.z));
        layerGroups.levels.add(dm);

        const txtCol = lv.is_datum ? (DARK_BG ? '#FACC15' : '#B45309') : (lv.is_neck ? (DARK_BG ? '#FB7185' : '#BE123C') : (DARK_BG ? '#FDE047' : '#0F172A'));
        const sp = makeTextSprite(lv.label, txtCol, DARK_BG ? 'rgba(11,17,32,0.78)' : 'rgba(255,255,255,0.86)', 0.68);
        sp.position.copy(toT(pxLbl - 1.9, pyLbl, lv.z));
        layerGroups.levels.add(sp);
      });
    }

    // Nhãn trục lưới X & Y tại cốt ±0.00
    const axBg = DARK_BG ? 'rgba(15,23,42,0.65)' : 'rgba(255,255,255,0.82)';
    const axCol = DARK_BG ? '#94A3B8' : '#334155';
    (SCENE_META.xs || []).forEach((x, idx) => {
      const lbl = 'Trục ' + ((SCENE_META.x_labels || [])[idx] || (idx + 1));
      const sp = makeTextSprite(lbl, axCol, axBg, 0.52);
      sp.position.copy(toT(x, -Math.max(0.75, frontExt + 0.55), 0));
      layerGroups.levels.add(sp);
    });
    (SCENE_META.ys || []).forEach((y, idx) => {
      const lbl = 'Trục ' + ((SCENE_META.y_labels || [])[idx] || idx);
      const sp = makeTextSprite(lbl, axCol, axBg, 0.52);
      sp.position.copy(toT(maxX + 0.95, y, 0));
      layerGroups.levels.add(sp);
    });

    // Khối Highlight phát sáng đỏ (tái sử dụng 1 object duy nhất -> 0ms update, không rebuild WebGL)
    const hlGroup = new THREE.Group();
    const hlFill = new THREE.Mesh(
      unitBoxGeo,
      new THREE.MeshBasicMaterial({ color: 0xF43F5E, transparent: true, opacity: 0.42, depthTest: false })
    );
    const hlWire = new THREE.LineSegments(
      unitEdgeGeo,
      new THREE.LineBasicMaterial({ color: 0xFDA4AF, depthTest: false })
    );
    hlGroup.add(hlFill);
    hlGroup.add(hlWire);
    hlGroup.visible = false;
    scene.add(hlGroup);

    // Bộ điều khiển Camera Orbit/Pan/Zoom thuần JS (siêu nhẹ, render theo nhu cầu)
    const minZ = SCENE_META.min_z != null ? SCENE_META.min_z : -2.0;
    const maxZ = SCENE_META.max_z != null ? SCENE_META.max_z : 14.0;
    const baseTarget = toT(maxX * 0.5, maxY * 0.5, (minZ + maxZ) * 0.46);
    const diag = Math.max(8, Math.hypot(maxX + 4, maxY + 4, maxZ - minZ + 2));

    const camState = {
      target: baseTarget.clone(),
      radius: diag * 1.18,
      theta: 0.68,
      phi: 1.12
    };

    let rafId = 0;
    function renderNow() {
      rafId = 0;
      const w = wrap.clientWidth || 720;
      const h = wrap.clientHeight || 520;
      if (canvas.width !== Math.round(w * renderer.getPixelRatio()) || canvas.height !== Math.round(h * renderer.getPixelRatio())) {
        renderer.setSize(w, h, false);
        camera.aspect = w / h;
        camera.updateProjectionMatrix();
      }
      const sinP = Math.sin(camState.phi);
      camera.position.set(
        camState.target.x + camState.radius * sinP * Math.sin(camState.theta),
        camState.target.y + camState.radius * Math.cos(camState.phi),
        camState.target.z + camState.radius * sinP * Math.cos(camState.theta)
      );
      camera.lookAt(camState.target);
      renderer.render(scene, camera);
    }
    function requestRender() {
      if (!rafId) rafId = requestAnimationFrame(renderNow);
    }

    highlightFn = function(el) {
      if (!el) {
        hlGroup.visible = false;
      } else {
        const bb = el.bbox;
        const pad = 0.04;
        hlGroup.position.set(0.5 * (bb[0] + bb[3]), 0.5 * (bb[2] + bb[5]), -0.5 * (bb[1] + bb[4]));
        hlGroup.scale.set((bb[3] - bb[0]) + pad, (bb[5] - bb[2]) + pad, (bb[4] - bb[1]) + pad);
        hlGroup.visible = true;
      }
      requestRender();
    };

    // Các nút góc nhìn nhanh
    function setPresetView(mode) {
      camState.target.copy(baseTarget);
      camState.radius = diag * 1.18;
      if (mode === 'front') { camState.theta = 0.0; camState.phi = Math.PI * 0.5; }
      else if (mode === 'side') { camState.theta = Math.PI * 0.5; camState.phi = Math.PI * 0.5; }
      else if (mode === 'top') { camState.theta = 0.0; camState.phi = 0.06; }
      else { camState.theta = 0.68; camState.phi = 1.12; }
      requestRender();
    }
    document.querySelectorAll('button[data-view]').forEach(btn => {
      btn.addEventListener('click', () => setPresetView(btn.getAttribute('data-view')));
    });

    // Bật/tắt lớp tức thì trên trình duyệt (không rerun Streamlit)
    document.querySelectorAll('input[data-layer]').forEach(chk => {
      chk.addEventListener('change', () => {
        const k = chk.getAttribute('data-layer');
        if (layerGroups[k]) layerGroups[k].visible = chk.checked;
        requestRender();
      });
    });
    document.getElementById('chkEdges').addEventListener('change', function() {
      const v = this.checked;
      edgeLines.forEach(ln => { ln.visible = v; });
      requestRender();
    });

    const btnModeType = document.getElementById('btnModeType');
    const btnModeStatus = document.getElementById('btnModeStatus');
    const statusLegend = document.getElementById('statusLegend');
    const stStats = SCENE_META.status_stats || { pass: 0, warn: 0, fail: 0, none: 0, has_design: false };
    if (stStats.has_design) {
      statusLegend.innerHTML =
        '<span class="st-pill"><span class="dot" style="background:#16A34A"></span>Đạt: <b>' + stStats.pass + '</b></span>' +
        '<span class="st-pill"><span class="dot" style="background:#F59E0B"></span>Sát ngưỡng: <b>' + stStats.warn + '</b></span>' +
        '<span class="st-pill"><span class="dot" style="background:#EF4444"></span>Không đạt: <b>' + stStats.fail + '</b></span>' +
        '<span class="st-pill"><span class="dot" style="background:#64748B"></span>Khác: <b>' + stStats.none + '</b></span>';
    } else {
      statusLegend.innerHTML = '<span>Chạy Thiết kế Bước 4 để bật Bản đồ màu Đạt / Không đạt trực tiếp trên 3D.</span>';
      btnModeStatus.disabled = true;
      btnModeStatus.style.opacity = '0.5';
      btnModeStatus.style.cursor = 'not-allowed';
    }

    function applyColorMode(mode) {
      currentColorMode = (mode === 'status' && stStats.has_design) ? 'status' : 'type';
      btnModeType.classList.toggle('active', currentColorMode === 'type');
      btnModeStatus.classList.toggle('active', currentColorMode === 'status');
      pickableMeshes.forEach(m => {
        m.material = getMeshDisplayMat(m);
      });
      requestRender();
    }
    btnModeType.addEventListener('click', () => applyColorMode('type'));
    btnModeStatus.addEventListener('click', () => applyColorMode('status'));
    if (currentColorMode === 'status') {
      applyColorMode('status');
    }

    // Xử lý kéo xoay / kéo pan / zoom / click Raycaster
    const raycaster = new THREE.Raycaster();
    const mouseNdc = new THREE.Vector2();
    let modeDrag = null;
    let lastX = 0, lastY = 0, downX = 0, downY = 0;
    let lastPickX = -999, lastPickY = -999, lastPickTime = 0, lastPickUid = null;

    canvas.addEventListener('contextmenu', e => e.preventDefault());
    canvas.addEventListener('pointerdown', e => {
      canvas.setPointerCapture(e.pointerId);
      downX = lastX = e.clientX;
      downY = lastY = e.clientY;
      modeDrag = (e.button === 2 || e.shiftKey) ? 'pan' : 'orbit';
    });

    canvas.addEventListener('pointermove', e => {
      if (!modeDrag) return;
      const dx = e.clientX - lastX;
      const dy = e.clientY - lastY;
      lastX = e.clientX;
      lastY = e.clientY;
      if (modeDrag === 'orbit') {
        camState.theta -= dx * 0.0075;
        camState.phi = Math.max(0.05, Math.min(Math.PI - 0.05, camState.phi - dy * 0.0075));
      } else {
        const panScale = camState.radius * 0.0014;
        const right = new THREE.Vector3().setFromMatrixColumn(camera.matrix, 0);
        const up = new THREE.Vector3().setFromMatrixColumn(camera.matrix, 1);
        camState.target.addScaledVector(right, -dx * panScale);
        camState.target.addScaledVector(up, dy * panScale);
      }
      requestRender();
    });

    canvas.addEventListener('pointerup', e => {
      const moved = Math.hypot(e.clientX - downX, e.clientY - downY);
      const wasLeft = (e.button === 0 && !e.shiftKey);
      modeDrag = null;
      if (wasLeft && moved <= 6) {
        const rect = canvas.getBoundingClientRect();
        mouseNdc.x = ((e.clientX - rect.left) / rect.width) * 2 - 1;
        mouseNdc.y = -((e.clientY - rect.top) / rect.height) * 2 + 1;
        raycaster.setFromCamera(mouseNdc, camera);
        const rawHits = raycaster.intersectObjects(pickableMeshes, false);
        const hitUids = [];
        const seen = {};
        for (let i = 0; i < rawHits.length; i++) {
          let obj = rawHits[i].object;
          let vis = true;
          while (obj) { if (!obj.visible) { vis = false; break; } obj = obj.parent; }
          if (!vis) continue;
          const u = rawHits[i].object.userData && rawHits[i].object.userData.uid;
          if (u && !seen[u]) { seen[u] = true; hitUids.push(u); }
        }
        if (hitUids.length) {
          const now = Date.now();
          let pickIdx = 0;
          if (Math.hypot(e.clientX - lastPickX, e.clientY - lastPickY) <= 8 && (now - lastPickTime) < 2500 && lastPickUid) {
            const curI = hitUids.indexOf(lastPickUid);
            if (curI >= 0) pickIdx = (curI + 1) % hitUids.length;
          }
          const chosenUid = hitUids[pickIdx];
          lastPickX = e.clientX; lastPickY = e.clientY; lastPickTime = now; lastPickUid = chosenUid;
          if (BY_UID[chosenUid]) renderInfo(BY_UID[chosenUid]);
        }
      }
    });

    canvas.addEventListener('wheel', e => {
      e.preventDefault();
      const factor = e.deltaY > 0 ? 1.10 : 0.90;
      camState.radius = Math.max(2.5, Math.min(diag * 4.0, camState.radius * factor));
      requestRender();
    }, { passive: false });

    canvas.addEventListener('dblclick', () => setPresetView('reset'));
    window.addEventListener('resize', requestRender);
    requestRender();
  }

  startThree();
})();
</script>
</body>
</html>
"""
    wrap_cls_parts = []
    if not show_status_mode:
        wrap_cls_parts.append("hide-status")
    if controls_bottom:
        wrap_cls_parts.append("controls-bottom")
    wrap_cls = " ".join(wrap_cls_parts)

    return (
        tpl.replace("__BG__", bg)
        .replace("__CARD_BG__", card_bg)
        .replace("__BORDER__", border)
        .replace("__FG__", fg)
        .replace("__MUTED__", muted)
        .replace("__ACCENT__", accent)
        .replace("__HL_BG__", hl_bg)
        .replace("__DARK_BG__", dark_flag)
        .replace("__CH__", str(int(chart_height)))
        .replace("__N_CAT__", str(len(catalog)))
        .replace("__SCENE_JSON__", scene_json)
        .replace("__CAT_JSON__", cat_json)
        .replace("__WRAP_CLS__", wrap_cls)
    )


def render_building_3d_expander(
    info: ProjectInfo,
    key_prefix: str = "p1",
    results: Any = None,
    default_color_mode: str = "type",
    expanded: bool = False,
) -> None:
    """Hộp thu gọn hiển thị Mô hình Kết cấu 3D Three.js WebGL siêu mượt + Bản đồ Kiểm tra Đạt / Không đạt."""
    res_obj = results if results is not None else st.session_state.get("results")
    title_txt = (
        "🚦 Bản đồ 3D Kiểm tra Đạt / Sát ngưỡng / Không đạt (Three.js — Click cấu kiện xem thép Bước 4)"
        if default_color_mode == "status"
        else "🧊 Xem Mô hình Kết cấu 3D Toàn công trình (BIM-lite — xoay 360° & Click soi cấu kiện)"
    )
    tgl_txt = (
        "👁️ Hiển thị Bản đồ màu 3D Đạt / Sát ngưỡng / Không đạt toàn công trình"
        if default_color_mode == "status"
        else "👁️ Dựng mô hình khối 3D (Cổ móng, Cột, Dầm, Sàn Tầng 1 → Tầng Mái, Cầu thang & Móng)"
    )
    with st.expander(title_txt, expanded=expanded):
        if st.toggle(tgl_txt, value=(default_color_mode == "status" and expanded), key=f"tgl_3d_{key_prefix}"):
            from utils.perf_cache import cached_building_3d_html

            dark_bg = bool(st.session_state.get("plan_dark_bg", True))
            html_3d = cached_building_3d_html(
                info,
                results=res_obj,
                dark_bg=dark_bg,
                chart_height=520,
                default_color_mode=default_color_mode,
                show_status_mode=True,
                controls_bottom=False,
            )
            components.html(html_3d, height=890, scrolling=True)


def render_building_3d_inline(
    info: ProjectInfo,
    key_prefix: str = "p1_ov",
    results: Any = None,
    default_color_mode: str = "type",
    show_status_mode: bool = False,
    controls_bottom: bool = True,
    chart_height: int = 520,
    iframe_height: int = 790,
) -> None:
    """Nhúng trực tiếp Mô hình 3D Three.js (không expander/toggle), thanh công cụ dưới bản vẽ & ẩn Bản đồ Đạt/Không đạt ở Bước 1."""
    from utils.perf_cache import cached_building_3d_html

    res_obj = results if results is not None else st.session_state.get("results")
    dark_bg = bool(st.session_state.get("plan_dark_bg", True))
    html_3d = cached_building_3d_html(
        info,
        results=res_obj,
        dark_bg=dark_bg,
        chart_height=chart_height,
        default_color_mode=default_color_mode,
        show_status_mode=show_status_mode,
        controls_bottom=controls_bottom,
    )
    components.html(html_3d, height=iframe_height, scrolling=True)
