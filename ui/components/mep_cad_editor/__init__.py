"""Wrapper Streamlit cho Bộ biên tập CAD 2D & 3D Tương tác (Mặt bằng • Mặt cắt tường • 3D WebGL TCVN)."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Dict, Optional

import streamlit.components.v1 as components

from core.mep.mep_cad_placements import build_story_cad_placements
from core.mep.mep_circuit_routing import build_story_cb_routing
from core.mep.mep_models import MEPProjectInput
from core.mep.mep_plumbing_models import MEPFullDesignResult

_FRONTEND_DIR = Path(__file__).resolve().parent / "frontend"
_mep_cad_component = components.declare_component("mep_interactive_cad_editor", path=str(_FRONTEND_DIR))


def render_mep_interactive_cad_editor(
    mep_in: MEPProjectInput,
    full_res: MEPFullDesignResult,
    story_index: int,
    key: str,
    rev: int = 0,
) -> Optional[Dict[str, Any]]:
    """Hiển thị trình biên tập CAD 2D & 3D tương tác (Mặt bằng + Mặt cắt tường + 3D WebGL trực tiếp)."""
    s_rooms = [r for r in mep_in.rooms if r.story_index == story_index]
    s_name = s_rooms[0].story_name if s_rooms else ("Tầng hầm" if story_index == -1 else f"Tầng {story_index + 1}")
    placements = build_story_cad_placements(mep_in, full_res, story_index)
    sock_mode = str(getattr(mep_in, "socket_routing_mode", "ceiling") or "ceiling")
    cb_routing = build_story_cb_routing(mep_in, full_res.electrical, story_index, placements, socket_routing_mode=sock_mode)

    walls = [
        w
        for w in (getattr(mep_in, "wall_segments", None) or [])
        if int(w.get("story_index", -99)) == story_index
    ]
    heights = list(getattr(mep_in, "story_heights_m", None) or [])
    if story_index == -1:
        story_h_m = float(getattr(mep_in, "basement_depth_m", 2.8) or 2.8)
    elif 0 <= story_index < len(heights):
        story_h_m = float(heights[story_index] or 3.3)
    else:
        story_h_m = 2.8

    # Lọc hình học kết cấu thực tế của tầng đang chọn (cột, dầm, ô sàn thật, ban công) từ Sơ bộ toàn nhà
    sg_all = dict(getattr(mep_in, "struct_geometry", None) or {})
    z_lvls = list(sg_all.get("z_levels") or [])
    z0_st = float(z_lvls[story_index]) if 0 <= story_index < len(z_lvls) else 0.0
    struct_story = {
        "grid_x_labels": list(sg_all.get("grid_x_labels") or [str(i + 1) for i in range(len(mep_in.grid_x_m))]),
        "grid_y_labels": list(sg_all.get("grid_y_labels") or [chr(65 + i) for i in range(len(mep_in.grid_y_m))]),
        "slabs": [s for s in (sg_all.get("slabs") or []) if int(s.get("story", -99)) == story_index],
        "columns": [
            {
                "axis": c.get("axis", ""),
                "x0": c["x0"], "y0": c["y0"], "x1": c["x1"], "y1": c["y1"],
                "z0": round(float(c["z0"]) - z0_st, 3),
                "z1": round(float(c["z1"]) - z0_st, 3),
                "b_mm": c.get("b_mm", 220), "h_mm": c.get("h_mm", 300),
            }
            for c in (sg_all.get("columns") or [])
            if int(c.get("story", -99)) == story_index
        ],
        "beams": [
            {
                "label": b.get("label", ""),
                "x0": b["x0"], "y0": b["y0"], "x1": b["x1"], "y1": b["y1"],
                "z0": round(float(b["z0"]) - z0_st, 3),
                "z1": round(float(b["z1"]) - z0_st, 3),
                "b_mm": b.get("b_mm", 200), "h_mm": b.get("h_mm", 400),
            }
            for b in (sg_all.get("beams") or [])
            if int(b.get("story", -99)) == story_index
        ],
    }

    rooms_payload = [
        {
            "room_id": r.room_id,
            "label": r.label,
            "room_type": r.room_type,
            "x0_m": r.x0_m,
            "y0_m": r.y0_m,
            "x1_m": r.x1_m,
            "y1_m": r.y1_m,
            "area_m2": r.area_m2,
            "ceiling_h_m": r.ceiling_h_m,
            "is_wet_zone": r.is_wet_zone,
        }
        for r in s_rooms
    ]
    sig_raw = json.dumps(
        {
            "rev": rev,
            "st": story_index,
            "h": story_h_m,
            "mode": sock_mode,
            "rooms": rooms_payload,
            "n_pl": len(placements),
            "n_cb": len(cb_routing["breakers"]),
            "n_sl": len(struct_story["slabs"]),
        },
        sort_keys=True,
        ensure_ascii=False,
    )
    sig = hashlib.sha256(sig_raw.encode("utf-8")).hexdigest()[:14]

    return _mep_cad_component(
        sig=sig,
        story_index=story_index,
        story_name=s_name,
        story_height_m=story_h_m,
        width_m=float(mep_in.width_m),
        length_m=float(mep_in.length_m),
        grid_x_m=list(mep_in.grid_x_m),
        grid_y_m=list(mep_in.grid_y_m),
        socket_routing_mode=sock_mode,
        rooms=rooms_payload,
        walls=walls,
        placements=placements,
        cb_routing=cb_routing,
        struct_story=struct_story,
        key=key,
        default=None,
    )
