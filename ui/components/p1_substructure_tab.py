"""
ui/components/p1_substructure_tab.py
Giao diện hợp nhất dạng Workbench 2 cột (Trái: Sub-tab gọn | Phải: Bản vẽ Sticky thông minh) cho Tab 5: 'Phần ngầm'.

Bố cục Cột trái:
  1. 🧱 Móng        : Khối hợp nhất [Thao tác nhanh + Quy cách + Tinh chỉnh từng móng (Móng góc/biên/giữa + nút Xác nhận thay đổi)]
                      đặt PHÍA TRÊN Bảng Sơ bộ Kích thước Móng (mặc định rỗng khi chưa nhấn Đề xuất sơ bộ theo số tầng).
  2. 🔗 Giằng móng  : Phương bố trí + Gán nhanh b×h + Bảng từng cặp giằng móng.
  3. 📏 Đà kiềng    : Gán nhanh b×h + Bật/tắt nhanh + Bảng nhịp đà kiềng có cột Vị trí ĐK (Tự động / Đà kiềng biên / Đà kiềng giữa / Biên đảo chiều).
  4. 🚗 Ram dốc Hầm : (Chỉ hiện khi bật Tầng hầm ở Tab 1) Cấu tạo hình học Ram dốc + thẻ dẫn hướng sang Bước 2 → Tải trọng Hầm.

Cột phải (Sticky):
  - Không vẽ đường ranh đất thừa (nhà phố lưới trục trùng ranh đất).
  - Tự động bật/tắt 3 lớp theo cao độ & sub-tab đang đứng:
    + Chung cao độ (H_cổ = 0, không hầm): mặc định hiện cả 3 lớp (Móng + Giằng móng + Đà kiềng).
    + Khác cao độ: vào tab Móng / Giằng móng mặc định hiện Móng + Giằng móng (ẩn Đà kiềng);
      vào tab Đà kiềng mặc định chỉ hiện Đà kiềng (ẩn Móng + Giằng móng).
    + Người dùng vẫn có thể tự tích bật/tắt bất kỳ nút Hiện nào theo nhu cầu.
"""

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
from ui.components.p1_substructure_fnd_panel import render_substructure_fnd_panel
from core.geometry.aux_cad_sync import apply_substructure_cad_commit, build_substructure_cad_payload
from ui.components.p1_substructure_beams_panel import render_substructure_beams_panel
from ui.components.struct_cad_editor import render_struct_substructure_cad_editor


def render_substructure_tie_plinth_editor(
    info: Any,
    ver: int,
    fnd_els: Optional[List[Any]] = None,
    draft: Optional[Dict[str, Tuple[int, int]]] = None,
    plotly_cfg: Optional[Dict[str, Any]] = None,
    render_foundation_inputs_cb: Optional[Callable[[], bool]] = None,
    is_prelim_suggested: bool = True,
) -> Tuple[SubstructureBeamConfig, ResolvedSubstructure]:
    """
    Giao diện Phần ngầm Workbench 2 cột (Cột trái Sub-tab ngang | Cột phải Bản vẽ Sticky thông minh).
    """
    _inject_sticky_substructure_css()
    neck_h = sync_foundation_depth_with_neck(info)
    layout = ensure_foundation_layout(info)
    # Luôn tự động căn biên móng góc / móng biên / móng giữa theo vị trí cột (tôn trọng các móng đã tùy biến)
    auto_align_foundations_from_columns(info, layout, force_non_concentric=False)
    layout["show_boundary"] = False

    cfg = get_or_sync_substructure_config(info)
    soil = getattr(info, "soil", None)
    grid = getattr(info, "grid", None)

    ft = str(getattr(soil, "foundation_type", "Móng đơn") or "Móng đơn")
    is_pile = ft == "Móng cọc ép"
    is_strip = ft == "Móng băng"

    z_plinth_str = "±0.000 m"
    z_tie_str = "±0.000 m" if abs(neck_h) <= 1e-6 else f"-{neck_h:.3f} m"

    bm = getattr(info, "basement", None)
    has_bm = bool(bm is not None and getattr(bm, "enabled", False))
    _sub_role_ui = (
        info.get_sub_column_role_labels()
        if hasattr(info, "get_sub_column_role_labels")
        else {"is_basement": False, "plinth_label": "Đà kiềng", "height_sym": "H_cổ"}
    )
    _dk_lbl_ui = str(_sub_role_ui.get("plinth_label") or "Đà kiềng")
    _h_sym_ui = str(_sub_role_ui.get("height_sym") or "H_cổ")

    if has_bm:
        _bm_lbl_st = "Bán hầm" if str(getattr(bm, "mode", "ban_ham")) == "ban_ham" else "Tầng hầm"
        _bm_ch_st = max(1.80, float(getattr(bm, "clear_height_m", 2.40) or 2.40))
        _bm_tb_st = max(0.20, float(getattr(bm, "bottom_slab_mm", 300) or 300) / 1000.0)
        st.info(
            f"🏢 **Đồng bộ {_bm_lbl_st} (SSOT Tab 1):** Sàn hầm **-{_bm_ch_st:.2f} m**, bản đáy **{int(round(_bm_tb_st*1000))} mm** → "
            f"**Đỉnh Móng & Giằng móng:** **{z_tie_str}** • **{_dk_lbl_ui}:** **{z_plinth_str}** • "
            "*(Áp lực đất–nước & chống đẩy nổi chỉnh tại **Bước 2 → 5. Tải trọng Hầm**)*."
        )
    elif abs(neck_h) <= 1e-6:
        st.warning(
            f"📌 **Đồng bộ Tab 1:** **Df = H_cổ = 0.00 m** → **Móng, Giằng móng và Đà kiềng** nằm chung cao độ **{z_plinth_str}** "
            "(bản vẽ mặc định hiện cả 3 lớp; tự động loại bỏ Đà kiềng tại nhịp trùng Giằng móng)."
        )
    else:
        st.info(
            f"📌 **Đồng bộ Tab 1 (Chỉ đọc):** **Df = H_cổ = {neck_h:.2f} m** • "
            f"**{_dk_lbl_ui}:** **{z_plinth_str}** • **Giằng móng & Đỉnh móng:** **{z_tie_str}** "
            "*(bản vẽ tự động tách hiển thị theo cao độ của từng tab)*."
        )

    left_col, right_col = st.columns([1.14, 1.26], gap="medium")
    tbl_rev = int(st.session_state.get(f"sub_tbl_rev_{ver}", 0))
    fnd_rev_key = f"sub_fnd_rev_{ver}"
    fnd_rev = int(st.session_state.get(fnd_rev_key, 0))
    highlight_uid: Optional[str] = None

    with left_col:
        st.markdown('<span class="ng-sub-sticky-anchor" style="display:none"></span>', unsafe_allow_html=True)

        sub_sections = ["fnd", "tie"] + (["ramp"] if has_bm else [])
        sub_labels = {
            "fnd": "🧱 1. Móng",
            "tie": "🔗 2. Giằng móng",
            "ramp": "🚗 3. Ram dốc Hầm",
        }
        _sub_sec_key = f"sub_work_section_{ver}"
        if st.session_state.get(_sub_sec_key) not in sub_sections:
            st.session_state[_sub_sec_key] = sub_sections[0]
        active_sub = st.radio(
            "✍️ Chọn hạng mục Phần ngầm cần thiết lập:",
            options=sub_sections,
            format_func=lambda k: sub_labels[k],
            horizontal=True,
            key=_sub_sec_key,
            help="Chuyển nhanh giữa Móng, Giằng móng (và Ram dốc Hầm nếu có). Phần vẽ Đà kiềng đã chuyển sang Tab 2. Dầm → Đà kiềng và tự đồng bộ 2 chiều.",
        )
        st.caption(f"📏 **{_dk_lbl_ui} ({z_plinth_str})** được thiết lập & vẽ CAD trực tiếp tại **Tab 2. Dầm → Đà kiềng** — bản vẽ Phần ngầm bên phải tự đồng bộ hiển thị 2 chiều.")

        # ==================================================================
        # SUB-TAB 1: MÓNG
        #   Thứ tự: [1] Khối gộp Thao tác nhanh + Quy cách + Tinh chỉnh từng móng (Móng góc/biên/giữa + nút Xác nhận)
        #           [2] Bảng Sơ bộ Kích thước Móng (rỗng nếu chưa bấm Đề xuất sơ bộ theo số tầng)
        # ==================================================================
        _sub_ctx = dict(locals())
        if active_sub == "fnd":
            render_substructure_fnd_panel(_sub_ctx)
        else:
            render_substructure_beams_panel(active_sub, _sub_ctx)
        highlight_uid = _sub_ctx.get("highlight_uid")
        p = _sub_ctx.get("p")


    # Lưu đồng bộ toàn bộ thay đổi trước khi dựng Bản vẽ Phần ngầm Sticky bên phải
    resolved = save_substructure_config(info, cfg)
    summary = resolved.boq_summary()
    foundations_cad, strips_cad, _ = _build_cad_foundations_from_layout(info, layout)

    # Tự động cập nhật mặc định 3 checkbox hiển thị khi đổi sub-tab hoặc thay đổi trạng thái chung/khác cao độ;
    # nếu người dùng đang đứng cùng sub-tab & tự tích bật/tắt thì tôn trọng lựa chọn của người dùng.
    vis_ctx_key = f"_sub_vis_ctx_{ver}"
    cur_vis_ctx = (str(active_sub), bool(resolved.same_elevation))
    fnd_cb_key = f"sub_show_fnd_{ver}"
    tie_cb_key = f"sub_show_tie_{ver}"
    dk_cb_key = f"sub_show_dk_{ver}"
    if st.session_state.get(vis_ctx_key) != cur_vis_ctx:
        def_fnd, def_tie, def_dk = get_default_substructure_layer_visibility(active_sub, resolved.same_elevation)
        st.session_state[fnd_cb_key] = def_fnd
        st.session_state[tie_cb_key] = def_tie
        st.session_state[dk_cb_key] = def_dk
        st.session_state[vis_ctx_key] = cur_vis_ctx

    with right_col:
        st.markdown(f"#### 📐 Bản vẽ Phần ngầm (Móng — Giằng móng — {_dk_lbl_ui})")
        sub_chart_box = st.container()

        view_mode = st.radio(
            "✍️ Chế độ bản vẽ 2D:",
            ["🛠️ CAD Tương tác (OSNAP / 3 Lớp Dim)", "📐 Mặt bằng 2D (AutoCAD TCVN)", "🏗️ Mặt đứng 2D (Cao độ)"],
            horizontal=True,
            key=f"sub_cad_view_mode_{ver}",
            help="Chuyển giữa Khung CAD Phần ngầm tương tác (click sửa móng/giằng, 3 lớp Dim, Check chồng lấn), Mặt bằng Plotly TCVN và Mặt cắt đứng cao độ.",
        )
        is_cad_interactive = "CAD Tương tác" in view_mode
        is_elev_mode = "Mặt đứng" in view_mode

        t1, t2, t3 = st.columns(3, gap="small")
        with t1:
            show_fnd = st.checkbox(
                "☑️ Hiện Móng",
                key=fnd_cb_key,
                help="Bật/tắt hiển thị lớp đế móng hoặc đài cọc trên bản vẽ phần ngầm 2D (tự chọn mặc định theo cao độ & tab đang mở).",
            )
        with t2:
            show_tie = st.checkbox(
                "☑️ Hiện Giằng móng",
                key=tie_cb_key,
                help="Bật/tắt hiển thị hệ giằng móng (cốt đỉnh móng) trên bản vẽ phần ngầm 2D.",
            )
        with t3:
            show_dk = st.checkbox(
                f"☑️ Hiện {_dk_lbl_ui}",
                key=dk_cb_key,
                help="Bật/tắt hiển thị hệ Đà kiềng / Dầm nắp hầm tại cốt ±0.000 trên bản vẽ phần ngầm 2D.",
            )

        cut_dir = "X"
        cut_axis = grid.y_labels[0] if grid.y_labels else "A"
        if is_elev_mode:
            ec1, ec2 = st.columns(2, gap="small")
            with ec1:
                cut_dir_lbl = st.selectbox(
                    "✍️ Phương mặt cắt đứng:",
                    ["Cắt dọc Phương X (theo trục A, B...)", "Cắt dọc Phương Y (theo trục 1, 2...)"],
                    key=f"sub_elev_dir_{ver}",
                    help="Chọn phương cắt đứng phần ngầm dọc trục X (mặt tiền) hoặc dọc trục Y (chiều sâu).",
                )
                cut_dir = "X" if "Phương X" in cut_dir_lbl else "Y"
            with ec2:
                axis_opts = list(grid.y_labels) if cut_dir == "X" else list(grid.x_labels)
                cut_axis = st.selectbox(
                    "✍️ Chọn trục cắt:",
                    axis_opts,
                    key=f"sub_elev_axis_{ver}_{cut_dir}",
                    help="Chọn trục lưới cụ thể để trích mặt cắt đứng phần ngầm.",
                )

        _bm_el_info = None
        if hasattr(info, "get_basement_elevations"):
            _bm_raw_e = info.get_basement_elevations()
            if _bm_raw_e.get("enabled"):
                _bm_el_info = dict(_bm_raw_e)
                _bm_el_info["wall_thick_m"] = max(0.20, float(getattr(info.basement, "wall_thick_mm", 250) or 250) / 1000.0)
                _bm_el_info["above_ground_m"] = float(info.get_basement_above_ground_m()) if hasattr(info, "get_basement_above_ground_m") else 0.0

        sig_payload = {
            "mode": view_mode,
            "ft": ft,
            "show": [show_fnd, show_tie, show_dk, False, 0.0],
            "hl": highlight_uid,
            "cut": [cut_dir, cut_axis],
            "neck_h": neck_h,
            "xs": list(grid.x_spans_m),
            "ys": list(grid.y_spans_m),
            "xl": list(grid.x_labels),
            "yl": list(grid.y_labels),
            "bm": _bm_el_info,
            "fnds": foundations_cad,
            "strips": strips_cad,
            "ties": [t.to_dict() for t in resolved.active_tie_beams],
            "plinths": [p.to_dict() for p in resolved.active_plinth_beams],
            "dark_bg": bool(st.session_state.get("plan_dark_bg", True)),
        }
        cad_sig = hashlib.md5(json.dumps(sig_payload, sort_keys=True, default=str).encode("utf-8")).hexdigest()[:10]

        from utils.perf_cache import cached_plotly_figure

        if is_elev_mode:
            fig_cad = cached_plotly_figure(
                "substructure_elev_2d",
                sig_payload,
                lambda: plot_substructure_elevation_2d(
                    x_spans=grid.x_spans_m,
                    y_spans=grid.y_spans_m,
                    resolved=resolved,
                    foundations=foundations_cad,
                    cut_direction=cut_dir,
                    cut_axis_label=cut_axis,
                    x_labels=grid.x_labels,
                    y_labels=grid.y_labels,
                    show_foundations=show_fnd,
                    show_tie_beams=show_tie,
                    show_plinth_beams=show_dk,
                    height=600,
                    basement_info=_bm_el_info,
                ),
            )
        else:
            fig_cad = cached_plotly_figure(
                "substructure_plan_2d",
                sig_payload,
                lambda: plot_substructure_cad_tcvn(
                    x_spans=grid.x_spans_m,
                    y_spans=grid.y_spans_m,
                    resolved=resolved,
                    foundations=foundations_cad,
                    x_labels=grid.x_labels,
                    y_labels=grid.y_labels,
                    title=f"MẶT BẰNG PHẦN NGẦM ({ft.upper()}) — MÓNG • GIẰNG MÓNG • {_dk_lbl_ui.upper()}",
                    height=600,
                    show_foundations=show_fnd,
                    show_tie_beams=show_tie,
                    show_plinth_beams=show_dk,
                    show_boundary=False,
                    boundary_offset_m=0.0,
                    highlight_uid=highlight_uid,
                    strips=strips_cad,
                ),
            )

        with sub_chart_box:
            if is_cad_interactive:
                _sub_lock_key = f"p1_sub_cad_locked_{ver}"
                _sub_locked = bool(st.session_state.get(_sub_lock_key, False))
                _sub_pl = build_substructure_cad_payload(
                    info, layout, cfg, resolved, foundations_cad, strips_cad,
                    show_fnd=show_fnd, show_tie=show_tie, show_dk=show_dk, locked=_sub_locked,
                )
                _sub_ev = render_struct_substructure_cad_editor(
                    payload=_sub_pl,
                    key=f"struct_sub_cad_{ver}",
                    rev=tbl_rev + fnd_rev + int(st.session_state.get("layout_rev", 0)),
                    dark_bg=bool(st.session_state.get("plan_dark_bg", True)),
                )
                _sub_ts_key = f"_p1_sub_cad_last_ts_{ver}"
                if isinstance(_sub_ev, dict) and _sub_ev.get("event_ts"):
                    if _sub_ev.get("event_ts") != st.session_state.get(_sub_ts_key):
                        st.session_state[_sub_ts_key] = _sub_ev.get("event_ts")
                        _s_act = str(_sub_ev.get("action") or "")
                        if _s_act == "commit_lock":
                            _s_res = apply_substructure_cad_commit(
                                info, layout, cfg, _sub_ev.get("foundations") or [], _sub_ev.get("tie_beams") or []
                            )
                            for _fit in layout.get("items") or []:
                                sync_single_foundation_to_draft(info, _fit, fnd_els, draft)
                            st.session_state[_sub_lock_key] = True
                            st.session_state[fnd_rev_key] = fnd_rev + 1
                            st.session_state[f"sub_tbl_rev_{ver}"] = tbl_rev + 1
                            st.session_state.layout_rev = int(st.session_state.get("layout_rev", 0)) + 1
                            st.toast(f"🔒 Đã chốt CAD Phần ngầm: cập nhật {_s_res['foundations_updated']} móng & {_s_res['ties_updated']} giằng móng.", icon="✅")
                            st.rerun()
                        elif _s_act == "unlock_edit":
                            st.session_state[_sub_lock_key] = False
                            st.rerun()
            else:
                st.plotly_chart(
                    fig_cad,
                    width="stretch",
                    key=f"substructure_cad_{ver}_{cad_sig}",
                    config=plotly_cfg or {"scrollZoom": True, "displaylogo": False},
                )

        m1, m2, m3 = st.columns(3, gap="small")
        m1.metric("Giằng móng hiệu lực", f"{summary['tie_count']} đoạn", f"ΣL = {summary['tie_length_total_m']} m")
        m2.metric(f"{_dk_lbl_ui} hiệu lực", f"{summary['plinth_count']} đoạn", f"ΣL = {summary['plinth_length_total_m']} m")
        m3.metric(
            f"Chiều sâu Df = {_h_sym_ui}",
            f"{neck_h:.2f} m",
            f"Loại trùng: {summary['suppressed_plinth_count']} ĐK" if resolved.same_elevation else f"Đỉnh GM: {z_tie_str}",
        )

    return cfg, resolved
