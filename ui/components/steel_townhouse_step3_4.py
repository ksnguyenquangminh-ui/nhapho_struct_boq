"""Giao diện Bước 3 (Phân tích FEM 2 phương X–Y & Lệch tầng) và Bước 4 (Sàn Deck 2 giai đoạn, Dầm Stud & Cột 2 phương)."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from core.steel.townhouse_design import run_steel_townhouse_design
from core.steel.steel_space_frame_3d import run_steel_townhouse_space_frame_3d
from core.steel.townhouse_fem import run_steel_townhouse_fem
from models.project_model import ProjectInfo
from ui.components.steel_3d_threejs import render_steel_townhouse_3d_viewer
from ui.components.steel_space_frame_3d_plot import plot_steel_space_frame_3d
from ui.components.steel_townhouse_plots import (
    plot_steel_townhouse_dc_map,
    plot_steel_townhouse_drift_chart,
    plot_steel_townhouse_fem_diagram,
)
from ui.ui_helpers import render_zone_header
from utils.steel_calc_notes import build_steel_townhouse_design_memo, build_steel_townhouse_fem_memo


def render_steel_townhouse_step3_fem(info: ProjectInfo, ver: int) -> None:
    """Bước 3: Giải FEM 2 phương X & Y, kiểm tra chuyển vị đỉnh H/300, lệch tầng h/300 & phản lực chân cột."""
    fem = run_steel_townhouse_fem(info, info.steel_townhouse)
    st.session_state[f"_st_fem_cache_{ver}"] = fem
    srv = fem["serviceability"]

    render_zone_header(
        "3.1. Tổng hợp Phân tích FEM 2 phương X–Y & Kiểm soát Chuyển vị / Lệch tầng (SLS)",
        "auto",
        f"Giải đồng thời khung ngang phương X và khung dọc phương Y cho 10 tổ hợp ULS/SLS; giới hạn chuyển vị đỉnh H/300 = {srv['top_limit_mm']:.1f} mm.",
    )
    m1, m2, m3, m4 = st.columns(4, gap="small")
    m1.metric("Chuyển vị đỉnh X (SLS)", f"{srv['top_drift_x_mm']:.2f} mm", f"[H/300]={srv['top_limit_mm']:.1f} mm ({'ĐẠT' if srv['drift_x_ok'] else 'KHÔNG ĐẠT'})")
    m2.metric("Chuyển vị đỉnh Y (SLS)", f"{srv['top_drift_y_mm']:.2f} mm", f"[H/300]={srv['top_limit_mm']:.1f} mm ({'ĐẠT' if srv['drift_y_ok'] else 'KHÔNG ĐẠT'})")
    m3.metric("Độ võng dầm chính X (SLS)", f"{srv['beam_defl_x_mm']:.2f} mm", f"[L/250]={srv['beam_limit_mm']:.1f} mm ({'ĐẠT' if srv['beam_defl_ok'] else 'KHÔNG ĐẠT'})")
    m4.metric("Cân bằng tĩnh học FEM", "ĐẠT (ΣF=0)" if fem["equilibrium_ok"] else "CẦN SOÁT", f"Sai số max = {fem['max_equilibrium_err_kN']:.4f} kN")

    if not (srv["drift_x_ok"] and srv["drift_y_ok"]):
        st.warning("⚠️ **Chuyển vị ngang hoặc độ lệch tầng vượt H/300!** Nên tăng tiết diện cột thép H hoặc chuyển chân cột sang **Ngàm** ở Bước 1.")

    st.plotly_chart(plot_steel_townhouse_drift_chart(fem), width="stretch")

    render_zone_header(
        "3.2. Biểu đồ Nội lực (M, V, N) & Biến dạng Khung thép theo Phương X / Y",
        "mixed",
        "Chọn phương khung, tổ hợp tải trọng và loại biểu đồ cần kiểm tra chi tiết.",
    )
    c1, c2, c3 = st.columns([1.0, 2.0, 1.8], gap="small")
    with c1:
        sel_dir = str(
            st.radio(
                "Phương khung:",
                ["X", "Y"],
                horizontal=True,
                key=f"st_s3_dir_{ver}",
                help="X: khung ngang chịu sàn Deck & gió mặt hông; Y: khung dọc biên chịu tường & gió mặt tiền.",
            )
        )
    sol_d = fem["frame_X"] if sel_dir == "X" else fem["frame_Y"]
    combos = list(sol_d["combo_solutions"].keys())
    with c2:
        sel_combo = str(
            st.selectbox(
                "Tổ hợp hiển thị:",
                combos,
                index=0,
                format_func=lambda k: f"{k} — {sol_d['combo_solutions'][k].desc}",
                key=f"st_s3_combo_{sel_dir}_{ver}",
                help="Chọn tổ hợp ULS để xem M/V/N hoặc tổ hợp SLS để xem biến dạng phóng đại.",
            )
        )
    with c3:
        diag_lbls = {"M": "Mô-men M", "V": "Lực cắt V", "N": "Lực dọc N", "DEFORM": "Biến dạng"}
        sel_diag = str(
            st.radio(
                "Loại biểu đồ:",
                ["M", "V", "N", "DEFORM"],
                format_func=lambda k: diag_lbls[k],
                horizontal=True,
                key=f"st_s3_diag_{ver}",
                help="Chuyển nhanh giữa biểu đồ Mô-men, Lực cắt, Lực dọc và Hình biến dạng khung.",
            )
        )

    st.plotly_chart(plot_steel_townhouse_fem_diagram(fem, sel_dir, sel_combo, sel_diag), width="stretch")

    be = fem["base_envelope_2way"]
    st.markdown("**Bảng 3.1. Bao Phản lực Chân cột 2 phương ULS (Đầu vào thiết kế Bản đế & Bu-lông neo Bước 5):**")
    st.dataframe(
        pd.DataFrame(
            [
                {
                    "N nén max (kN)": be["N_comp_max_kN"],
                    "N kéo/nhổ (kN)": be["N_uplift_kN"],
                    "|Vx| max (kN)": be["Vx_max_kN"],
                    "|Vy| max (kN)": be["Vy_max_kN"],
                    "|Mx| max (kN·m)": be["Mx_max_kNm"],
                    "|My| max (kN·m)": be["My_max_kNm"],
                }
            ]
        ),
        width="stretch",
        hide_index=True,
    )


    # ==========================================================================
    # 3.3. PHÂN TÍCH KHUNG THÉP KHÔNG GIAN 3D (6 DOF/NÚT) & ĐỐI CHIẾU 2D–3D
    # ==========================================================================
    render_zone_header(
        "3.3. Giải Khung thép Không gian 3D (6 DOF/nút — Đồng thời 2 phương & Xoắn) & Đối chiếu 2D–3D",
        "auto",
        "Giải đồng thời toàn bộ cột, dầm chính X và dầm dọc Y trong không gian 3D cho cả tổ hợp đồng thời 2 phương (ULS-3D-BIAX).",
    )
    fem_3d = run_steel_townhouse_space_frame_3d(info, info.steel_townhouse, fem_2d=fem)
    st.session_state[f"_st_fem3d_cache_{ver}"] = fem_3d

    s1, s2, s3, s4 = st.columns(4, gap="small")
    s1.metric("Quy mô mô hình 3D", f"{fem_3d['n_nodes']} nút / {fem_3d['n_members']} thanh", f"{fem_3d['n_dofs']} bậc tự do (6 DOF/nút)")
    s2.metric("Cân bằng không gian 3D", "ĐẠT (ΣFxyz=0)" if fem_3d["equilibrium_ok"] else "CẦN SOÁT", f"Sai số max = {fem_3d['max_equilibrium_err_kN']:.4f} kN")
    s3.metric("Chuyển vị đỉnh 3D X / Y", f"{fem_3d['drift_x_3d_mm']} / {fem_3d['drift_y_3d_mm']} mm", f"[H/300] = {srv['top_limit_mm']} mm")
    s4.metric("Cột 3D: N max & Xoắn T", f"{fem_3d['col_N_max_3d_kN']:.1f} kN", f"T max = {fem_3d['max_torsion_kNm']:.2f} kN·m")

    st.dataframe(pd.DataFrame(fem_3d["compare_2d_3d"]), width="stretch", hide_index=True)

    c3a, c3b = st.columns([2.2, 1.6], gap="medium")
    c3_codes = list(fem_3d["combo_results"].keys())
    with c3a:
        sel_3d_c = str(
            st.selectbox(
                "Chọn Tổ hợp Không gian 3D:",
                c3_codes,
                index=c3_codes.index("ULS-3D-BIAX") if "ULS-3D-BIAX" in c3_codes else 0,
                format_func=lambda k: f"{k} — {fem_3d['combo_results'][k]['desc']}",
                key=f"st_s3_3d_combo_{ver}",
                help="Chọn tổ hợp không gian 3D (như ULS-3D-BIAX để xem tác dụng đồng thời 2 phương X–Y và xoắn).",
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
                key=f"st_s3_3d_mode_{ver}",
                help="Xem biến dạng 3D phóng đại hoặc cường độ mô-men/lực dọc trên toàn hệ khung thép.",
            )
        )
    st.plotly_chart(plot_steel_space_frame_3d(fem_3d, sel_3d_c, sel_3d_m), width="stretch")
    with st.expander("📝 Thuyết minh Phân tích Nội lực FEM 2 phương & Khung Không gian 3D (6 DOF/nút)", expanded=False):
        st.markdown(build_steel_townhouse_fem_memo(info, fem, fem_3d))


def render_steel_townhouse_step4_design(info: ProjectInfo, ver: int) -> None:
    """Bước 4: Thiết kế Sàn Deck 2 giai đoạn, Dầm liên hợp Stud & Cột thép 2 phương (TCVN 5575:2024)."""
    fem = run_steel_townhouse_fem(info, info.steel_townhouse)
    des = run_steel_townhouse_design(info, fem_result=fem, cfg=info.steel_townhouse)
    st.session_state[f"_st_fem_cache_{ver}"] = fem
    st.session_state[f"_st_design_cache_{ver}"] = des

    render_zone_header(
        "4.1. Tổng hợp Kiểm tra Sàn Deck, Dầm Liên hợp & Cột Thép 2 phương (TCVN 5575:2024)",
        "auto",
        f"Vật liệu {info.steel_townhouse.steel_grade} (f={des['material']['f_MPa']:.0f} MPa, E={des['material']['E_MPa']:,.0f} MPa) • Bê tông sàn Deck {info.steel_townhouse.concrete_grade}.",
    )
    dk = des["deck"]
    k1, k2, k3, k4 = st.columns(4, gap="small")
    k1.metric("Kết luận tổng thể", des["overall_status"])
    k2.metric("Tỷ số ứng suất max (D/C)", f"{des['max_dc_ratio']:.3f}", "Yêu cầu ≤ 1.000")
    k3.metric("Sàn Deck 2 giai đoạn", dk["status"], f"D/C={dk['max_dc']:.2f} • Ld={dk['deck_span_m']} m")
    col_max = max((c["dc_ratio"] for c in des["column_checks"]), default=0.0)
    k4.metric("Cột thép 2 phương max", f"D/C = {col_max:.3f}", f"{info.steel_townhouse.col_profile}")

    if des["advice"]:
        st.warning("**Khuyến nghị hiệu chỉnh kỹ thuật:**\n" + "\n".join(f"- {a}" for a in des["advice"]))
    else:
        st.success("✅ Toàn bộ Sàn Deck 2 giai đoạn, Dầm thép liên hợp Đinh Stud, Cột nén uốn 2 phương và Chuyển vị SLS đều **ĐẠT** chuẩn TCVN 5575:2024!")

    st.plotly_chart(plot_steel_townhouse_dc_map(fem, des), width="stretch")
    with st.expander("🧊 Xem Mô hình 3D Three.js Nhà phố Khung thép (Bấm nút «🎨 Màu D/C» trên thanh công cụ để soi tỷ số ứng suất)", expanded=False):
        render_steel_townhouse_3d_viewer(info, design_result=des, height=440)

    # 1. Bảng Sàn Deck 2 giai đoạn
    with st.expander("📝 Thuyết minh tính toán chi tiết Sàn Deck 2 giai đoạn, Dầm liên hợp Stud & Cột 2 phương (TCVN 5575:2024)", expanded=False):
        st.markdown(build_steel_townhouse_design_memo(info, des))

    st.markdown("**Bảng 4.1. Kiểm tra Sàn Deck Liên hợp (2 Giai đoạn — Thi công BT ướt & Sử dụng):**")
    st.dataframe(
        pd.DataFrame(
            [
                {
                    "Giai đoạn kiểm tra": "GĐ 1 — Thi công đổ BT ướt (Tôn tự gánh, không chống tạm)",
                    "Mô-men M (kN·m/m)": dk["stage1_M_kNm_m"],
                    "Kiểm tra Bền (D/C)": f"{dk['stage1_eta_str']:.3f} (σ={dk['stage1_sigma_MPa']} MPa)",
                    "Độ võng SLS (mm)": f"{dk['stage1_defl_mm']} / {dk['stage1_defl_lim_mm']} mm",
                    "KL": "ĐẠT" if dk["stage1_ok"] else "KHÔNG ĐẠT",
                },
                {
                    "Giai đoạn kiểm tra": f"GĐ 2 — Sử dụng liên hợp (h={dk['slab_total_h_mm']}mm, lưới trên {dk['mesh_rebar']})",
                    "Mô-men M (kN·m/m)": f"{dk['stage2_M_kNm_m']} / MRd={dk['stage2_M_cap_kNm_m']}",
                    "Kiểm tra Bền (D/C)": f"{dk['stage2_eta_str']:.3f}",
                    "Độ võng SLS (mm)": f"{dk['stage2_defl_mm']} / {dk['stage2_defl_lim_mm']} mm",
                    "KL": "ĐẠT" if dk["stage2_ok"] else "KHÔNG ĐẠT",
                },
            ]
        ),
        width="stretch",
        hide_index=True,
    )

    # 2. Bảng Dầm thép & Đinh chống cắt Stud
    st.markdown("**Bảng 4.2. Kiểm tra Hệ Dầm thép & Đinh chống cắt Stud (TCVN 5575:2024):**")
    st.dataframe(
        pd.DataFrame(
            [
                {
                    "Cấu kiện dầm": b["label"],
                    "Tiết diện": b["profile"],
                    "Nhịp (m)": b["span_m"],
                    "M+ / M- (kN·m)": f"{b['M_pos_kNm']} / {b['M_neg_kNm']}",
                    "V max (kN)": b["V_max_kN"],
                    "Bền / Cắt": f"{b['eta_bending']:.2f} / {b['eta_shear']:.2f}",
                    "Võng SLS (mm)": f"{b['defl_mm']} / {b['defl_lim_mm']}",
                    "Đinh chống cắt Stud": b["stud_note"],
                    "Max D/C": b["max_dc"],
                    "KL": b["status"],
                }
                for b in des["beam_checks"]
            ]
        ),
        width="stretch",
        hide_index=True,
    )

    # 3. Bảng Cột thép nén uốn 2 phương từng tầng
    st.markdown("**Bảng 4.3. Kiểm tra Cột thép từng tầng chịu Nén uốn 2 phương (TCVN 5575:2024):**")
    st.dataframe(
        pd.DataFrame(
            [
                {
                    "Tầng": c["story_name"],
                    "Tiết diện": c["profile"],
                    "TH bất lợi": c["gov_combo"],
                    "N (kN)": c["N_kN"],
                    "Mx / My (kN·m)": f"{c['Mx_kNm']} / {c['My_kNm']}",
                    "φx / φy": f"{c['phi_x']:.2f} / {c['phi_y']:.2f}",
                    "Bền": c["eta_strength"],
                    "Ổn định 2P": c["eta_stability"],
                    "Cắt": c["eta_shear"],
                    "Max D/C": c["dc_ratio"],
                    "KL": c["status"],
                }
                for c in des["column_checks"]
            ]
        ),
        width="stretch",
        hide_index=True,
    )
