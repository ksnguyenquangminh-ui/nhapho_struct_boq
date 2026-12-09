"""Hằng số và hàm điều phối session_state dùng chung cho phân hệ Thiết kế MEP."""

from __future__ import annotations

from typing import Dict, List, Tuple

import streamlit as st

from core.mep import (
    MEPProjectInput,
    build_mep_input_from_project,
    compute_structure_mep_sync_sig,
    run_full_mep_design,
    smart_sync_mep_input_from_project,
)
from core.mep.mep_plumbing_models import MEPFullDesignResult
from core.project_profile import MEP_WORKFLOW_MODULES
from models.project_model import ProjectInfo
from ui.components.sidebar import request_scroll_to_top

_MEP_SHORT_STEPS = [
    "1. Công năng & Thiết bị",
    "2. Thiết kế Điện",
    "3. Cấp nước & Bơm",
    "4. Thoát nước & Bể",
    "5. Đấu nối & 3D Tổng",
    "6. BOQ & Hồ sơ",
]

_MEP_PLOTLY_CFG = {
    "scrollZoom": True,
    "doubleClick": "reset",
    "displayModeBar": True,
    "displaylogo": False,
}

_AC_BTU_OPTS = [0, 9000, 12000, 18000, 24000]


def _default_story_label(story_index: int, num_stories: int) -> str:
    if story_index == -1:
        return "Tầng hầm"
    if story_index == 0:
        return "Tầng 1 (Trệt)"
    if story_index == num_stories - 1 and num_stories >= 3:
        return f"Tầng {story_index + 1} (Tum / Sân thượng)"
    return f"Tầng {story_index + 1}"


def _get_mep_story_options(mep_in: MEPProjectInput) -> Tuple[List[int], Dict[int, str]]:
    """Trả về đầy đủ danh sách chỉ số tầng & nhãn hiển thị (kể cả khi đổi lên 7–12 tầng hoặc tầng trống)."""
    n_st = max(
        1,
        int(getattr(mep_in, "num_stories", 1) or 1),
        len(getattr(mep_in, "story_heights_m", None) or []),
    )
    opts_set = set(range(n_st))
    if bool(getattr(mep_in, "has_basement", False)):
        opts_set.add(-1)
    for r in getattr(mep_in, "rooms", None) or []:
        opts_set.add(int(r.story_index))
    story_opts = sorted(opts_set) or [0]
    story_lbls: Dict[int, str] = {}
    for s in story_opts:
        lbl = next((r.story_name for r in mep_in.rooms if r.story_index == s and r.story_name), "")
        story_lbls[s] = lbl or _default_story_label(s, n_st)
    return story_opts, story_lbls


def _story_selector(mep_in: MEPProjectInput, key: str, label: str = "Chọn tầng xem mặt bằng 2D:") -> int:
    story_opts, story_lbls = _get_mep_story_options(mep_in)
    return int(
        st.selectbox(
            label,
            story_opts,
            index=0,
            format_func=lambda s: story_lbls[s],
            key=key,
            help="Chọn tầng cần xem bản vẽ mặt bằng 2D (cuộn chuột để phóng to/thu nhỏ, kéo chuột để di chuyển).",
        )
    )


def _get_or_init_mep_input(info: ProjectInfo, ver: int) -> MEPProjectInput:
    key = f"_mep_input_{ver}"
    cur = st.session_state.get(key)
    cur_struct_sig = compute_structure_mep_sync_sig(info)
    if isinstance(cur, MEPProjectInput):
        # Tự động Smart Sync khi đang bám mô hình Kết cấu mà số tầng / hình học / tường vừa đổi (VD: 5 tầng -> 7 tầng)
        if getattr(cur, "source_mode", "from_structure") == "from_structure":
            expected_n = len(getattr(info, "stories", None) or [])
            if (cur.struct_sync_sig != cur_struct_sig) or (expected_n > 0 and cur.num_stories != expected_n):
                synced = smart_sync_mep_input_from_project(info, cur)
                st.session_state[key] = synced
                if st.session_state.get(f"_mep_struct_confirmed_sig_{ver}"):
                    st.session_state[f"_mep_struct_confirmed_sig_{ver}"] = cur_struct_sig
                st.session_state[f"_mep_room_rev_{ver}"] = int(st.session_state.get(f"_mep_room_rev_{ver}", 0)) + 1
                st.session_state.pop(f"_mep_result_sig_{ver}", None)
                return synced
        return cur
    mep_in = build_mep_input_from_project(info)
    st.session_state[key] = mep_in
    return mep_in


def _get_or_run_mep_result(mep_in: MEPProjectInput, ver: int) -> MEPFullDesignResult:
    res_key = f"_mep_result_{ver}"
    sig_key = f"_mep_result_sig_{ver}"
    cur_sig = repr(mep_in.to_dict())
    cached = st.session_state.get(res_key)
    if isinstance(cached, MEPFullDesignResult) and st.session_state.get(sig_key) == cur_sig:
        return cached
    full_res = run_full_mep_design(mep_in)
    st.session_state[res_key] = full_res
    st.session_state[sig_key] = cur_sig
    return full_res


def _set_mep_step(ver: int, idx: int) -> None:
    if 0 <= idx < len(MEP_WORKFLOW_MODULES):
        st.session_state[f"mep_active_mod_{ver}"] = MEP_WORKFLOW_MODULES[idx]
        request_scroll_to_top()
