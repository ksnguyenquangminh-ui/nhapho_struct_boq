"""Giao diện Bước 3 (3 Tab: Khung 2D | Khung Không gian 3D 6-DOF | So sánh 2D–3D & Chọn nguồn) và Bước 4 Khung Zamil."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from core.steel.steel_cache import get_cached_zamil_analysis
from core.steel.zamil_design import PURLIN_CATALOG, design_zamil_purlin, run_zamil_design_checks
from models.project_model import ProjectInfo
from ui.components.steel_3d_threejs import render_zamil_3d_viewer
from ui.components.steel_space_frame_3d_plot import (
    plot_2d_vs_3d_comparison_bar,
    plot_steel_space_frame_3d,
)
from ui.components.steel_zamil_plots import (
    plot_zamil_dc_ratio_map,
    plot_zamil_internal_force_diagram,
)
from ui.components.steel_tcvn_guides import render_zamil_tcvn_guide
from ui.ui_helpers import render_zone_header
from utils.steel_calc_notes import build_zamil_design_memo, build_zamil_fem_memo


def render_zamil_step3_fem(info: ProjectInfo, ver: int) -> None:
    """Bước 3 Khung Zamil: 3 Tab (1. Khung phẳng 2D | 2. Khung Không gian 3D | 3. So sánh 2D vs 3D & Chọn nguồn Thiết kế)."""
    cfg = info.steel_zamil
    fem, fem_3d = get_cached_zamil_analysis(info)
    st.session_state[f"_zamil_fem_cache_{ver}"] = fem
    st.session_state[f"_zamil_fem3d_cache_{ver}"] = fem_3d

    srv = fem["serviceability"]
    mesh = fem["mesh"]
    cur_src = str(getattr(cfg, "analysis_force_source", "2D") or "2D").upper()
    src_badge = "🧊 Khung Không gian 3D (6 DOF)" if cur_src == "3D" else "📐 Khung phẳng 2D"
    st.info(f"**Nguồn nội lực đang chọn cho Thiết kế Bước 4–6:** {src_badge} *(chuyển đổi tại Tab «⚖️ So sánh 2D vs 3D & Chọn nguồn»)*.")
    render_zamil_tcvn_guide("analysis")

    tab_2d, tab_3d, tab_cmp = st.tabs(
        [
            "📐 1. Phân tích Khung phẳng 2D",
            "🧊 2. Phân tích Khung Không gian 3D (6 DOF)",
            "⚖️ 3. So sánh 2D vs 3D & Chọn nguồn Thiết kế",
        ]
    )

    # ==========================================================================
    # TAB 1: KHUNG PHẲNG 2D
    # ==========================================================================
    with tab_2d:
        render_zone_header(
            "3.1. Phân tích FEM 2D Khung vát & Kiểm soát Chuyển vị SLS (TCVN 5575:2024)",
            "auto",
            f"Mô hình gồm {len(mesh['nodes'])} nút và {len(mesh['segments'])} đoạn phần tử chữ I vát; giải đủ {len(fem['combo_results'])} tổ hợp ULS & SLS.",
        )
        m1, m2, m3, m4 = st.columns(4, gap="small")
        m1.metric("Chuyển vị vai cột (SLS)", f"{srv['drift_max_mm']:.2f} mm", f"[{srv['drift_ratio_str']}]={srv['drift_limit_mm']:.1f} mm ({'ĐẠT' if srv['drift_ok'] else 'KHÔNG ĐẠT'})")
        m2.metric("Độ võng đỉnh kèo (SLS)", f"{srv['defl_max_mm']:.2f} mm", f"[{srv['defl_ratio_str']}]={srv['defl_limit_mm']:.1f} mm ({'ĐẠT' if srv['defl_ok'] else 'KHÔNG ĐẠT'})")
        max_m_all = max((g["M_max_abs_kNm"] for g in fem["group_envelope"]), default=0.0)
        m3.metric("Mô-men uốn bao 2D (ULS)", f"{max_m_all:,.1f} kN·m")
        m4.metric("Cân bằng tĩnh học 2D", "ĐẠT (ΣF=0)" if fem["equilibrium_ok"] else "CẦN SOÁT", f"Sai số max = {fem['max_equilibrium_err_kN']:.4f} kN")

        if not srv["drift_ok"] or not srv["defl_ok"]:
            st.warning("⚠️ **Chuyển vị/độ võng vượt giới hạn SLS!** Nên tăng chiều cao vai cột, bề dày bản cánh hoặc chuyển chân cột sang **Ngàm** ở Bước 1.")

        combo_codes = list(fem["combo_results"].keys())
        c_sel1, c_sel2 = st.columns([2.0, 1.8], gap="medium")
        with c_sel1:
            sel_combo = str(
                st.selectbox(
                    "Chọn Tổ hợp Tải trọng 2D:",
                    combo_codes,
                    index=0,
                    format_func=lambda k: f"{k} — {fem['combo_results'][k].desc}",
                    key=f"zm_s3_combo_{ver}",
                    help="Chọn 1 tổ hợp ULS (xem M, V, N) hoặc SLS (xem biến dạng phóng đại).",
                )
            )
        with c_sel2:
            diag_lbls = {"M": "Mô-men M", "V": "Lực cắt V", "N": "Lực dọc N", "DEFORM": "Biến dạng"}
            sel_diag = str(
                st.radio(
                    "Loại biểu đồ 2D:",
                    ["M", "V", "N", "DEFORM"],
                    format_func=lambda k: diag_lbls[k],
                    horizontal=True,
                    key=f"zm_s3_diag_{ver}",
                    help="Chuyển nhanh giữa biểu đồ Mô-men uốn, Lực cắt, Lực dọc và Hình dạng biến dạng 2D.",
                )
            )
        show_vals_z = st.checkbox(
            "Hiện trị số trực tiếp trên biểu đồ M / V / N (chống chồng chữ)",
            value=True,
            key=f"zm_s3_show_vals_{ver}",
            help="Bật để in rõ trị số mô-men, lực cắt, lực dọc ngay trên đường biểu đồ tại chân cột, nách khung, giữa nhịp và đỉnh mái.",
        )
        st.plotly_chart(plot_zamil_internal_force_diagram(fem, sel_combo, sel_diag, show_values=show_vals_z), width="stretch")

        t1, t2 = st.columns(2, gap="medium")
        with t1:
            st.markdown("**Bảng 3.1. Bao Nội lực 2D ULS theo Nhóm cấu kiện chính:**")
            st.dataframe(
                pd.DataFrame(
                    [
                        {"Nhóm cấu kiện": g["group_label"], "|M|_max (kN·m)": g["M_max_abs_kNm"], "TH M": g["M_combo"], "|V|_max (kN)": g["V_max_abs_kN"], "N nén (kN)": g["N_comp_max_kN"], "N nhổ (kN)": g["N_tens_min_kN"]}
                        for g in fem["group_envelope"]
                    ]
                ),
                width="stretch",
                hide_index=True,
            )
        with t2:
            st.markdown("**Bảng 3.2. Bao Phản lực Chân cột 2D ULS:**")
            st.dataframe(
                pd.DataFrame(
                    [
                        {"Chân cột": b["label"], "N nén max (kN)": f"{b['N_comp_max_kN']:.1f} ({b['N_comp_combo']})", "N nhổ gió (kN)": f"{b['N_uplift_kN']:.1f} ({b['N_uplift_combo']})", "Lực ngang Vx": f"{b['Vx_max_kN']:+.1f}", "Mô-men Mz": f"{b['Mz_max_kNm']:+.1f}"}
                        for b in fem["base_envelope"]
                    ]
                ),
                width="stretch",
                hide_index=True,
            )

    # ==========================================================================
    # TAB 2: KHUNG KHÔNG GIAN 3D (6 DOF/NÚT) — BIỂU ĐỒ NỘI LỰC 3D THẬT + BẢNG CHI TIẾT
    # ==========================================================================
    with tab_3d:
        render_zone_header(
            "3.2. Giải Khung thép Không gian 3D (6 DOF/nút — Gió dọc hồi & Hệ giằng chữ X)",
            "auto",
            "Giải đồng thời toàn bộ các khung vát, thanh chống dọc vai/đỉnh và hệ giằng mái/cột chữ X; vẽ tung độ biểu đồ nội lực 3D thực bám dọc từng thanh.",
        )
        s1, s2, s3, s4 = st.columns(4, gap="small")
        s1.metric("Quy mô mô hình 3D", f"{fem_3d['n_nodes']} nút / {fem_3d['n_members']} thanh", f"{fem_3d['n_dofs']} bậc tự do (6 DOF/nút)")
        s2.metric("Cân bằng 3D (ΣFxyz=0)", "ĐẠT" if fem_3d["equilibrium_ok"] else "CẦN SOÁT", f"Sai số max = {fem_3d['max_equilibrium_err_kN']:.4f} kN")
        to_m = fem_3d.get("tension_only_meta") or {}
        s3.metric(
            "Giằng X Tension-Only (Gió hồi)",
            f"{fem_3d['brace_max_axial_kN']:.1f} kN (D/C={fem_3d.get('brace_dc_ratio', 0):.2f})",
            f"{to_m.get('active_tension_braces', 0)} kéo / tắt {to_m.get('deactivated_comp_braces', 0)} nén • ΔY={fem_3d['drift_y_3d_mm']:.1f}mm",
        )
        s4.metric("Mô-men xoắn T max", f"{fem_3d['max_torsion_kNm']:.2f} kN·m", f"Δ_ngang X = {fem_3d['drift_x_3d_mm']:.2f} mm")

        c3a, c3b = st.columns([2.0, 2.2], gap="medium")
        c3_codes = list(fem_3d["combo_results"].keys())
        with c3a:
            sel_3d_c = str(
                st.selectbox(
                    "Chọn Tổ hợp Không gian 3D:",
                    c3_codes,
                    index=c3_codes.index("ULS-1") if "ULS-1" in c3_codes else 0,
                    format_func=lambda k: f"{k} — {fem_3d['combo_results'][k]['desc']}",
                    key=f"zm_s3_3d_combo_{ver}",
                    help="Chọn tổ hợp không gian 3D (ULS-1, ULS-3, ULS-5, ULS-LONG gió dọc hồi, ULS-3D-COMB 2 phương, hoặc SLS).",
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
                    key=f"zm_s3_3d_mode_{ver}",
                    help="Vẽ trực tiếp tung độ biểu đồ Mô-men My/Mz, Lực cắt V, Lực dọc N, Mô-men xoắn T hoặc Hình biến dạng phóng đại lên khung 3D.",
                )
            )
        st.plotly_chart(plot_steel_space_frame_3d(fem_3d, sel_3d_c, sel_3d_m), width="stretch")

        # Bảng Nội lực chi tiết từng phần tử 3D theo tổ hợp đang chọn
        grp_opts = ["Tất cả cấu kiện", "Cột & Kèo khung giữa", "Hệ giằng chữ X & Chống dọc"]
        sel_grp = str(
            st.selectbox(
                f"Lọc bảng nội lực phần tử 3D ({sel_3d_c}):",
                grp_opts,
                index=1,
                key=f"zm_s3_3d_filter_{ver}",
                help="Lọc danh sách thanh 3D để soi chi tiết nội lực (N, My, Mz, V, T) của từng phần tử.",
            )
        )
        cr3 = fem_3d["combo_results"][sel_3d_c]
        mf3 = cr3["member_forces"]
        mid_fi = fem_3d["mid_frame_idx"]
        rows_3d_mems = []
        for m in fem_3d["members"]:
            if sel_grp == "Cột & Kèo khung giữa" and not (m.frame_idx == mid_fi and m.group in ("column", "rafter")):
                continue
            if sel_grp == "Hệ giằng chữ X & Chống dọc" and m.group not in ("brace", "strut"):
                continue
            f = mf3[m.id]
            rows_3d_mems.append(
                {
                    "Mã thanh 3D": m.id,
                    "Cấu kiện": m.label,
                    "N_i / N_j (kN)": f"{f['N_i']:+.1f} / {f['N_j']:+.1f}",
                    "My_i / giữa / j (kN·m)": f"{f['My_i']:+.1f} / {f['My_mid']:+.1f} / {f['My_j']:+.1f}",
                    "|Mz| ngoài MP (kN·m)": f["Mz_max_abs"],
                    "|V| max (kN)": f["V_max_abs"],
                    "|T| xoắn (kN·m)": f["T_max_abs"],
                }
            )
        st.dataframe(pd.DataFrame(rows_3d_mems), width="stretch", hide_index=True)

        with st.expander("🔩 Bảng Bao Phản lực Chân cột Không gian 3D (6 thành phần Rx, Ry, Rz, Mx, My, Mz)", expanded=False):
            st.dataframe(
                pd.DataFrame(
                    [
                        {
                            "Chân cột 3D": r["label"],
                            "Tọa độ (X,Y)": r["coords_m"],
                            "N nén Rz (kN)": r["Rz_comp_kN"],
                            "N nhổ gió (kN)": r["Rz_uplift_kN"],
                            "Rx (kN)": r["Rx_max_kN"],
                            "Ry (kN)": r["Ry_max_kN"],
                            "Mx / My (kN·m)": f"{r['Mx_max_kNm']} / {r['My_max_kNm']}",
                            "Mz xoắn (kN·m)": r["Mz_max_kNm"],
                        }
                        for r in fem_3d["base_reactions_3d"]
                    ]
                ),
                width="stretch",
                hide_index=True,
            )

        with st.expander("📝 Thuyết minh Phân tích Nội lực FEM 2D vát & Không gian 3D (6 DOF/nút)", expanded=False):
            st.markdown(build_zamil_fem_memo(info, fem, fem_3d))

    # ==========================================================================
    # TAB 3: SO SÁNH NỘI LỰC 2D VS 3D & CHỌN NGUỒN THIẾT KẾ BƯỚC 4–6
    # ==========================================================================
    with tab_cmp:
        render_zone_header(
            "3.3. So sánh Chi tiết Nội lực 2D vs Không gian 3D & Chọn Nguồn Thiết kế",
            "mixed",
            "Đối chiếu trực tiếp độ chênh lệch (%) giữa mô hình phẳng 2D và mô hình không gian 3D để chốt nguồn nội lực tính toán Bước 4–6.",
        )
        with st.container(border=True):
            st.markdown(f"**💡 Khuyến nghị kỹ sư:** {fem_3d['recommend_reason']}")
            src_opts = ["2D", "3D"]
            src_lbls = {
                "2D": "📐 Dùng Nội lực Khung phẳng 2D (nhanh, thiên an toàn truyền thống cho khung điển hình)",
                "3D": "🧊 Dùng Nội lực Khung Không gian 3D (xét giằng X, gió dọc hồi & mô-men ngoài mặt phẳng Mz)",
            }
            chosen = str(
                st.radio(
                    "Chọn nguồn nội lực chính thức truyền sang Bước 4 (Kiểm tra Thép), Bước 5 (Liên kết) & Bước 6 (Word):",
                    src_opts,
                    index=0 if cur_src == "2D" else 1,
                    format_func=lambda k: src_lbls[k],
                    key=f"zm_s3_force_source_{ver}",
                    help="Thay đổi tùy chọn này sẽ cập nhật ngay nội lực tính toán kiểm tra D/C ở Bước 4 và liên kết ở Bước 5.",
                )
            )
            if chosen != cur_src:
                cfg.analysis_force_source = chosen
                st.rerun()

        st.markdown("**Bảng 3.3. Đối chiếu Nội lực & Chuyển vị giữa Khung phẳng 2D và Không gian 3D:**")
        st.dataframe(pd.DataFrame(fem_3d["detailed_compare_2d_3d"]), width="stretch", hide_index=True)
        st.plotly_chart(
            plot_2d_vs_3d_comparison_bar(fem_3d["detailed_compare_2d_3d"], "Biểu đồ So sánh Nội lực & Chuyển vị: Khung 2D vs Không gian 3D (Zamil)"),
            width="stretch",
        )


def render_zamil_step4_design(info: ProjectInfo, ver: int) -> None:
    """Bước 4: Kiểm tra Bền – Ổn định Cột/Kèo vát (TCVN 5575:2024) theo nguồn 2D hoặc 3D & Thiết kế Xà gồ Z/C."""
    cfg = info.steel_zamil
    cur_src = str(getattr(cfg, "analysis_force_source", "2D") or "2D").upper()
    if cur_src not in ("2D", "3D"):
        cur_src = "2D"

    c_src1, c_src2 = st.columns([2.2, 1.8], gap="medium")
    with c_src1:
        render_zone_header(
            f"4.1. Kiểm tra Cột & Kèo vát theo TCVN 5575:2024 (Nguồn: {'Không gian 3D' if cur_src == '3D' else 'Khung phẳng 2D'})",
            "auto",
            f"Vật liệu {cfg.steel_grade} — có thể chuyển nhanh nguồn nội lực 2D / 3D bên phải để đối chiếu tỷ số D/C tức thì.",
        )
    with c_src2:
        new_src = str(
            st.radio(
                "Nguồn nội lực kiểm tra Bước 4:",
                ["2D", "3D"],
                index=0 if cur_src == "2D" else 1,
                format_func=lambda k: "📐 Nội lực 2D" if k == "2D" else "🧊 Nội lực 3D (6 DOF)",
                horizontal=True,
                key=f"zm_s4_force_source_{ver}",
                help="Chuyển đổi qua lại giữa nội lực khung phẳng 2D và khung không gian 3D ngay tại Bước 4.",
            )
        )
        if new_src != cur_src:
            cfg.analysis_force_source = new_src
            st.rerun()

    fem, fem_3d_all = get_cached_zamil_analysis(info)
    fem_3d = fem_3d_all if cur_src == "3D" else None
    des = run_zamil_design_checks(info, fem_result=fem, cfg=cfg, force_source=cur_src, fem_3d=fem_3d)
    st.session_state[f"_zamil_fem_cache_{ver}"] = fem
    st.session_state[f"_zamil_design_cache_{ver}"] = des

    k1, k2, k3, k4 = st.columns(4, gap="small")
    k1.metric("Kết luận tổng thể", des["overall_status"], f"Nguồn: {des['force_source']}")
    k2.metric("Tỷ số ứng suất max (D/C)", f"{des['max_dc_ratio']:.3f}", "Yêu cầu ≤ 1.000")
    pd_z = des.get("p_delta") or {}
    k3.metric("Ổn định P-Δ & Hệ số μ", f"θ={pd_z.get('theta', 0):.3f} | B2={pd_z.get('B2', 1.0):.2f}", f"μ_cột (PL.E) = {des.get('mu_x_auto', 1.0):.2f} • Đạt {des['n_segments_total'] - des['n_segments_fail']}/{des['n_segments_total']}")
    k4.metric("Xà gồ mái " + des["purlin"]["profile"], des["purlin"]["status"], f"Bền D/C={des['purlin']['eta_strength']:.2f} • Võng {des['purlin']['deflection_mm']} mm")

    if des["advice"]:
        st.warning("**Khuyến nghị hiệu chỉnh kỹ thuật:**\n" + "\n".join(f"- {a}" for a in des["advice"]))
    else:
        st.success(f"✅ Toàn bộ các đoạn Cột biên, Kèo vát nách/giữa (theo nội lực **{des['force_source']}**), Chuyển vị SLS và Xà gồ mái đều **ĐẠT** theo TCVN 5575:2024!")

    render_zamil_tcvn_guide("design")
    from core.steel.steel_modal_and_optimizer import optimize_zamil_sections

    opt_zm = optimize_zamil_sections(info, fem=fem, design=des)
    with st.expander(
        "⚡ Gợi ý & Áp dụng Tiết diện Vát Tối ưu 1 chạm (Đưa D/C về vùng kinh tế 0.70–0.90 & Đạt SLS)",
        expanded=(not des["overall_ok"]),
    ):
        if opt_zm["already_optimal"]:
            st.success(f"✅ Tiết diện vát hiện tại đã nằm trong vùng kinh tế tối ưu (D/C = {opt_zm['cur_dc']:.3f}, tổng thép khung chính {opt_zm['cur_kg']:,.0f} kg).")
        else:
            st.dataframe(
                pd.DataFrame(
                    [
                        {"Phương án": "Hiện tại", "Cột biên C1": opt_zm["cur_col"], "Kèo vát R1–R2": opt_zm["cur_raf"], "Max D/C": opt_zm["cur_dc"], "KL khung chính (kg)": opt_zm["cur_kg"]},
                        {"Phương án": "Đề xuất Tối ưu", "Cột biên C1": opt_zm["opt_col"], "Kèo vát R1–R2": opt_zm["opt_raf"], "Max D/C": opt_zm["opt_dc"], "KL khung chính (kg)": f"{opt_zm['opt_kg']:,.1f} ({opt_zm['delta_pct']:+.1f}%)"},
                    ]
                ),
                width="stretch",
                hide_index=True,
            )
            if st.button(
                "⚡ Áp dụng ngay Tiết diện Vát Tối ưu cho Khung Zamil",
                type="primary",
                key=f"zm_s4_apply_opt_{ver}",
                help="Tự động cập nhật kích thước vát Cột & Kèo theo phương án tối ưu rồi tính lại toàn bộ FEM 2D/3D và Bước 4–6.",
            ):
                for attr, val in opt_zm["opt_params"].items():
                    setattr(cfg, attr, val)
                for k_ss in [k for k in list(st.session_state.keys()) if k.startswith("zm_s1_")]:
                    del st.session_state[k_ss]
                st.rerun()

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
                    "φ_e / φ_exy": f"{g.get('phi_e', 0):.2f} / {g.get('phi_exy', 0):.2f}",
                    "ÔĐ trong MP": g["eta_stab_in"],
                    "ÔĐ ngoài MP": g["eta_stab_out"],
                    "Max D/C": g["dc_ratio"],
                    "Sườn bụng (Mục 8.5)": g.get("web_stiffener", g["local_note"]),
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
                    {"Đoạn": s["seg_id"], "Tiết diện": s["section_label"], "TH": s["gov_combo"], "N (kN)": s["N_kN"], "M (kN·m)": s["M_kNm"], "V (kN)": s["V_kN"], "φx / φy / φb": f"{s['phi_x']:.2f} / {s['phi_y']:.2f} / {s['phi_b']:.2f}", "D/C": s["dc_ratio"], "KL": s["status"]}
                    for s in des["segment_checks"]
                ]
            ),
            width="stretch",
            hide_index=True,
        )

    render_zone_header(
        "4.2. Thiết kế & Kiểm tra Xà gồ Mái Z/C (Uốn xiên 2 phương & Gió bốc mái)",
        "mixed",
        "Kiểm tra xà gồ thép mạ kẽm cường độ cao dưới đồng thời tải mái đè xuống (DL+LL) và gió bốc mái (0.9DL+W_uplift).",
    )
    with st.container(border=True):
        pc1, pc2, pc3 = st.columns(3, gap="medium")
        p_opts = list(PURLIN_CATALOG.keys())
        cur_p = cfg.purlin_profile if cfg.purlin_profile in p_opts else "Z200x72x20x2.0"
        cfg.purlin_profile = str(pc1.selectbox("Chọn tiết diện xà gồ kiểm tra:", p_opts, index=p_opts.index(cur_p), key=f"zm_s4_purlin_prof_{ver}", help="Chọn nhanh tiết diện xà gồ Z hoặc C mạ kẽm để kiểm tra tức thời độ bền uốn xiên và độ võng B/150."))
        n_sag = int(pc2.selectbox("Số hàng ty giằng xà gồ (Sag rod) mỗi gian:", [0, 1, 2], index=1 if cfg.bay_spacing_m <= 6.5 else 2, key=f"zm_s4_sag_rods_{ver}", help="Ty giằng tròn Ø10–Ø12 giúp giảm mạnh mô-men uốn phụ My theo phương dốc mái."))
        p_chk = design_zamil_purlin(info, fem["loads"], cfg, n_sag_rods=n_sag)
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
