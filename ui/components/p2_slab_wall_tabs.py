"""Giao diện Bước 2 — Tab 1 (Tải trọng Sàn, Preset, Tải đặc biệt) & Tab 2 (Tường xây trên dầm)."""


import copy
from dataclasses import asdict
from typing import Dict, List

import pandas as pd
import streamlit as st

from config.load_standards import LIVE_LOAD_PRESETS
from core.loads.dead_live_load import (
    WALL_MATERIAL_LABELS,
    SlabLayer,
    calc_slab_loads,
    calc_slab_partition_wall_equiv_load,
    calc_wall_line_load,
    get_default_finishing_layers,
    resolve_finishing_layers_for_preset,
)
from models.project_model import (
    get_story_slab_level_name,
    ProjectInfo,
    SlabLoadConfig,
    SpecialLoadItem,
    get_wall_height_on_story_beam_m,
)
from ui.components.p2_ground_loads import render_ground_slab_loads_editor, render_ground_walls_editor
from ui.ui_helpers import render_lazy_tab_bar, render_zone_header
from utils.plotting import plot_story_framing_plan

from ui.components.p2_load_helpers import (
    _PLOTLY_CFG,
    _available_preset_names,
    _invalidate_load_caches,
    _layer_signature,
)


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

        from ui.components.p2_load_guides_and_wind_viz import render_slab_load_guide_and_live_table

        render_slab_load_guide_and_live_table(info, layers)

        # KHỐI 1: CẤU TẠO LỚP HOÀN THIỆN & THƯ VIỆN PRESET (HỢP NHẤT TRONG 1 BẢNG CHỈNH DUY NHẤT)
        with st.expander("🧱 1. Cấu tạo lớp hoàn thiện & Thư viện Preset (Mặc định + WC, Ban công, Mái...)", expanded=True):
            cfg_l, cfg_r = st.columns([1.05, 1.55])
            with cfg_l:
                sel_preset = st.selectbox(
                    "✍️ Chọn cấu hình hoàn thiện để xem / chỉnh sửa:",
                    preset_opts,
                    format_func=lambda p: "⭐ Mặc định (Toàn nhà)" if p == "Mặc định" else f"📌 {p}",
                    key=f"p2_unified_preset_sel_{ver}", help="Chọn tên Preset hoàn thiện sàn để xem hoặc tinh chỉnh chiều dày, trọng lượng riêng từng lớp vữa/gạch/trần."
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
                st.dataframe(pd.DataFrame(preset_summary_rows), width="stretch", hide_index=True, height=225)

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
                        f"<div style='text-align:right;font-weight:600;padding-top:2px;font-variant-numeric:tabular-nums;'>"
                        f"Tổng: {sum(x.gk_kN_m2 for x in cur_layers):.2f} tc / "
                        f"<span style='color:var(--nhapho-info-text, #0369a1);font-weight:700;'>{sum(x.gd_kN_m2 for x in cur_layers):.2f} kN/m² tt</span></div>",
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
                    width="stretch",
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
                        if st.button("🔄 Khôi phục mặc định chuẩn", width="stretch", key=f"p2_rst_def_ly_{ver}", help='Thực hiện thao tác: Khôi phục mặc định chuẩn (kiểm tra lại thông số sau khi thay đổi).'):
                            st.session_state.slab_layers = get_default_finishing_layers()
                            _invalidate_load_caches()
                            st.session_state["p2_preset_rev"] = p_rev + 1
                            st.rerun()
                else:
                    pb1, pb2 = st.columns(2)
                    with pb1:
                        if st.button("💾 Lưu Preset & Đồng bộ", type="primary", width="stretch", key=f"p2_save_preset_{ver}_{sel_preset}", help='Thực hiện thao tác: Lưu Preset & Đồng bộ (kiểm tra lại thông số sau khi thay đổi).'):
                            if parsed_layers:
                                info.finishing_presets[sel_preset] = [asdict(x) for x in parsed_layers]
                                _invalidate_load_caches()
                                st.session_state["p2_preset_rev"] = p_rev + 1
                                st.session_state["p2_bl_rev"] = bl_rev + 1
                                st.rerun()
                    with pb2:
                        if sel_preset in (info.finishing_presets or {}) and st.button(
                            "🔄 Khôi phục Preset chuẩn", width="stretch", key=f"p2_rst_preset_{ver}_{sel_preset}", help='Thực hiện thao tác: Khôi phục Preset chuẩn (kiểm tra lại thông số sau khi thay đổi).'
                        ):
                            info.finishing_presets.pop(sel_preset, None)
                            _invalidate_load_caches()
                            st.session_state["p2_preset_rev"] = p_rev + 1
                            st.session_state["p2_bl_rev"] = bl_rev + 1
                            st.rerun()

            st.divider()
            from ui.components.p2_pro_widgets import render_custom_preset_creator

            render_custom_preset_creator(info, ver, sel_preset, cur_layers, on_change=_invalidate_load_caches)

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
                key=f"p2_bl_st_{ver}", help="Chọn mặt bằng sàn tầng cần gán Preset hoàn thiện, công năng hoạt tải và tường ngăn quy đổi."
            )

        if sel_s_idx == -1:
            render_ground_slab_loads_editor(info, ver, layers, preset_opts, on_change=_invalidate_load_caches)
            return

        story = info.stories[sel_s_idx]
        if info.is_stairwell_on_story(sel_s_idx):
            from core.design.stair_design import STAIR_TYPE_OPTIONS, calc_stairwell_plan_loads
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
                    key=f"p2_bl_bulk_p_{ver}_{sel_s_idx}", help="Áp dụng nhanh bộ lớp hoàn thiện sàn tiêu chuẩn (Phòng ở, WC chống thấm, Ban công, Mái lát gạch...) cho toàn bộ ô sàn tầng đang chọn."
                )
            with bulk_btn_col:
                st.write("")
                if st.button("⚡ Áp cả tầng", width="stretch", key=f"p2_bl_bulk_btn_{ver}_{sel_s_idx}", help='Thực hiện thao tác: Áp cả tầng.'):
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
                        key=f"p2_bl_cp_src_{ver}_{sel_s_idx}", help="Sao chép nhanh toàn bộ cấu hình tải hoàn thiện và công năng các ô sàn từ một tầng khác sang tầng hiện tại."
                    )
                    if copy_opts
                    else None
                )
            with cp_btn_col:
                st.write("")
                if src_cp is not None and st.button("📋 Chép", width="stretch", key=f"p2_bl_cp_btn_{ver}_{sel_s_idx}", help='Thực hiện thao tác: Chép.'):
                    story.bay_loads = copy.deepcopy(info.stories[src_cp].bay_loads)
                    _invalidate_load_caches()
                    st.session_state["p2_bl_rev"] = bl_rev + 1
                    st.rerun()

        with s_c4:
            st.write("")
            if st.button("🔄 Đặt lại tầng", width="stretch", key=f"p2_bl_rst_btn_{ver}_{sel_s_idx}", help='Thực hiện thao tác: Đặt lại tầng.'):
                story.bay_loads = {}
                _invalidate_load_caches()
                st.session_state["p2_bl_rev"] = bl_rev + 1
                st.rerun()

        from core.room_function_catalog import (
            ROOM_FUNCTION_LABELS,
            ensure_story_bay_functions,
            get_room_function_label,
            resolve_room_function_key,
            sync_bay_function_to_load_config,
        )

        ensure_story_bay_functions(info)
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
                        "✍️ Công năng phòng": get_room_function_label((story.bay_functions or {}).get(bk, "phong_ngu")),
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
            ("BC-FRONT", float(getattr(story, "front_cantilever_m", 0.0) or 0.0), int(getattr(story, "front_cantilever_h_mm", info.preliminary.slab_h_mm) or info.preliminary.slab_h_mm), "Ban công trước"),
            ("BC-REAR", float(getattr(story, "rear_cantilever_m", 0.0) or 0.0), int(getattr(story, "rear_cantilever_h_mm", info.preliminary.slab_h_mm) or info.preliminary.slab_h_mm), "Ban công sau"),
            ("BC-LEFT", float(getattr(story, "left_cantilever_m", 0.0) or 0.0), int(getattr(story, "left_cantilever_h_mm", info.preliminary.slab_h_mm) or info.preliminary.slab_h_mm), "Ban công trái"),
            ("BC-RIGHT", float(getattr(story, "right_cantilever_m", 0.0) or 0.0), int(getattr(story, "right_cantilever_h_mm", info.preliminary.slab_h_mm) or info.preliminary.slab_h_mm), "Ban công phải"),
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
                    "✍️ Công năng phòng": get_room_function_label((story.bay_functions or {}).get(bc_key, "ban_cong")),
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
            from ui.components.p2_pro_widgets import plot_story_slab_load_heatmap

            bl_tbl_col, bl_hm_col = st.columns([1.65, 1.0], gap="small")
            with bl_tbl_col:
                ed_bl = st.data_editor(
                    pd.DataFrame(rows),
                    width="stretch",
                    hide_index=True,
                    disabled=["🤖 Mã ô", "🤖 Vị trí / Loại", "🤖 h (mm)", "🤖 gd / qd (kN/m²)", "🤖 Tổng tt (kN/m²)"],
                    column_config={
                        "✍️ Công năng phòng": st.column_config.SelectboxColumn(
                            options=ROOM_FUNCTION_LABELS,
                            help="Liên thông 2 chiều với Bước 1 (3. Sàn) & Thiết kế MEP: đổi tại đây sẽ tự cập nhật lại hoạt tải chuẩn và đồng bộ ngược về Bước 1.",
                        ),
                        "✍️ Preset hoàn thiện": st.column_config.SelectboxColumn(options=preset_opts),
                        "✍️ Công năng riêng": st.column_config.SelectboxColumn(options=usage_opts),
                        "✍️ Ghi đè qk (-1=Tự)": st.column_config.NumberColumn(min_value=-1.0, max_value=15.0, step=0.5),
                        "✍️ Tĩnh tải thêm": st.column_config.NumberColumn(min_value=0.0, max_value=15.0, step=0.2),
                        "✍️ Tường ngăn q.đổi": st.column_config.NumberColumn(min_value=0.0, max_value=8.0, step=0.2),
                    },
                    key=f"p2_bl_ed_{ver}_{sel_s_idx}_{bl_rev}",
                )
            with bl_hm_col:
                fig_hm = plot_story_slab_load_heatmap(
                    info,
                    story_index=sel_s_idx,
                    layers=layers,
                    dark_bg=bool(st.session_state.get("plan_dark_bg", True)),
                    height=400,
                )
                st.plotly_chart(fig_hm, width="stretch", key=f"p2_slab_hm_{ver}_{sel_s_idx}_{bl_rev}", config=_PLOTLY_CFG)
            bl_changed = False
            for idx_r, (_, r) in enumerate(ed_bl.iterrows()):
                bk = row_keys[idx_r]
                new_fn_key = resolve_room_function_key(str(r["✍️ Công năng phòng"]))
                old_fn_key = (story.bay_functions or {}).get(bk)
                if new_fn_key != old_fn_key:
                    sync_bay_function_to_load_config(story, bk, new_fn_key, overwrite_custom=True)
                    bl_changed = True
                    continue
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
            key=f"p2_use_psi_n_{ver}", help="Áp dụng hệ số chiết giảm hoạt tải theo số tầng ψ_n theo Mục 8.3.3 TCVN 2737:2023 khi tính cột nhiều tầng và nền móng (không giảm cho sàn/dầm)."
        )
        if new_red != info.use_live_load_reduction:
            info.use_live_load_reduction = bool(new_red)
            _invalidate_load_caches()

        from ui.components.p2_pro_widgets import render_balcony_edge_load_control, render_special_loads_pro_manager

        render_zone_header(
            "2. Tải tuyến mép ngoài Ban công (Lan can / Tường chắn / Bồn hoa)",
            "input",
            "Mặc định 0.0 kN/m • Chọn mẫu hoặc nhập tay để cộng thêm tải mép ngoài ban công sang Truyền tải & Bước 4",
        )
        render_balcony_edge_load_control(info, ver, on_change=_invalidate_load_caches)

        render_zone_header(
            "3. Tải trọng đặc biệt trên ô sàn (Bồn nước mái, Máy NLMT, Bồn cây, Ô tô Gara...)",
            "mixed",
            "Thêm 1-click theo mẫu phổ biến hoặc sửa trực tiếp gk, qk, γf và tick xóa từng dòng trong bảng",
        )
        from ui.components.p2_load_guides_and_wind_viz import render_special_load_guide

        render_special_load_guide()
        render_special_loads_pro_manager(info, ver, on_change=_invalidate_load_caches)

        bay_opts: List[str] = [
            f"{ix}-{iy}"
            for ix in range(len(info.grid.x_spans_m))
            for iy in range(len(info.grid.y_spans_m))
        ] + ["BC-FRONT", "BC-REAR", "BC-LEFT", "BC-RIGHT"]

        sp1, sp2, sp3, sp4 = st.columns([1.4, 1.1, 0.9, 1.0])
        with sp1:
            sp_name = st.text_input("✍️ Tên tải đặc biệt", value="Bồn nước Inox 2000L", key=f"p2_sp_name_{ver}", help="Tên mô tả tải trọng tập trung đặc biệt đặt trên sàn (ví dụ: Bồn nước inox 2000L, Máy năng lượng mặt trời, Két sắt...).")
        with sp2:
            sp_st_idx = st.selectbox(
                "✍️ Mặt bằng sàn tác dụng",
                range(len(info.stories)),
                index=len(info.stories) - 1,
                format_func=lambda i: f"Sàn {get_story_slab_level_name(info.stories, i)} (Đỉnh {info.stories[i].name})",
                key=f"p2_sp_st_{ver}", help="Chọn tầng sàn nơi đặt tải trọng tập trung đặc biệt."
            )
        with sp3:
            sp_bk = st.selectbox("✍️ Ô sàn đặt tải", bay_opts, key=f"p2_sp_bk_{ver}", help="Chọn ô sàn cụ thể chịu tác dụng của tải trọng tập trung đặc biệt.")
        with sp4:
            sp_gk = st.number_input("✍️ Tĩnh tải gk (kN)", 0.0, 200.0, 22.0, 1.0, key=f"p2_sp_gk_{ver}", help="Giá trị tĩnh tải tiêu chuẩn gk (kN) của thiết bị/bồn chứa (trọng lượng vỏ + thiết bị cố định, hệ số vượt tải γ_f = 1.1–1.2).")

        sp5, sp6, sp7 = st.columns([1.0, 1.1, 1.1])
        with sp5:
            sp_qk = st.number_input("✍️ Hoạt tải qk (kN)", 0.0, 100.0, 0.0, 1.0, key=f"p2_sp_qk_{ver}", help="Giá trị hoạt tải tiêu chuẩn qk (kN) của vật chứa thay đổi (ví dụ nước trong bồn, hệ số vượt tải γ_f = 1.3 theo TCVN 2737:2023).")
        with sp6:
            st.write("")
            if st.button("➕ Thêm tải đặc biệt", type="primary", width="stretch", key=f"p2_sp_add_{ver}", help='Thực hiện chức năng: Thêm tải đặc biệt.'):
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
            if info.special_loads and st.button("🗑️ Xóa mục gần nhất", width="stretch", key=f"p2_sp_del_{ver}", help='Thực hiện thao tác: Xóa mục gần nhất (kiểm tra lại thông số sau khi thay đổi).'):
                info.special_loads.pop()
                _invalidate_load_caches()
                st.rerun()


def _render_walls_fragment(info: ProjectInfo, ver: int) -> None:
    """Tab 2.2 — Tính toán & Phân phối Tải trọng Tường truyền lên Dầm, Ô sàn & Đà kiềng (kế thừa hình học từ Bước 1 — 4. Tường)."""
    from ui.components.workflow_status import STEPS
    from core.workflow_state import get_workflow_state

    render_zone_header(
        "Tính toán Tải trọng Tường & Phân phối Tải truyền lên Dầm, Ô sàn và Đà kiềng (TCVN 2737:2023)",
        "auto",
        "Hình học & vị trí tường được định nghĩa đồng bộ tại Bước 1 (4. Tường). Tab này tính toán tải phân bố gd (kN/m), tải quy đổi lên ô sàn (kN/m²) và tổng tải tường truyền vào kết cấu.",
    )

    c_nav1, c_nav2 = st.columns([2.2, 1.0], gap="small")
    with c_nav1:
        st.info(
            "🧱 **Đồng bộ 1 nguồn dữ liệu (SSOT):** Mọi đoạn tường bao 200mm, tường ngăn trên dầm và tường ngăn trên sàn "
            "được kế thừa trực tiếp từ **Bước 1 → 4. Tường** để tính tải trọng phân bố và truyền tải xuống khung."
        )
    with c_nav2:
        if st.button(
            "✏️ Sửa vị trí Tường tại Bước 1 (4. Tường)",
            type="primary",
            width="stretch",
            key=f"p2_w_jump_p1_{ver}",
            help="Quay nhanh về Bước 1 — mục 4. Tường để thêm, xóa hoặc thay đổi vị trí hình học các đoạn tường.",
        ):
            st.session_state["nav_step"] = STEPS[0]
            st.session_state["_p1_force_input_subtab"] = "wall"
            wf = get_workflow_state()
            wf["active_p1_top_tab"] = "inputs"
            wf["active_p1_subtab"] = "wall"
            st.rerun()

    story_names = [s.name for s in info.stories]
    wall_lvl_opts = [-1] + list(range(len(story_names)))
    sel_s_idx = int(
        st.selectbox(
            "✍️ Chọn mặt bằng xem kết quả tính tải tường:",
            wall_lvl_opts,
            format_func=lambda i: (
                "Tầng 1 — Tải tường truyền xuống Đà kiềng / Giằng móng (Cốt ±0.000)"
                if i == -1
                else f"Dầm–Sàn {get_story_slab_level_name(info.stories, i)} (Đỉnh {story_names[i]}, H={info.stories[i].height_m}m)"
            ),
            key=f"p2_w_sel_st_{ver}",
            help="Chọn mặt bằng tầng để kiểm tra chi tiết công thức tính tải tường phân bố lên dầm và tải tường ngăn quy đổi trên từng ô sàn.",
        )
    )

    if sel_s_idx == -1:
        render_ground_walls_editor(info, ver, on_change=_invalidate_load_caches, plotly_cfg=_PLOTLY_CFG)
        from ui.components.p2_load_guides_and_wind_viz import render_wall_load_guide

        render_wall_load_guide()
        return

    story = info.stories[sel_s_idx]
    beam_h_map: Dict[str, int] = {b.beam_id: int(b.h_mm) for b in story.beams}
    active_beam_ids = {b.beam_id for b in story.beams if b.active}

    rows_beam_load = []
    tot_beam_gk = 0.0
    tot_beam_gd = 0.0
    for w in story.walls:
        if int(w.thickness_mm) <= 0:
            continue
        bid = w.beam_id or f"B{w.direction.upper()}-{w.axis_label}-{w.span_index}"
        is_active_bm = bid in active_beam_ids
        h_bm_mm = beam_h_map.get(bid, info.preliminary.main_beam_h_mm)
        is_perim = (
            (w.direction == "X" and w.axis_label in (info.grid.y_labels[0], info.grid.y_labels[-1]))
            or (w.direction == "Y" and w.axis_label in (info.grid.x_labels[0], info.grid.x_labels[-1]))
        )
        eff_h = get_wall_height_on_story_beam_m(info, sel_s_idx, h_bm_mm, is_perim, w.custom_height_m)
        eff_open = 0.0 if (story.is_roof and is_perim and w.custom_height_m <= 0) else w.opening_ratio
        wl = (
            calc_wall_line_load(eff_h, w.thickness_mm, brick_type=w.brick_type, opening_ratio=eff_open)
            if is_active_bm
            else {"gk_kN_m": 0.0, "gd_kN_m": 0.0}
        )
        p_gk = round(wl["gk_kN_m"] * w.length_m, 2)
        p_gd = round(wl["gd_kN_m"] * w.length_m, 2)
        tot_beam_gk += p_gk
        tot_beam_gd += p_gd
        rows_beam_load.append(
            {
                "Dầm nhận tải": w.span_name if is_active_bm else f"{w.span_name} (dầm tắt)",
                "L (m)": round(w.length_m, 2),
                "H_tường (m)": round(eff_h, 2),
                "Dày (mm)": int(w.thickness_mm),
                "Lỗ cửa": f"{int(round(eff_open * 100))}%",
                "Vật liệu": WALL_MATERIAL_LABELS.get(w.brick_type, w.brick_type),
                "gk (kN/m)": round(wl["gk_kN_m"], 2),
                "gd (kN/m)": round(wl["gd_kN_m"], 2),
                "Tổng lực P_d lên dầm (kN)": p_gd,
            }
        )

    rows_slab_pw = []
    tot_pw_gd = 0.0
    for ix, lx in enumerate(info.grid.x_spans_m):
        for iy, ly in enumerate(info.grid.y_spans_m):
            bk = f"{ix}-{iy}"
            bay_pws = info.get_bay_partition_walls(story, bk)
            if not bay_pws:
                continue
            area_b = max(float(lx) * float(ly), 1e-6)
            eq = calc_slab_partition_wall_equiv_load(bay_pws, area_b)
            tot_pw_gd += float(eq["total_gd_kN"])
            rows_slab_pw.append(
                {
                    "Ô sàn nhận tải": f"{bk} ({info.grid.x_labels[ix]}–{info.grid.x_labels[ix+1]})×({info.grid.y_labels[iy]}–{info.grid.y_labels[iy+1]})",
                    "S ô sàn (m²)": round(area_b, 2),
                    "Số đoạn tường": len(bay_pws),
                    "Tổng L tường (m)": round(sum(p.length_m for p in bay_pws), 2),
                    "Tổng lực P_d (kN)": round(eq["total_gd_kN"], 2),
                    "Tải quy đổi gd lên sàn (kN/m²)": round(eq["equiv_gd_kN_m2"], 2),
                }
            )

    k1, k2, k3, k4 = st.columns(4, gap="small")
    k1.metric("Đoạn tường trên dầm", f"{len(rows_beam_load)} đoạn")
    k2.metric("Tổng tải tường lên Dầm (tt)", f"{tot_beam_gd:,.1f} kN", f"tc: {tot_beam_gk:,.1f} kN")
    k3.metric("Tường ngăn trên Sàn", f"{len(story.slab_partition_walls)} đoạn", f"{tot_pw_gd:,.1f} kN tt")
    k4.metric("Tổng tải tường tầng này", f"{tot_beam_gd + tot_pw_gd:,.1f} kN tt")

    col_tbl, col_viz = st.columns([1.35, 1.0], gap="medium")
    with col_tbl:
        st.markdown("**1. Bảng tính Tải trọng Tường truyền trực tiếp lên từng đoạn Dầm**")
        if rows_beam_load:
            st.dataframe(pd.DataFrame(rows_beam_load), width="stretch", hide_index=True)
        else:
            st.info("Tầng này chưa bố trí đoạn tường nào trên dầm.")

        st.markdown("**2. Bảng Tải trọng Tường ngăn quy đổi truyền vào từng Ô sàn**")
        if rows_slab_pw:
            st.dataframe(pd.DataFrame(rows_slab_pw), width="stretch", hide_index=True)
        else:
            st.caption("Tầng này không có tường ngăn xây trực tiếp trên bản sàn (các tường đều đặt trên dầm).")

    with col_viz:
        render_zone_header("Sơ đồ Mặt bằng Phân bố Tải tường lên Dầm & Sàn", "auto")
        bg_opts = ["⬜ Nền Trắng", "⬛ Nền Đen (CAD)"]
        bg_idx = 1 if st.session_state.get("plan_dark_bg", True) else 0
        chosen_bg = st.radio(
            "🎨 Nền bản vẽ:",
            bg_opts,
            index=bg_idx,
            horizontal=True,
            key=f"p2_w_bg_{ver}",
            help="Chuyển nền bản vẽ 2D giữa nền đen phong cách AutoCAD và nền trắng in ấn.",
        )
        st.session_state.plan_dark_bg = chosen_bg.startswith("⬛")
        fig_w = plot_story_framing_plan(
            info,
            story_index=sel_s_idx,
            show_walls=True,
            show_beam_labels=False,
            height=480,
            dark_bg=bool(st.session_state.plan_dark_bg),
        )
        from ui.components.p2_pro_widgets import overlay_partition_walls_on_plan

        overlay_partition_walls_on_plan(fig_w, info, sel_s_idx, dark_bg=bool(st.session_state.plan_dark_bg))
        st.plotly_chart(fig_w, width="stretch", key=f"p2_wall_plan_{ver}_{sel_s_idx}", config=_PLOTLY_CFG)

    from ui.components.p2_load_guides_and_wind_viz import render_wall_load_guide

    render_wall_load_guide()
