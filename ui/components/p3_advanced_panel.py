"""Cụm công tắc Bật/Tắt & Panel hiển thị kết quả + Thuyết minh TCVN cho 3 tính năng nâng cao Bước 3 (Đợt 11)."""

from __future__ import annotations

from typing import Any, Tuple

import pandas as pd
import streamlit as st

from core.analysis.advanced_and_seismic_guides import ADVANCED_MECHANICS_GUIDES
from core.analysis.advanced_fem_mechanics import build_timoshenko_rigid_zone_memo
from models.project_model import ProjectInfo
from ui.ui_helpers import render_zone_header


def get_advanced_mechanics_opts_tuple(
    info: ProjectInfo,
    include_seismic: bool = False,
) -> Tuple[bool, float, bool, str, float, bool, bool, bool, bool]:
    """Nguồn duy nhất (SSOT) tạo tuple 9 phần tử cho 6 tùy chọn cơ học nâng cao Bước 3 ↔ Bước 4."""
    return (
        bool(getattr(info, "enable_timoshenko_rigid_zones", False)),
        round(float(getattr(info, "rigid_zone_factor", 0.50) or 0.50), 2),
        bool(getattr(info, "enable_seismic_rsa_cqc", False)) and bool(include_seismic),
        str(getattr(info, "rsa_combination_rule", "CQC") or "CQC"),
        round(float(getattr(info, "rsa_damping_ratio", 0.05) or 0.05), 3),
        bool(getattr(info, "enable_global_stability_check", False)),
        bool(getattr(info, "use_eccentric_fem_coords", False)),
        bool(getattr(info, "enable_short_column_fem_3d", False)),
        bool(getattr(info, "enable_ssi_foundation_springs", False)),
    )


def render_advanced_mechanics_toggles(
    info: ProjectInfo,
    ver: int,
    include_seismic: bool,
) -> Tuple[bool, float, bool, str, float, bool, bool, bool, bool]:
    """
    Cụm công tắc Bật/Tắt độc lập 3 tính năng kết cấu nâng cao (mặc định TẮT):
    1. Biến dạng cắt Timoshenko & Vùng nút cứng (TCVN 5574:2018 & TCVN 9386:2012 §4.3.1)
    2. Phân tích Phổ phản ứng đa Mode RSA – CQC / SRSS (TCVN 9386:2012 §4.3.3.3)
    3. Kiểm tra Ổn định Chống lật & Chống trượt tổng thể (TCVN 2737:2023 §5.1, TCVN 9362:2012, TCVN 10304:2025, TCVN 9386:2012)
    """
    any_on = bool(
        getattr(info, "enable_timoshenko_rigid_zones", False)
        or getattr(info, "enable_seismic_rsa_cqc", False)
        or getattr(info, "enable_global_stability_check", False)
        or getattr(info, "use_eccentric_fem_coords", False)
        or getattr(info, "enable_short_column_fem_3d", False)
        or getattr(info, "enable_ssi_foundation_springs", False)
    )
    with st.expander(
        "⚙️ Tùy chọn Cơ học Kết cấu Nâng cao (Timoshenko/Nút cứng • Phổ đa mode RSA–CQC • Ổn định Lật/Trượt — Bật/Tắt độc lập)",
        expanded=any_on,
    ):
        st.caption(
            "💡 Mặc định các tùy chọn nâng cao **TẮT** để giữ quy trình tiêu chuẩn nhanh gọn. "
            "Kỹ sư có thể bật/tắt từng hạng mục độc lập khi cần phân tích chuyên sâu (kèm thuyết minh trích dẫn rõ điều khoản TCVN)."
        )
        c1, c2, c3 = st.columns(3, gap="small")

        with c1:
            en_tim = st.checkbox(
                "✍️ Biến dạng cắt Timoshenko & Vùng nút cứng",
                value=bool(getattr(info, "enable_timoshenko_rigid_zones", False)),
                key=f"p3_adv_timoshenko_{ver}",
                help=(
                    "Bật để kể biến dạng cắt Timoshenko (Φ = 12EI/(κGAL₀²), κ=5/6) và vùng nút cứng đầu thanh dầm–cột "
                    "trong ma trận độ cứng FEM 2D & 3D theo TCVN 5574:2018 & TCVN 9386:2012 §4.3.1. Tắt để dùng phần tử Euler–Bernoulli tâm-đến-tâm."
                ),
            )
            rz_fac = float(getattr(info, "rigid_zone_factor", 0.50) or 0.50)
            if en_tim:
                rz_fac = float(
                    st.slider(
                        "Hệ số vùng nút cứng ρ_rz (TCVN 9386 §4.3.1):",
                        min_value=0.0,
                        max_value=1.0,
                        value=max(0.0, min(1.0, rz_fac)),
                        step=0.05,
                        key=f"p3_adv_rz_fac_{ver}",
                        help=(
                            "Tỷ lệ cứng hóa đoạn giao nút dầm–cột (a = ρ_rz · h_gối / 2): "
                            "0.0 = chỉ xét cắt Timoshenko không cứng nút; 0.50 = khuyến nghị cho khung BTCT kể nứt cục bộ nút; 1.0 = ngàm cứng tới mép cột."
                        ),
                    )
                )
            info.enable_timoshenko_rigid_zones = bool(en_tim)
            info.rigid_zone_factor = round(rz_fac, 2)

        with c2:
            en_rsa = st.checkbox(
                "✍️ Phổ phản ứng đa Mode RSA – CQC / SRSS (3D)",
                value=bool(getattr(info, "enable_seismic_rsa_cqc", False)),
                key=f"p3_adv_rsa_{ver}",
                disabled=not include_seismic,
                help=(
                    "Bật (khi đã bật Động đất) để giải phổ phản ứng đa mode trên nền Modal Eigenvalue 3D và tổ hợp CQC/SRSS "
                    "theo TCVN 9386:2012 §4.3.3.3 (chặn dưới ≥ 85% lực cắt đáy ELF), hợp nhất trực tiếp vào bao nội lực dầm & cột 3D."
                ),
            )
            rsa_rule = str(getattr(info, "rsa_combination_rule", "CQC") or "CQC")
            rsa_zeta = float(getattr(info, "rsa_damping_ratio", 0.05) or 0.05)
            if en_rsa and include_seismic:
                rsa_rule = str(
                    st.selectbox(
                        "Quy tắc tổ hợp Mode (TCVN 9386 §4.3.3.3.2):",
                        ["CQC", "SRSS"],
                        index=0 if rsa_rule.upper() != "SRSS" else 1,
                        key=f"p3_adv_rsa_rule_{ver}",
                        help="CQC (Complete Quadratic Combination): bắt buộc khi có các mode gần chu kỳ / xoắn liên kết (T_j/T_i > 0.9); SRSS: khi các mode tách biệt.",
                    )
                )
                rsa_zeta = float(
                    st.number_input(
                        "Tỷ số cản nhớt ζ (TCVN 9386 §3.2.2.2):",
                        min_value=0.01,
                        max_value=0.15,
                        value=max(0.01, min(0.15, rsa_zeta)),
                        step=0.01,
                        format="%.2f",
                        key=f"p3_adv_rsa_zeta_{ver}",
                        help="Tỷ số cản nhớt kết cấu dùng cho ma trận tương quan CQC (mặc định ζ = 0.05 = 5% cho kết cấu BTCT toàn khối theo TCVN 9386:2012).",
                    )
                )
            elif not include_seismic:
                st.caption("ℹ️ Bật «Tải trọng Động đất» phía trên để kích hoạt RSA đa mode.")
            info.enable_seismic_rsa_cqc = bool(en_rsa)
            info.rsa_combination_rule = rsa_rule
            info.rsa_damping_ratio = round(rsa_zeta, 3)

        with c3:
            en_stab = st.checkbox(
                "✍️ Kiểm tra Ổn định Chống lật & Chống trượt tổng thể",
                value=bool(getattr(info, "enable_global_stability_check", False)),
                key=f"p3_adv_stability_{ver}",
                help=(
                    "Bật để kiểm tra hệ số an toàn chống lật K_lật = M_giữ / M_lật và chống trượt K_trượt = F_giữ / V_đáy "
                    "cho toàn nhà theo cả 2 phương X–Y dưới Gió (TCVN 2737:2023 §5.1) và Động đất (TCVN 9386:2012), xét nền móng nông/cọc/vách hầm (TCVN 9362 & 10304)."
                ),
            )
            info.enable_global_stability_check = bool(en_stab)
            if en_stab:
                st.caption(
                    "📌 Ngưỡng chuẩn TCVN:\n"
                    "• Gió ULS: $K_{\\text{lật}} \\ge 1.50$, $K_{\\text{trượt}} \\ge 1.30$\n"
                    "• Động đất: $K_{\\text{lật}} \\ge 1.25$, $K_{\\text{trượt}} \\ge 1.15$"
                )

        st.divider()
        c4, c5, c6 = st.columns(3, gap="small")
        with c4:
            en_ecc = st.checkbox(
                "✍️ Tọa độ tâm cột thực SSOT & Giật cấp cột",
                value=bool(getattr(info, "use_eccentric_fem_coords", False)),
                key=f"p3_adv_ecc_coords_{ver}",
                help=(
                    "Bật để dùng đúng tọa độ tâm cột thực đã ép biên từ Tab 1 trong FEM 2D/3D (nhịp tim-tim thực tế) "
                    "và tự cộng ngẫu lực lệch tâm ΔM = N·Δe khi cột giảm tiết diện lên tầng trên theo TCVN 5574:2018 §8.1.2.4. "
                    "Tắt để dùng tọa độ đường lưới trục (thiên an toàn cho mô-men nhịp)."
                ),
            )
            info.use_eccentric_fem_coords = bool(en_ecc)
        with c5:
            en_sc3d = st.checkbox(
                "✍️ Cột ngắn chiếu nghỉ cầu thang (Nút H/2 — 3D)",
                value=bool(getattr(info, "enable_short_column_fem_3d", False)),
                key=f"p3_adv_shortcol_{ver}",
                disabled=not bool(getattr(getattr(info, "stairwell", None), "enabled", False)),
                help=(
                    "Bật (khi công trình có bật cầu thang ở Tab 1) để chèn nút trung gian tại cao độ H/2 và dầm chiếu nghỉ vào FEM 3D, "
                    "phản ánh đúng hiệu ứng cột ngắn hút lực cắt gió/động đất theo TCVN 9386:2012 §5.4.3."
                ),
            )
            info.enable_short_column_fem_3d = bool(en_sc3d)
        with c6:
            en_ssi = st.checkbox(
                "✍️ Tương tác Đất – Kết cấu SSI (Lò xo nền 6 DOF)",
                value=bool(getattr(info, "enable_ssi_foundation_springs", False)),
                key=f"p3_adv_ssi_{ver}",
                help=(
                    "Bật để thay gối ngàm cứng tuyệt đối ở chân cột bằng gối lò xo đàn hồi 6 DOF tính từ E0 đất nền (TCVN 9362:2012) "
                    "hoặc độ cứng dọc trục/ngang nhóm cọc EA/L (TCVN 10304:2025), phản ánh lún lệch đàn hồi vào nội lực khung & giằng móng."
                ),
            )
            info.enable_ssi_foundation_springs = bool(en_ssi)

        with st.expander(
            "📖 Hướng dẫn chi tiết 6 bài toán cơ học nâng cao (Ý nghĩa • Chọn theo TCVN • Ảnh hưởng kết cấu • Cấu tạo đặc biệt)",
            expanded=False,
        ):
            gt1, gt2, gt3, gt4, gt5, gt6 = st.tabs(
                [
                    "1️⃣ Timoshenko & Nút cứng",
                    "2️⃣ Phổ RSA – CQC",
                    "3️⃣ Ổn định Lật/Trượt",
                    "4️⃣ Tâm cột SSOT & Giật cấp",
                    "5️⃣ Cột ngắn H/2",
                    "6️⃣ Lò xo nền SSI",
                ]
            )
            with gt1:
                st.markdown(ADVANCED_MECHANICS_GUIDES["timoshenko_rigid_zones"])
            with gt2:
                st.markdown(ADVANCED_MECHANICS_GUIDES["rsa_cqc"])
            with gt3:
                st.markdown(ADVANCED_MECHANICS_GUIDES["global_stability"])
            with gt4:
                st.markdown(ADVANCED_MECHANICS_GUIDES["eccentric_fem_coords"])
            with gt5:
                st.markdown(ADVANCED_MECHANICS_GUIDES["short_column_fem_3d"])
            with gt6:
                st.markdown(ADVANCED_MECHANICS_GUIDES["ssi_foundation_springs"])

        with st.expander(
            "📘 Sổ tay Kiểm chứng Thuật toán độc lập (Verification Manual — Đối chiếu Giải tích / ETABS / SAFE)",
            expanded=False,
        ):
            from core.analysis.verification_benchmarks import run_verification_manual_benchmarks

            vb_res = run_verification_manual_benchmarks()
            st.dataframe(
                pd.DataFrame(
                    [
                        {
                            "🤖 Mã": r["code"],
                            "🤖 Bài toán chuẩn": r["case"],
                            "🤖 Nguồn đối chiếu": r["ref_standard"],
                            "🤖 Lý thuyết / Chuẩn": r["theory_val"],
                            "🤖 Kết quả phần mềm": r["app_val"],
                            "🤖 Sai số (%)": r["err_pct"],
                            "🤖 Kết luận": "✅ ĐẠT" if r["ok"] else "❌ LỆCH",
                        }
                        for r in vb_res["rows"]
                    ]
                ),
                width="stretch",
                hide_index=True,
            )
            st.markdown(vb_res["memo_md"])

    return (
        bool(en_tim), round(rz_fac, 2), bool(en_rsa) and bool(include_seismic),
        str(rsa_rule), round(rsa_zeta, 3), bool(en_stab),
        bool(en_ecc), bool(en_sc3d), bool(en_ssi),
    )


def render_advanced_mechanics_results_panel(info: ProjectInfo, res: Any, ver: int, mode: str = "3D") -> None:
    """Hiển thị kết quả chi tiết & Thuyết minh TCVN của các tính năng nâng cao đang bật."""
    if res is None:
        return
    adv_opts = getattr(res, "advanced_options", None) or {}
    en_tim = bool(adv_opts.get("enable_timoshenko_rigid_zones", False))
    rsa_res = getattr(res, "rsa_analysis", None) or {}
    stab_res = getattr(res, "stability_summary", None) or {}
    ssi_res = adv_opts.get("ssi_summary") or {}
    sc_res = adv_opts.get("short_col_summary") or {}
    step_res = adv_opts.get("step_ecc_summary") or {}
    has_any = (
        en_tim
        or bool(rsa_res.get("ok"))
        or bool(stab_res.get("enabled"))
        or bool(ssi_res.get("enabled"))
        or bool(sc_res.get("enabled"))
        or bool(step_res.get("enabled"))
    )
    if not has_any:
        return

    with st.expander(
        f"🔬 Kết quả & Thuyết minh Cơ học Kết cấu Nâng cao ({mode} — Chuẩn TCVN)",
        expanded=False,
    ):
        render_zone_header(
            f"Các mô-đun nâng cao đang kích hoạt ({mode})",
            "auto",
            "Toàn bộ công thức, ký hiệu thông số và điều khoản TCVN đều được minh bạch hóa để kỹ sư thẩm tra trực tiếp",
        )

        # 1. Timoshenko & Rigid End-Zones
        if en_tim:
            st.markdown("##### 1️⃣ Biến dạng cắt Timoshenko & Vùng nút cứng (TCVN 5574:2018 & TCVN 9386:2012 §4.3.1)")
            rz_f = float(adv_opts.get("rigid_zone_factor", 0.50) or 0.50)
            st.success(
                f"✅ Đã áp dụng phần tử thanh **Timoshenko ($\\kappa = 5/6$)** & **Vùng nút cứng ($\\rho_{{rz}} = {rz_f:.2f}$)** "
                f"vào ma trận độ cứng FEM {mode} (kể cả độ cứng nứt SLS & Modal)."
            )
            st.markdown(
                build_timoshenko_rigid_zone_memo(
                    enabled=True,
                    rigid_zone_factor=rz_f,
                    sample_beam_b_mm=int(info.preliminary.main_beam_b_mm),
                    sample_beam_h_mm=int(info.preliminary.main_beam_h_mm),
                    sample_beam_L_m=float(max(info.grid.x_spans_m or [4.5])),
                    sample_col_h_mm=int(info.preliminary.col_h_mm),
                )
            )
            st.divider()

        # 2. RSA – CQC / SRSS
        if rsa_res.get("ok"):
            st.markdown(f"##### 2️⃣ Phân tích Phổ phản ứng đa Mode RSA ({rsa_res.get('rule', 'CQC')}) — TCVN 9386:2012 §4.3.3.3")
            r1, r2, r3, r4 = st.columns(4)
            r1.metric("Tổng KL hữu hiệu ΣUX / ΣUY", f"{rsa_res['sum_UX_pct']:.1f}% / {rsa_res['sum_UY_pct']:.1f}%", "✅ ≥ 90%" if rsa_res["mass_90_ok"] else "⚠️ < 90%")
            r2.metric("Lực cắt đáy RSA X (sau scale)", f"{rsa_res['Vb_RSA_X_scaled_kN']:.1f} kN", f"scale ×{rsa_res['scale_factor_X']:.2f} vs ELF {rsa_res['Vb_ELF_X_kN']:.1f}")
            r3.metric("Lực cắt đáy RSA Y (sau scale)", f"{rsa_res['Vb_RSA_Y_scaled_kN']:.1f} kN", f"scale ×{rsa_res['scale_factor_Y']:.2f} vs ELF {rsa_res['Vb_ELF_Y_kN']:.1f}")
            r4.metric("Tổ hợp / Cản nhớt", f"{rsa_res['rule']} ({rsa_res['n_modes_used']} mode)", f"ζ = {rsa_res['damping_zeta']:.2f}")

            if rsa_res.get("story_rows"):
                st.dataframe(
                    pd.DataFrame(
                        [
                            {
                                "🤖 Tầng": r["story_name"],
                                "🤖 V_RSA X (kN)": r["V_RSA_X_kN"],
                                "🤖 V_ELF X (kN)": r["V_ELF_X_kN"],
                                "🤖 Lệch X (%)": f"{r['diff_X_pct']:+.1f}%",
                                "🤖 V_RSA Y (kN)": r["V_RSA_Y_kN"],
                                "🤖 V_ELF Y (kN)": r["V_ELF_Y_kN"],
                                "🤖 Lệch Y (%)": f"{r['diff_Y_pct']:+.1f}%",
                            }
                            for r in rsa_res["story_rows"]
                        ]
                    ),
                    width="stretch",
                    hide_index=True,
                )
            st.markdown(rsa_res.get("memo_md", ""))
            st.divider()

        # 3. Ổn định Chống lật & Chống trượt tổng thể
        if stab_res.get("enabled"):
            st.markdown("##### 3️⃣ Kiểm tra Ổn định Chống lật & Chống trượt tổng thể (TCVN 2737:2023 • TCVN 9362:2012 • TCVN 10304:2025 • TCVN 9386:2012)")
            s1, s2, s3, s4 = st.columns(4)
            s1.metric("Tĩnh tải giữ ổn định G_k", f"{stab_res['G_dead_std_kN']:,.1f} kN", f"0.9·G_k (TCVN 2737 §5.1)")
            s2.metric("Hệ số chống lật min K_lật", f"{stab_res['min_K_overturn']:.2f}", "✅ ĐẠT" if all(c["overturn_ok"] for c in stab_res.get("cases", [])) else "❌ KHÔNG ĐẠT")
            s3.metric("Hệ số chống trượt min K_trượt", f"{stab_res['min_K_slide']:.2f}", "✅ ĐẠT" if all(c["slide_ok"] for c in stab_res.get("cases", [])) else "❌ KHÔNG ĐẠT")
            s4.metric("Kết luận Ổn định tổng thể", "✅ ĐẠT" if stab_res.get("ok") else "❌ KHÔNG ĐẠT", f"Df_eff = {stab_res['Df_eff_m']:.2f} m")

            if stab_res.get("cases"):
                st.dataframe(
                    pd.DataFrame(
                        [
                            {
                                "🤖 Trường hợp tải": c["load_case"],
                                "🤖 Phương": c["direction"],
                                "🤖 V_đáy (kN)": c["V_base_kN"],
                                "🤖 M_lật (kNm)": c["M_overturn_kNm"],
                                "🤖 M_giữ (kNm)": c["M_resist_kNm"],
                                "🤖 K_lật / [GH]": f"{c['K_overturn']:.2f} / {c['K_overturn_lim']:.2f}",
                                "🤖 K_trượt / [GH]": f"{c['K_slide']:.2f} / {c['K_slide_lim']:.2f}",
                                "🤖 Tiêu chuẩn": c["standard_ref"],
                                "🤖 Kết luận": "✅ ĐẠT" if c["ok"] else "❌ KHÔNG ĐẠT",
                            }
                            for c in stab_res["cases"]
                        ]
                    ),
                    width="stretch",
                    hide_index=True,
                )
            st.markdown(stab_res.get("memo_md", ""))

        # 4. Tọa độ tâm cột thực SSOT & Ngẫu lực giật cấp cột
        if step_res.get("enabled"):
            st.divider()
            st.markdown("##### 4️⃣ Tọa độ tâm cột thực SSOT & Ngẫu lực giật cấp cột (TCVN 5574:2018 §8.1.2.4)")
            if step_res.get("items"):
                st.dataframe(
                    pd.DataFrame(
                        [
                            {
                                "🤖 Trục": it["axis_id"],
                                "🤖 Đổi tiết diện": f"{it['story_below']} → {it['story_above']}",
                                "🤖 N_trên (kN)": it["N_above_des_kN"],
                                "🤖 Δex (mm)": it["dex_mm"],
                                "🤖 Δey (mm)": it["dey_mm"],
                                "🤖 ΔMx (kNm)": it["dMx_kNm"],
                                "🤖 ΔMy (kNm)": it["dMy_kNm"],
                            }
                            for it in step_res["items"]
                        ]
                    ),
                    width="stretch",
                    hide_index=True,
                )
            st.markdown(step_res.get("memo_md", ""))

        # 5. Cột ngắn chiếu nghỉ cầu thang H/2
        if sc_res.get("enabled"):
            st.divider()
            st.markdown("##### 5️⃣ Cột ngắn chiếu nghỉ cầu thang — Nút trung gian H/2 (TCVN 9386:2012 §5.4.3)")
            if sc_res.get("rows"):
                st.dataframe(
                    pd.DataFrame(
                        [
                            {
                                "🤖 Cột ngắn": r["col_id"],
                                "🤖 Tầng": r["story_name"],
                                "🤖 Trục": r["axis_label"],
                                "🤖 H_ngắn (m)": r["H_short_m"],
                                "🤖 V_max (kN)": r["V_max_kN"],
                                "🤖 M_max (kNm)": r["M_max_kNm"],
                            }
                            for r in sc_res["rows"]
                        ]
                    ),
                    width="stretch",
                    hide_index=True,
                )
            st.markdown(sc_res.get("memo_md", ""))

        # 6. Tương tác Đất – Kết cấu SSI (Lò xo nền 6 DOF)
        if ssi_res.get("enabled"):
            st.divider()
            st.markdown("##### 6️⃣ Tương tác Đất – Kết cấu SSI — Gối lò xo nền 6 DOF (TCVN 9362:2012 & TCVN 10304:2025)")
            si1, si2, si3, si4 = st.columns(4)
            si1.metric("Độ cứng đứng TB Kz", f"{ssi_res.get('avg_Kz_kN_m', 0.0):,.0f} kN/m", f"E0 = {ssi_res.get('E0_MPa', 0.0):.1f} MPa")
            si2.metric("Độ cứng ngang TB Kx,y", f"{ssi_res.get('avg_Kx_kN_m', 0.0):,.0f} kN/m", str(ssi_res.get("foundation_type", "")))
            si3.metric("Lún đàn hồi cực đại w_max", f"{ssi_res.get('max_settlement_mm', 0.0):.2f} mm", "Tổ hợp SLS-1")
            si4.metric("Lún lệch đàn hồi Δw", f"{ssi_res.get('diff_settlement_mm', 0.0):.2f} mm", f"w_min = {ssi_res.get('min_settlement_mm', 0.0):.2f} mm")
            if ssi_res.get("rows"):
                st.dataframe(
                    pd.DataFrame(
                        [
                            {
                                "🤖 Trục": r["axis_id"],
                                "🤖 Loại móng": r["type"],
                                "🤖 Kz (kN/m)": r["Kz_kN_m"],
                                "🤖 Kx,y (kN/m)": r["Kx_kN_m"],
                                "🤖 N_tc (kN)": r.get("N_std_kN", 0.0),
                                "🤖 Lún w (mm)": r.get("w_elastic_mm", 0.0),
                            }
                            for r in ssi_res["rows"]
                        ]
                    ),
                    width="stretch",
                    hide_index=True,
                )
            st.markdown(ssi_res.get("memo_md", ""))
