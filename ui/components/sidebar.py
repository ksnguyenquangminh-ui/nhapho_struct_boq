"""Thanh điều hướng quy trình 6 bước siêu gọn và nút chuyển bước 2 chiều."""

import streamlit as st

from models.geometry_model import BuildingGeometry
from models.project_model import ProjectInfo, resolve_effective_building_grade
from models.result_model import ProjectResults
from utils.project_io import list_saved_projects, load_project, save_project

STEPS = [
    "1. Thông tin Dự án & Đầu vào",
    "2. Tải trọng",
    "3. Tổ hợp & Phân tích Nội lực",
    "4. Thiết kế Cốt thép",
    "5. Bóc tách Khối lượng (BOQ)",
    "6. Xuất Hồ sơ Kỹ thuật",
]

STEP_SHORT_LABELS = [
    "1. Dự án & ĐV",
    "2. Tải trọng",
    "3. Nội lực",
    "4. Cốt thép",
    "5. BOQ",
    "6. Xuất HS",
]


def _set_nav_step(target_step: str) -> None:
    """Callback đổi bước an toàn trước lượt render tiếp theo để đồng bộ tuyệt đối với sidebar radio."""
    if target_step in STEPS:
        st.session_state["nav_step"] = target_step


def render_step_nav_top(selected_step: str) -> None:
    """Thanh nút chuyển nhanh giữa cả 6 bước đặt ở đầu mỗi trang."""
    cols = st.columns(len(STEPS), gap="small")
    for idx, (step_full, step_short) in enumerate(zip(STEPS, STEP_SHORT_LABELS)):
        is_active = step_full == selected_step
        with cols[idx]:
            st.button(
                step_short,
                key=f"top_nav_step_{idx}",
                type="primary" if is_active else "secondary",
                use_container_width=True,
                help=step_full,
                on_click=_set_nav_step,
                args=(step_full,),
            )


def render_step_nav_bottom(selected_step: str) -> None:
    """Thanh nút Quay lại / Bước tiếp theo đặt ở cuối mỗi trang trong quy trình 6 bước."""
    cur_idx = STEPS.index(selected_step) if selected_step in STEPS else 0
    st.divider()
    c_prev, c_mid, c_next = st.columns([1.3, 1.4, 1.3], gap="small")

    with c_prev:
        if cur_idx > 0:
            prev_step = STEPS[cur_idx - 1]
            st.button(
                f"⬅️ {STEP_SHORT_LABELS[cur_idx - 1]}",
                key=f"bot_nav_prev_{cur_idx}",
                use_container_width=True,
                help=f"Quay lại: {prev_step}",
                on_click=_set_nav_step,
                args=(prev_step,),
            )
        else:
            st.button("⬅️ Bước đầu tiên", key="bot_nav_prev_dis", use_container_width=True, disabled=True)

    with c_mid:
        st.markdown(
            f'<div class="nhapho-step-pill">Bước {cur_idx + 1}/{len(STEPS)} • {STEP_SHORT_LABELS[cur_idx]}</div>',
            unsafe_allow_html=True,
        )

    with c_next:
        if cur_idx < len(STEPS) - 1:
            next_step = STEPS[cur_idx + 1]
            st.button(
                f"{STEP_SHORT_LABELS[cur_idx + 1]} ➡️",
                key=f"bot_nav_next_{cur_idx}",
                type="primary",
                use_container_width=True,
                help=f"Chuyển sang: {next_step}",
                on_click=_set_nav_step,
                args=(next_step,),
            )
        else:
            st.button("✅ Bước cuối cùng", key="bot_nav_next_dis", use_container_width=True, disabled=True)


def render_sidebar() -> str:
    info: ProjectInfo = st.session_state.project_info

    if st.session_state.get("nav_step") not in STEPS:
        st.session_state["nav_step"] = STEPS[0]

    with st.sidebar:
        st.markdown('<div class="nhapho-sb-sep"></div>', unsafe_allow_html=True)
        st.markdown('<div class="nhapho-sb-sec">🏗️ Quy trình thiết kế</div>', unsafe_allow_html=True)
        selected_step = st.radio(
            "Chọn bước làm việc:",
            STEPS,
            label_visibility="collapsed",
            key="nav_step",
        )

        st.markdown('<div class="nhapho-sb-sep-lg"></div>', unsafe_allow_html=True)
        st.markdown('<div class="nhapho-sb-sec">💾 Quản lý Dự án</div>', unsafe_allow_html=True)

        col1, col2 = st.columns(2, gap="small")
        with col1:
            if st.button("Lưu dự án", use_container_width=True, type="primary"):
                saved_path = save_project(
                    st.session_state.project_info,
                    st.session_state.geometry,
                    st.session_state.results,
                )
                st.success(f"Đã lưu: {saved_path.name}")

        with col2:
            if st.button("Tạo mới", use_container_width=True):
                st.session_state.project_info = ProjectInfo()
                st.session_state.geometry = BuildingGeometry()
                st.session_state.results = ProjectResults()
                st.session_state.project_version += 1
                st.rerun()

        saved_files = list_saved_projects()
        if saved_files:
            file_map = {f.name: f for f in saved_files}
            chosen_name = st.selectbox("Mở dự án đã lưu:", list(file_map.keys()))
            if st.button("Tải dự án", use_container_width=True):
                loaded_info, geom, res = load_project(file_map[chosen_name])
                st.session_state.project_info = loaded_info
                st.session_state.geometry = geom
                st.session_state.results = res
                st.session_state.project_version += 1
                st.success(f"Đã mở: {chosen_name}")
                st.rerun()
        else:
            st.caption("Chưa có file dự án nào trong data/projects/.")

        _eff_g = resolve_effective_building_grade(info)
        st.caption(
            f"**Dự án:** {info.project_name} ({info.location})\n\n"
            f"**Quy mô:** {info.num_stories} tầng ({_eff_g}) | H = {info.total_height_m} m | "
            f"{info.grid.total_width_m}×{info.grid.total_length_m} m ({info.grid.footprint_area_m2} m²)"
        )

    return selected_step
