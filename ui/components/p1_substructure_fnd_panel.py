"""Sub-tab 1 (Móng) trong Tab 5 Phần ngầm — tách gọn từ p1_substructure_tab.py."""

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


def render_substructure_fnd_panel(ctx: Dict[str, Any]) -> None:
    """Hiển thị và cập nhật cấu hình Móng (Móng đơn / Móng băng / Móng cọc ép)."""
    _cfm_msg = ctx.get("_cfm_msg")
    _pop = ctx.get("_pop")
    ab1 = ctx.get("ab1")
    ab2 = ctx.get("ab2")
    bx = ctx.get("bx")
    bx_a = ctx.get("bx_a")
    changed_pos_rule = ctx.get("changed_pos_rule")
    cur_it = ctx.get("cur_it")
    cur_or = ctx.get("cur_or")
    cur_pos = ctx.get("cur_pos")
    cur_s = ctx.get("cur_s")
    cur_s_pos = ctx.get("cur_s_pos")
    cur_sdir = ctx.get("cur_sdir")
    cur_side = ctx.get("cur_side")
    dim_txt = ctx.get("dim_txt")
    draft = ctx.get("draft")
    ed_act = ctx.get("ed_act")
    ed_b = ctx.get("ed_b")
    ed_ex = ctx.get("ed_ex")
    ed_ey = ctx.get("ed_ey")
    ed_h = ctx.get("ed_h")
    ed_l = ctx.get("ed_l")
    ed_np = ctx.get("ed_np")
    ed_or = ctx.get("ed_or")
    ed_pos = ctx.get("ed_pos")
    ed_s_act = ctx.get("ed_s_act")
    ed_s_bw = ctx.get("ed_s_bw")
    ed_s_e = ctx.get("ed_s_e")
    ed_s_pos = ctx.get("ed_s_pos")
    ed_s_w = ctx.get("ed_s_w")
    ed_side_code = ctx.get("ed_side_code")
    empty_cols = ctx.get("empty_cols")
    ex_ov = ctx.get("ex_ov")
    ey_ov = ctx.get("ey_ov")
    fnd_els = ctx.get("fnd_els")
    fnd_rev = ctx.get("fnd_rev")
    fnd_rev_key = ctx.get("fnd_rev_key")
    ft = ctx.get("ft")
    gh1 = ctx.get("gh1")
    gh2 = ctx.get("gh2")
    highlight_uid = ctx.get("highlight_uid")
    ic1 = ctx.get("ic1")
    ic2 = ctx.get("ic2")
    id1 = ctx.get("id1")
    id2 = ctx.get("id2")
    ie1 = ctx.get("ie1")
    ie2 = ctx.get("ie2")
    info = ctx.get("info")
    is_pile = ctx.get("is_pile")
    is_prelim_suggested = ctx.get("is_prelim_suggested")
    is_strip = ctx.get("is_strip")
    it = ctx.get("it")
    item_map = ctx.get("item_map")
    items = ctx.get("items")
    layout = ctx.get("layout")
    ly = ctx.get("ly")
    ly_a = ctx.get("ly_a")
    new_ec = ctx.get("new_ec")
    new_sdir = ctx.get("new_sdir")
    new_sp = ctx.get("new_sp")
    old_e = ctx.get("old_e")
    old_ex = ctx.get("old_ex")
    old_ey = ctx.get("old_ey")
    old_np = ctx.get("old_np")
    old_side = ctx.get("old_side")
    orient_opts = ctx.get("orient_opts")
    pc1 = ctx.get("pc1")
    pc2 = ctx.get("pc2")
    pile_sec = ctx.get("pile_sec")
    render_foundation_inputs_cb = ctx.get("render_foundation_inputs_cb")
    s = ctx.get("s")
    sc1 = ctx.get("sc1")
    sc2 = ctx.get("sc2")
    sdir_keys = ctx.get("sdir_keys")
    sel_lbl = ctx.get("sel_lbl")
    stp = ctx.get("stp")
    strip_map = ctx.get("strip_map")
    strips = ctx.get("strips")
    user_dragged_ecc = ctx.get("user_dragged_ecc")
    ver = ctx.get("ver")
    with st.container(border=True):
        gh1, gh2 = st.columns([2.1, 1.0], gap="small")
        with gh1:
            st.markdown("**⚙️ Quy cách & Tinh chỉnh từng móng (tự căn theo cột)**")
        with gh2:
            _pop = getattr(st, "popover", None)
            if _pop is not None:
                with _pop("📖 Hướng dẫn TCVN", width="stretch"):
                    _render_foundation_tcvn_guide()
            elif st.button(
                "📖 Hướng dẫn TCVN",
                key=f"sub_fnd_guide_btn_{ver}",
                width="stretch",
                help="Mở bảng hướng dẫn chọn thông số mặt bằng móng theo TCVN 9362, 5574 và 10304.",
            ):
                st.session_state[f"sub_fnd_guide_open_{ver}"] = not st.session_state.get(f"sub_fnd_guide_open_{ver}", False)

        if getattr(st, "popover", None) is None and st.session_state.get(f"sub_fnd_guide_open_{ver}", False):
            _render_foundation_tcvn_guide()

        # Hàng nút thao tác nhanh (đã bỏ nút Căn theo vị trí cột vì hệ thống tự căn liên tục)
        ab1, ab2 = st.columns(2, gap="small")
        with ab1:
            if st.button(
                "🧭 Đảo hướng toàn bộ",
                key=f"sub_fnd_flip_all_{ver}",
                width="stretch",
                help="Đảo nhanh hướng đặt cạnh dài toàn bộ đế móng / đài cọc giữa Phương X và Phương Y.",
            ):
                flip_all_orientations(info, layout)
                auto_align_foundations_from_columns(info, layout, force_non_concentric=False)
                st.session_state[fnd_rev_key] = fnd_rev + 1
                st.rerun()
        with ab2:
            if st.button(
                "📐 Đặt đồng tâm tất cả (e=0)",
                key=f"sub_fnd_center_all_{ver}",
                width="stretch",
                help="Đặt toàn bộ móng về trạng thái Móng giữa đồng tâm với tim cột (ex = ey = 0).",
            ):
                if is_strip:
                    for stp in layout.get("strips", []):
                        stp["position_override"] = "inner"
                        stp["concentric"] = True
                        stp["manual_ecc"] = False
                        stp["ecc_m"] = 0.0
                else:
                    for it in layout.get("items", []):
                        it["position_override"] = "inner"
                        it["concentric"] = True
                        it["manual_ecc"] = False
                        it["ecc_x_m"] = 0.0
                        it["ecc_y_m"] = 0.0
                st.session_state[fnd_rev_key] = fnd_rev + 1
                st.rerun()

        if is_strip:
            sdir_keys = list(_STRIP_DIR_LABELS.keys())
            cur_sdir = str(layout.get("strip_direction", "Y"))
            new_sdir = st.selectbox(
                "✍️ Hướng hệ móng băng chính:",
                sdir_keys,
                index=sdir_keys.index(cur_sdir) if cur_sdir in sdir_keys else 0,
                format_func=lambda k: _STRIP_DIR_LABELS[k],
                key=f"sub_fnd_strip_dir_{ver}_{fnd_rev}",
                help="Chọn phương đặt dải móng băng chính (dọc trục X, dọc trục Y hay giao thoa 2 phương).",
            )
            if new_sdir != cur_sdir:
                layout["strip_direction"] = new_sdir
                for stp in layout.get("strips", []):
                    stp["active"] = (new_sdir == "XY") or (stp.get("axis_dir") == new_sdir)
                st.session_state[fnd_rev_key] = fnd_rev + 1
                st.rerun()

        if is_pile:
            pc1, pc2 = st.columns(2, gap="small")
            with pc1:
                new_sp = st.number_input(
                    "✍️ Khoảng cách tim cọc (×D)",
                    2.5,
                    4.5,
                    float(layout.get("pile_spacing_d", 3.0) or 3.0),
                    0.5,
                    key=f"sub_fnd_pile_spd_{ver}_{fnd_rev}",
                    help="Khoảng cách tối thiểu giữa tim 2 cọc liền kề theo cạnh cọc D (TCVN 10304:2025 quy định ≥ 3.0·D).",
                )
            with pc2:
                new_ec = st.number_input(
                    "✍️ Mép cọc → mép đài (m)",
                    0.15,
                    0.50,
                    float(layout.get("pile_edge_clear_m", 0.25) or 0.25),
                    0.05,
                    key=f"sub_fnd_pile_ec_{ver}_{fnd_rev}",
                    help="Khoảng cách từ mép ngoài cọc đến mép đài cọc (m); khuyến nghị 0.20–0.25 m.",
                )
            if abs(new_sp - float(layout.get("pile_spacing_d", 3.0) or 3.0)) > 1e-4 or abs(new_ec - float(layout.get("pile_edge_clear_m", 0.25) or 0.25)) > 1e-4:
                layout["pile_spacing_d"] = float(new_sp)
                layout["pile_edge_clear_m"] = float(new_ec)
                pile_sec = int(getattr(info.soil, "pile_section_mm", 250) or 250)
                for it in layout.get("items", []):
                    bx, ly = calc_auto_pile_cap_dims(int(it.get("n_piles", 2)), it.get("orientation", "Phương X"), pile_sec, new_sp, new_ec)
                    it["b_m"], it["l_m"] = bx, ly
                auto_align_foundations_from_columns(info, layout, force_non_concentric=False)
                st.session_state[fnd_rev_key] = fnd_rev + 1
                st.rerun()

        st.divider()
        st.markdown("**🎯 Chọn & tinh chỉnh từng móng (tự phát sáng trên bản vẽ bên phải)**")

        if is_strip:
            strips = layout.get("strips", [])
            strip_map = {f"{s['code']} — {s['axis_label']} (Phương {s['axis_dir']})": s for s in strips}
            if strip_map:
                sel_lbl = st.selectbox(
                    "✍️ Chọn dải móng băng cần chỉnh:",
                    list(strip_map.keys()),
                    key=f"sub_pick_strip_{ver}",
                    help="Chọn dải móng băng cụ thể để tùy biến vị trí biên/giữa, bề rộng cánh B, dầm móng hoặc độ dịch tâm e.",
                )
                cur_s = strip_map[sel_lbl]
                highlight_uid = str(cur_s["uid"])

                cur_s_pos = str(cur_s.get("position_override", "auto") or "auto")
                if cur_s_pos not in _STRIP_POS_CODES:
                    cur_s_pos = "auto"
                ed_s_pos = st.radio(
                    "✍️ Xác định vị trí dải móng:",
                    options=_STRIP_POS_CODES,
                    index=_STRIP_POS_CODES.index(cur_s_pos),
                    format_func=lambda c: _STRIP_POS_TO_LBL[c],
                    horizontal=True,
                    key=f"sub_fs_pos_{highlight_uid}_{fnd_rev}",
                    help="Hệ thống tự căn theo cột biên/giữa; chọn Móng biên, Móng giữa hoặc Biên đảo chiều để tùy biến nếu cần.",
                )

                sc1, sc2 = st.columns(2, gap="small")
                with sc1:
                    ed_s_act = st.checkbox(
                        "Bật dải móng này",
                        value=bool(cur_s.get("active", True)),
                        key=f"sub_fs_act_{highlight_uid}_{fnd_rev}",
                        help="Bật hoặc tắt dải móng băng đang chọn khỏi mô hình phần ngầm và BOQ.",
                    )
                    ed_s_w = float(
                        st.number_input(
                            "✍️ Bề rộng B (m)",
                            0.6,
                            3.5,
                            float(cur_s.get("width_m", 1.2)),
                            0.1,
                            key=f"sub_fs_w_{highlight_uid}_{fnd_rev}",
                            help="Bề rộng đáy bản móng băng B (m) theo TCVN 9362:2012.",
                        )
                    )
                with sc2:
                    ed_s_e = float(
                        st.slider(
                            "✍️ Lệch tâm e (m)",
                            -1.5,
                            1.5,
                            float(cur_s.get("ecc_m", 0.0)),
                            0.05,
                            key=f"sub_fs_e_{highlight_uid}_{fnd_rev}",
                            help="Độ dịch bản móng băng so với tim trục (m); kéo tay nếu muốn ghi đè độ lệch tâm tự tính.",
                        )
                    )
                    ed_s_bw = float(
                        st.number_input(
                            "✍️ Bề rộng dầm móng (m)",
                            0.20,
                            0.60,
                            float(cur_s.get("beam_w_m", 0.30)),
                            0.05,
                            key=f"sub_fs_bw_{highlight_uid}_{fnd_rev}",
                            help="Bề rộng sườn dầm móng băng (m), thường ≥ bề rộng cổ cột + 50–100 mm.",
                        )
                    )

                if st.button(
                    "✅ Xác nhận thay đổi móng",
                    key=f"sub_btn_confirm_fnd_strip_{ver}",
                    width="stretch",
                    type="primary",
                    help="Áp dụng thay đổi của dải móng đang chọn vào mặt bằng và tự động cập nhật xuống Bảng Sơ bộ kích thước móng.",
                ):
                    old_e = float(cur_s.get("ecc_m", 0.0) or 0.0)
                    cur_s["active"] = bool(ed_s_act)
                    cur_s["width_m"] = round(ed_s_w, 2)
                    cur_s["beam_w_m"] = round(ed_s_bw, 2)
                    cur_s["position_override"] = ed_s_pos
                    cur_s["concentric"] = (ed_s_pos == "inner")
                    if abs(ed_s_e - old_e) > 1e-4 and ed_s_pos == cur_s_pos:
                        cur_s["ecc_m"] = round(ed_s_e, 3)
                        cur_s["manual_ecc"] = True
                    else:
                        cur_s["manual_ecc"] = False
                        auto_align_foundations_from_columns(info, layout, force_non_concentric=False)
                    sync_single_foundation_to_draft(info, cur_s, fnd_els, draft)
                    layout["fnd_confirm_rev"] = int(layout.get("fnd_confirm_rev", 0)) + 1
                    from ui.components.p1_prelim_helpers import _invalidate_prelim_cache

                    _invalidate_prelim_cache()
                    st.session_state.prelim_applied_snapshot = None
                    st.session_state.layout_rev = int(st.session_state.get("layout_rev", 0)) + 1
                    if "prelim_reset_rev" in st.session_state:
                        st.session_state.prelim_reset_rev = int(st.session_state.prelim_reset_rev) + 1
                    st.session_state.pop(f"_sub_fnd_draft_snap_{ver}", None)
                    st.session_state[fnd_rev_key] = fnd_rev + 1
                    st.session_state[f"_sub_fnd_confirm_msg_{ver}"] = (
                        f"Đã cập nhật **{cur_s['code']}** ({_STRIP_POS_TO_LBL[ed_s_pos]}, B={cur_s['width_m']:.2f} m) vào Bảng Sơ bộ, Bản vẽ & Sơ bộ toàn nhà."
                    )
                    st.rerun()
        else:
            items = layout.get("items", [])
            item_map = {f"{it['code']} — Trục {it['axis']} ({it['x_col']:.2f}, {it['y_col']:.2f})": it for it in items}
            if item_map:
                sel_lbl = st.selectbox(
                    "✍️ Chọn móng / đài cọc cần chỉnh:",
                    list(item_map.keys()),
                    key=f"sub_pick_item_{ver}",
                    help="Chọn từng móng đơn hoặc đài cọc tại nút trục để tùy biến vị trí góc/biên/giữa và kích thước B×L×H.",
                )
                cur_it = item_map[sel_lbl]
                highlight_uid = str(cur_it["uid"])

                cur_pos = str(cur_it.get("position_override", "auto") or "auto")
                if cur_pos not in _FND_POS_CODES:
                    cur_pos = "auto"
                ed_pos = st.radio(
                    "✍️ Xác định vị trí móng:",
                    options=_FND_POS_CODES,
                    index=_FND_POS_CODES.index(cur_pos),
                    format_func=lambda c: _FND_POS_CODE_TO_LBL[c],
                    horizontal=True,
                    key=f"sub_fi_pos_{highlight_uid}_{fnd_rev}",
                    help="Hệ thống tự căn theo cột góc/biên/giữa; chọn Móng góc, Móng biên hoặc Móng giữa để tùy biến lại nếu cần.",
                )

                ed_side_code = "auto"
                if ed_pos == "edge":
                    cur_side = _encode_edge_side(cur_it.get("edge_x_override"), cur_it.get("edge_y_override"), "edge")
                    ed_side_code = st.selectbox(
                        "✍️ Cạnh ép biên cho Móng biên:",
                        options=_EDGE_SIDE_CODES,
                        index=_EDGE_SIDE_CODES.index(cur_side) if cur_side in _EDGE_SIDE_CODES else 0,
                        format_func=lambda c: _EDGE_SIDE_TO_LBL[c],
                        key=f"sub_fi_edge_side_{highlight_uid}_{fnd_rev}",
                        help="Chọn cạnh biên muốn ép mép ngoài móng phẳng trục lưới (hoặc để Tự động theo cạnh gần nhất).",
                    )
                elif ed_pos == "corner":
                    cur_side = _encode_edge_side(cur_it.get("edge_x_override"), cur_it.get("edge_y_override"), "corner")
                    ed_side_code = st.selectbox(
                        "✍️ Góc ép biên cho Móng góc:",
                        options=_CORNER_SIDE_CODES,
                        index=_CORNER_SIDE_CODES.index(cur_side) if cur_side in _CORNER_SIDE_CODES else 0,
                        format_func=lambda c: _CORNER_SIDE_TO_LBL[c],
                        key=f"sub_fi_corner_side_{highlight_uid}_{fnd_rev}",
                        help="Chọn góc 2 cạnh muốn ép mép ngoài móng phẳng 2 trục biên (hoặc để Tự động theo góc lưới).",
                    )

                ic1, ic2 = st.columns(2, gap="small")
                with ic1:
                    ed_act = st.checkbox(
                        "Bật móng này",
                        value=bool(cur_it.get("active", True)),
                        key=f"sub_fi_act_{highlight_uid}_{fnd_rev}",
                        help="Bật hoặc tắt móng tại nút trục đang chọn.",
                    )
                    orient_opts = ["Phương X", "Phương Y"]
                    cur_or = str(cur_it.get("orientation", "Phương X"))
                    ed_or = st.selectbox(
                        "✍️ Hướng móng:",
                        orient_opts,
                        index=orient_opts.index(cur_or) if cur_or in orient_opts else 0,
                        key=f"sub_fi_or_{highlight_uid}_{fnd_rev}",
                        help="Xoay hướng cạnh dài đế móng hoặc cụm đài cọc (song song X hay Y).",
                    )
                with ic2:
                    if is_pile:
                        old_np = int(cur_it.get("n_piles", 2) or 2)
                        ed_np = int(
                            st.number_input(
                                "✍️ Số lượng cọc (1–6)",
                                1,
                                6,
                                old_np,
                                1,
                                key=f"sub_fi_np_{highlight_uid}_{fnd_rev}",
                                help="Số lượng cọc bố trí trong đài cọc đang chọn (1–6 cọc) theo TCVN 10304:2025.",
                            )
                        )
                    else:
                        old_np = 0
                        ed_np = 0
                    ed_h = float(
                        st.number_input(
                            "✍️ Chiều cao móng H (m)",
                            0.30,
                            1.80,
                            float(cur_it.get("h_m", 0.70 if is_pile else 0.50)),
                            0.05,
                            key=f"sub_fi_h_{highlight_uid}_{fnd_rev}",
                            help="Chiều cao toàn phần đế móng hoặc đài cọc H (m) đảm bảo chống chọc thủng TCVN 5574:2018.",
                        )
                    )

                id1, id2 = st.columns(2, gap="small")
                with id1:
                    ed_b = float(
                        st.number_input(
                            "✍️ Cạnh B / X (m)",
                            0.60,
                            5.00,
                            float(cur_it.get("b_m", 1.40)),
                            0.05,
                            key=f"sub_fi_b_{highlight_uid}_{fnd_rev}",
                            help="Kích thước đế móng hoặc đài cọc theo phương X (m).",
                        )
                    )
                with id2:
                    ed_l = float(
                        st.number_input(
                            "✍️ Cạnh L / Y (m)",
                            0.60,
                            5.00,
                            float(cur_it.get("l_m", 1.40)),
                            0.05,
                            key=f"sub_fi_l_{highlight_uid}_{fnd_rev}",
                            help="Kích thước đế móng hoặc đài cọc theo phương Y (m).",
                        )
                    )

                ie1, ie2 = st.columns(2, gap="small")
                with ie1:
                    ed_ex = float(
                        st.slider(
                            "✍️ Lệch tâm e_x (m)",
                            -1.50,
                            1.50,
                            float(cur_it.get("ecc_x_m", 0.0)),
                            0.05,
                            key=f"sub_fi_ex_{highlight_uid}_{fnd_rev}",
                            help="Độ dịch tâm đế móng theo phương X so với tim cột (m); để nguyên để hệ thống tự căn theo vị trí móng đã chọn.",
                        )
                    )
                with ie2:
                    ed_ey = float(
                        st.slider(
                            "✍️ Lệch tâm e_y (m)",
                            -1.50,
                            1.50,
                            float(cur_it.get("ecc_y_m", 0.0)),
                            0.05,
                            key=f"sub_fi_ey_{highlight_uid}_{fnd_rev}",
                            help="Độ dịch tâm đế móng theo phương Y so với tim cột (m); để nguyên để hệ thống tự căn theo vị trí móng đã chọn.",
                        )
                    )

                if st.button(
                    "✅ Xác nhận thay đổi móng",
                    key=f"sub_btn_confirm_fnd_item_{ver}",
                    width="stretch",
                    type="primary",
                    help="Áp dụng toàn bộ thay đổi của móng đang chọn (vị trí góc/biên/giữa, kích thước, số cọc, lệch tâm) và tự cập nhật xuống Bảng Sơ bộ kích thước.",
                ):
                    old_ex = float(cur_it.get("ecc_x_m", 0.0) or 0.0)
                    old_ey = float(cur_it.get("ecc_y_m", 0.0) or 0.0)
                    old_side = _encode_edge_side(cur_it.get("edge_x_override"), cur_it.get("edge_y_override"), cur_pos)

                    cur_it["active"] = bool(ed_act)
                    cur_it["orientation"] = ed_or
                    cur_it["h_m"] = round(ed_h, 2)
                    cur_it["position_override"] = ed_pos
                    cur_it["concentric"] = (ed_pos == "inner")
                    ex_ov, ey_ov = _decode_edge_side(ed_side_code)
                    cur_it["edge_x_override"] = ex_ov
                    cur_it["edge_y_override"] = ey_ov

                    if is_pile:
                        cur_it["n_piles"] = ed_np
                        if ed_np != old_np or ed_or != cur_or:
                            pile_sec = int(getattr(info.soil, "pile_section_mm", 250) or 250)
                            bx_a, ly_a = calc_auto_pile_cap_dims(
                                ed_np,
                                ed_or,
                                pile_sec,
                                float(layout.get("pile_spacing_d", 3.0) or 3.0),
                                float(layout.get("pile_edge_clear_m", 0.25) or 0.25),
                            )
                            cur_it["b_m"], cur_it["l_m"] = bx_a, ly_a
                        else:
                            cur_it["b_m"], cur_it["l_m"] = round(ed_b, 2), round(ed_l, 2)
                    else:
                        cur_it["b_m"], cur_it["l_m"] = round(ed_b, 2), round(ed_l, 2)

                    user_dragged_ecc = (abs(ed_ex - old_ex) > 1e-4 or abs(ed_ey - old_ey) > 1e-4)
                    changed_pos_rule = (ed_pos != cur_pos) or (ed_side_code != old_side)
                    if user_dragged_ecc and not changed_pos_rule:
                        cur_it["ecc_x_m"] = round(ed_ex, 3)
                        cur_it["ecc_y_m"] = round(ed_ey, 3)
                        cur_it["manual_ecc"] = True
                    else:
                        cur_it["manual_ecc"] = False
                        auto_align_foundations_from_columns(info, layout, force_non_concentric=False)

                    sync_single_foundation_to_draft(info, cur_it, fnd_els, draft)
                    layout["fnd_confirm_rev"] = int(layout.get("fnd_confirm_rev", 0)) + 1
                    from ui.components.p1_prelim_helpers import _invalidate_prelim_cache

                    _invalidate_prelim_cache()
                    st.session_state.prelim_applied_snapshot = None
                    st.session_state.layout_rev = int(st.session_state.get("layout_rev", 0)) + 1
                    if "prelim_reset_rev" in st.session_state:
                        st.session_state.prelim_reset_rev = int(st.session_state.prelim_reset_rev) + 1
                    st.session_state.pop(f"_sub_fnd_draft_snap_{ver}", None)
                    st.session_state[fnd_rev_key] = fnd_rev + 1
                    dim_txt = (
                        f"{cur_it['n_piles']} cọc, đài {cur_it['b_m']:.2f}×{cur_it['l_m']:.2f}×{cur_it['h_m']:.2f} m"
                        if is_pile
                        else f"{cur_it['b_m']:.2f}×{cur_it['l_m']:.2f}×{cur_it['h_m']:.2f} m"
                    )
                    st.session_state[f"_sub_fnd_confirm_msg_{ver}"] = (
                        f"Đã xác nhận **{cur_it['code']}** ({_FND_POS_CODE_TO_LBL[ed_pos]} • {dim_txt}) và đồng bộ xuống Bảng Sơ bộ & Sơ bộ toàn nhà."
                    )
                    st.rerun()

        _cfm_msg = st.session_state.pop(f"_sub_fnd_confirm_msg_{ver}", None)
        if _cfm_msg:
            st.success(f"✅ {_cfm_msg}")

    # [2] BẢNG SƠ BỘ KÍCH THƯỚC MÓNG (ĐẶT BÊN DƯỚI KHỐI TINH CHỈNH; RỖNG KHI CHƯA BẤM ĐỀ XUẤT SƠ BỘ)
    if is_prelim_suggested:
        if render_foundation_inputs_cb is not None:
            render_foundation_inputs_cb()
            _sync_draft_changes_into_layout(info, layout, fnd_els, draft, ver)
    else:
        with st.container(border=True):
            st.markdown(f"**📋 Bảng Sơ bộ Kích thước {ft} (0 móng — Chưa đề xuất)**")
            if is_pile:
                empty_cols = ["🤖 Ký hiệu", "🤖 Vị trí", "✍️ Số cọc", "✍️ H đài (mm)", "🤖 Trạng thái"]
            elif is_strip:
                empty_cols = ["🤖 Ký hiệu", "🤖 Trục", "✍️ Bề rộng B (mm)", "✍️ Chiều cao H (mm)", "🤖 Trạng thái"]
            else:
                empty_cols = ["🤖 Ký hiệu", "🤖 Vị trí", "✍️ Cạnh B (mm)", "✍️ Cạnh L (mm)", "🤖 Trạng thái"]
            st.dataframe(pd.DataFrame(columns=empty_cols), width="stretch", hide_index=True, height=90)
            st.warning(
                "📌 Bảng sơ bộ kích thước hiện đang rỗng. Nhấn nút **● Đề xuất sơ bộ theo số tầng** "
                "(màu đỏ ở phía trên) để tự động tính sơ bộ và điền bảng."
            )
    ctx["highlight_uid"] = highlight_uid
