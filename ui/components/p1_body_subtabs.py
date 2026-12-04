"""Các sub-tab nhập liệu & bảng vẽ phần thân Bước 1 (Dầm, Sàn, Cột, Cầu thang & Thang máy)."""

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
from ui.components.p1_geotech_foundation import _render_foundation_workspace
from ui.components.p1_guides_materials import _render_k_factor_guide_body, _render_materials_section
from ui.components.p1_prelim_helpers import _build_str_options, _el_matches_story, _get_cached_prelim_report, _invalidate_prelim_cache, _match_bay_prelim_el, _match_beam_prelim_el, _match_cant_prelim_el, _match_col_prelim_el, _parse_int_opt, _render_prelim_category_tab

_fragment = getattr(st, "fragment", lambda fn: fn)
_PLOTLY_CFG = {"scrollZoom": True, "doubleClick": "reset", "displayModeBar": "hover", "displaylogo": False}


def _render_p1_body_subtabs(ctx: Dict[str, Any]) -> bool:
    """Hiển thị 4 sub-tab phần thân (Dầm, Sàn & Ban công, Cột, Cầu thang & Thang máy) trong Bước 1."""
    active_sub = ctx["active_sub"]
    bay_choices = ctx["bay_choices"]
    col_sel_idx = ctx["col_sel_idx"]
    col_story_lbl = ctx["col_story_lbl"]
    draft = ctx["draft"]
    info = ctx["info"]
    is_ground_floor_slab = ctx["is_ground_floor_slab"]
    lrev = ctx["lrev"]
    lx = ctx["lx"]
    ly = ctx["ly"]
    prev_rev = ctx["prev_rev"]
    render_ground_slab_editor = ctx["render_ground_slab_editor"]
    sel_s_idx = ctx["sel_s_idx"]
    slab_lvl_lbl = ctx["slab_lvl_lbl"]
    story = ctx["story"]
    story_beam_els = ctx["story_beam_els"]
    story_col_els = ctx["story_col_els"]
    story_slab_els = ctx["story_slab_els"]
    sub_opts = ctx["sub_opts"]
    sug = ctx["sug"]
    ver = ctx["ver"]
    any_draft_changed = False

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

        _bc_btn1, _bc_btn2 = st.columns([1.35, 1.0], gap="small")
        with _bc_btn1:
            _do_bm_one = st.button(
                "✅ Xác nhận vẽ dầm tầng này",
                type="primary",
                width="stretch",
                key=f"btn_confirm_draw_beam_{ver}_{sel_s_idx}",
                help="Lưu bố trí dầm (Dầm biên/Dầm giữa, bật/tắt) cho tầng đang chọn và tự động sơ bộ kích thước bên dưới (tự nhận nhịp vượt nếu có bỏ cột giữa).",
            )
        with _bc_btn2:
            _do_bm_all = st.button(
                "📋 Áp quy tắc cho mọi tầng",
                width="stretch",
                key=f"btn_confirm_draw_beam_all_{ver}_{sel_s_idx}",
                help="Áp dụng đồng loạt bố trí dầm lưới (bật/tắt & Dầm biên/Dầm giữa) từ bảng trên cho tất cả các tầng Tầng 2 → Tầng Mái và xác nhận vẽ toàn bộ.",
            )
        if _do_bm_one or _do_bm_all:
            b_by_id = {b.beam_id: b for b in story.beams}
            grid_rules = {}
            for _, row in edited_beam_draw.iterrows():
                bid = str(row["🤖 ID"])
                bm = b_by_id.get(bid)
                if bm is None:
                    continue
                bm.label = str(row["✍️ Ký hiệu"]).strip() or bm.label
                bm.beam_type = str(row["✍️ Loại KC"])
                bm.position_role = str(row["✍️ Vị trí"])
                bm.active = bool(row["✍️ Vẽ dầm"])
                if not bm.is_secondary:
                    grid_rules[bid] = (bm.beam_type, bm.position_role, bm.active)
            info.beam_draw_confirmed[str(sel_s_idx)] = True
            if _do_bm_all:
                for _si_b, _st_b in enumerate(info.stories):
                    for _bm_b in _st_b.beams:
                        if not _bm_b.is_secondary and _bm_b.beam_id in grid_rules:
                            _bm_b.beam_type, _bm_b.position_role, _bm_b.active = grid_rules[_bm_b.beam_id]
                    info.beam_draw_confirmed[str(_si_b)] = True
            _invalidate_prelim_cache()
            st.session_state.layout_rev = lrev + 1
            st.session_state.prelim_reset_rev += 1
            st.rerun()

        with st.expander("📝 Thuyết minh Căn biên Dầm & Sơ bộ Dầm vượt nhịp (TCVN 5574:2018)", expanded=False):
            from utils.calc_notes import build_beam_span_and_cantilever_memo

            st.markdown(build_beam_span_and_cantilever_memo(info))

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
        slab_draw_rows.append(
            {
                "🤖 Mã ô": "BC-LEFT",
                "🤖 Vị trí / KT": f"Ban công hông trái — Lô góc (ngoài trục {info.grid.x_labels[0]})",
                "✍️ Loại ô": "Ban công",
                "✍️ Vươn BC (m)": round(float(getattr(story, "left_cantilever_m", 0.0) or 0.0), 2),
                "✍️ Vẽ sàn": (float(getattr(story, "left_cantilever_m", 0.0) or 0.0) > 0.01),
            }
        )
        slab_draw_rows.append(
            {
                "🤖 Mã ô": "BC-RIGHT",
                "🤖 Vị trí / KT": f"Ban công hông phải — Lô góc (ngoài trục {info.grid.x_labels[-1]})",
                "✍️ Loại ô": "Ban công",
                "✍️ Vươn BC (m)": round(float(getattr(story, "right_cantilever_m", 0.0) or 0.0), 2),
                "✍️ Vẽ sàn": (float(getattr(story, "right_cantilever_m", 0.0) or 0.0) > 0.01),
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

        _sc_b1, _sc_b2 = st.columns([1.35, 1.0], gap="small")
        with _sc_b1:
            _do_sl_one = st.button(
                "✅ Xác nhận vẽ sàn tầng này",
                type="primary",
                width="stretch",
                key=f"btn_confirm_draw_slab_{ver}_{sel_s_idx}",
                help="Lưu bố trí các ô sàn và ban công 4 phía (Trước/Sau/Trái/Phải) cho tầng đang chọn rồi tự động sơ bộ chiều dày theo TCVN 5574:2018.",
            )
        with _sc_b2:
            _do_sl_all = st.button(
                "📋 Áp bố trí cho mọi tầng",
                width="stretch",
                key=f"btn_confirm_draw_slab_all_{ver}_{sel_s_idx}",
                help="Sao chép nhanh bố trí ô sàn & ban công 4 phía cho tất cả các tầng Tầng 2 → Tầng Mái và xác nhận vẽ đồng loạt.",
            )
        if _do_sl_one or _do_sl_all:
            for _, r in edited_slab_draw.iterrows():
                k_bay = str(r["🤖 Mã ô"])
                is_draw = bool(r["✍️ Vẽ sàn"])
                v_bc = float(r["✍️ Vươn BC (m)"]) if pd.notna(r["✍️ Vươn BC (m)"]) else 0.0
                val_bc = round(max(0.9, v_bc) if (is_draw and v_bc <= 0.01) else (v_bc if is_draw else 0.0), 2)
                if k_bay == "BC-FRONT":
                    story.front_cantilever_m = val_bc
                elif k_bay == "BC-REAR":
                    story.rear_cantilever_m = val_bc
                elif k_bay == "BC-LEFT":
                    story.left_cantilever_m = val_bc
                elif k_bay == "BC-RIGHT":
                    story.right_cantilever_m = val_bc
                else:
                    if not is_draw:
                        story.bay_modes[k_bay] = "Trống"
                    else:
                        raw_m = str(r["✍️ Loại ô"])
                        if raw_m not in ("Sàn chính", "Sân thượng", "Cầu thang"):
                            raw_m = "Sân thượng" if story.is_roof else "Sàn chính"
                        story.bay_modes[k_bay] = raw_m
            info.slab_draw_confirmed[str(sel_s_idx)] = True
            if _do_sl_all:
                for _si_s, _st_s in enumerate(info.stories):
                    _st_s.bay_modes = dict(story.bay_modes)
                    _st_s.front_cantilever_m = float(story.front_cantilever_m)
                    _st_s.rear_cantilever_m = float(story.rear_cantilever_m)
                    _st_s.left_cantilever_m = float(getattr(story, "left_cantilever_m", 0.0) or 0.0)
                    _st_s.right_cantilever_m = float(getattr(story, "right_cantilever_m", 0.0) or 0.0)
                    info.slab_draw_confirmed[str(_si_s)] = True
            _invalidate_prelim_cache()
            st.session_state.layout_rev = lrev + 1
            st.session_state.prelim_reset_rev += 1
            st.rerun()

        with st.expander("🕳️ Khai báo Lỗ mở Giếng trời / Thông tầng 1 phần ô (tùy chọn)", expanded=False):
            st.caption("Khai báo lỗ mở nhỏ hơn 1 ô lưới (giếng trời, hộp kỹ thuật) để trừ diện tích sàn thực tế & kiểm tra thép gia cường mép 2Ø12 (TCVN 5574:2018).")
            _ops_list = getattr(story, "slab_openings", None) or []
            _op1, _op2, _op3 = st.columns([1.4, 0.85, 0.85], gap="small")
            with _op1:
                _op_bay_i = st.selectbox(
                    "✍️ Ô sàn chứa lỗ mở:",
                    range(len(bay_choices)),
                    format_func=lambda i: bay_choices[i][2],
                    key=f"op_bay_{ver}_{sel_s_idx}",
                    help="Chọn ô sàn chứa giếng trời hoặc thông tầng cục bộ (tự trừ diện tích khi tính tổng diện tích sàn thực).",
                )
            with _op2:
                _op_w = float(st.number_input("✍️ Rộng X (m)", 0.3, 4.0, 1.0, 0.1, key=f"op_w_{ver}_{sel_s_idx}", help="Bề rộng lỗ mở giếng trời theo phương X (m); nếu > 1.0 m cần kiểm tra thép gia cường mép 2Ø12–2Ø14 theo TCVN 5574:2018."))
            with _op3:
                _op_l = float(st.number_input("✍️ Dài Y (m)", 0.3, 4.0, 1.2, 0.1, key=f"op_l_{ver}_{sel_s_idx}", help="Chiều dài lỗ mở giếng trời theo phương Y (m)."))
            _ob1, _ob2 = st.columns(2, gap="small")
            with _ob1:
                if st.button("➕ Thêm lỗ mở giếng trời", width="stretch", key=f"btn_add_op_{ver}_{sel_s_idx}"):
                    _bix_o, _biy_o, _ = bay_choices[_op_bay_i]
                    story.slab_openings.append({"bay_key": f"{_bix_o}-{_biy_o}", "width_m": round(_op_w, 2), "length_m": round(_op_l, 2), "name": f"GT-{len(_ops_list)+1}"})
                    _invalidate_prelim_cache()
                    st.rerun()
            with _ob2:
                if _ops_list and st.button("🗑️ Xóa lỗ mở gần nhất", width="stretch", key=f"btn_del_op_{ver}_{sel_s_idx}"):
                    story.slab_openings.pop()
                    _invalidate_prelim_cache()
                    st.rerun()
            if _ops_list:
                st.caption("Danh sách lỗ mở tầng này: " + ", ".join(f"{o.get('name','GT')} ô {o.get('bay_key')} ({o.get('width_m')}×{o.get('length_m')}m)" for o in _ops_list))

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
            COLUMN_EDGE_ALIGN_OPTIONS,
            COLUMN_ORIENT_OPTIONS,
            COLUMN_ROLE_CORNER,
            COLUMN_ROLE_EDGE,
            COLUMN_ROLE_INNER,
            COLUMN_ROLE_OPTIONS,
            infer_edges_for_role,
            resolve_explicit_edge_align,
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
            ori_lbl = COLUMN_ORIENT_OPTIONS[1] if int(rec.get("orientation_deg", 0) or 0) == 90 else COLUMN_ORIENT_OPTIONS[0]
            e_al_lbl = str(rec.get("edge_align", "Tự động") or "Tự động")
            if e_al_lbl not in COLUMN_EDGE_ALIGN_OPTIONS:
                e_al_lbl = "Tự động"
            col_draw_rows.append(
                {
                    "🤖 Trục": ax,
                    "✍️ Vị trí cột": role_r,
                    "✍️ Hướng ép biên": e_al_lbl,
                    "✍️ Phương cột": ori_lbl,
                    "✍️ Vẽ cột": bool(rec.get("active", True)),
                }
            )

        edited_col_draw = st.data_editor(
            pd.DataFrame(col_draw_rows),
            width="stretch",
            hide_index=True,
            disabled=["🤖 Trục"],
            column_config={
                "✍️ Vị trí cột": st.column_config.SelectboxColumn(
                    options=COLUMN_ROLE_OPTIONS,
                    required=True,
                    help="Cột góc: căn biên 2 trục; Cột biên: căn biên 1 trục; Cột giữa: đồng tâm trục (ảnh hưởng trực tiếp độ lệch tâm móng TCVN 9362).",
                ),
                "✍️ Hướng ép biên": st.column_config.SelectboxColumn(
                    options=COLUMN_EDGE_ALIGN_OPTIONS,
                    required=True,
                    help="Chọn 'Tự động' theo vị trí biên lưới hoặc chỉ định rõ ép mép cột vào phía nào (phục vụ mặt bằng chữ L, giật cấp).",
                ),
                "✍️ Phương cột": st.column_config.SelectboxColumn(
                    options=COLUMN_ORIENT_OPTIONS,
                    required=True,
                    help="Xoay tiết diện cột 0° (cạnh dài h dọc trục X chống gió ngang) hoặc 90° (cạnh dài h dọc trục Y giấu cột trong tường biên).",
                ),
                "✍️ Vẽ cột": st.column_config.CheckboxColumn(
                    help="Tích chọn để vẽ và tính toán cột này trong FEM, Thiết kế thép, Móng & BOQ; bỏ tích sẽ bỏ hoàn toàn cột và móng tại trục này."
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
                    new_e_al = str(r["✍️ Hướng ép biên"])
                    new_ori_deg = 90 if "90°" in str(r["✍️ Phương cột"]) else 0
                    exp_pair = resolve_explicit_edge_align(new_e_al)
                    if exp_pair is not None:
                        ex, ey = exp_pair
                        cmap[ax_k]["custom_edges"] = True
                    else:
                        ex, ey = infer_edges_for_role(
                            new_role, cmap[ax_k]["ix"], cmap[ax_k]["iy"], nx_g, ny_g, xs_g, ys_g
                        )
                        cmap[ax_k].pop("custom_edges", None)
                    cmap[ax_k]["role"] = new_role
                    cmap[ax_k]["edge_align"] = new_e_al
                    cmap[ax_k]["orientation_deg"] = new_ori_deg
                    cmap[ax_k]["edge_x"] = ex
                    cmap[ax_k]["edge_y"] = ey
                    cmap[ax_k]["active"] = bool(r["✍️ Vẽ cột"])
                info.column_draw_confirmed = True
                _invalidate_prelim_cache()
                st.session_state.layout_rev = lrev + 1
                st.session_state.prelim_reset_rev += 1
                st.rerun()

        with st.expander("📝 Thuyết minh Định vị Cột lệch biên & Xoay tiết diện (TCVN 5574:2018)", expanded=False):
            from utils.calc_notes import build_column_eccentric_layout_memo

            st.markdown(build_column_eccentric_layout_memo(info))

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
            if sw.stair_type_code in ("3_ve_chu_U_2cn_chia_bac", "3_ve_chu_U_1cn_chia_bac"):
                wc1, wc2 = st.columns(2, gap="small")
                with wc1:
                    sw.winder_steps_per_landing = int(
                        st.selectbox(
                            "✍️ Số bậc chéo mỗi chiếu nghỉ:",
                            [2, 3],
                            index=0 if int(getattr(sw, "winder_steps_per_landing", 2) or 2) == 2 else 1,
                            key=f"sw_wsteps_{ver}_{p1_sw_rev}",
                            help="Số bậc chia chéo trên mỗi chiếu nghỉ (2 bậc chéo 45° dễ bước hơn; 3 bậc tiết kiệm chiều dài thang nhưng tăng độ dốc góc trong theo TCVN 13967).",
                        )
                    )
                with wc2:
                    if sw.stair_type_code == "3_ve_chu_U_1cn_chia_bac":
                        wpos_opts = ["Dưới", "Trên"]
                        cur_wp = str(getattr(sw, "winder_landing_pos", "Dưới") or "Dưới")
                        sw.winder_landing_pos = st.selectbox(
                            "✍️ Chiếu nghỉ chia bậc đặt ở:",
                            wpos_opts,
                            index=wpos_opts.index(cur_wp) if cur_wp in wpos_opts else 0,
                            key=f"sw_wpos_{ver}_{p1_sw_rev}",
                            help="Chọn chiếu nghỉ chia bậc nằm ở góc dưới (giữa vế 1–vế 2) hay góc trên (giữa vế 2–vế 3); chiếu nghỉ còn lại giữ phẳng và bố trí DCN.",
                        )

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
                    evb1, evb2 = st.columns([1.4, 1.0], gap="small")
                    with evb1:
                        cur_ev_bay = next((i for i, (ix, iy, _) in enumerate(bay_choices) if ix == ev.bay_ix and iy == ev.bay_iy), 0)
                        sel_ev_bay = st.selectbox("✍️ Ô lưới đặt giếng thang máy:", range(len(bay_choices)), index=cur_ev_bay, format_func=lambda i: bay_choices[i][2], key=f"ev_bay_{ver}_{p1_sw_rev}", help="Chọn ô lưới trục chứa giếng thang máy khi không đặt lồng trong lòng cầu thang bộ.")
                        ev.bay_ix, ev.bay_iy, _ = bay_choices[sel_ev_bay]
                    with evb2:
                        ev_anc_opts = ["Giữa ô", "Trái", "Phải", "Trước", "Sau"]
                        cur_ev_anc = str(getattr(ev, "anchor", "Giữa ô") or "Giữa ô")
                        ev.anchor = st.selectbox(
                            "✍️ Vị trí neo giếng trong ô:",
                            ev_anc_opts,
                            index=ev_anc_opts.index(cur_ev_anc) if cur_ev_anc in ev_anc_opts else 0,
                            key=f"ev_anc_{ver}_{p1_sw_rev}",
                            help="Chọn áp sát giếng thang máy vào biên trái/phải/trước/sau hay giữa ô lưới (ảnh hưởng đến vị trí trừ sàn BOQ và mô hình 3D).",
                        )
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


    return any_draft_changed
