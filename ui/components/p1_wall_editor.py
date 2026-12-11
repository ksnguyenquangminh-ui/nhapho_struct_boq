"""Giao diện Bước 1 — Subtab 4. Tường: Bố trí tường bao trên dầm, tường ngăn trên sàn & tường tầng 1.

Dữ liệu tường được lưu trực tiếp vào `story.walls`, `story.slab_partition_walls` và
`soil.foundation_layout["ground_walls"]` để hiển thị đầy đủ trên Sơ bộ toàn nhà (2D/3D),
tính tải tường ở Bước 2 và đồng bộ sang phân hệ Thiết kế MEP.
"""

from __future__ import annotations

import copy
from typing import Dict

import pandas as pd
import streamlit as st

from core.loads.dead_live_load import (
    WALL_MATERIAL_LABELS,
    calc_slab_partition_wall_equiv_load,
    calc_wall_line_load,
)
from models.project_model import (
    ProjectInfo,
    SlabPartitionWall,
    WALL_BRICK_TYPES,
    generate_default_walls,
    get_story_slab_level_name,
    get_wall_height_on_story_beam_m,
)
from core.geometry.aux_cad_sync import apply_story_wall_cad_commit, build_story_wall_cad_payload
from core.geometry.cad_story_scope import EDIT_SCOPE_LABELS
from ui.components.p1_prelim_helpers import _invalidate_prelim_cache
from ui.components.struct_cad_editor import render_struct_wall_cad_editor
from ui.components.p2_ground_loads import render_ground_walls_editor
from ui.components.p2_load_helpers import _PLOTLY_CFG, _invalidate_load_caches
from ui.ui_helpers import render_lazy_tab_bar, render_zone_header
from utils.plotting import plot_story_framing_plan


def _on_wall_geometry_changed() -> None:
    _invalidate_prelim_cache()
    _invalidate_load_caches()
    st.session_state.layout_rev = int(st.session_state.get("layout_rev", 0)) + 1


def render_p1_wall_workspace(info: ProjectInfo, ver: int) -> None:
    """Không gian vẽ & khai báo hình học Tường tại Bước 1 (ngay sau Tab 3. Sàn)."""
    wrev = int(st.session_state.get("p1_wall_rev", 0))
    render_zone_header(
        "4. Thiết lập Hình học Tường bao & Tường ngăn phòng (Đồng bộ Sơ bộ 3D, Tải trọng & MEP)",
        "mixed",
        "Bố trí tường 200mm/100mm trên dầm khung, tường ngăn xây trên sàn (WC/phòng ngủ) và tường tầng trệt. Bước 2 sẽ tự động tính toán tải tường từ mô hình này.",
    )

    story_names = [s.name for s in info.stories]
    wall_lvl_opts = [-1] + list(range(len(story_names)))
    top1, top2, top3 = st.columns([1.45, 1.3, 1.15], gap="small")
    with top1:
        sel_s_idx = int(
            st.selectbox(
                "✍️ Chọn tầng bố trí tường:",
                wall_lvl_opts,
                format_func=lambda i: (
                    "Tầng 1 — Tường trên Đà kiềng / Giằng móng (Cốt ±0.000)"
                    if i == -1
                    else f"Tường trên {get_story_slab_level_name(info.stories, i)} (Đỉnh {story_names[i]}, H={info.stories[i].height_m}m)"
                ),
                key=f"p1_w_sel_st_{ver}",
                help="Chọn mặt bằng tầng để bật/tắt tường trên dầm và thêm tường ngăn phòng xây trực tiếp trên sàn.",
            )
        )

    if sel_s_idx == -1:
        render_ground_walls_editor(info, ver, on_change=_on_wall_geometry_changed, plotly_cfg=_PLOTLY_CFG)
        return

    story = info.stories[sel_s_idx]
    with top2:
        cp_opts = [i for i in range(len(story_names)) if i != sel_s_idx]
        src_cp = (
            st.selectbox(
                "✍️ Chép bố trí tường từ tầng:",
                cp_opts,
                format_func=lambda i: f"{get_story_slab_level_name(info.stories, i)} ({story_names[i]})",
                key=f"p1_w_cp_src_{ver}_{sel_s_idx}",
                help="Sao chép nhanh toàn bộ bố trí tường trên dầm & tường ngăn trên sàn từ tầng điển hình khác.",
            )
            if cp_opts
            else None
        )
    with top3:
        st.markdown("<div style='height: 28px;'></div>", unsafe_allow_html=True)
        bc1, bc2 = st.columns(2, gap="small")
        with bc1:
            if src_cp is not None and st.button("📋 Chép tường", width="stretch", key=f"p1_w_cp_btn_{ver}_{sel_s_idx}", help="Sao chép toàn bộ bố trí tường từ tầng nguồn sang tầng đang chọn."):
                src_s = info.stories[src_cp]
                story.walls = copy.deepcopy(src_s.walls)
                story.slab_partition_walls = copy.deepcopy(src_s.slab_partition_walls)
                info.ensure_story_layouts()
                _on_wall_geometry_changed()
                st.session_state["p1_wall_rev"] = wrev + 1
                st.rerun()
        with bc2:
            if st.button("🔄 Mẫu chuẩn", width="stretch", key=f"p1_w_rst_btn_{ver}_{sel_s_idx}", help="Khôi phục bố trí tường bao 200mm & tường ngăn mẫu chuẩn theo lưới trục tầng này."):
                preset = "roof" if story.is_roof else "typical"
                story.walls = generate_default_walls(info.grid, preset=preset)
                story.slab_partition_walls = []
                info.ensure_story_layouts()
                _on_wall_geometry_changed()
                st.session_state["p1_wall_rev"] = wrev + 1
                st.rerun()

    hl_w_key = f"p1_hl_walls_{ver}_{sel_s_idx}"
    if hl_w_key not in st.session_state:
        st.session_state[hl_w_key] = set()

    # Khung CAD Tương tác toàn chiều rộng cho Tab 4. Tường (Đợt 102B)
    _w_lbl = get_story_slab_level_name(info.stories, sel_s_idx)
    _w_lock_key = f"p1_wall_cad_locked_{ver}_{sel_s_idx}"
    _w_locked = bool(st.session_state.get(_w_lock_key, False))
    st.markdown(f"**1. Khung Bản vẽ CAD Tương tác Tường bao & Tường ngăn — {_w_lbl}**")
    _w_payload = build_story_wall_cad_payload(info, sel_s_idx, _w_lbl, locked=_w_locked)
    _w_ev = render_struct_wall_cad_editor(
        payload=_w_payload,
        key=f"struct_wall_cad_{ver}_{sel_s_idx}",
        rev=wrev + int(st.session_state.get("layout_rev", 0)),
        dark_bg=bool(st.session_state.get("plan_dark_bg", True)),
    )
    _w_ts_key = f"_p1_wall_cad_last_ts_{ver}_{sel_s_idx}"
    if isinstance(_w_ev, dict) and _w_ev.get("event_ts"):
        if _w_ev.get("event_ts") != st.session_state.get(_w_ts_key):
            st.session_state[_w_ts_key] = _w_ev.get("event_ts")
            _w_act = str(_w_ev.get("action") or "")
            if _w_act == "commit_lock":
                _w_sc = str(_w_ev.get("edit_scope") or "one")
                _w_res = apply_story_wall_cad_commit(
                    info, sel_s_idx, _w_ev.get("walls") or [], _w_ev.get("partition_walls") or [], edit_scope=_w_sc
                )
                st.session_state[_w_lock_key] = True
                _on_wall_geometry_changed()
                st.session_state["p1_wall_rev"] = wrev + 1
                _sc_txt = f" + đồng bộ {len(_w_res['synced_stories'])} tầng ({EDIT_SCOPE_LABELS.get(_w_sc, _w_sc)})" if _w_res["synced_stories"] else ""
                st.toast(f"🔒 Đã chốt CAD Tường {_w_lbl}: {_w_res['active_walls']} tường dầm, {_w_res['partition_walls']} vách sàn{_sc_txt}.", icon="✅")
                st.rerun()
            elif _w_act == "unlock_edit":
                st.session_state[_w_lock_key] = False
                st.rerun()

    st.markdown("**2. Bảng Chi tiết Tường & Xem trước đồng bộ**")
    edit_col, plot_col = st.columns([1.28, 1.05], gap="medium")

    with edit_col:
        w_sub_opts = ["🧱 Tường trên Dầm (Bao & Ngăn trục)", "🏠 Tường ngăn trên Ô sàn (Chia phòng)"]
        active_w_sub = render_lazy_tab_bar(w_sub_opts, key=f"p1_w_subnav_{ver}")

        if active_w_sub == w_sub_opts[0]:
            from ui.components.p2_pro_widgets import render_wall_quick_batch_bar

            render_wall_quick_batch_bar(info, sel_s_idx, ver, on_change=_on_wall_geometry_changed)
            cur_hl_w = st.session_state[hl_w_key]
            beam_h_map: Dict[str, int] = {b.beam_id: int(b.h_mm) for b in story.beams}
            active_beam_ids = {b.beam_id for b in story.beams if b.active}
            rows_w = []
            for w in story.walls:
                bid = w.beam_id or f"B{w.direction.upper()}-{w.axis_label}-{w.span_index}"
                is_active_bm = bid in active_beam_ids
                h_bm_mm = beam_h_map.get(bid, info.preliminary.main_beam_h_mm)
                is_perim = (
                    (w.direction == "X" and w.axis_label in (info.grid.y_labels[0], info.grid.y_labels[-1]))
                    or (w.direction == "Y" and w.axis_label in (info.grid.x_labels[0], info.grid.x_labels[-1]))
                )
                eff_h = get_wall_height_on_story_beam_m(info, sel_s_idx, h_bm_mm, is_perim, w.custom_height_m)
                wl = (
                    calc_wall_line_load(
                        eff_h,
                        w.thickness_mm,
                        brick_type=w.brick_type,
                        opening_ratio=0.0 if (story.is_roof and is_perim and w.custom_height_m <= 0) else w.opening_ratio,
                    )
                    if is_active_bm
                    else {"gk_kN_m": 0.0, "gd_kN_m": 0.0}
                )
                rows_w.append(
                    {
                        "✨ Soi": w.segment_id in cur_hl_w,
                        "🤖 Tuyến dầm": w.span_name if is_active_bm else f"{w.span_name} (dầm tắt)",
                        "🤖 ID": w.segment_id,
                        "🤖 L (m)": w.length_m,
                        "✍️ Dày (mm)": int(w.thickness_mm),
                        "✍️ Cửa (%)": int(round(w.opening_ratio * 100)),
                        "✍️ Vật liệu": w.brick_type if w.brick_type in WALL_BRICK_TYPES else WALL_BRICK_TYPES[0],
                        "✍️ H riêng (0=Tự)": float(w.custom_height_m),
                        "🤖 gd (kN/m)": wl["gd_kN_m"],
                    }
                )

            edited_w = st.data_editor(
                pd.DataFrame(rows_w),
                width="stretch",
                hide_index=True,
                disabled=["🤖 ID", "🤖 Tuyến dầm", "🤖 L (m)", "🤖 gd (kN/m)"],
                column_config={
                    "✨ Soi": st.column_config.CheckboxColumn(width="small"),
                    "✍️ Dày (mm)": st.column_config.SelectboxColumn(options=[0, 100, 110, 150, 200, 220, 250]),
                    "✍️ Cửa (%)": st.column_config.NumberColumn(min_value=0, max_value=60, step=5),
                    "✍️ Vật liệu": st.column_config.SelectboxColumn(options=WALL_BRICK_TYPES),
                    "✍️ H riêng (0=Tự)": st.column_config.NumberColumn(min_value=0.0, max_value=6.0, step=0.1),
                },
                key=f"p1_walls_ed_{ver}_{sel_s_idx}_{wrev}",
            )
            w_by_id = {w.segment_id: w for w in story.walls}
            new_hl_w = set()
            w_changed = False
            for _, row in edited_w.iterrows():
                wid = str(row["🤖 ID"])
                if bool(row["✨ Soi"]):
                    new_hl_w.add(wid)
                seg = w_by_id.get(wid)
                if seg is not None:
                    nth = int(row["✍️ Dày (mm)"])
                    nop = round(float(row["✍️ Cửa (%)"]) / 100.0, 2)
                    nbr = str(row["✍️ Vật liệu"])
                    nch = max(0.0, float(row["✍️ H riêng (0=Tự)"]))
                    if (
                        seg.thickness_mm != nth
                        or abs(seg.opening_ratio - nop) > 1e-6
                        or seg.brick_type != nbr
                        or abs(seg.custom_height_m - nch) > 1e-6
                    ):
                        seg.thickness_mm = nth
                        seg.opening_ratio = nop
                        seg.brick_type = nbr
                        seg.custom_height_m = nch
                        w_changed = True
            st.session_state[hl_w_key] = new_hl_w
            if w_changed:
                _on_wall_geometry_changed()
                st.rerun()
        else:
            st.markdown(f"**Tường ngăn chia phòng xây trực tiếp trên sàn — {get_story_slab_level_name(info.stories, sel_s_idx)}**")
            if story.slab_partition_walls:
                pw_rows = []
                for pw in story.slab_partition_walls:
                    wl = calc_wall_line_load(pw.height_m, pw.thickness_mm, pw.brick_type, opening_ratio=pw.opening_ratio)
                    pw_rows.append(
                        {
                            "🤖 ID": pw.wall_id,
                            "🤖 Ô sàn": pw.bay_key,
                            "🤖 Tên tường": pw.name,
                            "🤖 Phương": f"{pw.orientation} ({int(round(pw.offset_ratio * 100))}%)",
                            "🤖 L×H (m)": f"{pw.length_m:.2f}×{pw.height_m:.2f}",
                            "🤖 Dày (mm)": pw.thickness_mm,
                            "🤖 Vật liệu": WALL_MATERIAL_LABELS.get(pw.brick_type, pw.brick_type),
                            "🤖 gd tổng (kN)": round(wl["gd_kN_m"] * pw.length_m, 1),
                        }
                    )
                st.dataframe(pd.DataFrame(pw_rows), width="stretch", hide_index=True)
            else:
                st.info("Tầng này chưa có tường ngăn đặt trực tiếp trên bản sàn.")

            bay_choices = []
            for ix, lx in enumerate(info.grid.x_spans_m):
                for iy, ly in enumerate(info.grid.y_spans_m):
                    if info.get_bay_mode(story, ix, iy) != "Trống":
                        bay_choices.append(
                            (
                                f"{ix}-{iy}",
                                f"Ô ({info.grid.x_labels[ix]}–{info.grid.x_labels[ix + 1]})×({info.grid.y_labels[iy]}–{info.grid.y_labels[iy + 1]}) [{lx:.1f}×{ly:.1f}m]",
                            )
                        )
            if bay_choices:
                p1, p2 = st.columns(2, gap="small")
                with p1:
                    pw_bay_i = int(
                        st.selectbox(
                            "✍️ Ô sàn đặt tường ngăn:",
                            range(len(bay_choices)),
                            format_func=lambda i: bay_choices[i][1],
                            key=f"p1_pw_bay_{ver}_{sel_s_idx}",
                            help="Chọn ô sàn cần chia phòng bằng vách tường xây trực tiếp trên bản sàn.",
                        )
                    )
                    pw_name = st.text_input("✍️ Tên đoạn tường", value="Tường ngăn phòng / WC", key=f"p1_pw_name_{ver}_{sel_s_idx}", help="Tên nhận diện đoạn tường ngăn chia phòng.")
                    pw_mat = st.selectbox(
                        "✍️ Vật liệu tường",
                        WALL_BRICK_TYPES,
                        format_func=lambda k: WALL_MATERIAL_LABELS.get(k, k),
                        key=f"p1_pw_mat_{ver}_{sel_s_idx}",
                        help="Chọn loại gạch/vách nhẹ để tự tính tải trọng tường quy đổi ở Bước 2.",
                    )
                with p2:
                    pw_len = float(st.number_input("✍️ Chiều dài tường (m)", 0.5, 12.0, 2.5, 0.1, key=f"p1_pw_len_{ver}_{sel_s_idx}", help="Chiều dài thực tế đoạn tường ngăn trên sàn (m)."))
                    sel_bk_pw = bay_choices[pw_bay_i][0]
                    ix_pw, iy_pw = (int(v) for v in sel_bk_pw.split("-"))
                    hs_pw_m = info.get_bay_thickness_mm(story, ix_pw, iy_pw) / 1000.0
                    room_h_m = float(info.stories[sel_s_idx + 1].height_m) if (not story.is_roof and sel_s_idx + 1 < len(info.stories)) else float(story.height_m)
                    pw_h = float(st.number_input("✍️ Chiều cao tường (m)", 0.5, 5.0, round(max(1.0, room_h_m - hs_pw_m), 2), 0.1, key=f"p1_pw_h_{ver}_{sel_s_idx}", help="Chiều cao thực tế của đoạn tường ngăn (m)."))
                    pc_a, pc_b, pc_c = st.columns(3, gap="small")
                    pw_th = int(pc_a.selectbox("✍️ Dày (mm)", [100, 200], key=f"p1_pw_th_{ver}_{sel_s_idx}", help="Chiều dày tường ngăn (mm)."))
                    pw_dir = str(pc_b.selectbox("✍️ Phương", ["X", "Y"], key=f"p1_pw_dir_{ver}_{sel_s_idx}", help="Phương X (ngang theo mặt tiền) hoặc Y (dọc chiều sâu)."))
                    pw_op = float(pc_c.number_input("✍️ Cửa (%)", 0, 60, 15, 5, key=f"p1_pw_op_{ver}_{sel_s_idx}", help="Tỷ lệ lỗ mở cửa đi/cửa sổ (%).")) / 100.0

                pb_add, pb_del = st.columns(2, gap="small")
                with pb_add:
                    if st.button("➕ Thêm tường ngăn lên sàn", type="primary", width="stretch", key=f"p1_pw_add_{ver}_{sel_s_idx}", help="Bổ sung đoạn tường ngăn chia phòng vào ô sàn đang chọn."):
                        story.slab_partition_walls.append(
                            SlabPartitionWall(
                                wall_id=f"SPW-{sel_s_idx}-{len(story.slab_partition_walls) + 1}-{wrev}",
                                bay_key=bay_choices[pw_bay_i][0],
                                name=pw_name.strip() or "Tường ngăn trên sàn",
                                length_m=pw_len,
                                height_m=pw_h,
                                thickness_mm=pw_th,
                                opening_ratio=pw_op,
                                brick_type=str(pw_mat),
                                orientation=pw_dir,
                            )
                        )
                        _on_wall_geometry_changed()
                        st.session_state["p1_wall_rev"] = wrev + 1
                        st.rerun()
                with pb_del:
                    if story.slab_partition_walls and st.button("🗑️ Xóa tường ngăn gần nhất", width="stretch", key=f"p1_pw_del_{ver}_{sel_s_idx}", help="Xóa đoạn tường ngăn vừa thêm gần nhất của tầng này."):
                        story.slab_partition_walls.pop()
                        _on_wall_geometry_changed()
                        st.session_state["p1_wall_rev"] = wrev + 1
                        st.rerun()

    with plot_col:
        render_zone_header(f"Mặt bằng Bố trí Tường — {get_story_slab_level_name(info.stories, sel_s_idx)}", "auto")
        hl_w_now = st.session_state[hl_w_key]
        fig_w = plot_story_framing_plan(
            info,
            story_index=sel_s_idx,
            show_walls=True,
            show_beam_labels=False,
            height=520,
            dark_bg=bool(st.session_state.get("plan_dark_bg", True)),
            highlight_wall_ids=hl_w_now,
        )
        from ui.components.p2_pro_widgets import overlay_partition_walls_on_plan

        overlay_partition_walls_on_plan(fig_w, info, sel_s_idx, dark_bg=bool(st.session_state.get("plan_dark_bg", True)))
        st.plotly_chart(fig_w, width="stretch", key=f"p1_wall_plan_{ver}_{sel_s_idx}_{wrev}", config=_PLOTLY_CFG)

        len_200 = sum(w.length_m for w in story.walls if w.thickness_mm >= 200)
        len_100 = sum(w.length_m for w in story.walls if 0 < w.thickness_mm < 200)
        pw_tot = calc_slab_partition_wall_equiv_load(story.slab_partition_walls, max(info.get_story_area_m2(story), 1.0))
        st.info(
            f"🧱 **Tường {get_story_slab_level_name(info.stories, sel_s_idx)}:** "
            f"Tường bao 200mm = **{len_200:.1f} m** • Tường ngăn trên dầm = **{len_100:.1f} m** • "
            f"Tường ngăn trên sàn = **{len(story.slab_partition_walls)} đoạn** ({pw_tot['total_gd_kN']:.1f} kN tt)."
        )
