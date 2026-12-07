"""Giao diện Bước 3 (Phân tích Nội lực FEM 2D khung vát) và Bước 4 (Kiểm tra Thép TCVN 5575:2024 & Xà gồ Z/C)."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from core.steel.zamil_design import PURLIN_CATALOG, design_zamil_purlin, run_zamil_design_checks
from core.steel.steel_space_frame_3d import run_zamil_space_frame_3d
from core.steel.zamil_fem import run_zamil_fem_analysis
from models.project_model import ProjectInfo
from ui.components.steel_3d_threejs import render_zamil_3d_viewer
from ui.components.steel_space_frame_3d_plot import plot_steel_space_frame_3d
from ui.components.steel_zamil_plots import (
    plot_zamil_dc_ratio_map,
    plot_zamil_internal_force_diagram,
)
from ui.ui_helpers import render_zone_header
from utils.steel_calc_notes import build_zamil_design_memo, build_zamil_fem_memo


def render_zamil_step3_fem(info: ProjectInfo, ver: int) -> None:
    """Bước 3: Giải FEM 2D khung Zamil vát, biểu đồ nội lực M/V/N, biến dạng SLS & bao phản lực chân cột."""
    fem = run_zamil_fem_analysis(info, info.steel_zamil)
    st.session_state[f"_zamil_fem_cache_{ver}"] = fem
    srv = fem["serviceability"]
    mesh = fem["mesh"]

    render_zone_header(
        "3.1. Tổng hợp Phân tích FEM 2D Khung vát & Kiểm soát Chuyển vị (TCVN 5575:2024)",
        "auto",
        f"Mô hình gồm {len(mesh['nodes'])} nút và {len(mesh['segments'])} đoạn phần tử chữ I vát; giải đủ {len(fem['combo_results'])} tổ hợp ULS & SLS.",
    )

    m1, m2, m3, m4 = st.columns(4, gap="small")
    m1.metric(
        "Chuyển vị ngang vai cột (SLS)",
        f"{srv['drift_max_mm']:.2f} mm",
        f"Giới hạn [{srv['drift_ratio_str']}] = {srv['drift_limit_mm']:.1f} mm ({'ĐẠT' if srv['drift_ok'] else 'KHÔNG ĐẠT'})",
    )
    m2.metric(
        "Độ võng đứng đỉnh kèo (SLS)",
        f"{srv['defl_max_mm']:.2f} mm",
        f"Giới hạn [{srv['defl_ratio_str']}] = {srv['defl_limit_mm']:.1f} mm ({'ĐẠT' if srv['defl_ok'] else 'KHÔNG ĐẠT'})",
    )
    max_m_all = max((g["M_max_abs_kNm"] for g in fem["group_envelope"]), default=0.0)
    m3.metric("Mô-men uốn bao lớn nhất (ULS)", f"{max_m_all:,.1f} kN·m")
    m4.metric(
        "Kiểm chứng cân bằng tĩnh học",
        "ĐẠT (ΣF=0)" if fem["equilibrium_ok"] else "CẦN KIỂM TRA",
        f"Sai số max = {fem['max_equilibrium_err_kN']:.4f} kN",
    )

    if not srv["drift_ok"] or not srv["defl_ok"]:
        st.warning(
            "⚠️ **Chuyển vị/độ võng vượt giới hạn SLS!** Anh nên tăng chiều cao vai cột, tăng chiều dày bản cánh hoặc chuyển chân cột sang **Ngàm** tại Bước 1."
        )

    # Biểu đồ tương tác M / V / N / Biến dạng
    render_zone_header(
        "3.2. Biểu đồ Nội lực (M, V, N) & Hình dạng Biến dạng theo Tổ hợp",
        "mixed",
        "Chọn tổ hợp tải trọng ULS/SLS và loại biểu đồ cần soi chi tiết trên từng đoạn vát của khung Zamil.",
    )
    combo_codes = list(fem["combo_results"].keys())
    c_sel1, c_sel2 = st.columns([2.0, 1.8], gap="medium")
    with c_sel1:
        sel_combo = str(
            st.selectbox(
                "Chọn Tổ hợp Tải trọng hiển thị:",
                combo_codes,
                index=0,
                format_func=lambda k: f"{k} — {fem['combo_results'][k].desc}",
                key=f"zm_s3_combo_{ver}",
                help="Chọn 1 tổ hợp ULS (xem M, V, N) hoặc SLS (xem hình dạng biến dạng phóng đại).",
            )
        )
    with c_sel2:
        diag_opts = ["M", "V", "N", "DEFORM"]
        diag_lbls = {"M": "Biểu đồ Mô-men M", "V": "Biểu đồ Lực cắt V", "N": "Biểu đồ Lực dọc N", "DEFORM": "Hình Biến dạng"}
        sel_diag = str(
            st.radio(
                "Loại biểu đồ:",
                diag_opts,
                format_func=lambda k: diag_lbls[k],
                horizontal=True,
                key=f"zm_s3_diag_{ver}",
                help="Chuyển nhanh giữa biểu đồ Mô-men uốn, Lực cắt, Lực dọc và Hình dạng biến dạng.",
            )
        )

    st.plotly_chart(plot_zamil_internal_force_diagram(fem, sel_combo, sel_diag), width="stretch")

    # Bảng Bao nội lực theo nhóm cấu kiện & Bao phản lực chân cột
    t1, t2 = st.columns(2, gap="medium")
    with t1:
        st.markdown("**Bảng 3.1. Bao Nội lực ULS theo Nhóm cấu kiện chính:**")
        st.dataframe(
            pd.DataFrame(
                [
                    {
                        "Nhóm cấu kiện": g["group_label"],
                        "|M|_max (kN·m)": g["M_max_abs_kNm"],
                        "TH M": g["M_combo"],
                        "|V|_max (kN)": g["V_max_abs_kN"],
                        "N nén max (kN)": g["N_comp_max_kN"],
                        "N kéo/nhổ (kN)": g["N_tens_min_kN"],
                    }
                    for g in fem["group_envelope"]
                ]
            ),
            width="stretch",
            hide_index=True,
        )
    with t2:
        st.markdown("**Bảng 3.2. Bao Phản lực Chân cột ULS (Tính Bu-lông neo & Móng):**")
        st.dataframe(
            pd.DataFrame(
                [
                    {
                        "Chân cột": b["label"],
                        "N nén max (kN)": f"{b['N_comp_max_kN']:.1f} ({b['N_comp_combo']})",
                        "N nhổ gió (kN)": f"{b['N_uplift_kN']:.1f} ({b['N_uplift_combo']})",
                        "Lực ngang Vx (kN)": f"{b['Vx_max_kN']:+.1f} ({b['Vx_combo']})",
                        "Mô-men Mz (kN·m)": f"{b['Mz_max_kNm']:+.1f} ({b['Mz_combo']})",
                    }
                    for b in fem["base_envelope"]
                ]
            ),
            width="stretch",
            hide_index=True,
        )


    # ==========================================================================
    # 3.3. PHÂN TÍCH KHUNG THÉP KHÔNG GIAN 3D (6 DOF/NÚT) & ĐỐI CHIẾU 2D–3D
    # ==========================================================================
    render_zone_header(
        "3.3. Giải Khung thép Không gian 3D (6 DOF/nút — Gió dọc hồi & Hệ giằng chữ X) & Đối chiếu 2D–3D",
        "auto",
        "Giải đồng thời toàn bộ các khung vát, thanh chống dọc vai/đỉnh và hệ giằng chữ X trong không gian 3D.",
    )
    fem_3d = run_zamil_space_frame_3d(info, info.steel_zamil, fem_2d=fem)
    st.session_state[f"_zamil_fem3d_cache_{ver}"] = fem_3d

    s1, s2, s3, s4 = st.columns(4, gap="small")
    s1.metric("Quy mô mô hình 3D", f"{fem_3d['n_nodes']} nút / {fem_3d['n_members']} thanh", f"{fem_3d['n_dofs']} bậc tự do (6 DOF/nút)")
    s2.metric("Cân bằng không gian 3D", "ĐẠT (ΣFxyz=0)" if fem_3d["equilibrium_ok"] else "CẦN SOÁT", f"Sai số max = {fem_3d['max_equilibrium_err_kN']:.4f} kN")
    s3.metric("Lực giằng chữ X (Gió hồi)", f"{fem_3d['brace_max_axial_kN']:.1f} kN", f"Δ_dọc Y = {fem_3d['drift_y_3d_mm']:.2f} mm")
    s4.metric("Mô-men xoắn 3D max", f"{fem_3d['max_torsion_kNm']:.2f} kN·m", f"Δ_ngang X = {fem_3d['drift_x_3d_mm']:.2f} mm")

    st.dataframe(pd.DataFrame(fem_3d["compare_2d_3d"]), width="stretch", hide_index=True)

    c3a, c3b = st.columns([2.2, 1.6], gap="medium")
    c3_codes = list(fem_3d["combo_results"].keys())
    with c3a:
        sel_3d_c = str(
            st.selectbox(
                "Chọn Tổ hợp Không gian 3D:",
                c3_codes,
                index=c3_codes.index("ULS-LONG") if "ULS-LONG" in c3_codes else 0,
                format_func=lambda k: f"{k} — {fem_3d['combo_results'][k]['desc']}",
                key=f"zm_s3_3d_combo_{ver}",
                help="Chọn tổ hợp không gian 3D (như ULS-LONG để xem gió dọc đầu hồi tác động lên hệ giằng X).",
            )
        )
    with c3b:
        m3_lbls = {"DEFORM": "Biến dạng 3D", "M": "Cường độ |My|", "N": "Lực dọc |N|"}
        sel_3d_m = str(
            st.radio(
                "Chế độ hiển thị 3D:",
                ["DEFORM", "M", "N"],
                format_func=lambda k: m3_lbls[k],
                horizontal=True,
                key=f"zm_s3_3d_mode_{ver}",
                help="Xem hình biến dạng không gian phóng đại hoặc phân bố mô-men/lực dọc trên toàn nhà xưởng.",
            )
        )
    st.plotly_chart(plot_steel_space_frame_3d(fem_3d, sel_3d_c, sel_3d_m), width="stretch")
    with st.expander("📝 Thuyết minh Phân tích Nội lực FEM 2D vát & Không gian 3D (6 DOF/nút)", expanded=False):
        st.markdown(build_zamil_fem_memo(info, fem, fem_3d))


def render_zamil_step4_design(info: ProjectInfo, ver: int) -> None:
    """Bước 4: Kiểm tra Bền – Ổn định tổng thể/cục bộ Cột–Kèo vát (TCVN 5575:2024) & Thiết kế Xà gồ Z/C."""
    fem = run_zamil_fem_analysis(info, info.steel_zamil)
    des = run_zamil_design_checks(info, fem_result=fem, cfg=info.steel_zamil)
    st.session_state[f"_zamil_fem_cache_{ver}"] = fem
    st.session_state[f"_zamil_design_cache_{ver}"] = des

    render_zone_header(
        "4.1. Tổng hợp Kiểm tra Cột & Kèo vát theo TCVN 5575:2024",
        "auto",
        f"Vật liệu {info.steel_zamil.steel_grade} (f = {des['material']['f_MPa']:.0f} MPa, fv = {des['material']['fv_MPa']:.0f} MPa, E = {des['material']['E_MPa']:,.0f} MPa).",
    )

    k1, k2, k3, k4 = st.columns(4, gap="small")
    k1.metric("Kết luận tổng thể", des["overall_status"])
    k2.metric("Tỷ số ứng suất max (D/C)", f"{des['max_dc_ratio']:.3f}", "Yêu cầu ≤ 1.000")
    k3.metric("Đoạn khung đạt chuẩn", f"{des['n_segments_total'] - des['n_segments_fail']}/{des['n_segments_total']} đoạn")
    k4.metric("Xà gồ mái " + des["purlin"]["profile"], des["purlin"]["status"], f"Bền D/C={des['purlin']['eta_strength']:.2f} • Võng {des['purlin']['deflection_mm']} mm")

    if des["advice"]:
        st.warning("**Khuyến nghị hiệu chỉnh kỹ thuật:**\n" + "\n".join(f"- {a}" for a in des["advice"]))
    else:
        st.success("✅ Toàn bộ các đoạn Cột biên, Kèo vát nách/giữa, Chuyển vị SLS và Xà gồ mái đều **ĐẠT** theo TCVN 5575:2024!")

    st.plotly_chart(plot_zamil_dc_ratio_map(fem, des), width="stretch")
    with st.expander("🧊 Xem Mô hình 3D Three.js Khung Zamil (Bấm nút «🎨 Màu D/C» trên thanh công cụ để soi tỷ số ứng suất)", expanded=False):
        render_zamil_3d_viewer(info, design_result=des, height=440)

    st.markdown("**Bảng 4.1. Kết quả Kiểm tra Bền & Ổn định theo Nhóm cấu kiện (Đoạn bất lợi nhất mỗi nhóm):**")
    st.dataframe(
        pd.DataFrame(
            [
                {
                    "Nhóm cấu kiện": g["group_label"],
                    "Tiết diện đại diện": g["section_label"],
                    "TH bất lợi": g["gov_combo"],
                    "Trạng thái chi phối": g["gov_mode"],
                    "Bền": g["eta_strength"],
                    "Cắt": g["eta_shear"],
                    "ÔĐ trong MP": g["eta_stab_in"],
                    "ÔĐ ngoài MP": g["eta_stab_out"],
                    "Max D/C": g["dc_ratio"],
                    "Ổn định cục bộ": g["local_note"],
                    "KL": g["status"],
                }
                for g in des["group_summary"]
            ]
        ),
        width="stretch",
        hide_index=True,
    )

    with st.expander("📝 Thuyết minh tính toán chi tiết Bền – Ổn định Thép & Xà gồ Z/C (TCVN 5575:2024)", expanded=False):
        st.markdown(build_zamil_design_memo(info, des))

    with st.expander(f"🔎 Xem bảng kiểm tra chi tiết toàn bộ {des['n_segments_total']} đoạn phần tử vát", expanded=False):
        st.dataframe(
            pd.DataFrame(
                [
                    {
                        "Đoạn": s["seg_id"],
                        "Tiết diện": s["section_label"],
                        "TH": s["gov_combo"],
                        "N (kN)": s["N_kN"],
                        "M (kN·m)": s["M_kNm"],
                        "V (kN)": s["V_kN"],
                        "φx / φy / φb": f"{s['phi_x']:.2f} / {s['phi_y']:.2f} / {s['phi_b']:.2f}",
                        "D/C": s["dc_ratio"],
                        "KL": s["status"],
                    }
                    for s in des["segment_checks"]
                ]
            ),
            width="stretch",
            hide_index=True,
        )

    # ==========================================================================
    # 4.2. THIẾT KẾ & KIỂM TRA XÀ GỒ MÁI Z/C (UỐN XIÊN + GIÓ BỐC + VÕNG)
    # ==========================================================================
    render_zone_header(
        "4.2. Thiết kế & Kiểm tra Xà gồ Mái Z/C (Uốn xiên 2 phương & Gió bốc mái)",
        "mixed",
        "Kiểm tra xà gồ thép mạ kẽm cường độ cao dưới đồng thời tải mái đè xuống (DL+LL) và gió bốc mái (0.9DL+W_uplift).",
    )
    with st.container(border=True):
        pc1, pc2, pc3 = st.columns(3, gap="medium")
        p_opts = list(PURLIN_CATALOG.keys())
        cur_p = info.steel_zamil.purlin_profile if info.steel_zamil.purlin_profile in p_opts else "Z200x72x20x2.0"
        info.steel_zamil.purlin_profile = str(
            pc1.selectbox(
                "Chọn tiết diện xà gồ kiểm tra:",
                p_opts,
                index=p_opts.index(cur_p),
                key=f"zm_s4_purlin_prof_{ver}",
                help="Chọn nhanh tiết diện xà gồ Z hoặc C mạ kẽm để kiểm tra tức thời độ bền uốn xiên và độ võng B/150.",
            )
        )
        n_sag = int(
            pc2.selectbox(
                "Số hàng ty giằng xà gồ (Sag rod) mỗi gian:",
                [0, 1, 2],
                index=1 if info.steel_zamil.bay_spacing_m <= 6.5 else 2,
                key=f"zm_s4_sag_rods_{ver}",
                help="Ty giằng tròn Ø10–Ø12 giúp giảm mạnh mô-men uốn phụ My theo phương dốc mái.",
            )
        )
        p_chk = design_zamil_purlin(info, fem["loads"], info.steel_zamil, n_sag_rods=n_sag)
        pc3.metric("Kết luận Xà gồ", p_chk["status"], f"KL: {p_chk['weight_kg_m']} kg/m")

        st.dataframe(
            pd.DataFrame(
                [
                    {"Chỉ tiêu kiểm tra xà gồ": "Mô-men uốn tải đè xuống (Mx / My)", "Giá trị tính toán": f"{p_chk['Mx_down_kNm']} / {p_chk['My_down_kNm']} kN·m", "Giới hạn / Tiêu chuẩn": "TCVN 5575:2024 (uốn xiên)", "Tỷ số / KL": f"σ = {p_chk['sigma_down_MPa']} MPa"},
                    {"Chỉ tiêu kiểm tra xà gồ": "Mô-men uốn gió bốc mái (Mx_bốc)", "Giá trị tính toán": f"{p_chk['Mx_uplift_kNm']} kN·m", "Giới hạn / Tiêu chuẩn": "Cánh tự do (hệ số 0.78)", "Tỷ số / KL": f"σ = {p_chk['sigma_uplift_MPa']} MPa"},
                    {"Chỉ tiêu kiểm tra xà gồ": "Kiểm tra Bền ứng suất tổng hợp", "Giá trị tính toán": f"max(σ) = {max(p_chk['sigma_down_MPa'], p_chk['sigma_uplift_MPa']):.1f} MPa", "Giới hạn / Tiêu chuẩn": f"f = {p_chk['f_design_MPa']:.0f} MPa", "Tỷ số / KL": f"D/C = {p_chk['eta_strength']:.3f} ({'ĐẠT' if p_chk['eta_strength'] <= 1.0 else 'KHÔNG ĐẠT'})"},
                    {"Chỉ tiêu kiểm tra xà gồ": "Kiểm tra Độ võng SLS (DL+LL)", "Giá trị tính toán": f"f = {p_chk['deflection_mm']} mm", "Giới hạn / Tiêu chuẩn": f"[B/150] = {p_chk['deflection_limit_mm']} mm", "Tỷ số / KL": f"D/C = {p_chk['eta_deflection']:.3f} ({'ĐẠT' if p_chk['eta_deflection'] <= 1.0 else 'KHÔNG ĐẠT'})"},
                ]
            ),
            width="stretch",
            hide_index=True,
        )
