"""Primitives dựng hình học BIM 3D (Hex8, hộp, bản dốc, danh mục cấu kiện & tra cứu click)."""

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

    _bm_3d_cfg = getattr(info, "basement", None)
    _has_bm_3d = bool(_bm_3d_cfg is not None and getattr(_bm_3d_cfg, "enabled", False))
    if _has_bm_3d:
        _bm_ch_3d = max(1.80, round(float(getattr(_bm_3d_cfg, "clear_height_m", 2.40) or 2.40), 3))
        _bm_tb_3d = max(0.25, round(float(getattr(_bm_3d_cfg, "bottom_slab_mm", 300) or 300) / 1000.0, 3))
        neck_h_m = round(_bm_ch_3d + _bm_tb_3d, 3)
    else:
        _bm_ch_3d = 0.0
        _bm_tb_3d = 0.0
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

    from core.geometry.layout_resolver import resolve_beam_placement, resolve_column_placement

    # 1. CỘT THÂN (đúng tọa độ lệch biên SSOT & chỉ vẽ cột đang bật)
    if show_columns:
        for s_idx, st_cfg in enumerate(info.stories):
            z0, z1 = z_levels[s_idx], z_levels[s_idx + 1]
            scope_txt = get_story_scope_note(info.stories, s_idx)
            for x, xl in zip(xs, info.grid.x_labels):
                for y, yl in zip(ys, info.grid.y_labels):
                    ax = make_column_axis_id(xl, yl)
                    if hasattr(info, "is_column_active") and not info.is_column_active(ax):
                        continue
                    cb, ch = info.get_column_section_mm(st_cfg, ax)
                    pl_c = resolve_column_placement(info, ax, cb, ch, use_eccentric=True)
                    uid = f"COL-{ax}-S{s_idx + 1}"
                    bb = (pl_c["x0_m"], pl_c["y0_m"], z0, pl_c["x1_m"], pl_c["y1_m"], z1)
                    _append_box(c_buf, ex, ey, ez, *bb, uid=uid)
                    _register_element(
                        catalog,
                        uid=uid,
                        group="col",
                        name=f"Cột C{ax}-T{s_idx + 1}",
                        category=f"Cột BTCT ({pl_c['role']})",
                        dimensions=f"b×h = {cb}×{ch} mm • Chiều cao H = {st_cfg.height_m:.2f} m",
                        location=f"Giao trục {xl}-{yl} • Tâm thực ({pl_c['x_center_m']:.2f}, {pl_c['y_center_m']:.2f}) m • Lệch ({pl_c['dx_m']*1000:+.0f}, {pl_c['dy_m']*1000:+.0f}) mm",
                        level=f"{st_cfg.name} ({scope_txt}) • Cos +{z0:.2f} → +{z1:.2f} m",
                        material=mat_frame,
                        note=f"Cột chịu nén lệch tâm 2 phương X–Y; công năng {st_cfg.usage}.",
                        bbox=bb,
                    )

    # 1b. CỘT TẦNG HẦM (khi bật hầm) HOẶC CỔ MÓNG / CỔ CỘT (đúng tọa độ lệch biên & cột active)
    if neck_h_m > 1e-4 and (show_columns or show_foundations):
        _bm_lbl_3d = ("Bán hầm" if str(getattr(_bm_3d_cfg, "mode", "ban_ham")) == "ban_ham" else "Tầng hầm") if _has_bm_3d else "Cổ móng"
        for x, xl in zip(xs, info.grid.x_labels):
            for y, yl in zip(ys, info.grid.y_labels):
                ax = make_column_axis_id(xl, yl)
                if hasattr(info, "is_column_active") and not info.is_column_active(ax):
                    continue
                if _has_bm_3d:
                    cb, ch = info.get_basement_column_section_mm(ax)
                    uid = f"CH-{ax}"
                    z_col_bot = -_bm_ch_3d
                    col_nm = f"Cột {_bm_lbl_3d} CH-{ax}"
                    col_cat = f"Cột BTCT {_bm_lbl_3d}"
                    col_dim = f"b×h = {cb}×{ch} mm • Chiều cao thông thủy H = {_bm_ch_3d:.2f} m"
                    col_lvl = f"{_bm_lbl_3d} (Sàn hầm → {first_st_name}) • Cos -{_bm_ch_3d:.2f} → ±0.00 m"
                    col_note = "Cột tầng hầm chịu nén lệch tâm 2 phương từ FEM 2D/3D, ngàm vào bản đáy & hệ móng bên dưới."
                else:
                    cb, ch = info.get_column_section_mm(t1_s, ax) if t1_s else (220, 300)
                    uid = f"NECK-{ax}"
                    z_col_bot = z_top_f
                    col_nm = f"Cổ móng CM-{ax}"
                    col_cat = "Cổ móng / Cổ cột (Kết cấu ngầm)"
                    col_dim = f"b×h = {cb}×{ch} mm • Chiều cao H_cổ = {neck_h_m:.2f} m"
                    col_lvl = f"Cổ móng (Móng → {first_st_name}) • Cos -{neck_h_m:.2f} → ±0.00 m"
                    col_note = "Đốt cổ cột nối từ mặt móng lên cốt ±0.00; thép chờ đồng bộ ≥ cột Tầng 1."
                pl_c = resolve_column_placement(info, ax, cb, ch, use_eccentric=True)
                bb = (pl_c["x0_m"], pl_c["y0_m"], z_col_bot, pl_c["x1_m"], pl_c["y1_m"], 0.0)
                _append_box(nk_buf, ex, ey, ez, *bb, uid=uid)
                _register_element(
                    catalog,
                    uid=uid,
                    group="neck",
                    name=col_nm,
                    category=col_cat,
                    dimensions=col_dim,
                    location=f"Giao trục {xl}-{yl} ({pl_c['role']}) • Tâm thực ({pl_c['x_center_m']:.2f}, {pl_c['y_center_m']:.2f}) m",
                    level=col_lvl,
                    material=mat_frame,
                    note=col_note,
                    bbox=bb,
                )

    # 2. HỆ DẦM THÂN & ĐÀ KIỀNG (căn biên Dầm biên / Dầm giữa chuẩn SSOT)
    if show_beams:
        for s_idx, st_cfg in enumerate(info.stories):
            z_top = z_levels[s_idx + 1]
            slab_lvl = get_story_slab_level_name(info.stories, s_idx)
            for b_idx, bm in enumerate(st_cfg.beams):
                if not bm.active:
                    continue
                bh = max(0.20, bm.h_mm / 1000.0)
                pl_b = resolve_beam_placement(
                    info,
                    float(bm.x1_m),
                    float(bm.y1_m),
                    float(bm.x2_m),
                    float(bm.y2_m),
                    b_mm=int(bm.b_mm),
                    position_role=str(getattr(bm, "position_role", "") or ""),
                    is_secondary=bool(getattr(bm, "is_secondary", False)),
                )
                bx0, by0, bx1, by1 = pl_b["bbox_2d"]
                span_l = math.hypot(pl_b["x2_m"] - pl_b["x1_m"], pl_b["y2_m"] - pl_b["y1_m"])
                uid = f"BM-S{s_idx + 1}-{b_idx}-{bm.beam_id}"
                bb = (bx0, by0, z_top - bh, bx1, by1, z_top)
                dir_txt = (
                    f"{pl_b['position_role']} — Phương {pl_b['orientation']} "
                    f"({pl_b['x1_m']:.2f},{pl_b['y1_m']:.2f}) → ({pl_b['x2_m']:.2f},{pl_b['y2_m']:.2f}) m"
                )
                _append_box(b_buf, ex, ey, ez, *bb, uid=uid)
                _register_element(
                    catalog,
                    uid=uid,
                    group="beam",
                    name=f"{bm.label or bm.beam_id} ({slab_lvl})",
                    category=f"Hệ Dầm ({bm.beam_type} • {pl_b['position_role']})",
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

        # 2a. Hệ GIẰNG MÓNG (GM) đọc đúng tọa độ căn biên theo cột từ Tab 5 (Phần ngầm)
        for _tb in _resolved_sub_3d.active_tie_beams:
            _tb_b = max(0.10, float(_tb.b_mm) / 1000.0)
            _tb_h = max(0.15, float(_tb.h_mm) / 1000.0)
            _half_b = _tb_b / 2.0
            _z_top = round(float(_resolved_sub_3d.z_tie_m), 3)
            _z_bot = round(_z_top - _tb_h, 3)
            _dx_o = float(getattr(_tb, "dx_off_m", 0.0) or 0.0)
            _dy_o = float(getattr(_tb, "dy_off_m", 0.0) or 0.0)
            _x1, _y1 = float(_tb.x1_m) + _dx_o, float(_tb.y1_m) + _dy_o
            _x2, _y2 = float(_tb.x2_m) + _dx_o, float(_tb.y2_m) + _dy_o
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
                note="Giằng móng tự động căn biên theo các cột đi qua (đồng bộ từ Tab 5).",
                bbox=bb,
            )

        # 2b. Hệ ĐÀ KIỀNG (ĐK) đọc đúng tọa độ căn biên theo cột từ Tab 5 (Phần ngầm)
        for _pb in _resolved_sub_3d.active_plinth_beams:
            _pb_b = max(0.10, float(_pb.b_mm) / 1000.0)
            _pb_h = max(0.15, float(_pb.h_mm) / 1000.0)
            _half_b = _pb_b / 2.0
            _z_top = round(float(_resolved_sub_3d.z_plinth_m), 3)
            _z_bot = round(_z_top - _pb_h, 3)
            _dx_o = float(getattr(_pb, "dx_off_m", 0.0) or 0.0)
            _dy_o = float(getattr(_pb, "dy_off_m", 0.0) or 0.0)
            _x1, _y1 = float(_pb.x1_m) + _dx_o, float(_pb.y1_m) + _dy_o
            _x2, _y2 = float(_pb.x2_m) + _dx_o, float(_pb.y2_m) + _dy_o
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
                note="Đà kiềng tại cốt ±0.00 tự động căn biên theo các cột đi qua (đồng bộ từ Tab 5).",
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
            z_pit_top = -_bm_ch_3d if _has_bm_3d else 0.0
            z_pit_bot = round(z_pit_top - pit_d - tb_p, 3)
            # Hố pit âm dưới sàn tầng thấp nhất (sàn hầm nếu có hầm, hoặc cốt ±0.000)
            pit_bb = (ex0 - tw_p, ey0 - tw_p, z_pit_bot, ex1 + tw_p, ey1 + tw_p, z_pit_top)
            _append_box(f_buf, ex, ey, ez, *pit_bb, uid="ELEV-PIT")
            _register_element(
                catalog,
                uid="ELEV-PIT",
                group="fnd",
                name=f"Hố pit Thang máy {ev.capacity_kg}kg",
                category="Hố pit BTCT chống thấm",
                dimensions=f"Lọt lòng {ex1 - ex0:.2f}×{ey1 - ey0:.2f} m • Sâu -{pit_d:.2f} m (Đáy {ev.pit_slab_mm}mm / Vách {ev.pit_wall_mm}mm)",
                location=f"Ô lưới {info.get_elevator_bay()}",
                level=f"Cos {z_pit_bot:+.2f} → {z_pit_top:+.2f} m",
                material=mat_slab,
                note="Kiểm tra chống đẩy nổi, xung lực phanh & nứt a_crc <= 0.20mm.",
                bbox=pit_bb,
                boxes=[pit_bb],
            )
            # 4 cột góc hoặc vách giếng thang (chạy suốt từ mặt sàn hầm nếu có hầm)
            sh_boxes = []
            bc_e = max(0.18, float(ev.col_size_mm or 200) / 1000.0)
            for cx_e in (ex0, ex1):
                for cy_e in (ey0, ey1):
                    cb_e = (cx_e - 0.5 * bc_e, cy_e - 0.5 * bc_e, z_pit_top, cx_e + 0.5 * bc_e, cy_e + 0.5 * bc_e, z_ev_top)
                    _append_box(c_buf, ex, ey, ez, *cb_e, uid="ELEV-SHAFT")
                    sh_boxes.append(cb_e)
            _register_element(
                catalog,
                uid="ELEV-SHAFT",
                group="col",
                name=f"Giếng Thang máy {ev.capacity_kg}kg",
                category="Vách BTCT giếng thang" if ev.shaft_type == "vach_btct" else "Khung cột BTCT giếng thang",
                dimensions=f"{ex1 - ex0:.2f}×{ey1 - ey0:.2f} m • Cao {z_ev_top - z_pit_top:.2f} m",
                location=f"Ô lưới {info.get_elevator_bay()}",
                level=f"Cos {z_pit_top:+.2f} → +{z_ev_top:.2f} m",
                material=mat_slab,
                note="Hệ giếng thang máy gia đình đồng bộ Truyền tải, BOQ & BBS.",
                bbox=(ex0, ey0, z_pit_top, ex1, ey1, z_ev_top),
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

    # 5. HỆ MÓNG & CỌC ÉP (đọc trực tiếp từ foundation_layout bám theo cột thực tế)
    if show_foundations:
        from ui.components.foundation_plan_2d import (
            ensure_foundation_layout,
            get_effective_footing_xy_dims,
            get_pile_local_offsets,
        )

        f_lay = ensure_foundation_layout(info)
        is_pile_3d = ftype == "Móng cọc ép"
        if ftype == "Móng băng":
            for stp in f_lay.get("strips", []):
                if not bool(stp.get("active", True)):
                    continue
                w_m = float(stp.get("width_m", 1.2) or 1.2)
                ecc_m = float(stp.get("ecc_m", 0.0) or 0.0)
                coord_m = float(stp.get("coord_m", 0.0) or 0.0)
                adir = str(stp.get("axis_dir", "Y")).upper()
                code_s = str(stp.get("code", "MB"))
                uid = f"FND-{code_s}"
                if adir == "X":
                    bb = (0.0, coord_m + ecc_m - w_m / 2.0, z_bot_f, max_x, coord_m + ecc_m + w_m / 2.0, z_top_f)
                    len_s = max_x
                else:
                    bb = (coord_m + ecc_m - w_m / 2.0, 0.0, z_bot_f, coord_m + ecc_m + w_m / 2.0, max_y, z_top_f)
                    len_s = max_y
                _append_box(f_buf, ex, ey, ez, *bb, uid=uid)
                _register_element(
                    catalog,
                    uid=uid,
                    group="fnd",
                    name=f"Móng băng {code_s}",
                    category=f"Hệ Móng ({ftype})",
                    dimensions=f"B = {w_m:.2f} m • H = {f_h:.2f} m • Dài = {len_s:.2f} m",
                    location=f"{stp.get('axis_label', '')} (Phương {adir}) • Lệch tâm e = {ecc_m:+.2f} m",
                    level=f"Phần Móng • Cos {z_bot_f:.2f} → {z_top_f:.2f} m",
                    material=mat_fnd,
                    note="Móng băng BTCT tự căn biên theo hàng cột thực tế.",
                    bbox=bb,
                )
        else:
            dp = max(0.20, (info.soil.pile_section_mm or 250) / 1000.0)
            sp_m = round(dp * float(f_lay.get("pile_spacing_d", 3.0) or 3.0), 3)
            p_vis_len = min(3.2, max(2.0, float(getattr(info.soil, "pile_length_m", 12.0)) * 0.22))
            for it in f_lay.get("items", []):
                if not bool(it.get("active", True)):
                    continue
                ax = str(it.get("axis", "") or "")
                if ax and not it.get("is_custom", False) and hasattr(info, "is_column_active") and not info.is_column_active(ax):
                    continue
                dx_f, dy_f = get_effective_footing_xy_dims(it, is_pile=is_pile_3d)
                hm_f = max(0.30, float(it.get("h_m", f_h) or f_h))
                z_b_i = round(z_top_f - hm_f, 3)
                xc_f = float(it.get("x_col", 0.0) or 0.0)
                yc_f = float(it.get("y_col", 0.0) or 0.0)
                ex_f = float(it.get("ecc_x_m", 0.0) or 0.0)
                ey_f = float(it.get("ecc_y_m", 0.0) or 0.0)
                xf, yf = xc_f + ex_f, yc_f + ey_f
                uid = f"FND-{ax or it.get('code', 'M')}"
                bb = (xf - dx_f / 2.0, yf - dy_f / 2.0, z_b_i, xf + dx_f / 2.0, yf + dy_f / 2.0, z_top_f)
                _append_box(f_buf, ex, ey, ez, *bb, uid=uid)
                pile_boxes: List[Tuple[float, float, float, float, float, float]] = []
                n_p = int(it.get("n_piles", 2) or 2) if is_pile_3d else 0
                if is_pile_3d:
                    p_offs = get_pile_local_offsets(n_p, str(it.get("orientation", "Phương X") or "Phương X"), sp_m)
                    for ox_p, oy_p in p_offs:
                        px, py = xf + ox_p, yf + oy_p
                        pb = (px - dp / 2.0, py - dp / 2.0, z_b_i - p_vis_len, px + dp / 2.0, py + dp / 2.0, z_b_i)
                        _append_box(p_buf, ex, ey, ez, *pb, uid=uid)
                        pile_boxes.append(pb)
                pile_note = (
                    f"Đài {n_p} cọc ép {info.soil.pile_section_mm}×{info.soil.pile_section_mm} mm, L_cọc ≈ {getattr(info.soil, 'pile_length_m', 12.0):.1f} m."
                    if is_pile_3d
                    else f"Móng đơn BTCT căn tự động theo vị trí cột ({it.get('col_role', 'Cột')})."
                )
                _register_element(
                    catalog,
                    uid=uid,
                    group="fnd",
                    name=f"Móng {it.get('code', 'M')} ({ax})",
                    category=f"Hệ Móng ({ftype})",
                    dimensions=f"X×Y×H = {dx_f:.2f}×{dy_f:.2f}×{hm_f:.2f} m" + (f" • {n_p} cọc" if is_pile_3d else ""),
                    location=f"Trục {ax} • Tâm móng ({xf:.2f}, {yf:.2f}) m • Lệch tâm e=({ex_f:+.2f}, {ey_f:+.2f}) m",
                    level=f"Phần Móng • Cos {z_b_i:.2f} → {z_top_f:.2f} m",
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
