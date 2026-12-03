"""Fragment không gian nhập liệu hợp nhất Bước 1 (Thông số, Vật liệu, Lưới trục, Dầm–Sàn, Móng)."""

import copy
import hashlib
import json
from typing import Any, Dict, List, Tuple

import pandas as pd
import streamlit as st
from ui.components.model_3d_viewer import render_building_3d_inline
from ui.components.step4_failure_advisor import invalidate_all_design_runs_for_recalc

from core.design.preliminary_sizing import (
    DetailedPreliminaryElement,
    apply_detailed_preliminary_to_project,
)
from core.design.stair_design import STAIR_TYPE_OPTIONS, calc_stairwell_plan_loads
from models.project_model import (
    get_story_slab_level_name,
    BAY_MODES,
    BEAM_TYPES,
    STAIR_ANCHORS,
    ProjectInfo,
    StoryBeam,
    generate_default_bay_modes,
    generate_default_story_beams,
    generate_default_walls,
    make_column_axis_id,
    make_slab_panel_id,
)
from ui.ui_helpers import (
    compute_prelim_sync_state,
    evaluate_size_status,
    render_apply_sync_banner,
    render_lazy_tab_bar,
    render_zone_header,
)
from utils.calc_notes import build_preliminary_glossary_memo
from utils.plotting import plot_story_framing_plan

_fragment = getattr(st, "fragment", lambda fn: fn)
_PLOTLY_CFG = {"scrollZoom": True, "doubleClick": "reset", "displayModeBar": "hover", "displaylogo": False}

from ui.components.p1_geotech_foundation import _render_foundation_workspace
from ui.components.p1_guides_materials import _render_k_factor_guide_body, _render_materials_section
from ui.components.p1_prelim_helpers import _build_str_options, _el_matches_story, _get_cached_prelim_report, _invalidate_prelim_cache, _match_bay_prelim_el, _match_beam_prelim_el, _match_cant_prelim_el, _match_col_prelim_el, _parse_int_opt, _render_prelim_category_tab


@_fragment
def _render_tab_input_unified_fragment(info: ProjectInfo, ver: int, layers: List[Any]) -> None:
    """
    Tab gộp '⚙️ Thông số đầu vào':
    1. Vật liệu & Cấp độ bền (thu gọn mặc định).
    2. Bố trí Dầm – Sàn – Cột – Cầu thang & Sơ bộ Tiết diện + Mặt bằng 2D AutoCAD (hover xem thông số).
    3. Phần Móng (Giải pháp, Thông số cọc, Sơ bộ Móng & Bản vẽ Mặt bằng Móng 2D tương tác).
    4. Xác nhận Áp dụng đồng bộ toàn bộ cấu kiện (Sàn, Dầm, Cột, Móng — Tab 1 → Tab 6).
    """
    lrev: int = st.session_state.get("layout_rev", 0)

    # 1. KHỐI VẬT LIỆU & CẤP ĐỘ BỀN (CÓ CHẾ ĐỘ THU GỌN)
    mat_hdr = (
        f"🧱 Vật liệu & Cấp độ bền (TCVN 5574:2018) — "
        f"BT {info.materials.concrete_grade} • Thép chính {info.materials.main_rebar_grade} • "
        f"Sàn {info.materials.slab_rebar_grade} • Đai {info.materials.stirrup_rebar_grade} "
        f"(nhấn để mở / thu gọn)"
    )
    with st.expander(mat_hdr, expanded=False):
        _render_materials_section(info, ver)

    # 2. THANH 6 SUB-TAB TUẦN TỰ (CÓ KHÓA NHẢY CÓC): CỘT -> DẦM -> SÀN -> CẦU THANG -> PHẦN NGẦM -> SƠ BỘ TOÀN NHÀ
    from core.workflow_state import (
        STEP1_INPUT_SUBTABS,
        commit_node,
        evaluate_node_status,
        get_workflow_state,
        is_node_confirmed,
        is_p1_subtab_unlocked,
    )
    from ui.components.p1_layered_adapter import build_layered_plan_for_subtab, build_subtab_payload
    from ui.workflow_ui import inject_workflow_css, render_confirm_and_nav_bar, render_design_feedback_banner

    inject_workflow_css()
    render_design_feedback_banner()

    _wf_sub = get_workflow_state()
    _forced_sub = st.session_state.pop("_p1_force_input_subtab", None)
    if _forced_sub is not None:
        _sub_alias = {
            "column": "col",
            "col": "col",
            "beam": "beam",
            "slab": "slab",
            "stair": "stair",
            "foundation": "substructure",
            "substructure": "substructure",
            "all": "overview_3d",
            "overview_3d": "overview_3d",
        }
        _tgt_sub = _sub_alias.get(str(_forced_sub), "col")
        if is_p1_subtab_unlocked(_tgt_sub):
            _wf_sub["active_p1_subtab"] = _tgt_sub

    # Đảm bảo không bao giờ đứng ở sub-tab đang bị khóa
    if not is_p1_subtab_unlocked(_wf_sub.get("active_p1_subtab", "col")):
        _wf_sub["active_p1_subtab"] = "col"

    _sub_icons = {
        "col": "🏛️ Cột",
        "beam": "➖ Dầm",
        "slab": "🟦 Sàn",
        "stair": "🪜 Cầu thang",
        "substructure": "⚓ Phần ngầm",
        "overview_3d": "📋 Sơ bộ toàn nhà",
    }
    def _cb_select_p1_subtab(_target_sid: str) -> None:
        _w = get_workflow_state()
        if is_p1_subtab_unlocked(_target_sid):
            _w["active_p1_subtab"] = _target_sid

    _sub_cols = st.columns(len(STEP1_INPUT_SUBTABS), gap="small")
    for _si, (_scol, (_sid, _)) in enumerate(zip(_sub_cols, STEP1_INPUT_SUBTABS), start=1):
        _s_unl = is_p1_subtab_unlocked(_sid)
        _s_done = is_node_confirmed(f"step1_{_sid}")
        _s_act = _wf_sub["active_p1_subtab"] == _sid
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
                f"{_s_pref}{_sub_icons[_sid]}",
                key=f"p1_seq_sub_{_sid}_{ver}",
                disabled=not _s_unl,
                width="stretch",
                help=(
                    f"Mở mục {_sub_icons[_sid]}"
                    if _s_unl
                    else "Bị khóa — Hãy nhấn nút Xác nhận ở mục trước đó trước khi đi tiếp."
                ),
                on_click=_cb_select_p1_subtab,
                args=(_sid,),
            )

    active_sub_id = str(_wf_sub["active_p1_subtab"])

    # Trạng thái xác nhận dựng 3D ở tab "6. Sơ bộ toàn nhà" (mặc định tắt để nhẹ máy & mượt khi chuyển tab)
    _ov_3d_flag_key = f"p1_ov_confirm_3d_{ver}"
    _ov_3d_run_key = f"p1_ov_confirm_3d_run_{ver}"
    _cur_run_id_3d = int(st.session_state.get("_render_run_id", 0))
    if active_sub_id != "overview_3d":
        st.session_state[_ov_3d_flag_key] = False
        st.session_state.pop(_ov_3d_run_key, None)
    else:
        _last_run_id_3d = int(st.session_state.get(_ov_3d_run_key, 0))
        if (
            st.session_state.get(_ov_3d_flag_key, False)
            and _cur_run_id_3d > 0
            and _last_run_id_3d > 0
            and (_cur_run_id_3d - _last_run_id_3d) > 1
        ):
            st.session_state[_ov_3d_flag_key] = False
        if st.session_state.get(_ov_3d_flag_key, False) and _cur_run_id_3d > 0:
            st.session_state[_ov_3d_run_key] = _cur_run_id_3d

    # Giữ tương thích với các điều kiện so sánh cũ bên dưới
    story_names = [s.name for s in info.stories]
    _forced_st = st.session_state.pop("_p1_force_story_idx", None)

    # Bộ chọn tầng / đợt cột RIÊNG cho từng tab (Cột, Dầm, Sàn, Cầu thang)
    # Riêng Tab Sàn gồm đầy đủ: Sàn Tầng 1 (-1), Sàn Tầng 2 (0), Sàn Tầng 3 (1), ..., Sàn Tầng Mái (N-1)
    from ui.components.p1_ground_slab import (
        calc_ground_slab_stats,
        get_or_sync_ground_slab,
        plot_ground_slab_plan_2d,
        render_ground_slab_editor,
    )

    def _fmt_slab_floor_name(idx_val: int) -> str:
        if idx_val == -1:
            return "Sàn Tầng 1"
        return f"Sàn {get_story_slab_level_name(info.stories, idx_val)}"

    _has_bm_p1 = bool(getattr(info, "basement", None) is not None and info.basement.enabled)
    _bm_lbl_p1 = ("Bán hầm" if str(getattr(info.basement, "mode", "ban_ham")) == "ban_ham" else "Tầng hầm") if _has_bm_p1 else "Tầng hầm"
    _per_tab_story_key = f"p1_story_sel_{active_sub_id}_{ver}"
    if active_sub_id == "slab":
        _valid_opts = [-1] + list(range(len(story_names)))
    elif active_sub_id == "col" and _has_bm_p1:
        _valid_opts = [-1] + list(range(len(story_names)))
    else:
        _valid_opts = list(range(len(story_names)))
    if _forced_st is not None and int(_forced_st) in _valid_opts:
        st.session_state[_per_tab_story_key] = int(_forced_st)
    elif _per_tab_story_key not in st.session_state or int(st.session_state[_per_tab_story_key]) not in _valid_opts:
        st.session_state[_per_tab_story_key] = _valid_opts[0]

    k_ecc = float(st.session_state.get("prelim_k_ecc", 1.25))
    is_ground_floor_slab = False
    is_basement_col = False
    sel_s_idx = 0
    col_sel_idx = 0
    story = info.stories[0]
    col_story_lbl = story.name
    slab_lvl_lbl = _fmt_slab_floor_name(0)

    if active_sub_id in ("col", "beam", "slab", "stair"):
        _sel_bar = st.columns([1.45, 1.05, 0.75, 1.35, 0.45] if active_sub_id == "col" else [1.65, 1.25, 0.85], gap="small")
        with _sel_bar[0]:
            if active_sub_id == "col":
                _sel_lbl = "✍️ Chọn đợt cột thiết kế:"
                _fmt_fn = lambda i: (
                    f"Đợt cột {_bm_lbl_p1} (H={float(info.basement.clear_height_m):.2f}m • -{float(info.basement.clear_height_m):.2f} → ±0.00)"
                    if i == -1
                    else f"Đợt cột {story_names[i]} (H={info.stories[i].height_m}m)"
                )
            elif active_sub_id == "beam":
                _sel_lbl = "✍️ Chọn tầng thiết kế Dầm (Tầng 2 → Tầng Mái):"
                _fmt_fn = lambda i: f"Dầm {get_story_slab_level_name(info.stories, i)}"
            elif active_sub_id == "slab":
                _sel_lbl = "✍️ Chọn tầng thiết kế Sàn (Sàn Tầng 1 → Sàn Tầng Mái):"
                _fmt_fn = _fmt_slab_floor_name
            else:
                _sel_lbl = "✍️ Chọn tầng xem mặt bằng Cầu thang:"
                _fmt_fn = lambda i: f"Sàn {get_story_slab_level_name(info.stories, i)}"

            raw_tab_sel = int(
                st.selectbox(
                    _sel_lbl,
                    _valid_opts,
                    format_func=_fmt_fn,
                    key=_per_tab_story_key, help="Chọn tầng mặt bằng kết cấu cần xem bản vẽ 2D và chỉnh sửa tiết diện dầm, sàn, cột."
                )
            )
        is_ground_floor_slab = (active_sub_id == "slab" and raw_tab_sel == -1)
        is_basement_col = (active_sub_id == "col" and raw_tab_sel == -1 and _has_bm_p1)
        sel_s_idx = 0 if (is_ground_floor_slab or is_basement_col) else raw_tab_sel
        col_sel_idx = -1 if is_basement_col else sel_s_idx
        story = info.stories[sel_s_idx]
        col_story_lbl = _bm_lbl_p1 if is_basement_col else story.name
        slab_lvl_lbl = "Sàn Tầng 1" if is_ground_floor_slab else _fmt_slab_floor_name(sel_s_idx)

        with _sel_bar[1]:
            copy_src_opts = [i for i in _valid_opts if i != raw_tab_sel]
            src_idx = (
                st.selectbox(
                    "✍️ Chép thông số từ tầng:",
                    copy_src_opts,
                    format_func=_fmt_fn,
                    key=f"copy_src_{active_sub_id}_{ver}_{raw_tab_sel}", help="Chọn tầng nguồn để sao chép nhanh toàn bộ tiết diện dầm, chiều dày sàn, công năng hoặc cột sang tầng đang chỉnh sửa."
                )
                if copy_src_opts
                else None
            )
        with _sel_bar[2]:
            st.markdown("<div style='height: 28px;'></div>", unsafe_allow_html=True)
            bc_a, bc_b = st.columns(2, gap="small")
            with bc_a:
                if src_idx is not None and st.button("📋", help="Chép cấu kiện từ tầng đã chọn sang tầng này", width="stretch", key=f"btn_copy_{active_sub_id}_{ver}_{raw_tab_sel}"):
                    if active_sub_id == "slab" and is_ground_floor_slab:
                        # Chép từ tầng trên (0..N-1) xuống Sàn Tầng 1
                        gcfg = get_or_sync_ground_slab(info)
                        src_s = info.stories[src_idx]
                        for kb, h_v in src_s.bay_thickness_mm.items():
                            if kb in gcfg["bay_thickness_mm"]:
                                gcfg["bay_thickness_mm"][kb] = int(h_v)
                        for kb, m_v in src_s.bay_modes.items():
                            if kb in gcfg["bay_modes"]:
                                gcfg["bay_modes"][kb] = "Trống" if m_v == "Trống" else "Sàn chính"
                        st.session_state[f"gslab_ed_rev_{ver}"] = int(st.session_state.get(f"gslab_ed_rev_{ver}", 0)) + 1
                        st.session_state.tab4_flash = f"Đã chép thông số từ {_fmt_slab_floor_name(src_idx)} sang Sàn Tầng 1."
                    elif active_sub_id == "slab" and src_idx == -1:
                        # Chép từ Sàn Tầng 1 lên tầng trên
                        gcfg = get_or_sync_ground_slab(info)
                        for kb, h_v in gcfg["bay_thickness_mm"].items():
                            if kb in story.bay_thickness_mm:
                                story.bay_thickness_mm[kb] = int(h_v)
                        for kb, m_v in gcfg["bay_modes"].items():
                            if kb in story.bay_modes:
                                story.bay_modes[kb] = "Trống" if m_v == "Trống" else "Sàn chính"
                        st.session_state.tab4_flash = f"Đã chép thông số từ Sàn Tầng 1 sang {slab_lvl_lbl}."
                    else:
                        if active_sub_id == "col":
                            if src_idx == -1:
                                src_map = {
                                    make_column_axis_id(xl, yl): list(info.get_basement_column_section_mm(make_column_axis_id(xl, yl)))
                                    for xl in info.grid.x_labels for yl in info.grid.y_labels
                                }
                            else:
                                src_s_c = info.stories[src_idx]
                                src_map = {
                                    make_column_axis_id(xl, yl): list(info.get_column_section_mm(src_s_c, make_column_axis_id(xl, yl)))
                                    for xl in info.grid.x_labels for yl in info.grid.y_labels
                                }
                            if is_basement_col:
                                info.basement.column_sections = copy.deepcopy(src_map)
                            else:
                                story.column_sections = copy.deepcopy(src_map)
                        elif src_idx >= 0:
                            src_s = info.stories[src_idx]
                            if False:
                                pass
                        elif active_sub_id == "beam":
                            story.beams = copy.deepcopy(src_s.beams)
                        elif active_sub_id == "slab":
                            story.bay_modes = copy.deepcopy(src_s.bay_modes)
                            story.bay_thickness_mm = copy.deepcopy(src_s.bay_thickness_mm)
                            story.bay_loads = copy.deepcopy(src_s.bay_loads)
                            story.slab_partition_walls = copy.deepcopy(src_s.slab_partition_walls)
                            story.front_cantilever_m = src_s.front_cantilever_m
                            story.rear_cantilever_m = src_s.rear_cantilever_m
                            story.front_cantilever_h_mm = src_s.front_cantilever_h_mm
                            story.rear_cantilever_h_mm = src_s.rear_cantilever_h_mm
                        else:
                            story.bay_modes = copy.deepcopy(src_s.bay_modes)
                            story.beams = copy.deepcopy(src_s.beams)
                        st.session_state.tab4_flash = f"Đã chép thông số từ {_fmt_fn(src_idx)} sang {_fmt_fn(raw_tab_sel)}."
                    info.ensure_story_layouts()
                    _invalidate_prelim_cache()
                    st.session_state.layout_rev = lrev + 1
                    st.rerun()
            with bc_b:
                if st.button("🔄", help="Khôi phục mẫu chuẩn cho tầng này", width="stretch", key=f"btn_reset_{active_sub_id}_{ver}_{raw_tab_sel}"):
                    if active_sub_id == "slab" and is_ground_floor_slab:
                        gcfg = get_or_sync_ground_slab(info)
                        for kb in list(gcfg["bay_modes"].keys()):
                            gcfg["bay_modes"][kb] = "Sàn chính"
                            gcfg["bay_thickness_mm"][kb] = 100
                        st.session_state[f"gslab_ed_rev_{ver}"] = int(st.session_state.get(f"gslab_ed_rev_{ver}", 0)) + 1
                    else:
                        preset = "roof" if story.is_roof else "typical"
                        if active_sub_id == "beam":
                            story.beams = generate_default_story_beams(info.grid, info.preliminary)
                        elif active_sub_id == "slab":
                            story.bay_modes = generate_default_bay_modes(info.grid, is_roof=story.is_roof)
                            story.bay_thickness_mm = {k: int(info.preliminary.slab_h_mm) for k in story.bay_modes}
                        else:
                            story.bay_modes = generate_default_bay_modes(info.grid, is_roof=story.is_roof)
                            story.bay_thickness_mm = {k: int(info.preliminary.slab_h_mm) for k in story.bay_modes}
                            story.beams = generate_default_story_beams(info.grid, info.preliminary)
                            story.walls = generate_default_walls(info.grid, preset=preset)
                    info.ensure_story_layouts()
                    _invalidate_prelim_cache()
                    st.session_state.layout_rev = lrev + 1
                    st.rerun()

        if active_sub_id == "col":
            with _sel_bar[3]:
                k_ecc = st.slider(
                    "✍️ Hệ số k sơ bộ cột (giữa 1.15 • biên 1.25 • góc 1.4)",
                    1.10,
                    1.65,
                    float(st.session_state.get("prelim_k_ecc", 1.25)),
                    0.05,
                    key=f"prelim_k_slider_{ver}", help="Hệ số xét đến uốn lệch tâm khi chọn sơ bộ diện tích cột Ac ≥ k·N/Rb: cột giữa 1.15–1.20, cột biên 1.25–1.35, cột góc 1.40–1.50."
                )
                st.session_state.prelim_k_ecc = k_ecc
            with _sel_bar[4]:
                st.markdown("<div style='height: 28px;'></div>", unsafe_allow_html=True)
                _pop = getattr(st, "popover", None)
                if _pop is not None:
                    with _pop("📖", help="Thuyết minh chọn hệ số lệch tâm sơ bộ cột k (TCVN 5574 & 9386)", width="stretch"):
                        _render_k_factor_guide_body(k_ecc)
    else:
        sel_s_idx = 0
        story = info.stories[0]
        slab_lvl_lbl = get_story_slab_level_name(info.stories, 0)

    is_ground_dk_level = False

    t4_msg = st.session_state.pop("tab4_flash", None)
    if t4_msg:
        st.success(t4_msg)

    # 3. TÍNH & CACHE BÁO CÁO SƠ BỘ TIẾT DIỆN + BẢN NHÁP DRAFT
    prelim_report = _get_cached_prelim_report(info, layers, k_ecc)
    sug = prelim_report.suggested_config
    all_detailed = prelim_report.detailed_elements

    if "prelim_reset_rev" not in st.session_state:
        st.session_state.prelim_reset_rev = 0
    if "prelim_draft_selections" not in st.session_state:
        st.session_state.prelim_draft_selections = {}
    if "prelim_applied_snapshot" not in st.session_state:
        st.session_state.prelim_applied_snapshot = None
    if st.session_state.get("prelim_snapshot_ver") != ver:
        st.session_state.prelim_snapshot_ver = ver
        st.session_state.prelim_applied_snapshot = None

    draft: Dict[str, Tuple[int, int]] = st.session_state.prelim_draft_selections
    if st.session_state.get("last_prelim_k_ecc") != k_ecc:
        st.session_state.last_prelim_k_ecc = k_ecc
        st.session_state.prelim_custom_applied = False
        st.session_state.prelim_applied_snapshot = None
        draft.clear()
        for el in all_detailed:
            draft[el.uid] = (int(el.rec_b_mm), int(el.rec_h_mm))
        st.session_state.prelim_reset_rev += 1

    cur_uids = {el.uid for el in all_detailed}
    for stale_uid in list(draft.keys()):
        if stale_uid not in cur_uids:
            del draft[stale_uid]

    use_current_model = bool(st.session_state.get("prelim_custom_applied", False))
    for el in all_detailed:
        if el.uid not in draft:
            draft[el.uid] = (int(el.cur_b_mm), int(el.cur_h_mm)) if use_current_model else (int(el.rec_b_mm), int(el.rec_h_mm))

    prev_rev = st.session_state.prelim_reset_rev

    slab_els = [el for el in all_detailed if el.category == "Sàn & Ban công"]
    beam_els = [el for el in all_detailed if el.category == "Dầm"]
    col_els = [el for el in all_detailed if el.category == "Cột"]
    fnd_els = [el for el in all_detailed if el.category == "Móng"]

    story_slab_els = [el for el in slab_els if _el_matches_story(el, sel_s_idx, story)]
    story_beam_els = [el for el in beam_els if _el_matches_story(el, sel_s_idx, story)]
    story_col_els = [el for el in col_els if _el_matches_story(el, col_sel_idx, story)]

    # Ánh xạ tương thích để khối editor bên dưới chạy đúng từng nhánh
    sub_opts = ["beam", "slab", "col", "stair", "substructure", "overview_3d"]
    active_sub = active_sub_id

    any_draft_changed = False
    plan_dark_bg = bool(st.session_state.get("plan_dark_bg", True))
    show_beam_lbl = bool(st.session_state.get(f"sh_bl_{ver}", True))

    # --- CHẾ ĐỘ TOÀN CHIỀU RỘNG: TAB PHẦN NGẦM (MÓNG — GIẰNG MÓNG THEO CẶP — ĐÀ KIỀNG CAD TCVN) ---
    if active_sub == "substructure":
        any_draft_changed = _render_foundation_workspace(info, ver, fnd_els, draft, prev_rev)

    # --- CHẾ ĐỘ 2 CỘT LIỀN MẠCH: PHẦN THÂN (DẦM / SÀN / CỘT / CẦU THANG / SƠ BỘ TOÀN NHÀ) + MẶT BẰNG AUTOCAD ---
    else:

        bay_choices = []
        for ix, lx in enumerate(info.grid.x_spans_m):
            for iy, ly in enumerate(info.grid.y_spans_m):
                lbl_bay = (
                    f"Ô ({info.grid.x_labels[ix]}–{info.grid.x_labels[ix + 1]}) × "
                    f"({info.grid.y_labels[iy]}–{info.grid.y_labels[iy + 1]}) [{lx:.1f}×{ly:.1f}m]"
                )
                bay_choices.append((ix, iy, lbl_bay))

        edit_col, plot_col = st.columns([1.22, 1.12], gap="medium")

        with edit_col:
            from ui.components.p1_prelim_guides import render_subtab_header_with_guide

            _sub_hdr_titles = {
                "col": f"Thiết lập & Chọn Sơ bộ Tiết diện Cột — Đợt cột {col_story_lbl} (rê chuột lên bản vẽ để xem thông số)",
                "beam": f"Thiết lập & Chọn Sơ bộ Tiết diện Dầm — {slab_lvl_lbl} (rê chuột lên bản vẽ để xem thông số)",
                "slab": f"Thiết lập & Chọn Sơ bộ Bề dày Sàn — {slab_lvl_lbl} (rê chuột lên bản vẽ để xem thông số)",
                "stair": f"Thiết lập Ô Cầu thang — {slab_lvl_lbl} (rê chuột lên bản vẽ để xem thông số)",
                "overview_3d": "Tổng hợp Sơ bộ Tiết diện Toàn công trình",
            }
            render_subtab_header_with_guide(
                title=_sub_hdr_titles.get(active_sub_id, f"Thiết lập & Chọn Sơ bộ Tiết diện — {slab_lvl_lbl}"),
                guide_kind=active_sub_id,
                ver=ver,
            )

            # --- SUB 1: DẦM ---
            if active_sub == sub_opts[0]:
                from core.geometry.layout_resolver import (
                    BEAM_POS_OPTIONS,
                    infer_default_beam_position_role,
                )

                st.markdown(f"**1. Bảng vẽ Dầm — {slab_lvl_lbl} (chọn Dầm biên / Dầm giữa & tích chọn dầm cần vẽ)**")
                beam_draw_rows = []
                for b in story.beams:
                    pos_r = getattr(b, "position_role", "") or infer_default_beam_position_role(
                        info, b.x1_m, b.y1_m, b.x2_m, b.y2_m, is_secondary=bool(b.is_secondary)
                    )
                    if pos_r not in BEAM_POS_OPTIONS:
                        pos_r = infer_default_beam_position_role(
                            info, b.x1_m, b.y1_m, b.x2_m, b.y2_m, is_secondary=bool(b.is_secondary)
                        )
                    beam_draw_rows.append(
                        {
                            "🤖 ID": b.beam_id,
                            "✍️ Ký hiệu": b.label,
                            "✍️ Loại KC": b.beam_type,
                            "✍️ Vị trí": pos_r,
                            "🤖 L(m)": b.length_m,
                            "✍️ Vẽ dầm": bool(b.active),
                        }
                    )

                edited_beam_draw = st.data_editor(
                    pd.DataFrame(beam_draw_rows),
                    width="stretch",
                    hide_index=True,
                    disabled=["🤖 ID", "🤖 L(m)"],
                    column_config={
                        "✍️ Loại KC": st.column_config.SelectboxColumn(options=BEAM_TYPES),
                        "✍️ Vị trí": st.column_config.SelectboxColumn(
                            options=BEAM_POS_OPTIONS,
                            help="Dầm biên: căn mép ngoài phẳng biên ranh đất / cột biên; Dầm giữa: đặt đồng tâm trục.",
                        ),
                        "✍️ Vẽ dầm": st.column_config.CheckboxColumn(
                            help="Tích chọn để vẽ và tính toán đoạn dầm này; bỏ tích để loại khỏi mô hình."
                        ),
                    },
                    key=f"uni_beam_draw_ed_{ver}_{sel_s_idx}_{lrev}",
                )

                with st.expander("➕ Thêm / Xóa Dầm phụ trên tầng này", expanded=False):
                    sb1, sb2 = st.columns(2, gap="small")
                    with sb1:
                        sel_bay_i = st.selectbox("✍️ Ô sàn đặt dầm phụ:", range(len(bay_choices)), format_func=lambda i: bay_choices[i][2], key=f"sb_bay_{ver}_{sel_s_idx}", help="Chọn ô lưới trục cần chia nhỏ bằng dầm phụ DP (giúp giảm nhịp tính toán và độ võng bản sàn hoặc đỡ tường xây giữa ô).")
                        sb_dir = st.radio("✍️ Phương:", ["X", "Y"], horizontal=True, format_func=lambda d: "Ngang X" if d == "X" else "Dọc Y", key=f"sb_dir_{ver}_{sel_s_idx}", help="Chọn phương đặt cấu kiện song song trục X (ngang nhà) hay trục Y (dọc nhà).")
                    b_ix, b_iy, _ = bay_choices[sel_bay_i]
                    span_perp = info.grid.y_spans_m[b_iy] if sb_dir == "X" else info.grid.x_spans_m[b_ix]
                    with sb2:
                        sb_offset = st.number_input(f"✍️ Cách mép đầu ô (m, ≤ {max(0.4, span_perp - 0.3):.1f})", 0.3, max(0.4, round(span_perp - 0.3, 2)), round(span_perp / 2.0, 2), 0.1, key=f"sb_off_{ver}_{sel_s_idx}_{b_ix}_{b_iy}_{sb_dir}", help="Khoảng cách từ trục lưới đầu ô sàn đến tim dầm phụ DP (m), tự động giới hạn nằm trong lòng ô sàn.")
                        sz1, sz2 = st.columns(2, gap="small")
                        sb_b = sz1.selectbox("b phụ", [150, 200, 220, 250], index=1, key=f"sb_b_{ver}_{sel_s_idx}", help="Bề rộng dầm phụ DP (mm), thường chọn 150–200 mm (≥ bề dày tường xây lên dầm nếu có).")
                        sb_h = sz2.selectbox("h phụ", [250, 300, 350, 400], index=1, key=f"sb_h_{ver}_{sel_s_idx}", help="Chiều cao tiết diện dầm phụ DP (mm), sơ bộ chọn h ≈ (1/12 ÷ 1/16)·L_nhịp phụ và nhỏ hơn chiều cao dầm chính đỡ nó.")
                    a_dp1, a_dp2 = st.columns(2, gap="small")
                    with a_dp1:
                        if st.button("➕ Thêm Dầm phụ", type="primary", width="stretch", key=f"btn_add_dp_{ver}_{sel_s_idx}"):
                            xs, ys = info.grid.x_coords_m, info.grid.y_coords_m
                            if sb_dir == "X":
                                x1, y1, x2, y2 = xs[b_ix], round(ys[b_iy] + sb_offset, 3), xs[b_ix + 1], round(ys[b_iy] + sb_offset, 3)
                            else:
                                x1, y1, x2, y2 = round(xs[b_ix] + sb_offset, 3), ys[b_iy], round(xs[b_ix] + sb_offset, 3), ys[b_iy + 1]
                            sec_count = sum(1 for b in story.beams if b.is_secondary) + 1
                            story.beams.append(
                                StoryBeam(
                                    beam_id=f"DP-{sel_s_idx}-{sec_count}-{lrev}",
                                    label=f"DP{sec_count}",
                                    beam_type="Dầm phụ",
                                    x1_m=x1, y1_m=y1, x2_m=x2, y2_m=y2,
                                    b_mm=int(sb_b), h_mm=int(sb_h),
                                    active=True, is_secondary=True,
                                    position_role="Dầm giữa",
                                )
                            )
                            info.ensure_story_layouts()
                            _invalidate_prelim_cache()
                            st.session_state.layout_rev = lrev + 1
                            st.rerun()
                    sec_list = [b for b in story.beams if b.is_secondary]
                    with a_dp2:
                        if sec_list and st.button("🗑️ Xóa dầm phụ gần nhất", width="stretch", key=f"btn_del_dp_{ver}_{sel_s_idx}"):
                            last_id = sec_list[-1].beam_id
                            story.beams = [b for b in story.beams if b.beam_id != last_id]
                            info.ensure_story_layouts()
                            _invalidate_prelim_cache()
                            st.session_state.layout_rev = lrev + 1
                            st.rerun()

                if st.button(
                    "✅ Xác nhận vẽ dầm & Nạp bảng sơ bộ kích thước",
                    type="primary",
                    width="stretch",
                    key=f"btn_confirm_draw_beam_{ver}_{sel_s_idx}",
                ):
                    b_by_id = {b.beam_id: b for b in story.beams}
                    for _, row in edited_beam_draw.iterrows():
                        bid = str(row["🤖 ID"])
                        bm = b_by_id.get(bid)
                        if bm is None:
                            continue
                        bm.label = str(row["✍️ Ký hiệu"]).strip() or bm.label
                        bm.beam_type = str(row["✍️ Loại KC"])
                        bm.position_role = str(row["✍️ Vị trí"])
                        bm.active = bool(row["✍️ Vẽ dầm"])
                    info.beam_draw_confirmed[str(sel_s_idx)] = True
                    _invalidate_prelim_cache()
                    st.session_state.layout_rev = lrev + 1
                    st.session_state.prelim_reset_rev += 1
                    st.rerun()

                st.divider()
                beam_is_drawn = bool(info.beam_draw_confirmed.get(str(sel_s_idx), False))
                st.markdown(f"**2. Bảng Sơ bộ Kích thước Dầm — {slab_lvl_lbl} (chỉ gồm các dầm đã xác nhận vẽ)**")
                if not beam_is_drawn:
                    st.info("📌 Nhấn nút **✅ Xác nhận vẽ dầm & Nạp bảng sơ bộ kích thước** ở trên để vẽ các dầm đã chọn lên bản vẽ 2D và tự động sơ bộ kích thước bên dưới.")
                else:
                    active_story_beams = [b for b in story.beams if b.active]
                    b_match_map: Dict[str, DetailedPreliminaryElement | None] = {
                        b.beam_id: _match_beam_prelim_el(b, sel_s_idx, story, story_beam_els) for b in active_story_beams
                    }
                    extra_b = [int(b.b_mm) for b in active_story_beams] + [el.rec_b_mm for el in story_beam_els] + [draft[el.uid][0] for el in story_beam_els]
                    extra_h = [int(b.h_mm) for b in active_story_beams] + [el.rec_h_mm for el in story_beam_els] + [draft[el.uid][1] for el in story_beam_els]
                    b_opts = _build_str_options([150, 180, 200, 220, 250, 300, 350, 400], extra_b)
                    h_opts = _build_str_options([200, 250, 300, 350, 400, 450, 500, 550, 600, 650, 700, 750, 800], extra_h)

                    with st.expander("⚡ Gán nhanh tiết diện Dầm tầng này", expanded=False):
                        gb1, gb2, gb3, gb4 = st.columns([1.0, 1.0, 1.2, 1.2], gap="small")
                        def_b = str(sug.main_beam_b_mm) if str(sug.main_beam_b_mm) in b_opts else b_opts[0]
                        def_h = str(sug.main_beam_h_mm) if str(sug.main_beam_h_mm) in h_opts else h_opts[0]
                        with gb1:
                            qb_b = st.selectbox("b (mm)", b_opts, index=b_opts.index(def_b), key=f"qb_b_{ver}_{sel_s_idx}", help="Bề rộng tiết diện dầm (mm), nhà phố thường chọn 200–250 mm (≥ 1/3·h và phù hợp bề dày tường/cột đỡ).")
                        with gb2:
                            qb_h = st.selectbox("h (mm)", h_opts, index=h_opts.index(def_h), key=f"qb_h_{ver}_{sel_s_idx}", help="Chiều cao tiết diện dầm (mm), sơ bộ theo TCVN 5574:2018 chọn h ≈ (1/10 ÷ 1/14)·L_nhịp đối với dầm chính.")
                        with gb3:
                            st.markdown("<div style='height: 28px;'></div>", unsafe_allow_html=True)
                            if st.button("⚡ Gán dầm tầng này", width="stretch", key=f"qb_ap_{ver}_{sel_s_idx}"):
                                for el in story_beam_els:
                                    draft[el.uid] = (int(qb_b), int(qb_h))
                                st.session_state.prelim_reset_rev += 1
                                st.rerun()
                        with gb4:
                            st.markdown("<div style='height: 28px;'></div>", unsafe_allow_html=True)
                            if st.button("🔄 Về đề xuất tầng", width="stretch", key=f"qb_rs_{ver}_{sel_s_idx}"):
                                for el in story_beam_els:
                                    draft[el.uid] = (int(el.rec_b_mm), int(el.rec_h_mm))
                                st.session_state.prelim_reset_rev += 1
                                st.rerun()

                    rows_bm = []
                    for b in active_story_beams:
                        el = b_match_map[b.beam_id]
                        ch_b, ch_h = draft[el.uid] if el is not None else (int(b.b_mm), int(b.h_mm))
                        rec_lbl = el.rec_label if el is not None else "—"
                        st_txt = evaluate_size_status(ch_b, ch_h, el.rec_b_mm, el.rec_h_mm, mode="section") if el is not None else "Tùy chọn"
                        pos_r = getattr(b, "position_role", "") or infer_default_beam_position_role(
                            info, b.x1_m, b.y1_m, b.x2_m, b.y2_m, is_secondary=bool(b.is_secondary)
                        )
                        rows_bm.append(
                            {
                                "🤖 Ký hiệu": b.label,
                                "🤖 ID": b.beam_id,
                                "🤖 Loại": f"{b.beam_type} • {pos_r}",
                                "🤖 L(m)": b.length_m,
                                "🤖 Đề xuất": rec_lbl,
                                "✍️ b(mm)": str(ch_b),
                                "✍️ h(mm)": str(ch_h),
                                "🤖 Đ/C": st_txt,
                            }
                        )

                    if rows_bm:
                        edited_beams = st.data_editor(
                            pd.DataFrame(rows_bm),
                            width="stretch",
                            hide_index=True,
                            disabled=["🤖 Ký hiệu", "🤖 ID", "🤖 Loại", "🤖 L(m)", "🤖 Đề xuất", "🤖 Đ/C"],
                            column_config={
                                "✍️ b(mm)": st.column_config.SelectboxColumn(options=b_opts, required=True),
                                "✍️ h(mm)": st.column_config.SelectboxColumn(options=h_opts, required=True),
                            },
                            key=f"uni_beams_ed_{ver}_{sel_s_idx}_{lrev}_{prev_rev}",
                        )
                        b_by_id = {b.beam_id: b for b in active_story_beams}
                        for _, row in edited_beams.iterrows():
                            bid = str(row["🤖 ID"])
                            bm = b_by_id.get(bid)
                            if bm is None:
                                continue
                            el = b_match_map.get(bid)
                            if el is not None:
                                old_b, old_h = draft[el.uid]
                                nb = _parse_int_opt(row["✍️ b(mm)"], old_b)
                                nh = _parse_int_opt(row["✍️ h(mm)"], old_h)
                                if nb != old_b or nh != old_h:
                                    draft[el.uid] = (nb, nh)
                                    any_draft_changed = True
                            else:
                                bm.b_mm = _parse_int_opt(row["✍️ b(mm)"], bm.b_mm)
                                bm.h_mm = _parse_int_opt(row["✍️ h(mm)"], bm.h_mm)
                    else:
                        st.warning("⚠️ Chưa có đoạn dầm nào được tích chọn vẽ ở bảng trên.")

            # --- SUB 2: SÀN (SÀN TẦNG 1 -> SÀN TẦNG MÁI) ---
            elif active_sub == sub_opts[1] and is_ground_floor_slab:
                render_ground_slab_editor(info, ver)
            elif active_sub == sub_opts[1]:
                st.markdown(f"**1. Bảng vẽ Ô Sàn & Ban công — {slab_lvl_lbl} (tích hợp chung ô sàn trong nhà và ban công)**")
                slab_draw_rows = []
                for ix, lx in enumerate(info.grid.x_spans_m):
                    x_pair = f"{info.grid.x_labels[ix]}–{info.grid.x_labels[ix + 1]}"
                    for iy, ly in enumerate(info.grid.y_spans_m):
                        y_pair = f"{info.grid.y_labels[iy]}–{info.grid.y_labels[iy + 1]}"
                        k_b = f"{ix}-{iy}"
                        mode_b = info.get_bay_mode(story, ix, iy)
                        slab_draw_rows.append(
                            {
                                "🤖 Mã ô": k_b,
                                "🤖 Vị trí / KT": f"({x_pair})×({y_pair}) {lx:.1f}×{ly:.1f}m",
                                "✍️ Loại ô": mode_b,
                                "✍️ Vươn BC (m)": 0.0,
                                "✍️ Vẽ sàn": (mode_b != "Trống"),
                            }
                        )
                slab_draw_rows.append(
                    {
                        "🤖 Mã ô": "BC-FRONT",
                        "🤖 Vị trí / KT": f"Ban công mặt tiền (ngoài trục {info.grid.y_labels[0]})",
                        "✍️ Loại ô": "Ban công",
                        "✍️ Vươn BC (m)": round(float(story.front_cantilever_m), 2),
                        "✍️ Vẽ sàn": (float(story.front_cantilever_m) > 0.01),
                    }
                )
                slab_draw_rows.append(
                    {
                        "🤖 Mã ô": "BC-REAR",
                        "🤖 Vị trí / KT": f"Ban công mặt hậu (ngoài trục {info.grid.y_labels[-1]})",
                        "✍️ Loại ô": "Ban công",
                        "✍️ Vươn BC (m)": round(float(story.rear_cantilever_m), 2),
                        "✍️ Vẽ sàn": (float(story.rear_cantilever_m) > 0.01),
                    }
                )

                edited_slab_draw = st.data_editor(
                    pd.DataFrame(slab_draw_rows),
                    width="stretch",
                    hide_index=True,
                    disabled=["🤖 Mã ô", "🤖 Vị trí / KT"],
                    column_config={
                        "✍️ Loại ô": st.column_config.SelectboxColumn(
                            options=list(BAY_MODES) + ["Ban công"],
                            help="Chọn loại ô sàn (Sàn chính / Sân thượng / Cầu thang / Trống) hoặc Ban công.",
                        ),
                        "✍️ Vươn BC (m)": st.column_config.NumberColumn(
                            min_value=0.0,
                            max_value=2.5,
                            step=0.1,
                            format="%.2f",
                            help="Độ vươn ban công (m) áp dụng cho 2 dòng BC-FRONT và BC-REAR.",
                        ),
                        "✍️ Vẽ sàn": st.column_config.CheckboxColumn(
                            help="Tích chọn để vẽ & tính toán ô sàn hoặc ban công này."
                        ),
                    },
                    key=f"uni_slab_draw_ed_{ver}_{sel_s_idx}_{lrev}",
                )

                if st.button(
                    "✅ Xác nhận vẽ sàn & Nạp bảng sơ bộ chiều dày",
                    type="primary",
                    width="stretch",
                    key=f"btn_confirm_draw_slab_{ver}_{sel_s_idx}",
                ):
                    for _, r in edited_slab_draw.iterrows():
                        k_bay = str(r["🤖 Mã ô"])
                        is_draw = bool(r["✍️ Vẽ sàn"])
                        v_bc = float(r["✍️ Vươn BC (m)"]) if pd.notna(r["✍️ Vươn BC (m)"]) else 0.0
                        if k_bay == "BC-FRONT":
                            story.front_cantilever_m = round(max(0.9, v_bc) if (is_draw and v_bc <= 0.01) else (v_bc if is_draw else 0.0), 2)
                        elif k_bay == "BC-REAR":
                            story.rear_cantilever_m = round(max(0.9, v_bc) if (is_draw and v_bc <= 0.01) else (v_bc if is_draw else 0.0), 2)
                        else:
                            if not is_draw:
                                story.bay_modes[k_bay] = "Trống"
                            else:
                                raw_m = str(r["✍️ Loại ô"])
                                if raw_m not in ("Sàn chính", "Sân thượng", "Cầu thang"):
                                    raw_m = "Sân thượng" if story.is_roof else "Sàn chính"
                                story.bay_modes[k_bay] = raw_m
                    info.slab_draw_confirmed[str(sel_s_idx)] = True
                    _invalidate_prelim_cache()
                    st.session_state.layout_rev = lrev + 1
                    st.session_state.prelim_reset_rev += 1
                    st.rerun()

                st.divider()
                slab_is_drawn = bool(info.slab_draw_confirmed.get(str(sel_s_idx), False))
                st.markdown(f"**2. Bảng Sơ bộ Chiều dày Sàn & Ban công — {slab_lvl_lbl}**")
                if not slab_is_drawn:
                    st.info("📌 Nhấn nút **✅ Xác nhận vẽ sàn & Nạp bảng sơ bộ chiều dày** ở trên để vẽ các ô sàn/ban công đã chọn và tự động sơ bộ chiều dày bên dưới.")
                else:
                    h_slab_opts = _build_str_options(
                        [80, 90, 100, 110, 120, 130, 140, 150, 160, 180, 200, 220, 250],
                        [el.rec_h_mm for el in story_slab_els] + [draft[el.uid][1] for el in story_slab_els],
                    )
                    with st.expander("⚡ Gán nhanh chiều dày cho tất cả ô sàn & ban công tầng này", expanded=False):
                        qs1, qs2, qs3 = st.columns([1.0, 1.3, 1.3], gap="small")
                        def_sh = str(sug.slab_h_mm) if str(sug.slab_h_mm) in h_slab_opts else h_slab_opts[0]
                        qs_h = qs1.selectbox("Dày h (mm)", h_slab_opts, index=h_slab_opts.index(def_sh), key=f"qs_h_{ver}_{sel_s_idx}", help="Chiều dày bản sàn BTCT (mm); sơ bộ chọn h ≈ (1/35 ÷ 1/40)·L_ngắn và không nhỏ hơn 100 mm với sàn nhà ở.")
                        qs2.markdown("<div style='height: 28px;'></div>", unsafe_allow_html=True)
                        if qs2.button("⚡ Gán sàn tầng này", width="stretch", key=f"qs_ap_{ver}_{sel_s_idx}"):
                            for el in story_slab_els:
                                draft[el.uid] = (0, int(qs_h))
                            st.session_state.prelim_reset_rev += 1
                            st.rerun()
                        qs3.markdown("<div style='height: 28px;'></div>", unsafe_allow_html=True)
                        if qs3.button("🔄 Về đề xuất tầng", width="stretch", key=f"qs_rs_{ver}_{sel_s_idx}"):
                            for el in story_slab_els:
                                draft[el.uid] = (0, int(el.rec_h_mm))
                            st.session_state.prelim_reset_rev += 1
                            st.rerun()

                    bay_rows = []
                    bay_el_map: Dict[str, DetailedPreliminaryElement | None] = {}
                    main_c, roof_c = 0, 0
                    for ix, lx in enumerate(info.grid.x_spans_m):
                        x_pair = f"{info.grid.x_labels[ix]}–{info.grid.x_labels[ix + 1]}"
                        for iy, ly in enumerate(info.grid.y_spans_m):
                            y_pair = f"{info.grid.y_labels[iy]}–{info.grid.y_labels[iy + 1]}"
                            k_b = f"{ix}-{iy}"
                            mode_b = info.get_bay_mode(story, ix, iy)
                            if mode_b in ("Trống", "Cầu thang"):
                                continue
                            if mode_b == "Sân thượng":
                                roof_c += 1
                                p_tag = make_slab_panel_id(mode_b, roof_c)
                            else:
                                main_c += 1
                                p_tag = make_slab_panel_id(mode_b, main_c)
                            el_b = _match_bay_prelim_el(k_b, p_tag, sel_s_idx, story_slab_els)
                            bay_el_map[k_b] = el_b
                            ch_h = draft[el_b.uid][1] if el_b is not None else info.get_bay_thickness_mm(story, ix, iy)
                            rec_lbl = el_b.rec_label if el_b is not None else "—"
                            st_txt = evaluate_size_status(0, ch_h, 0, el_b.rec_h_mm, mode="slab") if el_b is not None else "—"
                            bay_rows.append(
                                {
                                    "🤖 Mã ô": k_b,
                                    "🤖 Trục / KT": f"{p_tag} • ({x_pair})×({y_pair}) {lx:.1f}×{ly:.1f}m",
                                    "🤖 Loại": mode_b,
                                    "🤖 Đề xuất": rec_lbl,
                                    "✍️ Chọn h(mm)": str(ch_h),
                                    "🤖 Đ/C": st_txt,
                                }
                            )
                    for side_k, bc_code, bc_desc, attr_m, attr_h in (
                        ("front", "BC-FRONT", f"BC trước • Vươn {story.front_cantilever_m:.2f}m", "front_cantilever_m", "front_cantilever_h_mm"),
                        ("rear", "BC-REAR", f"BC sau • Vươn {story.rear_cantilever_m:.2f}m", "rear_cantilever_m", "rear_cantilever_h_mm"),
                    ):
                        if float(getattr(story, attr_m, 0.0) or 0.0) > 0.01:
                            el_c = _match_cant_prelim_el(side_k, story_slab_els)
                            bay_el_map[bc_code] = el_c
                            ch_h = draft[el_c.uid][1] if el_c is not None else int(getattr(story, attr_h))
                            rec_lbl = el_c.rec_label if el_c is not None else "—"
                            st_txt = evaluate_size_status(0, ch_h, 0, el_c.rec_h_mm, mode="slab") if el_c is not None else "—"
                            bay_rows.append(
                                {
                                    "🤖 Mã ô": bc_code,
                                    "🤖 Trục / KT": bc_desc,
                                    "🤖 Loại": "Ban công",
                                    "🤖 Đề xuất": rec_lbl,
                                    "✍️ Chọn h(mm)": str(ch_h),
                                    "🤖 Đ/C": st_txt,
                                }
                            )

                    if bay_rows:
                        edited_bays = st.data_editor(
                            pd.DataFrame(bay_rows),
                            width="stretch",
                            hide_index=True,
                            disabled=["🤖 Mã ô", "🤖 Trục / KT", "🤖 Loại", "🤖 Đề xuất", "🤖 Đ/C"],
                            column_config={
                                "✍️ Chọn h(mm)": st.column_config.SelectboxColumn(options=h_slab_opts, required=True),
                            },
                            key=f"uni_bays_ed_{ver}_{sel_s_idx}_{lrev}_{prev_rev}",
                        )
                        for _, r in edited_bays.iterrows():
                            k_bay = str(r["🤖 Mã ô"])
                            el_b = bay_el_map.get(k_bay)
                            nh = _parse_int_opt(r["✍️ Chọn h(mm)"], info.preliminary.slab_h_mm)
                            if el_b is not None:
                                if nh != draft[el_b.uid][1]:
                                    draft[el_b.uid] = (0, nh)
                                    any_draft_changed = True
                            elif k_bay == "BC-FRONT":
                                story.front_cantilever_h_mm = nh
                            elif k_bay == "BC-REAR":
                                story.rear_cantilever_h_mm = nh
                            else:
                                story.bay_thickness_mm[k_bay] = nh
                    else:
                        st.warning("⚠️ Chưa có ô sàn hoặc ban công nào được tích chọn vẽ ở bảng trên.")

            # --- SUB 3: CỘT ---
            elif active_sub == sub_opts[2]:
                from core.geometry.layout_resolver import (
                    COLUMN_ROLE_CORNER,
                    COLUMN_ROLE_EDGE,
                    COLUMN_ROLE_INNER,
                    COLUMN_ROLE_OPTIONS,
                    infer_edges_for_role,
                    sync_column_layout_with_grid,
                )

                cmap = sync_column_layout_with_grid(info)
                st.markdown("**1. Bảng vẽ Cột theo giao trục (chọn vị trí Cột góc / Cột biên / Cột giữa & tích cột cần vẽ)**")
                col_draw_rows = []
                ordered_axes = [
                    make_column_axis_id(xl, yl)
                    for xl in info.grid.x_labels
                    for yl in info.grid.y_labels
                ]
                for ax in ordered_axes:
                    rec = cmap[ax]
                    role_r = str(rec.get("role", COLUMN_ROLE_INNER))
                    align_desc = (
                        "Căn biên 2 trục (X & Y)"
                        if role_r == COLUMN_ROLE_CORNER
                        else ("Căn biên 1 trục" if role_r == COLUMN_ROLE_EDGE else "Đồng tâm trục")
                    )
                    col_draw_rows.append(
                        {
                            "🤖 Trục": ax,
                            "🤖 Tọa độ (m)": f"({rec['x_grid_m']:.2f}, {rec['y_grid_m']:.2f})",
                            "✍️ Vị trí cột": role_r,
                            "🤖 Quy tắc căn": align_desc,
                            "✍️ Vẽ cột": bool(rec.get("active", True)),
                        }
                    )

                edited_col_draw = st.data_editor(
                    pd.DataFrame(col_draw_rows),
                    width="stretch",
                    hide_index=True,
                    disabled=["🤖 Trục", "🤖 Tọa độ (m)", "🤖 Quy tắc căn"],
                    column_config={
                        "✍️ Vị trí cột": st.column_config.SelectboxColumn(
                            options=COLUMN_ROLE_OPTIONS,
                            required=True,
                            help="Cột góc: căn biên cả 2 trục; Cột biên: căn biên 1 trục; Cột giữa: lấy tâm trục.",
                        ),
                        "✍️ Vẽ cột": st.column_config.CheckboxColumn(
                            help="Tích chọn để vẽ và tính toán cột này trong mô hình; bỏ tích sẽ không vẽ cột và không sinh móng tại trục này."
                        ),
                    },
                    key=f"uni_col_draw_ed_{ver}_{lrev}",
                )

                if st.button(
                    "✅ Xác nhận vẽ cột & Nạp bảng sơ bộ kích thước",
                    type="primary",
                    width="stretch",
                    key=f"btn_confirm_draw_col_{ver}",
                ):
                    n_checked = sum(1 for _, r in edited_col_draw.iterrows() if bool(r["✍️ Vẽ cột"]))
                    if n_checked == 0:
                        st.error("❌ Phải chọn vẽ ít nhất 1 cột trong mô hình!")
                    else:
                        xs_g = list(info.grid.x_coords_m)
                        ys_g = list(info.grid.y_coords_m)
                        nx_g, ny_g = len(xs_g), len(ys_g)
                        for _, r in edited_col_draw.iterrows():
                            ax_k = str(r["🤖 Trục"])
                            if ax_k not in cmap:
                                continue
                            new_role = str(r["✍️ Vị trí cột"])
                            if new_role not in COLUMN_ROLE_OPTIONS:
                                new_role = COLUMN_ROLE_INNER
                            ex, ey = infer_edges_for_role(
                                new_role, cmap[ax_k]["ix"], cmap[ax_k]["iy"], nx_g, ny_g, xs_g, ys_g
                            )
                            cmap[ax_k]["role"] = new_role
                            cmap[ax_k]["edge_x"] = ex
                            cmap[ax_k]["edge_y"] = ey
                            cmap[ax_k]["active"] = bool(r["✍️ Vẽ cột"])
                        info.column_draw_confirmed = True
                        _invalidate_prelim_cache()
                        st.session_state.layout_rev = lrev + 1
                        st.session_state.prelim_reset_rev += 1
                        st.rerun()

                st.divider()
                st.markdown(f"**2. Bảng Sơ bộ Kích thước Cột — Đợt cột {col_story_lbl} (chỉ gồm các cột đã xác nhận vẽ)**")
                if not bool(getattr(info, "column_draw_confirmed", False)):
                    st.info("📌 Nhấn nút **✅ Xác nhận vẽ cột & Nạp bảng sơ bộ kích thước** ở trên để vẽ các cột đã chọn lên bản vẽ 2D đúng vị trí lệch biên và tự động sơ bộ kích thước bên dưới.")
                else:
                    extra_cb = [el.rec_b_mm for el in story_col_els] + [draft[el.uid][0] for el in story_col_els]
                    extra_ch = [el.rec_h_mm for el in story_col_els] + [draft[el.uid][1] for el in story_col_els]
                    cb_opts = _build_str_options([200, 220, 250, 300, 350, 400, 450, 500], extra_cb)
                    ch_opts = _build_str_options([200, 220, 250, 300, 350, 400, 450, 500, 600, 700], extra_ch)

                    col_rows = []
                    col_el_list: List[Tuple[str, DetailedPreliminaryElement]] = []
                    for xl in info.grid.x_labels:
                        for yl in info.grid.y_labels:
                            ax = make_column_axis_id(xl, yl)
                            if not info.is_column_active(ax):
                                continue
                            el_c = _match_col_prelim_el(ax, col_sel_idx, story_col_els)
                            if el_c is None:
                                continue
                            col_el_list.append((ax, el_c))
                            ch_b, ch_h = draft[el_c.uid]
                            role_lbl = cmap.get(ax, {}).get("role", el_c.sub_type)
                            col_rows.append(
                                {
                                    "🤖 Cột": el_c.element_id,
                                    "🤖 Trục": ax,
                                    "🤖 Loại / Tải": f"{role_lbl} • {el_c.auto_input_summary}",
                                    "🤖 Đề xuất": el_c.rec_label,
                                    "✍️ b(mm)": str(ch_b),
                                    "✍️ h(mm)": str(ch_h),
                                    "🤖 Đ/C": evaluate_size_status(ch_b, ch_h, el_c.rec_b_mm, el_c.rec_h_mm, mode="section"),
                                }
                            )

                    if col_rows:
                        with st.expander(f"⚡ Gán nhanh tiết diện cho {len(col_el_list)} cột của {col_story_lbl}", expanded=False):
                            qc1, qc2, qc3, qc4 = st.columns([1.0, 1.0, 1.2, 1.2], gap="small")
                            def_cb = str(sug.col_b_mm) if str(sug.col_b_mm) in cb_opts else cb_opts[0]
                            def_ch = str(sug.col_h_mm) if str(sug.col_h_mm) in ch_opts else ch_opts[0]
                            qc_b = qc1.selectbox("b cột", cb_opts, index=cb_opts.index(def_cb), key=f"qc_b_{ver}_{col_sel_idx}", help="Cạnh tiết diện cột phương Y (mm); tối thiểu ≥ 200 mm (TCVN 5574:2018).")
                            qc_h = qc2.selectbox("h cột", ch_opts, index=ch_opts.index(def_ch), key=f"qc_h_{ver}_{col_sel_idx}", help="Cạnh tiết diện cột phương X (mm); tăng theo phương chịu uốn/gió lớn để đảm bảo chuyển vị ≤ H/500.")
                            qc3.markdown("<div style='height: 28px;'></div>", unsafe_allow_html=True)
                            if qc3.button("⚡ Gán cột tầng này", width="stretch", key=f"qc_ap_{ver}_{col_sel_idx}"):
                                for _, el_c in col_el_list:
                                    draft[el_c.uid] = (int(qc_b), int(qc_h))
                                st.session_state.prelim_reset_rev += 1
                                st.rerun()
                            qc4.markdown("<div style='height: 28px;'></div>", unsafe_allow_html=True)
                            if qc4.button("🔄 Về đề xuất tầng", width="stretch", key=f"qc_rs_{ver}_{col_sel_idx}"):
                                for _, el_c in col_el_list:
                                    draft[el_c.uid] = (int(el_c.rec_b_mm), int(el_c.rec_h_mm))
                                st.session_state.prelim_reset_rev += 1
                                st.rerun()

                        edited_cols = st.data_editor(
                            pd.DataFrame(col_rows),
                            width="stretch",
                            hide_index=True,
                            disabled=["🤖 Cột", "🤖 Trục", "🤖 Loại / Tải", "🤖 Đề xuất", "🤖 Đ/C"],
                            column_config={
                                "✍️ b(mm)": st.column_config.SelectboxColumn(options=cb_opts, required=True),
                                "✍️ h(mm)": st.column_config.SelectboxColumn(options=ch_opts, required=True),
                            },
                            key=f"uni_cols_ed_{ver}_{col_sel_idx}_{lrev}_{prev_rev}",
                        )
                        for idx_r, (_, r) in enumerate(edited_cols.iterrows()):
                            ax, el_c = col_el_list[idx_r]
                            old_b, old_h = draft[el_c.uid]
                            nb = _parse_int_opt(r["✍️ b(mm)"], old_b)
                            nh = _parse_int_opt(r["✍️ h(mm)"], old_h)
                            if nb != old_b or nh != old_h:
                                draft[el_c.uid] = (nb, nh)
                                any_draft_changed = True

                # --- MODULE P2.3: KHAI BÁO CỘT CẤY / DẦM CHUYỂN (BẮT ĐẦU TỪ TẦNG 2+) ---
                if len(info.stories) >= 2:
                    from models.project_model import PlantedColumnConfig

                    pcs = info.planted_columns
                    with st.expander(f"🏗️ Cột cấy / Dầm chuyển (bắt đầu từ Tầng 2+) — Đang có {len(pcs)} cột cấy", expanded=bool(pcs)):
                        st.caption(
                            "📌 Cột cấy đặt tại vị trí bất kỳ trên nhịp dầm chuyển; tải tập trung tự đồng bộ sang Truyền tải Tab 2, FEM Tab 3, 3D, Cốt treo/Vai bò Bước 4, BOQ/BBS & DXF."
                        )
                        pc_c1, pc_c2, pc_c3, pc_c4 = st.columns(4, gap="small")
                        with pc_c1:
                            new_dir = st.selectbox("✍️ Phương dầm chuyển", ["X", "Y"], key=f"pc_new_dir_{ver}", help="Chọn phương của dầm chuyển đỡ cột cấy (Dầm chính phương X hay Dầm dọc phương Y).")
                        with pc_c2:
                            ax_pool = info.grid.y_labels if new_dir == "X" else info.grid.x_labels
                            new_ax = st.selectbox("✍️ Trục dầm chuyển", ax_pool, key=f"pc_new_ax_{ver}_{new_dir}", help="Chọn trục lưới chứa dầm chuyển nơi đặt chân cột cấy (cột không xuống thẳng móng).")
                        with pc_c3:
                            sp_pool = list(range(len(info.grid.x_spans_m if new_dir == "X" else info.grid.y_spans_m)))
                            new_sp = int(st.selectbox("✍️ Nhịp thứ", sp_pool, format_func=lambda i: f"Nhịp {i + 1}", key=f"pc_new_sp_{ver}_{new_dir}", help="Chọn số thứ tự nhịp trên trục dầm chuyển nơi đặt vị trí chân cột cấy."))
                        with pc_c4:
                            new_pos = float(st.slider("✍️ Vị trí trên nhịp", 0.20, 0.80, 0.50, 0.05, key=f"pc_new_pos_{ver}", help="Tỷ lệ vị trí đặt cột cấy dọc theo nhịp dầm chuyển (0.50 = ngay giữa nhịp, gây mô-men uốn lớn nhất)."))

                        pc_c5, pc_c6, pc_c7, pc_c8 = st.columns(4, gap="small")
                        with pc_c5:
                            new_ts = int(
                                st.selectbox(
                                    "✍️ Tầng dầm chuyển",
                                    list(range(len(info.stories) - 1)),
                                    format_func=lambda i: get_story_slab_level_name(info.stories, i),
                                    key=f"pc_new_ts_{ver}", help="Chọn tầng đặt dầm chuyển đỡ toàn bộ các tầng cột cấy phía trên (tự động truyền lực tập trung vào FEM Bước 3 & Bước 4)."
                                )
                            )
                        with pc_c6:
                            new_cb = int(st.selectbox("✍️ b cột cấy (mm)", [200, 220, 250, 300, 350], index=0, key=f"pc_new_cb_{ver}", help="Cạnh tiết diện cột phương Y (mm); tối thiểu ≥ 200 mm (TCVN 5574:2018)."))
                        with pc_c7:
                            new_ch = int(st.selectbox("✍️ h cột cấy (mm)", [200, 250, 300, 350, 400], index=2, key=f"pc_new_ch_{ver}", help="Cạnh tiết diện cột phương X (mm); tăng theo phương có mô-men uốn lớn."))
                        with pc_c8:
                            new_trib = float(st.number_input("✍️ S sàn truyền tải/tầng (m²)", 2.0, 40.0, 12.0, 1.0, key=f"pc_new_tr_{ver}", help="Diện truyền tải sàn trung bình mỗi tầng dồn về cột cấy (m²) dùng tính lực tập trung truyền lên dầm chuyển."))

                        if st.button("➕ Thêm Cột cấy trên Dầm chuyển", width="stretch", key=f"pc_btn_add_{ver}"):
                            next_no = len(pcs) + 1
                            pcs.append(
                                PlantedColumnConfig(
                                    col_id=f"CC-{next_no}",
                                    enabled=True,
                                    transfer_story_index=new_ts,
                                    end_story_index=len(info.stories) - 1,
                                    beam_direction=new_dir,
                                    axis_label=str(new_ax),
                                    span_index=new_sp,
                                    pos_ratio=new_pos,
                                    b_mm=new_cb,
                                    h_mm=new_ch,
                                    trib_area_m2=new_trib,
                                )
                            )
                            _invalidate_prelim_cache()
                            invalidate_all_design_runs_for_recalc(st.session_state, clear_p1_widgets=False)
                            st.rerun()

                        if pcs:
                            for idx_pc, pc_item in enumerate(list(pcs)):
                                pg = info.get_planted_column_geometry(pc_item)
                                pl = info.calc_planted_column_base_loads(pc_item)
                                r_l, r_r = st.columns([4.5, 1.0], gap="small")
                                with r_l:
                                    if pg:
                                        st.caption(
                                            f"**{pc_item.col_id}** ({pc_item.b_mm}×{pc_item.h_mm} mm) • {pg['story_range_label']} • "
                                            f"Đặt trên **{pg['transfer_beam_label']}** tại {pg['pos_m']}m ({int(pg['pos_ratio']*100)}% nhịp) • "
                                            f"P_tt ≈ **{pl['total_des_kN']} kN**"
                                        )
                                with r_r:
                                    if st.button("🗑️ Xóa", key=f"pc_del_{ver}_{idx_pc}", width="stretch"):
                                        pcs.pop(idx_pc)
                                        _invalidate_prelim_cache()
                                        invalidate_all_design_runs_for_recalc(st.session_state, clear_p1_widgets=False)
                                        st.rerun()

            # --- SUB 4: CẦU THANG (ĐA DẠNG 5 LOẠI & ĐỒNG BỘ 2 CHIỀU VỚI BƯỚC 4) ---
            elif active_sub == sub_opts[3]:
                sw = info.stairwell
                p1_sw_rev = st.session_state.get("p1_sw_sync_rev", 0)
                sw_before = (
                    bool(sw.enabled),
                    str(getattr(sw, "stair_type_code", "2_ve_chu_U")),
                    int(sw.bay_ix),
                    int(sw.bay_iy),
                    bool(sw.full_bay),
                    str(sw.span_direction),
                    int(sw.start_story_index),
                    int(sw.end_story_index),
                    int(sw.num_steps),
                    float(sw.tread_mm),
                    int(sw.waist_mm),
                    float(sw.flight_width_m),
                    float(sw.landing_width_m),
                    int(sw.landing_beam_h_mm),
                    int(getattr(sw, "flight1_steps", 12)),
                    int(getattr(sw, "middle_flight_steps", 3)),
                )

                sw.enabled = st.checkbox(
                    "✍️ Bật Ô Cầu thang bộ đồng bộ toàn công trình (Bước 1 → Bước 5)",
                    value=bool(sw.enabled),
                    key=f"sw_en_{ver}_{p1_sw_rev}", help="Kích hoạt lỗ mở & kết cấu cầu thang bộ đồng bộ toàn nhà (tự trừ sàn trong BOQ, gán tải thang lên dầm, nhận diện cột ngắn chiếu nghỉ)."
                )

                st_codes_p1 = list(STAIR_TYPE_OPTIONS.keys())
                cur_stc_p1 = getattr(sw, "stair_type_code", "2_ve_chu_U")
                if cur_stc_p1 not in st_codes_p1:
                    cur_stc_p1 = "2_ve_chu_U"
                sw.stair_type_code = st.selectbox(
                    "✍️ Dạng cầu thang (nguồn duy nhất cho Mặt bằng CAD, Tải trọng & Thiết kế thép Bước 4):",
                    st_codes_p1,
                    index=st_codes_p1.index(cur_stc_p1),
                    format_func=lambda k: STAIR_TYPE_OPTIONS[k],
                    disabled=not sw.enabled,
                    key=f"sw_type_p1_{ver}_{p1_sw_rev}", help="Chọn hình dạng cầu thang (2 vế chữ U, 3 vế chữ U, chữ L, 1 vế thẳng) — nguồn hình học duy nhất cho 2D/3D, tải trọng và tính thép Bước 4."
                )
                no_dcn_p1 = sw.stair_type_code == "1_ve_thang"

                cur_sw_bay_idx = next(
                    (i for i, (ix, iy, _) in enumerate(bay_choices) if ix == sw.bay_ix and iy == sw.bay_iy),
                    0,
                )
                sc1, sc2 = st.columns(2, gap="small")
                with sc1:
                    sel_sw_bay = st.selectbox("✍️ Ô lưới đặt cầu thang:", range(len(bay_choices)), index=cur_sw_bay_idx, format_func=lambda i: bay_choices[i][2], disabled=not sw.enabled, key=f"sw_bay_{ver}_{p1_sw_rev}", help="Chọn ô lưới trục (X–Y) chứa giếng cầu thang bộ trên mặt bằng kết cấu.")
                    sw.bay_ix, sw.bay_iy, _ = bay_choices[sel_sw_bay]
                    sw.full_bay = st.checkbox("✍️ Chiếm trọn ô lưới trục", value=bool(sw.full_bay), disabled=not sw.enabled, key=f"sw_full_{ver}_{p1_sw_rev}", help="Bật nếu ô thang bộ phủ hết kích thước ô lưới; tắt để nhập chính xác kích thước lỗ thang nhỏ hơn ô lưới.")
                with sc2:
                    sw.span_direction = st.radio("✍️ Phương vế thang:", ["Y", "X"], index=0 if str(sw.span_direction).upper() != "X" else 1, horizontal=True, format_func=lambda d: "Dọc Y" if d == "Y" else "Ngang X", disabled=not sw.enabled, key=f"sw_dir_{ver}_{p1_sw_rev}", help="Hướng chạy của bản thang nghiêng (song song X hoặc song song Y) — quyết định cặp dầm đỡ vế thang và vị trí dầm chiếu nghỉ.")
                    n_st = len(info.stories)
                    st_r1, st_r2 = st.columns(2, gap="small")
                    sw.start_story_index = st_r1.selectbox("Từ tầng:", range(n_st), index=min(int(sw.start_story_index), n_st - 1), format_func=lambda i: info.stories[i].name, disabled=not sw.enabled, key=f"sw_st0_{ver}_{p1_sw_rev}", help="Tầng bắt đầu có vế cầu thang bộ đi lên (thường là Tầng 1 hoặc tầng hầm nếu đi từ hầm).")
                    end_opts = list(range(sw.start_story_index, n_st))
                    cur_end = max(sw.start_story_index, min(int(sw.end_story_index), n_st - 1))
                    sw.end_story_index = st_r2.selectbox("Đến tầng:", end_opts, index=end_opts.index(cur_end), format_func=lambda i: info.stories[i].name, disabled=not sw.enabled, key=f"sw_st1_{ver}_{p1_sw_rev}", help="Tầng cao nhất có lỗ mở cầu thang bộ (ví dụ tầng áp mái hoặc sân thượng có tum).")

                bay_lx = info.grid.x_spans_m[sw.bay_ix]
                bay_ly = info.grid.y_spans_m[sw.bay_iy]
                if sw.enabled and not sw.full_bay:
                    sd1, sd2, sd3 = st.columns(3, gap="small")
                    sw.width_m = sd1.number_input(f"Rộng X (≤{bay_lx:.1f})", 0.8, max(0.9, float(bay_lx)), min(max(0.8, float(sw.width_m)), float(bay_lx)), 0.1, key=f"sw_w_{ver}_{p1_sw_rev}", help="Chiều rộng lọt lòng lỗ cầu thang theo phương X (m), không vượt quá nhịp ô lưới đang chọn.")
                    sw.length_m = sd2.number_input(f"Dài Y (≤{bay_ly:.1f})", 0.8, max(0.9, float(bay_ly)), min(max(0.8, float(sw.length_m)), float(bay_ly)), 0.1, key=f"sw_l_{ver}_{p1_sw_rev}", help="Chiều dài lọt lòng lỗ cầu thang theo phương Y (m), không vượt quá nhịp ô lưới đang chọn.")
                    anc_idx = STAIR_ANCHORS.index(sw.anchor) if sw.anchor in STAIR_ANCHORS else 0
                    sw.anchor = sd3.selectbox("Neo về phía:", STAIR_ANCHORS, index=anc_idx, key=f"sw_anc_{ver}_{p1_sw_rev}", help="Chọn góc/mép ô lưới mà ô thang bộ áp sát vào để định vị chính xác trên bản vẽ mặt bằng CAD và 3D.")

                sg1, sg2, sg3 = st.columns(3, gap="small")
                with sg1:
                    sw.num_steps = int(st.number_input("✍️ Số bậc/tầng", 13, 31, int(sw.num_steps), 2, disabled=not sw.enabled, key=f"sw_ns_{ver}_{p1_sw_rev}", help="Tổng số bậc thang cho 1 tầng (nhà phố thường chọn 21 hoặc 25 bậc theo quy tắc Sinh–Lão–Bệnh–Tử, chiều cao bậc 150–175 mm)."))
                    sw.flight_width_m = float(st.number_input("✍️ Rộng 1 vế (m)", 0.8, 1.8, float(sw.flight_width_m), 0.05, disabled=not sw.enabled, key=f"sw_fw_{ver}_{p1_sw_rev}", help="Bề rộng thông thủy 1 vế thang (m); nhà ở dân dụng thường chọn 0.90–1.20 m theo QCVN 06 / TCVN 13967."))
                with sg2:
                    sw.tread_mm = float(st.number_input("✍️ Mặt bậc (mm)", 220, 320, int(sw.tread_mm), 10, disabled=not sw.enabled, key=f"sw_tr_{ver}_{p1_sw_rev}", help="Chiều rộng mặt bậc b (mm); tiêu chuẩn nhân trắc học nhà ở chọn 250–280 mm."))
                    sw.landing_width_m = float(st.number_input("✍️ Chiếu nghỉ (m)", 0.9, 2.2, min(2.2, max(0.9, float(sw.landing_width_m))), 0.05, disabled=(not sw.enabled or no_dcn_p1), key=f"sw_lw_{ver}_{p1_sw_rev}", help="Chiều rộng bản chiếu nghỉ (m), tối thiểu không nhỏ hơn bề rộng 1 vế thang (≥ 1.0–1.2 m)."))
                with sg3:
                    sw.waist_mm = int(st.number_input("✍️ Bản thang (mm)", 100, 220, min(220, max(100, int(sw.waist_mm))), 10, disabled=not sw.enabled, key=f"sw_hs_{ver}_{p1_sw_rev}", help="Chiều dày bản thang nghiêng BTCT h_s (mm), sơ bộ chọn L_thang/25 ÷ L_thang/30 (thường 120–150 mm)."))
                    dcn_opts = [250, 300, 350, 400]
                    dcn_idx = dcn_opts.index(int(sw.landing_beam_h_mm)) if int(sw.landing_beam_h_mm) in dcn_opts else 1
                    sw.landing_beam_h_mm = int(st.selectbox("✍️ Cao DCN (mm)", dcn_opts, index=dcn_idx, disabled=(not sw.enabled or no_dcn_p1), key=f"sw_dcnh_{ver}_{p1_sw_rev}", help="Chiều cao dầm chiếu nghỉ (mm) đỡ bản chiếu nghỉ giữa tầng (thường chọn 200×300 hoặc 200×350 mm)."))

                if sw.enabled and sw.stair_type_code == "2_ve_chu_L":
                    max_f1 = max(5, int(sw.num_steps) - 4)
                    cur_f1 = min(max_f1, max(4, int(getattr(sw, "flight1_steps", round(sw.num_steps * 0.55)))))
                    sw.flight1_steps = int(st.slider("✍️ Số bậc Vế 1 (thang chữ L):", 4, max_f1, cur_f1, key=f"sw_f1_p1_{ver}_{p1_sw_rev}", help="Phân bổ số bậc cho Vế 1 của thang chữ L; số bậc Vế 2 sẽ tự tính bằng Tổng bậc trừ Vế 1."))
                elif sw.enabled and sw.stair_type_code in ("3_ve_chu_U", "3_ve_chu_U_2cn_chia_bac", "3_ve_chu_U_1cn_chia_bac"):
                    max_mf = max(3, min(8, int(sw.num_steps) - 8))
                    cur_mf = min(max_mf, max(2, int(getattr(sw, "middle_flight_steps", 3))))
                    sw.middle_flight_steps = int(st.slider("✍️ Số bậc Vế giữa (thang 3 vế):", 2, max_mf, cur_mf, key=f"sw_mf_p1_{ver}_{p1_sw_rev}", help="Số bậc nằm ở đoạn giữa của cầu thang 3 vế (chữ U có vế giữa, thường dùng khi lồng thang máy ở lõi giữa)."))

                # --- MODULE P2.1: THANG MÁY GIA ĐÌNH (HỐ PIT + GIẾNG THANG + DẦM ĐỈNH) ---
                ev = info.elevator
                ev_before = (
                    bool(ev.enabled), int(ev.capacity_kg), str(ev.shaft_type), bool(ev.inside_stair_u3),
                    int(ev.bay_ix), int(ev.bay_iy), float(ev.shaft_w_m), float(ev.shaft_l_m),
                    float(ev.pit_depth_m), int(ev.pit_wall_mm), int(ev.pit_slab_mm),
                    int(ev.wall_thick_mm), int(ev.col_size_mm), int(ev.overhead_beam_h_mm),
                    int(ev.start_story_index), int(ev.end_story_index),
                )
                with st.expander("🛗 Tích hợp Thang máy gia đình (Hố pit + Giếng thang + Dầm đỉnh móc treo)", expanded=bool(ev.enabled)):
                    ev.enabled = st.checkbox("✍️ Có bố trí Thang máy gia đình", value=bool(ev.enabled), key=f"ev_en_{ver}_{p1_sw_rev}", help="Bật nếu công trình có thang máy gia đình để tự động tính hố pit, dầm đỉnh móc treo, tải trọng thang máy và BOQ/BBS.")
                    if ev.enabled:
                        ec1, ec2, ec3 = st.columns(3, gap="small")
                        cap_opts = [300, 350, 450, 630]
                        cap_idx = cap_opts.index(int(ev.capacity_kg)) if int(ev.capacity_kg) in cap_opts else 2
                        ev.capacity_kg = int(ec1.selectbox("✍️ Tải trọng (kg)", cap_opts, index=cap_idx, key=f"ev_cap_{ver}_{p1_sw_rev}", help="Tải trọng định mức cabin thang máy gia đình (350–630 kg tương ứng 4–8 người), quyết định lực hãm phanh bảo hiểm hố pit & dầm đỉnh."))
                        sh_opts = ["khung_btct", "vach_btct"]
                        sh_idx = sh_opts.index(ev.shaft_type) if ev.shaft_type in sh_opts else 0
                        ev.shaft_type = ec2.selectbox(
                            "✍️ Kết cấu giếng",
                            sh_opts,
                            index=sh_idx,
                            format_func=lambda k: "Khung cột + dầm giằng" if k == "khung_btct" else "Vách BTCT liền khối",
                            key=f"ev_sht_{ver}_{p1_sw_rev}", help="Chọn khung 4 cột + dầm giằng BTCT (nhà 3–5 tầng) hoặc lõi vách BTCT liền khối (tăng độ cứng ngang trong FEM 3D)."
                        )
                        ev.inside_stair_u3 = ec3.checkbox("✍️ Lồng tâm thang bộ", value=bool(ev.inside_stair_u3 and sw.enabled), disabled=not sw.enabled, key=f"ev_u3_{ver}_{p1_sw_rev}", help="Bật nếu giếng thang máy nằm gọn trong lõi giữa của cầu thang bộ 3 vế — hệ thống tự tính kích thước ô thang máy.")
                        _auto_ev = info.get_auto_elevator_shaft_dims() if (ev.inside_stair_u3 and sw.enabled) else {"auto_applied": False, "feasible": True, "note": ""}
                        _lock_ev_dims = bool(_auto_ev.get("auto_applied", False))
                        if _lock_ev_dims:
                            ev.shaft_w_m = float(_auto_ev["shaft_w_m"])
                            ev.shaft_l_m = float(_auto_ev["shaft_l_m"])
                            if _auto_ev.get("feasible", True):
                                st.success(f"🛗 {_auto_ev['note']}")
                            else:
                                st.warning(f"⚠️ {_auto_ev['note']}")
                        elif ev.inside_stair_u3 and sw.enabled and _auto_ev.get("note"):
                            st.warning(f"⚠️ {_auto_ev['note']}")
                        ec4, ec5, ec6 = st.columns(3, gap="small")
                        if _lock_ev_dims:
                            ec4.number_input("🤖 Rộng giếng X (m)", 1.0, 2.8, float(ev.shaft_w_m), 0.05, disabled=True, key=f"ev_w_auto_{ver}_{p1_sw_rev}_{ev.shaft_w_m:.2f}", help="Tự động tính từ kích thước ô cầu thang 3 vế chữ U bên trên.")
                            ec5.number_input("🤖 Dài giếng Y (m)", 1.0, 2.8, float(ev.shaft_l_m), 0.05, disabled=True, key=f"ev_l_auto_{ver}_{p1_sw_rev}_{ev.shaft_l_m:.2f}", help="Tự động tính từ kích thước ô cầu thang 3 vế chữ U bên trên.")
                        else:
                            ev.shaft_w_m = float(ec4.number_input("✍️ Rộng giếng X (m)", 1.0, 2.8, float(ev.shaft_w_m), 0.1, key=f"ev_w_{ver}_{p1_sw_rev}", help="Kích thước lọt lòng giếng thang máy theo phương X (m), phổ biến 1.4–1.8 m cho thang gia đình."))
                            ev.shaft_l_m = float(ec5.number_input("✍️ Dài giếng Y (m)", 1.0, 2.8, float(ev.shaft_l_m), 0.1, key=f"ev_l_{ver}_{p1_sw_rev}", help="Kích thước lọt lòng giếng thang máy theo phương Y (m), phổ biến 1.5–1.9 m."))
                        ev.pit_depth_m = float(ec6.number_input("✍️ Sâu hố pit (m)", 0.6, 2.0, float(ev.pit_depth_m), 0.1, key=f"ev_pit_{ver}_{p1_sw_rev}", help="Chiều sâu hố pit thang máy tính từ cốt sàn dừng thấp nhất (m); thang gia đình thường sâu 0.8–1.4 m."))
                        ec7, ec8, ec9 = st.columns(3, gap="small")
                        ev.pit_wall_mm = int(ec7.selectbox("✍️ Dày vách pit (mm)", [150, 200, 250], index=[150, 200, 250].index(int(ev.pit_wall_mm)) if int(ev.pit_wall_mm) in [150, 200, 250] else 1, key=f"ev_pw_{ver}_{p1_sw_rev}", help="Chiều dày vách chắn đất BTCT tầng hầm (TCVN 5574:2018: thường chọn 200–300 mm để chống thấm và chịu uốn/cắt áp lực đất)."))
                        ev.pit_slab_mm = int(ec8.selectbox("✍️ Dày đáy pit (mm)", [200, 250, 300], index=[200, 250, 300].index(int(ev.pit_slab_mm)) if int(ev.pit_slab_mm) in [200, 250, 300] else 1, key=f"ev_ps_{ver}_{p1_sw_rev}", help="Chiều dày bản đáy BTCT hố pit chịu xung lực hãm phanh & đẩy nổi nước ngầm (thường 250–300 mm)."))
                        ev.overhead_beam_h_mm = int(ec9.selectbox("✍️ Cao dầm đỉnh (mm)", [300, 350, 400, 450], index=[300, 350, 400, 450].index(int(ev.overhead_beam_h_mm)) if int(ev.overhead_beam_h_mm) in [300, 350, 400, 450] else 1, key=f"ev_ohh_{ver}_{p1_sw_rev}", help="Chiều cao tiết diện dầm (mm), sơ bộ theo TCVN 5574:2018 chọn h ≈ (1/10 ÷ 1/14)·L_nhịp đối với dầm chính."))
                        ev.start_story_index = 0
                        ev.end_story_index = max(0, len(info.stories) - 1)
                        if not (ev.inside_stair_u3 and sw.enabled):
                            cur_ev_bay = next((i for i, (ix, iy, _) in enumerate(bay_choices) if ix == ev.bay_ix and iy == ev.bay_iy), 0)
                            sel_ev_bay = st.selectbox("✍️ Ô lưới đặt giếng thang máy:", range(len(bay_choices)), index=cur_ev_bay, format_func=lambda i: bay_choices[i][2], key=f"ev_bay_{ver}_{p1_sw_rev}", help="Chọn ô lưới trục chứa giếng thang máy khi không đặt lồng trong lòng cầu thang bộ.")
                            ev.bay_ix, ev.bay_iy, _ = bay_choices[sel_ev_bay]
                ev_after = (
                    bool(ev.enabled), int(ev.capacity_kg), str(ev.shaft_type), bool(ev.inside_stair_u3),
                    int(ev.bay_ix), int(ev.bay_iy), float(ev.shaft_w_m), float(ev.shaft_l_m),
                    float(ev.pit_depth_m), int(ev.pit_wall_mm), int(ev.pit_slab_mm),
                    int(ev.wall_thick_mm), int(ev.col_size_mm), int(ev.overhead_beam_h_mm),
                    int(ev.start_story_index), int(ev.end_story_index),
                )
                if ev_after != ev_before:
                    st.session_state["p4_sw_sync_rev"] = st.session_state.get("p4_sw_sync_rev", 0) + 1
                    _invalidate_prelim_cache()

                sw_after = (
                    bool(sw.enabled),
                    str(getattr(sw, "stair_type_code", "2_ve_chu_U")),
                    int(sw.bay_ix),
                    int(sw.bay_iy),
                    bool(sw.full_bay),
                    str(sw.span_direction),
                    int(sw.start_story_index),
                    int(sw.end_story_index),
                    int(sw.num_steps),
                    float(sw.tread_mm),
                    int(sw.waist_mm),
                    float(sw.flight_width_m),
                    float(sw.landing_width_m),
                    int(sw.landing_beam_h_mm),
                    int(getattr(sw, "flight1_steps", 12)),
                    int(getattr(sw, "middle_flight_steps", 3)),
                )
                if sw_after != sw_before:
                    st.session_state["p4_sw_sync_rev"] = st.session_state.get("p4_sw_sync_rev", 0) + 1
                    _invalidate_prelim_cache()

                if sw.enabled:
                    sw_rect = info.get_stairwell_rect_in_bay(sel_s_idx, sw.bay_ix, sw.bay_iy)
                    if sw_rect is not None:
                        sw_a = (sw_rect[2] - sw_rect[0]) * (sw_rect[3] - sw_rect[1])
                        st.success(
                            f"🪜 **{STAIR_TYPE_OPTIONS[sw.stair_type_code]}** tại **{story.name}**: "
                            f"**{sw_a:.2f} m²** ({sw_rect[2]-sw_rect[0]:.2f}×{sw_rect[3]-sw_rect[1]:.2f}m), phương **{sw.span_direction}**."
                        )
                    else:
                        st.info(f"ℹ️ **{story.name}** nằm ngoài phạm vi tầng có cầu thang.")

                    st_ld = calc_stairwell_plan_loads(info, sel_s_idx)
                    st.markdown("**🤖 Tải trọng cầu thang truyền lên kết cấu (tự tính theo dạng thang đã chọn):**")
                    lm1, lm2, lm3 = st.columns(3, gap="small")
                    lm1.metric("🤖 Tĩnh tải quy đổi", f"{st_ld['gd_eq_kN_m2']:.2f} kN/m²", f"g_k = {st_ld['gk_eq_kN_m2']:.2f} kN/m²")
                    lm2.metric("🤖 Hoạt tải quy đổi", f"{st_ld['qd_eq_kN_m2']:.2f} kN/m²", f"q_k = {st_ld['qk_eq_kN_m2']:.2f} kN/m²")
                    lm3.metric("🤖 Tổng tải ô thang", f"{st_ld['P_des_kN']:.1f} kN", f"P_tc = {st_ld['P_std_kN']:.1f} kN")
                    st.caption(
                        f"📌 Diện tích chịu tải: vế **{st_ld['A_flight_m2']} m²** + chiếu nghỉ **{st_ld['A_landing_m2']} m²**"
                        + (f" (trừ lỗ rỗng **{st_ld['A_void_m2']} m²**)" if st_ld["A_void_m2"] > 0.1 else "")
                        + f" • {st_ld['transfer_desc']}. *(Thiết kế cốt thép cầu thang thực hiện tập trung tại **Bước 4**).*"
                    )

            # --- SUB 6: SƠ BỘ TOÀN NHÀ (TẤT CẢ CÁC TẦNG) ---
            else:
                from models.substructure_model import (
                    get_or_sync_substructure_config,
                    resolve_substructure_beams,
                    sync_foundation_depth_with_neck,
                )

                _neck_h_ov = sync_foundation_depth_with_neck(info)
                _sub_cfg = get_or_sync_substructure_config(info)
                _resolved_sub = resolve_substructure_beams(_sub_cfg, neck_column_height_m=_neck_h_ov)
                _n_gm = len(_resolved_sub.active_tie_beams)
                _n_dk = len(_resolved_sub.active_plinth_beams)
                all_cat_opts = [
                    f"➖ Tất cả Dầm ({len(beam_els)})",
                    f"🟦 Tất cả Sàn ({len(slab_els)})",
                    f"🏛️ Tất cả Cột ({len(col_els)})",
                    f"⛏️ Tất cả Móng & GM & ĐK ({len(fnd_els)} + {_n_gm + _n_dk})",
                ]
                chosen_all_cat = render_lazy_tab_bar(all_cat_opts, key=f"nhapho_uni_allcat_{ver}")
                if chosen_all_cat == all_cat_opts[0]:
                    any_draft_changed = _render_prelim_category_tab("beam", beam_els, draft, ver, prev_rev, show_batch_assign=False)
                elif chosen_all_cat == all_cat_opts[1]:
                    any_draft_changed = _render_prelim_category_tab("slab", slab_els, draft, ver, prev_rev, show_batch_assign=False)
                elif chosen_all_cat == all_cat_opts[2]:
                    any_draft_changed = _render_prelim_category_tab("col", col_els, draft, ver, prev_rev, show_batch_assign=False)
                else:
                    any_draft_changed = _render_prelim_category_tab(
                        "fnd",
                        fnd_els,
                        draft,
                        ver,
                        prev_rev,
                        foundation_type=info.soil.foundation_type,
                        show_batch_assign=False,
                    )
                    st.markdown("**🔩 Giằng móng (GM) & Đà kiềng (ĐK) đồng bộ từ Tab 5. Phần ngầm**")
                    _sub_rows = []
                    for _tb in _resolved_sub.active_tie_beams:
                        _sub_rows.append(
                            {
                                "Tên": _tb.name,
                                "Loại": "Giằng móng",
                                "Nhịp / Trục": f"{_tb.node_start}–{_tb.node_end} (Trục {_tb.axis_line}, phương {_tb.axis_dir})",
                                "Dài L (m)": round(float(_tb.length_m), 2),
                                "Tiết diện (mm)": f"{int(_tb.b_mm)}×{int(_tb.h_mm)}",
                                "Cao độ Z (m)": f"{float(_resolved_sub.z_tie_m):+.2f}",
                            }
                        )
                    for _pb in _resolved_sub.active_plinth_beams:
                        _sub_rows.append(
                            {
                                "Tên": _pb.name,
                                "Loại": "Đà kiềng",
                                "Nhịp / Trục": f"{_pb.node_start}–{_pb.node_end} (Trục {_pb.axis_line}, phương {_pb.axis_dir})",
                                "Dài L (m)": round(float(_pb.length_m), 2),
                                "Tiết diện (mm)": f"{int(_pb.b_mm)}×{int(_pb.h_mm)}",
                                "Cao độ Z (m)": f"{float(_resolved_sub.z_plinth_m):+.2f}",
                            }
                        )
                    if _sub_rows:
                        st.dataframe(pd.DataFrame(_sub_rows), width="stretch", hide_index=True)
                        _sup_cnt = len(_resolved_sub.suppressed_plinth_beams)
                        _sup_note = (
                            f" • Đã tự khử trùng {_sup_cnt} đoạn ĐK do H_cổ = 0."
                            if _sup_cnt > 0
                            else ""
                        )
                        st.caption(
                            f"🤖 Tổng: **{_n_gm}** đoạn Giằng móng (Z = {_resolved_sub.z_tie_m:+.2f}m) "
                            f"+ **{_n_dk}** đoạn Đà kiềng (Z = {_resolved_sub.z_plinth_m:+.2f}m){_sup_note} "
                            "*(Chỉnh tiết diện GM & ĐK tại Tab **5. Phần ngầm**).*"
                        )
                    else:
                        st.caption("ℹ️ Chưa kích hoạt đoạn Giằng móng hoặc Đà kiềng nào trong Tab 5. Phần ngầm.")

        # Bản đồ xem trước kích thước (draft) trên bản vẽ AutoCAD
        pv_beam_dims: Dict[str, Tuple[int, int]] = {}
        for bm in story.beams:
            el_b = _match_beam_prelim_el(bm, sel_s_idx, story, story_beam_els)
            if el_b is not None and el_b.uid in draft:
                pv_beam_dims[bm.beam_id] = draft[el_b.uid]
        pv_col_dims: Dict[str, Tuple[int, int]] = {}
        for xl in info.grid.x_labels:
            for yl in info.grid.y_labels:
                ax = make_column_axis_id(xl, yl)
                el_c = _match_col_prelim_el(ax, col_sel_idx, story_col_els)
                if el_c is not None and el_c.uid in draft:
                    pv_col_dims[ax] = draft[el_c.uid]
        pv_bay_h: Dict[str, int] = {}
        m_c, r_c = 0, 0
        for ix in range(len(info.grid.x_spans_m)):
            for iy in range(len(info.grid.y_spans_m)):
                kb = f"{ix}-{iy}"
                md = info.get_bay_mode(story, ix, iy)
                if md == "Sân thượng":
                    r_c += 1
                    pt = make_slab_panel_id(md, r_c)
                elif md not in ("Trống", "Cầu thang"):
                    m_c += 1
                    pt = make_slab_panel_id(md, m_c)
                else:
                    pt = md
                el_s = _match_bay_prelim_el(kb, pt, sel_s_idx, story_slab_els)
                if el_s is not None and el_s.uid in draft:
                    pv_bay_h[kb] = draft[el_s.uid][1]
        pv_cant_h: Dict[str, int] = {}
        for side in ("front", "rear"):
            el_ct = _match_cant_prelim_el(side, story_slab_els)
            if el_ct is not None and el_ct.uid in draft:
                pv_cant_h[side] = draft[el_ct.uid][1]

        with plot_col:
            if active_sub_id == "overview_3d":
                from utils.overview_cad_2d import plot_overview_elevation_cad_2d, plot_overview_plan_cad_2d

                render_zone_header("Mô hình 3D Sơ bộ & Bản vẽ 2D chuẩn AutoCAD toàn công trình", "auto")
                ov_view_mode = st.radio(
                    "✍️ Chế độ hiển thị trực quan:",
                    ["🧊 Mô hình 3D sơ bộ", "📐 Mặt bằng 2D (AutoCAD)", "🏗️ Mặt đứng 2D (AutoCAD)"],
                    horizontal=True,
                    key=f"p1_ov_view_mode_{ver}",
                    help="Chuyển đổi nhanh giữa Mô hình 3D sơ bộ (click hiện thông tin trực tiếp trên khung bản vẽ), Mặt bằng 2D chuẩn AutoCAD theo từng tầng và Mặt đứng 2D theo từng trục.",
                )

                if ov_view_mode == "🧊 Mô hình 3D sơ bộ":
                    def _enable_ov_3d() -> None:
                        st.session_state[_ov_3d_flag_key] = True
                        st.session_state[_ov_3d_run_key] = int(st.session_state.get("_render_run_id", 0))

                    def _disable_ov_3d() -> None:
                        st.session_state[_ov_3d_flag_key] = False
                        st.session_state.pop(_ov_3d_run_key, None)

                    if not bool(st.session_state.get(_ov_3d_flag_key, False)):
                        _c3d_l, _c3d_m, _c3d_r = st.columns([0.6, 1.8, 0.6])
                        with _c3d_m:
                            st.button(
                                "🧊 Xác nhận vẽ mô hình 3D",
                                key=f"btn_confirm_render_3d_{ver}",
                                type="primary",
                                width="stretch",
                                on_click=_enable_ov_3d,
                            )
                    else:
                        _bar3d_l, _bar3d_r = st.columns([2.4, 1.0], gap="small")
                        with _bar3d_l:
                            st.caption("✅ Click trực tiếp lên bất kỳ cấu kiện nào để xem thông tin ngay trên khung 3D.")
                        with _bar3d_r:
                            st.button(
                                "🙈 Ẩn mô hình 3D",
                                key=f"btn_hide_render_3d_{ver}",
                                width="stretch",
                                on_click=_disable_ov_3d,
                            )
                        render_building_3d_inline(
                            info,
                            key_prefix=f"p1_inp_{ver}",
                            show_status_mode=False,
                            controls_bottom=True,
                            chart_height=540,
                            iframe_height=670,
                            show_xray=False,
                            floating_info=True,
                        )
                elif ov_view_mode == "📐 Mặt bằng 2D (AutoCAD)":
                    fl_opts = [
                        ("substructure", "⚓ Phần ngầm (Móng — Giằng móng — Đà kiềng)"),
                        ("ground", "🏠 Tầng 1 (±0.000 — Cột, Đà kiềng, Sàn nền)"),
                    ] + [
                        (f"story_{i}", f"📐 Mặt bằng {get_story_slab_level_name(info.stories, i)} (Đợt cột {info.stories[i].name})")
                        for i in range(len(info.stories))
                    ]
                    sel_fl_key = st.selectbox(
                        "✍️ Chọn tầng hiển thị Mặt bằng 2D chuẩn AutoCAD:",
                        [k for k, _ in fl_opts],
                        format_func=lambda k: dict(fl_opts)[k],
                        key=f"p1_ov_2d_plan_fl_{ver}",
                        help="Chọn tầng cần đối chiếu vị trí chính xác của Cột lệch biên, Dầm biên/Dầm giữa, Ô sàn, Ban công, Cầu thang và Móng.",
                    )
                    fig_ov_plan = plot_overview_plan_cad_2d(info, floor_key=sel_fl_key, height=600)
                    st.plotly_chart(
                        fig_ov_plan,
                        width="stretch",
                        key=f"p1_ov_2d_plan_chart_{ver}_{sel_fl_key}",
                        config=_PLOTLY_CFG,
                    )
                else:
                    ec1, ec2 = st.columns(2, gap="small")
                    with ec1:
                        ov_el_dir = st.selectbox(
                            "✍️ Phương mặt đứng:",
                            ["X", "Y"],
                            format_func=lambda d: "Phương X — Mặt tiền (theo trục A, B...)" if d == "X" else "Phương Y — Chiều sâu (theo trục 1, 2...)",
                            key=f"p1_ov_2d_elev_dir_{ver}",
                            help="Chọn phương nhìn mặt đứng 2D chuẩn AutoCAD để kiểm tra vị trí lệch biên cột, chiều cao tầng, dầm, ban công và móng.",
                        )
                    with ec2:
                        ax_opts = list(info.grid.y_labels) if ov_el_dir == "X" else list(info.grid.x_labels)
                        ov_el_ax = st.selectbox(
                            "✍️ Chọn trục hiển thị Mặt đứng:",
                            ax_opts,
                            format_func=lambda a: f"Trục {a}",
                            key=f"p1_ov_2d_elev_ax_{ver}_{ov_el_dir}",
                            help="Chọn trục lưới cụ thể để trích bản vẽ Mặt đứng kết cấu 2D chuẩn AutoCAD.",
                        )
                    fig_ov_elev = plot_overview_elevation_cad_2d(info, cut_direction=ov_el_dir, axis_label=ov_el_ax, height=600)
                    st.plotly_chart(
                        fig_ov_elev,
                        width="stretch",
                        key=f"p1_ov_2d_elev_chart_{ver}_{ov_el_dir}_{ov_el_ax}",
                        config=_PLOTLY_CFG,
                    )
            else:
                _plan_titles = {
                    "col": f"Bản vẽ Định vị Cột — Đợt cột {col_story_lbl} (Chỉ lưới trục & kích thước cột)",
                    "beam": f"Bản vẽ Hệ Dầm — {slab_lvl_lbl} (Chỉ nét dầm, tên & kích thước dầm)",
                    "slab": f"Bản vẽ Ô Sàn — {slab_lvl_lbl} (Chỉ ô sàn, tên & bề dày sàn)",
                    "stair": f"Bản vẽ Định vị Cầu thang — {slab_lvl_lbl} (Khung dầm/sàn nền mờ, chỉ thông số thang)",
                }
                render_zone_header(_plan_titles.get(active_sub_id, "Bản vẽ Mặt bằng 2D tách lớp"), "auto")
                _fig_cache: Dict[str, Any] = st.session_state.setdefault("_p1_layered_fig_cache", {})
                if active_sub_id == "slab" and is_ground_floor_slab:
                    _g_cfg_sig = get_or_sync_ground_slab(info)
                    _f_key = hashlib.md5(
                        json.dumps(
                            {
                                "k": "gslab",
                                "ver": ver,
                                "gx": list(info.grid.x_spans_m),
                                "gy": list(info.grid.y_spans_m),
                                "xl": list(info.grid.x_labels),
                                "yl": list(info.grid.y_labels),
                                "cfg": _g_cfg_sig,
                            },
                            sort_keys=True,
                            default=str,
                        ).encode("utf-8")
                    ).hexdigest()
                    fig_layered = _fig_cache.get(_f_key)
                    if fig_layered is None:
                        fig_layered = plot_ground_slab_plan_2d(info, height=580)
                        if len(_fig_cache) >= 24:
                            _fig_cache.pop(next(iter(_fig_cache)))
                        _fig_cache[_f_key] = fig_layered
                    _plan_chart_key = f"layered_plan_slab_g1_{ver}"
                else:
                    _sw_k = info.stairwell
                    _fig_sig_payload = {
                        "sub": active_sub_id,
                        "ver": ver,
                        "s_idx": col_sel_idx if active_sub_id == "col" else sel_s_idx,
                        "fl": col_story_lbl if active_sub_id == "col" else slab_lvl_lbl,
                        "h_m": round(float(story.height_m), 3),
                        "cg": str(info.materials.concrete_grade),
                        "gx": list(info.grid.x_spans_m),
                        "gy": list(info.grid.y_spans_m),
                        "xl": list(info.grid.x_labels),
                        "yl": list(info.grid.y_labels),
                        "pv_c": sorted(pv_col_dims.items()),
                        "pv_b": sorted(pv_beam_dims.items()),
                        "pv_s": sorted(pv_bay_h.items()),
                        "pv_ct": sorted(pv_cant_h.items()),
                        "col_lay": sorted((ax, r.get("role"), bool(r.get("active", True)), r.get("edge_x"), r.get("edge_y")) for ax, r in (info.column_layout or {}).items()),
                        "draw_flags": (bool(info.column_draw_confirmed), bool(info.beam_draw_confirmed.get(str(sel_s_idx), False)), bool(info.slab_draw_confirmed.get(str(sel_s_idx), False))),
                        "ev_in": (bool(info.elevator.enabled), bool(info.elevator.inside_stair_u3), round(float(info.elevator.shaft_w_m), 2), round(float(info.elevator.shaft_l_m), 2)),
                        "bms": [(b.beam_id, b.label, b.beam_type, getattr(b, "position_role", ""), b.active, b.b_mm, b.h_mm, b.x1_m, b.y1_m, b.x2_m, b.y2_m) for b in story.beams],
                        "modes": sorted((story.bay_modes or {}).items()),
                        "fc": float(story.front_cantilever_m),
                        "rc": float(story.rear_cantilever_m),
                        "sw": (
                            bool(_sw_k.enabled), str(_sw_k.stair_type_code), str(_sw_k.span_direction),
                            int(_sw_k.bay_ix), int(_sw_k.bay_iy), bool(_sw_k.full_bay),
                            float(_sw_k.width_m), float(_sw_k.length_m), str(_sw_k.anchor),
                            int(_sw_k.start_story_index), int(_sw_k.end_story_index),
                            int(_sw_k.num_steps), float(_sw_k.tread_mm), int(_sw_k.waist_mm),
                            float(_sw_k.flight_width_m), float(_sw_k.landing_width_m),
                            int(_sw_k.landing_beam_h_mm),
                            int(getattr(_sw_k, "flight1_steps", 12)),
                            int(getattr(_sw_k, "middle_flight_steps", 3)),
                        ) if active_sub_id == "stair" else None,
                    }
                    _f_key = hashlib.md5(
                        json.dumps(_fig_sig_payload, sort_keys=True, default=str).encode("utf-8")
                    ).hexdigest()
                    from utils.perf_cache import cached_layered_plan_figure

                    fig_layered = _fig_cache.get(_f_key)
                    if fig_layered is None:
                        fig_layered = cached_layered_plan_figure(
                            _f_key,
                            lambda: build_layered_plan_for_subtab(
                                info=info,
                                story_index=sel_s_idx,
                                subtab_id=active_sub_id,
                                floor_label=col_story_lbl if active_sub_id == "col" else slab_lvl_lbl,
                                pv_beam_dims=pv_beam_dims,
                                pv_col_dims=pv_col_dims,
                                pv_bay_h=pv_bay_h,
                                pv_cant_h=pv_cant_h,
                                highlight_stairwell=False,
                                height=580,
                                show_cols=(bool(info.column_draw_confirmed) if active_sub_id == "col" else True),
                                show_beams=(bool(info.beam_draw_confirmed.get(str(sel_s_idx), False)) if active_sub_id == "beam" else True),
                                show_slabs=(bool(info.slab_draw_confirmed.get(str(sel_s_idx), False)) if active_sub_id == "slab" else True),
                            ),
                        )
                        if len(_fig_cache) >= 24:
                            _fig_cache.pop(next(iter(_fig_cache)))
                        _fig_cache[_f_key] = fig_layered
                    _plan_chart_key = f"layered_plan_{active_sub_id}_{ver}_{col_sel_idx if active_sub_id == 'col' else sel_s_idx}"
                st.plotly_chart(
                    fig_layered,
                    width="stretch",
                    key=_plan_chart_key,
                    config=_PLOTLY_CFG,
                )
                if active_sub_id == "beam":
                    tot_beam_len = sum(b.length_m for b in story.beams if b.active)
                    n_sec = sum(1 for b in story.beams if b.active and b.is_secondary)
                    st.info(
                        f"🤖 **Hệ Dầm {slab_lvl_lbl}:** Tổng chiều dài dầm = **{tot_beam_len:.1f} m** "
                        f"({len([b for b in story.beams if b.active])} đoạn dầm, gồm {n_sec} dầm phụ). "
                        "*(Giằng móng & Đà kiềng tầng 1 được thiết lập riêng tại tab **Phần ngầm**).*"
                    )
                elif active_sub_id == "slab":
                    if is_ground_floor_slab:
                        _gs = calc_ground_slab_stats(info)
                        st.info(
                            f"🤖 **Sàn Tầng 1 (Cốt ±0.000):** Diện tích sàn = **{_gs['area_m2']} m²** "
                            f"({_gs['active_bays']} ô sàn) • Khối lượng BT ước tính = **{_gs['concrete_m3']} m³**."
                        )
                    else:
                        st.info(f"🤖 **{slab_lvl_lbl}:** Diện tích sàn thực = **{info.get_story_area_m2(story)} m²**.")
                elif active_sub_id == "col":
                    _n_act_c = len(info.get_active_column_axes())
                    st.info(f"🤖 **Đợt cột {col_story_lbl}:** Chiều cao tầng H = **{story.height_m} m** • Số cột đang vẽ = **{_n_act_c} / {len(info.grid.x_labels) * len(info.grid.y_labels)} trục**.")

    if any_draft_changed:
        st.rerun()

    # 4b & 5. THANH XÁC NHẬN ĐỒNG BỘ TỪNG SUB-TAB (1 -> 5) HOẶC NÚT ÁP DỤNG TOÀN BỘ CẤU KIỆN TẠI SƠ BỘ TOÀN NHÀ (6)
    _cur_sub_payload = build_subtab_payload(active_sub_id, info, draft, all_detailed, k_ecc)
    _cur_sub_nid = f"step1_{active_sub_id}"
    _prev_dirty_sub = bool(_wf_sub["dirty_flags"].get(_cur_sub_nid, False))
    evaluate_node_status(_cur_sub_nid, _cur_sub_payload)
    _now_dirty_sub = bool(_wf_sub["dirty_flags"].get(_cur_sub_nid, False))
    if _now_dirty_sub != _prev_dirty_sub:
        try:
            st.rerun(scope="app")
        except TypeError:
            st.rerun()

    if active_sub_id != "overview_3d":
        _sub_confirm_meta = {
            "col": ("Xác nhận thông số Cột", "Tiếp tục: 2. Dầm", "◀ Quay lại: Thông tin dự án"),
            "beam": ("Xác nhận thông số Dầm", "Tiếp tục: 3. Sàn", "◀ Quay lại: 1. Cột"),
            "slab": ("Xác nhận thông số Sàn", "Tiếp tục: 4. Cầu thang", "◀ Quay lại: 2. Dầm"),
            "stair": ("Xác nhận thông số Cầu thang", "Tiếp tục: 5. Phần ngầm", "◀ Quay lại: 3. Sàn"),
            "substructure": ("Xác nhận thông số Phần ngầm", "Tiếp tục: 6. Sơ bộ toàn nhà", "◀ Quay lại: 4. Cầu thang"),
        }
        _c_lbl, _n_lbl, _p_lbl = _sub_confirm_meta[active_sub_id]

        def _on_subtab_confirmed() -> None:
            # Đảm bảo trạng thái vẽ của tab hiện tại được xác nhận đồng bộ
            if active_sub_id == "col":
                info.column_draw_confirmed = True
            elif active_sub_id == "beam":
                info.beam_draw_confirmed[str(sel_s_idx)] = True
            elif active_sub_id == "slab":
                info.slab_draw_confirmed[str(sel_s_idx)] = True
            info.ensure_story_layouts(force_reset=False)
            _invalidate_prelim_cache()
            st.session_state.layout_rev = int(st.session_state.get("layout_rev", 0)) + 1

        def _on_subtab_invalidated(_inv_list: list) -> None:
            # Nếu tab con thay đổi sau khi đã áp dụng toàn nhà -> buộc áp dụng lại ở Sơ bộ toàn nhà
            st.session_state.prelim_applied_snapshot = None

        render_confirm_and_nav_bar(
            node_id=f"step1_{active_sub_id}",
            current_payload=_cur_sub_payload,
            confirm_label=_c_lbl,
            next_label=_n_lbl,
            prev_label=_p_lbl,
            on_confirm=_on_subtab_confirmed,
            on_invalidate_downstream=_on_subtab_invalidated,
        )
        return

    # --- CHỈ Ở TAB 6 (SƠ BỘ TOÀN NHÀ): ĐỐI CHIẾU TCVN & NÚT ÁP DỤNG TOÀN BỘ CẤU KIỆN (MỞ KHÓA BƯỚC 2) ---
    with edit_col:
        st.divider()
        warn_ids: List[str] = []
        for el in all_detailed:
            ch_b, ch_h = draft[el.uid]
            if el.category == "Sàn & Ban công":
                st_str = evaluate_size_status(0, ch_h, 0, el.rec_h_mm, mode="slab")
            elif el.category == "Móng":
                f_mode = "pile" if info.soil.foundation_type == "Móng cọc ép" else "spread"
                st_str = evaluate_size_status(ch_b, ch_h, el.rec_b_mm, el.rec_h_mm, mode=f_mode)
            else:
                st_str = evaluate_size_status(ch_b, ch_h, el.rec_b_mm, el.rec_h_mm, mode="section")
            if st_str.startswith("⚠️"):
                warn_ids.append(el.element_id)

        if warn_ids:
            preview_warns = ", ".join(warn_ids[:10])
            suffix = f" và {len(warn_ids) - 10} cấu kiện khác" if len(warn_ids) > 10 else ""
            st.warning(
                f"⚠️ Có **{len(warn_ids)} / {len(all_detailed)}** cấu kiện đang chọn **nhỏ hơn đề xuất sơ bộ TCVN**: "
                f"{preview_warns}{suffix}. Cần kiểm tra kỹ độ võng và hàm lượng thép ở Bước 4."
            )
        else:
            st.success(f"✅ Toàn bộ **{len(all_detailed)} / {len(all_detailed)}** cấu kiện đang chọn đều đạt hoặc lớn hơn kích thước sơ bộ đề xuất theo TCVN.")

        applied_snapshot = st.session_state.get("prelim_applied_snapshot")
        is_synced, n_pending = compute_prelim_sync_state(all_detailed, draft, applied_snapshot)
        ov_status = evaluate_node_status("step1_overview_3d", _cur_sub_payload)
        is_fully_applied = bool(is_synced and ov_status == "confirmed")

        if ov_status == "dirty":
            st.markdown(
                '<div class="ng-dirty-banner">'
                '⚠️ <b>Cấu kiện toàn nhà vừa có thay đổi!</b> Vui lòng nhấn lại nút '
                '<b>"Nhấn để áp dụng toàn bộ cấu kiện"</b> bên dưới để đồng bộ lại toàn bộ dự án trước khi sang Bước 2.'
                '</div>',
                unsafe_allow_html=True,
            )

        render_apply_sync_banner(
            is_synced=is_fully_applied,
            total_count=len(all_detailed),
            n_pending=n_pending,
            has_ever_applied=applied_snapshot is not None,
        )

        flash_msg = st.session_state.pop("prelim_flash_msg", None)
        if flash_msg:
            st.success(flash_msg)

        def request_scroll_to_top() -> None:
            try:
                from ui.components.sidebar import request_scroll_to_top as _rst
                _rst()
            except Exception:
                st.session_state["_need_scroll_top"] = True
                st.session_state["_scroll_top_nonce"] = int(st.session_state.get("_scroll_top_nonce", 0)) + 1
        from ui.components.sidebar import STEPS

        def _cb_ov_back_sub() -> None:
            get_workflow_state()["active_p1_subtab"] = "substructure"
            request_scroll_to_top()

        def _go_to_step2_and_scroll() -> None:
            from ui.workflow_ui import apply_workflow_navigation
            apply_workflow_navigation("step2")
            try:
                st.rerun(scope="app")
            except TypeError:
                st.rerun()

        _ov_c1, _ov_c2, _ov_c3 = st.columns([1.0, 1.35, 1.0], gap="small")
        with _ov_c1:
            st.button(
                "◀ Quay lại: 5. Phần ngầm",
                key=f"ov_back_sub_{ver}",
                width="stretch",
                on_click=_cb_ov_back_sub,
            )
        with _ov_c2:
            st.markdown(
                f'<span class="{"ng-btn-green" if is_fully_applied else "ng-btn-red"}" style="display:none"></span>',
                unsafe_allow_html=True,
            )
            apply_btn_label = (
                f"✓ Đã áp dụng {len(all_detailed)} cấu kiện"
                if is_fully_applied
                else f"● Áp dụng toàn bộ {len(all_detailed)} cấu kiện"
            )
            if st.button(apply_btn_label, width="stretch", key=f"nhapho_prelim_apply_v2_{ver}"):
                if is_fully_applied:
                    st.session_state.prelim_flash_msg = "✅ Toàn bộ cấu kiện đã được áp dụng và đang đồng bộ (chưa có thay đổi mới)."
                    st.rerun()
                from models.substructure_model import get_or_sync_substructure_config, save_substructure_config

                updated_cfg = apply_detailed_preliminary_to_project(info, draft, prelim_report)
                save_substructure_config(info, get_or_sync_substructure_config(info))
                _invalidate_prelim_cache()
                invalidate_all_design_runs_for_recalc(st.session_state, clear_p1_widgets=False)
                st.session_state.preliminary_report = prelim_report
                st.session_state.prelim_custom_applied = True
                st.session_state.prelim_applied_snapshot = {
                    el.uid: (int(draft[el.uid][0]), int(draft[el.uid][1])) for el in all_detailed
                }
                st.session_state.layout_rev = st.session_state.get("layout_rev", 0) + 1

                # Xác nhận hoàn tất Bước 1 -> mở khóa & chuyển xanh nút 'Tiếp tục: 2. Tải trọng'
                _post_payload = build_subtab_payload("overview_3d", info, draft, all_detailed, k_ecc)
                commit_node("step1_overview_3d", _post_payload, invalidate_downstream=True)

                st.session_state.prelim_flash_msg = (
                    f"✅ Đã áp dụng đồng bộ **{len(all_detailed)} cấu kiện** "
                    f"(Sàn {updated_cfg.slab_h_mm}mm | DC {updated_cfg.main_beam_b_mm}×{updated_cfg.main_beam_h_mm} | "
                    f"DD {updated_cfg.sec_beam_b_mm}×{updated_cfg.sec_beam_h_mm} | Cột T1 {updated_cfg.col_b_mm}×{updated_cfg.col_h_mm}). "
                    "Nút **Tiếp tục: 2. Tải trọng** đã mở khóa và chuyển xanh!"
                )
                try:
                    st.rerun(scope="app")
                except TypeError:
                    st.rerun()
        with _ov_c3:
            st.markdown(
                f'<span class="{"ng-btn-green" if is_fully_applied else "ng-btn-red-locked"}" style="display:none"></span>',
                unsafe_allow_html=True,
            )
            if st.button(
                "Tiếp tục: 2. Tải trọng ▶" if is_fully_applied else "🔒 Tiếp tục: 2. Tải trọng",
                key=f"ov_next_step2_{ver}",
                disabled=not is_fully_applied,
                width="stretch",
                help=(
                    "Chuyển sang Bước 2: Tải trọng và cuộn lên đầu trang"
                    if is_fully_applied
                    else "Hãy nhấn nút Áp dụng toàn bộ cấu kiện (chuyển xanh) trước khi sang Bước 2."
                ),
            ):
                _go_to_step2_and_scroll()

    exp1, exp2 = st.columns(2, gap="small")
    with exp1:
        with st.expander("🗺️ Xem song song Mặt bằng CAD tất cả các tầng", expanded=False):
            if st.toggle("👁️ Tải song song tất cả các tầng", value=False, key=f"tgl_all_plans_{ver}", help="Bật để dựng sẵn mặt bằng CAD của tất cả các tầng cùng lúc; tắt để chỉ dựng tầng đang chọn giúp thao tác nhanh mượt hơn."):
                for row_start in range(0, len(info.stories), 2):
                    gcols = st.columns(2)
                    for off in range(2):
                        idx_s = row_start + off
                        if idx_s < len(info.stories):
                            with gcols[off]:
                                st.plotly_chart(
                                    plot_story_framing_plan(
                                        info,
                                        story_index=idx_s,
                                        show_walls=False,
                                        show_beam_labels=show_beam_lbl,
                                        height=400,
                                        dark_bg=plan_dark_bg,
                                    ),
                                    width="stretch",
                                    key=f"framing_all_{ver}_{idx_s}",
                                    config=_PLOTLY_CFG,
                                )
    with exp2:
        with st.expander("📝 Thuyết minh Chọn Sơ bộ Tiết diện & Giải thích ký hiệu", expanded=False):
            for idx, it in enumerate(prelim_report.items, start=1):
                st.markdown(f"**{idx}. {it.element_name}** *({it.standard_ref})*")
                st.write(it.calc_memo)
            st.divider()
            st.markdown(build_preliminary_glossary_memo())

    from ui.components.sidebar import render_scroll_to_top_if_needed as _flush_scroll_top
    _flush_scroll_top(with_anchor=False)
