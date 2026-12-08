"""Facade tương thích ngược 100% — Trang 2: Khai báo tải trọng & Sơ đồ Truyền tải 4 cấp (TCVN 2737:2023)."""

from core.design.section_upsizer import apply_urban_wind_preset

import copy
import hashlib
import json
from dataclasses import asdict
from typing import Any, Dict, List

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from config.load_standards import (
    IMPORTANCE_FACTORS,
    LIVE_LOAD_PRESETS,
    TERRAIN_DESCRIPTIONS,
    WIND_ZONES_W0_DAN_M2,
)
from core.analysis.load_transfer import (
    BuildingLoadTransferReport,
    build_full_load_transfer_report,
)
from core.loads.dead_live_load import (
    WALL_MATERIAL_LABELS,
    SlabLayer,
    calc_slab_loads,
    calc_slab_partition_wall_equiv_load,
    calc_wall_line_load,
    get_default_finishing_layers,
    get_default_finishing_presets,
    resolve_finishing_layers_for_preset,
)
from core.loads.wind_load import calc_wind_loads_by_story
from models.project_model import (
    get_story_slab_level_name,
    WALL_BRICK_TYPES,
    WIND_SIDE_EXPOSURE_OPTIONS,
    ProjectInfo,
    SlabLoadConfig,
    SlabPartitionWall,
    SpecialLoadItem,
    generate_default_walls,
    get_wall_height_on_story_beam_m,
)
from models.project_model import resolve_effective_building_grade
from ui.components.p2_ground_loads import (
    build_step2_payload,
    compute_substructure_nodal_loads,
    render_ground_slab_loads_editor,
    render_ground_walls_editor,
)
from ui.workflow_ui import inject_workflow_css, render_confirm_and_nav_bar
from ui.ui_helpers import (
    render_input_auto_legend,
    render_lazy_tab_bar,
    render_zone_header,
)
from utils.calc_notes import build_load_calc_memo, build_load_transfer_memo
from utils.plotting import (
    apply_high_contrast_theme,
    plot_load_transfer_elevation,
    plot_load_transfer_plan,
    plot_load_transfer_theory_diagrams,
    plot_story_framing_plan,
)

_fragment = getattr(st, "fragment", lambda fn: fn)
_PLOTLY_CFG = {"scrollZoom": True, "doubleClick": "reset", "displayModeBar": "hover", "displaylogo": False}
from ui.components.p2_load_helpers import (  # noqa: F401
    _PLOTLY_CFG,
    _available_preset_names,
    _compute_lt_cache_key,
    _ensure_slab_layers,
    _fragment,
    _get_cached_load_transfer_report,
    _invalidate_load_caches,
    _layer_signature,
)
from ui.components.p2_slab_wall_tabs import (  # noqa: F401
    _render_slab_loads_fragment,
    _render_walls_fragment,
)
from ui.components.p2_seismic_tab import _render_seismic_fragment
from ui.components.p2_basement_tab import _render_basement_loads_fragment
from ui.components.p2_transfer_wind_tabs import (  # noqa: F401
    _render_importance_guide,
    _render_load_transfer_fragment,
    _render_terrain_guide,
    _render_wind_fragment,
    _render_wind_zone_guide,
)


def render() -> None:
    info: ProjectInfo = st.session_state.project_info
    ver: int = st.session_state.get("project_version", 0)
    layers = _ensure_slab_layers()
    info.ensure_story_layouts()

    # Giữ nguyên lựa chọn tải tuyến mép ban công của kỹ sư (mặc định 0.0 cho dự án mới)
    if getattr(info, "balcony_railing_kN_m", None) is None:
        info.balcony_railing_kN_m = 0.0

    st.header("2. Tải trọng & Sơ đồ Truyền tải (TCVN 2737:2023)")
    render_input_auto_legend()

    from core.workflow_state import (
        STEP2_SUBTABS,
        commit_node,
        commit_p2_subtab,
        evaluate_node_status,
        get_workflow_state,
        is_node_confirmed,
        is_p2_subtab_unlocked,
    )
    from ui.components.sidebar import request_scroll_to_top
    from ui.workflow_ui import apply_workflow_navigation, jump_to_workflow_node

    inject_workflow_css()

    def _build_p2_sub_payloads(full_p2: Dict[str, Any]) -> Dict[str, Any]:
        return {
            "slab": {
                "finishing_layers": full_p2["finishing_layers"],
                "finishing_presets": full_p2["finishing_presets"],
                "use_live_load_reduction": full_p2["use_live_load_reduction"],
                "balcony_railing_kN_m": full_p2.get("balcony_railing_kN_m", 0.0),
                "special_loads": full_p2["special_loads"],
                "stories_bay_loads": [
                    {"name": s["name"], "usage": s["usage"], "bay_loads": s["bay_loads"]}
                    for s in full_p2["stories_loads"]
                ],
                "ground_floor_slab": full_p2["ground_floor_slab"],
                "stairwell": full_p2["stairwell"],
            },
            "wall": {
                "stories_walls": [
                    {
                        "name": s["name"],
                        "height_m": s["height_m"],
                        "walls": s["walls"],
                        "slab_partition_walls": s["slab_partition_walls"],
                    }
                    for s in full_p2["stories_loads"]
                ],
                "ground_walls": full_p2["ground_walls"],
            },
            "wind": {
                "wind_zone": full_p2["wind_zone"],
                "terrain_category": full_p2["terrain_category"],
                "importance_class": full_p2["importance_class"],
                "building_grade": full_p2["building_grade"],
                "wind_gust_factor": full_p2["wind_gust_factor"],
                "wind_parapet_height_m": full_p2["wind_parapet_height_m"],
                "wind_side_exposure": full_p2["wind_side_exposure"],
                "wind_neighbor_height_m": full_p2.get("wind_neighbor_height_m", 0.0),
            },
            "seismic": full_p2.get("seismic", {}),
            "basement": full_p2.get("basement", {}),
            "transfer": full_p2,
        }

    # Đánh giá sơ bộ trạng thái hiện tại trước khi vẽ thanh sub-tab
    _wf_p2 = get_workflow_state()
    _wf_p2.setdefault("active_p2_subtab", "slab")
    _pre_full_payload = build_step2_payload(info, layers)
    _pre_sub_payloads = _build_p2_sub_payloads(_pre_full_payload)
    for _chk_sid in ("slab", "wall", "wind", "seismic", "basement"):
        evaluate_node_status(f"step2_{_chk_sid}", _pre_sub_payloads[_chk_sid])
    evaluate_node_status("step2", _pre_full_payload)

    if not is_p2_subtab_unlocked(str(_wf_p2.get("active_p2_subtab", "slab"))):
        _wf_p2["active_p2_subtab"] = "slab"

    _p2_sub_icons = {
        "slab": "📐 Tải Sàn & Đặc biệt",
        "wall": "🧱 Tải Tường",
        "wind": "💨 Tải Gió (2737)",
        "seismic": "🌊 Động đất (9386)",
        "basement": "🏗️ Tải trọng Hầm",
        "transfer": "🔀 Sơ đồ Truyền tải",
    }

    def _cb_set_p2_subtab(_target_sid: str) -> None:
        _w = get_workflow_state()
        if is_p2_subtab_unlocked(_target_sid):
            _w["active_p2_subtab"] = _target_sid
            request_scroll_to_top()

    _p2_cols = st.columns(len(STEP2_SUBTABS), gap="small")
    for _si, (_scol, (_sid, _)) in enumerate(zip(_p2_cols, STEP2_SUBTABS), start=1):
        _s_unl = is_p2_subtab_unlocked(_sid)
        _s_nid = "step2" if _sid == "transfer" else f"step2_{_sid}"
        _s_done = is_node_confirmed(_s_nid)
        _s_act = _wf_p2["active_p2_subtab"] == _sid
        with _scol:
            if _s_act:
                _s_cls, _s_pref = "ng-tab-active", f"{_si}. "
            elif _s_done:
                _s_cls, _s_pref = "ng-tab-done", "✓ "
            elif not _s_unl:
                _s_cls, _s_pref = "ng-tab-locked", "🔒 "
            else:
                _s_cls, _s_pref = "ng-tab-done", f"{_si}. "
            st.markdown(f'<span class="{_s_cls}" style="display:none"></span>', unsafe_allow_html=True)
            st.button(
                f"{_s_pref}{_p2_sub_icons[_sid]}",
                key=f"p2_seq_sub_{_sid}_{ver}",
                disabled=not _s_unl,
                width="stretch",
                help=(
                    f"Mở mục {_p2_sub_icons[_sid]}"
                    if _s_unl
                    else "Bị khóa — Hãy nhấn nút Xác nhận ở mục trước đó trước khi đi tiếp."
                ),
                on_click=_cb_set_p2_subtab,
                args=(_sid,),
            )

    active_p2_sub = str(_wf_p2["active_p2_subtab"])

    if active_p2_sub == "slab":
        _render_slab_loads_fragment(info, ver, layers)
    elif active_p2_sub == "wall":
        _render_walls_fragment(info, ver)
    elif active_p2_sub == "wind":
        _render_wind_fragment(info, ver, layers)
    elif active_p2_sub == "seismic":
        _render_seismic_fragment(info, ver, layers)
    elif active_p2_sub == "basement":
        _render_basement_loads_fragment(info, ver, layers)
    else:
        _render_load_transfer_fragment(info, ver, layers)

    # Tính lại payload sau khi render widget của tab đang mở để dirty-check chính xác tức thì
    _p2_payload = build_step2_payload(info, layers)
    _p2_sub_payloads = _build_p2_sub_payloads(_p2_payload)

    def _switch_p2_subtab(target_sid: str) -> None:
        _wf_p2["active_p2_subtab"] = target_sid
        request_scroll_to_top()
        try:
            st.rerun(scope="app")
        except TypeError:
            st.rerun()

    st.markdown("---")
    if active_p2_sub != "transfer":
        _p2_sub_meta = {
            "slab": (
                "Xác nhận Tải Sàn & Đặc biệt",
                "Tiếp tục: 2. Tải Tường",
                "◀ Quay lại: 1. Thông Số",
                None,
                "wall",
                "⚠️ <b>Thông số Tải Sàn / Preset / Tải đặc biệt vừa thay đổi!</b> Vui lòng nhấn lại nút <b>«Xác nhận Tải Sàn & Đặc biệt»</b> trước khi chuyển tiếp.",
            ),
            "wall": (
                "Xác nhận Tải Tường",
                "Tiếp tục: 3. Tải Gió",
                "◀ Quay lại: 1. Tải Sàn",
                "slab",
                "wind",
                "⚠️ <b>Thông số Tải Tường vừa thay đổi!</b> Vui lòng nhấn lại nút <b>«Xác nhận Tải Tường»</b> trước khi chuyển tiếp.",
            ),
            "wind": (
                "Xác nhận Tải Gió",
                "Tiếp tục: 4. Động đất",
                "◀ Quay lại: 2. Tải Tường",
                "wall",
                "seismic",
                "⚠️ <b>Thông số Tải Gió (TCVN 2737:2023) vừa thay đổi!</b> Vui lòng nhấn lại nút <b>«Xác nhận Tải Gió»</b> trước khi chuyển tiếp.",
            ),
            "seismic": (
                "Xác nhận Tải Động đất",
                "Tiếp tục: 5. Tải trọng Hầm",
                "◀ Quay lại: 3. Tải Gió",
                "wind",
                "basement",
                "⚠️ <b>Thông số Tải Động đất (TCVN 9386:2012) vừa thay đổi!</b> Vui lòng nhấn lại nút <b>«Xác nhận Tải Động đất»</b> trước khi chuyển tiếp.",
            ),
            "basement": (
                "Xác nhận Tải trọng Hầm",
                "Tiếp tục: 6. Sơ đồ Truyền tải",
                "◀ Quay lại: 4. Động đất",
                "seismic",
                "transfer",
                "⚠️ <b>Thông số Áp lực đất–nước / Chống đẩy nổi Tầng hầm vừa thay đổi!</b> Vui lòng nhấn lại nút <b>«Xác nhận Tải trọng Hầm»</b> trước khi chuyển tiếp.",
            ),
        }
        _conf_lbl, _next_lbl, _prev_lbl, _prev_sid, _next_sid, _dirty_msg = _p2_sub_meta[active_p2_sub]
        _cur_nid = f"step2_{active_p2_sub}"
        _cur_sub_status = evaluate_node_status(_cur_nid, _p2_sub_payloads[active_p2_sub])
        _is_sub_conf = _cur_sub_status == "confirmed"

        if _cur_sub_status == "dirty":
            st.markdown(f'<div class="ng-dirty-banner">{_dirty_msg}</div>', unsafe_allow_html=True)

        _c2_prev, _c2_conf, _c2_next = st.columns([1.0, 1.35, 1.0], gap="small")
        with _c2_prev:
            if _prev_sid is None:
                st.button(
                    _prev_lbl,
                    key=f"p2_nav_prev_{active_p2_sub}_{ver}",
                    width="stretch",
                    on_click=apply_workflow_navigation,
                    args=("step1_overview_3d",), help='Thực hiện thao tác điều khiển trên giao diện thiết kế.',
                )
            else:
                st.button(
                    _prev_lbl,
                    key=f"p2_nav_prev_{active_p2_sub}_{ver}",
                    width="stretch",
                    on_click=_cb_set_p2_subtab,
                    args=(_prev_sid,), help='Thực hiện thao tác điều khiển trên giao diện thiết kế.',
                )
        with _c2_conf:
            st.markdown(
                f'<span class="{"ng-btn-green" if _is_sub_conf else "ng-btn-red"}" style="display:none"></span>',
                unsafe_allow_html=True,
            )
            if st.button(
                f"✓ {_conf_lbl}" if _is_sub_conf else f"● {_conf_lbl}",
                key=f"p2_conf_btn_{active_p2_sub}_{ver}",
                width="stretch", help='Thực hiện thao tác điều khiển trên giao diện thiết kế.',
            ):
                _inv = commit_p2_subtab(active_p2_sub, _p2_sub_payloads[active_p2_sub])
                if _inv:
                    _invalidate_load_caches()
                try:
                    st.rerun(scope="app")
                except TypeError:
                    st.rerun()
        with _c2_next:
            st.markdown(
                f'<span class="{"ng-btn-green" if _is_sub_conf else "ng-btn-red-locked"}" style="display:none"></span>',
                unsafe_allow_html=True,
            )
            st.button(
                f"{_next_lbl} ▶" if _is_sub_conf else f"🔒 {_next_lbl}",
                key=f"p2_nav_next_{active_p2_sub}_{ver}",
                disabled=not _is_sub_conf,
                width="stretch",
                on_click=_cb_set_p2_subtab,
                args=(_next_sid,), help='Thực hiện thao tác điều khiển trên giao diện thiết kế.',
            )
    else:
        # Tab cuối (4. Sơ đồ Truyền tải): Nút Xác nhận Tải trọng & Mở khóa Bước 3 (3. Nội lực)
        _st2_status = evaluate_node_status("step2", _p2_payload)
        _st2_conf = _st2_status == "confirmed"
        if _st2_status == "dirty":
            st.markdown(
                '<div class="ng-dirty-banner">'
                "⚠️ <b>Tải trọng (Sàn, Tường, Gió hoặc Phần ngầm) vừa thay đổi!</b> "
                "Vui lòng nhấn lại nút <b>«Xác nhận Tải trọng & Đồng bộ sang Nội lực»</b> "
                "để đồng bộ dữ liệu trước khi sang Bước 3."
                "</div>",
                unsafe_allow_html=True,
            )

        _c2f_prev, _c2f_conf, _c2f_next = st.columns([1.0, 1.35, 1.0], gap="small")
        with _c2f_prev:
            st.button(
                "◀ Quay lại: 5. Tải trọng Hầm",
                key=f"p2_nav_prev_transfer_{ver}",
                width="stretch",
                on_click=_cb_set_p2_subtab,
                args=("basement",), help='Thực hiện thao tác: Quay lại: 5. Tải trọng Hầm.',
            )
        with _c2f_conf:
            st.markdown(
                f'<span class="{"ng-btn-green" if _st2_conf else "ng-btn-red"}" style="display:none"></span>',
                unsafe_allow_html=True,
            )
            _lbl2 = "Xác nhận Tải trọng & Đồng bộ sang Nội lực"
            if st.button(
                f"✓ {_lbl2}" if _st2_conf else f"● {_lbl2}",
                key=f"confirm_btn_step2_{ver}",
                width="stretch", help='Thực hiện thao tác điều khiển trên giao diện thiết kế.',
            ):
                def _on_step2_confirmed() -> None:
                    _get_cached_load_transfer_report(info, layers)

                _inv2 = commit_node(
                    node_id="step2",
                    current_payload=_p2_payload,
                    on_sync=_on_step2_confirmed,
                    invalidate_downstream=True,
                )
                if _inv2:
                    _invalidate_load_caches()
                try:
                    st.rerun(scope="app")
                except TypeError:
                    st.rerun()
        with _c2f_next:
            st.markdown(
                f'<span class="{"ng-btn-green" if _st2_conf else "ng-btn-red-locked"}" style="display:none"></span>',
                unsafe_allow_html=True,
            )
            st.button(
                "Tiếp tục: 3. Nội lực ▶" if _st2_conf else "🔒 Tiếp tục: 3. Nội lực",
                key=f"nav_next_step2_{ver}",
                disabled=not _st2_conf,
                width="stretch",
                on_click=apply_workflow_navigation,
                args=("step3",), help='Thực hiện thao tác điều khiển trên giao diện thiết kế.',
            )
