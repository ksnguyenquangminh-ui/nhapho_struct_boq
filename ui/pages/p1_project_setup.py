"""Trang 1: Khai báo thông tin công trình, vật liệu, lưới trục, chiều cao tầng và bố trí nền móng."""

import copy
import hashlib
import json
import re
from typing import Any, Dict, List, Tuple

import pandas as pd
import streamlit as st
from ui.components.foundation_plan_2d import render_foundation_plan_editor
from ui.components.model_3d_viewer import render_building_3d_expander, render_building_3d_inline
from ui.components.step4_failure_advisor import invalidate_all_design_runs_for_recalc
from core.geotech_soil import (
    TCVN9362_SOIL_PRESETS,
    build_geotech_template_csv,
    build_geotech_template_xlsx,
    calc_bearing_from_geotech,
    calc_pile_capacity_spt,
    get_default_geotech_layers,
    parse_geotech_upload,
)
from models.project_model import BUILDING_GRADE_OPTIONS, BUILDING_GRADE_ORDER, classify_building_grade_tt34

from config.standards_registry import get_project_standards_registry
from config.load_standards import (
    IMPORTANCE_FACTORS,
    LIVE_LOAD_PRESETS,
    TERRAIN_DESCRIPTIONS,
    WIND_ZONES_W0_DAN_M2,
)
from config.materials import (
    CONCRETE_GRADES,
    REBAR_GRADES,
    calc_alpha_R,
    calc_xi_R,
    get_concrete,
    get_rebar,
)
from core.design.preliminary_sizing import (
    DetailedPreliminaryElement,
    PreliminarySizingReport,
    apply_detailed_preliminary_to_project,
    calc_preliminary_sizing,
)
from core.design.stair_design import STAIR_TYPE_OPTIONS, calc_stairwell_plan_loads
from core.loads.dead_live_load import get_default_finishing_layers
from models.project_model import (
    get_story_scope_note,
    get_story_slab_level_name,
    make_default_story_name,
    BAY_MODES,
    BEAM_TYPES,
    STAIR_ANCHORS,
    ProjectInfo,
    StoryBeam,
    StoryConfig,
    generate_default_bay_modes,
    generate_default_story_beams,
    generate_default_walls,
    make_beam_full_id,
    make_column_axis_id,
    make_column_full_id,
    make_slab_panel_id,
    make_story_tag,
)
from ui.ui_helpers import (
    compute_prelim_sync_state,
    evaluate_size_status,
    render_apply_sync_banner,
    render_input_auto_legend,
    render_lazy_tab_bar,
    render_zone_header,
)
from utils.calc_notes import build_column_k_factor_memo, build_preliminary_glossary_memo
from utils.plotting import plot_ground_tie_beam_plan, plot_master_grid_elevation, plot_master_grid_plan, plot_story_framing_plan

_fragment = getattr(st, "fragment", lambda fn: fn)
_PLOTLY_CFG = {"scrollZoom": True, "doubleClick": "reset", "displayModeBar": "hover", "displaylogo": False}

# Tái xuất các khối chức năng đã tách để bảo toàn 100% tương thích import cũ
from ui.components.p1_guides_materials import (
    _render_materials_reference_memo,
    _render_building_grade_guide,
    _render_tcvn9362_soil_guide,
    _render_tcvn10304_pile_guide,
    _render_materials_section,
    _render_k_factor_guide_body,
    _render_project_standards_block,
)
from ui.components.p1_prelim_helpers import (
    _parse_int_opt,
    _build_str_options,
    _compute_prelim_cache_key,
    _get_cached_prelim_report,
    _invalidate_prelim_cache,
    _render_prelim_category_tab,
    _el_matches_story,
    _extract_axis_from_el,
    _match_beam_prelim_el,
    _match_bay_prelim_el,
    _match_cant_prelim_el,
    _match_col_prelim_el,
)
from ui.components.p1_geotech_foundation import (
    _render_geotech_section,
    _render_foundation_workspace,
)
from ui.components.p1_input_workspace import (
    _render_tab_input_unified_fragment,
)


def _parse_spans(raw_text: str, fallback: List[float]) -> List[float]:
    try:
        vals = [float(x.strip().replace(",", ".")) for x in raw_text.split(";") if x.strip()]
        if not vals or any(v <= 0 for v in vals):
            return fallback
        return vals
    except ValueError:
        return fallback


def _resize_stories_count(info: ProjectInfo, target_n: int) -> None:
    """Điều chỉnh số tầng cao (1–7) theo chuẩn thống nhất Tầng 1, Tầng 2, ..., Tầng N (Cách A)."""
    import re as _re

    target_n = max(1, min(7, int(target_n)))
    cur = list(info.stories)
    cur_n = len(cur)
    if target_n == cur_n:
        return

    auto_pat = _re.compile(r"^(Tầng Trệt|Lầu\s+\d+|Tầng\s+\d+|Tầng Tum\s*/\s*Mái|Tầng Mái)$", _re.I)

    def _is_auto_name(nm: str) -> bool:
        return bool(auto_pat.match((nm or "").strip()))

    if target_n < cur_n:
        kept = cur[:target_n]
        for idx, st_item in enumerate(kept):
            st_item.is_roof = idx == target_n - 1
            if _is_auto_name(st_item.name):
                st_item.name = make_default_story_name(idx)
        info.stories = kept
        return

    has_roof_top = cur_n >= 2 and cur[-1].is_roof
    base = cur[:-1] if has_roof_top else cur
    roof_item = cur[-1] if has_roof_top else None

    for _ in range(target_n - cur_n):
        fl_idx = len(base)
        base.append(
            StoryConfig(
                name=make_default_story_name(fl_idx),
                height_m=3.8 if fl_idx == 0 else 3.4,
                usage="A1_PHONG_O",
                is_roof=False,
                front_cantilever_h_mm=info.preliminary.slab_h_mm,
                rear_cantilever_h_mm=info.preliminary.slab_h_mm,
            )
        )

    if roof_item is not None:
        base.append(roof_item)

    for idx, st_item in enumerate(base):
        st_item.is_roof = idx == len(base) - 1
        if _is_auto_name(st_item.name):
            st_item.name = make_default_story_name(idx)

    info.stories = base


def _build_p1_project_info_payload(info: ProjectInfo) -> Dict[str, Any]:
    """
    Tạo chữ ký dữ liệu chuẩn CHỈ gồm các thông số thuộc Tab 1.1 (Thông tin dự án).
    Không băm `foundation_type` / `pile_*` (thuộc Tab 5 Phần ngầm) để tránh đóng khóa oan
    khi người dùng quay lại Tab 1.1 xem mà không sửa gì.
    """
    soil = getattr(info, "soil", None)
    soil_meta: Dict[str, Any] = {}
    if soil is not None:
        s_mode = str(getattr(soil, "soil_input_mode", "quick_tcvn") or "quick_tcvn")
        soil_meta = {
            "foundation_neck_height_m": round(float(getattr(soil, "foundation_neck_height_m", 0.0) or 0.0), 3),
            "soil_input_mode": s_mode,
        }
        if s_mode == "quick_tcvn":
            soil_meta["soil_preset_key"] = str(getattr(soil, "soil_preset_key", "") or "")
            soil_meta["quick_R0_kPa"] = round(
                float(getattr(soil, "quick_R0_kPa", getattr(soil, "soil_bearing_R0_kPa", 0.0)) or 0.0), 2
            )
        else:
            soil_meta["groundwater_depth_m"] = round(float(getattr(soil, "groundwater_depth_m", 3.0) or 3.0), 2)
            soil_meta["assumed_footing_b_m"] = round(float(getattr(soil, "assumed_footing_b_m", 1.4) or 1.4), 2)
            soil_meta["soil_m1"] = round(float(getattr(soil, "soil_m1", 1.05) or 1.05), 3)
            soil_meta["soil_m2"] = round(float(getattr(soil, "soil_m2", 1.00) or 1.00), 3)
            soil_meta["soil_ktc"] = round(float(getattr(soil, "soil_ktc", 1.00) or 1.00), 3)
            soil_meta["soil_layers"] = list(getattr(soil, "soil_layers", []) or [])

    return {
        "project_name": str(getattr(info, "project_name", "")),
        "location": str(getattr(info, "location", "")),
        "client_name": str(getattr(info, "client_name", "")),
        "engineer_name": str(getattr(info, "engineer_name", "")),
        "building_grade": str(getattr(info, "building_grade", "")),
        "x_spans_m": [round(float(x), 4) for x in getattr(info.grid, "x_spans_m", [])],
        "y_spans_m": [round(float(y), 4) for y in getattr(info.grid, "y_spans_m", [])],
        "x_labels": list(getattr(info.grid, "x_labels", [])),
        "y_labels": list(getattr(info.grid, "y_labels", [])),
        "stories": [
            {
                "name": str(s.name),
                "height_m": round(float(s.height_m), 3),
                "usage": str(getattr(s, "usage", "")),
                "is_roof": bool(getattr(s, "is_roof", False)),
            }
            for s in getattr(info, "stories", [])
        ],
        "basement_proj": (
            {
                "enabled": bool(getattr(info.basement, "enabled", False)),
                "mode": str(getattr(info.basement, "mode", "ban_ham") or "ban_ham"),
                "clear_height_m": round(float(getattr(info.basement, "clear_height_m", 2.4) or 2.4), 3),
                "buried_depth_m": round(float(getattr(info.basement, "buried_depth_m", 1.6) or 1.6), 3),
                "wall_thick_mm": int(getattr(info.basement, "wall_thick_mm", 250) or 250),
                "bottom_slab_mm": int(getattr(info.basement, "bottom_slab_mm", 300) or 300),
            }
            if getattr(info, "basement", None) is not None
            else {"enabled": False}
        ),
        "soil_meta": soil_meta,
    }


def _sync_project_info_to_all_steps(info: ProjectInfo) -> None:
    """Đẩy toàn bộ thông số từ Tab 1.1 (Thông tin dự án) đồng bộ cho 5 bước còn lại."""
    from models.substructure_model import get_or_sync_substructure_config

    info.ensure_story_layouts(force_reset=False)
    get_or_sync_substructure_config(info)
    _invalidate_prelim_cache()
    invalidate_all_design_runs_for_recalc(st.session_state, clear_p1_widgets=False)
    st.session_state.layout_rev = int(st.session_state.get("layout_rev", 0)) + 1
    # Cập nhật luôn trạng thái sơ bộ để buộc kiểm tra lại khi thông số dự án thay đổi
    st.session_state.prelim_applied_snapshot = None


def render() -> None:
    info: ProjectInfo = st.session_state.project_info
    ver: int = st.session_state.project_version
    if "layout_rev" not in st.session_state:
        st.session_state.layout_rev = 0
    if "plan_dark_bg" not in st.session_state:
        from ui.ui_theme_css import is_light_theme

        st.session_state.plan_dark_bg = not is_light_theme()

    layers = st.session_state.get("slab_layers", get_default_finishing_layers())
    info.ensure_story_layouts()

    from core.workflow_state import (
        commit_node,
        evaluate_node_status,
        get_workflow_state,
        is_step1_project_info_confirmed,
    )
    from ui.workflow_ui import inject_workflow_css

    inject_workflow_css()
    st.header("1. Thông Số")
    render_input_auto_legend()

    tab_labels = [
        "📋 Thông tin dự án",
        "⚙️ Thông số đầu vào",
    ]
    _wf_p1 = get_workflow_state()
    _p1_proj_confirmed = is_step1_project_info_confirmed()

    if st.session_state.pop("_p1_force_open_input_tab", False) and _p1_proj_confirmed:
        _wf_p1["active_p1_top_tab"] = "inputs"
    elif st.session_state.pop("_p1_force_open_project_tab", False):
        _wf_p1["active_p1_top_tab"] = "project_info"

    # Bảo vệ: nếu thông tin dự án chưa xác nhận (hoặc vừa bị sửa), luôn giữ ở Tab 1.1
    if not _p1_proj_confirmed:
        _wf_p1["active_p1_top_tab"] = "project_info"

    def _cb_set_p1_top_tab(_tgt: str) -> None:
        _w = get_workflow_state()
        if _tgt == "project_info" or is_step1_project_info_confirmed():
            _w["active_p1_top_tab"] = _tgt

    _tc1, _tc2 = st.columns(2, gap="small")
    with _tc1:
        _is_t0 = _wf_p1["active_p1_top_tab"] == "project_info"
        st.markdown(
            f'<span class="{"ng-tab-active" if _is_t0 else "ng-tab-done"}" style="display:none"></span>',
            unsafe_allow_html=True,
        )
        st.button(
            ("▶ " if _is_t0 else "✓ ") + tab_labels[0],
            key=f"p1_top_btn_proj_{ver}",
            width="stretch",
            on_click=_cb_set_p1_top_tab,
            args=("project_info",), help='Thực hiện thao tác điều khiển trên giao diện thiết kế.',
        )
    with _tc2:
        _is_t1 = _wf_p1["active_p1_top_tab"] == "inputs"
        if not _p1_proj_confirmed:
            _cls_t1, _lbl_t1 = "ng-tab-locked", "🔒 " + tab_labels[1]
        elif _is_t1:
            _cls_t1, _lbl_t1 = "ng-tab-active", "▶ " + tab_labels[1]
        else:
            _cls_t1, _lbl_t1 = "ng-tab-done", tab_labels[1]
        st.markdown(f'<span class="{_cls_t1}" style="display:none"></span>', unsafe_allow_html=True)
        st.button(
            _lbl_t1,
            key=f"p1_top_btn_inp_{ver}",
            disabled=not _p1_proj_confirmed,
            width="stretch",
            help=(
                "Chuyển sang thiết lập Thông số đầu vào"
                if _p1_proj_confirmed
                else "Bị khóa — Hãy nhấn nút 'Xác định thông tin dự án' ở cuối trang trước."
            ),
            on_click=_cb_set_p1_top_tab,
            args=("inputs",),
        )

    active_tab = tab_labels[0] if _wf_p1["active_p1_top_tab"] == "project_info" else tab_labels[1]
    st.session_state["_p1_active_tab_idx"] = 0 if active_tab == tab_labels[0] else 1

    # --- TAB 1: THÔNG TIN DỰ ÁN (ĐỒNG BỘ TỪ HỒ SƠ DỰ ÁN CHUNG + LƯỚI TRỤC & TẦNG + ĐỊA CHẤT) ---
    if active_tab == tab_labels[0]:
        render_zone_header(
            "Thông tin Hành chính Dự án (Đồng bộ từ Hồ sơ Dự án Chung)",
            "auto",
            "Mọi thông tin hành chính được nhập 1 lần tại Hồ sơ Dự án Chung để tránh nhập trùng. Bấm nút bên phải nếu cần cập nhật.",
        )
        _pc1, _pc2 = st.columns([3.8, 1.1], gap="small")
        with _pc1:
            _addr_txt = str(getattr(info, "address", "") or info.location)
            _cli_txt = str(info.client_name or "Chưa nhập")
            _eng_txt = str(info.engineer_name or "Chưa nhập")
            _sup_txt = str(getattr(info, "supervisor_name", "") or "CĐT tự giám sát")
            st.markdown(
                f'<div class="nhapho-card" style="padding:10px 14px;margin-bottom:6px;font-size:0.86rem;">'
                f'<b>Công trình:</b> {info.project_name} &nbsp;•&nbsp; <b>Loại hình:</b> {getattr(info, "project_type", "Xây mới nhà phố")}<br/>'
                f'<b>Địa điểm:</b> {_addr_txt} &nbsp;•&nbsp; <b>Chủ đầu tư:</b> {_cli_txt} &nbsp;•&nbsp; '
                f'<b>Kỹ sư chủ trì:</b> {_eng_txt} &nbsp;•&nbsp; <b>TVGS:</b> {_sup_txt}'
                f'</div>',
                unsafe_allow_html=True,
            )
        with _pc2:
            if st.button(
                "✏️ Sửa Hồ sơ Chung",
                key=f"p1_edit_shared_profile_{ver}",
                width="stretch",
                help="Mở lại trang Hồ sơ Dự án Chung để chỉnh sửa tên công trình, địa điểm, CĐT, các đơn vị tham gia.",
            ):
                st.session_state["workspace_branch"] = "home"
                st.rerun()

        _render_project_standards_block(info)

        st.divider()
        left_col, right_col = st.columns([0.92, 1.48])

        with left_col:
            render_zone_header(
                "Quy mô công trình, Hệ lưới trục chuẩn & Danh sách tầng",
                "input",
                "Khai báo số tầng, cấp công trình (TT 34/2026/TT-BXD), nhịp trục cách nhau bằng dấu `;` (mét)",
            )

            auto_grade, grade_criteria, grade_governing = classify_building_grade_tt34(info)
            cur_grade_opt = getattr(info, "building_grade", "Tự động theo quy mô")
            if cur_grade_opt not in BUILDING_GRADE_OPTIONS:
                cur_grade_opt = "Tự động theo quy mô"

            sc_n, sc_g, sc_h = st.columns([0.95, 1.70, 0.55], gap="small")
            with sc_n:
                cur_n_stories = max(1, min(7, len(info.stories)))
                new_n_stories = st.number_input(
                    "✍️ Số tầng cao (1–7)",
                    min_value=1,
                    max_value=7,
                    value=cur_n_stories,
                    step=1,
                    key=f"p1_num_stories_{ver}_{cur_n_stories}", help="Tổng số tầng nổi của nhà phố (1–7 tầng). Tự động tham gia phân cấp công trình theo TT 34/2026/TT-BXD và tính chiều cao đón gió."
                )
                if int(new_n_stories) != cur_n_stories:
                    _resize_stories_count(info, int(new_n_stories))
                    info.ensure_story_layouts(force_reset=False)
                    _invalidate_prelim_cache()
                    st.session_state.layout_rev += 1
                    st.session_state["story_cnt_rev"] = st.session_state.get("story_cnt_rev", 0) + 1
                    st.rerun()

            with sc_g:
                chosen_grade = st.selectbox(
                    "✍️ Cấp công trình (TT 34/2026)",
                    BUILDING_GRADE_OPTIONS,
                    index=BUILDING_GRADE_OPTIONS.index(cur_grade_opt),
                    format_func=lambda opt: f"Tự động ({auto_grade})" if opt == "Tự động theo quy mô" else opt,
                    key=f"p1_bldg_grade_{ver}", help="Phân cấp công trình theo Bảng 2 Phụ lục II — TT 34/2026/TT-BXD; quyết định hệ số tầm quan trọng γn và yêu cầu thẩm tra."
                )
                info.building_grade = chosen_grade

            with sc_h:
                st.markdown("<div style='height: 28px;'></div>", unsafe_allow_html=True)
                _pop = getattr(st, "popover", None)
                if _pop is not None:
                    with _pop(
                        "📖 HD",
                        help="Hướng dẫn xác định Cấp công trình theo quy định hiện hành 2026 (TT 34/2026/TT-BXD)",
                        width="stretch",
                    ):
                        _render_building_grade_guide(info, chosen_grade, auto_grade, grade_criteria, grade_governing)
                elif st.button("📖 HD", key=f"btn_grade_hd_{ver}", width="stretch", help='Thực hiện thao tác: HD.'):
                    st.session_state[f"show_grade_hd_{ver}"] = not st.session_state.get(f"show_grade_hd_{ver}", False)

            if getattr(st, "popover", None) is None and st.session_state.get(f"show_grade_hd_{ver}", False):
                with st.container(border=True):
                    _render_building_grade_guide(info, chosen_grade, auto_grade, grade_criteria, grade_governing)

            eff_grade = auto_grade if chosen_grade == "Tự động theo quy mô" else chosen_grade
            if (
                chosen_grade != "Tự động theo quy mô"
                and BUILDING_GRADE_ORDER.index(chosen_grade) < BUILDING_GRADE_ORDER.index(auto_grade)
            ):
                st.warning(
                    f"⚠️ Đang chọn **{chosen_grade}** thấp hơn quy định tối thiểu **{auto_grade}** "
                    f"theo TT 34/2026/TT-BXD ({info.num_stories} tầng, H = {info.total_height_m:.2f} m)."
                )
            else:
                _bm_obj = getattr(info, "basement", None)
                _bm_tag_cap = (
                    f" + **1 {'Bán hầm' if getattr(_bm_obj, 'mode', 'ban_ham') == 'ban_ham' else 'Tầng hầm'}** "
                    f"(H={float(getattr(_bm_obj, 'clear_height_m', 2.4)):.2f}m)"
                    if (_bm_obj is not None and bool(_bm_obj.enabled))
                    else ""
                )
                st.caption(
                    f"🤖 Quy mô: **{info.num_stories} tầng{_bm_tag_cap}** | H = **{info.total_height_m:.2f} m** | "
                    f"Tổng sàn = **{info.total_floor_area_m2:,.2f} m²** → **Cấp công trình: {eff_grade}**"
                )

            # Khai báo Tầng hầm / Bán hầm ngay cùng Số tầng (đồng bộ trực tiếp sang Phần ngầm, Bản vẽ & Bước 4–6)
            bm_p1 = getattr(info, "basement", None)
            if bm_p1 is not None:
                st.markdown('<div id="nhapho-basement-panel-anchor" style="height:1px;"></div>', unsafe_allow_html=True)
                with st.container(border=True):
                    bm_en_old = bool(bm_p1.enabled)
                    bm_en_new = st.checkbox(
                        "✍️ Công trình có Tầng hầm / Bán hầm BTCT (hiển thị ngay trên Cao độ mặt đứng & Lưới mặt bằng)",
                        value=bm_en_old,
                        key=f"p1_proj_bm_enabled_{ver}", help="Bật khi công trình có bán hầm hoặc tầng hầm BTCT: tự chuyển Cổ móng (CM) thành Cột tầng hầm (CH), thêm sàn nắp hầm ±0.000 và lò xo cản ngang vách hầm."
                    )
                    if bm_en_new != bm_en_old:
                        bm_p1.enabled = bool(bm_en_new)
                        evaluate_node_status("step1_project_info", _build_p1_project_info_payload(info))
                        st.session_state.pop("_need_scroll_top", None)
                        st.session_state["_p1_scroll_to_basement"] = True
                        st.session_state["_p1_scroll_bm_nonce"] = int(st.session_state.get("_p1_scroll_bm_nonce", 0)) + 1
                        _invalidate_prelim_cache()
                        st.session_state.layout_rev += 1
                        st.rerun()

                    if bm_p1.enabled:
                        bm_modes = ["ban_ham", "ham_chim"]
                        bm_mode_cur = bm_p1.mode if bm_p1.mode in bm_modes else "ban_ham"
                        b1, b2, b3 = st.columns([1.25, 0.9, 0.9], gap="small")
                        with b1:
                            new_mode = st.selectbox(
                                "✍️ Loại tầng hầm:",
                                bm_modes,
                                index=bm_modes.index(bm_mode_cur),
                                format_func=lambda m: "Bán hầm (nổi 1 phần)" if m == "ban_ham" else "Tầng hầm chìm hoàn toàn",
                                key=f"p1_proj_bm_mode_{ver}", help="Bán hầm: một phần nổi trên cốt vỉa hè (tính thêm tải gió phần nổi theo TCVN 2737:2023); Hầm chìm: chôn hoàn toàn dưới mặt đất tự nhiên."
                            )
                        with b2:
                            new_ch = float(
                                st.number_input(
                                    "✍️ Cao thông thủy (m)",
                                    min_value=1.9,
                                    max_value=4.0,
                                    value=float(bm_p1.clear_height_m or 2.4),
                                    step=0.1,
                                    format="%.2f",
                                    key=f"p1_proj_bm_ch_{ver}", help="Chiều cao thông thủy tầng hầm từ mặt sàn đáy hầm đến đáy dầm/sàn nắp hầm (nhà phố gara thường chọn 2.2–2.6 m)."
                                )
                            )
                        with b3:
                            if new_mode == "ham_chim":
                                min_bur, max_bur = new_ch, 4.5
                                def_bur = max(new_ch, float(bm_p1.buried_depth_m or new_ch))
                            else:
                                min_bur, max_bur = 0.8, new_ch
                                def_bur = min(new_ch, max(0.8, float(bm_p1.buried_depth_m or 1.6)))
                            new_bur = float(
                                st.number_input(
                                    "✍️ Sâu chôn đất (m)",
                                    min_value=float(min_bur),
                                    max_value=float(max(min_bur + 0.1, max_bur)),
                                    value=float(min(max(min_bur, def_bur), max(min_bur + 0.1, max_bur))),
                                    step=0.1,
                                    format="%.2f",
                                    key=f"p1_proj_bm_bd_{ver}_{new_mode}", help="Chiều sâu chôn đất từ mặt đất tự nhiên xung quanh xuống đáy bản sàn hầm (m) — quyết định áp lực ngang đất & lực đẩy nổi thủy tĩnh."
                                )
                            )

                        b4, b5, b6 = st.columns([1.0, 1.0, 1.05], gap="small")
                        with b4:
                            w_opts = [200, 220, 250, 300, 350, 400]
                            w_cur = int(bm_p1.wall_thick_mm or 250)
                            if w_cur not in w_opts:
                                w_cur = 250
                            new_tw = int(
                                st.selectbox("✍️ Dày vách hầm (mm)", w_opts, index=w_opts.index(w_cur), key=f"p1_proj_bm_tw_{ver}", help="Chiều dày vách chắn đất BTCT tầng hầm (TCVN 5574:2018: thường chọn 200–300 mm để chống thấm và chịu uốn/cắt áp lực đất).")
                            )
                        with b5:
                            tb_opts = [250, 300, 350, 400, 450, 500]
                            tb_cur = int(bm_p1.bottom_slab_mm or 300)
                            if tb_cur not in tb_opts:
                                tb_cur = 300
                            new_tb = int(
                                st.selectbox("✍️ Dày bản đáy (mm)", tb_opts, index=tb_opts.index(tb_cur), key=f"p1_proj_bm_tb_{ver}", help="Chiều dày bản đáy BTCT tầng hầm (thường 250–400 mm để chống thấm, chống chọc thủng chân cột và tăng trọng lượng chống đẩy nổi).")
                            )
                        with b6:
                            new_ramp = st.checkbox(
                                "✍️ Có ram dốc xe xuống hầm",
                                value=bool(bm_p1.has_ramp),
                                key=f"p1_proj_bm_ramp_{ver}", help="Bật nếu có đường dốc xe xuống bán hầm/tầng hầm để tự động tính bê tông, ván khuôn, cốt thép ram dốc vào BOQ/BBS."
                            )

                        bm_changed = (
                            new_mode != bm_p1.mode
                            or abs(new_ch - float(bm_p1.clear_height_m or 2.4)) > 1e-4
                            or abs(new_bur - float(bm_p1.buried_depth_m or 1.6)) > 1e-4
                            or new_tw != int(bm_p1.wall_thick_mm or 250)
                            or new_tb != int(bm_p1.bottom_slab_mm or 300)
                            or bool(new_ramp) != bool(bm_p1.has_ramp)
                        )
                        bm_p1.mode = new_mode
                        bm_p1.clear_height_m = round(new_ch, 2)
                        bm_p1.buried_depth_m = round(new_bur, 2)
                        bm_p1.wall_thick_mm = new_tw
                        bm_p1.bottom_slab_mm = new_tb
                        bm_p1.has_ramp = bool(new_ramp)

                        above_p1 = 0.0 if new_mode == "ham_chim" else round(max(0.0, new_ch - new_bur), 2)
                        st.caption(
                            f"📌 Sàn hầm ở cos **-{new_ch:.2f} m** (đáy bản **-{new_ch + new_tb/1000.0:.2f} m**) • "
                            f"Chôn đất **{new_bur:.2f} m**, nổi **+{above_p1:.2f} m** • "
                            f"Thông số địa chất hầm / chống đẩy nổi tinh chỉnh tiếp ở mục **5. Phần ngầm**."
                        )
                        if bm_changed:
                            evaluate_node_status("step1_project_info", _build_p1_project_info_payload(info))
                            st.session_state.pop("_need_scroll_top", None)
                            st.session_state["_p1_scroll_to_basement"] = True
                            st.session_state["_p1_scroll_bm_nonce"] = int(st.session_state.get("_p1_scroll_bm_nonce", 0)) + 1
                            _invalidate_prelim_cache()
                            st.session_state.layout_rev += 1
                            st.rerun()

                if st.session_state.pop("_p1_scroll_to_basement", False):
                    _bm_nonce = int(st.session_state.get("_p1_scroll_bm_nonce", 0))
                    import streamlit.components.v1 as _st_comp

                    _st_comp.html(
                        f"""<!-- nhapho-scroll-bm:{_bm_nonce} -->
                        <script>
                        (function() {{
                          var userMoved = false;
                          try {{
                            var pwin = window.parent;
                            var pdoc = pwin.document;
                            function stopScroll() {{ userMoved = true; }}
                            pwin.addEventListener('wheel', stopScroll, {{ passive: true, once: true }});
                            pwin.addEventListener('touchstart', stopScroll, {{ passive: true, once: true }});
                            function focusBm(force) {{
                              if (userMoved && !force) return;
                              var anc = pdoc.getElementById('nhapho-basement-panel-anchor');
                              if (anc && typeof anc.scrollIntoView === 'function') {{
                                anc.scrollIntoView({{ behavior: 'auto', block: 'center' }});
                              }}
                            }}
                            focusBm(true);
                            setTimeout(function() {{ focusBm(false); }}, 80);
                            setTimeout(function() {{ focusBm(false); }}, 220);
                          }} catch (e) {{}}
                        }})();
                        </script>""",
                        height=0,
                    )

            from ui.components.p1_grid_cad_panel import sync_pending_grid_inputs_from_cad
            sync_pending_grid_inputs_from_cad(ver)
            x_default = "; ".join(str(v) for v in info.grid.x_spans_m)
            y_default = "; ".join(str(v) for v in info.grid.y_spans_m)

            x_str = st.text_input("✍️ Các nhịp phương X — Mặt tiền (m)", value=x_default, key=f"grid_x_{ver}", help="Bước nhịp các trục phương ngang mặt tiền (m), ngăn cách bằng dấu ';' (ví dụ 4.5 hoặc 4.0; 4.2).")
            y_str = st.text_input("✍️ Các nhịp phương Y — Chiều sâu (m)", value=y_default, key=f"grid_y_{ver}", help="Bước nhịp các trục phương dọc chiều sâu nhà (m), ngăn cách bằng dấu ';' (thường 3.5–5.5 m để tối ưu dầm/sàn nhà phố).")

            new_x = _parse_spans(x_str, info.grid.x_spans_m)
            new_y = _parse_spans(y_str, info.grid.y_spans_m)
            if new_x != info.grid.x_spans_m or new_y != info.grid.y_spans_m:
                info.grid.x_spans_m = new_x
                info.grid.y_spans_m = new_y
                info.ensure_story_layouts(force_reset=False)
                _invalidate_prelim_cache()
                st.session_state.layout_rev += 1
                st.rerun()

            usage_keys = list(LIVE_LOAD_PRESETS.keys())
            _NECK_USAGE_OPT = "— (Cổ móng / Ngầm)"
            first_st_name = info.stories[0].name if info.stories else "Tầng 1"
            cur_neck_h = max(0.0, round(float(getattr(info.soil, "foundation_neck_height_m", 1.0) or 0.0), 2))

            story_rows_ui = [
                {
                    "✍️ Tên tầng": "Cổ móng",
                    "✍️ Chiều cao (m)": cur_neck_h,
                    "🤖 Ghi chú phạm vi": f"Móng → {first_st_name}",
                    "✍️ Công năng chính": _NECK_USAGE_OPT,
                }
            ]
            for idx_s, s in enumerate(info.stories):
                story_rows_ui.append(
                    {
                        "✍️ Tên tầng": s.name,
                        "✍️ Chiều cao (m)": float(s.height_m),
                        "🤖 Ghi chú phạm vi": get_story_scope_note(info.stories, idx_s),
                        "✍️ Công năng chính": s.usage,
                    }
                )
            df_stories = pd.DataFrame(story_rows_ui)

            edited_df = st.data_editor(
                df_stories,
                num_rows="fixed",
                width="stretch",
                disabled=["🤖 Ghi chú phạm vi"],
                column_config={
                    "✍️ Tên tầng": st.column_config.TextColumn(
                        help="Dòng 1 là Cổ móng (Móng → Tầng 1); các tầng thân mặc định Tầng 1, Tầng 2, ..., Tầng N."
                    ),
                    "✍️ Chiều cao (m)": st.column_config.NumberColumn(
                        min_value=0.0,
                        max_value=6.0,
                        step=0.1,
                        format="%.2f",
                        help="Cổ móng: 0.00–3.50 m (từ mặt đài móng lên cốt ±0.00). Các tầng thân: 2.20–6.00 m.",
                    ),
                    "🤖 Ghi chú phạm vi": st.column_config.TextColumn(
                        help="Phạm vi đo chiều cao đoạn cột tương ứng với từng dòng."
                    ),
                    "✍️ Công năng chính": st.column_config.SelectboxColumn(
                        options=[_NECK_USAGE_OPT] + usage_keys,
                    ),
                },
                key=f"stories_editor_{ver}_{st.session_state.get('story_cnt_rev', 0)}",
            )
            st.caption(
                "📌 **Quy ước chiều cao:** **Cổ móng** là đoạn cổ cột từ mặt đài/đế móng lên cốt nền ±0.00 "
                "(đưa vào mô hình nội lực FEM Bước 3 & BOQ Bước 5; không tính tải gió và không cộng vào chiều cao đón gió H). "
                "Các dòng **Tầng 1 → Tầng N** là chiều cao thông tầng từ mặt sàn dưới đến mặt sàn trên. "
                "Ví dụ: chọn **5 tầng** hệ thống sẽ hiểu gồm **Tầng 1, Tầng 2, Tầng 3, Tầng 4, Tầng 5 + Tầng Mái** (tự động tạo Dầm–Sàn Tầng Mái ở đỉnh, không cần đánh dấu)."
            )

            old_stories = info.stories
            new_stories: List[StoryConfig] = []
            neck_changed = False
            names_changed = False
            heights_changed = False

            for row_i, (_, row) in enumerate(edited_df.iterrows()):
                if row_i == 0:
                    raw_nh = float(row["✍️ Chiều cao (m)"]) if pd.notna(row["✍️ Chiều cao (m)"]) else cur_neck_h
                    new_neck_h = max(0.0, min(3.5, round(raw_nh, 2)))
                    if abs(new_neck_h - cur_neck_h) > 1e-4:
                        info.soil.foundation_neck_height_m = new_neck_h
                        neck_changed = True
                    continue

                st_idx = row_i - 1
                prev = old_stories[st_idx] if st_idx < len(old_stories) else None
                raw_nm = str(row["✍️ Tên tầng"]).strip() if pd.notna(row["✍️ Tên tầng"]) else ""
                s_name = raw_nm or (prev.name if prev else make_default_story_name(st_idx))
                if prev is not None and s_name != prev.name:
                    names_changed = True
                raw_h = float(row["✍️ Chiều cao (m)"]) if pd.notna(row["✍️ Chiều cao (m)"]) else (prev.height_m if prev else 3.4)
                h_story = max(2.2, min(6.0, round(raw_h, 2)))
                if prev is not None and abs(h_story - float(prev.height_m)) > 1e-4:
                    heights_changed = True
                raw_u = str(row["✍️ Công năng chính"]) if pd.notna(row["✍️ Công năng chính"]) else "A1_PHONG_O"
                usage_val = raw_u if raw_u in usage_keys else (prev.usage if prev else "A1_PHONG_O")
                new_stories.append(
                    StoryConfig(
                        name=s_name,
                        height_m=h_story,
                        usage=usage_val,
                        is_roof=(st_idx == len(old_stories) - 1),
                        front_cantilever_m=prev.front_cantilever_m if prev else 0.0,
                        rear_cantilever_m=prev.rear_cantilever_m if prev else 0.0,
                        front_cantilever_h_mm=prev.front_cantilever_h_mm if prev else info.preliminary.slab_h_mm,
                        rear_cantilever_h_mm=prev.rear_cantilever_h_mm if prev else info.preliminary.slab_h_mm,
                        bay_modes=dict(prev.bay_modes) if prev else {},
                        bay_thickness_mm=dict(prev.bay_thickness_mm) if prev else {},
                        column_sections=copy.deepcopy(prev.column_sections) if prev else {},
                        column_layout=copy.deepcopy(getattr(prev, "column_layout", {})) if prev else {},
                        left_cantilever_m=float(getattr(prev, "left_cantilever_m", 0.0) or 0.0) if prev else 0.0,
                        right_cantilever_m=float(getattr(prev, "right_cantilever_m", 0.0) or 0.0) if prev else 0.0,
                        left_cantilever_h_mm=int(getattr(prev, "left_cantilever_h_mm", info.preliminary.slab_h_mm) or info.preliminary.slab_h_mm) if prev else info.preliminary.slab_h_mm,
                        right_cantilever_h_mm=int(getattr(prev, "right_cantilever_h_mm", info.preliminary.slab_h_mm) or info.preliminary.slab_h_mm) if prev else info.preliminary.slab_h_mm,
                        slab_openings=copy.deepcopy(getattr(prev, "slab_openings", [])) if prev else [],
                        beams=list(prev.beams) if prev else [],
                        walls=list(prev.walls) if prev else [],
                        bay_loads=copy.deepcopy(prev.bay_loads) if prev else {},
                        slab_partition_walls=copy.deepcopy(prev.slab_partition_walls) if prev else [],
                    )
                )

            if new_stories:
                n_changed = len(new_stories) != len(old_stories)
                info.stories = new_stories
                info.ensure_story_layouts()
                if n_changed or neck_changed or names_changed or heights_changed:
                    _invalidate_prelim_cache()
                    st.rerun()

            render_zone_header("Tổng hợp cao độ, diện tích sàn & số lượng dầm", "auto")
            summary_rows = []
            _neck_sum = max(0.0, round(float(getattr(info.soil, "foundation_neck_height_m", 1.0) or 0.0), 2))
            _bm_sum = getattr(info, "basement", None)
            if _bm_sum is not None and bool(_bm_sum.enabled):
                _bm_ch_s = float(_bm_sum.clear_height_m or 2.4)
                _bm_tb_s = int(_bm_sum.bottom_slab_mm or 300) / 1000.0
                _bm_lbl_s = "Bán hầm" if str(_bm_sum.mode) == "ban_ham" else "Tầng hầm"
                summary_rows.append(
                    {
                        "🤖 Tầng / Mặt bằng": f"{_bm_lbl_s} (Vách {_bm_sum.wall_thick_mm} / Đáy {_bm_sum.bottom_slab_mm})",
                        "🤖 Cao độ (m)": f"-{_bm_ch_s:.2f} → ±0.00 (đáy -{_bm_ch_s + _bm_tb_s:.2f})",
                        "🤖 S sàn (m²)": f"{info.grid.footprint_area_m2:.2f}",
                        "🤖 Số dầm": "Vách + Bản đáy",
                    }
                )
            if _neck_sum > 1e-4:
                summary_rows.append(
                    {
                        "🤖 Tầng / Mặt bằng": "Cổ móng",
                        "🤖 Cao độ (m)": f"-{_neck_sum:.2f} → ±0.00",
                        "🤖 S sàn (m²)": "—",
                        "🤖 Số dầm": "—",
                    }
                )
            _first_nm = info.stories[0].name if info.stories else "Tầng 1"
            _n_dk_x = len(info.grid.y_labels) * len(info.grid.x_spans_m)
            _n_dk_y = len(info.grid.x_labels) * len(info.grid.y_spans_m)
            summary_rows.append(
                {
                    "🤖 Tầng / Mặt bằng": f"{_first_nm} (Nền / Đà kiềng)",
                    "🤖 Cao độ (m)": "±0.00",
                    "🤖 S sàn (m²)": f"{info.grid.footprint_area_m2:.2f}",
                    "🤖 Số dầm": f"{_n_dk_x + _n_dk_y} ĐK",
                }
            )
            elev = 0.0
            for idx_s, s in enumerate(info.stories):
                elev = round(elev + s.height_m, 2)
                n_active_b = sum(1 for b in s.beams if b.active)
                lvl_nm = get_story_slab_level_name(info.stories, idx_s)
                summary_rows.append(
                    {
                        "🤖 Tầng / Mặt bằng": lvl_nm,
                        "🤖 Cao độ (m)": f"+{elev:.2f}",
                        "🤖 S sàn (m²)": f"{info.get_story_area_m2(s):.2f}",
                        "🤖 Số dầm": str(n_active_b),
                    }
                )
            st.dataframe(pd.DataFrame(summary_rows), width="stretch", hide_index=True)

        with right_col:
            render_zone_header("Bản vẽ Hệ lưới trục chuẩn & Cao độ mặt đứng", "auto")
            grid_chart_box = st.container()
            c_view, c_bg = st.columns([1.25, 1.0], gap="small")
            with c_view:
                grid_view_mode = st.radio(
                    "🗺️ Chế độ xem hệ lưới:",
                    ["📐 Lưới mặt bằng", "📏 Lưới cao độ mặt đứng"],
                    index=0,
                    horizontal=True,
                    key=f"master_grid_mode_{ver}", help="Chuyển đổi xem Mặt bằng lưới trục X–Y hoặc Mặt đứng cao độ các tầng (gồm cả tầng hầm/bán hầm nếu bật)."
                )
            with c_bg:
                bg_opts = ["⬛ Nền Đen (AutoCAD)", "⬜ Nền Trắng"]
                bg_idx = 0 if st.session_state.get("plan_dark_bg", True) else 1
                chosen_bg = st.radio(
                    "🎨 Nền bản vẽ:",
                    bg_opts,
                    index=bg_idx,
                    horizontal=True,
                    key=f"plan_bg_t3_{ver}", help="Chuyển nền bản vẽ 2D giữa nền đen phong cách AutoCAD và nền trắng phù hợp in ấn thuyết minh."
                )
                st.session_state.plan_dark_bg = chosen_bg.startswith("⬛")

            from utils.perf_cache import cached_plotly_figure, compute_info_sig

            _grid_info_sig = compute_info_sig(info)
            _grid_dark = bool(st.session_state.plan_dark_bg)
            if grid_view_mode.startswith("📏"):
                elev_dir_lbl = st.radio(
                    "🧭 Phương nhìn mặt đứng:",
                    ["Trục Y — Chiều sâu (A, B, ...)", "Trục X — Mặt tiền (1, 2, ...)"],
                    index=0,
                    horizontal=True,
                    key=f"master_grid_elev_dir_{ver}", help="Chọn hướng nhìn mặt đứng công trình dọc phương X (mặt tiền) hoặc phương Y (mặt bên)."
                )
                elev_dir = "X" if "Trục X" in elev_dir_lbl else "Y"
                fig_grid = cached_plotly_figure(
                    "master_grid_elev",
                    {"info": _grid_info_sig, "dir": elev_dir, "dark": _grid_dark, "h": 460},
                    lambda: plot_master_grid_elevation(
                        info,
                        direction=elev_dir,
                        height=460,
                        dark_bg=_grid_dark,
                    ),
                )
                chart_key = f"master_grid_chart_{ver}_elev_{elev_dir}"
            if grid_view_mode.startswith("📏"):
                with grid_chart_box:
                    st.plotly_chart(
                        fig_grid,
                        width="stretch",
                        key=chart_key,
                        config=_PLOTLY_CFG,
                    )
            else:
                from ui.components.p1_grid_cad_panel import render_p1_grid_cad_editor_panel
                with grid_chart_box:
                    render_p1_grid_cad_editor_panel(
                        info,
                        ver=ver,
                        dark_bg=_grid_dark,
                        on_committed=_invalidate_prelim_cache,
                    )

            k1, k2, k3 = st.columns(3)
            k1.metric("🤖 Diện tích lưới trục", f"{info.grid.footprint_area_m2} m²")
            k2.metric("🤖 Tổng diện tích sàn thực", f"{info.total_floor_area_m2} m²")
            k3.metric("🤖 Tổng chiều cao nhà", f"{info.total_height_m} m")


        # Chuyển phần Địa chất công trình vào ngay bên dưới Tab Thông tin dự án
        st.divider()
        _render_geotech_section(info, ver)

        # --- NÚT XÁC ĐỊNH THÔNG TIN DỰ ÁN (ĐỎ -> XANH, CẢNH BÁO KHI THAY ĐỔI & ĐỒNG BỘ 5 BƯỚC SAU) ---
        st.divider()
        _p1_payload = _build_p1_project_info_payload(info)
        _prev_p1_dirty = bool(_wf_p1["dirty_flags"].get("step1_project_info", False))
        _p1_status = evaluate_node_status("step1_project_info", _p1_payload)
        _now_p1_dirty = bool(_wf_p1["dirty_flags"].get("step1_project_info", False))
        if _now_p1_dirty != _prev_p1_dirty:
            try:
                st.rerun(scope="app")
            except TypeError:
                st.rerun()

        if _p1_status == "dirty":
            st.markdown(
                '<div class="ng-dirty-banner">'
                '⚠️ <b>Thông tin dự án vừa thay đổi!</b> Vui lòng nhấn lại nút '
                '<b>"Xác định thông tin dự án"</b> bên dưới để đồng bộ toàn bộ thông số mới sang 5 bước còn lại.'
                '</div>',
                unsafe_allow_html=True,
            )
        elif _p1_status == "unconfirmed":
            st.info(
                "📌 Hãy rà soát các thông tin dự án, lưới trục, số tầng, cổ cột và địa chất ở trên, "
                "sau đó nhấn nút **'Xác định thông tin dự án'** (màu đỏ → xanh) để mở khóa **Thông số đầu vào**."
            )

        _p1_flash = st.session_state.pop("_p1_proj_confirm_flash", None)
        if _p1_flash:
            st.success(_p1_flash)

        _is_p1_green = _p1_status == "confirmed"
        _confirm_proj_lbl = (
            "✓ Đã xác định thông tin dự án"
            if _is_p1_green
            else (
                "🔴 Nhấn lại để Xác định thông tin dự án"
                if _p1_status == "dirty"
                else "🔴 Xác định thông tin dự án"
            )
        )
        from ui.components.sidebar import _open_p1_subtab

        _c_p1_ok, _c_p1_next = st.columns([1.0, 1.0], gap="medium")
        with _c_p1_ok:
            st.markdown(
                f'<span class="{"ng-btn-green" if _is_p1_green else "ng-btn-red"}" style="display:none"></span>',
                unsafe_allow_html=True,
            )
            if st.button(
                _confirm_proj_lbl,
                key=f"p1_btn_confirm_project_info_{ver}",
                width="stretch",
                help="Đồng bộ toàn bộ thông tin dự án, lưới trục, phân tầng, cổ cột và địa chất sang 5 bước còn lại.",
            ):
                if not _is_p1_green:
                    commit_node(
                        node_id="step1_project_info",
                        current_payload=_p1_payload,
                        on_sync=lambda: _sync_project_info_to_all_steps(info),
                        invalidate_downstream=True,
                    )
                    st.session_state["_p1_proj_confirm_flash"] = (
                        "✅ Đã xác định & đồng bộ toàn bộ Thông tin dự án (lưới trục, phân tầng, cổ cột, địa chất) "
                        "cho 5 bước còn lại. Nút 'Tiếp tục: Thông số đầu vào' đã mở khóa!"
                    )
                    st.rerun()

        with _c_p1_next:
            st.markdown(
                f'<span class="{"ng-btn-green" if _is_p1_green else "ng-btn-red-locked"}" style="display:none"></span>',
                unsafe_allow_html=True,
            )
            st.button(
                "Tiếp tục: ⚙️ Thông số đầu vào ➡️" if _is_p1_green else "🔒 Tiếp tục: ⚙️ Thông số đầu vào",
                key=f"p1_btn_next_input_inline_{ver}",
                disabled=not _is_p1_green,
                width="stretch",
                help=(
                    "Chuyển sang tab Thông số đầu vào và cuộn lên đầu trang"
                    if _is_p1_green
                    else "Hãy nhấn nút 'Xác định thông tin dự án' (chuyển xanh) trước khi tiếp tục."
                ),
                on_click=_open_p1_subtab,
                args=(1,),
            )

    # --- TAB 2: THÔNG SỐ ĐẦU VÀO (VẬT LIỆU + DẦM/SÀN/CỘT/CẦU THANG + MÓNG & BẢN VẼ MÓNG 2D) ---
    else:
        _render_tab_input_unified_fragment(info, ver, layers)
