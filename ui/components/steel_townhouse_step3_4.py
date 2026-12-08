"""Giao diện Bước 3 (3 Tab: Khung 2D X–Y | Khung Không gian 3D | So sánh 2D–3D & Chọn nguồn) và Bước 4 Nhà phố Khung thép."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from core.steel.steel_cache import get_cached_townhouse_analysis
from core.steel.townhouse_design import run_steel_townhouse_design
from models.project_model import ProjectInfo
from ui.components.steel_3d_threejs import render_steel_townhouse_3d_viewer
from ui.components.steel_space_frame_3d_plot import (
    plot_2d_vs_3d_comparison_bar,
    plot_steel_space_frame_3d,
)
from ui.components.steel_townhouse_plots import (
    plot_steel_townhouse_dc_map,
    plot_steel_townhouse_drift_chart,
    plot_steel_townhouse_fem_diagram,
)
from ui.components.steel_tcvn_guides import render_steel_townhouse_tcvn_guide
from ui.components.steel_townhouse_advanced_ui import render_townhouse_seismic_vib_results
from ui.ui_helpers import render_zone_header
from utils.steel_calc_notes import build_steel_townhouse_design_memo, build_steel_townhouse_fem_memo


def render_steel_townhouse_step3_fem(info: ProjectInfo, ver: int) -> None:
    """Bước 3 Nhà phố Khung thép: 3 Tab (1. Khung phẳng 2D | 2. Khung Không gian 3D | 3. So sánh 2D vs 3D & Chọn nguồn)."""
    cfg = info.steel_townhouse
    fem, fem_3d = get_cached_townhouse_analysis(info)
    st.session_state[f"_st_fem_cache_{ver}"] = fem
    st.session_state[f"_st_fem3d_cache_{ver}"] = fem_3d

    srv = fem["serviceability"]
    cur_src = str(getattr(cfg, "analysis_force_source", "2D") or "2D").upper()
    src_badge = "🧊 Khung Không gian 3D (6 DOF)" if cur_src == "3D" else "📐 Khung phẳng 2D"
    st.info(f"**Nguồn nội lực đang chọn cho Thiết kế Bước 4–6:** {src_badge} *(chuyển đổi tại Tab «⚖️ So sánh 2D vs 3D & Chọn nguồn»)*.")
    render_steel_townhouse_tcvn_guide("analysis")

    tab_2d, tab_3d, tab_cmp = st.tabs(
        [
            "📐 1. Phân tích Khung phẳng 2D (X & Y)",
            "🧊 2. Phân tích Khung Không gian 3D (6 DOF)",
            "⚖️ 3. So sánh 2D vs 3D & Chọn nguồn Thiết kế",
        ]
    )

    # ==========================================================================
    # TAB 1: KHUNG PHẲNG 2D X–Y
    # ==========================================================================
    with tab_2d:
        render_zone_header(
            "3.1. Phân tích FEM 2 phương X–Y & Kiểm soát Chuyển vị / Lệch tầng (SLS)",
            "auto",
            f"Giải đồng thời khung ngang X và khung dọc Y cho 10 tổ hợp ULS/SLS; giới hạn đỉnh [H/300] = {srv['top_limit_mm']:.1f} mm.",
        )
        m1, m2, m3, m4 = st.columns(4, gap="small")
        m1.metric("Chuyển vị đỉnh X (SLS)", f"{srv['top_drift_x_mm']:.2f} mm", f"[H/300]={srv['top_limit_mm']:.1f} mm ({'ĐẠT' if srv['drift_x_ok'] else 'KHÔNG ĐẠT'})")
        m2.metric("Chuyển vị đỉnh Y (SLS)", f"{srv['top_drift_y_mm']:.2f} mm", f"[H/300]={srv['top_limit_mm']:.1f} mm ({'ĐẠT' if srv['drift_y_ok'] else 'KHÔNG ĐẠT'})")
        m3.metric("Độ võng dầm chính X (SLS)", f"{srv['beam_defl_x_mm']:.2f} mm", f"[L/250]={srv['beam_limit_mm']:.1f} mm ({'ĐẠT' if srv['beam_defl_ok'] else 'KHÔNG ĐẠT'})")
        m4.metric("Cân bằng tĩnh học 2D", "ĐẠT (ΣF=0)" if fem["equilibrium_ok"] else "CẦN SOÁT", f"Sai số max = {fem['max_equilibrium_err_kN']:.4f} kN")

        if not (srv["drift_x_ok"] and srv["drift_y_ok"]):
            st.warning("⚠️ **Chuyển vị ngang hoặc độ lệch tầng vượt H/300!** Nên tăng tiết diện cột thép H hoặc chuyển chân cột sang **Ngàm** ở Bước 1.")

        st.plotly_chart(plot_steel_townhouse_drift_chart(fem), width="stretch")

        c1, c2, c3 = st.columns([1.0, 2.0, 1.8], gap="small")
        with c1:
            sel_dir = str(st.radio("Phương khung 2D:", ["X", "Y"], horizontal=True, key=f"st_s3_dir_{ver}", help="X: khung ngang chịu sàn Deck & gió mặt hông; Y: khung dọc biên chịu tường & gió mặt tiền."))
        sol_d = fem["frame_X"] if sel_dir == "X" else fem["frame_Y"]
        combos = list(sol_d["combo_solutions"].keys())
        with c2:
            sel_combo = str(st.selectbox("Tổ hợp 2D hiển thị:", combos, index=0, format_func=lambda k: f"{k} — {sol_d['combo_solutions'][k].desc}", key=f"st_s3_combo_{sel_dir}_{ver}", help="Chọn tổ hợp ULS xem M/V/N hoặc SLS xem biến dạng phóng đại."))
        with c3:
            diag_lbls = {"M": "Mô-men M", "V": "Lực cắt V", "N": "Lực dọc N", "DEFORM": "Biến dạng"}
            sel_diag = str(st.radio("Loại biểu đồ 2D:", ["M", "V", "N", "DEFORM"], format_func=lambda k: diag_lbls[k], horizontal=True, key=f"st_s3_diag_{ver}", help="Chuyển nhanh giữa biểu đồ Mô-men, Lực cắt, Lực dọc và Hình biến dạng."))
        show_vals_t = st.checkbox(
            "Hiện trị số trực tiếp trên biểu đồ M / V / N (chống chồng chữ)",
            value=True,
            key=f"st_s3_show_vals_{ver}",
            help="Bật để in rõ trị số mô-men, lực cắt, lực dọc tại gối dầm, giữa nhịp và 2 đầu cột ngay trên biểu đồ.",
        )
        st.plotly_chart(plot_steel_townhouse_fem_diagram(fem, sel_dir, sel_combo, sel_diag, show_values=show_vals_t), width="stretch")

        be = fem["base_envelope_2way"]
        st.markdown("**Bảng 3.1. Bao Phản lực Chân cột 2D 2 phương ULS:**")
        st.dataframe(
            pd.DataFrame([{"N nén max (kN)": be["N_comp_max_kN"], "N kéo/nhổ (kN)": be["N_uplift_kN"], "|Vx| max (kN)": be["Vx_max_kN"], "|Vy| max (kN)": be["Vy_max_kN"], "|Mx| max (kN·m)": be["Mx_max_kNm"], "|My| max (kN·m)": be["My_max_kNm"]}]),
            width="stretch",
            hide_index=True,
        )

    # ==========================================================================
    # TAB 2: KHUNG KHÔNG GIAN 3D (6 DOF/NÚT) — BIỂU ĐỒ NỘI LỰC 3D THẬT + BẢNG CHI TIẾT
    # ==========================================================================
    with tab_3d:
        render_zone_header(
            "3.2. Giải Khung thép Không gian 3D (6 DOF/nút — Đồng thời 2 phương & Xoắn)",
            "auto",
            "Giải đồng thời toàn bộ cột, dầm chính X và dầm dọc Y trong không gian 3D; vẽ trực tiếp tung độ biểu đồ nội lực 3D bám dọc thanh.",
        )
        s1, s2, s3, s4 = st.columns(4, gap="small")
        s1.metric("Quy mô mô hình 3D", f"{fem_3d['n_nodes']} nút / {fem_3d['n_members']} thanh", f"{fem_3d['n_dofs']} bậc tự do (6 DOF/nút)")
        s2.metric("Cân bằng 3D (ΣFxyz=0)", "ĐẠT" if fem_3d["equilibrium_ok"] else "CẦN SOÁT", f"Sai số max = {fem_3d['max_equilibrium_err_kN']:.4f} kN")
        s3.metric("Chuyển vị đỉnh 3D X / Y", f"{fem_3d['drift_x_3d_mm']} / {fem_3d['drift_y_3d_mm']} mm", f"[H/300] = {srv['top_limit_mm']} mm")
        s4.metric("Cột 3D: N max & Xoắn T", f"{fem_3d['col_N_max_3d_kN']:.1f} kN", f"T max = {fem_3d['max_torsion_kNm']:.2f} kN·m")

        c3a, c3b = st.columns([2.0, 2.2], gap="medium")
        c3_codes = list(fem_3d["combo_results"].keys())
        with c3a:
            sel_3d_c = str(
                st.selectbox(
                    "Chọn Tổ hợp Không gian 3D:",
                    c3_codes,
                    index=c3_codes.index("ULS-3D-BIAX") if "ULS-3D-BIAX" in c3_codes else 0,
                    format_func=lambda k: f"{k} — {fem_3d['combo_results'][k]['desc']}",
                    key=f"st_s3_3d_combo_{ver}",
                    help="Chọn tổ hợp không gian 3D (như ULS-3D-BIAX để xem đồng thời 2 phương X–Y và xoắn).",
                )
            )
        with c3b:
            m3_lbls = {"MY": "Mô-men My", "MZ": "Mô-men Mz", "V": "Lực cắt V", "N": "Lực dọc N", "T": "Xoắn T", "DEFORM": "Biến dạng"}
            sel_3d_m = str(
                st.radio(
                    "Biểu đồ Nội lực 3D:",
                    ["MY", "MZ", "V", "N", "T", "DEFORM"],
                    format_func=lambda k: m3_lbls[k],
                    horizontal=True,
                    key=f"st_s3_3d_mode_{ver}",
                    help="Vẽ trực tiếp tung độ biểu đồ Mô-men My/Mz, Lực cắt V, Lực dọc N, Mô-men xoắn T hoặc Hình biến dạng phóng đại lên khung 3D.",
                )
            )
        st.plotly_chart(plot_steel_space_frame_3d(fem_3d, sel_3d_c, sel_3d_m), width="stretch")

        grp_opts = ["Tất cả thanh 3D", "Cột thép các tầng", "Dầm chính X", "Dầm dọc Y"]
        sel_grp = str(
            st.selectbox(
                f"Lọc bảng nội lực phần tử 3D ({sel_3d_c}):",
                grp_opts,
                index=1,
                key=f"st_s3_3d_filter_{ver}",
                help="Lọc danh sách thanh 3D để kiểm tra chi tiết (N, My, Mz, V, T) từng cấu kiện.",
            )
        )
        mf3 = fem_3d["combo_results"][sel_3d_c]["member_forces"]
        rows_3d = []
        for m in fem_3d["members"]:
            if sel_grp == "Cột thép các tầng" and m.group != "column":
                continue
            if sel_grp == "Dầm chính X" and m.group != "main_beam":
                continue
            if sel_grp == "Dầm dọc Y" and m.group != "tie_beam":
                continue
            f = mf3[m.id]
            rows_3d.append(
                {
                    "Mã thanh 3D": m.id,
                    "Cấu kiện": m.label,
                    "N_i / N_j (kN)": f"{f['N_i']:+.1f} / {f['N_j']:+.1f}",
                    "My_i / giữa / j (kN·m)": f"{f['My_i']:+.1f} / {f['My_mid']:+.1f} / {f['My_j']:+.1f}",
                    "|Mz| (kN·m)": f["Mz_max_abs"],
                    "|V| max (kN)": f["V_max_abs"],
                    "|T| xoắn (kN·m)": f["T_max_abs"],
                }
            )
        st.dataframe(pd.DataFrame(rows_3d), width="stretch", hide_index=True)

        with st.expander("🔩 Bảng Bao Phản lực Chân cột Không gian 3D (6 thành phần Rx, Ry, Rz, Mx, My, Mz)", expanded=False):
            st.dataframe(
                pd.DataFrame(
                    [
                        {
                            "Chân cột 3D": r["label"],
                            "Tọa độ (X,Y)": r["coords_m"],
                            "N nén Rz (kN)": r["Rz_comp_kN"],
                            "N nhổ gió (kN)": r["Rz_uplift_kN"],
                            "Rx / Ry (kN)": f"{r['Rx_max_kN']} / {r['Ry_max_kN']}",
                            "Mx / My (kN·m)": f"{r['Mx_max_kNm']} / {r['My_max_kNm']}",
                            "Mz xoắn (kN·m)": r["Mz_max_kNm"],
                        }
                        for r in fem_3d["base_reactions_3d"]
                    ]
                ),
                width="stretch",
                hide_index=True,
            )

        with st.expander("📝 Thuyết minh Phân tích Nội lực FEM 2 phương & Khung Không gian 3D (6 DOF/nút)", expanded=False):
            st.markdown(build_steel_townhouse_fem_memo(info, fem, fem_3d))

    # ==========================================================================
    # TAB 3: SO SÁNH 2D VS 3D & CHỌN NGUỒN THIẾT KẾ BƯỚC 4–6
    # ==========================================================================
    with tab_cmp:
        render_zone_header(
            "3.3. So sánh Chi tiết Nội lực 2D vs Không gian 3D & Chọn Nguồn Thiết kế",
            "mixed",
            "Đối chiếu trực tiếp độ chênh lệch (%) giữa khung phẳng 2D (tách X–Y) và khung không gian 3D để chọn nguồn nội lực cho Bước 4–6.",
        )
        with st.container(border=True):
            st.markdown(f"**💡 Khuyến nghị kỹ sư:** {fem_3d['recommend_reason']}")
            src_opts = ["2D", "3D"]
            src_lbls = {
                "2D": "📐 Dùng Nội lực Khung phẳng 2D (tách 2 khung X & Y truyền thống)",
                "3D": "🧊 Dùng Nội lực Khung Không gian 3D (xét nén uốn đồng thời 2 phương ULS-3D-BIAX & phân phối tải thực)",
            }
            chosen = str(
                st.radio(
                    "Chọn nguồn nội lực chính thức truyền sang Bước 4 (Thiết kế Deck/Dầm/Cột), Bước 5 (Liên kết) & Bước 6 (Word):",
                    src_opts,
                    index=0 if cur_src == "2D" else 1,
                    format_func=lambda k: src_lbls[k],
                    key=f"st_s3_force_source_{ver}",
                    help="Thay đổi tùy chọn này sẽ cập nhật ngay nội lực tính toán kiểm tra D/C ở Bước 4 và liên kết ở Bước 5.",
                )
            )
            if chosen != cur_src:
                cfg.analysis_force_source = chosen
                st.rerun()

        st.markdown("**Bảng 3.2. Đối chiếu Nội lực & Chuyển vị giữa Khung phẳng 2D và Không gian 3D:**")
        st.dataframe(pd.DataFrame(fem_3d["detailed_compare_2d_3d"]), width="stretch", hide_index=True)
        st.plotly_chart(
            plot_2d_vs_3d_comparison_bar(fem_3d["detailed_compare_2d_3d"], "Biểu đồ So sánh Nội lực & Chuyển vị: Khung 2D vs Không gian 3D (Nhà phố Thép)"),
            width="stretch",
        )

    # ==========================================================================
    # 3.4. PHÂN TÍCH DAO ĐỘNG RIÊNG (MODAL ANALYSIS T1, T2, T3 — TCVN 2737:2023)
    # ==========================================================================
    from core.steel.steel_modal_and_optimizer import run_townhouse_modal_analysis
    from ui.components.steel_townhouse_plots import plot_townhouse_modal_shapes

    modal_res = run_townhouse_modal_analysis(info, fem=fem)
    render_zone_header(
        "3.4. Phân tích Dao động riêng (Modal Analysis T1, T2, T3 & Dạng dao động Mode 1–3)",
        "auto",
        "Giải trực tiếp bài toán trị riêng [K]Φ = ω²[M]Φ từ độ cứng FEM thực tế 2 phương X–Y và kiểm tra ngưỡng gió động TCVN 2737:2023.",
    )
    m1, m2, m3, m4 = st.columns(4, gap="small")
    m1.metric("Chu kỳ cơ bản T1 (Phương X)", f"{modal_res['T1_X_s']:.3f} s", f"f1,X = {modal_res['f1_X_Hz']:.2f} Hz")
    m2.metric("Chu kỳ cơ bản T1 (Phương Y)", f"{modal_res['T1_Y_s']:.3f} s", f"f1,Y = {modal_res['f1_Y_Hz']:.2f} Hz")
    m3.metric("Kinh nghiệm TCVN 9386", f"{modal_res['T1_emp_tcvn9386_s']:.3f} s", f"T = 0.085·H^0.75 • M={modal_res['total_mass_ton']:.0f} T")
    m4.metric("Phân loại Gió động (TCVN 2737)", "CỨNG (Gf=0.85)" if modal_res["is_rigid_wind"] else "MỀM (Xét R)", f"f1_min = {modal_res['f1_min_Hz']:.2f} Hz vs 1.0 Hz")

    if modal_res["is_rigid_wind"]:
        st.success(f"✅ {modal_res['wind_dyn_note']}")
    else:
        st.warning(f"⚠️ {modal_res['wind_dyn_note']}")

    with st.expander("📈 Xem Bảng Chu kỳ Mode 1–3 & Biểu đồ Dạng dao động riêng (Phương X & Y)", expanded=False):
        mode_rows = []
        for dir_k, dir_lbl in (("X", "Phương X (Mặt hông)"), ("Y", "Phương Y (Mặt tiền)")):
            for mo in modal_res[dir_k]["modes"][:3]:
                mode_rows.append(
                    {
                        "Phương": dir_lbl,
                        "Mode": f"Mode {mo['mode']}",
                        "Chu kỳ T (s)": mo["period_s"],
                        "Tần số f (Hz)": mo["freq_Hz"],
                        "KL tham gia (%)": mo["mass_pct"],
                        "Tích lũy (%)": mo["cum_mass_pct"],
                    }
                )
        st.dataframe(pd.DataFrame(mode_rows), width="stretch", hide_index=True)
        st.plotly_chart(plot_townhouse_modal_shapes(modal_res), width="stretch")

    if not modal_res.get("gf_ok", True):
        _rec_gf = float(modal_res.get("recommended_Gf", 1.0))
        _gf_app = float(modal_res.get("gf_applied", 0.85))
        _f1_min = float(modal_res.get("f1_min_Hz", 0.5))
        st.warning(
            f"⚠️ **Hồi tiếp Gió động TCVN 2737:2023 §10.2.7:** Kết cấu mềm ($f_1 = {_f1_min:.2f}$ Hz < 1.0 Hz) "
            f"nhưng Bước 2 đang dùng $G_f = {_gf_app:.2f}$ nhỏ hơn mức khuyến nghị $G_f = {_rec_gf:.2f}$."
        )
        if st.button(
            f"⚡ Cập nhật Hệ số giật gió G_f = {_rec_gf:.2f} & Tính lại Nội lực",
            key=f"st_s3_apply_gf_{ver}",
            type="primary",
            help="Áp dụng hệ số hiệu ứng giật gió động G_f theo TCVN 2737:2023 Mục 10.2.7 dựa trên tần số dao động riêng f1 vừa giải từ Modal Analysis.",
        ):
            info.steel_townhouse.wind_gust_Gf = _rec_gf
            st.rerun()


def render_steel_townhouse_step4_design(info: ProjectInfo, ver: int) -> None:
    """Bước 4: Thiết kế Sàn Deck 2 giai đoạn, Dầm liên hợp Stud & Cột 2 phương theo nguồn nội lực 2D hoặc 3D."""
    cfg = info.steel_townhouse
    cur_src = str(getattr(cfg, "analysis_force_source", "2D") or "2D").upper()
    if cur_src not in ("2D", "3D"):
        cur_src = "2D"

    c_src1, c_src2 = st.columns([2.2, 1.8], gap="medium")
    with c_src1:
        render_zone_header(
            f"4.1. Kiểm tra Sàn Deck, Dầm & Cột 2 phương (Nguồn: {'Không gian 3D' if cur_src == '3D' else 'Khung phẳng 2D'})",
            "auto",
            f"Vật liệu {cfg.steel_grade} • Bê tông sàn Deck {cfg.concrete_grade} — chuyển nhanh nguồn 2D/3D bên phải để đối chiếu D/C.",
        )
    with c_src2:
        new_src = str(
            st.radio(
                "Nguồn nội lực kiểm tra Bước 4:",
                ["2D", "3D"],
                index=0 if cur_src == "2D" else 1,
                format_func=lambda k: "📐 Nội lực 2D" if k == "2D" else "🧊 Nội lực 3D (6 DOF)",
                horizontal=True,
                key=f"st_s4_force_source_{ver}",
                help="Chuyển đổi qua lại giữa nội lực khung phẳng 2D và khung không gian 3D ngay tại Bước 4.",
            )
        )
        if new_src != cur_src:
            cfg.analysis_force_source = new_src
            st.rerun()

    fem, fem_3d_all = get_cached_townhouse_analysis(info)
    fem_3d = fem_3d_all if cur_src == "3D" else None
    des = run_steel_townhouse_design(info, fem_result=fem, cfg=cfg, force_source=cur_src, fem_3d=fem_3d)
    st.session_state[f"_st_fem_cache_{ver}"] = fem
    st.session_state[f"_st_design_cache_{ver}"] = des

    dk = des["deck"]
    k1, k2, k3, k4 = st.columns(4, gap="small")
    k1.metric("Kết luận tổng thể", des["overall_status"], f"Nguồn: {des['force_source']}")
    k2.metric("Tỷ số ứng suất max (D/C)", f"{des['max_dc_ratio']:.3f}", "Yêu cầu ≤ 1.000")
    k3.metric("Sàn Deck 2 giai đoạn", dk["status"], f"D/C={dk['max_dc']:.2f} • Ld={dk['deck_span_m']} m")
    pd_t = des.get("p_delta") or {}
    col_max = max((c["dc_ratio"] for c in des["column_checks"]), default=0.0)
    k4.metric("Cột 2P & Ổn định P-Δ", f"D/C={col_max:.3f} | B2={pd_t.get('B2_max', 1.0):.2f}", f"θ_max = {pd_t.get('theta_max', 0):.3f} ({cfg.col_profile})")

    if des["advice"]:
        st.warning("**Khuyến nghị hiệu chỉnh kỹ thuật:**\n" + "\n".join(f"- {a}" for a in des["advice"]))
    else:
        st.success(f"✅ Toàn bộ Sàn Deck 2 giai đoạn, Dầm liên hợp Đinh Stud, Cột 2 phương (theo nội lực **{des['force_source']}**) và Chuyển vị SLS đều **ĐẠT** chuẩn TCVN 5575:2024!")

    render_steel_townhouse_tcvn_guide("design")
    from core.steel.steel_modal_and_optimizer import optimize_townhouse_sections

    opt_th = optimize_townhouse_sections(info, fem=fem, design=des)
    with st.expander(
        "⚡ Gợi ý & Áp dụng Tiết diện Thép hình Tối ưu 1 chạm (Cột H & Dầm I — Đạt ULS + SLS + P-Δ)",
        expanded=(not des["overall_ok"]),
    ):
        if opt_th["already_optimal"]:
            st.success(f"✅ Tiết diện hiện tại ({opt_th['cur_col']} / {opt_th['cur_mb']}) đã nằm trong vùng kinh tế tối ưu (D/C = {opt_th['cur_dc']:.3f}, khung thép {opt_th['cur_kg']:,.0f} kg).")
        else:
            st.dataframe(
                pd.DataFrame(
                    [
                        {"Phương án": "Hiện tại", "Cột chính": opt_th["cur_col"], "Dầm chính X": opt_th["cur_mb"], "Dầm dọc Y": opt_th["cur_tb"], "Dầm phụ Deck": opt_th.get("cur_sb", cfg.sec_beam_profile), "Max D/C": opt_th["cur_dc"], "KL khung (kg)": opt_th["cur_kg"]},
                        {"Phương án": "Đề xuất Tối ưu", "Cột chính": opt_th["opt_col"], "Dầm chính X": opt_th["opt_mb"], "Dầm dọc Y": opt_th["opt_tb"], "Dầm phụ Deck": opt_th.get("opt_sb", cfg.sec_beam_profile), "Max D/C": opt_th["opt_dc"], "KL khung (kg)": f"{opt_th['opt_kg']:,.1f} ({opt_th['delta_pct']:+.1f}%)"},
                    ]
                ),
                width="stretch",
                hide_index=True,
            )
            if st.button(
                "⚡ Áp dụng ngay Tiết diện Tối ưu cho Nhà phố Khung thép",
                type="primary",
                key=f"st_s4_apply_opt_{ver}",
                help="Tự động cập nhật Cột H, Dầm chính X và Dầm dọc Y theo phương án tối ưu rồi tính lại toàn bộ FEM 2D/3D và Bước 4–6.",
            ):
                for attr, val in opt_th["opt_params"].items():
                    setattr(cfg, attr, val)
                for k_ss in [k for k in list(st.session_state.keys()) if k.startswith("st_s1_")]:
                    del st.session_state[k_ss]
                st.rerun()

    st.plotly_chart(plot_steel_townhouse_dc_map(fem, des), width="stretch")
    with st.expander("🧊 Xem Mô hình 3D Three.js Nhà phố Khung thép (Bấm nút «🎨 Màu D/C» trên thanh công cụ để soi tỷ số ứng suất)", expanded=False):
        render_steel_townhouse_3d_viewer(info, design_result=des, height=440)

    with st.expander("📝 Thuyết minh tính toán chi tiết Sàn Deck 2 giai đoạn, Dầm liên hợp Stud & Cột 2 phương (TCVN 5575:2024)", expanded=False):
        st.markdown(build_steel_townhouse_design_memo(info, des))

    st.markdown("**Bảng 4.1. Kiểm tra Sàn Deck Liên hợp (2 Giai đoạn — Thi công BT ướt & Sử dụng):**")
    st.dataframe(
        pd.DataFrame(
            [
                {"Giai đoạn kiểm tra": "GĐ 1 — Thi công đổ BT ướt (Tôn tự gánh, không chống tạm)", "Mô-men M (kN·m/m)": dk["stage1_M_kNm_m"], "Kiểm tra Bền (D/C)": f"{dk['stage1_eta_str']:.3f} (σ={dk['stage1_sigma_MPa']} MPa)", "Độ võng SLS (mm)": f"{dk['stage1_defl_mm']} / {dk['stage1_defl_lim_mm']} mm", "KL": "ĐẠT" if dk["stage1_ok"] else "KHÔNG ĐẠT"},
                {"Giai đoạn kiểm tra": f"GĐ 2 — Sử dụng liên hợp (h={dk['slab_total_h_mm']}mm, lưới trên {dk['mesh_rebar']})", "Mô-men M (kN·m/m)": f"{dk['stage2_M_kNm_m']} / MRd={dk['stage2_M_cap_kNm_m']}", "Kiểm tra Bền (D/C)": f"{dk['stage2_eta_str']:.3f}", "Độ võng SLS (mm)": f"{dk['stage2_defl_mm']} / {dk['stage2_defl_lim_mm']} mm", "KL": "ĐẠT" if dk["stage2_ok"] else "KHÔNG ĐẠT"},
            ]
        ),
        width="stretch",
        hide_index=True,
    )

    st.markdown("**Bảng 4.2. Kiểm tra Hệ Dầm thép & Đinh chống cắt Stud (TCVN 5575:2024):**")
    st.dataframe(
        pd.DataFrame(
            [
                {"Cấu kiện dầm": b["label"], "Tiết diện": b["profile"], "Nhịp (m)": b["span_m"], "M+ / M- (kN·m)": f"{b['M_pos_kNm']} / {b['M_neg_kNm']}", "V max (kN)": b["V_max_kN"], "Bền / Cắt": f"{b['eta_bending']:.2f} / {b['eta_shear']:.2f}", "Võng SLS (mm)": f"{b['defl_mm']} / {b['defl_lim_mm']}", "Đinh chống cắt Stud": b["stud_note"], "Max D/C": b["max_dc"], "KL": b["status"]}
                for b in des["beam_checks"]
            ]
        ),
        width="stretch",
        hide_index=True,
    )

    st.markdown("**Bảng 4.3. Kiểm tra Cột thép từng tầng chịu Nén uốn 2 phương (TCVN 5575:2024):**")
    st.dataframe(
        pd.DataFrame(
            [
                {"Tầng": c["story_name"], "Tiết diện": c["profile"], "TH bất lợi": c["gov_combo"], "N (kN)": c["N_kN"], "Mx / My (kN·m)": f"{c['Mx_kNm']} / {c['My_kNm']}", "μx / μy (PL.E)": f"{c.get('mu_x', 1.2):.2f} / {c.get('mu_y', 1.2):.2f}", "φ_e / φ_exy": f"{c.get('phi_e', c['phi_x']):.2f} / {c.get('phi_exy', c['phi_y']):.2f}", "Bền": c["eta_strength"], "Ổn định 2P": c["eta_stability"], "Max D/C": c["dc_ratio"], "KL": c["status"]}
                for c in des["column_checks"]
            ]
        ),
        width="stretch",
        hide_index=True,
    )
    render_townhouse_seismic_vib_results(des)
