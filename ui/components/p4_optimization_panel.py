"""Giao diện Bước 4: Tối ưu Tiết diện 2 chiều (VE), Móng lệch tâm giáp ranh, Lõi nút DCM thực tế, Ban công & Lỗ mở sàn."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from core.design.structural_optimization_suite import (
    analyze_two_way_value_engineering,
    check_and_design_combined_footing,
    check_beam_column_joint_dcm_actual,
    check_cantilever_long_term_deflection,
    design_boundary_strap_beam,
    design_slab_opening_trimmer_rebar,
)
from models.project_model import ProjectInfo
from models.result_model import ProjectResults


def render_step4_optimization_and_special_checks(
    info: ProjectInfo,
    results: ProjectResults,
    ver: int,
) -> None:
    """Hiển thị 4 mô-đun tối ưu hóa & kiểm tra đặc thù nhà phố ngay cuối Bước 4."""
    if not (results.beam_results or results.column_results or results.foundation_results):
        return

    with st.expander(
        "🛠️ Tối ưu Kết cấu Thực chiến (Value Engineering 2 chiều • Móng giáp ranh • Lõi nút DCM thực tế • Ban công & Lỗ mở)",
        expanded=False,
    ):
        t1, t2, t3, t4 = st.tabs(
            [
                "💎 1. Tối ưu Tiết diện (VE)",
                "🧱 2. Móng giáp ranh (Giằng/Hợp khối)",
                "🔩 3. Lõi nút khung & DCM thực tế",
                "📐 4. Ban công dài hạn & Lỗ mở sàn",
            ]
        )

        # --- TAB 1: Tối ưu hóa tiết diện 2 chiều ---
        with t1:
            ve = analyze_two_way_value_engineering(info, results)
            m1, m2, m3 = st.columns(3)
            m1.metric("⚠️ Cấu kiện cần tăng (Thiếu/μ cao)", f"{len(ve['under_designed_rows'])} CK")
            m2.metric("💎 Cấu kiện có thể tinh gọn (Dư)", f"{len(ve['over_designed_rows'])} CK")
            m3.metric(
                "💰 Tiết kiệm dự kiến (BT + VK)",
                f"{ve['estimated_savings_vnd']:,.0f} đ",
                f"BT {ve['total_concrete_saved_m3']:.2f} m³ | VK {ve['total_formwork_saved_m2']:.1f} m²",
            )
            if ve["under_designed_rows"]:
                st.markdown("##### ⚠️ Nhóm cần tăng cường tiết diện")
                st.dataframe(pd.DataFrame(ve["under_designed_rows"]), width="stretch", hide_index=True)
            if ve["over_designed_rows"]:
                st.markdown("##### 💎 Nhóm dư tiết diện (Over-design) có thể tinh gọn tiết kiệm chi phí")
                st.dataframe(pd.DataFrame(ve["over_designed_rows"]), width="stretch", hide_index=True)
            if not ve["under_designed_rows"] and not ve["over_designed_rows"]:
                st.success("✅ Toàn bộ tiết diện Dầm & Cột hiện đang nằm trong vùng kinh tế – kỹ thuật hợp lý.")

        # --- TAB 2: Móng lệch tâm giáp ranh nhà phố ---
        with t2:
            st.caption("ℹ️ Công cụ kiểm tra & tính thử độc lập (hợp nhất chung lõi công thức Strap Beam với QC-07; thay đổi tại đây chưa tự cộng thêm vào BOQ trừ khi bạn cập nhật tiết diện Giằng móng ở Bước 1).")
            f_list = results.foundation_results or []
            def_n1 = float(f_list[0].get("N_design_kN", 380.0)) if f_list else 380.0
            def_n2 = float(f_list[-1].get("N_design_kN", 520.0)) if len(f_list) > 1 else 520.0
            def_span = float(info.grid.x_spans_m[0]) if info.grid.x_spans_m else 4.5
            def_rnet = float(f_list[0].get("R0_allow_kPa", 160.0)) if f_list else 160.0

            c1, c2, c3, c4 = st.columns(4)
            with c1:
                n_edge = float(st.number_input("N_tt cột biên giáp ranh (kN):", 50.0, 5000.0, max(50.0, def_n1), 20.0, key=f"p4_ve_ne_{ver}", help="Lực dọc tính toán tại chân cột sát ranh nhà hàng xóm."))
            with c2:
                n_in = float(st.number_input("N_tt cột kế cận bên trong (kN):", 50.0, 5000.0, max(50.0, def_n2), 20.0, key=f"p4_ve_ni_{ver}", help="Lực dọc tính toán tại cột đối trọng bên trong nối cùng trục dầm giằng."))
            with c3:
                ax_l = float(st.number_input("Khoảng cách 2 trục cột (m):", 1.5, 9.0, max(1.5, min(9.0, def_span)), 0.1, key=f"p4_ve_axl_{ver}", help="Nhịp giữa tim cột biên giáp ranh và tim cột bên trong."))
            with c4:
                lf_edge = float(st.number_input("Chiều dài móng biên L_móng (m):", 0.8, 4.0, 1.4, 0.1, key=f"p4_ve_lf_{ver}", help="Chiều dài đế móng/đài cọc biên theo phương lệch tâm vào trong nhà."))

            c5, c6, c7 = st.columns(3)
            with c5:
                sb_b = int(st.number_input("Bề rộng giằng cân bằng b (mm):", 200, 600, 300, 50, key=f"p4_ve_sbb_{ver}", help="Bề rộng tiết diện dầm giằng cân bằng (Strap Beam)."))
            with c6:
                sb_h = int(st.number_input("Chiều cao giằng cân bằng h (mm):", 350, 1200, 600, 50, key=f"p4_ve_sbh_{ver}", help="Chiều cao dầm giằng cân bằng chịu mô-men âm khử lệch tâm."))
            with c7:
                r_net = float(st.number_input("Cường độ nền R_net (kPa):", 60.0, 600.0, max(60.0, min(600.0, def_rnet)), 10.0, key=f"p4_ve_rnet_{ver}", help="Cường độ tính toán đất nền trừ trọng lượng đất lấp dùng cho phương án Móng hợp khối."))

            strap = design_boundary_strap_beam(
                n_edge, n_in, ax_l, lf_edge, int(info.preliminary.col_h_mm or 300),
                sb_b, sb_h, info.materials.concrete_grade, info.materials.main_rebar_grade, info.materials.stirrup_rebar_grade,
                soil_R0_kPa=r_net,
            )
            comb = check_and_design_combined_footing(
                n_edge / 1.15, n_in / 1.15, ax_l, r_net, 0.65,
                info.materials.concrete_grade, info.materials.main_rebar_grade,
            )
            r_c1, r_c2 = st.columns(2, gap="medium")
            with r_c1:
                st.markdown(f"**Phương án A — Dầm Giằng Cân Bằng (`{strap['overall_status']}`):**")
                st.info(
                    f"- Độ lệch tâm `e = {strap['eccentricity_m']:.2f} m` • `M_giằng(-) = {strap['M_strap_neg_kNm']:.1f} kN·m` • `V = {strap['V_strap_kN']:.1f} kN`\n"
                    f"- Phản lực móng biên `R1 = {strap['R_edge_soil_kN']:.1f} kN` • Móng trong còn `R2 = {strap['R_inner_net_kN']:.1f} kN`\n"
                    f"- **Bố trí thép:** Trên `{strap['top_rebar_label']}` | Dưới `{strap['bot_rebar_label']}` | Đai `{strap['stirrup_label']}`\n"
                    f"- **Kiểm tra nền đáy móng biên:** {strap.get('with_strap_desc', '—')}"
                )
            with r_c2:
                st.markdown(f"**Phương án B — Móng Hợp Khối 2 Cột (`{comb['overall_status']}`):**")
                st.info(
                    f"- Kích thước móng hợp khối: **`{comb['L_comb_m']:.2f} × {comb['B_comb_m']:.2f} × H{comb['H_comb_m']:.2f} m`**\n"
                    f"- Áp lực đáy tiêu chuẩn: `p = {comb['p_std_kPa']:.1f} / {comb['R_net_kPa']:.1f} kPa` • `M(-) giữa 2 cột = {comb['M_neg_between_cols_kNm']:.1f} kN·m`\n"
                    f"- **Bố trí thép:** Dọc trên `{comb['top_long_rebar']}` | Đáy ngang `{comb['bot_trans_rebar']}`"
                )

        # --- TAB 3: Kiểm tra Lực cắt lõi nút khung & Cột khỏe - Dầm yếu DCM theo thép thực tế ---
        with t3:
            dcm_res = check_beam_column_joint_dcm_actual(info, results)
            if dcm_res["all_ok"]:
                st.success(dcm_res["summary"])
            else:
                st.warning(dcm_res["summary"])
            if dcm_res["rows"]:
                st.dataframe(pd.DataFrame(dcm_res["rows"]), width="stretch", hide_index=True)

        # --- TAB 4: Võng dài hạn Ban công công-xôn & Thép gia cường lỗ mở sàn ---
        with t4:
            bc1, bc2 = st.columns(2, gap="medium")
            with bc1:
                st.markdown("##### 📐 Võng dài hạn Ban công công-xôn (TCVN 5574 §8.2.3)")
                max_fc = max(
                    (
                        max(
                            float(getattr(s, "front_cantilever_m", 0.0) or 0.0),
                            float(getattr(s, "rear_cantilever_m", 0.0) or 0.0),
                            float(getattr(s, "left_cantilever_m", 0.0) or 0.0),
                            float(getattr(s, "right_cantilever_m", 0.0) or 0.0),
                        )
                        for s in (info.stories or [])
                    ),
                    default=1.2,
                )
                lc_in = float(st.number_input("Nhịp vươn ban công L_c (m):", 0.5, 3.5, max(0.8, min(3.5, max_fc or 1.2)), 0.1, key=f"p4_ve_bcl_{ver}", help="Chiều dài vươn công-xôn của bản ban công tính từ mép dầm biên."))
                hb_in = int(st.number_input("Chiều dày bản ban công h (mm):", 100, 250, int(info.preliminary.slab_h_mm or 120), 10, key=f"p4_ve_bch_{ver}", help="Chiều dày bản BTCT ban công."))
                q_tot = float(st.number_input("Tổng tải SLS ban công (kN/m²):", 3.0, 20.0, 7.5, 0.5, key=f"p4_ve_bcq_{ver}", help="Tổng tĩnh tải + hoạt tải tiêu chuẩn tác dụng lên ban công."))
                bc_chk = check_cantilever_long_term_deflection(
                    lc_in, hb_in, q_tot, round(0.75 * q_tot, 2),
                    10, 120, info.materials.concrete_grade, info.materials.slab_rebar_grade,
                )
                if bc_chk["ok"]:
                    st.success(bc_chk["note"])
                else:
                    st.error(bc_chk["note"])
                st.caption(
                    f"Chi tiết: Ngắn hạn `{bc_chk['f_short_mm']} mm` + Từ biến dài hạn `{bc_chk['f_long_creep_mm']} mm` + Xoay gối dầm biên `{bc_chk['f_beam_rot_mm']} mm` = **{bc_chk['f_total_mm']} mm** (Giới hạn L/150 = `{bc_chk['f_allow_mm']} mm`)."
                )
            with bc2:
                st.markdown("##### 🔲 Thép gia cường xung quanh Lỗ mở Sàn (Cầu thang / Giếng trời)")
                ox_m = float(st.number_input("Chiều rộng lỗ mở Lx (m):", 0.4, 5.0, 2.0, 0.1, key=f"p4_ve_opx_{ver}", help="Kích thước lỗ mở sàn theo phương X (cầu thang, giếng trời, hộp kỹ thuật)."))
                oy_m = float(st.number_input("Chiều dài lỗ mở Ly (m):", 0.4, 6.0, 2.5, 0.1, key=f"p4_ve_opy_{ver}", help="Kích thước lỗ mở sàn theo phương Y."))
                tr_res = design_slab_opening_trimmer_rebar(ox_m, oy_m)
                st.info(
                    f"- Diện tích thép sàn bị cắt đứt: Phương X `{tr_res['As_cut_X_bot_mm2']} mm²` | Phương Y `{tr_res['As_cut_Y_bot_mm2']} mm²`\n"
                    f"- **Thép gia cường mỗi mép X:** Dưới `{tr_res['trimmer_edge_X_bot']}` | Trên `{tr_res['trimmer_edge_X_top']}`\n"
                    f"- **Thép gia cường mỗi mép Y:** Dưới `{tr_res['trimmer_edge_Y_bot']}` | Trên `{tr_res['trimmer_edge_Y_top']}`\n"
                    f"- **Thép chéo góc 45°:** {tr_res['corner_diag_45']} • Neo quá mép lỗ ≥ `{tr_res['anchor_extension_mm']} mm`"
                )
