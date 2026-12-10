"""Wrapper Streamlit cho Khung CAD Kết cấu Tương tác dùng chung (Cột -> Dầm -> Sàn -> Tường -> Móng)."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Dict, Optional

import streamlit.components.v1 as components

_FRONTEND_DIR = Path(__file__).resolve().parent / "frontend"
_struct_cad_component = components.declare_component("struct_interactive_cad_editor", path=str(_FRONTEND_DIR))


def render_struct_column_cad_editor(
    payload: Dict[str, Any],
    key: str,
    rev: int = 0,
    dark_bg: bool = True,
) -> Optional[Dict[str, Any]]:
    """Hiển thị Khung CAD Tương tác cho Layer Cột (xoay ngang/dọc, bắt điểm, bóng mờ, Move, Auto-Dim, Chốt/Sửa)."""
    sig_raw = json.dumps(
        {
            "mode": "columns",
            "rev": int(rev),
            "st": payload.get("story_index"),
            "locked": bool(payload.get("locked", False)),
            "not_drawn": bool(payload.get("not_drawn", False)),
            "dark": bool(dark_bg),
            "cols": payload.get("columns", []),
            "ghosts": len(payload.get("ghost_columns", [])),
        },
        sort_keys=True,
        ensure_ascii=False,
    )
    sig = hashlib.sha256(sig_raw.encode("utf-8")).hexdigest()[:14]

    return _struct_cad_component(
        sig=sig,
        mode="columns",
        dark_bg=bool(dark_bg),
        payload=payload,
        key=key,
        default=None,
    )


def render_struct_beam_cad_editor(
    payload: Dict[str, Any],
    key: str,
    rev: int = 0,
    dark_bg: bool = True,
) -> Optional[Dict[str, Any]]:
    """Hiển thị Khung CAD Tương tác cho Layer Dầm (nền cột bắt điểm, vẽ 2 điểm, đổi b×h, Move DP, Auto-Dim, Chốt/Sửa)."""
    sig_raw = json.dumps(
        {
            "mode": "beams",
            "rev": int(rev),
            "st": payload.get("story_index"),
            "locked": bool(payload.get("locked", False)),
            "not_drawn": bool(payload.get("not_drawn", False)),
            "dark": bool(dark_bg),
            "beams": payload.get("beams", []),
            "cols": len(payload.get("support_columns", [])),
        },
        sort_keys=True,
        ensure_ascii=False,
    )
    sig = hashlib.sha256(sig_raw.encode("utf-8")).hexdigest()[:14]

    return _struct_cad_component(
        sig=sig,
        mode="beams",
        dark_bg=bool(dark_bg),
        payload=payload,
        key=key,
        default=None,
    )


def render_struct_slab_cad_editor(
    payload: Dict[str, Any],
    key: str,
    rev: int = 0,
    dark_bg: bool = True,
) -> Optional[Dict[str, Any]]:
    """Hiển thị Khung CAD Tương tác cho Layer Sàn (ô sàn, ban công 4 phía, công năng, bề dày h, lỗ mở giếng trời, Chốt/Sửa)."""
    sig_raw = json.dumps(
        {
            "mode": "slabs",
            "rev": int(rev),
            "st": payload.get("story_index"),
            "locked": bool(payload.get("locked", False)),
            "not_drawn": bool(payload.get("not_drawn", False)),
            "dark": bool(dark_bg),
            "panels": payload.get("panels", []),
            "openings": payload.get("openings", []),
            "beams": len(payload.get("support_beams", [])),
        },
        sort_keys=True,
        ensure_ascii=False,
    )
    sig = hashlib.sha256(sig_raw.encode("utf-8")).hexdigest()[:14]

    return _struct_cad_component(
        sig=sig,
        mode="slabs",
        dark_bg=bool(dark_bg),
        payload=payload,
        key=key,
        default=None,
    )
