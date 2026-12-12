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


def render_struct_wall_cad_editor(
    payload: Dict[str, Any],
    key: str,
    rev: int = 0,
    dark_bg: bool = True,
) -> Optional[Dict[str, Any]]:
    """Hiển thị Khung CAD Tương tác cho Layer Tường (Tường trên dầm + vẽ tường ngăn trên sàn + 3 lớp Dim + MA)."""
    sig_raw = json.dumps(
        {
            "mode": "walls",
            "rev": int(rev),
            "st": payload.get("story_index"),
            "locked": bool(payload.get("locked", False)),
            "dark": bool(dark_bg),
            "walls": payload.get("walls", []),
            "pws": payload.get("partition_walls", []),
        },
        sort_keys=True,
        ensure_ascii=False,
    )
    sig = hashlib.sha256(sig_raw.encode("utf-8")).hexdigest()[:14]
    return _struct_cad_component(sig=sig, mode="walls", dark_bg=bool(dark_bg), payload=payload, key=key, default=None)


def render_struct_stair_cad_editor(
    payload: Dict[str, Any],
    key: str,
    rev: int = 0,
    dark_bg: bool = True,
) -> Optional[Dict[str, Any]]:
    """Hiển thị Khung CAD Tương tác cho Layer Cầu thang & Thang máy (chọn ô trực tiếp, 3 lớp Dim, Sơ đồ truyền tải)."""
    sig_raw = json.dumps(
        {
            "mode": "stairs",
            "rev": int(rev),
            "st": payload.get("story_index"),
            "locked": bool(payload.get("locked", False)),
            "dark": bool(dark_bg),
            "stair": payload.get("stair", {}),
            "elev": payload.get("elevator", {}),
        },
        sort_keys=True,
        ensure_ascii=False,
    )
    sig = hashlib.sha256(sig_raw.encode("utf-8")).hexdigest()[:14]
    return _struct_cad_component(sig=sig, mode="stairs", dark_bg=bool(dark_bg), payload=payload, key=key, default=None)


def render_struct_substructure_cad_editor(
    payload: Dict[str, Any],
    key: str,
    rev: int = 0,
    dark_bg: bool = True,
) -> Optional[Dict[str, Any]]:
    """Hiển thị Khung CAD Tương tác cho Layer Phần ngầm (Móng – Đài cọc – Giằng móng – Đà kiềng + 3 lớp Dim + Check chồng lấn)."""
    sig_raw = json.dumps(
        {
            "mode": "substructure",
            "rev": int(rev),
            "locked": bool(payload.get("locked", False)),
            "dark": bool(dark_bg),
            "show": [payload.get("show_fnd"), payload.get("show_tie"), payload.get("show_dk")],
            "fnds": payload.get("foundations", []),
            "ties": payload.get("tie_beams", []),
        },
        sort_keys=True,
        ensure_ascii=False,
    )
    sig = hashlib.sha256(sig_raw.encode("utf-8")).hexdigest()[:14]
    return _struct_cad_component(sig=sig, mode="substructure", dark_bg=bool(dark_bg), payload=payload, key=key, default=None)


def render_struct_overview_cad_editor(
    payload: Dict[str, Any],
    key: str,
    rev: int = 0,
    dark_bg: bool = True,
) -> Optional[Dict[str, Any]]:
    """Hiển thị Khung CAD Tổng hợp (Tab Sơ bộ toàn nhà — mở toàn bộ Layer: Cột, Dầm/ĐK, Sàn, Tường, Cầu thang)."""
    sc = payload.get("scene_layers") or {}
    sig_raw = json.dumps(
        {
            "mode": "overview",
            "rev": int(rev),
            "st": payload.get("story_index"),
            "dark": bool(dark_bg),
            "counts": [
                len(sc.get("columns") or []),
                len(sc.get("beams") or []),
                len(sc.get("slabs") or []),
                len(sc.get("walls") or []),
                len(sc.get("partition_walls") or []),
            ],
        },
        sort_keys=True,
        ensure_ascii=False,
    )
    sig = hashlib.sha256(sig_raw.encode("utf-8")).hexdigest()[:14]
    return _struct_cad_component(sig=sig, mode="overview", dark_bg=bool(dark_bg), payload=payload, key=key, default=None)


def render_struct_grid_cad_editor(
    payload: Dict[str, Any],
    key: str,
    rev: int = 0,
    dark_bg: bool = True,
) -> Optional[Dict[str, Any]]:
    """Hiển thị Khung CAD Tương tác dùng chung cho Layer Lưới trục chuẩn X–Y tại Tab Thông tin dự án."""
    sig_raw = json.dumps(
        {
            "mode": "grid",
            "rev": int(rev),
            "locked": bool(payload.get("locked", False)),
            "dark": bool(dark_bg),
            "gx": payload.get("grid_x_m", []),
            "gy": payload.get("grid_y_m", []),
        },
        sort_keys=True,
        ensure_ascii=False,
    )
    sig = hashlib.sha256(sig_raw.encode("utf-8")).hexdigest()[:14]
    return _struct_cad_component(sig=sig, mode="grid", dark_bg=bool(dark_bg), payload=payload, key=key, default=None)
