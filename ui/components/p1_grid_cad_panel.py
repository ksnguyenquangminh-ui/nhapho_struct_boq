"""Panel Khung CAD Lưới trục chuẩn X–Y dùng chung `struct_cad_editor` tại Tab Thông tin dự án (Đợt 110B)."""

from __future__ import annotations

from typing import Callable, Optional

import streamlit as st

from core.geometry.grid_cad_sync import apply_grid_cad_commit, build_grid_cad_payload
from models.project_model import ProjectInfo
from ui.components.struct_cad_editor import render_struct_grid_cad_editor


def sync_pending_grid_inputs_from_cad(ver: int) -> None:
    """Đồng bộ giá trị 2 ô text_input nhịp X/Y trước khi khởi tạo widget sau khi Chốt trên Khung CAD Lưới trục."""
    pending = st.session_state.pop(f"_p1_grid_cad_pending_inputs_{ver}", None)
    if isinstance(pending, (tuple, list)) and len(pending) == 2:
        st.session_state[f"grid_x_{ver}"] = str(pending[0])
        st.session_state[f"grid_y_{ver}"] = str(pending[1])


def render_p1_grid_cad_editor_panel(
    info: ProjectInfo,
    ver: int,
    dark_bg: bool,
    on_committed: Optional[Callable[[], None]] = None,
) -> None:
    """Hiển thị Khung CAD Lưới trục đồng bộ toàn hệ thống (chỉ mở Layer Trục, hỗ trợ vẽ/Move/Copy/Xóa trục)."""
    lock_key = f"_p1_grid_cad_locked_{ver}"
    last_ts_key = f"_p1_grid_cad_last_ts_{ver}"
    locked = bool(st.session_state.get(lock_key, False))
    payload = build_grid_cad_payload(info, locked=locked)
    rev = int(st.session_state.get("layout_rev", 0))

    ev = render_struct_grid_cad_editor(
        payload=payload,
        key=f"p1_master_grid_cad_{ver}",
        rev=rev,
        dark_bg=bool(dark_bg),
    )

    if isinstance(ev, dict) and ev.get("mode") == "grid":
        ev_ts = ev.get("event_ts")
        if ev_ts and ev_ts != st.session_state.get(last_ts_key):
            st.session_state[last_ts_key] = ev_ts
            act = str(ev.get("action") or "")
            if act == "unlock_edit":
                st.session_state[lock_key] = False
                st.rerun()
            elif act == "commit_lock":
                st.session_state[lock_key] = True
                res = apply_grid_cad_commit(
                    info,
                    ev.get("grid_x_m") or [],
                    ev.get("grid_y_m") or [],
                )
                if res["changed"]:
                    x_s = "; ".join(str(v) for v in res["x_spans_m"])
                    y_s = "; ".join(str(v) for v in res["y_spans_m"])
                    st.session_state[f"_p1_grid_cad_pending_inputs_{ver}"] = (x_s, y_s)
                    st.session_state.layout_rev = rev + 1
                    if on_committed is not None:
                        on_committed()
                st.rerun()
