"""Giao diện Bước 2 → Bước 5 MEP: Hệ thống Điện, Cấp nước, Thoát nước & Phối hợp 3D/Sơ đồ Đấu nối."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from core.mep.mep_plumbing_models import MEPFullDesignResult
from ui.components.mep_3d_viewer import render_mep_3d_webgl_viewer
from ui.components.mep_diagrams_elec import (
    plot_electrical_riser_and_grounding,
    plot_electrical_sld,
    plot_lighting_floor_plan,
    plot_power_sockets_floor_plan,
)
from ui.components.mep_diagrams_plumb import (
    plot_drainage_floor_plan,
    plot_plumbing_riser_diagram,
    plot_septic_tank_detail,
    plot_water_supply_floor_plan,
)
from ui.components.mep_special_wiring_diagrams import (
    plot_roof_tank_pump_3d,
    plot_roof_tank_pump_solar_2d,
    plot_stair_switch_wiring_2d,
    plot_stair_switch_wiring_3d,
    plot_wet_zone_rcbo_wiring_2d,
)
from ui.components.mep_standards_guides import (
    build_electrical_equipment_schedule_df,
    render_mep_drainage_guide,
    render_mep_electrical_guide,
    render_mep_water_guide,
)
from ui.pages.p_mep_common import _MEP_PLOTLY_CFG, _story_selector
from ui.ui_helpers import render_zone_header


def _render_step2_electrical(full_res: MEPFullDesignResult, ver: int) -> None:
    mep_in = full_res.mep_input
    elec = full_res.electrical
    render_zone_header(
        "Bước 2 — Thiết kế Hệ thống Điện, Bảng Thiết bị & Sơ đồ 2D/3D trực tiếp",
        "auto",
        "Chiếu sáng Lumen, Bảng thiết bị điện theo phòng, Sơ đồ nguyên lý SLD, Mặt bằng 2D (Zoom/Pan chuột), Đấu nối công tắc cầu thang/RCBO & 3D Điện.",
    )
    k1, k2, k3, k4, k5 = st.columns(5, gap="small")
    k1.metric("Nguồn & MSB", f"{elec.phase_mode} • {elec.msb_panel.main_in_a}A")
    k2.metric("Công suất tính toán", f"{elec.total_p_calc_kw:.2f} kW")
    k3.metric("Lệch pha L1–L3", f"{elec.phase_imbalance_pct:.1f}%")
    k4.metric("Max sụt áp ΔU", f"{max(elec.max_total_vdrop_lighting_pct, elec.max_total_vdrop_power_pct):.2f}%")
    k5.metric("Điện trở nối đất", f"{elec.grounding.r_ground_ohm:.2f} Ω")

    t_eq, t_light, t_sld, t_panel_w, t_wire, t_3d, t_guide = st.tabs(
        [
            "🔌 1. Bảng Thiết bị & MB Ổ cắm",
            "💡 2. Chiếu sáng & MB Đèn",
            "⚡ 3. Sơ đồ SLD & Phân lộ",
            "🧰 4. Đấu dây Tủ MSB/DB & Bóc dây 3D",
            "🔀 5. Cầu thang & RCBO (2D/3D)",
            "🛡️ 6. Tiếp địa & 3D Điện",
            "📖 7. Thuyết minh (TCVN)",
        ]
    )

    with t_eq:
        st.markdown("**Bảng thống kê Thiết bị Điện chi tiết theo từng phòng**")
        df_eq = build_electrical_equipment_schedule_df(full_res)
        st.dataframe(df_eq, width="stretch", hide_index=True)
        sel_st_p = _story_selector(mep_in, key=f"mep_s2_pow_story_{ver}", label="Chọn tầng xem Mặt bằng Ổ cắm & Điều hòa 2D:")
        st.plotly_chart(plot_power_sockets_floor_plan(mep_in, elec, sel_st_p), width="stretch", key=f"mep_s2_pow_fig_{ver}_{sel_st_p}", config=_MEP_PLOTLY_CFG)

    with t_light:
        df_l = pd.DataFrame(
            [
                {
                    "Tầng": r.story_name,
                    "Phòng": r.label,
                    "S (m²)": r.area_m2,
                    "E_tc (lx)": r.target_lux,
                    "E_tt (lx)": r.achieved_lux,
                    "Loại đèn": r.luminaire_name,
                    "Lưới": f"{r.n_cols}×{r.n_rows}",
                    "Số bộ": r.num_fixtures,
                    "P (W)": r.total_power_w,
                    "Đạt": "✅" if r.compliant else "❌",
                }
                for r in elec.lighting_results
            ]
        )
        st.dataframe(df_l, width="stretch", hide_index=True)
        sel_st_l = _story_selector(mep_in, key=f"mep_s2_lgt_story_{ver}", label="Chọn tầng xem Mặt bằng Chiếu sáng & Công tắc 2D:")
        st.plotly_chart(plot_lighting_floor_plan(mep_in, elec, sel_st_l), width="stretch", key=f"mep_s2_lgt_fig_{ver}_{sel_st_l}", config=_MEP_PLOTLY_CFG)

    with t_sld:
        st.plotly_chart(plot_electrical_sld(elec), width="stretch", key=f"mep_s2_sld_fig_{ver}", config=_MEP_PLOTLY_CFG)
        all_c = [c for p in elec.db_panels for c in p.circuits] + elec.msb_panel.circuits
        df_c = pd.DataFrame(
            [
                {
                    "Tủ": c.panel_id,
                    "Mã lộ": c.circuit_id,
                    "Mô tả phụ tải": c.description,
                    "Pha": c.phase,
                    "P_tt (kW)": c.p_calc_kw,
                    "Ib (A)": c.ib_a,
                    "CB / RCBO": f"{c.breaker_type} {c.poles} {c.in_a}A" + (f" ({c.rcd_ma}mA)" if c.rcd_ma else ""),
                    "Cáp đồng": c.cable_spec,
                    "Ống PVC": f"D{c.conduit_mm}",
                    "ΔU tổng (%)": c.total_delta_u_pct,
                    "Trạng thái": "✅ ĐẠT" if c.overall_ok else "❌ LỖI",
                }
                for c in all_c
            ]
        )
        st.dataframe(df_c, width="stretch", hide_index=True)

    with t_panel_w:
        from core.mep.mep_wire_takeoff import build_panel_ferrule_schedule, compute_building_3d_wire_takeoff
        from ui.components.mep_panel_wiring_diagram import plot_panel_din_wiring_2d

        all_panels = [elec.msb_panel] + list(elec.db_panels)
        sel_p_id = st.selectbox(
            "Chọn Tủ điện xem Sơ đồ Đấu dây DIN-Rail thực tế (MSB & từng DB tầng):",
            [p.panel_id for p in all_panels],
            format_func=lambda pid: next((f"{p.panel_id} — {p.story_name} ({p.phase_mode} • {p.main_in_a}A)" for p in all_panels if p.panel_id == pid), pid),
            key=f"mep_s2_panel_sel_{ver}",
            help="Xem mặt bố trí thanh ray DIN, thanh cái lược đồng, N-Bar, PE-Bar và tách dây Nguội N riêng cho từng lộ RCBO 30mA.",
        )
        cur_panel = next(p for p in all_panels if p.panel_id == sel_p_id)
        st.plotly_chart(plot_panel_din_wiring_2d(cur_panel, elec), width="stretch", key=f"mep_s2_panel_din_{ver}_{sel_p_id}", config=_MEP_PLOTLY_CFG)

        st.markdown(f"**Bảng Đánh số Đầu cốt dây (Wire Ferrule Schedule) — Tủ {cur_panel.panel_id}**")
        st.dataframe(pd.DataFrame(build_panel_ferrule_schedule(cur_panel)), width="stretch", hide_index=True)

        st.markdown("---")
        st.markdown("### 🧵 Bảng Bóc tách Số lượng Dây điện các loại theo Tọa độ 3D thực tế (TCVN)")
        wt = compute_building_3d_wire_takeoff(full_res)
        w1, w2, w3, w4 = st.columns(4, gap="small")
        w1.metric("Tổng mét dây đồng (3D)", f"{wt['total_wire_m']:,.1f} m")
        w2.metric("Tổng ống luồn PVC", f"{wt['total_conduit_m']:,.1f} m")
        w3.metric("Đế âm tường (Sino/Pana)", f"{wt['total_flush_boxes']} cái")
        w4.metric("Hộp nối chia ngả trần", f"{wt['total_junction_boxes']} cái")

        wc_a, wc_b = st.columns([1.25, 1.0], gap="medium")
        with wc_a:
            st.markdown("**1. Chi tiết từng tiết diện & màu dây chuẩn Việt Nam**")
            df_ws = pd.DataFrame(
                [
                    {
                        "Mã dây": r["code"],
                        "Quy cách dây": r["wire_spec"],
                        "Màu vỏ chuẩn VN": r["color_vn"],
                        "Tiết diện (mm²)": r["mm2"],
                        "Chiều dài 3D (m)": r["length_m"],
                    }
                    for r in wt["wire_schedule"]
                ]
            )
            st.dataframe(df_ws, width="stretch", hide_index=True)
        with wc_b:
            st.markdown("**2. Tổng hợp dây & ống theo từng Tầng**")
            st.dataframe(pd.DataFrame(wt["per_story"]), width="stretch", hide_index=True)

    with t_wire:
        sw_mode = st.radio(
            "Chọn sơ đồ đấu nối mạch Công tắc Cầu thang:",
            ["2way", "3way"],
            horizontal=True,
            format_func=lambda m: "🔀 Công tắc đảo chiều (2 vị trí — 2 công tắc 3 cực)" if m == "2way" else "🔀 Công tắc trung gian (3 vị trí — 2 công tắc 3 cực + 1 trung gian 4 cực)",
            key=f"mep_s2_sw_mode_{ver}",
            help="Chuyển đổi giữa mạch đảo chiều 2 tầng và mạch trung gian 3 tầng trở lên.",
        )
        wc1, wc2 = st.columns([1.25, 1.0], gap="medium")
        with wc1:
            st.plotly_chart(plot_stair_switch_wiring_2d(mode=sw_mode), width="stretch", key=f"mep_s2_sw2d_{ver}_{sw_mode}", config=_MEP_PLOTLY_CFG)
        with wc2:
            st.plotly_chart(plot_stair_switch_wiring_3d(num_stories=max(3 if sw_mode == "3way" else 2, mep_in.num_stories)), width="stretch", key=f"mep_s2_sw3d_{ver}_{sw_mode}", config=_MEP_PLOTLY_CFG)
        st.plotly_chart(plot_wet_zone_rcbo_wiring_2d(), width="stretch", key=f"mep_s2_rcbo2d_{ver}", config=_MEP_PLOTLY_CFG)

    with t_3d:
        gr = elec.grounding
        st.success(
            f"**Kết quả Tiếp địa:** {gr.num_rods} cọc đồng D{int(gr.rod_diam_mm)} dài {gr.rod_length_m:.1f}m "
            f"(cách nhau {gr.rod_spacing_m:.1f}m, {'có hóa chất GEM' if gr.use_gem_backfill else 'đất tự nhiên'}) → "
            f"**R_nd = {gr.r_ground_ohm:.2f} Ω ≤ {gr.r_limit_ohm:.1f} Ω** • Dây PE chính: **Cu/PVC {gr.earth_cable_mm2:g} mm²** • {elec.msb_panel.spd_spec}"
        )
        for n in gr.notes:
            st.markdown(f"- {n}")
        c_r, c_3d = st.columns([1.05, 1.0], gap="medium")
        with c_r:
            st.plotly_chart(plot_electrical_riser_and_grounding(mep_in, elec), width="stretch", key=f"mep_s2_riser_{ver}", config=_MEP_PLOTLY_CFG)
        with c_3d:
            render_mep_3d_webgl_viewer(full_res, show_structure=True, show_electrical=True, show_water=False, show_drainage=False, height=560)

    with t_guide:
        render_mep_electrical_guide(full_res)


def _render_step3_water(full_res: MEPFullDesignResult, ver: int) -> None:
    mep_in = full_res.mep_input
    ws = full_res.water_supply
    render_zone_header(
        "Bước 3 — Thiết kế Cấp nước Lạnh, Nóng NLMT, Đấu nối Bồn mái–Bơm & Sơ đồ 2D/3D",
        "auto",
        "Thủy lực ống PPR Hazen-Williams, Mặt bằng cấp nước 2D từng tầng (Zoom/Pan chuột), Sơ đồ đấu Bồn mái–Bơm–2 Phao–NLMT (2D & 3D) và Thuyết minh TCVN 4513.",
    )
    k1, k2, k3, k4, k5 = st.columns(5, gap="small")
    k1.metric("Nhu cầu ngày Q_ngđ", f"{ws.daily_demand_m3:.2f} m³/ng")
    k2.metric("Bể nước ngầm", f"{ws.underground_tank.volume_m3:.1f} m³")
    k3.metric("Bồn mái Inox", f"{ws.roof_tank.volume_l:,} L")
    k4.metric("Máy NLMT", f"{ws.solar_heater.volume_l} L" if ws.solar_heater.volume_l else "Không dùng")
    k5.metric("Áp lực tầng trên", f"{ws.top_floor_free_head_m:.1f} m")

    t_hyd, t_pump, t_3d, t_guide = st.tabs(
        [
            "💧 1. Thủy lực PPR & MB Cấp nước 2D",
            "🔧 2. Đấu nối Bồn mái – Bơm – 2 Phao – NLMT (2D/3D)",
            "🧊 3. Trục đứng & 3D Cấp nước",
            "📖 4. Hướng dẫn & Thuyết minh (TCVN 4513)",
        ]
    )

    with t_hyd:
        df_w = pd.DataFrame(
            [
                {
                    "Mã tuyến": p.segment_id,
                    "Hệ": "Nước nóng" if p.system == "hot" else ("Bơm đẩy" if p.system == "pump_rising" else "Nước lạnh"),
                    "Mô tả tuyến ống": p.label,
                    "Đương lượng N": p.fixture_units_n,
                    "Q (L/s)": p.flow_l_s,
                    "Ống PPR": f"DN{p.dn_mm} ({p.ppr_pn})",
                    "v (m/s)": p.velocity_m_s,
                    "Dài (m)": p.length_m,
                    "Tổn thất h (m)": p.head_loss_m,
                    "Đạt": "✅" if p.velocity_ok else "❌",
                }
                for p in ws.pipes
            ]
        )
        st.dataframe(df_w, width="stretch", hide_index=True)
        c_p1, c_p2 = st.columns(2, gap="medium")
        with c_p1:
            st.info(f"**Bơm đẩy lên mái:** {ws.transfer_pump.model_spec}\n\n{ws.transfer_pump.note}")
        with c_p2:
            if ws.pressure_ok:
                st.success(f"**Bơm tăng áp:** {ws.booster_pump.model_spec}\n\n{ws.booster_pump.note}")
            else:
                st.error(f"**Cảnh báo áp lực yếu:** {ws.booster_pump.model_spec} — {ws.booster_pump.note}")
        sel_st_w = _story_selector(mep_in, key=f"mep_s3_w_story_{ver}", label="Chọn tầng xem Mặt bằng Cấp nước Lạnh/Nóng 2D:")
        st.plotly_chart(plot_water_supply_floor_plan(mep_in, ws, sel_st_w), width="stretch", key=f"mep_s3_wplan_{ver}_{sel_st_w}", config=_MEP_PLOTLY_CFG)

    with t_pump:
        st.plotly_chart(
            plot_roof_tank_pump_solar_2d(ws, has_solar=mep_in.has_solar_water_heater, has_booster=mep_in.has_booster_pump),
            width="stretch",
            key=f"mep_s3_pump2d_{ver}",
            config=_MEP_PLOTLY_CFG,
        )
        st.plotly_chart(plot_roof_tank_pump_3d(mep_in, ws), width="stretch", key=f"mep_s3_pump3d_{ver}", config=_MEP_PLOTLY_CFG)

    with t_3d:
        c_r, c_3d = st.columns([1.05, 1.0], gap="medium")
        with c_r:
            st.plotly_chart(plot_plumbing_riser_diagram(mep_in, ws, full_res.drainage), width="stretch", key=f"mep_s3_riser_{ver}", config=_MEP_PLOTLY_CFG)
        with c_3d:
            render_mep_3d_webgl_viewer(full_res, show_structure=True, show_electrical=False, show_water=True, show_drainage=False, height=575)

    with t_guide:
        render_mep_water_guide(full_res)


def _render_step4_drainage(full_res: MEPFullDesignResult, ver: int) -> None:
    mep_in = full_res.mep_input
    dr = full_res.drainage
    sp = dr.septic_tank
    render_zone_header(
        "Bước 4 — Thiết kế Thoát nước Đen/Xám/Mưa, Bể tự hoại 3 ngăn & Sơ đồ 2D/3D",
        "auto",
        "Giải Manning dòng chảy không đầy (h/D ≤ 0.60, v ≥ 0.70 m/s), Mặt bằng thoát nước 2D từng tầng (Zoom/Pan chuột), Chi tiết Bể 3 ngăn & 3D Thoát nước.",
    )
    k1, k2, k3, k4 = st.columns(4, gap="small")
    k1.metric("Thoát phân / xám", f"{dr.total_black_flow_l_s:.2f} / {dr.total_grey_flow_l_s:.2f} L/s")
    k2.metric("Nước mưa mái", f"{dr.storm_flow_l_s:.2f} L/s ({dr.num_storm_risers}×D{dr.storm_riser_dn_mm})")
    k3.metric("Thông hơi / Bẫy mỡ", f"D{dr.vent_riser_dn_mm} / {dr.grease_trap_l} L")
    k4.metric("Bể tự hoại 3 ngăn", f"{sp.volume_useful_m3:.2f} m³ ({sp.length_m}×{sp.width_m}m)")

    t_hyd, t_sep, t_3d, t_guide = st.tabs(
        [
            "🌊 1. Thủy lực Manning & MB Thoát nước 2D",
            "🧱 2. Chi tiết Bể tự hoại 3 ngăn & Trục đứng",
            "🧊 3. Mô hình 3D Hệ thống Thoát nước",
            "📖 4. Hướng dẫn & Thuyết minh (TCVN 4474)",
        ]
    )

    with t_hyd:
        df_d = pd.DataFrame(
            [
                {
                    "Mã tuyến": p.pipe_id,
                    "Hệ": {"black": "Nước đen", "grey": "Nước xám", "vent": "Thông hơi", "storm": "Nước mưa"}.get(p.system, p.system),
                    "Phương": "Đứng" if p.orientation == "vertical" else "Ngang",
                    "Mô tả": p.label,
                    "Q (L/s)": p.flow_l_s,
                    "uPVC": f"D{p.dn_mm}",
                    "Độ dốc (%)": f"{p.slope_pct:.1f}%" if p.orientation == "horizontal" else "Đứng",
                    "Độ đầy h/D": p.fill_ratio_hd,
                    "v (m/s)": p.velocity_m_s,
                    "Trạng thái": "✅ ĐẠT" if p.overall_ok else "❌ LỖI",
                }
                for p in dr.pipes
            ]
        )
        st.dataframe(df_d, width="stretch", hide_index=True)
        if sp.clash_detected:
            st.warning(f"⚠️ **Cảnh báo giao cắt móng/lưới trục:** {sp.foundation_clash_warning}")
        else:
            st.success(f"✅ **Bể tự hoại 3 ngăn (50%–25%–25% = {sp.chamber_lengths_m} m):** {sp.foundation_clash_warning}")
        sel_st_d = _story_selector(mep_in, key=f"mep_s4_d_story_{ver}", label="Chọn tầng xem Mặt bằng Thoát nước Đen/Xám/Mưa 2D:")
        st.plotly_chart(plot_drainage_floor_plan(mep_in, dr, sel_st_d), width="stretch", key=f"mep_s4_dplan_{ver}_{sel_st_d}", config=_MEP_PLOTLY_CFG)

    with t_sep:
        c_s1, c_s2 = st.columns([1.05, 1.0], gap="medium")
        with c_s1:
            st.plotly_chart(plot_septic_tank_detail(sp), width="stretch", key=f"mep_s4_septic_{ver}", config=_MEP_PLOTLY_CFG)
        with c_s2:
            st.plotly_chart(plot_plumbing_riser_diagram(mep_in, full_res.water_supply, dr), width="stretch", key=f"mep_s4_riser_{ver}", config=_MEP_PLOTLY_CFG)

    with t_3d:
        render_mep_3d_webgl_viewer(full_res, show_structure=True, show_electrical=False, show_water=False, show_drainage=True, height=620)

    with t_guide:
        render_mep_drainage_guide(full_res)


def _render_step5_diagrams(full_res: MEPFullDesignResult, ver: int) -> None:
    mep_in = full_res.mep_input
    render_zone_header(
        "Bước 5 — Phối hợp 3D Toàn hệ thống (MEP + Kết cấu) & Trung tâm Sơ đồ Đấu nối Đặc biệt",
        "auto",
        "Đối chiếu giao cắt không gian 3D đồng thời cả Điện – Cấp nước – Thoát nước – Kết cấu và xem tập trung các sơ đồ đấu nối đặc biệt.",
    )
    tab_3d, tab_sw, tab_pump, tab_rcbo = st.tabs(
        [
            "🧊 1. Phối hợp 3D MEP + Kết cấu",
            "🔀 2. Công tắc Cầu thang (2D & 3D)",
            "🔧 3. Bồn mái – Bơm – 2 Phao – NLMT (2D & 3D)",
            "🛡️ 4. Đấu nối Khu ẩm ướt RCBO 30mA",
        ]
    )
    with tab_3d:
        render_mep_3d_webgl_viewer(full_res, show_structure=True, show_electrical=True, show_water=True, show_drainage=True, height=660)
    with tab_sw:
        c1, c2 = st.columns(2, gap="medium")
        with c1:
            st.plotly_chart(plot_stair_switch_wiring_2d("2way"), width="stretch", key=f"mep_s5_sw2_{ver}", config=_MEP_PLOTLY_CFG)
        with c2:
            st.plotly_chart(plot_stair_switch_wiring_2d("3way"), width="stretch", key=f"mep_s5_sw3_{ver}", config=_MEP_PLOTLY_CFG)
        st.plotly_chart(plot_stair_switch_wiring_3d(mep_in.num_stories), width="stretch", key=f"mep_s5_sw3d_{ver}", config=_MEP_PLOTLY_CFG)
    with tab_pump:
        st.plotly_chart(
            plot_roof_tank_pump_solar_2d(full_res.water_supply, has_solar=mep_in.has_solar_water_heater, has_booster=mep_in.has_booster_pump),
            width="stretch",
            key=f"mep_s5_pump2d_{ver}",
            config=_MEP_PLOTLY_CFG,
        )
        st.plotly_chart(plot_roof_tank_pump_3d(mep_in, full_res.water_supply), width="stretch", key=f"mep_s5_pump3d_{ver}", config=_MEP_PLOTLY_CFG)
    with tab_rcbo:
        st.plotly_chart(plot_wet_zone_rcbo_wiring_2d(), width="stretch", key=f"mep_s5_rcbo_{ver}", config=_MEP_PLOTLY_CFG)
