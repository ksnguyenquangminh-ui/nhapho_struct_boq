"""Fragment Tab 2.4: Tải trọng Động đất (TCVN 9386:2012) — Song sinh với Tab Gió Bước 2."""

from __future__ import annotations

from typing import Any, List

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from core.loads.dead_live_load import SlabLayer
from core.loads.seismic_load import (
    SEISMIC_DUCTILITY_CLASSES,
    SEISMIC_GROUND_PARAMS,
    SEISMIC_IMPORTANCE_CLASSES,
    SEISMIC_REGION_PRESETS,
    build_spectrum_curve,
    calc_seismic_loads_by_story,
    match_region_from_location,
    suggest_ground_type_from_soil,
)
from models.project_model import ProjectInfo, SeismicConfig
from ui.components.p2_load_helpers import _get_cached_load_transfer_report, _invalidate_load_caches
from ui.ui_helpers import render_zone_header

_PLOTLY_CFG = {"scrollZoom": True, "doubleClick": "reset", "displayModeBar": "hover", "displaylogo": False}


def _render_region_guide(selected_region: str, agR_g: float) -> None:
    st.markdown("#### 📖 Hướng dẫn chọn Gia tốc nền tham chiếu a_gR (Phụ lục H — TCVN 9386:2012)")
    st.markdown(
        "💡 **Hiểu nhanh:** $a_{gR}$ đo **mức độ rung lắc mặt đất mạnh hay yếu của địa phương nơi xây nhà** (số càng lớn thì vùng động đất càng mạnh). "
        "Bạn chỉ cần chọn đúng tỉnh/thành phố ở danh sách, phần mềm tự tra sẵn con số chuẩn.\n"
        "- **Căn cứ TCVN 9386:2012 (§3.2.1 & Phụ lục H):** $a_{gR}$ là gia tốc nền tham chiếu trên nền đá loại A (chu kỳ lặp 475 năm). "
        "Gia tốc thiết kế: $a_g = \\gamma_I \\cdot a_{gR}$.\n"
        "- **Phân loại mức độ động đất theo $a_g \\cdot S$:**\n"
        "  - $a_g \\cdot S \\le 0.04g$: Động đất rất yếu — **không bắt buộc** tính kháng chấn.\n"
        "  - $0.04g < a_g \\cdot S \\le 0.08g$: Động đất yếu — dùng cấp dẻo thấp **DCL** ($q = 1.5$).\n"
        "  - $a_g \\cdot S > 0.08g$: Động đất trung bình/mạnh — dùng cấp dẻo trung bình **DCM** ($q = 3.0 \\div 3.9$)."
    )
    rows = [
        {
            "Địa bàn": f"👉 {k}" if k == selected_region else k,
            "a_gR (g)": f"{v['agR_g']:.4f}",
            "Đánh giá": v["zone_note"],
        }
        for k, v in SEISMIC_REGION_PRESETS.items()
        if not k.startswith("Tùy chỉnh")
    ]
    st.dataframe(pd.DataFrame(rows), width="stretch", hide_index=True)
    st.info(f"Đang chọn: **{selected_region}** → $a_{{gR}} = {agR_g:.4f}g$.")


def _render_ground_guide(selected_gt: str) -> None:
    st.markdown("#### 📖 Hướng dẫn chọn Loại nền đất A–E (Bảng 3.1 & 3.2 — TCVN 9386:2012)")
    st.markdown(
        "💡 **Hiểu nhanh:** Đất dưới móng **càng mềm yếu thì rung càng mạnh** (giống đặt đồ lên đĩa thạch sẽ rung mạnh hơn đặt trên mặt bàn đá). "
        "Loại **A/B** là đá hoặc đất rất cứng; **C** là đất chặt vừa phổ biến; **D/E** là đất bùn sét mềm (hệ số khuếch đại $S$ lớn hơn)."
    )
    rows = [
        {
            "Loại": f"👉 {k}" if k == selected_gt else k,
            "S": f"{v['S']:.2f}",
            "T_B (s)": f"{v['TB']:.2f}",
            "T_C (s)": f"{v['TC']:.2f}",
            "T_D (s)": f"{v['TD']:.2f}",
            "Mô tả địa tầng": v["desc"],
        }
        for k, v in SEISMIC_GROUND_PARAMS.items()
    ]
    st.dataframe(pd.DataFrame(rows), width="stretch", hide_index=True)


def _render_ductility_guide(selected_dc: str, q_val: float) -> None:
    st.markdown("#### 📖 Hướng dẫn chọn Cấp dẻo kết cấu & Hệ số ứng xử q (Bảng 5.1 — TCVN 9386:2012)")
    st.markdown(
        "💡 **Hiểu nhanh:** Khi động đất xảy ra, ngôi nhà có **độ dẻo tốt** (giống cành tre dẻo biết uốn cong hấp thụ lực thay vì gãy giòn) sẽ chịu lực nhỏ hơn nhờ chia cho hệ số $q$.\n"
        "- **Hệ số ứng xử $q$** phản ánh khả năng tiêu tán năng lượng dẻo của khung BTCT:\n"
        "  - **DCL ($q = 1.5$):** Không yêu cầu cấu tạo kháng chấn đặc biệt, phù hợp vùng động đất yếu; nội lực đàn hồi lớn hơn nhưng không cần thắt đai dày đặc biệt.\n"
        "  - **DCM ($q = 3.0 \\div 3.9$):** Tiêu chuẩn thiết kế khung BTCT nhà phố vùng động đất trung bình/mạnh. Phải kiểm tra **Cột khỏe – Dầm yếu** ($\\sum M_{Rc} \\ge 1.3 \\sum M_{Rb}$) và lực nén quy đổi $\\nu_d \\le 0.65$ (tự động kiểm tra tại Bước 4).\n"
        "- Với nhà phố có mặt bằng/mặt đứng không đều đặn (tầng trệt cao thông thoáng, thang máy lệch trục), nên lấy $q = 3.0$ thiên an toàn thay vì $3.9$."
    )
    st.info(f"Đang chọn cấp dẻo **{selected_dc}** với hệ số ứng xử **q = {q_val:.2f}**.")


def _plot_seismic_spectrum(eq_x: Any, dark_bg: bool = True) -> go.Figure:
    ts, se_g, sd_g = build_spectrum_curve(eq_x.ag_m_s2, eq_x.ground_type, eq_x.q_factor, T_max=2.5)
    bg = "#0f172a" if dark_bg else "#ffffff"
    fg = "#e2e8f0" if dark_bg else "#0f172a"
    grid_c = "rgba(148,163,184,0.18)" if dark_bg else "rgba(15,23,42,0.12)"
    tb = float(getattr(eq_x, "TB", 0.15) or 0.15)
    tc = float(getattr(eq_x, "TC", 0.60) or 0.60)
    y_peak = max(max(se_g) if se_g else 0.1, max(sd_g) if sd_g else 0.1, 0.05)

    fig = go.Figure()
    # Vùng tô đỉnh cộng hưởng mạnh nhất (T_B -> T_C) giúp người không chuyên nhìn phát nhận ra ngay
    fig.add_vrect(
        x0=tb,
        x1=tc,
        fillcolor="rgba(245, 158, 11, 0.13)" if dark_bg else "rgba(245, 158, 11, 0.16)",
        line_width=1,
        line_dash="dot",
        line_color="rgba(245, 158, 11, 0.55)",
        annotation_text=f"Vùng cộng hưởng<br>({tb:.2f}–{tc:.2f}s)",
        annotation_position="top",
        annotation_font=dict(size=9.5, color="#FBBF24" if dark_bg else "#B45309"),
    )
    fig.add_trace(
        go.Scatter(
            x=ts, y=se_g, mode="lines", name="Phổ đàn hồi S_e(T)/g (chưa giảm dẻo)",
            line=dict(color="#94a3b8", width=2, dash="dash"),
            hovertemplate="Chu kỳ T = %{x:.2f} s<br>Đàn hồi S_e = %{y:.4f} g<extra></extra>",
        )
    )
    fig.add_trace(
        go.Scatter(
            x=ts, y=sd_g, mode="lines", name=f"Phổ thiết kế S_d(T)/g (đã chia q={eq_x.q_factor:.2f})",
            line=dict(color="#38bdf8", width=3),
            fill="tozeroy", fillcolor="rgba(56,189,248,0.14)",
            hovertemplate="Chu kỳ T = %{x:.2f} s<br>Thiết kế S_d = %{y:.4f} g<extra></extra>",
        )
    )
    fig.add_trace(
        go.Scatter(
            x=[eq_x.T1_used_s], y=[eq_x.Sd_T1_g], mode="markers+text",
            name=f"Vị trí nhà bạn (T₁={eq_x.T1_used_s:.3f}s)",
            marker=dict(color="#f97316", size=12, line=dict(color="#ffffff", width=1.8)),
            text=[f"  Nhà bạn: T₁={eq_x.T1_used_s:.3f}s<br>  S_d={eq_x.Sd_T1_g:.3f}g"],
            textposition="top right",
            textfont=dict(color="#fb923c", size=11),
            hovertemplate="<b>Vị trí ngôi nhà hiện tại</b><br>Chu kỳ T₁ = %{x:.3f} s<br>Gia tốc thiết kế S_d = %{y:.4f} g<extra></extra>",
        )
    )
    fig.update_layout(
        title=dict(text=f"1. Phổ phản ứng TCVN 9386:2012 (Nền {eq_x.ground_type}, a_g={eq_x.ag_g:.4f}g)", font=dict(size=13, color=fg)),
        xaxis=dict(title="Chu kỳ dao động T (giây) — nhỏ: nhà cứng | lớn: nhà cao mềm", gridcolor=grid_c, color=fg, range=[0, 2.5]),
        yaxis=dict(title="Độ rung thiết kế S(T) / g", gridcolor=grid_c, color=fg, range=[0, y_peak * 1.18]),
        paper_bgcolor=bg, plot_bgcolor=bg, font=dict(color=fg),
        legend=dict(orientation="h", y=-0.26, x=0.0, font=dict(size=10)),
        margin=dict(l=58, r=20, t=44, b=66),
        height=370,
    )
    return fig


def _plot_seismic_story_forces(eq_x: Any, eq_y: Any, dark_bg: bool = True) -> go.Figure:
    bg = "#0f172a" if dark_bg else "#ffffff"
    fg = "#e2e8f0" if dark_bg else "#0f172a"
    grid_c = "rgba(148,163,184,0.18)" if dark_bg else "rgba(15,23,42,0.12)"

    all_x = ([eq_x.semi_basement_row] if eq_x.semi_basement_row is not None else []) + list(eq_x.story_rows)
    all_y = ([eq_y.semi_basement_row] if eq_y.semi_basement_row is not None else []) + list(eq_y.story_rows)
    names = [f"{r.story_name} (+{r.elevation_m:.1f}m)" for r in all_x]
    fx = [r.force_kN for r in all_x]
    vx = [r.story_shear_kN for r in all_x]
    fy = [r.force_kN for r in all_y]

    fig = go.Figure()
    fig.add_trace(
        go.Bar(
            y=names, x=fx, orientation="h", name="Lực đẩy tầng phương X — F_iX (kN)",
            marker_color="#38bdf8", text=[f"{v:.1f}" for v in fx], textposition="outside",
            customdata=[v / 10.0 for v in fx],
            hovertemplate="<b>%{y}</b><br>Lực đẩy ngang phương X: <b>%{x:.1f} kN</b> (~%{customdata:.1f} tấn lực)<extra></extra>",
        )
    )
    fig.add_trace(
        go.Bar(
            y=names, x=fy, orientation="h", name="Lực đẩy tầng phương Y — F_iY (kN)",
            marker_color="#a78bfa", text=[f"{v:.1f}" for v in fy], textposition="outside",
            customdata=[v / 10.0 for v in fy],
            hovertemplate="<b>%{y}</b><br>Lực đẩy ngang phương Y: <b>%{x:.1f} kN</b> (~%{customdata:.1f} tấn lực)<extra></extra>",
        )
    )
    fig.add_trace(
        go.Scatter(
            y=names, x=vx, mode="lines+markers", name="Tổng lực cắt dồn từ mái xuống — V_iX (kN)",
            line=dict(color="#f97316", width=2.8), marker=dict(size=7),
            customdata=[v / 10.0 for v in vx],
            hovertemplate="<b>%{y}</b><br>Tổng lực cắt cộng dồn V_iX: <b>%{x:.1f} kN</b> (~%{customdata:.1f} tấn lực)<extra></extra>",
        )
    )
    fig.update_layout(
        title=dict(text=f"2. Phân bố Lực ngang & Lực cắt tầng (Cắt đáy F_bX={eq_x.base_shear_Fb_kN:.1f} kN, F_bY={eq_y.base_shear_Fb_kN:.1f} kN)", font=dict(size=13, color=fg)),
        barmode="group",
        xaxis=dict(title="Lực đẩy ngang (kN) — chia 10 ra tấn lực", gridcolor=grid_c, color=fg, rangemode="tozero"),
        yaxis=dict(gridcolor=grid_c, color=fg),
        paper_bgcolor=bg, plot_bgcolor=bg, font=dict(color=fg),
        legend=dict(orientation="h", y=-0.26, x=0.0, font=dict(size=10)),
        margin=dict(l=120, r=35, t=44, b=66),
        height=370,
    )
    return fig


def _render_seismic_fragment(info: ProjectInfo, ver: int, layers: List[SlabLayer]) -> None:
    """Fragment Tab 2.4: Thiết lập thông số & Tính toán Tải trọng Động đất (TCVN 9386:2012)."""
    if getattr(info, "seismic", None) is None:
        info.seismic = SeismicConfig()
    eq = info.seismic

    render_zone_header(
        "🌊 Tải trọng Động đất & Phổ phản ứng thiết kế (TCVN 9386:2012)",
        "mixed",
        "Đồng bộ trực tiếp khối lượng hữu hiệu từng tầng từ Sơ đồ truyền tải Bước 2 sang Bộ giải FEM 2D & 3D (Modal + ELF), Bước 4 DCM & Thuyết minh",
    )

    sug_gt, sug_note = suggest_ground_type_from_soil(info)
    matched_reg = match_region_from_location(info.location)

    en_c1, en_c2 = st.columns([1.8, 1.2])
    with en_c1:
        new_en = st.checkbox(
            "✍️ Bật tính toán Động đất (TCVN 9386:2012) mặc định cho Bước 3–6",
            value=bool(eq.enabled),
            key=f"p2_eq_enabled_{ver}",
            help="Bật để kích hoạt mặc định tổ hợp đặc biệt Động đất ở Bước 3 (cả 2D và 3D), kiểm tra DCM ở Bước 4 và xuất thuyết minh Động đất ở Bước 6. Có thể bật/tắt nhanh lại tại Bước 3.",
        )
        if new_en != bool(eq.enabled):
            eq.enabled = bool(new_en)
            st.session_state[f"p3_inc_seismic_{ver}"] = bool(new_en)
            _invalidate_load_caches()
    with en_c2:
        if st.button(
            f"🔄 Đồng bộ Địa bàn & Nền đất ({sug_gt}) từ Bước 1",
            width="stretch",
            key=f"p2_eq_sync_p1_{ver}",
            help="Tự động điền a_gR theo địa điểm công trình và loại nền đất A–E theo dữ liệu địa chất Bước 1.",
        ):
            eq.region_key = matched_reg
            eq.agR_g = float(SEISMIC_REGION_PRESETS[matched_reg]["agR_g"])
            eq.ground_type = sug_gt
            _invalidate_load_caches()
            st.rerun()

    st.caption(f"📌 **Gợi ý từ Bước 1:** {sug_note}")
    with st.expander(
        "📖 Hướng dẫn Động đất: Khi nào CẦN bật / Khi nào bỏ qua • Ảnh hưởng nội lực–thép • Yêu cầu cấu tạo đặc biệt DCM (TCVN 9386:2012)",
        expanded=False,
    ):
        from core.analysis.advanced_and_seismic_guides import SEISMIC_ACTIVATION_GUIDE_MD

        st.markdown(SEISMIC_ACTIVATION_GUIDE_MD)

    # Bố trí biểu đồ phía trên cụm điều khiển phụ (tính 1 lần duy nhất sau khi đọc widget để tránh tính lặp 2 lần)
    lt_rep = _get_cached_load_transfer_report(info, layers)
    dark_bg = bool(st.session_state.get("plan_dark_bg", True))

    chart_box = st.container()

    # Cụm nhập liệu thông số TCVN 9386:2012
    c_l, c_r = st.columns([1.2, 1.0], gap="medium")
    with c_l:
        reg_keys = list(SEISMIC_REGION_PRESETS.keys())
        rc1, rc2 = st.columns([4.3, 1.0])
        with rc1:
            reg_idx = reg_keys.index(eq.region_key) if eq.region_key in reg_keys else 0
            new_reg = st.selectbox(
                "✍️ Địa bàn xây dựng (Phụ lục H — TCVN 9386:2012)",
                reg_keys,
                index=reg_idx,
                key=f"p2_eq_region_{ver}",
                help="Chọn tỉnh/thành phố/quận huyện để tra tự động gia tốc nền tham chiếu a_gR (g) theo Phụ lục H TCVN 9386:2012.",
            )
            if new_reg != eq.region_key:
                eq.region_key = new_reg
                if not new_reg.startswith("Tùy chỉnh"):
                    eq.agR_g = float(SEISMIC_REGION_PRESETS[new_reg]["agR_g"])
                _invalidate_load_caches()
        with rc2:
            st.markdown("<div style='height: 28px;'></div>", unsafe_allow_html=True)
            _pop = getattr(st, "popover", None)
            if _pop is not None:
                with _pop("📖 HD", help="Bảng tra a_gR theo Phụ lục H — TCVN 9386:2012", width="stretch"):
                    _render_region_guide(eq.region_key, eq.agR_g)

        ag_c1, ag_c2 = st.columns(2)
        with ag_c1:
            new_agr = st.number_input(
                "✍️ Gia tốc nền tham chiếu a_gR (theo g)",
                min_value=0.0,
                max_value=0.45,
                value=float(eq.agR_g),
                step=0.005,
                format="%.4f",
                key=f"p2_eq_agr_{ver}",
                help="Độ rung mạnh/yếu của mặt đất nơi xây nhà tính theo đơn vị g (1g = 9.81 m/s²), số càng lớn động đất càng mạnh. Ví dụ: TP.HCM ≈ 0.0806g; Hà Nội ≈ 0.0977g; Điện Biên ≈ 0.215g.",
            )
            if abs(float(new_agr) - float(eq.agR_g)) > 1e-6:
                eq.agR_g = float(new_agr)
                _invalidate_load_caches()
        with ag_c2:
            imp_keys = list(SEISMIC_IMPORTANCE_CLASSES.keys())
            imp_idx = imp_keys.index(eq.importance_class_eq) if eq.importance_class_eq in imp_keys else 1
            new_imp = st.selectbox(
                "✍️ Cấp tầm quan trọng động đất (γ_I)",
                imp_keys,
                index=imp_idx,
                format_func=lambda k: SEISMIC_IMPORTANCE_CLASSES[k]["label"],
                key=f"p2_eq_imp_{ver}",
                help="Hệ số ưu tiên an toàn theo mức độ quan trọng công trình (Bảng 4.3 TCVN 9386:2012): Nhà ở/nhà phố bình thường chọn Cấp II (γ_I = 1.00); công trình tập trung đông người chọn Cấp III (γ_I = 1.20).",
            )
            if new_imp != eq.importance_class_eq:
                eq.importance_class_eq = new_imp
                _invalidate_load_caches()

        gt_c1, gt_c2 = st.columns([4.3, 1.0])
        with gt_c1:
            gt_keys = list(SEISMIC_GROUND_PARAMS.keys())
            gt_idx = gt_keys.index(eq.ground_type) if eq.ground_type in gt_keys else 2
            new_gt = st.selectbox(
                "✍️ Loại nền đất (Bảng 3.1 & 3.2 — TCVN 9386:2012)",
                gt_keys,
                index=gt_idx,
                format_func=lambda k: f"Loại {k} (S={SEISMIC_GROUND_PARAMS[k]['S']:.2f}, T_C={SEISMIC_GROUND_PARAMS[k]['TC']:.2f}s) — {SEISMIC_GROUND_PARAMS[k]['desc'][:42]}",
                key=f"p2_eq_gt_{ver}",
                help="Độ cứng/mềm của đất dưới móng (Bảng 3.1 TCVN 9386:2012): A là nền đá cứng nhất, C là đất phổ thông, D/E là đất bùn sét mềm (đất càng mềm thì sóng động đất càng khuếch đại mạnh).",
            )
            if new_gt != eq.ground_type:
                eq.ground_type = new_gt
                _invalidate_load_caches()
        with gt_c2:
            st.markdown("<div style='height: 28px;'></div>", unsafe_allow_html=True)
            _pop2 = getattr(st, "popover", None)
            if _pop2 is not None:
                with _pop2("📖 HD", help="Bảng thông số phổ theo loại nền đất A–E (Bảng 3.2)", width="stretch"):
                    _render_ground_guide(eq.ground_type)

    with c_r:
        dc_c1, dc_c2 = st.columns([4.3, 1.0])
        with dc_c1:
            dc_keys = list(SEISMIC_DUCTILITY_CLASSES.keys())
            dc_idx = dc_keys.index(eq.ductility_class) if eq.ductility_class in dc_keys else 1
            new_dc = st.selectbox(
                "✍️ Cấp dẻo kết cấu (Bảng 5.1 — TCVN 9386:2012)",
                dc_keys,
                index=dc_idx,
                format_func=lambda k: f"{k} — {'Cấp dẻo thấp (q=1.5)' if k == 'DCL' else 'Cấp dẻo trung bình (q=2.0..3.9)'}",
                key=f"p2_eq_dc_{ver}",
                help="DCL (q=1.5) áp dụng cho vùng động đất yếu; DCM (q=3.0..3.9) áp dụng cho vùng trung bình/mạnh và đi kèm kiểm soát Cột khỏe–Dầm yếu tại Bước 4.",
            )
            if new_dc != eq.ductility_class:
                eq.ductility_class = new_dc
                eq.behavior_factor_q = float(SEISMIC_DUCTILITY_CLASSES[new_dc]["q_default"])
                _invalidate_load_caches()
        with dc_c2:
            st.markdown("<div style='height: 28px;'></div>", unsafe_allow_html=True)
            _pop3 = getattr(st, "popover", None)
            if _pop3 is not None:
                with _pop3("📖 HD", help="Hướng dẫn chọn Cấp dẻo & hệ số ứng xử q", width="stretch"):
                    _render_ductility_guide(eq.ductility_class, eq.behavior_factor_q)

        q_c1, q_c2, q_c3 = st.columns(3)
        with q_c1:
            q_max_allowed = 1.5 if eq.ductility_class == "DCL" else 3.9
            new_q = st.number_input(
                "✍️ Hệ số ứng xử q",
                min_value=1.0,
                max_value=q_max_allowed,
                value=min(float(eq.behavior_factor_q), q_max_allowed),
                step=0.1,
                format="%.2f",
                key=f"p2_eq_q_{ver}",
                help="Mức độ dẻo dai hấp thụ rung chấn của khung BTCT (§5.2.2.2): q càng lớn thì lực động đất tính toán càng giảm (chia cho q), nhưng đòi hỏi cấu tạo đai dẻo chặt hơn. Nhà phố vùng trung bình thường lấy q = 3.0 (DCM); vùng yếu lấy q = 1.5 (DCL).",
            )
            if abs(float(new_q) - float(eq.behavior_factor_q)) > 1e-6:
                eq.behavior_factor_q = float(new_q)
                _invalidate_load_caches()
        with q_c2:
            new_psi2 = st.number_input(
                "✍️ Hệ số tổ hợp hoạt tải ψ₂",
                min_value=0.0,
                max_value=0.80,
                value=float(eq.psi_2),
                step=0.05,
                format="%.2f",
                key=f"p2_eq_psi2_{ver}",
                help="Tỷ lệ đồ đạc/người thường xuyên có mặt trên sàn khi động đất bất ngờ xảy ra (Bảng 4.2 TCVN 9386): Nhà ở & văn phòng lấy 0.30 (30% hoạt tải); kho chứa hàng lấy 0.80 (80%).",
            )
            if abs(float(new_psi2) - float(eq.psi_2)) > 1e-6:
                eq.psi_2 = float(new_psi2)
                _invalidate_load_caches()
        with q_c3:
            phi_opts = [0.50, 0.80, 1.00]
            cur_phi = float(getattr(eq, "phi_eq", 0.80) or 0.80)
            if cur_phi not in phi_opts:
                cur_phi = 0.80
            new_phi = st.selectbox(
                "✍️ Hệ số φ (Bảng 4.2)",
                phi_opts,
                index=phi_opts.index(cur_phi),
                format_func=lambda v: f"{v:.2f} ({'Độc lập' if v == 0.5 else ('Đồng công năng' if v == 0.8 else 'Mái/Kho')})",
                key=f"p2_eq_phi_{ver}",
                help="Hệ số xét khả năng nhiều tầng cùng đầy tải một lúc (Bảng 4.2 TCVN 9386, tính ψ_Ei = φ·ψ₂): 0.50 nếu các tầng dùng độc lập (phòng cho thuê/hộ riêng); 0.80 nếu cùng 1 công năng (nhà ở gia đình/văn phòng); 1.00 cho mái/kho.",
            )
            if abs(float(new_phi) - float(getattr(eq, "phi_eq", 0.80) or 0.80)) > 1e-6:
                eq.phi_eq = float(new_phi)
                _invalidate_load_caches()

        dr_c1, dr_c2 = st.columns(2)
        with dr_c1:
            lim_opts = [0.005, 0.0075, 0.010]
            lim_lbl = {
                0.005: "0.005·h (Tường gạch giòn gắn khung)",
                0.0075: "0.0075·h (Vách ngăn dẻo)",
                0.010: "0.010·h (Tường tách khe không cản khung)",
            }
            cur_lim = eq.drift_limit_ratio if eq.drift_limit_ratio in lim_opts else 0.005
            new_lim = st.selectbox(
                "✍️ Giới hạn lệch tầng d_r·ν/h (§4.4.3.2)",
                lim_opts,
                index=lim_opts.index(cur_lim),
                format_func=lambda v: lim_lbl[v],
                key=f"p2_eq_drlim_{ver}",
                help="Độ nghiêng ngang tối đa cho phép giữa 2 tầng liên tiếp để tường không bị nứt xé khi rung chấn (§4.4.3.2): Nhà phố xây tường gạch bắt buộc chọn 0.005·h (tầng cao 3.4m tối đa lệch 17 mm).",
            )
            if abs(float(new_lim) - float(eq.drift_limit_ratio)) > 1e-6:
                eq.drift_limit_ratio = float(new_lim)
                _invalidate_load_caches()
        with dr_c2:
            new_nu = st.number_input(
                "✍️ Hệ số chiết giảm ν (§4.4.3.2)",
                min_value=0.35,
                max_value=0.70,
                value=float(eq.drift_nu),
                step=0.05,
                format="%.2f",
                key=f"p2_eq_nu_{ver}",
                help="Hệ số chiết giảm chuyển vị để kiểm tra nứt tường ở trận động đất hay gặp hơn (§4.4.3.2): Nhà ở dân dụng cấp I–II chọn 0.50; công trình đông người cấp III–IV chọn 0.40.",
            )
            if abs(float(new_nu) - float(eq.drift_nu)) > 1e-6:
                eq.drift_nu = float(new_nu)
                _invalidate_load_caches()

    # Tính lại tức thì sau khi cập nhật thông số & vẽ vào container phía trên
    eq_x = calc_seismic_loads_by_story(info, direction="X", finishing_layers=layers, lt_report=lt_rep)
    eq_y = calc_seismic_loads_by_story(info, direction="Y", finishing_layers=layers, lt_report=lt_rep)

    with chart_box:
        k1, k2, k3, k4 = st.columns(4)
        k1.metric("Gia tốc thiết kế a_g·S", f"{eq_x.ag_g * eq_x.S:.4f} g", f"a_g={eq_x.ag_g:.4f}g, S={eq_x.S:.2f}")
        k2.metric("Chu kỳ sơ bộ T₁ / S_d(T₁)", f"{eq_x.T1_used_s:.3f} s", f"S_d = {eq_x.Sd_T1_g:.4f} g (q={eq_x.q_factor:.2f})")
        k3.metric("Khối lượng hữu hiệu W / m", f"{eq_x.total_weight_kN:,.1f} kN", f"m = {eq_x.total_mass_t:,.1f} tấn")
        k4.metric("Lực cắt đáy F_bX / F_bY", f"{eq_x.base_shear_Fb_kN:,.1f} kN", f"{eq_x.base_shear_ratio_pct:.2f}% W (λ={eq_x.lambda_factor:.2f})")

        ch1, ch2 = st.columns(2, gap="small")
        with ch1:
            st.plotly_chart(_plot_seismic_spectrum(eq_x, dark_bg=dark_bg), width="stretch", key=f"p2_eq_spec_{ver}_{int(dark_bg)}", config=_PLOTLY_CFG)
        with ch2:
            st.plotly_chart(_plot_seismic_story_forces(eq_x, eq_y, dark_bg=dark_bg), width="stretch", key=f"p2_eq_forces_{ver}_{int(dark_bg)}", config=_PLOTLY_CFG)

        from ui.components.p2_load_guides_and_wind_viz import render_seismic_charts_reading_guide

        render_seismic_charts_reading_guide(eq_x, eq_y)

    if eq_x.ag_g * eq_x.S <= 0.04:
        st.success(f"ℹ️ **Đánh giá mức độ động đất:** {eq_x.seismic_level}.")
    elif eq_x.ag_g * eq_x.S <= 0.08:
        st.info(f"ℹ️ **Đánh giá mức độ động đất:** {eq_x.seismic_level}.")
    else:
        st.warning(f"⚠️ **Đánh giá mức độ động đất:** {eq_x.seismic_level}.")

    from ui.components.p2_load_guides_and_wind_viz import render_seismic_plain_language_glossary

    render_seismic_plain_language_glossary(info, eq, eq_x, eq_y)

    from ui.components.p2_pro_widgets import render_wind_vs_seismic_panel

    render_wind_vs_seismic_panel(info, eq_x, eq_y)

    # Bảng tổng hợp phân bố lực ngang từng tầng
    all_x = ([eq_x.semi_basement_row] if eq_x.semi_basement_row is not None else []) + list(eq_x.story_rows)
    all_y = ([eq_y.semi_basement_row] if eq_y.semi_basement_row is not None else []) + list(eq_y.story_rows)
    df_eq = pd.DataFrame(
        [
            {
                "🤖 Tầng": rx.story_name,
                "🤖 Cao độ z (m)": f"+{rx.elevation_m:.2f}",
                "🤖 G_k (kN)": round(rx.dead_k_kN, 1),
                "🤖 Q_k (kN)": round(rx.live_k_kN, 1),
                "🤖 ψ_Ei": rx.psi_Ei,
                "🤖 W_i = G_k+ψ_Ei·Q_k (kN)": round(rx.weight_kN, 1),
                "🤖 m_i (tấn)": round(rx.mass_t, 2),
                "🤖 F_iX (kN)": rx.force_kN,
                "🤖 V_iX (kN)": rx.story_shear_kN,
                "🤖 F_iY (kN)": ry.force_kN,
                "🤖 M_z,xoắn X/Y (kNm)": f"{rx.accidental_torsion_kNm:.1f} / {ry.accidental_torsion_kNm:.1f}",
            }
            for rx, ry in zip(all_x, all_y)
        ]
    )
    st.dataframe(df_eq, width="stretch", hide_index=True)

    with st.expander("📝 Thuyết minh tính toán Tải trọng Động đất (TCVN 9386:2012)", expanded=False):
        st.markdown(
            f"1. **Thông số địa điểm & nền đất:** Địa bàn `{eq_x.region_key}` ($a_{{gR}} = {eq_x.agR_g:.4f}g$), "
            f"cấp tầm quan trọng `{eq.importance_class_eq}` ($\\gamma_I = {eq_x.gamma_I:.2f}$) $\\Rightarrow a_g = {eq_x.ag_g:.4f}g = {eq_x.ag_m_s2:.3f}\\text{{ m/s}}^2$. "
            f"Nền đất **Loại {eq_x.ground_type}** ($S = {eq_x.S:.2f},\\; T_B = {eq_x.TB:.2f}\\text{{ s}},\\; T_C = {eq_x.TC:.2f}\\text{{ s}},\\; T_D = {eq_x.TD:.2f}\\text{{ s}}$).\n"
            f"2. **Phổ phản ứng thiết kế:** Cấp dẻo **{eq_x.ductility_class}** ($q = {eq_x.q_factor:.2f}$), chu kỳ cơ bản sơ bộ "
            f"$T_1 = {eq_x.T1_used_s:.3f}\\text{{ s}}$ ({eq_x.T1_source}) $\\Rightarrow S_d(T_1) = {eq_x.Sd_T1_m_s2:.3f}\\text{{ m/s}}^2 = {eq_x.Sd_T1_g:.4f}g$.\n"
            f"3. **Lực cắt đáy động đất (§4.3.3.2.2):** "
            f"$$F_b = S_d(T_1) \\cdot m \\cdot \\lambda = {eq_x.Sd_T1_m_s2:.3f} \\times {eq_x.total_mass_t:.2f} \\times {eq_x.lambda_factor:.2f} = \\mathbf{{{eq_x.base_shear_Fb_kN:,.1f}\\text{{ kN}}}} \\;({eq_x.base_shear_ratio_pct:.2f}\\%\\,W)$$\n"
            f"4. **Xoắn ngẫu nhiên (§4.3.2):** $e_{{aX}} = {eq.eccentricity_ratio:.2f} \\cdot L_y = {eq_x.eccentricity_m:.2f}\\text{{ m}}$, "
            f"$e_{{aY}} = {eq.eccentricity_ratio:.2f} \\cdot L_x = {eq_y.eccentricity_m:.2f}\\text{{ m}}$ (được tự động đưa vào mô hình Khung không gian 3D cùng kết quả Dao động riêng Modal ở Bước 3)."
        )
