"""Khối khai báo địa chất TCVN 9362 và không gian bố trí Móng Trang 1."""

from typing import Any, Dict, List, Tuple

import pandas as pd
import streamlit as st
from core.geotech_soil import (
    TCVN9362_SOIL_PRESETS,
    build_geotech_template_csv,
    build_geotech_template_xlsx,
    calc_bearing_from_geotech,
    calc_pile_capacity_spt,
    get_default_geotech_layers,
    parse_geotech_upload,
)

from config.materials import get_concrete, get_rebar
from core.design.preliminary_sizing import DetailedPreliminaryElement
from models.project_model import ProjectInfo
from ui.ui_helpers import render_zone_header

_fragment = getattr(st, "fragment", lambda fn: fn)
_PLOTLY_CFG = {"scrollZoom": True, "doubleClick": "reset", "displayModeBar": "hover", "displaylogo": False}

from ui.components.p1_guides_materials import _render_tcvn10304_pile_guide, _render_tcvn9362_soil_guide
from ui.components.p1_prelim_helpers import _invalidate_prelim_cache, _render_prelim_category_tab


@_fragment


def _render_geotech_section(info: ProjectInfo, ver: int) -> None:
    """Phần Địa chất công trình (đặt trong Tab 1: Thông tin dự án) — 2 chế độ: Chọn nhanh TCVN 9362:2012 & Hồ sơ địa chất chi tiết."""
    soil = info.soil
    if not getattr(soil, "soil_layers", None):
        soil.soil_layers = get_default_geotech_layers(soft_soil=(soil.foundation_type == "Móng cọc ép"))

    if not st.session_state.get(f"_soil_q_init_{ver}", False):
        if getattr(soil, "soil_input_mode", "quick_tcvn") == "quick_tcvn":
            soil.quick_R0_kPa = float(soil.soil_bearing_R0_kPa)
            soil.quick_pile_capacity_kN = float(soil.pile_capacity_kN)
        st.session_state[f"_soil_q_init_{ver}"] = True

    old_r0 = float(soil.soil_bearing_R0_kPa)
    old_ptk = float(soil.pile_capacity_kN)

    render_zone_header(
        "Địa chất công trình (Nguồn thông số đất nền cấp cho bài toán Móng)",
        "mixed",
        "Chọn 1 trong 2 chế độ bên dưới — hệ thống tự đồng bộ cường độ đất nền R / địa tầng sang Tab Thông số đầu vào → Bước 6",
    )

    mode_opts = ["quick_tcvn", "geotech_report"]
    cur_mode = getattr(soil, "soil_input_mode", "quick_tcvn")
    if cur_mode not in mode_opts:
        cur_mode = "quick_tcvn"
    soil.soil_input_mode = st.radio(
        "✍️ Nguồn thông số địa chất công trình:",
        mode_opts,
        index=mode_opts.index(cur_mode),
        horizontal=True,
        format_func=lambda m: (
            "⚡ Chọn nhanh đất nền tiêu chuẩn (TCVN 9362:2012)"
            if m == "quick_tcvn"
            else "📑 Hồ sơ Khảo sát Địa chất chi tiết (Nhập bảng cơ lý / Tải file ngoài)"
        ),
        key=f"soil_mode_{ver}", help="Chọn tra nhanh theo loại đất Phụ lục B TCVN 9362:2012 (khi chưa có khảo sát) hoặc nhập chi tiết các lớp đất từ hồ sơ khoan địa chất."
    )

    active_memo_md = ""
    active_warnings: List[str] = []

    if soil.soil_input_mode == "quick_tcvn":
        preset_keys = list(TCVN9362_SOIL_PRESETS.keys())
        cur_pkey = getattr(soil, "soil_preset_key", "ASET_DEO_MEM")
        if cur_pkey not in preset_keys:
            cur_pkey = "ASET_DEO_MEM"

        r0_rev = st.session_state.get(f"soil_q_r0_rev_{ver}", 0)
        q_c1, q_c2 = st.columns([2.2, 1.3], gap="small")
        with q_c1:
            new_pkey = st.selectbox(
                "✍️ Chọn nhanh loại đất tiêu chuẩn (Phụ lục B — TCVN 9362:2012)",
                preset_keys,
                index=preset_keys.index(cur_pkey),
                format_func=lambda k: TCVN9362_SOIL_PRESETS[k]["label"],
                key=f"soil_preset_sel_{ver}", help="Chọn loại đất điển hình theo Phụ lục B — TCVN 9362:2012 để tự động gợi ý cường độ tiêu chuẩn quy ước R0 (kPa)."
            )
            if new_pkey != cur_pkey:
                soil.soil_preset_key = new_pkey
                soil.quick_R0_kPa = float(TCVN9362_SOIL_PRESETS[new_pkey]["R0_kPa"])
                soil.soil_gamma_avg_kN_m3 = float(TCVN9362_SOIL_PRESETS[new_pkey]["gamma"])
                st.session_state[f"soil_q_r0_rev_{ver}"] = r0_rev + 1
                _invalidate_prelim_cache()
                st.rerun()

        preset = TCVN9362_SOIL_PRESETS[soil.soil_preset_key]
        with q_c2:
            soil.quick_R0_kPa = st.number_input(
                "✍️ Cường độ tiêu chuẩn đất nền R₀ (kPa) — tinh chỉnh",
                min_value=50.0,
                max_value=500.0,
                value=float(getattr(soil, "quick_R0_kPa", preset["R0_kPa"])),
                step=10.0,
                key=f"soil_r0_q_{ver}_{r0_rev}", help="Cường độ tính toán quy ước R0 (kPa) của nền đất tại đáy móng theo TCVN 9362:2012 (dùng kiểm tra áp lực đáy móng nông)."
            )

        soil.soil_gamma_avg_kN_m3 = float(preset["gamma"])
        soil.soil_bearing_R0_kPa = float(soil.quick_R0_kPa)

        st.caption(
            f"📌 **{preset['label']}** | Khoảng chuẩn: **{preset['R0_range']} kPa** | "
            f"γ = **{preset['gamma']} kN/m³**, φ = **{preset['phi']}°**, c = **{preset['c']} kPa**, "
            f"E₀ = **{preset['E0']} MPa** | Khuyến nghị: **{preset['rec_foundation']}**"
        )
        if soil.soil_bearing_R0_kPa < 100.0 and soil.foundation_type != "Móng cọc ép":
            active_warnings.append(
                f"Cường độ đất nền R₀ = {soil.soil_bearing_R0_kPa:.0f} kPa thuộc nền yếu (< 100 kPa). "
                "Với nhà phố ≥ 3 tầng, khuyến nghị chọn giải pháp Móng cọc ép ở Tab Thông số đầu vào."
            )

        with st.expander("📖 Thuyết minh & Bảng tra chọn cường độ đất nền tiêu chuẩn R₀ & Cường độ tính đổi R_net (TCVN 9362:2012)", expanded=False):
            _render_tcvn9362_soil_guide(
                soil.soil_preset_key,
                r_kpa=float(soil.soil_bearing_R0_kPa),
                df_m=float(soil.foundation_depth_m),
            )

    else:
        up_c1, up_c2, up_c3, up_c4 = st.columns([2.2, 0.9, 0.9, 1.1], gap="small")
        with up_c1:
            uploaded = st.file_uploader(
                "📂 Nhập hồ sơ địa chất từ bên ngoài (.xlsx, .csv, .json)",
                type=["xlsx", "xls", "csv", "json"],
                key=f"geo_upload_{ver}",
                help="File chứa các cột: Lớp, Tên đất, Loại đất (Cát / Sét / Đất yếu), Chiều dày h (m), γ, φ, c, e, IL, E0, SPT N30.",
            )
            if uploaded is not None:
                sig = f"{uploaded.name}:{uploaded.size}"
                if st.session_state.get(f"_geo_up_sig_{ver}") != sig:
                    try:
                        parsed_layers = parse_geotech_upload(uploaded.getvalue(), uploaded.name)
                        soil.soil_layers = parsed_layers
                        soil.geotech_report_name = uploaded.name
                        st.session_state[f"_geo_up_sig_{ver}"] = sig
                        st.session_state[f"geo_ed_rev_{ver}"] = st.session_state.get(f"geo_ed_rev_{ver}", 0) + 1
                        _invalidate_prelim_cache()
                        st.success(f"Đã nạp thành công {len(parsed_layers)} lớp đất từ file `{uploaded.name}`!")
                        st.rerun()
                    except Exception as exc:
                        st.error(f"Không đọc được file hồ sơ địa chất: {exc}")

        with up_c2:
            st.markdown("<div style='height: 28px;'></div>", unsafe_allow_html=True)
            st.download_button(
                "⬇️ Mẫu Excel",
                data=build_geotech_template_xlsx(),
                file_name="Mau_Ho_So_Dia_Chat.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                width="stretch",
                key=f"dl_geo_xlsx_{ver}", help='Tải xuống tệp hồ sơ / bảng tính: Mẫu Excel.',
            )
        with up_c3:
            st.markdown("<div style='height: 28px;'></div>", unsafe_allow_html=True)
            st.download_button(
                "⬇️ Mẫu CSV",
                data=build_geotech_template_csv(),
                file_name="Mau_Ho_So_Dia_Chat.csv",
                mime="text/csv",
                width="stretch",
                key=f"dl_geo_csv_{ver}", help='Tải xuống tệp hồ sơ / bảng tính: Mẫu CSV.',
            )
        with up_c4:
            st.markdown("<div style='height: 28px;'></div>", unsafe_allow_html=True)
            sample_choice = st.selectbox(
                "Nạp nhanh mẫu",
                ["— Nạp địa tầng mẫu —", "Nền đất tốt (Sét dẻo cứng)", "Nền đất yếu (Bùn sét TP.HCM)"],
                label_visibility="collapsed",
                key=f"geo_preset_load_{ver}", help="Nạp bộ địa tầng khảo sát địa chất mẫu điển hình (đất yếu ven sông, đất sét pha trung bình, đất cát chặt...) để tham khảo hoặc chỉnh sửa."
            )
            if sample_choice == "Nền đất tốt (Sét dẻo cứng)":
                soil.soil_layers = get_default_geotech_layers(soft_soil=False)
                soil.geotech_report_name = "Địa tầng mẫu — Nền sét dẻo cứng"
                st.session_state[f"geo_ed_rev_{ver}"] = st.session_state.get(f"geo_ed_rev_{ver}", 0) + 1
                _invalidate_prelim_cache()
                st.rerun()
            elif sample_choice == "Nền đất yếu (Bùn sét TP.HCM)":
                soil.soil_layers = get_default_geotech_layers(soft_soil=True)
                soil.geotech_report_name = "Địa tầng mẫu — Nền bùn sét yếu TP.HCM"
                st.session_state[f"geo_ed_rev_{ver}"] = st.session_state.get(f"geo_ed_rev_{ver}", 0) + 1
                _invalidate_prelim_cache()
                st.rerun()

        if getattr(soil, "geotech_report_name", ""):
            st.caption(f"📄 Nguồn hồ sơ hiện hành: **{soil.geotech_report_name}**")

        ed_rev = st.session_state.get(f"geo_ed_rev_{ver}", 0)
        z_cur = 0.0
        ed_rows = []
        for idx, ly in enumerate(soil.soil_layers):
            h_i = float(ly.get("thickness_m", 2.0) or 2.0)
            z_next = round(z_cur + h_i, 2)
            ed_rows.append(
                {
                    "✍️ Lớp": str(ly.get("layer_no", f"Lớp {idx + 1}")),
                    "✍️ Tên đất & Trạng thái": str(ly.get("name", f"Lớp đất {idx + 1}")),
                    "✍️ Loại đất": str(ly.get("soil_type", "Sét / Á sét")),
                    "✍️ Dày h (m)": h_i,
                    "🤖 Độ sâu (m)": f"{z_cur:.1f} → {z_next:.1f}",
                    "✍️ γ (kN/m³)": float(ly.get("gamma_kN_m3", 18.5)),
                    "✍️ φ (°)": float(ly.get("phi_deg", 14.0)),
                    "✍️ c (kPa)": float(ly.get("c_kPa", 15.0)),
                    "✍️ e": float(ly.get("e_void", 0.80)),
                    "✍️ IL": float(ly.get("IL", 0.50)),
                    "✍️ E₀ (MPa)": float(ly.get("E0_MPa", 10.0)),
                    "✍️ SPT N₃₀": int(ly.get("spt_N", 8)),
                }
            )
            z_cur = z_next

        edited_geo = st.data_editor(
            pd.DataFrame(ed_rows),
            num_rows="dynamic",
            width="stretch",
            hide_index=True,
            disabled=["🤖 Độ sâu (m)"],
            column_config={
                "✍️ Loại đất": st.column_config.SelectboxColumn(options=["Cát", "Sét / Á sét", "Đất yếu"]),
                "✍️ Dày h (m)": st.column_config.NumberColumn(min_value=0.2, max_value=40.0, step=0.2, format="%.2f"),
                "✍️ γ (kN/m³)": st.column_config.NumberColumn(min_value=12.0, max_value=24.0, step=0.1, format="%.1f"),
                "✍️ φ (°)": st.column_config.NumberColumn(min_value=0.0, max_value=45.0, step=0.5, format="%.1f"),
                "✍️ c (kPa)": st.column_config.NumberColumn(min_value=0.0, max_value=120.0, step=1.0, format="%.1f"),
                "✍️ e": st.column_config.NumberColumn(min_value=0.3, max_value=3.0, step=0.02, format="%.2f"),
                "✍️ IL": st.column_config.NumberColumn(min_value=-0.5, max_value=2.5, step=0.05, format="%.2f"),
                "✍️ E₀ (MPa)": st.column_config.NumberColumn(min_value=1.0, max_value=80.0, step=0.5, format="%.1f"),
                "✍️ SPT N₃₀": st.column_config.NumberColumn(min_value=0, max_value=100, step=1),
            },
            key=f"geo_layers_editor_{ver}_{ed_rev}",
        )

        new_layers: List[Dict[str, Any]] = []
        for idx, (_, r) in enumerate(edited_geo.iterrows()):
            if pd.isna(r["✍️ Dày h (m)"]) or float(r["✍️ Dày h (m)"]) <= 0:
                continue
            new_layers.append(
                {
                    "layer_no": str(r["✍️ Lớp"]).strip() if pd.notna(r["✍️ Lớp"]) and str(r["✍️ Lớp"]).strip() else f"Lớp {idx + 1}",
                    "name": str(r["✍️ Tên đất & Trạng thái"]).strip() if pd.notna(r["✍️ Tên đất & Trạng thái"]) else f"Lớp đất {idx + 1}",
                    "soil_type": str(r["✍️ Loại đất"]).strip() if pd.notna(r["✍️ Loại đất"]) else "Sét / Á sét",
                    "thickness_m": float(r["✍️ Dày h (m)"]),
                    "gamma_kN_m3": float(r["✍️ γ (kN/m³)"]) if pd.notna(r["✍️ γ (kN/m³)"]) else 18.5,
                    "phi_deg": float(r["✍️ φ (°)"]) if pd.notna(r["✍️ φ (°)"]) else 14.0,
                    "c_kPa": float(r["✍️ c (kPa)"]) if pd.notna(r["✍️ c (kPa)"]) else 15.0,
                    "e_void": float(r["✍️ e"]) if pd.notna(r["✍️ e"]) else 0.80,
                    "IL": float(r["✍️ IL"]) if pd.notna(r["✍️ IL"]) else 0.50,
                    "E0_MPa": float(r["✍️ E₀ (MPa)"]) if pd.notna(r["✍️ E₀ (MPa)"]) else 10.0,
                    "spt_N": int(round(float(r["✍️ SPT N₃₀"]))) if pd.notna(r["✍️ SPT N₃₀"]) else 8,
                }
            )
        if new_layers:
            soil.soil_layers = new_layers

        gb1, gb2, gb3, gb4, gb5 = st.columns(5, gap="small")
        with gb1:
            soil.groundwater_depth_m = st.number_input(
                "✍️ Mực nước ngầm (m)", 0.0, 20.0, float(getattr(soil, "groundwater_depth_m", 3.0)), 0.2, key=f"geo_gwl_t1_{ver}", help="Độ sâu mực nước ngầm tính từ mặt đất tự nhiên (m); nhập < 0 nếu bỏ qua áp lực thủy tĩnh/đẩy nổi nước ngầm."
            )
        with gb2:
            soil.assumed_footing_b_m = st.number_input(
                "✍️ Bề rộng móng b (m)", 0.8, 4.0, float(getattr(soil, "assumed_footing_b_m", 1.4)), 0.1, key=f"geo_b_t1_{ver}", help="Bề rộng sơ bộ đáy móng nông b (m) dùng tính sức chịu tải tính toán R của nền đất theo công thức (15) TCVN 9362:2012."
            )
        with gb3:
            soil.soil_m1 = st.number_input(
                "✍️ Hệ số m₁", 0.90, 1.40, float(getattr(soil, "soil_m1", 1.05)), 0.05, key=f"geo_m1_t1_{ver}", help="Hệ số điều kiện làm việc m1 của nền đất theo Bảng 14 — TCVN 9362:2012 (cát chặt/sét cứng ~1.2–1.4; đất sét dẻo ~1.0–1.1)."
            )
        with gb4:
            soil.soil_m2 = st.number_input(
                "✍️ Hệ số m₂", 0.90, 1.30, float(getattr(soil, "soil_m2", 1.00)), 0.05, key=f"geo_m2_t1_{ver}", help="Hệ số điều kiện làm việc m2 của nhà có tương tác nền theo Bảng 14 — TCVN 9362:2012 (nhà khung cứng/lịch sử lún nhỏ lấy 1.0–1.2)."
            )
        with gb5:
            soil.soil_ktc = st.number_input(
                "✍️ Hệ số k_tc", 1.00, 1.20, float(getattr(soil, "soil_ktc", 1.00)), 0.05, key=f"geo_ktc_t1_{ver}", help="Hệ số tin cậy k_tc theo TCVN 9362:2012 §4.6.9: lấy 1.0 khi chỉ tiêu cơ lý c, φ xác định trực tiếp từ thí nghiệm; lấy 1.1 khi tra bảng."
            )

        geo_bearing = calc_bearing_from_geotech(
            soil.soil_layers,
            df_m=soil.foundation_depth_m,
            b_m=soil.assumed_footing_b_m,
            gwl_m=soil.groundwater_depth_m,
            m1=soil.soil_m1,
            m2=soil.soil_m2,
            ktc=soil.soil_ktc,
        )
        soil.soil_bearing_R0_kPa = float(geo_bearing["R_kPa"])
        soil.soil_gamma_avg_kN_m3 = float(geo_bearing["gamma_ii_above"])
        active_memo_md = geo_bearing["memo_md"]
        active_warnings = list(geo_bearing["warnings"])

        # Đồng bộ luôn sức chịu tải cọc theo SPT nếu công trình đang dùng Móng cọc ép
        if soil.foundation_type == "Móng cọc ép":
            conc_p = get_concrete(info.materials.concrete_grade)
            geo_pile = calc_pile_capacity_spt(
                soil.soil_layers,
                df_m=soil.foundation_depth_m,
                pile_len_m=float(getattr(soil, "pile_length_m", 12.0)),
                pile_sec_mm=int(soil.pile_section_mm or 250),
                safety_factor=float(getattr(soil, "pile_safety_factor", 2.5)),
                pile_concrete_Rb_MPa=conc_p.Rb,
                importance_class=info.importance_class,
                pile_rebar_Rsc_MPa=get_rebar(info.materials.main_rebar_grade).Rsc,
            )
            soil.pile_capacity_kN = float(geo_pile["P_design_kN"])

    if abs(float(soil.soil_bearing_R0_kPa) - old_r0) > 0.05 or abs(float(soil.pile_capacity_kN) - old_ptk) > 0.05:
        _invalidate_prelim_cache()

    for w in active_warnings:
        st.warning(f"⚠️ {w}")

    gamma_tb = float(getattr(soil, "soil_gamma_avg_kN_m3", 18.5))
    net_r = round(max(20.0, soil.soil_bearing_R0_kPa - 20.0 * soil.foundation_depth_m), 1)
    gm1, gm2, gm3, gm4 = st.columns(4, gap="small")
    gm1.metric(
        "🤖 Nguồn địa chất",
        "Chọn nhanh" if soil.soil_input_mode == "quick_tcvn" else f"Hồ sơ ({len(soil.soil_layers)} lớp)",
        "Đồng bộ sang Móng",
    )
    gm2.metric("🤖 Cường độ đất nền R", f"{soil.soil_bearing_R0_kPa:.1f} kPa", "TCVN 9362:2012")
    gm3.metric("🤖 Dung trọng γ_tb", f"{gamma_tb:.1f} kN/m³", f"MNN = {float(getattr(soil, 'groundwater_depth_m', 3.0)):.1f} m")
    gm4.metric(
        "🤖 Cường độ tính đổi R_net",
        f"{net_r:.1f} kPa",
        f"Df hiện hành = {soil.foundation_depth_m:.1f} m",
        help="Cường độ đất nền hữu ích (tịnh) sau khi trừ trọng lượng bản thân móng & đất đắp: R_net = max(20, R − 20·Df) theo Mục 4.6.7 TCVN 9362:2012. Xem chi tiết trong mục Thuyết minh & Bảng tra phía trên.",
    )

    if active_memo_md:
        with st.expander("📝 Thuyết minh tính toán cường độ đất nền R từ Hồ sơ địa chất", expanded=False):
            st.markdown(active_memo_md)


def _render_foundation_workspace(
    info: ProjectInfo,
    ver: int,
    fnd_els: List[DetailedPreliminaryElement],
    draft: Dict[str, Tuple[int, int]],
    prev_rev: int,
) -> bool:
    """Khu vực thiết lập Giải pháp Móng, Sơ bộ kích thước Móng & Bản vẽ Mặt bằng Móng 2D (trong Tab Thông số đầu vào)."""
    soil = info.soil
    if not getattr(soil, "soil_layers", None):
        soil.soil_layers = get_default_geotech_layers(soft_soil=(soil.foundation_type == "Móng cọc ép"))

    old_ft = str(soil.foundation_type)
    old_df = float(soil.foundation_depth_m)
    from models.substructure_model import sync_foundation_depth_with_neck
    soil.foundation_depth_m = sync_foundation_depth_with_neck(info)
    old_ptk = float(soil.pile_capacity_kN)
    old_r0 = float(soil.soil_bearing_R0_kPa)

    src_lbl = (
        "⚡ Chọn nhanh (TCVN 9362:2012)"
        if getattr(soil, "soil_input_mode", "quick_tcvn") == "quick_tcvn"
        else f"📑 Hồ sơ địa chất chi tiết ({len(soil.soil_layers)} lớp)"
    )
    render_zone_header(
        "Giải pháp Nền móng, Thông số cọc & Tham số quy đổi từ Địa chất (Tab 1)",
        "mixed",
        f"Nguồn địa chất đang đồng bộ: {src_lbl} • Đổi địa chất tại Tab 1: Thông tin dự án",
    )

    from ui.workflow_ui import inject_workflow_css
    inject_workflow_css()
    if not isinstance(getattr(soil, "foundation_layout", None), dict):
        soil.foundation_layout = {}
    _lay_state = soil.foundation_layout

    f_types = ["Móng đơn", "Móng băng", "Móng cọc ép"]
    c1, c2, c3 = st.columns([1.15, 0.90, 1.15], gap="small")
    with c1:
        soil.foundation_type = st.selectbox(
            "✍️ Giải pháp móng dự kiến",
            f_types,
            index=f_types.index(soil.foundation_type) if soil.foundation_type in f_types else 1,
            key=f"soil_ftype_{ver}", help="Chọn loại móng phù hợp địa chất & tải trọng: Móng đơn (đất tốt, 1–3T), Móng băng (đất trung bình, 3–4T), Móng cọc ép (đất yếu hoặc ≥4T)."
        )
    with c2:
        st.number_input(
            "🤖 Chiều sâu chôn móng Df (m)",
            min_value=0.0,
            max_value=10.0,
            value=float(soil.foundation_depth_m),
            step=0.1,
            disabled=True,
            help="Tự động đồng bộ bằng Chiều dài cổ cột (hoặc sâu đáy hầm) khai báo ở Tab 1 — Thông tin dự án (chỉ đọc).",
            key=f"fnd_df_synced_neck_{ver}_{float(soil.foundation_depth_m):.2f}",
        )

    _is_prelim_suggested = (
        bool(_lay_state.get("prelim_suggested", False))
        and str(_lay_state.get("prelim_suggested_ftype", "")) == str(soil.foundation_type)
    )
    with c3:
        st.markdown("<div style='height: 28px;'></div>", unsafe_allow_html=True)
        st.markdown(
            f'<span class="{"ng-btn-green" if _is_prelim_suggested else "ng-btn-red"}" style="display:none"></span>',
            unsafe_allow_html=True,
        )
        _sug_btn_lbl = (
            "✓ Đã đề xuất sơ bộ theo số tầng"
            if _is_prelim_suggested
            else "● Đề xuất sơ bộ theo số tầng"
        )
        if st.button(
            _sug_btn_lbl,
            key=f"sub_btn_suggest_stories_{ver}",
            width="stretch",
            help="Chưa nhấn (màu đỏ): Bảng sơ bộ móng mặc định rỗng. Nhấn để tự đề xuất kích thước Móng / Số cọc, Giằng móng và Đà kiềng theo Số tầng & Địa chất Tab 1 (chuyển màu xanh).",
        ):
            from ui.components.p1_substructure_tab import suggest_substructure_by_stories
            _sug_res = suggest_substructure_by_stories(info, fnd_els=fnd_els, draft=draft)
            soil.foundation_layout["prelim_suggested"] = True
            soil.foundation_layout["prelim_suggested_ftype"] = str(soil.foundation_type)
            st.session_state[f"sub_fnd_rev_{ver}"] = int(st.session_state.get(f"sub_fnd_rev_{ver}", 0)) + 1
            st.session_state[f"sub_tbl_rev_{ver}"] = int(st.session_state.get(f"sub_tbl_rev_{ver}", 0)) + 1
            if "prelim_reset_rev" in st.session_state:
                st.session_state.prelim_reset_rev = int(st.session_state.prelim_reset_rev) + 1
            st.session_state.pop(f"_sub_fnd_draft_snap_{ver}", None)
            st.session_state[f"_sub_suggest_feedback_{ver}"] = _sug_res
            _invalidate_prelim_cache()
            st.rerun()

    _sug_fb = st.session_state.pop(f"_sub_suggest_feedback_{ver}", None)
    if isinstance(_sug_fb, dict):
        if _sug_fb.get("summary_text"):
            st.success(f"⚡ {_sug_fb['summary_text']}")
        if _sug_fb.get("warning_text"):
            st.warning(f"⚠️ {_sug_fb['warning_text']}")

    is_pile = soil.foundation_type == "Móng cọc ép"
    is_geotech = getattr(soil, "soil_input_mode", "quick_tcvn") == "geotech_report"
    geo_pile_res = None
    geo_bearing_res = None

    if is_geotech:
        geo_bearing_res = calc_bearing_from_geotech(
            soil.soil_layers,
            df_m=soil.foundation_depth_m,
            b_m=float(getattr(soil, "assumed_footing_b_m", 1.4)),
            gwl_m=float(getattr(soil, "groundwater_depth_m", 3.0)),
            m1=float(getattr(soil, "soil_m1", 1.05)),
            m2=float(getattr(soil, "soil_m2", 1.00)),
            ktc=float(getattr(soil, "soil_ktc", 1.00)),
        )
        soil.soil_bearing_R0_kPa = float(geo_bearing_res["R_kPa"])
        soil.soil_gamma_avg_kN_m3 = float(geo_bearing_res["gamma_ii_above"])

    if is_pile:
        p_sec_opts = [200, 250, 300]
        if is_geotech:
            pc1, pc2, pc3 = st.columns(3, gap="small")
            with pc1:
                soil.pile_section_mm = st.selectbox(
                    "✍️ Tiết diện cọc vuông (mm)",
                    p_sec_opts,
                    index=p_sec_opts.index(soil.pile_section_mm) if soil.pile_section_mm in p_sec_opts else 1,
                    key=f"pile_sec_{ver}", help="Kích thước cạnh cọc BTCT đúc sẵn (mm): 200×200 (tải nhẹ), 250×250 (phổ biến nhà phố 3–5T), 300×300 (nhà 5–7T/tải lớn)."
                )
            with pc2:
                soil.pile_length_m = st.number_input(
                    "✍️ Chiều dài cọc dự kiến Lp (m)",
                    min_value=4.0,
                    max_value=40.0,
                    value=float(getattr(soil, "pile_length_m", 12.0)),
                    step=1.0,
                    key=f"geo_pile_len_{ver}", help="Chiều dài cọc ép dự kiến Lp (m) từ mũi đài xuống tầng đất chịu lực (dùng tính sức chịu tải cọc và khối lượng BOQ cọc)."
                )
            with pc3:
                soil.pile_safety_factor = st.number_input(
                    "✍️ Hệ số an toàn tổng FS (TCVN 10304)",
                    min_value=1.6,
                    max_value=3.5,
                    value=float(getattr(soil, "pile_safety_factor", 2.5)),
                    step=0.1,
                    key=f"geo_pile_fs_{ver}", help="Hệ số an toàn tổng FS khi xác định sức chịu tải cho phép của cọc theo TCVN 10304:2025 (thường lấy 2.0 khi có nén tĩnh/ép tải, 2.5–3.0 khi tính theo SPT/CPT)."
                )

            conc_pile = get_concrete(info.materials.concrete_grade)
            geo_pile_res = calc_pile_capacity_spt(
                soil.soil_layers,
                df_m=soil.foundation_depth_m,
                pile_len_m=soil.pile_length_m,
                pile_sec_mm=soil.pile_section_mm,
                safety_factor=soil.pile_safety_factor,
                pile_concrete_Rb_MPa=conc_pile.Rb,
                importance_class=info.importance_class,
                pile_rebar_Rsc_MPa=get_rebar(info.materials.main_rebar_grade).Rsc,
            )
            soil.pile_capacity_kN = float(geo_pile_res["P_design_kN"])
            for w in geo_pile_res["warnings"]:
                st.warning(f"⚠️ {w}")
        else:
            pc1, pc2, pc3, pc_hd = st.columns([0.95, 0.95, 1.35, 0.50], gap="small")
            with pc1:
                soil.pile_section_mm = st.selectbox(
                    "✍️ Cọc vuông (mm)",
                    p_sec_opts,
                    index=p_sec_opts.index(soil.pile_section_mm) if soil.pile_section_mm in p_sec_opts else 1,
                    key=f"pile_sec_{ver}", help="Kích thước cạnh cọc BTCT đúc sẵn (mm) theo TCVN 10304:2025 (250×250 mm là phổ biến nhất cho nhà phố)."
                )
            with pc2:
                soil.pile_length_m = st.number_input(
                    "✍️ Dài cọc Lp (m)",
                    min_value=4.0,
                    max_value=40.0,
                    value=float(getattr(soil, "pile_length_m", 12.0)),
                    step=1.0,
                    key=f"pile_len_q_{ver}", help="Chiều dài cọc ép dự kiến Lp (m) từ mũi đài xuống tầng đất chịu lực theo TCVN 10304:2025."
                )
            with pc3:
                soil.quick_pile_capacity_kN = st.number_input(
                    "✍️ Sức chịu tải 1 cọc P_tk (kN) — TCVN 10304:2025",
                    min_value=150.0,
                    max_value=1200.0,
                    value=float(getattr(soil, "quick_pile_capacity_kN", soil.pile_capacity_kN)),
                    step=25.0,
                    key=f"pile_cap_q_{ver}", help="Sức chịu tải thiết kế P_tk của 1 cọc (kN) theo TCVN 10304:2025; thường bằng P_ép,min / (1.8 ÷ 2.0) và không vượt sức chịu tải vật liệu cọc."
                )
                soil.pile_capacity_kN = float(soil.quick_pile_capacity_kN)
            with pc_hd:
                st.markdown("<div style='height: 28px;'></div>", unsafe_allow_html=True)
                _pop = getattr(st, "popover", None)
                if _pop is not None:
                    with _pop(
                        "📖 HD",
                        help="Hướng dẫn chọn Sức chịu tải thiết kế 1 cọc P_tk theo TCVN 10304:2025",
                        width="stretch",
                    ):
                        _render_tcvn10304_pile_guide(soil.pile_section_mm, soil.quick_pile_capacity_kN)
                elif st.button("📖 HD", key=f"btn_pile_hd_{ver}", width="stretch", help='Thực hiện thao tác: HD.'):
                    st.session_state[f"sh_pile_hd_{ver}"] = not st.session_state.get(f"sh_pile_hd_{ver}", False)

            if getattr(st, "popover", None) is None and st.session_state.get(f"sh_pile_hd_{ver}", False):
                with st.container(border=True):
                    _render_tcvn10304_pile_guide(soil.pile_section_mm, soil.quick_pile_capacity_kN)

    # Hệ Giằng móng theo từng cặp móng & Đà kiềng (cốt ±0.00 / -H_cổ) được cấu hình chi tiết ở khu vực bên dưới
    _tb_before = (bool(getattr(soil, "tie_beam_enabled", True)), int(getattr(soil, "tie_beam_b_mm", 200) or 200), int(getattr(soil, "tie_beam_h_mm", 350) or 350))
    _tb_after = _tb_before

    # Nếu đổi loại móng / Df / P_tk -> làm mới sơ bộ ngay lập tức và GIỮ NGUYÊN TAB MÓNG
    if (
        str(soil.foundation_type) != old_ft
        or abs(float(soil.foundation_depth_m) - old_df) > 0.01
        or abs(float(soil.pile_capacity_kN) - old_ptk) > 0.05
        or abs(float(soil.soil_bearing_R0_kPa) - old_r0) > 0.05
    ):
        _invalidate_prelim_cache()
        if str(soil.foundation_type) != old_ft:
            st.session_state["_p1_force_input_subtab"] = "foundation"
            st.rerun()

    # 4 Metric tổng hợp tham số nền móng đang đồng bộ
    gamma_tb = float(getattr(soil, "soil_gamma_avg_kN_m3", 18.5))
    if is_pile:
        sc1, sc2, sc3, sc4 = st.columns(4, gap="small")
        sc1.metric("🤖 Giải pháp móng", "Móng cọc ép", "TCVN 10304:2025")
        sc2.metric("🤖 P_tk (1 cọc)", f"{soil.pile_capacity_kN:.1f} kN", f"Cọc {soil.pile_section_mm}×{soil.pile_section_mm}")
        sc3.metric("🤖 Tải tối đa 1 cọc (÷1.15)", f"{soil.pile_capacity_kN / 1.15:.1f} kN", "Dùng sơ bộ số cọc")
        if geo_pile_res is not None:
            sc4.metric(
                "🤖 Cực hạn R_c,u (SPT)",
                f"{geo_pile_res['R_cu_kN']:.0f} kN",
                f"Mũi {geo_pile_res['Q_tip_kN']:.0f} + Thành {geo_pile_res['Q_skin_kN']:.0f}",
            )
        else:
            sc4.metric("🤖 Chiều sâu chôn móng", f"Df = {soil.foundation_depth_m:.1f} m", "Nguồn chọn nhanh")
        if geo_pile_res is not None:
            with st.expander("📝 Thuyết minh & Chi tiết tính ma sát thành cọc theo SPT (TCVN 10304:2025)", expanded=False):
                st.markdown(geo_pile_res["memo_md"])
                if geo_pile_res["detail_rows"]:
                    st.dataframe(pd.DataFrame(geo_pile_res["detail_rows"]), width="stretch", hide_index=True)
    else:
        net_r = round(max(20.0, soil.soil_bearing_R0_kPa - 20.0 * soil.foundation_depth_m), 1)
        sc1, sc2, sc3, sc4 = st.columns(4, gap="small")
        sc1.metric("🤖 Giải pháp móng", soil.foundation_type, "TCVN 9362:2012")
        sc2.metric("🤖 Cường độ R (từ Địa chất)", f"{soil.soil_bearing_R0_kPa:.1f} kPa", "TCVN 9362:2012")
        sc3.metric("🤖 TL bản thân móng+đất", f"{20.0 * soil.foundation_depth_m:.1f} kPa", f"γ_tb=20.0 × Df={soil.foundation_depth_m:.1f}m")
        sc4.metric("🤖 Cường độ tính đổi R_net", f"{net_r:.1f} kPa", "R − 20·Df (TCVN 9362)")

    # Bảng chọn Sơ bộ kích thước Móng
    st.divider()
    from ui.components.p1_substructure_tab import render_substructure_tie_plinth_editor

    _fnd_changed_box = [False]

    def _render_foundation_table_inside_part1() -> bool:
        st.markdown(f"**📋 Bảng Sơ bộ Kích thước {soil.foundation_type} ({len(fnd_els)} móng/trục)**")
        _chg = _render_prelim_category_tab(
            "fnd",
            fnd_els,
            draft,
            ver,
            prev_rev,
            foundation_type=soil.foundation_type,
        )
        _fnd_changed_box[0] = bool(_chg)
        return bool(_chg)

    render_substructure_tie_plinth_editor(
        info=info,
        ver=ver,
        fnd_els=fnd_els,
        draft=draft,
        plotly_cfg=_PLOTLY_CFG,
        render_foundation_inputs_cb=_render_foundation_table_inside_part1,
        is_prelim_suggested=_is_prelim_suggested,
    )
    return bool(_fnd_changed_box[0])
