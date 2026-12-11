"""Sub-tab Dầm Bước 1 (Đợt 91C -> 95B): Bảng gộp sơ bộ (gồm Đà kiềng cos chân Tầng 1 → Tầng Mái) → Khung CAD Dầm Tương tác → Chốt/Sửa & Bảng Dầm Đã Chốt."""

from __future__ import annotations

import copy
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd
import streamlit as st

from core.design.preliminary_sizing import DetailedPreliminaryElement
from core.geometry.beam_cad_sync import (
    apply_plinth_beam_cad_commit,
    apply_story_beam_cad_commit,
    build_confirmed_plinth_beam_rows,
    build_confirmed_story_beam_rows,
    build_plinth_beam_cad_payload,
    build_story_beam_cad_payload,
    evaluate_beam_size_warning,
    get_plinth_elevation_m,
    is_plinth_beam_drawn,
    is_plinth_beam_locked,
    recommend_beam_section_mm,
    recommend_plinth_section_mm,
)
from core.geometry.layout_resolver import (
    BEAM_POS_OPTIONS,
    infer_default_beam_position_role,
)
from core.geometry.cad_model_checker import auto_weld_story_beams, check_story_cad_model
from core.geometry.cad_story_scope import EDIT_SCOPE_LABELS, propagate_beam_commit_by_scope
from core.geometry.topology_validator import validate_story_topology
from models.project_model import BEAM_TYPES, ProjectInfo, StoryBeam
from models.substructure_model import (
    get_or_sync_substructure_config,
    resolve_substructure_beams,
    save_substructure_config,
)
from ui.components.p1_prelim_helpers import (
    _build_str_options,
    _invalidate_prelim_cache,
    _match_beam_prelim_el,
    _parse_int_opt,
)
from ui.components.struct_cad_editor import render_struct_beam_cad_editor


def _render_plinth_beam_subtab(ctx: Dict[str, Any]) -> bool:
    """Hiển thị không gian CAD toàn chiều rộng cho hệ Đà kiềng (Cos mặc định ±0.000 m) trong Tab Dầm."""
    info: ProjectInfo = ctx["info"]
    ver: int = ctx["ver"]
    lrev: int = ctx["lrev"]
    prev_rev: int = ctx["prev_rev"]
    slab_lvl_lbl: str = ctx["slab_lvl_lbl"]
    plan_dark_bg: bool = bool(ctx.get("plan_dark_bg", st.session_state.get("plan_dark_bg", True)))

    cfg = get_or_sync_substructure_config(info)
    z_dk = get_plinth_elevation_m(info)
    z_txt = "±0.000 m" if abs(z_dk) <= 1e-6 else f"{z_dk:+.3f} m"
    neck_h = max(0.0, round(float(getattr(getattr(info, "soil", None), "foundation_neck_height_m", 1.0) or 0.0), 3))
    resolved = resolve_substructure_beams(cfg, neck_column_height_m=neck_h)

    if not isinstance(getattr(info, "beam_draw_confirmed", None), dict):
        info.beam_draw_confirmed = {}
    dk_is_drawn = is_plinth_beam_drawn(info)
    dk_is_locked = is_plinth_beam_locked(info)

    b_opts = _build_str_options([150, 180, 200, 220, 250, 300, 350, 400], [int(p.b_mm) for p in cfg.plinth_beams])
    h_opts = _build_str_options([200, 250, 300, 350, 400, 450, 500, 550, 600, 700], [int(p.h_mm) for p in cfg.plinth_beams])

    # =========================================================================
    # PHẦN 1 (PHÍA TRÊN): BẢNG GỘP KHỞI TẠO & SƠ BỘ KÍCH THƯỚC ĐÀ KIỀNG
    # =========================================================================
    exp_title = (
        f"1. Bảng Vẽ & Sơ bộ Kích thước {slab_lvl_lbl}"
        + (" (✅ Đã nạp vào khung CAD — bấm để mở lại bảng khởi tạo)" if dk_is_drawn else " (chọn Đà kiềng biên/giữa, b×h & tích Vẽ rồi nhấn Xác nhận)")
    )
    with st.expander(exp_title, expanded=(not dk_is_drawn)):
        qb1, qb2, qb3, qb4 = st.columns([1.0, 1.0, 1.35, 1.35], gap="small")
        def_b_s = str(cfg.default_plinth_b_mm) if str(cfg.default_plinth_b_mm) in b_opts else b_opts[0]
        def_h_s = str(cfg.default_plinth_h_mm) if str(cfg.default_plinth_h_mm) in h_opts else h_opts[0]
        qb_b = qb1.selectbox("b ĐK (mm)", b_opts, index=b_opts.index(def_b_s), key=f"qb_dk_b_{ver}", help="Bề rộng tiết diện Đà kiềng (mm); nhà phố thường chọn 200–250 mm khớp tường Tầng 1.")
        qb_h = qb2.selectbox("h ĐK (mm)", h_opts, index=h_opts.index(def_h_s), key=f"qb_dk_h_{ver}", help="Chiều cao tiết diện Đà kiềng (mm); sơ bộ TCVN 5574 chọn 300–450 mm.")
        qb3.markdown("<div style='height: 28px;'></div>", unsafe_allow_html=True)
        if qb3.button("⚡ Gán nhanh b×h cho mọi ĐK", width="stretch", key=f"qb_dk_ap_{ver}", help="Áp dụng đồng loạt kích thước b×h đang chọn cho toàn bộ các đoạn Đà kiềng."):
            cfg.default_plinth_b_mm, cfg.default_plinth_h_mm = int(qb_b), int(qb_h)
            for pb in cfg.plinth_beams:
                pb.b_mm, pb.h_mm = int(qb_b), int(qb_h)
            save_substructure_config(info, cfg)
            st.session_state.layout_rev = lrev + 1
            st.rerun()
        qb4.markdown("<div style='height: 28px;'></div>", unsafe_allow_html=True)
        if qb4.button("🔄 Về Sơ bộ TCVN Đà kiềng", width="stretch", key=f"qb_dk_rs_{ver}", help="Khôi phục tiết diện sơ bộ khuyến nghị theo TCVN 5574:2018 cho từng đoạn Đà kiềng."):
            for pb in cfg.plinth_beams:
                rb_i, rh_i = recommend_plinth_section_mm(info, pb.length_m)
                pb.b_mm, pb.h_mm = rb_i, rh_i
            if cfg.plinth_beams:
                cfg.default_plinth_b_mm, cfg.default_plinth_h_mm = int(cfg.plinth_beams[0].b_mm), int(cfg.plinth_beams[0].h_mm)
            save_substructure_config(info, cfg)
            st.session_state.layout_rev = lrev + 1
            st.rerun()

        if resolved.same_elevation and resolved.suppressed_plinth_beams:
            st.info(
                f"📌 Cos Đà kiềng (**{z_txt}**) đang trùng cao độ Giằng móng (**{resolved.z_tie_m:+.3f} m**): "
                f"hệ thống tự động khử trùng **{len(resolved.suppressed_plinth_beams)}** đoạn trùng với Giằng móng khi tính FEM & BOQ."
            )

        rows_dk = []
        for pb in cfg.plinth_beams:
            rec_b, rec_h = recommend_plinth_section_mm(info, pb.length_m)
            pm = str(getattr(pb, "position_mode", "auto") or "auto")
            if pm == "inner":
                pos_r = "Dầm giữa"
            elif pm in ("edge", "edge_flip"):
                pos_r = "Dầm biên"
            else:
                pos_r = infer_default_beam_position_role(info, pb.x1_m, pb.y1_m, pb.x2_m, pb.y2_m, is_secondary=str(pb.segment_id).startswith("DK-CAD-"))
            sz_w = evaluate_beam_size_warning(int(pb.b_mm), int(pb.h_mm), rec_b, rec_h, length_m=pb.length_m, is_secondary=False)
            rows_dk.append(
                {
                    "🤖 ID": pb.segment_id,
                    "✍️ Ký hiệu": pb.name,
                    "✍️ Vị trí": pos_r,
                    "🤖 L(m)": round(float(pb.length_m), 2),
                    "🤖 Sơ bộ TCVN": f"{rec_b}×{rec_h}",
                    "✍️ b(mm)": str(int(pb.b_mm)),
                    "✍️ h(mm)": str(int(pb.h_mm)),
                    "🤖 Đánh giá": sz_w["badge"],
                    "✍️ Vẽ ĐK": bool(pb.enabled),
                }
            )

        edited_dk = st.data_editor(
            pd.DataFrame(rows_dk),
            width="stretch",
            hide_index=True,
            disabled=["🤖 ID", "🤖 L(m)", "🤖 Sơ bộ TCVN", "🤖 Đánh giá"],
            column_config={
                "✍️ Vị trí": st.column_config.SelectboxColumn(options=BEAM_POS_OPTIONS, required=True, help="Dầm biên: căn mép ngoài phẳng cột biên; Dầm giữa: đặt đồng tâm trục."),
                "✍️ b(mm)": st.column_config.SelectboxColumn(options=b_opts, required=True, help="Bề rộng Đà kiềng b (mm)."),
                "✍️ h(mm)": st.column_config.SelectboxColumn(options=h_opts, required=True, help="Chiều cao Đà kiềng h (mm)."),
                "✍️ Vẽ ĐK": st.column_config.CheckboxColumn(help="Tích chọn để vẽ & tính đoạn Đà kiềng này."),
            },
            key=f"uni_dk_draw_ed_{ver}_{lrev}_{prev_rev}",
        )

        soil = getattr(info, "soil", None)
        if soil is not None:
            soil.tie_beam_wall_load_kN_m = float(
                st.number_input(
                    "✍️ Tải tường dự phòng trên Đà kiềng (kN/m, để 0 nếu khai báo chi tiết ở Bước 2):",
                    min_value=0.0,
                    max_value=40.0,
                    value=float(getattr(soil, "tie_beam_wall_load_kN_m", 0.0) or 0.0),
                    step=0.5,
                    key=f"p1_dk_wall_load_{ver}",
                    help="Giá trị dự phòng (mặc định 0.0 vì tải tường tầng 1 được khai báo chi tiết từng trục tại Bước 2 → Tải Tường).",
                )
            )

        _dc1, _dc2 = st.columns([1.35, 1.05], gap="small")
        with _dc1:
            _do_dk_one = st.button(
                f"✅ Xác nhận vẽ {slab_lvl_lbl}",
                type="primary",
                width="stretch",
                key=f"btn_confirm_draw_beam_{ver}_-1",
                help="Nạp toàn bộ hệ Đà kiềng & tiết diện b×h từ bảng trên vào Khung CAD và đồng bộ với Phần ngầm, 3D & FEM.",
            )
        with _dc2:
            _do_dk_all = st.button(
                "📋 Xác nhận vẽ ĐK & Mọi tầng dầm",
                width="stretch",
                key=f"btn_confirm_draw_beam_all_{ver}_0",
                help="Xác nhận vẽ Đà kiềng và đồng thời kích hoạt xác nhận vẽ hệ dầm cho toàn bộ Tầng 2 → Tầng Mái.",
            )

        if _do_dk_one or _do_dk_all:
            pb_by_id = {p.segment_id: p for p in cfg.plinth_beams}
            for _, row in edited_dk.iterrows():
                pb = pb_by_id.get(str(row["🤖 ID"]))
                if pb is None:
                    continue
                pb.name = str(row["✍️ Ký hiệu"]).strip() or pb.name
                pb.position_mode = "edge" if str(row["✍️ Vị trí"]) == "Dầm biên" else "inner"
                pb.b_mm = _parse_int_opt(row["✍️ b(mm)"], pb.b_mm)
                pb.h_mm = _parse_int_opt(row["✍️ h(mm)"], pb.h_mm)
                pb.enabled = bool(row["✍️ Vẽ ĐK"])
                pb.z_m = z_dk
            act_pbs = [p for p in cfg.plinth_beams if p.enabled]
            if act_pbs:
                cfg.default_plinth_b_mm, cfg.default_plinth_h_mm = int(act_pbs[0].b_mm), int(act_pbs[0].h_mm)
            save_substructure_config(info, cfg)
            info.beam_draw_confirmed["-1"] = True
            info.set_beam_cad_locked(-1, False)
            if _do_dk_all:
                for _si_b in range(len(info.stories)):
                    info.beam_draw_confirmed[str(_si_b)] = True
                    info.set_beam_cad_locked(_si_b, False)
            _invalidate_prelim_cache()
            st.session_state.layout_rev = lrev + 1
            st.session_state.prelim_reset_rev += 1
            st.rerun()

    # =========================================================================
    # PHẦN 2 (TRUNG TÂM TOÀN CHIỀU RỘNG): KHUNG CAD ĐÀ KIỀNG TƯƠNG TÁC
    # =========================================================================
    st.markdown(f"**2. Khung Bản vẽ CAD Định vị {slab_lvl_lbl}**")
    if not dk_is_drawn:
        st.info(
            f"📌 Khung bản vẽ đang hiển thị lưới trục & hệ Cột Tầng 1. Hãy kiểm tra bảng phía trên rồi nhấn **✅ Xác nhận vẽ {slab_lvl_lbl}** để vẽ hệ Đà kiềng vào khung CAD."
        )

    cad_payload = build_plinth_beam_cad_payload(info=info, locked=(dk_is_locked if dk_is_drawn else True))
    cad_payload["not_drawn"] = (not dk_is_drawn)
    if not dk_is_drawn:
        cad_payload["beams"] = []

    cad_event = render_struct_beam_cad_editor(
        payload=cad_payload,
        key=f"struct_beam_cad_{ver}_-1",
        rev=lrev + prev_rev,
        dark_bg=plan_dark_bg,
    )

    last_ts_key = f"_p1_beam_cad_last_ts_{ver}_-1"
    if isinstance(cad_event, dict) and cad_event.get("event_ts"):
        ev_ts = cad_event.get("event_ts")
        if ev_ts != st.session_state.get(last_ts_key):
            st.session_state[last_ts_key] = ev_ts
            act = str(cad_event.get("action") or "")
            if act == "commit_lock":
                res_cm = apply_plinth_beam_cad_commit(info=info, cad_beams=cad_event.get("beams") or [], lock_after_commit=True)
                _invalidate_prelim_cache()
                st.session_state.layout_rev = lrev + 1
                st.session_state.prelim_reset_rev += 1
                st.toast(f"🔒 Đã chốt bản vẽ {slab_lvl_lbl}: {res_cm['grid_active'] + res_cm['custom_active']} đoạn Đà kiềng.", icon="✅")
                st.rerun()
            elif act == "unlock_edit":
                info.set_beam_cad_locked(-1, False)
                st.session_state.layout_rev = lrev + 1
                st.rerun()

    if dk_is_drawn:
        b1, b2 = st.columns(2, gap="small")
        with b1:
            if not dk_is_locked:
                if st.button(
                    f"🔒 Chốt bản vẽ {slab_lvl_lbl}",
                    type="primary",
                    width="stretch",
                    key=f"btn_lock_beam_cad_{ver}_-1",
                    help="Chốt bản vẽ Đà kiềng, tạo Bảng sơ bộ Đà kiềng bên dưới và đồng bộ sang Phần ngầm, 3D, FEM & BOQ.",
                ):
                    info.set_beam_cad_locked(-1, True)
                    _invalidate_prelim_cache()
                    st.session_state.layout_rev = lrev + 1
                    st.rerun()
            else:
                st.success(f"🔒 Đã chốt bản vẽ {slab_lvl_lbl}")
        with b2:
            if st.button(
                f"✏️ Sửa bản vẽ {slab_lvl_lbl}",
                disabled=(not dk_is_locked),
                width="stretch",
                key=f"btn_unlock_beam_cad_{ver}_-1",
                help="Mở khóa bản vẽ Đà kiềng để tiếp tục chỉnh tiết diện, vị trí hoặc vẽ thêm đoạn Đà kiềng phụ rồi chốt lại.",
            ):
                info.set_beam_cad_locked(-1, False)
                st.session_state.layout_rev = lrev + 1
                st.rerun()

    # =========================================================================
    # PHẦN 3 (BÊN DƯỚI KHUNG BẢN VẼ): BẢNG KÍCH THƯỚC SƠ BỘ ĐÀ KIỀNG ĐÃ CHỐT
    # =========================================================================
    if dk_is_drawn and dk_is_locked:
        st.markdown("---")
        confirmed_rows = build_confirmed_plinth_beam_rows(info)
        n_total = len(confirmed_rows)
        tot_len_m = round(sum(float(r["Chiều dài L (m)"]) for r in confirmed_rows), 2)
        n_small = sum(1 for r in confirmed_rows if "< Sơ bộ" in str(r["Đánh giá"]))

        st.markdown(f"**3. Bảng Kích thước Sơ bộ {slab_lvl_lbl} Đã Chốt ({n_total} đoạn — đồng bộ Phần ngầm, 3D, FEM & BOQ)**")
        m1, m2, m3 = st.columns(3, gap="small")
        m1.metric("Tổng số đoạn Đà kiềng", f"{n_total} đoạn")
        m2.metric("Tổng chiều dài Đà kiềng", f"{tot_len_m:.2f} m")
        m3.metric("Đoạn nhỏ hơn Sơ bộ TCVN", f"{n_small} đoạn")

        if n_small > 0:
            st.warning(f"⚠️ Có **{n_small} đoạn Đà kiềng** đang nhỏ hơn tiết diện sơ bộ TCVN 5574:2018. Nhấn **✏️ Sửa bản vẽ** nếu muốn tăng chiều cao h.")
        if confirmed_rows:
            st.dataframe(pd.DataFrame(confirmed_rows), width="stretch", hide_index=True)
    elif dk_is_drawn:
        st.caption(
            f"💡 Chỉnh sửa trực tiếp Đà kiềng trên bản vẽ (chọn đổi b×h, vẽ thêm ĐK phụ, Move/Copy), sau đó nhấn **🔒 Chốt bản vẽ {slab_lvl_lbl}** để sinh Bảng sơ bộ & đồng bộ sang Phần ngầm, 3D và FEM."
        )

    return False


def render_p1_beam_subtab(ctx: Dict[str, Any]) -> bool:
    """Hiển thị Sub-tab Dầm toàn chiều rộng: Đà kiềng (-1) hoặc Dầm Tầng 2 → Tầng Mái (0..N-1)."""
    if bool(ctx.get("is_ground_dk_level", False)):
        return _render_plinth_beam_subtab(ctx)

    info: ProjectInfo = ctx["info"]
    ver: int = ctx["ver"]
    lrev: int = ctx["lrev"]
    prev_rev: int = ctx["prev_rev"]
    sel_s_idx: int = ctx["sel_s_idx"]
    slab_lvl_lbl: str = ctx["slab_lvl_lbl"]
    story = ctx["story"]
    draft: Dict[str, Tuple[int, int]] = ctx["draft"]
    story_beam_els: List[DetailedPreliminaryElement] = ctx["story_beam_els"]
    sug = ctx["sug"]
    plan_dark_bg: bool = bool(ctx.get("plan_dark_bg", st.session_state.get("plan_dark_bg", True)))

    if not isinstance(getattr(info, "beam_draw_confirmed", None), dict):
        info.beam_draw_confirmed = {}
    beam_is_drawn = bool(info.beam_draw_confirmed.get(str(sel_s_idx), False))
    beam_is_locked = info.is_beam_cad_locked(sel_s_idx)

    b_match_map: Dict[str, Optional[DetailedPreliminaryElement]] = {
        b.beam_id: _match_beam_prelim_el(b, sel_s_idx, story, story_beam_els) for b in story.beams
    }

    extra_b = [int(b.b_mm) for b in story.beams] + [el.rec_b_mm for el in story_beam_els] + [draft[el.uid][0] for el in story_beam_els if el.uid in draft]
    extra_h = [int(b.h_mm) for b in story.beams] + [el.rec_h_mm for el in story_beam_els] + [draft[el.uid][1] for el in story_beam_els if el.uid in draft]
    b_opts = _build_str_options([150, 180, 200, 220, 250, 300, 350, 400], extra_b)
    h_opts = _build_str_options([200, 250, 300, 350, 400, 450, 500, 550, 600, 650, 700, 750, 800], extra_h)

    def_main_b = int(getattr(sug, "main_beam_b_mm", getattr(info.preliminary, "main_beam_b_mm", 200)) or 200)
    def_main_h = int(getattr(sug, "main_beam_h_mm", getattr(info.preliminary, "main_beam_h_mm", 400)) or 400)

    # =========================================================================
    # PHẦN 1 (PHÍA TRÊN): BẢNG GỘP KHỞI TẠO & SƠ BỘ KÍCH THƯỚC DẦM TẦNG NÀY
    # =========================================================================
    exp_title = (
        f"1. Bảng Vẽ & Sơ bộ Kích thước Dầm — {slab_lvl_lbl}"
        + (" (✅ Đã nạp vào khung CAD — bấm để mở lại bảng khởi tạo)" if beam_is_drawn else " (chọn Dầm biên/Dầm giữa, tiết diện b×h & tích Vẽ dầm rồi nhấn Xác nhận)")
    )
    with st.expander(exp_title, expanded=(not beam_is_drawn)):
        qb1, qb2, qb3, qb4 = st.columns([1.0, 1.0, 1.35, 1.35], gap="small")
        def_b_s = str(def_main_b) if str(def_main_b) in b_opts else b_opts[0]
        def_h_s = str(def_main_h) if str(def_main_h) in h_opts else h_opts[0]
        qb_b = qb1.selectbox("b dầm (mm)", b_opts, index=b_opts.index(def_b_s), key=f"qb_b_{ver}_{sel_s_idx}", help="Bề rộng tiết diện dầm (mm); nhà phố thường chọn 200–250 mm.")
        qb_h = qb2.selectbox("h dầm (mm)", h_opts, index=h_opts.index(def_h_s), key=f"qb_h_{ver}_{sel_s_idx}", help="Chiều cao tiết diện dầm (mm); sơ bộ TCVN 5574:2018 chọn h ≈ (1/10 ÷ 1/14)·L_nhịp.")
        qb3.markdown("<div style='height: 28px;'></div>", unsafe_allow_html=True)
        if qb3.button("⚡ Gán nhanh b×h cho mọi dầm tầng này", width="stretch", key=f"qb_ap_{ver}_{sel_s_idx}", help="Áp dụng đồng loạt kích thước b×h đang chọn cho toàn bộ các đoạn dầm thuộc tầng này."):
            for b in story.beams:
                b.b_mm = int(qb_b)
                b.h_mm = int(qb_h)
                el_b = b_match_map.get(b.beam_id)
                if el_b is not None:
                    draft[el_b.uid] = (int(qb_b), int(qb_h))
            st.session_state.prelim_reset_rev += 1
            st.session_state.layout_rev = lrev + 1
            st.rerun()
        qb4.markdown("<div style='height: 28px;'></div>", unsafe_allow_html=True)
        if qb4.button("🔄 Về kích thước Sơ bộ TCVN", width="stretch", key=f"qb_rs_{ver}_{sel_s_idx}", help="Khôi phục tiết diện sơ bộ khuyến nghị theo TCVN 5574:2018 cho từng đoạn dầm tầng này."):
            for b in story.beams:
                el_b = b_match_map.get(b.beam_id)
                if el_b is not None:
                    rb_i, rh_i = int(el_b.rec_b_mm), int(el_b.rec_h_mm)
                    draft[el_b.uid] = (rb_i, rh_i)
                else:
                    rb_i, rh_i = recommend_beam_section_mm(info, b.length_m, is_secondary=bool(b.is_secondary), beam_type=str(b.beam_type))
                b.b_mm = rb_i
                b.h_mm = rh_i
            st.session_state.prelim_reset_rev += 1
            st.session_state.layout_rev = lrev + 1
            st.rerun()

        merged_rows = []
        for b in story.beams:
            pos_r = getattr(b, "position_role", "") or infer_default_beam_position_role(
                info, b.x1_m, b.y1_m, b.x2_m, b.y2_m, is_secondary=bool(b.is_secondary)
            )
            if pos_r not in BEAM_POS_OPTIONS:
                pos_r = infer_default_beam_position_role(
                    info, b.x1_m, b.y1_m, b.x2_m, b.y2_m, is_secondary=bool(b.is_secondary)
                )
            el_b = b_match_map.get(b.beam_id)
            if el_b is not None:
                rec_b, rec_h = int(el_b.rec_b_mm), int(el_b.rec_h_mm)
                cur_b, cur_h = draft.get(el_b.uid, (int(b.b_mm), int(b.h_mm)))
            else:
                rec_b, rec_h = recommend_beam_section_mm(info, b.length_m, is_secondary=bool(b.is_secondary), beam_type=str(b.beam_type))
                cur_b, cur_h = int(b.b_mm), int(b.h_mm)

            sz_w = evaluate_beam_size_warning(cur_b, cur_h, rec_b, rec_h, length_m=b.length_m, is_secondary=bool(b.is_secondary), beam_type=str(b.beam_type))
            merged_rows.append(
                {
                    "🤖 ID": b.beam_id,
                    "✍️ Ký hiệu": b.label,
                    "✍️ Loại KC": b.beam_type,
                    "✍️ Vị trí": pos_r,
                    "🤖 L(m)": b.length_m,
                    "🤖 Sơ bộ TCVN": f"{rec_b}×{rec_h}",
                    "✍️ b(mm)": str(cur_b),
                    "✍️ h(mm)": str(cur_h),
                    "🤖 Đánh giá": sz_w["badge"],
                    "✍️ Vẽ dầm": bool(b.active),
                }
            )

        ed_key = f"uni_beam_draw_ed_{ver}_{sel_s_idx}_{lrev}_{prev_rev}"
        edited_beam_draw = st.data_editor(
            pd.DataFrame(merged_rows),
            width="stretch",
            hide_index=True,
            disabled=["🤖 ID", "🤖 L(m)", "🤖 Sơ bộ TCVN", "🤖 Đánh giá"],
            column_config={
                "✍️ Loại KC": st.column_config.SelectboxColumn(options=BEAM_TYPES, required=True, help="Chọn phân loại Dầm chính, Dầm dọc, Dầm phụ, Dầm console, Dầm môi hoặc Dầm chuyển (đỡ cột)."),
                "✍️ Vị trí": st.column_config.SelectboxColumn(options=BEAM_POS_OPTIONS, required=True, help="Dầm biên: căn mép ngoài phẳng biên ranh đất / cột biên; Dầm giữa: đặt đồng tâm trục."),
                "✍️ b(mm)": st.column_config.SelectboxColumn(options=b_opts, required=True, help="Bề rộng dầm b (mm) — hệ thống sẽ cảnh báo nếu chọn nhỏ hơn sơ bộ TCVN."),
                "✍️ h(mm)": st.column_config.SelectboxColumn(options=h_opts, required=True, help="Chiều cao dầm h (mm) — hệ thống sẽ cảnh báo nếu chọn nhỏ hơn sơ bộ TCVN."),
                "✍️ Vẽ dầm": st.column_config.CheckboxColumn(help="Tích chọn để vẽ đoạn dầm này vào khung bản vẽ; bỏ tích để ẩn/loại khỏi tầng đang chọn."),
            },
            key=ed_key,
        )

        _bc1, _bc2 = st.columns([1.35, 1.0], gap="small")
        with _bc1:
            _do_bm_one = st.button(
                f"✅ Xác nhận vẽ dầm {slab_lvl_lbl}",
                type="primary",
                width="stretch",
                key=f"btn_confirm_draw_beam_{ver}_{sel_s_idx}",
                help="Nạp toàn bộ hệ dầm & kích thước b×h từ bảng trên vào Khung bản vẽ CAD tương tác của tầng đang chọn.",
            )
        with _bc2:
            _do_bm_all = st.button(
                "📋 Áp bố trí cho mọi tầng",
                width="stretch",
                key=f"btn_confirm_draw_beam_all_{ver}_{sel_s_idx}",
                help="Sao chép bố trí & tiết diện dầm lưới từ bảng trên áp dụng đồng loạt cho toàn bộ Tầng 2 → Tầng Mái.",
            )

        if _do_bm_one or _do_bm_all:
            b_by_id = {b.beam_id: b for b in story.beams}
            grid_rules: Dict[str, Tuple[str, str, str, int, int, bool]] = {}
            n_active_bm = 0
            for _, row in edited_beam_draw.iterrows():
                bid = str(row["🤖 ID"])
                bm = b_by_id.get(bid)
                if bm is None:
                    continue
                bm.label = str(row["✍️ Ký hiệu"]).strip() or bm.label
                bm.beam_type = str(row["✍️ Loại KC"])
                bm.position_role = str(row["✍️ Vị trí"])
                bm.b_mm = _parse_int_opt(row["✍️ b(mm)"], bm.b_mm)
                bm.h_mm = _parse_int_opt(row["✍️ h(mm)"], bm.h_mm)
                bm.active = bool(row["✍️ Vẽ dầm"])
                if bm.active:
                    n_active_bm += 1
                el_b = b_match_map.get(bid)
                if el_b is not None:
                    draft[el_b.uid] = (int(bm.b_mm), int(bm.h_mm))
                if not bm.is_secondary:
                    grid_rules[bid] = (bm.label, bm.beam_type, bm.position_role, int(bm.b_mm), int(bm.h_mm), bm.active)

            if n_active_bm == 0:
                st.error("❌ Phải chọn vẽ ít nhất 1 đoạn dầm ở tầng này!")
            else:
                info.beam_draw_confirmed[str(sel_s_idx)] = True
                info.set_beam_cad_locked(sel_s_idx, False)
                if _do_bm_all:
                    for _si_b, _st_b in enumerate(info.stories):
                        for _bm_b in _st_b.beams:
                            if not _bm_b.is_secondary and _bm_b.beam_id in grid_rules:
                                _, bt_r, pr_r, bb_r, bh_r, act_r = grid_rules[_bm_b.beam_id]
                                _bm_b.beam_type = bt_r
                                _bm_b.position_role = pr_r
                                _bm_b.b_mm = bb_r
                                _bm_b.h_mm = bh_r
                                _bm_b.active = act_r
                        info.beam_draw_confirmed[str(_si_b)] = True
                        info.set_beam_cad_locked(_si_b, False)
                _invalidate_prelim_cache()
                st.session_state.layout_rev = lrev + 1
                st.session_state.prelim_reset_rev += 1
                st.rerun()

    # =========================================================================
    # PHẦN 2 (TRUNG TÂM TOÀN CHIỀU RỘNG): KHUNG BẢN VẼ CAD DẦM TƯƠNG TÁC
    # =========================================================================
    st.markdown(f"**2. Khung Bản vẽ CAD Định vị Dầm Tương tác — {slab_lvl_lbl}**")
    if not beam_is_drawn:
        st.info(
            f"📌 Khung bản vẽ đang hiển thị lưới trục & hệ Cột đỡ. Hãy kiểm tra bảng phía trên rồi nhấn **✅ Xác nhận vẽ dầm {slab_lvl_lbl}** để vẽ hệ dầm vào khung CAD tương tác."
        )

    cad_payload = build_story_beam_cad_payload(
        info=info,
        story_index=sel_s_idx,
        slab_lvl_lbl=slab_lvl_lbl,
        story_beam_els=story_beam_els,
        draft=draft,
        locked=(beam_is_locked if beam_is_drawn else True),
    )
    cad_payload["not_drawn"] = (not beam_is_drawn)
    if not beam_is_drawn:
        cad_payload["beams"] = []

    cad_event = render_struct_beam_cad_editor(
        payload=cad_payload,
        key=f"struct_beam_cad_{ver}_{sel_s_idx}",
        rev=lrev + prev_rev,
        dark_bg=plan_dark_bg,
    )

    last_ts_key = f"_p1_beam_cad_last_ts_{ver}_{sel_s_idx}"
    if isinstance(cad_event, dict) and cad_event.get("event_ts"):
        ev_ts = cad_event.get("event_ts")
        if ev_ts != st.session_state.get(last_ts_key):
            st.session_state[last_ts_key] = ev_ts
            act = str(cad_event.get("action") or "")
            if act == "commit_lock":
                res_cm = apply_story_beam_cad_commit(
                    info=info,
                    story_index=sel_s_idx,
                    cad_beams=cad_event.get("beams") or [],
                    story_beam_els=story_beam_els,
                    draft=draft,
                    lock_after_commit=True,
                )
                _ev_scope = str(cad_event.get("edit_scope") or "one")
                _synced_st = propagate_beam_commit_by_scope(info, sel_s_idx, _ev_scope, lock_state=True)
                _scope_tail = f" + đồng bộ {len(_synced_st)} tầng ({EDIT_SCOPE_LABELS.get(_ev_scope, _ev_scope)})" if _synced_st else ""
                _invalidate_prelim_cache()
                st.session_state.layout_rev = lrev + 1
                st.session_state.prelim_reset_rev += 1
                st.toast(
                    f"🔒 Đã chốt bản vẽ dầm {slab_lvl_lbl}: {res_cm['grid_active'] + res_cm['custom_active']} đoạn dầm (Dầm phụ: {res_cm['custom_active']}){_scope_tail}.",
                    icon="✅",
                )
                st.rerun()
            elif act == "unlock_edit":
                info.set_beam_cad_locked(sel_s_idx, False)
                st.session_state.layout_rev = lrev + 1
                st.rerun()

    if beam_is_drawn:
        b1, b2, b3 = st.columns([1.25, 1.25, 1.35], gap="small")
        with b1:
            if not beam_is_locked:
                if st.button(
                    f"🔒 Chốt bản vẽ {slab_lvl_lbl}",
                    type="primary",
                    width="stretch",
                    key=f"btn_lock_beam_cad_{ver}_{sel_s_idx}",
                    help="Chốt bản vẽ dầm hiện tại, sinh/cập nhật bảng kích thước sơ bộ dầm thực tế bên dưới và đồng bộ sang Tab Sơ bộ toàn nhà.",
                ):
                    info.set_beam_cad_locked(sel_s_idx, True)
                    _invalidate_prelim_cache()
                    st.session_state.layout_rev = lrev + 1
                    st.rerun()
            else:
                st.success(f"🔒 Đã chốt bản vẽ dầm {slab_lvl_lbl}")
        with b2:
            if st.button(
                f"✏️ Sửa bản vẽ {slab_lvl_lbl}",
                disabled=(not beam_is_locked),
                width="stretch",
                key=f"btn_unlock_beam_cad_{ver}_{sel_s_idx}",
                help="Mở khóa bản vẽ dầm tầng này để tiếp tục đổi b×h, vẽ thêm dầm phụ, Move hoặc xóa dầm trên CAD rồi chốt lại.",
            ):
                info.set_beam_cad_locked(sel_s_idx, False)
                st.session_state.layout_rev = lrev + 1
                st.rerun()
        with b3:
            if st.button(
                "📋 Áp bản vẽ dầm này cho mọi tầng",
                width="stretch",
                key=f"btn_copy_beam_cad_all_{ver}_{sel_s_idx}",
                help="Sao chép toàn bộ bố trí dầm (gồm dầm lưới, tiết diện b×h, Dầm biên/Dầm giữa và cả các dầm phụ đã vẽ) sang tất cả các tầng khác.",
            ):
                src_grid = {
                    b.beam_id: (b.beam_type, b.position_role, int(b.b_mm), int(b.h_mm), bool(b.active))
                    for b in story.beams
                    if not b.is_secondary
                }
                src_secs = [copy.deepcopy(b) for b in story.beams if b.is_secondary and b.active]
                for _si_a, _st_a in enumerate(info.stories):
                    if _si_a == sel_s_idx:
                        continue
                    kept_grid: List[StoryBeam] = []
                    for _bm_a in _st_a.beams:
                        if not _bm_a.is_secondary:
                            if _bm_a.beam_id in src_grid:
                                bt_a, pr_a, bb_a, bh_a, act_a = src_grid[_bm_a.beam_id]
                                _bm_a.beam_type = bt_a
                                _bm_a.position_role = pr_a
                                _bm_a.b_mm = bb_a
                                _bm_a.h_mm = bh_a
                                _bm_a.active = act_a
                            kept_grid.append(_bm_a)
                    cloned_secs: List[StoryBeam] = []
                    for _k_s, _sb in enumerate(src_secs, start=1):
                        _cb = copy.deepcopy(_sb)
                        _cb.beam_id = f"DP-{_si_a}-{_k_s}-{lrev}"
                        cloned_secs.append(_cb)
                    _st_a.beams = kept_grid + cloned_secs
                    info.beam_draw_confirmed[str(_si_a)] = True
                    info.set_beam_cad_locked(_si_a, beam_is_locked)
                _invalidate_prelim_cache()
                st.session_state.layout_rev = lrev + 1
                st.session_state.prelim_reset_rev += 1
                st.rerun()

    _topo_bm = validate_story_topology(info, sel_s_idx)
    for _te in _topo_bm.errors:
        if "Dầm" in _te:
            st.error(_te)
    for _tw in _topo_bm.warnings:
        if "Dầm" in _tw:
            st.warning(_tw)

    if beam_is_drawn:
        _chk_m = check_story_cad_model(info, sel_s_idx)
        _n_err_m = int(_chk_m["error_count"])
        _n_warn_m = int(_chk_m["warning_count"])
        _n_fix_m = int(_chk_m["fixable_count"])
        if _n_err_m > 0 or _n_warn_m > 0 or _chk_m["fem_mode_advice"] == "3D_RECOMMENDED":
            _chk_hdr = (
                f"🩺 Check Model FEM ({slab_lvl_lbl}): {_n_err_m} lỗi đỏ • {_n_warn_m} lưu ý"
                + (" • 🧭 Khuyến nghị FEM 3D" if _chk_m["fem_mode_advice"] == "3D_RECOMMENDED" else "")
            )
            with st.expander(_chk_hdr, expanded=(_n_err_m > 0)):
                for _ci in _chk_m["issues"]:
                    _c_txt = f"**[{_ci['code']}] {_ci['title']}** — {_ci['detail']} *Gợi ý:* {_ci['fix']}"
                    if _ci["severity"] == "error":
                        st.error(_c_txt)
                    else:
                        st.warning(_c_txt)
                if _chk_m["fem_reasons"]:
                    st.info("🧭 **Khuyến nghị nguồn nội lực Bước 3 (FEM 3D 6-DOF):** " + " • ".join(_chk_m["fem_reasons"]))
                if _n_fix_m > 0 and not beam_is_locked:
                    if st.button(
                        f"🔧 Tự hàn nút dầm hở gối & dọn dầm trùng ({_n_fix_m} lỗi có thể sửa)",
                        key=f"btn_auto_weld_bm_{ver}_{sel_s_idx}",
                        type="primary",
                        help="Tự động bắt khít các đầu dầm phụ/console bị hở gối (≤ 280 mm) vào cột hoặc dầm đỡ gần nhất và xóa đoạn dầm trùng/rác.",
                    ):
                        _w_res = auto_weld_story_beams(info, sel_s_idx, tol_m=0.28)
                        _invalidate_prelim_cache()
                        st.session_state.layout_rev = lrev + 1
                        st.toast(
                            f"🔧 Đã hàn {_w_res['welded_endpoints']} đầu dầm, xóa {_w_res['removed_duplicates']} trùng & {_w_res['removed_micro']} đoạn rác.",
                            icon="✅",
                        )
                        st.rerun()

    # =========================================================================
    # PHẦN 3 (BÊN DƯỚI KHUNG BẢN VẼ): BẢNG KÍCH THƯỚC SƠ BỘ DẦM ĐÃ CHỐT
    # =========================================================================
    if beam_is_drawn and beam_is_locked:
        st.markdown("---")
        confirmed_rows = build_confirmed_story_beam_rows(
            info=info,
            story_index=sel_s_idx,
            slab_lvl_lbl=slab_lvl_lbl,
            story_beam_els=story_beam_els,
            draft=draft,
        )
        n_total = len(confirmed_rows)
        n_floating = sum(1 for r in confirmed_rows if "Không có gối tựa" in str(r["Liên kết gối"]))
        n_small = sum(1 for r in confirmed_rows if "< Sơ bộ" in str(r["Đánh giá"]))

        st.markdown(f"**3. Bảng Kích thước Sơ bộ Dầm Đã Chốt — {slab_lvl_lbl} ({n_total} đoạn dầm thực tế — đồng bộ sang Tab Sơ bộ toàn nhà)**")
        m1, m2, m3 = st.columns(3, gap="small")
        m1.metric("Tổng số đoạn dầm trên bản vẽ", f"{n_total} đoạn")
        m2.metric("Dầm chưa có gối tựa", f"{n_floating} đoạn")
        m3.metric("Dầm nhỏ hơn Sơ bộ TCVN", f"{n_small} đoạn")

        if n_small > 0:
            st.warning(f"⚠️ Có **{n_small} đoạn dầm** đang chọn tiết diện nhỏ hơn kích thước sơ bộ TCVN 5574:2018. Nhấn **✏️ Sửa bản vẽ {slab_lvl_lbl}** nếu muốn tăng chiều cao h.")
        if n_floating > 0:
            st.warning(f"⚠️ Có **{n_floating} đoạn dầm** chưa chạm cột hoặc dầm đỡ nào ở 2 đầu — hãy mở khóa CAD để bắt điểm lại vào cột/dầm chính!")

        if confirmed_rows:
            st.dataframe(pd.DataFrame(confirmed_rows), width="stretch", hide_index=True)
    elif beam_is_drawn:
        st.caption(
            f"💡 Chỉnh sửa trực tiếp dầm trên bản vẽ (chọn đổi b×h, vẽ thêm dầm phụ/console, Move/Copy, xóa), sau đó nhấn **🔒 Chốt bản vẽ {slab_lvl_lbl}** để sinh Bảng kích thước sơ bộ dầm thực tế và đồng bộ sang Tab Sơ bộ toàn nhà."
        )

    return False
