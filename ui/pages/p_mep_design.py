"""Trang phân hệ Thiết kế MEP (Facade điều phối 6 bước — đã tách gọn thành các mô-đun theo bước)."""

from __future__ import annotations

import streamlit as st

from core.project_profile import MEP_DOMAIN_INDUSTRIAL, MEP_DOMAIN_TOWNHOUSE, MEP_WORKFLOW_MODULES
from models.project_model import ProjectInfo
from ui.pages.p_mep_common import (  # noqa: F401
    _AC_BTU_OPTS,
    _MEP_PLOTLY_CFG,
    _MEP_SHORT_STEPS,
    _get_or_init_mep_input,
    _get_or_run_mep_result,
    _set_mep_step,
    _story_selector,
)
from ui.pages.p_mep_step1_setup import (  # noqa: F401
    _render_step1_setup,
    _render_structure_sync_gate,
)
from ui.pages.p_mep_step6_export import _render_step6_boq_qa  # noqa: F401
from ui.pages.p_mep_steps_2_to_5 import (  # noqa: F401
    _render_step2_electrical,
    _render_step3_water,
    _render_step4_drainage,
    _render_step5_diagrams,
)


def render() -> None:
    """Điểm vào chính của Phân hệ Thiết kế MEP (Nhà Phố & Nhà Công Nghiệp)."""
    info: ProjectInfo = st.session_state.project_info
    ver: int = int(st.session_state.get("project_version", 0))

    mep_in = _get_or_init_mep_input(info, ver)
    full_res = _get_or_run_mep_result(mep_in, ver)

    mep_dom = str(st.session_state.get("mep_domain", MEP_DOMAIN_TOWNHOUSE))
    dom_lbl = "Nhà Công Nghiệp" if mep_dom == MEP_DOMAIN_INDUSTRIAL else "Nhà Phố"
    st.title(f"⚡💧 Thiết kế MEP {dom_lbl} — Điện & Cấp thoát nước")
    st.caption(
        f"Công trình: **{mep_in.project_name}** • {mep_in.width_m:.1f}×{mep_in.length_m:.1f}m • {mep_in.num_stories} tầng "
        f"({mep_in.total_floor_area_m2:,.1f} m² • {len(mep_in.rooms)} phòng) • QA/QC: **{full_res.pass_count}/{full_res.total_count} PASS**"
    )

    mod_key = f"mep_active_mod_{ver}"
    cur_mod = st.session_state.get(mod_key, MEP_WORKFLOW_MODULES[0])
    if cur_mod not in MEP_WORKFLOW_MODULES:
        cur_mod = MEP_WORKFLOW_MODULES[0]
        st.session_state[mod_key] = cur_mod
    cur_idx = MEP_WORKFLOW_MODULES.index(cur_mod)

    nav_cols = st.columns(6, gap="small")
    for idx, short_lbl in enumerate(_MEP_SHORT_STEPS):
        with nav_cols[idx]:
            st.button(
                short_lbl,
                type="primary" if idx == cur_idx else "secondary",
                width="stretch",
                key=f"mep_top_step_{ver}_{idx}",
                on_click=_set_mep_step,
                args=(ver, idx),
                help=f"Chuyển đến {MEP_WORKFLOW_MODULES[idx]}.",
            )

    if cur_idx == 0:
        _render_step1_setup(info, mep_in, full_res, ver)
    elif cur_idx == 1:
        _render_step2_electrical(full_res, ver)
    elif cur_idx == 2:
        _render_step3_water(full_res, ver)
    elif cur_idx == 3:
        _render_step4_drainage(full_res, ver)
    elif cur_idx == 4:
        _render_step5_diagrams(full_res, ver)
    else:
        _render_step6_boq_qa(info, full_res, ver)

    st.markdown("---")
    b_prev, _, b_next = st.columns([1.0, 1.5, 1.0])
    with b_prev:
        if cur_idx > 0:
            st.button(
                f"◀ {_MEP_SHORT_STEPS[cur_idx - 1]}",
                width="stretch",
                key=f"mep_prev_{ver}_{cur_idx}",
                on_click=_set_mep_step,
                args=(ver, cur_idx - 1),
                help="Quay lại bước MEP trước đó.",
            )
    with b_next:
        if cur_idx < len(MEP_WORKFLOW_MODULES) - 1:
            st.button(
                f"{_MEP_SHORT_STEPS[cur_idx + 1]} ▶",
                type="primary",
                width="stretch",
                key=f"mep_next_{ver}_{cur_idx}",
                on_click=_set_mep_step,
                args=(ver, cur_idx + 1),
                help="Chuyển sang bước MEP kế tiếp.",
            )
