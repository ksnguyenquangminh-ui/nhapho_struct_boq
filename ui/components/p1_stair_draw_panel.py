"""Sub-tab 5. Cầu thang & Thang máy toàn chiều rộng (Đợt 115): Gộp trọn thông số vào Inspector CAD + Cảnh báo DT/CT."""

from __future__ import annotations

from typing import Any, Dict

import streamlit as st

from core.design.stair_design import STAIR_TYPE_OPTIONS, calc_stairwell_plan_loads
from core.geometry.aux_cad_sync import apply_story_stair_cad_commit, build_story_stair_cad_payload
from ui.components.p1_prelim_helpers import _invalidate_prelim_cache
from ui.components.struct_cad_editor import render_struct_stair_cad_editor


def _jump_to_beam_subtab() -> None:
    """Chuyển trực tiếp từ Sub-tab Cầu thang quay về Sub-tab Dầm để vẽ Dầm chiếu tới (DT) & Dầm chân thang (CT)."""
    from core.workflow_state import get_workflow_state, is_p1_subtab_unlocked

    wf = get_workflow_state()
    if is_p1_subtab_unlocked("beam"):
        wf["active_p1_subtab"] = "beam"
    st.session_state["_need_scroll_top"] = True


def render_p1_stair_subtab(ctx: Dict[str, Any]) -> bool:
    """Hiển thị Sub-tab Cầu thang & Thang máy toàn chiều rộng (toàn bộ thông số Cầu thang & Thang máy chỉnh trực tiếp trên Inspector CAD)."""
    info = ctx["info"]
    ver = int(ctx["ver"])
    lrev = int(ctx["lrev"])
    sel_s_idx = int(ctx["sel_s_idx"])
    slab_lvl_lbl = str(ctx["slab_lvl_lbl"])
    plan_dark_bg = bool(ctx.get("plan_dark_bg", st.session_state.get("plan_dark_bg", True)))

    st_lock_key = f"p1_stair_cad_locked_{ver}"
    st_locked = bool(st.session_state.get(st_lock_key, False))

    st_payload = build_story_stair_cad_payload(info, sel_s_idx, slab_lvl_lbl, locked=st_locked)
    sb_stat = st_payload.get("stair_beam_status") or {}
    missing_dt = bool(sb_stat.get("missing_dt", False))
    missing_ct = bool(sb_stat.get("missing_ct", False))

    st.markdown(f"**Khung Bản vẽ CAD Định vị Cầu thang bộ & Thang máy Tương tác — {slab_lvl_lbl}**")

    if missing_dt or missing_ct:
        miss_parts = []
        if missing_dt:
            miss_parts.append("**Dầm chiếu tới (DT)** trên sàn tầng đến (gõ lệnh `DT + Enter` ở Tab Dầm)")
        if missing_ct:
            miss_parts.append("**Dầm chân thang (CT)** tại Đà kiềng / tầng xuất phát (gõ lệnh `CT + Enter` ở Tab Dầm)")
        wc1, wc2 = st.columns([2.6, 1.0], gap="small")
        with wc1:
            st.warning(
                "⚠️ **Chưa khai báo đủ dầm gối cầu thang:** Thiếu "
                + " và ".join(miss_parts)
                + ". Hãy quay về **Tab Dầm** để vẽ mới hoặc gán vai trò `DT`/`CT` cho dầm có sẵn để cầu thang tự động bắt dính và truyền tải chính xác vào FEM 2D/3D."
            )
        with wc2:
            st.button(
                "➖ Quay về Tab Dầm vẽ DT / CT",
                key=f"btn_stair_jump_beam_{ver}_{sel_s_idx}",
                width="stretch",
                on_click=_jump_to_beam_subtab,
                help="Chuyển thẳng sang Sub-tab 2. Dầm để vẽ hoặc gán Dầm chiếu tới (DT) và Dầm chân thang (CT).",
            )
    else:
        st.caption(
            f"✅ Đã nhận diện **{sb_stat.get('dt_count', 0)} Dầm chiếu tới (DT)** và **{sb_stat.get('ct_count', 0)} Dầm chân thang (CT)**. "
            "Click trực tiếp vào dầm **DT** màu cam trên bản vẽ để neo cầu thang (Trái / Giữa / Phải), chọn Có/Không **DCN** và cấu hình **Thang máy** ngay tại bảng Thuộc tính bên phải."
        )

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

    sw = info.stairwell
    if getattr(sw, "enabled", False):
        st_ld = calc_stairwell_plan_loads(info, sel_s_idx)
        stc_lbl = STAIR_TYPE_OPTIONS.get(str(getattr(sw, "stair_type_code", "2_ve_chu_U")), "Cầu thang bộ")
        dcn_txt = (
            f"Có DCN (200×{int(sw.landing_beam_h_mm)} mm)"
            if bool(getattr(sw, "has_landing_beam", True)) and str(sw.stair_type_code) not in ("1_ve_thang", "thang_tron", "thang_xoan_oc")
            else "Không DCN (bản gãy khúc tự mang)"
        )
        m1, m2, m3, m4 = st.columns(4, gap="small")
        m1.metric("🤖 Tĩnh tải quy đổi", f"{st_ld['gd_eq_kN_m2']:.2f} kN/m²", f"g_k = {st_ld['gk_eq_kN_m2']:.2f} kN/m²")
        m2.metric("🤖 Hoạt tải quy đổi", f"{st_ld['qd_eq_kN_m2']:.2f} kN/m²", f"q_k = {st_ld['qk_eq_kN_m2']:.2f} kN/m²")
        m3.metric("🤖 Tổng tải ô thang", f"{st_ld['P_des_kN']:.1f} kN", f"P_tc = {st_ld['P_std_kN']:.1f} kN")
        m4.metric("🤖 Sơ đồ gối", dcn_txt[:22], f"Neo DT: {getattr(sw, 'dt_anchor', 'Giữa')}")
        st.caption(f"🪜 **{stc_lbl}** • {st_ld.get('transfer_desc', '')}")
    return False
