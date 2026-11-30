"""Trình xem Mô hình Kết cấu 3D (BIM-lite Plotly Mesh3d) xoay 360° toàn bộ Cổ móng, Cột, Dầm, Đà kiềng, Sàn nền T1 → Tầng Mái, Ban công, Cầu thang, Móng, Cos cao độ & Click xem thông tin cấu kiện."""

import math
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from models.project_model import (
    ProjectInfo,
    get_story_scope_note,
    get_story_slab_level_name,
    make_column_axis_id,
)


def _append_box(
    vx: List[float],
    vy: List[float],
    vz: List[float],
    ii: List[int],
    jj: List[int],
    kk: List[int],
    ex: List[Optional[float]],
    ey: List[Optional[float]],
    ez: List[Optional[float]],
    x0: float,
    y0: float,
    z0: float,
    x1: float,
    y1: float,
    z1: float,
) -> None:
    """Thêm 1 khối hộp chữ nhật (8 đỉnh, 12 tam giác + 12 cạnh khung dây) vào bộ đệm gộp."""
    if x1 <= x0 + 1e-4 or y1 <= y0 + 1e-4 or z1 <= z0 + 1e-4:
        return
    base = len(vx)
    vx.extend([x0, x1, x1, x0, x0, x1, x1, x0])
    vy.extend([y0, y0, y1, y1, y0, y0, y1, y1])
    vz.extend([z0, z0, z0, z0, z1, z1, z1, z1])

    tris = [
        (0, 1, 2), (0, 2, 3),  # đáy
        (4, 6, 5), (4, 7, 6),  # đỉnh
        (0, 4, 5), (0, 5, 1),  # trước
        (2, 6, 7), (2, 7, 3),  # sau
        (0, 3, 7), (0, 7, 4),  # trái
        (1, 5, 6), (1, 6, 2),  # phải
    ]
    for a, b, c in tris:
        ii.append(base + a)
        jj.append(base + b)
        kk.append(base + c)

    edges = [
        (0, 1), (1, 2), (2, 3), (3, 0),
        (4, 5), (5, 6), (6, 7), (7, 4),
        (0, 4), (1, 5), (2, 6), (3, 7),
    ]
    xs_l = [x0, x1, x1, x0, x0, x1, x1, x0]
    ys_l = [y0, y0, y1, y1, y0, y0, y1, y1]
    zs_l = [z0, z0, z0, z0, z1, z1, z1, z1]
    for u, v in edges:
        ex.extend([xs_l[u], xs_l[v], None])
        ey.extend([ys_l[u], ys_l[v], None])
        ez.extend([zs_l[u], zs_l[v], None])


def _make_mesh_trace(
    vx: List[float],
    vy: List[float],
    vz: List[float],
    ii: List[int],
    jj: List[int],
    kk: List[int],
    color: str,
    opacity: float,
    name: str,
) -> Optional[go.Mesh3d]:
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
        lighting=dict(ambient=0.58, diffuse=0.75, specular=0.2, roughness=0.65),
        name=name,
        hoverinfo="name",
    )


def _register_element(
    catalog: List[Dict[str, Any]],
    uid: str,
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

    # 1. Ưu tiên đọc trực tiếp customdata (khi click vào điểm tâm cấu kiện)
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

    # 2. Nếu click trực tiếp lên bề mặt / đỉnh khối Mesh3d -> dò theo tọa độ 3D (x, y, z)
    px = selection_point.get("x")
    py = selection_point.get("y")
    pz = selection_point.get("z")
    if px is None or py is None or pz is None:
        return None
    px, py, pz = float(px), float(py), float(pz)

    # Ưu tiên các cấu kiện có bounding box chứa điểm vừa click (dung sai 8 cm)
    tol = 0.08
    inside: List[Tuple[float, Dict[str, Any]]] = []
    for el in catalog:
        x0, y0, z0, x1, y1, z1 = el["bbox"]
        if (x0 - tol <= px <= x1 + tol) and (y0 - tol <= py <= y1 + tol) and (z0 - tol <= pz <= z1 + tol):
            dist = math.sqrt((px - el["cx"]) ** 2 + (py - el["cy"]) ** 2 + (pz - el["cz"]) ** 2)
            inside.append((dist, el))
    if inside:
        inside.sort(key=lambda t: t[0])
        return inside[0][1]

    # Dự phòng: cấu kiện có khoảng cách đến bounding box nhỏ nhất
    best_el: Optional[Dict[str, Any]] = None
    best_d = float("inf")
    for el in catalog:
        x0, y0, z0, x1, y1, z1 = el["bbox"]
        dx = max(x0 - px, 0.0, px - x1)
        dy = max(y0 - py, 0.0, py - y1)
        dz = max(z0 - pz, 0.0, pz - z1)
        d = math.sqrt(dx * dx + dy * dy + dz * dz)
        if d < best_d:
            best_d = d
            best_el = el
    return best_el if best_d <= 1.25 else None


def build_building_3d_model_with_catalog(
    info: ProjectInfo,
    show_slabs: bool = True,
    show_beams: bool = True,
    show_columns: bool = True,
    show_foundations: bool = True,
    show_stairs: bool = True,
    show_level_markers: bool = True,
    dark_bg: bool = True,
    height: int = 600,
    selected_uid: Optional[str] = None,
) -> Tuple[go.Figure, List[Dict[str, Any]]]:
    """Dựng mô hình kết cấu 3D (BIM-lite) kèm danh mục chi tiết từng cấu kiện hỗ trợ click chọn."""
    info.ensure_story_layouts()
    xs = info.grid.x_coords_m
    ys = info.grid.y_coords_m
    max_x, max_y = xs[-1], ys[-1]

    # Chiều cao Cổ móng & Cao độ sàn từng tầng đồng bộ 100% với Bảng Bước 1 và FEM Bước 3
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
        return [], [], [], [], [], []

    c_buf = _new_buf()
    nk_buf = _new_buf()
    b_buf = _new_buf()
    s1_buf = _new_buf()
    s_buf = _new_buf()
    bc_buf = _new_buf()
    st_buf = _new_buf()
    f_buf = _new_buf()
    p_buf = _new_buf()
    ex: List[Optional[float]] = []
    ey: List[Optional[float]] = []
    ez: List[Optional[float]] = []
    catalog: List[Dict[str, Any]] = []

    t1_s = info.stories[0] if info.stories else None
    first_st_name = t1_s.name if t1_s else "Tầng 1"

    # 1. CỘT THÂN (đúng tiết diện từng tầng Tầng 1..N & từng trục)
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
                    bb = (x - hx, y - hy, z0, x + hx, y + hy, z1)
                    _append_box(*c_buf, ex, ey, ez, *bb)
                    _register_element(
                        catalog,
                        uid=f"COL-{ax}-S{s_idx + 1}",
                        name=f"Cột C{ax}-T{s_idx + 1}",
                        category="Cột BTCT (Phần thân)",
                        dimensions=f"b×h = {cb}×{ch} mm • Chiều cao H = {st_cfg.height_m:.2f} m",
                        location=f"Giao trục {xl}-{yl} • Tọa độ ({x:.2f} m, {y:.2f} m)",
                        level=f"{st_cfg.name} ({scope_txt}) • Cos +{z0:.2f} → +{z1:.2f} m",
                        material=mat_frame,
                        note=f"Cột chịu nén lệch tâm 2 phương X–Y; công năng {st_cfg.usage}.",
                        bbox=bb,
                    )

    # 1b. CỔ MÓNG / CỔ CỘT (đồng bộ đúng foundation_neck_height_m từ -H_cổ lên cốt ±0.00)
    if neck_h_m > 1e-4 and (show_columns or show_foundations):
        for x, xl in zip(xs, info.grid.x_labels):
            for y, yl in zip(ys, info.grid.y_labels):
                ax = make_column_axis_id(xl, yl)
                cb, ch = info.get_column_section_mm(t1_s, ax) if t1_s else (220, 300)
                hx = max(0.11, (ch / 1000.0) / 2.0)
                hy = max(0.11, (cb / 1000.0) / 2.0)
                bb = (x - hx, y - hy, z_top_f, x + hx, y + hy, 0.0)
                _append_box(*nk_buf, ex, ey, ez, *bb)
                _register_element(
                    catalog,
                    uid=f"NECK-{ax}",
                    name=f"Cổ móng CM-{ax}",
                    category="Cổ móng / Cổ cột (Kết cấu ngầm)",
                    dimensions=f"b×h = {cb}×{ch} mm • Chiều cao H_cổ = {neck_h_m:.2f} m",
                    location=f"Giao trục {xl}-{yl} • Tọa độ ({x:.2f} m, {y:.2f} m)",
                    level=f"Cổ móng (Móng → {first_st_name}) • Cos -{neck_h_m:.2f} → ±0.00 m",
                    material=mat_frame,
                    note="Đốt cổ cột nối từ mặt móng lên cốt ±0.00; thép chờ đồng bộ ≥ cột Tầng 1.",
                    bbox=bb,
                )

    # 2. HỆ DẦM THÂN (DC, DD, DP tại đỉnh từng tầng) & ĐÀ KIỀNG (tại cốt ±0.00)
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
                if abs(x1 - x0) >= abs(y1 - y0):
                    bb = (x0, y0 - bw / 2.0, z_top - bh, x1, y0 + bw / 2.0, z_top)
                    dir_txt = f"Phương X (từ x={x0:.2f}m → {x1:.2f}m, y={y0:.2f}m)"
                else:
                    bb = (x0 - bw / 2.0, y0, z_top - bh, x0 + bw / 2.0, y1, z_top)
                    dir_txt = f"Phương Y (từ y={y0:.2f}m → {y1:.2f}m, x={x0:.2f}m)"
                _append_box(*b_buf, ex, ey, ez, *bb)
                _register_element(
                    catalog,
                    uid=f"BM-S{s_idx + 1}-{b_idx}-{bm.beam_id}",
                    name=f"{bm.label or bm.beam_id} ({slab_lvl})",
                    category=f"Hệ Dầm ({bm.beam_type})",
                    dimensions=f"b×h = {bm.b_mm}×{bm.h_mm} mm • Nhịp L = {span_l:.2f} m",
                    location=dir_txt,
                    level=f"{slab_lvl} • Cao độ đỉnh dầm +{z_top:.2f} m",
                    material=mat_frame,
                    note=f"Mã dầm {bm.beam_id} thuộc mặt bằng kết cấu {slab_lvl}.",
                    bbox=bb,
                )

        # Hệ Đà kiềng bám đúng đỉnh tại cốt ±0.00 nối toàn bộ lưới trục
        dk_h = min(0.40, neck_h_m) if neck_h_m >= 0.25 else 0.40
        dk_b_mm, dk_h_mm = 200, int(round(dk_h * 1000))
        for y, yl in zip(ys, info.grid.y_labels):
            bb = (0.0, y - 0.10, -dk_h, max_x, y + 0.10, 0.0)
            _append_box(*b_buf, ex, ey, ez, *bb)
            _register_element(
                catalog,
                uid=f"DK-X-{yl}",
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
            bb = (x - 0.10, 0.0, -dk_h, x + 0.10, max_y, 0.0)
            _append_box(*b_buf, ex, ey, ez, *bb)
            _register_element(
                catalog,
                uid=f"DK-Y-{xl}",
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
        # 3a. Bản sàn nền Tầng 1 tại cốt ±0.00 (dày tiêu chuẩn 100mm lọt trong lưới đà kiềng)
        h_s1 = 0.10
        for ix in range(len(info.grid.x_spans_m)):
            for iy in range(len(info.grid.y_spans_m)):
                bx0, bx1 = xs[ix], xs[ix + 1]
                by0, by1 = ys[iy], ys[iy + 1]
                bb = (bx0, by0, -h_s1, bx1, by1, 0.0)
                _append_box(*s1_buf, ex, ey, ez, *bb)
                ax_range = f"Trục {info.grid.x_labels[ix]}–{info.grid.x_labels[ix + 1]} / {info.grid.y_labels[iy]}–{info.grid.y_labels[iy + 1]}"
                _register_element(
                    catalog,
                    uid=f"SLAB-T1-{ix}-{iy}",
                    name=f"Sàn nền {first_st_name} — Ô ({ix},{iy})",
                    category="Bản sàn nền Tầng 1 (Cốt ±0.00)",
                    dimensions=f"Lx×Ly = {bx1 - bx0:.2f}×{by1 - by0:.2f} m • Dày h = {int(round(h_s1 * 1000))} mm • S = {(bx1 - bx0) * (by1 - by0):.2f} m²",
                    location=f"Ô lưới ({ix},{iy}) • {ax_range}",
                    level=f"{first_st_name} (Nền / Đà kiềng) • Cao độ ±0.00 m",
                    material=mat_slab,
                    note="Bản sàn nền Tầng 1 đặt tại cốt ±0.00 (tựa hệ đà kiềng / nền đất đầm chặt).",
                    bbox=bb,
                )

        # 3b. Bản sàn các tầng trên (Tầng 2, Tầng 3, ..., Tầng Mái) & Ban công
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

                    for db in drawn_boxes:
                        _append_box(*s_buf, ex, ey, ez, *db)
                    if drawn_boxes:
                        ax_range = f"Trục {info.grid.x_labels[ix]}–{info.grid.x_labels[ix + 1]} / {info.grid.y_labels[iy]}–{info.grid.y_labels[iy + 1]}"
                        _register_element(
                            catalog,
                            uid=f"SLAB-S{s_idx + 1}-{ix}-{iy}",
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
                bb = (0.0, -fc, z_top - h_fc, max_x, 0.0, z_top)
                _append_box(*bc_buf, ex, ey, ez, *bb)
                _register_element(
                    catalog,
                    uid=f"BC-F-S{s_idx + 1}",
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
                bb = (0.0, max_y, z_top - h_rc, max_x, max_y + rc, z_top)
                _append_box(*bc_buf, ex, ey, ez, *bb)
                _register_element(
                    catalog,
                    uid=f"BC-R-S{s_idx + 1}",
                    name=f"Ban công Sau — {slab_lvl}",
                    category="Ban công / Ô văng công-xôn",
                    dimensions=f"Rộng × Vươn = {max_x:.2f}×{rc:.2f} m • Dày h = {int(st_cfg.rear_cantilever_h_mm)} mm",
                    location=f"Mặt hậu (vươn ra sau trục {info.grid.y_labels[-1]}: y = {max_y:.2f} → {max_y + rc:.2f} m)",
                    level=f"{slab_lvl} • Cao độ +{z_top:.2f} m",
                    material=mat_slab,
                    note="Bản sàn công-xôn vươn mặt hậu.",
                    bbox=bb,
                )

    # 4. BẢN CẦU THANG BỘ 2 VẾ (mô phỏng bậc/chiếu nghỉ theo tầng có cầu thang)
    if show_stairs and info.stairwell.enabled:
        sw = info.stairwell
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
            n_st = 6
            if str(sw.span_direction).upper() == "Y":
                land_l = min(0.32 * ly_s, 1.1)
                _append_box(*st_buf, ex, ey, ez, sx0, sy1 - land_l, z_mid - 0.14, sx1, sy1, z_mid)
                xm = 0.5 * (sx0 + sx1)
                run_y = max(0.5, ly_s - land_l)
                for i in range(n_st):
                    ya = sy0 + i * (run_y / n_st)
                    yb = sy0 + (i + 1) * (run_y / n_st)
                    za = z0 + (i + 0.5) * ((z_mid - z0) / n_st)
                    zb = z_mid + (i + 0.5) * ((z1 - z_mid) / n_st)
                    _append_box(*st_buf, ex, ey, ez, sx0, ya, za - 0.14, xm - 0.03, yb, za)
                    _append_box(*st_buf, ex, ey, ez, xm + 0.03, sy1 - land_l - (i + 1) * (run_y / n_st), zb - 0.14, sx1, sy1 - land_l - i * (run_y / n_st), zb)
            else:
                land_l = min(0.32 * lx_s, 1.1)
                _append_box(*st_buf, ex, ey, ez, sx1 - land_l, sy0, z_mid - 0.14, sx1, sy1, z_mid)
                ym = 0.5 * (sy0 + sy1)
                run_x = max(0.5, lx_s - land_l)
                for i in range(n_st):
                    xa = sx0 + i * (run_x / n_st)
                    xb = sx0 + (i + 1) * (run_x / n_st)
                    za = z0 + (i + 0.5) * ((z_mid - z0) / n_st)
                    zb = z_mid + (i + 0.5) * ((z1 - z_mid) / n_st)
                    _append_box(*st_buf, ex, ey, ez, xa, sy0, za - 0.14, xb, ym - 0.03, za)
                    _append_box(*st_buf, ex, ey, ez, sx1 - land_l - (i + 1) * (run_x / n_st), ym + 0.03, zb - 0.14, sx1 - land_l - i * (run_x / n_st), sy1, zb)

            scope_txt = get_story_scope_note(info.stories, s_idx)
            _register_element(
                catalog,
                uid=f"STAIR-S{s_idx + 1}",
                name=f"Cầu thang bộ ({scope_txt})",
                category="Cầu thang bộ BTCT",
                dimensions=f"Ô thang {lx_s:.2f}×{ly_s:.2f} m • Bản dày {sw.waist_mm} mm • {sw.num_steps} bậc",
                location=f"Ô lưới ({sw.bay_ix},{sw.bay_iy}) • Phương vế {sw.span_direction}",
                level=f"{scope_txt} • Cos +{z0:.2f} → +{z1:.2f} m",
                material=mat_slab,
                note=f"Bề rộng vế {sw.flight_width_m:.2f} m • Chiếu nghỉ {sw.landing_width_m:.2f} m.",
                bbox=(sx0, sy0, z0, sx1, sy1, z1),
            )

    # 5. HỆ MÓNG & CỌC ÉP (nằm ngay dưới chân Cổ móng tại cao độ z_top_f = -H_cổ)
    if show_foundations:
        if ftype == "Móng băng":
            for x, xl in zip(xs, info.grid.x_labels):
                bb = (x - 0.65, -0.5, z_bot_f, x + 0.65, max_y + 0.5, z_top_f)
                _append_box(*f_buf, ex, ey, ez, *bb)
                _register_element(
                    catalog,
                    uid=f"FND-MB-{xl}",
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
                    bb = (x - fl / 2.0, y - fb / 2.0, z_bot_f, x + fl / 2.0, y + fb / 2.0, z_top_f)
                    _append_box(*f_buf, ex, ey, ez, *bb)
                    pile_note = (
                        f"Đài cọc ép BTCT tiết diện cọc {info.soil.pile_section_mm}×{info.soil.pile_section_mm} mm, L_cọc ≈ {getattr(info.soil, 'pile_length_m', 12.0):.1f} m."
                        if ftype == "Móng cọc ép"
                        else f"Móng đơn BTCT đặt trên nền đất {info.soil.soil_type}."
                    )
                    _register_element(
                        catalog,
                        uid=f"FND-{ax}",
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
                            _append_box(*p_buf, ex, ey, ez, x + dx_p - dp / 2.0, y - dp / 2.0, z_bot_f - p_vis_len, x + dx_p + dp / 2.0, y + dp / 2.0, z_bot_f)

    fig = go.Figure()
    traces = [
        _make_mesh_trace(*c_buf, "#22D3EE" if dark_bg else "#0284C7", 0.95, "Cột BTCT (Phần thân)"),
        _make_mesh_trace(*nk_buf, "#FB7185" if dark_bg else "#E11D48", 0.96, f"Cổ móng / Cổ cột (H={neck_h_m:.2f}m)"),
        _make_mesh_trace(*b_buf, "#FACC15" if dark_bg else "#D97706", 0.90, "Hệ Dầm & Đà kiềng"),
        _make_mesh_trace(*s1_buf, "#14B8A6" if dark_bg else "#5EEAD4", 0.45, f"Bản sàn nền {first_st_name} (±0.00)"),
        _make_mesh_trace(*s_buf, "#3B82F6" if dark_bg else "#93C5FD", 0.42, "Bản sàn BTCT (Tầng 2 → Tầng Mái)"),
        _make_mesh_trace(*bc_buf, "#F59E0B", 0.55, "Ban công công-xôn"),
        _make_mesh_trace(*st_buf, "#C084FC" if dark_bg else "#9333EA", 0.85, "Cầu thang bộ"),
        _make_mesh_trace(*f_buf, "#10B981" if dark_bg else "#059669", 0.88, f"Hệ Móng ({ftype})"),
        _make_mesh_trace(*p_buf, "#94A3B8" if dark_bg else "#475569", 0.90, "Thân cọc ép BTCT"),
    ]
    for tr in traces:
        if tr is not None:
            fig.add_trace(tr)

    # Khung dây mảnh tạo sắc nét biên cạnh khối
    if ex:
        fig.add_trace(
            go.Scatter3d(
                x=ex,
                y=ey,
                z=ez,
                mode="lines",
                line=dict(color="rgba(226, 232, 240, 0.32)" if dark_bg else "rgba(15, 23, 42, 0.35)", width=1.2),
                showlegend=False,
                hoverinfo="skip",
            )
        )

    # Highlight khối cấu kiện đang được chọn (nếu người dùng vừa click)
    if selected_uid:
        sel_el = next((el for el in catalog if el["uid"] == selected_uid), None)
        if sel_el is not None:
            hx_b: List[float] = []
            hy_b: List[float] = []
            hz_b: List[float] = []
            hi_b: List[int] = []
            hj_b: List[int] = []
            hk_b: List[int] = []
            hex_b: List[Optional[float]] = []
            hey_b: List[Optional[float]] = []
            hez_b: List[Optional[float]] = []
            x0, y0, z0, x1, y1, z1 = sel_el["bbox"]
            pad_hl = 0.03
            _append_box(
                hx_b, hy_b, hz_b, hi_b, hj_b, hk_b, hex_b, hey_b, hez_b,
                x0 - pad_hl, y0 - pad_hl, z0 - pad_hl, x1 + pad_hl, y1 + pad_hl, z1 + pad_hl,
            )
            hl_tr = _make_mesh_trace(hx_b, hy_b, hz_b, hi_b, hj_b, hk_b, "#F43F5E", 0.62, f"🔍 Đang chọn: {sel_el['name']}")
            if hl_tr is not None:
                fig.add_trace(hl_tr)

    # Lớp điểm tương tác tâm cấu kiện (Click trực tiếp để bật bảng thông tin chi tiết)
    if catalog:
        fig.add_trace(
            go.Scatter3d(
                x=[el["cx"] for el in catalog],
                y=[el["cy"] for el in catalog],
                z=[el["cz"] for el in catalog],
                mode="markers",
                marker=dict(
                    size=[8 if el["uid"] == selected_uid else 4.2 for el in catalog],
                    color=["#F43F5E" if el["uid"] == selected_uid else ("rgba(248,250,252,0.72)" if dark_bg else "rgba(15,23,42,0.58)") for el in catalog],
                    line=dict(color="#0F172A" if dark_bg else "#FFFFFF", width=0.8),
                ),
                text=[f"{el['name']} — {el['category']}<br>{el['dimensions']}<br>{el['level']}" for el in catalog],
                customdata=list(range(len(catalog))),
                hovertemplate="<b>%{text}</b><br><i>🖱️ Click để xem bảng thông tin chi tiết</i><extra></extra>",
                name="🎯 Điểm chọn cấu kiện (Click)",
            )
        )

    bg_c = "#0B1120" if dark_bg else "#FFFFFF"
    txt_c = "#F8FAFC" if dark_bg else "#0F172A"
    grid_c = "#1E293B" if dark_bg else "#CBD5E1"
    lvl_line_c = "#38BDF8" if dark_bg else "#0369A1"
    lvl_txt_c = "#FDE047" if dark_bg else "#0F172A"

    # 6. COS TÊN TẦNG, CAO ĐỘ TỪNG TẦNG & NHÃN LƯỚI TRỤC TRỰC TIẾP TRÊN MÔ HÌNH 3D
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
        px_lbl = -max(1.05, 0.24 * max_x)
        py_lbl = -max(0.85, front_ext + 0.65)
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
                line=dict(color=lvl_line_c, width=2.2, dash="dash"),
                showlegend=False,
                hoverinfo="skip",
            )
        )
        fig.add_trace(
            go.Scatter3d(
                x=[px_lbl] * len(levels_info),
                y=[py_lbl] * len(levels_info),
                z=[z for z, _, _ in levels_info],
                mode="markers+text",
                marker=dict(size=5.5, color=lvl_line_c, symbol="diamond"),
                text=[lbl for _, lbl, _ in levels_info],
                textposition="middle left",
                textfont=dict(size=11, color=lvl_txt_c),
                customdata=[hov for _, _, hov in levels_info],
                hovertemplate="%{customdata}<extra></extra>",
                name="Cos cao độ & Tên tầng",
            )
        )

        ax_x_pts = list(xs) + [max_x + 0.55] * len(ys)
        ax_y_pts = [-max(0.45, front_ext + 0.30)] * len(xs) + list(ys)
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
        margin=dict(l=0, r=0, t=44, b=8),
        clickmode="event+select",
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


def render_building_3d_expander(info: ProjectInfo, key_prefix: str = "p1") -> None:
    """Hộp thu gọn hiển thị Mô hình Kết cấu 3D tương tác & Click trực tiếp cấu kiện xem bảng thông tin."""
    with st.expander("🧊 Xem Mô hình Kết cấu 3D Toàn công trình (BIM-lite — xoay 360° & Click soi cấu kiện)", expanded=False):
        if st.toggle("👁️ Dựng mô hình khối 3D (Cổ móng, Cột, Dầm, Sàn Tầng 1 → Tầng Mái, Cầu thang & Móng)", value=False, key=f"tgl_3d_{key_prefix}"):
            c1, c2, c3, c4, c5, c6 = st.columns(6, gap="small")
            sh_col = c1.checkbox("Cột & Cổ móng", value=True, key=f"3d_col_{key_prefix}")
            sh_bm = c2.checkbox("Dầm & ĐK", value=True, key=f"3d_bm_{key_prefix}")
            sh_sl = c3.checkbox("Sàn T1–Mái & BC", value=True, key=f"3d_sl_{key_prefix}")
            sh_st = c4.checkbox("Cầu thang", value=True, key=f"3d_st_{key_prefix}")
            sh_fn = c5.checkbox("Móng", value=True, key=f"3d_fn_{key_prefix}")
            sh_lv = c6.checkbox("Cos cao độ", value=True, key=f"3d_lv_{key_prefix}")

            sel_state_key = f"3d_selected_uid_{key_prefix}"
            cur_sel_uid: Optional[str] = st.session_state.get(sel_state_key)

            fig_3d, catalog = build_building_3d_model_with_catalog(
                info,
                show_slabs=sh_sl,
                show_beams=sh_bm,
                show_columns=sh_col,
                show_foundations=sh_fn,
                show_stairs=sh_st,
                show_level_markers=sh_lv,
                dark_bg=bool(st.session_state.get("plan_dark_bg", True)),
                height=600,
                selected_uid=cur_sel_uid,
            )

            st.caption("🖱️ **Mẹo thao tác:** Kéo để xoay 360°, lăn chuột để phóng to/thu nhỏ, **Click trực tiếp vào chấm tâm hoặc khối cấu kiện trên mô hình 3D** để mở bảng thông tin chi tiết bên dưới.")

            try:
                ev = st.plotly_chart(
                    fig_3d,
                    use_container_width=True,
                    key=f"chart_3d_{key_prefix}",
                    on_select="rerun",
                    selection_mode="points",
                    config={"displaylogo": False},
                )
            except TypeError:
                ev = None
                st.plotly_chart(
                    fig_3d,
                    use_container_width=True,
                    key=f"chart_3d_{key_prefix}",
                    config={"displaylogo": False},
                )

            # Xử lý sự kiện click trực tiếp từ biểu đồ 3D
            pts = None
            if ev is not None:
                sel_obj = getattr(ev, "selection", None)
                if sel_obj is None and isinstance(ev, dict):
                    sel_obj = ev.get("selection")
                if sel_obj is not None:
                    pts = getattr(sel_obj, "points", None)
                    if pts is None and isinstance(sel_obj, dict):
                        pts = sel_obj.get("points")

            if pts:
                picked = find_clicked_3d_element(catalog, pts[0])
                if picked is not None and picked["uid"] != cur_sel_uid:
                    st.session_state[sel_state_key] = picked["uid"]
                    cur_sel_uid = picked["uid"]

            # Bảng thông tin chi tiết cấu kiện vừa click (kèm bộ lọc tra nhanh đồng bộ)
            if catalog:
                cat_map = {el["uid"]: el for el in catalog}
                if cur_sel_uid not in cat_map:
                    cur_sel_uid = None

                q1, q2 = st.columns([3.2, 1.0], gap="small")
                opts_uid = [""] + [el["uid"] for el in catalog]
                idx_opt = opts_uid.index(cur_sel_uid) if cur_sel_uid in opts_uid else 0
                with q1:
                    chosen_uid = st.selectbox(
                        "🔍 Cấu kiện đang chọn (click trực tiếp trên 3D hoặc chọn nhanh tại đây):",
                        opts_uid,
                        index=idx_opt,
                        format_func=lambda u: "— Hãy click trực tiếp vào một cấu kiện trên mô hình 3D —" if not u else f"[{cat_map[u]['category']}] {cat_map[u]['name']} ({cat_map[u]['level']})",
                        key=f"3d_pick_sb_{key_prefix}_{cur_sel_uid or 'none'}",
                    )
                with q2:
                    st.markdown("<div style='height: 28px;'></div>", unsafe_allow_html=True)
                    if st.button("🧹 Bỏ chọn", use_container_width=True, key=f"3d_clr_{key_prefix}", disabled=not bool(cur_sel_uid)):
                        st.session_state[sel_state_key] = None
                        st.rerun()

                if chosen_uid != (cur_sel_uid or ""):
                    st.session_state[sel_state_key] = chosen_uid or None
                    st.rerun()

                active_el = cat_map.get(cur_sel_uid) if cur_sel_uid else None
                if active_el is not None:
                    st.markdown(f"#### 📋 Thông tin chi tiết cấu kiện đang chọn: `{active_el['name']}`")
                    df_info = pd.DataFrame(
                        [
                            {"Thuộc tính": "Tên / Ký hiệu cấu kiện", "Thông số chi tiết": active_el["name"]},
                            {"Thuộc tính": "Loại cấu kiện", "Thông số chi tiết": active_el["category"]},
                            {"Thuộc tính": "Kích thước hình học", "Thông số chi tiết": active_el["dimensions"]},
                            {"Thuộc tính": "Vị trí lưới trục / Ô sàn", "Thông số chi tiết": active_el["location"]},
                            {"Thuộc tính": "Tầng / Mặt bằng & Cao độ", "Thông số chi tiết": active_el["level"]},
                            {"Thuộc tính": "Vật liệu thiết kế", "Thông số chi tiết": active_el["material"]},
                            {"Thuộc tính": "Ghi chú kỹ thuật", "Thông số chi tiết": active_el["note"]},
                        ]
                    )
                    st.dataframe(df_info, use_container_width=True, hide_index=True)
