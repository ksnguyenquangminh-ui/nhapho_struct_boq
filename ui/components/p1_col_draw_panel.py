"""Sub-tab Cột Bước 1 (Đợt 90C -> 94): Bảng gộp sơ bộ (3 kiểu định vị Cột biên / Cột giữa / Cột tự do) → Khung CAD Tương tác → Chốt/Sửa & Bảng Cột Đã Chốt."""

from __future__ import annotations

import copy
from typing import Any, Dict, List, Tuple

import pandas as pd
import streamlit as st

from core.design.preliminary_sizing import DetailedPreliminaryElement
from core.geometry.cad_story_scope import EDIT_SCOPE_LABELS, propagate_column_commit_by_scope
from core.geometry.column_cad_sync import (
    COLUMN_PLACEMENT_MODES,
    apply_story_column_cad_commit,
    build_confirmed_story_column_rows,
    build_story_column_cad_payload,
    compute_outer_boundary_snap,
    evaluate_column_size_warning,
    get_story_custom_columns,
    infer_column_placement_mode,
    sync_cad_planted_columns_to_project,
)
from core.geometry.layout_resolver import (
    COLUMN_ORIENT_OPTIONS,
    COLUMN_ROLE_CORNER,
    COLUMN_ROLE_EDGE,
    COLUMN_ROLE_INNER,
    sync_story_column_layout,
)
from models.project_model import ProjectInfo, make_column_axis_id
from ui.components.p1_prelim_helpers import (
    _build_str_options,
    _invalidate_prelim_cache,
    _match_col_prelim_el,
    _parse_int_opt,
)
from ui.components.struct_cad_editor import render_struct_column_cad_editor


def _get_story_col_container(info: ProjectInfo, col_sel_idx: int) -> Any:
    if col_sel_idx == -1:
        return getattr(info, "basement", None)
    if 0 <= col_sel_idx < len(info.stories):
        return info.stories[col_sel_idx]
    return info.stories[0] if info.stories else None


def render_p1_column_subtab(ctx: Dict[str, Any]) -> bool:
    """Hiển thị Sub-tab Cột toàn chiều rộng: Bảng gộp khởi tạo (trên) → Khung CAD Tương tác (giữa) → Bảng Cột Đã Chốt (dưới)."""
    info: ProjectInfo = ctx["info"]
    ver: int = ctx["ver"]
    lrev: int = ctx["lrev"]
    prev_rev: int = ctx["prev_rev"]
    col_sel_idx: int = ctx["col_sel_idx"]
    col_story_lbl: str = ctx["col_story_lbl"]
    draft: Dict[str, Tuple[int, int]] = ctx["draft"]
    story_col_els: List[DetailedPreliminaryElement] = ctx["story_col_els"]
    sug = ctx["sug"]
    plan_dark_bg: bool = bool(ctx.get("plan_dark_bg", st.session_state.get("plan_dark_bg", True)))

    cmap_story = sync_story_column_layout(info, col_sel_idx)
    cont_story = _get_story_col_container(info, col_sel_idx)
    col_is_drawn = info.is_column_draw_confirmed(story_index=col_sel_idx)
    col_is_locked = info.is_column_cad_locked(story_index=col_sel_idx)

    ordered_axes = [
        make_column_axis_id(xl, yl)
        for xl in info.grid.x_labels
        for yl in info.grid.y_labels
    ]
    el_by_ax: Dict[str, DetailedPreliminaryElement] = {}
    for ax in ordered_axes:
        el_c = _match_col_prelim_el(ax, col_sel_idx, story_col_els)
        if el_c is not None:
            el_by_ax[ax] = el_c

    extra_cb = [el.rec_b_mm for el in story_col_els] + [draft[el.uid][0] for el in story_col_els if el.uid in draft]
    extra_ch = [el.rec_h_mm for el in story_col_els] + [draft[el.uid][1] for el in story_col_els if el.uid in draft]
    cb_opts = _build_str_options([200, 220, 250, 300, 350, 400, 450, 500], extra_cb)
    ch_opts = _build_str_options([200, 220, 250, 300, 350, 400, 450, 500, 600, 700], extra_ch)

    def_rec_b = int(getattr(sug, "col_b_mm", getattr(info.preliminary, "col_b_mm", 200)) or 200)
    def_rec_h = int(getattr(sug, "col_h_mm", getattr(info.preliminary, "col_h_mm", 300)) or 300)

    # =========================================================================
    # PHẦN 1 (PHÍA TRÊN): BẢNG GỘP KHỞI TẠO & SƠ BỘ KÍCH THƯỚC CỘT TẦNG NÀY
    # =========================================================================
    exp_title = (
        f"1. Bảng Vẽ & Sơ bộ Kích thước Cột — Đợt cột {col_story_lbl}"
        + (" (✅ Đã nạp vào khung CAD — bấm để mở lại bảng khởi tạo)" if col_is_drawn else " (chọn Kiểu định vị, tiết diện b×h & tích Vẽ cột rồi nhấn Xác nhận)")
    )
    with st.expander(exp_title, expanded=(not col_is_drawn)):
        qc1, qc2, qc3, qc4 = st.columns([1.0, 1.0, 1.35, 1.35], gap="small")
        def_cb_s = str(def_rec_b) if str(def_rec_b) in cb_opts else cb_opts[0]
        def_ch_s = str(def_rec_h) if str(def_rec_h) in ch_opts else ch_opts[0]
        qc_b = qc1.selectbox("b cột (mm)", cb_opts, index=cb_opts.index(def_cb_s), key=f"qc_b_{ver}_{col_sel_idx}", help="Cạnh tiết diện cột phương Y (mm); tối thiểu ≥ 200 mm theo TCVN 5574:2018.")
        qc_h = qc2.selectbox("h cột (mm)", ch_opts, index=ch_opts.index(def_ch_s), key=f"qc_h_{ver}_{col_sel_idx}", help="Cạnh tiết diện cột phương X (mm); tăng theo phương chịu gió ngang.")
        qc3.markdown("<div style='height: 28px;'></div>", unsafe_allow_html=True)
        if qc3.button("⚡ Gán nhanh b×h cho mọi cột tầng này", width="stretch", key=f"qc_ap_{ver}_{col_sel_idx}", help="Áp dụng đồng loạt kích thước b×h đang chọn cho tất cả các cột thuộc tầng này."):
            if cont_story is not None:
                if not isinstance(getattr(cont_story, "column_sections", None), dict):
                    cont_story.column_sections = {}
                for ax in ordered_axes:
                    cont_story.column_sections[ax] = [int(qc_b), int(qc_h)]
                    if ax in el_by_ax:
                        draft[el_by_ax[ax].uid] = (int(qc_b), int(qc_h))
            st.session_state.prelim_reset_rev += 1
            st.session_state.layout_rev = lrev + 1
            st.rerun()
        qc4.markdown("<div style='height: 28px;'></div>", unsafe_allow_html=True)
        if qc4.button("🔄 Về kích thước Sơ bộ TCVN", width="stretch", key=f"qc_rs_{ver}_{col_sel_idx}", help="Khôi phục tiết diện sơ bộ khuyến nghị theo TCVN 5574:2018 cho từng cột của tầng này."):
            if cont_story is not None:
                if not isinstance(getattr(cont_story, "column_sections", None), dict):
                    cont_story.column_sections = {}
                for ax in ordered_axes:
                    el_c = el_by_ax.get(ax)
                    rb_i = int(el_c.rec_b_mm) if el_c is not None else def_rec_b
                    rh_i = int(el_c.rec_h_mm) if el_c is not None else def_rec_h
                    cont_story.column_sections[ax] = [rb_i, rh_i]
                    if el_c is not None:
                        draft[el_c.uid] = (rb_i, rh_i)
            st.session_state.prelim_reset_rev += 1
            st.session_state.layout_rev = lrev + 1
            st.rerun()

        merged_rows = []
        for ax in ordered_axes:
            rec = cmap_story[ax]
            pmode_lbl = infer_column_placement_mode(rec, kind="grid")
            ori_lbl = COLUMN_ORIENT_OPTIONS[1] if int(rec.get("orientation_deg", 0) or 0) == 90 else COLUMN_ORIENT_OPTIONS[0]

            el_c = el_by_ax.get(ax)
            rec_b = int(el_c.rec_b_mm) if el_c is not None else def_rec_b
            rec_h = int(el_c.rec_h_mm) if el_c is not None else def_rec_h
            if el_c is not None and el_c.uid in draft:
                cur_b, cur_h = int(draft[el_c.uid][0]), int(draft[el_c.uid][1])
            elif col_sel_idx == -1:
                cur_b, cur_h = info.get_basement_column_section_mm(ax)
            elif cont_story is not None:
                cur_b, cur_h = info.get_column_section_mm(cont_story, ax)
            else:
                cur_b, cur_h = rec_b, rec_h

            sz_w = evaluate_column_size_warning(cur_b, cur_h, rec_b, rec_h)
            merged_rows.append(
                {
                    "🤖 Trục": ax,
                    "✍️ Kiểu định vị": pmode_lbl,
                    "✍️ Phương cột": ori_lbl,
                    "🤖 Sơ bộ TCVN": f"{rec_b}×{rec_h}",
                    "✍️ b(mm)": str(cur_b),
                    "✍️ h(mm)": str(cur_h),
                    "🤖 Đánh giá": sz_w["badge"],
                    "✍️ Vẽ cột": bool(rec.get("active", True)),
                }
            )

        ed_key = f"uni_col_draw_ed_{ver}_{col_sel_idx}_{lrev}_{prev_rev}"
        edited_col_draw = st.data_editor(
            pd.DataFrame(merged_rows),
            width="stretch",
            hide_index=True,
            disabled=["🤖 Trục", "🤖 Sơ bộ TCVN", "🤖 Đánh giá"],
            column_config={
                "✍️ Kiểu định vị": st.column_config.SelectboxColumn(
                    options=list(COLUMN_PLACEMENT_MODES),
                    required=True,
                    help="Cột biên: tự động bắt biên phẳng các trục ngoài (cột góc tự ép 2 trục); Cột giữa: tự động bắt đồng tâm giao tim trục; Cột tự do: cho phép đặt/di dời tự do bất kỳ vị trí nào trên mặt bằng.",
                ),
                "✍️ Phương cột": st.column_config.SelectboxColumn(
                    options=COLUMN_ORIENT_OPTIONS,
                    required=True,
                    help="Xoay tiết diện cột 0° (cạnh dài X) hoặc 90° (cạnh dài Y).",
                ),
                "✍️ b(mm)": st.column_config.SelectboxColumn(
                    options=cb_opts,
                    required=True,
                    help="Bề rộng b (mm) của cột — sẽ báo cảnh báo nếu nhỏ hơn sơ bộ TCVN.",
                ),
                "✍️ h(mm)": st.column_config.SelectboxColumn(
                    options=ch_opts,
                    required=True,
                    help="Chiều cao h (mm) của cột — sẽ báo cảnh báo nếu nhỏ hơn sơ bộ TCVN.",
                ),
                "✍️ Vẽ cột": st.column_config.CheckboxColumn(
                    help="Tích chọn để vẽ cột này vào khung bản vẽ; bỏ tích để ẩn/xóa cột tại tầng đang chọn.",
                ),
            },
            key=ed_key,
        )

        live_col_map: Dict[str, Dict[str, Any]] = {}
        live_sec_map: Dict[str, Tuple[int, int]] = {}
        for _, r in edited_col_draw.iterrows():
            ax_k = str(r["🤖 Trục"])
            if ax_k not in cmap_story:
                continue
            new_pm = str(r["✍️ Kiểu định vị"])
            if new_pm not in COLUMN_PLACEMENT_MODES:
                new_pm = "Cột biên"
            new_ori_deg = 90 if "90°" in str(r["✍️ Phương cột"]) else 0
            xg = float(cmap_story[ax_k]["x_grid_m"])
            yg = float(cmap_story[ax_k]["y_grid_m"])

            if new_pm == "Cột biên":
                _, _, ex, ey = compute_outer_boundary_snap(info, xg, yg, snap_to_nearest_if_inside=False)
                new_role = COLUMN_ROLE_CORNER if (ex != 0 and ey != 0) else (COLUMN_ROLE_EDGE if (ex != 0 or ey != 0) else COLUMN_ROLE_INNER)
                new_e_al = "Tự động"
                mdx, mdy = 0.0, 0.0
            elif new_pm == "Cột giữa":
                ex, ey = 0, 0
                new_role = COLUMN_ROLE_INNER
                new_e_al = "Đồng tâm"
                mdx, mdy = 0.0, 0.0
            else:
                ex, ey = 0, 0
                new_role = COLUMN_ROLE_INNER
                new_e_al = "Cột tự do"
                mdx = round(float(cmap_story[ax_k].get("move_dx_m", 0.0) or 0.0), 4)
                mdy = round(float(cmap_story[ax_k].get("move_dy_m", 0.0) or 0.0), 4)

            live_col_map[ax_k] = {
                **cmap_story[ax_k],
                "role": new_role,
                "placement_mode": new_pm,
                "edge_align": new_e_al,
                "orientation_deg": new_ori_deg,
                "edge_x": ex,
                "edge_y": ey,
                "move_dx_m": mdx,
                "move_dy_m": mdy,
                "active": bool(r["✍️ Vẽ cột"]),
            }
            nb = _parse_int_opt(r["✍️ b(mm)"], def_rec_b)
            nh = _parse_int_opt(r["✍️ h(mm)"], def_rec_h)
            live_sec_map[ax_k] = (nb, nh)

        _cbtn1, _cbtn2 = st.columns([1.35, 1.0], gap="small")
        with _cbtn1:
            _do_col_one = st.button(
                f"✅ Xác nhận vẽ cột {col_story_lbl}",
                type="primary",
                width="stretch",
                key=f"btn_confirm_draw_col_{ver}_{col_sel_idx}",
                help="Nạp toàn bộ cột & kích thước b×h từ bảng trên vào Khung bản vẽ CAD tương tác của tầng đang chọn.",
            )
        with _cbtn2:
            _do_col_all = st.button(
                "📋 Áp bố trí cho mọi tầng",
                width="stretch",
                key=f"btn_confirm_draw_col_all_{ver}_{col_sel_idx}",
                help="Sao chép bố trí & tiết diện cột từ bảng trên áp dụng đồng loạt cho toàn bộ các tầng (gồm cả Tầng hầm nếu có).",
            )

        if _do_col_one or _do_col_all:
            n_checked = sum(1 for rec in live_col_map.values() if rec["active"])
            if n_checked == 0:
                st.error("❌ Phải chọn vẽ ít nhất 1 cột ở tầng này!")
            else:
                for ax_k, lrec in live_col_map.items():
                    cmap_story[ax_k] = copy.deepcopy(lrec)
                    if lrec["placement_mode"] == "Cột biên":
                        cmap_story[ax_k].pop("custom_edges", None)
                    else:
                        cmap_story[ax_k]["custom_edges"] = True

                if cont_story is not None:
                    if not isinstance(getattr(cont_story, "column_sections", None), dict):
                        cont_story.column_sections = {}
                    for ax_k, (nb, nh) in live_sec_map.items():
                        cont_story.column_sections[ax_k] = [int(nb), int(nh)]
                        if ax_k in el_by_ax:
                            draft[el_by_ax[ax_k].uid] = (int(nb), int(nh))

                info.set_column_draw_confirmed(col_sel_idx, True)
                info.set_column_cad_locked(col_sel_idx, False)

                has_bm = bool(getattr(info, "basement", None) is not None and info.basement.enabled)
                if (col_sel_idx == 0 and not has_bm) or (col_sel_idx == -1 and has_bm):
                    info.column_layout = copy.deepcopy(cmap_story)

                if _do_col_all:
                    info.column_layout = copy.deepcopy(cmap_story)
                    sec_copy = {ax_k: [int(v[0]), int(v[1])] for ax_k, v in live_sec_map.items()}
                    if has_bm:
                        info.basement.column_layout = copy.deepcopy(cmap_story)
                        info.basement.column_sections = copy.deepcopy(sec_copy)
                        info.set_column_draw_confirmed(-1, True)
                        info.set_column_cad_locked(-1, False)
                    for _si_c, _st_c in enumerate(info.stories):
                        _st_c.column_layout = copy.deepcopy(cmap_story)
                        _st_c.column_sections = copy.deepcopy(sec_copy)
                        info.set_column_draw_confirmed(_si_c, True)
                        info.set_column_cad_locked(_si_c, False)

                sync_cad_planted_columns_to_project(info)
                _invalidate_prelim_cache()
                st.session_state.layout_rev = lrev + 1
                st.session_state.prelim_reset_rev += 1
                st.rerun()

    # =========================================================================
    # PHẦN 2 (TRUNG TÂM TOÀN CHIỀU RỘNG): KHUNG BẢN VẼ CAD CỘT TƯƠNG TÁC
    # =========================================================================
    st.markdown(f"**2. Khung Bản vẽ CAD Định vị Cột Tương tác — Đợt cột {col_story_lbl}**")
    if not col_is_drawn:
        st.info(
            f"📌 Khung bản vẽ đang hiển thị lưới trục trống. Hãy kiểm tra bảng phía trên rồi nhấn **✅ Xác nhận vẽ cột {col_story_lbl}** để vẽ hệ cột vào khung bản vẽ tương tác."
        )

    cad_payload = build_story_column_cad_payload(
        info=info,
        story_index=col_sel_idx,
        story_label=col_story_lbl,
        story_col_els=story_col_els,
        draft=draft,
        locked=(col_is_locked if col_is_drawn else True),
    )
    cad_payload["not_drawn"] = (not col_is_drawn)
    if not col_is_drawn:
        cad_payload["columns"] = []

    cad_event = render_struct_column_cad_editor(
        payload=cad_payload,
        key=f"struct_col_cad_{ver}_{col_sel_idx}",
        rev=lrev + prev_rev,
        dark_bg=plan_dark_bg,
    )

    last_ts_key = f"_p1_col_cad_last_ts_{ver}_{col_sel_idx}"
    if isinstance(cad_event, dict) and cad_event.get("event_ts"):
        ev_ts = cad_event.get("event_ts")
        if ev_ts != st.session_state.get(last_ts_key):
            st.session_state[last_ts_key] = ev_ts
            act = str(cad_event.get("action") or "")
            if act == "commit_lock":
                res_cm = apply_story_column_cad_commit(
                    info=info,
                    story_index=col_sel_idx,
                    cad_columns=cad_event.get("columns") or [],
                    story_col_els=story_col_els,
                    draft=draft,
                    lock_after_commit=True,
                )
                _ev_scope = str(cad_event.get("edit_scope") or "one")
                _synced_st = propagate_column_commit_by_scope(info, col_sel_idx, _ev_scope, lock_state=True)
                _scope_tail = f" + đồng bộ {len(_synced_st)} tầng ({EDIT_SCOPE_LABELS.get(_ev_scope, _ev_scope)})" if _synced_st else ""
                _invalidate_prelim_cache()
                st.session_state.layout_rev = lrev + 1
                st.session_state.prelim_reset_rev += 1
                st.toast(
                    f"🔒 Đã chốt bản vẽ cột {col_story_lbl}: {res_cm['grid_active'] + res_cm['custom_active']} cột (Cột cấy: {res_cm['planted_count']}){_scope_tail}.",
                    icon="✅",
                )
                st.rerun()
            elif act == "unlock_edit":
                info.set_column_cad_locked(col_sel_idx, False)
                st.session_state.layout_rev = lrev + 1
                st.rerun()

    if col_is_drawn:
        b1, b2, b3 = st.columns([1.25, 1.25, 1.35], gap="small")
        with b1:
            if not col_is_locked:
                if st.button(
                    f"🔒 Chốt bản vẽ {col_story_lbl}",
                    type="primary",
                    width="stretch",
                    key=f"btn_lock_col_cad_{ver}_{col_sel_idx}",
                    help="Chốt bản vẽ cột hiện tại, tạo/cập nhật bảng kích thước sơ bộ cột bên dưới và đồng bộ trực tiếp sang Tab Sơ bộ toàn nhà.",
                ):
                    info.set_column_cad_locked(col_sel_idx, True)
                    sync_cad_planted_columns_to_project(info)
                    _invalidate_prelim_cache()
                    st.session_state.layout_rev = lrev + 1
                    st.rerun()
            else:
                st.success(f"🔒 Đã chốt bản vẽ cột {col_story_lbl}")
        with b2:
            if st.button(
                f"✏️ Sửa bản vẽ {col_story_lbl}",
                disabled=(not col_is_locked),
                width="stretch",
                key=f"btn_unlock_col_cad_{ver}_{col_sel_idx}",
                help="Mở khóa bản vẽ cột tầng này để tiếp tục chọn, xoay, xóa, thêm cột hoặc Move trên CAD rồi chốt lại.",
            ):
                info.set_column_cad_locked(col_sel_idx, False)
                st.session_state.layout_rev = lrev + 1
                st.rerun()
        with b3:
            if st.button(
                "📋 Áp bản vẽ cột này cho mọi tầng",
                width="stretch",
                key=f"btn_copy_col_cad_all_{ver}_{col_sel_idx}",
                help="Sao chép toàn bộ bố trí cột (gồm cả cột vẽ thêm, kiểu định vị, hướng xoay & b×h) từ tầng này áp cho các tầng còn lại.",
            ):
                cur_lay = copy.deepcopy(sync_story_column_layout(info, col_sel_idx, mutate=False))
                cur_sec = copy.deepcopy(getattr(cont_story, "column_sections", {}) or {})
                cur_cust = copy.deepcopy(get_story_custom_columns(info, col_sel_idx))
                has_bm = bool(getattr(info, "basement", None) is not None and info.basement.enabled)
                if has_bm:
                    info.basement.column_layout = copy.deepcopy(cur_lay)
                    info.basement.column_sections = copy.deepcopy(cur_sec)
                    info.basement.custom_columns = copy.deepcopy(cur_cust)
                    info.set_column_draw_confirmed(-1, True)
                    info.set_column_cad_locked(-1, col_is_locked)
                for _si_a, _st_a in enumerate(info.stories):
                    _st_a.column_layout = copy.deepcopy(cur_lay)
                    _st_a.column_sections = copy.deepcopy(cur_sec)
                    _st_a.custom_columns = copy.deepcopy(cur_cust)
                    info.set_column_draw_confirmed(_si_a, True)
                    info.set_column_cad_locked(_si_a, col_is_locked)
                sync_cad_planted_columns_to_project(info)
                _invalidate_prelim_cache()
                st.session_state.layout_rev = lrev + 1
                st.session_state.prelim_reset_rev += 1
                st.rerun()

    # =========================================================================
    # PHẦN 3 (BÊN DƯỚI KHUNG BẢN VẼ): BẢNG KÍCH THƯỚC SƠ BỘ CỘT ĐÃ CHỐT
    # =========================================================================
    if col_is_drawn and col_is_locked:
        st.markdown("---")
        confirmed_rows = build_confirmed_story_column_rows(
            info=info,
            story_index=col_sel_idx,
            story_label=col_story_lbl,
            story_col_els=story_col_els,
            draft=draft,
        )
        n_total = len(confirmed_rows)
        n_planted = sum(1 for r in confirmed_rows if "Cột cấy" in str(r["Loại cột"]))
        n_small = sum(1 for r in confirmed_rows if "< Sơ bộ" in str(r["Đánh giá"]))

        st.markdown(f"**3. Bảng Kích thước Sơ bộ Cột Đã Chốt — {col_story_lbl} ({n_total} cột thực tế — đồng bộ sang Tab Sơ bộ toàn nhà)**")
        m1, m2, m3 = st.columns(3, gap="small")
        m1.metric("Tổng số cột có thật trên bản vẽ", f"{n_total} cột")
        m2.metric("Số cột cấy (tự nhận diện)", f"{n_planted} cột")
        m3.metric("Cột nhỏ hơn Sơ bộ TCVN", f"{n_small} cột")

        if n_small > 0:
            st.warning(f"⚠️ Có **{n_small} cột** đang chọn tiết diện nhỏ hơn kích thước sơ bộ khuyến nghị TCVN 5574:2018. Nhấn **✏️ Sửa bản vẽ {col_story_lbl}** nếu muốn tăng tiết diện.")
        if n_planted > 0:
            st.warning(f"🏗️ Phát hiện **{n_planted} cột cấy** không liên tục xuống tầng dưới — hệ thống đã tự động đồng bộ sang danh sách cột cấy & dầm chuyển cho FEM và BOQ.")
        n_fem_off = sum(1 for r in confirmed_rows if any(k in str(r.get("Mô hình nội lực FEM", "")) for k in ("Rời lưới", "Cấy giữa sàn", "Ngoài lưới")))
        if n_fem_off > 0:
            st.error(
                f"🚨 Có **{n_fem_off} cột** đang lệch khỏi lưới trục khung chính hoặc cấy giữa ô sàn. "
                "Xem cột **Mô hình nội lực FEM** trong bảng dưới (hoặc mở khóa CAD chọn từng cột để xem hướng dẫn cách tính nội lực & nút đưa về đúng nút trục)."
            )

        if confirmed_rows:
            st.dataframe(pd.DataFrame(confirmed_rows), width="stretch", hide_index=True)
    elif col_is_drawn:
        st.caption(
            f"💡 Chỉnh sửa trực tiếp cột trên bản vẽ (chọn kiểu Cột biên / Cột giữa / Cột tự do, xoay, xóa, đổi b×h, Move/Copy), sau đó nhấn **🔒 Chốt bản vẽ {col_story_lbl}** để sinh Bảng sơ bộ cột thực tế và đồng bộ sang Tab Sơ bộ toàn nhà."
        )

    return False
