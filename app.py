"""Điểm khởi chạy chính của ứng dụng Web Thiết kế Kết cấu & BOQ Nhà phố (< 7 tầng) — Nạp lười theo trang."""

import importlib
from types import ModuleType
from typing import Dict

import streamlit as st

from models.geometry_model import BuildingGeometry
from models.project_model import ProjectInfo
from models.result_model import ProjectResults
from ui.components.sidebar import (
    STEPS,
    inject_click_to_activate_charts,
    render_scroll_to_top_if_needed,
    render_scroll_top_anchor,
    render_sidebar,
    render_step_nav_bottom,
    render_step_nav_top,
)
from ui.ui_helpers import render_author_footer, render_brand_and_theme_sidebar

# Ánh xạ từng Bước sang đường dẫn module để chỉ import đúng trang đang mở (giảm mạnh độ trễ khởi động & chuyển trang)
STEP_MODULE_MAP: Dict[str, str] = {
    STEPS[0]: "ui.pages.p1_project_setup",
    STEPS[1]: "ui.pages.p2_loads",
    STEPS[2]: "ui.pages.p3_analysis",
    STEPS[3]: "ui.pages.p4_rebar_design",
    STEPS[4]: "ui.pages.p5_boq",
    STEPS[5]: "ui.pages.p6_export",
}

_DERIVED_CACHE_KEYS = (
    "_prelim_cache_key",
    "_prelim_cache_report",
    "_lt_cache_key",
    "_lt_cache_report",
    "_p3_audit_cache",
    "_p3_solved_sig",
    "_p3_solved_opts",
    "_p3_pv_bundle",
    "_p3_pv_bundle_key",
    "_p3_eq_cache_id",
    "building_analysis",
    "frame_bundle",
    "prelim_applied_snapshot",
    "prelim_draft_selections",
    "prelim_custom_applied",
    "all_column_base_loads",
    "boq_report",
    "boq_sync_sig",
    "boq_bbs_sync_info",
    "p2_bl_rev",
    "p2_wall_rev",
    "p4_slab_sync_sig",
    "p4_beam_sync_sig",
    "p4_col_sync_sig",
    "p4_fnd_sync_sig",
    "_p6_export_cache_sig",
    "_p6_export_cache_bundle",
    "ng_workflow_state",
    "_p1_project_info_confirmed_sig",
)


def load_step_module(step_label: str) -> ModuleType:
    """Nạp lười (lazy-import) đúng module của trang đang chọn."""
    mod_name = STEP_MODULE_MAP.get(step_label, STEP_MODULE_MAP[STEPS[0]])
    return importlib.import_module(mod_name)


def clear_derived_caches(state: Dict) -> None:
    """Dọn sạch toàn bộ bộ đệm tính toán cũ (Bước 1 -> Bước 6) khi nạp/tạo mới dự án."""
    for key in _DERIVED_CACHE_KEYS:
        state.pop(key, None)


def init_session_state() -> None:
    if "project_info" not in st.session_state:
        st.session_state.project_info = ProjectInfo()
    if "geometry" not in st.session_state:
        st.session_state.geometry = BuildingGeometry()
    if "results" not in st.session_state:
        st.session_state.results = ProjectResults()
    if "project_version" not in st.session_state:
        st.session_state.project_version = 0
    if "workspace_branch" not in st.session_state:
        st.session_state.workspace_branch = "home"

    cur_ver = st.session_state.project_version
    if st.session_state.get("_app_synced_project_ver") != cur_ver:
        if "_app_synced_project_ver" in st.session_state:
            clear_derived_caches(st.session_state)
        st.session_state._app_synced_project_ver = cur_ver


def main() -> None:
    st.set_page_config(
        page_title="Kết cấu & BOQ Nhà phố (< 7 tầng)",
        page_icon="🏗️",
        layout="wide",
    )

    init_session_state()
    st.session_state["_render_run_id"] = int(st.session_state.get("_render_run_id", 0)) + 1
    st.markdown(
        """<style id="nhapho-hide-code-toolbar">
        [data-testid="stToolbarActions"],
        .stAppDeployButton,
        header a[href*="github.com"] {
            display: none !important;
        }
        /* Khử nháy mờ & giật khung khi chuyển bước/tab */
        [data-stale="true"],
        .stale-element,
        div[data-testid="stVerticalBlock"][data-stale="true"] {
            opacity: 1 !important;
            transition: none !important;
            filter: none !important;
        }
        section.stMain,
        [data-testid="stAppViewContainer"] {
            scroll-behavior: auto !important;
        }
        </style>""",
        unsafe_allow_html=True,
    )
    render_brand_and_theme_sidebar()
    selected_step = render_sidebar()

    # Nếu thao tác trong Sidebar (nạp JSON / tạo mới) vừa tăng project_version -> làm sạch cache ngay trong lượt này
    cur_ver = st.session_state.get("project_version", 0)
    if st.session_state.get("_app_synced_project_ver") != cur_ver:
        clear_derived_caches(st.session_state)
        st.session_state._app_synced_project_ver = cur_ver

    render_scroll_top_anchor()
    _branch = str(st.session_state.get("workspace_branch", "home"))
    from core.public_web_guard import is_public_web_mode, validate_public_web_problem_size
    from utils.perf_cache import evict_session_memory_for_public_web
    evict_session_memory_for_public_web(st.session_state, active_branch=_branch, active_step=selected_step)
    if is_public_web_mode():
        _pw_chk = validate_public_web_problem_size(st.session_state.project_info, branch=_branch)
        if not _pw_chk["ok"]:
            st.warning("⚠️ Chế độ Web công khai (PUBLIC_WEB_MODE=1): " + " • ".join(_pw_chk["violations"]))
    if _branch == "home":
        importlib.import_module("ui.pages.p0_project_profile").render()
    elif _branch == "design_steel":
        render_step_nav_top(STEPS[0])
        importlib.import_module("ui.pages.p_steel_design").render()
    elif _branch == "design_mep":
        render_step_nav_top(STEPS[0])
        importlib.import_module("ui.pages.p_mep_design").render()
    else:
        render_step_nav_top(selected_step)
        page_mod = load_step_module(selected_step)
        page_mod.render()
        render_step_nav_bottom(selected_step)
    render_author_footer()
    inject_click_to_activate_charts()
    render_scroll_to_top_if_needed(with_anchor=False)


if __name__ == "__main__":
    main()
