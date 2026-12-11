"""Sub-tab 5. Cầu thang & Thang máy toàn chiều rộng (Đợt 102B): Thông số chi tiết + Khung CAD Tương tác."""

from __future__ import annotations

from typing import Any, Dict

import streamlit as st

from core.geometry.aux_cad_sync import apply_story_stair_cad_commit, build_story_stair_cad_payload
from ui.components.p1_body_subtabs import _render_p1_body_subtabs
from ui.components.p1_prelim_helpers import _invalidate_prelim_cache
from ui.components.struct_cad_editor import render_struct_stair_cad_editor


def render_p1_stair_subtab(ctx: Dict[str, Any]) -> bool:
    """Hiển thị Sub-tab Cầu thang & Thang máy với Khung CAD Tương tác toàn chiều rộng + bảng thông số chi tiết."""
    info = ctx["info"]
    ver = int(ctx["ver"])
    lrev = int(ctx["lrev"])
    sel_s_idx = int(ctx["sel_s_idx"])
    slab_lvl_lbl = str(ctx["slab_lvl_lbl"])
    plan_dark_bg = bool(ctx.get("plan_dark_bg", st.session_state.get("plan_dark_bg", True)))

    bay_choices = []
    for ix, lx in enumerate(info.grid.x_spans_m):
        for iy, ly in enumerate(info.grid.y_spans_m):
            lbl_bay = (
                f"Ô ({info.grid.x_labels[ix]}–{info.grid.x_labels[ix + 1]}) × "
                f"({info.grid.y_labels[iy]}–{info.grid.y_labels[iy + 1]}) [{lx:.1f}×{ly:.1f}m]"
            )
            bay_choices.append((ix, iy, lbl_bay))

    st_lock_key = f"p1_stair_cad_locked_{ver}"
    st_locked = bool(st.session_state.get(st_lock_key, False))

    st.markdown(f"**1. Khung Bản vẽ CAD Định vị Cầu thang & Thang máy Tương tác — {slab_lvl_lbl}**")
    st.caption("💡 Click trực tiếp vào bất kỳ ô lưới trục nào trên bản vẽ để dời ô Cầu thang, bật/tắt Thang máy, xem hướng truyền tải (`🔬 Sơ đồ FEM`) và kiểm tra công thức bậc thang (`🩺 Check Model`).")
    st_payload = build_story_stair_cad_payload(info, sel_s_idx, slab_lvl_lbl, locked=st_locked)
    st_ev = render_struct_stair_cad_editor(
        payload=st_payload,
        key=f"struct_stair_cad_{ver}_{sel_s_idx}",
        rev=lrev + int(st.session_state.get("p4_sw_sync_rev", 0)),
        dark_bg=plan_dark_bg,
    )
    ts_key = f"_p1_stair_cad_last_ts_{ver}_{sel_s_idx}"
    if isinstance(st_ev, dict) and st_ev.get("event_ts"):
        if st_ev.get("event_ts") != st.session_state.get(ts_key):
            st.session_state[ts_key] = st_ev.get("event_ts")
            act = str(st_ev.get("action") or "")
            if act == "commit_lock":
                res_st = apply_story_stair_cad_commit(info, st_ev.get("stair"), st_ev.get("elevator"))
                st.session_state[st_lock_key] = True
                st.session_state["p4_sw_sync_rev"] = int(st.session_state.get("p4_sw_sync_rev", 0)) + 1
                _invalidate_prelim_cache()
                st.session_state.layout_rev = lrev + 1
                st.toast(f"🔒 Đã chốt CAD Cầu thang (Ô {res_st['stair_bay']}) & Thang máy.", icon="✅")
                st.rerun()
            elif act == "unlock_edit":
                st.session_state[st_lock_key] = False
                st.rerun()

    with st.expander("2. Bảng Thông số Chi tiết Cầu thang bộ & Thang máy gia đình (đồng bộ 2 chiều với CAD)", expanded=True):
        body_ctx = dict(ctx)
        body_ctx["bay_choices"] = bay_choices
        body_ctx["lx"] = info.grid.x_spans_m[-1] if info.grid.x_spans_m else 4.5
        body_ctx["ly"] = info.grid.y_spans_m[-1] if info.grid.y_spans_m else 4.0
        return bool(_render_p1_body_subtabs(body_ctx))
