"""Thanh điều hướng quy trình 6 bước có dẫn hướng, trạng thái đồng bộ thời gian thực và chạy thử 1 chạm."""

import logging
from pathlib import Path
from typing import Dict

import streamlit as st

from models.geometry_model import BuildingGeometry
from models.project_model import (
    ProjectInfo,
    resolve_effective_building_grade,
)
from models.result_model import ProjectResults
from core.workflow_state import (
    get_workflow_state,
    is_node_confirmed,
    is_step1_all_applied,
    sync_step2_to_6_gates_from_statuses,
    unlock_all_nodes_for_loaded_project,
)
from ui.workflow_ui import inject_workflow_css
from utils.project_io import (
    get_suggested_project_filename,
    is_cloud_runtime,
    list_saved_projects,
    load_project,
    load_project_file_with_meta,
    load_project_with_meta,
    save_project_to_path,
    serialize_project_bytes,
)
from utils.native_file_dialog import (
    build_web_save_as_button_html,
    pick_open_file_path,
    pick_save_file_path,
)

logger = logging.getLogger(__name__)

from ui.components.viewport_scroll import (  # noqa: F401
    inject_click_to_activate_charts,
    render_scroll_to_top_if_needed,
    render_scroll_top_anchor,
    request_scroll_to_top,
)
from core.project_profile import (
    MEP_DOMAIN_INDUSTRIAL,
    MEP_DOMAIN_TOWNHOUSE,
    MEP_WORKFLOW_MODULES,
    PROJECT_DOMAIN_INDUSTRIAL,
    PROJECT_DOMAIN_TOWNHOUSE,
    STEEL_MULTI_WORKFLOW_MODULES,
    STEEL_WORKFLOW_MODULES,
    WORKSPACE_BRANCH_DESIGN,
    WORKSPACE_BRANCH_HOME,
    WORKSPACE_BRANCH_MEP,
    WORKSPACE_BRANCH_STEEL,
    WORKSPACE_BRANCH_TOWNHOUSE,
    get_effective_display_area_m2,
    hydrate_shared_profile_from_legacy,
)
from ui.components.workflow_status import (  # noqa: F401
    STEPS,
    _compute_sigs_light,
    _compute_stair_sig_light,
    get_workflow_step_statuses,
)

STEP_SHORT_LABELS = [
    "1. Thông Số",
    "2. Tải trọng",
    "3. Nội lực",
    "4. Cốt thép",
    "5. BOQ",
    "6. Xuất HS",
]

STEP_GUIDES: Dict[str, Dict[str, str]] = {
    STEPS[0]: {
        "goal": "Khai báo tên công trình, lưới trục X–Y, số tầng (VD: chọn 5 tầng = Tầng 1, Tầng 2, Tầng 3, Tầng 4, Tầng 5 + Tầng Mái), mặt bằng dầm–sàn (gồm Tầng Mái), cầu thang, vật liệu và địa chất.",
        "subflow": "Thông số chung & Lưới trục → Phân tầng (Tầng 1..N + Tầng Mái) → Dầm–Sàn (tới Tầng Mái) & Cột → Mô hình 3D soi cấu kiện → Áp dụng đồng bộ",
        "next_hint": "Tiếp tục đến tab Thông số đầu vào để thiết kế mô hình kết cấu công trình.",
    },
    STEPS[1]: {
        "goal": "Khai báo cấu tạo hoàn thiện sàn, tường xây trên dầm/sàn, tải đặc biệt, kiểm tra dòng truyền tải 4 cấp và tải gió.",
        "subflow": "Tĩnh/Hoạt tải & Tải đặc biệt → Tải trọng Tường → Sơ đồ Truyền tải 4 cấp → Tải trọng Gió từng tầng",
        "next_hint": "Xác nhận sai số bảo toàn truyền tải |Δ| ≈ 0 và vùng gió đúng tiêu chuẩn rồi chuyển sang Bước 3.",
    },
    STEPS[2]: {
        "goal": "Xem trước sơ đồ khung – tải trọng – bảng tổ hợp và bấm chạy giải FEM toàn bộ khung X, khung Y, dầm phụ.",
        "subflow": "Kiểm tra 3 sơ đồ xem trước → Bấm [🚀 Chạy giải Toàn bộ Công trình] → Soát biểu đồ & Kiểm chứng 6 lớp",
        "next_hint": "Khi kiểm chứng FEM 6 lớp báo ĐẠT, chuyển sang Bước 4 để tính và chọn cốt thép toàn nhà.",
    },
    STEPS[3]: {
        "goal": "Tính đồng bộ cốt thép Sàn, Dầm, Cột (2 phương), Móng (2 phương) và Cầu thang; đối chiếu hoặc tự chọn thép nếu cần.",
        "subflow": "Bấm [🚀 Chạy đồng bộ toàn bộ Thiết kế Bước 4] → Soát lần lượt Bản sàn → Dầm → Cột → Móng & Thang",
        "next_hint": "Rà soát trạng thái ĐẠT của các cấu kiện (và Lanh tô/Bể ngầm nếu cần) rồi chuyển sang Bước 5.",
    },
    STEPS[4]: {
        "goal": "Bóc tách khối lượng Đất – Bê tông – Cốt thép – Ván khuôn, khớp Bảng Số hiệu (BBS) & cắt thép cây 11.7m, xem khái toán.",
        "subflow": "Chỉnh hao hụt & đà kiềng → Bấm [🚀 Chạy Bóc tách Khối lượng] → Soát BOQ, BBS 11.7m & Khái toán",
        "next_hint": "Kiểm tra định mức m³ bê tông / kg thép trên m² sàn hợp lý rồi sang Bước 6 tải trọn bộ hồ sơ.",
    },
    STEPS[5]: {
        "goal": "Kiểm tra trạng thái đồng bộ cuối cùng và tải trọn bộ hồ sơ kỹ thuật (Excel BOQ, BBS 11.7m, Word .docx, PDF, AutoCAD .dxf).",
        "subflow": "Soát bảng hoàn tất dữ liệu → Tải từng file lẻ hoặc bấm [📦 TẢI TRỌN BỘ HỒ SƠ (.zip)]",
        "next_hint": "Hoàn tất quy trình thiết kế & xuất trọn bộ hồ sơ kết cấu nhà phố!",
    },
}


def _set_workspace_branch(target_branch: str) -> None:
    """Callback chuyển đổi an toàn giữa Hồ sơ Dự án Chung và 2 nhánh Thiết kế Nhà Phố / Nhà Thép."""
    if target_branch == WORKSPACE_BRANCH_TOWNHOUSE:
        st.session_state["workspace_branch"] = WORKSPACE_BRANCH_TOWNHOUSE
        if st.session_state.get("nav_step") not in STEPS:
            st.session_state["nav_step"] = STEPS[0]
    elif target_branch == WORKSPACE_BRANCH_STEEL:
        st.session_state["workspace_branch"] = WORKSPACE_BRANCH_STEEL
    elif target_branch == WORKSPACE_BRANCH_MEP:
        st.session_state["workspace_branch"] = WORKSPACE_BRANCH_MEP
    else:
        st.session_state["workspace_branch"] = WORKSPACE_BRANCH_HOME
    request_scroll_to_top()


def _set_steel_module(mod_label: str) -> None:
    """Callback chọn phân mục hiển thị trong nhánh Thiết kế Khung Zamil từ Sidebar."""
    ver = int(st.session_state.get("project_version", 0))
    st.session_state["workspace_branch"] = WORKSPACE_BRANCH_STEEL
    st.session_state[f"steel_submode_{ver}"] = "zamil"
    st.session_state[f"steel_active_mod_{ver}"] = mod_label
    request_scroll_to_top()


def _set_steel_multi_module(mod_label: str) -> None:
    """Callback chọn phân mục hiển thị trong nhánh Nhà phố Khung thép từ Sidebar."""
    ver = int(st.session_state.get("project_version", 0))
    st.session_state["workspace_branch"] = WORKSPACE_BRANCH_STEEL
    st.session_state[f"steel_submode_{ver}"] = "townhouse_steel"
    st.session_state[f"steel_multi_mod_{ver}"] = mod_label
    request_scroll_to_top()


def _set_mep_module(mod_label: str) -> None:
    """Callback chọn bước làm việc trong nhánh Thiết kế MEP từ Sidebar."""
    ver = int(st.session_state.get("project_version", 0))
    st.session_state["workspace_branch"] = WORKSPACE_BRANCH_MEP
    st.session_state[f"mep_active_mod_{ver}"] = mod_label
    request_scroll_to_top()


def _set_steel_submode_sb(submode: str) -> None:
    """Callback chuyển giữa Cổng chọn Nhà Thép, Khung Zamil và Nhà phố Khung thép từ Sidebar."""
    ver = int(st.session_state.get("project_version", 0))
    st.session_state["workspace_branch"] = WORKSPACE_BRANCH_STEEL
    st.session_state[f"steel_submode_{ver}"] = submode
    request_scroll_to_top()


def _set_nav_step(target_step: str) -> None:
    """Callback đổi bước an toàn trước lượt render tiếp theo để đồng bộ tuyệt đối với sidebar & workflow."""
    if target_step in STEPS:
        st.session_state["workspace_branch"] = WORKSPACE_BRANCH_TOWNHOUSE
        st.session_state["nav_step"] = target_step
        try:
            get_workflow_state()["active_step"] = f"step{STEPS.index(target_step) + 1}"
        except Exception as exc:
            logger.debug("Không thể đồng bộ active_step (%s) vào workflow_state: %s", target_step, exc)
        request_scroll_to_top()


def _enter_domain_branch(domain: str, target_branch: str, submode: str | None = None) -> None:
    ver = int(st.session_state.get("project_version", 0))
    st.session_state["project_domain"] = domain
    if target_branch == WORKSPACE_BRANCH_MEP:
        st.session_state["mep_domain"] = MEP_DOMAIN_INDUSTRIAL if domain == PROJECT_DOMAIN_INDUSTRIAL else MEP_DOMAIN_TOWNHOUSE
    if target_branch == WORKSPACE_BRANCH_STEEL and submode:
        st.session_state[f"steel_submode_{ver}"] = submode
    _set_workspace_branch(target_branch)


def render_project_context_bar() -> None:
    """Thanh ngữ cảnh dự án ghim gọn đầu trang khi đang làm việc trong 1 trong 2 nhánh."""
    branch = str(st.session_state.get("workspace_branch", WORKSPACE_BRANCH_HOME))
    if branch == WORKSPACE_BRANCH_HOME:
        return

    info: ProjectInfo = st.session_state.project_info
    eff_grade = resolve_effective_building_grade(info)
    eff_area = get_effective_display_area_m2(info, branch=branch)
    ptype = str(getattr(info, "project_type", "Xây mới nhà phố") or "Xây mới nhà phố")
    branch_badge = (
        "📐 Thiết kế Nhà Phố (6 Bước)"
        if branch == WORKSPACE_BRANCH_TOWNHOUSE
        else ("⚡💧 Thiết kế MEP (Điện & Nước)" if branch == WORKSPACE_BRANCH_MEP else "🏗️ Thiết kế Nhà Thép")
    )
    switch_lbl = (
        "🏗️ Sang Nhà Thép"
        if branch == WORKSPACE_BRANCH_TOWNHOUSE
        else "📐 Sang Nhà Phố"
    )
    switch_target = (
        WORKSPACE_BRANCH_STEEL
        if branch == WORKSPACE_BRANCH_TOWNHOUSE
        else WORKSPACE_BRANCH_TOWNHOUSE
    )

    c_info, c_home, c_sw = st.columns([3.8, 0.95, 1.15], gap="small")
    with c_info:
        st.markdown(
            f'<div class="nhapho-ctx-bar">'
            f'<div><b>{branch_badge}</b> &nbsp;•&nbsp; '
            f'<b>{info.project_name}</b> ({info.location}) &nbsp;•&nbsp; '
            f'{ptype} &nbsp;•&nbsp; {info.num_stories} tầng ({eff_grade}) &nbsp;•&nbsp; '
            f'<span style="font-variant-numeric:tabular-nums;">{eff_area:,.1f} m²</span></div>'
            f'</div>',
            unsafe_allow_html=True,
        )
    with c_home:
        st.button(
            "🏠 Hồ sơ Dự án",
            key="ctx_btn_home",
            width="stretch",
            help="Quay về trang Hồ sơ Dự án Chung để chỉnh sửa thông tin hành chính / quy mô.",
            on_click=_set_workspace_branch,
            args=(WORKSPACE_BRANCH_HOME,),
        )
    with c_sw:
        st.button(
            switch_lbl,
            key="ctx_btn_switch_branch",
            width="stretch",
            help="Chuyển nhanh sang nhánh làm việc còn lại trên cùng dữ liệu Hồ sơ Dự án Chung.",
            on_click=_set_workspace_branch,
            args=(switch_target,),
        )


def _open_p1_subtab(tab_idx: int) -> None:
    """Callback chuyển giữa 2 tab chính của Bước 1 (0: Thông tin dự án, 1: Thông số đầu vào) và cuộn lên đầu trang."""
    st.session_state["nav_step"] = STEPS[0]
    if tab_idx == 1:
        st.session_state["_p1_force_open_input_tab"] = True
        st.session_state.pop("_p1_force_open_project_tab", None)
    else:
        st.session_state["_p1_force_open_project_tab"] = True
        st.session_state.pop("_p1_force_open_input_tab", None)
    request_scroll_to_top()


def _responsive_box(key: str):
    """Tạo container gắn key gốc Streamlit để CSS responsive nhận diện nhanh không cần :has()."""
    try:
        return st.container(key=key)
    except TypeError:
        return st.container()


def render_step_nav_top(selected_step: str) -> None:
    """Thanh ngữ cảnh dự án + Thanh tiến trình 6 bước (hiển thị trong nhánh Thiết kế Nhà Phố)."""
    branch = str(st.session_state.get("workspace_branch", WORKSPACE_BRANCH_HOME))
    if branch == WORKSPACE_BRANCH_HOME:
        return

    render_project_context_bar()
    if branch != WORKSPACE_BRANCH_TOWNHOUSE:
        flash_msg = st.session_state.pop("_workflow_flash_msg", None)
        if flash_msg:
            st.success(flash_msg)
        return

    visited = set(st.session_state.get("_visited_steps") or ())
    visited.add(selected_step)
    st.session_state["_visited_steps"] = visited

    statuses = get_workflow_step_statuses(st.session_state)
    done_steps = sum(1 for _s in STEPS if statuses[_s]["code"] == "done")
    cur_idx = STEPS.index(selected_step) if selected_step in STEPS else 0

    inject_workflow_css()
    unlocked_map = sync_step2_to_6_gates_from_statuses(statuses, STEPS)

    # 1. Thanh 6 bước thiết kế kết cấu Nhà Phố
    cols = _responsive_box("nhapho_topnav").columns(len(STEPS), gap="small")
    for idx, (step_full, step_short) in enumerate(zip(STEPS, STEP_SHORT_LABELS)):
        is_active = step_full == selected_step
        is_unlocked = unlocked_map.get(step_full, idx == 0)
        st_info = statuses[step_full]
        is_step_done = is_step1_all_applied() if idx == 0 else is_node_confirmed(f"step{idx + 1}")
        with cols[idx]:
            if is_active:
                _tab_cls = "ng-tab-active"
                icon = "⚠️" if st_info["code"] == "stale" else "🔵"
                help_txt = f"{step_full} — {st_info['detail']}"
            elif not is_unlocked:
                _tab_cls = "ng-tab-locked"
                icon = "🔒"
                help_txt = f"{step_full} — Bị khóa: vui lòng nhấn nút Xác nhận ở bước trước đó."
            elif is_step_done and st_info["code"] != "stale":
                _tab_cls = "ng-tab-done"
                icon = "✓"
                help_txt = f"{step_full} — Đã xác nhận ({st_info['detail']})"
            else:
                _tab_cls = "ng-tab-done"
                icon = "⚠️" if st_info["code"] == "stale" else "▶"
                help_txt = f"{step_full} — {st_info['detail']}"
            st.markdown(f'<span class="{_tab_cls}" style="display:none"></span>', unsafe_allow_html=True)
            st.button(
                f"{icon} {step_short}",
                key=f"top_nav_step_{idx}",
                disabled=not is_unlocked,
                width="stretch",
                help=help_txt,
                on_click=_set_nav_step,
                args=(step_full,),
            )

    # 2. Thanh tiến độ + Thông báo kết quả chạy thử 1 chạm (nếu có)
    st.progress(
        done_steps / 6.0,
        text=f"Tiến độ thiết kế công trình: {done_steps}/6 bước thiết kế hoàn tất & đồng bộ  •  Đang ở: {selected_step}",
    )

    if st.session_state.get("_auto_test_mode"):
        _at_sum = st.session_state.get("_auto_test_summary") or {}
        _at_c1, _at_c2 = st.columns([3.2, 1.1], gap="small")
        with _at_c1:
            st.info(
                f"🧪 **Đang ở Chế độ Test tự động 6 bước** ({_at_sum.get('scenario_label', 'Mẫu 3D')}) — "
                f"ΣN_3D = {_at_sum.get('fem_3d_base_kN', 0):,.1f} kN • "
                f"BT = {_at_sum.get('concrete_m3', 0):.1f} m³ • Thép = {_at_sum.get('rebar_kg', 0):,.0f} kg • "
                f"Đã mở khóa đủ 6 bước để kiểm tra tự do."
            )
        with _at_c2:
            if st.button(
                "🔄 Tắt Test / Trở về ban đầu",
                type="primary",
                width="stretch",
                key="top_btn_exit_auto_test",
                help="Tắt chế độ Test tự động và khôi phục sạch toàn bộ ứng dụng về trạng thái trống ban đầu ở Bước 1.",
            ):
                from core.auto_test_runner import reset_auto_test_to_initial
                reset_auto_test_to_initial(st.session_state, STEPS[0])
                request_scroll_to_top()
                st.rerun()
    flash_msg = st.session_state.pop("_workflow_flash_msg", None)
    if flash_msg:
        st.success(flash_msg)

    # 3. Sổ tay Hướng dẫn sử dụng đầy đủ 6 bước (đã gộp Phạm vi áp dụng & Miễn trừ trách nhiệm)
    if cur_idx == 0:
        from core.technical_scope import GUIDE_6_STEPS_MD

        with st.expander("📖 Hướng dẫn sử dụng Quy trình 6 bước, Phạm vi áp dụng & Miễn trừ trách nhiệm (BTCT & Nhà Thép)", expanded=False):
            st.markdown(GUIDE_6_STEPS_MD)


def render_step_nav_bottom(selected_step: str) -> None:
    """Đã bỏ thanh 'Gợi ý chuyển bước' & 3 nút đáy trùng lặp trên toàn bộ Bước 1–6 (dùng thống nhất thanh Xác nhận Đỏ/Xanh)."""
    return


def render_sidebar() -> str:
    info: ProjectInfo = st.session_state.project_info

    if st.session_state.get("workspace_branch") not in (
        WORKSPACE_BRANCH_HOME,
        WORKSPACE_BRANCH_TOWNHOUSE,
        WORKSPACE_BRANCH_STEEL,
        WORKSPACE_BRANCH_MEP,
    ):
        st.session_state["workspace_branch"] = WORKSPACE_BRANCH_HOME
    branch = str(st.session_state["workspace_branch"])

    if st.session_state.get("nav_step") not in STEPS:
        st.session_state["nav_step"] = STEPS[0]

    statuses = get_workflow_step_statuses(st.session_state)

    unlocked_map = sync_step2_to_6_gates_from_statuses(statuses, STEPS)
    # Bảo vệ: nếu bước hiện tại vừa bị khóa lại do sửa thông số ở bước trước -> đưa về Bước 1
    if branch == WORKSPACE_BRANCH_TOWNHOUSE and not unlocked_map.get(str(st.session_state["nav_step"]), False):
        st.session_state["nav_step"] = STEPS[0]

    with st.sidebar:
        st.markdown('<div class="nhapho-sb-sep"></div>', unsafe_allow_html=True)
        st.markdown('<div class="nhapho-sb-sec">🧭 Không gian làm việc</div>', unsafe_allow_html=True)
        st.button(
            "🏠 Hồ sơ Dự án Chung",
            key="sb_nav_home",
            type="primary" if branch == WORKSPACE_BRANCH_HOME else "secondary",
            width="stretch",
            help="Trang nhập 1 lần thông tin hành chính, các bên & quy mô chung cho toàn dự án.",
            on_click=_set_workspace_branch,
            args=(WORKSPACE_BRANCH_HOME,),
        )
        ver_nav = int(st.session_state.get("project_version", 0))
        cur_mep_dom = str(st.session_state.get("mep_domain", MEP_DOMAIN_TOWNHOUSE))
        cur_st_sub = str(st.session_state.get(f"steel_submode_{ver_nav}", "zamil"))

        st.markdown('<div class="nhapho-sb-sec">🏠 1. Phân hệ Nhà Phố</div>', unsafe_allow_html=True)
        th_c1, th_c2 = st.columns(2, gap="small")
        with th_c1:
            st.button(
                "📐 KC Nhà Phố",
                key="sb_branch_design",
                type="primary" if branch == WORKSPACE_BRANCH_TOWNHOUSE else "secondary",
                width="stretch",
                help="Thiết kế Kết cấu Nhà Phố BTCT 6 bước (Thông số → Xuất hồ sơ).",
                on_click=_enter_domain_branch,
                args=(PROJECT_DOMAIN_TOWNHOUSE, WORKSPACE_BRANCH_TOWNHOUSE, None),
            )
        with th_c2:
            st.button(
                "⚡💧 MEP Phố",
                key="sb_branch_mep",
                type="primary" if (branch == WORKSPACE_BRANCH_MEP and cur_mep_dom == MEP_DOMAIN_TOWNHOUSE) else "secondary",
                width="stretch",
                help="Thiết kế MEP Nhà Phố (Điện & Cấp thoát nước) đồng bộ mô hình từ Sơ bộ toàn nhà.",
                on_click=_enter_domain_branch,
                args=(PROJECT_DOMAIN_TOWNHOUSE, WORKSPACE_BRANCH_MEP, None),
            )
        st.button(
            "🏢 KC Nhà Phố Thép + Sàn Deck",
            key="sb_branch_th_steel",
            type="primary" if (branch == WORKSPACE_BRANCH_STEEL and cur_st_sub == "townhouse_steel") else "secondary",
            width="stretch",
            help="Thiết kế Kết cấu Nhà Phố Khung thép nhiều tầng kết hợp Sàn Deck liên hợp.",
            on_click=_enter_domain_branch,
            args=(PROJECT_DOMAIN_TOWNHOUSE, WORKSPACE_BRANCH_STEEL, "townhouse_steel"),
        )

        st.markdown('<div class="nhapho-sb-sec">🏭 2. Phân hệ Nhà Công Nghiệp</div>', unsafe_allow_html=True)
        in_c1, in_c2 = st.columns(2, gap="small")
        with in_c1:
            st.button(
                "🏭 KC Zamil",
                key="sb_branch_steel",
                type="primary" if (branch == WORKSPACE_BRANCH_STEEL and cur_st_sub != "townhouse_steel") else "secondary",
                width="stretch",
                help="Thiết kế Kết cấu Nhà Xưởng Khung Zamil tiền chế (TCVN 5575:2024).",
                on_click=_enter_domain_branch,
                args=(PROJECT_DOMAIN_INDUSTRIAL, WORKSPACE_BRANCH_STEEL, "zamil"),
            )
        with in_c2:
            st.button(
                "⚡💧 MEP Xưởng",
                key="sb_branch_mep_ind",
                type="primary" if (branch == WORKSPACE_BRANCH_MEP and cur_mep_dom == MEP_DOMAIN_INDUSTRIAL) else "secondary",
                width="stretch",
                help="Thiết kế MEP Nhà Công Nghiệp / Nhà Xưởng (Điện 3 pha, Chiếu sáng, Cấp thoát nước).",
                on_click=_enter_domain_branch,
                args=(PROJECT_DOMAIN_INDUSTRIAL, WORKSPACE_BRANCH_MEP, None),
            )

        selected_step = str(st.session_state["nav_step"])
        if branch == WORKSPACE_BRANCH_TOWNHOUSE:
            st.markdown('<div class="nhapho-sb-sec">📐 Thiết kế Nhà Phố (6 Bước)</div>', unsafe_allow_html=True)
            for sb_idx, step_full in enumerate(STEPS):
                st_item = statuses[step_full]
                is_cur = step_full == selected_step
                is_unlocked = unlocked_map.get(step_full, sb_idx == 0)
                if not is_unlocked:
                    sb_icon = "🔒"
                    sb_help = "Bị khóa — hãy hoàn tất & xác nhận bước trước đó."
                else:
                    sb_icon = "🔵" if is_cur and st_item["code"] != "stale" else st_item["icon"]
                    sb_help = st_item["detail"]
                st.button(
                    f"{sb_icon} {step_full}",
                    key=f"sb_nav_step_{sb_idx}",
                    type="primary" if is_cur else "secondary",
                    disabled=not is_unlocked,
                    width="stretch",
                    help=sb_help,
                    on_click=_set_nav_step,
                    args=(step_full,),
                )
        elif branch == WORKSPACE_BRANCH_MEP:
            st.markdown('<div class="nhapho-sb-sec">⚡💧 Thiết kế MEP (6 Bước)</div>', unsafe_allow_html=True)
            ver_mep = int(st.session_state.get("project_version", 0))
            cur_mep_mod = str(st.session_state.get(f"mep_active_mod_{ver_mep}", MEP_WORKFLOW_MODULES[0]))
            for m_idx, m_lbl in enumerate(MEP_WORKFLOW_MODULES):
                is_cur_m = m_lbl == cur_mep_mod
                st.button(
                    f"{"🔵" if is_cur_m else "▶"} {m_lbl}",
                    key=f"sb_mep_mod_{m_idx}",
                    type="primary" if is_cur_m else "secondary",
                    width="stretch",
                    help=f"Mở {m_lbl} trong phân hệ Thiết kế MEP.",
                    on_click=_set_mep_module,
                    args=(m_lbl,),
                )
        elif branch == WORKSPACE_BRANCH_STEEL:
            st.markdown('<div class="nhapho-sb-sec">🏗️ Thiết kế Nhà Thép</div>', unsafe_allow_html=True)
            ver_sb = int(st.session_state.get("project_version", 0))
            cur_sub = str(st.session_state.get(f"steel_submode_{ver_sb}", "select"))
            st.button(
                "🔀 Chọn Loại hình Nhà Thép",
                key="sb_steel_portal",
                type="primary" if cur_sub == "select" else "secondary",
                width="stretch",
                help="Mở cổng chọn giữa Khung Zamil (Nhà xưởng tiền chế) và Nhà phố Khung thép nhiều tầng.",
                on_click=_set_steel_submode_sb,
                args=("select",),
            )
            sc1, sc2 = st.columns(2, gap="small")
            with sc1:
                st.button(
                    "🏭 Zamil",
                    key="sb_steel_sub_zamil",
                    type="primary" if cur_sub == "zamil" else "secondary",
                    width="stretch",
                    help="Vào nhánh Thiết kế Khung Zamil nhà xưởng thép tiền chế.",
                    on_click=_set_steel_submode_sb,
                    args=("zamil",),
                )
            with sc2:
                st.button(
                    "🏢 Phố Thép",
                    key="sb_steel_sub_multi",
                    type="primary" if cur_sub == "townhouse_steel" else "secondary",
                    width="stretch",
                    help="Vào nhánh Thiết kế Nhà phố Khung thép nhiều tầng + Sàn Deck.",
                    on_click=_set_steel_submode_sb,
                    args=("townhouse_steel",),
                )
            if cur_sub == "townhouse_steel":
                st.markdown('<div class="nhapho-sb-sec">🏢 Quy trình Nhà phố Thép</div>', unsafe_allow_html=True)
                cur_multi_mod = str(st.session_state.get(f"steel_multi_mod_{ver_sb}", STEEL_MULTI_WORKFLOW_MODULES[0]))
                if cur_multi_mod not in STEEL_MULTI_WORKFLOW_MODULES:
                    cur_multi_mod = STEEL_MULTI_WORKFLOW_MODULES[0]
                for m_idx, m_lbl in enumerate(STEEL_MULTI_WORKFLOW_MODULES):
                    st.button(
                        m_lbl,
                        key=f"sb_multi_mod_{m_idx}",
                        type="primary" if m_lbl == cur_multi_mod else "secondary",
                        width="stretch",
                        help=f"Mở {m_lbl} trong phân hệ Nhà phố Khung thép nhiều tầng.",
                        on_click=_set_steel_multi_module,
                        args=(m_lbl,),
                    )
            else:
                st.markdown('<div class="nhapho-sb-sec">🏭 Quy trình Khung Zamil</div>', unsafe_allow_html=True)
                cur_steel_mod = str(st.session_state.get(f"steel_active_mod_{ver_sb}", STEEL_WORKFLOW_MODULES[0]))
                if cur_steel_mod not in STEEL_WORKFLOW_MODULES:
                    cur_steel_mod = STEEL_WORKFLOW_MODULES[0]
                for s_idx, s_lbl in enumerate(STEEL_WORKFLOW_MODULES):
                    st.button(
                        s_lbl,
                        key=f"sb_steel_mod_{s_idx}",
                        type="primary" if (cur_sub == "zamil" and s_lbl == cur_steel_mod) else "secondary",
                        width="stretch",
                        help=f"Mở {s_lbl} trong phân hệ Khung Zamil.",
                        on_click=_set_steel_module,
                        args=(s_lbl,),
                    )
        else:
            st.caption("Nhập Hồ sơ Dự án Chung rồi chọn **📐 Nhà Phố** hoặc **🏗️ Nhà Thép** để bắt đầu.")

        st.markdown('<div class="nhapho-sb-sep-lg"></div>', unsafe_allow_html=True)
        st.markdown('<div class="nhapho-sb-sec">💾 Quản lý Dự án</div>', unsafe_allow_html=True)

        cloud_mode = is_cloud_runtime()
        _res_obj = st.session_state.results
        _sb_ser_key = (
            st.session_state.get("_cur_model_sig"),
            st.session_state.get("project_version", 0),
            id(_res_obj),
            len(getattr(_res_obj, "slab_results", None) or ()),
            len(getattr(_res_obj, "beam_results", None) or ()),
            len(getattr(_res_obj, "column_results", None) or ()),
            len(getattr(_res_obj, "foundation_results", None) or ()),
            len(getattr(_res_obj, "stair_results", None) or ()),
            st.session_state.get("p4_slab_sync_sig"),
            st.session_state.get("p4_beam_sync_sig"),
            st.session_state.get("p4_col_sync_sig"),
            st.session_state.get("p4_fnd_sync_sig"),
            st.session_state.get("boq_sync_sig"),
            int(get_workflow_state().get("sync_version", 0)),
        )
        if (
            st.session_state.get("_sb_proj_bytes_key") == _sb_ser_key
            and st.session_state.get("_sb_proj_bytes_val") is not None
        ):
            proj_bytes = st.session_state["_sb_proj_bytes_val"]
        else:
            proj_bytes = serialize_project_bytes(
                st.session_state.project_info,
                st.session_state.geometry,
                st.session_state.results,
            )
            st.session_state["_sb_proj_bytes_key"] = _sb_ser_key
            st.session_state["_sb_proj_bytes_val"] = proj_bytes
        p_ver_io = int(st.session_state.get("project_version", 0))
        default_save_stem = get_suggested_project_filename(st.session_state.project_info).removesuffix(".boq")
        custom_save_name = st.text_input(
            "✍️ Tên file sao lưu (.boq):",
            value=default_save_stem,
            key=f"sb_save_fname_{p_ver_io}",
            help="Tự đặt tên file sao lưu rõ ràng (ví dụ: NhaPho_5x15_AnhMinh_v1). Hệ thống tự lọc ký tự đặc biệt và tự gắn đuôi .boq.",
        )
        dl_fname = get_suggested_project_filename(st.session_state.project_info, custom_name=custom_save_name)
        st.caption(f"📄 File sẽ lưu: **`{dl_fname}`**")
        up_rev = int(st.session_state.get("_sb_up_rev", 0))

        def _apply_loaded_project(
            loaded_info: ProjectInfo,
            geom: BuildingGeometry,
            res: ProjectResults,
            label: str,
            file_path: str | None = None,
        ) -> None:
            from utils.perf_cache import evict_heavy_export_caches

            evict_heavy_export_caches(st.session_state, clear_all_project_caches=True)
            hydrate_shared_profile_from_legacy(loaded_info)
            st.session_state.project_info = loaded_info
            st.session_state.geometry = geom
            st.session_state.results = res
            st.session_state.project_version = int(st.session_state.get("project_version", 0)) + 1
            st.session_state.pop("_visited_steps", None)
            _has_res = bool(getattr(res, "beam_results", None))
            unlock_all_nodes_for_loaded_project(has_results=_has_res)
            if label == "Dự án mới mặc định":
                st.session_state["workspace_branch"] = WORKSPACE_BRANCH_HOME
                st.session_state["nav_step"] = STEPS[0]
            elif _has_res:
                st.session_state["workspace_branch"] = WORKSPACE_BRANCH_DESIGN
            st.session_state.pop("_workflow_flash_msg", None)
            if file_path:
                st.session_state["_sb_current_file_path"] = str(file_path)
                st.session_state["_sb_last_dir"] = str(Path(file_path).parent)
            else:
                st.session_state.pop("_sb_current_file_path", None)
            st.session_state["_sb_io_flash"] = f"Đã mở dự án: {label}"
            request_scroll_to_top()

        _sb_flash = st.session_state.pop("_sb_io_flash", None)
        if _sb_flash:
            st.success(_sb_flash)

        col1, col2 = st.columns(2, gap="small")
        if cloud_mode:
            with col1:
                st.download_button(
                    "⬇️ Lưu (.boq)",
                    data=proj_bytes,
                    file_name=dl_fname,
                    mime="application/octet-stream",
                    width="stretch",
                    type="primary",
                    help="Tải file dự án (.boq) trực tiếp về máy của bạn với đúng tên đã đặt — riêng tư, không lưu chung trên máy chủ.",
                    key="sb_cloud_dl_json",
                )
            with col2:
                if st.button("🆕 Tạo mới", width="stretch", key="sb_new_proj_cloud", help="Khởi tạo dự án nhà phố mới mặc định."):
                    _apply_loaded_project(ProjectInfo(), BuildingGeometry(), ProjectResults(), "Dự án mới mặc định")
                    st.rerun()

            st.iframe(
                build_web_save_as_button_html(proj_bytes, dl_fname, "📁 Lưu thành... (Chọn thư mục)"),
                height=54,
            )

            up_file = st.file_uploader(
                "📂 Mở dự án từ máy (.boq / .json):",
                type=["boq", "json"],
                key=f"sb_cloud_up_json_{up_rev}",
                help="Chọn file dự án .boq (hoặc file .json phiên bản cũ) đã lưu trước đó để tiếp tục thiết kế.",
            )
            if up_file is not None:
                if st.button("📥 Nạp file vừa chọn", width="stretch", type="primary", key=f"sb_cloud_load_btn_{up_rev}", help='Thực hiện chức năng: Nạp file vừa chọn.'):
                    try:
                        loaded_info, geom, res, _pmeta = load_project_with_meta(up_file.getvalue())
                        st.session_state["_sb_up_rev"] = up_rev + 1
                        if _pmeta.get("migrated") or _pmeta.get("is_future_version"):
                            st.session_state["_sb_migration_notice"] = _pmeta
                        _apply_loaded_project(loaded_info, geom, res, up_file.name)
                        st.rerun()
                    except Exception as exc:
                        st.error(f"Không đọc được file dự án: {exc}")

            saved_files = list_saved_projects()
            if saved_files:
                file_map = {f.name: f for f in saved_files}
                chosen_name = st.selectbox("📋 Dự án mẫu (chỉ đọc):", list(file_map.keys()), key="sb_tpl_sel", help="Chọn 1 hồ sơ công trình nhà phố mẫu có sẵn để nạp nhanh và trải nghiệm quy trình thiết kế.")
                if st.button("Mở dự án mẫu", width="stretch", key="sb_tpl_load_btn", help='Thực hiện chức năng: Mở dự án mẫu.'):
                    try:
                        loaded_info, geom, res = load_project(file_map[chosen_name])
                        _apply_loaded_project(loaded_info, geom, res, chosen_name)
                        st.rerun()
                    except Exception as exc:
                        st.error(f"Lỗi mở dự án mẫu: {exc}")

            st.caption("🔒 **Chế độ Web riêng tư:** File dự án lưu/mở trực tiếp trên máy bạn, không chia sẻ chung với người dùng khác.")
        else:
            cur_file_str = str(st.session_state.get("_sb_current_file_path") or "").strip()
            last_dir_str = str(st.session_state.get("_sb_last_dir") or "").strip()
            if cur_file_str:
                st.caption(f"📌 Đang mở: `{Path(cur_file_str).name}` ({Path(cur_file_str).parent})")

            with col1:
                if st.button(
                    "💾 Lưu (.boq)",
                    width="stretch",
                    type="primary",
                    key="sb_local_save_quick",
                    help="Lưu nhanh vào tệp hiện tại (như Ctrl+S trong Excel/AutoCAD). Nếu chưa từng lưu, tự mở cửa sổ chọn thư mục và đặt tên file.",
                ):
                    if cur_file_str:
                        saved_path = save_project_to_path(
                            st.session_state.project_info,
                            st.session_state.geometry,
                            st.session_state.results,
                            cur_file_str,
                        )
                        st.success(f"Đã lưu nhanh: {saved_path.name}")
                    else:
                        picked = pick_save_file_path(dl_fname, initial_dir=last_dir_str or None)
                        if picked is not None:
                            saved_path = save_project_to_path(
                                st.session_state.project_info,
                                st.session_state.geometry,
                                st.session_state.results,
                                picked,
                            )
                            st.session_state["_sb_current_file_path"] = str(saved_path)
                            st.session_state["_sb_last_dir"] = str(saved_path.parent)
                            st.success(f"Đã lưu: {saved_path}")
                        else:
                            st.info("Đã hủy chọn vị trí lưu.")

            with col2:
                if st.button(
                    "📁 Lưu thành...",
                    width="stretch",
                    key="sb_local_save_as",
                    help="Mở cửa sổ Windows Explorer chọn bất kỳ ổ đĩa/thư mục và đặt tên file (.boq) giống Save As trong Excel/AutoCAD.",
                ):
                    picked = pick_save_file_path(dl_fname, initial_dir=last_dir_str or None)
                    if picked is not None:
                        saved_path = save_project_to_path(
                            st.session_state.project_info,
                            st.session_state.geometry,
                            st.session_state.results,
                            picked,
                        )
                        st.session_state["_sb_current_file_path"] = str(saved_path)
                        st.session_state["_sb_last_dir"] = str(saved_path.parent)
                        st.success(f"Đã lưu thành: {saved_path}")
                    else:
                        st.info("Đã hủy chọn vị trí lưu.")

            col3, col4 = st.columns(2, gap="small")
            with col3:
                if st.button(
                    "📂 Mở file...",
                    width="stretch",
                    key="sb_local_open_dialog",
                    help="Mở cửa sổ Windows Explorer chọn tệp dự án (.boq hoặc .json) từ bất kỳ thư mục nào trên máy.",
                ):
                    opened = pick_open_file_path(initial_dir=last_dir_str or None)
                    if opened is not None:
                        try:
                            loaded_info, geom, res, _pmeta = load_project_file_with_meta(opened)
                            if _pmeta.get("migrated") or _pmeta.get("is_future_version"):
                                st.session_state["_sb_migration_notice"] = _pmeta
                            _apply_loaded_project(loaded_info, geom, res, opened.name, file_path=str(opened))
                            st.rerun()
                        except Exception as exc:
                            st.error(f"Lỗi mở dự án: {exc}")
            with col4:
                if st.button("🆕 Tạo mới", width="stretch", key="sb_local_new_proj", help="Khởi tạo dự án nhà phố mới mặc định."):
                    _apply_loaded_project(ProjectInfo(), BuildingGeometry(), ProjectResults(), "Dự án mới mặc định")
                    st.rerun()

            saved_files = list_saved_projects()
            if saved_files:
                file_map = {f.name: f for f in saved_files}
                chosen_name = st.selectbox("Mở nhanh trong data/projects/:", list(file_map.keys()), help="Chọn file dự án (.boq hoặc .json cũ) lưu trong thư mục dự án mặc định.")
                if st.button("Tải dự án", width="stretch", key="sb_local_load_quick", help="Mở tệp dự án đã chọn từ thư mục data/projects/."):
                    try:
                        fpath = file_map[chosen_name]
                        loaded_info, geom, res, _pmeta = load_project_file_with_meta(fpath)
                        if _pmeta.get("migrated") or _pmeta.get("is_future_version"):
                            st.session_state["_sb_migration_notice"] = _pmeta
                        _apply_loaded_project(loaded_info, geom, res, chosen_name, file_path=str(fpath))
                        st.rerun()
                    except Exception as exc:
                        st.error(f"Lỗi mở dự án: {exc}")
            else:
                st.caption("Chưa có file dự án nào trong data/projects/.")

            with st.expander("📤 Xuất / Nhập file .boq di động", expanded=False):
                st.download_button(
                    "⬇️ Tải file .boq về máy",
                    data=proj_bytes,
                    file_name=dl_fname,
                    mime="application/octet-stream",
                    width="stretch",
                    key="sb_local_dl_json", help='Tải xuống tệp hồ sơ / bảng tính: Tải file .boq về máy.',
                )
                up_local = st.file_uploader(
                    "📂 Nhập file .boq / .json từ ngoài:",
                    type=["boq", "json"],
                    key=f"sb_local_up_json_{up_rev}",
                )
                if up_local is not None and st.button("📥 Nạp file dự án", width="stretch", key=f"sb_local_load_btn_{up_rev}", help='Thực hiện thao tác: Nạp file dự án.'):
                    try:
                        loaded_info, geom, res, _pmeta = load_project_with_meta(up_local.getvalue())
                        st.session_state["_sb_up_rev"] = up_rev + 1
                        if _pmeta.get("migrated") or _pmeta.get("is_future_version"):
                            st.session_state["_sb_migration_notice"] = _pmeta
                        _apply_loaded_project(loaded_info, geom, res, up_local.name)
                        st.rerun()
                    except Exception as exc:
                        st.error(f"Không đọc được file dự án: {exc}")

        _mig_notice = st.session_state.pop("_sb_migration_notice", None)
        if isinstance(_mig_notice, dict):
            if _mig_notice.get("is_future_version"):
                st.warning(
                    f"⚠️ File dự án v{_mig_notice.get('source_schema_version')} mới hơn phiên bản ứng dụng "
                    f"(v{_mig_notice.get('target_schema_version')}) — đã nạp an toàn."
                )
            elif _mig_notice.get("migrated"):
                st.info(
                    f"🔄 Đã tự động nâng cấp định dạng dự án v{_mig_notice.get('source_schema_version')} → "
                    f"v{_mig_notice.get('target_schema_version')}."
                )

        st.markdown('<div class="nhapho-sb-sep-lg"></div>', unsafe_allow_html=True)
        st.markdown('<div class="nhapho-sb-sec">🧪 Chế độ Test tự động 6 bước</div>', unsafe_allow_html=True)
        from core.auto_test_runner import (
            AUTO_TEST_SCENARIOS,
            reset_auto_test_to_initial,
            run_auto_test_6_steps,
        )
        if not st.session_state.get("_auto_test_mode"):
            _at_keys = list(AUTO_TEST_SCENARIOS.keys())
            _sel_at = st.selectbox(
                "Kịch bản Test tự động:",
                _at_keys,
                format_func=lambda k: AUTO_TEST_SCENARIOS[k],
                key="sb_auto_test_scenario",
                help="Chọn kịch bản công trình mẫu để chạy tự động toàn bộ 6 bước bằng bộ giải thật (FEM 2D+3D, thiết kế thép, BOQ/BBS 11.7m, QA/QC).",
            )
            if st.button(
                "🧪 Chạy Test tự động 6 bước",
                type="secondary",
                width="stretch",
                key="sb_btn_run_auto_test",
                help="Tự động chạy trọn vẹn Bước 1 → Bước 6 bằng bộ giải thật để kiểm chứng và trải nghiệm toàn bộ tính năng.",
            ):
                with st.spinner("Đang chạy bộ giải thật trọn quy trình 6 bước (2D + 3D + Thiết kế + BOQ/BBS + QA/QC)..."):
                    _sum = run_auto_test_6_steps(st.session_state, scenario_key=_sel_at)
                st.session_state["workspace_branch"] = WORKSPACE_BRANCH_DESIGN
                st.session_state["nav_step"] = STEPS[5]
                st.session_state["_visited_steps"] = list(STEPS)
                st.session_state["_workflow_flash_msg"] = (
                    f"✅ Đã chạy Test tự động xong trọn 6 bước ({_sum['scenario_label']}): "
                    f"{_sum['n_slabs']} sàn, {_sum['n_beams']} dầm, {_sum['n_cols']} cột, {_sum['n_fnds']} móng • "
                    f"BT {_sum['concrete_m3']:.1f} m³ • Thép {_sum['rebar_kg']:,.0f} kg ({_sum['bbs_marks']} SH). "
                    "Hãy tự do chuyển xem Bước 1 → Bước 6 hoặc bấm «Tắt Test / Trở về ban đầu»."
                )
                request_scroll_to_top()
                st.rerun()
        else:
            _at_s = st.session_state.get("_auto_test_summary") or {}
            st.success(
                f"✅ **Đang chạy chế độ Test 6 bước**\n\n"
                f"• {_at_s.get('n_beams', 0)} dầm · {_at_s.get('n_cols', 0)} cột · {_at_s.get('n_fnds', 0)} móng\n\n"
                f"• BT: {_at_s.get('concrete_m3', 0):.1f} m³ · Thép: {_at_s.get('rebar_kg', 0):,.0f} kg"
            )
            if st.button(
                "🔄 Tắt Test / Trở về ban đầu",
                type="primary",
                width="stretch",
                key="sb_btn_exit_auto_test",
                help="Xóa sạch kết quả Test và khôi phục ứng dụng về trạng thái ban đầu ở Bước 1 để tự nhập liệu.",
            ):
                reset_auto_test_to_initial(st.session_state, STEPS[0])
                st.session_state["workspace_branch"] = WORKSPACE_BRANCH_DESIGN
                request_scroll_to_top()
                st.rerun()

        _eff_g = resolve_effective_building_grade(info)
        st.caption(
            f"**Dự án:** {info.project_name} ({info.location})\n\n"
            f"**Quy mô:** {info.num_stories} tầng ({_eff_g}) | H = {info.total_height_m} m | "
            f"{info.grid.total_width_m}×{info.grid.total_length_m} m ({info.grid.footprint_area_m2} m²)"
        )

    return selected_step
