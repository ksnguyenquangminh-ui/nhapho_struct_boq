"""Bộ điều phối gọn cho các Sub-tab CAD toàn chiều rộng Bước 1 (Cột, Dầm, Sàn)."""

from __future__ import annotations

from typing import Any, Dict

from ui.components.p1_prelim_guides import render_subtab_header_with_guide


def render_p1_fullwidth_cad_subtab(active_sub: str, ctx: Dict[str, Any]) -> bool:
    """Hiển thị tiêu đề hướng dẫn & không gian CAD toàn chiều rộng cho Tab Cột / Dầm / Sàn."""
    ver = int(ctx["ver"])
    if active_sub == "col":
        from ui.components.p1_col_draw_panel import render_p1_column_subtab

        render_subtab_header_with_guide(
            title=f"Thiết lập, Vẽ CAD Tương tác & Chốt Tiết diện Cột — Đợt cột {ctx['col_story_lbl']}",
            guide_kind="col",
            ver=ver,
        )
        return bool(render_p1_column_subtab(ctx))

    if active_sub == "beam":
        from ui.components.p1_beam_draw_panel import render_p1_beam_subtab

        render_subtab_header_with_guide(
            title=(f"Thiết lập, Vẽ CAD Tương tác & Chốt Tiết diện {ctx['slab_lvl_lbl']}" if ctx.get("is_ground_dk_level") else f"Thiết lập, Vẽ CAD Tương tác & Chốt Tiết diện Dầm — {ctx['slab_lvl_lbl']}"),
            guide_kind="beam",
            ver=ver,
        )
        return bool(render_p1_beam_subtab(ctx))

    if active_sub == "slab":
        from ui.components.p1_slab_draw_panel import render_p1_slab_subtab

        render_subtab_header_with_guide(
            title=f"Thiết lập, Vẽ CAD Tương tác & Chốt Bề dày Sàn — {ctx['slab_lvl_lbl']}",
            guide_kind="slab",
            ver=ver,
        )
        return bool(render_p1_slab_subtab(ctx))

    if active_sub == "stair":
        from ui.components.p1_stair_draw_panel import render_p1_stair_subtab

        render_subtab_header_with_guide(
            title=f"Thiết lập, Vẽ CAD Tương tác Cầu thang & Thang máy — {ctx['slab_lvl_lbl']}",
            guide_kind="stair",
            ver=ver,
        )
        return bool(render_p1_stair_subtab(ctx))

    return False
