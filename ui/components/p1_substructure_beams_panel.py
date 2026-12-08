"""Sub-tab 2–4 (Giằng móng, Đà kiềng & Ram dốc Hầm) trong Tab 5 Phần ngầm — tách từ p1_substructure_tab.py."""

from __future__ import annotations

import hashlib
import json
import math
from typing import Any, Callable, Dict, List, Optional, Tuple

import pandas as pd
import streamlit as st

from models.substructure_model import (
    TIE_DIRECTION_MODES,
    ResolvedSubstructure,
    SubstructureBeamConfig,
    apply_tie_direction_preset,
    get_or_sync_substructure_config,
    save_substructure_config,
    sync_foundation_depth_with_neck,
)
from ui.components.foundation_plan_2d import (
    auto_align_foundations_from_columns,
    calc_auto_pile_cap_dims,
    ensure_foundation_layout,
    flip_all_orientations,
    get_effective_footing_xy_dims,
    get_pile_local_offsets,
)
from utils.layered_plan_2d import (
    plot_substructure_cad_tcvn,
    plot_substructure_elevation_2d,
)
from ui.components.p1_substructure_helpers import (
    _CORNER_SIDE_CODES,
    _CORNER_SIDE_OPTIONS,
    _CORNER_SIDE_TO_LBL,
    _DK_POS_LABELS,
    _DK_POS_LBL_TO_MODE,
    _DK_POS_MODE_TO_LBL,
    _EDGE_SIDE_CODES,
    _EDGE_SIDE_OPTIONS,
    _EDGE_SIDE_TO_LBL,
    _FND_POS_CODES,
    _FND_POS_CODE_TO_LBL,
    _FND_POS_MODE_OPTIONS,
    _STRIP_DIR_LABELS,
    _STRIP_POS_CODES,
    _STRIP_POS_OPTIONS,
    _STRIP_POS_TO_LBL,
    _axis_tributary_area_m2,
    _build_cad_foundations_from_layout,
    _decode_edge_side,
    _encode_edge_side,
    _inject_sticky_substructure_css,
    _pick_closest_opt,
    _render_foundation_tcvn_guide,
    _sync_draft_changes_into_layout,
    get_default_substructure_layer_visibility,
    suggest_substructure_by_stories,
    sync_single_foundation_to_draft,
)


def render_substructure_beams_panel(active_sub: str, ctx: Dict[str, Any]) -> None:
    """Hiển thị và cập nhật Giằng móng, Đà kiềng và Ram dốc Tầng hầm."""
    _above_preview = ctx.get("_above_preview")
    _bm_mode_lbl = ctx.get("_bm_mode_lbl")
    _dk_lbl_ui = ctx.get("_dk_lbl_ui")
    _ramp_slope_pct = ctx.get("_ramp_slope_pct")
    active_tie_edges = ctx.get("active_tie_edges")
    align_txt = ctx.get("align_txt")
    all_dk_on = ctx.get("all_dk_on")
    allowed_dirs = ctx.get("allowed_dirs")
    b = ctx.get("b")
    b_opts = ctx.get("b_opts")
    bm = ctx.get("bm")
    cfg = ctx.get("cfg")
    cur_dir_mode = ctx.get("cur_dir_mode")
    def_db = ctx.get("def_db")
    def_dh = ctx.get("def_dh")
    def_tb = ctx.get("def_tb")
    def_th = ctx.get("def_th")
    dir_keys = ctx.get("dir_keys")
    dk_b_opts = ctx.get("dk_b_opts")
    dk_df = ctx.get("dk_df")
    dk_h_opts = ctx.get("dk_h_opts")
    dk_rows = ctx.get("dk_rows")
    edited_dk_df = ctx.get("edited_dk_df")
    edited_tie_df = ctx.get("edited_tie_df")
    filtered_ties = ctx.get("filtered_ties")
    grid = ctx.get("grid")
    h_opts = ctx.get("h_opts")
    has_bm = ctx.get("has_bm")
    idx = ctx.get("idx")
    info = ctx.get("info")
    is_edge_eff = ctx.get("is_edge_eff")
    is_suppressed = ctx.get("is_suppressed")
    neck_h = ctx.get("neck_h")
    p = ctx.get("p")
    pid = ctx.get("pid")
    pm = ctx.get("pm")
    pm_lbl = ctx.get("pm_lbl")
    qb1 = ctx.get("qb1")
    qb2 = ctx.get("qb2")
    qb3 = ctx.get("qb3")
    qp1 = ctx.get("qp1")
    qp2 = ctx.get("qp2")
    qp3 = ctx.get("qp3")
    qp4 = ctx.get("qp4")
    quick_dk_b = ctx.get("quick_dk_b")
    quick_dk_h = ctx.get("quick_dk_h")
    quick_tie_b = ctx.get("quick_tie_b")
    quick_tie_h = ctx.get("quick_tie_h")
    rc1 = ctx.get("rc1")
    rc2 = ctx.get("rc2")
    rc3 = ctx.get("rc3")
    row = ctx.get("row")
    rt_cur = ctx.get("rt_cur")
    rt_opts = ctx.get("rt_opts")
    same_elev = ctx.get("same_elev")
    sel_dir_mode = ctx.get("sel_dir_mode")
    soil = ctx.get("soil")
    tbl_rev = ctx.get("tbl_rev")
    tie_by_id = ctx.get("tie_by_id")
    tie_df = ctx.get("tie_df")
    tie_rows = ctx.get("tie_rows")
    ver = ctx.get("ver")
    z_plinth_str = ctx.get("z_plinth_str")
    z_tie_str = ctx.get("z_tie_str")
    if active_sub == "tie":
        with st.container(border=True):
            st.markdown(f"**🔗 Giằng móng — Cốt đỉnh móng ({z_tie_str})**")
            dir_keys = list(TIE_DIRECTION_MODES.keys())
            cur_dir_mode = cfg.tie_direction_mode if cfg.tie_direction_mode in dir_keys else "XY"

            sel_dir_mode = st.selectbox(
                "✍️ Phương bố trí giằng móng:",
                options=dir_keys,
                index=dir_keys.index(cur_dir_mode),
                format_func=lambda k: TIE_DIRECTION_MODES[k],
                key=f"sub_tie_dir_mode_{ver}",
                help="Chọn bố trí hệ giằng móng theo 1 phương hay cả 2 phương (khuyến nghị X + Y cho móng cọc hoặc đất yếu).",
            )

            if sel_dir_mode != cfg.tie_direction_mode:
                apply_tie_direction_preset(
                    cfg,
                    sel_dir_mode,
                    grid.x_spans_m,
                    grid.y_spans_m,
                    x_labels=grid.x_labels,
                    y_labels=grid.y_labels,
                    active_axes=(info.get_active_column_axes() if hasattr(info, "get_active_column_axes") else None),
                )
                save_substructure_config(info, cfg)
                st.session_state[f"sub_tbl_rev_{ver}"] = tbl_rev + 1
                st.rerun()

            if sel_dir_mode == "none":
                for p in cfg.tie_pairs:
                    p.enabled = False
                st.info("ℹ️ Đang chọn **Không bố trí giằng móng**. Toàn bộ giằng móng đã được tắt.")
            else:
                allowed_dirs = {"X"} if sel_dir_mode == "X" else ({"Y"} if sel_dir_mode == "Y" else {"X", "Y"})
                for p in cfg.tie_pairs:
                    if p.axis_dir not in allowed_dirs:
                        p.enabled = False

                filtered_ties = [p for p in cfg.tie_pairs if p.axis_dir in allowed_dirs]
                b_opts = [150, 200, 220, 250, 300, 350, 400]
                h_opts = [250, 300, 350, 400, 450, 500, 600, 700]
                def_tb = cfg.default_tie_b_mm if cfg.default_tie_b_mm in b_opts else 200
                def_th = cfg.default_tie_h_mm if cfg.default_tie_h_mm in h_opts else 400

                qb1, qb2, qb3 = st.columns([1.0, 1.0, 1.15], gap="small")
                with qb1:
                    quick_tie_b = int(
                        st.selectbox(
                            "Rộng b_GM (mm)",
                            b_opts,
                            index=b_opts.index(def_tb),
                            key=f"sub_q_tie_b_{ver}_{tbl_rev}",
                            help="Bề rộng tiết diện giằng móng nối các đài/đế móng (mm), thường chọn 250–300 mm.",
                        )
                    )
                with qb2:
                    quick_tie_h = int(
                        st.selectbox(
                            "Cao h_GM (mm)",
                            h_opts,
                            index=h_opts.index(def_th),
                            key=f"sub_q_tie_h_{ver}_{tbl_rev}",
                            help="Chiều cao tiết diện giằng móng (mm), thường chọn 400–600 mm để khử lún lệch và mô-men lệch tâm.",
                        )
                    )
                with qb3:
                    st.markdown("<div style='height: 28px;'></div>", unsafe_allow_html=True)
                    if st.button(
                        "Gán nhanh b×h GM",
                        key=f"sub_btn_q_tie_{ver}",
                        width="stretch",
                        help="Áp dụng đồng loạt tiết diện b×h vừa chọn cho toàn bộ các đoạn giằng móng đang hiển thị.",
                    ):
                        cfg.default_tie_b_mm = quick_tie_b
                        cfg.default_tie_h_mm = quick_tie_h
                        for p in filtered_ties:
                            p.b_mm = quick_tie_b
                            p.h_mm = quick_tie_h
                        save_substructure_config(info, cfg)
                        st.session_state[f"sub_tbl_rev_{ver}"] = tbl_rev + 1
                        st.rerun()

                tie_rows = [
                    {
                        "pair_id": p.pair_id,
                        "Bố trí": bool(p.enabled),
                        "Tên GM": str(p.name),
                        "Phương": str(p.axis_dir),
                        "L (m)": round(float(p.length_m), 2),
                        "b (mm)": int(p.b_mm),
                        "h (mm)": int(p.h_mm),
                    }
                    for p in filtered_ties
                ]
                tie_df = pd.DataFrame(tie_rows)
                edited_tie_df = st.data_editor(
                    tie_df,
                    key=f"sub_tie_pairs_ed_{ver}_{sel_dir_mode}_{tbl_rev}",
                    hide_index=True,
                    width="stretch",
                    height=min(360, 44 + 35 * max(1, len(tie_rows))),
                    column_config={
                        "pair_id": st.column_config.TextColumn("Cặp móng", disabled=True, width="small"),
                        "Bố trí": st.column_config.CheckboxColumn("Giằng?", width="small"),
                        "Tên GM": st.column_config.TextColumn("Ký hiệu", width="small"),
                        "Phương": st.column_config.TextColumn("Phương", disabled=True, width="small"),
                        "L (m)": st.column_config.NumberColumn("L (m)", disabled=True, format="%.2f", width="small"),
                        "b (mm)": st.column_config.NumberColumn("b (mm)", min_value=150, max_value=600, step=10, width="small"),
                        "h (mm)": st.column_config.NumberColumn("h (mm)", min_value=200, max_value=1000, step=50, width="small"),
                    },
                )
                tie_by_id = {p.pair_id: p for p in cfg.tie_pairs}
                for _, row in edited_tie_df.iterrows():
                    pid = str(row["pair_id"])
                    if pid in tie_by_id:
                        tie_by_id[pid].enabled = bool(row["Bố trí"])
                        tie_by_id[pid].name = str(row["Tên GM"] or pid).strip()
                        tie_by_id[pid].b_mm = int(row["b (mm)"] or 200)
                        tie_by_id[pid].h_mm = int(row["h (mm)"] or 400)

    # ==================================================================
    # SUB-TAB 3: ĐÀ KIỀNG (CỐT TẦNG 1: ±0.000 m — CÓ XÁC ĐỊNH ĐÀ KIỀNG BIÊN / GIỮA)
    # ==================================================================
    elif active_sub == "plinth":
        with st.container(border=True):
            st.markdown(f"**📏 {_dk_lbl_ui} — Cốt Tầng 1 ({z_plinth_str})**")
            dk_b_opts = [150, 200, 220, 250, 300]
            dk_h_opts = [200, 250, 300, 350, 400, 450, 500]
            def_db = cfg.default_plinth_b_mm if cfg.default_plinth_b_mm in dk_b_opts else 200
            def_dh = cfg.default_plinth_h_mm if cfg.default_plinth_h_mm in dk_h_opts else 350

            qp1, qp2, qp3, qp4 = st.columns([0.95, 0.95, 1.05, 0.95], gap="small")
            with qp1:
                quick_dk_b = int(
                    st.selectbox(
                        "Rộng b_ĐK (mm)",
                        dk_b_opts,
                        index=dk_b_opts.index(def_db),
                        key=f"sub_q_dk_b_{ver}_{tbl_rev}",
                        help="Bề rộng tiết diện đà kiềng / dầm nắp hầm cốt ±0.000 (mm), thường ≥ bề dày tường tầng 1.",
                    )
                )
            with qp2:
                quick_dk_h = int(
                    st.selectbox(
                        "Cao h_ĐK (mm)",
                        dk_h_opts,
                        index=dk_h_opts.index(def_dh),
                        key=f"sub_q_dk_h_{ver}_{tbl_rev}",
                        help="Chiều cao tiết diện đà kiềng / dầm nắp hầm cốt ±0.000 (mm), thường chọn 350–500 mm.",
                    )
                )
            with qp3:
                st.markdown("<div style='height: 28px;'></div>", unsafe_allow_html=True)
                if st.button(
                    "Gán nhanh b×h ĐK",
                    key=f"sub_btn_q_dk_{ver}",
                    width="stretch",
                    help="Áp dụng đồng loạt tiết diện b×h vừa chọn cho toàn bộ các đoạn đà kiềng.",
                ):
                    cfg.default_plinth_b_mm = quick_dk_b
                    cfg.default_plinth_h_mm = quick_dk_h
                    for b in cfg.plinth_beams:
                        b.b_mm = quick_dk_b
                        b.h_mm = quick_dk_h
                    save_substructure_config(info, cfg)
                    st.session_state[f"sub_tbl_rev_{ver}"] = tbl_rev + 1
                    st.rerun()
            with qp4:
                st.markdown("<div style='height: 28px;'></div>", unsafe_allow_html=True)
                all_dk_on = all(b.enabled for b in cfg.plinth_beams) if cfg.plinth_beams else False
                if st.button(
                    "Tắt hết ĐK" if all_dk_on else "Bật hết ĐK",
                    key=f"sub_btn_tgl_dk_{ver}",
                    width="stretch",
                    help="Bật hoặc tắt nhanh toàn bộ hệ đà kiềng tại cốt ±0.000.",
                ):
                    for b in cfg.plinth_beams:
                        b.enabled = not all_dk_on
                    save_substructure_config(info, cfg)
                    st.session_state[f"sub_tbl_rev_{ver}"] = tbl_rev + 1
                    st.rerun()

            st.caption(
                "🧭 **Căn biên Đà kiềng:** Chọn cột **Vị trí ĐK** là *Đà kiềng biên* (mép ngoài phẳng trục biên, ăn vào trong nhà), "
                "*Đà kiềng giữa* (đồng tâm trục) hoặc *Tự động* theo cột biên/giữa."
            )

            active_tie_edges = {p.edge_key for p in cfg.tie_pairs if p.enabled}
            same_elev = abs(neck_h) <= 1e-6

            dk_rows = []
            for b in cfg.plinth_beams:
                is_suppressed = same_elev and b.enabled and (b.edge_key in active_tie_edges)
                pm = str(getattr(b, "position_mode", "auto") or "auto")
                pm_lbl = _DK_POS_MODE_TO_LBL.get(pm, "Tự động")
                is_edge_eff = abs(float(getattr(b, "dx_off_m", 0.0) or 0.0)) > 1e-5 or abs(float(getattr(b, "dy_off_m", 0.0) or 0.0)) > 1e-5
                align_txt = "Tự loại (trùng GM)" if is_suppressed else (
                    ("Biên (căn mép)" if is_edge_eff else "Giữa (đồng tâm)") if b.enabled else "—"
                )
                dk_rows.append(
                    {
                        "segment_id": b.segment_id,
                        "Bố trí": bool(b.enabled),
                        "Tên ĐK": str(b.name),
                        "Vị trí ĐK": pm_lbl,
                        "b (mm)": int(b.b_mm),
                        "h (mm)": int(b.h_mm),
                        "L (m)": round(float(b.length_m), 2),
                        "Căn biên": align_txt,
                    }
                )
            dk_df = pd.DataFrame(dk_rows)
            edited_dk_df = st.data_editor(
                dk_df,
                key=f"sub_plinth_ed_{ver}_{tbl_rev}",
                hide_index=True,
                width="stretch",
                height=min(380, 44 + 35 * max(1, len(dk_rows))),
                column_config={
                    "segment_id": st.column_config.TextColumn("Nhịp trục", disabled=True, width="small"),
                    "Bố trí": st.column_config.CheckboxColumn("ĐK?", width="small"),
                    "Tên ĐK": st.column_config.TextColumn("Ký hiệu", width="small"),
                    "Vị trí ĐK": st.column_config.SelectboxColumn(
                        "Vị trí ĐK",
                        options=_DK_POS_LABELS,
                        required=True,
                        width="medium",
                        help="Xác định đoạn đà kiềng là Đà kiềng biên (căn mép ngoài phẳng trục) hay Đà kiềng giữa (đồng tâm trục).",
                    ),
                    "b (mm)": st.column_config.NumberColumn("b (mm)", min_value=150, max_value=500, step=10, width="small"),
                    "h (mm)": st.column_config.NumberColumn("h (mm)", min_value=200, max_value=800, step=50, width="small"),
                    "L (m)": st.column_config.NumberColumn("L (m)", disabled=True, format="%.2f", width="small"),
                    "Căn biên": st.column_config.TextColumn("Căn biên thực tế", disabled=True, width="medium"),
                },
            )
            for idx, row in edited_dk_df.iterrows():
                if idx < len(cfg.plinth_beams):
                    cfg.plinth_beams[idx].enabled = bool(row["Bố trí"])
                    cfg.plinth_beams[idx].name = str(row["Tên ĐK"] or f"DK{idx+1}").strip()
                    cfg.plinth_beams[idx].position_mode = _DK_POS_LBL_TO_MODE.get(str(row["Vị trí ĐK"] or "Tự động"), "auto")
                    cfg.plinth_beams[idx].b_mm = int(row["b (mm)"] or 200)
                    cfg.plinth_beams[idx].h_mm = int(row["h (mm)"] or 350)

            if soil is not None:
                with st.expander("⚙️ Tùy chọn tải tường dự phòng trên Đà kiềng (nếu không nhập chi tiết ở Bước 2)", expanded=False):
                    soil.tie_beam_wall_load_kN_m = float(
                        st.number_input(
                            "✍️ Tải tường xây Tầng 1 đều trên ĐK/GM (kN/m, tiêu chuẩn):",
                            min_value=0.0,
                            max_value=40.0,
                            value=float(getattr(soil, "tie_beam_wall_load_kN_m", 0.0) or 0.0),
                            step=0.5,
                            key=f"sub_dk_wall_load_{ver}",
                            help="Giá trị dự phòng (mặc định 0.0 vì tải tường tầng 1 được khai báo chi tiết từng trục tại Bước 2 → 2. Tải Tường).",
                        )
                    )

    # ==================================================================
    # SUB-TAB 4: HÌNH HỌC RAM DỐC TẦNG HẦM (CHỈ HIỆN KHI BẬT HẦM Ở TAB 1)
    # ==================================================================
    elif active_sub == "ramp" and bm is not None and has_bm:
        with st.container(border=True):
            st.markdown("**🚗 Cấu tạo Hình học Ram dốc Tầng hầm**")
            _bm_mode_lbl = "Bán hầm (nổi 1 phần)" if str(bm.mode) == "ban_ham" else "Tầng hầm chìm hoàn toàn"
            _above_preview = 0.0 if bm.mode == "ham_chim" else max(0.0, float(bm.clear_height_m) - float(bm.buried_depth_m))
            st.caption(
                f"📌 **Hình học hầm (SSOT Tab 1):** {_bm_mode_lbl} • Thông thủy **{float(bm.clear_height_m):.2f} m** • "
                f"Chôn đất **-{float(bm.buried_depth_m):.2f} m** (nổi **+{_above_preview:.2f} m**) • "
                f"Vách **{int(bm.wall_thick_mm)} mm** • Đáy **{int(bm.bottom_slab_mm)} mm**."
            )

            if bool(bm.has_ramp):
                rc1, rc2, rc3 = st.columns(3, gap="small")
                with rc1:
                    bm.ramp_length_m = float(
                        st.number_input(
                            "✍️ Dài ram dốc (m)",
                            2.5,
                            15.0,
                            float(bm.ramp_length_m or 5.5),
                            0.5,
                            key=f"sub_bm_rl_{ver}",
                            help="Chiều dài chiếu bằng của đoạn ram dốc xe xuống hầm (m); độ dốc khuyến nghị ≤ 15–18%.",
                        )
                    )
                with rc2:
                    bm.ramp_width_m = float(
                        st.number_input(
                            "✍️ Rộng ram dốc (m)",
                            2.0,
                            5.0,
                            float(bm.ramp_width_m or 2.8),
                            0.1,
                            key=f"sub_bm_rw_{ver}",
                            help="Chiều rộng thông thủy của ram dốc xe (m); nhà phố thường chọn 2.6–3.2 m.",
                        )
                    )
                with rc3:
                    rt_opts = [150, 180, 200, 220, 250]
                    rt_cur = int(getattr(bm, "ramp_slab_mm", 180) or 180)
                    if rt_cur not in rt_opts:
                        rt_cur = 180
                    bm.ramp_slab_mm = int(
                        st.selectbox(
                            "✍️ Dày bản ram dốc (mm)",
                            rt_opts,
                            index=rt_opts.index(rt_cur),
                            key=f"sub_bm_rt_{ver}",
                            help="Chiều dày bản BTCT ram dốc xe xuống hầm theo TCVN 5574:2018 (nhà phố thường chọn 180–200 mm).",
                        )
                    )
                _ramp_slope_pct = round((float(bm.buried_depth_m or 1.6) / max(float(bm.ramp_length_m or 5.5), 1.0)) * 100.0, 1)
                if _ramp_slope_pct > 18.0:
                    st.warning(
                        f"⚠️ Độ dốc ram dốc ước tính **i = {_ramp_slope_pct:.1f}%** (> 18%): "
                        f"xe gầm thấp dễ cạ gầm — nên kéo dài ram dốc ≥ **{float(bm.buried_depth_m)/0.18:.1f} m** hoặc làm vuốt chuyển tiếp 2 đầu."
                    )
                else:
                    st.success(f"✅ Độ dốc ram dốc ước tính: **i = {_ramp_slope_pct:.1f}%** (đạt khuyến nghị ≤ 18% cho ô tô).")
            else:
                st.info("ℹ️ Tầng hầm hiện **chưa bật Ram dốc** (có thể bật lại tại **Tab 1 — Thông tin dự án**).")

            st.info(
                "🏗️ **Áp lực đất–nước, hoạt tải mặt đất ngoài, mực nước ngầm & giải pháp chống đẩy nổi Tầng hầm** "
                "nằm tại **Bước 2 → 5. Tải trọng Hầm**."
            )
    ctx["p"] = p
