"""Các hàm nền bảng màu CAD, đường kích thước, ký hiệu cao độ và tra cứu ô sàn/dầm cho bản vẽ thép 2D."""

import math
import re
from typing import Any, Dict, List, Optional, Tuple


from core.design.rebar_user_check import parse_mesh_label
from models.project_model import ProjectInfo, get_story_slab_level_name, make_slab_panel_id


def _palette(dark_bg: bool) -> Dict[str, str]:
    if dark_bg:
        return {
            "bg": "#0d1512",
            "txt": "#e2e8f0",
            "dim": "#94a3b8",
            "conc_fill": "rgba(148, 163, 184, 0.14)",
            "conc_line": "#cbd5e1",
            "lean_fill": "rgba(100, 116, 139, 0.25)",
            "main_bar": "#f87171",
            "extra_bar": "#38bdf8",
            "stirrup": "#4ade80",
            "grid": "rgba(148, 163, 184, 0.38)",
            "bubble_bg": "#1d4ed8",
            "bubble_txt": "#ffffff",
            "label_bg": "rgba(15, 23, 42, 0.82)",
            "pile_fill": "rgba(250, 204, 21, 0.22)",
            "pile_line": "#facc15",
            "warn": "#fbbf24",
        }
    return {
        "bg": "#ffffff",
        "txt": "#0f172a",
        "dim": "#475569",
        "conc_fill": "rgba(226, 232, 240, 0.55)",
        "conc_line": "#1e293b",
        "lean_fill": "rgba(203, 213, 225, 0.70)",
        "main_bar": "#dc2626",
        "extra_bar": "#2563eb",
        "stirrup": "#15803d",
        "grid": "rgba(100, 116, 139, 0.40)",
        "bubble_bg": "#1d4ed8",
        "bubble_txt": "#ffffff",
        "label_bg": "rgba(255, 255, 255, 0.88)",
        "pile_fill": "rgba(217, 119, 6, 0.16)",
        "pile_line": "#b45309",
        "warn": "#b45309",
    }


def _extract_col_neck(label: str, default_b: int = 250, default_h: int = 250) -> Tuple[int, int]:
    m = re.search(r"(\d+)\s*[×xX]\s*(\d+)", str(label or ""))
    if m:
        return int(m.group(1)), int(m.group(2))
    return default_b, default_h


def _append_cad_dim_h(
    shapes: List[Dict[str, Any]],
    annots: List[Dict[str, Any]],
    x0: float,
    x1: float,
    y_dim: float,
    y_ref: float,
    text: str,
    color: str,
    tick: float = 0.055,
    font_size: float = 9.2,
) -> None:
    """Thêm đường kích thước ngang chuẩn CAD (2 đường gióng + gạch chéo 45° + số mm)."""
    if abs(x1 - x0) <= 1e-4:
        return
    ext = tick * 1.15 if y_dim >= y_ref else -tick * 1.15
    for sx0, sy0, sx1, sy1 in (
        (x0, y_ref, x0, y_dim + ext),
        (x1, y_ref, x1, y_dim + ext),
        (x0 - tick, y_dim, x1 + tick, y_dim),
        (x0 - tick * 0.65, y_dim - tick * 0.65, x0 + tick * 0.65, y_dim + tick * 0.65),
        (x1 - tick * 0.65, y_dim - tick * 0.65, x1 + tick * 0.65, y_dim + tick * 0.65),
    ):
        shapes.append(dict(type="line", x0=sx0, y0=sy0, x1=sx1, y1=sy1, line=dict(color=color, width=1.05)))
    annots.append(
        dict(
            x=0.5 * (x0 + x1),
            y=y_dim + (tick * 1.25 if y_dim >= y_ref else -tick * 1.35),
            text=f"<b>{text}</b>",
            showarrow=False,
            font=dict(size=font_size, color=color),
        )
    )


def _append_cad_dim_v(
    shapes: List[Dict[str, Any]],
    annots: List[Dict[str, Any]],
    y0: float,
    y1: float,
    x_dim: float,
    x_ref: float,
    text: str,
    color: str,
    tick: float = 0.055,
    font_size: float = 9.2,
) -> None:
    """Thêm đường kích thước đứng chuẩn CAD (2 đường gióng + gạch chéo 45° + số mm)."""
    if abs(y1 - y0) <= 1e-4:
        return
    ext = tick * 1.15 if x_dim >= x_ref else -tick * 1.15
    for sx0, sy0, sx1, sy1 in (
        (x_ref, y0, x_dim + ext, y0),
        (x_ref, y1, x_dim + ext, y1),
        (x_dim, y0 - tick, x_dim, y1 + tick),
        (x_dim - tick * 0.65, y0 - tick * 0.65, x_dim + tick * 0.65, y0 + tick * 0.65),
        (x_dim - tick * 0.65, y1 - tick * 0.65, x_dim + tick * 0.65, y1 + tick * 0.65),
    ):
        shapes.append(dict(type="line", x0=sx0, y0=sy0, x1=sx1, y1=sy1, line=dict(color=color, width=1.05)))
    annots.append(
        dict(
            x=x_dim + (tick * 1.55 if x_dim >= x_ref else -tick * 1.55),
            y=0.5 * (y0 + y1),
            text=f"<b>{text}</b>",
            textangle=-90,
            showarrow=False,
            font=dict(size=font_size, color=color),
        )
    )


def _append_cad_level_mark(
    shapes: List[Dict[str, Any]],
    annots: List[Dict[str, Any]],
    x: float,
    y: float,
    elev_text: str,
    color: str,
    size: float = 0.09,
) -> None:
    """Ký hiệu cao độ tam giác chuẩn bản vẽ TCVN (VD: ±0.000, -1.500)."""
    shapes.append(
        dict(
            type="path",
            path=f"M {x},{y} L {x - size * 0.7},{y + size} L {x + size * 0.7},{y + size} Z",
            line=dict(color=color, width=1.2),
            fillcolor=color,
        )
    )
    shapes.append(
        dict(type="line", x0=x - size * 0.7, y0=y + size, x1=x + size * 3.8, y1=y + size, line=dict(color=color, width=1.1))
    )
    annots.append(
        dict(
            x=x + size * 0.9,
            y=y + size * 1.55,
            text=f"<b>{elev_text}</b>",
            xanchor="left",
            showarrow=False,
            font=dict(size=8.8, color=color),
        )
    )


def _round_up_50_mm(val_m: float, min_mm: int = 600) -> int:
    """Làm tròn chiều dài vươn thép mũ theo bội số 50 mm chuẩn bản vẽ thi công TCVN."""
    raw_mm = max(float(min_mm), float(val_m) * 1000.0)
    return int(math.ceil(raw_mm / 50.0) * 50)


def _lookup_story_beam_dims_mm(
    info: ProjectInfo,
    story: Any,
    direction: str,
    axis_idx: int,
) -> Tuple[int, int]:
    """Lấy kích thước (b_mm, h_mm) thực tế của dầm tại trục theo phương X hoặc Y từ StoryBeam & info.preliminary."""
    prelim = getattr(info, "preliminary", None)
    default_b = int(
        getattr(prelim, "main_beam_b_mm", 200)
        if direction.upper() == "X"
        else getattr(prelim, "sec_beam_b_mm", 200)
    )
    default_h = int(
        getattr(prelim, "main_beam_h_mm", 400)
        if direction.upper() == "X"
        else getattr(prelim, "sec_beam_h_mm", 350)
    )

    x_coords = [0.0]
    for s in info.grid.x_spans_m:
        x_coords.append(round(x_coords[-1] + float(s), 4))
    y_coords = [0.0]
    for s in info.grid.y_spans_m:
        y_coords.append(round(y_coords[-1] + float(s), 4))

    dir_u = direction.upper()
    target_coord = (
        y_coords[axis_idx]
        if (dir_u == "X" and 0 <= axis_idx < len(y_coords))
        else (x_coords[axis_idx] if (dir_u == "Y" and 0 <= axis_idx < len(x_coords)) else None)
    )

    matched: List[Tuple[int, int]] = []
    for bm in (getattr(story, "beams", None) or []):
        if not getattr(bm, "active", True):
            continue
        x1 = float(getattr(bm, "x1_m", 0.0))
        y1 = float(getattr(bm, "y1_m", 0.0))
        x2 = float(getattr(bm, "x2_m", 0.0))
        y2 = float(getattr(bm, "y2_m", 0.0))
        is_x_beam = abs(y1 - y2) < 1e-3 and abs(x2 - x1) > 1e-3
        is_y_beam = abs(x1 - x2) < 1e-3 and abs(y2 - y1) > 1e-3
        hit = False
        if target_coord is not None:
            if dir_u == "X" and is_x_beam and abs(y1 - target_coord) < 0.06:
                hit = True
            elif dir_u == "Y" and is_y_beam and abs(x1 - target_coord) < 0.06:
                hit = True
        if hit:
            bw = int(getattr(bm, "b_mm", default_b) or default_b)
            bh = int(getattr(bm, "h_mm", default_h) or default_h)
            if bw > 0 and bh > 0:
                matched.append((bw, bh))

    if matched:
        return max(m[0] for m in matched), max(m[1] for m in matched)
    return default_b, default_h


def _append_axis_circle(
    shapes: List[Dict[str, Any]],
    annots: List[Dict[str, Any]],
    cx: float,
    cy: float,
    label: str,
    p: Dict[str, str],
    rx: float = 0.24,
    ry: Optional[float] = None,
    font_size: float = 10.0,
) -> None:
    """Vẽ vòng tròn ký hiệu trục chuẩn bản vẽ AutoCAD TCVN."""
    ry_v = rx if ry is None else ry
    shapes.append(
        dict(
            type="circle",
            x0=cx - rx,
            y0=cy - ry_v,
            x1=cx + rx,
            y1=cy + ry_v,
            line=dict(color=p["conc_line"], width=1.25),
            fillcolor=p["bubble_bg"],
        )
    )
    annots.append(
        dict(
            x=cx,
            y=cy,
            text=f"<b>{label}</b>",
            showarrow=False,
            font=dict(size=font_size, color=p["bubble_txt"]),
        )
    )


def _extract_slab_panels_map(
    info: ProjectInfo,
    slab_results: List[Dict[str, Any]],
    s_idx: int,
) -> Tuple[str, Dict[Tuple[int, int], Dict[str, Any]], Dict[str, Dict[str, Any]]]:
    """Chuẩn hóa ánh xạ kết quả thiết kế từng ô sàn (ix, iy) + ban công cho tầng s_idx."""
    story = info.stories[s_idx]
    slab_lvl_name = get_story_slab_level_name(info.stories, s_idx)
    res_map: Dict[str, Dict[str, Any]] = {}
    for r in slab_results or []:
        if r.get("story_name") == slab_lvl_name:
            res_map[str(r.get("panel_id", ""))] = r
    if not res_map:
        for r in slab_results or []:
            if r.get("story_name") == story.name:
                res_map[str(r.get("panel_id", ""))] = r

    x_spans = list(info.grid.x_spans_m)
    y_spans = list(info.grid.y_spans_m)
    bay_map: Dict[Tuple[int, int], Dict[str, Any]] = {}
    main_cnt, roof_cnt = 0, 0
    for ix, lx in enumerate(x_spans):
        for iy, ly in enumerate(y_spans):
            mode = info.get_bay_mode(story, ix, iy)
            sw_geom = info.analyze_bay_stairwell_geometry(s_idx, ix, iy)
            sw_rect = sw_geom["sw_rect"]
            if sw_geom["is_full_opening"] or float(sw_geom["net_area_m2"]) <= 1e-6:
                bay_map[(ix, iy)] = {
                    "has_slab": False,
                    "mode": mode,
                    "sw_rect": sw_rect,
                    "rem_rect": None,
                    "is_strip_cut": False,
                    "free_edges": [],
                    "design_lx_m": 0.0,
                    "design_ly_m": 0.0,
                    "panel_id": "",
                    "h_mm": 0,
                }
                continue

            if mode == "Sân thượng":
                roof_cnt += 1
                pid = make_slab_panel_id(mode, roof_cnt)
            else:
                main_cnt += 1
                pid = make_slab_panel_id(mode, main_cnt)

            rec = res_map.get(pid)
            bs_lbl = rec["bot_short"]["label"] if rec else "Ø10a150"
            bl_lbl = rec["bot_long"]["label"] if rec else "Ø10a200"
            ts_lbl = rec["top_short"]["label"] if rec else "Ø10a150"
            tl_lbl = rec["top_long"]["label"] if rec else "Ø10a200"
            h_s = int(rec["thickness_mm"]) if rec else int(info.get_bay_thickness_mm(story, ix, iy))
            des_lx = float(rec.get("lx_m", sw_geom["design_lx_m"])) if rec else float(sw_geom["design_lx_m"])
            des_ly = float(rec.get("ly_m", sw_geom["design_ly_m"])) if rec else float(sw_geom["design_ly_m"])
            x_is_short = des_lx <= des_ly
            bay_map[(ix, iy)] = {
                "has_slab": True,
                "mode": mode,
                "sw_rect": sw_rect,
                "rem_rect": sw_geom["rem_rect"],
                "is_strip_cut": bool(sw_geom["is_strip_cut"]),
                "free_edges": list(sw_geom["free_edges"]),
                "design_lx_m": des_lx,
                "design_ly_m": des_ly,
                "panel_id": pid,
                "h_mm": h_s,
                "x_is_short": x_is_short,
                "bot_x": bs_lbl if x_is_short else bl_lbl,
                "bot_y": bl_lbl if x_is_short else bs_lbl,
                "top_x": ts_lbl if x_is_short else tl_lbl,
                "top_y": tl_lbl if x_is_short else ts_lbl,
                "top_x_as": float((rec["top_short"] if x_is_short else rec["top_long"]).get("As_prov_mm2_m", 0.0)) if rec else 0.0,
                "top_y_as": float((rec["top_long"] if x_is_short else rec["top_short"]).get("As_prov_mm2_m", 0.0)) if rec else 0.0,
                "rec": rec,
            }
    return slab_lvl_name, bay_map, res_map


def _pick_stronger_rebar_label(lbl_a: str, as_a: float, lbl_b: str, as_b: float) -> str:
    """Chọn nhãn thép mũ gối giữa lớn hơn giữa 2 ô sàn kề nhau."""
    if as_a > 0.0 or as_b > 0.0:
        return lbl_a if as_a >= as_b else lbl_b
    try:
        da, sa = parse_mesh_label(lbl_a)
        db, sb = parse_mesh_label(lbl_b)
        area_a = (math.pi * da * da / 4.0) * (1000.0 / max(sa, 50.0))
        area_b = (math.pi * db * db / 4.0) * (1000.0 / max(sb, 50.0))
        return lbl_a if area_a >= area_b else lbl_b
    except Exception:
        return lbl_a or lbl_b
