"""Sub-tab Cột Bước 1: Bố trí & vẽ cột độc lập từng tầng, phát hiện cột lơ lửng & Xem sáng trước khi Xác nhận."""

from __future__ import annotations

import copy
from typing import Any, Dict, List, Tuple

import pandas as pd
import streamlit as st

from core.design.preliminary_sizing import DetailedPreliminaryElement
from core.geometry.layout_resolver import (
    COLUMN_EDGE_ALIGN_OPTIONS,
    COLUMN_ORIENT_OPTIONS,
    COLUMN_ROLE_INNER,
    COLUMN_ROLE_OPTIONS,
    infer_edges_for_role,
    resolve_explicit_edge_align,
    sync_story_column_layout,
)
from models.project_model import PlantedColumnConfig, ProjectInfo, get_story_slab_level_name, make_column_axis_id
from ui.components.p1_prelim_helpers import (
    _build_str_options,
    _invalidate_prelim_cache,
    _match_col_prelim_el,
    _parse_int_opt,
)
from ui.components.step4_failure_advisor import invalidate_all_design_runs_for_recalc
from ui.ui_helpers import evaluate_size_status


def _editor_has_user_interaction(editor_key: str) -> bool:
    st_val = st.session_state.get(editor_key)
    if not isinstance(st_val, dict):
        return False
    return bool(st_val.get("edited_rows") or st_val.get("added_rows") or st_val.get("deleted_rows"))


def render_p1_column_subtab(ctx: Dict[str, Any]) -> bool:
    """Hiển thị toàn bộ Sub-tab Cột (vẽ riêng từng tầng, xem sáng trực tiếp, cảnh báo cột lơ lửng & cột cấy)."""
    info: ProjectInfo = ctx["info"]
    ver: int = ctx["ver"]
    lrev: int = ctx["lrev"]
    prev_rev: int = ctx["prev_rev"]
    col_sel_idx: int = ctx["col_sel_idx"]
    col_story_lbl: str = ctx["col_story_lbl"]
    draft: Dict[str, Tuple[int, int]] = ctx["draft"]
    story_col_els: List[DetailedPreliminaryElement] = ctx["story_col_els"]
    sug = ctx["sug"]
    any_draft_changed = False

    cmap_story = sync_story_column_layout(info, col_sel_idx)
    col_is_drawn = info.is_column_draw_confirmed(story_index=col_sel_idx)

    st.markdown(
        f"**1. Bảng vẽ Cột riêng cho Đợt cột {col_story_lbl}** "
        "*(mỗi tầng tùy biến độc lập — có thể bỏ bớt cột ở Sân thượng/Tum mà không nhảy các tầng dưới)*"
    )

    col_draw_rows = []
    ordered_axes = [
        make_column_axis_id(xl, yl)
        for xl in info.grid.x_labels
        for yl in info.grid.y_labels
    ]
    for ax in ordered_axes:
        rec = cmap_story[ax]
        role_r = str(rec.get("role", COLUMN_ROLE_INNER))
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

    ed_key = f"uni_col_draw_ed_{ver}_{col_sel_idx}_{lrev}"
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
                help="Tích chọn để vẽ và tính toán cột tại tầng đang chọn; bỏ tích để bỏ cột riêng tầng này (ví dụ Sân thượng)."
            ),
        },
        key=ed_key,
    )

    pv_tgl_key = f"p1_pv_col_active_{ver}_{col_sel_idx}"
    has_ed_inter = _editor_has_user_interaction(ed_key)
    if has_ed_inter and not col_is_drawn:
        st.session_state[pv_tgl_key] = True

    if not col_is_drawn:
        pv_on = st.checkbox(
            "💡 Hiện sáng trực tiếp các cột đang đánh dấu trên bản vẽ (trước khi nhấn Xác nhận vẽ)",
            value=bool(st.session_state.get(pv_tgl_key, False)),
            key=f"chk_{pv_tgl_key}",
            help="Khi tích chọn (hoặc khi bạn click sửa trực tiếp trong bảng vẽ trên), bản vẽ 2D bên phải sẽ chiếu sáng nổi đúng các cột đang đánh dấu để đối chiếu vị trí trước khi bấm Xác nhận.",
        )
        st.session_state[pv_tgl_key] = bool(pv_on)
    else:
        pv_on = False

    xs_g = list(info.grid.x_coords_m)
    ys_g = list(info.grid.y_coords_m)
    nx_g, ny_g = len(xs_g), len(ys_g)
    live_col_map: Dict[str, Dict[str, Any]] = {}
    for _, r in edited_col_draw.iterrows():
        ax_k = str(r["🤖 Trục"])
        if ax_k not in cmap_story:
            continue
        new_role = str(r["✍️ Vị trí cột"])
        if new_role not in COLUMN_ROLE_OPTIONS:
            new_role = COLUMN_ROLE_INNER
        new_e_al = str(r["✍️ Hướng ép biên"])
        new_ori_deg = 90 if "90°" in str(r["✍️ Phương cột"]) else 0
        exp_pair = resolve_explicit_edge_align(new_e_al)
        if exp_pair is not None:
            ex, ey = exp_pair
        else:
            ex, ey = infer_edges_for_role(new_role, cmap_story[ax_k]["ix"], cmap_story[ax_k]["iy"], nx_g, ny_g, xs_g, ys_g)
        live_col_map[ax_k] = {
            **cmap_story[ax_k],
            "role": new_role,
            "edge_align": new_e_al,
            "orientation_deg": new_ori_deg,
            "edge_x": ex,
            "edge_y": ey,
            "active": bool(r["✍️ Vẽ cột"]),
        }
    st.session_state["_p1_live_preview_col"] = {
        "story_idx": col_sel_idx,
        "enabled": bool((not col_is_drawn) and (pv_on or has_ed_inter)),
        "live_map": live_col_map,
    }

    _cbtn1, _cbtn2 = st.columns([1.35, 1.0], gap="small")
    with _cbtn1:
        _do_col_one = st.button(
            f"✅ Xác nhận vẽ cột {col_story_lbl}",
            type="primary",
            width="stretch",
            key=f"btn_confirm_draw_col_{ver}_{col_sel_idx}",
            help="Lưu bố trí cột (vị trí ép biên, xoay 0°/90°, bật/tắt) RIÊNG cho tầng đang chọn mà không làm thay đổi các tầng khác.",
        )
    with _cbtn2:
        _do_col_all = st.button(
            "📋 Áp bố trí cho mọi tầng",
            width="stretch",
            key=f"btn_confirm_draw_col_all_{ver}_{col_sel_idx}",
            help="Chủ động sao chép bố trí cột từ bảng trên áp dụng cho toàn bộ các tầng (gồm cả Tầng hầm nếu có) và xác nhận vẽ đồng loạt.",
        )

    if _do_col_one or _do_col_all:
        n_checked = sum(1 for rec in live_col_map.values() if rec["active"])
        if n_checked == 0:
            st.error("❌ Phải chọn vẽ ít nhất 1 cột ở tầng này!")
        else:
            for ax_k, lrec in live_col_map.items():
                cmap_story[ax_k] = copy.deepcopy(lrec)
                if resolve_explicit_edge_align(lrec["edge_align"]) is not None:
                    cmap_story[ax_k]["custom_edges"] = True
                else:
                    cmap_story[ax_k].pop("custom_edges", None)
            info.set_column_draw_confirmed(col_sel_idx, True)

            has_bm = bool(getattr(info, "basement", None) is not None and info.basement.enabled)
            if (col_sel_idx == 0 and not has_bm) or (col_sel_idx == -1 and has_bm):
                info.column_layout = copy.deepcopy(cmap_story)

            if _do_col_all:
                info.column_layout = copy.deepcopy(cmap_story)
                if has_bm:
                    info.basement.column_layout = copy.deepcopy(cmap_story)
                    info.set_column_draw_confirmed(-1, True)
                for _si_c, _st_c in enumerate(info.stories):
                    _st_c.column_layout = copy.deepcopy(cmap_story)
                    info.set_column_draw_confirmed(_si_c, True)

            st.session_state[pv_tgl_key] = False
            _invalidate_prelim_cache()
            st.session_state.layout_rev = lrev + 1
            st.session_state.prelim_reset_rev += 1
            st.rerun()

    floating_list = info.find_floating_columns()
    if floating_list:
        fl_txt = ", ".join(f"**{x['axis_id']}** ({x['upper_story_name']} có cột nhưng {x['lower_story_name']} bỏ cột)" for x in floating_list[:5])
        st.warning(
            f"⚠️ **Phát hiện {len(floating_list)} vị trí cột không liên tục xuống dưới (cột lơ lửng):** {fl_txt}. "
            "Nếu đây là cột kết thúc ở tầng dưới, hãy bỏ cột luôn ở tầng trên; hoặc khai báo thành **Cột cấy trên Dầm chuyển** bên dưới để truyền tải đúng trong FEM!"
        )

    with st.expander("📝 Thuyết minh Định vị Cột lệch biên & Xoay tiết diện (TCVN 5574:2018)", expanded=False):
        from utils.calc_notes import build_column_eccentric_layout_memo

        st.markdown(build_column_eccentric_layout_memo(info))

    st.divider()
    st.markdown(f"**2. Bảng Sơ bộ Kích thước Cột — Đợt cột {col_story_lbl} (chỉ gồm các cột đã xác nhận vẽ của tầng này)**")
    if not col_is_drawn:
        st.info(
            f"📌 Nhấn nút **✅ Xác nhận vẽ cột {col_story_lbl}** ở trên để khóa bố trí cột tầng này và nạp bảng sơ bộ kích thước bên dưới."
        )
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
                if not info.is_column_active(ax, story_index=col_sel_idx):
                    continue
                el_c = _match_col_prelim_el(ax, col_sel_idx, story_col_els)
                if el_c is None:
                    continue
                col_el_list.append((ax, el_c))
                ch_b, ch_h = draft[el_c.uid]
                role_lbl = cmap_story.get(ax, {}).get("role", el_c.sub_type)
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
                if qc3.button("⚡ Gán cột tầng này", width="stretch", key=f"qc_ap_{ver}_{col_sel_idx}", help='Thực hiện thao tác: Gán cột tầng này.'):
                    for _, el_c in col_el_list:
                        draft[el_c.uid] = (int(qc_b), int(qc_h))
                    st.session_state.prelim_reset_rev += 1
                    st.rerun()
                qc4.markdown("<div style='height: 28px;'></div>", unsafe_allow_html=True)
                if qc4.button("🔄 Về đề xuất tầng", width="stretch", key=f"qc_rs_{ver}_{col_sel_idx}", help='Thực hiện thao tác: Về đề xuất tầng.'):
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

    if len(info.stories) >= 2:
        pcs = info.planted_columns
        with st.expander(f"🏗️ Cột cấy / Dầm chuyển (bắt đầu từ Tầng 2+) — Đang có {len(pcs)} cột cấy", expanded=False):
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

            if st.button("➕ Thêm Cột cấy trên Dầm chuyển", width="stretch", key=f"pc_btn_add_{ver}", help='Thực hiện chức năng: Thêm Cột cấy trên Dầm chuyển.'):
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
                        if st.button("🗑️ Xóa", key=f"pc_del_{ver}_{idx_pc}", width="stretch", help='Thực hiện thao tác: Xóa (kiểm tra lại thông số sau khi thay đổi).'):
                            pcs.pop(idx_pc)
                            _invalidate_prelim_cache()
                            invalidate_all_design_runs_for_recalc(st.session_state, clear_p1_widgets=False)
                            st.rerun()

    return any_draft_changed
