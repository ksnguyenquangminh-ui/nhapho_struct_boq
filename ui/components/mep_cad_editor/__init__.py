"""Wrapper Streamlit cho Bộ biên tập CAD 2D Tương tác (Mặt bằng & Mặt cắt tường — Ký hiệu TCVN)."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Dict, List, Optional

import streamlit.components.v1 as components

from core.mep.mep_cad_placements import build_story_cad_placements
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
    """Hiển thị trình biên tập CAD 2D tương tác (Mặt bằng + Mặt cắt tường + Wall Snap + Zoom/Pan)."""
    s_rooms = [r for r in mep_in.rooms if r.story_index == story_index]
    s_name = s_rooms[0].story_name if s_rooms else f"Tầng {story_index + 1}"
    placements = build_story_cad_placements(mep_in, full_res, story_index)
    walls = [
        w
        for w in (getattr(mep_in, "wall_segments", None) or [])
        if int(w.get("story_index", -99)) == story_index or (story_index == 0 and int(w.get("story_index", -99)) == 0)
    ]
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
        {"rev": rev, "st": story_index, "rooms": rooms_payload, "n_pl": len(placements)},
        sort_keys=True,
        ensure_ascii=False,
    )
    sig = hashlib.sha256(sig_raw.encode("utf-8")).hexdigest()[:14]

    return _mep_cad_component(
        sig=sig,
        story_index=story_index,
        story_name=s_name,
        width_m=float(mep_in.width_m),
        length_m=float(mep_in.length_m),
        grid_x_m=list(mep_in.grid_x_m),
        grid_y_m=list(mep_in.grid_y_m),
        rooms=rooms_payload,
        walls=walls,
        placements=placements,
        key=key,
        default=None,
    )
