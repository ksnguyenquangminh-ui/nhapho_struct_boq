"""Panel hiển thị kết quả Phân tích Dao động riêng 3D (Modal), CM–CR, Chuyển vị động đất d_r·ν & P-Delta."""

from __future__ import annotations

from typing import Any

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from models.project_model import ProjectInfo
from ui.ui_helpers import render_zone_header

_PLOTLY_CFG = {"scrollZoom": True, "doubleClick": "reset", "displayModeBar": "hover", "displaylogo": False}


def render_seismic_and_modal_panel(info: ProjectInfo, res: Any, ver: int, mode: str = "3D") -> None:
    """Hiển thị đồng bộ kết quả Động đất TCVN 9386:2012 & Modal 3D trong Tab 2D hoặc Tab 3D Bước 3."""
    if res is None or not bool(getattr(res, "include_seismic", False)):
        return
    eq_sm = getattr(res, "seismic_summary", None) or {}
    modal = getattr(res, "modal_analysis", None) or {}
    if not eq_sm.get("enabled"):
        return

    dark_bg = bool(st.session_state.get("plan_dark_bg", True))
    bg = "#0f172a" if dark_bg else "#ffffff"
    fg = "#e2e8f0" if dark_bg else "#0f172a"
    grid_c = "rgba(148,163,184,0.18)" if dark_bg else "rgba(15,23,42,0.12)"

    with st.expander(
        f"🌊 Kết quả Động đất (TCVN 9386:2012), Dao động riêng Modal & P-Δ ({mode})",
        expanded=True,
    ):
        render_zone_header(
            f"Phân tích Động đất ({mode}) — Kiểm tra Lệch tầng d_r·ν (§4.4.3.2) & Hiệu ứng bậc 2 P-Δ (§4.4.2.2)",
            "auto",
            "Tổ hợp đặc biệt TCVN 9386:2012 đã được hợp nhất trực tiếp vào biểu đồ bao nội lực Dầm, Cột, Cổ móng & Móng",
        )
        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Lực cắt đáy F_bX / F_bY", f"{eq_sm.get('Fb_X_kN', 0.0):.1f} / {eq_sm.get('Fb_Y_kN', 0.0):.1f} kN", f"q = {eq_sm.get('q_factor', 3.0):.2f}")
        if modal.get("ok"):
            m2.metric("Chu kỳ Modal T₁ / T₂ / T₃", f"{modal.get('T1_s', 0.0):.3f}s", f"T₂={modal.get('T2_s', 0.0):.3f}s • T₃={modal.get('T3_s', 0.0):.3f}s")
        else:
            m2.metric("Chu kỳ sử dụng T₁X / T₁Y", f"{eq_sm.get('T1_X_s', 0.0):.3f}s", f"T₁Y={eq_sm.get('T1_Y_s', 0.0):.3f}s")
        dr_ok = bool(eq_sm.get("drift_ok", True))
        m3.metric(
            "Lệch tầng max d_r·ν/h",
            f"{float(eq_sm.get('max_dr_nu_ratio', 0.0)):.4f}",
            f"{'✅ ĐẠT' if dr_ok else '❌ VƯỢT'} [≤ {float(eq_sm.get('limit_ratio', 0.005)):.4f}]",
        )
        pd_ok = bool(eq_sm.get("pdelta_ok", True))
        m4.metric(
            "Hệ số nhạy P-Δ (θ_max)",
            f"{float(eq_sm.get('max_theta', 0.0)):.4f}",
            "✅ Bỏ qua P-Δ (≤0.10)" if float(eq_sm.get("max_theta", 0.0)) <= 0.10 else ("⚠️ Nhân 1/(1-θ)" if pd_ok else "❌ Vượt 0.20"),
        )

        # 1. Modal Eigenvalue & CM-CR (khi ở chế độ 3D)
        if modal.get("ok") and modal.get("modes"):
            st.markdown("##### 🎛️ Bảng Dao động riêng 3D (Modal Eigenvalue) & Tọa độ Tâm khối lượng (CM) – Tâm cứng (CR)")
            # Biểu đồ 3 dạng dao động đầu tiên đặt phía trên bảng
            st_names = [s.name for s in info.stories]
            elevs = []
            cur_z = float(info.get_basement_above_ground_m()) if hasattr(info, "get_basement_above_ground_m") else 0.0
            for s in info.stories:
                cur_z += float(s.height_m)
                elevs.append(round(cur_z, 2))
            fig_m = go.Figure()
            colors = ["#38bdf8", "#a78bfa", "#f97316"]
            for idx_m, md in enumerate(modal["modes"][:3]):
                vec = md["phi_x"] if md["UX_pct"] >= md["UY_pct"] else md["phi_y"]
                mx_v = max((abs(v) for v in vec), default=1.0) or 1.0
                norm_v = [0.0] + [round(v / mx_v, 3) for v in vec]
                fig_m.add_trace(
                    go.Scatter(
                        x=norm_v,
                        y=[0.0] + elevs,
                        mode="lines+markers",
                        name=f"Mode {md['mode']} (T={md['T_s']:.3f}s — {md['dominant']})",
                        line=dict(color=colors[idx_m % 3], width=2.8),
                    )
                )
            fig_m.update_layout(
                title=dict(text=f"Dạng dao động riêng 3D chuẩn hóa (ΣUX={modal.get('sum_UX_pct', 0):.1f}%, ΣUY={modal.get('sum_UY_pct', 0):.1f}%, ΣRZ={modal.get('sum_RZ_pct', 0):.1f}%)", font=dict(size=12.5, color=fg)),
                xaxis=dict(title="Biên độ chuẩn hóa Φ_i / Φ_max", gridcolor=grid_c, color=fg, zeroline=True),
                yaxis=dict(title="Cao độ z (m)", gridcolor=grid_c, color=fg),
                paper_bgcolor=bg, plot_bgcolor=bg, font=dict(color=fg),
                legend=dict(orientation="h", y=-0.24, x=0.0),
                margin=dict(l=55, r=20, t=40, b=55),
                height=310,
            )
            st.plotly_chart(fig_m, width="stretch", key=f"p3_modal_fig_{mode}_{ver}_{int(dark_bg)}", config=_PLOTLY_CFG)

            mc1, mc2 = st.columns([1.25, 1.0], gap="small")
            with mc1:
                st.dataframe(
                    pd.DataFrame(
                        [
                            {
                                "🤖 Mode": f"Mode {m['mode']}",
                                "🤖 Chu kỳ T (s)": m["T_s"],
                                "🤖 f (Hz)": m["freq_Hz"],
                                "🤖 UX (%)": m["UX_pct"],
                                "🤖 UY (%)": m["UY_pct"],
                                "🤖 RZ (%)": m["RZ_pct"],
                                "🤖 Dạng ưu thế": m["dominant"],
                            }
                            for m in modal["modes"][:9]
                        ]
                    ),
                    width="stretch",
                    hide_index=True,
                )
            with mc2:
                if modal.get("cm_cr_rows"):
                    st.dataframe(
                        pd.DataFrame(
                            [
                                {
                                    "🤖 Tầng": r["story_name"],
                                    "🤖 CM (x, y) m": f"({r['x_CM_m']:.2f}, {r['y_CM_m']:.2f})",
                                    "🤖 CR (x, y) m": f"({r['x_CR_m']:.2f}, {r['y_CR_m']:.2f})",
                                    "🤖 Lệch e_x / e_y (%)": f"{r['ex_pct']:.1f}% / {r['ey_pct']:.1f}%",
                                }
                                for r in modal["cm_cr_rows"]
                            ]
                        ),
                        width="stretch",
                        hide_index=True,
                    )

        # 2. Bảng kiểm tra d_r*nu & P-Delta theo từng tầng cho cả 2 phương X & Y
        st.markdown("##### 📏 Bảng kiểm tra Chuyển vị lệch tầng động đất ($d_r \\cdot \\nu$) & Hiệu ứng $P-\\Delta$ ($\\theta$) từng tầng")
        tc1, tc2 = st.columns(2, gap="small")
        for col_box, d_lbl, chk_key in ((tc1, "Phương X", "check_X"), (tc2, "Phương Y", "check_Y")):
            chk = eq_sm.get(chk_key) or {}
            rows = chk.get("rows") or []
            with col_box:
                st.caption(f"**{d_lbl}:** max $d_r \\cdot \\nu / h = {float(chk.get('max_dr_nu_ratio', 0.0)):.4f}$ | max $\\theta = {float(chk.get('max_theta', 0.0)):.4f}$")
                if rows:
                    st.dataframe(
                        pd.DataFrame(
                            [
                                {
                                    "🤖 Tầng": r["story_name"],
                                    "🤖 d_el (mm)": r["d_el_mm"],
                                    "🤖 d_r·ν (mm)": r["dr_nu_mm"],
                                    "🤖 [gh] (mm)": r["limit_mm"],
                                    "🤖 θ (P-Δ)": r["theta"],
                                    "🤖 Kết quả": "✅ ĐẠT" if (r["drift_ok"] and r["pdelta_ok"]) else "❌ KHÔNG ĐẠT",
                                }
                                for r in rows
                            ]
                        ),
                        width="stretch",
                        hide_index=True,
                    )
