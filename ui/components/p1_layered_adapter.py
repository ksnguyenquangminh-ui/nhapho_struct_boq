"""
ui/components/p1_layered_adapter.py
Cầu nối trích xuất dữ liệu từ ProjectInfo sang bản vẽ 2D tách lớp (layered_plan_2d.py)
và tạo payload đồng bộ (Dirty Check) cho từng sub-tab của Bước 1.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple
import plotly.graph_objects as go

from models.project_model import ProjectInfo, make_column_axis_id, make_slab_panel_id
from models.substructure_model import get_or_sync_substructure_config
from utils.layered_plan_2d import plot_layered_story_plan


def _cum_coords(spans: List[float]) -> List[float]:
    coords = [0.0]
    acc = 0.0
    for s in spans:
        acc += float(s)
        coords.append(round(acc, 6))
    return coords


def build_layered_plan_for_subtab(
    info: ProjectInfo,
    story_index: int,
    subtab_id: str,
    floor_label: str,
    pv_beam_dims: Optional[Dict[str, Tuple[int, int]]] = None,
    pv_col_dims: Optional[Dict[str, Tuple[int, int]]] = None,
    pv_bay_h: Optional[Dict[str, int]] = None,
    pv_cant_h: Optional[Dict[str, int]] = None,
    highlight_stairwell: bool = False,
    height: int = 560,
) -> go.Figure:
    """Chuyển đổi dữ liệu của tầng hiện hành sang bản vẽ 2D tách lớp đúng cho từng sub-tab."""
    mode_map = {
        "col": "column_only",
        "beam": "beam_only",
        "slab": "slab_only",
        "stair": "stair_only",
    }
    view_mode = mode_map.get(subtab_id, "beam_only")

    grid = info.grid
    story = info.stories[max(0, min(story_index, len(info.stories) - 1))]
    xs = _cum_coords(list(grid.x_spans_m))
    ys = _cum_coords(list(grid.y_spans_m))

    pv_beam_dims = pv_beam_dims or {}
    pv_col_dims = pv_col_dims or {}
    pv_bay_h = pv_bay_h or {}
    pv_cant_h = pv_cant_h or {}

    # 1. Danh sách Cột
    columns: List[Dict[str, Any]] = []
    def_cb = int(getattr(info.preliminary, "col_b_mm", 200) or 200)
    def_ch = int(getattr(info.preliminary, "col_h_mm", 300) or 300)
    col_secs = getattr(story, "column_sections", {}) or {}
    for ix, xl in enumerate(grid.x_labels):
        for iy, yl in enumerate(grid.y_labels):
            ax = make_column_axis_id(xl, yl)
            if ax in pv_col_dims:
                cb, ch = pv_col_dims[ax]
            elif ax in col_secs and isinstance(col_secs[ax], (tuple, list)) and len(col_secs[ax]) >= 2:
                cb, ch = int(col_secs[ax][0]), int(col_secs[ax][1])
            else:
                cb, ch = def_cb, def_ch
            columns.append(
                {
                    "name": f"C-{ax}",
                    "x_m": xs[ix],
                    "y_m": ys[iy],
                    "b_mm": int(cb),
                    "h_mm": int(ch),
                }
            )

    # 2. Danh sách Dầm (chỉ lấy dầm đang active của tầng 2 -> mái)
    beams: List[Dict[str, Any]] = []
    for bm in getattr(story, "beams", []) or []:
        if not getattr(bm, "active", True):
            continue
        bb, bh = pv_beam_dims.get(bm.beam_id, (int(bm.b_mm), int(bm.h_mm)))
        beams.append(
            {
                "name": str(bm.label or bm.beam_id),
                "x1_m": float(bm.x1_m),
                "y1_m": float(bm.y1_m),
                "x2_m": float(bm.x2_m),
                "y2_m": float(bm.y2_m),
                "b_mm": int(bb),
                "h_mm": int(bh),
            }
        )

    # 3. Danh sách Ô sàn & Ban công
    slabs: List[Dict[str, Any]] = []
    m_c, r_c = 0, 0
    def_hs = int(getattr(info.preliminary, "slab_h_mm", 120) or 120)
    for ix in range(len(grid.x_spans_m)):
        for iy in range(len(grid.y_spans_m)):
            kb = f"{ix}-{iy}"
            md = info.get_bay_mode(story, ix, iy)
            if md in ("Trống", "Cầu thang"):
                continue
            if md == "Sân thượng":
                r_c += 1
                sname = make_slab_panel_id(md, r_c)
            else:
                m_c += 1
                sname = make_slab_panel_id(md, m_c)
            hs_val = int(pv_bay_h.get(kb, story.bay_thickness_mm.get(kb, def_hs)))
            slabs.append(
                {
                    "name": sname,
                    "x0_m": xs[ix],
                    "y0_m": ys[iy],
                    "x1_m": xs[ix + 1],
                    "y1_m": ys[iy + 1],
                    "thickness_mm": hs_val,
                    "is_balcony": False,
                }
            )

    front_c = float(getattr(story, "front_cantilever_m", 0.0) or 0.0)
    if front_c > 1e-4:
        slabs.append(
            {
                "name": "BC-Trước",
                "x0_m": xs[0],
                "y0_m": ys[0] - front_c,
                "x1_m": xs[-1],
                "y1_m": ys[0],
                "thickness_mm": int(pv_cant_h.get("front", getattr(story, "front_cantilever_h_mm", def_hs) or def_hs)),
                "is_balcony": True,
            }
        )
    rear_c = float(getattr(story, "rear_cantilever_m", 0.0) or 0.0)
    if rear_c > 1e-4:
        slabs.append(
            {
                "name": "BC-Sau",
                "x0_m": xs[0],
                "y0_m": ys[-1],
                "x1_m": xs[-1],
                "y1_m": ys[-1] + rear_c,
                "thickness_mm": int(pv_cant_h.get("rear", getattr(story, "rear_cantilever_h_mm", def_hs) or def_hs)),
                "is_balcony": True,
            }
        )

    # 4. Thông số Ô Cầu thang (chỉ hiện nếu đang bật và thuộc phạm vi tầng)
    stair_dict: Optional[Dict[str, Any]] = None
    sw = getattr(info, "stairwell", None)
    if (
        sw is not None
        and bool(getattr(sw, "enabled", False))
        and int(sw.start_story_index) <= story_index <= int(sw.end_story_index)
    ):
        bix = max(0, min(int(sw.bay_ix), len(grid.x_spans_m) - 1))
        biy = max(0, min(int(sw.bay_iy), len(grid.y_spans_m) - 1))
        bx0, bx1 = xs[bix], xs[bix + 1]
        by0, by1 = ys[biy], ys[biy + 1]
        if bool(getattr(sw, "full_bay", True)):
            sx0, sy0, sx1, sy1 = bx0, by0, bx1, by1
        else:
            w_m = min(float(getattr(sw, "width_m", 2.4) or 2.4), bx1 - bx0)
            l_m = min(float(getattr(sw, "length_m", 4.0) or 4.0), by1 - by0)
            anc = str(getattr(sw, "anchor", "Trái") or "Trái")
            if anc == "Phải":
                sx0, sx1 = bx1 - w_m, bx1
                sy0, sy1 = by0, by0 + l_m
            elif anc == "Trên":
                sx0, sx1 = bx0, bx0 + w_m
                sy0, sy1 = by1 - l_m, by1
            elif anc == "Dưới":
                sx0, sx1 = bx0, bx0 + w_m
                sy0, sy1 = by0, by0 + l_m
            else:
                sx0, sx1 = bx0, bx0 + w_m
                sy0, sy1 = by0, by0 + l_m

        stair_dict = {
            "name": f"CẦU THANG ({getattr(sw, 'stair_type_code', '2_ve_chu_U')})",
            "stair_type_code": str(getattr(sw, "stair_type_code", "2_ve_chu_U") or "2_ve_chu_U"),
            "span_direction": str(getattr(sw, "span_direction", "Y") or "Y"),
            "x0_m": sx0,
            "y0_m": sy0,
            "x1_m": sx1,
            "y1_m": sy1,
            "thickness_mm": int(getattr(sw, "waist_mm", 130) or 130),
            "num_steps": int(getattr(sw, "num_steps", 21) or 21),
            "tread_mm": float(getattr(sw, "tread_mm", 260.0) or 260.0),
            "flight_width_m": float(getattr(sw, "flight_width_m", 1.1) or 1.1),
            "flight_width_mm": int(round(float(getattr(sw, "flight_width_m", 1.1) or 1.1) * 1000)),
            "landing_width_m": float(getattr(sw, "landing_width_m", 1.1) or 1.1),
            "landing_beam_h_mm": int(getattr(sw, "landing_beam_h_mm", 300) or 300),
            "flight1_steps": int(getattr(sw, "flight1_steps", 12) or 12),
            "middle_flight_steps": int(getattr(sw, "middle_flight_steps", 3) or 3),
            "highlight": bool(highlight_stairwell),
        }

    return plot_layered_story_plan(
        view_mode=view_mode,
        x_spans=list(grid.x_spans_m),
        y_spans=list(grid.y_spans_m),
        columns=columns,
        beams=beams,
        slabs=slabs,
        stair=stair_dict,
        floor_label=floor_label,
        x_labels=list(grid.x_labels),
        y_labels=list(grid.y_labels),
        height=height,
    )


def build_subtab_payload(
    subtab_id: str,
    info: ProjectInfo,
    draft: Dict[str, Tuple[int, int]],
    all_detailed: List[Any],
    k_ecc: float,
) -> Dict[str, Any]:
    """Tạo chữ ký dữ liệu chuẩn cho từng sub-tab (col/beam/slab/stair/substructure/overview_3d)."""
    mat_sig = {
        "c": info.materials.concrete_grade,
        "m": info.materials.main_rebar_grade,
        "s": info.materials.slab_rebar_grade,
        "st": info.materials.stirrup_rebar_grade,
    }

    if subtab_id == "col":
        col_draft = {el.uid: draft.get(el.uid) for el in all_detailed if el.category == "Cột"}
        return {
            "mat": mat_sig,
            "k_ecc": round(float(k_ecc), 3),
            "col_draft": col_draft,
            "story_cols": [getattr(s, "column_sections", {}) for s in info.stories],
        }

    if subtab_id == "beam":
        beam_draft = {el.uid: draft.get(el.uid) for el in all_detailed if el.category == "Dầm"}
        story_beams = [
            [(b.beam_id, b.label, bool(b.active), int(b.b_mm), int(b.h_mm), bool(b.is_secondary)) for b in s.beams]
            for s in info.stories
        ]
        return {"mat": mat_sig, "beam_draft": beam_draft, "story_beams": story_beams}

    if subtab_id == "slab":
        slab_draft = {el.uid: draft.get(el.uid) for el in all_detailed if el.category == "Sàn & Ban công"}
        story_slabs = [
            {
                "modes": s.bay_modes,
                "h": s.bay_thickness_mm,
                "fc": float(getattr(s, "front_cantilever_m", 0.0) or 0.0),
                "rc": float(getattr(s, "rear_cantilever_m", 0.0) or 0.0),
                "fch": int(getattr(s, "front_cantilever_h_mm", 120) or 120),
                "rch": int(getattr(s, "rear_cantilever_h_mm", 120) or 120),
            }
            for s in info.stories
        ]
        from ui.components.p1_ground_slab import get_or_sync_ground_slab
        return {
            "mat": mat_sig,
            "ground_slab": get_or_sync_ground_slab(info),
            "slab_draft": slab_draft,
            "story_slabs": story_slabs,
        }

    if subtab_id == "stair":
        sw = info.stairwell
        return {
            "enabled": bool(sw.enabled),
            "type": str(getattr(sw, "stair_type_code", "")),
            "bay": (int(sw.bay_ix), int(sw.bay_iy), bool(sw.full_bay)),
            "dims": (
                float(sw.width_m),
                float(sw.length_m),
                str(sw.anchor),
                str(sw.span_direction),
                int(sw.start_story_index),
                int(sw.end_story_index),
                int(sw.num_steps),
                float(sw.tread_mm),
                int(sw.waist_mm),
                float(sw.flight_width_m),
                float(sw.landing_width_m),
                int(sw.landing_beam_h_mm),
            ),
        }

    if subtab_id == "substructure":
        fnd_draft = {el.uid: draft.get(el.uid) for el in all_detailed if el.category == "Móng"}
        sub_cfg = get_or_sync_substructure_config(info)
        soil = info.soil
        return {
            "mat": mat_sig,
            "fnd_type": str(getattr(soil, "foundation_type", "")),
            "neck_h": float(getattr(soil, "foundation_neck_height_m", 0.0) or 0.0),
            "wall_load": float(getattr(soil, "tie_beam_wall_load_kN_m", 0.0) or 0.0),
            "fnd_draft": fnd_draft,
            "sub_v2": sub_cfg.to_dict(),
        }

    # overview_3d: toàn bộ cấu kiện + phần ngầm + cầu thang
    sub_cfg = get_or_sync_substructure_config(info)
    return {
        "mat": mat_sig,
        "draft": {el.uid: draft.get(el.uid) for el in all_detailed},
        "sub_v2": sub_cfg.to_dict(),
        "stair_enabled": bool(info.stairwell.enabled),
        "ground_slab": getattr(info.soil, "foundation_layout", {}).get("ground_floor_slab") if isinstance(getattr(info.soil, "foundation_layout", None), dict) else None,
    }
