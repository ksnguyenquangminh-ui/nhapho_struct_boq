"""Panel Khung CAD Tổng hợp toàn bộ Layer tại Tab Sơ bộ toàn nhà (Đợt 108B)."""

from __future__ import annotations

from typing import Callable, Optional

import streamlit as st

from core.geometry.unified_cad_scene import build_unified_level_scene
from models.project_model import ProjectInfo, get_story_slab_level_name
from ui.components.struct_cad_editor import render_struct_overview_cad_editor


def render_p1_overview_cad_expander(
    info: ProjectInfo,
    ver: int,
    plan_dark_bg: bool,
    renderer: Optional[Callable[..., object]] = None,
) -> None:
    """Dựng expander Khung CAD Tổng hợp mở đủ Layer (Cột, Dầm/ĐK, Sàn, Tường, Thang)."""
    render_fn = renderer or render_struct_overview_cad_editor
    with st.expander(
        "🗺️ Khung CAD Tổng hợp Mặt bằng (Mở toàn bộ Layer: Cột • Dầm/ĐK • Sàn • Tường • Thang)",
        expanded=False,
    ):
        ov_lvl_opts = [-1] + list(range(len(info.stories)))
        ov_sel_idx = int(
            st.selectbox(
                "✍️ Chọn mặt bằng xem tổng hợp tất cả Layer:",
                ov_lvl_opts,
                format_func=lambda i: (
                    "Cốt ±0.000 — Mặt bằng Đà kiềng • Sàn T1 • Tường T1"
                    if i == -1
                    else f"Mặt bằng {get_story_slab_level_name(info.stories, i)} (Đỉnh {info.stories[i].name})"
                ),
                key=f"ov_unified_cad_lvl_{ver}",
                help="Chọn mặt bằng tầng để soi đồng thời toàn bộ các Layer (Cột, Dầm/Đà kiềng, Sàn, Tường, Cầu thang) trên cùng một Khung CAD hợp nhất.",
            )
        )
        ov_lbl = "Cốt ±0.000 (Tầng 1)" if ov_sel_idx == -1 else get_story_slab_level_name(info.stories, ov_sel_idx)
        ov_scene = build_unified_level_scene(info, ov_sel_idx, mode="overview", story_label=ov_lbl, locked=True)
        render_fn(
            payload=ov_scene,
            key=f"ov_unified_cad_{ver}_{ov_sel_idx}",
            rev=int(st.session_state.get("layout_rev", 0)),
            dark_bg=plan_dark_bg,
        )
