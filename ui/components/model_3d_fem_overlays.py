"""Trích xuất lớp phủ phân tích FEM 3D cho 3D Viewer Bước 1 (DP/DCX/DM, Khớp End Release, Sub-mesh & Rigid Offset)."""

from __future__ import annotations

import math
from typing import Any, Dict, List, Tuple

from core.geometry.layout_resolver import (
    resolve_beam_placement,
    resolve_column_placement,
)
from models.project_model import ProjectInfo, make_column_axis_id


def classify_story_beam_subtype(bm: Any) -> str:
    """Phân loại chi tiết dầm để tô màu & chú thích trực quan trên 3D Viewer: main | secondary | console | edge."""
    btype = str(getattr(bm, "beam_type", "") or "").strip().lower()
    lbl = str(getattr(bm, "label", "") or "").strip().upper()
    bid = str(getattr(bm, "beam_id", "") or "").strip().upper()
    rel = str(getattr(bm, "end_release", "semi_fixed") or "semi_fixed").strip().lower()
    if "console" in btype or rel == "cantilever" or lbl.startswith("DCX"):
        return "console"
    if "môi" in btype or "moi" in btype or lbl.startswith("DM") or bid.endswith("-EDGE"):
        return "edge"
    if bool(getattr(bm, "is_secondary", False)) or "phụ" in btype or lbl.startswith("DP"):
        return "secondary"
    return "main"


def format_end_release_vn(end_release: str, subtype: str = "main") -> str:
    r = str(end_release or "").strip().lower()
    if subtype == "console" or r == "cantilever":
        return "Console (ngàm 1 đầu)"
    if r == "pin_pin":
        return "Khớp 2 đầu (Pin-Pin, M=0)"
    if r == "semi_fixed":
        return "Bán ngàm (Semi-Fixed)"
    return "Ngàm cứng (Fixed-Fixed)"


def _pt_on_seg_interior(
    px: float, py: float, x1: float, y1: float, x2: float, y2: float, tol: float = 0.22
) -> bool:
    dx, dy = x2 - x1, y2 - y1
    l2 = dx * dx + dy * dy
    if l2 < 1e-6:
        return False
    t = ((px - x1) * dx + (py - y1) * dy) / l2
    if t <= 0.04 or t >= 0.96:
        return False
    cx, cy = x1 + t * dx, y1 + t * dy
    return math.hypot(px - cx, py - cy) <= tol


def build_step1_3d_fem_overlays(
    info: ProjectInfo,
    z_levels: List[float],
    only_drawn: bool = False,
) -> Dict[str, Any]:
    """Dựng tọa độ 3D cho: Khớp đầu thanh (End Release), Nút chia Sub-mesh & Tay đòn cứng Rigid Offset."""
    from ui.components.p1_overview_helpers import is_beam_story_drawn, is_column_story_drawn

    xs = [float(v) for v in info.grid.x_coords_m]
    ys = [float(v) for v in info.grid.y_coords_m]
    x_labels = list(info.grid.x_labels)
    y_labels = list(info.grid.y_labels)

    releases: List[Dict[str, Any]] = []
    submesh_nodes: List[Dict[str, Any]] = []
    rigid_offsets: List[Dict[str, Any]] = []
    sub_seen: List[Tuple[float, float, float]] = []

    def _add_submesh(px: float, py: float, pz: float, label: str) -> None:
        for sx, sy, sz in sub_seen:
            if abs(sz - pz) < 0.05 and math.hypot(sx - px, sy - py) < 0.16:
                return
        sub_seen.append((px, py, pz))
        submesh_nodes.append({"x": round(px, 3), "y": round(py, 3), "z": round(pz, 3), "label": label})

    for s_idx, st_cfg in enumerate(info.stories):
        z_top = float(z_levels[s_idx + 1])
        beams_on = (not only_drawn) or is_beam_story_drawn(info, s_idx)
        cols_on = (not only_drawn) or is_column_story_drawn(info, s_idx)

        if beams_on:
            main_segs: List[Tuple[str, float, float, float, float]] = []
            sec_items: List[Tuple[Any, Dict[str, Any], str]] = []
            for bm in st_cfg.beams:
                if not getattr(bm, "active", True):
                    continue
                pl = resolve_beam_placement(
                    info,
                    float(bm.x1_m),
                    float(bm.y1_m),
                    float(bm.x2_m),
                    float(bm.y2_m),
                    b_mm=int(bm.b_mm),
                    position_role=str(getattr(bm, "position_role", "") or ""),
                    is_secondary=bool(getattr(bm, "is_secondary", False)),
                )
                sub_t = classify_story_beam_subtype(bm)
                if sub_t == "main":
                    main_segs.append((str(bm.label or bm.beam_id), float(pl["x1_m"]), float(pl["y1_m"]), float(pl["x2_m"]), float(pl["y2_m"])))
                    if bool(getattr(info, "use_eccentric_fem_coords", False)):
                        ori = str(pl.get("orientation", "X"))
                        if ori == "X":
                            gy = min(ys, key=lambda v: abs(v - float(bm.y1_m)))
                            if abs(float(pl["y1_m"]) - gy) > 0.01:
                                mx = 0.5 * (float(pl["x1_m"]) + float(pl["x2_m"]))
                                rigid_offsets.append(
                                    {
                                        "x0": round(mx, 3), "y0": round(gy, 3), "z0": round(z_top, 3),
                                        "x1": round(mx, 3), "y1": round(float(pl["y1_m"]), 3), "z1": round(z_top, 3),
                                        "label": f"Offset {bm.label}: ey={round((float(pl['y1_m'])-gy)*1000)}mm",
                                    }
                                )
                        else:
                            gx = min(xs, key=lambda v: abs(v - float(bm.x1_m)))
                            if abs(float(pl["x1_m"]) - gx) > 0.01:
                                my = 0.5 * (float(pl["y1_m"]) + float(pl["y2_m"]))
                                rigid_offsets.append(
                                    {
                                        "x0": round(gx, 3), "y0": round(my, 3), "z0": round(z_top, 3),
                                        "x1": round(float(pl["x1_m"]), 3), "y1": round(my, 3), "z1": round(z_top, 3),
                                        "label": f"Offset {bm.label}: ex={round((float(pl['x1_m'])-gx)*1000)}mm",
                                    }
                                )
                else:
                    sec_items.append((bm, pl, sub_t))

            for bm, pl, sub_t in sec_items:
                x1, y1, x2, y2 = float(pl["x1_m"]), float(pl["y1_m"]), float(pl["x2_m"]), float(pl["y2_m"])
                seg_l = math.hypot(x2 - x1, y2 - y1)
                if seg_l < 0.15:
                    continue
                z_mid = round(z_top - max(0.10, float(bm.h_mm) / 2000.0), 3)
                rel = str(getattr(bm, "end_release", "semi_fixed") or "semi_fixed").strip().lower()
                if sub_t != "console" and rel in ("pin_pin", "semi_fixed"):
                    inset = min(0.18, 0.14 * seg_l)
                    ux, uy = (x2 - x1) / seg_l, (y2 - y1) / seg_l
                    for ex_p, ey_p in ((x1 + ux * inset, y1 + uy * inset), (x2 - ux * inset, y2 - uy * inset)):
                        releases.append(
                            {
                                "x": round(ex_p, 3),
                                "y": round(ey_p, 3),
                                "z": z_mid,
                                "kind": rel,
                                "label": f"{bm.label}: {format_end_release_vn(rel, sub_t)}",
                            }
                        )
                for ex_p, ey_p in ((x1, y1), (x2, y2)):
                    for m_lbl, mx1, my1, mx2, my2 in main_segs:
                        if _pt_on_seg_interior(ex_p, ey_p, mx1, my1, mx2, my2):
                            _add_submesh(ex_p, ey_p, z_top, f"Sub-mesh {bm.label} → {m_lbl}")
                            break

        if cols_on:
            for iy, yl in enumerate(y_labels):
                for ix, xl in enumerate(x_labels):
                    ax = make_column_axis_id(xl, yl)
                    if hasattr(info, "is_column_active") and not info.is_column_active(ax, story_index=s_idx):
                        continue
                    cb, ch = info.get_column_section_mm(st_cfg, ax)
                    pl_c = resolve_column_placement(info, ax, int(cb), int(ch), use_eccentric=True)
                    ex_m = float(pl_c["x_center_m"]) - xs[ix]
                    ey_m = float(pl_c["y_center_m"]) - ys[iy]
                    if math.hypot(ex_m, ey_m) > 0.01:
                        rigid_offsets.append(
                            {
                                "x0": round(xs[ix], 3), "y0": round(ys[iy], 3), "z0": z_top,
                                "x1": round(float(pl_c["x_center_m"]), 3), "y1": round(float(pl_c["y_center_m"]), 3), "z1": z_top,
                                "label": f"Rigid Offset C{ax} ({st_cfg.name}): e=({round(ex_m*1000)}, {round(ey_m*1000)})mm",
                            }
                        )

    return {
        "releases": releases,
        "submesh_nodes": submesh_nodes,
        "rigid_offsets": rigid_offsets,
    }
