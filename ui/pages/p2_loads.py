from core.design.section_upsizer import apply_urban_wind_preset
"""Trang 2: Khai báo tải trọng (Sàn, Preset, Tải đặc biệt, Tường, Gió) & Sơ đồ Truyền tải 4 cấp (TCVN 2737:2023)."""

import copy
import hashlib
import json
from dataclasses import asdict
from typing import Any, Dict, List

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from config.load_standards import (
    IMPORTANCE_FACTORS,
    LIVE_LOAD_PRESETS,
    TERRAIN_DESCRIPTIONS,
    WIND_ZONES_W0_DAN_M2,
)
from core.analysis.load_transfer import (
    BuildingLoadTransferReport,
    build_full_load_transfer_report,
)
from core.loads.dead_live_load import (
    WALL_MATERIAL_LABELS,
    SlabLayer,
    calc_slab_loads,
    calc_slab_partition_wall_equiv_load,
    calc_wall_line_load,
    get_default_finishing_layers,
    get_default_finishing_presets,
    resolve_finishing_layers_for_preset,
)
from core.loads.wind_load import calc_wind_loads_by_story
from models.project_model import (
    get_story_slab_level_name,
    WALL_BRICK_TYPES,
    WIND_SIDE_EXPOSURE_OPTIONS,
    ProjectInfo,
    SlabLoadConfig,
    SlabPartitionWall,
    SpecialLoadItem,
    generate_default_walls,
    get_wall_height_on_story_beam_m,
)
from models.project_model import resolve_effective_building_grade
from ui.components.p2_ground_loads import (
    build_step2_payload,
    compute_substructure_nodal_loads,
    render_ground_slab_loads_editor,
    render_ground_walls_editor,
)
from ui.workflow_ui import inject_workflow_css, render_confirm_and_nav_bar
from ui.ui_helpers import (
    render_input_auto_legend,
    render_lazy_tab_bar,
    render_zone_header,
)
from utils.calc_notes import build_load_calc_memo, build_load_transfer_memo
from utils.plotting import (
    apply_high_contrast_theme,
    plot_load_transfer_elevation,
    plot_load_transfer_plan,
    plot_load_transfer_theory_diagrams,
    plot_story_framing_plan,
)

_fragment = getattr(st, "fragment", lambda fn: fn)
_PLOTLY_CFG = {"scrollZoom": True, "doubleClick": "reset", "displayModeBar": "hover", "displaylogo": False}


def _ensure_slab_layers() -> List[SlabLayer]:
    if "slab_layers" not in st.session_state:
        st.session_state.slab_layers = get_default_finishing_layers()
    return st.session_state.slab_layers


def _invalidate_load_caches() -> None:
    """Xóa đồng bộ toàn bộ cache Bước 2 -> Bước 6 khi bất kỳ thông số tải trọng nào thay đổi."""
    for key in (
        "_lt_cache_key",
        "_lt_cache_report",
        "_prelim_cache_key",
        "_prelim_cache_report",
        "building_analysis",
        "frame_results",
        "wind_results",
        "_p3_analysis_sig",
        "_p4_design_sig",
    ):
        st.session_state.pop(key, None)

    res = st.session_state.get("results")
    if res is not None:
        for attr in ("slab_results", "beam_results", "column_results", "foundation_results", "stair_results", "neck_column_results", "tie_beam_results"):
            val = getattr(res, attr, None)
            if isinstance(val, list):
                val.clear()
        for attr in ("boq_items", "boq_summary"):
            if hasattr(res, attr):
                cur = getattr(res, attr)
                if isinstance(cur, list):
                    cur.clear()
                elif isinstance(cur, dict):
                    cur.clear()


def _compute_lt_cache_key(info: ProjectInfo, layers: List[SlabLayer]) -> str:
    layer_sig = [(l.name, l.thickness_mm, l.unit_weight_kN_m3, l.gamma_f) for l in layers]
    raw = json.dumps(
        {"info": info.to_dict(), "layers": layer_sig},
        sort_keys=True,
        ensure_ascii=False,
    ).encode("utf-8")
    return hashlib.md5(raw).hexdigest()


def _get_cached_load_transfer_report(
    info: ProjectInfo,
    layers: List[SlabLayer],
) -> BuildingLoadTransferReport:
    key = _compute_lt_cache_key(info, layers)
    if (
        st.session_state.get("_lt_cache_key") == key
        and st.session_state.get("_lt_cache_report") is not None
    ):
        return st.session_state["_lt_cache_report"]

    rep = build_full_load_transfer_report(info, finishing_layers=layers)
    st.session_state["_lt_cache_key"] = key
    st.session_state["_lt_cache_report"] = rep
    return rep


def _available_preset_names(info: ProjectInfo) -> List[str]:
    names = ["Mặc định"] + list(get_default_finishing_presets().keys())
    for k in (info.finishing_presets or {}).keys():
        if k not in names:
            names.append(k)
    return names


def _layer_signature(items: List[SlabLayer]) -> List[tuple]:
    return [
        (x.name.strip(), round(float(x.thickness_mm), 4), round(float(x.unit_weight_kN_m3), 4), round(float(x.gamma_f), 4))
        for x in items
    ]


def _render_slab_loads_fragment(info: ProjectInfo, ver: int, layers: List[SlabLayer]) -> None:
    """Fragment Tab 2.1: Gộp Cấu tạo hoàn thiện + Preset + Gán tải từng Ô sàn/BC & Tải đặc biệt + ψ_n."""
    sub_opts = [
        "📐 Cấu tạo Hoàn thiện, Preset & Gán tải Ô sàn",
        "⚡ Tải đặc biệt & Giảm hoạt tải ψ_n",
    ]
    active_sub = render_lazy_tab_bar(sub_opts, key=f"nhapho_p2_t1_sub_{ver}")

    # --- SUB-TAB 1: WORKSPACE HỢP NHẤT CẤU TẠO HOÀN THIỆN + PRESET + GÁN TẢI TỪNG Ô SÀN ---
    if active_sub == sub_opts[0]:
        preset_opts = _available_preset_names(info)
        story_names = [s.name for s in info.stories]
        p_rev = st.session_state.get("p2_preset_rev", 0)
        bl_rev = st.session_state.get("p2_bl_rev", 0)

        def_gk = sum(x.gk_kN_m2 for x in layers)
        def_gd = sum(x.gd_kN_m2 for x in layers)
        n_custom_presets = len(info.finishing_presets or {})

        k1, k2, k3, k4 = st.columns(4)
        k1.metric("🤖 Hoàn thiện Mặc định (tt)", f"{def_gd:.2f} kN/m²", f"tc: {def_gk:.2f} kN/m²")
        k2.metric("🤖 Thư viện Preset", f"{len(preset_opts)} cấu hình", f"{n_custom_presets} tùy chỉnh riêng")
        k3.metric("🤖 Số tầng khai báo", f"{len(story_names)} tầng", f"Tổng sàn: {info.total_floor_area_m2:.1f} m²")
        k4.metric(
            "🤖 Giảm hoạt tải ψ_n",
            "Đang bật" if info.use_live_load_reduction else "Tắt (100% HT)",
            "TCVN 2737:2023" if info.use_live_load_reduction else "Thiên về an toàn",
        )

        # KHỐI 1: CẤU TẠO LỚP HOÀN THIỆN & THƯ VIỆN PRESET (HỢP NHẤT TRONG 1 BẢNG CHỈNH DUY NHẤT)
        with st.expander("🧱 1. Cấu tạo lớp hoàn thiện & Thư viện Preset (Mặc định + WC, Ban công, Mái...)", expanded=True):
            cfg_l, cfg_r = st.columns([1.05, 1.55])
            with cfg_l:
                sel_preset = st.selectbox(
                    "✍️ Chọn cấu hình hoàn thiện để xem / chỉnh sửa:",
                    preset_opts,
                    format_func=lambda p: "⭐ Mặc định (Toàn nhà)" if p == "Mặc định" else f"📌 {p}",
                    key=f"p2_unified_preset_sel_{ver}",
                )
                preset_summary_rows = []
                for p_name in preset_opts:
                    p_ly = layers if p_name == "Mặc định" else resolve_finishing_layers_for_preset(p_name, info.finishing_presets, layers)
                    is_cust = p_name in (info.finishing_presets or {})
                    preset_summary_rows.append(
                        {
                            "🤖 Cấu hình": f"👉 {p_name}" if p_name == sel_preset else p_name,
                            "🤖 g_tc (kN/m²)": round(sum(x.gk_kN_m2 for x in p_ly), 2),
                            "🤖 g_tt (kN/m²)": round(sum(x.gd_kN_m2 for x in p_ly), 2),
                            "🤖 Trạng thái": "Tùy chỉnh" if is_cust else ("Toàn nhà" if p_name == "Mặc định" else "Chuẩn"),
                        }
                    )
                st.dataframe(pd.DataFrame(preset_summary_rows), use_container_width=True, hide_index=True, height=225)

            with cfg_r:
                cur_layers = (
                    layers
                    if sel_preset == "Mặc định"
                    else resolve_finishing_layers_for_preset(sel_preset, info.finishing_presets, layers)
                )
                hc1, hc2 = st.columns([1.5, 1.0])
                with hc1:
                    st.markdown(f"**Chi tiết các lớp cấu tạo — `{sel_preset}`**")
                with hc2:
                    st.markdown(
                        f"<div style='text-align:right;font-weight:600;padding-top:2px;'>"
                        f"Tổng: {sum(x.gk_kN_m2 for x in cur_layers):.2f} tc / "
                        f"<span style='color:#38BDF8'>{sum(x.gd_kN_m2 for x in cur_layers):.2f} kN/m² tt</span></div>",
                        unsafe_allow_html=True,
                    )

                df_ed_src = pd.DataFrame(
                    [
                        {
                            "✍️ Tên lớp cấu tạo": x.name,
                            "✍️ Dày (mm)": float(x.thickness_mm),
                            "✍️ γ (kN/m³)": float(x.unit_weight_kN_m3),
                            "✍️ γf": float(x.gamma_f),
                        }
                        for x in cur_layers
                    ]
                )
                ed_ly = st.data_editor(
                    df_ed_src,
                    num_rows="dynamic",
                    use_container_width=True,
                    column_config={
                        "✍️ Dày (mm)": st.column_config.NumberColumn(min_value=0.0, max_value=300.0, step=5.0),
                        "✍️ γ (kN/m³)": st.column_config.NumberColumn(min_value=0.5, max_value=30.0, step=0.5),
                        "✍️ γf": st.column_config.NumberColumn(min_value=1.0, max_value=1.5, step=0.05),
                    },
                    key=f"p2_unified_ly_ed_{ver}_{sel_preset}_{p_rev}",
                )

                parsed_layers: List[SlabLayer] = []
                for _, r in ed_ly.iterrows():
                    if pd.notna(r["✍️ Tên lớp cấu tạo"]) and str(r["✍️ Tên lớp cấu tạo"]).strip():
                        parsed_layers.append(
                            SlabLayer(
                                name=str(r["✍️ Tên lớp cấu tạo"]).strip(),
                                thickness_mm=float(r["✍️ Dày (mm)"]) if pd.notna(r["✍️ Dày (mm)"]) else 0.0,
                                unit_weight_kN_m3=float(r["✍️ γ (kN/m³)"]) if pd.notna(r["✍️ γ (kN/m³)"]) else 18.0,
                                gamma_f=float(r["✍️ γf"]) if pd.notna(r["✍️ γf"]) else 1.2,
                            )
                        )

                if sel_preset == "Mặc định":
                    if parsed_layers and _layer_signature(parsed_layers) != _layer_signature(layers):
                        st.session_state.slab_layers = parsed_layers
                        layers = parsed_layers
                        _invalidate_load_caches()
                        st.rerun()
                    b1, b2 = st.columns([1.4, 1.0])
                    with b1:
                        st.caption("Chỉnh trực tiếp trên bảng — hệ thống tự lưu và đồng bộ toàn bộ dự án.")
                    with b2:
                        if st.button("🔄 Khôi phục mặc định chuẩn", use_container_width=True, key=f"p2_rst_def_ly_{ver}"):
                            st.session_state.slab_layers = get_default_finishing_layers()
                            _invalidate_load_caches()
                            st.session_state["p2_preset_rev"] = p_rev + 1
                            st.rerun()
                else:
                    pb1, pb2 = st.columns(2)
                    with pb1:
                        if st.button("💾 Lưu Preset & Đồng bộ", type="primary", use_container_width=True, key=f"p2_save_preset_{ver}_{sel_preset}"):
                            if parsed_layers:
                                info.finishing_presets[sel_preset] = [asdict(x) for x in parsed_layers]
                                _invalidate_load_caches()
                                st.session_state["p2_preset_rev"] = p_rev + 1
                                st.session_state["p2_bl_rev"] = bl_rev + 1
                                st.rerun()
                    with pb2:
                        if sel_preset in (info.finishing_presets or {}) and st.button(
                            "🔄 Khôi phục Preset chuẩn", use_container_width=True, key=f"p2_rst_preset_{ver}_{sel_preset}"
                        ):
                            info.finishing_presets.pop(sel_preset, None)
                            _invalidate_load_caches()
                            st.session_state["p2_preset_rev"] = p_rev + 1
                            st.session_state["p2_bl_rev"] = bl_rev + 1
                            st.rerun()

        # KHỐI 2: GÁN TẢI CHI TIẾT TỪNG Ô SÀN & BAN CÔNG NGAY PHÍA DƯỚI
        render_zone_header(
            "2. Gán Preset hoàn thiện & Tải trọng từng Ô sàn / Ban công theo tầng",
            "mixed",
            "Chọn Preset, Công năng hoặc Tĩnh tải bổ sung cho từng ô • Mọi thay đổi tự động đồng bộ sang Truyền tải, FEM & Thiết kế",
        )

        slab_lvl_opts = [-1] + list(range(len(story_names)))
        s_c1, s_c2, s_c3, s_c4 = st.columns([1.35, 1.35, 1.15, 0.85])
        with s_c1:
            sel_s_idx = st.selectbox(
                "✍️ Chọn tầng cấu hình:",
                slab_lvl_opts,
                format_func=lambda i: (
                    "Sàn Tầng 1 (Cốt ±0.000 — Đồng bộ Phần ngầm)"
                    if i == -1
                    else f"Sàn {get_story_slab_level_name(info.stories, i)} (Đỉnh {story_names[i]} • {info.stories[i].usage})"
                ),
                key=f"p2_bl_st_{ver}",
            )

        if sel_s_idx == -1:
            render_ground_slab_loads_editor(info, ver, layers, preset_opts, on_change=_invalidate_load_caches)
            return

        story = info.stories[sel_s_idx]
        if info.is_stairwell_on_story(sel_s_idx):
            from models.project_model import STAIR_TYPE_OPTIONS, calc_stairwell_plan_loads
            _sw_ld = calc_stairwell_plan_loads(info, sel_s_idx)
            _sw_type_lbl = STAIR_TYPE_OPTIONS.get(getattr(info.stairwell, "stair_type_code", "2_ve_chu_U"), "Cầu thang bộ")
            st.info(
                f"🪜 **Ô Cầu thang ({_sw_type_lbl}, phương {info.stairwell.span_direction}) — Khóa chống trùng tải từ Bước 1:** "
                f"Tĩnh tải quy đổi **{_sw_ld['gd_eq_kN_m2']:.2f} kN/m²** | Hoạt tải quy đổi **{_sw_ld['qd_eq_kN_m2']:.2f} kN/m²** "
                f"| Tổng lực ô thang **{_sw_ld['P_des_kN']:.1f} kN** tt. *(Tự động trừ lỗ mở, không cộng đè tải sàn thường).*"
            )

        with s_c2:
            bulk_p_col, bulk_btn_col = st.columns([1.35, 1.0])
            with bulk_p_col:
                bulk_preset = st.selectbox(
                    "✍️ Áp nhanh Preset:",
                    preset_opts,
                    key=f"p2_bl_bulk_p_{ver}_{sel_s_idx}",
                )
            with bulk_btn_col:
                st.write("")
                if st.button("⚡ Áp cả tầng", use_container_width=True, key=f"p2_bl_bulk_btn_{ver}_{sel_s_idx}"):
                    for ix in range(len(info.grid.x_spans_m)):
                        for iy in range(len(info.grid.y_spans_m)):
                            mode = info.get_bay_mode(story, ix, iy)
                            sw_full = (
                                info.is_stairwell_on_story(sel_s_idx)
                                and bool(info.stairwell.full_bay)
                                and info.stairwell.bay_ix == ix
                                and info.stairwell.bay_iy == iy
                            )
                            if mode in ("Trống", "Cầu thang") or sw_full:
                                continue
                            bk = f"{ix}-{iy}"
                            cur_c = copy.deepcopy(info.get_bay_load_config(story, bk))
                            cur_c.finishing_preset = bulk_preset
                            story.bay_loads[bk] = cur_c
                    _invalidate_load_caches()
                    st.session_state["p2_bl_rev"] = bl_rev + 1
                    st.rerun()

        with s_c3:
            copy_opts = [i for i in range(len(story_names)) if i != sel_s_idx]
            cp_sel_col, cp_btn_col = st.columns([1.3, 1.0])
            with cp_sel_col:
                src_cp = (
                    st.selectbox(
                        "✍️ Chép từ mặt bằng sàn:",
                        copy_opts,
                        format_func=lambda i: f"Sàn {get_story_slab_level_name(info.stories, i)} ({story_names[i]})",
                        key=f"p2_bl_cp_src_{ver}_{sel_s_idx}",
                    )
                    if copy_opts
                    else None
                )
            with cp_btn_col:
                st.write("")
                if src_cp is not None and st.button("📋 Chép", use_container_width=True, key=f"p2_bl_cp_btn_{ver}_{sel_s_idx}"):
                    story.bay_loads = copy.deepcopy(info.stories[src_cp].bay_loads)
                    _invalidate_load_caches()
                    st.session_state["p2_bl_rev"] = bl_rev + 1
                    st.rerun()

        with s_c4:
            st.write("")
            if st.button("🔄 Đặt lại tầng", use_container_width=True, key=f"p2_bl_rst_btn_{ver}_{sel_s_idx}"):
                story.bay_loads = {}
                _invalidate_load_caches()
                st.session_state["p2_bl_rev"] = bl_rev + 1
                st.rerun()

        usage_opts = ["(Kế thừa tầng)"] + list(LIVE_LOAD_PRESETS.keys())
        rows = []
        row_keys: List[str] = []
        dup_pw_bays: List[str] = []

        for ix, lx in enumerate(info.grid.x_spans_m):
            for iy, ly in enumerate(info.grid.y_spans_m):
                mode = info.get_bay_mode(story, ix, iy)
                sw_full_here = (
                    info.is_stairwell_on_story(sel_s_idx)
                    and bool(info.stairwell.full_bay)
                    and info.stairwell.bay_ix == ix
                    and info.stairwell.bay_iy == iy
                )
                if mode in ("Trống", "Cầu thang") or sw_full_here:
                    continue
                bk = f"{ix}-{iy}"
                cfg = info.get_bay_load_config(story, bk)
                hs_mm = info.get_bay_thickness_mm(story, ix, iy)
                p_layers = resolve_finishing_layers_for_preset(cfg.finishing_preset, info.finishing_presets, layers)
                eff_u = cfg.usage_code if cfg.usage_code else ("I1_SAN_THUONG" if mode == "Sân thượng" else story.usage)
                qk_ov = cfg.qk_override_kN_m2 if cfg.qk_override_kN_m2 >= 0 else None
                sl = calc_slab_loads(hs_mm, eff_u, p_layers, cfg.partition_equiv_kN_m2, cfg.extra_dead_kN_m2, qk_ov)
                bay_pws = info.get_bay_partition_walls(story, bk)
                pw_eq = calc_slab_partition_wall_equiv_load(bay_pws, max(lx * ly, 1e-6))
                if cfg.partition_equiv_kN_m2 > 0.0 and bay_pws:
                    dup_pw_bays.append(bk)
                pos_lbl = f"({info.grid.x_labels[ix]}–{info.grid.x_labels[ix + 1]})×({info.grid.y_labels[iy]}–{info.grid.y_labels[iy + 1]})"
                gd_tot = round(sl["total_gd"] + pw_eq["equiv_gd_kN_m2"], 2)
                qd_tot = round(sl["qd"], 2)
                row_keys.append(bk)
                rows.append(
                    {
                        "🤖 Mã ô": bk,
                        "🤖 Vị trí / Loại": f"{pos_lbl} • {mode} ({lx:.1f}×{ly:.1f}m)",
                        "🤖 h (mm)": int(hs_mm),
                        "✍️ Preset hoàn thiện": cfg.finishing_preset if cfg.finishing_preset in preset_opts else "Mặc định",
                        "✍️ Công năng riêng": cfg.usage_code if cfg.usage_code in usage_opts else "(Kế thừa tầng)",
                        "✍️ Ghi đè qk (-1=Tự)": float(cfg.qk_override_kN_m2),
                        "✍️ Tĩnh tải thêm": float(cfg.extra_dead_kN_m2),
                        "✍️ Tường ngăn q.đổi": float(cfg.partition_equiv_kN_m2),
                        "🤖 gd / qd (kN/m²)": f"{gd_tot:.2f} / {qd_tot:.2f}",
                        "🤖 Tổng tt (kN/m²)": round(gd_tot + qd_tot, 2),
                    }
                )

        for bc_key, bc_len, bc_h, bc_name in (
            ("BC-FRONT", story.front_cantilever_m, story.front_cantilever_h_mm, "Ban công trước"),
            ("BC-REAR", story.rear_cantilever_m, story.rear_cantilever_h_mm, "Ban công sau"),
        ):
            if bc_len <= 0:
                continue
            cfg = info.get_bay_load_config(story, bc_key)
            p_layers = resolve_finishing_layers_for_preset(cfg.finishing_preset, info.finishing_presets, layers)
            eff_u = cfg.usage_code if cfg.usage_code else "A1_BAN_CONG"
            qk_ov = cfg.qk_override_kN_m2 if cfg.qk_override_kN_m2 >= 0 else None
            sl = calc_slab_loads(bc_h, eff_u, p_layers, cfg.partition_equiv_kN_m2, cfg.extra_dead_kN_m2, qk_ov)
            row_keys.append(bc_key)
            rows.append(
                {
                    "🤖 Mã ô": bc_key,
                    "🤖 Vị trí / Loại": f"{bc_name} (vươn {bc_len:.2f}m)",
                    "🤖 h (mm)": int(bc_h),
                    "✍️ Preset hoàn thiện": cfg.finishing_preset if cfg.finishing_preset in preset_opts else "Mặc định",
                    "✍️ Công năng riêng": cfg.usage_code if cfg.usage_code in usage_opts else "(Kế thừa tầng)",
                    "✍️ Ghi đè qk (-1=Tự)": float(cfg.qk_override_kN_m2),
                    "✍️ Tĩnh tải thêm": float(cfg.extra_dead_kN_m2),
                    "✍️ Tường ngăn q.đổi": float(cfg.partition_equiv_kN_m2),
                    "🤖 gd / qd (kN/m²)": f"{sl['total_gd']:.2f} / {sl['qd']:.2f}",
                    "🤖 Tổng tt (kN/m²)": sl["total_design_kN_m2"],
                }
            )

        if not rows:
            st.info("Tầng này chưa có ô sàn nào đang bật.")
        else:
            ed_bl = st.data_editor(
                pd.DataFrame(rows),
                use_container_width=True,
                hide_index=True,
                disabled=["🤖 Mã ô", "🤖 Vị trí / Loại", "🤖 h (mm)", "🤖 gd / qd (kN/m²)", "🤖 Tổng tt (kN/m²)"],
                column_config={
                    "✍️ Preset hoàn thiện": st.column_config.SelectboxColumn(options=preset_opts),
                    "✍️ Công năng riêng": st.column_config.SelectboxColumn(options=usage_opts),
                    "✍️ Ghi đè qk (-1=Tự)": st.column_config.NumberColumn(min_value=-1.0, max_value=15.0, step=0.5),
                    "✍️ Tĩnh tải thêm": st.column_config.NumberColumn(min_value=0.0, max_value=15.0, step=0.2),
                    "✍️ Tường ngăn q.đổi": st.column_config.NumberColumn(min_value=0.0, max_value=8.0, step=0.2),
                },
                key=f"p2_bl_ed_{ver}_{sel_s_idx}_{bl_rev}",
            )
            bl_changed = False
            for idx_r, (_, r) in enumerate(ed_bl.iterrows()):
                bk = row_keys[idx_r]
                raw_u = str(r["✍️ Công năng riêng"])
                new_cfg = SlabLoadConfig(
                    finishing_preset=str(r["✍️ Preset hoàn thiện"]),
                    usage_code="" if raw_u == "(Kế thừa tầng)" else raw_u,
                    qk_override_kN_m2=float(r["✍️ Ghi đè qk (-1=Tự)"]),
                    extra_dead_kN_m2=max(0.0, float(r["✍️ Tĩnh tải thêm"])),
                    partition_equiv_kN_m2=max(0.0, float(r["✍️ Tường ngăn q.đổi"])),
                )
                old_cfg = info.get_bay_load_config(story, bk)
                if new_cfg != old_cfg:
                    story.bay_loads[bk] = new_cfg
                    bl_changed = True
            if bl_changed:
                _invalidate_load_caches()
                st.rerun()
            if dup_pw_bays:
                st.warning(
                    f"⚠️ Ô sàn **{', '.join(dup_pw_bays)}** đang nhập đồng thời cả *Tường ngăn q.đổi (kN/m²)* tại đây "
                    f"lẫn *Đoạn tường ngăn trên sàn* ở Tab 2.2 (hệ thống cộng gộp cả hai). Nên giữ 1 cách nhập để tránh trùng tải."
                )

    # --- SUB-TAB 2: TẢI ĐẶC BIỆT & GIẢM HOẠT TẢI ψ_n (ĐÃ BỎ TẢI LAN CAN) ---
    else:
        render_zone_header(
            "1. Giảm hoạt tải theo số tầng ψ_n (Điều 8.3.3 — TCVN 2737:2023)",
            "input",
            "Áp dụng đồng bộ khi tính lực dọc Cột & Nền móng; tắt mặc định để lấy 100% hoạt tải thiên về an toàn",
        )
        new_red = st.checkbox(
            "✍️ Áp dụng hệ số giảm hoạt tải theo số tầng ψ_n cho Cột & Móng (TCVN 2737:2023)",
            value=bool(info.use_live_load_reduction),
            key=f"p2_use_psi_n_{ver}",
        )
        if new_red != info.use_live_load_reduction:
            info.use_live_load_reduction = bool(new_red)
            _invalidate_load_caches()

        render_zone_header("2. Tải trọng đặc biệt trên ô sàn (Bồn nước mái, Bể cảnh, Thiết bị nặng...)", "mixed")
        if info.special_loads:
            df_sp = pd.DataFrame(
                [
                    {
                        "🤖 ID": sp.load_id,
                        "🤖 Mặt bằng sàn": get_story_slab_level_name(info.stories, sp.story_index) if 0 <= sp.story_index < len(info.stories) else f"T{sp.story_index + 1}",
                        "🤖 Mã ô": sp.bay_key,
                        "🤖 Tên tải đặc biệt": sp.name,
                        "🤖 Tĩnh tải gk (kN)": sp.gk_kN,
                        "🤖 Hoạt tải qk (kN)": sp.qk_kN,
                        "🤖 γf_g / γf_q": f"{sp.gamma_f_g:.2f} / {sp.gamma_f_q:.2f}",
                    }
                    for sp in info.special_loads
                ]
            )
            st.dataframe(df_sp, use_container_width=True, hide_index=True)
        else:
            st.info("Chưa có tải trọng đặc biệt nào. Thêm bồn nước mái hoặc thiết bị nặng ở biểu mẫu bên dưới nếu cần.")

        bay_opts: List[str] = [
            f"{ix}-{iy}"
            for ix in range(len(info.grid.x_spans_m))
            for iy in range(len(info.grid.y_spans_m))
        ] + ["BC-FRONT", "BC-REAR"]

        sp1, sp2, sp3, sp4 = st.columns([1.4, 1.1, 0.9, 1.0])
        with sp1:
            sp_name = st.text_input("✍️ Tên tải đặc biệt", value="Bồn nước Inox 2000L", key=f"p2_sp_name_{ver}")
        with sp2:
            sp_st_idx = st.selectbox(
                "✍️ Mặt bằng sàn tác dụng",
                range(len(info.stories)),
                index=len(info.stories) - 1,
                format_func=lambda i: f"Sàn {get_story_slab_level_name(info.stories, i)} (Đỉnh {info.stories[i].name})",
                key=f"p2_sp_st_{ver}",
            )
        with sp3:
            sp_bk = st.selectbox("✍️ Ô sàn đặt tải", bay_opts, key=f"p2_sp_bk_{ver}")
        with sp4:
            sp_gk = st.number_input("✍️ Tĩnh tải gk (kN)", 0.0, 200.0, 22.0, 1.0, key=f"p2_sp_gk_{ver}")

        sp5, sp6, sp7 = st.columns([1.0, 1.1, 1.1])
        with sp5:
            sp_qk = st.number_input("✍️ Hoạt tải qk (kN)", 0.0, 100.0, 0.0, 1.0, key=f"p2_sp_qk_{ver}")
        with sp6:
            st.write("")
            if st.button("➕ Thêm tải đặc biệt", type="primary", use_container_width=True, key=f"p2_sp_add_{ver}"):
                info.special_loads.append(
                    SpecialLoadItem(
                        load_id=f"SP-{len(info.special_loads) + 1}-{sp_st_idx}",
                        name=sp_name.strip() or "Tải đặc biệt",
                        story_index=int(sp_st_idx),
                        bay_key=str(sp_bk),
                        gk_kN=float(sp_gk),
                        qk_kN=float(sp_qk),
                    )
                )
                _invalidate_load_caches()
                st.rerun()
        with sp7:
            st.write("")
            if info.special_loads and st.button("🗑️ Xóa mục gần nhất", use_container_width=True, key=f"p2_sp_del_{ver}"):
                info.special_loads.pop()
                _invalidate_load_caches()
                st.rerun()


def _render_walls_fragment(info: ProjectInfo, ver: int) -> None:
    """Fragment Tab 2.2: Quản lý Tường xây trên dầm (BX/BY/DP) & Tường ngăn trực tiếp trên sàn + Mặt bằng soi."""
    wrev: int = st.session_state.get("p2_wall_rev", 0)
    render_zone_header(
        "Khai báo Tải trọng Tường xây trên Dầm (Lưới & Dầm phụ DP) và Tường ngăn trên Sàn",
        "mixed",
        "Hỗ trợ Gạch ống (18), Gạch đặc (20), Gạch nhẹ AAC (8.5) & Vách thạch cao/kính (3.5 kN/m³) • Tích ✨ Soi để phát sáng",
    )

    story_names = [s.name for s in info.stories]
    wall_lvl_opts = [-1] + list(range(len(story_names)))
    top1, top2, top3 = st.columns([1.4, 1.3, 1.1])
    with top1:
        sel_s_idx = st.selectbox(
            "✍️ Chọn mặt bằng Dầm–Sàn khai báo tường:",
            wall_lvl_opts,
            format_func=lambda i: (
                "Tầng 1 — Đà kiềng / Giằng móng (Cốt ±0.000)"
                if i == -1
                else f"Dầm–Sàn {get_story_slab_level_name(info.stories, i)} (Đỉnh {story_names[i]}, H={info.stories[i].height_m}m)"
            ),
            key=f"p2_w_sel_st_{ver}",
        )
    if sel_s_idx == -1:
        render_ground_walls_editor(info, ver, on_change=_invalidate_load_caches, plotly_cfg=_PLOTLY_CFG)
        return
    story = info.stories[sel_s_idx]

    with top2:
        cp_opts = [i for i in range(len(story_names)) if i != sel_s_idx]
        src_cp = (
            st.selectbox(
                "✍️ Sao chép tường từ mặt bằng:",
                cp_opts,
                format_func=lambda i: f"Dầm–Sàn {get_story_slab_level_name(info.stories, i)} ({story_names[i]})",
                key=f"p2_w_cp_src_{ver}_{sel_s_idx}",
            )
            if cp_opts
            else None
        )
    with top3:
        st.write("")
        bc1, bc2 = st.columns(2)
        with bc1:
            if src_cp is not None and st.button("📋 Chép tường", use_container_width=True, key=f"p2_w_cp_btn_{ver}_{sel_s_idx}"):
                src_s = info.stories[src_cp]
                story.walls = copy.deepcopy(src_s.walls)
                story.slab_partition_walls = copy.deepcopy(src_s.slab_partition_walls)
                info.ensure_story_layouts()
                _invalidate_load_caches()
                st.session_state.p2_wall_rev = wrev + 1
                st.rerun()
        with bc2:
            if st.button("🔄 Mẫu chuẩn", use_container_width=True, key=f"p2_w_rst_btn_{ver}_{sel_s_idx}"):
                preset = "roof" if story.is_roof else "typical"
                story.walls = generate_default_walls(info.grid, preset=preset)
                story.slab_partition_walls = []
                info.ensure_story_layouts()
                _invalidate_load_caches()
                st.session_state.p2_wall_rev = wrev + 1
                st.rerun()

    hl_w_key = f"p2_hl_walls_{ver}_{sel_s_idx}"
    if hl_w_key not in st.session_state:
        st.session_state[hl_w_key] = set()

    edit_col, plot_col = st.columns([1.3, 1.0])

    with edit_col:
        w_sub_opts = ["🧱 Tường trên Dầm (Lưới & DP)", "🏠 Tường ngăn trên Ô sàn"]
        active_w_sub = render_lazy_tab_bar(w_sub_opts, key=f"p2_w_subnav_{ver}")

        if active_w_sub == w_sub_opts[0]:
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
                use_container_width=True,
                hide_index=True,
                disabled=["🤖 ID", "🤖 Tuyến dầm", "🤖 L (m)", "🤖 gd (kN/m)"],
                column_config={
                    "✨ Soi": st.column_config.CheckboxColumn(width="small"),
                    "✍️ Dày (mm)": st.column_config.SelectboxColumn(options=[0, 100, 200]),
                    "✍️ Cửa (%)": st.column_config.NumberColumn(min_value=0, max_value=60, step=5),
                    "✍️ Vật liệu": st.column_config.SelectboxColumn(options=WALL_BRICK_TYPES),
                    "✍️ H riêng (0=Tự)": st.column_config.NumberColumn(min_value=0.0, max_value=6.0, step=0.1),
                },
                key=f"p2_walls_ed_{ver}_{sel_s_idx}_{wrev}",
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
                _invalidate_load_caches()
            st.caption(
                "📌 Mã vật liệu: `tuong_gach_ong_xay_vua` (Gạch ống 18) • `tuong_gach_dac` (Gạch đặc 20) • "
                "`tuong_gach_nhe_aac` (Gạch AAC 8.5) • `vach_thach_cao_kinh` (Vách nhẹ 3.5 kN/m³)."
            )

        else:
            st.markdown(f"**Danh sách tường ngăn xây trực tiếp trên bản sàn — {get_story_slab_level_name(info.stories, sel_s_idx)}**")
            if story.slab_partition_walls:
                pw_rows = []
                for pw in story.slab_partition_walls:
                    wl = calc_wall_line_load(pw.height_m, pw.thickness_mm, pw.brick_type, opening_ratio=pw.opening_ratio)
                    pw_rows.append(
                        {
                            "🤖 ID": pw.wall_id,
                            "🤖 Ô sàn": pw.bay_key,
                            "🤖 Tên tường": pw.name,
                            "🤖 L×H (m)": f"{pw.length_m:.2f}×{pw.height_m:.2f}",
                            "🤖 Dày (mm)": pw.thickness_mm,
                            "🤖 Vật liệu": WALL_MATERIAL_LABELS.get(pw.brick_type, pw.brick_type),
                            "🤖 Tổng gk / gd (kN)": f"{wl['gk_kN_m'] * pw.length_m:.1f} / {wl['gd_kN_m'] * pw.length_m:.1f}",
                        }
                    )
                st.dataframe(pd.DataFrame(pw_rows), use_container_width=True, hide_index=True)
            else:
                st.info("Tầng này chưa có tường ngăn đặt trực tiếp trên bản sàn.")

            st.markdown("**➕ Thêm đoạn tường ngăn trên sàn (`✍️ Người dùng nhập`)**")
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
                p1, p2 = st.columns(2)
                with p1:
                    pw_bay_i = st.selectbox(
                        "✍️ Ô sàn đặt tường ngăn:",
                        range(len(bay_choices)),
                        format_func=lambda i: bay_choices[i][1],
                        key=f"p2_pw_bay_{ver}_{sel_s_idx}",
                    )
                    pw_name = st.text_input("✍️ Tên đoạn tường", value="Tường ngăn phòng / WC", key=f"p2_pw_name_{ver}_{sel_s_idx}")
                    pw_mat = st.selectbox(
                        "✍️ Vật liệu tường",
                        WALL_BRICK_TYPES,
                        format_func=lambda k: WALL_MATERIAL_LABELS.get(k, k),
                        key=f"p2_pw_mat_{ver}_{sel_s_idx}",
                    )
                with p2:
                    pw_len = st.number_input("✍️ Chiều dài tường (m)", 0.5, 12.0, 2.5, 0.1, key=f"p2_pw_len_{ver}_{sel_s_idx}")
                    sel_bk_pw = bay_choices[pw_bay_i][0]
                    ix_pw, iy_pw = (int(v) for v in sel_bk_pw.split("-"))
                    hs_pw_m = info.get_bay_thickness_mm(story, ix_pw, iy_pw) / 1000.0
                    room_h_m = float(info.stories[sel_s_idx + 1].height_m) if (not story.is_roof and sel_s_idx + 1 < len(info.stories)) else float(story.height_m)
                    pw_h = st.number_input("✍️ Chiều cao tường (m)", 0.5, 5.0, round(max(1.0, room_h_m - hs_pw_m), 2), 0.1, key=f"p2_pw_h_{ver}_{sel_s_idx}")
                    pc_a, pc_b = st.columns(2)
                    with pc_a:
                        pw_th = st.selectbox("✍️ Dày (mm)", [100, 200], key=f"p2_pw_th_{ver}_{sel_s_idx}")
                    with pc_b:
                        pw_op = st.number_input("✍️ Cửa (%)", 0, 60, 15, 5, key=f"p2_pw_op_{ver}_{sel_s_idx}") / 100.0

                pb_add, pb_del = st.columns(2)
                with pb_add:
                    if st.button("➕ Thêm tường ngăn lên sàn", type="primary", use_container_width=True, key=f"p2_pw_add_{ver}_{sel_s_idx}"):
                        bk = bay_choices[pw_bay_i][0]
                        story.slab_partition_walls.append(
                            SlabPartitionWall(
                                wall_id=f"SPW-{sel_s_idx}-{len(story.slab_partition_walls) + 1}-{wrev}",
                                bay_key=bk,
                                name=pw_name.strip() or "Tường ngăn trên sàn",
                                length_m=float(pw_len),
                                height_m=float(pw_h),
                                thickness_mm=int(pw_th),
                                opening_ratio=float(pw_op),
                                brick_type=str(pw_mat),
                            )
                        )
                        _invalidate_load_caches()
                        st.session_state.p2_wall_rev = wrev + 1
                        st.rerun()
                with pb_del:
                    if story.slab_partition_walls and st.button("🗑️ Xóa tường ngăn gần nhất", use_container_width=True, key=f"p2_pw_del_{ver}_{sel_s_idx}"):
                        story.slab_partition_walls.pop()
                        _invalidate_load_caches()
                        st.session_state.p2_wall_rev = wrev + 1
                        st.rerun()

    with plot_col:
        render_zone_header("Mặt bằng tường xây tầng đang xét", "auto")
        bg_c1, bg_c2 = st.columns([1.4, 1.0])
        with bg_c1:
            bg_opts = ["⬜ Nền Trắng", "⬛ Nền Đen (CAD)"]
            bg_idx = 1 if st.session_state.get("plan_dark_bg", False) else 0
            chosen_bg = st.radio("🎨 Nền bản vẽ:", bg_opts, index=bg_idx, horizontal=True, key=f"p2_w_bg_{ver}")
            st.session_state.plan_dark_bg = chosen_bg.startswith("⬛")
        hl_w_now = st.session_state[hl_w_key]
        with bg_c2:
            st.write("")
            if hl_w_now and st.button(f"✖ Bỏ soi ({len(hl_w_now)})", use_container_width=True, key=f"p2_w_clr_hl_{ver}_{sel_s_idx}"):
                st.session_state[hl_w_key] = set()
                st.session_state.p2_wall_rev = wrev + 1
                st.rerun()

        fig_w = plot_story_framing_plan(
            info,
            story_index=sel_s_idx,
            show_walls=True,
            show_beam_labels=False,
            height=520,
            dark_bg=bool(st.session_state.plan_dark_bg),
            highlight_wall_ids=hl_w_now,
        )
        st.plotly_chart(fig_w, use_container_width=True, key=f"p2_wall_plan_{ver}_{sel_s_idx}", config=_PLOTLY_CFG)

        len_200 = sum(w.length_m for w in story.walls if w.thickness_mm == 200)
        len_100 = sum(w.length_m for w in story.walls if w.thickness_mm == 100)
        pw_tot = calc_slab_partition_wall_equiv_load(story.slab_partition_walls, max(info.get_story_area_m2(story), 1.0))
        st.info(
            f"🤖 **Dầm–Sàn {get_story_slab_level_name(info.stories, sel_s_idx)}:** Tường trên dầm 200mm: **{len_200:.1f} m** | 100mm: **{len_100:.1f} m**\n\n"
            f"Tường ngăn trên sàn: **{len(story.slab_partition_walls)} đoạn** (tổng **{pw_tot['total_gd_kN']:.1f} kN** tt)"
        )


def _render_load_transfer_fragment(info: ProjectInfo, ver: int, layers: List[SlabLayer]) -> None:
    """Hiển thị Tab Sơ đồ Truyền tải trọng 4 cấp."""
    report = _get_cached_load_transfer_report(info, layers)

    render_zone_header(
        "Điều khiển hiển thị Sơ đồ Truyền tải trọng toàn công trình",
        "input",
        "Chuyển đổi tức thì giữa TTGH1 (ULS) / TTGH2 (SLS) và nền bản vẽ",
    )
    def _render_uls_sls_guide_body() -> None:
        st.markdown(
            """
#### 📘 Ý nghĩa & Hướng dẫn lựa chọn Trạng thái tải trọng (TCVN 2737:2023 & TCVN 5574:2018)

| Tiêu chí | **Tính toán (TTGH1 — ULS)** | **Tiêu chuẩn (TTGH2 — SLS)** |
| :--- | :--- | :--- |
| **Tên đầy đủ** | Trạng thái giới hạn thứ nhất *(Ultimate Limit State)* | Trạng thái giới hạn thứ hai *(Serviceability Limit State)* |
| **Công thức tải trọng** | $q_{tt} = \gamma_n \cdot (\gamma_{f,g}\, g_k + \gamma_{f,q}\, q_k)$ *(đã nhân hệ số vượt tải $\gamma_f = 1.1\text{–}1.3$ & tầm quan trọng $\gamma_n$)* | $q_{tc} = g_k + q_k$ *(hệ số vượt tải $\gamma_f = 1.0$, phản ánh tải sử dụng thực tế)* |
| **Ý nghĩa kỹ thuật** | Kiểm tra **an toàn chịu lực cực hạn** — kết cấu không bị phá hoại, sập đổ, mất ổn định. | Kiểm tra **điều kiện sử dụng bình thường** — kết cấu không võng quá mức, không nứt rộng, không lún quá giới hạn. |
| **Khi nào nên chọn xem?** | • Kiểm tra tải truyền để **tính cốt thép** Sàn, Dầm, Cột, Cầu thang.<br>• Kiểm tra **bền đài móng, chọc thủng** và **sức chịu tải vật liệu cọc**. | • Kiểm tra tải xuống móng để **sơ bộ kích thước đáy móng** theo $R_{net}$ (TCVN 9362) & **số lượng cọc** theo $P_{tk}$ (TCVN 10304).<br>• Kiểm tra **võng, nứt** sàn/dầm và **chuyển vị gió** $H/500$. |

💡 **Gợi ý nhanh:** Hệ thống **luôn tính song song cả 2 trạng thái** và truyền đồng bộ sang Bước 3–4. Nút chọn ở đây giúp kỹ sư đối chiếu trực quan trị số trên sơ đồ theo đúng mục đích kiểm tra (chọn **ULS** để soát tải tính thép; chọn **SLS** để soát tải làm việc xuống nền đất/cọc).
"""
        )

    ctrl1, ctrl_hd, ctrl2 = st.columns([1.35, 0.55, 1.05], gap="small")
    with ctrl1:
        state_choice = st.radio(
            "✍️ Trạng thái tải trọng hiển thị:",
            ["design", "standard"],
            horizontal=True,
            format_func=lambda s: "Tính toán (TTGH1 - ULS)" if s == "design" else "Tiêu chuẩn (TTGH2 - SLS)",
            key=f"lt_state_{ver}",
        )
    with ctrl_hd:
        st.markdown("<div style='height:26px'></div>", unsafe_allow_html=True)
        _pop_uls = getattr(st, "popover", None)
        if _pop_uls is not None:
            with _pop_uls("📖 ULS / SLS", help="Thuyết minh ý nghĩa & hướng dẫn chọn TTGH1 (ULS) và TTGH2 (SLS)", use_container_width=True):
                _render_uls_sls_guide_body()
        elif st.button("📖 ULS / SLS", key=f"btn_uls_sls_hd_{ver}", use_container_width=True):
            st.session_state[f"show_uls_sls_hd_{ver}"] = not st.session_state.get(f"show_uls_sls_hd_{ver}", False)
    with ctrl2:
        bg_opts = ["⬜ Nền Trắng", "⬛ Nền Đen (CAD)"]
        bg_idx = 1 if st.session_state.get("plan_dark_bg", False) else 0
        chosen_bg = st.radio(
            "🎨 Nền sơ đồ & mặt bằng:",
            bg_opts,
            index=bg_idx,
            horizontal=True,
            key=f"lt_bg_{ver}",
        )
        dark_bg = chosen_bg.startswith("⬛")
        st.session_state.plan_dark_bg = dark_bg

    if getattr(st, "popover", None) is None and st.session_state.get(f"show_uls_sls_hd_{ver}", False):
        with st.container(border=True):
            _render_uls_sls_guide_body()

    if state_choice == "design":
        st.caption(
            "📌 **Đang xem TTGH1 — ULS (Tải Tính toán):** Đã nhân hệ số độ tin cậy vượt tải $\gamma_f$ và tầm quan trọng $\gamma_n$ "
            "→ dùng để soát tải thiết kế **độ bền & cốt thép** Sàn, Dầm, Cột, Đài móng *(nhấn **📖 ULS / SLS** để xem hướng dẫn chi tiết)*."
        )
    else:
        st.caption(
            "📌 **Đang xem TTGH2 — SLS (Tải Tiêu chuẩn):** Tải làm việc thực tế ($\gamma_f = 1.0$) "
            "→ dùng để soát tải kiểm tra **diện tích đáy móng, số lượng cọc, lún, võng & nứt** *(nhấn **📖 ULS / SLS** để xem hướng dẫn chi tiết)*."
        )

    is_des = state_choice == "design"
    tot_src = report.total_source_des_kN if is_des else report.total_source_std_kN
    tot_bc = report.total_at_beams_plus_col_des_kN if is_des else report.total_at_beams_plus_col_std_kN
    tot_t1 = report.total_at_t1_cols_des_kN if is_des else report.total_at_t1_cols_std_kN
    tot_fnd = report.total_at_foundations_des_kN if is_des else report.total_at_foundations_std_kN
    bal_err = report.balance_err_des_kN if is_des else report.balance_err_std_kN
    red_val = report.live_load_reduction_des_kN if is_des else report.live_load_reduction_std_kN

    render_zone_header(
        "Kiểm soát Bảo toàn Tải trọng qua 4 cấp (Nguồn tải → Sàn/Thang/Dầm → Cột T1 → Móng)",
        "auto",
        "Đảm bảo 100% tải trọng đầu vào được truyền trọn vẹn xuống nền móng (kể cả ψ_n nếu bật)",
    )
    k1, k2, k3, k4, k5 = st.columns(5)
    k1.metric("🤖 Cấp 0: Tổng nguồn tải", f"{tot_src:,.1f} kN", f"γn = {report.gamma_n}")
    k2.metric("🤖 Cấp 2: Dầm + BT Cột", f"{tot_bc:,.1f} kN", f"{len(report.beam_items)} đoạn dầm")
    k3.metric(
        "🤖 Cấp 3: Tổng Cột T1",
        f"{tot_t1:,.1f} kN",
        f"Đã giảm ψ_n: -{red_val:,.1f} kN" if report.live_load_reduction_applied else f"{len(info.grid.x_labels) * len(info.grid.y_labels)} chân cột",
    )
    k4.metric("🤖 Cấp 4: Tổng Nền móng", f"{tot_fnd:,.1f} kN", f"{len(report.foundation_items)} {info.soil.foundation_type}")
    k5.metric(
        "🤖 Sai số bảo toàn |Δ|",
        f"{bal_err:.3f} kN",
        "✅ Bảo toàn 100%" if report.balance_ok else "⚠️ Kiểm tra lại",
    )

    _sub_sum = compute_substructure_nodal_loads(info, finishing_layers=layers, gamma_n=report.gamma_n)
    _s1_tot = (_sub_sum["tot_slab1_dead_des"] + _sub_sum["tot_slab1_live_des"]) if is_des else (_sub_sum["tot_slab1_dead_std"] + _sub_sum["tot_slab1_live_std"])
    _w1_tot = _sub_sum["tot_t1_wall_des"] if is_des else _sub_sum["tot_t1_wall_std"]
    _nk_tot = _sub_sum["tot_neck_sw_des"] if is_des else _sub_sum["tot_neck_sw_std"]
    st.caption(
        f"🔩 **Đồng bộ Phần ngầm & Tầng 1 ({'TTGH1' if is_des else 'TTGH2'}):** "
        f"BT Cổ móng (H={_sub_sum['neck_h_m']:.2f}m) + {_sub_sum['n_tie_beams']} GM + {_sub_sum['n_plinth_beams']} ĐK = **{_nk_tot:.1f} kN** • "
        f"Tường T1 trên ĐK/GM = **{_w1_tot:.1f} kN** • "
        f"Sàn T1 ({'chịu lực trên ĐK' if _sub_sum['slab1_structural'] else 'tựa nền đất'}) = **{_s1_tot:.1f} kN**."
    )

    plan_col, src_col = st.columns([1.42, 1.0], gap="medium")
    with plan_col:
        render_zone_header("Sơ đồ Truyền tải 2D (Mặt bằng tầng & Mặt đứng khung — Chuẩn CAD)", "mixed")
        plan_mode = st.radio(
            "✍️ Chế độ hiển thị sơ đồ 2D:",
            ["slab_to_beam", "tributary_to_col", "elevation_flow"],
            horizontal=True,
            format_func=lambda m: (
                "Sàn → Dầm (45°)"
                if m == "slab_to_beam"
                else ("Diện truyền → Cột" if m == "tributary_to_col" else "📐 Mặt đứng truyền tải")
            ),
            key=f"lt_plan_mode_{ver}",
        )

        if plan_mode == "elevation_flow":
            ec1, ec2 = st.columns([1.05, 1.25], gap="small")
            with ec1:
                elev_dir = st.radio(
                    "✍️ Phương khung mặt đứng:",
                    ["X", "Y"],
                    horizontal=True,
                    format_func=lambda d: "Khung ngang X" if d == "X" else "Khung dọc Y",
                    key=f"lt_elev_dir_{ver}",
                )
            with ec2:
                if elev_dir == "X":
                    ax_opts = list(range(len(info.grid.y_labels)))
                    ax_fmt = lambda i: f"Trục {info.grid.y_labels[i]} (Y = {info.grid.y_coords_m[i]:.2f} m)"
                else:
                    ax_opts = list(range(len(info.grid.x_labels)))
                    ax_fmt = lambda i: f"Trục {info.grid.x_labels[i]} (X = {info.grid.x_coords_m[i]:.2f} m)"
                elev_ax_idx = int(
                    st.selectbox(
                        "✍️ Chọn trục khung xem truyền tải đứng:",
                        ax_opts,
                        format_func=ax_fmt,
                        key=f"lt_elev_ax_{elev_dir}_{ver}",
                    )
                )
            fig_elev = plot_load_transfer_elevation(
                info,
                report,
                direction=elev_dir,
                axis_index=elev_ax_idx,
                load_state=state_choice,
                dark_bg=dark_bg,
                height=620,
            )
            st.plotly_chart(
                fig_elev,
                use_container_width=True,
                key=f"lt_elev_chart_{ver}_{elev_dir}_{elev_ax_idx}",
                config=_PLOTLY_CFG,
            )
            st.caption(
                "📌 **Mặt đứng truyền tải:** Khối mũi tên xanh dương = tải phân bố tác dụng lên dầm (kN/m); "
                "mũi tên xanh lá đậm dần xuống chân = lực dọc cộng dồn trong cột (kN); "
                "mũi tên đỏ dưới đáy = phản lực nền móng / cọc. Rê chuột vào từng cấu kiện để xem phân tích chi tiết."
            )
        else:
            story_names = [s.name for s in info.stories]
            pc1, pc2 = st.columns([1.65, 0.95], gap="small")
            with pc1:
                sel_s_idx = st.selectbox(
                    "✍️ Chọn mặt bằng tầng:",
                    range(len(story_names)),
                    format_func=lambda i: f"Mặt bằng {get_story_slab_level_name(info.stories, i)} (Đỉnh {story_names[i]}, H={info.stories[i].height_m}m)",
                    key=f"lt_sel_story_{ver}",
                )
            with pc2:
                st.markdown("<div style='height:26px'></div>", unsafe_allow_html=True)
                show_load_vals = st.checkbox(
                    "✍️ Hiện trị số tải (kN/m)",
                    value=False,
                    disabled=(plan_mode != "slab_to_beam"),
                    key=f"lt_show_vals_{ver}",
                )
            fig_plan = plot_load_transfer_plan(
                info,
                report,
                story_index=sel_s_idx,
                view_mode=plan_mode,
                load_state=state_choice,
                dark_bg=dark_bg,
                height=620,
                show_load_values=show_load_vals,
            )
            st.plotly_chart(fig_plan, use_container_width=True, key=f"lt_plan_chart_{ver}_{sel_s_idx}_{plan_mode}", config=_PLOTLY_CFG)

    with src_col:
        render_zone_header("Cơ cấu các nguồn tải trọng toàn nhà", "auto")
        src_rows = []
        for s_name, v_std in report.source_totals_std_kN.items():
            v_des = report.source_totals_des_kN.get(s_name, 0.0)
            src_rows.append(
                {
                    "🤖 Nguồn tải trọng": s_name,
                    "🤖 Tiêu chuẩn (kN)": v_std,
                    "🤖 Tính toán (kN)": v_des,
                    "🤖 Tỷ trọng (%)": round(100.0 * v_des / max(report.total_source_des_kN, 1e-6), 1),
                }
            )
        src_rows.append(
            {
                "🤖 Nguồn tải trọng": "TỔNG CỘNG TOÀN NHÀ",
                "🤖 Tiêu chuẩn (kN)": report.total_source_std_kN,
                "🤖 Tính toán (kN)": report.total_source_des_kN,
                "🤖 Tỷ trọng (%)": 100.0,
            }
        )
        st.dataframe(pd.DataFrame(src_rows), use_container_width=True, hide_index=True)

        src_names_only = list(report.source_totals_des_kN.keys())
        src_vals_only = [
            (report.source_totals_des_kN[k] if is_des else report.source_totals_std_kN[k])
            for k in src_names_only
        ]
        palette = ["#3B82F6", "#6366F1", "#F59E0B", "#EF4444", "#EC4899", "#8B5CF6", "#10B981", "#14B8A6"]
        fig_src = go.Figure(
            go.Bar(
                y=src_names_only,
                x=src_vals_only,
                orientation="h",
                text=[f"{v:,.1f} kN" for v in src_vals_only],
                textposition="outside",
                marker_color=[palette[i % len(palette)] for i in range(len(src_names_only))],
            )
        )
        apply_high_contrast_theme(
            fig_src,
            f"Phân bổ nguồn tải ({'ULS' if is_des else 'SLS'}, kN)",
            height=300,
            dark_bg=dark_bg,
            uirevision=f"lt-src-{state_choice}-{int(dark_bg)}",
        )
        fig_src.update_layout(showlegend=False, margin=dict(l=12, r=42, t=44, b=24))
        st.plotly_chart(fig_src, use_container_width=True, key=f"lt_src_bar_{ver}", config=_PLOTLY_CFG)

    render_zone_header("Bảng kiểm soát số liệu truyền tải chi tiết theo 4 cấp cấu kiện", "auto")
    tbl_opts = [
        f"1️⃣ Ô sàn, Cầu thang & BC ({len(report.slab_items)})",
        f"2️⃣ Hệ Dầm ({len(report.beam_items)})",
        f"3️⃣ Cột theo tầng ({len(report.column_story_items)})",
        f"4️⃣ Nền móng ({len(report.foundation_items)})",
    ]
    active_tbl = render_lazy_tab_bar(tbl_opts, key=f"lt_tbl_nav_{ver}")

    if active_tbl == tbl_opts[0]:
        st_tags = ["Tất cả"] + list(dict.fromkeys(x.story_tag for x in report.slab_items))
        flt_st = st.selectbox("✍️ Lọc tầng (Sàn / Thang):", st_tags, key=f"lt_flt_slab_{ver}")
        rows = [
            {
                "🤖 Ký hiệu": s.panel_id,
                "🤖 Mặt bằng sàn": (get_story_slab_level_name(info.stories, s.story_index) if hasattr(s, "story_index") and 0 <= s.story_index < len(info.stories) else s.story_tag),
                "🤖 Loại": s.sub_type,
                "🤖 Preset": s.finishing_preset,
                "🤖 Diện tích (m²)": s.area_m2,
                "🤖 Dày (mm)": s.thickness_mm,
                "🤖 Kiểu truyền": s.work_mode,
                "🤖 gk / qk (kN/m²)": f"{s.gk_kN_m2:.2f} / {s.qk_kN_m2:.2f}",
                "🤖 gd / qd (kN/m²)": f"{s.gd_kN_m2:.2f} / {s.qd_kN_m2:.2f}",
                "🤖 Tổng tc (kN)": s.total_std_kN,
                "🤖 Tổng tt (kN)": s.total_des_kN,
            }
            for s in report.slab_items
            if flt_st == "Tất cả" or s.story_tag == flt_st
        ]
        st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)

    elif active_tbl == tbl_opts[1]:
        c_f1, c_f2 = st.columns(2)
        st_tags = ["Tất cả"] + list(dict.fromkeys(x.story_tag for x in report.beam_items))
        bt_tags = ["Tất cả"] + list(dict.fromkeys(x.beam_type for x in report.beam_items))
        with c_f1:
            flt_st = st.selectbox("✍️ Lọc tầng (Dầm):", st_tags, key=f"lt_flt_bm_st_{ver}")
        with c_f2:
            flt_bt = st.selectbox("✍️ Lọc loại dầm:", bt_tags, key=f"lt_flt_bm_tp_{ver}")
        rows = [
            {
                "🤖 Ký hiệu": b.full_id,
                "🤖 Loại": b.beam_type,
                "🤖 b×h": f"{b.b_mm}×{b.h_mm}",
                "🤖 L (m)": b.length_m,
                "🤖 A sàn (m²)": b.trib_slab_area_m2,
                "🤖 g_bt (kN/m)": b.g_self_des_kN_m if is_des else b.g_self_std_kN_m,
                "🤖 g_tường (kN/m)": b.g_wall_des_kN_m if is_des else b.g_wall_std_kN_m,
                "🤖 g_sàn (kN/m)": b.g_slab_des_kN_m if is_des else b.g_slab_std_kN_m,
                "🤖 g_đặc biệt": b.g_special_des_kN_m if is_des else b.g_special_std_kN_m,
                "🤖 q_sàn (kN/m)": b.q_slab_des_kN_m if is_des else b.q_slab_std_kN_m,
                "🤖 Tổng w (kN/m)": b.total_line_des_kN_m if is_des else b.total_line_std_kN_m,
                "🤖 Tổng tải (kN)": b.total_des_kN if is_des else b.total_std_kN,
            }
            for b in report.beam_items
            if (flt_st == "Tất cả" or b.story_tag == flt_st) and (flt_bt == "Tất cả" or b.beam_type == flt_bt)
        ]
        st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)

    elif active_tbl == tbl_opts[2]:
        c_f1, c_f2 = st.columns(2)
        st_tags = ["Tất cả"] + list(dict.fromkeys(x.story_tag for x in report.column_story_items))
        ax_tags = ["Tất cả"] + list(dict.fromkeys(x.axis_id for x in report.column_story_items))
        with c_f1:
            flt_st = st.selectbox("✍️ Lọc tầng (Cột):", st_tags, key=f"lt_flt_col_st_{ver}")
        with c_f2:
            flt_ax = st.selectbox("✍️ Lọc trục cột:", ax_tags, key=f"lt_flt_col_ax_{ver}")
        rows = [
            {
                "🤖 Ký hiệu": c.col_full_id,
                "🤖 Trục": c.axis_id,
                "🤖 Vị trí": c.position_type,
                "🤖 b×h": f"{c.b_mm}×{c.h_mm}",
                "🤖 Từ dầm TT (kN)": c.from_beams_dead_des_kN if is_des else c.from_beams_dead_std_kN,
                "🤖 Từ dầm HT (kN)": c.from_beams_live_des_kN if is_des else c.from_beams_live_std_kN,
                "🤖 BT cột (kN)": c.col_self_des_kN if is_des else c.col_self_std_kN,
                "🤖 ψ_n": c.psi_n,
                "🤖 Cộng dồn N_tc (kN)": c.cum_std_kN,
                "🤖 Cộng dồn N_tt (kN)": c.cum_des_kN,
            }
            for c in report.column_story_items
            if (flt_st == "Tất cả" or c.story_tag == flt_st) and (flt_ax == "Tất cả" or c.axis_id == flt_ax)
        ]
        st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)

    else:
        rows = [
            {
                "🤖 Ký hiệu móng": f.foundation_id,
                "🤖 Giải pháp": f.foundation_type,
                "🤖 Trục cột nhận tải": f.axes_included,
                "🤖 Tĩnh tải tc (kN)": f.N_dead_std_kN,
                "🤖 Hoạt tải tc (kN)": f.N_live_std_kN,
                "🤖 Tổng N_tc (kN)": f.N_std_total_kN,
                "🤖 Tổng N_tt (kN)": f.N_design_total_kN,
                "🤖 Tỷ trọng (%)": f"{f.share_pct:.1f}%",
            }
            for f in report.foundation_items
        ]
        st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)

    with st.expander("📝 Thuyết minh Chi tiết Quy trình Truyền Tải trọng & Giải thích ký hiệu", expanded=False):
        st.markdown("#### 📐 Sơ đồ minh họa nguyên lý & chuỗi truyền tải trọng 4 cấp (TCVN 5574:2018 & TCVN 2737:2023)")
        fig_th1, fig_th2 = plot_load_transfer_theory_diagrams(dark_bg=dark_bg)
        st.plotly_chart(fig_th1, use_container_width=True, key=f"lt_theory_fig1_{ver}_{int(dark_bg)}", config={"displayModeBar": False})
        st.plotly_chart(fig_th2, use_container_width=True, key=f"lt_theory_fig2_{ver}_{int(dark_bg)}", config={"displayModeBar": False})
        st.divider()
        st.markdown(build_load_transfer_memo(info, report))


def _render_wind_zone_guide(selected_zone: str) -> None:
    """Hiển thị thuyết minh & bảng tra cách chọn Vùng gió theo TCVN 2737:2023 & QCVN 02:2022/BXD."""
    st.markdown("#### 📖 Thuyết minh cách chọn Vùng gió (TCVN 2737:2023)")
    st.markdown(
        "1. **Căn cứ tiêu chuẩn:**\n"
        "   - **TCVN 2737:2023** (*Mục 10.2 & Bảng 7*): Quy định áp lực gió cơ sở $W_0$ (chu kỳ lặp 20 năm) và quy đổi sang áp lực gió 3 giây chu kỳ lặp 10 năm $W_{3s,10} = 0.852 \\cdot W_0$.\n"
        "   - **QCVN 02:2022/BXD** (*Mục 2.2 & Bảng 2.1*): Phân vùng áp lực gió chi tiết đến cấp quận/huyện/thị xã.\n"
        "   - **Lưu ý:** Tiêu chuẩn mới **chỉ còn 5 vùng gió chuẩn (I → V)**; độ che chắn xung quanh tách sang mục **Dạng địa hình (A, B, C)**."
    )
    zone_desc = {
        "I": "Khuất gió sâu nội địa, miền núi Tây Bắc (Điện Biên, Sơn La...), Tây Nguyên (Đà Lạt, Buôn Ma Thuột...), một phần nội địa Đông Nam Bộ.",
        "II": "Đa số đô thị & đồng bằng: TP. Hồ Chí Minh, Hà Nội, Bình Dương, Đồng Nai, Cần Thơ, ĐBSCL nội địa, Huế (nội địa)...",
        "III": "Ven biển chịu bão/gió mạnh: Đà Nẵng, Hải Phòng, Quảng Ninh (đất liền), Thanh Hóa, Nghệ An, Hà Tĩnh, Nha Trang, Quy Nhơn, Vũng Tàu...",
        "IV": "Dải ven biển trực diện tâm bão (Móng Cái, Cát Hải, ven biển Bắc Bộ & Bắc Trung Bộ) và đảo gần bờ.",
        "V": "Quần đảo xa bờ, hải đảo ngoài khơi chịu bão cấp rất mạnh (Hoàng Sa, Trường Sa, Bạch Long Vĩ, Cồn Cỏ...).",
    }
    rows = []
    for z_key, w0_dan in WIND_ZONES_W0_DAN_M2.items():
        rows.append(
            {
                "Vùng": f"👉 {z_key}" if z_key == selected_zone else z_key,
                "W₀ (daN/m²)": f"{w0_dan:.0f}",
                "W₃s,10 (kN/m²)": f"{0.852 * w0_dan / 100.0:.3f}",
                "Địa bàn điển hình (QCVN 02:2022/BXD)": zone_desc.get(z_key, "Tra Bảng 2.1 — QCVN 02:2022/BXD"),
            }
        )
    st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)
    st.info(
        f"Đang chọn **Vùng {selected_zone}** ($W_0 = {WIND_ZONES_W0_DAN_M2[selected_zone]:.0f}$ daN/m² "
        f"→ $W_{{3s,10}} = {0.852 * WIND_ZONES_W0_DAN_M2[selected_zone] / 100.0:.3f}$ kN/m²)."
    )


def _render_terrain_guide(selected_terrain: str) -> None:
    """Hiển thị thuyết minh & bảng tra cách chọn Dạng địa hình theo TCVN 2737:2023."""
    st.markdown("#### 📖 Thuyết minh cách chọn Dạng địa hình (TCVN 2737:2023)")
    st.markdown(
        "**TCVN 2737:2023 (Mục 10.2.5 & Bảng 8)** phân chia mặt đệm xung quanh công trình (bán kính $\\approx 20H$ hoặc $\\ge 300\\text{ m}$) "
        "thành 3 dạng địa hình (A > B > C về áp lực gió):"
    )
    terrain_meta = {
        "A": ("Trống trải, vật cản cao ≤ 1.5 m", "Bờ biển, bãi trống, mặt hồ lớn, đồng ruộng thoáng đãng."),
        "B": ("Tương đối trống trải, vật cản thưa ≤ 10 m", "Ngoại ô, khu đô thị mới còn nhiều lô đất trống."),
        "C": ("Che chắn mạnh, nhà/vật cản dày > 10 m", "Khu đô thị đông đúc, nhà phố san sát trong nội thành."),
    }
    rows = []
    for t_key, desc in TERRAIN_DESCRIPTIONS.items():
        feat, ex = terrain_meta.get(t_key, (desc, "Tra Mục 10.2.5 — TCVN 2737:2023"))
        rows.append(
            {
                "Dạng": f"👉 {t_key}" if t_key == selected_terrain else t_key,
                "Đặc trưng vật cản": feat,
                "Ví dụ áp dụng": ex,
            }
        )
    st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)
    st.info(f"Đang chọn **Dạng {selected_terrain}** — {TERRAIN_DESCRIPTIONS.get(selected_terrain, '')}.")


def _render_importance_guide(selected_imp: str) -> None:
    """Hiển thị thuyết minh & bảng tra Cấp hậu quả và Hệ số tầm quan trọng γn theo TCVN 2737:2023."""
    st.markdown("#### 📖 Thuyết minh Cấp hậu quả & Hệ số tầm quan trọng γₙ (TCVN 2737:2023)")
    st.markdown(
        "**TCVN 2737:2023 (Mục 4.3 & Phụ lục H):** Hệ số tầm quan trọng $\\gamma_n$ nhân vào tất cả các tổ hợp tải trọng "
        "ở **TTGH1 (ULS — tính bền/thép)**, không nhân khi kiểm tra võng/lún/chuyển vị ở **TTGH2 (SLS)**."
    )
    imp_notes = {
        "C1": "Công trình ít người, hậu quả thấp (nhà tạm, kho nhỏ, nhà cấp IV quy mô nhỏ).",
        "C2": "Nhà ở riêng lẻ / nhà phố < 7 tầng, công trình dân dụng phổ thông (mặc định chuẩn).",
        "C3": "Công trình tập trung đông người, nhà cao tầng, phòng khám/showroom lớn, công trình quan trọng.",
    }
    rows = []
    for k_imp, gn_val in IMPORTANCE_FACTORS.items():
        prefix = k_imp.split()[0].upper()
        rows.append(
            {
                "Cấp hậu quả": f"👉 {k_imp}" if k_imp == selected_imp else k_imp,
                "Hệ số γₙ": f"{gn_val:.2f}",
                "Phạm vi áp dụng": imp_notes.get(prefix, "Tra Phụ lục H — TCVN 2737:2023"),
            }
        )
    st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)
    st.info(f"Đang chọn **{selected_imp}** → hệ số tầm quan trọng **γₙ = {IMPORTANCE_FACTORS.get(selected_imp, 1.0):.2f}**.")


def _render_wind_fragment(info: ProjectInfo, ver: int, layers: List[SlabLayer]) -> None:
    """Fragment Tab 2.3: Điều kiện gió, Cấp hậu quả (γn) & Tính toán Tải trọng Gió từng tầng."""
    render_zone_header(
        "Điều kiện gió, Cấp công trình (γn) & Tham số gió tĩnh (TCVN 2737:2023)",
        "mixed",
        "Đồng bộ trực tiếp Vùng gió, Dạng địa hình, γn, Gf và tường chắn mái sang Truyền tải, FEM Bước 3 & Thuyết minh",
    )
    _eff_grade = resolve_effective_building_grade(info)
    _neck_h_wind = float(getattr(info.soil, "foundation_neck_height_m", 0.0) or 0.0)
    _rec_imp = next(
        (
            k for k in IMPORTANCE_FACTORS.keys()
            if ("C1" in k and "IV" in _eff_grade)
            or ("C2" in k and ("III" in _eff_grade or "II" in _eff_grade))
            or ("C3" in k and ("I" in _eff_grade and "II" not in _eff_grade and "III" not in _eff_grade and "IV" not in _eff_grade))
        ),
        info.importance_class,
    )
    _wc_info1, _wc_info2 = st.columns([3.0, 1.0])
    with _wc_info1:
        st.caption(
            f"📌 **Đồng bộ Bước 1 (TT 34/2026/TT-BXD):** Công trình **{_eff_grade}** • "
            f"Mốc tính cao độ đón gió $z_e$ đo từ cốt **±0.000 m** lên đỉnh mái **+{info.total_height_m:.2f} m** "
            f"*(không cộng chiều dài cổ cột âm H_cổ = {_neck_h_wind:.2f} m dưới đất)*."
        )
    with _wc_info2:
        if _rec_imp != info.importance_class:
            if st.button("🔄 Đồng bộ γn theo Cấp CT", use_container_width=True, key=f"p2_sync_gn_{ver}"):
                info.importance_class = _rec_imp
                _invalidate_load_caches()
                st.rerun()

    top_l, top_r = st.columns([1.25, 1.0])
    with top_l:
        wind_zones = list(WIND_ZONES_W0_DAN_M2.keys())
        wz_c, wz_h = st.columns([4.3, 1.0])
        with wz_c:
            new_wz = st.selectbox(
                "✍️ Vùng gió (TCVN 2737:2023)",
                wind_zones,
                index=wind_zones.index(info.wind_zone) if info.wind_zone in wind_zones else 1,
                key=f"p2_wind_zone_{ver}",
            )
            if new_wz != info.wind_zone:
                info.wind_zone = new_wz
                _invalidate_load_caches()
        with wz_h:
            st.markdown("<div style='height: 28px;'></div>", unsafe_allow_html=True)
            _pop = getattr(st, "popover", None)
            if _pop is not None:
                with _pop("📖 HD", help="Thuyết minh cách chọn Vùng gió (TCVN 2737:2023 & QCVN 02:2022/BXD)", use_container_width=True):
                    _render_wind_zone_guide(info.wind_zone)
            elif st.button("📖 HD", key=f"p2_btn_wz_{ver}", use_container_width=True):
                st.session_state[f"p2_sh_wz_{ver}"] = not st.session_state.get(f"p2_sh_wz_{ver}", False)
        if getattr(st, "popover", None) is None and st.session_state.get(f"p2_sh_wz_{ver}", False):
            with st.container(border=True):
                _render_wind_zone_guide(info.wind_zone)

        terrains = list(TERRAIN_DESCRIPTIONS.keys())
        tr_c, tr_h = st.columns([4.3, 1.0])
        with tr_c:
            new_tr = st.selectbox(
                "✍️ Dạng địa hình",
                terrains,
                index=terrains.index(info.terrain_category) if info.terrain_category in terrains else 2,
                format_func=lambda k: f"Dạng {k} — {TERRAIN_DESCRIPTIONS[k]}",
                key=f"p2_terrain_{ver}",
            )
            if new_tr != info.terrain_category:
                info.terrain_category = new_tr
                _invalidate_load_caches()
        with tr_h:
            st.markdown("<div style='height: 28px;'></div>", unsafe_allow_html=True)
            _pop = getattr(st, "popover", None)
            if _pop is not None:
                with _pop("📖 HD", help="Thuyết minh cách chọn Dạng địa hình (TCVN 2737:2023)", use_container_width=True):
                    _render_terrain_guide(info.terrain_category)
            elif st.button("📖 HD", key=f"p2_btn_tr_{ver}", use_container_width=True):
                st.session_state[f"p2_sh_tr_{ver}"] = not st.session_state.get(f"p2_sh_tr_{ver}", False)
        if getattr(st, "popover", None) is None and st.session_state.get(f"p2_sh_tr_{ver}", False):
            with st.container(border=True):
                _render_terrain_guide(info.terrain_category)

        imp_keys = list(IMPORTANCE_FACTORS.keys())
        imp_idx = imp_keys.index(info.importance_class) if info.importance_class in imp_keys else 1
        imp_c, imp_h = st.columns([4.3, 1.0])
        with imp_c:
            new_imp = st.selectbox(
                "✍️ Cấp hậu quả / Hệ số tầm quan trọng (γn)",
                imp_keys,
                index=imp_idx,
                key=f"p2_imp_class_{ver}",
            )
            if new_imp != info.importance_class:
                info.importance_class = new_imp
                _invalidate_load_caches()
        with imp_h:
            st.markdown("<div style='height: 28px;'></div>", unsafe_allow_html=True)
            _pop = getattr(st, "popover", None)
            if _pop is not None:
                with _pop("📖 HD", help="Thuyết minh Cấp hậu quả & Hệ số γn (TCVN 2737:2023)", use_container_width=True):
                    _render_importance_guide(info.importance_class)
            elif st.button("📖 HD", key=f"p2_btn_imp_{ver}", use_container_width=True):
                st.session_state[f"p2_sh_imp_{ver}"] = not st.session_state.get(f"p2_sh_imp_{ver}", False)
        if getattr(st, "popover", None) is None and st.session_state.get(f"p2_sh_imp_{ver}", False):
            with st.container(border=True):
                _render_importance_guide(info.importance_class)

    with top_r:
        w0_dan = WIND_ZONES_W0_DAN_M2[info.wind_zone]
        w_3s_10 = round(0.852 * (w0_dan / 100.0), 3)
        gn_val = IMPORTANCE_FACTORS.get(info.importance_class, 1.0)
        st.markdown("**🤖 Tham số gió hệ thống tự tra (TCVN 2737:2023)**")
        g_c1, g_c2, g_c3 = st.columns(3)
        g_c1.metric("🤖 W₀ (daN/m²)", f"{w0_dan:.0f}", f"{w0_dan / 100:.2f} kN/m²")
        g_c2.metric("🤖 W₃s,10 (kN/m²)", f"{w_3s_10:.3f}", "= 0.852·W₀")
        g_c3.metric("🤖 Hệ số γn", f"{gn_val:.2f}", "Tầm quan trọng")

        wc_a, wc_b = st.columns(2)
        with wc_a:
            new_gf = st.number_input(
                "✍️ Hệ số giật Gf (nhà cứng = 0.85)",
                0.80,
                1.20,
                float(info.wind_gf),
                0.01,
                key=f"p2_wind_gf_{ver}",
            )
            if new_gf != info.wind_gf:
                info.wind_gf = float(new_gf)
                _invalidate_load_caches()
        with wc_b:
            new_parapet = st.number_input(
                "✍️ Chiều cao tường chắn mái (m)",
                0.0,
                2.0,
                float(info.parapet_height_m),
                0.1,
                key=f"p2_wind_parapet_{ver}",
            )
            if new_parapet != info.parapet_height_m:
                info.parapet_height_m = float(new_parapet)
                _invalidate_load_caches()

        st.caption("⚡ **Chọn nhanh bối cảnh đô thị (1-click đồng bộ Tải Gió phương X & chiều cao nhà bên):**")
        wp1, wp2, wp3 = st.columns(3)
        with wp1:
            if st.button("🏘️ Nhà phố liền kề 2 bên", use_container_width=True, key=f"p2_wind_pre_t2_{ver}"):
                apply_urban_wind_preset(info, "terraced_2")
                _invalidate_load_caches()
                st.rerun()
        with wp2:
            if st.button("🏙️ Nhà góc (1 mặt thoáng)", use_container_width=True, key=f"p2_wind_pre_c1_{ver}"):
                apply_urban_wind_preset(info, "corner_1")
                _invalidate_load_caches()
                st.rerun()
        with wp3:
            if st.button("🏡 Nhà độc lập (100% gió)", use_container_width=True, key=f"p2_wind_pre_ind_{ver}"):
                apply_urban_wind_preset(info, "independent")
                _invalidate_load_caches()
                st.rerun()

        ws_a, ws_b = st.columns([1.4, 1.0])
        cur_exp = getattr(info, "wind_side_exposure", WIND_SIDE_EXPOSURE_OPTIONS[0])
        if cur_exp not in WIND_SIDE_EXPOSURE_OPTIONS:
            cur_exp = WIND_SIDE_EXPOSURE_OPTIONS[0]
        with ws_a:
            new_exp = st.selectbox(
                "✍️ Che chắn gió hông nhà phố (Phương X)",
                WIND_SIDE_EXPOSURE_OPTIONS,
                index=WIND_SIDE_EXPOSURE_OPTIONS.index(cur_exp),
                key=f"p2_wind_side_exp_{ver}",
                help="Áp dụng cho gió thổi vào mặt hông (Phương X); gió mặt tiền/hậu (Phương Y) luôn giữ 100%.",
            )
            if new_exp != cur_exp:
                info.wind_side_exposure = new_exp
                if new_exp != WIND_SIDE_EXPOSURE_OPTIONS[0] and float(getattr(info, "wind_neighbor_height_m", 0.0) or 0.0) <= 0.0:
                    info.wind_neighbor_height_m = round(max(3.5, info.total_height_m - 3.0), 1)
                _invalidate_load_caches()
                st.rerun()
        with ws_b:
            is_indep = info.wind_side_exposure == WIND_SIDE_EXPOSURE_OPTIONS[0]
            new_nb_h = st.number_input(
                "✍️ Cao nhà kế bên (m)",
                0.0,
                40.0,
                float(getattr(info, "wind_neighbor_height_m", 0.0) or 0.0),
                0.5,
                disabled=is_indep,
                key=f"p2_wind_nb_h_{ver}",
            )
            if not is_indep and abs(new_nb_h - float(getattr(info, "wind_neighbor_height_m", 0.0) or 0.0)) > 1e-4:
                info.wind_neighbor_height_m = float(new_nb_h)
                _invalidate_load_caches()

        if info.wind_side_exposure != WIND_SIDE_EXPOSURE_OPTIONS[0] and float(getattr(info, "wind_neighbor_height_m", 0.0) or 0.0) > 0.0:
            st.warning(
                f"⚠️ **Lưu ý thẩm tra ({info.wind_side_exposure}, nhà bên cao {info.wind_neighbor_height_m:.1f} m):** "
                "Phần chiều cao vượt trên nhà kế bên vẫn chịu 100% gió. Nếu hồ sơ thẩm tra yêu cầu dự phòng rủi ro nhà kế bên tháo dỡ/cải tạo, nên chọn lại **Độc lập**."
            )

        wind_dir = st.radio(
            "✍️ Hướng gió tính toán hiển thị:",
            ["Y", "X"],
            horizontal=True,
            format_func=lambda d: "Phương Y (Thổi vào mặt tiền)" if d == "Y" else "Phương X (Thổi vào hông nhà)",
            key=f"p2_wind_dir_{ver}",
        )

    wind_rows = calc_wind_loads_by_story(
        info,
        direction=wind_dir,
        gust_factor_Gf=info.wind_gf,
        parapet_height_m=info.parapet_height_m,
    )

    if wind_rows:
        render_zone_header("Bảng phân bố tải trọng gió từng tầng", "auto")
        df_wind = pd.DataFrame(
            [
                {
                    "🤖 Mặt bằng đón gió": f"{get_story_slab_level_name(info.stories, w_i)} (Đỉnh {r.story_name})" if w_i < len(info.stories) else r.story_name,
                    "🤖 Cao độ z (m)": r.elevation_m,
                    "🤖 Độ cao t.đương ze (m)": r.ze_m,
                    "🤖 k(ze) / k(h)": f"{r.k_ze:.4f} / {getattr(r, 'k_h', r.k_ze):.4f}",
                    "🤖 c đẩy / c hút": f"+{r.c_windward} / {r.c_leeward}",
                    "🤖 Wd tổng (kN/m²)": r.wd_total_kN_m2,
                    "🤖 H truyền tải (m)": r.tributary_height_m,
                    "🤖 Lực gió tc Fk (kN)": r.force_k_kN,
                    "🤖 Lực gió tt Fd (kN)": r.force_d_kN,
                    **(
                        {"🤖 Che chắn hông (X)": getattr(r, "shielded_note", "") or "Độc lập (100%)"}
                        if wind_dir == "X"
                        else {}
                    ),
                }
                for w_i, r in enumerate(wind_rows)
            ]
        )
        st.dataframe(df_wind, use_container_width=True, hide_index=True)

        dark_bg = bool(st.session_state.get("plan_dark_bg", False))
        fig = go.Figure(
            go.Bar(
                x=[r.force_d_kN for r in wind_rows],
                y=[f"{get_story_slab_level_name(info.stories, w_i) if w_i < len(info.stories) else r.story_name} (+{r.elevation_m}m)" for w_i, r in enumerate(wind_rows)],
                orientation="h",
                text=[f"{r.force_d_kN:.1f} kN" for r in wind_rows],
                textposition="outside",
                marker_color="#38BDF8" if dark_bg else "#1D4ED8",
            )
        )
        apply_high_contrast_theme(
            fig,
            f"Phân bố lực gió tính toán theo tầng — Phương {wind_dir} (Tổng cắt đáy V = {sum(r.force_d_kN for r in wind_rows):.1f} kN)",
            height=360,
            dark_bg=dark_bg,
            uirevision=f"wind-{wind_dir}-{int(dark_bg)}",
        )
        fig.update_xaxes(title="Lực gió tính toán Fd (kN)")
        st.plotly_chart(fig, use_container_width=True, key=f"wind_bar_{ver}", config=_PLOTLY_CFG)

    with st.expander("📝 Thuyết minh tính toán Tải trọng sàn & Gió (TCVN 2737:2023)", expanded=False):
        st.markdown(build_load_calc_memo(info, layers, wind_rows, wind_dir))


def render() -> None:
    info: ProjectInfo = st.session_state.project_info
    ver: int = st.session_state.get("project_version", 0)
    layers = _ensure_slab_layers()
    info.ensure_story_layouts()

    # Đảm bảo dự án cũ mở lên cũng không còn dính tải lan can ẩn
    if float(getattr(info, "balcony_railing_kN_m", 0.0) or 0.0) != 0.0:
        info.balcony_railing_kN_m = 0.0
        _invalidate_load_caches()

    st.header("2. Tải trọng & Sơ đồ Truyền tải (TCVN 2737:2023)")
    render_input_auto_legend()

    from core.workflow_state import (
        STEP2_SUBTABS,
        commit_node,
        commit_p2_subtab,
        evaluate_node_status,
        get_workflow_state,
        is_node_confirmed,
        is_p2_subtab_unlocked,
    )
    from ui.components.sidebar import request_scroll_to_top
    from ui.workflow_ui import apply_workflow_navigation, jump_to_workflow_node

    inject_workflow_css()

    def _build_p2_sub_payloads(full_p2: Dict[str, Any]) -> Dict[str, Any]:
        return {
            "slab": {
                "finishing_layers": full_p2["finishing_layers"],
                "finishing_presets": full_p2["finishing_presets"],
                "use_live_load_reduction": full_p2["use_live_load_reduction"],
                "special_loads": full_p2["special_loads"],
                "stories_bay_loads": [
                    {"name": s["name"], "usage": s["usage"], "bay_loads": s["bay_loads"]}
                    for s in full_p2["stories_loads"]
                ],
                "ground_floor_slab": full_p2["ground_floor_slab"],
                "stairwell": full_p2["stairwell"],
            },
            "wall": {
                "stories_walls": [
                    {
                        "name": s["name"],
                        "height_m": s["height_m"],
                        "walls": s["walls"],
                        "slab_partition_walls": s["slab_partition_walls"],
                    }
                    for s in full_p2["stories_loads"]
                ],
                "ground_walls": full_p2["ground_walls"],
            },
            "wind": {
                "wind_zone": full_p2["wind_zone"],
                "terrain_category": full_p2["terrain_category"],
                "importance_class": full_p2["importance_class"],
                "building_grade": full_p2["building_grade"],
                "wind_gust_factor": full_p2["wind_gust_factor"],
                "wind_parapet_height_m": full_p2["wind_parapet_height_m"],
                "wind_side_exposure": full_p2["wind_side_exposure"],
            },
            "transfer": full_p2,
        }

    # Đánh giá sơ bộ trạng thái hiện tại trước khi vẽ thanh sub-tab
    _wf_p2 = get_workflow_state()
    _wf_p2.setdefault("active_p2_subtab", "slab")
    _pre_full_payload = build_step2_payload(info, layers)
    _pre_sub_payloads = _build_p2_sub_payloads(_pre_full_payload)
    for _chk_sid in ("slab", "wall", "wind"):
        evaluate_node_status(f"step2_{_chk_sid}", _pre_sub_payloads[_chk_sid])
    evaluate_node_status("step2", _pre_full_payload)

    if not is_p2_subtab_unlocked(str(_wf_p2.get("active_p2_subtab", "slab"))):
        _wf_p2["active_p2_subtab"] = "slab"

    _p2_sub_icons = {
        "slab": "📐 Tải Sàn, Preset & Tải đặc biệt",
        "wall": "🧱 Tải Tường (Dầm & Sàn)",
        "wind": "💨 Tải Gió (TCVN 2737:2023)",
        "transfer": "🔀 Sơ đồ Truyền tải (Sàn → Móng)",
    }

    def _cb_set_p2_subtab(_target_sid: str) -> None:
        _w = get_workflow_state()
        if is_p2_subtab_unlocked(_target_sid):
            _w["active_p2_subtab"] = _target_sid
            request_scroll_to_top()

    _p2_cols = st.columns(len(STEP2_SUBTABS), gap="small")
    for _si, (_scol, (_sid, _)) in enumerate(zip(_p2_cols, STEP2_SUBTABS), start=1):
        _s_unl = is_p2_subtab_unlocked(_sid)
        _s_nid = "step2" if _sid == "transfer" else f"step2_{_sid}"
        _s_done = is_node_confirmed(_s_nid)
        _s_act = _wf_p2["active_p2_subtab"] == _sid
        with _scol:
            if _s_act:
                _s_cls, _s_pref = "ng-tab-active", f"{_si}. "
            elif _s_done:
                _s_cls, _s_pref = "ng-tab-done", "✓ "
            elif not _s_unl:
                _s_cls, _s_pref = "ng-tab-locked", "🔒 "
            else:
                _s_cls, _s_pref = "ng-tab-done", f"{_si}. "
            st.markdown(f'<span class="{_s_cls}" style="display:none"></span>', unsafe_allow_html=True)
            st.button(
                f"{_s_pref}{_p2_sub_icons[_sid]}",
                key=f"p2_seq_sub_{_sid}_{ver}",
                disabled=not _s_unl,
                use_container_width=True,
                help=(
                    f"Mở mục {_p2_sub_icons[_sid]}"
                    if _s_unl
                    else "Bị khóa — Hãy nhấn nút Xác nhận ở mục trước đó trước khi đi tiếp."
                ),
                on_click=_cb_set_p2_subtab,
                args=(_sid,),
            )

    active_p2_sub = str(_wf_p2["active_p2_subtab"])

    if active_p2_sub == "slab":
        _render_slab_loads_fragment(info, ver, layers)
    elif active_p2_sub == "wall":
        _render_walls_fragment(info, ver)
    elif active_p2_sub == "wind":
        _render_wind_fragment(info, ver, layers)
    else:
        _render_load_transfer_fragment(info, ver, layers)

    # Tính lại payload sau khi render widget của tab đang mở để dirty-check chính xác tức thì
    _p2_payload = build_step2_payload(info, layers)
    _p2_sub_payloads = _build_p2_sub_payloads(_p2_payload)

    def _switch_p2_subtab(target_sid: str) -> None:
        _wf_p2["active_p2_subtab"] = target_sid
        request_scroll_to_top()
        try:
            st.rerun(scope="app")
        except TypeError:
            st.rerun()

    st.markdown("---")
    if active_p2_sub != "transfer":
        _p2_sub_meta = {
            "slab": (
                "Xác nhận Tải Sàn & Đặc biệt",
                "Tiếp tục: 2. Tải Tường",
                "◀ Quay lại: 1. Thông Số",
                None,
                "wall",
                "⚠️ <b>Thông số Tải Sàn / Preset / Tải đặc biệt vừa thay đổi!</b> Vui lòng nhấn lại nút <b>«Xác nhận Tải Sàn & Đặc biệt»</b> trước khi chuyển tiếp.",
            ),
            "wall": (
                "Xác nhận Tải Tường",
                "Tiếp tục: 3. Tải Gió",
                "◀ Quay lại: 1. Tải Sàn",
                "slab",
                "wind",
                "⚠️ <b>Thông số Tải Tường vừa thay đổi!</b> Vui lòng nhấn lại nút <b>«Xác nhận Tải Tường»</b> trước khi chuyển tiếp.",
            ),
            "wind": (
                "Xác nhận Tải Gió",
                "Tiếp tục: 4. Sơ đồ Truyền tải",
                "◀ Quay lại: 2. Tải Tường",
                "wall",
                "transfer",
                "⚠️ <b>Thông số Tải Gió (TCVN 2737:2023) vừa thay đổi!</b> Vui lòng nhấn lại nút <b>«Xác nhận Tải Gió»</b> trước khi chuyển tiếp.",
            ),
        }
        _conf_lbl, _next_lbl, _prev_lbl, _prev_sid, _next_sid, _dirty_msg = _p2_sub_meta[active_p2_sub]
        _cur_nid = f"step2_{active_p2_sub}"
        _cur_sub_status = evaluate_node_status(_cur_nid, _p2_sub_payloads[active_p2_sub])
        _is_sub_conf = _cur_sub_status == "confirmed"

        if _cur_sub_status == "dirty":
            st.markdown(f'<div class="ng-dirty-banner">{_dirty_msg}</div>', unsafe_allow_html=True)

        _c2_prev, _c2_conf, _c2_next = st.columns([1.0, 1.35, 1.0], gap="small")
        with _c2_prev:
            if _prev_sid is None:
                st.button(
                    _prev_lbl,
                    key=f"p2_nav_prev_{active_p2_sub}_{ver}",
                    use_container_width=True,
                    on_click=apply_workflow_navigation,
                    args=("step1_overview_3d",),
                )
            else:
                st.button(
                    _prev_lbl,
                    key=f"p2_nav_prev_{active_p2_sub}_{ver}",
                    use_container_width=True,
                    on_click=_cb_set_p2_subtab,
                    args=(_prev_sid,),
                )
        with _c2_conf:
            st.markdown(
                f'<span class="{"ng-btn-green" if _is_sub_conf else "ng-btn-red"}" style="display:none"></span>',
                unsafe_allow_html=True,
            )
            if st.button(
                f"✓ {_conf_lbl}" if _is_sub_conf else f"● {_conf_lbl}",
                key=f"p2_conf_btn_{active_p2_sub}_{ver}",
                use_container_width=True,
            ):
                _inv = commit_p2_subtab(active_p2_sub, _p2_sub_payloads[active_p2_sub])
                if _inv:
                    _invalidate_load_caches()
                try:
                    st.rerun(scope="app")
                except TypeError:
                    st.rerun()
        with _c2_next:
            st.markdown(
                f'<span class="{"ng-btn-green" if _is_sub_conf else "ng-btn-red-locked"}" style="display:none"></span>',
                unsafe_allow_html=True,
            )
            st.button(
                f"{_next_lbl} ▶" if _is_sub_conf else f"🔒 {_next_lbl}",
                key=f"p2_nav_next_{active_p2_sub}_{ver}",
                disabled=not _is_sub_conf,
                use_container_width=True,
                on_click=_cb_set_p2_subtab,
                args=(_next_sid,),
            )
    else:
        # Tab cuối (4. Sơ đồ Truyền tải): Nút Xác nhận Tải trọng & Mở khóa Bước 3 (3. Nội lực)
        _st2_status = evaluate_node_status("step2", _p2_payload)
        _st2_conf = _st2_status == "confirmed"
        if _st2_status == "dirty":
            st.markdown(
                '<div class="ng-dirty-banner">'
                "⚠️ <b>Tải trọng (Sàn, Tường, Gió hoặc Phần ngầm) vừa thay đổi!</b> "
                "Vui lòng nhấn lại nút <b>«Xác nhận Tải trọng & Đồng bộ sang Nội lực»</b> "
                "để đồng bộ dữ liệu trước khi sang Bước 3."
                "</div>",
                unsafe_allow_html=True,
            )

        _c2f_prev, _c2f_conf, _c2f_next = st.columns([1.0, 1.35, 1.0], gap="small")
        with _c2f_prev:
            st.button(
                "◀ Quay lại: 3. Tải Gió",
                key=f"p2_nav_prev_transfer_{ver}",
                use_container_width=True,
                on_click=_cb_set_p2_subtab,
                args=("wind",),
            )
        with _c2f_conf:
            st.markdown(
                f'<span class="{"ng-btn-green" if _st2_conf else "ng-btn-red"}" style="display:none"></span>',
                unsafe_allow_html=True,
            )
            _lbl2 = "Xác nhận Tải trọng & Đồng bộ sang Nội lực"
            if st.button(
                f"✓ {_lbl2}" if _st2_conf else f"● {_lbl2}",
                key=f"confirm_btn_step2_{ver}",
                use_container_width=True,
            ):
                def _on_step2_confirmed() -> None:
                    _get_cached_load_transfer_report(info, layers)

                _inv2 = commit_node(
                    node_id="step2",
                    current_payload=_p2_payload,
                    on_sync=_on_step2_confirmed,
                    invalidate_downstream=True,
                )
                if _inv2:
                    _invalidate_load_caches()
                try:
                    st.rerun(scope="app")
                except TypeError:
                    st.rerun()
        with _c2f_next:
            st.markdown(
                f'<span class="{"ng-btn-green" if _st2_conf else "ng-btn-red-locked"}" style="display:none"></span>',
                unsafe_allow_html=True,
            )
            st.button(
                "Tiếp tục: 3. Nội lực ▶" if _st2_conf else "🔒 Tiếp tục: 3. Nội lực",
                key=f"nav_next_step2_{ver}",
                disabled=not _st2_conf,
                use_container_width=True,
                on_click=apply_workflow_navigation,
                args=("step3",),
            )
