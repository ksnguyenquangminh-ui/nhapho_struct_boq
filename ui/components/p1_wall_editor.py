"""Giao diện Bước 1 — Subtab 4. Tường (Đợt 107):
Thống nhất Tầng 1 (Đà kiềng cốt ±0.000) & các tầng trên trên 1 Khung CAD vẽ tường kiểu Revit,
bỏ bảng/biểu đồ trùng lặp và tự sinh Bảng Tải trọng Tường Đã Chốt đồng bộ sang Bước 2 & Bước 3.
"""

from __future__ import annotations

import copy
from typing import Any

import pandas as pd
import streamlit as st

from core.geometry.aux_cad_sync import (
    apply_story_wall_cad_commit,
    build_confirmed_story_wall_load_rows,
    build_story_wall_cad_payload,
)
from core.geometry.cad_story_scope import EDIT_SCOPE_LABELS
from models.project_model import (
    ProjectInfo,
    generate_default_walls,
    get_story_slab_level_name,
)
from ui.components.p1_prelim_helpers import _invalidate_prelim_cache
from ui.components.p2_ground_loads_calc import apply_default_t1_wall_preset, get_or_sync_ground_wall_configs
from ui.components.p2_load_helpers import _invalidate_load_caches
from ui.components.struct_cad_editor import render_struct_wall_cad_editor
from ui.ui_helpers import render_zone_header


def _on_wall_geometry_changed() -> None:
    _invalidate_prelim_cache()
    _invalidate_load_caches()
    st.session_state.layout_rev = int(st.session_state.get("layout_rev", 0)) + 1


def _wall_level_title(info: ProjectInfo, idx: int) -> str:
    if idx == -1:
        return "Tầng 1 — Tường trên Đà kiềng / Giằng móng (Cốt ±0.000)"
    return f"Tường trên {get_story_slab_level_name(info.stories, idx)} (Đỉnh {info.stories[idx].name}, H={info.stories[idx].height_m}m)"


def _wall_level_short(info: ProjectInfo, idx: int) -> str:
    return "Tầng 1 (Đà kiềng)" if idx == -1 else get_story_slab_level_name(info.stories, idx)


def _copy_walls_between_levels(info: ProjectInfo, src_idx: int, dst_idx: int) -> None:
    """Chép đồng bộ tường giữa mọi cặp tầng (kể cả giữa Tầng 1 Đà kiềng và các tầng trên)."""
    if src_idx == dst_idx:
        return
    if dst_idx == -1 and src_idx >= 0:
        src_s = info.stories[src_idx]
        w_cfgs = get_or_sync_ground_wall_configs(info)
        by_bid = {str(w.beam_id): w for w in src_s.walls}
        for sk in list(w_cfgs.keys()):
            # Khớp theo trục/nhịp giữa BX/BY và DKX/DKY nếu tương ứng, hoặc áp biên/trong
            cand = by_bid.get(sk)
            if cand is not None:
                w_cfgs[sk] = {
                    "thickness_mm": int(cand.thickness_mm),
                    "opening_ratio": float(cand.opening_ratio),
                    "brick_type": str(cand.brick_type),
                    "custom_height_m": float(cand.custom_height_m),
                    "align_mode": "center",
                }
        info.soil.foundation_layout["substructure_v2_walls"] = w_cfgs
        if not any(int(v.get("thickness_mm", 0) or 0) > 0 for v in w_cfgs.values()):
            apply_default_t1_wall_preset(info, clear_all=False)
    elif src_idx == -1 and dst_idx >= 0:
        dst_s = info.stories[dst_idx]
        w_cfgs = get_or_sync_ground_wall_configs(info)
        has_any = any(int(v.get("thickness_mm", 0) or 0) > 0 for v in w_cfgs.values())
        if has_any:
            dst_s.walls = generate_default_walls(info.grid, preset=("roof" if dst_s.is_roof else "typical"))
            dst_s.slab_partition_walls = []
    elif src_idx >= 0 and dst_idx >= 0:
        src_s = info.stories[src_idx]
        dst_s = info.stories[dst_idx]
        dst_s.walls = copy.deepcopy(src_s.walls)
        dst_s.slab_partition_walls = copy.deepcopy(src_s.slab_partition_walls)
    info.ensure_story_layouts()


def render_p1_wall_workspace(info: ProjectInfo, ver: int) -> None:
    """Không gian vẽ & chốt Tường thống nhất toàn công trình (Tầng 1 Đà kiềng → Tầng Mái)."""
    wrev = int(st.session_state.get("p1_wall_rev", 0))
    render_zone_header(
        "4. Thiết lập Hình học & Tải trọng Tường (CAD Vẽ tường kiểu Revit — Đồng bộ 3D, Bước 2 & Bước 3)",
        "mixed",
        "Vẽ tường trực tiếp trên Khung CAD cho cả Tầng 1 (Đà kiềng cốt ±0.000) và các tầng trên theo 3 chế độ (Tim / Biên trái / Biên phải), tự tính tải tường & chốt sang Bước 2–3.",
    )

    story_names = [s.name for s in info.stories]
    wall_lvl_opts = [-1] + list(range(len(story_names)))
    top1, top2, top3 = st.columns([1.45, 1.25, 1.30], gap="small")
    with top1:
        sel_s_idx = int(
            st.selectbox(
                "✍️ Chọn tầng bố trí tường:",
                wall_lvl_opts,
                format_func=lambda i: _wall_level_title(info, i),
                key=f"p1_w_sel_st_{ver}",
                help="Chọn mặt bằng tầng cần bố trí tường (gộp chung cả Tầng 1 trên Đà kiềng cốt ±0.000 và Tầng 2 → Tầng Mái).",
            )
        )

    with top2:
        cp_opts = [i for i in wall_lvl_opts if i != sel_s_idx]
        src_cp: Any = (
            st.selectbox(
                "✍️ Chép bố trí tường từ tầng:",
                cp_opts,
                format_func=lambda i: _wall_level_short(info, i),
                key=f"p1_w_cp_src_{ver}_{sel_s_idx}",
                help="Sao chép nhanh bố trí tường từ tầng khác sang tầng đang chọn.",
            )
            if cp_opts
            else None
        )

    _w_lbl = _wall_level_short(info, sel_s_idx)
    _w_lock_key = f"p1_wall_cad_locked_{ver}_{sel_s_idx}"
    _w_locked = bool(st.session_state.get(_w_lock_key, False))

    with top3:
        st.markdown("<div style='height: 28px;'></div>", unsafe_allow_html=True)
        bc1, bc2, bc3 = st.columns(3, gap="small")
        with bc1:
            if src_cp is not None and st.button(
                "📋 Chép",
                width="stretch",
                key=f"p1_w_cp_btn_{ver}_{sel_s_idx}",
                help="Sao chép bố trí tường từ tầng nguồn sang tầng đang chọn.",
            ):
                _copy_walls_between_levels(info, int(src_cp), sel_s_idx)
                st.session_state[_w_lock_key] = False
                _on_wall_geometry_changed()
                st.session_state["p1_wall_rev"] = wrev + 1
                st.rerun()
        with bc2:
            if st.button(
                "🔄 Mẫu chuẩn",
                width="stretch",
                key=f"p1_w_rst_btn_{ver}_{sel_s_idx}",
                help="Áp nhanh mẫu tường bao 200mm & tường ngăn chuẩn theo lưới trục cho tầng đang chọn.",
            ):
                if sel_s_idx == -1:
                    apply_default_t1_wall_preset(info, clear_all=False)
                    info.soil.foundation_layout["substructure_v2_partition_walls"] = []
                else:
                    st_cur = info.stories[sel_s_idx]
                    preset = "roof" if st_cur.is_roof else "typical"
                    st_cur.walls = generate_default_walls(info.grid, preset=preset)
                    st_cur.slab_partition_walls = []
                    info.ensure_story_layouts()
                st.session_state[_w_lock_key] = False
                _on_wall_geometry_changed()
                st.session_state["p1_wall_rev"] = wrev + 1
                st.rerun()
        with bc3:
            if st.button(
                "🧹 Xóa hết",
                width="stretch",
                key=f"p1_w_clr_btn_{ver}_{sel_s_idx}",
                help="Xóa sạch toàn bộ tường trên tầng đang chọn để vẽ mới từ đầu trên Khung CAD.",
            ):
                if sel_s_idx == -1:
                    apply_default_t1_wall_preset(info, clear_all=True)
                    info.soil.foundation_layout["substructure_v2_partition_walls"] = []
                else:
                    st_cur = info.stories[sel_s_idx]
                    for w_seg in st_cur.walls:
                        w_seg.thickness_mm = 0
                    st_cur.slab_partition_walls = []
                st.session_state[_w_lock_key] = False
                _on_wall_geometry_changed()
                st.session_state["p1_wall_rev"] = wrev + 1
                st.rerun()

    # 1. Khung Bản vẽ CAD Tương tác Tường (kiểu Revit — dùng chung Tầng 1 Đà kiềng & các tầng trên)
    st.markdown(f"**1. Khung Bản vẽ CAD Tường (Vẽ tim / Biên trái / Biên phải • Xóa tường • Chọn loại & chiều cao) — {_w_lbl}**")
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
                _w_sc = "one" if sel_s_idx == -1 else str(_w_ev.get("edit_scope") or "one")
                _w_res = apply_story_wall_cad_commit(
                    info,
                    sel_s_idx,
                    _w_ev.get("walls") or [],
                    _w_ev.get("partition_walls") or [],
                    edit_scope=_w_sc,
                )
                st.session_state[_w_lock_key] = True
                _on_wall_geometry_changed()
                st.session_state["p1_wall_rev"] = wrev + 1
                _sc_txt = (
                    f" + đồng bộ {len(_w_res['synced_stories'])} tầng ({EDIT_SCOPE_LABELS.get(_w_sc, _w_sc)})"
                    if _w_res["synced_stories"]
                    else ""
                )
                st.toast(
                    f"🔒 Đã chốt CAD Tường {_w_lbl}: {_w_res['active_walls']} tường trên dầm/ĐK, {_w_res['partition_walls']} vách ngăn trên sàn{_sc_txt}.",
                    icon="✅",
                )
                st.rerun()
            elif _w_act == "unlock_edit":
                st.session_state[_w_lock_key] = False
                st.rerun()

    # 2. Bảng Tải trọng Tường Đã Chốt (chỉ xuất khi đã nhấn 🔒 Chốt bản vẽ — đưa thẳng vào Bước 2 & Bước 3)
    if _w_locked:
        st.markdown("---")
        w_tbl = build_confirmed_story_wall_load_rows(info, sel_s_idx, _w_lbl)
        st.markdown(
            f"**2. Bảng Tải trọng Tường Đã Chốt — {_w_lbl} ({w_tbl['count']} đoạn tường — đã đồng bộ sang Bước 2 Truyền tải & Bước 3 FEM)**"
        )
        m1, m2, m3, m4 = st.columns(4, gap="small")
        m1.metric("Số đoạn tường", f"{w_tbl['count']} đoạn")
        m2.metric("Tổng chiều dài ΣL", f"{w_tbl['total_length_m']:.2f} m")
        m3.metric("Tổng tải tiêu chuẩn ΣG_tc", f"{w_tbl['total_gk_kN']:.1f} kN")
        m4.metric("Tổng tải tính toán ΣG_tt", f"{w_tbl['total_gd_kN']:.1f} kN")
        if w_tbl["rows"]:
            st.dataframe(pd.DataFrame(w_tbl["rows"]), width="stretch", hide_index=True)
        else:
            st.info(f"Bản vẽ tường {_w_lbl} hiện không có đoạn tường nào (0 kN). Nhấn **✏️ Sửa bản vẽ** trên Khung CAD để vẽ thêm tường.")
    else:
        st.caption(
            f"💡 Dùng **🧱 Vẽ tường** (chọn **Tim / Biên trái / Biên phải**, loại tường & chiều cao **Mặc định** hoặc **Tùy chọn**) hoặc **🗑️ Xóa tường** trực tiếp trên Khung CAD, sau đó nhấn **🔒 Chốt bản vẽ {_w_lbl}** để sinh Bảng Tải trọng Tường đưa vào tính nội lực."
        )
