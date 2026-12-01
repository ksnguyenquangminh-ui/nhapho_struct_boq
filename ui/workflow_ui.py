"""
ui/workflow_ui.py
Các thành phần giao diện điều hướng tuần tự và nút Xác nhận Đỏ/Xanh
tương thích chủ đề Nguyễn Gia Dark cho nhapho_struct_boq.
"""

from __future__ import annotations

from typing import Any, Callable, Optional
import streamlit as st

from core.workflow_state import (
    MAIN_STEPS,
    STEP1_INPUT_SUBTABS,
    STEP1_TOP_TABS,
    clear_design_feedback_alerts,
    commit_node,
    evaluate_node_status,
    get_prev_next_nodes,
    get_workflow_state,
    is_node_confirmed,
    is_p1_subtab_unlocked,
    is_p1_top_tab_unlocked,
    is_step_unlocked,
    navigate_to_node,
)


def inject_workflow_css() -> None:
    """Nhúng CSS đúng 1 lần mỗi lượt render cho nút Đỏ/Xanh và thanh Stepper (Nguyễn Gia Dark)."""
    _rid = st.session_state.get("_render_run_id")
    if _rid is not None:
        if st.session_state.get("_wf_css_injected_rid") == _rid:
            return
        st.session_state["_wf_css_injected_rid"] = _rid
    st.markdown(
        """
        <style>
        /* Ẩn triệt để khung chứa marker để các nút trong cùng hàng cột thẳng tắp 100% */
        div.element-container:has(.ng-btn-red),
        div.element-container:has(.ng-btn-red-locked),
        div.element-container:has(.ng-btn-green),
        div.element-container:has(.ng-tab-active),
        div.element-container:has(.ng-tab-done),
        div.element-container:has(.ng-tab-locked),
        div.stElementContainer:has(.ng-btn-red),
        div.stElementContainer:has(.ng-btn-red-locked),
        div.stElementContainer:has(.ng-btn-green),
        div.stElementContainer:has(.ng-tab-active),
        div.stElementContainer:has(.ng-tab-done),
        div.stElementContainer:has(.ng-tab-locked) {
            display: none !important;
            height: 0 !important;
            margin: 0 !important;
            padding: 0 !important;
        }

        /* Nút trạng thái ĐỎ (Chưa xác nhận / Cần xác nhận lại) */
        div.element-container:has(.ng-btn-red) + div.element-container button,
        div.stElementContainer:has(.ng-btn-red) + div.stElementContainer button {
            background-color: #C92A2A !important;
            color: #FFFFFF !important;
            border: 1px solid #FF6B6B !important;
            font-weight: 700 !important;
            border-radius: 8px !important;
        }
        div.element-container:has(.ng-btn-red) + div.element-container button:hover:not(:disabled),
        div.stElementContainer:has(.ng-btn-red) + div.stElementContainer button:hover:not(:disabled) {
            background-color: #E03131 !important;
            border-color: #FFA8A8 !important;
        }

        /* Nút trạng thái ĐỎ BỊ KHÓA (Nút Tiếp tục khi chưa xác nhận) */
        div.element-container:has(.ng-btn-red-locked) + div.element-container button,
        div.stElementContainer:has(.ng-btn-red-locked) + div.stElementContainer button {
            background-color: #7A1C1C !important;
            color: #FFD6D6 !important;
            border: 1px dashed #E03131 !important;
            opacity: 0.90 !important;
            font-weight: 600 !important;
            border-radius: 8px !important;
            cursor: not-allowed !important;
        }

        /* Nút trạng thái XANH (Đã xác nhận / Mở khóa đi tiếp) */
        div.element-container:has(.ng-btn-green) + div.element-container button,
        div.stElementContainer:has(.ng-btn-green) + div.stElementContainer button {
            background-color: #1B874B !important;
            color: #FFFFFF !important;
            border: 1px solid #40C057 !important;
            font-weight: 700 !important;
            border-radius: 8px !important;
        }
        div.element-container:has(.ng-btn-green) + div.element-container button:hover:not(:disabled),
        div.stElementContainer:has(.ng-btn-green) + div.stElementContainer button:hover:not(:disabled) {
            background-color: #23A25B !important;
            border-color: #69DB7C !important;
        }

        /* Nút bước/tab đang chọn (Active) */
        div.element-container:has(.ng-tab-active) + div.element-container button,
        div.stElementContainer:has(.ng-tab-active) + div.stElementContainer button {
            background-color: #1C7ED6 !important;
            color: #FFFFFF !important;
            border: 1px solid #74C0FC !important;
            font-weight: 700 !important;
            border-radius: 8px !important;
        }

        /* Nút bước/tab đã hoàn thành (Done) */
        div.element-container:has(.ng-tab-done) + div.element-container button,
        div.stElementContainer:has(.ng-tab-done) + div.stElementContainer button {
            background-color: #163A2B !important;
            color: #8CE99A !important;
            border: 1px solid #2F9E44 !important;
            font-weight: 600 !important;
            border-radius: 8px !important;
        }

        /* Nút bước/tab đang bị khóa (Locked) */
        div.element-container:has(.ng-tab-locked) + div.element-container button,
        div.stElementContainer:has(.ng-tab-locked) + div.stElementContainer button {
            background-color: #25262B !important;
            color: #868E96 !important;
            border: 1px dashed #495057 !important;
            border-radius: 8px !important;
        }

        /* Banner cảnh báo thay đổi thông số */
        .ng-dirty-banner {
            background: rgba(201, 42, 42, 0.16);
            border-left: 4px solid #FA5252;
            padding: 10px 14px;
            border-radius: 6px;
            margin: 10px 0;
            color: #FFE3E3;
            font-size: 0.92rem;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


def _marker(css_class: str) -> None:
    st.markdown(f'<span class="{css_class}" style="display:none"></span>', unsafe_allow_html=True)


def render_main_stepper() -> str:
    """Hiển thị thanh điều hướng 6 bước chính có khóa nhảy cóc. Trả về active_step."""
    inject_workflow_css()
    state = get_workflow_state()
    active_step = state["active_step"]

    cols = st.columns(len(MAIN_STEPS))
    for col, (step_id, label) in zip(cols, MAIN_STEPS):
        unlocked = is_step_unlocked(step_id)
        done = (
            is_node_confirmed("step1_overview_3d")
            if step_id == "step1"
            else is_node_confirmed(step_id)
        )

        with col:
            if step_id == active_step:
                _marker("ng-tab-active")
                prefix = "▶ "
            elif done:
                _marker("ng-tab-done")
                prefix = "✓ "
            elif not unlocked:
                _marker("ng-tab-locked")
                prefix = "🔒 "
            else:
                prefix = ""

            if st.button(
                f"{prefix}{label}",
                key=f"main_step_btn_{step_id}",
                disabled=not unlocked,
                use_container_width=True,
            ):
                state["active_step"] = step_id
                st.rerun()

    st.divider()
    return state["active_step"]


def render_step1_top_tabs() -> str:
    """Hiển thị 2 tab cấp 1 của Bước 1: Thông tin dự án -> Thông số đầu vào."""
    state = get_workflow_state()
    active_top = state["active_p1_top_tab"]

    cols = st.columns(len(STEP1_TOP_TABS))
    for col, (tab_id, label) in zip(cols, STEP1_TOP_TABS):
        unlocked = is_p1_top_tab_unlocked(tab_id)
        done = (
            is_node_confirmed("step1_project_info")
            if tab_id == "project_info"
            else is_node_confirmed("step1_overview_3d")
        )

        with col:
            if tab_id == active_top:
                _marker("ng-tab-active")
                prefix = "▶ "
            elif done:
                _marker("ng-tab-done")
                prefix = "✓ "
            elif not unlocked:
                _marker("ng-tab-locked")
                prefix = "🔒 "
            else:
                prefix = ""

            if st.button(
                f"{prefix}{label}",
                key=f"p1_top_tab_{tab_id}",
                disabled=not unlocked,
                use_container_width=True,
            ):
                state["active_p1_top_tab"] = tab_id
                st.rerun()

    return state["active_p1_top_tab"]


def render_step1_input_subtabs() -> str:
    """
    Hiển thị 6 sub-tab tuần tự trong 'Thông số đầu vào':
    Cột -> Dầm -> Sàn -> Cầu thang -> Phần ngầm -> Sơ bộ toàn nhà.
    """
    state = get_workflow_state()
    active_sub = state["active_p1_subtab"]

    cols = st.columns(len(STEP1_INPUT_SUBTABS))
    for idx, (col, (sub_id, label)) in enumerate(zip(cols, STEP1_INPUT_SUBTABS), start=1):
        unlocked = is_p1_subtab_unlocked(sub_id)
        done = is_node_confirmed(f"step1_{sub_id}")

        with col:
            if sub_id == active_sub:
                _marker("ng-tab-active")
                prefix = f"{idx}. "
            elif done:
                _marker("ng-tab-done")
                prefix = "✓ "
            elif not unlocked:
                _marker("ng-tab-locked")
                prefix = "🔒 "
            else:
                prefix = f"{idx}. "

            if st.button(
                f"{prefix}{label}",
                key=f"p1_subtab_{sub_id}",
                disabled=not unlocked,
                use_container_width=True,
            ):
                state["active_p1_subtab"] = sub_id
                st.rerun()

    return state["active_p1_subtab"]


def render_design_feedback_banner() -> None:
    """Hiển thị cảnh báo cấu kiện không đạt được đẩy từ Bước 4 về Bước 1."""
    state = get_workflow_state()
    alerts = state.get("design_feedback_alerts", [])
    if not alerts:
        return

    with st.container():
        st.error(
            "⚠️ **Cảnh báo từ Bước 4 (Thiết kế kết cấu không đạt):** "
            "Vui lòng điều chỉnh tiết diện các cấu kiện dưới đây, sau đó nhấn Xác nhận và tiếp tục lại quy trình."
        )
        for item in alerts:
            elem = item.get("element", "Cấu kiện")
            issue = item.get("issue", "")
            suggestion = item.get("suggestion", "")
            st.markdown(f"- **{elem}:** {issue}" + (f" → *Đề xuất:* {suggestion}" if suggestion else ""))

        if st.button("Đã xem & ẩn cảnh báo này", key="clear_step4_alerts_btn"):
            clear_design_feedback_alerts()
            st.rerun()


def apply_workflow_navigation(target_node: str) -> None:
    """Callback đổi node mục tiêu trước lượt render (1 lần render duy nhất, không double rerun)."""
    navigate_to_node(target_node)
    from ui.components.sidebar import STEPS

    _step_map = {
        "step1": STEPS[0],
        "step2": STEPS[1],
        "step3": STEPS[2],
        "step4": STEPS[3],
        "step5": STEPS[4],
        "step6": STEPS[5],
    }
    _tgt_step = "step1" if target_node.startswith("step1") else target_node
    if _tgt_step in _step_map:
        st.session_state["nav_step"] = _step_map[_tgt_step]
    try:
        from ui.components.sidebar import request_scroll_to_top as _rst
        _rst()
    except Exception:
        st.session_state["_need_scroll_top"] = True
        st.session_state["_scroll_top_nonce"] = int(st.session_state.get("_scroll_top_nonce", 0)) + 1


def jump_to_workflow_node(target_node: str) -> None:
    """Chuyển sang node mục tiêu, đồng bộ nav_step sidebar và tự cuộn lên đầu trang."""
    apply_workflow_navigation(target_node)
    try:
        st.rerun(scope="app")
    except TypeError:
        st.rerun()


def render_confirm_and_nav_bar(
    node_id: str,
    current_payload: Any,
    confirm_label: str,
    next_label: Optional[str] = None,
    prev_label: str = "◀ Quay lại bước trước",
    dirty_warning_text: Optional[str] = None,
    on_confirm: Optional[Callable[[], None]] = None,
    on_invalidate_downstream: Optional[Callable[[list], None]] = None,
    final_action_label: Optional[str] = None,
    final_action_node: Optional[str] = None,
) -> str:
    """
    Vẽ thanh thao tác chuẩn ở cuối mỗi tab/bước (đồng nhất Bước 1 → Bước 6):
    - Nếu thông số đã xác nhận trước đó nhưng bị sửa -> hiện cảnh báo & đổi nút về màu ĐỎ.
    - Nút Xác nhận: ĐỎ khi chưa xác nhận/dirty -> XANH sau khi nhấn.
    - Nút Tiếp tục: ĐỎ & KHÓA khi chưa xanh -> XANH & MỞ KHÓA khi đã xác nhận (nhấn tự cuộn lên đầu trang).
    - Nút Quay lại: luôn cho phép quay lại tab/bước trước và tự cuộn lên đầu trang.
    Trả về trạng thái hiện tại ('unconfirmed' | 'dirty' | 'confirmed').
    """
    status = evaluate_node_status(node_id, current_payload)
    prev_node, next_node = get_prev_next_nodes(node_id)

    st.markdown("---")

    if status == "dirty":
        msg = (
            dirty_warning_text
            or f"⚠️ Thông số trong mục này vừa được thay đổi. Vui lòng nhấn lại nút <b>\"{confirm_label}\"</b> để đồng bộ dữ liệu cho các bước còn lại."
        )
        st.markdown(f'<div class="ng-dirty-banner">{msg}</div>', unsafe_allow_html=True)

    c_prev, c_confirm, c_next = st.columns([1.0, 1.35, 1.0], gap="small")

    # 1. Nút Quay lại (dùng on_click để chuyển mượt trong 1 lượt render)
    with c_prev:
        if prev_node is not None:
            st.button(
                prev_label,
                key=f"nav_prev_{node_id}",
                use_container_width=True,
                on_click=apply_workflow_navigation,
                args=(prev_node,),
            )

    # 2. Nút Xác nhận (Đỏ -> Xanh)
    with c_confirm:
        is_confirmed = status == "confirmed"
        _marker("ng-btn-green" if is_confirmed else "ng-btn-red")
        btn_text = f"✓ {confirm_label}" if is_confirmed else f"● {confirm_label}"
        if st.button(btn_text, key=f"confirm_btn_{node_id}", use_container_width=True):
            if not is_confirmed:
                invalidated = commit_node(
                    node_id=node_id,
                    current_payload=current_payload,
                    on_sync=on_confirm,
                    invalidate_downstream=True,
                )
                if invalidated and on_invalidate_downstream is not None:
                    on_invalidate_downstream(invalidated)
                try:
                    st.rerun(scope="app")
                except TypeError:
                    st.rerun()

    # 3. Nút Tiếp tục (Đỏ & Khóa -> Xanh & Mở) hoặc nút kết thúc (Bước 6)
    with c_next:
        is_confirmed = status == "confirmed"
        if next_node is not None and next_label:
            _marker("ng-btn-green" if is_confirmed else "ng-btn-red-locked")
            nav_text = f"{next_label} ▶" if is_confirmed else f"🔒 {next_label}"
            st.button(
                nav_text,
                key=f"nav_next_{node_id}",
                disabled=not is_confirmed,
                use_container_width=True,
                on_click=apply_workflow_navigation,
                args=(next_node,),
            )
        elif final_action_node and final_action_label:
            _marker("ng-btn-green" if is_confirmed else "ng-btn-red-locked")
            fin_text = final_action_label if is_confirmed else f"🔒 {final_action_label}"
            st.button(
                fin_text,
                key=f"nav_final_{node_id}",
                disabled=not is_confirmed,
                use_container_width=True,
                on_click=apply_workflow_navigation,
                args=(final_action_node,),
            )

    return status
