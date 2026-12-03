"""Mặt bằng Móng 2D tương tác cho Móng đơn, Móng băng & Móng cọc ép (nhapho_struct_boq)."""

import copy
import math
from typing import Any, Dict, List, Tuple

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from models.project_model import ProjectInfo
from ui.ui_helpers import render_zone_header

_PLOTLY_CFG = {"scrollZoom": True, "doubleClick": "reset", 
    "displaylogo": False,
    "responsive": True,
    "modeBarButtonsToRemove": ["lasso2d", "select2d"],
}

_ORIENT_FOOTING = ["Phương X", "Phương Y"]
_ORIENT_PILE = ["Phương X", "Phương Y", "Phương X (đảo)", "Phương Y (đảo)"]
_STRIP_DIR_OPTS = {
    "Y": "Dọc nhà (Theo phương Y — Trục 1, 2...)",
    "X": "Ngang nhà (Theo phương X — Trục A, B...)",
    "XY": "Giao thoa 2 phương (Cả X & Y)",
}


def _idx_to_alpha(idx: int) -> str:
    """Chuyển chỉ số 0, 1, 2... thành nhãn trục A, B, C... AA, AB..."""
    res = ""
    n = idx
    while True:
        res = chr(ord("A") + (n % 26)) + res
        n = n // 26 - 1
        if n < 0:
            break
    return res


def get_grid_coords_and_labels(info: ProjectInfo) -> Tuple[List[float], List[str], List[float], List[str]]:
    """Tính tọa độ và nhãn trục chuẩn X (1, 2...) và Y (A, B...)."""
    x_spans = list(info.grid.x_spans_m) if getattr(info.grid, "x_spans_m", None) else [4.5]
    y_spans = list(info.grid.y_spans_m) if getattr(info.grid, "y_spans_m", None) else [4.0, 4.0]

    x_coords = [0.0]
    for s in x_spans:
        x_coords.append(round(x_coords[-1] + float(s), 3))
    y_coords = [0.0]
    for s in y_spans:
        y_coords.append(round(y_coords[-1] + float(s), 3))

    x_labels = [str(i + 1) for i in range(len(x_coords))]
    y_labels = [_idx_to_alpha(i) for i in range(len(y_coords))]
    return x_coords, x_labels, y_coords, y_labels


def _grid_signature(info: ProjectInfo) -> str:
    from core.geometry.layout_resolver import sync_column_layout_with_grid

    xs = ",".join(f"{float(v):.3f}" for v in info.grid.x_spans_m)
    ys = ",".join(f"{float(v):.3f}" for v in info.grid.y_spans_m)
    cmap = sync_column_layout_with_grid(info)
    col_sig = ";".join(
        f"{ax}:{int(bool(r.get('active', True)))}:{r.get('edge_x', 0)},{r.get('edge_y', 0)}"
        for ax, r in sorted(cmap.items())
    )
    return f"{xs}|{ys}|{col_sig}"


def get_pile_local_offsets(n_piles: int, orientation: str, spacing_m: float) -> List[Tuple[float, float]]:
    """Tọa độ cục bộ (dx, dy) của các tim cọc quanh tâm đài (0, 0)."""
    n = max(1, min(6, int(n_piles)))
    s = max(0.5, float(spacing_m))
    orient = str(orientation or "Phương X")

    if n == 1:
        pts = [(0.0, 0.0)]
    elif n == 2:
        pts = [(-s / 2.0, 0.0), (s / 2.0, 0.0)]
    elif n == 3:
        h = s * math.sqrt(3.0) / 2.0
        pts = [(-s / 2.0, -h / 3.0), (s / 2.0, -h / 3.0), (0.0, 2.0 * h / 3.0)]
    elif n == 4:
        pts = [(-s / 2.0, -s / 2.0), (s / 2.0, -s / 2.0), (-s / 2.0, s / 2.0), (s / 2.0, s / 2.0)]
    elif n == 5:
        d = s / math.sqrt(2.0)
        pts = [(0.0, 0.0), (-d, -d), (d, -d), (-d, d), (d, d)]
    else:  # 6 cọc (3×2)
        pts = [
            (-s, -s / 2.0),
            (0.0, -s / 2.0),
            (s, -s / 2.0),
            (-s, s / 2.0),
            (0.0, s / 2.0),
            (s, s / 2.0),
        ]

    # Xoay theo hướng đài
    if orient == "Phương Y":
        pts = [(-y, x) for x, y in pts]
    elif orient == "Phương X (đảo)":
        pts = [(-x, -y) for x, y in pts]
    elif orient == "Phương Y (đảo)":
        pts = [(y, -x) for x, y in pts]

    return [(round(px, 3), round(py, 3)) for px, py in pts]


def calc_auto_pile_cap_dims(
    n_piles: int,
    orientation: str,
    pile_sec_mm: int,
    spacing_d: float = 3.0,
    edge_clear_m: float = 0.25,
) -> Tuple[float, float]:
    """Tự động tính kích thước đài cọc (B_x, L_y) theo số cọc, hướng và khoảng cách tim cọc."""
    d_m = max(0.20, float(pile_sec_mm) / 1000.0)
    s_m = round(d_m * max(2.5, float(spacing_d)), 3)
    pts = get_pile_local_offsets(n_piles, orientation, s_m)
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    margin = max(d_m / 2.0 + float(edge_clear_m), 0.30)
    bx = math.ceil(((max(xs) - min(xs)) + 2.0 * margin) * 20.0) / 20.0
    ly = math.ceil(((max(ys) - min(ys)) + 2.0 * margin) * 20.0) / 20.0
    return round(max(0.70, bx), 2), round(max(0.70, ly), 2)


def get_effective_footing_xy_dims(item: Dict[str, Any], is_pile: bool) -> Tuple[float, float]:
    """Trả về kích thước (dim_x, dim_y) thực tế vẽ theo hướng đã chọn."""
    b_val = max(0.4, float(item.get("b_m", 1.2) or 1.2))
    l_val = max(0.4, float(item.get("l_m", 1.4) or 1.4))
    if is_pile:
        # Với đài cọc, b_m là kích thước phương X và l_m là phương Y (đã tự xoay khi đổi hướng)
        return b_val, l_val
    orient = str(item.get("orientation", "Phương X"))
    if orient.startswith("Phương Y"):
        # Phương Y: cạnh dài L nằm dọc theo phương Y, cạnh B nằm theo phương X
        return min(b_val, l_val) if b_val > l_val else b_val, max(b_val, l_val) if b_val > l_val else l_val
    # Phương X: cạnh dài L nằm dọc theo phương X, cạnh B nằm theo phương Y
    return max(b_val, l_val), min(b_val, l_val)


def _estimate_default_sizes(info: ProjectInfo) -> Tuple[float, float, float, int]:
    """Ước lượng kích thước móng khởi tạo hợp lý theo số tầng & đất nền."""
    n_st = max(1, int(info.num_stories))
    r0 = max(60.0, float(info.soil.soil_bearing_R0_kPa or 120.0))
    # Móng đơn mặc định
    iso_b = min(2.4, max(1.0, round(0.9 + 0.18 * n_st * (120.0 / r0) ** 0.5, 1)))
    iso_l = round(min(2.8, iso_b + 0.2), 1)
    # Bề rộng móng băng mặc định
    strip_w = min(2.2, max(0.9, round(0.8 + 0.14 * n_st * (120.0 / r0) ** 0.5, 1)))
    # Số cọc mặc định cho cột giữa
    p_tk = max(150.0, float(info.soil.pile_capacity_kN or 400.0))
    est_n_col = max(250.0, n_st * 160.0)
    n_pile_mid = max(2, min(6, int(math.ceil(est_n_col / (p_tk / 1.15)))))
    return iso_b, iso_l, strip_w, n_pile_mid


def _get_ground_col_sec_mm(info: ProjectInfo, axis_id: str) -> Tuple[int, int]:
    bm = getattr(info, "basement", None)
    if bm is not None and bool(getattr(bm, "enabled", False)) and hasattr(info, "get_basement_column_section_mm"):
        return info.get_basement_column_section_mm(axis_id)
    if info.stories:
        return info.get_column_section_mm(info.stories[0], axis_id)
    return int(getattr(info.preliminary, "col_b_mm", 200) or 200), int(getattr(info.preliminary, "col_h_mm", 300) or 300)


def auto_align_foundations_from_columns(
    info: ProjectInfo,
    layout: Dict[str, Any],
    force_non_concentric: bool = False,
) -> int:
    """
    Tự động căn vị trí & độ lệch tâm toàn bộ móng dựa trực tiếp vào vị trí Cột (Cột góc / Cột biên / Cột giữa):
    - Cột góc: tự ép biên 2 trục.
    - Cột biên: tự ép biên 1 trục.
    - Cột giữa: tự đặt đồng tâm.
    - Các móng đang đánh dấu `concentric=True` giữ đồng tâm (trừ khi force_non_concentric=True).
    """
    from core.geometry.layout_resolver import (
        resolve_footing_eccentricity_from_column,
        sync_column_layout_with_grid,
    )

    cmap = sync_column_layout_with_grid(info)
    ft = str(info.soil.foundation_type)
    is_pile = ft == "Móng cọc ép"
    changed = 0

    for it in layout.get("items", []):
        if it.get("is_custom", False):
            continue
        ax = str(it.get("axis", "") or "")
        if ax not in cmap:
            continue
        if force_non_concentric:
            it["concentric"] = False
        is_conc = bool(it.get("concentric", False))
        dx, dy = get_effective_footing_xy_dims(it, is_pile=is_pile)
        cb, ch = _get_ground_col_sec_mm(info, ax)
        res = resolve_footing_eccentricity_from_column(
            info, ax, dx, dy, cb, ch, concentric=is_conc
        )
        old_ex = float(it.get("ecc_x_m", 0.0) or 0.0)
        old_ey = float(it.get("ecc_y_m", 0.0) or 0.0)
        it["x_col"] = round(float(res["x_col_m"]), 3)
        it["y_col"] = round(float(res["y_col_m"]), 3)
        it["col_role"] = str(res["role"])
        it["ecc_x_m"] = round(float(res["ecc_x_m"]), 3)
        it["ecc_y_m"] = round(float(res["ecc_y_m"]), 3)
        if abs(it["ecc_x_m"] - old_ex) > 1e-4 or abs(it["ecc_y_m"] - old_ey) > 1e-4:
            changed += 1

    # Căn tự động dải Móng băng theo biên cột đi qua
    x_coords, x_labels, y_coords, y_labels = get_grid_coords_and_labels(info)
    for stp in layout.get("strips", []):
        if force_non_concentric:
            stp["concentric"] = False
        is_conc = bool(stp.get("concentric", False))
        w = float(stp.get("width_m", 1.2) or 1.2)
        old_e = float(stp.get("ecc_m", 0.0) or 0.0)
        if is_conc:
            new_e = 0.0
        else:
            adir = str(stp.get("axis_dir", "Y")).upper()
            albl = str(stp.get("axis_label", "")).replace("Trục", "").strip()
            if adir == "Y":
                ex_vals = [int(cmap[f"{albl}-{yl}"].get("edge_x", 0)) for yl in y_labels if f"{albl}-{yl}" in cmap and cmap[f"{albl}-{yl}"].get("active", True)]
                ex_dir = ex_vals[0] if (ex_vals and all(v == ex_vals[0] for v in ex_vals)) else 0
                new_e = round(ex_dir * (0.5 * w), 3) if ex_dir != 0 else 0.0
            else:
                ey_vals = [int(cmap[f"{xl}-{albl}"].get("edge_y", 0)) for xl in x_labels if f"{xl}-{albl}" in cmap and cmap[f"{xl}-{albl}"].get("active", True)]
                ey_dir = ey_vals[0] if (ey_vals and all(v == ey_vals[0] for v in ey_vals)) else 0
                new_e = round(ey_dir * (0.5 * w), 3) if ey_dir != 0 else 0.0
        stp["ecc_m"] = new_e
        stp["ext_start_m"] = 0.0
        stp["ext_end_m"] = 0.0
        if abs(new_e - old_e) > 1e-4:
            changed += 1

    return changed


def build_default_foundation_layout(info: ProjectInfo, strip_direction: str = "Y") -> Dict[str, Any]:
    """Khởi tạo cấu hình Mặt bằng Móng 2D đồng bộ 100% với các Cột đang vẽ (vị trí có cột mới có móng)."""
    from core.geometry.layout_resolver import COLUMN_ROLE_CORNER, COLUMN_ROLE_EDGE, sync_column_layout_with_grid

    x_coords, x_labels, y_coords, y_labels = get_grid_coords_and_labels(info)
    cmap = sync_column_layout_with_grid(info)
    iso_b, iso_l, strip_w, n_pile_mid = _estimate_default_sizes(info)
    pile_sec = int(info.soil.pile_section_mm or 250)
    spacing_d = 3.0
    edge_clear = 0.25

    items: List[Dict[str, Any]] = []
    idx_counter = 1
    nx, ny = len(x_coords), len(y_coords)

    for iy, (yc, yl) in enumerate(zip(y_coords, y_labels)):
        for ix, (xc, xl) in enumerate(zip(x_coords, x_labels)):
            ax = f"{xl}-{yl}"
            crec = cmap.get(ax)
            if crec is not None and not bool(crec.get("active", True)):
                continue
            role = str(crec.get("role", "")) if crec else ""
            is_corner = (role == COLUMN_ROLE_CORNER) or ((ix in (0, nx - 1)) and (iy in (0, ny - 1)))
            is_edge = (role == COLUMN_ROLE_EDGE) or (ix in (0, nx - 1)) or (iy in (0, ny - 1))
            n_p = max(2, n_pile_mid - 1) if is_corner else n_pile_mid
            orient_p = "Phương Y" if n_p == 2 else "Phương X"
            if info.soil.foundation_type == "Móng cọc ép":
                b_init, l_init = calc_auto_pile_cap_dims(n_p, orient_p, pile_sec, spacing_d, edge_clear)
                code_prefix = "ĐC"
                orient_init = orient_p
            else:
                b_init = round(max(0.9, iso_b - (0.2 if is_corner else 0.0)), 2)
                l_init = round(max(1.0, iso_l - (0.2 if is_corner else 0.0)), 2)
                code_prefix = "M"
                orient_init = "Phương Y" if is_edge and (ix in (0, nx - 1)) else "Phương X"

            items.append(
                {
                    "uid": f"F_{xl}_{yl}",
                    "code": f"{code_prefix}{idx_counter}",
                    "axis": ax,
                    "col_role": role,
                    "x_col": round(xc, 3),
                    "y_col": round(yc, 3),
                    "active": True,
                    "is_custom": False,
                    "concentric": False,
                    "orientation": orient_init,
                    "b_m": b_init,
                    "l_m": l_init,
                    "h_m": 0.70 if info.soil.foundation_type == "Móng cọc ép" else 0.50,
                    "n_piles": n_p,
                    "ecc_x_m": 0.0,
                    "ecc_y_m": 0.0,
                }
            )
            idx_counter += 1

    strips: List[Dict[str, Any]] = []
    # Dải dọc phương Y (chỉ sinh trên trục X có ít nhất 1 cột hoạt động)
    for ix, (xc, xl) in enumerate(zip(x_coords, x_labels)):
        if not any(cmap.get(f"{xl}-{yl}", {}).get("active", True) for yl in y_labels):
            continue
        strips.append(
            {
                "uid": f"SY_{xl}",
                "code": f"MB-{xl}",
                "axis_dir": "Y",
                "axis_label": f"Trục {xl}",
                "coord_m": round(xc, 3),
                "active": strip_direction in ("Y", "XY"),
                "concentric": False,
                "width_m": strip_w,
                "beam_w_m": 0.30,
                "ecc_m": 0.0,
                "ext_start_m": 0.0,
                "ext_end_m": 0.0,
            }
        )
    # Dải ngang phương X (chỉ sinh trên trục Y có ít nhất 1 cột hoạt động)
    for iy, (yc, yl) in enumerate(zip(y_coords, y_labels)):
        if not any(cmap.get(f"{xl}-{yl}", {}).get("active", True) for xl in x_labels):
            continue
        strips.append(
            {
                "uid": f"SX_{yl}",
                "code": f"MB-{yl}",
                "axis_dir": "X",
                "axis_label": f"Trục {yl}",
                "coord_m": round(yc, 3),
                "active": strip_direction in ("X", "XY"),
                "concentric": False,
                "width_m": strip_w,
                "beam_w_m": 0.30,
                "ecc_m": 0.0,
                "ext_start_m": 0.0,
                "ext_end_m": 0.0,
            }
        )

    layout = {
        "grid_sig": _grid_signature(info),
        "foundation_type": info.soil.foundation_type,
        "strip_direction": strip_direction,
        "pile_spacing_d": spacing_d,
        "pile_edge_clear_m": edge_clear,
        "show_tie_beams": bool(getattr(info.soil, "tie_beam_enabled", True)),
        "tie_beam_b_mm": int(getattr(info.soil, "tie_beam_b_mm", 200) or 200),
        "tie_beam_h_mm": int(getattr(info.soil, "tie_beam_h_mm", 350) or 350),
        "show_boundary": True,
        "boundary_offset_m": 0.0,
        "items": items,
        "strips": strips,
    }
    auto_align_foundations_from_columns(info, layout, force_non_concentric=False)
    return layout


def ensure_foundation_layout(info: ProjectInfo) -> Dict[str, Any]:
    """Đảm bảo info.soil.foundation_layout luôn hợp lệ và đồng bộ khi đổi lưới trục / loại móng."""
    soil = info.soil
    cur = getattr(soil, "foundation_layout", None)
    sig = _grid_signature(info)
    ft = str(soil.foundation_type)

    if not isinstance(cur, dict) or not cur.get("items") or cur.get("grid_sig") != sig:
        prev_sdir = cur.get("strip_direction", "Y") if isinstance(cur, dict) else "Y"
        old_items_by_ax = {
            str(it.get("axis", "")): it
            for it in (cur.get("items", []) if isinstance(cur, dict) else [])
            if isinstance(it, dict) and not it.get("is_custom", False)
        }
        old_custom = [
            it for it in (cur.get("items", []) if isinstance(cur, dict) else [])
            if isinstance(it, dict) and it.get("is_custom", False)
        ]
        fresh = build_default_foundation_layout(info, strip_direction=prev_sdir)
        for it in fresh["items"]:
            prev = old_items_by_ax.get(str(it.get("axis", "")))
            if prev is not None and prev.get("orientation"):
                it["orientation"] = prev["orientation"]
                it["b_m"] = float(prev.get("b_m", it["b_m"]))
                it["l_m"] = float(prev.get("l_m", it["l_m"]))
                it["h_m"] = float(prev.get("h_m", it["h_m"]))
                it["n_piles"] = int(prev.get("n_piles", it["n_piles"]))
                it["concentric"] = bool(prev.get("concentric", False))
        fresh["items"].extend(old_custom)
        if isinstance(cur, dict) and "substructure_v2" in cur:
            fresh["substructure_v2"] = cur["substructure_v2"]
        if isinstance(cur, dict) and "ground_floor_slab" in cur:
            fresh["ground_floor_slab"] = cur["ground_floor_slab"]
        auto_align_foundations_from_columns(info, fresh, force_non_concentric=False)
        soil.foundation_layout = fresh
        return soil.foundation_layout

    # Nếu vừa đổi giải pháp móng (ví dụ Móng đơn <-> Móng cọc ép), tự cập nhật lại ký hiệu & kích thước đài hợp lý
    if cur.get("foundation_type") != ft:
        pile_sec = int(soil.pile_section_mm or 250)
        sp_d = float(cur.get("pile_spacing_d", 3.0) or 3.0)
        ec_m = float(cur.get("pile_edge_clear_m", 0.25) or 0.25)
        iso_b, iso_l, _, _ = _estimate_default_sizes(info)
        for idx, it in enumerate(cur.get("items", []), start=1):
            if ft == "Móng cọc ép":
                if str(it.get("code", "")).startswith("M"):
                    it["code"] = f"ĐC{idx}"
                bx, ly = calc_auto_pile_cap_dims(int(it.get("n_piles", 2)), it.get("orientation", "Phương X"), pile_sec, sp_d, ec_m)
                it["b_m"] = bx
                it["l_m"] = ly
                it["h_m"] = max(0.65, float(it.get("h_m", 0.70)))
            elif ft == "Móng đơn":
                if str(it.get("code", "")).startswith("ĐC"):
                    it["code"] = f"M{idx}"
                if it.get("orientation") not in _ORIENT_FOOTING:
                    it["orientation"] = "Phương X"
                it["b_m"] = round(min(2.6, max(0.9, iso_b)), 2)
                it["l_m"] = round(min(3.0, max(1.0, iso_l)), 2)
        cur["foundation_type"] = ft
        auto_align_foundations_from_columns(info, cur, force_non_concentric=False)

    return cur


def auto_align_inside_boundary(info: ProjectInfo, layout: Dict[str, Any]) -> int:
    """Tự động căn lệch tâm toàn bộ móng / dải móng biên vào trong đường ranh đất nhà phố."""
    x_coords, _, y_coords, _ = get_grid_coords_and_labels(info)
    w_tot = x_coords[-1]
    l_tot = y_coords[-1]
    b_off = float(layout.get("boundary_offset_m", 0.15) or 0.0)
    x_min_lot, x_max_lot = -b_off, w_tot + b_off
    y_min_lot, y_max_lot = -b_off, l_tot + b_off

    ft = str(info.soil.foundation_type)
    changed = 0

    if ft == "Móng băng":
        for stp in layout.get("strips", []):
            if not stp.get("active", True):
                continue
            w = float(stp.get("width_m", 1.2) or 1.2)
            c = float(stp.get("coord_m", 0.0) or 0.0)
            old_ecc = float(stp.get("ecc_m", 0.0) or 0.0)
            if stp.get("axis_dir") == "Y":
                lo, hi = x_min_lot, x_max_lot
            else:
                lo, hi = y_min_lot, y_max_lot

            new_ecc = old_ecc
            if c + new_ecc - w / 2.0 < lo - 1e-4:
                new_ecc = round(lo + w / 2.0 - c, 3)
            if c + new_ecc + w / 2.0 > hi + 1e-4:
                new_ecc = round(hi - w / 2.0 - c, 3)

            stp["ecc_m"] = round(new_ecc, 3)
            stp["ext_start_m"] = min(float(stp.get("ext_start_m", 0.15)), b_off)
            stp["ext_end_m"] = min(float(stp.get("ext_end_m", 0.15)), b_off)
            if abs(new_ecc - old_ecc) > 1e-4:
                changed += 1
    else:
        is_pile = ft == "Móng cọc ép"
        for it in layout.get("items", []):
            if not it.get("active", True):
                continue
            dx, dy = get_effective_footing_xy_dims(it, is_pile=is_pile)
            xc = float(it.get("x_col", 0.0))
            yc = float(it.get("y_col", 0.0))
            ex = float(it.get("ecc_x_m", 0.0) or 0.0)
            ey = float(it.get("ecc_y_m", 0.0) or 0.0)
            new_ex, new_ey = ex, ey

            if xc + new_ex - dx / 2.0 < x_min_lot - 1e-4:
                new_ex = round(x_min_lot + dx / 2.0 - xc, 3)
            if xc + new_ex + dx / 2.0 > x_max_lot + 1e-4:
                new_ex = round(x_max_lot - dx / 2.0 - xc, 3)

            if yc + new_ey - dy / 2.0 < y_min_lot - 1e-4:
                new_ey = round(y_min_lot + dy / 2.0 - yc, 3)
            if yc + new_ey + dy / 2.0 > y_max_lot + 1e-4:
                new_ey = round(y_max_lot - dy / 2.0 - yc, 3)

            it["ecc_x_m"] = round(new_ex, 3)
            it["ecc_y_m"] = round(new_ey, 3)
            if abs(new_ex - ex) > 1e-4 or abs(new_ey - ey) > 1e-4:
                changed += 1

    return changed


def flip_all_orientations(info: ProjectInfo, layout: Dict[str, Any]) -> None:
    """Đảo hướng toàn bộ móng (Phương X <-> Phương Y) chỉ với 1 nút bấm."""
    ft = str(info.soil.foundation_type)
    if ft == "Móng băng":
        cur_dir = layout.get("strip_direction", "Y")
        next_dir = "X" if cur_dir == "Y" else ("XY" if cur_dir == "X" else "Y")
        layout["strip_direction"] = next_dir
        for stp in layout.get("strips", []):
            stp["active"] = (next_dir == "XY") or (stp.get("axis_dir") == next_dir)
    else:
        is_pile = ft == "Móng cọc ép"
        pile_sec = int(info.soil.pile_section_mm or 250)
        sp_d = float(layout.get("pile_spacing_d", 3.0) or 3.0)
        ec_m = float(layout.get("pile_edge_clear_m", 0.25) or 0.25)
        for it in layout.get("items", []):
            cur_o = str(it.get("orientation", "Phương X"))
            new_o = "Phương Y" if cur_o.startswith("Phương X") else "Phương X"
            it["orientation"] = new_o
            if is_pile:
                bx, ly = calc_auto_pile_cap_dims(int(it.get("n_piles", 2)), new_o, pile_sec, sp_d, ec_m)
                it["b_m"] = bx
                it["l_m"] = ly
        auto_align_foundations_from_columns(info, layout, force_non_concentric=False)


def plot_foundation_plan_2d(
    info: ProjectInfo,
    layout: Dict[str, Any],
    dark_bg: bool = False,
    highlight_uid: str | None = None,
    height: int = 560,
) -> Tuple[go.Figure, Dict[str, Any]]:
    """Vẽ bản vẽ Mặt bằng Móng 2D tỷ lệ chuẩn CAD bằng Plotly và trả về thống kê kiểm tra ranh đất."""
    x_coords, x_labels, y_coords, y_labels = get_grid_coords_and_labels(info)
    w_tot = x_coords[-1]
    l_tot = y_coords[-1]
    ft = str(info.soil.foundation_type)
    is_pile = ft == "Móng cọc ép"
    is_strip = ft == "Móng băng"

    b_off = float(layout.get("boundary_offset_m", 0.15) or 0.0)
    show_boundary = bool(layout.get("show_boundary", True))
    show_tie = bool(layout.get("show_tie_beams", True))
    tie_b_m = max(0.15, float(layout.get("tie_beam_b_mm", 200) or 200) / 1000.0)
    x_min_lot, x_max_lot = -b_off, w_tot + b_off
    y_min_lot, y_max_lot = -b_off, l_tot + b_off

    # Bảng màu chuẩn CAD (Nền trắng / Nền đen)
    if dark_bg:
        bg_col = "#0d1512"
        txt_col = "#e2e8f0"
        grid_col = "rgba(148, 163, 184, 0.45)"
        bubble_fill = "#1d4ed8"
        bubble_txt = "#ffffff"
        fnd_fill = "rgba(34, 197, 94, 0.18)"
        fnd_line = "#4ade80"
        fnd_inner = "rgba(74, 222, 128, 0.55)"
        col_fill = "#f8fafc"
        col_line = "#0f172a"
        tie_fill = "rgba(56, 189, 248, 0.22)"
        tie_line = "#38bdf8"
        pile_fill = "rgba(250, 204, 21, 0.35)"
        pile_line = "#facc15"
        bound_col = "#fb7185"
        warn_fill = "rgba(239, 68, 68, 0.28)"
        warn_line = "#ef4444"
        hi_line = "#f59e0b"
        dim_col = "#94a3b8"
    else:
        bg_col = "#ffffff"
        txt_col = "#0f172a"
        grid_col = "rgba(100, 116, 139, 0.45)"
        bubble_fill = "#1d4ed8"
        bubble_txt = "#ffffff"
        fnd_fill = "rgba(22, 163, 74, 0.14)"
        fnd_line = "#15803d"
        fnd_inner = "rgba(21, 128, 61, 0.45)"
        col_fill = "#0f172a"
        col_line = "#0f172a"
        tie_fill = "rgba(2, 132, 199, 0.14)"
        tie_line = "#0284c7"
        pile_fill = "rgba(217, 119, 6, 0.22)"
        pile_line = "#b45309"
        bound_col = "#dc2626"
        warn_fill = "rgba(220, 38, 38, 0.20)"
        warn_line = "#dc2626"
        hi_line = "#d97706"
        dim_col = "#475569"

    fig = go.Figure()
    shapes: List[Dict[str, Any]] = []
    annotations: List[Dict[str, Any]] = []

    pad_x = max(1.3, w_tot * 0.24)
    pad_y = max(1.3, l_tot * 0.14)

    # 1. Đường ranh đất (Boundary)
    if show_boundary:
        shapes.append(
            dict(
                type="rect",
                x0=x_min_lot,
                y0=y_min_lot,
                x1=x_max_lot,
                y1=y_max_lot,
                line=dict(color=bound_col, width=1.8, dash="dashdot"),
                fillcolor="rgba(0,0,0,0)",
                layer="below",
            )
        )
        annotations.append(
            dict(
                x=x_max_lot,
                y=y_max_lot + 0.18,
                text="Ranh đất",
                showarrow=False,
                xanchor="right",
                font=dict(size=10, color=bound_col),
            )
        )

    # 2. Hệ lưới trục chuẩn & nhãn trục (1, 2... và A, B, C...)
    ext_g = 0.65
    for xc, xl in zip(x_coords, x_labels):
        shapes.append(
            dict(
                type="line",
                x0=xc,
                y0=-ext_g,
                x1=xc,
                y1=l_tot + ext_g,
                line=dict(color=grid_col, width=1.0, dash="dot"),
                layer="below",
            )
        )
        annotations.append(
            dict(
                x=xc,
                y=l_tot + ext_g + 0.35,
                text=f"<b>{xl}</b>",
                showarrow=False,
                font=dict(size=12, color=bubble_txt),
                bgcolor=bubble_fill,
                bordercolor=bubble_fill,
                borderwidth=1,
                borderpad=4,
            )
        )

    for yc, yl in zip(y_coords, y_labels):
        shapes.append(
            dict(
                type="line",
                x0=-ext_g,
                y0=yc,
                x1=w_tot + ext_g,
                y1=yc,
                line=dict(color=grid_col, width=1.0, dash="dot"),
                layer="below",
            )
        )
        annotations.append(
            dict(
                x=-ext_g - 0.38,
                y=yc,
                text=f"<b>{yl}</b>",
                showarrow=False,
                font=dict(size=12, color=bubble_txt),
                bgcolor=bubble_fill,
                bordercolor=bubble_fill,
                borderwidth=1,
                borderpad=4,
            )
        )

    # Kích thước nhịp (Dim) phía dưới (X) và bên phải (Y)
    for i in range(len(x_coords) - 1):
        xm = 0.5 * (x_coords[i] + x_coords[i + 1])
        sp = x_coords[i + 1] - x_coords[i]
        annotations.append(
            dict(
                x=xm,
                y=-ext_g - 0.35,
                text=f"{sp:.2f} m",
                showarrow=False,
                font=dict(size=10, color=dim_col),
            )
        )
    for j in range(len(y_coords) - 1):
        ym = 0.5 * (y_coords[j] + y_coords[j + 1])
        sp = y_coords[j + 1] - y_coords[j]
        annotations.append(
            dict(
                x=w_tot + ext_g + 0.45,
                y=ym,
                text=f"{sp:.2f} m",
                showarrow=False,
                font=dict(size=10, color=dim_col),
            )
        )

    # 3. Hệ Đà kiềng / Giằng móng nối theo lưới trục
    if show_tie:
        half_tb = tie_b_m / 2.0
        for xc in x_coords:
            shapes.append(
                dict(
                    type="rect",
                    x0=xc - half_tb,
                    y0=0.0,
                    x1=xc + half_tb,
                    y1=l_tot,
                    line=dict(color=tie_line, width=1.0, dash="dash"),
                    fillcolor=tie_fill,
                    layer="below",
                )
            )
        for yc in y_coords:
            shapes.append(
                dict(
                    type="rect",
                    x0=0.0,
                    y0=yc - half_tb,
                    x1=w_tot,
                    y1=yc + half_tb,
                    line=dict(color=tie_line, width=1.0, dash="dash"),
                    fillcolor=tie_fill,
                    layer="below",
                )
            )

    hover_x: List[float] = []
    hover_y: List[float] = []
    hover_txt: List[str] = []

    n_active = 0
    total_piles = 0
    total_area = 0.0
    out_of_bounds_codes: List[str] = []

    # 4A. Vẽ MÓNG BĂNG
    if is_strip:
        for stp in layout.get("strips", []):
            if not stp.get("active", True):
                continue
            n_active += 1
            code = str(stp.get("code", "MB"))
            adir = str(stp.get("axis_dir", "Y"))
            c = float(stp.get("coord_m", 0.0))
            w = max(0.5, float(stp.get("width_m", 1.2) or 1.2))
            bw = min(w * 0.6, max(0.2, float(stp.get("beam_w_m", 0.30) or 0.30)))
            ecc = float(stp.get("ecc_m", 0.0) or 0.0)
            es = max(0.0, float(stp.get("ext_start_m", 0.15) or 0.0))
            ee = max(0.0, float(stp.get("ext_end_m", 0.15) or 0.0))

            if adir == "Y":
                x0 = c + ecc - w / 2.0
                x1 = c + ecc + w / 2.0
                y0 = -es
                y1 = l_tot + ee
                bx0, bx1, by0, by1 = c - bw / 2.0, c + bw / 2.0, y0, y1
                length_strip = y1 - y0
            else:
                x0 = -es
                x1 = w_tot + ee
                y0 = c + ecc - w / 2.0
                y1 = c + ecc + w / 2.0
                bx0, bx1, by0, by1 = x0, x1, c - bw / 2.0, c + bw / 2.0
                length_strip = x1 - x0

            oob = show_boundary and (
                x0 < x_min_lot - 1e-3
                or x1 > x_max_lot + 1e-3
                or y0 < y_min_lot - 1e-3
                or y1 > y_max_lot + 1e-3
            )
            if oob:
                out_of_bounds_codes.append(code)

            is_hi = highlight_uid is not None and stp.get("uid") == highlight_uid
            total_area += w * length_strip

            # Bản cánh móng băng
            shapes.append(
                dict(
                    type="rect",
                    x0=x0,
                    y0=y0,
                    x1=x1,
                    y1=y1,
                    line=dict(
                        color=hi_line if is_hi else (warn_line if oob else fnd_line),
                        width=3.0 if is_hi else (2.4 if oob else 1.8),
                    ),
                    fillcolor=warn_fill if oob else fnd_fill,
                )
            )
            # Dầm móng băng nằm tại tim trục cột
            shapes.append(
                dict(
                    type="rect",
                    x0=bx0,
                    y0=by0,
                    x1=bx1,
                    y1=by1,
                    line=dict(color=fnd_inner, width=1.0),
                    fillcolor="rgba(0,0,0,0)",
                )
            )

            cx, cy = 0.5 * (x0 + x1), 0.5 * (y0 + y1)
            lbl_extra = f" | e={ecc:+.2f}m" if abs(ecc) > 1e-3 else ""
            annotations.append(
                dict(
                    x=cx,
                    y=cy,
                    text=f"<b>{code}</b><br>B={w:.2f}m{lbl_extra}",
                    showarrow=False,
                    font=dict(size=10, color=warn_line if oob else txt_col),
                    bgcolor="rgba(15,23,42,0.72)" if dark_bg else "rgba(255,255,255,0.82)",
                    borderpad=2,
                )
            )
            hover_x.append(cx)
            hover_y.append(cy)
            hover_txt.append(
                f"<b>{code} ({stp.get('axis_label', '')})</b><br>"
                f"Hướng dải: Phương {adir}<br>"
                f"Bề rộng B = {w:.2f} m | Dài L = {length_strip:.2f} m<br>"
                f"Lệch tâm e = {ecc:+.2f} m<br>"
                f"Diện tích đáy = {w * length_strip:.2f} m²"
                + ("<br><b style='color:red'>⚠️ VƯỢT RANH ĐẤT!</b>" if oob else "")
            )

    # 4B. Vẽ MÓNG ĐƠN hoặc MÓNG CỌC ÉP
    else:
        pile_d = max(0.20, float(info.soil.pile_section_mm or 250) / 1000.0)
        sp_m = round(pile_d * float(layout.get("pile_spacing_d", 3.0) or 3.0), 3)
        pile_cross_x: List[Any] = []
        pile_cross_y: List[Any] = []

        for it in layout.get("items", []):
            if not it.get("active", True):
                continue
            n_active += 1
            code = str(it.get("code", "M"))
            xc = float(it.get("x_col", 0.0))
            yc = float(it.get("y_col", 0.0))
            ex = float(it.get("ecc_x_m", 0.0) or 0.0)
            ey = float(it.get("ecc_y_m", 0.0) or 0.0)
            xf, yf = xc + ex, yc + ey
            dx, dy = get_effective_footing_xy_dims(it, is_pile=is_pile)
            x0, x1 = xf - dx / 2.0, xf + dx / 2.0
            y0, y1 = yf - dy / 2.0, yf + dy / 2.0

            oob = show_boundary and (
                x0 < x_min_lot - 1e-3
                or x1 > x_max_lot + 1e-3
                or y0 < y_min_lot - 1e-3
                or y1 > y_max_lot + 1e-3
            )
            if oob:
                out_of_bounds_codes.append(code)

            is_hi = highlight_uid is not None and it.get("uid") == highlight_uid
            total_area += dx * dy

            # Bao ngoài bản móng / đài cọc
            shapes.append(
                dict(
                    type="rect",
                    x0=x0,
                    y0=y0,
                    x1=x1,
                    y1=y1,
                    line=dict(
                        color=hi_line if is_hi else (warn_line if oob else fnd_line),
                        width=3.2 if is_hi else (2.4 if oob else 1.8),
                    ),
                    fillcolor=warn_fill if oob else fnd_fill,
                )
            )

            if is_pile:
                n_p = max(1, min(6, int(it.get("n_piles", 2) or 2)))
                total_piles += n_p
                pts = get_pile_local_offsets(n_p, str(it.get("orientation", "Phương X")), sp_m)
                hp = pile_d / 2.0
                for px_l, py_l in pts:
                    px, py = xf + px_l, yf + py_l
                    shapes.append(
                        dict(
                            type="rect",
                            x0=px - hp,
                            y0=py - hp,
                            x1=px + hp,
                            y1=py + hp,
                            line=dict(color=pile_line, width=1.4),
                            fillcolor=pile_fill,
                        )
                    )
                    # Dấu chéo định vị tim cọc
                    pile_cross_x.extend([px - hp, px + hp, None, px - hp, px + hp, None])
                    pile_cross_y.extend([py - hp, py + hp, None, py + hp, py - hp, None])
                sub_lbl = f"{n_p}C•{dx:.2f}×{dy:.2f}"
            else:
                # Vẽ đường vát chóp móng đơn nối 4 góc đế về cổ cột
                c_hw = 0.16
                for gx, gy, cx_k, cy_k in (
                    (x0, y0, xc - c_hw, yc - c_hw),
                    (x1, y0, xc + c_hw, yc - c_hw),
                    (x0, y1, xc - c_hw, yc + c_hw),
                    (x1, y1, xc + c_hw, yc + c_hw),
                ):
                    shapes.append(
                        dict(
                            type="line",
                            x0=gx,
                            y0=gy,
                            x1=cx_k,
                            y1=cy_k,
                            line=dict(color=fnd_inner, width=0.9),
                        )
                    )
                sub_lbl = f"{dx:.2f}×{dy:.2f}"

            annotations.append(
                dict(
                    x=xf,
                    y=y0 - 0.16 if y0 > -0.2 else y1 + 0.16,
                    text=f"<b>{code}</b> ({sub_lbl})",
                    showarrow=False,
                    font=dict(size=9.5, color=warn_line if oob else txt_col),
                    bgcolor="rgba(15,23,42,0.68)" if dark_bg else "rgba(255,255,255,0.78)",
                    borderpad=1.5,
                )
            )
            hover_x.append(xf)
            hover_y.append(yf)
            hover_txt.append(
                f"<b>{code} (Trục {it.get('axis', '')})</b><br>"
                f"Hướng: {it.get('orientation', 'Phương X')}<br>"
                f"Kích thước X×Y: {dx:.2f} × {dy:.2f} m (H={float(it.get('h_m', 0.5)):.2f} m)<br>"
                f"Lệch tâm (ex, ey): ({ex:+.2f}, {ey:+.2f}) m<br>"
                + (f"Số cọc: {int(it.get('n_piles', 2))} cọc {info.soil.pile_section_mm}×{info.soil.pile_section_mm}<br>" if is_pile else "")
                + f"Diện tích đáy: {dx * dy:.2f} m²"
                + ("<br><b style='color:red'>⚠️ VƯỢT RANH ĐẤT!</b>" if oob else "")
            )

        if pile_cross_x:
            fig.add_trace(
                go.Scatter(
                    x=pile_cross_x,
                    y=pile_cross_y,
                    mode="lines",
                    line=dict(color=pile_line, width=1.0),
                    hoverinfo="skip",
                    name=f"Cọc {info.soil.pile_section_mm}×{info.soil.pile_section_mm}",
                    showlegend=True,
                )
            )

    # 5. Vẽ tiết diện cột BTCT chỉ tại các giao trục có cột hoạt động (đúng tọa độ lệch biên SSOT)
    from core.geometry.layout_resolver import resolve_column_placement

    for xl in x_labels:
        for yl in y_labels:
            ax_c = f"{xl}-{yl}"
            if not info.is_column_active(ax_c):
                continue
            cb_c, ch_c = _get_ground_col_sec_mm(info, ax_c)
            pl_c = resolve_column_placement(info, ax_c, cb_c, ch_c, use_eccentric=True)
            shapes.append(
                dict(
                    type="rect",
                    x0=pl_c["x0_m"],
                    y0=pl_c["y0_m"],
                    x1=pl_c["x1_m"],
                    y1=pl_c["y1_m"],
                    line=dict(color=col_line, width=1.0),
                    fillcolor=col_fill,
                )
            )
    # Vẽ cột cho các móng bổ sung (custom) không nằm trên lưới trục
    if not is_strip:
        for it in layout.get("items", []):
            if it.get("active", True) and it.get("is_custom", False):
                xc, yc = float(it["x_col"]), float(it["y_col"])
                shapes.append(
                    dict(
                        type="rect",
                        x0=xc - col_hw,
                        y0=yc - col_hw,
                        x1=xc + col_hw,
                        y1=yc + col_hw,
                        line=dict(color=col_line, width=1.0),
                        fillcolor=col_fill,
                    )
                )

    # Trace ẩn mang Tooltip chi tiết & Legend trực quan
    if hover_x:
        fig.add_trace(
            go.Scatter(
                x=hover_x,
                y=hover_y,
                mode="markers",
                marker=dict(size=10, color=fnd_line, opacity=0.01),
                hovertext=hover_txt,
                hoverinfo="text",
                name=ft,
                showlegend=True,
            )
        )

    # Mục Legend minh họa Cột & Ranh đất
    fig.add_trace(
        go.Scatter(
            x=[None],
            y=[None],
            mode="markers",
            marker=dict(symbol="square", size=9, color=col_fill, line=dict(color=col_line, width=1)),
            name="Cột BTCT",
        )
    )
    if show_tie:
        fig.add_trace(
            go.Scatter(
                x=[None],
                y=[None],
                mode="lines",
                line=dict(color=tie_line, width=2, dash="dash"),
                name=f"{str(layout.get('tie_beam_label') or ('Giằng móng' if str(getattr(info.soil, 'tie_beam_placement', 'Giằng móng (đỉnh đài/móng)')).startswith(('Giằng móng', 'Cả hai')) else 'Đà kiềng'))} {int(layout.get('tie_beam_b_mm', 200))}×{int(layout.get('tie_beam_h_mm', 400))}",
            )
        )
    if show_boundary:
        fig.add_trace(
            go.Scatter(
                x=[None],
                y=[None],
                mode="lines",
                line=dict(color=bound_col, width=2, dash="dashdot"),
                name="Ranh đất lô",
            )
        )

    title_txt = (
        f"Mặt bằng {ft} 2D ({w_tot:.2f}m × {l_tot:.2f}m) — "
        + (f"{n_active} dải băng" if is_strip else (f"{n_active} đài / {total_piles} cọc" if is_pile else f"{n_active} móng đơn"))
    )

    fig.update_layout(
        dragmode="pan",
        title=dict(text=title_txt, font=dict(size=14, color=txt_col), x=0.02),
        shapes=shapes,
        annotations=annotations,
        plot_bgcolor=bg_col,
        paper_bgcolor=bg_col,
        height=height,
        margin=dict(l=28, r=28, t=46, b=28),
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=-0.09,
            xanchor="center",
            x=0.5,
            font=dict(size=11, color=txt_col),
        ),
        xaxis=dict(
            range=[-pad_x, w_tot + pad_x],
            showgrid=False,
            zeroline=False,
            showticklabels=False,
            scaleanchor="y",
            scaleratio=1,
        ),
        yaxis=dict(
            range=[-pad_y, l_tot + pad_y],
            showgrid=False,
            zeroline=False,
            showticklabels=False,
        ),
        uirevision=f"fnd2d-{ft}-{int(dark_bg)}",
    )

    lot_area = max(1.0, (x_max_lot - x_min_lot) * (y_max_lot - y_min_lot))
    stats = {
        "n_active": n_active,
        "total_piles": total_piles,
        "total_area_m2": round(total_area, 2),
        "coverage_pct": round(min(100.0, 100.0 * total_area / lot_area), 1),
        "out_of_bounds_codes": out_of_bounds_codes,
    }
    return fig, stats


def render_foundation_plan_editor(info: ProjectInfo, ver: int) -> None:
    """Giao diện hoàn chỉnh thiết kế & điều chỉnh Mặt bằng Móng 2D đặt trong Tab Địa chất & Móng."""
    layout = ensure_foundation_layout(info)
    ft = str(info.soil.foundation_type)
    is_pile = ft == "Móng cọc ép"
    is_strip = ft == "Móng băng"
    rev_key = f"fnd_plan_rev_{ver}"
    if rev_key not in st.session_state:
        st.session_state[rev_key] = 0
    rev = st.session_state[rev_key]

    st.divider()
    render_zone_header(
        f"Mặt bằng Móng 2D tương tác — {ft} (Điều chỉnh hướng, vị trí & lệch tâm)",
        "mixed",
        "Tự động đồng bộ lưới trục chuẩn • Hỗ trợ xoay hướng móng, dịch tâm tránh lấn ranh đất nhà phố & lưu kèm file dự án",
    )

    # Hàng nút thao tác nhanh
    tb1, tb2, tb3, tb4, tb5 = st.columns([1.25, 1.35, 1.15, 1.15, 1.10], gap="small")
    with tb1:
        if st.button("🏛️ Căn theo vị trí cột", key=f"fnd_auto_align_{ver}", width="stretch", type="primary"):
            auto_align_foundations_from_columns(info, layout, force_non_concentric=True)
            st.session_state[rev_key] += 1
            st.rerun()
    with tb2:
        if st.button("🧭 Đảo hướng toàn bộ (X↔Y)", key=f"fnd_flip_all_{ver}", width="stretch"):
            flip_all_orientations(info, layout)
            st.session_state[rev_key] += 1
            st.rerun()
    with tb3:
        if st.button("📐 Đặt đồng tâm (e=0)", key=f"fnd_center_all_{ver}", width="stretch"):
            if is_strip:
                for stp in layout.get("strips", []):
                    stp["concentric"] = True
                    stp["ecc_m"] = 0.0
            else:
                for it in layout.get("items", []):
                    it["concentric"] = True
                    it["ecc_x_m"] = 0.0
                    it["ecc_y_m"] = 0.0
            st.session_state[rev_key] += 1
            st.rerun()
    with tb4:
        if st.button("🔄 Tạo lại mặc định", key=f"fnd_reset_def_{ver}", width="stretch"):
            info.soil.foundation_layout = build_default_foundation_layout(info, strip_direction=layout.get("strip_direction", "Y"))
            st.session_state[rev_key] += 1
            st.rerun()
    with tb5:
        bg_opts = ["⬛ Nền Đen (AutoCAD)", "⬜ Nền Trắng"]
        bg_idx = 0 if st.session_state.get("plan_dark_bg", True) else 1
        chosen_bg = st.selectbox(
            "Nền bản vẽ",
            bg_opts,
            index=bg_idx,
            label_visibility="collapsed",
            key=f"fnd_bg_sel_{ver}", help="Chuyển nền bản vẽ 2D giữa nền đen phong cách AutoCAD và nền trắng phù hợp in ấn thuyết minh."
        )
        st.session_state.plan_dark_bg = chosen_bg.startswith("⬛")

    col_ctrl, col_plot = st.columns([1.05, 1.35], gap="medium")

    # Vùng giữ chỗ để render biểu đồ 2D SAU khi mọi nút chỉnh sửa & bảng cập nhật xong (0 độ trễ)
    with col_plot:
        chart_slot = st.empty()
        warn_slot = st.empty()
        kpi_slot = st.empty()

    highlight_uid = None

    with col_ctrl:
        # 1. Thiết lập chung mặt bằng móng
        with st.container(border=True):
            st.markdown("**⚙️ Thiết lập chung bản vẽ mặt bằng móng**")
            if is_strip:
                sdir_keys = list(_STRIP_DIR_OPTS.keys())
                cur_sdir = layout.get("strip_direction", "Y")
                new_sdir = st.selectbox(
                    "✍️ Hướng hệ móng băng chính",
                    sdir_keys,
                    index=sdir_keys.index(cur_sdir) if cur_sdir in sdir_keys else 0,
                    format_func=lambda k: _STRIP_DIR_OPTS[k],
                    key=f"fnd_strip_dir_{ver}_{rev}", help="Chọn phương đặt dải móng băng chính (dọc trục X hay dọc trục Y) tùy theo khoảng cách cột và tải trọng khung."
                )
                if new_sdir != cur_sdir:
                    layout["strip_direction"] = new_sdir
                    for stp in layout.get("strips", []):
                        stp["active"] = (new_sdir == "XY") or (stp.get("axis_dir") == new_sdir)
                    st.session_state[rev_key] += 1
                    st.rerun()

            if is_pile:
                pc1, pc2 = st.columns(2, gap="small")
                with pc1:
                    new_sp = st.number_input(
                        "✍️ Khoảng cách tim cọc (×D)",
                        2.5,
                        4.5,
                        float(layout.get("pile_spacing_d", 3.0)),
                        0.5,
                        key=f"fnd_pile_spd_{ver}_{rev}", help="Khoảng cách tối thiểu giữa tim 2 cọc liền kề tính theo đường kính/cạnh cọc D (TCVN 10304:2025 quy định ≥ 3.0·D)."
                    )
                with pc2:
                    new_ec = st.number_input(
                        "✍️ Mép cọc → mép đài (m)",
                        0.15,
                        0.50,
                        float(layout.get("pile_edge_clear_m", 0.25)),
                        0.05,
                        key=f"fnd_pile_ec_{ver}_{rev}", help="Khoảng cách từ mép ngoài cọc đến mép đài cọc (m); TCVN 10304 khuyến nghị ≥ max(0.5·D, 0.20–0.25 m) để bảo vệ thép và chống cắt."
                    )
                if abs(new_sp - float(layout.get("pile_spacing_d", 3.0))) > 1e-4 or abs(new_ec - float(layout.get("pile_edge_clear_m", 0.25))) > 1e-4:
                    layout["pile_spacing_d"] = float(new_sp)
                    layout["pile_edge_clear_m"] = float(new_ec)
                    pile_sec = int(info.soil.pile_section_mm or 250)
                    for it in layout.get("items", []):
                        bx, ly = calc_auto_pile_cap_dims(int(it.get("n_piles", 2)), it.get("orientation", "Phương X"), pile_sec, new_sp, new_ec)
                        it["b_m"], it["l_m"] = bx, ly
                    st.session_state[rev_key] += 1
                    st.rerun()

            g1, g2, g3 = st.columns([1.0, 1.0, 1.1], gap="small")
            with g1:
                layout["show_tie_beams"] = st.checkbox(
                    "Vẽ giằng móng / đà kiềng",
                    value=bool(getattr(info.soil, "tie_beam_enabled", layout.get("show_tie_beams", True))),
                    key=f"fnd_show_tie_{ver}", help="Bật/tắt lớp hiển thị các đoạn giằng móng và đà kiềng trên mặt bằng phần ngầm 2D."
                )
                layout["tie_beam_b_mm"] = int(getattr(info.soil, "tie_beam_b_mm", layout.get("tie_beam_b_mm", 200)) or 200)
                layout["tie_beam_h_mm"] = int(getattr(info.soil, "tie_beam_h_mm", layout.get("tie_beam_h_mm", 350)) or 350)
            with g2:
                layout["show_boundary"] = st.checkbox(
                    "Vẽ ranh đất",
                    value=bool(layout.get("show_boundary", True)),
                    key=f"fnd_show_bnd_{ver}", help="Bật hiển thị đường bao ranh giới khu đất công trình để kiểm tra trực quan móng biên có bị lấn sang đất liền kề hay không."
                )
            with g3:
                layout["boundary_offset_m"] = st.number_input(
                    "✍️ Biên ranh (m)",
                    0.0,
                    1.0,
                    float(layout.get("boundary_offset_m", 0.15)),
                    0.05,
                    help="Khoảng cách từ tim trục cột biên ra mép ranh đất (nhà phố thường bằng nửa bề rộng cột ≈ 0.10–0.15 m).",
                    key=f"fnd_bnd_off_{ver}",
                )

        # 2. Chỉnh nhanh 1 cấu kiện đang chọn (có highlight phát sáng trên bản vẽ 2D)
        with st.container(border=True):
            st.markdown("**🎯 Chọn & chỉnh nhanh từng móng (tự phát sáng trên bản vẽ 2D)**")
            if is_strip:
                strips = layout.get("strips", [])
                strip_map = {f"{s['code']} — {s['axis_label']} (Phương {s['axis_dir']})": s for s in strips}
                if strip_map:
                    sel_lbl = st.selectbox(
                        "✍️ Chọn dải móng băng cần chỉnh",
                        list(strip_map.keys()),
                        key=f"fnd_pick_strip_{ver}", help="Chọn dải móng băng cụ thể để tinh chỉnh bề rộng cánh B, bề rộng dầm móng hoặc độ dịch tâm tránh ranh đất."
                    )
                    cur_s = strip_map[sel_lbl]
                    highlight_uid = cur_s["uid"]
                    sc_a, sc_b = st.columns(2, gap="small")
                    with sc_a:
                        cur_s["active"] = st.checkbox("Bật dải móng này", value=bool(cur_s.get("active", True)), key=f"fs_act_{highlight_uid}_{rev}", help="Bật hoặc tắt dải móng băng đang chọn khỏi mô hình phần ngầm và bóc tách khối lượng.")
                        cur_s["width_m"] = st.number_input("✍️ Bề rộng B (m)", 0.6, 3.5, float(cur_s.get("width_m", 1.2)), 0.1, key=f"fs_w_{highlight_uid}_{rev}", help="Bề rộng đáy bản móng băng B (m); điều chỉnh để áp lực nền p_tc ≤ R theo TCVN 9362:2012.")
                    with sc_b:
                        cur_s["ecc_m"] = st.slider("✍️ Dịch vị trí / Lệch tâm e (m)", -1.5, 1.5, float(cur_s.get("ecc_m", 0.0)), 0.05, key=f"fs_e_{highlight_uid}_{rev}", help="Độ lệch tâm e (m) dịch bản móng băng vào trong ranh đất công trình.")
                        cur_s["beam_w_m"] = st.number_input("✍️ Bề rộng dầm móng (m)", 0.20, 0.60, float(cur_s.get("beam_w_m", 0.30)), 0.05, key=f"fs_bw_{highlight_uid}_{rev}", help="Bề rộng sườn dầm móng băng (m), thường lấy ≥ bề rộng cổ cột + 50–100 mm.")
                    se1, se2 = st.columns(2, gap="small")
                    with se1:
                        cur_s["ext_start_m"] = st.number_input("✍️ Vươn đầu (m)", 0.0, 1.5, float(cur_s.get("ext_start_m", 0.15)), 0.05, key=f"fs_es_{highlight_uid}_{rev}", help="Đoạn dầm/bản móng băng vươn ra ngoài trục cột đầu dải (m) để phân bố đều ứng suất đáy móng.")
                    with se2:
                        cur_s["ext_end_m"] = st.number_input("✍️ Vươn cuối (m)", 0.0, 1.5, float(cur_s.get("ext_end_m", 0.15)), 0.05, key=f"fs_ee_{highlight_uid}_{rev}", help="Đoạn dầm/bản móng băng vươn ra ngoài trục cột cuối dải (m).")
            else:
                items = layout.get("items", [])
                item_map = {f"{it['code']} — Trục {it['axis']} ({it['x_col']:.2f}, {it['y_col']:.2f})": it for it in items}
                if item_map:
                    sel_lbl = st.selectbox(
                        "✍️ Chọn móng / đài cọc cần chỉnh",
                        list(item_map.keys()),
                        key=f"fnd_pick_item_{ver}", help="Chọn từng móng đơn hoặc đài cọc tại nút trục để chỉnh kích thước B×L×H, số cọc hoặc độ lệch tâm ex/ey."
                    )
                    cur_it = item_map[sel_lbl]
                    highlight_uid = cur_it["uid"]

                    ic1, ic2 = st.columns(2, gap="small")
                    with ic1:
                        cur_it["active"] = st.checkbox("Bật móng này", value=bool(cur_it.get("active", True)), key=f"fi_act_{highlight_uid}_{rev}", help="Bật hoặc tắt móng tại nút trục đang chọn.")
                        orient_list = _ORIENT_PILE if is_pile else _ORIENT_FOOTING
                        cur_o = cur_it.get("orientation", "Phương X")
                        if cur_o not in orient_list:
                            cur_o = "Phương X"
                        new_o = st.selectbox(
                            "✍️ Hướng móng",
                            orient_list,
                            index=orient_list.index(cur_o),
                            key=f"fi_ori_{highlight_uid}_{rev}", help="Xoay hướng cạnh dài của đế móng đơn hoặc cụm đài cọc (song song X hay song song Y) theo phương mô-men lớn."
                        )
                        if new_o != cur_it.get("orientation"):
                            cur_it["orientation"] = new_o
                            if is_pile:
                                bx, ly = calc_auto_pile_cap_dims(
                                    int(cur_it.get("n_piles", 2)),
                                    new_o,
                                    int(info.soil.pile_section_mm or 250),
                                    float(layout.get("pile_spacing_d", 3.0)),
                                    float(layout.get("pile_edge_clear_m", 0.25)),
                                )
                                cur_it["b_m"], cur_it["l_m"] = bx, ly
                                st.session_state[rev_key] += 1
                                st.rerun()
                    with ic2:
                        if is_pile:
                            new_np = st.number_input(
                                "✍️ Số lượng cọc (1–6)",
                                1,
                                6,
                                int(cur_it.get("n_piles", 2)),
                                1,
                                key=f"fi_np_{highlight_uid}_{rev}", help="Số lượng cọc bố trí trong đài cọc đang chọn (1–6 cọc); đảm bảo lực đầu cọc P_max ≤ P_tk theo TCVN 10304:2025."
                            )
                            if int(new_np) != int(cur_it.get("n_piles", 2)):
                                cur_it["n_piles"] = int(new_np)
                                bx, ly = calc_auto_pile_cap_dims(
                                    int(new_np),
                                    cur_it.get("orientation", "Phương X"),
                                    int(info.soil.pile_section_mm or 250),
                                    float(layout.get("pile_spacing_d", 3.0)),
                                    float(layout.get("pile_edge_clear_m", 0.25)),
                                )
                                cur_it["b_m"], cur_it["l_m"] = bx, ly
                                st.session_state[rev_key] += 1
                                st.rerun()
                        cur_it["h_m"] = st.number_input(
                            "✍️ Chiều cao móng H (m)",
                            0.30,
                            1.80,
                            float(cur_it.get("h_m", 0.70 if is_pile else 0.50)),
                            0.05,
                            key=f"fi_h_{highlight_uid}_{rev}", help="Chiều cao toàn phần của đế móng đơn hoặc đài cọc H (m); cần đủ dày để đạt kiểm tra chọc thủng theo TCVN 5574:2018 §8.1.4."
                        )

                    id1, id2 = st.columns(2, gap="small")
                    with id1:
                        cur_it["b_m"] = st.number_input(
                            "✍️ Cạnh B / X (m)",
                            0.50,
                            5.00,
                            float(cur_it.get("b_m", 1.2)),
                            0.05,
                            key=f"fi_b_{highlight_uid}_{rev}", help="Kích thước đế móng hoặc đài cọc theo phương X (m)."
                        )
                    with id2:
                        cur_it["l_m"] = st.number_input(
                            "✍️ Cạnh L / Y (m)",
                            0.50,
                            5.00,
                            float(cur_it.get("l_m", 1.4)),
                            0.05,
                            key=f"fi_l_{highlight_uid}_{rev}", help="Kích thước đế móng hoặc đài cọc theo phương Y (m)."
                        )

                    ie1, ie2 = st.columns(2, gap="small")
                    with ie1:
                        cur_it["ecc_x_m"] = st.slider(
                            "✍️ Dịch vị trí X — ex (m)",
                            -1.50,
                            1.50,
                            float(cur_it.get("ecc_x_m", 0.0)),
                            0.05,
                            key=f"fi_ex_{highlight_uid}_{rev}", help="Độ dịch tâm đế móng theo phương X so với tim cột (m) khi sát ranh đất."
                        )
                    with ie2:
                        cur_it["ecc_y_m"] = st.slider(
                            "✍️ Dịch vị trí Y — ey (m)",
                            -1.50,
                            1.50,
                            float(cur_it.get("ecc_y_m", 0.0)),
                            0.05,
                            key=f"fi_ey_{highlight_uid}_{rev}", help="Độ dịch tâm đế móng theo phương Y so với tim cột (m) khi sát ranh đất."
                        )

                # Thêm móng bổ sung tại tọa độ bất kỳ (hố thang máy, cột phụ...)
                with st.expander("➕ Thêm vị trí móng bổ sung (ngoài lưới trục)", expanded=False):
                    x_coords, _, y_coords, _ = get_grid_coords_and_labels(info)
                    ax1, ax2, ax3 = st.columns([1.0, 1.0, 1.1], gap="small")
                    with ax1:
                        add_x = st.number_input("Tọa độ X (m)", 0.0, float(x_coords[-1]), round(x_coords[-1] / 2.0, 2), 0.1, key=f"fnd_add_x_{ver}", help="Tọa độ tâm X (m) của móng bổ sung tùy chỉnh trên mặt bằng lưới trục.")
                    with ax2:
                        add_y = st.number_input("Tọa độ Y (m)", 0.0, float(y_coords[-1]), round(y_coords[-1] / 2.0, 2), 0.1, key=f"fnd_add_y_{ver}", help="Tọa độ tâm Y (m) của móng bổ sung tùy chỉnh trên mặt bằng lưới trục.")
                    with ax3:
                        add_code = st.text_input("Ký hiệu", value=f"{'ĐC' if is_pile else 'M'}_PHU{len(items) + 1}", key=f"fnd_add_code_{ver}", help="Tên ký hiệu nhận diện của cấu kiện móng bổ sung trên bản vẽ CAD và bảng BOQ.")
                    if st.button("➕ Thêm móng vào mặt bằng", key=f"btn_add_fnd_{ver}", width="stretch"):
                        bx0, ly0 = (
                            calc_auto_pile_cap_dims(2, "Phương X", int(info.soil.pile_section_mm or 250), float(layout.get("pile_spacing_d", 3.0)), float(layout.get("pile_edge_clear_m", 0.25)))
                            if is_pile
                            else (1.2, 1.2)
                        )
                        items.append(
                            {
                                "uid": f"F_CUSTOM_{len(items) + 1}_{rev}",
                                "code": add_code.strip() or f"M_PHU{len(items) + 1}",
                                "axis": "Tùy chỉnh",
                                "x_col": round(float(add_x), 3),
                                "y_col": round(float(add_y), 3),
                                "active": True,
                                "is_custom": True,
                                "orientation": "Phương X",
                                "b_m": bx0,
                                "l_m": ly0,
                                "h_m": 0.70 if is_pile else 0.50,
                                "n_piles": 2,
                                "ecc_x_m": 0.0,
                                "ecc_y_m": 0.0,
                            }
                        )
                        st.session_state[rev_key] += 1
                        st.rerun()

    # 3. Bảng chỉnh sửa hàng loạt toàn bộ mặt bằng móng
    with st.expander("📋 Bảng điều chỉnh hàng loạt toàn bộ Móng (Ký hiệu, Hướng, Kích thước, Lệch tâm)", expanded=False):
        if is_strip:
            strips = layout.get("strips", [])
            df_s = pd.DataFrame(
                [
                    {
                        "✍️ Ký hiệu": s["code"],
                        "🤖 Trục": f"{s['axis_label']} (Phương {s['axis_dir']})",
                        "✍️ Bật": bool(s.get("active", True)),
                        "✍️ Rộng B (m)": float(s.get("width_m", 1.2)),
                        "✍️ Dầm móng (m)": float(s.get("beam_w_m", 0.30)),
                        "✍️ Lệch tâm e (m)": float(s.get("ecc_m", 0.0)),
                        "✍️ Vươn đầu (m)": float(s.get("ext_start_m", 0.15)),
                        "✍️ Vươn cuối (m)": float(s.get("ext_end_m", 0.15)),
                    }
                    for s in strips
                ]
            )
            ed_s = st.data_editor(
                df_s,
                width="stretch",
                hide_index=True,
                disabled=["🤖 Trục"],
                column_config={
                    "✍️ Rộng B (m)": st.column_config.NumberColumn(min_value=0.6, max_value=3.5, step=0.1, format="%.2f"),
                    "✍️ Dầm móng (m)": st.column_config.NumberColumn(min_value=0.2, max_value=0.6, step=0.05, format="%.2f"),
                    "✍️ Lệch tâm e (m)": st.column_config.NumberColumn(min_value=-1.5, max_value=1.5, step=0.05, format="%.2f"),
                    "✍️ Vươn đầu (m)": st.column_config.NumberColumn(min_value=0.0, max_value=1.5, step=0.05, format="%.2f"),
                    "✍️ Vươn cuối (m)": st.column_config.NumberColumn(min_value=0.0, max_value=1.5, step=0.05, format="%.2f"),
                },
                key=f"fnd_strip_tbl_{ver}_{rev}",
            )
            for idx_r, (_, r) in enumerate(ed_s.iterrows()):
                if idx_r < len(strips):
                    strips[idx_r]["code"] = str(r["✍️ Ký hiệu"]).strip() or strips[idx_r]["code"]
                    strips[idx_r]["active"] = bool(r["✍️ Bật"])
                    strips[idx_r]["width_m"] = float(r["✍️ Rộng B (m)"]) if pd.notna(r["✍️ Rộng B (m)"]) else 1.2
                    strips[idx_r]["beam_w_m"] = float(r["✍️ Dầm móng (m)"]) if pd.notna(r["✍️ Dầm móng (m)"]) else 0.30
                    strips[idx_r]["ecc_m"] = float(r["✍️ Lệch tâm e (m)"]) if pd.notna(r["✍️ Lệch tâm e (m)"]) else 0.0
                    strips[idx_r]["ext_start_m"] = float(r["✍️ Vươn đầu (m)"]) if pd.notna(r["✍️ Vươn đầu (m)"]) else 0.15
                    strips[idx_r]["ext_end_m"] = float(r["✍️ Vươn cuối (m)"]) if pd.notna(r["✍️ Vươn cuối (m)"]) else 0.15
        else:
            items = layout.get("items", [])
            rows_it = []
            for it in items:
                row_d = {
                    "✍️ Ký hiệu": it["code"],
                    "🤖 Trục": it["axis"],
                    "✍️ Bật": bool(it.get("active", True)),
                    "✍️ X (m)": float(it["x_col"]),
                    "✍️ Y (m)": float(it["y_col"]),
                    "✍️ Hướng": str(it.get("orientation", "Phương X")),
                    "✍️ B (m)": float(it.get("b_m", 1.2)),
                    "✍️ L (m)": float(it.get("l_m", 1.4)),
                    "✍️ H (m)": float(it.get("h_m", 0.5)),
                    "✍️ Lệch ex (m)": float(it.get("ecc_x_m", 0.0)),
                    "✍️ Lệch ey (m)": float(it.get("ecc_y_m", 0.0)),
                }
                if is_pile:
                    row_d["✍️ Số cọc"] = int(it.get("n_piles", 2))
                rows_it.append(row_d)

            col_cfg = {
                "✍️ Hướng": st.column_config.SelectboxColumn(options=_ORIENT_PILE if is_pile else _ORIENT_FOOTING),
                "✍️ X (m)": st.column_config.NumberColumn(step=0.1, format="%.2f"),
                "✍️ Y (m)": st.column_config.NumberColumn(step=0.1, format="%.2f"),
                "✍️ B (m)": st.column_config.NumberColumn(min_value=0.5, max_value=5.0, step=0.05, format="%.2f"),
                "✍️ L (m)": st.column_config.NumberColumn(min_value=0.5, max_value=5.0, step=0.05, format="%.2f"),
                "✍️ H (m)": st.column_config.NumberColumn(min_value=0.3, max_value=1.8, step=0.05, format="%.2f"),
                "✍️ Lệch ex (m)": st.column_config.NumberColumn(min_value=-1.5, max_value=1.5, step=0.05, format="%.2f"),
                "✍️ Lệch ey (m)": st.column_config.NumberColumn(min_value=-1.5, max_value=1.5, step=0.05, format="%.2f"),
            }
            if is_pile:
                col_cfg["✍️ Số cọc"] = st.column_config.NumberColumn(min_value=1, max_value=6, step=1)

            ed_it = st.data_editor(
                pd.DataFrame(rows_it),
                width="stretch",
                hide_index=True,
                disabled=["🤖 Trục"],
                column_config=col_cfg,
                key=f"fnd_item_tbl_{ver}_{rev}",
            )
            for idx_r, (_, r) in enumerate(ed_it.iterrows()):
                if idx_r < len(items):
                    it = items[idx_r]
                    it["code"] = str(r["✍️ Ký hiệu"]).strip() or it["code"]
                    it["active"] = bool(r["✍️ Bật"])
                    it["x_col"] = float(r["✍️ X (m)"]) if pd.notna(r["✍️ X (m)"]) else it["x_col"]
                    it["y_col"] = float(r["✍️ Y (m)"]) if pd.notna(r["✍️ Y (m)"]) else it["y_col"]
                    it["orientation"] = str(r["✍️ Hướng"]) if pd.notna(r["✍️ Hướng"]) else "Phương X"
                    it["b_m"] = float(r["✍️ B (m)"]) if pd.notna(r["✍️ B (m)"]) else it["b_m"]
                    it["l_m"] = float(r["✍️ L (m)"]) if pd.notna(r["✍️ L (m)"]) else it["l_m"]
                    it["h_m"] = float(r["✍️ H (m)"]) if pd.notna(r["✍️ H (m)"]) else it["h_m"]
                    it["ecc_x_m"] = float(r["✍️ Lệch ex (m)"]) if pd.notna(r["✍️ Lệch ex (m)"]) else 0.0
                    it["ecc_y_m"] = float(r["✍️ Lệch ey (m)"]) if pd.notna(r["✍️ Lệch ey (m)"]) else 0.0
                    if is_pile and "✍️ Số cọc" in r and pd.notna(r["✍️ Số cọc"]):
                        it["n_piles"] = max(1, min(6, int(round(float(r["✍️ Số cọc"])))))

    # Vẽ bản vẽ 2D ngay vào chart_slot sau khi mọi điều chỉnh đã được áp dụng
    dark_bg = bool(st.session_state.get("plan_dark_bg", True))
    fig, stats = plot_foundation_plan_2d(
        info,
        layout,
        dark_bg=dark_bg,
        highlight_uid=highlight_uid,
        height=560,
    )
    chart_slot.plotly_chart(fig, width="stretch", key=f"fnd_plan_2d_chart_{ver}", config=_PLOTLY_CFG)

    if stats["out_of_bounds_codes"]:
        warn_slot.warning(
            f"⚠️ Phát hiện **{len(stats['out_of_bounds_codes'])} móng vượt ngoài ranh đất**: "
            f"`{', '.join(stats['out_of_bounds_codes'])}`. "
            "Bấm nút **🧲 Tự căn trong ranh đất** ở góc trên trái để tự động dời lệch tâm vào trong lô đất!"
        )
    else:
        warn_slot.success("✅ Toàn bộ mặt bằng móng nằm gọn trong ranh đất công trình.")

    with kpi_slot.container():
        m1, m2, m3 = st.columns(3)
        if is_pile:
            m1.metric("🤖 Số đài / Tổng cọc", f"{stats['n_active']} / {stats['total_piles']}", f"Cọc {info.soil.pile_section_mm}×{info.soil.pile_section_mm}")
        elif is_strip:
            m1.metric("🤖 Số dải móng băng", f"{stats['n_active']} dải", f"Hướng {layout.get('strip_direction', 'Y')}")
        else:
            m1.metric("🤖 Số móng đơn", f"{stats['n_active']} móng", "Bố trí theo lưới")
        m2.metric("🤖 Tổng S đáy móng", f"{stats['total_area_m2']:.1f} m²", f"Chiếm {stats['coverage_pct']:.1f}% lô đất")
        m3.metric("🤖 Kiểm tra ranh đất", "Đạt" if not stats["out_of_bounds_codes"] else f"{len(stats['out_of_bounds_codes'])} lỗi", f"Biên ±{float(layout.get('boundary_offset_m', 0.15)):.2f}m")
