"""Các cụm giao diện phụ tách từ p1_input_workspace.py (Thanh chọn tầng & Cột bản vẽ 2D/3D)."""


import copy
import hashlib
import json
from typing import Any, Dict

import streamlit as st
from ui.components.model_3d_viewer import render_building_3d_inline

from models.project_model import (
    get_story_slab_level_name,
    generate_default_bay_modes,
    generate_default_story_beams,
    generate_default_walls,
    make_column_axis_id,
)
from ui.ui_helpers import render_zone_header

_fragment = getattr(st, "fragment", lambda fn: fn)
_PLOTLY_CFG = {"scrollZoom": True, "doubleClick": "reset", "displayModeBar": "hover", "displaylogo": False}

from ui.components.p1_guides_materials import _render_k_factor_guide_body
from ui.components.p1_prelim_helpers import _invalidate_prelim_cache


def render_p1_story_toolbar(ctx: Dict[str, Any]) -> Dict[str, Any]:
    """Thanh công cụ chọn tầng / đợt cột, sao chép tầng & hệ số lệch tâm k cho Bước 1."""
    _bm_lbl_p1 = ctx["_bm_lbl_p1"]
    _fmt_slab_floor_name = ctx["_fmt_slab_floor_name"]
    _has_bm_p1 = ctx["_has_bm_p1"]
    _per_tab_story_key = ctx["_per_tab_story_key"]
    _valid_opts = ctx["_valid_opts"]
    active_sub_id = ctx["active_sub_id"]
    col_sel_idx = ctx["col_sel_idx"]
    col_story_lbl = ctx["col_story_lbl"]
    get_or_sync_ground_slab = ctx["get_or_sync_ground_slab"]
    info = ctx["info"]
    is_basement_col = ctx["is_basement_col"]
    is_ground_floor_slab = ctx["is_ground_floor_slab"]
    k_ecc = ctx["k_ecc"]
    lrev = ctx["lrev"]
    sel_s_idx = ctx["sel_s_idx"]
    slab_lvl_lbl = ctx["slab_lvl_lbl"]
    story = ctx["story"]
    story_names = ctx["story_names"]
    ver = ctx["ver"]

    is_ground_dk_level = False
    if active_sub_id in ("col", "beam", "slab", "stair"):
        _dk_z_cur = 0.0
        _dk_is_preview = False
        if active_sub_id == "beam":
            from core.geometry.beam_cad_sync import get_plinth_elevation_m
            _dk_z_cur = get_plinth_elevation_m(info)
            _dk_is_preview = int(st.session_state.get(_per_tab_story_key, _valid_opts[0])) == -1
        _dk_z_txt = "±0.000m" if abs(_dk_z_cur) <= 1e-6 else f"{_dk_z_cur:+.3f}m"
        _dk_opt_lbl = f"Dầm nắp hầm / Đà kiềng (Cos {_dk_z_txt})" if _has_bm_p1 else f"Đà kiềng (Cos {_dk_z_txt})"

        _bar_spec = [1.45, 1.05, 0.75, 1.35, 0.45] if active_sub_id == "col" else ([1.35, 1.25, 1.05, 0.72] if _dk_is_preview else [1.65, 1.25, 0.85])
        _sel_bar = st.columns(_bar_spec, gap="small")
        with _sel_bar[0]:
            if active_sub_id == "col":
                _sel_lbl = "✍️ Chọn đợt cột thiết kế:"
                _fmt_fn = lambda i: (
                    f"Đợt cột {_bm_lbl_p1} (H={float(info.basement.clear_height_m):.2f}m • -{float(info.basement.clear_height_m):.2f} → ±0.00)"
                    if i == -1
                    else f"Đợt cột {story_names[i]} (H={info.stories[i].height_m}m)"
                )
            elif active_sub_id == "beam":
                _sel_lbl = "✍️ Chọn tầng thiết kế Dầm (Đà kiềng → Tầng Mái):"
                _fmt_fn = lambda i: (_dk_opt_lbl if i == -1 else f"Dầm {get_story_slab_level_name(info.stories, i)}")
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
                    key=_per_tab_story_key, help="Chọn cao trình mặt bằng kết cấu (gồm Đà kiềng cos chân Tầng 1 và các tầng trên) để vẽ & chỉnh tiết diện."
                )
            )
        is_ground_floor_slab = (active_sub_id == "slab" and raw_tab_sel == -1)
        is_ground_dk_level = (active_sub_id == "beam" and raw_tab_sel == -1)
        is_basement_col = (active_sub_id == "col" and raw_tab_sel == -1 and _has_bm_p1)
        sel_s_idx = 0 if (is_ground_floor_slab or is_ground_dk_level or is_basement_col) else raw_tab_sel
        col_sel_idx = -1 if is_basement_col else sel_s_idx
        story = info.stories[sel_s_idx]
        col_story_lbl = _bm_lbl_p1 if is_basement_col else story.name
        slab_lvl_lbl = _dk_opt_lbl if is_ground_dk_level else ("Sàn Tầng 1" if is_ground_floor_slab else _fmt_slab_floor_name(sel_s_idx))

        if is_ground_dk_level and len(_sel_bar) >= 4:
            from core.geometry.beam_cad_sync import set_plinth_elevation_m
            _neck_h_dk = max(0.0, round(float(getattr(getattr(info, "soil", None), "foundation_neck_height_m", 1.0) or 0.0), 3))
            _cos_presets = [
                (0.0, "±0.000 m (Cos chân Tầng 1 — mặc định)"),
                (-0.05, "-0.050 m (Hạ 50mm lớp lát nền)"),
                (-0.10, "-0.100 m (Hạ 100mm dưới sàn nền)"),
                (-0.15, "-0.150 m"),
                (-0.20, "-0.200 m"),
                (-0.30, "-0.300 m"),
                (-0.50, "-0.500 m"),
            ]
            if _neck_h_dk > 0.05 and all(abs(-_neck_h_dk - v) > 1e-3 for v, _ in _cos_presets):
                _cos_presets.append((-_neck_h_dk, f"{-_neck_h_dk:+.3f} m (Bằng đỉnh móng -H_cổ)"))
            _cos_vals = [v for v, _ in _cos_presets]
            _cos_lbls = [lbl for _, lbl in _cos_presets] + ["✍️ Nhập cos tùy chỉnh..."]
            _def_c_idx = next((idx_c for idx_c, v in enumerate(_cos_vals) if abs(v - _dk_z_cur) <= 1e-3), len(_cos_vals))
            with _sel_bar[1]:
                _pick_cos = st.selectbox(
                    "✍️ Cos cao độ Đà kiềng:",
                    range(len(_cos_lbls)),
                    index=_def_c_idx,
                    format_func=lambda idx_c: _cos_lbls[idx_c],
                    key=f"p1_dk_cos_sel_{ver}",
                    help="Chọn cos cao độ đỉnh Đà kiềng (mặc định ±0.000 m bằng cos chân Tầng 1; tự đồng bộ với Phần ngầm, 3D & FEM).",
                )
                if _pick_cos < len(_cos_vals):
                    if abs(_cos_vals[_pick_cos] - _dk_z_cur) > 1e-4:
                        set_plinth_elevation_m(info, _cos_vals[_pick_cos])
                        _invalidate_prelim_cache()
                        st.session_state.layout_rev = lrev + 1
                        st.rerun()
                else:
                    _cus_z = float(st.number_input("✍️ Nhập cos ĐK (m):", min_value=-3.0, max_value=1.0, value=float(_dk_z_cur), step=0.05, format="%.3f", key=f"p1_dk_cos_num_{ver}", help="Nhập cos cao độ đỉnh Đà kiềng theo mét (ví dụ 0.000 hoặc -0.150)."))
                    if abs(_cus_z - _dk_z_cur) > 1e-4:
                        set_plinth_elevation_m(info, _cus_z)
                        _invalidate_prelim_cache()
                        st.session_state.layout_rev = lrev + 1
                        st.rerun()

        _cp_col_i = 2 if (is_ground_dk_level and len(_sel_bar) >= 4) else 1
        _act_col_i = 3 if (is_ground_dk_level and len(_sel_bar) >= 4) else 2
        with _sel_bar[_cp_col_i]:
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
        with _sel_bar[_act_col_i]:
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
                            src_col_lay = copy.deepcopy(info.get_story_column_layout(src_idx))
                            if is_basement_col:
                                info.basement.column_sections = copy.deepcopy(src_map)
                                info.basement.column_layout = src_col_lay
                            else:
                                story.column_sections = copy.deepcopy(src_map)
                                story.column_layout = src_col_lay
                            info.set_column_draw_confirmed(col_sel_idx, True)
                        elif active_sub_id == "beam" and (is_ground_dk_level or src_idx == -1):
                            from models.substructure_model import get_or_sync_substructure_config, save_substructure_config
                            _cfg_dk = get_or_sync_substructure_config(info)
                            if is_ground_dk_level and src_idx >= 0:
                                _src_bm = info.stories[src_idx].beams
                                _def_b = int(_src_bm[0].b_mm) if _src_bm else 200
                                _def_h = int(_src_bm[0].h_mm) if _src_bm else 350
                                _cfg_dk.default_plinth_b_mm, _cfg_dk.default_plinth_h_mm = _def_b, _def_h
                                for _pb in _cfg_dk.plinth_beams:
                                    _pb.b_mm, _pb.h_mm, _pb.enabled = _def_b, _def_h, True
                                save_substructure_config(info, _cfg_dk)
                                info.beam_draw_confirmed["-1"] = True
                            elif src_idx == -1:
                                for _bm_t in story.beams:
                                    _bm_t.b_mm = int(_cfg_dk.default_plinth_b_mm)
                                    _bm_t.h_mm = int(_cfg_dk.default_plinth_h_mm)
                                info.beam_draw_confirmed[str(sel_s_idx)] = True
                        elif src_idx >= 0:
                            src_s = info.stories[src_idx]
                            if active_sub_id == "beam":
                                story.beams = copy.deepcopy(src_s.beams)
                                info.beam_draw_confirmed[str(sel_s_idx)] = True
                            elif active_sub_id == "slab":
                                story.bay_modes = copy.deepcopy(src_s.bay_modes)
                                story.bay_thickness_mm = copy.deepcopy(src_s.bay_thickness_mm)
                                story.bay_loads = copy.deepcopy(src_s.bay_loads)
                                story.slab_partition_walls = copy.deepcopy(src_s.slab_partition_walls)
                                story.front_cantilever_m = src_s.front_cantilever_m
                                story.rear_cantilever_m = src_s.rear_cantilever_m
                                story.front_cantilever_h_mm = src_s.front_cantilever_h_mm
                                story.rear_cantilever_h_mm = src_s.rear_cantilever_h_mm
                                story.left_cantilever_m = float(getattr(src_s, "left_cantilever_m", 0.0) or 0.0)
                                story.right_cantilever_m = float(getattr(src_s, "right_cantilever_m", 0.0) or 0.0)
                                story.left_cantilever_h_mm = int(getattr(src_s, "left_cantilever_h_mm", info.preliminary.slab_h_mm) or info.preliminary.slab_h_mm)
                                story.right_cantilever_h_mm = int(getattr(src_s, "right_cantilever_h_mm", info.preliminary.slab_h_mm) or info.preliminary.slab_h_mm)
                                info.slab_draw_confirmed[str(sel_s_idx)] = True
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
                        if active_sub_id == "beam" and is_ground_dk_level:
                            from models.substructure_model import get_or_sync_substructure_config, save_substructure_config
                            _cfg_rs = get_or_sync_substructure_config(info)
                            _cfg_rs.plinth_elevation_m = 0.0
                            _cfg_rs.default_plinth_b_mm, _cfg_rs.default_plinth_h_mm = 200, 350
                            _cfg_rs.plinth_beams = [p for p in _cfg_rs.plinth_beams if not str(p.segment_id).startswith("DK-CAD-")]
                            for _pb in _cfg_rs.plinth_beams:
                                _pb.enabled, _pb.b_mm, _pb.h_mm, _pb.position_mode, _pb.z_m = True, 200, 350, "auto", 0.0
                            save_substructure_config(info, _cfg_rs)
                        elif active_sub_id == "beam":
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

    return {
        "sel_s_idx": sel_s_idx,
        "col_sel_idx": col_sel_idx,
        "story": story,
        "col_story_lbl": col_story_lbl,
        "slab_lvl_lbl": slab_lvl_lbl,
        "k_ecc": k_ecc,
        "is_ground_floor_slab": is_ground_floor_slab, "is_ground_dk_level": is_ground_dk_level,
        "is_basement_col": is_basement_col,
    }


def render_p1_right_preview_column(ctx: Dict[str, Any]) -> None:
    """Cột phải Bước 1: Mô hình 3D Sơ bộ / Mặt bằng & Mặt đứng 2D AutoCAD tương tác."""
    _ov_3d_flag_key = ctx["_ov_3d_flag_key"]
    _ov_3d_run_key = ctx["_ov_3d_run_key"]
    active_sub_id = ctx["active_sub_id"]
    ax = ctx["ax"]
    build_layered_plan_for_subtab = ctx["build_layered_plan_for_subtab"]
    calc_ground_slab_stats = ctx["calc_ground_slab_stats"]
    col_sel_idx = ctx["col_sel_idx"]
    col_story_lbl = ctx["col_story_lbl"]
    get_or_sync_ground_slab = ctx["get_or_sync_ground_slab"]
    info = ctx["info"]
    is_ground_floor_slab = ctx["is_ground_floor_slab"]
    plan_dark_bg = ctx["plan_dark_bg"]
    plot_col = ctx["plot_col"]
    plot_ground_slab_plan_2d = ctx["plot_ground_slab_plan_2d"]
    pv_bay_h = ctx["pv_bay_h"]
    pv_beam_dims = ctx["pv_beam_dims"]
    pv_cant_h = ctx["pv_cant_h"]
    pv_col_dims = ctx["pv_col_dims"]
    sel_s_idx = ctx["sel_s_idx"]
    slab_lvl_lbl = ctx["slab_lvl_lbl"]
    story = ctx["story"]
    ver = ctx["ver"]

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
                            on_click=_enable_ov_3d, help='Áp dụng và đồng bộ kết quả: Xác nhận vẽ mô hình 3D.',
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
                            on_click=_disable_ov_3d, help='Thực hiện thao tác: Ẩn mô hình 3D.',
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
                        only_drawn=True,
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
                _ov_dark_2d = st.checkbox(
                    "⬛ Nền đen chuẩn AutoCAD (bỏ tích để xem nền trắng in ấn)",
                    value=bool(st.session_state.get("plan_dark_bg", True)),
                    key=f"p1_ov_2d_plan_dark_{ver}",
                    help="Chuyển nhanh giữa nền đen Model Space AutoCAD (tương phản cao) và nền trắng phục vụ in hồ sơ.",
                )
                st.session_state.plan_dark_bg = bool(_ov_dark_2d)
                fig_ov_plan = plot_overview_plan_cad_2d(info, floor_key=sel_fl_key, height=600, dark_bg=_ov_dark_2d, only_drawn=True)
                st.plotly_chart(
                    fig_ov_plan,
                    width="stretch",
                    key=f"p1_ov_2d_plan_chart_{ver}_{sel_fl_key}_{int(_ov_dark_2d)}",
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
                _ov_dark_el = st.checkbox(
                    "⬛ Nền đen chuẩn AutoCAD (bỏ tích để xem nền trắng in ấn)",
                    value=bool(st.session_state.get("plan_dark_bg", True)),
                    key=f"p1_ov_2d_elev_dark_{ver}",
                    help="Chuyển nhanh giữa nền đen Model Space AutoCAD và nền trắng in ấn cho Mặt đứng 2D.",
                )
                st.session_state.plan_dark_bg = bool(_ov_dark_el)
                fig_ov_elev = plot_overview_elevation_cad_2d(info, cut_direction=ov_el_dir, axis_label=ov_el_ax, height=600, dark_bg=_ov_dark_el, only_drawn=True)
                st.plotly_chart(
                    fig_ov_elev,
                    width="stretch",
                    key=f"p1_ov_2d_elev_chart_{ver}_{ov_el_dir}_{ov_el_ax}_{int(_ov_dark_el)}",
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
                            "dark": plan_dark_bg,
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
                _plan_chart_key = f"layered_plan_slab_g1_{ver}_{int(plan_dark_bg)}"
            else:
                _sw_k = info.stairwell
                _fig_sig_payload = {
                    "sub": active_sub_id,
                    "ver": ver,
                    "dark": plan_dark_bg,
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
                    "col_lay": sorted((ax, r.get("role"), bool(r.get("active", True)), r.get("edge_x"), r.get("edge_y"), int(r.get("orientation_deg", 0) or 0)) for ax, r in info.get_story_column_layout(col_sel_idx if active_sub_id == "col" else sel_s_idx).items()),
                    "draw_flags": (bool(info.is_column_draw_confirmed(col_sel_idx)), bool(info.beam_draw_confirmed.get(str(sel_s_idx), False)), bool(info.slab_draw_confirmed.get(str(sel_s_idx), False))),
                    "live_pv": st.session_state.get(f"_p1_live_preview_{active_sub_id}") if active_sub_id in ("col", "beam", "slab") else None,
                    "ev_in": (bool(info.elevator.enabled), bool(info.elevator.inside_stair_u3), round(float(info.elevator.shaft_w_m), 2), round(float(info.elevator.shaft_l_m), 2)),
                    "bms": [(b.beam_id, b.label, b.beam_type, getattr(b, "position_role", ""), b.active, b.b_mm, b.h_mm, b.x1_m, b.y1_m, b.x2_m, b.y2_m) for b in story.beams],
                    "modes": sorted((story.bay_modes or {}).items()),
                    "fc": float(story.front_cantilever_m),
                    "rc": float(story.rear_cantilever_m),
                    "lc": float(getattr(story, "left_cantilever_m", 0.0) or 0.0),
                    "rgc": float(getattr(story, "right_cantilever_m", 0.0) or 0.0),
                    "ops": list(getattr(story, "slab_openings", None) or []),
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
                            story_index=(col_sel_idx if active_sub_id == "col" else sel_s_idx),
                            subtab_id=active_sub_id,
                            floor_label=col_story_lbl if active_sub_id == "col" else slab_lvl_lbl,
                            pv_beam_dims=pv_beam_dims,
                            pv_col_dims=pv_col_dims,
                            pv_bay_h=pv_bay_h,
                            pv_cant_h=pv_cant_h,
                            highlight_stairwell=False,
                            height=580,
                            show_cols=(bool(info.is_column_draw_confirmed(col_sel_idx)) if active_sub_id == "col" else True),
                            show_beams=(bool(info.beam_draw_confirmed.get(str(sel_s_idx), False)) if active_sub_id == "beam" else True),
                            show_slabs=(bool(info.slab_draw_confirmed.get(str(sel_s_idx), False)) if active_sub_id == "slab" else True),
                            live_preview=(
                                st.session_state.get(f"_p1_live_preview_{active_sub_id}")
                                if active_sub_id in ("col", "beam", "slab")
                                else None
                            ),
                        ),
                    )
                    if len(_fig_cache) >= 24:
                        _fig_cache.pop(next(iter(_fig_cache)))
                    _fig_cache[_f_key] = fig_layered
                _plan_chart_key = f"layered_plan_{active_sub_id}_{ver}_{col_sel_idx if active_sub_id == 'col' else sel_s_idx}_{int(plan_dark_bg)}"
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
                _n_act_c = len(info.get_active_column_axes(story_index=col_sel_idx))
                st.info(f"🤖 **Đợt cột {col_story_lbl}:** Chiều cao tầng H = **{story.height_m} m** • Số cột đang vẽ = **{_n_act_c} / {len(info.grid.x_labels) * len(info.grid.y_labels)} trục**.")
