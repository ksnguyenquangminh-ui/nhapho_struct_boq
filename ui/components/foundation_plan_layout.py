"""Lõi tính tọa độ, căn biên theo cột & quản lý dữ liệu Mặt bằng Móng 2D."""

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
            it["manual_ecc"] = False
        if bool(it.get("manual_ecc", False)) and not force_non_concentric:
            continue
        pos_ov = str(it.get("position_override", "auto") or "auto").strip().lower()
        is_conc = bool(it.get("concentric", False)) if pos_ov == "auto" else (pos_ov == "inner")
        dx, dy = get_effective_footing_xy_dims(it, is_pile=is_pile)
        cb, ch = _get_ground_col_sec_mm(info, ax)
        res = resolve_footing_eccentricity_from_column(
            info,
            ax,
            dx,
            dy,
            cb,
            ch,
            concentric=is_conc,
            position_override=pos_ov,
            edge_x_override=it.get("edge_x_override"),
            edge_y_override=it.get("edge_y_override"),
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

    # Căn tự động dải Móng băng theo biên cột đi qua (tôn trọng position_override & manual_ecc)
    x_coords, x_labels, y_coords, y_labels = get_grid_coords_and_labels(info)
    max_x = float(x_coords[-1]) if x_coords else 4.0
    max_y = float(y_coords[-1]) if y_coords else 4.5
    for stp in layout.get("strips", []):
        if force_non_concentric:
            stp["concentric"] = False
            stp["manual_ecc"] = False
        if bool(stp.get("manual_ecc", False)) and not force_non_concentric:
            continue
        pos_ov = str(stp.get("position_override", "auto") or "auto").strip().lower()
        is_conc = bool(stp.get("concentric", False)) if pos_ov == "auto" else (pos_ov == "inner")
        w = float(stp.get("width_m", 1.2) or 1.2)
        old_e = float(stp.get("ecc_m", 0.0) or 0.0)
        if is_conc:
            new_e = 0.0
        else:
            adir = str(stp.get("axis_dir", "Y")).upper()
            albl = str(stp.get("axis_label", "")).replace("Trục", "").strip()
            coord = float(stp.get("coord_m", 0.0) or 0.0)
            if adir == "Y":
                ex_vals = [int(cmap[f"{albl}-{yl}"].get("edge_x", 0)) for yl in y_labels if f"{albl}-{yl}" in cmap and cmap[f"{albl}-{yl}"].get("active", True)]
                col_dir = ex_vals[0] if (ex_vals and all(v == ex_vals[0] for v in ex_vals)) else 0
                grid_dir = 1 if coord <= 0.5 * max_x else -1
            else:
                ey_vals = [int(cmap[f"{xl}-{albl}"].get("edge_y", 0)) for xl in x_labels if f"{xl}-{albl}" in cmap and cmap[f"{xl}-{albl}"].get("active", True)]
                col_dir = ey_vals[0] if (ey_vals and all(v == ey_vals[0] for v in ey_vals)) else 0
                grid_dir = 1 if coord <= 0.5 * max_y else -1

            if pos_ov == "edge":
                eff_dir = col_dir if col_dir != 0 else grid_dir
                new_e = round(eff_dir * (0.5 * w), 3)
            elif pos_ov == "edge_flip":
                eff_dir = -(col_dir if col_dir != 0 else grid_dir)
                new_e = round(eff_dir * (0.5 * w), 3)
            else:
                new_e = round(col_dir * (0.5 * w), 3) if col_dir != 0 else 0.0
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

