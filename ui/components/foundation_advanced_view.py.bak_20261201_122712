"""Giao diện Kiểm tra Lún cộng tầng (TCVN 9362:2012) & Móng lệch tâm biên / Đà kiềng gánh lệch tâm tại Bước 4."""

from typing import Any, Dict

import pandas as pd
import streamlit as st

from core.design.foundation_settlement_eccentric import (
    calc_foundation_settlement_tcvn9362,
    design_eccentric_footing_and_strap_beam,
    infer_default_edge_eccentricity_m,
    plot_settlement_stress_profile_2d,
)
from models.project_model import ProjectInfo
from models.result_model import ProjectResults

_PLOTLY_CFG = {"scrollZoom": True, "doubleClick": "reset", "displayModeBar": "hover", "displaylogo": False}


def render_foundation_settlement_and_strap_panel(
    info: ProjectInfo,
    results: ProjectResults,
    sel_f: Dict[str, Any],
    ver: int,
) -> None:
    """Hiển thị 2 khối kiểm tra nâng cao ngay trong Tab Thiết kế Móng (Bước 4)."""
    fid = str(sel_f.get("foundation_id", "M1"))
    dark_bg = bool(st.session_state.get("plan_dark_bg", True))

    # ==========================================================================
    # 1. KIỂM TRA LÚN CỘNG TẦNG (TCVN 9362:2012 — PHỤ LỤC C & E)
    # ==========================================================================
    settle = calc_foundation_settlement_tcvn9362(info, sel_f, s_allow_mm=80.0)
    with st.expander(
        f"📉 Kiểm tra Lún cộng tầng (TCVN 9362:2012) — Móng {fid}: {settle['status_label']} "
        f"(S = {settle['S_total_mm']:.1f} / {settle['S_allow_mm']:.0f} mm | H_a = {settle['Ha_m']:.2f} m)",
        expanded=(not settle["ok"]),
    ):
        k1, k2, k3, k4 = st.columns(4)
        k1.metric("🤖 Độ lún ổn định S", f"{settle['S_total_mm']:.2f} mm", f"[S] = {settle['S_allow_mm']:.0f} mm ({settle['status_label']})")
        k2.metric("🤖 Tầng chịu nén H_a", f"{settle['Ha_m']:.2f} m", f"{len(settle['layer_rows'])} lớp phân tố")
        k3.metric("🤖 Áp lực gây lún p_gl", f"{settle['p_gl_kPa']:.1f} kPa", f"σ_zg0 = {settle['sigma_zg0_kPa']:.1f} kPa")
        k4.metric("🤖 Kích thước tính lún", f"{settle['L_eff_m']}×{settle['B_eff_m']} m", f"Cao độ đáy -{settle['z_base_m']:.1f} m")

        c_chart, c_tbl = st.columns([1.05, 1.15], gap="small")
        with c_chart:
            st.plotly_chart(
                plot_settlement_stress_profile_2d(settle, dark_bg=dark_bg),
                use_container_width=True,
                key=f"p4_fnd_settle_fig_{fid}_{ver}",
                config=_PLOTLY_CFG,
            )
        with c_tbl:
            st.caption("📋 Chi tiết cộng lún từng lớp phân tố (TCVN 9362:2012 §4.6.28):")
            st.dataframe(pd.DataFrame(settle["layer_rows"]), use_container_width=True, hide_index=True, height=345)

        st.markdown(settle["memo_md"])

        if len(results.foundation_results) >= 2 and st.checkbox(
            f"📋 Quét kiểm tra Lún & Độ lún lệch tương đối (ΔS/L ≤ 0.002) cho toàn bộ {len(results.foundation_results)} móng",
            value=False,
            key=f"p4_fnd_settle_all_{ver}",
        ):
            all_s = [calc_foundation_settlement_tcvn9362(info, fr, s_allow_mm=80.0) for fr in results.foundation_results]
            s_max = max(x["S_total_mm"] for x in all_s)
            s_min = min(x["S_total_mm"] for x in all_s)
            min_span_mm = max(2500.0, min(info.grid.x_spans_m + info.grid.y_spans_m) * 1000.0)
            rel_diff = (s_max - s_min) / min_span_mm
            st.dataframe(
                pd.DataFrame(
                    [
                        {
                            "🤖 Móng": x["foundation_id"],
                            "🤖 Trục": x["axis_id"],
                            "🤖 p_gl (kPa)": x["p_gl_kPa"],
                            "🤖 H_a (m)": x["Ha_m"],
                            "🤖 Lún S (mm)": x["S_total_mm"],
                            "🤖 [S] (mm)": x["S_allow_mm"],
                            "🤖 Kết luận": x["status_label"],
                        }
                        for x in all_s
                    ]
                ),
                use_container_width=True,
                hide_index=True,
            )
            if rel_diff <= 0.002:
                st.success(f"✅ Độ lún lệch tương đối lớn nhất: **ΔS/L = ({s_max:.1f} − {s_min:.1f}) / {min_span_mm:.0f} = {rel_diff:.5f} ≤ 0.002** → ĐẠT.")
            else:
                st.warning(f"⚠️ Độ lún lệch tương đối **ΔS/L = {rel_diff:.5f} > 0.002** — nên tăng độ cứng hệ đà kiềng hoặc cân bằng lại kích thước đáy móng.")

    # ==========================================================================
    # 2. MÓNG LỆCH TÂM BIÊN RANH ĐẤT & THIẾT KẾ ĐÀ KIỀNG GÁNH LỆCH TÂM (STRAP BEAM)
    # ==========================================================================
    def_e, def_l_strap, e_reason = infer_default_edge_eccentricity_m(info, sel_f)
    from models.project_model import get_effective_tie_beam_dims

    _gm_b_def, _gm_h_def = get_effective_tie_beam_dims(info)
    _b_opts_s = sorted({200, 220, 250, 300, 350, 400, int(_gm_b_def)})
    _h_opts_s = sorted({350, 400, 450, 500, 550, 600, 700, 800, int(_gm_h_def)})
    with st.expander(
        f"⚖️ Kiểm toán Lệch tâm ranh đất trên Giằng móng ({_gm_b_def}×{_gm_h_def} mm) — Móng biên {fid} (gợi ý e = {def_e:.2f} m)",
        expanded=(def_e >= 0.25),
    ):
        st.caption(
            f"📌 Nhận diện tự động: {e_reason}. "
            "Đây là bước **kiểm toán bổ sung hiệu ứng lệch tâm ranh đất** ngay trên chính thanh Giằng móng đã khai báo của công trình (không phải thêm hệ dầm mới)."
        )
        i1, i2, i3, i4 = st.columns(4, gap="small")
        with i1:
            e_in = st.number_input(
                "✍️ Độ lệch tâm e (m)",
                min_value=0.0,
                max_value=1.20,
                value=float(def_e),
                step=0.05,
                key=f"p4_strap_e_{fid}_{ver}",
            )
        with i2:
            l_in = st.number_input(
                "✍️ Nhịp nối sang cột trong L_đk (m)",
                min_value=1.8,
                max_value=8.0,
                value=float(def_l_strap),
                step=0.1,
                key=f"p4_strap_l_{fid}_{ver}",
            )
        with i3:
            b_in = st.selectbox("✍️ Rộng giằng móng b (mm)", _b_opts_s, index=_b_opts_s.index(int(_gm_b_def)), key=f"p4_strap_b_{fid}_{ver}")
        with i4:
            h_in = st.selectbox("✍️ Cao giằng móng h (mm)", _h_opts_s, index=_h_opts_s.index(int(_gm_h_def)), key=f"p4_strap_h_{fid}_{ver}")

        if e_in <= 0.01:
            st.info("ℹ️ Độ lệch tâm `e = 0.00 m` (móng đặt đúng tâm). Tăng `e > 0` nếu cần kiểm tra dịch tâm móng tránh lấn ranh đất.")
        else:
            strap = design_eccentric_footing_and_strap_beam(
                info=info,
                found_rec=sel_f,
                eccentricity_m=e_in,
                strap_span_m=l_in,
                strap_b_mm=int(b_in),
                strap_h_mm=int(h_in),
            )
            m1, m2, m3, m4 = st.columns(4)
            m1.metric("🤖 M⁻ Đà kiềng (căng trên)", f"{strap['M_strap_top_kNm']:.1f} kNm", f"Mu = {strap['Mu_strap_kNm']:.1f} kNm")
            m2.metric("🤖 Thép TRÊN chịu kéo", strap["top_rebar_label"], f"Thép dưới: {strap['bot_rebar_label']}")
            m3.metric("🤖 Cốt đai chịu cắt", strap["stirrup_label"], f"V = {strap['V_strap_kN']:.1f} / Qu = {strap['Qu_strap_kN']:.1f} kN")
            m4.metric("🤖 Kết luận hệ móng+ĐK", strap["status_label"], f"ΔN cột trong = {strap['dN_inner_des_kN']:.1f} kN")

            c_cmp1, c_cmp2 = st.columns(2, gap="small")
            with c_cmp1:
                if strap["no_strap_ok"]:
                    st.info(f"**Không đà kiềng:** {strap['no_strap_desc']} (Đạt)")
                else:
                    st.error(f"**Không đà kiềng:** {strap['no_strap_desc']}")
            with c_cmp2:
                if strap["with_strap_ok"]:
                    st.success(f"**Có đà kiềng gánh ({strap['strap_section']}):** {strap['with_strap_desc']}")
                else:
                    st.warning(f"**Có đà kiềng gánh ({strap['strap_section']}):** {strap['with_strap_desc']}")

            st.markdown(strap["memo_md"])
