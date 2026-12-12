"""Lõi Khung Bản vẽ Hợp nhất & Quản lý Layer chuẩn CAD/Revit (Đợt 108A).

Thuần Python (0 import streamlit, 0 import ui):
- Một nguồn giải tọa độ hình học duy nhất (SSOT) cho Cột, Dầm/Đà kiềng/Giằng móng, Sàn, Tường, Cầu thang & Phần ngầm.
- Loại bỏ hoàn toàn hiện tượng lệch mép Đà kiềng / Dầm / Cột giữa Tab 1 → Tab 6 và Tab Sơ bộ toàn nhà.
- Ma trận Layer chuẩn 3 cấp: EDIT (vẽ/sửa/xóa), REF / REF_DASHED (hiển thị tham chiếu, khóa sửa, vẫn bắt OSNAP), OFF (ẩn).
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Tuple

from core.geometry.layout_resolver import (
    BEAM_POS_INNER,
    BEAM_POS_OPTIONS,
    infer_default_beam_position_role,
    resolve_beam_placement,
)

CAD_LAYER_ORDER: Tuple[str, ...] = (
    "foundations",
    "slabs",
    "beams",
    "columns",
    "walls",
    "stairs",
)

CAD_LAYER_LABELS: Dict[str, str] = {
    "foundations": "Móng & Giằng móng",
    "slabs": "Sàn & Lỗ mở",
    "beams": "Dầm / Đà kiềng",
    "columns": "Cột / Cổ cột",
    "walls": "Tường & Vách ngăn",
    "stairs": "Cầu thang & Thang máy",
}

# Ma trận hiển thị & quyền chỉnh sửa mặc định theo từng Tab (EDIT / REF / REF_DASHED / VIEW / OFF)
LAYER_MATRIX_BY_MODE: Dict[str, Dict[str, str]] = {
    "columns": {
        "foundations": "OFF",
        "slabs": "OFF",
        "beams": "OFF",
        "columns": "EDIT",
        "walls": "OFF",
        "stairs": "OFF",
    },
    "beams": {
        "foundations": "OFF",
        "slabs": "OFF",
        "beams": "EDIT",
        "columns": "REF",
        "walls": "OFF",
        "stairs": "OFF",
    },
    "slabs": {
        "foundations": "OFF",
        "slabs": "EDIT",
        "beams": "REF_DASHED",
        "columns": "REF",
        "walls": "OFF",
        "stairs": "REF",
    },
    "walls": {
        "foundations": "OFF",
        "slabs": "REF",
        "beams": "REF_DASHED",
        "columns": "REF",
        "walls": "EDIT",
        "stairs": "REF",
    },
    "stairs": {
        "foundations": "OFF",
        "slabs": "REF",
        "beams": "REF_DASHED",
        "columns": "REF",
        "walls": "OFF",
        "stairs": "EDIT",
    },
    "substructure": {
        "foundations": "EDIT",
        "slabs": "OFF",
        "beams": "REF_DASHED",
        "columns": "REF",
        "walls": "OFF",
        "stairs": "OFF",
    },
    "overview": {
        "foundations": "VIEW",
        "slabs": "VIEW",
        "beams": "VIEW",
        "columns": "VIEW",
        "walls": "VIEW",
        "stairs": "VIEW",
    },
}


def get_layer_matrix_for_mode(mode: str, story_index: int = 0) -> Dict[str, Dict[str, Any]]:
    """Trả về cấu hình đầy đủ (state, visible, editable, dashed, label) của từng Layer theo mode."""
    m_key = str(mode or "overview").strip().lower()
    raw = LAYER_MATRIX_BY_MODE.get(m_key, LAYER_MATRIX_BY_MODE["overview"])
    out: Dict[str, Dict[str, Any]] = {}
    for lyr in CAD_LAYER_ORDER:
        st = raw.get(lyr, "OFF")
        if m_key == "overview" and lyr == "foundations" and int(story_index) >= 0:
            st = "OFF"
        out[lyr] = {
            "layer": lyr,
            "label": CAD_LAYER_LABELS[lyr],
            "state": st,
            "visible": st != "OFF",
            "editable": st == "EDIT",
            "dashed": st == "REF_DASHED",
            "reference": st in ("REF", "REF_DASHED"),
        }
    return out


def resolve_plinth_position_role(info: Any, pb: Any) -> str:
    """Chuẩn hóa vai trò biên/giữa cho 1 đoạn Đà kiềng hoặc Giằng móng (khớp 100% với Tab 2 Đà kiềng)."""
    pm = str(getattr(pb, "position_mode", "auto") or "auto")
    if pm == "inner":
        return BEAM_POS_INNER
    if pm in ("edge", "edge_flip"):
        return "Dầm biên"
    seg_id = str(getattr(pb, "segment_id", "") or getattr(pb, "pair_id", "") or "")
    return infer_default_beam_position_role(
        info,
        float(pb.x1_m), float(pb.y1_m), float(pb.x2_m), float(pb.y2_m),
        is_secondary=seg_id.startswith("DK-CAD-"),
    )


def resolve_unified_plinth_beam_geometry(info: Any, pb: Any) -> Dict[str, Any]:
    """Giải tọa độ thực (đã ép mép cột chuẩn) cho 1 đoạn Đà kiềng / Giằng móng — nguồn duy nhất cho mọi Tab."""
    seg_id = str(getattr(pb, "segment_id", "") or getattr(pb, "pair_id", "") or "")
    is_cad_extra = seg_id.startswith("DK-CAD-")
    pos_r = resolve_plinth_position_role(info, pb)
    x1_r, y1_r = float(pb.x1_m), float(pb.y1_m)
    x2_r, y2_r = float(pb.x2_m), float(pb.y2_m)
    pl = resolve_beam_placement(
        info, x1_r, y1_r, x2_r, y2_r,
        b_mm=int(getattr(pb, "b_mm", 200) or 200),
        position_role=pos_r,
        is_secondary=is_cad_extra,
    )
    l_m = round(math.hypot(x2_r - x1_r, y2_r - y1_r), 3)
    return {
        "x1_raw_m": round(x1_r, 4),
        "y1_raw_m": round(y1_r, 4),
        "x2_raw_m": round(x2_r, 4),
        "y2_raw_m": round(y2_r, 4),
        "x1_m": round(float(pl["x1_m"]), 4),
        "y1_m": round(float(pl["y1_m"]), 4),
        "x2_m": round(float(pl["x2_m"]), 4),
        "y2_m": round(float(pl["y2_m"]), 4),
        "position_role": str(pl["position_role"]),
        "dx_off_m": float(pl["dx_off_m"]),
        "dy_off_m": float(pl["dy_off_m"]),
        "orientation": str(pl["orientation"]),
        "length_m": round(l_m, 2),
        "is_secondary": is_cad_extra,
    }


def resolve_unified_story_beam_geometry(info: Any, bm: Any) -> Dict[str, Any]:
    """Giải tọa độ thực (đã ép mép cột chuẩn) cho 1 đoạn StoryBeam tầng trên — nguồn duy nhất cho mọi Tab."""
    x1_r, y1_r = float(bm.x1_m), float(bm.y1_m)
    x2_r, y2_r = float(bm.x2_m), float(bm.y2_m)
    is_sec = bool(getattr(bm, "is_secondary", False))
    pos_r = str(getattr(bm, "position_role", "") or "") or infer_default_beam_position_role(
        info, x1_r, y1_r, x2_r, y2_r, is_secondary=is_sec
    )
    if pos_r not in BEAM_POS_OPTIONS:
        pos_r = BEAM_POS_INNER
    pl = resolve_beam_placement(
        info, x1_r, y1_r, x2_r, y2_r,
        b_mm=int(getattr(bm, "b_mm", 200) or 200),
        position_role=pos_r,
        is_secondary=is_sec,
    )
    l_m = round(math.hypot(x2_r - x1_r, y2_r - y1_r), 3)
    return {
        "x1_raw_m": round(x1_r, 4),
        "y1_raw_m": round(y1_r, 4),
        "x2_raw_m": round(x2_r, 4),
        "y2_raw_m": round(y2_r, 4),
        "x1_m": round(float(pl["x1_m"]), 4),
        "y1_m": round(float(pl["y1_m"]), 4),
        "x2_m": round(float(pl["x2_m"]), 4),
        "y2_m": round(float(pl["y2_m"]), 4),
        "position_role": str(pl["position_role"]),
        "dx_off_m": float(pl["dx_off_m"]),
        "dy_off_m": float(pl["dy_off_m"]),
        "orientation": str(pl["orientation"]),
        "length_m": round(l_m, 2),
        "is_secondary": is_sec,
    }


def resolve_unified_ground_support_beams(info: Any, include_same_elev_ties: bool = True) -> List[Dict[str, Any]]:
    """Trả về danh sách dầm đỡ tại cốt ±0.000 (Đà kiềng + Giằng móng nếu cùng cốt) đã giải tọa độ ép mép cột."""
    from models.substructure_model import (
        get_or_sync_substructure_config,
        resolve_substructure_beams,
        sync_foundation_depth_with_neck,
    )

    neck_h = sync_foundation_depth_with_neck(info)
    cfg = get_or_sync_substructure_config(info)
    resolved = resolve_substructure_beams(cfg, neck_h)

    out: List[Dict[str, Any]] = []
    for pb in resolved.active_plinth_beams:
        g = resolve_unified_plinth_beam_geometry(info, pb)
        out.append(
            {
                "beam_id": str(pb.segment_id),
            "stair_beam_role": str(getattr(pb, "stair_beam_role", "") or "").strip().upper(),
                "seg_key": f"DK:{pb.segment_id}",
                "label": str(pb.name or pb.segment_id),
                "beam_type": "Đà kiềng",
                "kind": "Đà kiềng",
                "is_secondary": g["is_secondary"],
                "position_role": g["position_role"],
                "b_mm": int(pb.b_mm),
                "h_mm": int(pb.h_mm),
                "x1_m": g["x1_m"],
                "y1_m": g["y1_m"],
                "x2_m": g["x2_m"],
                "y2_m": g["y2_m"],
                "x1_raw_m": g["x1_raw_m"],
                "y1_raw_m": g["y1_raw_m"],
                "x2_raw_m": g["x2_raw_m"],
                "y2_raw_m": g["y2_raw_m"],
                "length_m": g["length_m"],
                "axis_dir": str(getattr(pb, "axis_dir", "X") or "X").upper(),
                "axis_line": str(getattr(pb, "axis_line", "") or ""),
                "node_start": str(getattr(pb, "node_start", "") or ""),
                "node_end": str(getattr(pb, "node_end", "") or ""),
            }
        )
    if include_same_elev_ties and bool(getattr(resolved, "same_elevation", False)):
        for tb in resolved.active_tie_beams:
            g = resolve_unified_plinth_beam_geometry(info, tb)
            out.append(
                {
                    "beam_id": str(tb.pair_id),
                    "seg_key": f"GM:{tb.pair_id}",
                    "label": str(tb.name or tb.pair_id),
                    "beam_type": "Giằng móng (±0.00)",
                    "kind": "Giằng móng (±0.00)",
                    "is_secondary": False,
                    "position_role": g["position_role"],
                    "b_mm": int(tb.b_mm),
                    "h_mm": int(tb.h_mm),
                    "x1_m": g["x1_m"],
                    "y1_m": g["y1_m"],
                    "x2_m": g["x2_m"],
                    "y2_m": g["y2_m"],
                    "x1_raw_m": g["x1_raw_m"],
                    "y1_raw_m": g["y1_raw_m"],
                    "x2_raw_m": g["x2_raw_m"],
                    "y2_raw_m": g["y2_raw_m"],
                    "length_m": g["length_m"],
                    "axis_dir": str(getattr(tb, "axis_dir", "X") or "X").upper(),
                    "axis_line": str(getattr(tb, "axis_line", "") or ""),
                    "node_start": str(getattr(tb, "node_start", "") or ""),
                    "node_end": str(getattr(tb, "node_end", "") or ""),
                }
            )
    return out


def resolve_unified_level_beams(info: Any, story_index: int) -> List[Dict[str, Any]]:
    """Lấy danh sách dầm đang bật đã giải tọa độ thống nhất cho cả cốt ±0.000 (-1/-2) & tầng trên (0..N-1)."""
    if int(story_index) < 0:
        return resolve_unified_ground_support_beams(info, include_same_elev_ties=True)
    stories = getattr(info, "stories", None) or []
    if not (0 <= int(story_index) < len(stories)):
        return []
    story = stories[int(story_index)]
    out: List[Dict[str, Any]] = []
    for bm in getattr(story, "beams", None) or []:
        if not getattr(bm, "active", True):
            continue
        g = resolve_unified_story_beam_geometry(info, bm)
        out.append(
            {
                "beam_id": str(bm.beam_id),
            "stair_beam_role": str(getattr(bm, "stair_beam_role", "") or "").strip().upper(),
                "label": str(bm.label),
                "beam_type": str(bm.beam_type),
                "is_secondary": bool(bm.is_secondary),
                "position_role": g["position_role"],
                "b_mm": int(bm.b_mm),
                "h_mm": int(bm.h_mm),
                "x1_m": g["x1_m"],
                "y1_m": g["y1_m"],
                "x2_m": g["x2_m"],
                "y2_m": g["y2_m"],
                "x1_raw_m": g["x1_raw_m"],
                "y1_raw_m": g["y1_raw_m"],
                "x2_raw_m": g["x2_raw_m"],
                "y2_raw_m": g["y2_raw_m"],
                "length_m": g["length_m"],
                "is_balcony_beam": str(bm.beam_id).startswith("BCBM-"),
            }
        )
    return out


def resolve_unified_level_columns(info: Any, story_index: int, mode: str = "overview") -> List[Dict[str, Any]]:
    """Lấy danh sách bbox cột thực đã giải thống nhất cho mọi Tab tại mặt bằng `story_index`."""
    from core.geometry.column_cad_sync import _get_story_active_bboxes

    s_i = int(story_index)
    has_bm = bool(getattr(getattr(info, "basement", None), "enabled", False))
    if s_i == -2:
        col_idx = -1 if has_bm else 0
    elif s_i == -1:
        col_idx = -1 if (str(mode).lower() == "columns" and has_bm) else 0
    else:
        col_idx = s_i
    return _get_story_active_bboxes(info, col_idx)


def _collect_lightweight_slabs_for_scene(info: Any, story_index: int) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """Thu thập hình học ô sàn (gồm ô con tách theo dầm & trạng thái xóa ô, sàn 4 điểm, ban công) & lỗ mở cho lớp tham chiếu REF / VIEW."""
    from core.geometry.slab_cad_sync import (
        _balcony_rect,
        get_balcony_config,
        normalize_custom_slab_dict,
        subdivide_bay_by_beams,
    )

    xs = [round(float(v), 4) for v in info.grid.x_coords_m]
    ys = [round(float(v), 4) for v in info.grid.y_coords_m]
    panels: List[Dict[str, Any]] = []
    openings: List[Dict[str, Any]] = []

    if int(story_index) == -1:
        lay = getattr(getattr(info, "soil", None), "foundation_layout", None) or {}
        gcfg = lay.get("ground_floor_slab") if isinstance(lay.get("ground_floor_slab"), dict) else {}
        bay_modes = gcfg.get("bay_modes") or {}
        bay_hs = gcfg.get("bay_thickness_mm") or {}
        sub_ov = gcfg.get("subpanel_overrides") or {}
        def_h = int(gcfg.get("default_h_mm", 100) or 100)
        sup_beams = resolve_unified_level_beams(info, -1)
        p_no = 0
        for ix in range(len(xs) - 1):
            for iy in range(len(ys) - 1):
                parent_kb = f"{ix}-{iy}"
                rects = subdivide_bay_by_beams(xs[ix], ys[iy], xs[ix + 1], ys[iy + 1], sup_beams)
                is_split = len(rects) > 1
                parent_md = str(bay_modes.get(parent_kb, "Sàn chính") or "Sàn chính")
                parent_h = int(bay_hs.get(parent_kb, def_h) or def_h)
                for sub_i, (rx0, ry0, rx1, ry1) in enumerate(rects, start=1):
                    kb = f"{parent_kb}_p{sub_i}" if is_split else parent_kb
                    ov = sub_ov.get(kb, {}) if (is_split and isinstance(sub_ov, dict)) else {}
                    md = str(ov.get("mode") if ov else parent_md) or parent_md
                    act = bool(ov.get("active", md != "Trống")) if ov else (md != "Trống")
                    if not act:
                        md = "Trống"
                    if act:
                        p_no += 1
                    panels.append(
                        {
                            "id": kb,
                            "panel_tag": f"S{p_no}" if act else "Trống",
                            "mode": md,
                            "active": act,
                            "x0_m": rx0, "y0_m": ry0, "x1_m": rx1, "y1_m": ry1,
                            "h_mm": int(ov.get("h_mm", parent_h) if ov else parent_h),
                        }
                    )
        for idx_cs, raw_cs in enumerate(gcfg.get("custom_slabs") or []):
            ncs = normalize_custom_slab_dict(raw_cs, idx_cs, default_h_mm=def_h)
            if ncs is not None and ncs.get("active", True):
                panels.append(
                    {
                        "id": ncs["id"],
                        "panel_tag": ncs["panel_tag"],
                        "mode": ncs["mode"],
                        "active": True,
                        "points": ncs["points"],
                        "x0_m": ncs["x0_m"], "y0_m": ncs["y0_m"], "x1_m": ncs["x1_m"], "y1_m": ncs["y1_m"],
                        "h_mm": ncs["h_mm"],
                    }
                )
        return panels, openings

    stories = getattr(info, "stories", None) or []
    if not (0 <= int(story_index) < len(stories)):
        return panels, openings
    st = stories[int(story_index)]
    sup_beams = resolve_unified_level_beams(info, int(story_index))
    sub_ov = getattr(st, "slab_subpanel_overrides", None) or {}
    def_h = int(getattr(getattr(info, "preliminary", None), "slab_h_mm", 120) or 120)

    p_no = 0
    for ix in range(len(xs) - 1):
        for iy in range(len(ys) - 1):
            parent_kb = f"{ix}-{iy}"
            rects = subdivide_bay_by_beams(xs[ix], ys[iy], xs[ix + 1], ys[iy + 1], sup_beams)
            is_split = len(rects) > 1
            parent_md = str(info.get_bay_mode(st, ix, iy))
            parent_h = int(info.get_bay_thickness_mm(st, ix, iy))
            for sub_i, (rx0, ry0, rx1, ry1) in enumerate(rects, start=1):
                kb = f"{parent_kb}_p{sub_i}" if is_split else parent_kb
                ov = sub_ov.get(kb, {}) if (is_split and isinstance(sub_ov, dict)) else {}
                md = str(ov.get("mode") if ov else parent_md) or parent_md
                act = bool(ov.get("active", md != "Trống")) if ov else (md != "Trống")
                if not act:
                    md = "Trống"
                if act:
                    p_no += 1
                panels.append(
                    {
                        "id": kb,
                        "panel_tag": ("THANG" if md == "Cầu thang" else (f"ST{p_no}" if md == "Sân thượng" else f"S{p_no}")) if act else "Trống",
                        "mode": md,
                        "active": act,
                        "x0_m": rx0, "y0_m": ry0, "x1_m": rx1, "y1_m": ry1,
                        "h_mm": int(ov.get("h_mm", parent_h) if ov else parent_h),
                    }
                )

    for idx_cs, raw_cs in enumerate(getattr(st, "custom_slabs", None) or []):
        ncs = normalize_custom_slab_dict(raw_cs, idx_cs, default_h_mm=def_h)
        if ncs is not None and ncs.get("active", True):
            panels.append(
                {
                    "id": ncs["id"],
                    "panel_tag": ncs["panel_tag"],
                    "mode": ncs["mode"],
                    "active": True,
                    "points": ncs["points"],
                    "x0_m": ncs["x0_m"], "y0_m": ncs["y0_m"], "x1_m": ncs["x1_m"], "y1_m": ncs["y1_m"],
                    "h_mm": ncs["h_mm"],
                }
            )

    W, L_tot = float(info.grid.total_width_m), float(info.grid.total_length_m)
    bc_specs = [
        ("BC-FRONT", float(getattr(st, "front_cantilever_m", 0.0) or 0.0), int(getattr(st, "front_cantilever_h_mm", 120) or 120), W),
        ("BC-REAR", float(getattr(st, "rear_cantilever_m", 0.0) or 0.0), int(getattr(st, "rear_cantilever_h_mm", 120) or 120), W),
        ("BC-LEFT", float(getattr(st, "left_cantilever_m", 0.0) or 0.0), int(getattr(st, "left_cantilever_h_mm", 120) or 120), L_tot),
        ("BC-RIGHT", float(getattr(st, "right_cantilever_m", 0.0) or 0.0), int(getattr(st, "right_cantilever_h_mm", 120) or 120), L_tot),
    ]
    for bc_id, v_m, h_bc, host_l in bc_specs:
        if v_m <= 0.05:
            continue
        bcfg = get_balcony_config(st, bc_id, host_l)
        x0, y0, x1, y1 = _balcony_rect(bc_id, v_m, bcfg["start_m"], bcfg["length_m"], W, L_tot)
        panels.append(
            {
                "id": bc_id, "panel_tag": bc_id, "mode": "Ban công", "active": True,
                "x0_m": x0, "y0_m": y0, "x1_m": x1, "y1_m": y1, "h_mm": h_bc,
            }
        )

    for idx_o, raw_o in enumerate(getattr(st, "slab_openings", None) or []):
        if isinstance(raw_o, dict):
            openings.append(
                {
                    "id": str(raw_o.get("id") or f"OP-{idx_o + 1}"),
                    "label": str(raw_o.get("label") or "Lỗ mở"),
                    "x0_m": round(float(raw_o.get("x0_m", 0.0) or 0.0), 3),
                    "y0_m": round(float(raw_o.get("y0_m", 0.0) or 0.0), 3),
                    "x1_m": round(float(raw_o.get("x1_m", 0.0) or 0.0), 3),
                    "y1_m": round(float(raw_o.get("y1_m", 0.0) or 0.0), 3),
                }
            )
    return panels, openings


def _collect_lightweight_walls_for_scene(
    info: Any,
    story_index: int,
    unified_beams: List[Dict[str, Any]],
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """Thu thập nhanh lớp tường (đã khớp 100% tọa độ dầm/đà kiềng hợp nhất) cho REF / VIEW."""
    walls_out: List[Dict[str, Any]] = []
    pws_out: List[Dict[str, Any]] = []
    lay = getattr(getattr(info, "soil", None), "foundation_layout", None) or {}

    if int(story_index) == -1:
        w_cfgs = lay.get("substructure_v2_walls") if isinstance(lay.get("substructure_v2_walls"), dict) else {}
        for bm in unified_beams:
            sk = str(bm.get("seg_key") or "")
            wc = w_cfgs.get(sk) if isinstance(w_cfgs.get(sk), dict) else {}
            th = int(wc.get("thickness_mm", 0) or 0)
            if th <= 0:
                continue
            walls_out.append(
                {
                    "segment_id": sk,
                    "x1_m": bm["x1_m"], "y1_m": bm["y1_m"], "x2_m": bm["x2_m"], "y2_m": bm["y2_m"],
                    "thickness_mm": th,
                    "brick_type": str(wc.get("brick_type") or "tuong_gach_ong_xay_vua"),
                    "align_mode": str(wc.get("align_mode") or "center"),
                    "beam_b_mm": int(bm.get("b_mm", 200) or 200),
                }
            )
        for pw in lay.get("substructure_v2_partition_walls") or []:
            if isinstance(pw, dict) and int(pw.get("thickness_mm", 0) or 0) > 0:
                pws_out.append(
                    {
                        "wall_id": str(pw.get("wall_id") or ""),
                        "name": str(pw.get("name") or "Vách T1"),
                        "x1_m": float(pw.get("x1_m", 0.0) or 0.0), "y1_m": float(pw.get("y1_m", 0.0) or 0.0),
                        "x2_m": float(pw.get("x2_m", 0.0) or 0.0), "y2_m": float(pw.get("y2_m", 0.0) or 0.0),
                        "thickness_mm": int(pw.get("thickness_mm", 100) or 100),
                        "brick_type": str(pw.get("brick_type") or "tuong_gach_ong_xay_vua"),
                    }
                )
        return walls_out, pws_out

    stories = getattr(info, "stories", None) or []
    if not (0 <= int(story_index) < len(stories)):
        return walls_out, pws_out
    st = stories[int(story_index)]
    bm_map = {str(b["beam_id"]): b for b in unified_beams}
    align_store = lay.get(f"wall_align_s{int(story_index)}") if isinstance(lay.get(f"wall_align_s{int(story_index)}"), dict) else {}
    for w in getattr(st, "walls", None) or []:
        if int(getattr(w, "thickness_mm", 0) or 0) <= 0:
            continue
        bid = str(getattr(w, "beam_id", "") or f"B{str(w.direction).upper()}-{w.axis_label}-{w.span_index}")
        bm = bm_map.get(bid)
        if bm is None:
            continue
        walls_out.append(
            {
                "segment_id": str(w.segment_id),
                "x1_m": bm["x1_m"], "y1_m": bm["y1_m"], "x2_m": bm["x2_m"], "y2_m": bm["y2_m"],
                "thickness_mm": int(w.thickness_mm),
                "brick_type": str(w.brick_type),
                "align_mode": str(align_store.get(str(w.segment_id), "center") or "center"),
                "beam_b_mm": int(bm.get("b_mm", 200) or 200),
            }
        )
    pw_meta = lay.get(f"pwall_meta_s{int(story_index)}") if isinstance(lay.get(f"pwall_meta_s{int(story_index)}"), dict) else {}
    xs, ys = list(info.grid.x_coords_m), list(info.grid.y_coords_m)
    for pw in getattr(st, "slab_partition_walls", None) or []:
        pm = pw_meta.get(str(pw.wall_id), {}) if isinstance(pw_meta.get(str(pw.wall_id)), dict) else {}
        if all(k in pm for k in ("x1_m", "y1_m", "x2_m", "y2_m")):
            x1, y1, x2, y2 = float(pm["x1_m"]), float(pm["y1_m"]), float(pm["x2_m"]), float(pm["y2_m"])
        else:
            try:
                ix, iy = (int(v) for v in str(pw.bay_key).split("-"))
            except Exception:
                ix, iy = 0, 0
            ix = max(0, min(ix, len(xs) - 2))
            iy = max(0, min(iy, len(ys) - 2))
            off = max(0.08, min(0.92, float(getattr(pw, "offset_ratio", 0.5) or 0.5)))
            wlen = max(0.4, float(getattr(pw, "length_m", 2.0) or 2.0))
            if str(getattr(pw, "orientation", "X") or "X").upper() == "X":
                ym = ys[iy] + off * (ys[iy + 1] - ys[iy])
                xm = 0.5 * (xs[ix] + xs[ix + 1])
                eff = min(wlen, max(0.4, xs[ix + 1] - xs[ix]))
                x1, y1, x2, y2 = xm - 0.5 * eff, ym, xm + 0.5 * eff, ym
            else:
                xm = xs[ix] + off * (xs[ix + 1] - xs[ix])
                ym = 0.5 * (ys[iy] + ys[iy + 1])
                eff = min(wlen, max(0.4, ys[iy + 1] - ys[iy]))
                x1, y1, x2, y2 = xm, ym - 0.5 * eff, xm, ym + 0.5 * eff
        pws_out.append(
            {
                "wall_id": str(pw.wall_id),
                "name": str(pw.name),
                "x1_m": round(x1, 3), "y1_m": round(y1, 3), "x2_m": round(x2, 3), "y2_m": round(y2, 3),
                "thickness_mm": int(pw.thickness_mm),
                "brick_type": str(pw.brick_type),
            }
        )
    return walls_out, pws_out


def _collect_lightweight_stair_elev_for_scene(info: Any, story_index: int) -> Tuple[Optional[Dict[str, Any]], Optional[Dict[str, Any]]]:
    """Thu thập hình học cầu thang & thang máy tại tầng `story_index` cho lớp tham chiếu REF / VIEW."""
    sw = getattr(info, "stairwell", None)
    ev = getattr(info, "elevator", None)
    s_ref = max(0, int(story_index))
    stair_out = None
    if sw is not None and bool(getattr(sw, "enabled", False)):
        rect = info.get_stairwell_rect_in_bay(s_ref, int(sw.bay_ix), int(sw.bay_iy))
        if rect is not None:
            stair_out = {
                "enabled": True,
                "rect": [round(float(v), 3) for v in rect],
                "span_direction": str(sw.span_direction),
                "stair_type_code": str(getattr(sw, "stair_type_code", "2_ve_chu_U") or "2_ve_chu_U"),
                "num_steps": int(sw.num_steps),
                "waist_mm": int(sw.waist_mm),
            }
    elev_out = None
    if ev is not None and bool(getattr(ev, "enabled", False)):
        from core.geometry.aux_cad_sync import _compute_elevator_rect

        er = _compute_elevator_rect(info, s_ref)
        if er is not None:
            elev_out = {
                "enabled": True,
                "rect": [round(float(v), 3) for v in er],
                "capacity_kg": int(ev.capacity_kg),
            }
    return stair_out, elev_out


def build_unified_level_scene(
    info: Any,
    story_index: int,
    mode: str = "overview",
    story_label: str = "",
    locked: bool = True,
) -> Dict[str, Any]:
    """Dựng đầy đủ Unified Scene 1 tầng (chung tọa độ 100% cho mọi Tab CAD & Tab Sơ bộ toàn nhà)."""
    info.ensure_story_layouts()
    cols = resolve_unified_level_columns(info, story_index, mode=mode)
    beams = resolve_unified_level_beams(info, story_index)
    slabs, openings = _collect_lightweight_slabs_for_scene(info, story_index)
    walls, pws = _collect_lightweight_walls_for_scene(info, story_index, beams)
    stair, elev = _collect_lightweight_stair_elev_for_scene(info, story_index)

    return {
        "story_index": int(story_index),
        "story_label": str(story_label),
        "mode": str(mode),
        "locked": bool(locked),
        "width_m": round(float(info.grid.total_width_m), 3),
        "length_m": round(float(info.grid.total_length_m), 3),
        "grid_x_m": [round(float(v), 4) for v in info.grid.x_coords_m],
        "grid_y_m": [round(float(v), 4) for v in info.grid.y_coords_m],
        "grid_x_labels": list(info.grid.x_labels),
        "grid_y_labels": list(info.grid.y_labels),
        "layer_matrix": get_layer_matrix_for_mode(mode, story_index=story_index),
        "scene_layers": {
            "columns": cols,
            "beams": beams,
            "slabs": slabs,
            "openings": openings,
            "walls": walls,
            "partition_walls": pws,
            "stair": stair,
            "elevator": elev,
        },
    }


def attach_unified_scene_to_payload(
    payload: Dict[str, Any],
    info: Any,
    story_index: int,
    mode: str,
) -> Dict[str, Any]:
    """Gắn cấu hình Layer Matrix & Scene Layers hợp nhất vào payload của mọi Tab CAD (giữ nguyên 100% khóa cũ)."""
    scene = build_unified_level_scene(
        info=info,
        story_index=story_index,
        mode=mode,
        story_label=str(payload.get("story_label") or ""),
        locked=bool(payload.get("locked", False)),
    )
    payload["layer_matrix"] = scene["layer_matrix"]
    payload["scene_layers"] = scene["scene_layers"]
    return payload
