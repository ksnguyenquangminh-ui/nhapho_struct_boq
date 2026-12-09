"""Fragment không gian nhập liệu hợp nhất Bước 1 (Thông số, Vật liệu, Lưới trục, Dầm–Sàn, Móng)."""

from typing import Any, Dict, List, Tuple

import pandas as pd
import streamlit as st
from ui.components.step4_failure_advisor import invalidate_all_design_runs_for_recalc

from models.project_model import (
    get_story_slab_level_name,
    ProjectInfo,
    make_column_axis_id,
    make_slab_panel_id,
)
from ui.ui_helpers import (
    compute_prelim_sync_state,
    evaluate_size_status,
    render_apply_sync_banner,
    render_lazy_tab_bar,
)
from utils.calc_notes import build_preliminary_glossary_memo
from utils.plotting import plot_story_framing_plan

_fragment = getattr(st, "fragment", lambda fn: fn)
_PLOTLY_CFG = {"scrollZoom": True, "doubleClick": "reset", "displayModeBar": "hover", "displaylogo": False}

from ui.components.p1_geotech_foundation import _render_foundation_workspace
from ui.components.p1_guides_materials import _render_materials_section
from ui.components.p1_prelim_helpers import (
    _el_matches_story,
    _get_cached_prelim_report,
    _invalidate_prelim_cache,
    _match_bay_prelim_el,
    _match_beam_prelim_el,
    _match_cant_prelim_el,
    _match_col_prelim_el,
)


from ui.components.p1_workspace_panels import render_p1_right_preview_column, render_p1_story_toolbar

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
            "wall": "wall",
            "tuong": "wall",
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
        "wall": "🧱 Tường",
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

    _tb_res = render_p1_story_toolbar({"_bm_lbl_p1": _bm_lbl_p1, "_fmt_slab_floor_name": _fmt_slab_floor_name, "_has_bm_p1": _has_bm_p1, "_per_tab_story_key": _per_tab_story_key, "_valid_opts": _valid_opts, "active_sub_id": active_sub_id, "col_sel_idx": col_sel_idx, "col_story_lbl": col_story_lbl, "get_or_sync_ground_slab": get_or_sync_ground_slab, "info": info, "is_basement_col": is_basement_col, "is_ground_floor_slab": is_ground_floor_slab, "k_ecc": k_ecc, "lrev": lrev, "sel_s_idx": sel_s_idx, "slab_lvl_lbl": slab_lvl_lbl, "story": story, "story_names": story_names, "ver": ver})
    sel_s_idx = _tb_res["sel_s_idx"]
    col_sel_idx = _tb_res["col_sel_idx"]
    story = _tb_res["story"]
    col_story_lbl = _tb_res["col_story_lbl"]
    slab_lvl_lbl = _tb_res["slab_lvl_lbl"]
    k_ecc = _tb_res["k_ecc"]
    is_ground_floor_slab = _tb_res["is_ground_floor_slab"]
    is_basement_col = _tb_res["is_basement_col"]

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

    # --- CHẾ ĐỘ TOÀN CHIỀU RỘNG: TAB TƯỜNG (BỐ TRÍ TƯỜNG BAO & NGĂN PHÒNG) ---
    if active_sub == "wall":
        from ui.components.p1_wall_editor import render_p1_wall_workspace

        render_p1_wall_workspace(info, ver)

    # --- CHẾ ĐỘ TOÀN CHIỀU RỘNG: TAB PHẦN NGẦM (MÓNG — GIẰNG MÓNG THEO CẶP — ĐÀ KIỀNG CAD TCVN) ---
    elif active_sub == "substructure":
        any_draft_changed = _render_foundation_workspace(info, ver, fnd_els, draft, prev_rev)

    # --- CHẾ ĐỘ TOÀN CHIỀU RỘNG (TRÊN–DƯỚI): TAB CỘT (BẢNG GỘP + CAD TƯƠNG TÁC + BẢNG CHỐT) ---
    elif active_sub == "col":
        from ui.components.p1_col_draw_panel import render_p1_column_subtab
        from ui.components.p1_prelim_guides import render_subtab_header_with_guide

        render_subtab_header_with_guide(
            title=f"Thiết lập, Vẽ CAD Tương tác & Chốt Tiết diện Cột — Đợt cột {col_story_lbl}",
            guide_kind="col",
            ver=ver,
        )
        _col_ctx_p1 = {
            "active_sub": active_sub,
            "col_sel_idx": col_sel_idx,
            "col_story_lbl": col_story_lbl,
            "draft": draft,
            "info": info,
            "lrev": lrev,
            "plan_dark_bg": plan_dark_bg,
            "prev_rev": prev_rev,
            "sel_s_idx": sel_s_idx,
            "story": story,
            "story_col_els": story_col_els,
            "sug": sug,
            "ver": ver,
        }
        any_draft_changed = render_p1_column_subtab(_col_ctx_p1) or any_draft_changed

    # --- CHẾ ĐỘ TOÀN CHIỀU RỘNG (TRÊN–DƯỚI): TAB DẦM (BẢNG GỘP + CAD TƯƠNG TÁC + BẢNG CHỐT) ---
    elif active_sub == "beam":
        from ui.components.p1_beam_draw_panel import render_p1_beam_subtab
        from ui.components.p1_prelim_guides import render_subtab_header_with_guide

        render_subtab_header_with_guide(
            title=f"Thiết lập, Vẽ CAD Tương tác & Chốt Tiết diện Dầm — {slab_lvl_lbl}",
            guide_kind="beam",
            ver=ver,
        )
        _beam_ctx_p1 = {
            "active_sub": active_sub,
            "draft": draft,
            "info": info,
            "lrev": lrev,
            "plan_dark_bg": plan_dark_bg,
            "prev_rev": prev_rev,
            "sel_s_idx": sel_s_idx,
            "slab_lvl_lbl": slab_lvl_lbl,
            "story": story,
            "story_beam_els": story_beam_els,
            "sug": sug,
            "ver": ver,
        }
        any_draft_changed = render_p1_beam_subtab(_beam_ctx_p1) or any_draft_changed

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

            # --- SUB 1..4: DẦM / SÀN / CỘT / CẦU THANG (đã tách gọn sang p1_body_subtabs.py) ---
            if active_sub in (sub_opts[0], sub_opts[1], sub_opts[2], sub_opts[3]):
                from ui.components.p1_body_subtabs import _render_p1_body_subtabs
                _sub_ctx_p1 = {
                    "active_sub": active_sub,
                    "bay_choices": bay_choices,
                    "col_sel_idx": col_sel_idx,
                    "col_story_lbl": col_story_lbl,
                    "draft": draft,
                    "info": info,
                    "is_ground_floor_slab": is_ground_floor_slab,
                    "lrev": lrev,
                    "lx": lx,
                    "ly": ly,
                    "prev_rev": prev_rev,
                    "render_ground_slab_editor": render_ground_slab_editor,
                    "sel_s_idx": sel_s_idx,
                    "slab_lvl_lbl": slab_lvl_lbl,
                    "story": story,
                    "story_beam_els": story_beam_els,
                    "story_col_els": story_col_els,
                    "slab_els": slab_els, "story_slab_els": story_slab_els,
                    "sub_opts": sub_opts,
                    "sug": sug,
                    "ver": ver,
                }
                any_draft_changed = _render_p1_body_subtabs(_sub_ctx_p1) or any_draft_changed

            # --- SUB 6: SƠ BỘ TOÀN NHÀ (CHỈ TỔNG HỢP CẤU KIỆN ĐÃ VẼ — CHỈ ĐỌC + NÚT QUAY VỀ ĐÚNG TAB ĐỂ SỬA) ---
            else:
                from ui.components.p1_overview_helpers import (
                    build_overview_beam_rows,
                    build_overview_column_rows,
                    build_overview_foundation_rows,
                    build_overview_slab_rows,
                    build_overview_stair_rows,
                    build_overview_substructure_beam_rows,
                    filter_drawn_prelim_elements,
                    get_drawn_summary_status,
                )

                _ov_drawn = filter_drawn_prelim_elements(info, all_detailed)
                _ov_stat = get_drawn_summary_status(info)
                _ov_col_rows = build_overview_column_rows(info, _ov_drawn["col"], draft)
                _ov_beam_rows = build_overview_beam_rows(info, _ov_drawn["beam"], draft)
                _ov_slab_rows = build_overview_slab_rows(info, _ov_drawn["slab"], draft)
                _ov_stair_rows = build_overview_stair_rows(info)
                _ov_fnd_rows = build_overview_foundation_rows(info)
                _ov_sub_rows, _ov_sub_meta = build_overview_substructure_beam_rows(info)

                def _cb_jump_to_edit_tab(_tgt_tab: str) -> None:
                    _w = get_workflow_state()
                    if is_p1_subtab_unlocked(_tgt_tab):
                        _w["active_p1_subtab"] = _tgt_tab
                        try:
                            from ui.components.sidebar import request_scroll_to_top as _rst
                            _rst()
                        except Exception:
                            st.session_state["_need_scroll_top"] = True

                if _ov_stat["missing_labels"]:
                    st.warning(
                        "📌 **Tab Sơ bộ toàn nhà chỉ tổng hợp các cấu kiện đã vẽ từ 5 tab trước** (không tự sinh cấu kiện):\n- "
                        + "\n- ".join(_ov_stat["missing_labels"])
                    )
                else:
                    st.success(
                        "✅ Đã tổng hợp đầy đủ cấu kiện đã vẽ từ cả 5 tab (Cột, Dầm, Sàn, Cầu thang & Phần ngầm). "
                        "Để sửa kích thước, nhấn nút **✏️ Thay đổi kích thước** ở bảng tương ứng."
                    )

                all_cat_opts = [
                    f"🏛️ Cột ({len(_ov_col_rows)})",
                    f"➖ Dầm ({len(_ov_beam_rows)})",
                    f"🟦 Sàn ({len(_ov_slab_rows)})",
                    f"🪜 Cầu thang ({len(_ov_stair_rows)})",
                    f"⛏️ Phần ngầm ({len(_ov_fnd_rows)} + {len(_ov_sub_rows)})",
                ]
                chosen_all_cat = render_lazy_tab_bar(all_cat_opts, key=f"nhapho_uni_allcat_{ver}")

                def _render_ov_table_header(title_txt: str, btn_lbl: str, target_tab: str, btn_key: str) -> None:
                    hc1, hc2 = st.columns([2.1, 1.15], gap="small")
                    with hc1:
                        st.markdown(f"**{title_txt}**")
                    with hc2:
                        st.button(
                            btn_lbl,
                            key=btn_key,
                            width="stretch",
                            on_click=_cb_jump_to_edit_tab,
                            args=(target_tab,),
                            help=f"Chuyển thẳng về Tab {target_tab.upper()} để chỉnh sửa bố trí hoặc kích thước cấu kiện.",
                        )

                if chosen_all_cat == all_cat_opts[0]:
                    _render_ov_table_header(
                        f"🏛️ Bảng tổng hợp Cột đã vẽ ({len(_ov_col_rows)} cột • {len(_ov_stat['col_drawn'])}/{_ov_stat['col_total']} đợt)",
                        "✏️ Thay đổi kích thước Cột",
                        "col",
                        f"ov_edit_col_{ver}",
                    )
                    if _ov_col_rows:
                        st.dataframe(pd.DataFrame(_ov_col_rows), width="stretch", hide_index=True)
                    else:
                        st.info("ℹ️ Chưa có cột nào được vẽ ở **Tab 1. Cột**. Nhấn **✏️ Thay đổi kích thước Cột** để quay về vẽ cột.")
                elif chosen_all_cat == all_cat_opts[1]:
                    _render_ov_table_header(
                        f"➖ Bảng tổng hợp Dầm đã vẽ ({len(_ov_beam_rows)} đoạn • {len(_ov_stat['beam_drawn'])}/{_ov_stat['beam_total']} tầng)",
                        "✏️ Thay đổi kích thước Dầm",
                        "beam",
                        f"ov_edit_beam_{ver}",
                    )
                    if _ov_beam_rows:
                        st.dataframe(pd.DataFrame(_ov_beam_rows), width="stretch", hide_index=True)
                    else:
                        st.info("ℹ️ Chưa có dầm nào được vẽ ở **Tab 2. Dầm**. Nhấn **✏️ Thay đổi kích thước Dầm** để quay về vẽ dầm.")
                elif chosen_all_cat == all_cat_opts[2]:
                    _render_ov_table_header(
                        f"🟦 Bảng tổng hợp Sàn & Ban công đã vẽ ({len(_ov_slab_rows)} ô • {len(_ov_stat['slab_drawn'])}/{_ov_stat['slab_total']} tầng)",
                        "✏️ Thay đổi kích thước Sàn",
                        "slab",
                        f"ov_edit_slab_{ver}",
                    )
                    if _ov_slab_rows:
                        st.dataframe(pd.DataFrame(_ov_slab_rows), width="stretch", hide_index=True)
                    else:
                        st.info("ℹ️ Chưa có ô sàn nào được vẽ ở **Tab 3. Sàn**. Nhấn **✏️ Thay đổi kích thước Sàn** để quay về vẽ sàn.")
                elif chosen_all_cat == all_cat_opts[3]:
                    _render_ov_table_header(
                        f"🪜 Bảng tổng hợp Cầu thang & Thang máy ({len(_ov_stair_rows)} hạng mục)",
                        "✏️ Thay đổi kích thước Cầu thang",
                        "stair",
                        f"ov_edit_stair_{ver}",
                    )
                    if _ov_stair_rows:
                        st.dataframe(pd.DataFrame(_ov_stair_rows), width="stretch", hide_index=True)
                    else:
                        st.info("ℹ️ Hiện chưa bật Cầu thang bộ hoặc Thang máy ở **Tab 4. Cầu thang**.")
                else:
                    _render_ov_table_header(
                        f"⛏️ Bảng tổng hợp Móng ({info.soil.foundation_type} • {len(_ov_fnd_rows)} móng)",
                        "✏️ Thay đổi kích thước Phần ngầm",
                        "substructure",
                        f"ov_edit_sub_{ver}",
                    )
                    if _ov_fnd_rows:
                        st.dataframe(pd.DataFrame(_ov_fnd_rows), width="stretch", hide_index=True)
                        st.caption("🤖 Tự động đồng bộ trực tiếp sau mỗi lần nhấn **Đề xuất sơ bộ theo số tầng** hoặc **Xác nhận thay đổi móng** ở Tab 5.")
                    else:
                        st.info(
                            "ℹ️ Chưa có cấu kiện Móng nào được đề xuất. Nhấn **✏️ Thay đổi kích thước Phần ngầm** "
                            "và bấm nút **● Đề xuất sơ bộ theo số tầng** ở Tab 5."
                        )

                    st.markdown("**🔩 Giằng móng (GM) & Đà kiềng (ĐK) đồng bộ từ Tab 5. Phần ngầm**")
                    if _ov_sub_rows:
                        st.dataframe(pd.DataFrame(_ov_sub_rows), width="stretch", hide_index=True)
                        _sup_cnt = int(_ov_sub_meta["suppressed"])
                        _sup_note = f" • Đã tự khử trùng {_sup_cnt} đoạn ĐK do H_cổ = 0." if _sup_cnt > 0 else ""
                        st.caption(
                            f"🤖 Tổng: **{_ov_sub_meta['n_gm']}** đoạn Giằng móng (Z = {_ov_sub_meta['z_tie_m']:+.2f}m) "
                            f"+ **{_ov_sub_meta['n_dk']}** đoạn Đà kiềng (Z = {_ov_sub_meta['z_plinth_m']:+.2f}m){_sup_note}"
                        )
                    else:
                        st.caption("ℹ️ Chưa đề xuất / kích hoạt Giằng móng hoặc Đà kiềng trong Tab 5. Phần ngầm.")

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
        for side in ("front", "rear", "left", "right"):
            el_ct = _match_cant_prelim_el(side, story_slab_els)
            if el_ct is not None and el_ct.uid in draft:
                pv_cant_h[side] = draft[el_ct.uid][1]

        render_p1_right_preview_column({"_ov_3d_flag_key": _ov_3d_flag_key, "_ov_3d_run_key": _ov_3d_run_key, "active_sub_id": active_sub_id, "ax": ax, "build_layered_plan_for_subtab": build_layered_plan_for_subtab, "calc_ground_slab_stats": calc_ground_slab_stats, "col_sel_idx": col_sel_idx, "col_story_lbl": col_story_lbl, "get_or_sync_ground_slab": get_or_sync_ground_slab, "info": info, "is_ground_floor_slab": is_ground_floor_slab, "plan_dark_bg": plan_dark_bg, "plot_col": plot_col, "plot_ground_slab_plan_2d": plot_ground_slab_plan_2d, "pv_bay_h": pv_bay_h, "pv_beam_dims": pv_beam_dims, "pv_cant_h": pv_cant_h, "pv_col_dims": pv_col_dims, "sel_s_idx": sel_s_idx, "slab_lvl_lbl": slab_lvl_lbl, "story": story, "ver": ver})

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
            "slab": ("Xác nhận thông số Sàn & Công năng", "Tiếp tục: 4. Tường", "◀ Quay lại: 2. Dầm"),
            "wall": ("Xác nhận bố trí Tường", "Tiếp tục: 5. Cầu thang", "◀ Quay lại: 3. Sàn"),
            "stair": ("Xác nhận thông số Cầu thang", "Tiếp tục: 6. Phần ngầm", "◀ Quay lại: 4. Tường"),
            "substructure": ("Xác nhận thông số Phần ngầm", "Tiếp tục: 7. Sơ bộ toàn nhà", "◀ Quay lại: 5. Cầu thang"),
        }
        _c_lbl, _n_lbl, _p_lbl = _sub_confirm_meta[active_sub_id]

        def _on_subtab_confirmed() -> None:
            # Không tự động ép draw_confirmed=True nếu người dùng chưa bấm vẽ cấu kiện trong tab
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

    # --- CHỈ Ở TAB 6 (SƠ BỘ TOÀN NHÀ): ĐỐI CHIẾU TCVN & NÚT ÁP DỤNG TOÀN BỘ CẤU KIỆN TRONG BẢNG SƠ BỘ TOÀN NHÀ ---
    with edit_col:
        from ui.components.p1_overview_helpers import (
            apply_overview_drawn_elements_to_project,
            evaluate_overview_apply_readiness,
        )

        st.divider()
        _ov_ready = evaluate_overview_apply_readiness(info, all_detailed, draft)
        ov_apply_els = _ov_ready["drawn_els"]
        ov_can_apply = bool(_ov_ready["can_apply"])
        ov_blocking = list(_ov_ready["blocking_reasons"])
        ov_total_cnt = int(_ov_ready["total_overview_count"])
        ov_breakdown_txt = (
            f"{len(_ov_ready['col_rows'])} Cột, {len(_ov_ready['beam_rows'])} Dầm, "
            f"{len(_ov_ready['slab_rows'])} Sàn/BC, {len(_ov_ready['stair_rows'])} Thang, "
            f"{len(_ov_ready['fnd_rows'])} Móng, {len(_ov_ready['sub_rows'])} GM/ĐK"
        )

        warn_ids: List[str] = []
        for el in ov_apply_els:
            ch_b, ch_h = draft.get(el.uid, (int(el.cur_b_mm), int(el.cur_h_mm)))
            if el.category == "Sàn & Ban công":
                st_str = evaluate_size_status(0, ch_h, 0, el.rec_h_mm, mode="slab")
            elif el.category == "Móng":
                f_mode = "pile" if info.soil.foundation_type == "Móng cọc ép" else "spread"
                st_str = evaluate_size_status(ch_b, ch_h, el.rec_b_mm, el.rec_h_mm, mode=f_mode)
            else:
                st_str = evaluate_size_status(ch_b, ch_h, el.rec_b_mm, el.rec_h_mm, mode="section")
            if st_str.startswith("⚠️"):
                warn_ids.append(el.element_id)

        if ov_can_apply:
            from core.geometry.topology_validator import validate_project_topology

            _proj_topo = validate_project_topology(info)
            if _proj_topo.has_errors:
                st.error(
                    f"🚨 **Phát hiện {len(_proj_topo.errors)} lỗi liên kết kết cấu (dầm/sàn/cột lơ lửng hoặc công-xôn vượt giới hạn):**\n"
                    + "\n".join(f"- {e}" for e in _proj_topo.errors[:6])
                )
            elif _proj_topo.warnings:
                st.info(
                    f"ℹ️ **Ghi nhận {len(_proj_topo.warnings)} lưu ý cấu tạo công-xôn / vượt nhịp:**\n"
                    + "\n".join(f"- {w}" for w in _proj_topo.warnings[:4])
                )

        if not ov_can_apply:
            st.error(
                "🚫 **Chưa thể Áp dụng toàn bộ cấu kiện sang Bước 2** vì Bảng sơ bộ toàn nhà đang thiếu nhóm cấu kiện chịu lực bắt buộc:\n- "
                + "\n- ".join(ov_blocking)
                + f"\n\n*(Hiện có **{ov_total_cnt}** mục trong Bảng sơ bộ toàn nhà: {ov_breakdown_txt}. "
                "Vui lòng quay lại các tab trên nhấn **✅ Xác nhận vẽ** trước khi áp dụng.)*"
            )
        elif warn_ids:
            preview_warns = ", ".join(warn_ids[:10])
            suffix = f" và {len(warn_ids) - 10} cấu kiện khác" if len(warn_ids) > 10 else ""
            st.warning(
                f"⚠️ Có **{len(warn_ids)} / {len(ov_apply_els)}** cấu kiện trong Bảng sơ bộ toàn nhà đang chọn **nhỏ hơn đề xuất sơ bộ TCVN**: "
                f"{preview_warns}{suffix}. Cần kiểm tra kỹ độ võng và hàm lượng thép ở Bước 4."
            )
        else:
            st.success(
                f"✅ Toàn bộ **{len(ov_apply_els)} / {len(ov_apply_els)}** cấu kiện chính trong Bảng sơ bộ toàn nhà "
                f"(tổng **{ov_total_cnt}** mục: {ov_breakdown_txt}) đều đạt hoặc lớn hơn kích thước sơ bộ đề xuất theo TCVN."
            )

        applied_snapshot = st.session_state.get("prelim_applied_snapshot")
        if ov_can_apply and ov_apply_els:
            is_synced, n_pending = compute_prelim_sync_state(ov_apply_els, draft, applied_snapshot)
        else:
            is_synced, n_pending = False, 0
        ov_status = evaluate_node_status("step1_overview_3d", _cur_sub_payload)
        is_fully_applied = bool(ov_can_apply and is_synced and ov_status == "confirmed")

        if ov_can_apply and ov_status == "dirty":
            st.markdown(
                '<div class="ng-dirty-banner">'
                '⚠️ <b>Cấu kiện toàn nhà vừa có thay đổi!</b> Vui lòng nhấn lại nút '
                '<b>"Áp dụng toàn bộ cấu kiện"</b> bên dưới để đồng bộ lại toàn bộ dự án trước khi sang Bước 2.'
                '</div>',
                unsafe_allow_html=True,
            )

        render_apply_sync_banner(
            is_synced=is_fully_applied,
            total_count=ov_total_cnt if ov_can_apply else 0,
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
                on_click=_cb_ov_back_sub, help='Thực hiện thao tác: Quay lại: 5. Phần ngầm.',
            )
        with _ov_c2:
            st.markdown(
                f'<span class="{"ng-btn-green" if is_fully_applied else ("ng-btn-red" if ov_can_apply else "ng-btn-red-locked")}" style="display:none"></span>',
                unsafe_allow_html=True,
            )
            if not ov_can_apply:
                apply_btn_label = f"🔒 Chưa đủ cấu kiện ({ov_total_cnt} mục)"
            elif is_fully_applied:
                apply_btn_label = f"✓ Đã áp dụng {ov_total_cnt} cấu kiện"
            else:
                apply_btn_label = f"● Áp dụng toàn bộ {ov_total_cnt} cấu kiện"
            if st.button(
                apply_btn_label,
                width="stretch",
                disabled=not ov_can_apply,
                key=f"nhapho_prelim_apply_v2_{ver}",
                help=(
                    f"Áp dụng đồng bộ đúng {ov_total_cnt} cấu kiện đang có trong Bảng sơ bộ toàn nhà ({ov_breakdown_txt}) sang Bước 2–6."
                    if ov_can_apply
                    else "Cần xác nhận vẽ ít nhất Cột (Tab 1), Dầm (Tab 2) và Sàn (Tab 3) trước khi áp dụng sang Bước 2."
                ),
            ):
                if is_fully_applied:
                    st.session_state.prelim_flash_msg = "✅ Toàn bộ cấu kiện trong Bảng sơ bộ toàn nhà đã được áp dụng và đang đồng bộ."
                    st.rerun()
                from models.substructure_model import get_or_sync_substructure_config, save_substructure_config

                apply_res = apply_overview_drawn_elements_to_project(info, draft, prelim_report)
                updated_cfg = apply_res["updated_cfg"]
                save_substructure_config(info, get_or_sync_substructure_config(info))
                _invalidate_prelim_cache()
                invalidate_all_design_runs_for_recalc(st.session_state, clear_p1_widgets=False)
                st.session_state.preliminary_report = prelim_report
                st.session_state.prelim_custom_applied = True
                st.session_state.prelim_applied_snapshot = apply_res["applied_snapshot"]
                st.session_state.layout_rev = st.session_state.get("layout_rev", 0) + 1

                # Xác nhận hoàn tất Bước 1 -> mở khóa & chuyển xanh nút 'Tiếp tục: 2. Tải trọng'
                _post_payload = build_subtab_payload("overview_3d", info, draft, apply_res["drawn_els"], k_ecc)
                commit_node("step1_overview_3d", _post_payload, invalidate_downstream=True)

                st.session_state.prelim_flash_msg = (
                    f"✅ Đã áp dụng đồng bộ **{ov_total_cnt} cấu kiện** từ Bảng sơ bộ toàn nhà "
                    f"({ov_breakdown_txt} | Sàn {updated_cfg.slab_h_mm}mm | DC {updated_cfg.main_beam_b_mm}×{updated_cfg.main_beam_h_mm} | "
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
                    else "Hãy vẽ đủ cấu kiện và nhấn nút Áp dụng toàn bộ cấu kiện (chuyển xanh) trước khi sang Bước 2."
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
