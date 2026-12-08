"""Giao diện Bước 1 (Hình học, Thép hình & Sàn Deck) và Bước 2 (Tải trọng Tầng & Gió TCVN 2737:2023) cho Nhà phố Khung thép."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from core.steel.townhouse_geometry import (
    build_steel_townhouse_geometry,
    suggest_preliminary_steel_townhouse_sections,
)
from core.steel.townhouse_loads import calc_steel_townhouse_loads
from models.project_model import ProjectInfo
from models.steel_townhouse_model import (
    BEAM_PROFILE_OPTIONS,
    COLUMN_PROFILE_OPTIONS,
    DECK_PROFILE_CATALOG,
    SteelTownhouseConfig,
)
from models.steel_zamil_model import STEEL_GRADE_PRESETS
from ui.components.steel_3d_threejs import render_steel_townhouse_3d_viewer
from ui.components.steel_tcvn_guides import render_steel_townhouse_tcvn_guide
from ui.components.steel_townhouse_plots import (
    plot_steel_townhouse_elevation,
    plot_steel_townhouse_plan,
    plot_steel_townhouse_wind_profile,
)
from ui.components.steel_townhouse_advanced_ui import render_townhouse_openings_inputs, render_townhouse_seismic_vib_inputs
from ui.ui_helpers import render_zone_header
from utils.steel_calc_notes import build_steel_townhouse_load_memo


def render_steel_townhouse_step1_geometry(info: ProjectInfo, ver: int) -> None:
    """Bước 1: Hình học lưới khung nhiều tầng, chọn thép hình H/I/SHS & cấu tạo Sàn Deck liên hợp."""
    cfg: SteelTownhouseConfig = info.steel_townhouse

    render_zone_header(
        "1.1. Quy mô Tầng, Lưới trục & Vật liệu Khung thép Nhà phố (TCVN 5575:2024)",
        "input",
        "Khai báo số tầng nổi (2–7 tầng), mặt tiền X, bước cột dọc Y, độ vươn ban công, liên kết chân cột và mác thép hình.",
    )
    render_steel_townhouse_tcvn_guide("geometry")
    with st.container(border=True):
        c1, c2, c3, c4 = st.columns(4, gap="medium")
        cfg.num_stories = int(c1.number_input("Số tầng nổi (2–7)", 2, 7, int(cfg.num_stories), 1, key=f"st_nst_{ver}", help="Số tầng nổi của nhà phố khung thép (gồm cả tầng mái/sân thượng)."))
        cfg.story_h1_m = float(c2.number_input("Cao Tầng 1 (m)", 2.8, 5.5, float(cfg.story_h1_m), 0.1, key=f"st_h1_{ver}", help="Chiều cao thông tầng từ cốt ±0.000 đến mặt sàn Tầng 2."))
        cfg.story_htyp_m = float(c3.number_input("Cao Tầng điển hình (m)", 2.8, 4.5, float(cfg.story_htyp_m), 0.1, key=f"st_ht_{ver}", help="Chiều cao trung bình các tầng phía trên Tầng 1."))
        cfg.balcony_front_m = float(c4.number_input("Vươn ban công mặt tiền (m)", 0.0, 2.0, float(cfg.balcony_front_m), 0.1, key=f"st_bal_{ver}", help="Độ vươn dầm công-xôn mặt tiền từ Tầng 2 trở lên (nhập 0 nếu không ban công)."))

        r2c1, r2c2, r2c3, r2c4 = st.columns(4, gap="medium")
        cfg.width_x_m = float(r2c1.number_input("Mặt tiền ngang X (m)", 3.5, 14.0, float(cfg.width_x_m), 0.5, key=f"st_wx_{ver}", help="Tổng chiều rộng mặt tiền nhà phố theo phương X."))
        cfg.num_bays_x = int(r2c2.selectbox("Số nhịp ngang X", [1, 2], index=0 if int(cfg.num_bays_x) == 1 else 1, format_func=lambda n: "1 nhịp (không cột giữa)" if n == 1 else "2 nhịp (có cột trục giữa)", key=f"st_nbx_{ver}", help="Nhà phố rộng ≤ 7m thường chọn 1 nhịp; nhà rộng 8–14m nên chia 2 nhịp."))
        cfg.bay_y_m = float(r2c3.number_input("Bước cột dọc Y (m)", 3.0, 7.5, float(cfg.bay_y_m), 0.5, key=f"st_by_{ver}", help="Khoảng cách tim-tim giữa hai trục khung ngang dọc theo chiều sâu nhà."))
        cfg.num_bays_y = int(r2c4.number_input("Số gian dọc Y", 1, 8, int(cfg.num_bays_y), 1, key=f"st_nby_{ver}", help="Số bước gian dọc theo chiều sâu nhà (tổng sâu = Số gian × Bước cột Y)."))

        r3c1, r3c2 = st.columns(2, gap="medium")
        base_opts = ["Ngàm", "Khớp"]
        cur_b = cfg.base_support if cfg.base_support in base_opts else "Ngàm"
        cfg.base_support = str(r3c1.selectbox("Liên kết chân cột", base_opts, index=base_opts.index(cur_b), key=f"st_base_{ver}", help="Nhà phố khung thép nhiều tầng khuyến nghị chọn «Ngàm» để kiểm soát tốt chuyển vị ngang H/300."))
        grade_opts = list(STEEL_GRADE_PRESETS.keys())
        cur_g = cfg.steel_grade if cfg.steel_grade in grade_opts else grade_opts[-1]
        cfg.steel_grade = str(r3c2.selectbox("Mác thép kết cấu (TCVN 5575:2024)", grade_opts, index=grade_opts.index(cur_g), key=f"st_grade_{ver}", help="Chọn mác thép hình H/I/SHS (Q345B/SM490 giúp tiết diện gọn và giảm khối lượng thép)."))

    # ==========================================================================
    # 1.2. TIẾT DIỆN THÉP HÌNH H/I/SHS & CẤU TẠO SÀN DECK LIÊN HỢP
    # ==========================================================================
    render_zone_header(
        "1.2. Chọn Tiết diện Thép hình (Cột, Dầm chính, Dầm dọc, Dầm phụ) & Sàn Deck",
        "mixed",
        "Bấm gợi ý sơ bộ để tự động chọn tiết diện thép hình và chiều dày sàn Deck hợp lý theo số tầng & nhịp.",
    )
    with st.container(border=True):
        s1, s2 = st.columns([2.8, 1.2], gap="medium")
        with s1:
            st.caption("Hệ sàn Deck gác vuông góc lên dầm chính X và dầm phụ Deck để giữ nhịp tôn sóng $L_d \\le 2.5$–$2.8\\text{ m}$ không cần chống tạm.")
        with s2:
            if st.button(
                "✨ Gợi ý sơ bộ Thép hình & Sàn Deck",
                type="secondary",
                width="stretch",
                key=f"st_auto_prelim_{ver}",
                help="Tự động đề xuất tiết diện cột H, dầm I, số dầm phụ và chiều dày sàn Deck phù hợp với quy mô nhà phố.",
            ):
                sug = suggest_preliminary_steel_townhouse_sections(cfg)
                for k, v in sug.items():
                    setattr(cfg, k, v)
                st.session_state["_st_prelim_rev"] = int(st.session_state.get("_st_prelim_rev", 0)) + 1
                st.rerun()

        prev = int(st.session_state.get("_st_prelim_rev", 0))
        p1, p2, p3, p4, p5 = st.columns(5, gap="small")
        cur_col = cfg.col_profile if cfg.col_profile in COLUMN_PROFILE_OPTIONS else COLUMN_PROFILE_OPTIONS[1]
        cfg.col_profile = str(p1.selectbox("Cột thép chính", COLUMN_PROFILE_OPTIONS, index=COLUMN_PROFILE_OPTIONS.index(cur_col), key=f"st_colp_{ver}_{prev}", help="Tiết diện cột thép hình H hoặc thép hộp vuông SHS."))
        cur_mb = cfg.main_beam_profile if cfg.main_beam_profile in BEAM_PROFILE_OPTIONS else BEAM_PROFILE_OPTIONS[2]
        cfg.main_beam_profile = str(p2.selectbox("Dầm chính X", BEAM_PROFILE_OPTIONS, index=BEAM_PROFILE_OPTIONS.index(cur_mb), key=f"st_mbp_{ver}_{prev}", help="Tiết diện dầm khung ngang phương X chịu tải chính từ sàn Deck & dầm phụ."))
        cur_tb = cfg.tie_beam_profile if cfg.tie_beam_profile in BEAM_PROFILE_OPTIONS else BEAM_PROFILE_OPTIONS[1]
        cfg.tie_beam_profile = str(p3.selectbox("Dầm dọc Y", BEAM_PROFILE_OPTIONS, index=BEAM_PROFILE_OPTIONS.index(cur_tb), key=f"st_tbp_{ver}_{prev}", help="Tiết diện dầm giằng dọc biên theo phương Y đỡ tường bao ngoài."))
        cur_sb = cfg.sec_beam_profile if cfg.sec_beam_profile in BEAM_PROFILE_OPTIONS else BEAM_PROFILE_OPTIONS[0]
        cfg.sec_beam_profile = str(p4.selectbox("Dầm phụ Deck", BEAM_PROFILE_OPTIONS, index=BEAM_PROFILE_OPTIONS.index(cur_sb), key=f"st_sbp_{ver}_{prev}", help="Tiết diện dầm phụ chia nhỏ nhịp làm việc của tôn sàn Deck."))
        cfg.sec_beam_count_per_bay = int(p5.selectbox("Số dầm phụ / gian Y", [0, 1, 2], index=min(2, max(0, int(cfg.sec_beam_count_per_bay))), key=f"st_sbcnt_{ver}_{prev}", help="1 dầm phụ chia đôi bước cột Y; 2 dầm phụ chia làm 3 nhịp Deck ngắn."))

        st.markdown("**Cấu tạo Sàn Deck liên hợp (Tôn sóng mạ kẽm + Bê tông + Đinh Stud):**")
        d1, d2, d3, d4, d5 = st.columns(5, gap="small")
        dk_opts = list(DECK_PROFILE_CATALOG.keys())
        cur_dk = cfg.deck_profile if cfg.deck_profile in dk_opts else dk_opts[0]
        cfg.deck_profile = str(d1.selectbox("Biên dạng tôn Deck", dk_opts, index=dk_opts.index(cur_dk), key=f"st_dkp_{ver}_{prev}", help="Chọn biên dạng sóng tôn Deck phổ biến H50W1000 hoặc H75W900."))
        t_opts = [0.75, 0.95, 1.15]
        cur_dt = float(cfg.deck_thick_mm) if float(cfg.deck_thick_mm) in t_opts else 0.95
        cfg.deck_thick_mm = float(d2.selectbox("Dày tôn Deck (mm)", t_opts, index=t_opts.index(cur_dt), key=f"st_dkt_{ver}_{prev}", help="Chiều dày tôn mạ kẽm sàn Deck (phổ biến 0.95 mm cho nhịp Deck 2.0–2.6 m)."))
        cfg.slab_total_h_mm = int(d3.number_input("Tổng dày sàn h (mm)", 100, 180, int(cfg.slab_total_h_mm), 10, key=f"st_slh_{ver}_{prev}", help="Tổng chiều dày từ đáy sóng tôn Deck đến mặt trên lớp bê tông sàn (tối thiểu h_sóng + 50mm)."))
        conc_opts = ["B20", "B25", "B30"]
        cur_c = cfg.concrete_grade if cfg.concrete_grade in conc_opts else "B25"
        cfg.concrete_grade = str(d4.selectbox("Bê tông sàn Deck", conc_opts, index=conc_opts.index(cur_c), key=f"st_conc_{ver}", help="Cấp độ bền bê tông đổ trên sàn Deck theo TCVN 5574:2018."))
        cfg.is_composite = bool(d5.checkbox("Liên hợp đinh Stud", value=bool(cfg.is_composite), key=f"st_comp_{ver}", help="Bật để bố trí đinh chống cắt Stud Ø19 hàn trên cánh trên dầm thép tạo dầm liên hợp thép–bê tông."))

    # ==========================================================================
    # 1.3. HÌNH VẼ MẶT ĐỨNG, MẶT BẰNG & ĐẶC TRƯNG THÉP HÌNH
    # ==========================================================================
    geom = build_steel_townhouse_geometry(cfg)
    render_zone_header(
        "1.3. Sơ đồ Mặt đứng Khung thép, Mặt bằng Dầm Sàn Deck & Đặc trưng Tiết diện",
        "auto",
        "Tự động tính nhịp sàn Deck, thể tích bê tông trừ sóng tôn và khái toán sơ bộ định mức thép hình toàn nhà.",
    )
    k1, k2, k3, k4, k5 = st.columns(5, gap="small")
    k1.metric("Quy mô nhà phố", f"{geom['width_x_m']:.1f}×{geom['total_length_y_m']:.1f} m", f"{geom['num_stories']} tầng (H={geom['total_height_m']:.1f} m)")
    k2.metric("Tổng DT sàn Deck", f"{geom['total_floor_area_m2']:,.1f} m²", f"BT thực: {geom['est_deck_conc_m3']:.1f} m³")
    k3.metric("Nhịp làm việc Deck", f"{geom['deck_span_m']:.2f} m", f"Dày TB BT: {geom['conc_eff_h_mm']:.0f} mm")
    k4.metric("Khối lượng thép sơ bộ", f"{geom['est_steel_ton']:.2f} tấn", f"{geom['est_steel_total_kg']:,.0f} kg")
    k5.metric("Định mức thép khung", f"~{geom['est_steel_kg_m2']:.1f} kg/m²", f"{geom['n_cols_plan']} cột {cfg.col_profile}")

    render_townhouse_openings_inputs(cfg, ver)

    t_3d, t_2d, t_plan = st.tabs(["🧊 Mô hình 3D Three.js", "📐 Mặt đứng Khung 2D", "🗺️ Mặt bằng Sàn Deck"])
    with t_3d:
        render_steel_townhouse_3d_viewer(info, height=480)
    with t_2d:
        st.plotly_chart(plot_steel_townhouse_elevation(cfg, geom), width="stretch")
    with t_plan:
        st.plotly_chart(plot_steel_townhouse_plan(cfg, geom), width="stretch")

    st.dataframe(
        pd.DataFrame(
            [
                {
                    "Cấu kiện": s.name,
                    "h×bf×tw×tf (mm)": f"{s.h_mm:.0f}×{s.bf_mm:.0f}×{s.tw_mm}×{s.tf_mm}",
                    "A (cm²)": s.area_cm2,
                    "Ix (cm⁴)": s.Ix_cm4,
                    "Wx (cm³)": s.Wx_cm3,
                    "ix (cm)": s.ix_cm,
                    "Iy (cm⁴)": s.Iy_cm4,
                    "iy (cm)": s.iy_cm,
                    "KL (kg/m)": s.weight_kg_m,
                }
                for s in geom["sections"]
            ]
        ),
        width="stretch",
        hide_index=True,
    )


def render_steel_townhouse_step2_loads(info: ProjectInfo, ver: int) -> None:
    """Bước 2: Tải trọng Sàn Deck, Tường nhẹ, Hoạt tải tầng & Tải gió 2 phương X–Y (TCVN 2737:2023)."""
    cfg: SteelTownhouseConfig = info.steel_townhouse

    render_zone_header(
        "2.1. Thông số Tải trọng Sàn Deck, Tường bao & Vùng gió (TCVN 2737:2023)",
        "input",
        f"Đồng bộ địa bàn «{info.location}» (Vùng gió {info.wind_zone}, Địa hình {info.terrain_category}) từ Hồ sơ Dự án Chung.",
    )
    render_steel_townhouse_tcvn_guide("loads")
    with st.container(border=True):
        c1, c2, c3, c4 = st.columns(4, gap="medium")
        cfg.finish_dead_kN_m2 = float(c1.number_input("Hoàn thiện + trần MEP (kN/m²)", 0.4, 3.0, float(cfg.finish_dead_kN_m2), 0.1, key=f"st_fin_{ver}", help="Tĩnh tải tiêu chuẩn lớp vữa lót, gạch lát, trần thạch cao và hệ thống MEP."))
        cfg.partition_eq_kN_m2 = float(c2.number_input("Tường ngăn quy đổi (kN/m²)", 0.0, 2.5, float(cfg.partition_eq_kN_m2), 0.1, key=f"st_part_{ver}", help="Tải trọng tiêu chuẩn tường ngăn phòng (gạch nhẹ AAC/vách thạch cao) quy đổi đều trên sàn."))
        cfg.ext_wall_kN_m = float(c3.number_input("Tường bao ngoài (kN/m)", 0.0, 12.0, float(cfg.ext_wall_kN_m), 0.5, key=f"st_ewall_{ver}", help="Tải trọng tiêu chuẩn tường bao gạch nhẹ/panel/vách kính truyền lên dầm dọc biên."))
        cfg.live_floor_kN_m2 = float(c4.number_input("Hoạt tải sàn tầng (kN/m²)", 1.5, 5.0, float(cfg.live_floor_kN_m2), 0.25, key=f"st_llf_{ver}", help="Hoạt tải tiêu chuẩn sàn ở (1.5–2.0 kN/m²) hoặc văn phòng (2.0–3.0 kN/m²) theo TCVN 2737:2023."))

        w1, w2, w3, w4 = st.columns(4, gap="medium")
        cfg.live_roof_kN_m2 = float(w1.number_input("Hoạt tải sàn mái (kN/m²)", 0.3, 3.0, float(cfg.live_roof_kN_m2), 0.25, key=f"st_llr_{ver}", help="Hoạt tải tiêu chuẩn sàn mái không sử dụng (0.3–0.75 kN/m²) hoặc sân thượng có người (1.5–2.0 kN/m²)."))
        wz_opts = ["I", "II", "III", "IV", "V"]
        cur_wz = str(info.wind_zone) if str(info.wind_zone) in wz_opts else "II"
        info.wind_zone = str(w2.selectbox("Vùng áp lực gió (TCVN 2737)", wz_opts, index=wz_opts.index(cur_wz), key=f"st_wzone_{ver}", help="Phân vùng áp lực gió cơ sở W0 theo TCVN 2737:2023."))
        tr_opts = ["A", "B", "C"]
        cur_tr = str(info.terrain_category) if str(info.terrain_category) in tr_opts else "C"
        info.terrain_category = str(w3.selectbox("Dạng địa hình gió", tr_opts, index=tr_opts.index(cur_tr), key=f"st_terrain_{ver}", help="C: đô thị nhà phố dày đặc; B: ngoại ô/khu dân cư thưa; A: ven biển trống trải."))
        cfg.wind_gust_Gf = float(w4.number_input("Hệ số giật gió Gf", 0.85, 1.50, min(1.50, max(0.85, float(cfg.wind_gust_Gf))), 0.05, key=f"st_gf_{ver}", help="Hệ số hiệu ứng giật gió Gf theo TCVN 2737:2023 §10.2.7."))

    loads = calc_steel_townhouse_loads(info, cfg)
    dk = loads["deck_loads"]
    bl = loads["beam_line_loads"]
    wm = loads["wind_meta"]

    render_zone_header(
        "2.2. Tổng hợp Tải trọng Sàn Deck, Dầm & Lực gió 2 phương X–Y",
        "auto",
        "Sẵn sàng truyền toàn bộ tải tầng & 10 tổ hợp ULS/SLS sang bộ giải FEM 2 phương ở Bước 3.",
    )
    m1, m2, m3, m4 = st.columns(4, gap="small")
    m1.metric("Tĩnh tải sàn Deck (ULS)", f"{dk['dl_typ_d_kN_m2']:.2f} kN/m²", f"TC: {dk['dl_typ_k_kN_m2']:.2f} kN/m²")
    m2.metric("Tải thi công BT ướt (ULS)", f"{dk['q_wet_d_kN_m2']:.2f} kN/m²", f"TC: {dk['q_wet_k_kN_m2']:.2f} kN/m²")
    m3.metric("Dầm chính X điển hình (ULS)", f"{bl['q_mb_dl_typ_d'] + bl['q_mb_ll_typ_d']:.2f} kN/m", f"DL={bl['q_mb_dl_typ_d']:.2f} + LL={bl['q_mb_ll_typ_d']:.2f}")
    m4.metric("Tổng lực cắt đáy Gió X / Y", f"{wm['base_shear_x_d_kN']:.1f} / {wm['base_shear_y_d_kN']:.1f} kN", f"W0={wm['W0_daN_m2']:.0f} daN/m²")

    st.plotly_chart(plot_steel_townhouse_wind_profile(loads), width="stretch")

    render_townhouse_seismic_vib_inputs(cfg, ver)

    st.markdown("**Bảng 2.1. Tải trọng Gió từng tầng theo 2 phương X & Y (TCVN 2737:2023):**")
    st.dataframe(
        pd.DataFrame(
            [
                {
                    "Tầng": r["story_name"],
                    "Cao độ z (m)": r["z_top_m"],
                    "Chiều cao truyền tải (m)": r["h_trib_m"],
                    "k(ze) X": r["k_ze_x"],
                    "Tổng Gió X ULS (kN)": r["Fx_total_d_kN"],
                    "Gió X / 1 khung (kN)": r["Fx_frame_d_kN"],
                    "Tổng Gió Y ULS (kN)": r["Fy_total_d_kN"],
                    "Gió Y / 1 khung (kN)": r["Fy_frame_d_kN"],
                }
                for r in loads["story_wind_rows"]
            ]
        ),
        width="stretch",
        hide_index=True,
    )

    with st.expander("📝 Thuyết minh tính toán chi tiết Tải trọng Sàn Deck & Gió 2 phương (TCVN 2737:2023)", expanded=False):
        st.markdown(build_steel_townhouse_load_memo(info, loads))

    with st.expander(f"📋 Danh mục {len(loads['combinations'])} Tổ hợp Tải trọng ULS & SLS cho Bước 3", expanded=False):
        st.dataframe(
            pd.DataFrame([{"Mã tổ hợp": c["code"], "TTGH": c["state"], "Công thức & Mục đích": c["desc"]} for c in loads["combinations"]]),
            width="stretch",
            hide_index=True,
        )
