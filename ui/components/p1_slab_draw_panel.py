"""Sub-tab Sàn Bước 1 (Đợt 92C): Bảng gộp sơ bộ bên trên → Khung CAD Sàn Tương tác toàn màn hình → Chốt/Sửa & Bảng Sàn Đã Chốt bên dưới."""

from __future__ import annotations

import copy
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd
import streamlit as st

from core.design.preliminary_sizing import DetailedPreliminaryElement
from core.geometry.slab_cad_sync import (
    BALCONY_BEAM_PREFIX,
    apply_story_slab_cad_commit,
    build_confirmed_story_slab_rows,
    build_story_slab_cad_payload,
    evaluate_slab_thickness_warning,
    recommend_slab_thickness_mm,
    sync_balcony_beams_to_story,
)
from core.geometry.cad_story_scope import EDIT_SCOPE_LABELS, propagate_slab_commit_by_scope
from core.geometry.topology_validator import validate_story_topology
from core.room_function_catalog import (
    SLAB_UI_ROOM_FUNCTION_LABELS,
    ensure_story_bay_functions,
    get_room_function_label,
    resolve_room_function_key,
    sync_bay_function_to_load_config,
)
from models.project_model import BAY_MODES, ProjectInfo, make_slab_panel_id
from ui.components.p1_ground_slab import (
    GROUND_BAY_MODE_OPTIONS,
    GROUND_SLAB_SYSTEM_OPTIONS,
    apply_ground_slab_to_all_stories,
    get_or_sync_ground_slab,
)
from ui.components.p1_prelim_helpers import (
    _build_str_options,
    _invalidate_prelim_cache,
    _match_bay_prelim_el,
    _match_cant_prelim_el,
    _parse_int_opt,
)
from ui.components.struct_cad_editor import render_struct_slab_cad_editor


def _safe_slab_ui_fn_label(fn_raw: Any, default: str = "phong_ngu") -> str:
    """Chuẩn hóa nhãn công năng hiển thị trên Tab Sàn (không hiển thị ô ghép cũ Cầu thang + WC)."""
    fn_k = resolve_room_function_key(str(fn_raw or default), default=default)
    if fn_k == "cau_thang_wc":
        fn_k = "cau_thang"
    lbl = get_room_function_label(fn_k, default=default)
    if lbl not in SLAB_UI_ROOM_FUNCTION_LABELS:
        return get_room_function_label(default, default="phong_ngu")
    return lbl


def format_slab_commit_notice(slab_lvl_lbl: str, res_cm: Dict[str, Any]) -> str:
    """Tạo thông báo kết quả chốt bản vẽ sàn kèm số đoạn Dầm console / Dầm môi đã đồng bộ sang Tab Dầm."""
    n_act = int(res_cm.get("active_panels", 0) or 0)
    n_op = int(res_cm.get("opening_count", 0) or 0)
    n_bc = int(res_cm.get("balcony_beams_count", 0) or 0)
    base = f"🔒 Đã chốt bản vẽ sàn {slab_lvl_lbl}: {n_act} ô/BC (Lỗ mở: {n_op})."
    if n_bc > 0:
        return f"{base} Đã tự động cập nhật {n_bc} đoạn Dầm console / Dầm môi sang Tab 2. Dầm & Tab Sơ bộ toàn nhà."
    return base


def copy_story_slab_layout_to_all_upper_stories(
    info: ProjectInfo,
    source_story_idx: int,
    lock_state: Optional[bool] = None,
) -> Tuple[int, int]:
    """Sao chép toàn bộ bố trí sàn (gồm ô con, sàn 4 điểm, cấu hình ban công, lỗ mở) sang mọi tầng trên và đồng bộ dầm ban công."""
    stories = getattr(info, "stories", None) or []
    if not stories:
        return 0, 0
    src_idx = max(0, min(int(source_story_idx), len(stories) - 1))
    src = stories[src_idx]
    if not isinstance(getattr(info, "slab_draw_confirmed", None), dict):
        info.slab_draw_confirmed = {}

    total_bc_beams = 0
    n_copied = 0
    for s_i, st_t in enumerate(stories):
        if s_i != src_idx:
            st_t.bay_modes = dict(src.bay_modes)
            st_t.bay_thickness_mm = dict(src.bay_thickness_mm)
            st_t.bay_functions = dict(getattr(src, "bay_functions", {}) or {})
            for k_fn, v_fn in st_t.bay_functions.items():
                sync_bay_function_to_load_config(st_t, k_fn, v_fn, overwrite_custom=True)
            st_t.front_cantilever_m, st_t.front_cantilever_h_mm = float(src.front_cantilever_m), int(src.front_cantilever_h_mm)
            st_t.rear_cantilever_m, st_t.rear_cantilever_h_mm = float(src.rear_cantilever_m), int(src.rear_cantilever_h_mm)
            st_t.left_cantilever_m, st_t.left_cantilever_h_mm = float(src.left_cantilever_m), int(src.left_cantilever_h_mm)
            st_t.right_cantilever_m, st_t.right_cantilever_h_mm = float(src.right_cantilever_m), int(src.right_cantilever_h_mm)
            st_t.slab_openings = copy.deepcopy(getattr(src, "slab_openings", []) or [])
            st_t.slab_subpanel_overrides = copy.deepcopy(getattr(src, "slab_subpanel_overrides", {}) or {})
            st_t.custom_slabs = copy.deepcopy(getattr(src, "custom_slabs", []) or [])
            st_t.balcony_configs = copy.deepcopy(getattr(src, "balcony_configs", {}) or {})
            n_copied += 1
        total_bc_beams += sync_balcony_beams_to_story(info, st_t, s_i)
        info.slab_draw_confirmed[str(s_i)] = True
        if lock_state is not None:
            info.set_slab_cad_locked(s_i, bool(lock_state))
    return n_copied, total_bc_beams


def _render_ground_slab_setup_expander(
    info: ProjectInfo,
    ver: int,
    lrev: int,
    draft: Dict[str, Tuple[int, int]],
    slab_is_drawn: bool,
) -> None:
    """Phần 1 (Expander trên) cho Sàn Tầng 1 (cốt ±0.000): Giải pháp kết cấu + Bảng gộp ô sàn/công năng/bề dày h."""
    cfg = get_or_sync_ground_slab(info)
    grid = info.grid
    rev_key = f"gslab_ed_rev_{ver}"
    g_rev = int(st.session_state.get(rev_key, 0))
    has_bm = bool(getattr(getattr(info, "basement", None), "enabled", False))

    exp_title = (
        "1. Bảng Vẽ & Sơ bộ Bề dày Sàn Tầng 1 (Cốt ±0.000)"
        + (" (✅ Đã nạp vào khung CAD — bấm để mở lại bảng khởi tạo)" if slab_is_drawn else " (chọn giải pháp kết cấu, công năng & bề dày h rồi nhấn Xác nhận)")
    )
    with st.expander(exp_title, expanded=(not slab_is_drawn)):
        s1, s2, s3 = st.columns([1.85, 0.95, 1.1], gap="small")
        with s1:
            if has_bm:
                cfg["system"] = GROUND_SLAB_SYSTEM_OPTIONS[0]
                st.selectbox(
                    "🤖 Dạng Sàn Nắp hầm (khóa chịu lực):",
                    GROUND_SLAB_SYSTEM_OPTIONS,
                    index=0,
                    disabled=True,
                    key=f"gslab_sys_{ver}",
                    help="Khi có bán hầm/tầng hầm, sàn cốt ±0.000 bắt buộc là bản sàn BTCT chịu lực tựa lên hệ dầm nắp hầm.",
                )
            else:
                cur_sys_idx = GROUND_SLAB_SYSTEM_OPTIONS.index(cfg["system"]) if cfg["system"] in GROUND_SLAB_SYSTEM_OPTIONS else 0
                cfg["system"] = st.selectbox(
                    "✍️ Dạng Sàn Tầng 1:",
                    GROUND_SLAB_SYSTEM_OPTIONS,
                    index=cur_sys_idx,
                    key=f"gslab_sys_{ver}",
                    help="Chọn nền trệt đặt trực tiếp trên đất đầm chặt hoặc sàn BTCT chịu lực kê lên đà kiềng.",
                )
        with s2:
            q_h = int(
                st.selectbox(
                    "Gán nhanh h (mm):",
                    [80, 100, 110, 120, 130, 140, 150, 160, 180, 200],
                    index=1,
                    key=f"gslab_qh_{ver}",
                    help="Chọn chiều dày bản sàn BTCT (mm) để gán nhanh cho toàn bộ các ô Sàn Tầng 1.",
                )
            )
        with s3:
            st.markdown("<div style='height: 28px;'></div>", unsafe_allow_html=True)
            if st.button("⚡ Gán toàn bộ Tầng 1", key=f"gslab_qbtn_{ver}", width="stretch", help="Áp đồng loạt bề dày h đang chọn cho mọi ô Sàn Tầng 1."):
                cfg["default_h_mm"] = q_h
                for kb in list(cfg["bay_thickness_mm"].keys()):
                    cfg["bay_thickness_mm"][kb] = q_h
                info.slab_draw_confirmed["-1"] = True
                _invalidate_prelim_cache()
                st.session_state[rev_key] = g_rev + 1
                st.session_state.layout_rev = lrev + 1
                st.rerun()

        is_non_struct = str(cfg.get("system", "")).startswith("Nền lát")
        rows = []
        bay_keys: List[str] = []
        m_c = 0
        for ix, lx in enumerate(grid.x_spans_m):
            for iy, ly in enumerate(grid.y_spans_m):
                kb = f"{ix}-{iy}"
                bay_keys.append(kb)
                md = cfg["bay_modes"].get(kb, "Sàn chính")
                if md != "Trống":
                    m_c += 1
                    sname = make_slab_panel_id(md, m_c)
                else:
                    sname = "Trống"
                axis_txt = f"({grid.x_labels[ix]}–{grid.x_labels[ix + 1]})×({grid.y_labels[iy]}–{grid.y_labels[iy + 1]})"
                cur_h = int(cfg["bay_thickness_mm"].get(kb, 100) or 100)
                rec_h = recommend_slab_thickness_mm(lx, ly, is_cantilever=False, is_ground=True, has_basement=has_bm)
                sw = evaluate_slab_thickness_warning(cur_h, rec_h, min(lx, ly), is_cantilever=False, is_ground_non_struct=is_non_struct)
                rows.append(
                    {
                        "🤖 Ô sàn": sname,
                        "🤖 Lưới trục": axis_txt,
                        "🤖 KT (m)": f"{lx:.2f}×{ly:.2f}",
                        "✍️ Trạng thái": md,
                        "✍️ Công năng phòng": _safe_slab_ui_fn_label(cfg.get("bay_functions", {}).get(kb, "phong_khach"), default="phong_khach"),
                        "🤖 Sơ bộ TCVN": f"{rec_h} mm",
                        "✍️ Dày h (mm)": cur_h,
                        "🤖 Đánh giá": "Trống" if md == "Trống" else sw["badge"],
                    }
                )

        edited_df = st.data_editor(
            pd.DataFrame(rows),
            key=f"gslab_tbl_{ver}_{g_rev}_{lrev}",
            hide_index=True,
            width="stretch",
            disabled=["🤖 Ô sàn", "🤖 Lưới trục", "🤖 KT (m)", "🤖 Sơ bộ TCVN", "🤖 Đánh giá"],
            column_config={
                "✍️ Trạng thái": st.column_config.SelectboxColumn(options=GROUND_BAY_MODE_OPTIONS, required=True, help="Chọn trạng thái ô sàn Tầng 1 (Sàn chính / Cầu thang / Trống)."),
                "✍️ Công năng phòng": st.column_config.SelectboxColumn(options=SLAB_UI_ROOM_FUNCTION_LABELS, required=True, help="Công năng phòng cho ô sàn Tầng 1 — đồng bộ thẳng sang Tải trọng & MEP."),
                "✍️ Dày h (mm)": st.column_config.NumberColumn(min_value=60, max_value=300, step=10, help="Chiều dày bản sàn Tầng 1 (mm)."),
            },
        )

        gb1, gb2 = st.columns([1.3, 1.15], gap="small")
        with gb1:
            do_g_only = st.button(
                "✅ Xác nhận vẽ Sàn Tầng 1",
                type="primary",
                width="stretch",
                key=f"btn_confirm_gslab_only_{ver}",
                help="Nạp toàn bộ bố trí ô sàn, công năng & bề dày h của Sàn Tầng 1 vào Khung bản vẽ CAD tương tác.",
            )
        with gb2:
            do_g_all = st.button(
                "📋 Áp bố trí & h cho mọi tầng (T1→Mái)",
                width="stretch",
                key=f"btn_confirm_gslab_all_{ver}",
                help="Sao chép bố trí ô sàn và bề dày từ Sàn Tầng 1 lên tất cả Tầng 2 → Tầng Mái và xác nhận vẽ toàn bộ.",
            )

        if do_g_only or do_g_all:
            for idx, row in edited_df.iterrows():
                if idx < len(bay_keys):
                    kb = bay_keys[idx]
                    cfg["bay_modes"][kb] = str(row["✍️ Trạng thái"] or "Sàn chính")
                    cfg.setdefault("bay_functions", {})[kb] = resolve_room_function_key(str(row["✍️ Công năng phòng"] or "phong_khach"))
                    cfg["bay_thickness_mm"][kb] = int(row["✍️ Dày h (mm)"] or 100)
            info.slab_draw_confirmed["-1"] = True
            info.set_slab_cad_locked(-1, False)
            if do_g_all:
                n_st_ap = apply_ground_slab_to_all_stories(info, draft)
                for _si_g in range(len(info.stories)):
                    info.set_slab_cad_locked(_si_g, False)
                st.session_state.tab4_flash = f"Đã xác nhận vẽ Sàn Tầng 1 và áp bố trí + bề dày cho đủ {n_st_ap}/{n_st_ap} tầng trên."
            else:
                st.session_state.tab4_flash = "Đã nạp bố trí Sàn Tầng 1 (Cốt ±0.000) vào Khung CAD tương tác."
            _invalidate_prelim_cache()
            st.session_state[rev_key] = g_rev + 1
            st.session_state.layout_rev = lrev + 1
            st.session_state.prelim_reset_rev += 1
            st.rerun()


def _render_upper_slab_setup_expander(
    info: ProjectInfo,
    story: Any,
    sel_s_idx: int,
    slab_lvl_lbl: str,
    ver: int,
    lrev: int,
    prev_rev: int,
    draft: Dict[str, Tuple[int, int]],
    story_slab_els: List[DetailedPreliminaryElement],
    all_slab_els: List[DetailedPreliminaryElement],
    sug: Any,
    slab_is_drawn: bool,
) -> None:
    """Phần 1 (Expander trên) cho Sàn Tầng 2 → Tầng Mái: Bảng gộp ô sàn, 4 ban công, công năng & sơ bộ h."""
    ensure_story_bay_functions(info)
    h_slab_opts = _build_str_options(
        [80, 90, 100, 110, 120, 130, 140, 150, 160, 180, 200, 220, 250],
        [el.rec_h_mm for el in story_slab_els] + [draft[el.uid][1] for el in story_slab_els if el.uid in draft],
    )
    def_sh = str(sug.slab_h_mm) if str(sug.slab_h_mm) in h_slab_opts else h_slab_opts[0]

    exp_title = (
        f"1. Bảng Vẽ, Công năng & Sơ bộ Bề dày Sàn — {slab_lvl_lbl}"
        + (" (✅ Đã nạp vào khung CAD — bấm để mở lại bảng khởi tạo)" if slab_is_drawn else " (chọn ô sàn, ban công 4 phía, công năng & bề dày h rồi nhấn Xác nhận)")
    )
    with st.expander(exp_title, expanded=(not slab_is_drawn)):
        qs1, qs2, qs3, qs4 = st.columns([0.95, 1.15, 1.25, 1.15], gap="small")
        qs_h = qs1.selectbox("Dày h (mm)", h_slab_opts, index=h_slab_opts.index(def_sh), key=f"qs_h_{ver}_{sel_s_idx}", help="Chiều dày bản sàn BTCT (mm) theo TCVN 5574:2018.")
        qs2.markdown("<div style='height: 28px;'></div>", unsafe_allow_html=True)
        if qs2.button("⚡ Gán h tầng này", width="stretch", key=f"qs_ap_{ver}_{sel_s_idx}", help="Gán chiều dày h đang chọn cho tất cả ô sàn và ban công thuộc tầng đang chọn."):
            for el in story_slab_els:
                draft[el.uid] = (0, int(qs_h))
            for _kb_t in list(story.bay_thickness_mm.keys()):
                story.bay_thickness_mm[_kb_t] = int(qs_h)
            story.front_cantilever_h_mm = int(qs_h)
            story.rear_cantilever_h_mm = int(qs_h)
            story.left_cantilever_h_mm = int(qs_h)
            story.right_cantilever_h_mm = int(qs_h)
            st.session_state.prelim_reset_rev += 1
            st.session_state.layout_rev = lrev + 1
            st.rerun()
        qs3.markdown("<div style='height: 28px;'></div>", unsafe_allow_html=True)
        if qs3.button("📋 Áp h mọi tầng", width="stretch", key=f"qs_ap_all_{ver}_{sel_s_idx}", help="Áp đồng loạt bề dày h (mm) này cho toàn bộ ô sàn mọi tầng (Tầng 1 → Tầng Mái)."):
            for el in all_slab_els:
                draft[el.uid] = (0, int(qs_h))
            info.preliminary.slab_h_mm = int(qs_h)
            for _si_a, _st_a in enumerate(info.stories):
                for _kb_a in list(_st_a.bay_thickness_mm.keys()):
                    _st_a.bay_thickness_mm[_kb_a] = int(qs_h)
                _st_a.front_cantilever_h_mm = int(qs_h)
                _st_a.rear_cantilever_h_mm = int(qs_h)
                _st_a.left_cantilever_h_mm = int(qs_h)
                _st_a.right_cantilever_h_mm = int(qs_h)
                info.slab_draw_confirmed[str(_si_a)] = True
            _g_all = get_or_sync_ground_slab(info)
            _g_all["default_h_mm"] = int(qs_h)
            for _kb_g in list(_g_all["bay_thickness_mm"].keys()):
                _g_all["bay_thickness_mm"][_kb_g] = int(qs_h)
            info.slab_draw_confirmed["-1"] = True
            _invalidate_prelim_cache()
            st.session_state.prelim_reset_rev += 1
            st.session_state.layout_rev = lrev + 1
            st.session_state.tab4_flash = f"Đã áp bề dày h = {int(qs_h)} mm và xác nhận vẽ sàn cho toàn bộ {len(info.stories)} tầng."
            st.rerun()
        qs4.markdown("<div style='height: 28px;'></div>", unsafe_allow_html=True)
        if qs4.button("🔄 Về Sơ bộ TCVN", width="stretch", key=f"qs_rs_{ver}_{sel_s_idx}", help="Khôi phục chiều dày sơ bộ khuyến nghị theo TCVN 5574:2018 cho tầng đang chọn."):
            for el in story_slab_els:
                draft[el.uid] = (0, int(el.rec_h_mm))
            for ix, lx in enumerate(info.grid.x_spans_m):
                for iy, ly in enumerate(info.grid.y_spans_m):
                    story.bay_thickness_mm[f"{ix}-{iy}"] = recommend_slab_thickness_mm(lx, ly, is_cantilever=False)
            st.session_state.prelim_reset_rev += 1
            st.session_state.layout_rev = lrev + 1
            st.rerun()

        merged_rows = []
        el_map: Dict[str, Optional[DetailedPreliminaryElement]] = {}
        main_c, roof_c = 0, 0
        for ix, lx in enumerate(info.grid.x_spans_m):
            x_pair = f"{info.grid.x_labels[ix]}–{info.grid.x_labels[ix + 1]}"
            for iy, ly in enumerate(info.grid.y_spans_m):
                y_pair = f"{info.grid.y_labels[iy]}–{info.grid.y_labels[iy + 1]}"
                k_b = f"{ix}-{iy}"
                mode_b = info.get_bay_mode(story, ix, iy)
                if mode_b == "Sân thượng":
                    roof_c += 1
                    p_tag = make_slab_panel_id(mode_b, roof_c)
                elif mode_b not in ("Trống", "Cầu thang"):
                    main_c += 1
                    p_tag = make_slab_panel_id(mode_b, main_c)
                else:
                    p_tag = mode_b
                el_b = _match_bay_prelim_el(k_b, p_tag, sel_s_idx, story_slab_els)
                el_map[k_b] = el_b
                rec_h = int(el_b.rec_h_mm) if el_b is not None else recommend_slab_thickness_mm(lx, ly, is_cantilever=False)
                cur_h = int(draft[el_b.uid][1]) if (el_b is not None and el_b.uid in draft) else int(info.get_bay_thickness_mm(story, ix, iy))
                sw = evaluate_slab_thickness_warning(cur_h, rec_h, min(lx, ly), is_cantilever=False)
                fn_b = _safe_slab_ui_fn_label((story.bay_functions or {}).get(k_b, "phong_ngu"), default="phong_ngu")
                merged_rows.append(
                    {
                        "🤖 Mã ô": k_b,
                        "🤖 Vị trí / KT": f"({x_pair})×({y_pair}) {lx:.1f}×{ly:.1f}m",
                        "✍️ Loại ô": mode_b,
                        "✍️ Công năng phòng": fn_b,
                        "✍️ Vươn BC (m)": 0.0,
                        "🤖 Sơ bộ TCVN": f"{rec_h} mm",
                        "✍️ h(mm)": str(cur_h),
                        "🤖 Đánh giá": "Trống" if mode_b == "Trống" else sw["badge"],
                        "✍️ Vẽ sàn": (mode_b != "Trống"),
                    }
                )

        for side_k, bc_id, bc_desc, attr_m, attr_h in (
            ("front", "BC-FRONT", f"Ban công trước (ngoài trục {info.grid.y_labels[0]})", "front_cantilever_m", "front_cantilever_h_mm"),
            ("rear", "BC-REAR", f"Ban công sau (ngoài trục {info.grid.y_labels[-1]})", "rear_cantilever_m", "rear_cantilever_h_mm"),
            ("left", "BC-LEFT", f"Ban công trái (ngoài trục {info.grid.x_labels[0]})", "left_cantilever_m", "left_cantilever_h_mm"),
            ("right", "BC-RIGHT", f"Ban công phải (ngoài trục {info.grid.x_labels[-1]})", "right_cantilever_m", "right_cantilever_h_mm"),
        ):
            bc_val = float(getattr(story, attr_m, 0.0) or 0.0)
            el_c = _match_cant_prelim_el(side_k, story_slab_els)
            el_map[bc_id] = el_c
            rec_h = int(el_c.rec_h_mm) if el_c is not None else recommend_slab_thickness_mm(max(0.9, bc_val), 4.0, is_cantilever=True)
            cur_h = int(draft[el_c.uid][1]) if (el_c is not None and el_c.uid in draft) else int(getattr(story, attr_h, 120) or 120)
            sw_c = evaluate_slab_thickness_warning(cur_h, rec_h, max(0.5, bc_val), is_cantilever=True)
            merged_rows.append(
                {
                    "🤖 Mã ô": bc_id,
                    "🤖 Vị trí / KT": bc_desc,
                    "✍️ Loại ô": "Ban công",
                    "✍️ Công năng phòng": _safe_slab_ui_fn_label((story.bay_functions or {}).get(bc_id, "ban_cong"), default="ban_cong"),
                    "✍️ Vươn BC (m)": round(bc_val, 2),
                    "🤖 Sơ bộ TCVN": f"{rec_h} mm",
                    "✍️ h(mm)": str(cur_h),
                    "🤖 Đánh giá": "Chưa bật" if bc_val <= 0.01 else sw_c["badge"],
                    "✍️ Vẽ sàn": (bc_val > 0.01),
                }
            )

        ed_key = f"uni_slab_draw_ed_{ver}_{sel_s_idx}_{lrev}_{prev_rev}"
        edited_slab_draw = st.data_editor(
            pd.DataFrame(merged_rows),
            width="stretch",
            hide_index=True,
            disabled=["🤖 Mã ô", "🤖 Vị trí / KT", "🤖 Sơ bộ TCVN", "🤖 Đánh giá"],
            column_config={
                "✍️ Loại ô": st.column_config.SelectboxColumn(options=list(BAY_MODES) + ["Ban công"], required=True, help="Chọn loại ô sàn (Sàn chính / Sân thượng / Cầu thang / Trống) hoặc Ban công."),
                "✍️ Công năng phòng": st.column_config.SelectboxColumn(options=SLAB_UI_ROOM_FUNCTION_LABELS, required=True, help="Liên thông 2 chiều với Bước 2 Tải trọng (TCVN 2737) và Thiết kế MEP."),
                "✍️ Vươn BC (m)": st.column_config.NumberColumn(min_value=0.0, max_value=2.5, step=0.1, format="%.2f", help="Độ vươn ban công (m) áp dụng cho các dòng BC-FRONT/REAR/LEFT/RIGHT."),
                "✍️ h(mm)": st.column_config.SelectboxColumn(options=h_slab_opts, required=True, help="Chiều dày bản sàn h (mm) — cảnh báo nếu nhỏ hơn sơ bộ TCVN."),
                "✍️ Vẽ sàn": st.column_config.CheckboxColumn(help="Tích chọn để vẽ ô sàn hoặc ban công này vào khung bản vẽ CAD."),
            },
            key=ed_key,
        )

        _sc1, _sc2 = st.columns([1.35, 1.0], gap="small")
        with _sc1:
            _do_sl_one = st.button(
                f"✅ Xác nhận vẽ sàn {slab_lvl_lbl}",
                type="primary",
                width="stretch",
                key=f"btn_confirm_draw_slab_{ver}_{sel_s_idx}",
                help="Nạp toàn bộ ô sàn, ban công 4 phía, công năng & chiều dày h vào Khung bản vẽ CAD tương tác của tầng này.",
            )
        with _sc2:
            _do_sl_all = st.button(
                "📋 Áp bố trí cho mọi tầng",
                width="stretch",
                key=f"btn_confirm_draw_slab_all_{ver}_{sel_s_idx}",
                help="Sao chép bố trí ô sàn, ban công 4 phía, công năng & chiều dày h cho tất cả Tầng 2 → Tầng Mái.",
            )

        if _do_sl_one or _do_sl_all:
            for _, r in edited_slab_draw.iterrows():
                k_bay = str(r["🤖 Mã ô"])
                is_draw = bool(r["✍️ Vẽ sàn"])
                v_bc = float(r["✍️ Vươn BC (m)"]) if pd.notna(r["✍️ Vươn BC (m)"]) else 0.0
                val_bc = round(max(0.9, v_bc) if (is_draw and v_bc <= 0.01) else (v_bc if is_draw else 0.0), 2)
                fn_lbl_r = str(r.get("✍️ Công năng phòng") or "Phòng ngủ")
                nh = _parse_int_opt(r["✍️ h(mm)"], info.preliminary.slab_h_mm)
                el_m = el_map.get(k_bay)
                if k_bay == "BC-FRONT":
                    story.front_cantilever_m, story.front_cantilever_h_mm = val_bc, nh
                    sync_bay_function_to_load_config(story, k_bay, fn_lbl_r, overwrite_custom=True)
                elif k_bay == "BC-REAR":
                    story.rear_cantilever_m, story.rear_cantilever_h_mm = val_bc, nh
                    sync_bay_function_to_load_config(story, k_bay, fn_lbl_r, overwrite_custom=True)
                elif k_bay == "BC-LEFT":
                    story.left_cantilever_m, story.left_cantilever_h_mm = val_bc, nh
                    sync_bay_function_to_load_config(story, k_bay, fn_lbl_r, overwrite_custom=True)
                elif k_bay == "BC-RIGHT":
                    story.right_cantilever_m, story.right_cantilever_h_mm = val_bc, nh
                    sync_bay_function_to_load_config(story, k_bay, fn_lbl_r, overwrite_custom=True)
                else:
                    if not is_draw:
                        story.bay_modes[k_bay] = "Trống"
                        sync_bay_function_to_load_config(story, k_bay, "thong_tang", overwrite_custom=True)
                    else:
                        raw_m = str(r["✍️ Loại ô"])
                        if raw_m not in ("Sàn chính", "Sân thượng", "Cầu thang"):
                            raw_m = "Sân thượng" if story.is_roof else "Sàn chính"
                        story.bay_modes[k_bay] = raw_m
                        story.bay_thickness_mm[k_bay] = nh
                        sync_bay_function_to_load_config(story, k_bay, fn_lbl_r, overwrite_custom=True)
                if el_m is not None:
                    draft[el_m.uid] = (0, nh)

            info.slab_draw_confirmed[str(sel_s_idx)] = True
            info.set_slab_cad_locked(sel_s_idx, False)
            if _do_sl_all:
                _, _n_bc_all = copy_story_slab_layout_to_all_upper_stories(info, sel_s_idx, lock_state=False)
                info.slab_draw_confirmed["-1"] = True
                _bc_note = f" (tự đồng bộ {_n_bc_all} đoạn Dầm console/Dầm môi sang Tab Dầm)" if _n_bc_all > 0 else ""
                st.session_state.tab4_flash = f"Đã xác nhận vẽ & áp bố trí ô sàn cho toàn bộ {len(info.stories)} tầng (Tầng 2 → Tầng Mái){_bc_note}."
            else:
                _n_bc_one = sync_balcony_beams_to_story(info, story, sel_s_idx)
                _bc_note = f" — đã đồng bộ {_n_bc_one} đoạn Dầm console/Dầm môi sang Tab 2. Dầm" if _n_bc_one > 0 else ""
                st.session_state.tab4_flash = f"Đã nạp bố trí sàn {slab_lvl_lbl} vào Khung CAD tương tác{_bc_note}."
            _invalidate_prelim_cache()
            st.session_state.layout_rev = lrev + 1
            st.session_state.prelim_reset_rev += 1
            st.rerun()


def render_p1_slab_subtab(ctx: Dict[str, Any]) -> bool:
    """Hiển thị Sub-tab Sàn toàn chiều rộng: Bảng gộp khởi tạo (trên) → Khung CAD Sàn (giữa) → Chốt/Sửa & Bảng Sàn Đã Chốt (dưới)."""
    info: ProjectInfo = ctx["info"]
    ver: int = ctx["ver"]
    lrev: int = ctx["lrev"]
    prev_rev: int = ctx["prev_rev"]
    sel_s_idx: int = ctx["sel_s_idx"]
    is_ground: bool = bool(ctx.get("is_ground_floor_slab", False))
    slab_lvl_lbl: str = ctx["slab_lvl_lbl"]
    story = ctx["story"]
    draft: Dict[str, Tuple[int, int]] = ctx["draft"]
    story_slab_els: List[DetailedPreliminaryElement] = ctx["story_slab_els"]
    all_slab_els: List[DetailedPreliminaryElement] = ctx.get("slab_els", story_slab_els)
    sug = ctx["sug"]
    plan_dark_bg: bool = bool(ctx.get("plan_dark_bg", st.session_state.get("plan_dark_bg", True)))

    if not isinstance(getattr(info, "slab_draw_confirmed", None), dict):
        info.slab_draw_confirmed = {}
    eff_s_idx = -1 if is_ground else sel_s_idx
    slab_is_drawn = bool(info.slab_draw_confirmed.get(str(eff_s_idx), False))
    slab_is_locked = info.is_slab_cad_locked(eff_s_idx)

    # =========================================================================
    # PHẦN 1 (PHÍA TRÊN): BẢNG GỘP KHỞI TẠO & SƠ BỘ CHIỀU DÀY SÀN
    # =========================================================================
    if is_ground:
        _render_ground_slab_setup_expander(info, ver, lrev, draft, slab_is_drawn)
    else:
        _render_upper_slab_setup_expander(
            info, story, sel_s_idx, slab_lvl_lbl, ver, lrev, prev_rev,
            draft, story_slab_els, all_slab_els, sug, slab_is_drawn,
        )

    # =========================================================================
    # PHẦN 2 (TRUNG TÂM TOÀN CHIỀU RỘNG): KHUNG BẢN VẼ CAD SÀN TƯƠNG TÁC
    # =========================================================================
    st.markdown(f"**2. Khung Bản vẽ CAD Bố trí Ô Sàn, Ban công & Lỗ mở Tương tác — {slab_lvl_lbl}**")
    if not slab_is_drawn:
        st.info(
            f"📌 Khung bản vẽ đang hiển thị lưới trục & hệ Cột/Dầm đỡ. Hãy kiểm tra bảng phía trên rồi nhấn **✅ Xác nhận vẽ** để vẽ các ô sàn vào khung CAD tương tác."
        )

    cad_payload = build_story_slab_cad_payload(
        info=info,
        story_index=eff_s_idx,
        slab_lvl_lbl=slab_lvl_lbl,
        story_slab_els=story_slab_els if not is_ground else [],
        draft=draft,
        locked=(slab_is_locked if slab_is_drawn else True),
    )
    cad_payload["not_drawn"] = (not slab_is_drawn)
    if not slab_is_drawn:
        cad_payload["panels"] = []
        cad_payload["openings"] = []

    cad_event = render_struct_slab_cad_editor(
        payload=cad_payload,
        key=f"struct_slab_cad_{ver}_{eff_s_idx}",
        rev=lrev + prev_rev,
        dark_bg=plan_dark_bg,
    )

    last_ts_key = f"_p1_slab_cad_last_ts_{ver}_{eff_s_idx}"
    if isinstance(cad_event, dict) and cad_event.get("event_ts"):
        ev_ts = cad_event.get("event_ts")
        if ev_ts != st.session_state.get(last_ts_key):
            st.session_state[last_ts_key] = ev_ts
            act = str(cad_event.get("action") or "")
            if act == "commit_lock":
                res_cm = apply_story_slab_cad_commit(
                    info=info,
                    story_index=eff_s_idx,
                    cad_panels=cad_event.get("panels") or [],
                    cad_openings=cad_event.get("openings") or [],
                    story_slab_els=story_slab_els if not is_ground else [],
                    draft=draft,
                    lock_after_commit=True,
                )
                _invalidate_prelim_cache()
                st.session_state.layout_rev = lrev + 1
                st.session_state.prelim_reset_rev += 1
                _ev_scope = str(cad_event.get("edit_scope") or "one")
                _synced_st, _extra_bc = ([], 0) if is_ground else propagate_slab_commit_by_scope(info, sel_s_idx, _ev_scope, lock_state=True, draft=draft)
                _commit_msg = format_slab_commit_notice(slab_lvl_lbl, res_cm)
                if _synced_st:
                    _commit_msg += f" (Đồng bộ {len(_synced_st)} tầng — {EDIT_SCOPE_LABELS.get(_ev_scope, _ev_scope)})"
                st.session_state.tab4_flash = _commit_msg
                st.toast(_commit_msg, icon="✅")
                st.rerun()
            elif act == "unlock_edit":
                info.set_slab_cad_locked(eff_s_idx, False)
                st.session_state.layout_rev = lrev + 1
                st.rerun()

    # Thanh nút Chốt / Sửa bản vẽ & Áp sang mọi tầng ngay dưới khung CAD
    if slab_is_drawn:
        b1, b2, b3 = st.columns([1.25, 1.25, 1.35], gap="small")
        with b1:
            if not slab_is_locked:
                if st.button(
                    f"🔒 Chốt bản vẽ {slab_lvl_lbl}",
                    type="primary",
                    width="stretch",
                    key=f"btn_lock_slab_cad_{ver}_{eff_s_idx}",
                    help="Chốt bản vẽ sàn hiện tại, tạo/cập nhật bảng sơ bộ chiều dày sàn thực tế bên dưới và đồng bộ sang Tab Sơ bộ toàn nhà.",
                ):
                    _n_bc_lk = 0 if is_ground else sync_balcony_beams_to_story(info, story, sel_s_idx)
                    info.set_slab_cad_locked(eff_s_idx, True)
                    if _n_bc_lk > 0:
                        st.session_state.tab4_flash = (
                            f"🔒 Đã chốt bản vẽ sàn {slab_lvl_lbl} và tự động cập nhật {_n_bc_lk} đoạn "
                            f"Dầm console / Dầm môi sang Tab 2. Dầm & Tab Sơ bộ toàn nhà."
                        )
                    _invalidate_prelim_cache()
                    st.session_state.layout_rev = lrev + 1
                    st.rerun()
            else:
                st.success(f"🔒 Đã chốt bản vẽ sàn {slab_lvl_lbl}")
        with b2:
            if st.button(
                f"✏️ Sửa bản vẽ {slab_lvl_lbl}",
                disabled=(not slab_is_locked),
                width="stretch",
                key=f"btn_unlock_slab_cad_{ver}_{eff_s_idx}",
                help="Mở khóa bản vẽ sàn tầng này để tiếp tục đổi h(mm), công năng phòng, ban công hoặc vẽ lỗ mở giếng trời rồi chốt lại.",
            ):
                info.set_slab_cad_locked(eff_s_idx, False)
                st.session_state.layout_rev = lrev + 1
                st.rerun()
        with b3:
            if st.button(
                "📋 Áp bản vẽ sàn này cho mọi tầng",
                width="stretch",
                key=f"btn_copy_slab_cad_all_{ver}_{eff_s_idx}",
                help="Sao chép toàn bộ bố trí ô sàn, bề dày h (và ban công/lỗ mở đối với tầng trên) sang các tầng còn lại.",
            ):
                if is_ground:
                    apply_ground_slab_to_all_stories(info, draft)
                    for _si_a in range(len(info.stories)):
                        info.set_slab_cad_locked(_si_a, slab_is_locked)
                else:
                    _n_cp_st, _n_bc_tot = copy_story_slab_layout_to_all_upper_stories(
                        info, sel_s_idx, lock_state=slab_is_locked
                    )
                    _bc_tail = f" — tự động cập nhật {_n_bc_tot} đoạn Dầm console/Dầm môi sang Tab 2. Dầm" if _n_bc_tot > 0 else ""
                    st.session_state.tab4_flash = (
                        f"📋 Đã áp bản vẽ sàn (gồm ô con, sàn 4 điểm, ban công & lỗ mở) sang {_n_cp_st} tầng còn lại{_bc_tail}."
                    )
                _invalidate_prelim_cache()
                st.session_state.layout_rev = lrev + 1
                st.session_state.prelim_reset_rev += 1
                st.rerun()

    if not is_ground:
        _topo_sl = validate_story_topology(info, sel_s_idx)
        for _te in _topo_sl.errors:
            if "sàn" in _te.lower():
                st.error(_te)
        for _tw in _topo_sl.warnings:
            if "sàn" in _tw.lower():
                st.warning(_tw)

    # =========================================================================
    # PHẦN 3 (BÊN DƯỚI KHUNG BẢN VẼ): BẢNG KÍCH THƯỚC SƠ BỘ SÀN ĐÃ CHỐT
    # =========================================================================
    if slab_is_drawn and slab_is_locked:
        st.markdown("---")
        confirmed_rows = build_confirmed_story_slab_rows(
            info=info,
            story_index=eff_s_idx,
            slab_lvl_lbl=slab_lvl_lbl,
            story_slab_els=story_slab_els if not is_ground else [],
            draft=draft,
        )
        n_total = len(confirmed_rows)
        tot_net_m2 = round(sum(float(r["S thực (m²)"]) for r in confirmed_rows), 2)
        n_small = sum(1 for r in confirmed_rows if "< Sơ bộ" in str(r["Đánh giá"]))
        ops_list = [] if is_ground else (getattr(story, "slab_openings", None) or [])

        st.markdown(f"**3. Bảng Kích thước Sơ bộ Sàn Đã Chốt — {slab_lvl_lbl} ({n_total} ô/BC thực tế — đồng bộ Tab Sơ bộ toàn nhà, Tải trọng & MEP)**")
        m1, m2, m3, m4 = st.columns(4, gap="small")
        m1.metric("Số ô sàn & Ban công", f"{n_total} ô")
        m2.metric("Tổng S sàn thực (trừ lỗ)", f"{tot_net_m2:.2f} m²")
        m3.metric("Lỗ mở giếng trời", f"{len(ops_list)} lỗ")
        m4.metric("Ô sàn nhỏ hơn Sơ bộ", f"{n_small} ô")

        if n_small > 0:
            st.warning(f"⚠️ Có **{n_small} ô sàn/ban công** có chiều dày nhỏ hơn sơ bộ TCVN 5574:2018. Nhấn **✏️ Sửa bản vẽ {slab_lvl_lbl}** nếu muốn tăng chiều dày h.")
        big_ops = [o for o in ops_list if max(float(o.get("width_m", 0) or 0), float(o.get("length_m", 0) or 0)) >= 1.0 - 1e-6]
        if big_ops:
            st.info(f"🔩 Có **{len(big_ops)} lỗ mở ≥ 1.0 m** — hệ thống đã tự động ghi nhận thép gia cường mép **2Ø12–2Ø14** (TCVN 5574:2018) sang BOQ & BBS.")
        if not is_ground:
            bc_synced_beams = [
                bm for bm in (getattr(story, "beams", None) or [])
                if getattr(bm, "active", True) and str(getattr(bm, "beam_id", "")).startswith(BALCONY_BEAM_PREFIX)
            ]
            if bc_synced_beams:
                st.info(f"🏗️ Đã tự động đồng bộ **{len(bc_synced_beams)} đoạn Dầm console / Dầm môi ban công** sang **Tab 2. Dầm** & **Tab Sơ bộ toàn nhà**.")

        if confirmed_rows:
            st.dataframe(pd.DataFrame(confirmed_rows), width="stretch", hide_index=True)
    elif slab_is_drawn:
        st.caption(
            f"💡 Click trực tiếp ô sàn/ban công để đổi bề dày h, công năng hoặc vẽ lỗ mở giếng trời trên CAD, sau đó nhấn **🔒 Chốt bản vẽ {slab_lvl_lbl}** để sinh Bảng sơ bộ sàn thực tế và đồng bộ sang Tab Sơ bộ toàn nhà."
        )

    return False
