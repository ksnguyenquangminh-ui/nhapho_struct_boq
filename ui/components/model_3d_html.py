"""Trình xem Three.js WebGL 60 FPS tương tác 3D cho mô hình nhà phố."""

from __future__ import annotations

import json
import math
from typing import Any, Dict, List, Optional

import plotly.graph_objects as go
from ui.components.model_3d_webgl_ext import MODEL_3D_EXT_BAR_HTML, MODEL_3D_EXT_CSS, MODEL_3D_EXT_JS
from ui.components.model_3d_webgl_tpl import MODEL_3D_WEBGL_TEMPLATE

def build_interactive_3d_html(
    fig: Optional[go.Figure],
    catalog: List[Dict[str, Any]],
    dark_bg: bool = True,
    chart_height: int = 520,
    scene_payload: Optional[Dict[str, Any]] = None,
    show_status_mode: bool = True,
    controls_bottom: bool = False,
    show_xray: bool = True,
    floating_info: bool = False,
) -> str:
    """Trình xem Three.js WebGL 60 FPS — Raycaster click tức thì, xoay mượt không lag, bật/tắt lớp & góc nhìn client-side."""
    if scene_payload is None:
        max_x = max((el["bbox"][3] for el in catalog), default=4.5)
        max_y = max((el["bbox"][4] for el in catalog), default=15.0)
        max_z = max((el["bbox"][5] for el in catalog), default=13.8)
        min_z = min((el["bbox"][2] for el in catalog), default=-1.5)
        scene_payload = {
            "title": "Mô hình Kết cấu 3D (BIM-lite)",
            "ftype": "Móng",
            "first_st_name": "Tầng 1",
            "neck_h_m": 1.0,
            "max_x": round(max_x, 3),
            "max_y": round(max_y, 3),
            "max_z": round(max_z, 3),
            "min_z": round(min_z, 3),
            "front_ext": 0.0,
            "xs": [0.0, round(max_x, 3)],
            "ys": [0.0, round(max_y, 3)],
            "x_labels": ["1", "2"],
            "y_labels": ["A", "B"],
            "levels": [],
        }

    scene_json = json.dumps(scene_payload, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    cat_json = json.dumps(catalog, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")

    bg = "#0B1120" if dark_bg else "#F8FAFC"
    card_bg = "#111C33" if dark_bg else "#FFFFFF"
    border = "#1E293B" if dark_bg else "#CBD5E1"
    fg = "#F1F5F9" if dark_bg else "#0F172A"
    muted = "#94A3B8" if dark_bg else "#475569"
    accent = "#38BDF8" if dark_bg else "#0284C7"
    hl_bg = "rgba(244, 63, 94, 0.16)" if dark_bg else "rgba(225, 29, 72, 0.09)"
    dark_flag = "true" if dark_bg else "false"

    tpl = MODEL_3D_WEBGL_TEMPLATE
    wrap_cls_parts = []
    if not show_status_mode:
        wrap_cls_parts.append("hide-status")
    if controls_bottom:
        wrap_cls_parts.append("controls-bottom")
    if not show_xray:
        wrap_cls_parts.append("hide-xray")
    if floating_info:
        wrap_cls_parts.append("floating-info")
    wrap_cls = " ".join(wrap_cls_parts)
    hud_bg = "rgba(15, 23, 42, 0.93)" if dark_bg else "rgba(255, 255, 255, 0.95)"
    hud_ttl = "#FB7185" if dark_bg else "#BE123C"
    hint_bg = "rgba(11, 17, 32, 0.72)" if dark_bg else "rgba(255, 255, 255, 0.92)"
    hint_fg = "#CBD5E1" if dark_bg else "#1E293B"
    st_pass_bg = "rgba(22,163,74,0.22)" if dark_bg else "#DCFCE7"
    st_pass_fg = "#4ADE80" if dark_bg else "#166534"
    st_warn_bg = "rgba(245,158,11,0.22)" if dark_bg else "#FEF3C7"
    st_warn_fg = "#FBBF24" if dark_bg else "#92400E"
    st_fail_bg = "rgba(239,68,68,0.25)" if dark_bg else "#FEE2E2"
    st_fail_fg = "#F87171" if dark_bg else "#991B1B"

    tpl = (
        tpl.replace("__EXT_CSS__", MODEL_3D_EXT_CSS)
        .replace("__EXT_BAR_HTML__", MODEL_3D_EXT_BAR_HTML)
        .replace("__EXT_JS__", MODEL_3D_EXT_JS)
    )
    return (
        tpl.replace("__BG__", bg)
                .replace("__HUD_BG__", hud_bg)
        .replace("__HUD_TTL__", hud_ttl)
        .replace("__HINT_BG__", hint_bg)
        .replace("__HINT_FG__", hint_fg)
        .replace("__ST_PASS_BG__", st_pass_bg)
        .replace("__ST_PASS_FG__", st_pass_fg)
        .replace("__ST_WARN_BG__", st_warn_bg)
        .replace("__ST_WARN_FG__", st_warn_fg)
        .replace("__ST_FAIL_BG__", st_fail_bg)
        .replace("__ST_FAIL_FG__", st_fail_fg)
        .replace("__FLOATING_INFO__", "true" if floating_info else "false")
        .replace("__ALLOW_XRAY__", "true" if show_xray else "false")
        .replace("__CARD_BG__", card_bg)
        .replace("__BORDER__", border)
        .replace("__FG__", fg)
        .replace("__MUTED__", muted)
        .replace("__ACCENT__", accent)
        .replace("__HL_BG__", hl_bg)
        .replace("__DARK_BG__", dark_flag)
        .replace("__CH__", str(int(chart_height)))
        .replace("__N_CAT__", str(len(catalog)))
        .replace("__SCENE_JSON__", scene_json)
        .replace("__CAT_JSON__", cat_json)
        .replace("__WRAP_CLS__", wrap_cls)
    )
