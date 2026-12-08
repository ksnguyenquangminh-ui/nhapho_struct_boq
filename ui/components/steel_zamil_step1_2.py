"""Giao diện Bước 1 (Thông số & Hình học khung vát) và Bước 2 (Tải trọng TCVN 2737:2023) cho Khung Zamil."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from core.steel.zamil_geometry import (
    build_zamil_geometry_summary,
    suggest_preliminary_zamil_sections,
)
from core.steel.zamil_loads import calc_zamil_loads_bundle
from models.project_model import ProjectInfo
from models.steel_zamil_model import (
    CRANE_PRESETS_TON,
    STEEL_GRADE_PRESETS,
    SteelZamilConfig,
)
from ui.components.steel_3d_threejs import render_zamil_3d_viewer
from ui.components.steel_tcvn_guides import render_zamil_tcvn_guide
from ui.components.steel_zamil_plots import (
    plot_zamil_frame_elevation,
    plot_zamil_plan_grid,
    plot_zamil_wind_load_diagram,
)
from ui.ui_helpers import render_zone_header
from utils.steel_calc_notes import build_zamil_load_memo


def render_zamil_step1_geometry(info: ProjectInfo, ver: int) -> None:
    """Bước 1: Khai báo hình học khung Zamil, mác thép TCVN 5575:2024, tiết diện chữ I vát & cầu trục."""
    cfg: SteelZamilConfig = info.steel_zamil

    render_zone_header(
        "1.1. Hình học Tổng thể Khung Zamil & Vật liệu Thép (TCVN 5575:2024)",
        "input",
        "Khai báo khẩu độ nhịp, chiều cao vai cột, độ dốc mái, bước khung dọc nhà, liên kết chân cột và mác thép tổ hợp.",
    )
    render_zamil_tcvn_guide("geometry")
    with st.container(border=True):
        c1, c2, c3, c4 = st.columns(4, gap="medium")
        with c1:
            cfg.num_spans = int(
                st.selectbox(
                    "Số nhịp khung ngang",
                    [1, 2],
                    index=0 if int(cfg.num_spans) == 1 else 1,
                    format_func=lambda x: "1 nhịp (Không cột giữa)" if x == 1 else "2 nhịp (Có cột giữa C2)",
                    key=f"zm_num_spans_{ver}",
                    help="Chọn 1 nhịp thoáng cho nhà xưởng tiêu chuẩn hoặc 2 nhịp có cột giữa cho xưởng rộng 36–60 m.",
                )
            )
        with c2:
            cfg.span_m = float(
                st.number_input(
                    "Khẩu độ mỗi nhịp L (m)",
                    min_value=8.0,
                    max_value=45.0,
                    value=float(cfg.span_m),
                    step=1.0,
                    key=f"zm_span_{ver}",
                    help="Khoảng cách tim-tim giữa hai trục cột chính trong 1 nhịp khung Zamil.",
                )
            )
        with c3:
            cfg.eave_height_m = float(
                st.number_input(
                    "Chiều cao vai cột He (m)",
                    min_value=4.0,
                    max_value=18.0,
                    value=float(cfg.eave_height_m),
                    step=0.5,
                    key=f"zm_he_{ver}",
                    help="Chiều cao từ cốt mặt móng/nền ±0.000 đến đỉnh vai cột biên.",
                )
            )
        with c4:
            cfg.roof_slope_pct = float(
                st.number_input(
                    "Độ dốc mái i (%)",
                    min_value=5.0,
                    max_value=30.0,
                    value=float(cfg.roof_slope_pct),
                    step=1.0,
                    key=f"zm_slope_{ver}",
                    help="Độ dốc 2 mái tôn nhà xưởng (phổ biến 10%–15% để thoát nước tốt và giảm lực đẩy ngang).",
                )
            )

        r2c1, r2c2, r2c3, r2c4 = st.columns(4, gap="medium")
        with r2c1:
            cfg.bay_spacing_m = float(
                st.number_input(
                    "Bước khung dọc B (m)",
                    min_value=4.0,
                    max_value=10.0,
                    value=float(cfg.bay_spacing_m),
                    step=0.5,
                    key=f"zm_bay_{ver}",
                    help="Khoảng cách giữa các khung Zamil liên tiếp dọc theo chiều dài nhà xưởng (phổ biến 6.0–8.0 m).",
                )
            )
        with r2c2:
            cfg.num_bays = int(
                st.number_input(
                    "Số bước gian dọc nhà",
                    min_value=2,
                    max_value=30,
                    value=int(cfg.num_bays),
                    step=1,
                    key=f"zm_nbays_{ver}",
                    help="Tổng số khoang gian dọc theo chiều dài nhà (tổng chiều dài = Số bước gian × Bước khung B).",
                )
            )
        with r2c3:
            base_opts = ["Khớp", "Ngàm"]
            cur_base = cfg.base_support if cfg.base_support in base_opts else "Khớp"
            cfg.base_support = str(
                st.selectbox(
                    "Liên kết chân cột",
                    base_opts,
                    index=base_opts.index(cur_base),
                    key=f"zm_base_{ver}",
                    help="Chân cột Khớp kinh tế cho móng xưởng không cầu trục lớn; chân cột Ngàm giúp giảm mạnh chuyển vị ngang khi nhà cao hoặc có cầu trục ≥ 5T.",
                )
            )
        with r2c4:
            grade_opts = list(STEEL_GRADE_PRESETS.keys())
            cur_grade = cfg.steel_grade if cfg.steel_grade in grade_opts else grade_opts[-1]
            cfg.steel_grade = str(
                st.selectbox(
                    "Mác thép tổ hợp (TCVN 5575:2024)",
                    grade_opts,
                    index=grade_opts.index(cur_grade),
                    key=f"zm_grade_{ver}",
                    help="Chọn mác thép tấm tổ hợp hàn cột/kèo (Q345B/SM490 fy=345 MPa phổ biến nhất cho khung Zamil vượt nhịp).",
                )
            )

    # ==========================================================================
    # 1.2. TIẾT DIỆN CHỮ I TỔ HỢP VÁT & GỢI Ý SƠ BỘ
    # ==========================================================================
    render_zone_header(
        "1.2. Tiết diện Chữ I Tổ hợp hàn vát (Cột biên C1, Kèo nách R1, Kèo giữa R2 & Xà gồ)",
        "mixed",
        "Đặc trưng khung Zamil là tiết diện thay đổi tuyến tính bám theo biểu đồ mô-men uốn (lớn tại nách khung, nhỏ tại chân cột & điểm uốn kèo).",
    )
    with st.container(border=True):
        s_col1, s_col2 = st.columns([2.8, 1.2], gap="medium")
        with s_col1:
            st.caption("Bấm nút gợi ý bên phải để tự động điền tiết diện sơ bộ hợp lý theo nhịp L, chiều cao He và tải cầu trục.")
        with s_col2:
            if st.button(
                "✨ Gợi ý sơ bộ tiết diện Zamil",
                type="secondary",
                width="stretch",
                key=f"zm_auto_prelim_{ver}",
                help="Tự động đề xuất chiều cao tiết diện vát cột/kèo, bề rộng cánh và bề dày bản thép theo kinh nghiệm thiết kế khung tiền chế.",
            ):
                sug = suggest_preliminary_zamil_sections(cfg, info=info)
                for k, v in sug.items():
                    setattr(cfg, k, v)
                st.session_state["_zm_prelim_rev"] = int(st.session_state.get("_zm_prelim_rev", 0)) + 1
                st.rerun()

        prev = int(st.session_state.get("_zm_prelim_rev", 0))
        st.markdown("**Cột biên tổ hợp vát (C1):**")
        c1, c2, c3, c4, c5 = st.columns(5, gap="small")
        cfg.col_h_bot_mm = int(c1.number_input("h chân cột (mm)", 200, 1200, int(cfg.col_h_bot_mm), 25, key=f"zm_chb_{ver}_{prev}", help="Chiều cao tiết diện chữ I tại chân cột biên."))
        cfg.col_h_top_mm = int(c2.number_input("h vai cột (mm)", 250, 1500, int(cfg.col_h_top_mm), 25, key=f"zm_cht_{ver}_{prev}", help="Chiều cao tiết diện chữ I tại đỉnh vai cột (vị trí mô-men lớn nhất)."))
        cfg.col_bf_mm = int(c3.number_input("b cánh cột (mm)", 150, 500, int(cfg.col_bf_mm), 10, key=f"zm_cbf_{ver}_{prev}", help="Bề rộng bản cánh chữ I của cột biên."))
        cfg.col_tw_mm = int(c4.number_input("tw bụng cột (mm)", 5, 20, int(cfg.col_tw_mm), 1, key=f"zm_ctw_{ver}_{prev}", help="Chiều dày bản bụng cột biên (thường 6–10 mm)."))
        cfg.col_tf_mm = int(c5.number_input("tf cánh cột (mm)", 6, 30, int(cfg.col_tf_mm), 1, key=f"zm_ctf_{ver}_{prev}", help="Chiều dày bản cánh cột biên (thường 8–16 mm)."))

        st.markdown("**Kèo mái tổ hợp vát (Đoạn nách R1 & Đoạn giữa/đỉnh R2):**")
        k1, k2, k3, k4, k5, k6 = st.columns(6, gap="small")
        cfg.haunch_len_m = float(k1.number_input("Dài nách (m)", 1.5, 10.0, float(cfg.haunch_len_m), 0.5, key=f"zm_hlen_{ver}_{prev}", help="Chiều dài hình chiếu ngang đoạn kèo vát nách khung (thường 0.15L – 0.20L)."))
        cfg.rafter_h_eave_mm = int(k2.number_input("h đầu nách (mm)", 250, 1500, int(cfg.rafter_h_eave_mm), 25, key=f"zm_rhe_{ver}_{prev}", help="Chiều cao tiết diện kèo tại vị trí liên kết bích đầu với vai cột."))
        cfg.rafter_h_mid_mm = int(k3.number_input("h cuối nách (mm)", 200, 1000, int(cfg.rafter_h_mid_mm), 25, key=f"zm_rhm_{ver}_{prev}", help="Chiều cao tiết diện kèo tại cuối đoạn vát (vùng mô-men nhỏ)."))
        cfg.rafter_h_ridge_mm = int(k4.number_input("h đỉnh mái (mm)", 200, 1000, int(cfg.rafter_h_ridge_mm), 25, key=f"zm_rhr_{ver}_{prev}", help="Chiều cao tiết diện kèo tại đỉnh mái."))
        cfg.rafter_bf_mm = int(k5.number_input("b cánh kèo (mm)", 150, 450, int(cfg.rafter_bf_mm), 10, key=f"zm_rbf_{ver}_{prev}", help="Bề rộng bản cánh kèo mái."))
        cfg.rafter_tf_mm = int(k6.number_input("tf cánh kèo (mm)", 6, 28, int(cfg.rafter_tf_mm), 1, key=f"zm_rtf_{ver}_{prev}", help="Chiều dày bản cánh kèo mái (bản bụng tw giữ đồng bộ bên dưới)."))

        p1, p2, p3, p4 = st.columns(4, gap="small")
        cfg.rafter_tw_mm = int(p1.number_input("tw bụng kèo (mm)", 5, 18, int(cfg.rafter_tw_mm), 1, key=f"zm_rtw_{ver}_{prev}", help="Chiều dày bản bụng kèo mái (thường 5–8 mm)."))
        cfg.purlin_spacing_m = float(p2.number_input("Bước xà gồ mái (m)", 0.8, 2.2, float(cfg.purlin_spacing_m), 0.1, key=f"zm_pspc_{ver}", help="Khoảng cách tim-tim giữa các thanh xà gồ mái (phổ biến 1.2–1.5 m)."))
        purlin_opts = ["Z150x62x20x1.8", "Z175x65x20x2.0", "Z200x72x20x2.0", "Z200x72x20x2.5", "Z250x75x20x2.5", "Z300x80x20x2.5", "C200x65x20x2.0"]
        cur_p = cfg.purlin_profile if cfg.purlin_profile in purlin_opts else purlin_opts[2]
        cfg.purlin_profile = str(p3.selectbox("Tiết diện xà gồ sơ bộ", purlin_opts, index=purlin_opts.index(cur_p), key=f"zm_pprof_{ver}", help="Tiết diện xà gồ chữ Z/C mạ kẽm sơ bộ (sẽ kiểm tra bền & võng ở Bước 4)."))
        if cfg.num_spans == 2:
            cfg.mid_col_h_mm = int(p4.number_input("h cột giữa C2 (mm)", 250, 900, int(cfg.mid_col_h_mm), 25, key=f"zm_mch_{ver}_{prev}", help="Chiều cao tiết diện chữ I đều cho cột giữa C2 (khung 2 nhịp)."))
        else:
            p4.caption("Khung 1 nhịp không bố trí cột giữa.")

    # ==========================================================================
    # 1.3. CẦU TRỤC TRONG NHÀ XƯỞNG (TÙY CHỌN)
    # ==========================================================================
    render_zone_header(
        "1.3. Cầu trục trong Nhà xưởng (Tùy chọn)",
        "input",
        "Bật nếu nhà xưởng có bố trí cầu trục chạy trên vai cột (tự động tính áp lực Dmax, Dmin, lực hãm ngang Tmax & mô-men lệch tâm).",
    )
    with st.container(border=True):
        cfg.crane_enabled = bool(
            st.checkbox(
                "Bố trí Cầu trục trên vai cột",
                value=bool(cfg.crane_enabled),
                key=f"zm_crane_en_{ver}",
                help="Bật để nhập sức nâng cầu trục, cao độ vai cột và khoảng lệch tâm ray.",
            )
        )
        if cfg.crane_enabled:
            cr1, cr2, cr3, cr4 = st.columns(4, gap="medium")
            ton_opts = list(CRANE_PRESETS_TON.keys())
            cur_ton = float(cfg.crane_capacity_ton) if float(cfg.crane_capacity_ton) in ton_opts else 5.0
            new_ton = float(
                cr1.selectbox(
                    "Sức nâng cầu trục Q (Tấn)",
                    ton_opts,
                    index=ton_opts.index(cur_ton),
                    format_func=lambda t: f"{t:.0f} Tấn",
                    key=f"zm_cr_ton_{ver}",
                    help="Sức nâng danh định của cầu trục; thay đổi sẽ cập nhật áp lực bánh xe tiêu chuẩn tương ứng.",
                )
            )
            if abs(new_ton - float(cfg.crane_capacity_ton)) > 1e-6:
                cfg.crane_capacity_ton = new_ton
                pr = CRANE_PRESETS_TON[new_ton]
                cfg.crane_wheel_pmax_k_kN = pr["P_max_k_kN"]
                cfg.crane_wheel_pmin_k_kN = pr["P_min_k_kN"]
                cfg.crane_wheel_base_m = pr["wheel_base_m"]
                st.rerun()

            duty_opts = ["A3 (Nhẹ)", "A5 (Trung bình)", "A6 (Nặng)"]
            cur_duty = cfg.crane_duty_class if cfg.crane_duty_class in duty_opts else duty_opts[1]
            cfg.crane_duty_class = str(cr2.selectbox("Chế độ làm việc", duty_opts, index=duty_opts.index(cur_duty), key=f"zm_cr_duty_{ver}", help="Chế độ làm việc cầu trục theo TCVN 2737:2023 Mục 9 (quyết định hệ số lực hãm ngang)."))
            max_hc = max(3.0, float(cfg.eave_height_m) - 1.2)
            cfg.crane_bracket_height_m = float(cr3.number_input("Cao độ vai cột (m)", 3.0, max_hc, min(float(cfg.crane_bracket_height_m), max_hc), 0.2, key=f"zm_cr_hc_{ver}", help="Cao độ đặt dầm cầu trục trên vai cột (phải thấp hơn vai cột ít nhất 1.2–1.8 m cho khoảng hở cầu trục)."))
            cfg.crane_eccentricity_m = float(cr4.number_input("Độ lệch tâm ray e (m)", 0.25, 1.20, float(cfg.crane_eccentricity_m), 0.05, key=f"zm_cr_ecc_{ver}", help="Khoảng cách từ tim cột biên đến tim ray cầu trục."))

    # ==========================================================================
    # 1.4. KẾT QUẢ HÌNH HỌC, ĐẶC TRƯNG TIẾT DIỆN & HÌNH VẼ TRỰC QUAN
    # ==========================================================================
    geom = build_zamil_geometry_summary(cfg)
    render_zone_header(
        "1.4. Sơ đồ Khung Zamil 2D, Mặt bằng Lưới khung & Đặc trưng Tiết diện chữ I",
        "auto",
        "Cập nhật tức thời theo thông số bạn vừa nhập; dùng trực tiếp làm đầu vào cho Bước 2 (Tải trọng) và Bước 3 (Giải FEM khung vát).",
    )

    k1, k2, k3, k4, k5 = st.columns(5, gap="small")
    k1.metric("Kích thước nhà xưởng", f"{geom['total_width_m']:.1f} × {geom['total_length_m']:.1f} m")
    k2.metric("Diện tích sàn / mái", f"{geom['floor_area_m2']:,.0f} / {geom['roof_area_m2']:,.0f} m²")
    k3.metric("Cao độ đỉnh mái", f"+{geom['ridge_height_m']:.2f} m (α={geom['roof_angle_deg']:.1f}°)")
    k4.metric("Khối lượng 1 khung chính", f"{geom['frame_main_steel_kg']:,.0f} kg")
    k5.metric("Định mức khung chính", f"~{geom['est_main_steel_kg_m2']:.1f} kg/m²")

    t_3d, t_2d, t_plan = st.tabs(["🧊 Mô hình 3D Three.js", "📐 Mặt đứng Khung 2D", "🗺️ Mặt bằng Lưới khung"])
    with t_3d:
        render_zamil_3d_viewer(info, height=480)
    with t_2d:
        st.plotly_chart(plot_zamil_frame_elevation(cfg, geom), width="stretch")
    with t_plan:
        st.plotly_chart(plot_zamil_plan_grid(cfg, geom), width="stretch")

    sec_rows = [
        {
            "Mặt cắt đặc trưng": s.name,
            "Tiết diện (mm)": s.label,
            "A (cm²)": s.area_cm2,
            "Ix (cm⁴)": s.Ix_cm4,
            "Wx (cm³)": s.Wx_cm3,
            "ix (cm)": s.ix_cm,
            "Iy (cm⁴)": s.Iy_cm4,
            "iy (cm)": s.iy_cm,
            "hw/tw": s.slenderness_web,
            "bo/tf": s.slenderness_flange,
            "KL (kg/m)": s.weight_kg_m,
        }
        for s in geom["sections"]
    ]
    st.dataframe(pd.DataFrame(sec_rows), width="stretch", hide_index=True)


def render_zamil_step2_loads(info: ProjectInfo, ver: int) -> None:
    """Bước 2: Tính toán & kiểm soát Tải trọng Nhà xưởng Khung Zamil theo TCVN 2737:2023."""
    cfg: SteelZamilConfig = info.steel_zamil

    render_zone_header(
        "2.1. Thông số Tải trọng Mái, Vách & Tham số Gió Nhà xưởng (TCVN 2737:2023)",
        "input",
        f"Tự động kế thừa địa bàn «{info.location}» (Vùng gió {info.wind_zone}, Địa hình {info.terrain_category}) từ Hồ sơ Dự án Chung.",
    )
    render_zamil_tcvn_guide("loads")
    with st.container(border=True):
        l1, l2, l3, l4 = st.columns(4, gap="medium")
        cfg.roof_dead_kN_m2 = float(
            l1.number_input(
                "Tĩnh tải tôn mái + xà gồ (kN/m²)",
                min_value=0.10, max_value=1.20, value=float(cfg.roof_dead_kN_m2), step=0.05,
                key=f"zm_dl_roof_{ver}",
                help="Trọng lượng tiêu chuẩn tôn mái, bông cách nhiệt, xà gồ Z/C và giằng mái (thường 0.20–0.30 kN/m²; tự trọng kèo chính được cộng tự động riêng).",
            )
        )
        cfg.extra_hang_kN_m2 = float(
            l2.number_input(
                "Tải treo bổ sung MEP/Solar (kN/m²)",
                min_value=0.00, max_value=1.00, value=float(cfg.extra_hang_kN_m2), step=0.05,
                key=f"zm_dl_hang_{ver}",
                help="Tải treo bổ sung hệ thống đèn, ống PCCC, điều hòa hoặc tấm pin năng lượng mặt trời trên mái (tiêu chuẩn kN/m²).",
            )
        )
        cfg.roof_live_kN_m2 = float(
            l3.number_input(
                "Hoạt tải mái sửa chữa (kN/m²)",
                min_value=0.20, max_value=1.50, value=float(cfg.roof_live_kN_m2), step=0.05,
                key=f"zm_ll_roof_{ver}",
                help="Theo TCVN 2737:2023 Bảng 4: mái tôn không sử dụng lấy 0.30 kN/m² (hệ số vượt tải γf = 1.30).",
            )
        )
        cfg.wall_dead_kN_m2 = float(
            l4.number_input(
                "Tĩnh tải tôn vách + xà gồ (kN/m²)",
                min_value=0.00, max_value=0.80, value=float(cfg.wall_dead_kN_m2), step=0.05,
                key=f"zm_dl_wall_{ver}",
                help="Trọng lượng tiêu chuẩn tôn bao che và xà gồ vách truyền dọc cột biên.",
            )
        )

        w1, w2, w3, w4 = st.columns(4, gap="medium")
        wz_opts = ["I", "II", "III", "IV", "V"]
        cur_wz = str(info.wind_zone) if str(info.wind_zone) in wz_opts else "II"
        info.wind_zone = str(w1.selectbox("Vùng áp lực gió (TCVN 2737)", wz_opts, index=wz_opts.index(cur_wz), key=f"zm_wzone_{ver}", help="Phân vùng áp lực gió cơ sở W0 theo TCVN 2737:2023 (đồng bộ với Hồ sơ Dự án)."))
        tr_opts = ["A", "B", "C"]
        cur_tr = str(info.terrain_category) if str(info.terrain_category) in tr_opts else "B"
        info.terrain_category = str(w2.selectbox("Dạng địa hình gió", tr_opts, index=tr_opts.index(cur_tr), key=f"zm_terrain_{ver}", help="A: trống trải/ven biển; B: khu công nghiệp/ngoại ô; C: đô thị dày đặc."))
        cfg.wind_gust_Gf = float(w3.number_input("Hệ số giật gió Gf", 0.85, 1.10, float(cfg.wind_gust_Gf), 0.05, key=f"zm_gf_{ver}", help="Hệ số hiệu ứng giật gió Gf theo TCVN 2737:2023 §10.2.7 (nhà thấp tầng cứng lấy 0.85)."))
        cfg.wind_cpi_pos = float(w4.number_input("Áp lực trong Cpi (+)", 0.00, 0.50, float(cfg.wind_cpi_pos), 0.05, key=f"zm_cpip_{ver}", help="Hệ số áp lực trong dương Cpi theo TCVN 2737:2023 §F.14 (thường +0.20 gây bốc mái bất lợi nhất)."))

    loads = calc_zamil_loads_bundle(info, cfg)
    wm = loads["wind_meta"]
    dl = loads["dead_load"]
    ll = loads["live_load"]

    render_zone_header(
        "2.2. Tổng hợp Tải trọng trên 1 Khung điển hình (B = " + f"{loads['bay_spacing_m']:.1f} m)",
        "auto",
        "Đầy đủ tải tiêu chuẩn (SLS) và tải tính toán (ULS) sẵn sàng gán vào bài toán FEM khung vát ở Bước 3.",
    )
    m1, m2, m3, m4 = st.columns(4, gap="small")
    m1.metric("Tĩnh tải mái ULS (DL)", f"{dl['q_roof_d_kN_m']:.2f} kN/m", f"TC: {dl['q_roof_k_kN_m']:.2f} kN/m (γf={dl['gamma_f']})")
    m2.metric("Hoạt tải mái ULS (LL)", f"{ll['q_roof_d_kN_m']:.2f} kN/m", f"TC: {ll['q_roof_k_kN_m']:.2f} kN/m (γf={ll['gamma_f']})")
    m3.metric("Gió cơ sở W(ze) ULS", f"{wm['w_base_d_kN_m2']:.3f} kN/m²", f"W0={wm['W0_daN_m2']:.0f} daN/m² • k({wm['ze_m']}m)={wm['k_ze']}")
    w_up_h = loads["wind_cases"][0]["q_d_kN_m"]["roof_H"]
    m4.metric("Lực bốc mái H (ULS)", f"{w_up_h:+.2f} kN/m", f"Cpe={wm['c_pe_H_suction']:+.2f}, Cpi={cfg.wind_cpi_pos:+.2f}")

    # Bảng tổng hợp các trường hợp Gió Cpe/Cpi
    wind_rows = []
    for wc in loads["wind_cases"]:
        wind_rows.append(
            {
                "Mã gió": wc["case_code"],
                "Trường hợp gió": wc["title"],
                "C_net D / E": f"{wc['c_net']['wall_D']:+.2f} / {wc['c_net']['wall_E']:+.2f}",
                "C_net Mái H / J": f"{wc['c_net']['roof_H']:+.2f} / {wc['c_net']['roof_J']:+.2f}",
                "Tường D (kN/m)": f"{wc['q_d_kN_m']['wall_D']:+.2f}",
                "Tường E (kN/m)": f"{wc['q_d_kN_m']['wall_E']:+.2f}",
                "Mái H (kN/m)": f"{wc['q_d_kN_m']['roof_H']:+.2f}",
                "Mái J (kN/m)": f"{wc['q_d_kN_m']['roof_J']:+.2f}",
            }
        )
    st.dataframe(pd.DataFrame(wind_rows), width="stretch", hide_index=True)

    # Chọn trường hợp gió hiển thị trên biểu đồ trực quan
    case_idx = int(
        st.radio(
            "Xem sơ đồ mũi tên tải trọng gió trên khung:",
            [0, 1],
            format_func=lambda i: loads["wind_cases"][i]["title"],
            horizontal=True,
            key=f"zm_wind_plot_sel_{ver}",
            help="Chuyển đổi giữa 2 trường hợp gió ngang bất lợi nhất (Gió bốc mái Cpi=+0.2 và Gió hút trong nhà Cpi=-0.3).",
        )
    )
    st.plotly_chart(plot_zamil_wind_load_diagram(loads, case_index=case_idx), width="stretch")

    # Tải cầu trục (nếu bật)
    cr = loads["crane"]
    if cr["enabled"]:
        st.markdown(f"**Tải trọng Cầu trục {cr['capacity_ton']:.0f} Tấn ({cr['duty_class']}) tại cao độ vai cột +{cr['bracket_height_m']:.2f} m:**")
        st.dataframe(
            pd.DataFrame(
                [
                    {
                        "Thông số": "Áp lực đứng Dmax (bên xe con sát biên)",
                        "Tiêu chuẩn (SLS)": f"{cr['D_max_k_kN']:.2f} kN",
                        "Tính toán (ULS, γf=1.2)": f"{cr['D_max_d_kN']:.2f} kN",
                        "Mô-men lệch tâm (e=" + f"{cr['eccentricity_m']}m)": f"{cr['M_ecc_max_d_kNm']:.2f} kN·m",
                    },
                    {
                        "Thông số": "Áp lực đứng Dmin (bên cột đối diện)",
                        "Tiêu chuẩn (SLS)": f"{cr['D_min_k_kN']:.2f} kN",
                        "Tính toán (ULS, γf=1.2)": f"{cr['D_min_d_kN']:.2f} kN",
                        "Mô-men lệch tâm (e=" + f"{cr['eccentricity_m']}m)": f"{cr['M_ecc_min_d_kNm']:.2f} kN·m",
                    },
                    {
                        "Thông số": "Lực hãm ngang Tmax (tại đỉnh ray)",
                        "Tiêu chuẩn (SLS)": f"{cr['T_max_k_kN']:.2f} kN",
                        "Tính toán (ULS, γf=1.2)": f"{cr['T_max_d_kN']:.2f} kN",
                        "Mô-men lệch tâm (e=" + f"{cr['eccentricity_m']}m)": "—",
                    },
                ]
            ),
            width="stretch",
            hide_index=True,
        )

    # Bảng tổ hợp tải trọng ULS & SLS sẵn sàng cho Bước 3
    with st.expander("📝 Thuyết minh tính toán chi tiết Tải trọng & Gió Khung Zamil (TCVN 2737:2023)", expanded=False):
        st.markdown(build_zamil_load_memo(info, loads))

    with st.expander(f"📋 Danh mục {len(loads['combinations'])} Tổ hợp Tải trọng ULS & SLS chuẩn bị cho Bước 3 (TCVN 2737:2023)", expanded=False):
        st.dataframe(
            pd.DataFrame(
                [
                    {"Mã tổ hợp": c["code"], "TTGH": c["state"], "Công thức & Mục đích kiểm tra": c["desc"]}
                    for c in loads["combinations"]
                ]
            ),
            width="stretch",
            hide_index=True,
        )
